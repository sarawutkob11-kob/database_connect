"""S2: small open items (np.float64, export cancel / paths / permissions,
closing, Connect, PostgreSQL lost connection, handoff pipe handle). Fake
drivers, fake server and temp folders only."""

import os
import subprocess
import sys
import tempfile
import threading
import unittest
from typing import Any
from unittest import mock

import numpy as np
from openpyxl import load_workbook
from openpyxl.worksheet._writer import ALL_TEMP_FILES

TESTS_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(TESTS_DIR))
if TESTS_DIR not in sys.path:
    sys.path.append(TESTS_DIR)

import database_connect_gui as app  # noqa: E402
import handoff_windows  # noqa: E402
import test_r27_preping as r27  # noqa: E402  (module only)
import test_t41_connect_background as t41  # noqa: E402  (module only)
import test_x2_export_excel_close as x2close  # noqa: E402  (module only)


class FormatFloatTests(unittest.TestCase):
    def test_numpy_float64_like_float(self) -> None:
        for value, expected in (
            (1.5, "1.5"),
            (1e20, "100000000000000000000"),
            (float("inf"), "Infinity"),
        ):
            with self.subTest(value):
                self.assertEqual(app.format_db_value(np.float64(value)), expected)
                self.assertEqual(app.format_db_value(value), expected)


class DisplayPathTests(unittest.TestCase):
    def test_long_path_prefix_is_hidden(self) -> None:
        for shown, path in (
            ("C:\\a\\b.tmp.xlsx", "\\\\?\\C:\\a\\b.tmp.xlsx"),
            ("\\\\server\\share\\b", "\\\\?\\UNC\\server\\share\\b"),
            ("C:/a/b.xlsx", "C:/a/b.xlsx"),
        ):
            with self.subTest(path):
                self.assertEqual(app._display_path(path), shown)


