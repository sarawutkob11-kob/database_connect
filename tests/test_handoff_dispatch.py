"""Round 20 T3/T4: named-pipe listener, worker/main-thread bridge, preselect.

Fakes only: FakePipeApi replaces WinAPI, the GUI is a DatabaseConnectorGUI
stub (``__new__``) with fake widgets. No Tk window, no pipe, no database,
fake names only (FAKE_*).
"""

import json
import os
import sys
import threading
import time
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import database_connect_gui as app  # noqa: E402
import handoff_windows as hw  # noqa: E402
from handoff_protocol import HandoffRequest, HandoffStatus  # noqa: E402

GUI = app.DatabaseConnectorGUI
SID = "S-1-5-21-1111111111-2222222222-3333333333-1001"
PROFILE = "FAKE_PROFILE"
SECRET_NAMES = ("FAKE_PROFILE", "FAKE_GROUP", "FAKE_SCRIPT", "SELECT")
EXECUTION_METHODS = (
    "run_group_script",
    "run_job",
    "run_selected_job",
    "execute_query",
    "_start_stoppable_run",
    "connect_database",
    "on_profile_selected",
    "load_profile_data",
)


def payload(**override):
    body = {
        "version": 1,
        "request_id": "req-1",
        "profile_name": PROFILE,
        "group_name": "FAKE_GROUP",
        "script_name": "FAKE_SCRIPT",
    }
    body.update(override)
    return json.dumps(body).encode("utf-8")


def ack(data):
    return json.loads(data.decode("ascii"))


# ---------------------------------------------------------------------------
# Fake WinAPI
# ---------------------------------------------------------------------------


class FakePipeApi:
    """Scripted ConnectNamedPipe/ReadFile results; blocks like the real API."""

    def __init__(self, create_error=0, connects=None, reads=None, block_read=False):
        self.create_error = create_error
        self.connects = list(connects or [])
        self.reads = list(reads or [])
        self.block_read = block_read
        self.unblock = threading.Event()
        self.calls = []
        self.writes = []
        self.created = []
        self.lock = threading.Lock()

    def _log(self, *call):
        with self.lock:
            self.calls.append(call)

    def create_server(self, name, sddl):
        self.created.append((name, sddl))
        if self.create_error:
            return None, self.create_error
        return "HANDLE", 0

    def connect(self, handle):
        self._log("connect")
        if self.connects:
            return self.connects.pop(0)
        self.unblock.wait(5)  # blocks until cancel/poke, like the real call
        self.unblock.clear()
        return hw.ERROR_OPERATION_ABORTED

    def read(self, handle, limit):
        self._log("read", limit)
        if self.block_read:
            self.unblock.wait(5)
            self.unblock.clear()
            return b"", hw.ERROR_OPERATION_ABORTED
        return self.reads.pop(0) if self.reads else (b"", hw.ERROR_BROKEN_PIPE)

    def write(self, handle, data):
        self._log("write")
        self.writes.append(data)
        return 0

    def flush(self, handle):
        self._log("flush")
        return 0

    def disconnect(self, handle):
        self._log("disconnect")

    def close(self, handle):
        self._log("close")

    def cancel_thread_io(self, thread_id):
        self._log("cancel")
        self.unblock.set()

    def poke(self, name):
        self._log("poke")
        self.unblock.set()

    def count(self, name):
        with self.lock:
            return sum(1 for c in self.calls if c[0] == name)


def wait_until(predicate, timeout=3.0):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return True
        time.sleep(0.01)
    return predicate()


# ---------------------------------------------------------------------------
# T3: name, security descriptor, flags
# ---------------------------------------------------------------------------


class PipeContractTests(unittest.TestCase):
    def test_pipe_name_matches_shared_contract(self):
        self.assertEqual(
            hw.pipe_name(SID, 1),
            r"\\.\pipe\OFSAA_DatabaseConnector_Handoff_v1_" + SID + "_1",
        )

    def test_pipe_name_has_no_app_dir_hash(self):
        self.assertNotIn(app.APP_DIR, hw.pipe_name(SID, 0))
        self.assertTrue(hw.pipe_name(SID, 0).endswith(f"{SID}_0"))

    def test_bad_sid_or_session_rejected(self):
        for sid in ("", "S-1", "S-1-5-18)(A;;GA;;;WD", None, "s-1-5-18"):
            with self.subTest(sid=sid), self.assertRaises(ValueError):
                hw.pipe_name(sid, 1)
        for session in (-1, "1", 1.0, True):
            with self.subTest(session=session), self.assertRaises(ValueError):
                hw.pipe_name(SID, session)
        with self.assertRaises(ValueError):
            hw.pipe_sddl("S-1-5-18)(A;;GA;;;WD")

    def test_sddl_is_protected_user_only_and_denies_network(self):
        sddl = hw.pipe_sddl(SID)
        self.assertEqual(sddl, f"O:{SID}D:P(D;;GA;;;NU)(A;;GA;;;{SID})")
        self.assertEqual(sddl.count("(A;"), 1)
        self.assertNotIn("WD", sddl)

    def test_pipe_flags(self):
        api = hw.WinPipeApi
        self.assertTrue(api.OPEN_MODE & api.FILE_FLAG_FIRST_PIPE_INSTANCE)
        self.assertTrue(api.OPEN_MODE & api.PIPE_ACCESS_DUPLEX)
        for flag in (
            api.PIPE_TYPE_MESSAGE,
            api.PIPE_READMODE_MESSAGE,
            api.PIPE_REJECT_REMOTE_CLIENTS,
        ):
            self.assertTrue(api.PIPE_MODE & flag)

    def test_timeouts(self):
        self.assertLessEqual(hw.ACK_TIMEOUT_SECONDS + hw.APPLY_GRACE_SECONDS, 3.5)
        self.assertLess(
            hw.ACK_TIMEOUT_SECONDS + hw.APPLY_GRACE_SECONDS, hw.CLIENT_ACK_TIMEOUT_SECONDS
        )
        self.assertEqual(hw.CLIENT_ACK_TIMEOUT_SECONDS, 5.0)
        self.assertEqual(hw.PIPE_BUFFER_BYTES, 64 * 1024 + 1)


