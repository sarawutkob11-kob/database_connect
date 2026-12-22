"""Review-fix QA (T3/T4/T5): the ACK always matches what the UI did.

Invariant for every request: ACK "ok" <=> applied; ACK "busy" => not applied;
no ACK (None) is the only allowed answer when the outcome is unknown.
Never busy-but-applied, never ok-but-not-applied.

Timings are scaled down (reply_timeout 0.4 s, APPLY_GRACE patched to 0.3 s);
the main thread is a fake that follows the real _drain_handoff protocol
(next_request -> commit right before the UI change -> finish). No Tk, no DB.
"""

import json
import os
import sys
import threading
import time
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import handoff_windows as hw  # noqa: E402
from handoff_protocol import HandoffStatus  # noqa: E402
from test_handoff_dispatch import FakePipeApi, wait_until  # noqa: E402

TIMEOUT = 0.4
GRACE = 0.3


def body(rid):
    return json.dumps(
        {
            "version": 1,
            "request_id": rid,
            "profile_name": "P",
            "group_name": "G",
            "script_name": "S",
        }
    ).encode()


class FakeMainThread:
    """Mimics _drain_handoff + _apply_handoff_request with scripted delays."""

    def __init__(self, dispatcher, before_claim=0.0, before_commit=0.0, after_commit=0.0):
        self.dispatcher = dispatcher
        self.before_claim = before_claim
        self.before_commit = before_commit
        self.after_commit = after_commit
        self.applied = []
        self.finished = {}
        self.stop = threading.Event()
        self.thread = threading.Thread(target=self._loop, daemon=True)

    def start(self):
        self.thread.start()
        return self

    def _loop(self):
        if self.before_claim:
            time.sleep(self.before_claim)  # main thread busy elsewhere
        while not self.stop.is_set():
            pending = self.dispatcher.next_request()
            if pending is None:
                time.sleep(0.005)
                continue
            status = HandoffStatus.BUSY
            try:
                time.sleep(self.before_commit)  # resolve etc.
                if pending.commit():
                    self.applied.append(pending.request.request_id)  # first UI change
                    time.sleep(self.after_commit)  # dialog opening / selection
                    status = HandoffStatus.OK
            finally:
                pending.finish(status)
                self.finished[pending.request.request_id] = status

    def close(self):
        self.stop.set()
        self.thread.join(5)


