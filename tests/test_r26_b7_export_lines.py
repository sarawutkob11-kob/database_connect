"""R26-T8 (B7): export splits SQL into lines first, then strips illegal control
characters per line, so \\x0b / \\x0c split lines again (behaviour before Round 25).

The unit tests call module-level `_excel_safe_lines(text, illegal_chars)` named in
docs/design.md; that name is the only assumption and is isolated in `safe_lines`.
"""

import os
import re
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import database_connect_gui as app  # noqa: E402
from test_r7_excel_cell_limit import _ExportCase  # noqa: E402

ILLEGAL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f]")  # same set as export_jobs_to_excel
CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f]")


def safe_lines(text):
    # ASSUMPTION (design.md B7): _excel_safe_lines(text, illegal_chars) -> list[str]
    return app._excel_safe_lines(text, ILLEGAL)


class SafeLinesUnitTests(unittest.TestCase):
    def test_vertical_tab_splits(self):
        self.assertEqual(safe_lines("a\x0bb"), ["a", "b"])

    def test_form_feed_splits(self):
        self.assertEqual(safe_lines("a\x0cb"), ["a", "b"])

    def test_other_control_chars_removed_without_split(self):
        self.assertEqual(safe_lines("a\x01b"), ["ab"])
        self.assertEqual(safe_lines("a\x00b\x1fc"), ["abc"])

    def test_newlines_and_empty(self):
        self.assertEqual(safe_lines("a\r\nb\nc"), ["a", "b", "c"])
        self.assertEqual(safe_lines(""), [])

    def test_no_illegal_char_left(self):
        text = "".join(chr(i) for i in range(32)) + "x"
        for line in safe_lines(text):
            self.assertIsNone(CONTROL.search(line), repr(line))


class ExportLinesMixin:
    """Shared helpers (not a TestCase, so importers do not re-run tests)."""

    def setUp(self):
        super().setUp()
        patch = mock.patch.object(
            app.DatabaseConnectorGUI,
            "_block_if_job_profile_mismatch",
            return_value=False,
            create=True,
        )
        patch.start()
        self.addCleanup(patch.stop)

    def _data_job(self, query):
        return {"name": "Data", "query": query, "_export_dataframe": app.pd.DataFrame({"a": ["v"]})}

    def _empty_job(self, query):
        return {
            "name": "Empty",
            "query": query,
            "_export_dataframe": app.pd.DataFrame(columns=["a"]),
        }

    def _sql_cells(self, ws, first_row):
        out = []
        for r in range(first_row, ws.max_row + 1):
            v = ws.cell(row=r, column=1).value
            if v is not None:
                out.append(v)
        return out

    def _assert_no_control(self, wb):
        for ws in wb.worksheets:
            for row in ws.iter_rows():
                for c in row:
                    if isinstance(c.value, str):
                        self.assertIsNone(CONTROL.search(c.value), (ws.title, c.coordinate))


class ExportLinesTests(ExportLinesMixin, _ExportCase):
    # --- must stay as today (lock) ---
    def test_newline_still_splits_under_data(self):
        wb = self.run_export([self._data_job("SELECT a\nFROM t")])
        self.assertEqual(self._sql_cells(wb["Data"], 4), ["SELECT a", "FROM t"])

    def test_crlf_splits_and_single_control_char_removed(self):
        wb = self.run_export([self._data_job("SELECT\x01 a\r\nFROM t")])
        self.assertEqual(self._sql_cells(wb["Data"], 4), ["SELECT a", "FROM t"])

    def test_data_cell_untouched(self):
        wb = self.run_export([self._data_job("SELECT a")])
        self.assertEqual(wb["Data"]["A2"].value, "v")

    # --- B7: fixed behaviour ---
    def test_vertical_tab_two_rows_under_data(self):
        wb = self.run_export([self._data_job("SELECT a\x0bFROM t")])
        self.assertEqual(self._sql_cells(wb["Data"], 4), ["SELECT a", "FROM t"])
        self._assert_no_control(wb)

    def test_form_feed_two_rows_under_data(self):
        wb = self.run_export([self._data_job("SELECT a\x0cFROM t")])
        self.assertEqual(self._sql_cells(wb["Data"], 4), ["SELECT a", "FROM t"])
        self._assert_no_control(wb)

    def test_vertical_tab_and_form_feed_in_empty_result(self):
        wb = self.run_export([self._empty_job("SELECT a\x0bFROM t\x0cWHERE 1=0")])
        self.assertEqual(self._sql_cells(wb["Empty"], 3), ["SELECT a", "FROM t", "WHERE 1=0"])
        self._assert_no_control(wb)

    def test_mixed_controls_split_only_on_line_breaks(self):
        wb = self.run_export([self._data_job("SELECT\x01 a\x0bFROM\x00 t")])
        self.assertEqual(self._sql_cells(wb["Data"], 4), ["SELECT a", "FROM t"])
        self._assert_no_control(wb)


if __name__ == "__main__":
    unittest.main()
