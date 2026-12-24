"""T41: Connect runs in the background (AC-52 to AC-60).

The real program (hidden Tk root, real `_poll_events`, Stop/banner polls and
Connection Error dialog) runs on files in a temp folder. `create_engine` is a
gate that hangs until the test releases it and then gives a throwaway SQLite
engine or an error; AC-60 uses the fake PostgreSQL server instead.
"""

import gc
import json
import os
import subprocess
import sys
import tempfile
import textwrap
import threading
import time
import unittest
from typing import Any, Callable, List, Optional
from unittest import mock

TESTS_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, TESTS_DIR)
sys.path.insert(0, os.path.dirname(TESTS_DIR))

from sqlalchemy import create_engine as real_create_engine  # noqa: E402
from sqlalchemy import event  # noqa: E402
from sqlalchemy.pool import QueuePool  # noqa: E402

import database_connect_gui as app  # noqa: E402
from _fake_pg import SILENT_AFTER_READY, FakePgServer  # noqa: E402
from handoff_protocol import HandoffRequest, HandoffStatus  # noqa: E402

tk = app.tk

MAIN, OTHER = "FAKE_MAIN", "FAKE_OTHER"
OLD_PW, NEW_PW = "OldFake#1", "NewFake#2"


def sqlite_engine(**_kwargs: Any) -> Any:
    return real_create_engine(
        "sqlite://", poolclass=QueuePool, connect_args={"check_same_thread": False}
    )


class Gate:
    """Stand-in for create_engine: every call waits for release() / fail()."""

    def __init__(self) -> None:
        self.calls: List[dict] = []

    def __call__(self, url: Any, **kwargs: Any) -> Any:
        call = {
            "url": str(url),
            "thread": threading.current_thread(),
            "go": threading.Event(),
            "error": None,
            "disposed": threading.Event(),
        }
        self.calls.append(call)
        if not call["go"].wait(20):
            raise TimeoutError("gate never released")
        if call["error"] is not None:
            raise call["error"]
        engine = sqlite_engine()
        dispose = engine.dispose

        def tracked_dispose(*args: Any, **kw: Any) -> None:
            call["disposed"].set()
            dispose(*args, **kw)

        engine.dispose = tracked_dispose
        call["engine"] = engine
        return engine

    def release(self, index: int = -1) -> None:
        self.calls[index]["go"].set()

    def fail(self, error: BaseException, index: int = -1) -> None:
        self.calls[index]["error"] = error
        self.release(index)


def walk(widget: Any):
    for child in widget.winfo_children():
        yield child
        yield from walk(child)


def text_of(widget: Any) -> str:
    try:
        return str(widget.cget("text"))
    except tk.TclError:
        return ""


def state_of(widget: Any) -> str:
    return str(widget.cget("state"))


def write_files(folder: str) -> None:
    profile = {
        "db_type": "PostgreSQL",
        "db_user": "fake_user",
        "db_password": OLD_PW,
        "db_host": "fake.invalid",
        "db_port": "5432",
        "db_name": "fake_db",
        "sql_query": "SELECT 1",
    }
    jobs = [{"name": "FAKE_JOB", "profile": MAIN, "query": "SELECT 1"}]
    groups = [
        {"name": "FAKE_GROUP", "profile": MAIN, "scripts": [{"name": "S1", "query": "SELECT 1"}]}
    ]
    for name, data in (
        ("db_profiles.json", {MAIN: profile, OTHER: profile, "last_used_profile": MAIN}),
        ("saved_jobs.json", jobs),
        ("script_groups.json", {"version": 1, "groups": groups}),
    ):
        with open(os.path.join(folder, name), "w", encoding="utf-8") as handle:
            json.dump(data, handle)