class StartHandoffServerTests(unittest.TestCase):
    def _factory(self, api, sid=SID, session=1):
        api.current_user_sid = lambda: sid
        api.current_session_id = lambda: session
        return lambda: api

    def test_not_windows_disabled_quietly(self):
        with mock.patch.object(hw.sys, "platform", "linux"):
            self.assertEqual(hw.start_handoff_server(lambda d: b""), (None, None))

    def test_name_taken_fails_closed(self):
        for error in (hw.ERROR_PIPE_BUSY, hw.ERROR_ACCESS_DENIED):
            api = FakePipeApi(create_error=error)
            server, reason = hw.start_handoff_server(lambda d: b"", self._factory(api))
            self.assertIsNone(server)
            self.assertEqual(reason, f"pipe_in_use_{error}")
            self.assertEqual(api.count("connect"), 0)
            self.assertNotIn(SID, reason)

    def test_other_create_error_fails_closed(self):
        api = FakePipeApi(create_error=1307)
        server, reason = hw.start_handoff_server(lambda d: b"", self._factory(api))
        self.assertIsNone(server)
        self.assertEqual(reason, "pipe_create_failed_1307")

    def test_identity_error_fails_closed(self):
        api = FakePipeApi()

        def broken():
            raise OSError(5, "OpenProcessToken")

        api.current_user_sid = broken
        api.current_session_id = lambda: 1
        server, reason = hw.start_handoff_server(lambda d: b"", lambda: api)
        self.assertIsNone(server)
        self.assertTrue(reason.startswith("identity_unavailable_"))
        self.assertEqual(api.created, [])

    def test_success_uses_contract_name_and_sddl(self):
        api = FakePipeApi()
        server, reason = hw.start_handoff_server(lambda d: b"", self._factory(api, session=3))
        self.addCleanup(server.stop)
        self.assertIsNone(reason)
        self.assertEqual(api.created, [(hw.pipe_name(SID, 3), hw.pipe_sddl(SID))])
        self.assertTrue(server.running)


# ---------------------------------------------------------------------------
# T3: server loop with fake WinAPI
# ---------------------------------------------------------------------------


