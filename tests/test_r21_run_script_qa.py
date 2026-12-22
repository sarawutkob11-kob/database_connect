"""R21-T6 / R21-T7 QA: extra coverage for Script Groups "▶ Run Script".

Adds what tests/test_r21_run_script.py does not cover:
- _error_log_summary with pyodbc / pymysql style errors (code in args),
  multi-line SQL in the error text, a broken __str__ (D2-sub, AC-19)
- run log with multi-line SQL (success and error) and pyodbc-style errors
- double press / busy (real _is_busy), and a selection or Script edit after
  the press does not change the SQL that runs (AC-16)
- window: enable/disable on selection change and busy, Run Group unchanged,
  selecting a Script never starts a run (AC-13, AC-14, AC-16, D8)

No database and no credentials: __new__ stubs, fake engine, fake drivers,
run log in a TemporaryDirectory, APP_DIR in a TemporaryDirectory.
"""

import os
import sys
import tempfile
import threading
import unittest
from unittest import mock

import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import database_connect_gui as app  # noqa: E402
import test_run_engine as tre  # noqa: E402
from test_r21_run_script import (  # noqa: E402
    PW,
    SEL_SQL,
    OTHER_SQL,
    _SyncThread,
    executed_sql,
    logged,
    make_group,
    make_stub,
    run_script,
)
from test_r7_script_groups_dialog_rollback import _DialogCase  # noqa: E402

GUI = app.DatabaseConnectorGUI

MULTI_SQL = "SELECT a,\n       b\n  FROM FAKE_MULTI\n WHERE c = 'x'\n ORDER BY a"
LEAKS = ("SELECT", "FAKE_", "WHERE", "ORDER BY", "Invalid object", "doesn't exist", PW)


class _PyodbcError(Exception):
    """pyodbc style: args = (SQLSTATE, message); no code attribute."""


class _PymysqlError(Exception):
    """pymysql style: args = (errno, message)."""


class _SAError(Exception):
    """SQLAlchemy style wrapper (driver error in .orig)."""


def pyodbc_error():
    return _PyodbcError(
        "42S02",
        "[42S02] [Microsoft][ODBC Driver 17 for SQL Server][SQL Server]"
        "Invalid object name 'FAKE_T'. (208) (SQLExecDirectW)",
    )


# ================================================================ D2-sub unit
class ErrorLogSummaryExtraTests(unittest.TestCase):

    def assert_no_leak(self, summary):
        for leak in LEAKS:
            self.assertNotIn(leak, summary)
        self.assertNotIn("\n", summary)

    def test_pyodbc_sqlstate_in_args(self):
        summary = app._error_log_summary(pyodbc_error())
        # type + a code, or type + code=- ; never the message
        self.assertIn(summary, ("_PyodbcError 42S02", "_PyodbcError code=-"))
        self.assert_no_leak(summary)

    def test_sqlalchemy_wrapping_pyodbc(self):
        outer = _SAError(
            "(pyodbc.ProgrammingError) ('42S02', \"[42S02] Invalid object name 'FAKE_T'.\")\n"
            "[SQL: SELECT * FROM FAKE_T]"
        )
        outer.orig = pyodbc_error()
        summary = app._error_log_summary(outer)
        self.assertTrue(summary.startswith("_SAError "), summary)
        self.assert_no_leak(summary)

    def test_pymysql_errno_in_args(self):
        summary = app._error_log_summary(_PymysqlError(1146, "Table 'db.FAKE_T' doesn't exist"))
        self.assertTrue(summary.startswith("_PymysqlError "), summary)
        self.assert_no_leak(summary)

    def test_numeric_code_attribute(self):
        exc = Exception("Table 'db.FAKE_T' doesn't exist")
        exc.code = 1146
        self.assertEqual(app._error_log_summary(exc), "Exception 1146")

    def test_bool_code_attribute_ignored(self):
        exc = Exception("boom SELECT 1")
        exc.code = True
        self.assertEqual(app._error_log_summary(exc), "Exception code=-")

    def test_multiline_sql_in_message(self):
        exc = RuntimeError("ORA-00942: table or view does not exist\n" + MULTI_SQL)
        summary = app._error_log_summary(exc)
        self.assertEqual(summary, "RuntimeError ORA-00942")
        self.assert_no_leak(summary)

    def test_multiline_sql_without_code(self):
        summary = app._error_log_summary(ValueError("syntax error near\n" + MULTI_SQL))
        self.assertEqual(summary, "ValueError code=-")

    def test_broken_str_does_not_raise(self):
        class Weird(Exception):
            def __str__(self):
                raise RuntimeError("cannot render")

        self.assertEqual(app._error_log_summary(Weird()), "Weird code=-")

    def test_password_fragment_never_returned(self):  # AC-19: no credentials
        # a password shaped like a code ('Fake-PW-2121') in a driver message
        summary = app._error_log_summary(RuntimeError(f"login failed for {PW}"))
        self.assertEqual(summary, "RuntimeError code=-")
        self.assertNotIn("PW-2121", summary)

    def test_sql_literal_never_returned(self):  # D2-sub: no other part of the message
        exc = ValueError("invalid number in: SELECT * FROM T WHERE ref = 'INV-20241'")
        summary = app._error_log_summary(exc)
        self.assertEqual(summary, "ValueError code=-")
        self.assertNotIn("INV-20241", summary)

    def test_first_code_is_used(self):
        exc = RuntimeError("ORA-06550: line 1\nORA-00942: table or view does not exist")
        self.assertEqual(app._error_log_summary(exc), "RuntimeError ORA-06550")