class _AppCase(unittest.TestCase):
    def setUp(self) -> None:
        try:
            self.root = tk.Tk()
        except tk.TclError as error:  # pragma: no cover - no display
            self.skipTest(f"Tk not available: {error}")
        self.root.withdraw()
        self.tk_errors: List[str] = []
        self.root.report_callback_exception = lambda _e, value, _t: self.tk_errors.append(
            repr(value)
        )
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = tmp.name
        write_files(tmp.name)
        self.messagebox, self.filedialog = mock.Mock(), mock.Mock()
        self.messagebox.askyesno.return_value = False
        self.gate = Gate()
        self._patch("APP_DIR", tmp.name)
        self._patch("__file__", os.path.join(tmp.name, "database_connect_gui.py"))
        self._patch("messagebox", self.messagebox)
        self._patch("filedialog", self.filedialog)
        self._patch("create_engine", self.gate)
        self.addCleanup(self._destroy_app)  # runs before the patches are removed
        self.gui = app.DatabaseConnectorGUI(self.root)
        self.gui.debug_mode.set(False)
        self.assertEqual(self.gui.profile_combo.get(), MAIN)

    def _patch(self, name: str, value: Any) -> None:
        patcher = mock.patch.object(app, name, value, create=True)
        patcher.start()
        self.addCleanup(patcher.stop)

    def _destroy_app(self) -> None:
        for call in self.gate.calls:
            call["go"].set()
        self.pump_until(lambda: not self.gui._connecting, 5)
        try:
            for timer in self.root.tk.splitlist(self.root.tk.call("after", "info")):
                self.root.tk.call("after", "cancel", timer)
            self.root.destroy()
        except tk.TclError:
            pass
        if getattr(tk, "_default_root", None) is self.root:
            tk._default_root = None
        self.gui = None
        gc.collect()  # Tk variables must be freed on this thread
        self.assertEqual(self.tk_errors, [])

    # ---- helpers -----------------------------------------------------------
    def pump(self, seconds: float) -> None:
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            self.root.update()
            time.sleep(0.01)

    def pump_until(self, done: Callable[[], Any], timeout: float = 5.0) -> bool:
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            self.root.update()
            if done():
                return True
            time.sleep(0.01)
        return False

    def start_connect(self) -> dict:
        """Press Connect and return the create_engine call now hanging."""
        count = len(self.gate.calls)
        self.gui.connect_btn.invoke()
        self.assertTrue(self.pump_until(lambda: len(self.gate.calls) == count + 1))
        return self.gate.calls[-1]

    def finish(self, error: Optional[BaseException] = None) -> None:
        if error is None:
            self.gate.release()
        else:
            self.gate.fail(error)
        self.assertTrue(self.pump_until(lambda: not self.gui._connecting))

    def connect_old(self) -> Any:
        self.start_connect()
        self.finish()
        self.messagebox.reset_mock()
        return self.gui.engine

    def set_entry(self, widget: Any, value: str) -> None:
        widget.delete(0, tk.END)
        widget.insert(0, value)

    def log_text(self) -> str:
        return self.gui.results_text.get("1.0", tk.END)

    def toplevels(self, title: str = "") -> List[Any]:
        found = [w for w in walk(self.root) if isinstance(w, tk.Toplevel)]
        return [w for w in found if not title or w.title() == title]

    def status(self) -> str:
        return text_of(self.gui.status_label)

    def answer_error_dialog(self, choose: str, seen: List[dict]) -> None:
        """Press the button containing `choose` once the real dialog is open."""

        def attempt() -> None:
            for dialog in self.toplevels("Connection Error"):
                buttons = [w for w in walk(dialog) if isinstance(w, app.ttk.Button)]
                seen.append(
                    {
                        "buttons": [text_of(b) for b in buttons],
                        "texts": " ".join(text_of(w) for w in walk(dialog)),
                        "connecting": self.gui._connecting,
                        "connect_btn": state_of(self.gui.connect_btn),
                    }
                )
                next(b for b in buttons if choose in text_of(b)).invoke()
                return
            self.root.after(20, attempt)

        self.root.after(20, attempt)


