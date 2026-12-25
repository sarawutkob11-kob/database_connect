"""Fake PostgreSQL server on 127.0.0.1 with a selectable point of silence.

Speaks just enough of the v3 protocol for pg8000 + SQLAlchemy.

For cancel tests: every connection gets its own backend pid, a statement
containing "hang" stays running until `finish(pid)` or a successful
`pg_cancel_backend(pid)`, and the transaction status follows begin / rollback.
`hang_match` makes one statement hang that does not say "hang" itself (for
statements the program builds), and `replies` gives a statement several rows.
Pass `ssl_context` to answer the SSLRequest with TLS.
"""

import re
import socket
import ssl
import struct
import threading
import time
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

SILENT_AT_LOGIN = "login"  # accept the TCP connection, never answer
SILENT_AFTER_READY = "ready"  # log in, then never answer
SILENT_AT_PROBE = "probe"  # answer everything except "SELECT 1"

FIRST_PID = 4321
_WAIT_S = 30.0  # nothing in a test should be left waiting longer than this
_BOOL_OID, _TEXT_OID = 16, 25


def _msg(code: bytes, body: bytes = b"") -> bytes:
    return code + struct.pack("!i", len(body) + 4) + body


READY = _msg(b"Z", b"I")
_VALUES = (
    ("version", "PostgreSQL 15.0"),
    ("standard_conforming_strings", "on"),
    ("isolation", "read committed"),
    ("current_schema", "public"),
)
_CANCEL_CALL = re.compile(r"pg_cancel_backend\((-?\d+)\)")


def _returns_rows(sql: str) -> bool:
    return sql.lstrip().lower().startswith(("select", "show"))


def _row_description(oid: int = _TEXT_OID) -> bytes:
    column = b"c\x00" + struct.pack("!ihihih", 0, 0, oid, -1, -1, 0)
    return _msg(b"T", struct.pack("!h", 1) + column)


def _description_for(sql: str) -> bytes:
    return _row_description(_BOOL_OID if _CANCEL_CALL.search(sql) else _TEXT_OID)


def _rows(value: bytes) -> bytes:
    row = _msg(b"D", struct.pack("!hi", 1, len(value)) + value)
    return row + _msg(b"C", b"SELECT 1\x00")


def _many_rows(values: List[str]) -> bytes:
    rows = b""
    for value in values:
        data = value.encode()
        rows += _msg(b"D", struct.pack("!hi", 1, len(data)) + data)
    return rows + _msg(b"C", f"SELECT {len(values)}\x00".encode())


def _result(sql: str) -> bytes:
    if not _returns_rows(sql):
        return _msg(b"C", b"SET\x00")
    lowered = sql.lower()
    return _rows(next((v for key, v in _VALUES if key in lowered), "1").encode())


def _error(code: str, message: str) -> bytes:
    fields = f"SERROR\x00C{code}\x00M{message}\x00\x00"
    return _msg(b"E", fields.encode())


@dataclass
class Session:
    """What one client connection did."""

    pid: int
    params: Dict[str, str]
    tls: bool
    statements: List[str] = field(default_factory=list)
    closed: threading.Event = field(default_factory=threading.Event)
    tx: bytes = b"I"


class _Hang:
    def __init__(self) -> None:
        self.released = threading.Event()
        self.cancelled = False


