"""S1: Stop before any job exported its data keeps the old Excel file.

Criteria in docs/tasks.md (S1):
  1. old file byte-identical, no file created when there was none, no temp left
  2. Logs / button / dialog say "stopped, not exported"; no success, no error
  3. Stop after a successful job, and exports without Stop, behave as before

Files live in temp folders. No database: stubbed reads, or (last class) the real
program on a fake PostgreSQL server on 127.0.0.1.
"""

import ctypes
import os
import sys
import threading
import unittest
from unittest import mock

TESTS_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(TESTS_DIR))
if TESTS_DIR not in sys.path:
    sys.path.append(TESTS_DIR)

import database_connect_gui as app  # noqa: E402
import test_r10_export_atomic_write as r10  # noqa: E402  (module only: no re-run)
import test_t43_stop_pg as t43  # noqa: E402  (module only: no re-run)

CANCELLED = "canceling statement due to user request"
SUCCESS_WORDS = ("เรียบร้อย", "Saved to", "Export Excel Completed")
LONG_TEXT = "x" * 32768


def jobs(*queries):
    return [{"name": f"Job {n}", "query": q} for n, q in enumerate(queries, 1)]


class _RecordingButton:
    def __init__(self):
        self.options = {}

    def config(self, **kwargs):
        self.options.update(kwargs)


class _S1Case(r10._R10Case):
    def setUp(self):
        super().setUp()
        self.stop_on_log = None  # press Stop when this text reaches the Logs
        self.on_query = self.query

    def query(self, sql):
        """'cancel' = Stop pressed while the query runs, the server cancels it."""
        if "cancel" in sql:
            self.stop_event.set()
            raise RuntimeError(CANCELLED)
        if "unsent" in sql:
            self.stop_event.set()
            raise app.StoppedBeforeSend(app.STOPPED_BEFORE_SEND_TEXT)
        if "stop_then_ok" in sql:
            self.stop_event.set()
            return app.pd.DataFrame({"v": [1]})
        if "stop_then_empty" in sql:
            self.stop_event.set()
            return app.pd.DataFrame(columns=["v"])
        if "stop_then_long" in sql:
            self.stop_event.set()
            return app.pd.DataFrame({"v": [LONG_TEXT]})
        if "broken" in sql:
            raise RuntimeError("table is broken")
        return app.pd.DataFrame({"v": [1]})

    def make_stub(self):
        stub = super().make_stub()
        stub.export_excel_btn = _RecordingButton()
        insert = stub.results_text.insert

        def insert_and_maybe_stop(index, value):
            insert(index, value)
            if self.stop_on_log and self.stop_on_log in value:
                self.stop_event.set()

        stub.results_text.insert = insert_and_maybe_stop
        return stub

    def assert_button_restored(self):
        self.assertEqual(self.stub.export_excel_btn.options["state"], "normal")
        self.assertEqual(self.stub.export_excel_btn.options["text"], "⇩  Export")

    def assert_stopped_not_exported(self, failed, skipped, existed=True):
        mb = self.messagebox
        mb.showerror.assert_not_called()
        mb.showwarning.assert_not_called()
        self.assertEqual(mb.showinfo.call_count, 1)
        title, message = mb.showinfo.call_args[0][:2]
        self.assertEqual(title, "Export Stopped")
        kept = "ไฟล์เดิมไม่ถูกเปลี่ยน" if existed else "ไม่ได้สร้างไฟล์"
        self.assertEqual(
            message,
            f"⏹ หยุดแล้ว ไม่ได้ export ข้อมูล\n\n{kept}\n📁 {self.export_path}"
            f"\n\nFailed: {failed} | Skipped: {skipped}",
        )
        self.assert_output_has("Export Excel Stopped")
        log_kept = "existing file was not changed" if existed else "no file was created"
        self.assert_output_has(f"Not exported — {log_kept}: {self.export_path}\n")
        self.assert_output_has(f"Failed: {failed}\n")
        self.assert_output_has(f"Skipped (not SELECT): {skipped}\n")
        for words in SUCCESS_WORDS + ("EXPORT EXCEL FAILED",):
            self.assert_output_lacks(words)
            self.assertNotIn(words, message)
        self.assert_button_restored()
        self.assertEqual(self.replace_calls, [])

    def assert_exported(self, ok, warnings, failed, skipped):
        self.assert_success_dialog()
        self.assertEqual(
            self.messagebox.showinfo.call_args[0][1],
            f"✅ Export Excel เรียบร้อย\n\n📁 {self.export_path}\n\n"
            f"Success: {ok} | Warning: {warnings} | Failed: {failed} | Skipped: {skipped}",
        )
        self.assert_output_has("Export Excel Completed")
        self.assert_output_has(f"Saved to: {self.export_path}\n")
        self.assert_output_lacks("Not exported —")
        self.assert_button_restored()
        self.assertEqual(len(self.replace_calls), 1)
        self.assertNotIn("Old", r10.sheet_names(self.export_path))
        self.assert_no_temp_left()