class ResponsiveTests(_AppCase):
    def test_ac52_event_loop_runs_and_worker_stays_off_tk(self) -> None:
        touched: List[str] = []
        tkinter_dir = os.path.dirname(tk.__file__)

        def profile(frame: Any, what: str, arg: Any) -> None:
            if what == "call":
                if frame.f_code.co_filename.startswith(tkinter_dir):
                    touched.append(frame.f_code.co_name)
                elif isinstance(frame.f_locals.get("self"), app.DatabaseConnectorGUI):
                    touched.append(f"gui.{frame.f_code.co_name}")
            elif what == "c_call":
                if type(getattr(arg, "__self__", None)).__name__ == "tkapp":
                    touched.append(f"tkapp.{arg.__name__}")

        gc.collect()
        threading.setprofile(profile)
        self.addCleanup(threading.setprofile, None)
        ran: List[float] = []
        started = time.monotonic()
        self.root.after(100, lambda: ran.append(time.monotonic() - started))
        call = self.start_connect()
        self.assertTrue(self.pump_until(lambda: ran, 1.0))
        self.assertLess(ran[0], 1.0)
        self.assertIsNot(call["thread"], threading.main_thread())
        self.assertTrue(call["thread"].daemon)
        self.finish()
        call["thread"].join(5)
        self.assertEqual(touched, [])

        # the detector itself works: a thread entering tkinter is recorded
        control = threading.Thread(target=self.gui.status_label._options, args=({},))
        control.start()
        control.join(5)
        self.assertTrue(touched)


