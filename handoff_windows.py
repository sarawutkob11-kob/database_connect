"""Planning Progress handoff: Windows named-pipe listener (Round 20 T3).

Contract shared with Planning Progress (user decision 2026-12-09):

* Pipe ``\\\\.\\pipe\\OFSAA_DatabaseConnector_Handoff_v1_<user SID>_<session id>``,
  message type, ``FILE_FLAG_FIRST_PIPE_INSTANCE``, ``PIPE_REJECT_REMOTE_CLIENTS``,
  protected DACL that allows only the current user SID and denies NETWORK.
* One connection = one UTF-8 JSON request message (<= 64 KiB) from the client,
  then one ACK message (``encode_ack``) from the server, then both close.
* The server answers within about ``ACK_TIMEOUT_SECONDS``: the worker hands the
  request to the Tk main thread and waits; busy, full queue or timeout gives
  ``busy`` and the request is dropped (never applied later).
* Name already taken -> the listener is not started (fail closed).

The worker thread never touches Tk and never reaches any SQL/execution code;
it only parses, queues and replies. WinAPI calls live in ``WinPipeApi`` so the
server loop and the dispatcher can be tested with fakes on any platform.
Nothing here logs payloads, names or SQL; callers get status codes only.
"""

from __future__ import annotations

import json
import queue
import re
import sys
import threading
import time
from typing import Any, Callable, List, Optional, Protocol, Tuple

from handoff_protocol import (
    MAX_PAYLOAD_BYTES,
    HandoffError,
    HandoffRequest,
    HandoffStatus,
    encode_ack,
    is_valid_request_id,
    parse_handoff_request,
)

PIPE_NAME_PREFIX = r"\\.\pipe\OFSAA_DatabaseConnector_Handoff_v1_"
ACK_TIMEOUT_SECONDS = 2.0  # worker waits this long for the Tk main thread
CLAIM_MARGIN_SECONDS = 0.25  # main thread may not claim/commit with less left
APPLY_GRACE_SECONDS = 1.5  # committed work may finish this long after timeout
CLIENT_ACK_TIMEOUT_SECONDS = 5.0  # documented client-side ACK timeout
IO_TIMEOUT_SECONDS = 2.0  # a stalled client cannot hold the worker longer
STOP_TIMEOUT_SECONDS = 2.0
QUEUE_CAPACITY = 4
NOTICE_CAPACITY = 32
PIPE_BUFFER_BYTES = MAX_PAYLOAD_BYTES + 1
MAX_CONSECUTIVE_ERRORS = 5

ERROR_ACCESS_DENIED = 5
ERROR_BROKEN_PIPE = 109
ERROR_PIPE_BUSY = 231
ERROR_NO_DATA = 232
ERROR_MORE_DATA = 234
ERROR_PIPE_CONNECTED = 535
ERROR_OPERATION_ABORTED = 995

_SID_PATTERN = re.compile(r"S-1-\d+(-\d+)+")

Handler = Callable[[bytes], Optional[bytes]]


def pipe_name(user_sid: str, session_id: int) -> str:
    """Pipe name of the shared contract; rejects anything that is not a SID."""
    if not isinstance(user_sid, str) or not _SID_PATTERN.fullmatch(user_sid):
        raise ValueError("bad_sid")
    if type(session_id) is not int or session_id < 0:
        raise ValueError("bad_session")
    return f"{PIPE_NAME_PREFIX}{user_sid}_{session_id}"


def pipe_sddl(user_sid: str) -> str:
    """Owner = user; protected DACL: deny NETWORK, allow only the user SID."""
    if not isinstance(user_sid, str) or not _SID_PATTERN.fullmatch(user_sid):
        raise ValueError("bad_sid")
    return f"O:{user_sid}D:P(D;;GA;;;NU)(A;;GA;;;{user_sid})"


# ---------------------------------------------------------------------------
# Worker <-> Tk main thread bridge (no WinAPI, no Tk)
# ---------------------------------------------------------------------------


