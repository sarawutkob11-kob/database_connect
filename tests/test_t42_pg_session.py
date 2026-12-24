"""T42: pg_session.py cancels and cuts PostgreSQL queries (AC-70, AC-71, AC-72).

Real pg8000 and SQLAlchemy against fake servers on 127.0.0.1; engines are built
the way the app builds them. The two 10 s ceilings are lowered with patches.
No real database is used.
"""

import datetime
import os
import queue
import random
import shutil
import socket
import ssl
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from typing import List, Optional
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
sys.path.insert(0, ROOT)

from sqlalchemy import create_engine, event, text  # noqa: E402

import database_connect_gui as app  # noqa: E402
import pg_session  # noqa: E402
from _fake_pg import FakePgServer  # noqa: E402
from pg_session import CancelOutcome, PgQuery  # noqa: E402

PASSWORD = "S3cretPw"
REPLY_S = 1.0  # CANCEL_REPLY_TIMEOUT_S used here
END_S = 1.0  # QUERY_END_TIMEOUT_S used here
SEVER_MARGIN_S = 2.0  # AC-71: the run ends at most this long after the cut
REAL_CEILINGS = (
    pg_session.CANCEL_REPLY_TIMEOUT_S,
    pg_session.QUERY_END_TIMEOUT_S,
    pg_session.SEVER_WAIT_S,
)


class _Tracked:
    """An engine plus one PgQuery per checkout, as design section 4 describes."""

    def __init__(self, server: FakePgServer, user: str, host: str, **engine_args):
        engine_args.setdefault("pool_pre_ping", True)
        self.engine = create_engine(
            f"postgresql+pg8000://{user}:{PASSWORD}@{host}:{server.port}/db_{user}",
            connect_args=app.DatabaseConnectorGUI.get_connect_args(None, "PostgreSQL"),
            **engine_args,
        )
        app.unblock_pg_socket(self.engine, "PostgreSQL")
        self.queries: dict = {}

        @event.listens_for(self.engine, "checkout")
        def _checkout(dbapi_connection, record, _proxy):
            self.queries[record] = PgQuery(record, dbapi_connection, self.engine)

        @event.listens_for(self.engine, "checkin")
        def _checkin(_dbapi_connection, record):
            query = self.queries.pop(record, None)
            if query is not None:
                pg_session.mark_finished(query)


class _Running:
    """One statement running in its own thread until the server releases it."""

    def __init__(self, server: FakePgServer, tracked: _Tracked) -> None:
        self.server, self.tracked = server, tracked
        self.value = self.error = None
        before = set(tracked.queries.values())
        ready = threading.Event()

        def run() -> None:
            try:
                with tracked.engine.connect() as conn:
                    (self.query,) = set(tracked.queries.values()) - before
                    self.pid = pg_session.backend_pid(self.query.dbapi_connection)
                    ready.set()
                    self.value = conn.execute(text("select 'hang'")).scalar()
            except Exception as error:
                self.error = error
            finally:
                ready.set()

        self.thread = threading.Thread(target=run, daemon=True)
        self.thread.start()
        assert ready.wait(5) and server.wait_hanging(self.pid), repr(self.error)

    def ended(self, timeout: float = SEVER_MARGIN_S) -> bool:
        self.thread.join(timeout)
        return not self.thread.is_alive()


