"""T37: the PostgreSQL connect timeout must not limit later queries.

A small fake PostgreSQL server on 127.0.0.1 speaks enough of the v3 protocol
for pg8000 + SQLAlchemy. No real database is used.
"""

import ast
import os
import socket
import sqlite3
import struct
import sys
import threading
import time
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sqlalchemy import create_engine, text  # noqa: E402

import database_connect_gui as app  # noqa: E402
from _connect import connect_and_wait  # noqa: E402

TIMEOUT_S = 0.5  # connect timeout used here instead of the app's 10 s
SLOW_S = 1.2  # server delay for statements containing "slow"


def _msg(code: bytes, body: bytes = b"") -> bytes:
    return code + struct.pack("!i", len(body) + 4) + body


READY = _msg(b"Z", b"I")


def _value(sql: str) -> str:
    sql = sql.lower()
    if "version" in sql:
        return "PostgreSQL 15.0"
    if "standard_conforming_strings" in sql:
        return "on"
    if "isolation" in sql:
        return "read committed"
    if "current_schema" in sql:
        return "public"
    return "1"


def _returns_rows(sql: str) -> bool:
    return sql.lstrip().lower().startswith(("select", "show"))


def _row_description() -> bytes:
    field = b"c\x00" + struct.pack("!ihihih", 0, 0, 25, -1, -1, 0)  # text
    return _msg(b"T", struct.pack("!h", 1) + field)


def _result(sql: str) -> bytes:
    if "slow" in sql:
        time.sleep(SLOW_S)
    if not _returns_rows(sql):
        return _msg(b"C", b"SET\x00")
    value = _value(sql).encode()
    row = _msg(b"D", struct.pack("!hi", 1, len(value)) + value)
    return row + _msg(b"C", b"SELECT 1\x00")


class FakePgServer:
    def __init__(self, silent: bool = False) -> None:
        self.silent = silent  # accept the TCP connection, never answer
        self._open: list = []
        self._listener = socket.create_server(("127.0.0.1", 0))
        self.port = self._listener.getsockname()[1]
        threading.Thread(target=self._accept, daemon=True).start()

    def close(self) -> None:
        for sock in [self._listener, *self._open]:
            sock.close()

    def _accept(self) -> None:
        while True:
            try:
                conn, _ = self._listener.accept()
            except OSError:
                return
            self._open.append(conn)
            if not self.silent:
                threading.Thread(target=self._serve, args=(conn,), daemon=True).start()

    def _serve(self, conn: socket.socket) -> None:
        try:
            with conn, conn.makefile("rb") as reader:
                reader.read(8)  # SSLRequest
                conn.sendall(b"N")
                reader.read(struct.unpack("!i", reader.read(4))[0] - 4)  # startup
                conn.sendall(_msg(b"R", struct.pack("!i", 0)) + READY)
                self._session(conn, reader)
        except (OSError, struct.error):
            return  # client went away

    def _session(self, conn: socket.socket, reader) -> None:
        sql, pending = "", b""
        while True:
            code = reader.read(1)
            if code in (b"", b"X"):
                return
            body = reader.read(struct.unpack("!i", reader.read(4))[0] - 4)
            if code == b"Q":
                sql = body[:-1].decode()
                head = _row_description() if _returns_rows(sql) else b""
                conn.sendall(head + _result(sql) + READY)
            elif code == b"P":
                sql = body.split(b"\x00")[1].decode()
                pending = _msg(b"1")
            elif code == b"D":
                pending = _msg(b"t", struct.pack("!h", 0))
                pending += _row_description() if _returns_rows(sql) else _msg(b"n")
            elif code == b"B":
                pending = _msg(b"2")
            elif code == b"E":
                pending = _result(sql)
            elif code == b"S":
                conn.sendall(pending + READY)
                pending = b""


def _engine(port: int):
    return create_engine(
        f"postgresql+pg8000://u:p@127.0.0.1:{port}/d",
        connect_args={"timeout": TIMEOUT_S},
        pool_pre_ping=True,
    )


