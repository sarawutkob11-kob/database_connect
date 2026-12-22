"""QA extra tests for R1-R4 (Round 25 review fixes). Temp files + stubs only."""

import itertools
import json
import os
import re
import sys
import tempfile
import threading
import tkinter as tk
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import database_connect_gui as app  # noqa: E402

GUI = app.DatabaseConnectorGUI


def _engine():
    conn = mock.MagicMock()
    conn.__enter__.return_value = conn
    conn.__exit__.return_value = False
    conn.exec_driver_sql.return_value.rowcount = 1
    engine = mock.Mock()
    engine.connect.return_value = conn
    return engine, conn


def _stub(after=None):
    stub = mock.MagicMock()
    stub._log_on_main_thread = lambda line: GUI._log_on_main_thread(stub, line)
    if after is not None:
        stub.root.after.side_effect = after
    return stub


# ---------------------------------------------------------------- R1
class R1Tests(unittest.TestCase):
    def test_worker_survives_destroyed_root_tclerror(self):
        def boom(*_a, **_k):
            raise tk.TclError("application has been destroyed")

        stub = _stub(boom)
        engine, conn = _engine()
        out = []
        t = threading.Thread(
            target=lambda: out.append(
                GUI._execute_modification(stub, "ALTER SESSION SET X=1", engine=engine)
            )
        )
        t.start()
        t.join()
        self.assertEqual(out, [1])  # row count not lost
        conn.invalidate.assert_called_once()

    def test_worker_survives_runtimeerror_from_after(self):
        stub = _stub(mock.Mock(side_effect=RuntimeError("main thread is not in main loop")))
        engine, _conn = _engine()
        self.assertEqual(GUI._execute_modification(stub, "USE db1", engine=engine), 1)

    def test_all_callers_use_execute_modification(self):
        src = open(os.path.join(ROOT, "database_connect_gui.py"), encoding="utf-8").read()
        # single, run_job and run-all paths all call it; no other direct discard
        self.assertEqual(src.count("self._execute_modification("), 3)
        # format-independent: count call sites, not the (possibly joined) def line
        calls = re.findall(r"(?<!def )_discard_session_connection\(\s*conn", src)
        self.assertEqual(len(calls), 1)

    def test_set_and_use_statements_notify(self):
        for sql in ("SET search_path TO x", "USE other", "ALTER SESSION SET NLS_DATE_FORMAT='X'"):
            stub = _stub(lambda *_a: None)
            engine, _c = _engine()
            GUI._execute_modification(stub, sql, engine=engine)
            self.assertTrue(stub.root.after.called, sql)

    def test_plain_dml_no_notify(self):
        stub = _stub(lambda *_a: None)
        engine, conn = _engine()
        GUI._execute_modification(stub, "UPDATE t SET a=1", engine=engine)
        stub.root.after.assert_not_called()
        conn.invalidate.assert_not_called()


# ---------------------------------------------------------------- R2
def _old_is_block(words):  # bb63fb0 rule for BEGIN
    return len(words) > 1 and words[1] not in {"TRAN", "TRANSACTION", "WORK"}


class R2Tests(unittest.TestCase):
    def split(self, sql):
        return app.split_sql_statements(sql)

    def test_plsql_shapes_single_block(self):
        cases = [
            "BEGIN read.proc(1); END;",
            "BEGIN read@dblink.proc(1); END;",
            'BEGIN "READ".p; END;',
            "BEGIN read := 1; END;",
            "begin READ.p(1); end;",
            "BEGIN Isolation.p; END;",
            "BEGIN /* c */ read.p(1); END;",
            "BEGIN\n  read.p(1);\nEND;",
            "BEGIN -- c\n read.p(1); END;",
            "BEGIN not_a_kw; x; END;",
            "BEGIN null; END;",
            "BEGIN deferrable(1); END;",
        ]
        for sql in cases:
            self.assertEqual(len(self.split(sql)), 1, sql)

    def test_transaction_statements_split(self):
        for sql in (
            "BEGIN TRANSACTION; SELECT 1;",
            "BEGIN TRAN; SELECT 1;",
            "BEGIN TRAN @name; SELECT 1;",
            "BEGIN WORK; SELECT 1;",
            "BEGIN ISOLATION LEVEL SERIALIZABLE; SELECT 1;",
            "BEGIN READ ONLY; SELECT 1;",
            "BEGIN NOT DEFERRABLE; SELECT 1;",
            "BEGIN DEFERRABLE; SELECT 1;",
            "BEGIN /* c */ ISOLATION LEVEL SERIALIZABLE; SELECT 1;",
            "BEGIN\nISOLATION LEVEL SERIALIZABLE;\nSELECT 1;",
        ):
            self.assertEqual(len(self.split(sql)), 2, sql)

    def test_only_differences_from_bb63fb0_are_txn_words(self):
        # every BEGIN <w> [; | punct] combo: new rule differs from old only for
        # a txn word followed by . : ( (name used as Oracle identifier)
        words2 = [
            "TRAN",
            "TRANSACTION",
            "WORK",
            "ISOLATION",
            "READ",
            "DEFERRABLE",
            "NOT",
            "X",
            "NULL",
            "IF",
        ]
        tails = [";", " .p;", "(1);", " := 1;", " LEVEL x;", " ONLY;", "@l.p;", ";\nEND;"]
        for w, tail in itertools.product(words2, tails):
            sql = f"BEGIN {w}{tail}"
            words, head = app._sql_statement_head(sql)
            new = app._is_plsql_block(words, head)
            old = _old_is_block(words)
            if new != old:
                self.assertIn(w, app._SQL_BEGIN_TXN_WORDS, sql)
                if new:  # old split, new block: name-like use (TRAN.p) only
                    self.assertRegex(tail, r"^( \.| :|\(|@)", sql)

    def test_bare_begin_unchanged(self):
        self.assertEqual(len(self.split("BEGIN; SELECT 1;")), 2)


