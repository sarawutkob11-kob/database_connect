"""Round 20/21 T3/T4/T8/T5 QA: extra handoff coverage (fake data only).

* Native messagebox open (no Tk grab) while a handoff arrives: Tk keeps
  running `after` callbacks during tk_messageBox on Windows (checked by a
  probe: the poll ran 14 times and grab_current() was None), so the poll is
  simulated by draining the handoff from inside the patched messagebox.
* Confirm Data Change (ui_dialog with grab) blocks a handoff.
* Burst of concurrent requests beyond the queue size.
* Real pipe (Windows): close while a client is stalled, and a burst of clients.
* Raise window, main() lifecycle, logs, Run Script after two handoffs.

APP_DIR is a temp dir; run/connect/profile paths are spies; no database.
"""

import gc
import json
import os
import re
import secrets
import sys
import threading
import time
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import database_connect_gui as app  # noqa: E402
import handoff_windows as hw  # noqa: E402
from handoff_protocol import HandoffRequest, HandoffStatus  # noqa: E402
import test_handoff_e2e as e2e  # noqa: E402

payload, PROFILE = e2e.payload, e2e.PROFILE

BTN_REMOVE = "\U0001f5d1 Remove"
LOG_LINE = re.compile(r"^🔗 Planning Progress handoff \[[A-Za-z0-9_-]{1,64}|-\] [a-z_]+: ")


class _Base(e2e.HandoffEndToEndTests):
    """Reuse the e2e harness without re-running its tests."""

    def setUp(self):
        gc.collect()  # images of an earlier root must not be freed on a worker thread
        super().setUp()

    def send(self, data):
        gc.collect()
        return super().send(data)

    def button(self, text):
        found = [
            w
            for w in self._walk(self.gui._script_groups_window)
            if isinstance(w, app.ttk.Button) and w.cget("text") == text
        ]
        self.assertEqual(len(found), 1)
        return found[0]

    def open_with(self, script_name="FAKE_SCRIPT"):
        self.assertEqual(self.send(payload(script_name=script_name))["status"], "ok")

    def send_during_modal(self, replies, **override):
        replies.append(self.send(payload(request_id="req-modal", **override)))


for _name in [n for n in dir(e2e.HandoffEndToEndTests) if n.startswith("test_")]:
    setattr(_Base, _name, None)


# ======================================================== modal dialogs (AC-16)
class ModalDialogTests(_Base):

    def test_native_askyesno_open_blocks_handoff(self):
        """Remove Script asks with a native box; a handoff arrives meanwhile."""
        self.open_with("FAKE_SCRIPT")
        before = self.selection()
        replies = []

        def ask(*_a, **_kw):
            self.send_during_modal(replies, script_name="FAKE_OTHER_2")
            return False  # user answers No

        app.messagebox.askyesno.side_effect = ask
        self.button(BTN_REMOVE).invoke()
        self.root.update()
        self.assertEqual(len(replies), 1)
        self.assertEqual(
            replies[0]["status"], "busy", "handoff applied while a native messagebox was open"
        )
        self.assertEqual(self.selection(), before)
        self.assert_nothing_ran()

    def test_native_showerror_open_blocks_handoff(self):
        """Run Script without a connection shows a native error box."""
        self.open_with("FAKE_SCRIPT")
        before = self.selection()
        replies = []
        self.gui.engine = None
        app.messagebox.showerror.side_effect = lambda *_a, **_kw: self.send_during_modal(
            replies, script_name="FAKE_OTHER_1"
        )
        self.button("▶  Run Script").invoke()
        self.root.update()
        self.assertEqual(len(replies), 1)
        self.assertEqual(
            replies[0]["status"], "busy", "handoff applied while a native messagebox was open"
        )
        self.assertEqual(self.selection(), before)
        self.assert_nothing_ran()

    def test_confirm_data_change_grab_blocks_handoff(self):
        """ui_dialog uses grab_set: a handoff during it must be busy."""
        self.open_with("FAKE_SCRIPT")
        seen = {}

        def probe():
            seen["blocked"] = self.gui._handoff_ui_blocked()
            pending = HandoffRequest("req-grab", PROFILE, "FAKE_GROUP", "FAKE_OTHER_2")
            seen["status"] = self.gui._apply_handoff_request(pending)
            seen["selection"] = self.selection()
            for widget in self.root.winfo_children():
                if isinstance(widget, app.tk.Toplevel) and widget.title() == "Confirm Data Change":
                    widget.destroy()

        self.root.after(150, probe)
        result = app.ui_dialog(
            self.root,
            "Confirm Data Change",
            "h",
            "s",
            buttons=(("No", False, "secondary"), ("Yes", True, "danger")),
            cancel_value=False,
            focus_value=False,
            message="m",
        )
        self.assertFalse(result)
        self.assertTrue(seen["blocked"])
        self.assertIs(seen["status"], HandoffStatus.BUSY)
        self.assertEqual(seen["selection"], ("FAKE_GROUP  (3)", (1,)))


