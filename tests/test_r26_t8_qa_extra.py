"""R26-T8 QA extras: '=' guard, row limit, 32,767 limit and real save with split lines."""

import os
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import database_connect_gui as app  # noqa: E402
import test_x2_export_excel_characterization as x2  # noqa: E402  (module only)
from test_r4_excel_row_limit import FULL, column_a, job  # noqa: E402
from test_r26_b7_export_lines import ExportLinesMixin  # noqa: E402
from test_r7_excel_cell_limit import _ExportCase  # noqa: E402


class RowLimitWithSplitLinesTests(x2._X2Case):
    LIMIT = 50  # lowered: writing a million real rows takes minutes
    R = LIMIT - 6  # start row = R + 3

    def export_split(self, query):
        with mock.patch.object(app, "EXCEL_MAX_DATA_ROWS", self.LIMIT):
            wb = self.export([job("J", self.R, query)])
        self.messagebox.showwarning.assert_not_called()
        self.assert_counts(ok=1)
        return column_a(wb["J"])

    def test_five_lines_fit_exactly(self):
        cells = self.export_split("a\x0cb\x0cc\x0cd\x0ce")
        self.assertEqual(cells, ["value", *map(str, range(self.R)), None, "a", "b", "c", "d", "e"])
        self.assert_output_lacks(FULL)

    def test_six_lines_via_formfeed_skipped_with_warning(self):
        cells = self.export_split("a\x0cb\x0cc\x0cd\x0ce\x0cf")
        self.assertEqual(cells, ["value", *map(str, range(self.R))])
        self.assert_output_has(FULL)


class RealWorkbookTests(ExportLinesMixin, _ExportCase):
    def test_equals_line_stays_literal_string(self):
        wb = self.run_export([self._data_job("SELECT 1\x0b=1+1\x0c=cmd|x")])
        cells = [wb["Data"].cell(row=r, column=1) for r in (4, 5, 6)]
        self.assertEqual([c.value for c in cells], ["SELECT 1", "=1+1", "=cmd|x"])
        self.assertTrue(all(c.data_type == "s" for c in cells))
        self._assert_no_control(wb)

    def test_equals_line_in_empty_result(self):
        wb = self.run_export([self._empty_job("a\x0b=1+1")])
        c = wb["Empty"]["A4"]
        self.assertEqual(c.value, "=1+1")
        self.assertEqual(c.data_type, "s")

    def test_oversized_piece_blanked_others_kept(self):
        big = "x" * 32_768
        wb = self.run_export([self._data_job(f"ok\x0b{big}\x0cend")])
        self.assertEqual(wb["Data"]["A4"].value, "ok")
        self.assertIsNone(wb["Data"]["A5"].value)
        self.assertEqual(wb["Data"]["A6"].value, "end")

    def test_split_pieces_under_limit_both_written(self):
        part = "y" * 20_000
        wb = self.run_export([self._data_job(f"{part}\x0b{part}")])
        self.assertEqual(self._sql_cells(wb["Data"], 4), [part, part])

    def test_all_control_chars_save_to_real_file(self):
        text = "".join(chr(i) for i in range(32)) + "end"
        wb = self.run_export([self._data_job(text), self._empty_job(text)])
        self._assert_no_control(wb)
        with tempfile.TemporaryDirectory() as d:
            wb.save(os.path.join(d, "x.xlsx"))


if __name__ == "__main__":
    unittest.main()
