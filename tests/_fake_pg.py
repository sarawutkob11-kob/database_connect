"""Fake PostgreSQL server on 127.0.0.1 with a selectable point of silence.

Speaks just enough of the v3 protocol for pg8000 + SQLAlchemy.
"""

import socket
import struct
import threading
import time
from typing import List, Optional

SILENT_AT_LOGIN = "login"  # accept the TCP connection, never answer
SILENT_AFTER_READY = "ready"  # log in, then never answer
SILENT_AT_PROBE = "probe"  # answer everything except "SELECT 1"


def _msg(code: bytes, body: bytes = b"") -> bytes:
    return code + struct.pack("!i", len(body) + 4) + body


READY = _msg(b"Z", b"I")
_VALUES = (
    ("version", "PostgreSQL 15.0"),
    ("standard_conforming_strings", "on"),
    ("isolation", "read committed"),
    ("current_schema", "public"),
)


def _returns_rows(sql: str) -> bool:
    return sql.lstrip().lower().startswith(("select", "show"))


def _row_description() -> bytes:
    field = b"c\x00" + struct.pack("!ihihih", 0, 0, 25, -1, -1, 0)  # text
    return _msg(b"T", struct.pack("!h", 1) + field)


def _result(sql: str) -> bytes:
    if not _returns_rows(sql):
        return _msg(b"C", b"SET\x00")
    lowered = sql.lower()
    value = next((v for key, v in _VALUES if key in lowered), "1").encode()
    row = _msg(b"D", struct.pack("!hi", 1, len(value)) + value)
    return row + _msg(b"C", b"SELECT 1\x00")


class FakePgServer:
    def __init__(self, silent_at: Optional[str] = None) -> None:
        self.silent_at = silent_at
        self.delay_s = 0.0  # applied before replying to matching statements
        self.delay_match = "slow"
        self.statements: List[str] = []
        self._open: List[socket.socket] = []
        self._listener = socket.create_server(("127.0.0.1", 0))
        self.port = self._listener.getsockname()[1]
        threading.Thread(target=self._accept, daemon=True).start()

    def close(self) -> None:
        self._listener.close()
        for conn in self._open:
            try:
                conn.shutdown(socket.SHUT_RDWR)  # wakes a client still waiting
            except OSError:
                pass  # already closed
            conn.close()

    def _accept(self) -> None:
        while True:
            try:
                conn, _ = self._listener.accept()
            except OSError:
                return
            self._open.append(conn)
            threading.Thread(target=self._serve, args=(conn,), daemon=True).start()

    def _serve(self, conn: socket.socket) -> None:
        try:
            with conn, conn.makefile("rb") as reader:
                if self.silent_at == SILENT_AT_LOGIN:
                    return self._stall(reader)
                reader.read(8)  # SSLRequest (80877103)
                conn.sendall(b"N")
                reader.read(struct.unpack("!i", reader.read(4))[0] - 4)  # startup
                key_data = _msg(b"K", struct.pack("!ii", 4321, 8765))
                conn.sendall(_msg(b"R", struct.pack("!i", 0)) + key_data + READY)
                if self.silent_at == SILENT_AFTER_READY:
                    return self._stall(reader)
                self._session(conn, reader)
        except (OSError, struct.error):
            return  # client went away

    def _stall(self, reader) -> None:
        while reader.read(1):
            pass

    def _received(self, sql: str) -> bool:
        """Record a statement; False when the server goes silent on it."""
        self.statements.append(sql)
        if self.delay_match in sql.lower():
            time.sleep(self.delay_s)
        probe = sql.strip().lower() == "select 1"
        return not (probe and self.silent_at == SILENT_AT_PROBE)

    def _session(self, conn: socket.socket, reader) -> None:
        sql, pending = "", b""
        while True:
            code = reader.read(1)
            if code in (b"", b"X"):
                return
            body = reader.read(struct.unpack("!i", reader.read(4))[0] - 4)
            if code == b"Q":
                sql = body[:-1].decode()
                if not self._received(sql):
                    return self._stall(reader)
                head = _row_description() if _returns_rows(sql) else b""
                conn.sendall(head + _result(sql) + READY)
            elif code == b"P":
                sql = body.split(b"\x00")[1].decode()
                if not self._received(sql):
                    return self._stall(reader)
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