# ============================================== Run Script after handoff (AC-12)
class RunAfterHandoffTests(_Base):

    def test_second_handoff_changes_target_then_run_script_runs_only_it(self):
        self.open_with("FAKE_SCRIPT")
        self.open_with("FAKE_OTHER_1")
        self.assertEqual(self.selection(), ("FAKE_GROUP  (3)", (0,)))
        self.assert_nothing_ran()
        self.gui.engine = object()
        self.button("▶  Run Script").invoke()
        self.root.update()
        self.spies["run_job"].assert_called_once()
        job = self.spies["run_job"].call_args.args[1]
        self.assertEqual((job["name"], job["profile"]), ("FAKE_OTHER_1", PROFILE))
        self.assertEqual(
            self.spies["run_job"].call_args.kwargs, {"log_sql": False, "action": "Run Script"}
        )
        self.spies["run_selected_job"].assert_not_called()
        for name in ("on_profile_selected", "load_profile_data", "connect_database"):
            self.spies[name].assert_not_called()

    def test_handoff_never_presses_any_button(self):
        self.open_with("FAKE_SCRIPT")
        self.open_with("FAKE_OTHER_2")  # a DELETE statement: still only selected
        self.assert_nothing_ran()
        self.assertEqual(self.gui.profile_combo.get(), PROFILE)

    def test_log_lines_only_id_and_status(self):
        self.open_with("FAKE_SCRIPT")
        self.send(payload(request_id="r-2", script_name="FAKE_NONE"))
        self.send(payload(request_id="bad id with FAKE_GROUP", sql="DELETE FROM FAKE_T"))
        self.send(b'{"broken FAKE_SCRIPT')
        lines = [line for line in self.log_text().splitlines() if "handoff" in line]
        self.assertGreaterEqual(len(lines), 4)
        for line in lines:
            self.assertRegex(line, LOG_LINE)
            for secret in ("FAKE_GROUP", "FAKE_SCRIPT", "FAKE_T", "DELETE", "SELECT", PROFILE):
                self.assertNotIn(secret, line)


# ====================================================== burst (dispatcher only)
class BurstTests(unittest.TestCase):

    def test_burst_beyond_queue_without_main_thread(self):
        dispatcher = hw.HandoffDispatcher(reply_timeout=0.3)
        replies, threads = [], []
        lock = threading.Lock()

        def client(i):
            body = json.dumps(
                {
                    "version": 1,
                    "request_id": f"b-{i}",
                    "profile_name": "P",
                    "group_name": "G",
                    "script_name": "S",
                }
            ).encode()
            reply = json.loads(dispatcher.handle_message(body))
            with lock:
                replies.append(reply)

        for i in range(hw.QUEUE_CAPACITY + 8):
            threads.append(threading.Thread(target=client, args=(i,), daemon=True))
        for t in threads:
            t.start()
        for t in threads:
            t.join(5)
        self.assertEqual(len(replies), hw.QUEUE_CAPACITY + 8)
        self.assertTrue(all(r["status"] == "busy" for r in replies))
        self.assertEqual(
            sorted(r["request_id"] for r in replies),
            sorted(f"b-{i}" for i in range(hw.QUEUE_CAPACITY + 8)),
        )
        self.assertIsNone(dispatcher.next_request())  # nothing applied later
        notices = dispatcher.drain_notices()
        self.assertEqual(len(notices), hw.QUEUE_CAPACITY + 8)

    def test_burst_with_main_thread_applies_each_ok_once(self):
        dispatcher = hw.HandoffDispatcher(reply_timeout=1.0)
        applied, stop = [], threading.Event()

        def main_thread():
            while not stop.is_set():
                pending = dispatcher.next_request()
                if pending is not None:
                    applied.append(pending.request.request_id)
                    pending.finish(HandoffStatus.OK)
                time.sleep(0.005)

        main = threading.Thread(target=main_thread, daemon=True)
        main.start()
        replies, lock = [], threading.Lock()

        def client(i):
            body = json.dumps(
                {
                    "version": 1,
                    "request_id": f"c-{i}",
                    "profile_name": "P",
                    "group_name": "G",
                    "script_name": "S",
                }
            ).encode()
            reply = json.loads(dispatcher.handle_message(body))
            with lock:
                replies.append(reply)

        threads = [threading.Thread(target=client, args=(i,), daemon=True) for i in range(20)]
        for t in threads:
            t.start()
        for t in threads:
            t.join(5)
        stop.set()
        main.join(2)
        ok = sorted(r["request_id"] for r in replies if r["status"] == "ok")
        self.assertEqual(sorted(applied), ok)  # applied exactly the ok ones, once each
        self.assertEqual(len(set(applied)), len(applied))
        self.assertTrue(all(r["status"] in ("ok", "busy") for r in replies))