class FirstQueryCancelledTests(_S1Case):
    def test_s1_c1_only_job_cancelled_keeps_old_file(self):
        self.make_old_file()
        self.run_export(jobs("SELECT cancel FROM t"))
        self.assert_target_unchanged()
        self.assert_no_temp_left()
        self.assert_stopped_not_exported(failed=1, skipped=0)

    def test_s1_c1_first_of_several_cancelled_keeps_old_file(self):
        self.make_old_file()
        self.run_export(jobs("SELECT cancel FROM t", "SELECT a FROM t", "SELECT b FROM t"))
        self.assertEqual(self.read_sql_calls, ["SELECT cancel FROM t"])
        self.assert_target_unchanged()
        self.assert_no_temp_left()
        self.assert_output_has("2 job(s) not exported")
        self.assert_stopped_not_exported(failed=1, skipped=0)

    def test_s1_c1_stopped_before_send_keeps_old_file(self):
        self.make_old_file()
        self.run_export(jobs("SELECT unsent FROM t"))
        self.assert_target_unchanged()
        self.assert_no_temp_left()
        self.assert_stopped_not_exported(failed=0, skipped=0)

    def test_s1_c1_no_old_file_creates_nothing(self):
        for label, queries, failed in (
            ("cancelled", ("SELECT cancel FROM t", "SELECT a FROM t"), 1),
            ("unsent", ("SELECT unsent FROM t",), 0),
        ):
            with self.subTest(case=label):
                self.new_subfolder(label)
                self.stop_event.clear()
                self.run_export(jobs(*queries))
                self.assertFalse(os.path.exists(self.export_path))
                self.assertEqual(os.listdir(self.folder), [])
                self.assert_stopped_not_exported(failed=failed, skipped=0, existed=False)

    def test_s1_c1_stop_before_the_first_job_creates_nothing(self):
        self.stop_event.set()
        self.run_export(jobs("SELECT a FROM t"))
        self.assertEqual(self.read_sql_calls, [])
        self.assertEqual(os.listdir(self.folder), [])
        self.assert_stopped_not_exported(failed=0, skipped=0, existed=False)


class StopAfterNoDataJobTests(_S1Case):
    def check_kept(self, stop_on_log, queries, failed, skipped):
        self.make_old_file()
        self.stop_on_log = stop_on_log
        self.run_export(jobs(*queries))
        self.assert_target_unchanged()
        self.assert_no_temp_left()
        self.assert_stopped_not_exported(failed=failed, skipped=skipped)

    def test_s1_c1_first_job_skipped_then_stop(self):
        self.check_kept("Skipped (", ("UPDATE t SET c = 1", "SELECT a FROM t"), 0, 1)
        self.assertEqual(self.read_sql_calls, [])

    def test_s1_c1_first_job_failed_then_stop(self):
        self.check_kept("Job Failed", ("SELECT broken FROM t", "SELECT a FROM t"), 1, 0)
        self.assertEqual(self.read_sql_calls, ["SELECT broken FROM t"])

    def test_s1_c1_skipped_then_second_query_cancelled(self):
        self.check_kept(None, ("UPDATE t SET c = 1", "SELECT cancel FROM t"), 1, 1)

    def test_s1_c1_failed_then_second_query_cancelled(self):
        self.check_kept(None, ("SELECT broken FROM t", "SELECT cancel FROM t"), 2, 0)


