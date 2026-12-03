"""R19-T2: _current_stop_lines / _add_stop_line helpers (R19-AC-1..5, R19-AC-7).

Behaviour tests only (no inspect.getsource): DatabaseConnectorGUI.__new__ stubs
with a FakeText Execution Logs. No Tk window, no database, no real files.
FakeText / _Btn / STOP_NO_CANCEL are declared here on purpose (not imported
from test_r16_stop_lines).
"""

from __future__ import annotations

import os
import sys
import threading
import tkinter as tk
import unittest
from typing import Any, List
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import database_connect_gui as app  # noqa: E402

GUI = app.DatabaseConnectorGUI

STOP_NO_CANCEL = (
    "\n⏹ Stop requested — remaining jobs are skipped. "
    "This database driver cannot cancel a running query, so the current one finishes first.\n"
)
LINE_A = "\nA earlier stop line\n"


class FakeText:
    """Execution Logs: keeps the real text."""

    def __init__(self) -> None:
        self.content = ""
        self.insert_calls = 0

    def insert(self, index: Any, chars: Any, *_tags: Any) -> None:
        assert index in (tk.END, "end"), index
        self.insert_calls += 1
        self.content += chars

    def delete(self, start: Any, end: Any = None) -> None:
        assert (start, end) == ("1.0", tk.END), (start, end)
        self.content = ""

    def see(self, *_a: Any) -> None:
        pass


class _Btn:
    def __init__(self, text: str = "") -> None:
        self.text = text
        self.state = "normal"

    def cget(self, key: str) -> str:
        return self.text if key == "text" else self.state

    def __getitem__(self, key: str) -> str:
        return self.cget(key)

    def config(self, **kw: Any) -> None:
        self.state = kw.get("state", self.state)


def _add_stop_attrs(stub: Any) -> None:
    """Attributes Stop needs (same set as test_bare_stub_without_new_attributes)."""
    stub._active_db_lock = threading.Lock()
    stub._active_db_connections = {}
    stub._stop_event = threading.Event()
    stub._running_job_ids = {1}
    stub.execute_btn = _Btn("▶  Run")
    stub.export_excel_btn = _Btn("⇩  Export")
    stub.inspect_btn = _Btn("▦  Tables")


def _bare_stub() -> Any:
    stub = GUI.__new__(GUI)
    stub.results_text = FakeText()
    return stub


class _PropertyStopLinesGUI(GUI):
    """_stop_lines lives behind a property: any write straight into
    self.__dict__ (e.g. __dict__.setdefault) would bypass it."""

    @property
    def _stop_lines(self) -> List[str]:  # type: ignore[override]
        try:
            return self.__dict__["_backing_stop_lines"]
        except KeyError:
            raise AttributeError("_stop_lines") from None

    @_stop_lines.setter
    def _stop_lines(self, value: List[str]) -> None:
        self.__dict__["_backing_stop_lines"] = value