# ============================================================ raise / lifecycle
class RaiseAndLifecycleTests(unittest.TestCase):

    def stub(self, state="iconic", fail=False):
        gui = app.DatabaseConnectorGUI.__new__(app.DatabaseConnectorGUI)
        root = mock.Mock()
        root.state.return_value = state
        if fail:
            root.lift.side_effect = app.tk.TclError("gone")
        gui.root = root
        gui._main_root = root
        return gui, root

    def test_minimized_is_restored_and_lifted(self):
        gui, root = self.stub("iconic")
        gui._raise_main_window()
        root.deiconify.assert_called_once_with()
        root.lift.assert_called_once_with()
        root.focus_force.assert_called_once_with()
        self.assertEqual(root.attributes.call_args_list[-1].args, ("-topmost", False))

    def test_normal_window_not_deiconified(self):
        gui, root = self.stub("zoomed")
        gui._raise_main_window()
        root.deiconify.assert_not_called()
        root.lift.assert_called_once_with()

    def test_tcl_error_is_swallowed(self):
        gui, _root = self.stub("normal", fail=True)
        gui._raise_main_window()  # no exception

    def test_mainloop_crash_still_stops_listener(self):
        fake_app = mock.Mock()
        root = mock.Mock()
        root.mainloop.side_effect = RuntimeError("boom")
        with mock.patch.object(
            app, "_acquire_single_instance", return_value=True
        ), mock.patch.object(app.tk, "Tk", return_value=root), mock.patch.object(
            app, "DatabaseConnectorGUI", return_value=fake_app
        ):
            with self.assertRaises(RuntimeError):
                app.main()
        fake_app.start_handoff_listener.assert_called_once_with()
        fake_app.stop_handoff_listener.assert_called_once_with()

    def test_second_instance_creates_no_gui_and_no_listener(self):
        with mock.patch.object(
            app, "_acquire_single_instance", return_value=False
        ), mock.patch.object(app, "_focus_existing_window"), mock.patch.object(
            app, "DatabaseConnectorGUI"
        ) as gui_cls, mock.patch.object(
            app.handoff_windows, "HandoffPipeServer"
        ) as server_cls:
            app.main()
        gui_cls.assert_not_called()
        server_cls.assert_not_called()


# ======================================================= real pipe (Windows)
@unittest.skipUnless(sys.platform == "win32", "real named pipe needs Windows")
class RealPipeStallTests(unittest.TestCase):

    def setUp(self):
        # Tk images left by earlier GUI tests must not be collected on the
        # pipe thread (Image.__del__ would wait for a main loop that is gone)
        gc.collect()
        self.api = hw.WinPipeApi()
        sid = self.api.current_user_sid()
        self.name = hw.pipe_name(sid, self.api.current_session_id()) + "_qa_" + secrets.token_hex(4)
        self.dispatcher = hw.HandoffDispatcher(reply_timeout=0.5)
        self.server = hw.HandoffPipeServer(
            self.api, self.name, hw.pipe_sddl(sid), self.dispatcher.handle_message, io_timeout=0.5
        )
        self.assertEqual(self.server.start(), 0)
        self.addCleanup(self.server.stop)
        self.stop_main = threading.Event()
        threading.Thread(target=self._main, daemon=True).start()
        self.addCleanup(self.stop_main.set)

    def _main(self):
        while not self.stop_main.is_set():
            pending = self.dispatcher.next_request()
            if pending is not None:
                pending.finish(HandoffStatus.OK)
            time.sleep(0.01)

    def body(self, rid="q-1"):
        return json.dumps(
            {
                "version": 1,
                "request_id": rid,
                "profile_name": "P",
                "group_name": "G",
                "script_name": "S",
            }
        ).encode()

    def test_close_while_client_connected_but_silent(self):
        handle, error = self.api.open_client(self.name)
        self.assertEqual(error, 0)
        try:
            time.sleep(0.1)  # server is now blocked in ReadFile
            started = time.monotonic()
            self.assertTrue(self.server.stop())
            self.assertLess(time.monotonic() - started, hw.STOP_TIMEOUT_SECONDS + 0.5)
            self.assertFalse(self.server.running)
        finally:
            self.api.close(handle)

    def test_close_while_client_never_reads_ack(self):
        handle, error = self.api.open_client(self.name)
        self.assertEqual(error, 0)
        try:
            self.assertEqual(self.api.write(handle, self.body()), 0)
            time.sleep(0.2)  # reply written / flush waiting for the client
            started = time.monotonic()
            self.assertTrue(self.server.stop())
            self.assertLess(time.monotonic() - started, hw.STOP_TIMEOUT_SECONDS + 0.5)
            self.assertFalse(self.server.running)
        finally:
            self.api.close(handle)

    def test_stalled_client_does_not_block_next_client(self):
        handle, _ = self.api.open_client(self.name)
        try:
            reply = json.loads(
                hw.send_handoff_request(self.api, self.name, self.body("q-next"), timeout=5)
            )
            self.assertEqual(reply, {"request_id": "q-next", "status": "ok"})
        finally:
            self.api.close(handle)

    def test_burst_of_clients_each_get_one_ack(self):
        replies, errors, lock = [], [], threading.Lock()

        def client(i):
            try:
                data = hw.send_handoff_request(self.api, self.name, self.body(f"p-{i}"), timeout=10)
                with lock:
                    replies.append(json.loads(data))
            except OSError as exc:
                with lock:
                    errors.append(exc.args[0])

        threads = [threading.Thread(target=client, args=(i,), daemon=True) for i in range(8)]
        for t in threads:
            t.start()
        for t in threads:
            t.join(15)
        self.assertEqual(errors, [])
        self.assertEqual(
            sorted(r["request_id"] for r in replies), sorted(f"p-{i}" for i in range(8))
        )
        self.assertTrue(all(r["status"] == "ok" for r in replies))