class FakePgServer:
    def __init__(
        self,
        silent_at: Optional[str] = None,
        first_pid: int = FIRST_PID,
        ssl_context: Optional[ssl.SSLContext] = None,
    ) -> None:
        self.silent_at = silent_at
        self.delay_s = 0.0  # applied before replying to matching statements
        self.delay_match = "slow"
        self.statements: List[str] = []
        # the next statement containing this hangs, after `hang_skip` were let by
        self.hang_match = ""
        self.hang_skip = 0
        # lower-case part of a statement -> the rows it returns; first key wins
        self.replies: Dict[str, List[str]] = {}
        # pg_cancel_backend: "true", "false", "error", "silent" or
        # "noeffect" (answers true, the query keeps running)
        self.cancel_mode = "true"
        self.cancel_reply_delay_s = 0.0  # after the query was released
        self.reject_login = ""  # error text sent instead of logging in
        self.login_gate = threading.Event()  # clear() to stall new logins
        self.login_gate.set()
        self.cancels: List[Tuple[int, int]] = []  # (caller pid, target pid)
        self.sessions: List[Session] = []
        self._ssl_context = ssl_context
        self._first_pid = first_pid
        self._hangs: Dict[int, _Hang] = {}
        self._changed = threading.Condition()
        self._closing = threading.Event()
        self._open: List[socket.socket] = []
        self._listener = socket.create_server(("127.0.0.1", 0))
        self.port = self._listener.getsockname()[1]
        threading.Thread(target=self._accept, daemon=True).start()

    def close(self) -> None:
        self._closing.set()
        self.login_gate.set()
        self._listener.close()
        with self._changed:
            for hang in self._hangs.values():
                hang.released.set()
        for conn in self._open:
            try:
                # wakes a client still waiting
                socket.socket.shutdown(conn, socket.SHUT_RDWR)
            except OSError:
                pass  # already closed
            conn.close()

    def stop_listening(self) -> None:
        """Refuse new connections; the open ones keep working."""
        self._listener.close()

    def wait_hanging(self, pid: int, timeout: float = 5.0) -> bool:
        with self._changed:
            return self._changed.wait_for(lambda: pid in self._hangs, timeout)

    def hanging_pids(self) -> List[int]:
        with self._changed:
            return sorted(self._hangs)

    def finish(self, pid: int) -> None:
        """Let the hanging statement of this backend end normally."""
        with self._changed:
            hang = self._hangs.get(pid)
        if hang is not None:
            hang.released.set()

    def _cancel(self, pid: int) -> None:
        with self._changed:
            hang = self._hangs.get(pid)
        if hang is not None:
            hang.cancelled = True
            hang.released.set()

    def _accept(self) -> None:
        while True:
            try:
                conn, _ = self._listener.accept()
            except OSError:
                return
            self._open.append(conn)
            threading.Thread(target=self._serve, args=(conn,), daemon=True).start()

    def _serve(self, conn: socket.socket) -> None:
        session: Optional[Session] = None
        try:
            if self.silent_at == SILENT_AT_LOGIN:
                with conn, conn.makefile("rb") as reader:
                    return self._stall(reader)
            _read_exactly(conn, 8)  # SSLRequest (80877103)
            if self._ssl_context is None:
                conn.sendall(b"N")
            else:
                conn.sendall(b"S")
                conn = self._ssl_context.wrap_socket(conn, server_side=True)
                self._open.append(conn)
            with conn, conn.makefile("rb") as reader:
                length = struct.unpack("!i", reader.read(4))[0]
                startup = reader.read(length - 4)
                self.login_gate.wait(_WAIT_S)
                if self.reject_login:
                    conn.sendall(_error("53300", self.reject_login))
                    return
                session = self._new_session(startup)
                key_data = _msg(b"K", struct.pack("!ii", session.pid, 8765))
                conn.sendall(_msg(b"R", struct.pack("!i", 0)) + key_data + READY)
                if self.silent_at == SILENT_AFTER_READY:
                    return self._stall(reader)
                self._session(conn, reader, session)
        except (OSError, struct.error):
            return  # client went away
        finally:
            if session is not None:
                session.closed.set()

    def _new_session(self, startup: bytes) -> Session:
        parts = startup[4:].split(b"\x00")
        params = {
            k.decode(): v.decode() for k, v in zip(parts[::2], parts[1::2]) if k
        }
        with self._changed:
            session = Session(
                self._first_pid + len(self.sessions),
                params,
                self._ssl_context is not None,
            )
            self.sessions.append(session)
        return session

    def _stall(self, reader) -> None:
        while reader.read(1):
            pass

    def _received(self, sql: str, session: Session) -> bool:
        """Record a statement; False when the server goes silent on it."""
        self.statements.append(sql)
        session.statements.append(sql)
        if self.delay_match in sql.lower():
            time.sleep(self.delay_s)
        probe = sql.strip().lower() == "select 1"
        return not (probe and self.silent_at == SILENT_AT_PROBE)

    def _execute(self, sql: str, session: Session) -> Optional[bytes]:
        """Reply to running `sql`, without ReadyForQuery. None: never answer."""
        lowered = sql.strip().lower()
        if lowered.startswith("begin"):
            session.tx = b"T"
        elif lowered.startswith(("rollback", "commit")):
            session.tx = b"I"
        cancel = _CANCEL_CALL.search(lowered)
        if cancel:
            return self._cancel_reply(int(cancel.group(1)), session)
        if self._should_hang(lowered) and self._hang(session.pid):
            return self._fail(
                session, "57014", "canceling statement due to user request"
            )
        for part, values in self.replies.items():
            if part in lowered:
                return _many_rows(values)
        return _result(sql)

    def _should_hang(self, lowered: str) -> bool:
        if self.hang_match and self.hang_match in lowered:
            if self.hang_skip:
                self.hang_skip -= 1
            else:
                self.hang_match = ""
                return True
        return "hang" in lowered

    def _hang(self, pid: int) -> bool:
        """Stay running until released; True when released by a cancel."""
        hang = _Hang()
        with self._changed:
            self._hangs[pid] = hang
            self._changed.notify_all()
        hang.released.wait(_WAIT_S)
        with self._changed:
            self._hangs.pop(pid, None)
        return hang.cancelled

    def _cancel_reply(self, target: int, session: Session) -> Optional[bytes]:
        self.cancels.append((session.pid, target))
        if self.cancel_mode == "silent":
            return None
        if self.cancel_mode == "error":
            return self._fail(session, "42501", "permission denied to cancel")
        if self.cancel_mode == "true":
            self._cancel(target)
        self._closing.wait(self.cancel_reply_delay_s)
        return _rows(b"f" if self.cancel_mode == "false" else b"t")

    def _fail(self, session: Session, code: str, message: str) -> bytes:
        if session.tx != b"I":
            session.tx = b"E"
        return _error(code, message)

    def _session(self, conn: socket.socket, reader, session: Session) -> None:
        sql, pending = "", b""
        while True:
            code = reader.read(1)
            if code in (b"", b"X"):
                return
            body = reader.read(struct.unpack("!i", reader.read(4))[0] - 4)
            if code == b"Q":
                sql = body[:-1].decode()
                if not self._received(sql, session):
                    return self._stall(reader)
                reply = self._execute(sql, session)
                if reply is None:
                    return self._stall(reader)
                if _returns_rows(sql) and not reply.startswith(b"E"):
                    reply = _description_for(sql) + reply
                conn.sendall(reply + _msg(b"Z", session.tx))
            elif code == b"P":
                sql = body.split(b"\x00")[1].decode()
                if not self._received(sql, session):
                    return self._stall(reader)
                pending = _msg(b"1")
            elif code == b"D":
                pending = _msg(b"t", struct.pack("!h", 0))
                pending += _description_for(sql) if _returns_rows(sql) else _msg(b"n")
            elif code == b"B":
                pending = _msg(b"2")
            elif code == b"E":
                reply = self._execute(sql, session)
                if reply is None:
                    return self._stall(reader)
                pending = reply
            elif code == b"S":
                conn.sendall(pending + _msg(b"Z", session.tx))
                pending = b""


def _read_exactly(conn: socket.socket, count: int) -> bytes:
    data = b""
    while len(data) < count:
        chunk = conn.recv(count - len(data))
        if not chunk:
            raise ConnectionError("client closed")
        data += chunk
    return data