class OutcomeTests(_AppCase):
    def test_ac53_success_sql_server_log_order_popup_and_binding(self) -> None:
        old = self.connect_old()
        old_call = self.gate.calls[-1]

        def connection_string(*_args: Any) -> str:
            self.gui.sqlserver_odbc_driver = "ODBC Driver 18 for SQL Server"
            return "mssql+pyodbc:///?odbc_connect=fake"

        self.gui.db_type.set("Microsoft SQL Server")
        self.set_entry(self.gui.db_password, NEW_PW)
        self.gui.results_text.delete("1.0", tk.END)
        at_popup: List[tuple] = []
        self.messagebox.showinfo.side_effect = lambda *a, **k: at_popup.append(
            (
                self.gui._connecting,
                self.status(),
                state_of(self.gui.execute_btn),
                state_of(self.gui.inspect_btn),
                state_of(self.gui.connect_btn),
                self.log_text(),
            )
        )
        with mock.patch.object(self.gui, "get_connection_string", connection_string):
            self.start_connect()
            self.finish()

        lines = [line for line in self.log_text().splitlines() if line.strip()]
        self.assertEqual(
            lines[:2],
            [
                "Connecting to Microsoft SQL Server database...",
                "✅ Successfully connected to Microsoft SQL Server database: fake_db",
            ],
        )
        self.assertIn("ODBC Driver 18 for SQL Server", lines[2])
        self.assertEqual(len(lines), 3)
        self.messagebox.showinfo.assert_called_once_with(
            "Success", "Connected to Microsoft SQL Server database successfully!"
        )
        connecting, status, execute, inspect, connect, log = at_popup[0]
        self.assertEqual(
            (connecting, status, execute, inspect, connect),
            (False, "✅ Connected (Microsoft SQL Server)", "normal", "normal", "normal"),
        )
        self.assertEqual(log, self.log_text())  # nothing is logged after the popup
        engine = self.gate.calls[-1]["engine"]
        self.assertIs(self.gui.engine, engine)
        self.assertIsNot(engine, old)
        self.assertEqual(self.gui._connected_password_for(engine), NEW_PW)
        self.assertEqual(self.gui._run_target.info.db_type, "Microsoft SQL Server")
        self.assertTrue(old_call["disposed"].is_set())
        # Stop can see queries of the new engine, and the probe left nothing behind
        self.assertEqual(self.gui._active_db_connections, {})
        with engine.connect():
            self.assertEqual(len(self.gui._active_db_connections), 1)

    def _fail_after_old_connection(self, button: str, seen: List[dict]) -> None:
        self.connect_old()
        self.set_entry(self.gui.db_password, NEW_PW)
        self.answer_error_dialog(button, seen)
        self.start_connect()
        self.finish(RuntimeError(f"login failed for fake_user/{NEW_PW}"))
        self.assertTrue(self.pump_until(lambda: seen and not self.toplevels("Connection Error")))

    def test_ac54_failure_then_retry_starts_another_background_connect(self) -> None:
        seen: List[dict] = []
        self.connect_old()
        old_call = self.gate.calls[-1]
        self.set_entry(self.gui.db_password, NEW_PW)
        self.answer_error_dialog("ลองใหม่", seen)
        self.start_connect()
        self.finish(RuntimeError(f"login failed for fake_user/{NEW_PW}"))

        self.assertTrue(old_call["disposed"].is_set())
        self.assertIsNone(self.gui.engine)
        self.assertIsNone(self.gui._run_target)
        self.assertEqual(
            seen[0]["buttons"], ["แก้ไขข้อมูลเชื่อมต่อ", "↻  ลองใหม่"]
        )
        self.assertEqual((seen[0]["connecting"], seen[0]["connect_btn"]), (False, "normal"))
        self.assertIn("login failed", seen[0]["texts"])
        self.assertNotIn(NEW_PW, seen[0]["texts"] + self.log_text())
        self.assertIn("❌ Connection Error:", self.log_text())

        # retry: a third create_engine call hangs while the event loop keeps running
        self.assertTrue(self.pump_until(lambda: len(self.gate.calls) == 3, 2))
        self.assertEqual(self.status(), "⏳ Connecting...")
        ran: List[bool] = []
        self.root.after(50, lambda: ran.append(True))
        self.assertTrue(self.pump_until(lambda: ran, 1.0))
        self.finish()
        self.assertEqual(self.status(), "✅ Connected (PostgreSQL)")

    def test_ac54_failure_then_edit_opens_details_without_reconnecting(self) -> None:
        self.assertFalse(self.gui.creds_expanded)
        seen: List[dict] = []
        self._fail_after_old_connection("แก้ไข", seen)
        self.pump(0.2)
        self.assertTrue(self.gui.creds_expanded)
        self.assertEqual(len(self.gate.calls), 2)
        self.assertEqual(self.status(), "❌ Connection Failed")
        for name, expected in (
            ("execute_btn", "disabled"),
            ("inspect_btn", "disabled"),
            ("connect_btn", "normal"),
        ):
            self.assertEqual(state_of(getattr(self.gui, name)), expected, name)
        self.pump(0.4)  # the 300 ms poll keeps the same states
        self.assertEqual(state_of(self.gui.execute_btn), "disabled")

    def test_ac55_status_and_buttons_change_at_once(self) -> None:
        self.connect_old()
        self.gui.connect_database()  # no event loop turn before the checks
        self.assertEqual(self.status(), "⏳ Connecting...")
        for name in ("connect_btn", "execute_btn", "inspect_btn", "profile_combo"):
            self.assertEqual(state_of(getattr(self.gui, name)), "disabled", name)
        self.assertTrue(self.pump_until(lambda: len(self.gate.calls) == 2))
        self.pump(0.4)
        self.assertEqual(state_of(self.gui.connect_btn), "disabled")
        self.finish()
        self.assertEqual(state_of(self.gui.connect_btn), "normal")