@unittest.skipUnless(os.name == "nt", "Windows access lists")
class BlockedInheritanceTests(unittest.TestCase):
    def acl_of(self, path: str) -> str:
        script = f"(Get-Acl -LiteralPath '{path}').AreAccessRulesProtected"
        return subprocess.run(
            ["powershell", "-NoProfile", "-Command", script],
            capture_output=True,
            text=True,
            check=True,
        ).stdout.strip()

    def test_new_file_keeps_blocked_inheritance(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            old, new = os.path.join(folder, "old"), os.path.join(folder, "new")
            for path in (old, new):
                open(path, "wb").close()
            subprocess.run(["icacls", old, "/inheritance:d"], capture_output=True, check=True)
            self.assertEqual(self.acl_of(old), "True")
            self.assertTrue(app._copy_file_permissions(old, new))
            self.assertEqual(self.acl_of(new), "True")


class ExportWriterTests(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = os.path.join(folder.name, "out.tmp")
        self.before = set(ALL_TEMP_FILES)

    def left_over(self) -> list:
        return [path for path in set(ALL_TEMP_FILES) - self.before if os.path.exists(path)]

    def write_rows(self, writer: Any, count: int) -> None:
        ws = app._create_export_sheet(writer, "S", count, 3)
        for number in range(count):
            app._append_export_row(ws, [number, str(number * 7919), number / 7])
        app._finish_export_sheet(ws)

    def test_cancel_stops_in_the_middle_of_saving_one_sheet(self) -> None:
        cancel = threading.Event()
        written = []

        class Handle:
            def __init__(self, handle: Any) -> None:
                self.handle = handle

            def write(self, data: bytes) -> int:
                written.append(len(data))
                if sum(written) > 20_000:
                    cancel.set()  # part way through the big sheet
                return self.handle.write(data)

            def __getattr__(self, name: str) -> Any:
                return getattr(self.handle, name)

        with open(self.path, "wb") as handle:
            with self.assertRaises(app._ExportCancelled):
                with app._excel_writer_saved_on_success(Handle(handle), cancel) as writer:
                    self.write_rows(writer, 20_000)
        self.assertLess(sum(written), 60_000)  # the whole file is several times that
        self.assertEqual(self.left_over(), [])

    def test_discarded_export_is_not_saved(self) -> None:
        with open(self.path, "wb") as handle:
            with app._excel_writer_saved_on_success(handle) as writer:
                self.write_rows(writer, 3)
                writer.book._export_discard = True
        self.assertEqual(os.path.getsize(self.path), 0)
        self.assertEqual(self.left_over(), [])


class CloseDuringExcelExportTests(x2close.CloseDuringExportTests):
    """Reuses the X2 harness; its own tests are not run again."""

    def test_close_while_the_replace_is_blocked_keeps_and_logs_the_temp(self) -> None:
        def blocked(*_args: Any) -> None:
            self.hold(self.cancel_event)
            raise PermissionError(13, "locked")

        # the harness check that no temp file is left does not apply here
        self.assert_no_temp_left = lambda: None
        folder = os.path.dirname(self.export_path)
        make_stub = self.make_stub

        def stub_with_run_log() -> Any:
            stub = make_stub()
            stub._log_dir, stub._log_buffer = folder, ""
            stub._log_lock = threading.Lock()
            stub._log_file_label = mock.Mock()  # a widget: must not be touched
            self.label = stub._log_file_label
            return stub

        self.make_stub = stub_with_run_log
        with mock.patch.object(app, "_replace_export_with_retry", blocked):
            with self.assertLogs("database_connect_gui", "WARNING") as logs:
                self.start_export(self.jobs(1))
                self.close_and_check()
        (kept,) = [n for n in os.listdir(folder) if n.endswith(".tmp.xlsx")]
        self.assertIn("kept at: ", logs.output[-1])
        self.assertIn(kept, logs.output[-1])
        self.assertNotIn("\\\\?\\", logs.output[-1])
        load_workbook(os.path.join(folder, kept)).close()  # a complete workbook
        with open(self.stub._run_log_path(), encoding="utf-8") as run_log:
            self.assertIn(f"kept at: {os.path.join(folder, '')}", run_log.read())
        self.assertEqual(self.label.method_calls, [])

    def test_done_callback_queued_before_the_close_shows_nothing(self) -> None:
        self.results = {"t": x2close.x2.table(["A"], [[1]])}
        self.reached.set()
        self.cancel_seen = True
        self.start_export(self.jobs(1))
        self.threads[0].join(10)
        self.cancel_event().set()
        for callback, args in self.scheduled:
            callback(*args)
        self.messagebox.showinfo.assert_not_called()
        self.messagebox.showerror.assert_not_called()


for _name in dir(x2close.CloseDuringExportTests):
    if _name.startswith("test_close_") and _name not in vars(CloseDuringExcelExportTests):
        setattr(CloseDuringExcelExportTests, _name, None)


class WithdrawToplevelsTests(unittest.TestCase):
    def test_nested_windows_are_hidden(self) -> None:
        root = app.tk.Tk()
        self.addCleanup(root.destroy)
        root.withdraw()
        outer = app.tk.Toplevel(root)
        inner = app.tk.Toplevel(outer)
        for window in (outer, inner):
            window.geometry("1x1+-3000+-3000")
        root.update()
        app._withdraw_toplevels(root)
        self.assertEqual((outer.state(), inner.state()), ("withdrawn", "withdrawn"))


class ExcelStateTests(unittest.TestCase):
    def test_template_that_is_not_text_is_ignored(self) -> None:
        job = {"query": "select 1", "sql_template": 5, "excel_parameters": {"a": [1, 2]}}
        self.assertEqual(
            app.DatabaseConnectorGUI._excel_state_from_job(job), ("select 1", {}, None)
        )


class ClosedPgSocketTests(unittest.TestCase):
    def test_no_warning_for_a_closed_socket(self) -> None:
        sock = mock.Mock()
        sock.fileno.return_value = -1
        sock.settimeout.side_effect = OSError("bad file descriptor")
        with mock.patch.object(app.logging.Logger, "warning") as warning:
            app._set_pg_socket_timeout(mock.Mock(_usock=sock), 10)
        warning.assert_not_called()


class ConnectThreadTests(t41._AppCase):
    def badge(self) -> Any:
        return next(
            widget
            for widget in t41.walk(self.root)
            if isinstance(widget, app.ttk.Label) and t41.text_of(widget).startswith("●  ")
        )

    def test_connecting_badge_is_not_the_error_colour(self) -> None:
        self.start_connect()
        self.assertTrue(
            self.pump_until(lambda: "Connecting" in t41.text_of(self.badge()), 2)
        )
        self.assertTrue(str(self.badge().cget("style")).startswith("warn."))
        self.finish()

    def test_no_new_thread_does_not_stay_connecting(self) -> None:
        real = threading.Thread

        def thread(*args: Any, **kwargs: Any) -> Any:
            started = real(*args, **kwargs)
            if kwargs.get("target") is app._connect_worker:
                started.start = mock.Mock(side_effect=RuntimeError("can't start new thread"))
            return started

        seen: list = []
        self.answer_error_dialog("แก้ไข", seen)
        with mock.patch.object(app.threading, "Thread", thread):
            self.gui.connect_btn.invoke()
        self.assertTrue(self.pump_until(lambda: seen and not self.toplevels("Connection Error")))
        self.assertFalse(self.gui._connecting)
        self.assertIn("can't start new thread", seen[0]["texts"] + self.log_text())


class LostPgConnectionTests(r27._LimitCase):
    def test_select_after_a_lost_connection_works_at_once(self) -> None:
        execute = self.server._execute

        def lost(sql: str, session: Any) -> Any:
            if sql.startswith("begin"):
                self.server._execute = execute
                raise OSError("server closes the connection")
            return execute(sql, session)

        self.gui.engine.dispose()  # a new connection: "begin" comes after check-out
        self.server._execute = lost
        with self.assertRaisesRegex(Exception, "network error"):
            self.gui.read_sql_dataframe("select 'first'")
        self.assertEqual(self.gui._pg_queries, {})
        self.assertEqual(len(self.gui.read_sql_dataframe("select 'second'")), 1)


class CsvCloseWarningTests(unittest.TestCase):
    def test_csv_writer_that_does_not_stop_is_logged(self) -> None:
        gui = mock.Mock(_connecting=False, _connect_closing=None, _excel_export=None)
        gui._is_busy.return_value = False
        gui.saved_profiles = {}
        gui._csv_export_thread.is_alive.return_value = True
        with mock.patch.object(app.messagebox, "askyesno", return_value=True):
            with self.assertLogs("database_connect_gui", "WARNING") as logs:
                app.DatabaseConnectorGUI.on_closing(gui)
        self.assertIn("temporary file may remain", logs.output[-1])
        gui.root.destroy.assert_called_once_with()
        (text,), options = gui._write_run_log.call_args
        self.assertIn("temporary file may remain", text)
        self.assertEqual(options, {"refresh_label": False})


class RunLogLabelTests(unittest.TestCase):
    def test_only_the_default_call_touches_the_file_label(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            gui = app.DatabaseConnectorGUI.__new__(app.DatabaseConnectorGUI)
            gui._log_dir, gui._log_buffer = folder, ""
            gui._log_lock = threading.Lock()
            gui._log_file_label = mock.Mock()
            gui._write_run_log("half a ")
            worker = threading.Thread(target=app._warn_while_closing, args=(gui, "closing"))
            with self.assertLogs("database_connect_gui", "WARNING"):
                worker.start()
                worker.join(10)
            gui._log_file_label.config.assert_not_called()
            gui._write_run_log("normal line\n")
            gui._log_file_label.config.assert_called_once()
            with open(gui._run_log_path(), encoding="utf-8") as run_log:
                lines = [line.split(" | ", 1)[1] for line in run_log.read().splitlines()]
        self.assertEqual(lines, ["half a", "\u26a0\ufe0f closing", "normal line"])


class _FailingPipe:
    def __init__(self) -> None:
        self.closed: list = []

    def create_server(self, _name: str, _sddl: str) -> tuple:
        return 7, 0

    def connect(self, _handle: int) -> int:
        return 1234

    def disconnect(self, _handle: int) -> None:
        pass

    def close(self, handle: int) -> None:
        self.closed.append(handle)


class PipeHandleTests(unittest.TestCase):
    def test_listener_that_gives_up_closes_its_handle_once(self) -> None:
        api = _FailingPipe()
        server = handoff_windows.HandoffPipeServer(api, "name", "sddl", lambda data: data)
        self.assertEqual(server.start(), 0)
        server._thread.join(10)
        self.assertEqual(api.closed, [7])
        self.assertTrue(server.stop())
        self.assertEqual(api.closed, [7])


if __name__ == "__main__":
    unittest.main()