class _Case(unittest.TestCase):
    def setUp(self) -> None:
        self._patch("CANCEL_REPLY_TIMEOUT_S", REPLY_S)
        self._patch("QUERY_END_TIMEOUT_S", END_S)

    def _patch(self, name: str, value: float) -> None:
        patcher = mock.patch.object(pg_session, name, value)
        patcher.start()
        self.addCleanup(patcher.stop)

    def server(self, **kwargs) -> FakePgServer:
        server = FakePgServer(**kwargs)
        self.addCleanup(server.close)
        return server

    def engine(self, server, user="u", host="127.0.0.1", **kwargs) -> _Tracked:
        tracked = _Tracked(server, user, host, **kwargs)
        # cleanups run last-first: the pool goes before the server does
        self.addCleanup(tracked.engine.dispose)
        return tracked

    def running(self, **engine_args):
        server = self.server()
        return server, _Running(server, self.engine(server, **engine_args))

    def stop(self, *queries: PgQuery):
        """stop_queries() off this thread; results without the closing None."""
        events: "queue.SimpleQueue" = queue.SimpleQueue()
        started = time.monotonic()
        worker = threading.Thread(
            target=pg_session.stop_queries, args=(queries, events), daemon=True
        )
        worker.start()
        results = []
        while True:
            try:
                item = events.get(timeout=15)
            except queue.Empty:
                self.fail("stop_queries did not put its closing None")
            if item is None:
                break
            results.append(item)
        elapsed = time.monotonic() - started
        worker.join(2)
        self.assertFalse(worker.is_alive())
        self.assertTrue(events.empty(), "something was put after None")
        return results, elapsed

    def next_pid(self, tracked: _Tracked) -> int:
        """Run one more statement; the backend that served it."""
        with tracked.engine.connect() as conn:
            self.assertEqual(conn.execute(text("select 1")).scalar(), "1")
            return pg_session.backend_pid(conn.connection.dbapi_connection)

    def assert_late_logins_close(self, server: FakePgServer) -> None:
        """The stalled cancel connection logs in, then must hang up by itself."""
        deadline = time.monotonic() + 5
        while len(server.sessions) < 2 and time.monotonic() < deadline:
            time.sleep(0.02)
        self.assertGreaterEqual(len(server.sessions), 2)
        for session in server.sessions[1:]:
            self.assertTrue(session.closed.wait(5))

    def assert_nothing_to_cancel_later(self, server: FakePgServer) -> None:
        for session in server.sessions:
            self.assertNotIn("pg_cancel_backend", " ".join(session.statements))


class DestinationTests(_Case):
    """AC-70: only the running query's own server, login and backend."""

    def test_ac70_two_servers_each_get_only_their_own_pid(self) -> None:
        first, second = self.server(first_pid=100), self.server(first_pid=900)
        a = _Running(first, self.engine(first, user="alice"))
        b = _Running(second, self.engine(second, user="bob"))

        results, _ = self.stop(a.query, b.query)

        self.assertEqual([r.outcome for r in results], [CancelOutcome.CANCELLED] * 2)
        for server, run, user in ((first, a, "alice"), (second, b, "bob")):
            self.assertTrue(run.ended())
            ((caller, target),) = server.cancels
            self.assertEqual(target, run.pid)
            self.assertNotEqual(caller, run.pid, "needs a new connection")
            login = server.sessions[-1].params
            self.assertEqual((login["user"], login["database"]), (user, f"db_{user}"))

    def test_ac70_the_current_connection_of_another_server_is_not_used(self) -> None:
        old, current = self.server(first_pid=100), self.server(first_pid=100)
        previous = _Running(old, self.engine(old, user="olduser"))
        self.next_pid(self.engine(current, user="newuser"))
        sessions_before = len(current.sessions)

        self.stop(previous.query)

        self.assertTrue(previous.ended())
        self.assertEqual([target for _, target in old.cancels], [previous.pid])
        self.assertEqual(current.cancels, [])
        self.assertEqual(len(current.sessions), sessions_before)

    def test_ac70_idle_pooled_connections_are_left_alone(self) -> None:
        server = self.server()
        tracked = self.engine(server)
        with tracked.engine.connect(), tracked.engine.connect():
            pass  # leaves two idle connections in the pool
        run = _Running(server, tracked)

        self.stop(run.query)

        self.assertEqual([target for _, target in server.cancels], [run.pid])

    def test_ac70_connects_to_the_address_in_use_not_the_host_name(self) -> None:
        server, run = self.running(host="localhost")
        used = run.query.dbapi_connection._usock.getpeername()[:2]
        with mock.patch.object(
            pg_session.socket,
            "create_connection",
            wraps=socket.create_connection,
        ) as connect:
            (result,), _ = self.stop(run.query)

        self.assertEqual(result.outcome, CancelOutcome.CANCELLED)
        self.assertEqual(connect.call_args_list[0].args[0], used)