class OpenDialogTests(_AppCase):
    def test_edit_job_stays_modal_after_the_connection_error_closes(self) -> None:
        # Edit Job can be opened while Connect waits; it saves by list index, so
        # the main window must not become usable behind it
        self.root.geometry("1200x800+40+40")
        self.root.deiconify()
        self.pump(0.3)
        seen: List[dict] = []
        self.start_connect()
        self.gui.edit_job(0)
        self.pump(0.2)
        edit = self.toplevels()[-1]
        self.assertIs(self.root.grab_current(), edit)
        self.answer_error_dialog("แก้ไข", seen)
        self.gate.fail(RuntimeError("boom"))
        self.assertTrue(self.pump_until(lambda: seen and not self.toplevels("Connection Error")))
        self.assertTrue(edit.winfo_exists())
        self.assertIs(self.root.grab_current(), edit)


    def _show_window(self) -> None:
        self.root.geometry("1200x800+40+40")
        self.root.deiconify()
        self.pump(0.3)

    def _button(self, window: Any, label: str) -> Any:
        return next(
            w for w in walk(window) if isinstance(w, app.ttk.Button) and label in text_of(w)
        )

    def test_save_after_failed_connect_keeps_every_job(self) -> None:
        self._show_window()
        self.gui.saved_jobs = [
            {"name": n, "profile": MAIN, "query": f"SELECT '{n}'"} for n in "ABC"
        ]
        self.gui.update_jobs_list()
        seen: List[dict] = []
        self.start_connect()
        self.gui.edit_job(1)
        self.pump(0.2)
        edit = self.toplevels()[-1]
        self.answer_error_dialog("แก้ไข", seen)
        self.gate.fail(RuntimeError("boom"))
        self.assertTrue(self.pump_until(lambda: seen and not self.toplevels("Connection Error")))
        # the grab is what keeps the user's clicks off the main window (delete A)
        self.assertIs(self.root.grab_current(), edit)

        query = next(w for w in walk(edit) if isinstance(w, tk.Text))
        query.delete("1.0", tk.END)
        query.insert("1.0", "SELECT 'B edited'")
        self._button(edit, "Save Changes").invoke()
        self.assertFalse(edit.winfo_exists())
        self.assertIsNone(self.root.grab_current())
        expected = [("A", "SELECT 'A'"), ("B", "SELECT 'B edited'"), ("C", "SELECT 'C'")]
        with open(os.path.join(self.folder, "saved_jobs.json"), encoding="utf-8") as handle:
            stored = json.load(handle)
        self.assertEqual([(j["name"], j["query"]) for j in stored], expected)

    def test_load_excel_from_edit_job_gets_the_grab_back_then_edit_job(self) -> None:
        self._show_window()
        workbook = os.path.join(self.folder, "values.xlsx")
        app.pd.DataFrame({"ID": [1, 2]}).to_excel(workbook, index=False)
        self.filedialog.askopenfilename.return_value = workbook
        seen: List[dict] = []
        grabs: List[Any] = []
        self.start_connect()
        self.gui.edit_job(0)
        self.pump(0.2)
        edit = self.toplevels()[-1]

        def in_load_excel() -> None:  # runs inside the Load Excel wait loop
            excel = self.toplevels("Load Excel SQL Parameters")
            if not excel:
                self.root.after(20, in_load_excel)
                return
            self.answer_error_dialog("แก้ไข", seen)
            self.gate.fail(RuntimeError("boom"))

            def after_error() -> None:
                if not seen or self.toplevels("Connection Error"):
                    self.root.after(20, after_error)
                    return
                # On a slow machine this timer can run in the same Tk pass as the
                # button press, before ui_dialog returns the grab. A timer set
                # now runs in a later pass, after wait_window has returned.
                self.root.after(1, read_grab)

            def read_grab() -> None:
                grabs.append((self.root.grab_current(), excel[0]))
                excel[0].destroy()

            self.root.after(100, after_error)

        self.root.after(100, in_load_excel)
        watchdog = self.root.after(8000, lambda: [w.destroy() for w in self.toplevels()])
        self._button(edit, "Load Excel").invoke()
        self.root.after_cancel(watchdog)
        self.assertIs(grabs[0][0], grabs[0][1])
        self.assertTrue(edit.winfo_exists())
        self.assertIs(self.root.grab_current(), edit)
        self.assertIs(self.gui.root, self.root)

    def test_ui_dialog_returns_the_grab_only_to_a_visible_holder(self) -> None:
        self._show_window()

        def ask(press: str, meanwhile: Callable[[], None] = lambda: None) -> Any:
            def attempt() -> None:
                dialogs = self.toplevels("T41 question")
                if not dialogs:
                    self.root.after(20, attempt)
                    return
                meanwhile()
                self._button(dialogs[0], press).invoke()

            self.root.after(20, attempt)
            return app.ui_dialog(
                self.root,
                "T41 question",
                "heading",
                buttons=(("cancel", False, "secondary"), ("run", True, "primary")),
                cancel_value=False,
            )

        # nothing held the grab (Run confirm, Export): same result, no grab left
        self.assertIs(ask("run"), True)
        self.assertIsNone(self.root.grab_current())
        self.assertIs(ask("cancel"), False)
        self.assertIsNone(self.root.grab_current())
        for change in ("withdraw", "destroy"):
            with self.subTest(change):
                holder = tk.Toplevel(self.root)
                self.pump(0.2)
                holder.grab_set()
                self.assertIs(ask("run", getattr(holder, change)), True)
                self.assertIsNone(self.root.grab_current())
                if holder.winfo_exists():
                    holder.destroy()


