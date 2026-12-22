"""R25 review fixes R1-R4 (docs/review.md "Code Review — Round 25", Warning 1-4)."""

import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import threading
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import database_connect_gui as app  # noqa: E402

GUI = app.DatabaseConnectorGUI


# ----------------------------------------------------------------------
# R1: session-setting note reaches Execution Logs from a worker thread
# ----------------------------------------------------------------------
class _RecordingText:
    def __init__(self):
        self.lines = []
        self.threads = []

    def insert(self, _index, chars, *args):
        self.lines.append(chars)
        self.threads.append(threading.current_thread())

    def see(self, _index):
        pass


def _mock_engine():
    conn = mock.MagicMock()
    conn.__enter__.return_value = conn
    conn.__exit__.return_value = False
    conn.exec_driver_sql.return_value.rowcount = 0
    engine = mock.Mock()
    engine.connect.return_value = conn
    return engine, conn


class SessionNoteFromWorkerTests(unittest.TestCase):
    def _stub(self):
        stub = mock.MagicMock()
        stub.results_text = _RecordingText()
        stub._handoff_log = lambda line: app.HandoffGlueMixin._handoff_log(stub, line)
        if hasattr(GUI, "_log_on_main_thread"):  # real method, not a MagicMock attribute
            stub._log_on_main_thread = lambda line: GUI._log_on_main_thread(stub, line)
        scheduled = []
        stub.root.after.side_effect = lambda _ms, func, *args: scheduled.append((func, args))
        return stub, scheduled

    def _run_in_worker(self, stub, sql, engine):
        errors = []

        def work():
            try:
                GUI._execute_modification(stub, sql, engine=engine)
            except Exception as exc:  # pragma: no cover - reported below
                errors.append(exc)

        t = threading.Thread(target=work)
        t.start()
        t.join()
        self.assertEqual(errors, [])

    def test_note_reaches_results_text_on_main_thread(self):
        stub, scheduled = self._stub()
        engine, conn = _mock_engine()
        self._run_in_worker(stub, "ALTER SESSION SET CURRENT_SCHEMA = X", engine)
        conn.invalidate.assert_called_once()
        self.assertEqual(stub.results_text.lines, [])  # worker never touched the widget
        self.assertTrue(scheduled, "note must be handed to the Tk main loop")
        for func, args in scheduled:
            func(*args)
        text = "".join(stub.results_text.lines)
        self.assertIn("Session setting applies only to this statement", text)
        self.assertTrue(all(t is threading.main_thread() for t in stub.results_text.threads))

    def test_note_goes_to_run_log_through_hook(self):
        stub, scheduled = self._stub()
        stub._write_run_log = mock.Mock()
        GUI._install_run_log_hook(stub)
        engine, _conn = _mock_engine()
        self._run_in_worker(stub, "USE otherdb", engine)
        for func, args in scheduled:
            func(*args)
        logged = "".join(c.args[0] for c in stub._write_run_log.call_args_list)
        self.assertIn("Session setting applies only to this statement", logged)

    def test_normal_statement_schedules_nothing(self):
        stub, scheduled = self._stub()
        engine, conn = _mock_engine()
        self._run_in_worker(stub, "UPDATE t SET x = 1", engine)
        conn.invalidate.assert_not_called()
        self.assertEqual(scheduled, [])

    def test_no_note_when_invalidate_fails(self):
        stub, scheduled = self._stub()
        engine, conn = _mock_engine()
        conn.invalidate.side_effect = RuntimeError("x")
        self._run_in_worker(stub, "SET ROLE r", engine)
        self.assertEqual(scheduled, [])


# ----------------------------------------------------------------------
# R2: Oracle BEGIN <name>.x / <name>(...) stays one block (as in bb63fb0)
# ----------------------------------------------------------------------
_OLD_MODULE = None