class CancelSucceedsTests(_Case):
    def test_ac71_true_and_ended_keeps_the_connection(self) -> None:
        server, run = self.running()
        connection = run.query.dbapi_connection

        (result,), elapsed = self.stop(run.query)

        self.assertEqual(result.outcome, CancelOutcome.CANCELLED)
        self.assertEqual(result.reason, "")
        self.assertIs(result.query, run.query)
        self.assertFalse(run.query.severed)
        self.assertTrue(run.ended())
        self.assertIn("canceling statement", str(run.error))
        self.assertLess(elapsed, REPLY_S)
        with run.tracked.engine.connect() as conn:
            self.assertIs(conn.connection.dbapi_connection, connection)
            self.assertEqual(conn.execute(text("select 1")).scalar(), "1")

    def test_ac71_answer_just_after_the_query_ended_is_cancelled(self) -> None:
        server, run = self.running(pool_pre_ping=False)
        server.cancel_reply_delay_s = 0.3

        (result,), _ = self.stop(run.query)

        self.assertEqual(result.outcome, CancelOutcome.CANCELLED)
        self.assertFalse(run.query.severed)
        self.assertEqual(self.next_pid(run.tracked), run.pid)

    def test_ac72_does_not_wait_out_the_ceilings_when_the_query_ended(self) -> None:
        self._patch("CANCEL_REPLY_TIMEOUT_S", 8.0)
        self._patch("QUERY_END_TIMEOUT_S", 8.0)
        server, run = self.running()

        _, elapsed = self.stop(run.query)

        self.assertLess(elapsed, 1.0)


class CutTests(_Case):
    """AC-71: no confirmed cancel, or no end after it: the connection is cut."""

    def assert_cut(self, run: _Running, result, outcome: CancelOutcome) -> None:
        self.assertEqual(result.outcome, outcome, result.reason)
        self.assertTrue(run.query.severed)
        self.assertTrue(run.query.finished.is_set())
        self.assertTrue(run.ended(), "the query's thread is still waiting")
        self.assertIsNotNone(run.error)
        self.assertNotIn(PASSWORD, result.reason)
        self.assertNotEqual(self.next_pid(run.tracked), run.pid)

    def _cancel_fails(self, arrange, reason: str, ceiling: float = 0.0) -> None:
        for pre_ping in (True, False):
            with self.subTest(pool_pre_ping=pre_ping):
                server, run = self.running(pool_pre_ping=pre_ping)
                time.sleep(0.05)  # SQLAlchemy compares time.time() to invalidate
                arrange(server)
                (result,), elapsed = self.stop(run.query)
                server.cancel_mode, server.reject_login = "true", ""
                if not pre_ping and result.reason.startswith("Can't create"):
                    self.assertTrue(run.query.severed and run.ended())
                    continue  # nothing is listening for the next checkout
                self.assert_cut(run, result, CancelOutcome.CANCEL_FAILED)
                self.assertRegex(result.reason, reason)
                self.assertLess(elapsed, ceiling + SEVER_MARGIN_S)

    def test_ac71_server_answers_false(self) -> None:
        self._cancel_fails(
            lambda s: setattr(s, "cancel_mode", "false"), "answered false"
        )

    def test_ac71_server_answers_with_an_error(self) -> None:
        self._cancel_fails(
            lambda s: setattr(s, "cancel_mode", "error"),
            "^permission denied to cancel$",
        )

    def test_ac71_server_refuses_the_new_login(self) -> None:
        self._cancel_fails(
            lambda s: setattr(s, "reject_login", "sorry, too many clients already"),
            "too many clients",
        )

    def test_ac71_server_cannot_be_reached(self) -> None:
        server, run = self.running()
        server.stop_listening()

        (result,), elapsed = self.stop(run.query)

        self.assertEqual(result.outcome, CancelOutcome.CANCEL_FAILED)
        self.assertTrue(result.reason)
        self.assertNotIn(PASSWORD, result.reason)
        self.assertTrue(run.query.severed)
        self.assertTrue(run.ended())
        self.assertLess(elapsed, REPLY_S + SEVER_MARGIN_S)

    def test_ac71_no_answer_to_the_cancel(self) -> None:
        self._cancel_fails(
            lambda s: setattr(s, "cancel_mode", "silent"),
            "no answer within|timed out",
            ceiling=REPLY_S,
        )

    def test_ac71_true_but_the_query_does_not_end(self) -> None:
        for pre_ping in (True, False):
            with self.subTest(pool_pre_ping=pre_ping):
                server, run = self.running(pool_pre_ping=pre_ping)
                server.cancel_mode = "noeffect"
                (result,), elapsed = self.stop(run.query)
                server.cancel_mode = "true"
                self.assert_cut(run, result, CancelOutcome.NOT_FINISHED)
                self.assertEqual(result.reason, "")
                self.assertGreaterEqual(elapsed, END_S)
                self.assertLess(elapsed, END_S + SEVER_MARGIN_S)

    def test_ac72_slowest_case_stays_within_both_ceilings_plus_2s(self) -> None:
        server, run = self.running()
        server.cancel_mode = "noeffect"
        server.cancel_reply_delay_s = REPLY_S - 0.3

        (result,), elapsed = self.stop(run.query)

        self.assertEqual(result.outcome, CancelOutcome.NOT_FINISHED)
        self.assertTrue(run.ended())
        self.assertGreaterEqual(elapsed, REPLY_S - 0.3 + END_S)
        self.assertLess(elapsed, REPLY_S + END_S + SEVER_MARGIN_S)

    def test_ac72_real_ceilings(self) -> None:
        reply, end, sever = REAL_CEILINGS
        self.assertEqual((reply, end), (10.0, 10.0))
        self.assertLessEqual(reply + end + sever, 22.0)


