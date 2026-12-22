"""Round 20 T8 (+T5): handoff -> preselect -> user presses Run Script.

* End-to-end with fakes: real (withdrawn) Tk root and the real Script Groups
  window, APP_DIR is a temp dir (real config/data files are never touched),
  run paths are spies, no database. Fake names only.
* Real named pipe (Windows only): a private test pipe name (contract prefix +
  random suffix, so a running Connector is not disturbed) with fake data.
"""

import gc
import json
import os
import secrets
import sys
import tempfile
import threading
import time
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import database_connect_gui as app  # noqa: E402
import handoff_windows as hw  # noqa: E402
from handoff_protocol import HandoffStatus  # noqa: E402

PROFILE = "FAKE_PROFILE"
RUN_SCRIPT = "▶  Run Script"
SECRETS = ("FAKE_GROUP", "FAKE_SCRIPT", "FAKE_T", "FAKE_PW", "SELECT", "DELETE")


def payload(**override):
    body = {
        "version": 1,
        "request_id": "req-e2e",
        "profile_name": PROFILE,
        "group_name": "FAKE_GROUP",
        "script_name": "FAKE_SCRIPT",
    }
    body.update(override)
    return json.dumps(body).encode("utf-8")


def fake_groups():
    return [
        {
            "name": "FAKE_FIRST",
            "profile": PROFILE,
            "scripts": [{"name": "FAKE_A", "query": "SELECT 'a'"}],
        },
        {
            "name": "FAKE_GROUP",
            "profile": PROFILE,
            "scripts": [
                {"name": "FAKE_OTHER_1", "query": "SELECT 'other 1' FROM FAKE_T"},
                {"name": "FAKE_SCRIPT", "query": "SELECT 'picked' FROM FAKE_T"},
                {"name": "FAKE_OTHER_2", "query": "DELETE FROM FAKE_T"},
            ],
        },
    ]