class BlockedWhileConnectingTests(_AppCase):
    def test_ac56_every_entry_point_starts_nothing(self) -> None:
        old = self.connect_old()
        used: List[int] = []
        event.listen(old, "checkout", lambda *_a: used.append(1))
        self.gui.show_script_groups_dialog()
        self.pump(0.2)
        window = self.gui._script_groups_window
        buttons = {
            text_of(w): w
            for w in walk(window)
            if isinstance(w, app.ttk.Button)
            and ("Run " in text_of(w) or text_of(w).endswith("Export Group to Excel"))
        }
        self.assertEqual(len(buttons), 3)
        group = self.gui.script_groups[0]
        job = self.gui.saved_jobs[0]
        self.filedialog.reset_mock()

        self.start_connect()
        windows = len(self.toplevels())
        for name, button in buttons.items():
            self.assertEqual(str(button.cget("state")), "disabled", name)
        self.assertTrue(self.gui._job_run_buttons)  # the ▶ on each Job card
        for button in self.gui._job_run_buttons:
            self.assertEqual(state_of(button), "disabled")
        self.gui.results_text.delete("1.0", tk.END)
        self.assertTrue(self.gui.sql_context.bind("<Control-Return>"))
        entry_points = {
            "Run button": self.gui.execute_btn.invoke,
            "execute_query": self.gui.execute_query,
            "Ctrl+Enter": lambda: self.gui._on_sql_ctrl_enter(None),
            "Tables": self.gui.list_tables,
            "Export": self.gui.export_jobs_to_excel,
            "Export Group": lambda: self.gui.export_jobs_to_excel(jobs_override=[job]),
            "Run Job": lambda: self.gui.run_job(job),
            "Run all": self.gui.run_selected_job,
            "Run Group": lambda: self.gui.run_selected_job(jobs_override=[job]),
            "Run Script": lambda: self.gui.run_group_script(group, 0, MAIN),
            "Connect again": self.gui.connect_database,
            "Connect button": self.gui.connect_btn.invoke,
            "new profile": self.gui.new_profile_dialog,
            "save profile": self.gui.save_profile_dialog,
            "delete profile": self.gui.delete_profile,
        }
        with open(os.path.join(self.folder, "db_profiles.json"), "rb") as handle:
            profiles_before = handle.read()
        for name, action in entry_points.items():
            with self.subTest(name):
                action()
                self.root.update()
                self.assertEqual(len(self.gate.calls), 2)
                self.assertEqual(len(self.toplevels()), windows)
                self.assertFalse(getattr(self.gui, "_running_job_ids", None))
                self.assertFalse(self.gui._batch_running)
                self.assertEqual(used, [])
                if "button" not in name:  # disabled buttons do not even call
                    self.assertIn("ทำไม่ได้ระหว่างที่มีงานรันอยู่", self.log_text())
                self.gui.results_text.delete("1.0", tk.END)
        self.gui.profile_combo.set(OTHER)
        self.gui.on_profile_selected()
        self.assertEqual(self.gui.profile_combo.get(), MAIN)
        self.assertEqual(self.gui._active_profile, MAIN)
        request = HandoffRequest("req-t41", OTHER, "FAKE_GROUP", None)
        self.assertIs(self.gui._apply_handoff_request(request), HandoffStatus.BUSY)
        self.assertEqual(self.gui.profile_combo.get(), MAIN)
        with open(os.path.join(self.folder, "db_profiles.json"), "rb") as handle:
            self.assertEqual(handle.read(), profiles_before)
        self.assertEqual(self.messagebox.mock_calls, [])
        self.assertEqual(self.filedialog.mock_calls, [])

        self.finish()
        self.pump(0.4)
        self.assertEqual(len(self.gate.calls), 2)
        self.assertFalse(self.gui._handoff_ui_blocked())
        for name, button in buttons.items():
            if name != "▶  Run Script":  # needs a selected Script
                self.assertEqual(str(button.cget("state")), "normal", name)

    def test_ac57_values_are_those_at_the_press(self) -> None:
        self.connect_old()
        jobs = [dict(j) for j in self.gui.saved_jobs]
        self.set_entry(self.gui.db_password, NEW_PW)
        call = self.start_connect()
        url = call["url"]
        self.set_entry(self.gui.db_host, "edited.invalid")
        self.set_entry(self.gui.db_name, "edited_db")
        self.set_entry(self.gui.db_password, "Edited#3")
        self.gui.db_type.set("MySQL")
        self.finish()

        self.assertIs(self.gui.engine, call["engine"])
        self.assertIn("fake.invalid:5432/fake_db", url)
        self.assertEqual(
            self.gui._run_target.info,
            app.ConnectionInfo(MAIN, "PostgreSQL", "fake_user", "fake.invalid", "5432", "fake_db"),
        )
        self.assertEqual(self.gui._connected_password_for(self.gui.engine), NEW_PW)
        self.assertEqual(self.gui.profile_combo.get(), MAIN)
        self.assertEqual(self.gui._active_profile, MAIN)
        self.assertEqual(self.gui.saved_jobs, jobs)
        self.assertEqual(self.status(), "✅ Connected (PostgreSQL)")
        self.pump(0.7)  # target summary refreshes every 500 ms
        self.assertTrue(
            any(app._TARGET_MISMATCH_NOTE in text_of(w) for w in walk(self.root)),
            "no Details-differ warning",
        )

    def test_ac58_no_stop_and_no_running_banner(self) -> None:
        # the banner is only removed again from a mapped window: show it off screen
        self.root.geometry("1200x800+-4000+0")
        self.root.deiconify()
        # find the banner with a simulated run, then let it go away
        self.gui._running_job_ids = {1}
        self.pump(0.7)
        chain = [next(w for w in walk(self.root) if text_of(w).startswith("กำลังรัน"))]
        while chain[-1].master is not self.root:
            chain.append(chain[-1].master)

        def banner_shown() -> bool:
            return all(w.winfo_manager() for w in chain)

        self.assertTrue(banner_shown())
        self.assertEqual(str(self.gui.stop_btn.cget("state")), "normal")
        self.gui._running_job_ids = set()
        self.pump(0.7)
        self.assertFalse(banner_shown())

        self.start_connect()
        self.pump(0.8)  # several Stop (300 ms) and banner (300 ms) polls
        self.assertTrue(self.gui._is_busy())
        self.assertFalse(banner_shown())
        for button in self.gui._stop_buttons:
            self.assertEqual(str(button.cget("state")), "disabled")
        self.gui.stop_running_queries()
        self.assertFalse(self.gui._stop_event.is_set())
        self.assertNotIn("Stop requested", self.log_text())
        self.finish()


