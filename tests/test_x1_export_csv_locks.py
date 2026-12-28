"""X1: Export CSV against real Windows file locks and mid-way write errors.

The old file must stay as it was, no *.tmp.csv may remain, buttons come back.
Temporary directories only; no database, no real Tk.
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
import test_x1_export_csv_thread as x1  # noqa: E402  (module only: no re-run)

pd = app.pd
SHARE_READ, SHARE_WRITE = 0x1, 0x2  # neither one lets others delete / rename over


@unittest.skipUnless(sys.platform == "win32", "CreateFileW lock needs Windows")
class RealLockTests(x1._Case):
    def setUp(self):
        super().setUp()
        self.write_old_file()
        self.handles = []
        self.addCleanup(self.release)

    def lock(self, share):
        create, self.close = r10._windows_lock_api()
        handle = create(self.path, 0x80000000, share, None, 3, 0, None)
        self.assertNotEqual(handle, ctypes.c_void_p(-1).value)
        self.handles.append(handle)

    def release(self):
        while self.handles:
            self.close(self.handles.pop())

    def lock_during_the_write(self, release_after=None):
        """The target gets locked after the writer has started."""
        original = app.format_db_value
        # built before any patching; started from the writer thread
        timer = threading.Timer(release_after or 0, self.release)

        def locking(value):
            if not self.handles and not locked:
                locked.append(True)
                self.lock(SHARE_READ | SHARE_WRITE)
                if release_after is not None:
                    timer.start()
            return original(value)

        locked = []
        patcher = mock.patch.object(app, "format_db_value", locking)
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_target_open_in_excel_before_the_export(self):
        self.lock(SHARE_READ)
        self.export(x1._mixed(5))
        self.release()
        self.assert_failed()
        self.assertIn(self.path, self.messagebox.showerror.call_args[0][1])
        self.assert_old_file_only()
        self.assert_idle_buttons()

    def test_target_locked_while_writing_and_staying_locked(self):
        self.lock_during_the_write()
        self.export(x1._mixed(5))
        self.release()
        self.assert_failed()
        message = self.messagebox.showerror.call_args[0][1]
        self.assertIn("Access is denied", message)
        self.assertIn("out.csv", message)
        self.assert_old_file_only()
        self.assert_idle_buttons()

    def test_lock_released_during_the_rename_retries(self):
        expected = x1._reference(x1._mixed(5), os.path.join(self.folder, "reference.csv"))
        self.lock_during_the_write(release_after=0.4)
        self.export(x1._mixed(5))
        self.assert_success()
        self.assertEqual(self.read(), expected)
        self.assertEqual(sorted(os.listdir(self.folder)), ["out.csv", "reference.csv"])
        self.assert_idle_buttons()


class MidWayErrorTests(x1._Case):
    def setUp(self):
        super().setUp()
        self.write_old_file()

    def test_text_that_cannot_be_encoded_in_the_second_chunk(self):
        rows = ["ok"] * app.CSV_EXPORT_CHUNK_ROWS + ["\ud800"]
        self.export(pd.DataFrame({"A": rows}, dtype=object))
        self.assert_failed()
        self.assert_old_file_only()
        self.assert_idle_buttons()

    def test_disk_full_in_the_second_chunk(self):
        real_to_csv = pd.DataFrame.to_csv
        calls = []

        def full(frame, *args, **kwargs):
            calls.append(1)
            if len(calls) == 2:
                raise OSError(28, "No space left on device")
            return real_to_csv(frame, *args, **kwargs)

        with mock.patch.object(pd.DataFrame, "to_csv", full):
            self.export(pd.DataFrame({"A": range(app.CSV_EXPORT_CHUNK_ROWS + 1)}))
        self.assert_failed()
        self.assertIn("No space left on device", self.messagebox.showerror.call_args[0][1])
        self.assert_old_file_only()
        self.assert_idle_buttons()

    def test_a_failed_export_can_be_run_again(self):
        with mock.patch.object(app, "format_db_value", side_effect=ValueError("boom")):
            self.export(x1._mixed(3))
        self.messagebox.reset_mock()
        self.export(x1._mixed(3))
        self.assert_success()
        self.assertNotEqual(self.read(), x1.OLD)
        self.assert_idle_buttons()


if __name__ == "__main__":
    unittest.main()