class UnknownResultTests(_Case):
    """AC-71, AC-72: the query ended, what happened to the cancel is not known."""

    def test_ac72_next_checkout_gets_a_new_connection(self) -> None:
        self._patch("CANCEL_REPLY_TIMEOUT_S", 8.0)
        self._patch("CONFIRM_GRACE_S", 0.3)
        server, run = self.running(pool_pre_ping=False)
        server.cancel_mode = "silent"
        timer = threading.Timer(0.4, server.finish, [run.pid])
        timer.start()
        self.addCleanup(timer.cancel)

        (result,), elapsed = self.stop(run.query)

        self.assertEqual(result.outcome, CancelOutcome.ALREADY_ENDED)
        self.assertFalse(run.query.severed)
        self.assertEqual([target for _, target in server.cancels], [run.pid])
        self.assertTrue(run.ended())
        self.assertEqual((run.value, run.error), ("1", None))
        self.assertLess(elapsed, 2.0)
        self.assertNotEqual(self.next_pid(run.tracked), run.pid)

    def test_ac71_query_ends_by_itself_before_the_cancel_is_sent(self) -> None:
        server, run = self.running(pool_pre_ping=False)
        server.login_gate.clear()
        timer = threading.Timer(0.3, server.finish, [run.pid])
        timer.start()
        self.addCleanup(timer.cancel)

        (result,), elapsed = self.stop(run.query)
        server.login_gate.set()

        self.assertEqual(result.outcome, CancelOutcome.ALREADY_ENDED)
        self.assertFalse(run.query.severed)
        self.assertLess(elapsed, REPLY_S)
        self.assertTrue(run.ended())
        self.assertEqual((run.value, run.error), ("1", None))
        self.assert_late_logins_close(server)
        self.assertEqual(server.cancels, [])
        self.assertEqual(self.next_pid(run.tracked), run.pid)

    def test_ac71_finished_query_opens_no_connection(self) -> None:
        server, run = self.running()
        server.finish(run.pid)
        self.assertTrue(run.ended())
        sessions = len(server.sessions)

        (result,), _ = self.stop(run.query)

        self.assertEqual(result.outcome, CancelOutcome.ALREADY_ENDED)
        self.assertEqual(len(server.sessions), sessions)
        self.assertFalse(pg_session.sever(run.query))
        self.assertFalse(run.query.severed)
        self.assertEqual(self.next_pid(run.tracked), run.pid)

    def test_ac72_late_cancel_connection_sends_nothing(self) -> None:
        server, run = self.running()
        server.login_gate.clear()

        (result,), _ = self.stop(run.query)
        self.assertEqual(result.outcome, CancelOutcome.CANCEL_FAILED)
        self.assertTrue(run.ended())
        server.login_gate.set()

        self.assert_late_logins_close(server)
        self.assertEqual(server.cancels, [])
        self.assert_nothing_to_cancel_later(server)

    def test_ac72_withdrawn_right_before_sending(self) -> None:
        """The login is done, but the ceiling passes before the SQL goes out."""
        server, run = self.running()
        original = pg_session.send_cancel
        sent = threading.Event()

        def slow_send(query, may_send):
            def late_may_send():
                time.sleep(REPLY_S + 0.3)
                return may_send()

            try:
                original(query, late_may_send)
            finally:
                sent.set()

        with mock.patch.object(pg_session, "send_cancel", slow_send):
            (result,), _ = self.stop(run.query)
            self.assertTrue(sent.wait(5))

        self.assertEqual(result.outcome, CancelOutcome.CANCEL_FAILED)
        self.assertEqual(server.cancels, [])

    def test_ac72_next_run_is_not_touched_by_the_previous_stop(self) -> None:
        server, run = self.running()
        self.stop(run.query)
        self.assertTrue(run.ended())

        again = _Running(server, run.tracked)
        time.sleep(REPLY_S + 0.2)

        self.assertTrue(again.thread.is_alive())
        self.assertFalse(again.query.severed)
        self.assertEqual(len(server.cancels), 1)
        server.finish(again.pid)
        self.assertTrue(again.ended())
        self.assertEqual((again.value, again.error), ("1", None))