class PendingRequest:
    """One request between the worker and the main thread.

    States: waiting -> claimed -> committed (main thread), or waiting ->
    cancelled (worker timeout). The ACK always matches what happened:
    BUSY only when nothing was applied; once the main thread has committed
    (started changing the UI) the worker waits for the real status, at most
    `timeout + APPLY_GRACE_SECONDS`; if even that passes, no ACK is sent
    (outcome unknown) rather than a wrong one.
    """

    def __init__(self, request: HandoffRequest, timeout: float = ACK_TIMEOUT_SECONDS) -> None:
        self.request = request
        self.timeout = timeout
        self.deadline = time.monotonic() + timeout
        self._margin = min(CLAIM_MARGIN_SECONDS, timeout / 4)
        self._lock = threading.Lock()
        self._state = "waiting"
        self._done = threading.Event()
        self._status = HandoffStatus.BUSY

    @property
    def cancelled(self) -> bool:
        with self._lock:
            return self._state == "cancelled"

    def _enough_time(self) -> bool:
        return self.deadline - time.monotonic() >= self._margin

    def claim(self) -> bool:
        """Main thread: take the request; False if gone or too close to the deadline."""
        with self._lock:
            if self._state != "waiting" or not self._enough_time():
                return False
            self._state = "claimed"
            return True

    def commit(self) -> bool:
        """Main thread, right before the first UI change. False -> do not apply
        (the request is then finished as BUSY)."""
        with self._lock:
            if self._state != "claimed" or not self._enough_time():
                return False
            self._state = "committed"
            return True

    def finish(self, status: HandoffStatus) -> None:
        """Main thread: result of a claimed request."""
        self._status = status
        self._done.set()

    def wait(self) -> Optional[HandoffStatus]:
        """Worker: real status; BUSY if never applied; None if unknown (no ACK)."""
        if self._done.wait(max(0.0, self.deadline - time.monotonic())):
            return self._status
        with self._lock:
            if self._state == "waiting":
                self._state = "cancelled"
                return HandoffStatus.BUSY
        # claimed: commit() will refuse now and finish BUSY at once;
        # committed: the UI change is in progress - wait for its real result.
        if self._done.wait(APPLY_GRACE_SECONDS):
            return self._status
        return None


def _request_id_hint(payload: bytes) -> Optional[str]:
    """request_id of a rejected request, only if it has the valid id format."""
    try:
        data = json.loads(bytes(payload).decode("utf-8"))
    except (TypeError, ValueError, RecursionError):
        return None
    if isinstance(data, dict) and is_valid_request_id(data.get("request_id")):
        return data["request_id"]
    return None


class HandoffDispatcher:
    """Worker side: `handle_message`. Main thread side: `next_request`/notices."""

    def __init__(
        self, reply_timeout: float = ACK_TIMEOUT_SECONDS, capacity: int = QUEUE_CAPACITY
    ) -> None:
        self.reply_timeout = reply_timeout
        self._requests: "queue.Queue[PendingRequest]" = queue.Queue(maxsize=capacity)
        self._notices: "queue.Queue[Tuple[Optional[str], HandoffStatus]]" = queue.Queue(
            maxsize=NOTICE_CAPACITY
        )

    def handle_message(self, payload: bytes) -> Optional[bytes]:
        """Worker thread: one request message in, one ACK message out
        (None = outcome unknown, no ACK is sent; see PendingRequest)."""
        try:
            request = parse_handoff_request(payload)
        except HandoffError as exc:
            request_id = _request_id_hint(payload) if len(payload) <= MAX_PAYLOAD_BYTES else None
            self.notify(request_id, exc.status)
            return encode_ack(request_id, exc.status)
        status = self._wait_for_main_thread(request)
        return None if status is None else encode_ack(request.request_id, status)

    def _wait_for_main_thread(self, request: HandoffRequest) -> Optional[HandoffStatus]:
        pending = PendingRequest(request, self.reply_timeout)
        try:
            self._requests.put_nowait(pending)
        except queue.Full:
            self.notify(request.request_id, HandoffStatus.BUSY)
            return HandoffStatus.BUSY
        status = pending.wait()
        if pending.cancelled:
            self.notify(request.request_id, HandoffStatus.BUSY)
        return status

    def notify(self, request_id: Optional[str], status: HandoffStatus) -> None:
        """Queue a (request_id, status) notice for the UI; drop when full."""
        try:
            self._notices.put_nowait((request_id, status))
        except queue.Full:
            pass

    def next_request(self) -> Optional[PendingRequest]:
        """Main thread: next live request (claimed), skipping cancelled ones."""
        while True:
            try:
                pending = self._requests.get_nowait()
            except queue.Empty:
                return None
            if pending.claim():
                return pending

    def drain_notices(self) -> List[Tuple[Optional[str], HandoffStatus]]:
        notices = []
        while True:
            try:
                notices.append(self._notices.get_nowait())
            except queue.Empty:
                return notices