class ErrorCodeBoundaryTests(unittest.TestCase):
    """T7 fix round 1: only real driver codes, with token boundaries."""

    def summary(self, text, exc_type=RuntimeError):
        return app._error_log_summary(exc_type(text))

    def test_not_a_code(self):
        cases = {
            "prefix glued": "failed X-ORA-01234 SELECT 1",
            "too short": "ORA-1 SELECT 1",
            "too long": "ORA-009421 SELECT 1",
            "lowercase": "ora-00942: table or view does not exist",
            "suffix glued": "ORA-00942_x SELECT 1",
            "suffix dash": "ORA-00942-1 SELECT 1",
            "letter before": "XORA-00942 SELECT 1",
            "unknown prefix": "INV-20241 PW-2121 ABC-12345",
        }
        for label, text in cases.items():
            with self.subTest(label):
                self.assertEqual(self.summary(text), "RuntimeError code=-")

    def test_code_next_to_punctuation(self):
        cases = {
            "(ORA-00942)": "ORA-00942",
            "ORA-00942: table or view does not exist": "ORA-00942",
            "error [ORA-00942], see SQL": "ORA-00942",
            "'ORA-00942'": "ORA-00942",
            "line1\nORA-00942\nSELECT * FROM FAKE_T": "ORA-00942",
            "DPY-4011: the database or network closed the connection": "DPY-4011",
            "DPI-1080: connection was closed by ORA-03113": "DPI-1080",
            "PLS-00201: identifier must be declared": "PLS-00201",
            "TNS-12541: no listener": "TNS-12541",
            "SP2-0734: unknown command": "SP2-0734",
        }
        for text, code in cases.items():
            with self.subTest(text):
                self.assertEqual(self.summary(text), f"RuntimeError {code}")

    def test_password_redacted_then_real_code_kept(self):
        for text in (
            "password=ORA-11111 ORA-01017: invalid username/password; logon denied",
            "PWD=Fake-PW-2121;UID=u ORA-01017: invalid username/password",
            "oracle+oracledb://u:Fake-PW-2121@fake-host:1521/SVC ORA-01017",
        ):
            with self.subTest(text):
                summary = self.summary(text)
                self.assertEqual(summary, "RuntimeError ORA-01017")
                self.assertNotIn("11111", summary)
                self.assertNotIn("PW-2121", summary)

    def test_attribute_code_still_used(self):
        exc = Exception("Invalid object name SELECT * FROM FAKE_T")
        exc.sqlstate = "42S02"
        self.assertEqual(app._error_log_summary(exc), "Exception 42S02")
        exc2 = Exception("boom")
        exc2.code = "PW-2121"  # code-shaped but not a known prefix
        self.assertEqual(app._error_log_summary(exc2), "Exception code=-")