class StopAfterExportedJobTests(_S1Case):
    """Criterion 3: at least one Success / Warning job means the file is replaced."""

    def check_replaced(self, queries, ok, warnings, failed=0, skipped=0):
        self.make_old_file()
        self.run_export(jobs(*queries))
        self.assertTrue(self.stop_event.is_set())
        self.assert_exported(ok, warnings, failed, skipped)

    def test_s1_c3_success_then_stop(self):
        self.check_replaced(("SELECT stop_then_ok FROM t", "SELECT a FROM t"), 1, 0)
        self.assertEqual(r10.sheet_names(self.export_path), ["Job 1"])

    def test_s1_c3_zero_rows_then_stop(self):
        self.check_replaced(("SELECT stop_then_empty FROM t", "SELECT a FROM t"), 1, 0)

    def test_s1_c3_warning_then_stop(self):
        self.check_replaced(("SELECT stop_then_long FROM t", "SELECT a FROM t"), 0, 1)

    def test_s1_c3_success_then_cancelled_query(self):
        self.check_replaced(("SELECT a FROM t", "SELECT cancel FROM t"), 1, 0, failed=1)
        self.assertEqual(r10.sheet_names(self.export_path), ["Job 1", "Job 2"])

    def test_s1_c3_reused_result_then_stop(self):
        self.make_old_file()
        self.stop_on_log = "Sheet Exported"
        cached = dict(jobs("SELECT a FROM t")[0], _export_dataframe=app.pd.DataFrame({"v": [1]}))
        self.run_export([cached, {"name": "Job 2", "query": "SELECT b FROM t"}])
        self.assertEqual(self.read_sql_calls, [])
        self.assert_exported(1, 0, 0, 0)


class ExportWithoutStopTests(_S1Case):
    """Criterion 3: without Stop the file is written even when no job has data."""

    def test_s1_c3_all_failed_without_stop(self):
        self.make_old_file()
        self.run_export(jobs("SELECT broken FROM a", "SELECT broken FROM b"))
        self.assert_exported(0, 0, 2, 0)
        self.assertEqual(r10.sheet_names(self.export_path), ["Job 1", "Job 2"])

    def test_s1_c3_all_skipped_without_stop(self):
        self.make_old_file()
        self.run_export(jobs("UPDATE t SET c = 1"))
        self.assert_exported(0, 0, 0, 1)

    def test_s1_c3_stop_after_the_decision_changes_nothing(self):
        self.make_old_file()
        real_close = app.pd.ExcelWriter.close

        def close_then_stop(writer):
            self.stop_event.set()  # pressed while the workbook is being saved
            real_close(writer)

        self.run_export(
            jobs("SELECT broken FROM a"),
            extra_patches=[mock.patch.object(app.pd.ExcelWriter, "close", close_then_stop)],
        )
        self.assertTrue(self.stop_event.is_set())
        self.assert_exported(0, 0, 1, 0)


