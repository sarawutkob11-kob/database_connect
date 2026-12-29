"""X1: Export CSV writes on a worker thread.

The file must be byte-identical to a one-shot ``to_csv`` of the database texts; an error or a
closed window leaves the old file as it was; only the main thread touches Tk.

Temporary directories only; no database, no real Tk.
"""

import bz2
import ctypes
import datetime as dt
import decimal
import gzip
import lzma
import gc
import os
import stat
import subprocess
import sys
import tarfile
import tempfile
import threading
import unittest
import zipfile
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import database_connect_gui as app  # noqa: E402

pd = app.pd
GUI = app.DatabaseConnectorGUI
OLD = b"old content\r\n"


class _Button:
    """Fake widget that records which thread configured it."""

    def __init__(self, threads):
        self.threads = threads
        self.options = {"state": "normal", "text": ""}

    def config(self, **kwargs):
        self.threads.add(threading.current_thread())
        self.options.update(kwargs)

    def winfo_exists(self):
        return True

    @property
    def state(self):
        return self.options["state"]


class _Root:
    """after() only queues; the test runs the queue like the Tk main loop."""

    def __init__(self, threads):
        self.threads = threads
        self.queue = []
        self.destroy = mock.Mock()

    def after(self, _delay, callback):
        self.threads.add(threading.current_thread())
        self.queue.append(callback)


def _mixed(rows: int) -> "pd.DataFrame":
    stamp = dt.datetime(2026, 1, 2, 3, 4, 5, 678000)
    values = [
        (1, 1.0, decimal.Decimal("10.250"), stamp, 'ไทย, "q"\nline', None, b"\x00\xff", True),
        (None, float("nan"), None, None, "", "=1+1", None, False),
        (10**20, -0.25, decimal.Decimal("NaN"), dt.date(1800, 1, 1), " x ", 5, b"", None),
    ]
    data = [list(values[i % len(values)]) for i in range(rows)]
    return pd.DataFrame(data, columns=["ID", "F", "ID", "TS", "S", "MIX", "B", "FLAG"])


def _db_text(value) -> str:
    """B10: NULL is empty, a Decimal NaN stays "NaN"; else as the result grid."""
    if isinstance(value, decimal.Decimal) and value.is_nan():
        return "NaN"
    return app.format_db_value(value, null_text="")


def _reference(df: "pd.DataFrame", path: str) -> bytes:
    """The same frame written by one to_csv call."""
    df.apply(lambda col: col.map(_db_text)).to_csv(
        path, index=False, encoding="utf-8-sig"
    )
    with open(path, "rb") as handle:
        return handle.read()