# ============================================================= run log (AC-19)
class RunLogExtraTests(unittest.TestCase):

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)

    def make_logging_stub(self):
        stub = make_stub()
        del stub.update_job_status
        del stub._start_stoppable_run
        del stub._start_job_result_report
        del stub._finish_job_result_report
        stub._stop_event = threading.Event()
        stub._log_dir = self._tmp.name
        stub._log_buffer = ""
        stub._log_lock = threading.Lock()
        stub.show_table_popup = mock.Mock()
        GUI._install_run_log_hook(stub)
        return stub

    def run_log(self, stub):
        path = stub._run_log_path()
        self.assertEqual(os.path.dirname(path), self._tmp.name)
        if not os.path.exists(path):
            return ""
        with open(path, encoding="utf-8") as handle:
            return handle.read()

    def assert_clean(self, text):
        self.assertNotIn("SQL         :", text)
        for leak in LEAKS:
            self.assertNotIn(leak, text)

    def test_multiline_sql_success(self):
        stub = self.make_logging_stub()
        run_script(stub, make_group(MULTI_SQL))
        self.assertEqual(executed_sql(stub), [MULTI_SQL])
        text = self.run_log(stub)
        self.assertIn("Status      : Success", text)
        self.assert_clean(text)
        for line in MULTI_SQL.splitlines():
            if len(line.strip()) > 3:  # skip 1-char fragments such as 'b'
                self.assertNotIn(line.strip(), text)

    def test_multiline_sql_in_driver_error(self):
        stub = self.make_logging_stub()
        stub.read_sql_dataframe.side_effect = RuntimeError(
            f"ORA-00942: table or view does not exist\n{MULTI_SQL}\npassword={PW}"
        )
        run_script(stub, make_group(MULTI_SQL))
        text = self.run_log(stub)
        self.assertIn("Error       : RuntimeError ORA-00942", text)
        self.assert_clean(text)
        for line in MULTI_SQL.splitlines():
            if len(line.strip()) > 3:  # skip 1-char fragments such as 'b'
                self.assertNotIn(line.strip(), text)
        # the full (redacted) error is still on screen
        screen = logged(stub)
        self.assertIn("FROM FAKE_MULTI", screen)
        self.assertNotIn(PW, screen)
        self.assertEqual(stub._running_job_ids, set())

    def test_pyodbc_error_in_run_log(self):
        stub = self.make_logging_stub()
        stub.read_sql_dataframe.side_effect = pyodbc_error()
        run_script(stub)
        text = self.run_log(stub)
        self.assertIn("Status      : Fail", text)
        self.assertRegex(text, r"Error       : _PyodbcError (42S02|code=-)")
        self.assert_clean(text)
        self.assertIn("Invalid object name", logged(stub))

    def test_password_in_error_without_code(self):
        stub = self.make_logging_stub()
        stub.read_sql_dataframe.side_effect = RuntimeError(f"login failed for {PW}")
        run_script(stub)
        text = self.run_log(stub)
        self.assertIn("Error       : RuntimeError code=-", text)
        self.assert_clean(text)
        self.assertNotIn(PW, logged(stub))
        popup_error = stub.show_table_popup.call_args.args[0]["Error"][0]
        self.assertNotIn(PW, popup_error)

    def assert_worker_recovered(self, stub, text):
        self.assertEqual(stub._running_job_ids, set())
        for btn in (stub.execute_btn, stub.inspect_btn, stub.save_job_btn):
            self.assertEqual(btn.state, "normal")
        self.assertIn("Status      : Fail", text)
        self.assertIn("Error       : ", text)
        self.assert_clean(text)
        stub._clear_results_grid.assert_called_with("❌ picked failed — see Execution Logs")

    def test_worker_survives_exception_that_breaks_summary(self):  # AC-18 / AC-19
        class Broken(Exception):
            @property
            def orig(self):
                raise RuntimeError("orig blew up SELECT * FROM FAKE_T")

        stub = self.make_logging_stub()
        stub.read_sql_dataframe.side_effect = Broken(f"bad SQL SELECT * FROM FAKE_T {PW}")
        run_script(stub)
        text = self.run_log(stub)
        self.assertIn("Error       : Broken code=-", text)
        self.assert_worker_recovered(stub, text)

    def test_worker_finishes_when_summary_raises(self):  # AC-18: robustness of the worker
        stub = self.make_logging_stub()
        stub.read_sql_dataframe.side_effect = RuntimeError("ORA-00942 SELECT * FROM FAKE_T")
        with mock.patch.object(app, "_error_log_summary", side_effect=RuntimeError("boom")):
            run_script(stub)
        text = self.run_log(stub)
        self.assert_worker_recovered(stub, text)

    def test_worker_finishes_when_driver_error_str_raises(self):  # AC-18 (real trigger)
        class Unprintable(Exception):
            def __str__(self):
                raise RuntimeError("cannot render SELECT * FROM FAKE_T")

        stub = self.make_logging_stub()
        stub.read_sql_dataframe.side_effect = Unprintable()
        run_script(stub)
        text = self.run_log(stub)
        self.assert_worker_recovered(stub, text)

    def test_run_password_shaped_like_code_masked_in_worker(self):
        stub = self.make_logging_stub()
        stub._connected_password_for = mock.Mock(return_value="ORA-12345")
        stub.read_sql_dataframe.side_effect = RuntimeError(
            "bad login ORA-12345 SELECT * FROM FAKE_T"
        )
        run_script(stub)
        text = self.run_log(stub)
        self.assertIn("Error       : RuntimeError code=-", text)
        self.assertNotIn("ORA-12345", text)
        self.assertNotIn("ORA-12345", logged(stub))
        self.assert_worker_recovered(stub, text)

    def test_blocked_runs_log_no_sql(self):
        for label, kwargs in (("busy", {"busy": True}), ("mismatch", {"connected": "P9"})):
            with self.subTest(label):
                stub = make_stub(**kwargs)
                stub._log_dir = self._tmp.name
                stub._log_buffer = ""
                stub._log_lock = threading.Lock()
                GUI._install_run_log_hook(stub)
                run_script(stub)
                self.assertEqual(executed_sql(stub), [])
                self.assert_clean(self.run_log(stub))


