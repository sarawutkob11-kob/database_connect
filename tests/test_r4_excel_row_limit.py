"""Focused QA for the Round 4 Excel worksheet row limit (real workbook, X2 writer)."""

import os
import sys
import unittest
from unittest import mock

TESTS_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(TESTS_DIR))
if TESTS_DIR not in sys.path:
    sys.path.append(TESTS_DIR)

import test_x2_export_excel_characterization as x2  # noqa: E402  (module only: no re-run)

app = x2.app
pd = app.pd

SQL = "SELECT 1"
FAILED = ["Status", "Error", "Query"]
FULL = "SQL annotation not added because the worksheet is full (Excel limit: 1,048,576 rows)."


def job(name, rows, query=SQL):
    """A job that reuses a result of `rows` rows (no query is run)."""
    return {"name": name, "query": query, "_export_dataframe": pd.DataFrame({"value": range(rows)})}


def texts(rows):
    """B10: data cells are exported as text."""
    return [str(i) for i in range(rows)]


def column_a(ws):
    return [row[0] for row in ws.iter_rows(values_only=True)]


class ExcelRowLimitExportTests(x2._X2Case):
    def lower_limit(self, rows):
        """Writing a million real rows takes minutes: the limit is lowered instead."""
        patcher = mock.patch.object(app, "EXCEL_MAX_DATA_ROWS", rows)
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_real_limit_is_one_header_row_less_than_an_excel_sheet(self):
        self.assertEqual(app.EXCEL_MAX_DATA_ROWS, 1_048_575)

    def test_over_limit_job_fails_without_writing_its_result_rows(self):
        wb = self.export([job("TooMany", app.EXCEL_MAX_DATA_ROWS + 1)])

        self.assertEqual(wb.sheetnames, ["TooMany"])
        ws = wb["TooMany"]
        self.assert_plain_sheet(
            ws,
            [
                FAILED,
                ["Failed", "Excel worksheet limit is 1,048,575 data rows; got 1,048,576.", SQL],
            ],
        )
        self.assert_counts(failed=1)

    def test_limit_boundary_is_written_without_truncation(self):
        self.lower_limit(50)
        wb = self.export([job("AtLimit", 50)])

        self.assertEqual(column_a(wb["AtLimit"]), ["value", *texts(50)])
        self.assert_output_has(FULL)
        self.assert_counts(ok=1)

    def test_one_row_over_the_lowered_limit_fails(self):
        self.lower_limit(50)
        wb = self.export([job("Over", 51)])

        self.assertEqual(wb["Over"]["A2"].value, "Failed")
        self.assert_counts(failed=1)

    def test_sql_annotation_is_written_when_it_fits(self):
        wb = self.export([job("Small", 2)])

        self.assertEqual(column_a(wb["Small"]), ["value", "0", "1", None, SQL])

    def test_sql_annotation_ending_on_the_last_row_is_written(self):
        # header + 7 data + blank + 2 SQL lines = 11 rows = limit (10) + header
        self.lower_limit(10)
        wb = self.export([job("Fits", 7, "SELECT 1\nFROM t")])

        self.assertEqual(column_a(wb["Fits"]), ["value", *texts(7), None, "SELECT 1", "FROM t"])
        self.assert_output_lacks(FULL)

    def test_sql_annotation_one_row_too_long_is_left_out_whole(self):
        self.lower_limit(10)
        wb = self.export([job("NoRoom", 8, "SELECT 1\nFROM t")])

        self.assertEqual(column_a(wb["NoRoom"]), ["value", *texts(8)])
        self.assert_output_has(FULL)
        self.assert_counts(ok=1)

    def test_export_continues_after_over_limit_job_and_reports_counts(self):
        wb = self.export([job("TooMany", app.EXCEL_MAX_DATA_ROWS + 1), job("Following", 23)])

        self.assertEqual(wb.sheetnames, ["TooMany", "Following"])
        self.assertEqual(wb["TooMany"]["A2"].value, "Failed")
        self.assertEqual(column_a(wb["Following"]), ["value", *texts(23), None, SQL])
        self.assert_counts(ok=1, failed=1)


if __name__ == "__main__":
    unittest.main()