class LockedTempDeleteTests(_S1Case):
    """R4: a short lock on the temp file must not leave it behind."""

    def locked_remove(self, failures):
        """Patch os.remove to be denied `failures` times, then really delete."""
        real_remove = os.remove
        self.remove_calls = []

        def remove(path, *args, **kwargs):
            # openpyxl removes its own scratch files through os.remove too
            if str(path).endswith(".tmp.xlsx"):
                self.remove_calls.append(path)
                if len(self.remove_calls) <= failures:
                    raise PermissionError(13, "Access is denied")
            real_remove(path, *args, **kwargs)

        return mock.patch.object(app.os, "remove", side_effect=remove)

    def stop_with_locked_temp(self, failures):
        self.make_old_file()
        self.run_export(
            jobs("SELECT cancel FROM t"), extra_patches=[self.locked_remove(failures)]
        )
        self.assert_target_unchanged()
        self.assert_stopped_not_exported(failed=1, skipped=0)

    def test_r4_c1_lock_released_during_the_retries(self):
        for failures in (1, len(app.EXPORT_REPLACE_RETRY_DELAYS)):
            with self.subTest(failures=failures):
                self.new_subfolder(f"released_{failures}")
                self.stop_event.clear()
                self.messagebox = None
                self.stop_with_locked_temp(failures)
                self.assert_no_temp_left()
                self.assert_output_lacks("Could not delete temporary file")
                self.assertEqual(len(self.remove_calls), failures + 1)

    def test_r4_c2_lock_that_stays_is_warned_once(self):
        self.stop_with_locked_temp(100)
        self.assertEqual(len(self.remove_calls), 1 + len(app.EXPORT_REPLACE_RETRY_DELAYS))
        (leftover,) = self.new_names()
        self.assertTrue(leftover.endswith(".tmp.xlsx"))
        self.assertEqual(self.output.count("Could not delete temporary file"), 1)
        self.assert_output_has("PermissionError: Access is denied")

    def test_r4_waits_are_the_replace_delays(self):
        denied = PermissionError(13, "Access is denied")
        with mock.patch.object(app, "EXPORT_REPLACE_RETRY_DELAYS", (0.2, 0.5)), mock.patch.object(
            app.os, "remove", side_effect=[denied, denied, None]
        ), mock.patch.object(app.time, "sleep") as sleep:
            self.assertIsNone(app._discard_export_temp("x.tmp.xlsx"))
        self.assertEqual(sleep.call_args_list, [mock.call(0.2), mock.call(0.5)])

    def test_r4_other_errors_are_not_retried(self):
        for error, expected in (
            (FileNotFoundError(2, "gone"), None),
            (OSError(5, "I/O error"), "OSError: I/O error"),
        ):
            with self.subTest(error=type(error).__name__), mock.patch.object(
                app.os, "remove", side_effect=error
            ) as remove, mock.patch.object(app.time, "sleep") as sleep:
                self.assertEqual(app._discard_export_temp("x.tmp.xlsx"), expected)
                self.assertEqual(remove.call_count, 1)
                sleep.assert_not_called()


