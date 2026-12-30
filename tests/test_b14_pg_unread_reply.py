"""B14: after pg8000 fails to convert a value, the next statement gets its own result.

pg8000 gives up partway through the reply and leaves the rest in the socket, so
the connection must not be used again. The real program runs against a fake
PostgreSQL server on 127.0.0.1 with pool_pre_ping=True. No real database is used.
"""

import contextlib
import os
import struct
import sys
import threading
import unittest
from typing import Any, Optional, Tuple
from unittest import mock

TESTS_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, TESTS_DIR)
sys.path.insert(0, os.path.dirname(TESTS_DIR))

from sqlalchemy import create_engine, event  # noqa: E402

import _fake_pg  # noqa: E402
import database_connect_gui as app  # noqa: E402

_TIME_OID, _INTERVAL_OID, _JSONB_OID = 1083, 1186, 3802

# word in the statement -> (column type, value pg8000 cannot convert, its error)
UNREADABLE = {
    "bad_time": (_TIME_OID, b"24:00:00", ValueError),
    "bad_interval": (_INTERVAL_OID, b"9999999999 days", OverflowError),
    "bad_jsonb": (_JSONB_OID, b"[" * 100000 + b"]" * 100000, RecursionError),
}
# the statements do not start with "select": the reply then carries its own "T"
SELECT_SQL = "with v as (select 1) select {}"
MODIFY_SQL = "update t set a = 1 returning {}"


def _table(oid: int, value: bytes) -> bytes:
    column = b"c\x00" + struct.pack("!ihihih", 0, 0, oid, -1, -1, 0)
    return (
        _fake_pg._msg(b"T", struct.pack("!h", 1) + column)
        + _fake_pg._msg(b"D", struct.pack("!hi", 1, len(value)) + value)
        + _fake_pg._msg(b"C", b"SELECT 1\x00")
    )


class _Runner:
    """The parts of the GUI that the two run paths use."""

    read_sql_dataframe = app.DatabaseConnectorGUI.read_sql_dataframe
    _execute_modification = app.DatabaseConnectorGUI._execute_modification
    _hold_when_stopped = app.DatabaseConnectorGUI._hold_when_stopped

    def __init__(self) -> None:
        self.engine = None
        self._active_db_lock = threading.Lock()
        self._pg_queries: dict = {}

    def _log_on_main_thread(self, _line: str) -> None:
        pass


class _Case(unittest.TestCase):
    def setUp(self) -> None:
        self.server = _fake_pg.FakePgServer()
        self.addCleanup(self.server.close)
        self.server.replies = {"own_result": ["OWN"]}
        self.on_begin = None  # called instead of the normal reply to "begin"
        normal = self.server._execute

        def execute(sql: str, session: Any) -> Optional[bytes]:
            if self.on_begin is not None and sql.startswith("begin"):
                return self.on_begin(lambda: normal(sql, session))
            for word, (oid, value, _error) in UNREADABLE.items():
                if word in sql:
                    return _table(oid, value)
            if "copy_reply" in sql:  # COPY with no stream to receive the data
                return (
                    _fake_pg._msg(b"H", struct.pack("!bh", 0, 0))
                    + _fake_pg._msg(b"d", b"1\n")
                    + _fake_pg._msg(b"c")
                    + _fake_pg._msg(b"C", b"COPY 1\x00")
                )
            if "server_error" in sql:
                return self.server._fail(session, "42P01", "no such table")
            return normal(sql, session)

        self.server._execute = execute
        self.runner = _Runner()
        self.runner.engine = self.new_engine()

    def new_engine(self) -> Any:
        engine = create_engine(
            f"postgresql+pg8000://u:x@127.0.0.1:{self.server.port}/d",
            pool_pre_ping=True,
            connect_args={"timeout": 5},
        )
        self.addCleanup(engine.dispose)
        return engine

    def pooled(self) -> Any:
        """The driver connection the next statement would get."""
        connection = self.runner.engine.raw_connection()
        try:
            return connection.driver_connection
        finally:
            connection.close()

    def run_path(self, path: str, what: str) -> Any:
        if path == "select":
            return self.runner.read_sql_dataframe(SELECT_SQL.format(what))
        return self.runner._execute_modification(MODIFY_SQL.format(what))

    def assert_own_results(self) -> None:
        for _ in range(3):
            frame = self.runner.read_sql_dataframe("select own_result")
            self.assertEqual(frame.values.tolist(), [["OWN"]])
            self.assertEqual(list(frame.columns), ["c"])