class HandoffEndToEndTests(unittest.TestCase):
    def setUp(self):
        try:
            self.root = app.tk.Tk()
        except app.tk.TclError as error:  # pragma: no cover - no display
            self.skipTest(f"Tk not available: {error}")
        self.addCleanup(self._destroy_root)
        self.root.withdraw()
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        for target, attr, value in ((app, "APP_DIR", tmp.name), (app, "messagebox", mock.Mock())):
            patcher = mock.patch.object(target, attr, value)
            patcher.start()
            self.addCleanup(patcher.stop)
        with open(os.path.join(tmp.name, "script_groups.json"), "w", encoding="utf-8") as handle:
            json.dump({"version": 1, "groups": fake_groups()}, handle)

        self.spies = {}
        for name in (
            "run_job",
            "run_selected_job",
            "execute_query",
            "_start_stoppable_run",
            "connect_database",
            "on_profile_selected",
            "load_profile_data",
        ):
            patcher = mock.patch.object(app.DatabaseConnectorGUI, name, autospec=True)
            self.spies[name] = patcher.start()
            self.addCleanup(patcher.stop)
        self.run_group_script = mock.patch.object(
            app.DatabaseConnectorGUI,
            "run_group_script",
            autospec=True,
            side_effect=app.DatabaseConnectorGUI.run_group_script,
        ).start()
        self.addCleanup(mock.patch.stopall)

        self.gui = app.DatabaseConnectorGUI(self.root)
        self.root.update_idletasks()
        # Round 23: requests resolve against the Connector's saved Profiles
        # (fake, in memory only - APP_DIR is a temp dir)
        self.gui.saved_profiles = {
            name: {
                "db_type": "FAKE_DB",
                "db_user": "fake_user",
                "db_password": "",
                "db_host": "fake.invalid",
                "db_port": "1",
                "db_name": "FAKE_DB",
            }
            for name in (PROFILE, "FAKE_OTHER_PROFILE")
        }
        self.gui.profile_combo.set(PROFILE)
        self.gui._handoff_dispatcher = hw.HandoffDispatcher()

    def _destroy_root(self):
        try:
            for timer in self.root.tk.splitlist(self.root.tk.call("after", "info")):
                # raw Tcl cancel: some timers carry a list script (tuple)
                self.root.tk.call("after", "cancel", timer)
            self.root.destroy()
        except app.tk.TclError:
            pass
        # a failed destroy leaves this dead root as tkinter's default root, and
        # later tests would create PhotoImages in it (R15 grid tests)
        if getattr(app.tk, "_default_root", None) is self.root:
            app.tk._default_root = None

    # ---- helpers ---------------------------------------------------------
    def send(self, data):
        """Worker thread sends; this (main) thread pumps Tk + the handoff poll."""
        # Tk objects left by earlier tests must be collected here, not on the
        # worker thread (Tcl objects may only be freed on their own thread)
        gc.collect()
        replies = []
        worker = threading.Thread(
            target=lambda: replies.append(self.gui._handoff_dispatcher.handle_message(data)),
            daemon=True,
        )
        worker.start()
        deadline = time.monotonic() + 5
        while not replies and time.monotonic() < deadline:
            self.gui._drain_handoff()
            self.root.update()
            time.sleep(0.01)
        worker.join(1)
        self.gui._drain_handoff()
        return json.loads(replies[0].decode("ascii"))

    def _walk(self, widget):
        for child in widget.winfo_children():
            yield child
            yield from self._walk(child)

    def dialog_widgets(self):
        dialog = self.gui._script_groups_window
        boxes = [w for w in self._walk(dialog) if isinstance(w, app.tk.Listbox)]
        scripts_box = next(w for w in boxes if int(w.cget("height")) == 9)
        groups_box = next(w for w in boxes if w is not scripts_box)
        run_script = next(
            w
            for w in self._walk(dialog)
            if isinstance(w, app.ttk.Button) and w.cget("text") == RUN_SCRIPT
        )
        return groups_box, scripts_box, run_script

    def selection(self):
        groups_box, scripts_box, _ = self.dialog_widgets()
        return groups_box.get(groups_box.curselection()[0]), scripts_box.curselection()

    def assert_nothing_ran(self):
        for name, spy in self.spies.items():
            self.assertFalse(spy.called, f"{name} called by handoff")
        self.run_group_script.assert_not_called()
        self.assertFalse(getattr(self.gui, "_running_job_ids", None))
        self.assertFalse(getattr(self.gui, "_batch_running", False))

    def log_text(self):
        return self.gui.results_text.get("1.0", app.tk.END)

    # ---- tests -------------------------------------------------------------
    def test_preselect_then_user_runs_only_that_script(self):
        reply = self.send(payload())
        self.assertEqual(reply, {"request_id": "req-e2e", "status": "ok"})
        self.assertEqual(self.selection(), ("FAKE_GROUP  (3)", (1,)))
        _, scripts_box, run_script = self.dialog_widgets()
        self.assertIsNot(self.root.focus_get(), run_script)
        self.assertNotEqual(str(run_script.cget("default")), "active")
        self.assertFalse(run_script.bind("<Return>"))
        self.assert_nothing_ran()  # AC-3, AC-13

        # user reviews and presses Run Script (AC-12, AC-14, AC-21)
        self.gui.engine = object()
        self.assertNotIn("disabled", run_script.state())
        run_script.invoke()
        self.root.update()
        self.run_group_script.assert_called_once()
        self.spies["run_job"].assert_called_once()
        job = self.spies["run_job"].call_args.args[1]
        self.assertEqual(
            (job["name"], job["query"], job["profile"]),
            ("FAKE_SCRIPT", "SELECT 'picked' FROM FAKE_T", PROFILE),
        )
        self.spies["run_selected_job"].assert_not_called()

    def test_existing_window_is_reused(self):
        self.send(payload())
        first = self.gui._script_groups_window
        reply = self.send(payload(request_id="req-2", script_name="FAKE_OTHER_2"))
        self.assertEqual(reply["status"], "ok")
        self.assertIs(self.gui._script_groups_window, first)
        self.assertEqual(self.selection(), ("FAKE_GROUP  (3)", (2,)))
        self.assert_nothing_ran()

    def test_run_or_sql_fields_rejected_and_selection_kept(self):
        self.send(payload())
        for extra in (
            {"run": True},
            {"auto_run": 1},
            {"sql": "DELETE FROM FAKE_T"},
            {"query": "SELECT 1"},
            {"password": "FAKE_PW"},
        ):
            with self.subTest(extra=list(extra)):
                reply = self.send(payload(script_name="FAKE_OTHER_1", **extra))
                self.assertEqual(reply["status"], "invalid")
                self.assertEqual(self.selection(), ("FAKE_GROUP  (3)", (1,)))
        self.assert_nothing_ran()

    def test_busy_run_gets_busy_ack_and_target_unchanged(self):
        self.send(payload())
        self.gui._running_job_ids = {1}  # a Run Script is in progress
        reply = self.send(payload(request_id="req-busy", script_name="FAKE_OTHER_2"))
        self.assertEqual(reply, {"request_id": "req-busy", "status": "busy"})
        self.assertEqual(self.selection(), ("FAKE_GROUP  (3)", (1,)))
        self.gui._running_job_ids = set()
        self.assertIsNone(self.gui._handoff_dispatcher.next_request())  # not applied later

    def test_profile_mismatch_keeps_profile_and_selection(self):
        # Round 23: profile_mismatch = Profile unknown to the Connector (D23-6)
        reply = self.send(payload(profile_name="FAKE_UNKNOWN_PROFILE"))
        self.assertEqual(reply["status"], "profile_mismatch")
        self.assertEqual(self.gui.profile_combo.get(), PROFILE)
        self.assertIsNone(getattr(self.gui, "_script_groups_window", None))
        self.assert_nothing_ran()

    def test_not_found_and_ambiguous(self):
        self.assertEqual(self.send(payload(script_name="FAKE_NONE"))["status"], "not_found")
        groups = self.gui.script_groups
        groups[1]["scripts"].append({"name": "FAKE_SCRIPT", "query": "SELECT 'dup'"})
        self.assertEqual(self.send(payload())["status"], "ambiguous")
        self.assert_nothing_ran()

    def test_log_has_request_id_and_status_but_no_names_or_sql(self):
        self.send(payload())
        self.send(payload(request_id="req-bad", sql="DELETE FROM FAKE_T", password="FAKE_PW"))
        self.send(payload(request_id="req-pm", profile_name="FAKE_UNKNOWN_PROFILE"))
        log = self.log_text()
        for expected in ("req-e2e", "req-bad", "req-pm", "ok", "invalid", "profile_mismatch"):
            self.assertIn(expected, log)
        handoff_lines = [line for line in log.splitlines() if "handoff" in line]
        for secret in SECRETS + (PROFILE,):
            self.assertFalse(any(secret in line for line in handoff_lines), secret)