class ServerLoopTests(unittest.TestCase):
    def _server(self, api, handler=None, io_timeout=hw.IO_TIMEOUT_SECONDS):
        handler = handler or (lambda data: b'{"request_id":"req-1","status":"ok"}')
        server = hw.HandoffPipeServer(api, "NAME", "SDDL", handler, io_timeout=io_timeout)
        self.assertEqual(server.start(), 0)
        self.addCleanup(server.stop)
        return server

    def test_one_request_one_ack_then_disconnect(self):
        seen = []
        api = FakePipeApi(connects=[0], reads=[(payload(), 0)])
        server = self._server(api, handler=lambda data: seen.append(data) or b"ACK")
        self.assertTrue(wait_until(lambda: api.count("flush") == 1))
        self.assertEqual(seen, [payload()])
        self.assertEqual(api.writes, [b"ACK"])
        names = [c[0] for c in api.calls]
        self.assertEqual(names[:5], ["connect", "read", "write", "flush", "disconnect"])
        self.assertEqual(api.calls[1][1], 64 * 1024 + 1)
        self.assertTrue(server.stop())

    def test_pipe_connected_535_is_served(self):
        api = FakePipeApi(connects=[hw.ERROR_PIPE_CONNECTED], reads=[(b"x", 0)])
        self._server(api, handler=lambda d: b"ACK")
        self.assertTrue(wait_until(lambda: api.writes == [b"ACK"]))

    def test_client_closed_109_is_normal(self):
        api = FakePipeApi(connects=[0, 0], reads=[(b"", hw.ERROR_BROKEN_PIPE), (b"x", 0)])
        server = self._server(api, handler=lambda d: b"ACK")
        self.assertTrue(wait_until(lambda: api.writes == [b"ACK"]))
        self.assertTrue(server.running)
        self.assertEqual(api.count("disconnect"), 2)

    def test_oversized_message_gets_invalid_ack(self):
        called = []
        api = FakePipeApi(connects=[0], reads=[(b"x" * 10, hw.ERROR_MORE_DATA)])
        self._server(api, handler=lambda d: called.append(d) or b"")
        self.assertTrue(wait_until(lambda: len(api.writes) == 1))
        self.assertEqual(ack(api.writes[0]), {"request_id": None, "status": "invalid"})
        self.assertEqual(called, [])

    def test_handler_exception_answers_busy_and_keeps_listening(self):
        def boom(_data):
            raise RuntimeError("FAKE_SCRIPT")

        api = FakePipeApi(connects=[0], reads=[(b"x", 0)])
        server = self._server(api, handler=boom)
        self.assertTrue(wait_until(lambda: len(api.writes) == 1))
        self.assertEqual(ack(api.writes[0]), {"request_id": None, "status": "busy"})
        self.assertTrue(server.running)

    def test_no_data_232_continues(self):
        api = FakePipeApi(connects=[hw.ERROR_NO_DATA, 0], reads=[(b"x", 0)])
        self._server(api, handler=lambda d: b"ACK")
        self.assertTrue(wait_until(lambda: api.writes == [b"ACK"]))

    def test_repeated_connect_errors_stop_the_worker(self):
        api = FakePipeApi(connects=[6] * hw.MAX_CONSECUTIVE_ERRORS)
        server = self._server(api)
        self.assertTrue(wait_until(lambda: not server.running, timeout=5))
        self.assertEqual(server.last_error, 6)

    def test_stalled_client_read_is_cancelled_without_ack(self):
        api = FakePipeApi(connects=[0], block_read=True)
        server = self._server(api, io_timeout=0.05)
        self.assertTrue(wait_until(lambda: api.count("cancel") >= 1))
        self.assertTrue(wait_until(lambda: api.count("disconnect") >= 1))
        self.assertEqual(api.writes, [])
        self.assertTrue(server.running)

    def test_stop_unblocks_connect_and_closes(self):
        api = FakePipeApi()
        server = self._server(api)
        self.assertTrue(wait_until(lambda: api.count("connect") == 1))
        started = time.monotonic()
        self.assertTrue(server.stop())
        self.assertLess(time.monotonic() - started, 1.0)
        self.assertFalse(server.running)
        self.assertEqual(api.count("close"), 1)
        self.assertTrue(server.stop())  # idempotent
        self.assertEqual(api.count("close"), 1)

    def test_stop_during_read_does_not_reply(self):
        api = FakePipeApi(connects=[0], block_read=True)
        server = self._server(api, io_timeout=30)
        self.assertTrue(wait_until(lambda: api.count("read") == 1))
        self.assertTrue(server.stop())
        self.assertEqual(api.writes, [])


# ---------------------------------------------------------------------------
# T3/T4: dispatcher (worker <-> main thread)
# ---------------------------------------------------------------------------


