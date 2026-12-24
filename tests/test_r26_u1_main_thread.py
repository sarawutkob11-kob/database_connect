"""Round 26 T28 (U1a): main-thread / module-level print() -> Execution Logs or logging.

Covers what test_r26_u1_redaction.py does not: the base-name-only rule for
file errors, refusal notes reaching results_text (stub), start-up notes going
to logging without results_text, and the [Excel Parameter Debug] gate.
"""

import os
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import database_connect_gui as app  # noqa: E402

GUI = app.DatabaseConnectorGUI
LOGGER = "database_connect_gui"


class _Text:
    def __init__(self):
        self.inserted = []

    def insert(self, _index, text):
        self.inserted.append(text)

    def see(self, _index):
        pass


class FileErrorTextTests(unittest.TestCase):
    def test_oserror_shows_reason_and_base_name_only(self):
        error = PermissionError(
            13, "Access is denied", os.path.join("C:\\", "secret dir", "a.json")
        )
        text = app._file_error_text(error)
        self.assertIn("Access is denied", text)
        self.assertIn("a.json", text)
        self.assertNotIn("secret dir", text)

    def test_other_errors_are_redacted(self):
        text = app._file_error_text(ValueError("bad mysql://u:pw1234@host/db"))
        self.assertNotIn("pw1234", text)


class RefusalNotesTests(unittest.TestCase):
    def test_unreadable_mappings_note_in_results_text_not_stdout(self):
        stub = GUI.__new__(GUI)
        stub.results_text = _Text()
        stub._table_mappings_unreadable = True
        with mock.patch("builtins.print") as printed:
            self.assertFalse(stub.save_table_mappings())
        printed.assert_not_called()
        self.assertEqual(
            stub.results_text.inserted, ["table_mappings.json is unreadable: not overwriting it\n"]
        )

    def test_startup_note_without_results_text_goes_to_logging(self):
        stub = GUI.__new__(GUI)  # no results_text yet, as during __init__
        with tempfile.TemporaryDirectory() as tmp:
            stub.config_file = os.path.join(tmp, "db_profiles.json")
            with open(os.path.join(tmp, "table_mappings.json"), "w", encoding="utf-8") as handle:
                handle.write("[1]")
            with self.assertLogs(LOGGER, level="WARNING") as logs, mock.patch(
                "builtins.print"
            ) as printed:
                stub.load_table_mappings()
        printed.assert_not_called()
        self.assertTrue(any("Cannot load table_mappings.json" in line for line in logs.output))
        self.assertTrue(stub._table_mappings_unreadable)

    def test_backup_failure_names_base_name_not_full_path(self):
        with tempfile.TemporaryDirectory() as tmp:
            missing = os.path.join(tmp, "gone_profiles.json")
            with mock.patch.object(app, "_suppressed_log_sink", None), self.assertLogs(
                LOGGER, level="WARNING"
            ) as logs:
                self.assertIsNone(app.preserve_unreadable_file(missing))
        text = "\n".join(logs.output)
        self.assertIn("gone_profiles.json", text)
        self.assertNotIn(tmp, text)


class ExcelDebugGateTests(unittest.TestCase):
    def _capture(self, debug):
        stub = GUI.__new__(GUI)
        stub.results_text = _Text()
        stub.debug_mode = mock.Mock(get=mock.Mock(return_value=debug))
        stub.sql_template = None
        stub._excel_parameter_values = {}
        stub._excel_parameterized_sql = None
        stub.sql_context = mock.Mock()
        stub.sql_context.get.return_value = "SELECT 1"
        stub.root = mock.Mock()
        stub.root.after_idle = mock.Mock()
        with mock.patch("builtins.print") as printed, mock.patch.object(app, "messagebox"):
            GUI.reset_all_parameters(stub)
        printed.assert_not_called()
        return stub.results_text.inserted

    def test_debug_line_only_when_debug_mode_on(self):
        self.assertEqual(self._capture(False), [])
        self.assertEqual(
            self._capture(True),
            ["[Excel Parameter Debug] All parameters reset to SQL template\n"],
        )


if __name__ == "__main__":
    unittest.main()