@unittest.skipUnless(sys.platform == "win32", "real named pipe needs Windows")
class RealPipeIntegrationTests(unittest.TestCase):
    """Real pipe with the contract flags; private name, fake data only."""

    def setUp(self):
        self.api = hw.WinPipeApi()
        sid = self.api.current_user_sid()
        self.name = (
            hw.pipe_name(sid, self.api.current_session_id()) + "_unittest_" + secrets.token_hex(4)
        )
        self.sddl = hw.pipe_sddl(sid)
        self.dispatcher = hw.HandoffDispatcher()
        self.server = hw.HandoffPipeServer(
            self.api, self.name, self.sddl, self.dispatcher.handle_message
        )
        self.assertEqual(self.server.start(), 0)
        self.addCleanup(self.server.stop)
        self.stop_main = threading.Event()
        main = threading.Thread(target=self._fake_main_thread, daemon=True)
        main.start()
        self.addCleanup(self.stop_main.set)

    def _fake_main_thread(self):
        while not self.stop_main.is_set():
            pending = self.dispatcher.next_request()
            if pending is not None:
                pending.finish(HandoffStatus.OK)
            time.sleep(0.01)

    def send(self, data):
        return json.loads(hw.send_handoff_request(self.api, self.name, data))

    def test_round_trip_and_back_to_back_requests(self):
        self.assertEqual(self.send(payload()), {"request_id": "req-e2e", "status": "ok"})
        self.assertEqual(self.send(payload(request_id="req-2"))["status"], "ok")

    def test_invalid_and_oversized(self):
        self.assertEqual(self.send(payload(run=True))["status"], "invalid")
        self.assertEqual(self.send(b"x" * (70 * 1024)), {"request_id": None, "status": "invalid"})

    def test_second_server_with_same_name_fails_closed(self):
        other = hw.HandoffPipeServer(self.api, self.name, self.sddl, lambda d: b"")
        self.assertIn(other.start(), (hw.ERROR_PIPE_BUSY, hw.ERROR_ACCESS_DENIED))
        self.assertFalse(other.running)

    def test_pipe_owner_is_current_user(self):
        handle, error = self.api.open_client(self.name)
        self.assertEqual(error, 0)
        try:
            self.assertEqual(self.api.pipe_owner_sid(handle), self.api.current_user_sid())
            self.assertEqual(self.api.server_session_id(handle), self.api.current_session_id())
        finally:
            self.api.close(handle)

    def test_client_closing_early_is_normal_and_stop_is_clean(self):
        handle, _ = self.api.open_client(self.name)
        self.api.close(handle)  # server sees 109 on read
        self.assertEqual(self.send(payload())["status"], "ok")
        started = time.monotonic()
        self.assertTrue(self.server.stop())
        self.assertLess(time.monotonic() - started, hw.STOP_TIMEOUT_SECONDS)
        self.assertFalse(self.server.running)


if __name__ == "__main__":
    unittest.main()