class DispatcherTests(unittest.TestCase):
    def _answer_from_main(self, dispatcher, status, delay=0.0):
        def main_thread():
            deadline = time.monotonic() + 3
            while time.monotonic() < deadline:
                pending = dispatcher.next_request()
                if pending is not None:
                    time.sleep(delay)
                    pending.finish(status)
                    return
                time.sleep(0.01)

        thread = threading.Thread(target=main_thread, daemon=True)
        thread.start()
        return thread

    def test_invalid_answered_by_worker_without_main_thread(self):
        dispatcher = hw.HandoffDispatcher()
        for bad in (
            b"not json",
            payload(run=True),
            payload(sql="SELECT 1"),
            payload(version=2),
            b"x" * (64 * 1024 + 1),
        ):
            with self.subTest(bad=bad[:20]):
                reply = ack(dispatcher.handle_message(bad))
                self.assertEqual(reply["status"], "invalid")
        self.assertIsNone(dispatcher.next_request())

    def test_invalid_echoes_only_well_formed_request_id(self):
        dispatcher = hw.HandoffDispatcher()
        self.assertEqual(
            ack(dispatcher.handle_message(payload(run=True))),
            {"request_id": "req-1", "status": "invalid"},
        )
        reply = ack(dispatcher.handle_message(payload(request_id="FAKE SCRIPT!", run=1)))
        self.assertEqual(reply, {"request_id": None, "status": "invalid"})
        self.assertEqual(
            dispatcher.drain_notices(),
            [("req-1", HandoffStatus.INVALID), (None, HandoffStatus.INVALID)],
        )

    def test_main_thread_status_is_returned(self):
        for status in (
            HandoffStatus.OK,
            HandoffStatus.NOT_FOUND,
            HandoffStatus.AMBIGUOUS,
            HandoffStatus.PROFILE_MISMATCH,
            HandoffStatus.BUSY,
        ):
            with self.subTest(status=status):
                dispatcher = hw.HandoffDispatcher()
                self._answer_from_main(dispatcher, status)
                reply = ack(dispatcher.handle_message(payload()))
                self.assertEqual(reply, {"request_id": "req-1", "status": status.value})

    def test_timeout_answers_busy_and_request_is_never_applied(self):
        dispatcher = hw.HandoffDispatcher(reply_timeout=0.05)
        started = time.monotonic()
        reply = ack(dispatcher.handle_message(payload()))
        self.assertLess(time.monotonic() - started, 1.0)
        self.assertEqual(reply, {"request_id": "req-1", "status": "busy"})
        self.assertIsNone(dispatcher.next_request())  # dropped, not applied later
        self.assertEqual(dispatcher.drain_notices(), [("req-1", HandoffStatus.BUSY)])

    def test_default_reply_timeout_is_two_seconds(self):
        self.assertEqual(hw.HandoffDispatcher().reply_timeout, 2.0)

    def test_full_queue_answers_busy_immediately(self):
        dispatcher = hw.HandoffDispatcher(reply_timeout=5, capacity=1)
        first = threading.Thread(target=dispatcher.handle_message, args=(payload(),), daemon=True)
        first.start()
        self.assertTrue(wait_until(lambda: dispatcher._requests.full()))
        started = time.monotonic()
        reply = ack(dispatcher.handle_message(payload(request_id="req-2")))
        self.assertLess(time.monotonic() - started, 0.5)
        self.assertEqual(reply, {"request_id": "req-2", "status": "busy"})
        dispatcher.next_request().finish(HandoffStatus.OK)
        first.join(2)

    def test_pending_claim_and_cancel_are_exclusive(self):
        request = HandoffRequest("req-1", PROFILE, "FAKE_GROUP", "FAKE_SCRIPT")
        pending = hw.PendingRequest(request, 0.01)
        self.assertEqual(pending.wait(), HandoffStatus.BUSY)
        self.assertTrue(pending.cancelled)
        self.assertFalse(pending.claim())
        other = hw.PendingRequest(request)
        self.assertTrue(other.claim())
        self.assertFalse(other.claim())
        self.assertTrue(other.commit())
        self.assertFalse(other.commit())

    def test_ack_has_only_request_id_and_status(self):
        dispatcher = hw.HandoffDispatcher()
        self._answer_from_main(dispatcher, HandoffStatus.OK)
        reply = ack(dispatcher.handle_message(payload()))
        self.assertEqual(set(reply), {"request_id", "status"})

    def test_notices_bounded(self):
        dispatcher = hw.HandoffDispatcher()
        for _ in range(hw.NOTICE_CAPACITY + 10):
            dispatcher.notify("req-1", HandoffStatus.INVALID)
        self.assertEqual(len(dispatcher.drain_notices()), hw.NOTICE_CAPACITY)