class PgSocketTimeoutTests(unittest.TestCase):
    def setUp(self) -> None:
        self.server = FakePgServer()
        self.addCleanup(self.server.close)

    def _query(self, engine, sql: str) -> str:
        with engine.connect() as conn:
            return conn.execute(text(sql)).scalar()

    def test_slow_query_and_the_next_one_succeed(self) -> None:
        engine = _engine(self.server.port)
        app.unblock_pg_socket(engine, "PostgreSQL")
        self.addCleanup(engine.dispose)
        self.assertEqual(self._query(engine, "select 'slow'"), "1")
        self.assertEqual(self._query(engine, "select 1"), "1")

    def test_without_the_reset_the_slow_query_fails(self) -> None:
        engine = _engine(self.server.port)
        self.addCleanup(engine.dispose)
        with self.assertRaises(Exception) as caught:
            self._query(engine, "select 'slow'")
        self.assertIn("timed out", str(caught.exception))

    def test_silent_server_still_times_out_on_connect(self) -> None:
        silent = FakePgServer(silent=True)
        self.addCleanup(silent.close)
        engine = _engine(silent.port)
        app.unblock_pg_socket(engine, "PostgreSQL")
        self.addCleanup(engine.dispose)
        started = time.perf_counter()
        with self.assertRaises(Exception):
            engine.connect()
        self.assertLess(time.perf_counter() - started, TIMEOUT_S + 3)

    def test_connection_test_button_applies_the_reset(self) -> None:
        stub = mock.Mock()
        stub.get_connection_string.return_value = (
            f"postgresql+pg8000://u:p@127.0.0.1:{self.server.port}/d"
        )
        stub.get_connect_args.return_value = {"timeout": TIMEOUT_S}
        with mock.patch.object(app, "text", lambda _sql: text("select 'slow'")):
            ok, message = app.DatabaseConnectorGUI._run_connection_test(
                stub, "PostgreSQL", "u", "p", "127.0.0.1", str(self.server.port), "d"
            )
        self.assertTrue(ok, message)


class OtherDatabaseTests(unittest.TestCase):
    def test_connect_args_are_unchanged(self) -> None:
        expected = {
            "PostgreSQL": {"timeout": 10},
            "MySQL": {"connect_timeout": 10},
            "Microsoft SQL Server": {"timeout": 10},
            "Oracle": {},
        }
        for db_type, args in expected.items():
            got = app.DatabaseConnectorGUI.get_connect_args(None, db_type)
            self.assertEqual(got, args, db_type)

    def test_no_listener_for_other_databases(self) -> None:
        engine = create_engine("sqlite://")
        with mock.patch.object(app.event, "listen") as listen:
            for db_type in ("MySQL", "Microsoft SQL Server", "Oracle"):
                app.unblock_pg_socket(engine, db_type)
        listen.assert_not_called()

    def test_connection_without_pg8000_socket_attribute_still_works(self) -> None:
        engine = create_engine("sqlite://")
        app.unblock_pg_socket(engine, "PostgreSQL")
        with self.assertLogs("database_connect_gui", "WARNING"):
            with engine.connect() as conn:
                self.assertEqual(conn.execute(text("select 1")).scalar(), 1)
        engine.dispose()

    def test_every_app_engine_gets_the_reset(self) -> None:
        with open(app.__file__, encoding="utf-8") as handle:
            source = handle.read()
        self.assertEqual(
            source.count("= create_engine("),
            source.count("unblock_pg_socket(") - 1,  # minus the definition
        )