class ServerSilentTests(_AppCase):
    def test_ac60_silent_server_ends_in_connection_failed_on_screen(self) -> None:
        server = FakePgServer(SILENT_AFTER_READY)
        self.addCleanup(server.close)
        self._patch("create_engine", real_create_engine)
        self._patch("PG_RESPONSE_TIMEOUT_S", 0.5)
        self.set_entry(self.gui.db_host, "127.0.0.1")
        self.set_entry(self.gui.db_port, str(server.port))
        seen: List[dict] = []
        self.answer_error_dialog("แก้ไข", seen)
        started = time.monotonic()
        self.gui.connect_btn.invoke()
        self.assertTrue(self.pump_until(lambda: seen, 2.5))
        self.assertLess(time.monotonic() - started, 2.5)
        self.assertEqual(self.status(), "❌ Connection Failed")
        self.assertEqual(state_of(self.gui.execute_btn), "disabled")
        self.assertEqual(state_of(self.gui.connect_btn), "normal")
        self.assertIsNone(self.gui.engine)


CLOSE_SCRIPT = textwrap.dedent("""
    import json, os, sys, tempfile, threading, time
    from unittest import mock

    sys.path.insert(0, sys.argv[1])
    import test_t41_connect_background as t41

    app, tk = t41.app, t41.tk
    mode = sys.argv[2]  # success | failure | hanging
    folder = tempfile.mkdtemp(dir=sys.argv[3])
    t41.write_files(folder)
    gate, box, dialogs = t41.Gate(), mock.Mock(), []
    app.APP_DIR = folder
    app.__file__ = os.path.join(folder, "database_connect_gui.py")
    app.messagebox, app.create_engine = box, gate
    app.ui_dialog = lambda *a, **k: dialogs.append(a)
    root = tk.Tk()
    root.withdraw()
    errors = []
    root.report_callback_exception = lambda _e, value, _t: errors.append(repr(value))
    gui = app.DatabaseConnectorGUI(root)
    gui.debug_mode.set(False)
    closed_at = []

    def close():
        closed_at.append(time.monotonic())
        root.tk.call(root.protocol("WM_DELETE_WINDOW"))

    def release_late():
        while not closed_at:
            time.sleep(0.01)
        time.sleep(0.3)  # well after the window is gone
        if mode == "failure":
            gate.fail(RuntimeError("late failure"))
        elif mode == "success":
            gate.release()

    root.after(100, gui.connect_btn.invoke)
    root.after(400, close)
    threading.Thread(target=release_late, daemon=True).start()
    root.mainloop()
    took = time.monotonic() - closed_at[0]
    call = gate.calls[0]
    if mode != "hanging":
        call["thread"].join(5)
    disposed = call["disposed"].wait(5) if mode == "success" else None
    print(json.dumps({
        "close_s": took,
        "alive": call["thread"].is_alive(),
        "disposed": disposed,
        "errors": errors,
        "messagebox": [str(c) for c in box.mock_calls],
        "dialogs": len(dialogs),
    }))
    """)


