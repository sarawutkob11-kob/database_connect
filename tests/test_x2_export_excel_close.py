"""X2: closing the app during Export Excel leaves no openpyxl temp file (they
hold query data) and does not touch the chosen file. Fake driver, temp folders."""

import contextlib
import os
import sys
import tempfile
import threading
import unittest
from unittest import mock

TESTS_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(TESTS_DIR))
if TESTS_DIR not in sys.path:
    sys.path.append(TESTS_DIR)

import test_x2_export_excel_characterization as x2  # noqa: E402  (module only)

app = x2.app
REAL_THREAD = threading.Thread


class CloseDuringExportTests(x2._X2Case):
    def setUp(self):
        super().setUp()
        self.sheet_files = tempfile.TemporaryDirectory()
        self.addCleanup(self.sheet_files.cleanup)
        patch = mock.patch.object(tempfile, "tempdir", self.sheet_files.name)
        patch.start()
        self.addCleanup(patch.stop)
        self.reached = threading.Event()
        self.cancel_seen = False
        self.threads = []

    def hold(self, cancel):
        """Called on the worker thread: wait here until the app is closing."""
        self.reached.set()
        # asserted on the main thread: a failure raised here is swallowed by the export
        self.cancel_seen = cancel().wait(10)

    def start_export(self, jobs):
        def thread(*args, **kwargs):
            self.threads.append(REAL_THREAD(*args, **kwargs))
            return self.threads[-1]

        self.make_old_file()
        stub = self.make_stub()
        stub.root = mock.Mock()
        self.scheduled = []
        stub.root.after.side_effect = lambda _delay, callback, *a: self.scheduled.append(
            (callback, a)
        )
        stub._is_busy = mock.Mock(return_value=True)
        stub._connecting = False
        stub._connect_closing = None
        stub.profile_combo = mock.Mock()
        stub.profile_combo.get.return_value = ""
        stub.saved_profiles = {}
        stub.stop_handoff_listener = mock.Mock()
        for patcher in (
            mock.patch.object(app.filedialog, "asksaveasfilename", return_value=self.export_path),
            mock.patch.object(app.threading, "Thread", thread),
            mock.patch.object(app, "messagebox"),
        ):
            mocked = patcher.start()
            self.addCleanup(patcher.stop)
        self.messagebox = mocked
        stub.export_jobs_to_excel(jobs_override=jobs)
        self.stub = stub
        self.assertTrue(self.reached.wait(10))

    def cancel_event(self):
        return self.stub._excel_export[1]

    def close_and_check(self):
        self.stub.on_closing()
        while not self.stub.root.destroy.called:  # the main loop
            callback, args = self.scheduled.pop(0)
            if callback == self.stub._destroy_after_excel_export:
                self.threads[0].join(0.02)
                callback(*args)
        self.threads[0].join(10)
        self.assertFalse(self.threads[0].is_alive())
        self.assertTrue(self.cancel_seen, "closing did not cancel the export")
        self.assertEqual(os.listdir(self.sheet_files.name), [])
        self.assert_target_unchanged()
        self.assert_no_temp_left()
        self.stub.root.withdraw.assert_called_once_with()
        self.messagebox.showinfo.assert_not_called()
        self.messagebox.showerror.assert_not_called()

    def jobs(self, count):
        return [{"name": f"J{n}", "query": self.SQL} for n in range(count)]

    def test_close_while_writing_the_second_sheet(self):
        rows_written = []
        real_open = app._open_export_sheet_file

        def open_file(ws):
            real_open(ws)
            rows_written.append(ws.title)
            if ws.title == "J1" and not self.reached.is_set():
                self.hold(self.cancel_event)

        self.results = {"t": x2.table(["a"], [(1,), (2,)])}
        with mock.patch.object(app, "_open_export_sheet_file", open_file):
            self.start_export(self.jobs(3))
            self.close_and_check()
        self.assertNotIn("J2", rows_written)

    def test_close_part_way_through_a_sheet_stops_at_the_next_row(self):
        calls = []
        real_open = app._open_export_sheet_file

        def open_file(ws):
            real_open(ws)
            calls.append(ws.title)
            if len(calls) == 2:  # header and first data row
                self.hold(self.cancel_event)

        self.results = {"t": x2.table(["a"], [(n,) for n in range(100)])}
        with mock.patch.object(app, "_open_export_sheet_file", open_file):
            self.start_export(self.jobs(1))
            self.close_and_check()
        self.assertEqual(calls, ["J0", "J0"])

    def test_close_after_the_save_does_not_replace_the_chosen_file(self):
        real_writer = app._excel_writer_saved_on_success

        @contextlib.contextmanager
        def writer_then_wait(handle, cancel=None):
            with real_writer(handle, cancel) as writer:
                yield writer
            self.hold(self.cancel_event)  # saved, not yet renamed over the target

        self.results = {"t": x2.table(["a"], [(1,)])}
        with mock.patch.object(app, "_excel_writer_saved_on_success", writer_then_wait):
            self.start_export(self.jobs(1))
            self.close_and_check()

    def test_close_while_saving(self):
        from openpyxl.writer.excel import ExcelWriter

        real_write = ExcelWriter.write_worksheet
        packed = []

        def write_worksheet(writer, ws):
            if ws.title == "J1":
                self.hold(self.cancel_event)
            if ws.title.startswith("J"):  # not the old workbook of the test
                packed.append(ws.title)
            real_write(writer, ws)

        self.results = {"t": x2.table(["a"], [(1,)])}
        with mock.patch.object(ExcelWriter, "write_worksheet", write_worksheet):
            self.start_export(self.jobs(4))
            self.close_and_check()
        self.assertEqual(packed, ["J0", "J1"])  # gave up without packing the rest

    def test_close_while_the_query_runs_past_the_wait(self):
        release = threading.Event()
        self.addCleanup(release.set)
        calls = []

        def on_read():
            calls.append(1)
            if len(calls) > 2 and not self.reached.is_set():
                self.reached.set()
                release.wait(10)

        self.results = {"t": x2.table(["a"], [(1,)], on_read=on_read)}
        self.start_export(self.jobs(3))
        with mock.patch.object(app.time, "monotonic", side_effect=[0.0, 6.0]):
            self.stub.on_closing()
        self.stub.root.destroy.assert_called_once_with()
        self.assertEqual(os.listdir(self.sheet_files.name), [])  # deleted, not left to atexit
        release.set()
        self.threads[0].join(10)
        self.assert_target_unchanged()
        self.assert_no_temp_left()


if __name__ == "__main__":
    unittest.main()