class AckMatchesUiTests(unittest.TestCase):

    def setUp(self):
        patcher = mock.patch.object(hw, "APPLY_GRACE_SECONDS", GRACE)
        patcher.start()
        self.addCleanup(patcher.stop)

    def check(self, rid, reply, applied):
        if reply is None:
            return "none"  # unknown outcome: no ACK is allowed
        status = json.loads(reply)["status"]
        if rid in applied:
            self.assertEqual(status, "ok", f"{rid}: applied but ACK {status}")
        else:
            self.assertEqual(status, "busy", f"{rid}: not applied but ACK {status}")
        return status

    def run_one(self, before_claim, before_commit, after_commit):
        dispatcher = hw.HandoffDispatcher(reply_timeout=TIMEOUT)
        main = FakeMainThread(dispatcher, before_claim, before_commit, after_commit).start()
        try:
            reply = dispatcher.handle_message(body("r"))
            # let a late main thread finish, so "applied" is final
            time.sleep(max(0.0, before_claim + before_commit + after_commit - TIMEOUT) + 0.1)
        finally:
            main.close()
        return reply, main

    def test_sweep_around_the_deadline(self):
        outcomes = {}
        for before_claim in (0.0, 0.3, 0.36, 0.5):
            for before_commit in (0.0, 0.12):
                for after_commit in (0.0, 0.5, 0.9):
                    key = (before_claim, before_commit, after_commit)
                    with self.subTest(key=key):
                        reply, main = self.run_one(*key)
                        outcomes[key] = self.check("r", reply, main.applied)
        # the sweep really hit all three kinds of answer
        self.assertIn("ok", outcomes.values())
        self.assertIn("busy", outcomes.values())
        self.assertIn("none", outcomes.values())

    def test_no_ack_only_when_committed_and_too_slow(self):
        reply, main = self.run_one(0.0, 0.0, TIMEOUT + GRACE + 0.3)
        self.assertIsNone(reply)
        self.assertEqual(main.applied, ["r"])  # UI was changed: busy would be a lie

    def test_slow_before_commit_near_deadline_is_busy_and_untouched(self):
        reply, main = self.run_one(0.0, TIMEOUT, 0.0)
        self.assertEqual(json.loads(reply)["status"], "busy")
        self.assertEqual(main.applied, [])

    def test_burst_while_main_thread_slow(self):
        dispatcher = hw.HandoffDispatcher(reply_timeout=TIMEOUT)
        main = FakeMainThread(dispatcher, before_commit=0.03, after_commit=0.12).start()
        replies, lock = {}, threading.Lock()

        def client(i):
            reply = dispatcher.handle_message(body(f"b-{i}"))
            with lock:
                replies[f"b-{i}"] = reply

        threads = [threading.Thread(target=client, args=(i,), daemon=True) for i in range(14)]
        for t in threads:
            t.start()
            time.sleep(0.01)
        for t in threads:
            t.join(5)
        time.sleep(GRACE + 0.2)
        main.close()
        self.assertEqual(len(replies), 14)
        kinds = [self.check(rid, reply, main.applied) for rid, reply in replies.items()]
        self.assertIn("ok", kinds)
        self.assertIn("busy", kinds)
        self.assertEqual(len(set(main.applied)), len(main.applied))  # each at most once
        self.assertIsNone(dispatcher.next_request())  # nothing left to apply later


class CloseDuringSlowApplyTests(unittest.TestCase):

    def setUp(self):
        patcher = mock.patch.object(hw, "APPLY_GRACE_SECONDS", GRACE)
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_stop_while_committed_apply_is_slow_writes_no_ack(self):
        api = FakePipeApi(connects=[0], reads=[(body("c-1"), 0)])
        dispatcher = hw.HandoffDispatcher(reply_timeout=TIMEOUT)
        main = FakeMainThread(dispatcher, after_commit=1.5).start()
        self.addCleanup(main.close)
        server = hw.HandoffPipeServer(api, "fake", "sddl", dispatcher.handle_message)
        self.assertEqual(server.start(), 0)
        self.addCleanup(server.stop, 0.5)
        self.assertTrue(wait_until(lambda: main.applied == ["c-1"], 2))

        started = time.monotonic()
        stopped = server.stop(timeout=hw.STOP_TIMEOUT_SECONDS)
        took = time.monotonic() - started
        self.assertLessEqual(took, hw.STOP_TIMEOUT_SECONDS + 0.5)  # close never hangs
        self.assertTrue(wait_until(lambda: not server.running, 3))
        self.assertTrue(stopped or not server.running)
        self.assertEqual(api.writes, [])  # no ACK at all (busy would be wrong: UI changed)

    def test_stop_before_claim_never_applies_later(self):
        api = FakePipeApi(connects=[0], reads=[(body("c-2"), 0)])
        dispatcher = hw.HandoffDispatcher(reply_timeout=TIMEOUT)
        server = hw.HandoffPipeServer(api, "fake", "sddl", dispatcher.handle_message)
        self.assertEqual(server.start(), 0)
        self.assertTrue(wait_until(lambda: api.count("read") >= 1, 2))
        time.sleep(0.05)
        server.stop()
        self.assertTrue(wait_until(lambda: not server.running, 3))
        # the main thread comes back after close: the request is gone
        main = FakeMainThread(dispatcher).start()
        time.sleep(0.1)
        main.close()
        self.assertEqual(main.applied, [])
        self.assertEqual(api.writes, [])


if __name__ == "__main__":
    unittest.main()