@unittest.skipUnless(sys.platform == "win32", "CreateFileW lock needs Windows")
class RealLockTempTests(_S1Case):
    """R4 with a real Windows handle on the temp file and the real retry delays."""

    DELAYS = app.EXPORT_REPLACE_RETRY_DELAYS  # read before setUp zeroes them

    def setUp(self):
        super().setUp()
        patcher = mock.patch.object(app, "EXPORT_REPLACE_RETRY_DELAYS", self.DELAYS)
        patcher.start()
        self.addCleanup(patcher.stop)

    def export_with_locked_temp(self, release_after):
        """Stop an export whose temp file another handle holds (no delete sharing).

        release_after: seconds after the first delete attempt, None = never.
        Returns the errors of the delete attempts (None = it worked)."""
        create, close = r10._windows_lock_api()
        handles, attempts = [], []

        def release():
            while handles:
                close(handles.pop())

        self.addCleanup(release)
        # built before threading.Thread is patched by run_export
        timer = threading.Timer(release_after or 0, release)
        real_remove = os.remove

        def query(sql):
            (name,) = [n for n in os.listdir(self.folder) if n.endswith(".tmp.xlsx")]
            # read access, share read + write, but not delete
            handle = create(os.path.join(self.folder, name), 0x80000000, 3, None, 3, 0, None)
            self.assertNotEqual(handle, ctypes.c_void_p(-1).value)
            handles.append(handle)
            return self.query(sql)

        def remove(path, *args, **kwargs):
            if not str(path).endswith(".tmp.xlsx"):
                return real_remove(path, *args, **kwargs)
            if not attempts and release_after is not None:
                timer.start()
            try:
                real_remove(path, *args, **kwargs)
            except OSError as error:
                attempts.append(type(error))
                raise
            attempts.append(None)

        self.on_query = query
        self.make_old_file()
        self.run_export(
            jobs("SELECT cancel FROM t"),
            extra_patches=[mock.patch.object(app.os, "remove", side_effect=remove)],
        )
        if timer.ident is not None:
            timer.join(5)
        self.assert_target_unchanged()
        self.assert_stopped_not_exported(failed=1, skipped=0)
        return attempts

    def test_r4_c1_real_lock_released_during_the_retries(self):
        attempts = self.export_with_locked_temp(release_after=0.4)
        self.assertEqual(attempts[0], PermissionError, "the lock was not effective")
        self.assertIsNone(attempts[-1])
        self.assert_no_temp_left()
        self.assert_output_lacks("Could not delete temporary file")

    def test_r4_c2_real_lock_that_stays_is_warned_once(self):
        attempts = self.export_with_locked_temp(release_after=None)
        self.assertEqual(attempts, [PermissionError] * (len(self.DELAYS) + 1))
        (leftover,) = self.new_names()
        self.assertTrue(leftover.endswith(".tmp.xlsx"))
        warnings = [
            line for line in self.output.splitlines() if "Could not delete temporary" in line
        ]
        self.assertEqual(len(warnings), 1)
        self.assertIn(leftover, warnings[0])
        self.assertIn("PermissionError", warnings[0])


class RealStopButtonTests(t43._PgCase):
    """The real Stop button cancelling the first query of a real export run."""

    def export_and_stop(self, path):
        self.filedialog.asksaveasfilename.return_value = path
        self.gui.export_jobs_to_excel(self.jobs())
        (self.pid,) = self.wait_hanging(self.server)
        self.messagebox.reset_mock()
        log = self.stop_and_finish()
        self.assertTrue(
            self.pump_until(lambda: self.messagebox.showinfo.called), "no result dialog"
        )
        self.assertIn("Failed: 1\n", self.log_text())
        self.assertEqual(self.messagebox.showinfo.call_args[0][0], "Export Stopped")
        self.messagebox.showerror.assert_not_called()
        # The 300 ms run-lock poll may still have it locked from the Stop cancel
        self.pump_until(lambda: str(self.gui.export_excel_btn.cget("state")) == "normal", 2.0)
        self.assertEqual(str(self.gui.export_excel_btn.cget("state")), "normal")
        self.assertNotIn("Saved to", self.log_text())
        self.assertNotIn("เรียบร้อย", self.log_text())
        self.assertNotIn("select 'second'", self.server.statements)
        return log

    def test_s1_c1_cancelled_first_query_keeps_old_file(self):
        folder = os.path.join(self.folder, "s1_old")
        os.makedirs(folder)
        path = os.path.join(folder, "out.xlsx")
        old = r10.make_old_workbook(path)
        self.export_and_stop(path)
        self.assertEqual(r10.read_bytes(path), old)
        self.assertEqual(os.listdir(folder), ["out.xlsx"])
        self.works_again()

    def test_s1_c1_cancelled_first_query_creates_no_file(self):
        folder = os.path.join(self.folder, "s1_none")
        os.makedirs(folder)
        self.export_and_stop(os.path.join(folder, "out.xlsx"))
        self.assertEqual(os.listdir(folder), [])
        self.works_again()


if __name__ == "__main__":
    unittest.main()