class AckMatchesOutcomeTests(unittest.TestCase):
    """Review fix: ACK busy <=> nothing applied, even near the deadline."""

    REQUEST = HandoffRequest("req-1", PROFILE, "FAKE_GROUP", "FAKE_SCRIPT")

    def test_claim_refused_near_deadline(self):
        pending = hw.PendingRequest(self.REQUEST, 0.4)  # margin = 0.1 s
        time.sleep(0.32)
        self.assertFalse(pending.claim())
        self.assertEqual(pending.wait(), HandoffStatus.BUSY)
        self.assertTrue(pending.cancelled)

    def test_next_request_skips_request_too_close_to_deadline(self):
        dispatcher = hw.HandoffDispatcher(reply_timeout=0.4)
        replies = []
        worker = threading.Thread(
            target=lambda: replies.append(dispatcher.handle_message(payload())), daemon=True
        )
        worker.start()
        time.sleep(0.32)
        self.assertIsNone(dispatcher.next_request())
        worker.join(3)
        self.assertEqual(ack(replies[0])["status"], "busy")

    def test_commit_refused_near_deadline_finishes_busy(self):
        pending = hw.PendingRequest(self.REQUEST, 0.4)
        self.assertTrue(pending.claim())
        time.sleep(0.32)
        self.assertFalse(pending.commit())
        pending.finish(HandoffStatus.BUSY)
        self.assertEqual(pending.wait(), HandoffStatus.BUSY)

    def test_slow_apply_after_commit_returns_real_status(self):
        pending = hw.PendingRequest(self.REQUEST, 0.2)
        self.assertTrue(pending.claim())
        self.assertTrue(pending.commit())
        threading.Timer(0.6, pending.finish, (HandoffStatus.OK,)).start()
        started = time.monotonic()
        self.assertEqual(pending.wait(), HandoffStatus.OK)  # not "busy"
        self.assertGreater(time.monotonic() - started, 0.5)

    def test_slow_apply_through_dispatcher_acks_ok(self):
        dispatcher = hw.HandoffDispatcher(reply_timeout=0.2)

        def main_thread():
            while True:
                pending = dispatcher.next_request()
                if pending is not None:
                    self.assertTrue(pending.commit())
                    time.sleep(0.5)  # UI change slower than the 0.2 s budget
                    pending.finish(HandoffStatus.OK)
                    return
                time.sleep(0.01)

        threading.Thread(target=main_thread, daemon=True).start()
        self.assertEqual(ack(dispatcher.handle_message(payload()))["status"], "ok")
        self.assertEqual(dispatcher.drain_notices(), [])

    def test_never_finished_apply_sends_no_ack(self):
        pending = hw.PendingRequest(self.REQUEST, 0.05)
        self.assertTrue(pending.claim())
        self.assertTrue(pending.commit())
        with mock.patch.object(hw, "APPLY_GRACE_SECONDS", 0.1):
            started = time.monotonic()
            self.assertIsNone(pending.wait())
        self.assertLess(time.monotonic() - started, 1.0)

    def test_server_writes_nothing_when_handler_returns_none(self):
        api = FakePipeApi(connects=[0], reads=[(payload(), 0)])
        server = hw.HandoffPipeServer(api, "NAME", "SDDL", lambda data: None)
        self.assertEqual(server.start(), 0)
        self.addCleanup(server.stop)
        self.assertTrue(wait_until(lambda: api.count("disconnect") >= 1))
        self.assertEqual(api.writes, [])

    def test_handler_exception_acks_busy_with_well_formed_request_id(self):
        def boom(_data):
            raise RuntimeError("FAKE_SCRIPT")

        api = FakePipeApi(
            connects=[0, 0], reads=[(payload(), 0), (payload(request_id="bad id!"), 0)]
        )
        server = hw.HandoffPipeServer(api, "NAME", "SDDL", boom)
        self.assertEqual(server.start(), 0)
        self.addCleanup(server.stop)
        self.assertTrue(wait_until(lambda: len(api.writes) == 2))
        self.assertEqual(ack(api.writes[0]), {"request_id": "req-1", "status": "busy"})
        self.assertEqual(ack(api.writes[1]), {"request_id": None, "status": "busy"})


# ---------------------------------------------------------------------------
# T4: GUI main-thread side (stub, fake widgets)
# ---------------------------------------------------------------------------


class _FakeText:
    def __init__(self):
        self.inserted = []

    def insert(self, _index, value):
        self.inserted.append(value)

    def see(self, _index):
        pass


class _FakeCombo:
    def __init__(self, value):
        self.value = value
        self.set_calls = []

    def get(self):
        return self.value

    def set(self, value):
        self.set_calls.append(value)
        self.value = value


class _FakeRoot:
    def __init__(self):
        self.after_calls = []
        self.grab = None
        self.calls = []
        self.window_state = "normal"

    def after(self, delay, callback):
        self.after_calls.append((delay, callback))

    def grab_current(self):
        return self.grab

    def state(self):
        return self.window_state

    def deiconify(self):
        self.calls.append("deiconify")

    def lift(self):
        self.calls.append("lift")

    def attributes(self, *args):
        self.calls.append(("attributes",) + args)

    def focus_force(self):
        self.calls.append("focus_force")


def fake_groups():
    return [
        {
            "name": "FAKE_GROUP",
            "profile": PROFILE,
            "scripts": [
                {"name": "FAKE_OTHER_1", "query": "SELECT 1"},
                {"name": "FAKE_SCRIPT", "query": "SELECT 2"},
                {"name": "FAKE_OTHER_2", "query": "DELETE FROM FAKE_T"},
            ],
        },
        {
            "name": "FAKE_DUP",
            "profile": PROFILE,
            "scripts": [
                {"name": "FAKE_SCRIPT", "query": "SELECT 3"},
                {"name": "FAKE_SCRIPT", "query": "SELECT 4"},
            ],
        },
        {
            "name": "FAKE_GROUP",
            "profile": "FAKE_OTHER_PROFILE",
            "scripts": [
                {"name": "FAKE_SCRIPT", "query": "SELECT 5"},
            ],
        },
    ]


