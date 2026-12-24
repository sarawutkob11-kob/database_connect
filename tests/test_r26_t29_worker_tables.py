"""Round 26 T29 (QA): Tables worker -> Execution Logs edge cases.

List-all mode: per-database errors with a password holding @ : / # % are masked
in results_text, the run log and logging; no traceback text in results_text or
the run log; SQL Server list lines arrive in order, once, before the success
callback; the worker prints nothing and never touches results_text itself.
"""

from __future__ import annotations

import os
import sys
import tempfile
import unittest
from typing import Any, Dict, List
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import database_connect_gui as app  # noqa: E402
import test_r11_connection_target_snapshot as r11  # noqa: E402
import test_r26_u1_redaction as red  # noqa: E402
import test_run_engine as tre  # noqa: E402


def _run_tables(tmp: str, db_type: str, db_names: List[str], conn_str_error: str = "") -> Dict[str, Any]:
    stub = r11.make_stub(dict(r11.UAT_SCREEN, db_password="screen-pw-xx"))
    stub.results_text = tre._Text()
    path = red.wire_run_log(stub, tmp)
    red.after_with_args(stub)
    events: List[str] = []
    stub.on_list_tables_success = mock.Mock(
        side_effect=lambda *a, **k: events.append("".join(stub.results_text.inserted))
    )
    engine = mock.MagicMock(name="engine")
    conn = engine.connect.return_value.__enter__.return_value
    conn.execute.return_value = [(n,) for n in db_names]
    info = app.ConnectionInfo(
        profile="P1", db_type=db_type, user="app", host="uat-db", port="1", database=""
    )
    stub._replace_engine(engine, info, password=red.PW)
    if conn_str_error:
        stub.get_connection_string = mock.Mock(side_effect=RuntimeError(conn_str_error))
    else:
        stub.get_connection_string = mock.Mock(return_value="cs")
    stub.get_connect_args = mock.Mock(return_value={})
    threads: List[Any] = []

    def make_thread(target, args=(), daemon=None):
        thread = r11._Thread(target, args, daemon)
        threads.append(thread)
        return thread

    inspector = mock.Mock()
    inspector.get_schema_names.return_value = []
    sinks = red.Sinks()
    with sinks.capture():
        with mock.patch.object(app.threading, "Thread", side_effect=make_thread), mock.patch.object(
            app, "messagebox"
        ):
            stub.list_tables()
        before_worker = list(stub.results_text.inserted)
        with mock.patch.object(app, "inspect", return_value=inspector), mock.patch.object(
            app, "create_engine", return_value=mock.MagicMock()
        ):
            threads[0].run()
        direct = list(stub.results_text.inserted)[len(before_worker) :]
        with mock.patch.object(app, "messagebox"):
            red.run_after(stub)
    return {
        "stub": stub,
        "sinks": sinks,
        "direct": direct,
        "inserted": list(stub.results_text.inserted),
        "run_log": red.read_log(path),
        "events": events,
    }


class ListAllErrorsTests(unittest.TestCase):
    def test_per_database_error_masked_in_all_sinks_and_no_traceback_shown(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = _run_tables(tmp, "PostgreSQL", ["d1"], conn_str_error=red.ERR_FULL)
            shown = "".join(out["inserted"])
            self.assertIn("ERROR accessing database d1", shown)
            self.assertIn("ERROR accessing database d1", out["run_log"])
            texts = [*out["inserted"], out["run_log"], *out["sinks"].all_text()]
            self.assertEqual(red.leaks_in(texts), [])
            for text in (shown, out["run_log"]):
                self.assertNotIn("Traceback (most recent call last)", text)
            # the traceback is kept in logging, masked
            logged = "\n".join(out["sinks"].logs)
            self.assertIn("Traceback (most recent call last)", logged)
            # T33: screen + run log hold type + code only
            self.assertIn("ERROR accessing database d1: RuntimeError", shown)
            self.assertIn("ERROR accessing database d1: RuntimeError", out["run_log"])
            self.assertEqual(out["sinks"].prints, [])
            self.assertEqual(out["direct"], [], "worker wrote to results_text directly")
            out["stub"].on_list_tables_success.assert_called_once()

    def test_per_database_error_line_not_doubled(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = _run_tables(tmp, "PostgreSQL", ["d1"], conn_str_error=red.ERR_FULL)
            lines = [t for t in out["inserted"] if "ERROR accessing database d1" in t]
            self.assertEqual(len(lines), 1)
            self.assertEqual(out["run_log"].count("ERROR accessing database d1"), 1)


class SqlServerListAllTests(unittest.TestCase):
    def test_database_list_lines_in_order_once_before_success(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = _run_tables(tmp, "Microsoft SQL Server", ["db1", "db2"])
            self.assertEqual(out["direct"], [], "worker wrote to results_text directly")
            self.assertEqual(out["sinks"].prints, [])
            inserted = out["inserted"]
            sep = app.SEPARATOR_LINE
            joined = "".join(inserted)
            head = f"\n{sep}\nSQL Server - Found 2 databases:\n  - db1\n  - db2\n{sep}\n\n"
            self.assertIn(head, joined)
            self.assertEqual(joined.count(head), 1)
            self.assertLess(joined.index(head), joined.index("Processing database: db1"))
            self.assertEqual(joined.count("SQL Server - Found 2 databases:"), 1)
            self.assertEqual(joined.count("Processing database: db1"), 1)
            self.assertEqual(joined.count("Processing database: db2"), 1)
            self.assertLess(joined.index("Processing database: db1"), joined.index("Processing database: db2"))
            self.assertEqual(joined.count("Connecting to db1"), 1)
            # the success callback ran after every progress line was inserted
            self.assertEqual(len(out["events"]), 1)
            self.assertIn("Completed db2", out["events"][0])
            self.assertEqual(out["events"][0], joined)
            # run log holds each line once too
            self.assertEqual(out["run_log"].count("SQL Server - Found 2 databases:"), 1)
            self.assertEqual(red.leaks_in([joined, out["run_log"], *out["sinks"].all_text()]), [])


if __name__ == "__main__":
    unittest.main()
