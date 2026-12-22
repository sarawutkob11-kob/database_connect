"""R21-T6 / R21-T7: Script Groups "▶ Run Script" runs only the selected Script.

T6: AC-12, AC-14, AC-15, AC-16, AC-17, AC-18, AC-21 (D1, D8).
T7: AC-18, AC-19 (D2 option a, D2-sub): the run log of Run Script has no SQL
text, no password and only the error type + code.

No database and no credentials: the GUI is a DatabaseConnectorGUI.__new__ stub
(make_stub of tests/test_run_engine.py) with a fake engine, fake
read_sql_dataframe / _execute_modification and a synchronous Thread. The run
log goes to a TemporaryDirectory. The window test uses the real Script Groups
dialog on a withdrawn Tk root with APP_DIR in a temporary directory (the
harness of test_r7_script_groups_dialog_rollback) and is skipped without Tk.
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
from test_r7_script_groups_dialog_rollback import _DialogCase  # noqa: E402

GUI = app.DatabaseConnectorGUI

PW = "Fake-PW-2121"
SEL_SQL = "SELECT * FROM FAKE_SELECTED"
OTHER_SQL = ("SELECT * FROM FAKE_OTHER_A", "SELECT * FROM FAKE_OTHER_B")
DML_SQL = "UPDATE FAKE_T SET a = 1"
ORA_TEXT = "ORA-00942: table or view does not exist: SELECT * FROM FAKE_T"


def make_group(selected_sql=SEL_SQL):
    """A group with 3 scripts; index 1 is the one the user selected."""
    return {
        "name": "G",
        "profile": "P1",
        "scripts": [
            {"name": "other a", "query": OTHER_SQL[0]},
            {"name": "picked", "query": selected_sql},
            {"name": "other b", "query": OTHER_SQL[1]},
        ],
    }


class _SyncThread:
    """threading.Thread stand-in: start() runs the target at once."""

    created = 0

    def __init__(self, target=None, daemon=None, **_kw):
        type(self).created += 1
        self._target = target

    def start(self):
        self._target()


def make_stub(selected="P1", connected="P1", engine=None, busy=False):
    engine = engine if engine is not None else mock.Mock(name="fake_engine")
    stub = tre.make_stub(engine)
    stub.profile_combo = tre._Entry(selected)
    stub._is_busy = mock.Mock(return_value=busy)
    info = app.ConnectionInfo(connected, "Oracle", "u", "fake-host", "1521", "SVC")
    stub.target = app.RunTarget(engine, info)
    stub._capture_run_target = mock.Mock(return_value=stub.target)
    stub._connected_password_for = mock.Mock(return_value=PW)
    stub.read_sql_dataframe = mock.Mock(return_value=pd.DataFrame({"a": [1]}))
    stub._execute_modification = mock.Mock(return_value=3)
    stub.root.after.side_effect = lambda _ms, fn: fn()
    return stub


def run_script(stub, group=None, index=1, profile="P1"):
    """Press Run Script for `group[index]`; returns the patched messagebox."""
    group = make_group() if group is None else group
    with mock.patch.object(app.threading, "Thread", _SyncThread), mock.patch.object(
        app, "messagebox"
    ) as messagebox:
        stub.run_group_script(group, index, profile)
    return messagebox


def executed_sql(stub):
    calls = stub.read_sql_dataframe.call_args_list + stub._execute_modification.call_args_list
    return [c.args[0] for c in calls]


def logged(stub):
    return "".join(str(v) for v in stub.results_text.inserted)


# ======================================================================== T6
class RunGroupScriptRouteTests(unittest.TestCase):
    """AC-12, AC-14, AC-21: one job, the selected Script only, via run_job."""

    def test_calls_run_job_once_with_selected_script(self):
        stub = make_stub()
        stub.run_job = mock.Mock()
        stub.run_selected_job = mock.Mock()
        stub.run_group = mock.Mock()
        group = make_group()
        before = [dict(s) for s in group["scripts"]]

        stub.run_group_script(group, 1, "P1")

        stub.run_job.assert_called_once()
        (job,), kwargs = stub.run_job.call_args
        self.assertEqual(kwargs, {"log_sql": False, "action": "Run Script"})
        self.assertEqual(job, {"name": "picked", "query": SEL_SQL, "profile": "P1"})
        self.assertIsNot(job, group["scripts"][1])  # a copy; the group is not changed
        self.assertEqual(group["scripts"], before)
        stub.run_selected_job.assert_not_called()
        stub.run_group.assert_not_called()
        for other in OTHER_SQL:
            self.assertNotIn(other, repr(stub.run_job.call_args))

    def test_real_run_job_executes_exactly_one_statement(self):
        stub = make_stub()
        stub.run_selected_job = mock.Mock()
        messagebox = run_script(stub)

        self.assertEqual(executed_sql(stub), [SEL_SQL])
        stub.run_selected_job.assert_not_called()
        stub._prepare_run_sql.assert_called_once()
        self.assertEqual(len(stub._prepare_run_sql.call_args.args[0]), 1)
        stub._start_stoppable_run.assert_called_once_with(target=stub.target)
        status = stub.update_job_status.call_args_list[-1]
        self.assertEqual(status.args[2], "success")
        self.assertFalse(status.kwargs["log_sql"])
        self.assertEqual(stub._running_job_ids, set())
        messagebox.showerror.assert_not_called()

    def test_modification_runs_once(self):
        stub = make_stub()
        run_script(stub, make_group(DML_SQL))
        self.assertEqual(executed_sql(stub), [DML_SQL])
        stub.read_sql_dataframe.assert_not_called()

    def test_profile_is_the_window_profile(self):
        stub = make_stub()
        stub.run_job = mock.Mock()
        group = make_group()
        group["scripts"][1]["profile"] = "OLD"
        stub.run_group_script(group, 1, "P1")
        self.assertEqual(stub.run_job.call_args.args[0]["profile"], "P1")


class InvalidSelectionTests(unittest.TestCase):
    """AC-18: no group / bad index -> nothing happens."""

    def test_no_op_cases(self):
        good = make_group()
        cases = {
            "no group": (None, 1),
            "no index": (good, None),
            "negative": (good, -1),
            "past end": (good, 3),
            "bool index": (good, True),
            "str index": (good, "1"),
            "no scripts key": ({"name": "G"}, 0),
            "empty scripts": ({"name": "G", "scripts": []}, 0),
            "scripts not list": ({"name": "G", "scripts": "x"}, 0),
            "script not dict": ({"name": "G", "scripts": ["SELECT 1"]}, 0),
        }
        for label, (group, index) in cases.items():
            with self.subTest(label):
                stub = make_stub()
                stub.run_job = mock.Mock()
                stub.run_selected_job = mock.Mock()
                stub.run_group_script(group, index, "P1")
                stub.run_job.assert_not_called()
                stub.run_selected_job.assert_not_called()


class ConfirmationTests(unittest.TestCase):
    """AC-17 / AC-18: non-SELECT confirmation unchanged; Cancel -> no run."""

    def test_confirm_gets_one_statement_and_cancel_runs_nothing(self):
        stub = make_stub()
        stub._confirm_data_change = mock.Mock(return_value=False)
        _SyncThread.created = 0
        run_script(stub, make_group(DML_SQL))

        stub._confirm_data_change.assert_called_once()
        jobs = stub._confirm_data_change.call_args.args[0]
        self.assertEqual(jobs, [{"name": "picked", "query": DML_SQL}])
        self.assertEqual(executed_sql(stub), [])
        self.assertEqual(stub._running_job_ids, set())
        stub._start_stoppable_run.assert_not_called()
        self.assertEqual(_SyncThread.created, 0)

    def test_real_confirm_is_asked_for_non_select(self):
        stub = make_stub()
        del stub._confirm_data_change  # the real one
        stub._confirm_destination = mock.Mock(return_value=("P1", "Oracle · fake-host / SVC"))
        with mock.patch.object(app, "ui_dialog", return_value=False) as dialog:
            run_script(stub, make_group(DML_SQL))
        dialog.assert_called_once()
        self.assertIn("Confirm Data Change", dialog.call_args.args)
        self.assertEqual(executed_sql(stub), [])


class PrerequisiteTests(unittest.TestCase):
    """AC-15 / AC-16 / AC-18: blocked runs do nothing and never switch Profile."""

    def _assert_not_run(self, stub):
        self.assertEqual(executed_sql(stub), [])
        self.assertEqual(stub._running_job_ids, set())
        stub._start_stoppable_run.assert_not_called()
        self.assertEqual(stub.profile_combo.get(), "P1")

    def test_busy_is_refused_with_run_script_label(self):
        stub = make_stub(busy=True)
        run_script(stub)
        self._assert_not_run(stub)
        self.assertIn("⏳ Run Script:", logged(stub))
        self.assertNotIn("Run Job", logged(stub))

    def test_script_profile_not_selected_profile(self):
        stub = make_stub(selected="P1")
        run_script(stub, profile="P2")  # the window still shows P2's groups
        self._assert_not_run(stub)
        self.assertIn("⛔ Run Script ไม่ได้เริ่มงาน: Job Profile คือ 'P2'", logged(stub))
        stub._capture_run_target.assert_not_called()

    def test_selected_profile_not_connected_profile(self):
        stub = make_stub(selected="P1", connected="P9")
        run_script(stub)
        self._assert_not_run(stub)
        self.assertIn("⛔ Run Script ไม่ได้เริ่มงาน: Profile ที่เลือกคือ 'P1'", logged(stub))

    def test_no_engine(self):
        stub = make_stub()
        stub.engine = None
        messagebox = run_script(stub)
        self._assert_not_run(stub)
        messagebox.showerror.assert_called_once()

    def test_worker_error_clears_busy_and_buttons(self):
        stub = make_stub()
        stub.read_sql_dataframe.side_effect = RuntimeError(ORA_TEXT)
        run_script(stub)
        self.assertEqual(stub._running_job_ids, set())
        for btn in (stub.execute_btn, stub.inspect_btn, stub.save_job_btn):
            self.assertEqual(btn.state, "normal")
        status = stub.update_job_status.call_args_list[-1]
        self.assertEqual(status.args[2], "error")
        self.assertEqual(status.kwargs["error_log"], "RuntimeError ORA-00942")
        stub._clear_results_grid.assert_called_with("❌ picked failed — see Execution Logs")


class SavedJobsLabelTests(unittest.TestCase):
    """D8: Saved Jobs keep the "Run Job" label."""

    def test_saved_job_busy_and_mismatch_still_say_run_job(self):
        stub = make_stub(busy=True)
        with mock.patch.object(app, "messagebox"):
            stub.run_job({"name": "j", "query": SEL_SQL, "profile": "P1"})
        self.assertIn("⏳ Run Job:", logged(stub))

        stub = make_stub()
        with mock.patch.object(app, "messagebox"):
            stub.run_job({"name": "j", "query": SEL_SQL, "profile": "P2"})
        self.assertIn("⛔ Run Job ไม่ได้เริ่มงาน", logged(stub))

    def test_saved_job_defaults_log_sql(self):
        stub = make_stub()
        with mock.patch.object(app.threading, "Thread", _SyncThread), mock.patch.object(
            app, "messagebox"
        ):
            stub.run_job({"name": "j", "query": SEL_SQL, "profile": "P1"})
        self.assertTrue(stub.update_job_status.call_args_list[-1].kwargs["log_sql"])
        self.assertIsNone(stub.update_job_status.call_args_list[-1].kwargs["error_log"])


# ======================================================================== T7
class ErrorLogSummaryTests(unittest.TestCase):
    """D2-sub: exception type + error code only."""

    def test_code_from_message(self):
        self.assertEqual(app._error_log_summary(RuntimeError(ORA_TEXT)), "RuntimeError ORA-00942")

    def test_no_code(self):
        summary = app._error_log_summary(ValueError("no such table: SELECT * FROM FAKE_T"))
        self.assertEqual(summary, "ValueError code=-")

    def test_sqlalchemy_style_orig(self):
        class DatabaseError(Exception):
            pass

        outer = DatabaseError(f"(oracledb.DatabaseError) {ORA_TEXT}\n[SQL: SELECT 1]")
        outer.orig = Exception(ORA_TEXT)
        outer.code = "4xp6"  # SQLAlchemy link code, not a driver code
        self.assertEqual(app._error_log_summary(outer), "DatabaseError ORA-00942")

    def test_code_from_driver_attributes(self):
        pg = Exception("relation does not exist SELECT * FROM FAKE_T")
        pg.pgcode = "42P01"
        self.assertEqual(app._error_log_summary(pg), "Exception 42P01")

        class _OraError:  # python-oracledb keeps an _Error object in args[0]
            full_code = "DPY-4011"
            message = "connection was closed: SELECT * FROM FAKE_T"

        class DatabaseError(Exception):
            def __str__(self):
                return "no code in this text"

        self.assertEqual(
            app._error_log_summary(DatabaseError(_OraError())), "DatabaseError DPY-4011"
        )

    def test_attribute_with_message_text_is_ignored(self):
        exc = Exception("boom")
        exc.code = "SELECT * FROM FAKE_T"
        self.assertEqual(app._error_log_summary(exc), "Exception code=-")

    def test_run_password_shaped_like_a_code_is_masked(self):
        code_pw = "ORA-12345"
        alone = RuntimeError(f"login failed for {code_pw}")
        self.assertEqual(app._error_log_summary(alone, code_pw), "RuntimeError code=-")
        both = RuntimeError(f"login failed for {code_pw}; ORA-01017: invalid username/password")
        self.assertEqual(app._error_log_summary(both, code_pw), "RuntimeError ORA-01017")
        attr = Exception("no code here")
        attr.full_code = code_pw
        self.assertEqual(app._error_log_summary(attr, code_pw), "Exception code=-")

    def test_never_raises(self):
        class Broken(Exception):
            def __str__(self):
                raise RuntimeError("str failed")

            def __getattribute__(self, name):
                if name in ("orig", "args", "full_code", "pgcode", "sqlstate", "code"):
                    raise RuntimeError("attribute failed")
                return super().__getattribute__(name)

        self.assertEqual(app._error_log_summary(Broken()), "Broken code=-")
        with mock.patch.object(app, "_error_code_attr", side_effect=RuntimeError("boom")):
            self.assertEqual(app._error_log_summary(ValueError("x")), "ValueError code=-")

    def test_never_returns_other_text(self):
        for exc in (
            RuntimeError(ORA_TEXT),
            KeyError("SELECT secret FROM FAKE_T"),
            Exception(f"password={PW} SELECT 1"),
        ):
            with self.subTest(repr(exc)):
                summary = app._error_log_summary(exc)
                for leak in ("SELECT", "FAKE_T", PW, "table or view"):
                    self.assertNotIn(leak, summary)


class RunLogTests(unittest.TestCase):
    """AC-19: real update_job_status + real run log in a temporary folder."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)

    def make_logging_stub(self):
        stub = make_stub()
        del stub.update_job_status  # the real one
        del stub._start_stoppable_run
        del stub._start_job_result_report
        del stub._finish_job_result_report
        stub._stop_event = threading.Event()
        stub._log_dir = self._tmp.name
        stub._log_buffer = ""
        stub._log_lock = threading.Lock()
        stub.show_table_popup = mock.Mock()
        GUI._install_run_log_hook(stub)  # Execution Logs -> run log, like the app
        return stub

    def run_log(self, stub):
        path = stub._run_log_path()
        self.assertEqual(os.path.dirname(path), self._tmp.name)
        if not os.path.exists(path):
            return ""
        with open(path, encoding="utf-8") as handle:
            return handle.read()

    def assert_clean(self, text, sql):
        self.assertNotIn(PW, text)
        self.assertNotIn("SQL         :", text)
        self.assertNotIn(sql, text)
        self.assertNotIn("FAKE_", text)

    def test_success_log_has_no_sql(self):
        stub = self.make_logging_stub()
        run_script(stub)
        text = self.run_log(stub)
        self.assertIn("===== RUN  profile=P1", text)
        self.assertIn("Status      : Success", text)
        self.assertIn("Job Name    : picked", text)
        self.assert_clean(text, SEL_SQL)

    def test_error_log_has_type_and_code_only(self):
        stub = self.make_logging_stub()
        stub.read_sql_dataframe.side_effect = RuntimeError(f"{ORA_TEXT} pwd={PW}")
        run_script(stub)
        text = self.run_log(stub)
        self.assertIn("Status      : Fail", text)
        self.assertIn("Error       : RuntimeError ORA-00942", text)
        self.assert_clean(text, SEL_SQL)
        self.assertNotIn("table or view does not exist", text)
        # Execution Logs (screen) and the popup still show the full error
        screen = logged(stub)
        self.assertIn(f"Error       : {ORA_TEXT}", screen)
        self.assertNotIn(PW, screen)
        popup_data = stub.show_table_popup.call_args.args[0]
        self.assertIn("SELECT * FROM FAKE_T", popup_data["Error"][0])

    def test_run_password_shaped_like_a_code_not_logged(self):
        stub = self.make_logging_stub()
        stub._connected_password_for = mock.Mock(return_value="ORA-12345")
        stub.read_sql_dataframe.side_effect = RuntimeError("login failed for ORA-12345")
        run_script(stub)
        text = self.run_log(stub)
        self.assertIn("Error       : RuntimeError code=-", text)
        self.assertNotIn("ORA-12345", text)
        self.assertNotIn("ORA-12345", logged(stub))

    def test_exception_with_failing_attributes_still_finishes(self):
        class Broken(Exception):
            @property
            def orig(self):
                raise RuntimeError("attribute failed")

        stub = self.make_logging_stub()
        stub.read_sql_dataframe.side_effect = Broken(f"{ORA_TEXT}")
        run_script(stub)
        self.assertEqual(stub._running_job_ids, set())
        for btn in (stub.execute_btn, stub.inspect_btn, stub.save_job_btn):
            self.assertEqual(btn.state, "normal")
        text = self.run_log(stub)
        self.assertIn("Error       : Broken code=-", text)
        self.assertNotIn("FAKE_T", text)

    def test_cancelled_confirm_logs_nothing(self):
        stub = self.make_logging_stub()
        stub._confirm_data_change = mock.Mock(return_value=False)
        run_script(stub, make_group(DML_SQL))
        self.assertEqual(self.run_log(stub), "")

    def test_saved_job_still_logs_sql_and_full_error(self):  # regression (Saved Jobs)
        stub = self.make_logging_stub()
        job = {"name": "j", "query": SEL_SQL, "profile": "P1"}
        with mock.patch.object(app.threading, "Thread", _SyncThread), mock.patch.object(
            app, "messagebox"
        ):
            stub.run_job(job)
            stub.read_sql_dataframe.side_effect = RuntimeError(ORA_TEXT)
            stub.run_job(job)
        text = self.run_log(stub)
        self.assertIn(f"SQL         : {SEL_SQL}", text)
        self.assertIn(f"Error       : {ORA_TEXT}", text)

    def test_run_all_status_still_logs_sql_and_full_error(self):  # regression (Run Group)
        stub = self.make_logging_stub()
        job = {"name": "g1", "query": SEL_SQL}
        stub.update_job_status(1, job, "error", error=ORA_TEXT, show_popup=False)
        stub.update_job_status(1, job, "success", pd.DataFrame({"a": [1]}), show_popup=False)
        text = self.run_log(stub)
        self.assertEqual(text.count(f"SQL         : {SEL_SQL}"), 2)
        self.assertIn(f"Error       : {ORA_TEXT}", text)