# ================================================================ busy (AC-16)
class BusyAndTargetTests(unittest.TestCase):

    def deferred_stub(self):
        stub = make_stub()
        del stub._is_busy  # the real one: _running_job_ids / query running
        self.threads = tre._ThreadCapture()
        return stub

    def press(self, stub, group, index=1):
        with mock.patch.object(app.threading, "Thread", self.threads), mock.patch.object(
            app, "messagebox"
        ):
            stub.run_group_script(group, index, "P1")

    def test_second_press_while_running_is_refused(self):
        stub = self.deferred_stub()
        group = make_group()
        self.press(stub, group)
        self.assertEqual(len(stub._running_job_ids), 1)
        self.assertTrue(stub._is_busy())

        self.press(stub, group)  # double click
        self.press(stub, group, 0)  # another Script while busy
        self.assertEqual(len(self.threads.targets), 1)
        self.assertEqual(logged(stub).count("⏳ Run Script:"), 2)

        self.threads.targets[0]()
        tre.run_after_calls(stub)
        self.assertEqual(executed_sql(stub), [SEL_SQL])
        self.assertEqual(stub._running_job_ids, set())
        self.assertFalse(stub._is_busy())

    def test_edit_after_press_does_not_change_running_sql(self):
        stub = self.deferred_stub()
        group = make_group()
        self.press(stub, group)
        group["scripts"][1]["query"] = "DELETE FROM FAKE_SELECTED"
        group["scripts"].reverse()
        self.threads.targets[0]()
        tre.run_after_calls(stub)
        self.assertEqual(executed_sql(stub), [SEL_SQL])
        for other in OTHER_SQL:
            self.assertNotIn(other, executed_sql(stub))

    def test_profile_not_switched_on_any_block(self):
        for kwargs, profile in (({"busy": True}, "P1"), ({}, "P2"), ({"connected": "P9"}, "P1")):
            with self.subTest(kwargs=kwargs, profile=profile):
                stub = make_stub(**kwargs)
                run_script(stub, profile=profile)
                self.assertEqual(stub.profile_combo.get(), "P1")
                self.assertEqual(executed_sql(stub), [])

    def test_success_then_second_run_allowed(self):
        stub = make_stub()
        del stub._is_busy
        _SyncThread.created = 0
        run_script(stub)
        run_script(stub)
        self.assertEqual(executed_sql(stub), [SEL_SQL, SEL_SQL])
        self.assertEqual(_SyncThread.created, 2)