class MissingPrivateAttributeTests(_Case):
    """A later pg8000 without `_usock` / `_backend_key_data` must not hang Stop."""

    def test_ac71_without_usock_reports_not_severed(self) -> None:
        server, run = self.running()
        connection = run.query.dbapi_connection
        used = connection._usock
        del connection._usock
        self.addCleanup(setattr, connection, "_usock", used)
        self._patch("SEVER_WAIT_S", 0.5)

        with self.assertLogs("database_connect_gui", "WARNING"):
            (result,), elapsed = self.stop(run.query)

        self.assertEqual(result.outcome, CancelOutcome.CANCEL_FAILED)
        self.assertFalse(run.query.severed)
        self.assertLess(elapsed, REPLY_S + SEVER_MARGIN_S)
        self.assertEqual(server.cancels, [])
        connection._usock = used
        server.finish(run.pid)
        self.assertTrue(run.ended())

    def test_ac71_closed_but_not_checked_in_reports_not_severed(self) -> None:
        # pg8000's close() leaves `_usock` as None until the pool gets it back
        server, run = self.running()
        connection = run.query.dbapi_connection
        used, connection._usock = connection._usock, None
        self.addCleanup(setattr, connection, "_usock", used)
        self._patch("SEVER_WAIT_S", 0.5)

        with self.assertLogs("database_connect_gui", "WARNING"):
            self.assertTrue(pg_session.sever(run.query))
            results, _ = self.stop(run.query)

        self.assertEqual([r.outcome for r in results], [CancelOutcome.CANCEL_FAILED])
        self.assertEqual(results[0].reason, "connection is already closed")
        self.assertFalse(run.query.severed)
        connection._usock = used
        server.finish(run.pid)
        self.assertTrue(run.ended())

    def test_ac71_without_backend_key_data_still_cuts(self) -> None:
        server, run = self.running()
        del run.query.dbapi_connection._backend_key_data

        (result,), _ = self.stop(run.query)

        self.assertIsNone(pg_session.backend_pid(run.query.dbapi_connection))
        self.assertEqual(result.outcome, CancelOutcome.CANCEL_FAILED)
        self.assertEqual(result.reason, "backend pid is unknown")
        self.assertTrue(run.query.severed)
        self.assertTrue(run.ended())
        self.assertEqual(server.cancels, [])


