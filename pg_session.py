"""Stop a running PostgreSQL query: cancel it on the server, or cut its connection.

No GUI here. pg8000 has no cancel call, so the cancel goes through a second
connection to the same server; when that does not end the query, the socket of
the running query is closed so the thread waiting on it returns.
"""

import logging
import queue
import socket
import struct
import threading
import time
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Callable, List, Optional, Sequence

from sqlalchemy.engine import Engine

CANCEL_REPLY_TIMEOUT_S = 10.0  # from Stop until the server answers the cancel
QUERY_END_TIMEOUT_S = 10.0  # from a successful cancel until the query ends
SEVER_WAIT_S = 2.0  # for the query's thread to return after the cut
CONFIRM_GRACE_S = 1.0  # for the cancel's answer once the query has ended
_POLL_S = 0.02

_log = logging.getLogger("database_connect_gui")


class CancelError(Exception):
    """The server was not asked to cancel, or did not confirm it."""


@dataclass(eq=False)
class PgQuery:
    """One checkout of a pooled pg8000 connection. Create a new one per checkout."""

    record: Any  # pool record
    dbapi_connection: Any
    engine: Engine = field(repr=False)  # where the query runs, with its own login
    lock: threading.Lock = field(default_factory=threading.Lock, repr=False)
    finished: threading.Event = field(default_factory=threading.Event, repr=False)
    severed: bool = False  # True only when the socket was really closed
    unsent: bool = False  # True when Stop held the statement back


class CancelOutcome(Enum):
    CANCELLED = "cancelled"
    ALREADY_ENDED = "already ended"
    CANCEL_FAILED = "cancel failed"
    NOT_FINISHED = "not finished"


@dataclass(frozen=True)
class CancelResult:
    query: PgQuery
    outcome: CancelOutcome
    reason: str = ""  # raw text: redact before showing


def backend_pid(dbapi_connection: Any) -> Optional[int]:
    """Server process of this connection, as announced at login."""
    data = getattr(dbapi_connection, "_backend_key_data", None)
    if not data or len(data) < 4:
        return None
    return struct.unpack("!i", data[:4])[0]


def mark_finished(query: PgQuery) -> None:
    """Call at check-in. After this the connection can no longer be cut."""
    with query.lock:
        query.finished.set()


def _open_socket_to_same_server(query: PgQuery) -> socket.socket:
    """Connect to the address in use: the host name may now resolve to another
    server, where the same pid belongs to somebody else."""
    used = getattr(query.dbapi_connection, "_usock", None)
    if used is None:
        raise CancelError("connection is already closed")
    return socket.create_connection(used.getpeername()[:2], CANCEL_REPLY_TIMEOUT_S)


def send_cancel(query: PgQuery, may_send: Callable[[], bool]) -> None:
    """Ask the query's own server to cancel it. Raises unless it answers true.

    `may_send` is asked once, right before the cancel is sent.
    """
    pid = backend_pid(query.dbapi_connection)
    if pid is None:
        raise CancelError("backend pid is unknown")
    dialect = query.engine.dialect
    _, options = dialect.create_connect_args(query.engine.url)
    with _open_socket_to_same_server(query) as sock:
        options.update(sock=sock, timeout=CANCEL_REPLY_TIMEOUT_S)
        # pg8000.connect() has no `sock`; the class it wraps does
        connection = dialect.dbapi.Connection(**options)
        try:
            connection.autocommit = True
            if not may_send():
                raise CancelError("cancel was withdrawn")
            cursor = connection.cursor()
            cursor.execute(f"SELECT pg_cancel_backend({pid})")
            if cursor.fetchone()[0] is not True:
                raise CancelError("server answered false")
        finally:
            _close_quietly(connection)


def _close_quietly(connection: Any) -> None:
    try:
        connection.close()
    except Exception as error:  # the answer is what matters, not the goodbye
        _log.debug("cancel connection not closed cleanly (%s)", type(error).__name__)


def _close_socket(sock: socket.socket) -> None:
    """Close the handle under a thread that is blocked reading from it.

    On Windows shutdown() alone does not wake that thread, and close() waits for
    the makefile() pg8000 reads from, so the handle is taken out and closed.
    """
    try:
        # the base class method: SSLSocket.shutdown() is for its owner thread
        socket.socket.shutdown(sock, socket.SHUT_RDWR)
    except OSError:
        pass  # the server has already gone
    if hasattr(sock, "_sslobj"):
        # OpenSSL keeps the handle number: the rollback that follows would be
        # written to whichever new connection gets that number next
        sock._sslobj = None
    handle = sock.detach()
    if handle != -1:
        socket.close(handle)