# ---------------------------------------------------------------------------
# Named-pipe server loop (WinAPI behind PipeApi)
# ---------------------------------------------------------------------------


class PipeApi(Protocol):
    """WinAPI surface used by the server. Errors are Win32 error codes."""

    def create_server(self, name: str, sddl: str) -> Tuple[Optional[Any], int]: ...
    def connect(self, handle: Any) -> int: ...
    def read(self, handle: Any, limit: int) -> Tuple[bytes, int]: ...
    def write(self, handle: Any, data: bytes) -> int: ...
    def flush(self, handle: Any) -> int: ...
    def disconnect(self, handle: Any) -> None: ...
    def close(self, handle: Any) -> None: ...
    def cancel_thread_io(self, thread_id: int) -> None: ...
    def poke(self, name: str) -> None: ...


class HandoffPipeServer:
    """One pipe instance; one client at a time; one request + one ACK each."""

    def __init__(
        self,
        api: PipeApi,
        name: str,
        sddl: str,
        handler: Handler,
        io_timeout: float = IO_TIMEOUT_SECONDS,
    ) -> None:
        self._api = api
        self._name = name
        self._sddl = sddl
        self._handler = handler
        self._io_timeout = io_timeout
        self._handle: Optional[Any] = None
        self._thread: Optional[threading.Thread] = None
        self._thread_id: Optional[int] = None
        self._stopping = threading.Event()
        self._started = threading.Event()
        self.last_error = 0

    @property
    def running(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def start(self) -> int:
        """Create the pipe and the worker. 0 = listening, else Win32 error code."""
        handle, error = self._api.create_server(self._name, self._sddl)
        if handle is None:
            return error or ERROR_ACCESS_DENIED
        self._handle = handle
        self._thread = threading.Thread(target=self._run, name="handoff-pipe", daemon=True)
        self._thread.start()
        self._started.wait(1.0)
        return 0

    def stop(self, timeout: float = STOP_TIMEOUT_SECONDS) -> bool:
        """Unblock and join the worker, then close the pipe. True when stopped.

        Blocks the caller (the Tk main thread on app exit) only while the
        worker is still alive: it polls in 50 ms steps and returns as soon as
        the thread ends, so the usual cost is a few ms. `timeout` (2 s) is the
        worst case for a worker stuck in I/O and must stay bounded: the handle
        is closed only after the thread is gone, so a shorter or fire-and-
        forget stop would risk closing a handle another thread is using."""
        self._stopping.set()
        thread = self._thread
        deadline = time.monotonic() + timeout
        while thread is not None and thread.is_alive() and time.monotonic() < deadline:
            if self._thread_id is not None:
                self._api.cancel_thread_io(self._thread_id)
            self._api.poke(self._name)
            thread.join(0.05)
        stopped = thread is None or not thread.is_alive()
        if stopped and self._handle is not None:
            self._api.close(self._handle)
            self._handle = None
        return stopped

    def _run(self) -> None:
        self._thread_id = threading.get_native_id()
        self._started.set()
        errors = 0
        while not self._stopping.is_set():
            error = self._api.connect(self._handle)
            if self._stopping.is_set():
                break
            if error in (0, ERROR_PIPE_CONNECTED):
                errors = 0
                try:
                    self._serve_one()
                finally:
                    self._api.disconnect(self._handle)
                continue
            self._api.disconnect(self._handle)
            if error in (ERROR_NO_DATA, ERROR_OPERATION_ABORTED):
                continue  # client left before we saw it / stray cancel
            self.last_error = error
            errors += 1
            if errors >= MAX_CONSECUTIVE_ERRORS:
                # Give the pipe name back now; stop() closes only a live handle
                self._api.close(self._handle)
                self._handle = None
                break
            self._stopping.wait(0.2)

    def _serve_one(self) -> None:
        data, error = self._with_deadline(lambda: self._api.read(self._handle, PIPE_BUFFER_BYTES))
        if error == ERROR_MORE_DATA:
            reply = encode_ack(None, HandoffStatus.INVALID)
        elif error:
            return  # 109 client closed, 995 timed out/cancelled: no ACK
        else:
            reply = self._safe_handle(data)
        if reply is None or self._stopping.is_set():
            return
        self._with_deadline(lambda: self._write_and_flush(reply))

    def _safe_handle(self, data: bytes) -> Optional[bytes]:
        try:
            return self._handler(data)
        except Exception:  # never let the worker die on one request
            # nothing was applied: busy, with the id only if it is well formed
            return encode_ack(_request_id_hint(data), HandoffStatus.BUSY)

    def _write_and_flush(self, reply: bytes) -> int:
        error = self._api.write(self._handle, reply)
        return error or self._api.flush(self._handle)

    def _with_deadline(self, action: Callable[[], Any]) -> Any:
        """Run blocking pipe I/O; cancel it after `io_timeout` seconds.

        Invariant: CancelSynchronousIo targets the whole worker thread, not
        this action. If the Timer fires just after `action` returned (and
        before timer.cancel()), the cancel can hit the NEXT blocking call;
        that call then fails with ERROR_OPERATION_ABORTED, which _run treats
        as a stray cancel (`continue`), so the worst case is one dropped
        request, never a hang or a crash."""
        timer = threading.Timer(self._io_timeout, self._cancel_own_io)
        timer.daemon = True
        timer.start()
        try:
            return action()
        finally:
            timer.cancel()

    def _cancel_own_io(self) -> None:
        if self._thread_id is not None:
            self._api.cancel_thread_io(self._thread_id)


# ---------------------------------------------------------------------------
# Real WinAPI (ctypes, standard library only)
# ---------------------------------------------------------------------------


class WinPipeApi:
    """ctypes bindings. Only constructed on Windows."""

    PIPE_ACCESS_DUPLEX = 0x00000003
    FILE_FLAG_FIRST_PIPE_INSTANCE = 0x00080000
    PIPE_TYPE_MESSAGE = 0x00000004
    PIPE_READMODE_MESSAGE = 0x00000002
    PIPE_WAIT = 0x00000000
    PIPE_REJECT_REMOTE_CLIENTS = 0x00000008
    GENERIC_READ = 0x80000000
    GENERIC_WRITE = 0x40000000
    OPEN_EXISTING = 3
    SECURITY_SQOS_PRESENT = 0x00100000
    SECURITY_IDENTIFICATION = 0x00010000
    TOKEN_QUERY = 0x0008
    TOKEN_USER_CLASS = 1
    THREAD_TERMINATE = 0x0001
    SE_KERNEL_OBJECT = 6
    OWNER_SECURITY_INFORMATION = 0x1
    SDDL_REVISION_1 = 1

    OPEN_MODE = PIPE_ACCESS_DUPLEX | FILE_FLAG_FIRST_PIPE_INSTANCE
    PIPE_MODE = PIPE_TYPE_MESSAGE | PIPE_READMODE_MESSAGE | PIPE_WAIT | PIPE_REJECT_REMOTE_CLIENTS

    def __init__(self) -> None:
        import ctypes
        from ctypes import wintypes as wt

        self._ct = ctypes
        self._wt = wt
        k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        adv = ctypes.WinDLL("advapi32", use_last_error=True)
        handle, dword, ptr = wt.HANDLE, wt.DWORD, ctypes.c_void_p
        pdword = ctypes.POINTER(dword)

        class SecurityAttributes(ctypes.Structure):
            _fields_ = [
                ("nLength", dword),
                ("lpSecurityDescriptor", ptr),
                ("bInheritHandle", wt.BOOL),
            ]

        self._SA = SecurityAttributes
        self._invalid = ctypes.c_void_p(-1).value

        def sig(dll: Any, name: str, restype: Any, argtypes: list) -> Any:
            fn = getattr(dll, name)
            fn.restype = restype
            fn.argtypes = argtypes
            return fn

        self._create_pipe = sig(
            k32,
            "CreateNamedPipeW",
            handle,
            [
                wt.LPCWSTR,
                dword,
                dword,
                dword,
                dword,
                dword,
                dword,
                ctypes.POINTER(SecurityAttributes),
            ],
        )
        self._connect = sig(k32, "ConnectNamedPipe", wt.BOOL, [handle, ptr])
        self._disconnect = sig(k32, "DisconnectNamedPipe", wt.BOOL, [handle])
        self._create_file = sig(
            k32, "CreateFileW", handle, [wt.LPCWSTR, dword, dword, ptr, dword, dword, handle]
        )
        self._read = sig(k32, "ReadFile", wt.BOOL, [handle, ptr, dword, pdword, ptr])
        self._write = sig(k32, "WriteFile", wt.BOOL, [handle, ptr, dword, pdword, ptr])
        self._flush = sig(k32, "FlushFileBuffers", wt.BOOL, [handle])
        self._close = sig(k32, "CloseHandle", wt.BOOL, [handle])
        self._set_state = sig(k32, "SetNamedPipeHandleState", wt.BOOL, [handle, pdword, ptr, ptr])
        self._server_session = sig(
            k32, "GetNamedPipeServerSessionId", wt.BOOL, [handle, ctypes.POINTER(wt.ULONG)]
        )
        self._current_process = sig(k32, "GetCurrentProcess", handle, [])
        self._current_pid = sig(k32, "GetCurrentProcessId", dword, [])
        self._pid_to_session = sig(k32, "ProcessIdToSessionId", wt.BOOL, [dword, pdword])
        self._open_thread = sig(k32, "OpenThread", handle, [dword, wt.BOOL, dword])
        self._cancel_sync_io = sig(k32, "CancelSynchronousIo", wt.BOOL, [handle])
        self._local_free = sig(k32, "LocalFree", ptr, [ptr])
        self._wait_pipe = sig(k32, "WaitNamedPipeW", wt.BOOL, [wt.LPCWSTR, dword])
        self._open_token = sig(
            adv, "OpenProcessToken", wt.BOOL, [handle, dword, ctypes.POINTER(handle)]
        )
        self._token_info = sig(
            adv, "GetTokenInformation", wt.BOOL, [handle, ctypes.c_int, ptr, dword, pdword]
        )
        self._sid_to_str = sig(
            adv, "ConvertSidToStringSidW", wt.BOOL, [ptr, ctypes.POINTER(wt.LPWSTR)]
        )
        self._sddl_to_sd = sig(
            adv,
            "ConvertStringSecurityDescriptorToSecurityDescriptorW",
            wt.BOOL,
            [wt.LPCWSTR, dword, ctypes.POINTER(ptr), ctypes.POINTER(wt.ULONG)],
        )
        self._get_security = sig(
            adv,
            "GetSecurityInfo",
            dword,
            [
                handle,
                ctypes.c_int,
                dword,
                ctypes.POINTER(ptr),
                ctypes.POINTER(ptr),
                ctypes.POINTER(ptr),
                ctypes.POINTER(ptr),
                ctypes.POINTER(ptr),
            ],
        )

    # -- identity -----------------------------------------------------------
    def _last_error(self) -> int:
        return self._ct.get_last_error()

    def _bad(self, handle: Any) -> bool:
        return handle is None or handle == self._invalid

    def _sid_string(self, psid: Any) -> str:
        out = self._wt.LPWSTR()
        if not self._sid_to_str(psid, self._ct.byref(out)):
            raise OSError(self._last_error(), "ConvertSidToStringSidW")
        try:
            return str(out.value)
        finally:
            self._local_free(self._ct.cast(out, self._ct.c_void_p))

    def current_user_sid(self) -> str:
        ct = self._ct
        token = self._wt.HANDLE()
        if not self._open_token(self._current_process(), self.TOKEN_QUERY, ct.byref(token)):
            raise OSError(self._last_error(), "OpenProcessToken")
        try:
            size = self._wt.DWORD(0)
            self._token_info(token, self.TOKEN_USER_CLASS, None, 0, ct.byref(size))
            buf = ct.create_string_buffer(size.value)
            if not self._token_info(token, self.TOKEN_USER_CLASS, buf, size, ct.byref(size)):
                raise OSError(self._last_error(), "GetTokenInformation")
            return self._sid_string(ct.cast(buf, ct.POINTER(ct.c_void_p))[0])
        finally:
            self._close(token)

    def current_session_id(self) -> int:
        session = self._wt.DWORD()
        if not self._pid_to_session(self._current_pid(), self._ct.byref(session)):
            raise OSError(self._last_error(), "ProcessIdToSessionId")
        return int(session.value)

    # -- server ---------------------------------------------------------------
    def create_server(self, name: str, sddl: str) -> Tuple[Optional[Any], int]:
        ct = self._ct
        psd = ct.c_void_p()
        if not self._sddl_to_sd(sddl, self.SDDL_REVISION_1, ct.byref(psd), None):
            return None, self._last_error()
        try:
            attrs = self._SA(ct.sizeof(self._SA), psd, False)
            handle = self._create_pipe(
                name,
                self.OPEN_MODE,
                self.PIPE_MODE,
                1,
                PIPE_BUFFER_BYTES,
                PIPE_BUFFER_BYTES,
                0,
                ct.byref(attrs),
            )
            error = self._last_error()
        finally:
            self._local_free(psd)
        if self._bad(handle):
            return None, error or ERROR_ACCESS_DENIED
        return handle, 0

    def connect(self, handle: Any) -> int:
        if self._connect(handle, None):
            return 0
        return self._last_error()

    def read(self, handle: Any, limit: int) -> Tuple[bytes, int]:
        buf = self._ct.create_string_buffer(limit)
        count = self._wt.DWORD()
        if self._read(handle, buf, limit, self._ct.byref(count), None):
            return buf.raw[: count.value], 0
        return buf.raw[: count.value], self._last_error()

    def write(self, handle: Any, data: bytes) -> int:
        count = self._wt.DWORD()
        if self._write(handle, data, len(data), self._ct.byref(count), None):
            return 0
        return self._last_error()

    def flush(self, handle: Any) -> int:
        return 0 if self._flush(handle) else self._last_error()

    def disconnect(self, handle: Any) -> None:
        self._disconnect(handle)

    def close(self, handle: Any) -> None:
        self._close(handle)

    def cancel_thread_io(self, thread_id: int) -> None:
        thread = self._open_thread(self.THREAD_TERMINATE, False, thread_id)
        if not thread:
            return
        try:
            self._cancel_sync_io(thread)
        finally:
            self._close(thread)

    def poke(self, name: str) -> None:
        """Connect to our own pipe and close at once (unblocks ConnectNamedPipe)."""
        handle, _error = self.open_client(name)
        if handle is not None:
            self._close(handle)

    # -- client (tests / reference for Planning Progress) ----------------------
    def wait_pipe(self, name: str, timeout_ms: int) -> bool:
        """True when an instance is free (server is between two clients)."""
        return bool(self._wait_pipe(name, timeout_ms))

    def open_client(self, name: str) -> Tuple[Optional[Any], int]:
        flags = self.SECURITY_SQOS_PRESENT | self.SECURITY_IDENTIFICATION
        handle = self._create_file(
            name, self.GENERIC_READ | self.GENERIC_WRITE, 0, None, self.OPEN_EXISTING, flags, None
        )
        if self._bad(handle):
            return None, self._last_error()
        mode = self._wt.DWORD(self.PIPE_READMODE_MESSAGE)
        self._set_state(handle, self._ct.byref(mode), None, None)
        return handle, 0

    def pipe_owner_sid(self, handle: Any) -> str:
        ct = self._ct
        owner, psd = ct.c_void_p(), ct.c_void_p()
        error = self._get_security(
            handle,
            self.SE_KERNEL_OBJECT,
            self.OWNER_SECURITY_INFORMATION,
            ct.byref(owner),
            None,
            None,
            None,
            ct.byref(psd),
        )
        if error:
            raise OSError(error, "GetSecurityInfo")
        try:
            return self._sid_string(owner)
        finally:
            self._local_free(psd)

    def server_session_id(self, handle: Any) -> int:
        session = self._wt.ULONG()
        if not self._server_session(handle, self._ct.byref(session)):
            raise OSError(self._last_error(), "GetNamedPipeServerSessionId")
        return int(session.value)


def send_handoff_request(
    api: WinPipeApi, name: str, payload: bytes, timeout: float = CLIENT_ACK_TIMEOUT_SECONDS
) -> bytes:
    """Reference client: verify owner SID + session, send, read one ACK.

    ``ERROR_PIPE_BUSY`` (231) means the single instance is still busy with the
    previous client: wait with ``WaitNamedPipeW`` and retry within `timeout`.

    Raises OSError on any failure (fail closed: nothing is sent to a pipe owned
    by another user or another session).
    """
    deadline = time.monotonic() + timeout
    handle, error = api.open_client(name)
    while handle is None and error == ERROR_PIPE_BUSY and time.monotonic() < deadline:
        # One instance only: the server is still closing the previous client.
        api.wait_pipe(name, max(1, int((deadline - time.monotonic()) * 1000)))
        handle, error = api.open_client(name)
    if handle is None:
        raise OSError(error, "open")
    try:
        if (
            api.pipe_owner_sid(handle) != api.current_user_sid()
            or api.server_session_id(handle) != api.current_session_id()
        ):
            raise OSError(ERROR_ACCESS_DENIED, "untrusted_server")
        error = api.write(handle, payload)
        if error:
            raise OSError(error, "write")
        timer = threading.Timer(timeout, api.cancel_thread_io, (threading.get_native_id(),))
        timer.daemon = True
        timer.start()
        try:
            data, error = api.read(handle, 4096)
        finally:
            timer.cancel()
        if error:
            raise OSError(error, "read")
        return data
    finally:
        api.close(handle)


def start_handoff_server(
    handler: Handler, api_factory: Optional[Callable[[], Any]] = None
) -> Tuple[Optional[HandoffPipeServer], Optional[str]]:
    """Start the listener for this user/session.

    Returns ``(server, None)`` when listening, ``(None, None)`` when not on
    Windows, and ``(None, code)`` when disabled (fail closed); ``code`` is a
    short non-secret reason such as ``"pipe_in_use_231"``.
    """
    if api_factory is None:
        if sys.platform != "win32":
            return None, None
        api_factory = WinPipeApi
    try:
        api = api_factory()
        sid = api.current_user_sid()
        name = pipe_name(sid, api.current_session_id())
        sddl = pipe_sddl(sid)
    except (OSError, ValueError, AttributeError) as exc:
        return None, f"identity_unavailable_{type(exc).__name__}"
    server = HandoffPipeServer(api, name, sddl, handler)
    error = server.start()
    if error:
        reason = (
            "pipe_in_use"
            if error in (ERROR_ACCESS_DENIED, ERROR_PIPE_BUSY)
            else "pipe_create_failed"
        )
        return None, f"{reason}_{error}"
    return server, None