class _Case(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        # Tk objects left by earlier GUI tests must die here, not on the export
        # worker: there each __del__ waits 1s and the export "never finishes".
        gc.collect()
        self.addCleanup(folder.cleanup)
        self.folder = folder.name
        self.path = os.path.join(self.folder, "out.csv")

        self.tk_threads = set()
        self.gui = GUI.__new__(GUI)
        self.gui.root = _Root(self.tk_threads)
        self.gui._rg_export_csv_btn = _Button(self.tk_threads)
        self.gui._results_grid_state = {"df": object()}
        self.popup_button = _Button(self.tk_threads)
        self.gui._register_csv_button(self.popup_button)

        patcher = mock.patch.object(app, "messagebox")
        self.messagebox = patcher.start()
        self.addCleanup(patcher.stop)
        for name in ("showinfo", "showerror"):
            getattr(self.messagebox, name).side_effect = lambda *a, **k: self.tk_threads.add(
                threading.current_thread()
            )
        dialog = mock.patch.object(app.filedialog, "asksaveasfilename", return_value=self.path)
        self.dialog = dialog.start()
        self.addCleanup(dialog.stop)

    def write_old_file(self):
        with open(self.path, "wb") as handle:
            handle.write(OLD)

    def read(self) -> bytes:
        with open(self.path, "rb") as handle:
            return handle.read()

    def run_main_loop(self):
        queue = self.gui.root.queue
        for _ in range(10000):
            if not queue:
                return
            thread = self.gui._csv_export_thread
            if thread is not None:
                thread.join(0.01)
            queue.pop(0)()
        self.fail("export never finished")

    def export(self, df):
        self.gui.export_to_csv(df)
        self.run_main_loop()

    def block_writer(self):
        """(started, release): the worker waits inside its first cell."""
        started, release = threading.Event(), threading.Event()
        original = app.export_db_text

        def slow(value):
            started.set()
            self.assertTrue(release.wait(10))
            return original(value)

        patcher = mock.patch.object(app, "export_db_text", slow)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.addCleanup(release.set)
        return started, release

    def assert_idle_buttons(self):
        self.assertIsNone(self.gui._csv_export_thread)
        self.assertEqual(
            self.gui._rg_export_csv_btn.options, {"state": "normal", "text": "📄 Export CSV"}
        )
        self.assertEqual(self.popup_button.options, {"state": "normal", "text": "💾 Export to CSV"})

    def assert_old_file_only(self):
        self.assertEqual(self.read(), OLD)
        self.assertEqual(os.listdir(self.folder), ["out.csv"])

    def assert_success(self):
        self.messagebox.showerror.assert_not_called()
        self.messagebox.showinfo.assert_called_once_with(
            "Success", f"Data exported successfully!\n\nFile: {self.path}"
        )

    def assert_failed(self):
        self.messagebox.showinfo.assert_not_called()
        self.messagebox.showerror.assert_called_once()
        title, message = self.messagebox.showerror.call_args[0]
        self.assertEqual(title, "Error")
        self.assertTrue(message.startswith("Failed to export: "), message)


class SameBytesTests(_Case):
    def check(self, df):
        expected = _reference(df, os.path.join(self.folder, "reference.csv"))
        self.write_old_file()
        self.export(df)
        self.assertEqual(self.read(), expected)
        self.assertEqual(sorted(os.listdir(self.folder)), ["out.csv", "reference.csv"])
        self.assert_success()
        self.assert_idle_buttons()

    def test_nulls_duplicate_columns_and_mixed_types(self):
        self.check(_mixed(7))

    def test_more_rows_than_one_chunk(self):
        self.check(_mixed(app.CSV_EXPORT_CHUNK_ROWS * 2 + 1))

    def test_chunk_boundaries(self):
        with mock.patch.object(app, "CSV_EXPORT_CHUNK_ROWS", 3):
            for rows in (1, 2, 3, 4, 6, 7):
                with self.subTest(rows=rows):
                    self.messagebox.reset_mock()
                    self.check(_mixed(rows))

    def test_typed_columns(self):
        with mock.patch.object(app, "CSV_EXPORT_CHUNK_ROWS", 2):
            self.check(
                pd.DataFrame(
                    {
                        "I": [1, 2, 3, 4, 5],
                        "F": [1.5, 2.0, None, 4.0, 1e20],
                        "D": pd.to_datetime(["2026-01-02", None, None, None, "2026-03-04"]),
                    }
                )
            )

    def test_single_column_of_empty_text(self):
        self.check(pd.DataFrame({"A": ["", None, ""]}, dtype=object))

    def test_no_rows(self):
        self.check(pd.DataFrame(columns=["A", "B", "A"], dtype=object))

    def test_no_columns(self):
        self.check(pd.DataFrame())


class ThreadTests(_Case):
    def test_worker_never_touches_tk_and_writes_off_the_main_thread(self):
        writers = set()
        original = app.export_db_text

        def recording(value):
            writers.add(threading.current_thread())
            return original(value)

        with mock.patch.object(app, "export_db_text", recording):
            self.export(_mixed(5))
        self.assertNotIn(threading.main_thread(), writers)
        self.assertEqual(self.tk_threads, {threading.main_thread()})
        self.assert_success()

    def test_thread_switch_interval_is_restored(self):
        before = sys.getswitchinterval()
        self.export(_mixed(3))
        self.assertEqual(sys.getswitchinterval(), before)
        with mock.patch.object(app, "export_db_text", side_effect=ValueError("boom")):
            self.export(_mixed(3))
        self.assertEqual(sys.getswitchinterval(), before)

    def test_buttons_locked_and_second_export_ignored_while_writing(self):
        started, release = self.block_writer()
        self.gui.export_to_csv(_mixed(3))
        self.assertTrue(started.wait(10))
        for button in (self.gui._rg_export_csv_btn, self.popup_button):
            self.assertEqual(button.options, {"state": "disabled", "text": "⏳ Exporting..."})
        late = _Button(self.tk_threads)
        self.gui._register_csv_button(late)  # a result window opened meanwhile
        self.assertEqual(late.state, "disabled")
        self.gui.export_to_csv(_mixed(3))
        self.assertEqual(self.dialog.call_count, 1)
        self.messagebox.showinfo.assert_not_called()
        release.set()
        self.run_main_loop()
        self.assertEqual(late.state, "normal")
        self.assert_success()
        self.assert_idle_buttons()

    def test_grid_button_stays_disabled_when_the_grid_was_cleared(self):
        started, release = self.block_writer()
        self.gui.export_to_csv(_mixed(3))
        self.assertTrue(started.wait(10))
        self.gui._results_grid_state = {"df": None}
        release.set()
        self.run_main_loop()
        self.assertEqual(self.gui._rg_export_csv_btn.state, "disabled")
        self.assertEqual(self.popup_button.state, "normal")

    def test_later_changes_to_the_frame_do_not_reach_the_file(self):
        df = pd.DataFrame({"A": ["x", "y"]}, dtype=object)
        expected = _reference(df, os.path.join(self.folder, "reference.csv"))
        started, release = self.block_writer()
        self.gui.export_to_csv(df)
        self.assertTrue(started.wait(10))
        df.iloc[1, 0] = "changed"
        release.set()
        self.run_main_loop()
        self.assertEqual(self.read(), expected)

    def test_cancelled_save_dialog_starts_nothing(self):
        self.dialog.return_value = ""
        self.export(_mixed(3))
        self.assertEqual(os.listdir(self.folder), [])
        self.messagebox.showinfo.assert_not_called()
        self.assert_idle_buttons()


class FailureTests(_Case):
    def setUp(self):
        super().setUp()
        self.write_old_file()
        delays = mock.patch.object(app, "EXPORT_REPLACE_RETRY_DELAYS", ())
        delays.start()
        self.addCleanup(delays.stop)

    def test_error_in_a_later_chunk_keeps_the_old_file(self):
        calls = []

        def broken(value):
            calls.append(value)
            if len(calls) > 3:
                raise ValueError("boom")
            return str(value)

        with mock.patch.object(app, "CSV_EXPORT_CHUNK_ROWS", 3), mock.patch.object(
            app, "export_db_text", broken
        ):
            self.export(pd.DataFrame({"A": range(9)}))
        self.assert_failed()
        self.assertIn("boom", self.messagebox.showerror.call_args[0][1])
        self.assert_old_file_only()
        self.assert_idle_buttons()

    def test_target_locked_at_rename_keeps_the_old_file(self):
        with mock.patch.object(app.os, "replace", side_effect=PermissionError(13, "locked")):
            self.export(_mixed(3))
        self.assert_failed()
        self.assert_old_file_only()
        self.assert_idle_buttons()

    def test_read_only_target_keeps_the_old_file(self):
        os.chmod(self.path, stat.S_IREAD)
        self.addCleanup(os.chmod, self.path, stat.S_IREAD | stat.S_IWRITE)
        self.export(_mixed(3))
        self.assert_failed()
        self.assertIn(self.path, self.messagebox.showerror.call_args[0][1])
        self.assert_old_file_only()
        self.assert_idle_buttons()


class CloseWhileExportingTests(_Case):
    def setUp(self):
        super().setUp()
        self.write_old_file()
        self.gui._is_busy = mock.Mock(return_value=False)
        self.gui._connecting = False
        self.gui.profile_combo = mock.Mock()
        self.gui.profile_combo.get.return_value = ""
        self.gui.saved_profiles = {}
        self.gui.stop_handoff_listener = mock.Mock()

    def test_answer_no_keeps_the_window_and_the_export_finishes(self):
        started, release = self.block_writer()
        self.messagebox.askyesno.return_value = False
        self.gui.export_to_csv(_mixed(3))
        self.assertTrue(started.wait(10))
        self.gui.on_closing()
        self.messagebox.askyesno.assert_called_once_with(
            "Confirm Exit",
            "A task is still running. Are you sure you want to close the application?",
            parent=self.gui.root,
        )
        self.gui.root.destroy.assert_not_called()
        release.set()
        self.run_main_loop()
        self.assertNotEqual(self.read(), OLD)
        self.assert_success()

    def test_answer_yes_keeps_the_old_file_and_removes_the_temp(self):
        started, release = self.block_writer()
        self.messagebox.askyesno.return_value = True
        with mock.patch.object(app, "CSV_EXPORT_CHUNK_ROWS", 2):
            self.gui.export_to_csv(_mixed(9))
            self.assertTrue(started.wait(10))
            thread = self.gui._csv_export_thread
            cancel = self.gui._csv_export_cancel
            # let the writer continue only after on_closing has cancelled it
            threading.Thread(target=lambda: (cancel.wait(10), release.set())).start()
            self.gui.on_closing()
        self.assertFalse(thread.is_alive())
        self.gui.root.destroy.assert_called_once_with()
        self.run_main_loop()
        self.assert_old_file_only()
        self.messagebox.showinfo.assert_not_called()
        self.messagebox.showerror.assert_not_called()


class OneAtATimeTests(_Case):
    def test_press_again_while_the_save_dialog_is_open(self):
        def pressed_again(**_kwargs):
            self.gui.export_to_csv(_mixed(2))  # another result window's button
            return self.path

        self.dialog.side_effect = pressed_again
        self.export(_mixed(3))
        self.assertEqual(self.dialog.call_count, 1)
        self.assert_success()
        self.assert_idle_buttons()

    def test_cancelled_or_failed_dialog_does_not_block_the_next_export(self):
        for outcome in ("", RuntimeError("no dialog")):
            with self.subTest(outcome=outcome):
                self.messagebox.reset_mock()
                self.dialog.side_effect = [outcome, self.path]
                self.export(_mixed(3))
                self.assertFalse(self.gui._csv_export_choosing)
                self.messagebox.reset_mock()
                self.export(_mixed(3))
                self.assert_success()
                self.assert_idle_buttons()

    def test_close_while_the_save_dialog_is_open_does_not_ask(self):
        self.gui._is_busy = mock.Mock(return_value=False)
        self.gui._connecting = False
        self.gui.profile_combo = mock.Mock()
        self.gui.profile_combo.get.return_value = ""
        self.gui.saved_profiles = {}
        self.gui.stop_handoff_listener = mock.Mock()

        def close(**_kwargs):
            self.gui.on_closing()
            return ""

        self.dialog.side_effect = close
        self.export(_mixed(3))
        self.messagebox.askyesno.assert_not_called()


class CompressedNameTests(_Case):
    """A name pandas compresses by must still be compressed, with the same content."""

    @staticmethod
    def unpack(path):
        """{name inside the archive: content}."""
        lower = path.lower()
        if lower.endswith(".zip"):
            with zipfile.ZipFile(path) as archive:
                return {n: archive.read(n) for n in archive.namelist()}
        if ".tar" in lower:
            with tarfile.open(path) as archive:
                return {m.name: archive.extractfile(m).read() for m in archive.getmembers()}
        opener = {".gz": gzip.open, ".bz2": bz2.open, ".xz": lzma.open}[os.path.splitext(lower)[1]]
        with opener(path, "rb") as handle:
            return {"": handle.read()}

    def test_same_content_and_inner_name_as_before(self):
        names = (
            "a.zip",
            "a.csv.zip",
            "a.csv.gz",
            "a.gz",
            "a.bz2",
            "a.xz",
            "a.tar",
            "a.tar.gz",
            "A.ZIP",
        )
        df = _mixed(app.CSV_EXPORT_CHUNK_ROWS + 5)
        for index, name in enumerate(names):
            with self.subTest(name=name):
                self.messagebox.reset_mock()
                old_dir, new_dir = (os.path.join(self.folder, f"{k}{index}") for k in ("o", "n"))
                os.mkdir(old_dir)
                os.mkdir(new_dir)
                _reference_path = os.path.join(old_dir, name)
                df.apply(lambda col: col.map(_db_text)).to_csv(
                    _reference_path, index=False, encoding="utf-8-sig"
                )
                self.path = os.path.join(new_dir, name)
                self.dialog.return_value = self.path
                for _twice in (1, 2):  # new file, then over an existing one
                    self.export(df)
                    self.assertEqual(self.unpack(self.path), self.unpack(_reference_path))
                    self.assertEqual(os.listdir(new_dir), [name])
                self.messagebox.showerror.assert_not_called()

    def test_error_keeps_the_old_file_and_leaves_no_temp_folder(self):
        self.path = os.path.join(self.folder, "out.csv.gz")
        self.dialog.return_value = self.path
        self.write_old_file()
        with mock.patch.object(app, "export_db_text", side_effect=ValueError("boom")):
            self.export(_mixed(3))
        self.assert_failed()
        self.assertEqual(self.read(), OLD)
        self.assertEqual(os.listdir(self.folder), ["out.csv.gz"])


class MessageTests(_Case):
    def setUp(self):
        super().setUp()
        self.write_old_file()
        delays = mock.patch.object(app, "EXPORT_REPLACE_RETRY_DELAYS", ())
        delays.start()
        self.addCleanup(delays.stop)
        self.gui.results_text = mock.Mock()

    def test_locked_at_rename_names_the_target_like_export_excel(self):
        with mock.patch.object(app.os, "replace", side_effect=PermissionError(13, "locked")):
            self.export(_mixed(3))
        self.messagebox.showerror.assert_called_once_with(
            "Error",
            f"Failed to export: PermissionError: Could not replace {self.path} (locked). "
            "The file may be open in Excel or another program.",
        )

    def test_temp_that_cannot_be_deleted_is_reported_in_the_window(self):
        with mock.patch.object(app, "export_db_text", side_effect=ValueError("boom")):
            with mock.patch.object(app.os, "remove", side_effect=OSError(5, "denied")):
                self.export(_mixed(3))
        line = self.gui.results_text.insert.call_args[0][1]
        self.assertIn("Could not delete temporary file: ", line)
        self.assertIn(".tmp.csv (OSError: denied)", line)
        self.assert_failed()
        self.assertEqual(self.read(), OLD)

    def test_data_is_synced_before_the_rename(self):
        order = []
        real_fsync, real_replace = os.fsync, os.replace
        with mock.patch.object(
            app.os, "fsync", side_effect=lambda fd: (order.append("sync"), real_fsync(fd))
        ), mock.patch.object(
            app.os, "replace", side_effect=lambda *a: (order.append("replace"), real_replace(*a))
        ):
            self.export(_mixed(3))
        self.assertEqual(order, ["sync", "replace"])


def _icacls(*args) -> str:
    done = subprocess.run(["icacls", *args], capture_output=True, text=True, errors="replace")
    assert done.returncode == 0, done.stdout + done.stderr
    return done.stdout


def _access_list(path: str) -> list:
    """The ACE lines of icacls, without the file name."""
    lines = _icacls(path).replace(path, "").splitlines()
    return [line.strip() for line in lines if ":(" in line]


@unittest.skipUnless(sys.platform == "win32", "NTFS permissions, attributes and streams")
class KeepsFileMetadataTests(_Case):
    """CSV and Excel replace the file; what belonged to the old one stays."""

    def restrict(self):
        """Old file: own access list (no inheritance), hidden, an extra stream."""
        self.write_old_file()
        _icacls(self.path, "/inheritance:r", "/grant:r", f"{os.environ['USERNAME']}:F")
        with open(self.path + ":note", "wb") as stream:
            stream.write(b"kept stream")
        self.assertTrue(ctypes.windll.kernel32.SetFileAttributesW(self.path, 0x2))
        self.before = _access_list(self.path)
        self.assertEqual(len(self.before), 1, self.before)

    def assert_kept(self):
        self.assertEqual(_access_list(self.path), self.before)
        self.assertTrue(os.stat(self.path).st_file_attributes & stat.FILE_ATTRIBUTE_HIDDEN)
        with open(self.path + ":note", "rb") as stream:
            self.assertEqual(stream.read(), b"kept stream")

    def test_csv(self):
        self.restrict()
        self.export(_mixed(3))
        self.assert_success()
        self.assertNotEqual(self.read(), OLD)
        self.assert_kept()

    def test_compressed_csv(self):
        self.path = os.path.join(self.folder, "out.csv.gz")
        self.dialog.return_value = self.path
        self.restrict()
        self.export(_mixed(3))
        self.assert_success()
        self.assert_kept()

    def test_excel_swap(self):
        self.path = os.path.join(self.folder, "out.xlsx")
        self.restrict()
        handle, temp = app._create_export_temp_file(self.path)
        with handle:
            handle.write(b"new workbook")
        self.assertIsNone(app._replace_export_with_retry(temp, self.path))
        self.assertEqual(self.read(), b"new workbook")
        self.assert_kept()

    def test_temp_file_has_the_old_access_list_while_it_is_written(self):
        self.restrict()
        handle, temp = app._create_export_temp_file(self.path, ".tmp.csv")
        handle.close()
        self.assertEqual(_access_list(temp), self.before)
        self.assertFalse(os.stat(temp).st_file_attributes & stat.FILE_ATTRIBUTE_HIDDEN)

    def test_new_file_gets_the_access_list_of_its_folder(self):
        """A target that did not exist: same access list as any file made there."""
        _icacls(self.folder, "/grant", "*S-1-5-32-545:(OI)(CI)R")
        plain = os.path.join(self.folder, "plain.txt")
        open(plain, "wb").close()
        for name in ("new.csv", "new.csv.gz", "new.zip"):
            with self.subTest(name=name):
                self.path = self.dialog.return_value = os.path.join(self.folder, name)
                self.export(_mixed(3))
                self.assertEqual(_access_list(self.path), _access_list(plain))

    def test_permissions_that_cannot_be_copied_are_reported(self):
        self.restrict()
        self.gui.results_text = mock.Mock()
        with mock.patch.object(app, "_copy_file_permissions", return_value=False):
            self.export(_mixed(3))
        self.assert_success()
        self.assertIn(
            "Could not keep the old file's permissions",
            self.gui.results_text.insert.call_args[0][1],
        )


class CompressedCancelAndPathTests(_Case):
    def test_close_stops_a_compressed_export_and_leaves_no_temp(self):
        for index, name in enumerate(("out.csv.gz", "out.zip", "out.tar", "out.bz2")):
            with self.subTest(name=name):
                folder = os.path.join(self.folder, str(index))
                os.mkdir(folder)
                path = os.path.join(folder, name)
                cancel = threading.Event()
                calls = []

                def cancel_after_first_chunk(value):
                    calls.append(value)
                    cancel.set()
                    return str(value)

                with mock.patch.object(app, "CSV_EXPORT_CHUNK_ROWS", 2), mock.patch.object(
                    app, "export_db_text", cancel_after_first_chunk
                ):
                    app._write_csv_export(pd.DataFrame({"A": range(10)}), path, cancel, [])
                self.assertEqual(len(calls), 2)  # one chunk, then it stopped
                self.assertEqual(os.listdir(folder), [])

    def test_long_target_path_with_a_compressed_name(self):
        name = "n" * (230 - len(self.folder) - len(".csv.gz") - 1) + ".csv.gz"
        self.path = self.dialog.return_value = os.path.join(self.folder, name)
        self.export(_mixed(3))
        self.assert_success()
        self.assertEqual(os.listdir(self.folder), [name])

    def test_temp_folder_is_removed_when_its_file_cannot_be_created(self):
        self.path = self.dialog.return_value = os.path.join(self.folder, "out.csv.gz")
        real_open = open

        def refuse(file, mode="r", *args, **kwargs):
            if mode == "xb":
                raise FileNotFoundError(2, "path too long")
            return real_open(file, mode, *args, **kwargs)

        with mock.patch("builtins.open", refuse):
            self.export(_mixed(3))
        self.assert_failed()
        self.assertIn("Cannot create a temporary file", self.messagebox.showerror.call_args[0][1])
        self.assertEqual(os.listdir(self.folder), [])


@unittest.skipUnless(sys.platform == "win32", "NTFS Delete permission")
class NoDeleteRightTests(_Case):
    """Old file may be changed but not deleted or renamed."""

    def restrict(self, folder_allows_delete_child: bool) -> str:
        folder = os.path.join(self.folder, "locked")
        os.mkdir(folder)
        self.path = self.dialog.return_value = os.path.join(folder, "out.csv")
        self.write_old_file()
        user = os.environ["USERNAME"]
        rights = "(OI)(CI)F" if folder_allows_delete_child else "(RX,W)"
        _icacls(self.path, "/inheritance:r", "/grant:r", f"{user}:(R,W)")
        _icacls(folder, "/inheritance:r", "/grant:r", f"{user}:{rights}")

        def restore():
            _icacls(folder, "/grant:r", f"{user}:(OI)(CI)F")
            _icacls(self.path, "/grant:r", f"{user}:F")

        self.addCleanup(restore)
        return folder

    def test_refused_before_writing_with_the_real_reason_and_no_temp(self):
        folder = self.restrict(folder_allows_delete_child=False)
        with mock.patch.object(app, "export_db_text", side_effect=AssertionError("wrote")):
            self.export(_mixed(3))
        self.assert_failed()
        message = self.messagebox.showerror.call_args[0][1]
        self.assertIn("Delete permission", message)
        self.assertNotIn("Excel", message)
        self.assertEqual(os.listdir(folder), ["out.csv"])
        self.assertEqual(self.read(), OLD)
        with self.assertRaisesRegex(PermissionError, "Delete permission"):
            app._ensure_export_target_writable(self.path)  # Export Excel's check

    def test_delete_child_on_the_folder_is_enough(self):
        folder = self.restrict(folder_allows_delete_child=True)
        self.export(_mixed(3))
        self.assert_success()
        self.assertNotEqual(self.read(), OLD)
        self.assertEqual(os.listdir(folder), ["out.csv"])


@unittest.skipUnless(sys.platform == "win32", "NTFS permissions and links")
class PermissionWarningAndLinkTests(_Case):
    def test_no_warning_when_the_access_list_is_already_the_same(self):
        self.write_old_file()
        temp = os.path.join(self.folder, "temp")
        open(temp, "wb").close()
        self.assertTrue(app._copy_file_permissions(self.path, temp))
        real = ctypes.WinDLL("advapi32")

        class Refusing:
            """advapi32 whose SetFileSecurityW is denied (OWNER RIGHTS: Modify)."""

            GetFileSecurityW = real.GetFileSecurityW
            GetSecurityDescriptorDacl = real.GetSecurityDescriptorDacl

            class SetFileSecurityW:
                def __new__(cls, *_args):
                    return 0

        with mock.patch.object(app.ctypes, "WinDLL", return_value=Refusing):
            self.assertTrue(app._copy_file_permissions(self.path, temp))

    def test_temp_that_could_not_get_the_permissions_warns_before_writing(self):
        self.write_old_file()
        self.gui.results_text = mock.Mock()
        with mock.patch.object(app, "_copy_file_permissions", return_value=False):
            with mock.patch.object(app, "export_db_text", side_effect=ValueError("boom")):
                self.export(_mixed(3))
        line = self.gui.results_text.insert.call_args[0][1]
        self.assertIn("temporary file the old file's permissions", line)

    def test_link_target_is_updated_and_the_link_stays(self):
        real_dir = os.path.join(self.folder, "real")
        os.mkdir(real_dir)
        real = os.path.join(real_dir, "data.csv")
        with open(real, "wb") as handle:
            handle.write(OLD)
        try:
            os.symlink(real, self.path)
        except OSError:
            self.skipTest("this account cannot create symbolic links")
        self.export(_mixed(3))
        self.assert_success()
        self.assertTrue(os.path.islink(self.path))
        with open(real, "rb") as handle:
            self.assertNotEqual(handle.read(), OLD)

    def test_link_is_resolved_for_the_temp_file_and_the_swap(self):
        """Same check without the right to create links."""
        real_dir = os.path.join(self.folder, "real")
        os.mkdir(real_dir)
        real = os.path.join(real_dir, "data.csv")
        for path in (real, self.path):
            with open(path, "wb") as handle:
                handle.write(OLD)
        link = self.path
        with mock.patch.object(app.os.path, "islink", lambda p: p == link), mock.patch.object(
            app.os.path, "realpath", lambda p: real if p == link else p
        ):
            handle, temp = app._create_export_temp_file(link)
            with handle:
                handle.write(b"new")
            self.assertEqual(os.path.dirname(temp), real_dir)
            app._replace_export_with_retry(temp, link)
        with open(real, "rb") as written:
            self.assertEqual(written.read(), b"new")
        self.assertEqual(self.read(), OLD)


@unittest.skipUnless(sys.platform == "win32", "Windows path length limit")
class LongPathTests(_Case):
    """Any path plain open() can write (up to 259 characters) can be exported to."""

    LENGTHS = (230, 243, 248, 255, 259)

    def long_name(self, folder: str, length: int, ext: str) -> str:
        path = os.path.join(folder, "n" * (length - len(folder) - 1 - len(ext)) + ext)
        self.assertEqual(len(path), length)
        return path

    def check_csv(self, path):
        folder = os.path.dirname(path)
        self.path = self.dialog.return_value = path
        for _twice in (1, 2):  # new file, then over an existing one
            self.messagebox.reset_mock()
            self.export(_mixed(3))
            self.assert_success()
            self.assertEqual(os.listdir(folder), [os.path.basename(path)])
        os.remove(path)

    def check_excel_temp(self, path):
        for _twice in (1, 2):
            handle, temp = app._create_export_temp_file(path)
            with handle:
                handle.write(b"workbook")
            self.assertIsNone(app._replace_export_with_retry(temp, path))
            self.assertEqual(os.listdir(os.path.dirname(path)), [os.path.basename(path)])
        os.remove(path)

    def test_long_file_name(self):
        for length in self.LENGTHS:
            for ext in (".csv", ".csv.gz", ".zip", ".tar.gz", ".xlsx"):
                with self.subTest(length=length, ext=ext):
                    path = self.long_name(self.folder, length, ext)
                    with open(path, "wb"):
                        pass  # plain open() can write it
                    os.remove(path)
                    check = self.check_excel_temp if ext == ".xlsx" else self.check_csv
                    check(path)

    def test_long_folder_with_a_short_name(self):
        folder = os.path.join(self.folder, "d" * (246 - len(self.folder) - 1))
        os.mkdir(folder)
        for name in ("a.csv", "a.csv.gz", "a.zip", "a.xlsx"):
            with self.subTest(name=name):
                path = os.path.join(folder, name)
                check = self.check_excel_temp if name == "a.xlsx" else self.check_csv
                check(path)

    def test_error_names_the_chosen_path(self):
        self.path = self.dialog.return_value = self.long_name(self.folder, 255, ".csv")
        self.write_old_file()
        with mock.patch.object(app, "EXPORT_REPLACE_RETRY_DELAYS", ()):
            with mock.patch.object(app.os, "replace", side_effect=PermissionError(13, "x")):
                self.export(_mixed(3))
        message = self.messagebox.showerror.call_args[0][1]
        self.assertIn(self.path, message)
        self.assertNotIn("\\\\?\\", message)
        self.assertEqual(self.read(), OLD)


if __name__ == "__main__":
    unittest.main()