def sever(query: PgQuery) -> bool:
    """Cut the query's connection and keep the pool from reusing it.

    False: the query had already ended, nothing was touched. True does not
    promise the cut worked; `query.severed` does.

    Not for connections using the `isolation_level` execution option: resetting
    it on a cut socket raises before SQLAlchemy fires "checkin".
    """
    with query.lock:
        if query.finished.is_set():
            return False
        if query.severed:
            return True
        query.record.invalidate(soft=True)  # soft: leaves the socket to us
        try:
            _close_socket(query.dbapi_connection._usock)
            query.severed = True
        except Exception as error:  # e.g. pg8000 has closed it: `_usock` is None
            _log.warning("PostgreSQL connection not cut (%s)", type(error).__name__)
        return True


class _CancelAttempt:
    """A cancel request running in its own thread, which may outlive our wait."""

    def __init__(self, query: PgQuery) -> None:
        self.done = threading.Event()
        self.error: Optional[Exception] = None
        self._query = query
        self._lock = threading.Lock()
        self._withdrawn = False
        self._sent = False
        threading.Thread(target=self._run, name="pg-cancel", daemon=True).start()

    def _run(self) -> None:
        try:
            send_cancel(self._query, self._may_send)
        except Exception as error:
            self.error = error
        finally:
            self.done.set()

    def _may_send(self) -> bool:
        with self._lock:
            if not self._withdrawn and not self._query.finished.is_set():
                self._sent = True
            return self._sent

    def withdraw(self) -> bool:
        """Forbid sending from now on; True when the cancel is already out."""
        with self._lock:
            self._withdrawn = True
            return self._sent

    @property
    def confirmed(self) -> bool:
        return self.done.is_set() and self.error is None

    @property
    def reason(self) -> str:
        if self.error is None:
            return f"no answer within {CANCEL_REPLY_TIMEOUT_S:g} s"
        return _error_text(self.error)


def _error_text(error: BaseException) -> str:
    details = error.args[0] if error.args else None
    if isinstance(details, dict) and details.get("M"):  # pg8000 server error fields
        return str(details["M"])
    return str(error) or type(error).__name__


def _wait_for_any(events: Sequence[threading.Event], timeout: float) -> None:
    deadline = time.monotonic() + timeout
    while not any(event.is_set() for event in events) and time.monotonic() < deadline:
        time.sleep(_POLL_S)


def _cut(query: PgQuery, outcome: CancelOutcome, reason: str = "") -> Optional[CancelResult]:
    """Sever and let the query's thread return. None: it ended by itself first."""
    if not sever(query):
        return None
    query.finished.wait(SEVER_WAIT_S)
    return CancelResult(query, outcome, reason)


def stop_query(query: PgQuery) -> CancelResult:
    """Cancel one query; cut its connection when that does not end it. Blocks."""
    if query.finished.is_set():
        return CancelResult(query, CancelOutcome.ALREADY_ENDED)
    attempt = _CancelAttempt(query)
    _wait_for_any((attempt.done, query.finished), CANCEL_REPLY_TIMEOUT_S)
    if query.finished.is_set() and attempt.withdraw():
        attempt.done.wait(CONFIRM_GRACE_S)  # the answer is normally just behind
    if attempt.confirmed:
        if query.finished.wait(QUERY_END_TIMEOUT_S):
            return CancelResult(query, CancelOutcome.CANCELLED)
        cut = _cut(query, CancelOutcome.NOT_FINISHED)
        return cut or CancelResult(query, CancelOutcome.CANCELLED)
    sent = attempt.withdraw()
    cut = _cut(query, CancelOutcome.CANCEL_FAILED, attempt.reason)
    if cut is None and sent:
        # the cancel may still land: the next query must get another backend
        query.record.invalidate(soft=True)
    return cut or CancelResult(query, CancelOutcome.ALREADY_ENDED)


def _stop_and_report(query: PgQuery, events: "queue.SimpleQueue") -> None:
    try:
        result = stop_query(query)
    except Exception as error:
        _log.warning("PostgreSQL cancel failed unexpectedly (%s)", type(error).__name__)
        result = _cut(query, CancelOutcome.CANCEL_FAILED, _error_text(error))
        result = result or CancelResult(query, CancelOutcome.ALREADY_ENDED)
    events.put(result)


def stop_queries(queries: Sequence[PgQuery], events: "queue.SimpleQueue") -> None:
    """Thread target: stop all queries at once.

    Puts one CancelResult per query as each is known, then always None.
    """
    threads: List[threading.Thread] = []
    try:
        for query in queries:
            thread = threading.Thread(
                target=_stop_and_report, args=(query, events), name="pg-stop", daemon=True
            )
            try:
                thread.start()
            except RuntimeError:  # out of threads: this one can do the work
                _stop_and_report(query, events)
                continue
            threads.append(thread)
    finally:
        for thread in threads:
            thread.join()
        events.put(None)