class ReportingTests(_Case):
    def test_ac72_no_queries_gives_only_none(self) -> None:
        results, _ = self.stop()
        self.assertEqual(results, [])

    def test_ac72_each_result_arrives_as_soon_as_it_is_known(self) -> None:
        quick, slow = self.server(), self.server()
        slow.cancel_mode = "noeffect"
        a = _Running(quick, self.engine(quick))
        b = _Running(slow, self.engine(slow))
        events: "queue.SimpleQueue" = queue.SimpleQueue()
        worker = threading.Thread(
            target=pg_session.stop_queries, args=((b.query, a.query), events)
        )
        worker.start()

        first = events.get(timeout=5)
        self.assertIs(first.query, a.query)
        self.assertTrue(b.thread.is_alive())
        self.assertIs(events.get(timeout=5).query, b.query)
        self.assertIsNone(events.get(timeout=5))
        worker.join(2)
        self.assertTrue(a.ended() and b.ended())

    def test_ac72_unexpected_error_still_reports_and_cuts(self) -> None:
        server, run = self.running()
        with mock.patch.object(
            pg_session, "stop_query", side_effect=RuntimeError("boom")
        ), self.assertLogs("database_connect_gui", "WARNING"):
            (result,), _ = self.stop(run.query)

        self.assertEqual(result.outcome, CancelOutcome.CANCEL_FAILED)
        self.assertEqual(result.reason, "boom")
        self.assertTrue(run.query.severed)
        self.assertTrue(run.ended())

    def test_ac72_one_result_per_query_when_out_of_threads(self) -> None:
        server = self.server()
        tracked = self.engine(server)
        runs = [_Running(server, tracked), _Running(server, tracked)]
        start = threading.Thread.start

        def no_stop_threads(thread: threading.Thread) -> None:
            if thread.name == "pg-stop":
                raise RuntimeError("can't start new thread")
            start(thread)

        with mock.patch.object(threading.Thread, "start", no_stop_threads):
            results, _ = self.stop(*(run.query for run in runs))

        self.assertEqual([r.query for r in results], [run.query for run in runs])
        self.assertTrue(all(run.ended() for run in runs))

    def test_ac72_none_is_put_even_when_reporting_itself_fails(self) -> None:
        server, run = self.running()
        unhandled: list = []
        with mock.patch.object(
            pg_session, "stop_query", side_effect=RuntimeError("boom")
        ), mock.patch.object(
            pg_session, "_cut", side_effect=RuntimeError("again")
        ), mock.patch.object(
            threading, "excepthook", unhandled.append
        ), self.assertLogs("database_connect_gui", "WARNING"):
            results, _ = self.stop(run.query)

        self.assertEqual(results, [])
        self.assertEqual(len(unhandled), 1)
        server.finish(run.pid)
        self.assertTrue(run.ended())


class RaceTests(_Case):
    """The query ends at about the same moment as the cut or the cancel."""

    def test_ac71_cut_while_the_query_is_ending(self) -> None:
        server = self.server()
        tracked = self.engine(server)
        rng = random.Random(42)
        for round_no in range(40):
            run = _Running(server, tracked)
            timer = threading.Timer(rng.uniform(0, 0.004), server.finish, [run.pid])
            timer.start()
            time.sleep(rng.uniform(0, 0.004))

            cut = pg_session.sever(run.query)

            self.assertTrue(run.ended(), f"round {round_no}")
            timer.join()
            self.assertEqual(cut, run.query.severed, f"round {round_no}")
            self.assertTrue(run.query.finished.is_set())
            time.sleep(0.02)  # SQLAlchemy compares time.time() to invalidate
            self.next_pid(tracked)

    def test_ac72_stop_while_the_query_is_ending(self) -> None:
        server = self.server()
        tracked = self.engine(server)
        rng = random.Random(43)
        for round_no in range(30):
            run = _Running(server, tracked)
            timer = threading.Timer(rng.uniform(0, 0.02), server.finish, [run.pid])
            timer.start()

            (result,), elapsed = self.stop(run.query)

            timer.join()
            self.assertIn(
                result.outcome,
                (CancelOutcome.CANCELLED, CancelOutcome.ALREADY_ENDED),
                f"round {round_no}: {result.reason}",
            )
            self.assertFalse(run.query.severed, f"round {round_no}")
            self.assertTrue(run.ended(), f"round {round_no}")
            self.assertLess(elapsed, REPLY_S + END_S)
            self.next_pid(tracked)
        self.assertEqual(server.hanging_pids(), [])


def _write_certificate(folder: str) -> Optional[tuple]:
    """Self-signed certificate made for this run; None without a tool for it."""
    cert_file = os.path.join(folder, "cert.pem")
    key_file = os.path.join(folder, "key.pem")
    try:
        from cryptography import x509
        from cryptography.hazmat.primitives import hashes, serialization
        from cryptography.hazmat.primitives.asymmetric import ec
    except ImportError:
        openssl = shutil.which("openssl")
        if openssl is None:
            return None
        subprocess.run(
            [openssl, "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "1",
             "-subj", "/CN=127.0.0.1", "-keyout", key_file, "-out", cert_file],
            check=True, capture_output=True, timeout=60,
        )
        return cert_file, key_file
    key = ec.generate_private_key(ec.SECP256R1())
    name = x509.Name([x509.NameAttribute(x509.NameOID.COMMON_NAME, "127.0.0.1")])
    now = datetime.datetime.now(datetime.timezone.utc)
    cert = (
        x509.CertificateBuilder()
        .subject_name(name)
        .issuer_name(name)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - datetime.timedelta(days=1))
        .not_valid_after(now + datetime.timedelta(days=1))
        .sign(key, hashes.SHA256())
    )
    with open(cert_file, "wb") as out:
        out.write(cert.public_bytes(serialization.Encoding.PEM))
    with open(key_file, "wb") as out:
        out.write(
            key.private_bytes(
                serialization.Encoding.PEM,
                serialization.PrivateFormat.PKCS8,
                serialization.NoEncryption(),
            )
        )
    return cert_file, key_file