# ==================================================================== window
class RunScriptButtonTests(_DialogCase):
    """D8 + AC-16 in the real Script Groups window."""

    RUN_SCRIPT = "▶  Run Script"
    RUN_GROUP = "▶  Run Group"

    def test_button_left_of_run_group_not_default_no_focus(self):
        script_btn = self.button(self.RUN_SCRIPT)
        group_btn = self.button(self.RUN_GROUP)
        self.assertIs(script_btn.master, group_btn.master)
        order = script_btn.master.pack_slaves()
        self.assertLess(order.index(script_btn), order.index(group_btn))
        self.assertEqual(script_btn.cget("style"), group_btn.cget("style"))
        self.assertIn(str(script_btn.cget("takefocus")), ("0", "False"))
        self.assertNotEqual(str(script_btn.cget("default")), "active")
        self.assertEqual(script_btn.bind("<Return>"), "")
        self.assertEqual(self.dialog.bind("<Return>"), "")
        self.select("Beta", 1)
        self.assertIsNot(self.dialog.focus_get(), script_btn)

    def test_enabled_only_with_script_selected_and_not_busy(self):
        self.select("Gamma", None)  # group without scripts
        self.assertIn("disabled", self.button(self.RUN_SCRIPT).state())
        self.select("Beta", 2)
        self.assertNotIn("disabled", self.button(self.RUN_SCRIPT).state())
        self.gui._apply_run_lock(True)
        self.assertIn("disabled", self.button(self.RUN_SCRIPT).state())
        self.gui._apply_run_lock(False)
        self.assertNotIn("disabled", self.button(self.RUN_SCRIPT).state())

    def test_press_runs_selected_script_only(self):
        self.gui.engine = mock.Mock(name="fake_engine")
        self.gui.run_group_script = mock.Mock()
        self.gui.run_selected_job = mock.Mock()
        self.select("Beta", 2)
        self.press(self.RUN_SCRIPT)
        self.gui.run_group_script.assert_called_once()
        group, index, profile = self.gui.run_group_script.call_args.args
        self.assertEqual(group["name"], "Beta")
        self.assertEqual(group["scripts"][index]["name"], "b3")
        self.assertEqual(profile, "P1")
        self.gui.run_selected_job.assert_not_called()

    def test_press_without_connection_shows_error_on_window(self):
        self.gui.engine = None
        self.gui.run_group_script = mock.Mock()
        self.select("Beta", 0)
        self.press(self.RUN_SCRIPT)
        self.gui.run_group_script.assert_not_called()
        self.messagebox.showerror.assert_called_once()
        self.assertIs(self.messagebox.showerror.call_args.kwargs["parent"], self.dialog)


if __name__ == "__main__":
    unittest.main()