# ---------------------------------------------------------------- R3
class R3Tests(unittest.TestCase):
    def _run(self, active):
        try:
            root = tk.Tk()
        except tk.TclError:
            self.skipTest("no display")
        root.withdraw()
        try:
            from tkinter import ttk

            combo = ttk.Combobox(root, values=["A", "B"])
            combo.set("B")  # user picked B while a run is busy
            stub = mock.MagicMock()
            stub.profile_combo = combo
            stub._active_profile = active
            stub._block_if_busy.return_value = True
            GUI.on_profile_selected(stub)  # must not raise
            stub.load_profile_data.assert_not_called()
            stub._block_if_busy.assert_called_once()
            return combo.get()
        finally:
            root.destroy()

    def test_busy_with_no_active_profile_clears_combo(self):
        self.assertEqual(self._run(None), "")

    def test_busy_with_active_profile_restores_it(self):
        self.assertEqual(self._run("A"), "A")

    def test_raw_combo_set_none_still_raises_so_none_must_not_be_passed(self):
        try:
            root = tk.Tk()
        except tk.TclError:
            self.skipTest("no display")
        root.withdraw()
        try:
            from tkinter import ttk

            combo = ttk.Combobox(root, values=["a"])
            with self.assertRaises(tk.TclError):
                combo.set(None)
        finally:
            root.destroy()

    def test_no_other_combo_set_gets_active_profile_unguarded(self):
        import re

        for name in ("database_connect_gui.py", "handoff_gui.py"):
            with open(os.path.join(ROOT, name), encoding="utf-8") as f:
                src = f.read()
            for m in re.finditer(r"profile_combo\.set\((.*)\)\s*$", src, re.M):
                arg = m.group(1)
                if "_active_profile" in arg:
                    self.assertIn("or", arg, f"{name}: {arg}")


# ---------------------------------------------------------------- R4
class R4Tests(unittest.TestCase):
    def _gui(self, tmp):
        g = mock.MagicMock()
        g.config_file = os.path.join(tmp, "db_profiles.json")
        g.query_templates = {}
        return g

    def test_rejected_save_returns_false_and_dialog_stays_open(self):
        with tempfile.TemporaryDirectory() as tmp:
            g = self._gui(tmp)
            with mock.patch.object(app.messagebox, "showerror") as err, mock.patch.object(
                app.messagebox, "showinfo"
            ) as info:
                ok = GUI._store_query_template(g, "x" * 5000, "SELECT 1", None)
            self.assertFalse(ok)
            err.assert_called_once()
            info.assert_not_called()
            self.assertFalse(os.path.exists(os.path.join(tmp, "query_templates.json")))

    def test_save_closure_keeps_dialog_when_store_false(self):
        src = open(os.path.join(ROOT, "database_connect_gui.py"), encoding="utf-8").read()
        self.assertIn(
            "if self._store_query_template(template_name, sql_query, dialog):\n"
            "                dialog.destroy()",
            src,
        )

    def test_existing_file_unchanged_after_rejection(self):
        with tempfile.TemporaryDirectory() as tmp:
            g = self._gui(tmp)
            path = os.path.join(tmp, "query_templates.json")
            with open(path, "w", encoding="utf-8") as f:
                json.dump({"a": {"query": "SELECT 1", "created": "t"}}, f)
            before = open(path, "rb").read()
            with mock.patch.object(app.messagebox, "showerror"):
                self.assertFalse(GUI._store_query_template(g, "n" * 5000, "SELECT 2", None))
            self.assertEqual(open(path, "rb").read(), before)


if __name__ == "__main__":
    unittest.main()
