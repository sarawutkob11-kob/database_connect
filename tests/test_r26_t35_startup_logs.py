"""Round 26 T35: messages logged during __init__ before results_text exists
must reach Execution Logs once the pane is built (no Tk window, temp dirs only)."""

import ast
import inspect
import json
import logging
import os
import sys
import tempfile
import textwrap
import unittest
from typing import Any, List
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import database_connect_gui as app  # noqa: E402

GUI = app.DatabaseConnectorGUI


class _Pane:
    def __init__(self) -> None:
        self.lines: List[str] = []

    def insert(self, _index: Any, text: str) -> None:
        self.lines.append(text)

    def see(self, _index: Any) -> None:
        pass

    def text(self) -> str:
        return "".join(self.lines)


def _startup_stub(tmp: str) -> Any:
    stub = GUI.__new__(GUI)
    stub._init_runtime_state()
    stub.jobs_file = os.path.join(tmp, "saved_jobs.json")
    stub.saved_profiles = {"P1": {"db_type": "Oracle"}}
    stub._jobs_save_blocked = False
    return stub


def _write_legacy_jobs(path: str) -> None:
    with open(path, "w", encoding="utf-8") as fh:
        json.dump([{"name": "j", "query": "SELECT 1"}], fh)


class StartupLogTests(unittest.TestCase):
    def test_write_back_failure_shown_after_pane_built(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            stub = _startup_stub(tmp)
            _write_legacy_jobs(stub.jobs_file)
            with mock.patch.object(app, "write_json_atomic", side_effect=OSError(13, "locked")):
                jobs = stub.load_jobs()
            self.assertEqual(len(jobs), 1)
            pane = _Pane()
            stub.results_text = pane
            self.assertEqual(pane.text(), "")
            stub._flush_startup_logs()
            self.assertIn("Cannot write migrated jobs back to saved_jobs.json", pane.text())

    def test_still_goes_to_logging_before_pane(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            stub = _startup_stub(tmp)
            _write_legacy_jobs(stub.jobs_file)
            with mock.patch.object(app, "write_json_atomic", side_effect=OSError(13, "locked")):
                with self.assertLogs("database_connect_gui", level=logging.WARNING) as cm:
                    stub.load_jobs()
            self.assertTrue(any("Cannot write migrated jobs back" in m for m in cm.output))

    def test_order_preserved_and_no_duplicates(self) -> None:
        stub = GUI.__new__(GUI)
        stub._init_runtime_state()
        for text in ("first", "second", "third"):
            stub._log_line(text)
        pane = _Pane()
        stub.results_text = pane
        stub._flush_startup_logs()
        self.assertEqual(pane.lines, ["first\n", "second\n", "third\n"])
        stub._flush_startup_logs()
        self.assertEqual(len(pane.lines), 3)
        self.assertEqual(stub._startup_log_buffer, [])

    def test_lines_after_pane_exists_are_not_buffered(self) -> None:
        stub = GUI.__new__(GUI)
        stub._init_runtime_state()
        pane = _Pane()
        stub.results_text = pane
        stub._log_line("live")
        self.assertEqual(pane.lines, ["live\n"])
        self.assertEqual(stub._startup_log_buffer, [])
        stub._flush_startup_logs()
        self.assertEqual(pane.lines, ["live\n"])

    def test_no_message_adds_nothing(self) -> None:
        stub = GUI.__new__(GUI)
        stub._init_runtime_state()
        pane = _Pane()
        stub.results_text = pane
        stub._flush_startup_logs()
        self.assertEqual(pane.lines, [])

    def test_no_path_or_secret_leak(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            stub = _startup_stub(tmp)
            _write_legacy_jobs(stub.jobs_file)
            err = OSError(13, "Permission denied", stub.jobs_file)
            with mock.patch.object(app, "write_json_atomic", side_effect=err):
                stub.load_jobs()
            pane = _Pane()
            stub.results_text = pane
            stub._flush_startup_logs()
            self.assertNotIn(tmp, pane.text())
            self.assertIn("saved_jobs.json", pane.text())

    def test_init_flushes_right_after_results_text_is_created(self) -> None:
        src = textwrap.dedent(inspect.getsource(GUI.__init__))
        lines = src.splitlines()
        create = next(i for i, ln in enumerate(lines) if "self.results_text = " in ln)
        flush = next(i for i, ln in enumerate(lines) if "self._flush_startup_logs()" in ln)
        self.assertGreater(flush, create)
        ast.parse(src)


if __name__ == "__main__":
    unittest.main()