class TlsTests(_Case):
    """pg8000 uses TLS whenever the server offers it."""

    @classmethod
    def setUpClass(cls) -> None:
        with tempfile.TemporaryDirectory() as folder:
            made = _write_certificate(folder)
            if made is None:
                raise unittest.SkipTest("no cryptography package or openssl")
            cls.context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            cls.context.load_cert_chain(*made)

    def running_tls(self):
        server = self.server(ssl_context=self.context)
        run = _Running(server, self.engine(server))
        self.assertIsInstance(run.query.dbapi_connection._usock, ssl.SSLSocket)
        return server, run

    def test_ac71_cancel_goes_over_tls_and_keeps_the_connection(self) -> None:
        server, run = self.running_tls()

        (result,), _ = self.stop(run.query)

        self.assertEqual(result.outcome, CancelOutcome.CANCELLED, result.reason)
        self.assertTrue(server.sessions[-1].tls)
        self.assertEqual([target for _, target in server.cancels], [run.pid])
        self.assertTrue(run.ended())
        self.assertEqual(self.next_pid(run.tracked), run.pid)

    def test_ac71_cut_wakes_a_tls_read(self) -> None:
        for mode, outcome in (
            ("false", CancelOutcome.CANCEL_FAILED),
            ("silent", CancelOutcome.CANCEL_FAILED),
            ("noeffect", CancelOutcome.NOT_FINISHED),
        ):
            with self.subTest(mode):
                server, run = self.running_tls()
                server.cancel_mode = mode
                time.sleep(0.05)
                (result,), elapsed = self.stop(run.query)
                server.cancel_mode = "true"
                self.assertEqual(result.outcome, outcome, result.reason)
                self.assertTrue(run.query.severed)
                self.assertTrue(run.ended())
                self.assertLess(elapsed, REPLY_S + END_S + SEVER_MARGIN_S)
                self.assertNotEqual(self.next_pid(run.tracked), run.pid)

    def test_ac71_old_tls_socket_cannot_reach_a_reused_handle(self) -> None:
        server, run = self.running_tls()
        old = run.query.dbapi_connection._usock
        handle = old.fileno()

        self.assertTrue(pg_session.sever(run.query))
        self.assertTrue(run.query.severed)
        self.assertTrue(run.ended())

        self.assertIsNone(old._sslobj, "OpenSSL still holds the handle number")
        self.assertEqual(old.fileno(), -1)
        pairs: List[tuple] = []
        self.addCleanup(lambda: [s.close() for pair in pairs for s in pair])
        for _ in range(300):
            pairs.append(socket.socketpair())
            a, b = pairs[-1]
            if handle in (a.fileno(), b.fileno()):
                break
        with self.assertRaises(OSError):
            old.sendall(b"rollback after the cut")
        for a, b in pairs:
            for receiver in (a, b):
                receiver.setblocking(False)
                with self.assertRaises(BlockingIOError):
                    receiver.recv(100)


class ImportTests(unittest.TestCase):
    def test_module_does_not_import_tkinter_or_the_app(self) -> None:
        code = (
            "import sys, pg_session; "
            "bad = {'tkinter', '_tkinter', 'database_connect_gui'} & set(sys.modules); "
            "print(sorted(bad))"
        )
        done = subprocess.run(
            [sys.executable, "-c", code],
            cwd=ROOT, capture_output=True, text=True, timeout=60,
        )
        self.assertEqual((done.returncode, done.stdout.strip()), (0, "[]"), done.stderr)


if __name__ == "__main__":
    unittest.main()