def _load_bb63fb0():
    global _OLD_MODULE
    if _OLD_MODULE is not None:
        return _OLD_MODULE
    try:
        source = subprocess.run(
            ["git", "show", "bb63fb0:database_connect_gui.py"],
            cwd=ROOT,
            capture_output=True,
            check=True,
        ).stdout
    except (OSError, subprocess.CalledProcessError):
        return None
    folder = tempfile.mkdtemp()
    path = os.path.join(folder, "dcg_bb63fb0.py")
    with open(path, "wb") as f:
        f.write(source)
    spec = importlib.util.spec_from_file_location("dcg_bb63fb0", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    _OLD_MODULE = module
    return module


ORACLE_SAME_AS_BB63FB0 = (
    "BEGIN read.proc(1); END;",
    "BEGIN isolation.p; END;",
    "BEGIN deferrable.p(1); END;",
    "BEGIN not.p; END;",
    "BEGIN read(1); END;",
    "BEGIN isolation(2); x := 1; END;",
    "begin Read.Proc(1);\n  Isolation.P;\nend;",
    "BEGIN read.proc(1); END;\n/\nSELECT 1 FROM dual",
    "BEGIN NULL; END;",
    "BEGIN p(1); q; END;",
    "DECLARE x NUMBER; BEGIN x := 1; END;",
    "BEGIN\n  pkg.run(:id);\nEXCEPTION WHEN OTHERS THEN NULL;\nEND;",
    "BEGIN TRAN; DELETE FROM t; COMMIT;",
    "BEGIN TRANSACTION; DELETE FROM t;",
    "BEGIN WORK; DELETE FROM t;",
    "BEGIN; DELETE FROM t;",
    "BEGIN",
)

# T3 intends these to split (differ from bb63fb0): they must keep the new result
T3_TRANSACTION_SPLITS = {
    "BEGIN ISOLATION LEVEL SERIALIZABLE; DELETE FROM t; COMMIT;": 3,
    "BEGIN READ ONLY; SELECT 1; COMMIT;": 3,
    "BEGIN READ WRITE; DELETE FROM t;": 2,
    "BEGIN NOT DEFERRABLE; DELETE FROM t;": 2,
    "BEGIN DEFERRABLE; DELETE FROM t;": 2,
    "BEGIN TRANSACTION ISOLATION LEVEL SERIALIZABLE; DELETE FROM t;": 2,
    "BEGIN TRAN t1; DELETE FROM t; COMMIT TRAN t1;": 3,
    "BEGIN TRANSACTION; DELETE FROM t;": 2,
    "BEGIN WORK; DELETE FROM t;": 2,
}


class OracleBeginBlockTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.old = _load_bb63fb0()
        if cls.old is None:
            raise unittest.SkipTest("git show bb63fb0 not available")

    def test_same_split_as_bb63fb0(self):
        for sql in ORACLE_SAME_AS_BB63FB0:
            with self.subTest(sql=sql):
                self.assertEqual(app.split_sql_statements(sql), self.old.split_sql_statements(sql))

    def test_same_strip_as_bb63fb0(self):
        for sql in ORACLE_SAME_AS_BB63FB0:
            with self.subTest(sql=sql):
                self.assertEqual(app.strip_sql_terminator(sql), self.old.strip_sql_terminator(sql))

    def test_same_statement_count_as_bb63fb0(self):
        for sql in ORACLE_SAME_AS_BB63FB0:
            with self.subTest(sql=sql):
                self.assertEqual(
                    app.assess_sql(sql).statement_count, self.old.assess_sql(sql).statement_count
                )

    def test_named_reads_are_one_block(self):
        for sql in ("BEGIN read.proc(1); END;", "BEGIN isolation.p; END;"):
            with self.subTest(sql=sql):
                self.assertEqual(app.split_sql_statements(sql), [sql])  # PL/SQL keeps END;
                self.assertEqual(app.strip_sql_terminator(sql), sql)

    def test_txn_words_used_as_names_are_blocks(self):
        for word in ("TRAN", "TRANSACTION", "WORK", "ISOLATION", "READ", "DEFERRABLE", "NOT"):
            for sql in (
                f"BEGIN {word}.p; END;",
                f"BEGIN {word}(1); END;",
                f"BEGIN {word} := 1; END;",
            ):
                with self.subTest(sql=sql):
                    self.assertEqual(len(app.split_sql_statements(sql)), 1)

    def test_t3_transaction_statements_still_split(self):
        for sql, count in T3_TRANSACTION_SPLITS.items():
            with self.subTest(sql=sql):
                self.assertEqual(len(app.split_sql_statements(sql)), count)
                self.assertEqual(app.assess_sql(sql).statement_count, count)

    def test_begin_transaction_terminator_still_stripped(self):
        self.assertEqual(app.strip_sql_terminator("BEGIN TRANSACTION;"), "BEGIN TRANSACTION")
        self.assertEqual(app.strip_sql_terminator("BEGIN WORK;"), "BEGIN WORK")
        self.assertEqual(app.strip_sql_terminator("BEGIN READ ONLY;"), "BEGIN READ ONLY")


# ----------------------------------------------------------------------
# R3: a load that fails half-way must not leave _active_profile on the old one
# ----------------------------------------------------------------------
class _FakeEntry:
    def __init__(self, value=""):
        self.value = value

    def get(self):
        return self.value

    def set(self, value):
        self.value = value

    def delete(self, *_args):
        self.value = ""

    def insert(self, _index, text):
        self.value = str(text) + self.value


class FailedProfileLoadTests(unittest.TestCase):
    def _stub(self):
        stub = mock.MagicMock()
        stub._handoff_switching = False
        stub._block_if_busy.return_value = False
        stub.saved_profiles = {
            "A": {
                "db_type": "Oracle",
                "db_user": "ua",
                "db_password": "",
                "db_host": "ha",
                "db_port": "1521",
                "db_name": "da",
                "sql_query": "select a from dual",
            },
            # null sql_query: .strip() fails after the host field is written
            "B": {
                "db_type": "PostgreSQL",
                "db_user": "ub",
                "db_password": "",
                "db_host": "hb",
                "db_port": "5432",
                "db_name": "db",
                "sql_query": None,
            },
        }
        for field in (
            "db_type",
            "db_user",
            "db_password",
            "db_host",
            "db_port",
            "db_name",
            "sql_context",
        ):
            setattr(stub, field, _FakeEntry())
        stub.LEGACY_DEFAULT_SQL_QUERIES = ()
        stub.DEFAULT_SQL_QUERY = "SELECT 1"
        stub._active_profile = None
        stub.profile_combo = _FakeEntry()
        stub.load_profile_data = lambda name: GUI.load_profile_data(stub, name)
        return stub

    def _select(self, stub, name):
        stub.profile_combo.set(name)
        GUI.on_profile_selected(stub)

    def test_select_back_after_failed_load_reloads_fields(self):
        stub = self._stub()
        with mock.patch.object(app, "messagebox"):
            self._select(stub, "A")
            self.assertEqual(stub._active_profile, "A")
            self._select(stub, "B")
            self.assertEqual(stub.db_host.get(), "hb")  # half of B is in the fields
            self.assertIsNone(stub._active_profile)
            self._select(stub, "A")
        self.assertEqual(stub._active_profile, "A")
        self.assertEqual(stub.db_host.get(), "ha")
        self.assertEqual(stub.db_user.get(), "ua")
        self.assertEqual(stub.db_type.get(), "Oracle")

    def test_successful_reselect_is_still_noop(self):
        stub = self._stub()
        with mock.patch.object(app, "messagebox"):
            self._select(stub, "A")
            stub.db_host.set("edited")
            self._select(stub, "A")
        self.assertEqual(stub.db_host.get(), "edited")

    def test_busy_pick_with_no_active_profile_does_not_raise(self):
        # Real Tk: combobox.set(None) -> TclError "wrong # args"
        class _TkLikeCombo(_FakeEntry):
            def set(self, value):
                if value is None:
                    raise app.tk.TclError('wrong # args: should be ".combo set value"')
                super().set(value)

        for active in (None, ""):
            with self.subTest(active=active):
                stub = self._stub()
                stub.profile_combo = _TkLikeCombo("B")
                stub._active_profile = active
                stub._block_if_busy.return_value = True
                GUI.on_profile_selected(stub)  # must not raise
                self.assertEqual(stub.profile_combo.get(), "")
                self.assertEqual(stub._active_profile, active)

    def test_busy_pick_puts_back_active_profile(self):
        stub = self._stub()
        stub._active_profile = "A"
        stub.profile_combo.set("B")
        stub._block_if_busy.return_value = True
        GUI.on_profile_selected(stub)
        self.assertEqual(stub.profile_combo.get(), "A")

    def test_unknown_profile_keeps_active(self):
        stub = self._stub()
        with mock.patch.object(app, "messagebox"):
            self._select(stub, "A")
            self.assertFalse(GUI.load_profile_data(stub, "missing"))
        self.assertEqual(stub._active_profile, "A")  # nothing was changed


# ----------------------------------------------------------------------
# R4: Save Template checks the same rules as loading before writing
# ----------------------------------------------------------------------
def _make_template_gui(folder):
    gui = GUI.__new__(GUI)
    gui.config_file = os.path.join(folder, "db_profiles.json")
    gui.query_templates = {}
    return gui


def _templates_path(folder):
    return os.path.join(folder, "query_templates.json")


class TemplateRulesOnSaveTests(unittest.TestCase):
    def _assert_rejected(self, folder, name, sql, before):
        gui = _make_template_gui(folder)
        with mock.patch.object(app, "messagebox") as mb:
            self.assertFalse(gui._store_query_template(name, sql))
        mb.showerror.assert_called_once()
        mb.showinfo.assert_not_called()
        path = _templates_path(folder)
        if before is None:
            self.assertFalse(os.path.exists(path))
        else:
            with open(path, encoding="utf-8") as f:
                self.assertEqual(f.read(), before)
        return mb.showerror.call_args

    def test_long_name_rejected_without_writing(self):
        with tempfile.TemporaryDirectory() as d:
            call = self._assert_rejected(d, "n" * 101, "select 1", None)
            self.assertIn("100", call.args[1])

    def test_long_sql_rejected_without_writing(self):
        with tempfile.TemporaryDirectory() as d:
            self._assert_rejected(d, "big", "x" * (app.MAX_TEMPLATE_SQL_LENGTH + 1), None)

    def test_too_many_templates_rejected_without_writing(self):
        with tempfile.TemporaryDirectory() as d:
            data = {f"t{i}": {"query": "select 1"} for i in range(app.MAX_TEMPLATE_COUNT)}
            before = json.dumps(data)
            with open(_templates_path(d), "w", encoding="utf-8") as f:
                f.write(before)
            self._assert_rejected(d, "one_more", "select 2", before)

    def test_limits_themselves_are_allowed(self):
        with tempfile.TemporaryDirectory() as d:
            data = {f"t{i}": {"query": "select 1"} for i in range(app.MAX_TEMPLATE_COUNT)}
            with open(_templates_path(d), "w", encoding="utf-8") as f:
                json.dump(data, f)
            gui = _make_template_gui(d)
            with mock.patch.object(app, "messagebox"):
                # overwrite an existing name: count stays at the limit
                self.assertTrue(gui._store_query_template("t0", "select 9"))
        with tempfile.TemporaryDirectory() as d:
            gui = _make_template_gui(d)
            with mock.patch.object(app, "messagebox"):
                self.assertTrue(gui._store_query_template("n" * 100, "select 1"))
            with open(_templates_path(d), encoding="utf-8") as f:
                saved, error = app.validate_query_templates(json.load(f))
            self.assertIsNone(error)
            self.assertIn("n" * 100, saved)

    def test_saved_file_always_loads_again(self):
        with tempfile.TemporaryDirectory() as d:
            gui = _make_template_gui(d)
            with mock.patch.object(app, "messagebox"):
                gui._store_query_template("n" * 101, "select 1")
                self.assertTrue(gui._store_query_template("ok", "select 1"))
            with open(_templates_path(d), encoding="utf-8") as f:
                saved, error = app.validate_query_templates(json.load(f))
            self.assertIsNone(error)
            self.assertEqual(set(saved), {"ok"})


if __name__ == "__main__":
    unittest.main()