class TestStopLinesHelpers(unittest.TestCase):
    # R19-AC-1
    def test_stop_writes_through_attribute_not_dict(self) -> None:
        """Stop creates/appends the list through normal attribute access,
        never by writing "_stop_lines" straight into __dict__."""
        stub = _PropertyStopLinesGUI.__new__(_PropertyStopLinesGUI)
        stub.results_text = FakeText()
        _add_stop_attrs(stub)
        self.assertFalse(hasattr(stub, "_stop_lines"))
        stub.stop_running_queries()
        self.assertNotIn("_stop_lines", stub.__dict__)
        self.assertEqual(stub.__dict__.get("_backing_stop_lines"), [STOP_NO_CANCEL])
        self.assertEqual(stub._stop_lines, [STOP_NO_CANCEL])
        stub.stop_running_queries()
        self.assertNotIn("_stop_lines", stub.__dict__)
        self.assertEqual(stub._stop_lines, [STOP_NO_CANCEL, STOP_NO_CANCEL])
        # the reader also goes through the property
        self.assertIs(stub._current_stop_lines(), stub.__dict__["_backing_stop_lines"])

    # R19-AC-2 (+ R19-AC-7 for the reset in _start_stoppable_run)
    def test_read_and_add_go_through_helpers(self) -> None:
        # replay reads through _current_stop_lines
        stub = _bare_stub()
        with mock.patch.object(
            GUI, "_current_stop_lines", autospec=True, return_value=[LINE_A]
        ) as cur:
            stub._replay_stop_lines()
        cur.assert_called_once_with(stub)
        self.assertEqual(stub.results_text.content, LINE_A)
        self.assertFalse(hasattr(stub, "_stop_lines"))

        # Stop adds through _add_stop_line, order insert -> add -> see
        stub = _bare_stub()
        _add_stop_attrs(stub)
        order: List[str] = []
        real_insert = stub.results_text.insert
        stub.results_text.insert = lambda i, c, *t: (order.append("insert"), real_insert(i, c, *t))
        stub.results_text.see = lambda *a: order.append("see")
        with mock.patch.object(GUI, "_add_stop_line", autospec=True) as add:
            add.side_effect = lambda self_, line: order.append("add")
            stub.stop_running_queries()
        add.assert_called_once_with(stub, STOP_NO_CANCEL)
        self.assertEqual(order, ["insert", "add", "see"])
        self.assertFalse(hasattr(stub, "_stop_lines"))  # only the helper may create it

        # reset point still makes a fresh list (not a helper)
        stub = _bare_stub()
        stub._stop_event = threading.Event()
        old = [LINE_A]
        stub._stop_lines = old
        with mock.patch.object(GUI, "_log_run_context", autospec=True):
            stub._start_stoppable_run()
        self.assertEqual(stub._stop_lines, [])
        self.assertIsNot(stub._stop_lines, old)
        self.assertEqual(old, [LINE_A])

    # R19-AC-3
    def test_bare_stub_stop_creates_list(self) -> None:
        stub = _bare_stub()
        _add_stop_attrs(stub)
        self.assertFalse(hasattr(stub, "_stop_lines"))
        stub.stop_running_queries()
        self.assertEqual(stub._stop_lines, [STOP_NO_CANCEL])
        self.assertEqual(stub.results_text.content, STOP_NO_CANCEL)

    # R19-AC-4
    def test_bare_stub_read_does_not_create(self) -> None:
        stub = _bare_stub()
        stub.results_text.content = "old"
        stub._replay_stop_lines()
        self.assertFalse(hasattr(stub, "_stop_lines"))
        stub._clear_results_keep_stop_lines()
        self.assertEqual(stub.results_text.content, "")
        self.assertEqual(stub.results_text.insert_calls, 0)
        self.assertFalse(hasattr(stub, "_stop_lines"))
        self.assertEqual(stub._current_stop_lines(), [])
        self.assertFalse(hasattr(stub, "_stop_lines"))
        self.assertNotIn("_stop_lines", stub.__dict__)

    # R19-AC-5
    def test_two_stops_append_to_existing(self) -> None:
        stub = _bare_stub()
        _add_stop_attrs(stub)
        ref = [LINE_A]
        stub._stop_lines = ref
        stub.stop_running_queries()
        stub.stop_running_queries()
        self.assertEqual(stub._stop_lines, [LINE_A, STOP_NO_CANCEL, STOP_NO_CANCEL])
        self.assertIs(stub._stop_lines, ref)

    # R19-AC-2 (helper returns the same list, not a copy)
    def test_current_stop_lines_returns_same_list(self) -> None:
        stub = _bare_stub()
        stub._stop_lines = [LINE_A]
        got = stub._current_stop_lines()
        self.assertIs(got, stub._stop_lines)
        self.assertEqual(got, [LINE_A])
        # empty-but-existing list is also returned as-is
        stub._stop_lines = []
        self.assertIs(stub._current_stop_lines(), stub._stop_lines)


if __name__ == "__main__":
    unittest.main()