def fake_saved_profiles():
    """Profiles the Connector knows (Round 23 resolves against these). Fake only."""
    return {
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


def make_gui(busy=False):
    gui = GUI.__new__(GUI)
    gui.root = _FakeRoot()
    gui._main_root = gui.root
    gui.results_text = _FakeText()
    gui.profile_combo = _FakeCombo(PROFILE)
    gui.saved_profiles = fake_saved_profiles()
    gui._active_profile = PROFILE
    gui.script_groups = fake_groups()
    gui._is_busy = mock.Mock(return_value=busy)
    gui.selected = []

    def show_dialog():
        gui.dialog_opened = getattr(gui, "dialog_opened", 0) + 1

        def select(group_name, index):
            gui.selected.append((group_name, index))
            return True

        gui._script_groups_select = select

    gui.show_script_groups_dialog = mock.Mock(side_effect=show_dialog)
    return gui


class ApplyHandoffTests(unittest.TestCase):
    def setUp(self):
        self.spies = {}
        for name in EXECUTION_METHODS:
            patcher = mock.patch.object(GUI, name, autospec=True)
            self.spies[name] = patcher.start()
            self.addCleanup(patcher.stop)

    def tearDown(self):
        for name, spy in self.spies.items():
            self.assertFalse(spy.called, f"{name} must never be called by handoff")

    def request(self, **kw):
        values = {
            "request_id": "req-1",
            "profile_name": PROFILE,
            "group_name": "FAKE_GROUP",
            "script_name": "FAKE_SCRIPT",
        }
        values.update(kw)
        return HandoffRequest(**values)

    def test_ok_opens_script_groups_and_selects_exact_script(self):
        gui = make_gui()
        self.assertEqual(gui._apply_handoff_request(self.request()), HandoffStatus.OK)
        gui.show_script_groups_dialog.assert_called_once_with()
        self.assertEqual(gui.selected, [("FAKE_GROUP", 1)])
        self.assertIn("lift", gui.root.calls)
        self.assertIn("focus_force", gui.root.calls)
        self.assertEqual(gui.profile_combo.set_calls, [])

    def test_iconic_main_window_is_restored(self):
        gui = make_gui()
        gui.root.window_state = "iconic"
        gui._apply_handoff_request(self.request())
        self.assertIn("deiconify", gui.root.calls)

    def test_profile_mismatch_does_not_switch_or_select(self):
        # Round 23 (D23-6, AC-G28/G29a): profile_mismatch now means the Profile
        # is unknown to the Connector; a known other Profile is switched to
        # (covered in tests/test_handoff_group.py).
        gui = make_gui()
        status = gui._apply_handoff_request(self.request(profile_name="FAKE_UNKNOWN_PROFILE"))
        self.assertEqual(status, HandoffStatus.PROFILE_MISMATCH)
        gui.show_script_groups_dialog.assert_not_called()
        self.assertEqual(gui.selected, [])
        self.assertEqual(gui.profile_combo.get(), PROFILE)
        self.assertEqual(gui.profile_combo.set_calls, [])

    def test_not_found_and_ambiguous_do_not_select(self):
        cases = (
            (self.request(script_name="FAKE_NONE"), HandoffStatus.NOT_FOUND),
            (self.request(group_name="FAKE_NONE"), HandoffStatus.NOT_FOUND),
            (self.request(group_name="FAKE_DUP"), HandoffStatus.AMBIGUOUS),
        )
        for request, expected in cases:
            with self.subTest(expected=expected):
                gui = make_gui()
                before = fake_groups()
                self.assertEqual(gui._apply_handoff_request(request), expected)
                gui.show_script_groups_dialog.assert_not_called()
                self.assertEqual(gui.selected, [])
                self.assertEqual(gui.script_groups, before)

    def test_busy_run_answers_busy_without_touching_ui(self):
        gui = make_gui(busy=True)
        self.assertEqual(gui._apply_handoff_request(self.request()), HandoffStatus.BUSY)
        gui.show_script_groups_dialog.assert_not_called()
        self.assertEqual(gui.root.calls, [])

    def test_modal_grab_or_swapped_root_answers_busy(self):
        gui = make_gui()
        gui.root.grab = object()
        self.assertEqual(gui._apply_handoff_request(self.request()), HandoffStatus.BUSY)
        gui = make_gui()
        gui.root = _FakeRoot()  # self.root swapped to an Edit dialog
        self.assertEqual(gui._apply_handoff_request(self.request()), HandoffStatus.BUSY)
        gui.show_script_groups_dialog.assert_not_called()

    def test_commit_refused_answers_busy_without_ui_change(self):
        gui = make_gui()
        gui._handoff_commit = lambda: False
        self.assertEqual(gui._apply_handoff_request(self.request()), HandoffStatus.BUSY)
        gui.show_script_groups_dialog.assert_not_called()
        self.assertEqual(gui.root.calls, [])
        self.assertEqual(gui.selected, [])

    def test_drain_passes_commit_hook_and_clears_it(self):
        gui = make_gui()
        dispatcher = hw.HandoffDispatcher()
        gui._handoff_dispatcher = dispatcher
        worker = threading.Thread(target=dispatcher.handle_message, args=(payload(),), daemon=True)
        worker.start()
        self.assertTrue(wait_until(lambda: not dispatcher._requests.empty()))
        seen = []
        real = gui._handoff_may_apply
        gui._handoff_may_apply = lambda: seen.append(gui._handoff_commit) or real()
        gui._drain_handoff()
        worker.join(3)
        self.assertEqual(len(seen), 1)
        self.assertIsNotNone(seen[0])
        self.assertIsNone(gui._handoff_commit)

    def test_select_failure_reports_not_found(self):
        gui = make_gui()

        def show_dialog():
            gui._script_groups_select = lambda _g, _i: False

        gui.show_script_groups_dialog.side_effect = show_dialog
        self.assertEqual(gui._apply_handoff_request(self.request()), HandoffStatus.NOT_FOUND)


class NativeDialogGuardTests(unittest.TestCase):
    """QA fix T4 round 1: native dialogs set no grab -> counted by a proxy."""

    def setUp(self):
        for name in ("messagebox", "filedialog"):
            patcher = mock.patch.object(app, name, mock.Mock())
            patcher.start()
            self.addCleanup(patcher.stop)
        app._install_native_dialog_guard()

    def test_counts_while_open_and_forwards_mock_attributes(self):
        seen = []
        app.messagebox.askyesno.side_effect = (
            lambda *a, **k: seen.append(app.native_dialog_open()) or True
        )
        self.assertFalse(app.native_dialog_open())
        self.assertTrue(app.messagebox.askyesno("t", "m"))
        self.assertEqual(seen, [True])
        self.assertFalse(app.native_dialog_open())
        app.messagebox.askyesno.assert_called_once_with("t", "m")

    def test_file_dialog_counted_and_exception_restores_depth(self):
        app.filedialog.asksaveasfilename.side_effect = RuntimeError("x")
        with self.assertRaises(RuntimeError):
            app.filedialog.asksaveasfilename()
        self.assertEqual(app._native_dialog_depth, 0)

    def test_install_is_idempotent_and_non_dialog_names_pass_through(self):
        guard = app.messagebox
        app._install_native_dialog_guard()
        self.assertIs(app.messagebox, guard)
        self.assertNotIsInstance(app.messagebox.YES, app._GuardedDialogCall)

    def test_open_dialog_blocks_handoff(self):
        gui = make_gui()
        app.messagebox.showerror.side_effect = lambda *a, **k: seen.append(
            gui._apply_handoff_request(
                HandoffRequest("req-1", PROFILE, "FAKE_GROUP", "FAKE_SCRIPT")
            )
        )
        seen = []
        app.messagebox.showerror("Error", "x")
        self.assertEqual(seen, [HandoffStatus.BUSY])
        gui.show_script_groups_dialog.assert_not_called()
        self.assertEqual(
            gui._apply_handoff_request(
                HandoffRequest("req-2", PROFILE, "FAKE_GROUP", "FAKE_SCRIPT")
            ),
            HandoffStatus.OK,
        )


class DrainAndLogTests(unittest.TestCase):
    def test_drain_finishes_each_request_and_logs_id_and_status_only(self):
        gui = make_gui()
        dispatcher = hw.HandoffDispatcher()
        gui._handoff_dispatcher = dispatcher
        replies = []
        worker = threading.Thread(
            target=lambda: replies.append(dispatcher.handle_message(payload())), daemon=True
        )
        worker.start()
        self.assertTrue(wait_until(lambda: not dispatcher._requests.empty()))
        gui._drain_handoff()
        worker.join(3)
        self.assertEqual(ack(replies[0]), {"request_id": "req-1", "status": "ok"})
        log = "".join(gui.results_text.inserted)
        self.assertIn("req-1", log)
        self.assertIn("ok", log)
        for secret in SECRET_NAMES:
            self.assertNotIn(secret, log)

    def test_notices_are_logged_without_payload(self):
        gui = make_gui()
        dispatcher = hw.HandoffDispatcher()
        gui._handoff_dispatcher = dispatcher
        dispatcher.handle_message(payload(sql="SELECT * FROM FAKE_T", password="FAKE_PW"))
        gui._drain_handoff()
        log = "".join(gui.results_text.inserted)
        self.assertIn("invalid", log)
        for secret in SECRET_NAMES + ("FAKE_PW", "FAKE_T"):
            self.assertNotIn(secret, log)

    def test_apply_exception_still_answers_busy(self):
        gui = make_gui()
        gui._apply_handoff_request = mock.Mock(side_effect=RuntimeError("FAKE_SCRIPT"))
        dispatcher = hw.HandoffDispatcher()
        gui._handoff_dispatcher = dispatcher
        replies = []
        worker = threading.Thread(
            target=lambda: replies.append(dispatcher.handle_message(payload())), daemon=True
        )
        worker.start()
        self.assertTrue(wait_until(lambda: not dispatcher._requests.empty()))
        with mock.patch("builtins.print") as printed:
            gui._drain_handoff()
        worker.join(3)
        self.assertEqual(ack(replies[0])["status"], "busy")
        self.assertNotIn("FAKE_SCRIPT", str(printed.call_args_list))

    def test_every_status_has_a_message_without_names(self):
        gui = make_gui()
        for status in HandoffStatus:
            gui._report_handoff("req-9", status)
        self.assertEqual(len(gui.results_text.inserted), len(HandoffStatus))
        self.assertTrue(all("req-9" in line for line in gui.results_text.inserted))


class ListenerLifecycleTests(unittest.TestCase):
    def test_fail_closed_logs_warning_and_does_not_poll(self):
        gui = make_gui()
        with mock.patch.object(
            app.handoff_windows, "start_handoff_server", return_value=(None, "pipe_in_use_231")
        ):
            self.assertFalse(gui.start_handoff_listener())
        self.assertEqual(gui.root.after_calls, [])
        log = "".join(gui.results_text.inserted)
        self.assertIn("pipe_in_use_231", log)
        self.assertNotIn("S-1-", log)

    def test_not_windows_is_silent(self):
        gui = make_gui()
        with mock.patch.object(
            app.handoff_windows, "start_handoff_server", return_value=(None, None)
        ):
            self.assertFalse(gui.start_handoff_listener())
        self.assertEqual(gui.results_text.inserted, [])

    def test_start_polls_on_main_root_and_stop_is_idempotent(self):
        gui = make_gui()
        server = mock.Mock()
        with mock.patch.object(
            app.handoff_windows, "start_handoff_server", return_value=(server, None)
        ) as start:
            self.assertTrue(gui.start_handoff_listener())
        start.assert_called_once_with(gui._handoff_dispatcher.handle_message)
        self.assertEqual(gui.root.after_calls[0][0], GUI.HANDOFF_POLL_MS)
        gui.stop_handoff_listener()
        gui.stop_handoff_listener()
        server.stop.assert_called_once_with()

    def test_poll_reschedules_and_stops_after_listener_stopped(self):
        gui = make_gui()
        gui._handoff_dispatcher = hw.HandoffDispatcher()
        gui._handoff_server = mock.Mock()
        gui._poll_handoff()
        self.assertEqual(len(gui.root.after_calls), 1)
        gui._handoff_server = None
        gui._poll_handoff()
        self.assertEqual(len(gui.root.after_calls), 1)

    def test_poll_logs_once_when_listener_stopped_itself(self):
        gui = make_gui()
        gui._handoff_dispatcher = hw.HandoffDispatcher()
        gui._handoff_server = mock.Mock(running=False, last_error=6)
        gui._poll_handoff()
        self.assertIsNone(gui._handoff_server)
        self.assertEqual(gui.root.after_calls, [])
        log = "".join(gui.results_text.inserted)
        self.assertIn("listener_error_6", log)
        gui._poll_handoff()
        self.assertEqual(len(gui.results_text.inserted), 1)

    def test_on_closing_stops_listener(self):
        gui = make_gui()
        gui.saved_profiles = {}
        gui.root.destroy = mock.Mock()
        server = mock.Mock()
        gui._handoff_server = server
        gui.on_closing()
        server.stop.assert_called_once_with()
        gui.root.destroy.assert_called_once_with()


class MainStartupTests(unittest.TestCase):
    def test_second_instance_only_focuses_existing_window(self):
        with mock.patch.object(
            app, "_acquire_single_instance", return_value=False
        ), mock.patch.object(app, "_focus_existing_window") as focus, mock.patch.object(
            app.tk, "Tk"
        ) as tk_root, mock.patch.object(
            app.handoff_windows, "start_handoff_server"
        ) as start:
            app.main()
        focus.assert_called_once_with()
        tk_root.assert_not_called()
        start.assert_not_called()

    def test_first_instance_listens_before_mainloop_and_stops_after(self):
        order = []
        fake_app = mock.Mock()
        fake_app.start_handoff_listener.side_effect = lambda: order.append("start")
        fake_app.stop_handoff_listener.side_effect = lambda: order.append("stop")
        root = mock.Mock()
        root.mainloop.side_effect = lambda: order.append("mainloop")
        with mock.patch.object(
            app, "_acquire_single_instance", return_value=True
        ), mock.patch.object(app.tk, "Tk", return_value=root), mock.patch.object(
            app, "DatabaseConnectorGUI", return_value=fake_app
        ):
            app.main()
        self.assertEqual(order, ["start", "mainloop", "stop"])

    def test_listener_start_exception_fails_closed_and_app_runs(self):
        fake_app = mock.Mock()
        fake_app.start_handoff_listener.side_effect = RuntimeError("S-1-5-21-secret")
        root = mock.Mock()
        with mock.patch.object(
            app, "_acquire_single_instance", return_value=True
        ), mock.patch.object(app.tk, "Tk", return_value=root), mock.patch.object(
            app, "DatabaseConnectorGUI", return_value=fake_app
        ):
            app.main()
        root.mainloop.assert_called_once_with()
        warning = fake_app._handoff_log.call_args.args[0]
        self.assertIn("start_failed_RuntimeError", warning)
        self.assertNotIn("S-1-", warning)
        self.assertIsNone(fake_app._handoff_server)


if __name__ == "__main__":
    unittest.main()