# ===================================================== native dialog guard (T4 fix)
class NativeDialogGuardExtraTests(unittest.TestCase):

    def setUp(self):
        self.assertEqual(app._native_dialog_depth, 0)

    def test_nested_dialogs_count_and_unwind(self):
        depths = []

        def inner(*_a, **_kw):
            depths.append(app._native_dialog_depth)
            return "inner"

        inner_call = app._GuardedDialogCall(inner)

        def outer(*_a, **_kw):
            depths.append(app._native_dialog_depth)
            self.assertTrue(app.native_dialog_open())
            return inner_call()

        self.assertEqual(app._GuardedDialogCall(outer)(), "inner")
        self.assertEqual(depths, [1, 2])
        self.assertEqual(app._native_dialog_depth, 0)

    def test_exception_in_nested_dialog_restores_depth(self):
        def boom(*_a, **_kw):
            raise app.tk.TclError("dialog failed")

        def outer(*_a, **_kw):
            return app._GuardedDialogCall(boom)()

        with self.assertRaises(app.tk.TclError):
            app._GuardedDialogCall(outer)()
        self.assertEqual(app._native_dialog_depth, 0)
        with self.assertRaises(KeyboardInterrupt):
            app._GuardedDialogCall(mock.Mock(side_effect=KeyboardInterrupt))()
        self.assertEqual(app._native_dialog_depth, 0)

    def test_guard_keeps_return_values_args_and_constants(self):
        target = mock.Mock()
        target.askyesno.return_value = False
        target.YES = "yes"
        guard = app._NativeDialogGuard(target)
        self.assertFalse(guard.askyesno("T", "M", parent="p", icon="warning"))
        target.askyesno.assert_called_once_with("T", "M", parent="p", icon="warning")
        self.assertEqual(guard.YES, "yes")
        guard.showinfo.return_value = "ok"  # set through the proxy
        self.assertEqual(guard.showinfo(), "ok")
        self.assertEqual(app._native_dialog_depth, 0)

    def test_real_tkinter_modules_are_guarded_after_gui_init(self):
        import tkinter.filedialog as real_fd
        import tkinter.messagebox as real_mb

        with mock.patch.object(app, "messagebox", real_mb), mock.patch.object(
            app, "filedialog", real_fd
        ):
            app._install_native_dialog_guard()
            self.assertIsInstance(app.messagebox, app._NativeDialogGuard)
            self.assertIsInstance(app.filedialog, app._NativeDialogGuard)
            for name in (
                "showinfo",
                "showwarning",
                "showerror",
                "askyesno",
                "askokcancel",
                "askyesnocancel",
                "askretrycancel",
                "askquestion",
            ):
                self.assertIsInstance(getattr(app.messagebox, name), app._GuardedDialogCall)
            for name in ("askopenfilename", "asksaveasfilename", "askdirectory"):
                self.assertIsInstance(getattr(app.filedialog, name), app._GuardedDialogCall)
            app._install_native_dialog_guard()  # idempotent: no double wrap
            self.assertIs(object.__getattribute__(app.messagebox, "_target"), real_mb)