class PgSocketTimeoutEdgeTests(unittest.TestCase):
    """QA T37: every connection of the pool, and every query on it."""

    def setUp(self) -> None:
        self.server = FakePgServer()
        self.addCleanup(self.server.close)

    def _unblocked_engine(self, **kwargs):
        engine = create_engine(
            f"postgresql+pg8000://u:p@127.0.0.1:{self.server.port}/d",
            connect_args={"timeout": TIMEOUT_S},
            pool_pre_ping=True,
            **kwargs,
        )
        app.unblock_pg_socket(engine, "PostgreSQL")
        self.addCleanup(engine.dispose)
        return engine

    def _socket_timeout(self, conn):
        return conn.connection.dbapi_connection._usock.gettimeout()

    def _slow_server(self, only: str = ""):
        real = _result

        def delayed(sql: str) -> bytes:
            if only in sql.lower():
                time.sleep(SLOW_S)
            return real(sql)

        return mock.patch(f"{__name__}._result", delayed)

    def test_dialect_setup_queries_stay_under_the_connect_timeout(self) -> None:
        engine = self._unblocked_engine()
        with self._slow_server("version"), self.assertRaises(Exception) as caught:
            engine.connect()
        self.assertIn("timed out", str(caught.exception))

    def test_every_pooled_connection_is_blocking(self) -> None:
        engine = self._unblocked_engine()
        with engine.connect() as first, engine.connect() as second:
            self.assertIsNot(
                first.connection.dbapi_connection, second.connection.dbapi_connection
            )
            self.assertIsNone(self._socket_timeout(first))
            self.assertIsNone(self._socket_timeout(second))

    def test_recycled_and_invalidated_connections_are_blocking(self) -> None:
        engine = self._unblocked_engine(pool_recycle=1)
        with engine.connect() as conn:
            old = conn.connection.dbapi_connection
        time.sleep(1.1)
        with engine.connect() as conn:
            recycled = conn.connection.dbapi_connection
            self.assertIsNot(recycled, old)
            self.assertIsNone(self._socket_timeout(conn))
            conn.invalidate()
        with engine.connect() as conn:
            self.assertIsNot(conn.connection.dbapi_connection, recycled)
            self.assertIsNone(self._socket_timeout(conn))

    def test_slow_pre_ping_keeps_the_pooled_connection(self) -> None:
        engine = self._unblocked_engine()
        with engine.connect() as conn:
            old = conn.connection.dbapi_connection
        with self._slow_server(), engine.connect() as conn:
            self.assertIs(conn.connection.dbapi_connection, old)

    def test_connect_button_engine_is_unblocked(self) -> None:
        stub = mock.Mock()
        stub._block_if_busy.return_value = False
        for name, value in (
            ("db_type", "PostgreSQL"),
            ("db_user", "u"),
            ("db_password", "p"),
            ("db_host", "127.0.0.1"),
            ("db_port", str(self.server.port)),
            ("db_name", "d"),
        ):
            getattr(stub, name).get.return_value = value
        stub.get_connection_string.return_value = (
            f"postgresql+pg8000://u:p@127.0.0.1:{self.server.port}/d"
        )
        stub.get_connect_args.return_value = {"timeout": TIMEOUT_S}
        with mock.patch.object(app, "messagebox"), mock.patch.object(
            app, "text", lambda _sql: text("select 'slow'")
        ):
            connect_and_wait(stub)
        stub._show_connection_error.assert_not_called()
        engine = stub._track_engine_connections.call_args[0][0]
        self.addCleanup(engine.dispose)
        with engine.connect() as conn:
            self.assertIsNone(self._socket_timeout(conn))

    def test_warning_never_contains_connection_details(self) -> None:
        class FailingSocket:
            def settimeout(self, _value) -> None:
                raise OSError("postgresql://u:S3cret@host/d")

        class Connection(sqlite3.Connection):
            _usock = FailingSocket()

        engine = create_engine(
            "sqlite://", creator=lambda: sqlite3.connect(":memory:", factory=Connection)
        )
        app.unblock_pg_socket(engine, "PostgreSQL")
        self.addCleanup(engine.dispose)
        with self.assertLogs("database_connect_gui", "WARNING") as logs:
            engine.connect().close()
        self.assertIn("OSError", "".join(logs.output))
        self.assertNotIn("S3cret", "".join(logs.output))

    def test_reset_directly_follows_each_create_engine(self) -> None:
        with open(app.__file__, encoding="utf-8") as handle:
            tree = ast.parse(handle.read())
        engines = 0
        for node in ast.walk(tree):
            for field in ("body", "orelse", "finalbody"):
                block = getattr(node, field, None)
                if not isinstance(block, list):
                    continue
                for index, stmt in enumerate(block):
                    value = getattr(stmt, "value", None)
                    if not (
                        isinstance(stmt, ast.Assign)
                        and isinstance(value, ast.Call)
                        and getattr(value.func, "id", "") == "create_engine"
                    ):
                        continue
                    engines += 1
                    self.assertEqual(
                        ast.unparse(block[index + 1]),
                        f"unblock_pg_socket({stmt.targets[0].id}, db_type)",
                        f"line {stmt.lineno}",
                    )
        self.assertEqual(engines, 3)


if __name__ == "__main__":
    unittest.main()