# ===================================================================== window
class RunScriptWindowExtraTests(_DialogCase):

    RUN_SCRIPT = "▶  Run Script"
    RUN_GROUP = "▶  Run Group"

    def is_disabled(self, text):
        return "disabled" in self.button(text).state()

    def test_selecting_a_script_never_runs(self):  # AC-13
        self.gui.run_job = mock.Mock()
        self.gui.run_selected_job = mock.Mock()
        self.gui.engine = mock.Mock(name="fake_engine")
        for group, index in (("Alpha", 0), ("Beta", 0), ("Beta", 1), ("Beta", 2)):
            self.select(group, index)
        self.root.update()
        self.gui.run_job.assert_not_called()
        self.gui.run_selected_job.assert_not_called()
        self.assertFalse(getattr(self.gui, "_running_job_ids", set()))

    def test_disabled_without_script_selection(self):
        self.select("Beta", 1)
        self.assertFalse(self.is_disabled(self.RUN_SCRIPT))
        self.scripts_box.selection_clear(0, app.tk.END)
        self.gui._apply_run_lock(False)  # idle state follows the selection
        self.assertTrue(self.is_disabled(self.RUN_SCRIPT))
        self.assertFalse(self.is_disabled(self.RUN_GROUP))  # group still has scripts

    def test_selection_change_while_busy_keeps_disabled(self):
        self.select("Beta", 1)
        self.gui._is_busy = mock.Mock(return_value=True)
        self.gui._apply_run_lock(True)
        self.select_group("Alpha")  # refresh_scripts -> update_buttons
        self.assertTrue(self.is_disabled(self.RUN_SCRIPT))
        self.assertTrue(self.is_disabled(self.RUN_GROUP))
        self.select_group("Beta")
        self.assertTrue(self.is_disabled(self.RUN_SCRIPT))

        self.gui._is_busy = mock.Mock(return_value=False)
        self.gui._apply_run_lock(False)
        self.assertFalse(self.is_disabled(self.RUN_SCRIPT))

    def test_group_without_scripts_disables_both(self):
        self.select("Beta", 1)
        self.select_group("Gamma")
        self.assertTrue(self.is_disabled(self.RUN_SCRIPT))
        self.assertTrue(self.is_disabled(self.RUN_GROUP))

    def test_run_group_unchanged(self):  # regression: Run Group runs every Script
        self.gui.engine = mock.Mock(name="fake_engine")
        self.gui.run_selected_job = mock.Mock()
        self.gui.run_group_script = mock.Mock()
        self.select("Beta", 1)
        self.press(self.RUN_GROUP)
        self.gui.run_group_script.assert_not_called()
        self.gui.run_selected_job.assert_called_once()
        jobs = self.gui.run_selected_job.call_args.kwargs["jobs_override"]
        self.assertEqual([j["name"] for j in jobs], ["b1", "b2", "b3"])
        self.assertTrue(all(j["profile"] == "P1" for j in jobs))

    def test_press_run_script_reaches_run_job_once_with_selected(self):  # AC-12 via window
        self.gui.engine = mock.Mock(name="fake_engine")
        self.gui.run_job = mock.Mock()
        self.gui.run_selected_job = mock.Mock()
        self.select("Beta", 2)
        self.press(self.RUN_SCRIPT)
        self.gui.run_job.assert_called_once()
        job = self.gui.run_job.call_args.args[0]
        self.assertEqual((job["name"], job["query"], job["profile"]), ("b3", "SELECT 'b3'", "P1"))
        self.assertEqual(
            self.gui.run_job.call_args.kwargs, {"log_sql": False, "action": "Run Script"}
        )
        self.gui.run_selected_job.assert_not_called()

    def test_no_return_binding_on_dialog_class_or_toplevel(self):  # D8
        btn = self.button(self.RUN_SCRIPT)
        self.assertEqual(self.dialog.bind("<Return>"), "")
        self.assertEqual(self.dialog.bind("<KP_Enter>"), "")
        self.assertEqual(btn.bind("<KP_Enter>"), "")
        self.select("Beta", 0)
        self.assertIsNot(self.dialog.focus_get(), btn)


if __name__ == "__main__":
    unittest.main()