@unittest.skipUnless(sys.platform == "win32", "real native dialog needs Windows")
class RealNativeDialogPipeTests(_Base):
    """Real tk_messageBox on the main thread + real pipe handoff -> busy."""

    TITLE = "QA handoff probe " + secrets.token_hex(3)

    def setUp(self):
        super().setUp()
        self.open_with("FAKE_SCRIPT")
        gc.collect()
        self.api = hw.WinPipeApi()
        sid = self.api.current_user_sid()
        self.pipe = (
            hw.pipe_name(sid, self.api.current_session_id()) + "_qa_dialog_" + secrets.token_hex(4)
        )
        self.gui._handoff_dispatcher = hw.HandoffDispatcher()
        server = hw.HandoffPipeServer(
            self.api, self.pipe, hw.pipe_sddl(sid), self.gui._handoff_dispatcher.handle_message
        )
        self.assertEqual(server.start(), 0)
        self.addCleanup(server.stop)
        self.gui._handoff_server = server  # private pipe, never the contract name
        self.addCleanup(setattr, self.gui, "_handoff_server", None)

    def _client_then_close(self, replies, title):
        body = payload(request_id="req-native", script_name="FAKE_OTHER_2")
        try:
            time.sleep(0.3)  # dialog is up
            replies.append(
                json.loads(hw.send_handoff_request(self.api, self.pipe, body, timeout=6))
            )
        except OSError as exc:
            replies.append({"error": exc.args[0]})
        finally:
            user32 = __import__("ctypes").windll.user32
            deadline = time.monotonic() + 8
            while time.monotonic() < deadline:
                hwnd = user32.FindWindowW("#32770", title)
                if hwnd:
                    user32.PostMessageW(hwnd, 0x0010, 0, 0)  # WM_CLOSE
                    return
                time.sleep(0.05)

    def _run_with_dialog(self, show):
        before = self.selection()
        replies, applied = [], []
        real_apply = self.gui._apply_handoff_request

        def spy(request):
            result = real_apply(request)
            applied.append(result)
            return result

        self.gui._apply_handoff_request = spy
        self.addCleanup(vars(self.gui).pop, "_apply_handoff_request", None)
        closer = threading.Thread(
            target=self._client_then_close, args=(replies, self.TITLE), daemon=True
        )
        self.root.after(0, self.gui._poll_handoff)  # the real poll keeps running
        closer.start()
        show(self.TITLE, "probe", parent=self.root)  # blocks until WM_CLOSE
        closer.join(10)
        self.root.update()
        self.gui._drain_handoff()
        self.assertEqual(len(replies), 1, "dialog could not be automated")
        self.assertEqual(replies[0], {"request_id": "req-native", "status": "busy"})
        # answered by the poll during the dialog (not by the 2 s timeout)
        self.assertEqual(applied, [HandoffStatus.BUSY])
        self.assertEqual(self.selection(), before)
        self.assert_nothing_ran()
        self.assertIsNone(self.gui._handoff_dispatcher.next_request())

    def test_guarded_messagebox_blocks_real_pipe_handoff(self):
        import tkinter.messagebox as real_mb

        self._run_with_dialog(app._GuardedDialogCall(real_mb.showinfo))

    def test_unguarded_native_box_detected_by_winapi_fallback(self):
        import tkinter.messagebox as real_mb

        self._run_with_dialog(real_mb.showinfo)  # depth stays 0: EnumThreadWindows path

    def test_after_dialog_closes_handoff_works_again(self):
        import tkinter.messagebox as real_mb

        self._run_with_dialog(real_mb.showinfo)
        reply = []
        worker = threading.Thread(
            target=lambda: reply.append(
                json.loads(
                    hw.send_handoff_request(
                        self.api,
                        self.pipe,
                        payload(request_id="req-after", script_name="FAKE_OTHER_2"),
                        timeout=6,
                    )
                )
            ),
            daemon=True,
        )
        worker.start()
        deadline = time.monotonic() + 6
        while worker.is_alive() and time.monotonic() < deadline:
            self.root.update()
            time.sleep(0.02)
        worker.join(1)
        self.assertEqual(reply, [{"request_id": "req-after", "status": "ok"}])
        self.assertEqual(self.selection(), ("FAKE_GROUP  (3)", (2,)))
        self.assert_nothing_ran()


if __name__ == "__main__":
    unittest.main()
