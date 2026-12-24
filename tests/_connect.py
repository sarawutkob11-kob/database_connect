"""connect_database() for tests: Connect runs in a worker thread, so wait for it."""

import os
import queue
import sys
from types import MethodType
from typing import Any
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import database_connect_gui as app  # noqa: E402

GUI = app.DatabaseConnectorGUI


def connect_and_wait(stub: Any, timeout_s: float = 15.0) -> None:
    """Press Connect on a stub (no Tk loop) and return once the result is applied.

    The real worker runs; only the `after` polling is replaced by a blocking wait,
    so patches such as create_engine stay active until the worker is done.
    """

    def wait_for_events(events: "queue.SimpleQueue", handle: Any) -> None:
        while not handle(events.get(timeout=timeout_s)):
            pass

    overrides: dict = {"_poll_events": wait_for_events}
    if isinstance(stub, mock.Mock):
        for name in ("_finish_connect", "_connect_failed"):
            overrides[name] = MethodType(getattr(GUI, name), stub)
    elif not hasattr(getattr(stub, "profile_combo", None), "cget"):
        overrides["_apply_run_lock"] = lambda _busy: None  # fake widgets without a state
    with mock.patch.multiple(stub, **overrides):
        GUI.connect_database(stub)