class UnreadableValueTests(_Case):
    def check(self, path: str, word: str, expected: type) -> None:
        before = self.pooled()
        with self.assertRaises(expected):
            self.run_path(path, word)
        self.assertIsNot(self.pooled(), before)
        self.assert_own_results()
        self.assertNotIn("commit", self.server.sessions[0].statements)

    def test_select(self) -> None:
        for word, (_oid, _value, expected) in UNREADABLE.items():
            with self.subTest(word):
                self.runner.engine = self.new_engine()
                self.server.sessions.clear()
                self.check("select", word, expected)

    def test_modification(self) -> None:
        for word, (_oid, _value, expected) in UNREADABLE.items():
            with self.subTest(word):
                self.runner.engine = self.new_engine()
                self.server.sessions.clear()
                self.check("modification", word, expected)

    def test_copy_without_a_stream(self) -> None:
        for path in ("select", "modification"):
            with self.subTest(path):
                before = self.pooled()
                with self.assertRaises(Exception):
                    self.run_path(path, "copy_reply")
                self.assertIsNot(self.pooled(), before)
                self.assert_own_results()

    def test_statement_under_stop_event(self) -> None:
        """A worker's run (Stop not pressed) discards the connection too."""
        for path in ("select", "modification"):
            with self.subTest(path):
                before = self.pooled()
                run = app._with_stop_event(
                    threading.Event(), lambda: self.run_path(path, "bad_time")
                )
                with self.assertRaises(ValueError):
                    run()
                self.assertIsNot(self.pooled(), before)
                self.assert_own_results()


class SameMessageTests(_Case):
    def error_of(self, path: str, word: str) -> Tuple[type, str]:
        self.runner.engine = self.new_engine()
        with self.assertRaises(Exception) as caught:
            self.run_path(path, word)
        return type(caught.exception), str(caught.exception)

    def test_error_text_is_unchanged(self) -> None:
        for path in ("select", "modification"):
            for word in (*UNREADABLE, "server_error"):
                with self.subTest(path=path, word=word):
                    with mock.patch.object(
                        app,
                        "_discarding_unread_connection",
                        lambda *_args: contextlib.nullcontext(),
                    ):
                        before = self.error_of(path, word)
                    self.assertEqual(self.error_of(path, word), before)

    def test_copy_reports_its_own_error(self) -> None:
        """Before B14 the modification path showed an AttributeError from reading
        the leftover reply, instead of the statement's own error."""
        for path in ("select", "modification"):
            with self.subTest(path):
                _kind, message = self.error_of(path, "copy_reply")
                self.assertIn("output stream is required", message)

    def test_failed_discard_keeps_the_statement_error(self) -> None:
        connection = mock.Mock()
        connection.invalidate.side_effect = RuntimeError("cannot close")
        with self.assertRaisesRegex(ValueError, "the statement"):
            with app._discarding_unread_connection(self.runner.engine, connection):
                raise ValueError("the statement")
        connection.invalidate.assert_called_once_with()


class ConnectionKeptTests(_Case):
    def test_error_from_the_server(self) -> None:
        for path in ("select", "modification"):
            with self.subTest(path):
                before = self.pooled()
                with self.assertRaisesRegex(Exception, "42P01"):
                    self.run_path(path, "server_error")
                self.assertIs(self.pooled(), before)
                self.assert_own_results()

    def stopped_run(self, path: str, stop: threading.Event) -> None:
        run = app._with_stop_event(stop, lambda: self.run_path(path, "own_result"))
        self.server.statements.clear()
        with self.assertRaises(app.StoppedBeforeSend):
            run()
        for sql in (SELECT_SQL, MODIFY_SQL):
            self.assertNotIn(sql.format("own_result"), self.server.statements)

    def test_stop_before_anything_is_sent(self) -> None:
        stop = threading.Event()
        stop.set()
        for path in ("select", "modification"):
            with self.subTest(path):
                before = self.pooled()
                self.stopped_run(path, stop)
                self.assertIs(self.pooled(), before)
                self.assert_own_results()

    def stop_during_begin(self, path: str, answer: str) -> bool:
        """True when the same connection is used afterwards."""
        stop = threading.Event()

        def on_begin(normal: Any) -> Optional[bytes]:
            stop.set()
            if answer == "ok":
                return normal()
            if answer == "cancelled":
                return _fake_pg._error("57014", "canceling statement")
            raise OSError("cut")  # the server closes the connection

        # a new connection is not pre-pinged: "begin" goes out after check-out
        self.runner.engine = self.new_engine()
        self.pooled()  # the dialect's first-connect queries
        self.runner.engine.dispose()
        used: list = []
        event.listen(
            self.runner.engine, "checkout", lambda conn, *_args: used.append(conn)
        )
        self.on_begin = on_begin
        try:
            self.stopped_run(path, stop)
        finally:
            self.on_begin = None
        kept = self.pooled() is used[0]
        self.assert_own_results()
        return kept

    def test_stop_while_begin_waits(self) -> None:
        # a cut connection has no reply to leave behind, but it is dead: discard it
        for answer, kept in (("ok", True), ("cancelled", True), ("cut", False)):
            for path in ("select", "modification"):
                with self.subTest(answer=answer, path=path):
                    self.assertEqual(self.stop_during_begin(path, answer), kept)


if __name__ == "__main__":
    unittest.main()