class CloseWhileConnectingTests(unittest.TestCase):
    def _run(self, mode: str) -> dict:
        with tempfile.TemporaryDirectory() as folder:
            done = subprocess.run(
                [sys.executable, "-c", CLOSE_SCRIPT, TESTS_DIR, mode, folder],
                capture_output=True,
                timeout=60,  # the process must end by itself
                env=dict(os.environ, PYTHONIOENCODING="utf-8"),
            )
        stderr = done.stderr.decode("utf-8", "replace")
        self.assertEqual(done.returncode, 0, stderr)
        self.assertNotIn("Traceback", stderr)
        self.assertNotIn("Exception", stderr)
        self.assertNotIn("invalid command name", stderr)
        report = json.loads(done.stdout.decode("utf-8").splitlines()[-1])
        self.assertLess(report["close_s"], 2.0)
        self.assertEqual(report["errors"], [])
        self.assertEqual(report["messagebox"], [])  # no confirm, no popup
        self.assertEqual(report["dialogs"], 0)
        return report

    def test_ac59_late_success_is_disposed_silently(self) -> None:
        report = self._run("success")
        self.assertEqual((report["alive"], report["disposed"]), (False, True))

    def test_ac59_late_failure_is_silent(self) -> None:
        self.assertFalse(self._run("failure")["alive"])

    def test_ac59_process_ends_while_connect_still_hangs(self) -> None:
        self.assertTrue(self._run("hanging")["alive"])


if __name__ == "__main__":
    unittest.main()
