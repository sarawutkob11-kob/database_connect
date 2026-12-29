"""B5: Export Excel neither fails nor distorts these values.

"=..." column name of an empty result, half a surrogate pair, a time with a
timezone and Excel error codes such as "#N/A". The real export runs on the fake
driver of test_x2_export_excel_characterization and the file is read back with
openpyxl. Temporary folders only; no database, no real Tk.

Half a surrogate pair is shown as U+FFFD; a time with a timezone becomes text.
"""

import datetime as dt
import os
import sys
import unittest

TESTS_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(TESTS_DIR))
if TESTS_DIR not in sys.path:
    sys.path.append(TESTS_DIR)

from openpyxl import load_workbook  # noqa: E402

import test_x2_export_excel_characterization as x2  # noqa: E402  (module only: no re-run)

HIGH, LOW = "\ud83d", "\ude00"  # the two halves of one emoji
ERROR_CODES = ("#NULL!", "#DIV/0!", "#VALUE!", "#REF!", "#NAME?", "#NUM!", "#N/A")


class _B5Case(x2._X2Case):
    def export_jobs(self, *tables):
        """One job per (columns, rows); returns the sheets of the saved file."""
        jobs = []
        for number, (columns, rows) in enumerate(tables, 1):
            self.results[f"src{number}x"] = x2.table(columns, rows)
            jobs.append({"name": f"J{number}", "query": f"SELECT * FROM src{number}x"})
        self.run_export(jobs)
        self.assertFalse(
            self.messagebox.showerror.called, x2.short(self.messagebox.showerror.call_args)
        )
        workbook = load_workbook(self.export_path)
        self.addCleanup(workbook.close)
        return workbook.worksheets

    def assert_text(self, cell, value):
        self.assertEqual((cell.value, x2.kind(cell)), (value, "s"), cell.coordinate)


class EqualsHeaderTests(_B5Case):
    # AC B5
    def test_b5_equals_header_of_empty_result_is_text(self):
        (ws,) = self.export_jobs((["=1+1", "=", "plain"], []))
        for cell, name in zip(ws[1], ["=1+1", "=", "plain"]):
            self.assert_text(cell, name)
        self.assert_counts(ok=1)

    def test_b5_equals_header_and_value_with_rows_stay_text(self):
        (ws,) = self.export_jobs((["=1+1"], [("=2+2",)]))
        self.assert_text(ws["A1"], "=1+1")
        self.assert_text(ws["A2"], "=2+2")


class SurrogateTests(_B5Case):
    def check_half(self, half):
        first, second = self.export_jobs(
            (["a", "n"], [("ab" + half + "cd", 1), ("next", 2)]), (["b"], [("ok",)])
        )
        value = first["A2"].value
        self.assertTrue(
            value.startswith("ab") and value.endswith("cd") and len(value) <= 5, ascii(value)
        )
        self.assertEqual([first["B2"].value, first["A3"].value, first["B3"].value], ["1", "next", "2"])
        self.assert_text(second["A2"], "ok")
        self.assert_counts(ok=2)

    # AC B5
    def test_b5_high_surrogate_in_value(self):
        self.check_half(HIGH)

    # AC B5
    def test_b5_low_surrogate_in_value(self):
        self.check_half(LOW)

    # AC B5
    def test_b5_surrogate_in_column_name(self):
        for rows in ([(1,)], []):
            with self.subTest(rows=len(rows)):
                (ws,) = self.export_jobs((["a" + HIGH], rows))
                self.assertTrue(ws["A1"].value.startswith("a"))
                self.assert_counts(ok=1)

    # AC B5
    def test_b5_surrogate_in_job_name(self):
        self.results = {"t": x2.table(["a"], [("v",)])}
        workbook = self.export([{"name": "J" + HIGH, "query": self.SQL}])
        self.assert_text(workbook.active["A2"], "v")

    # AC B5
    def test_b5_surrogate_in_sql_text(self):
        self.results = {"t": x2.table(["a"], [("v",)])}
        workbook = self.export([{"name": "J", "query": "SELECT * FROM t -- " + HIGH}])
        self.assert_text(workbook.active["A2"], "v")
        self.assertTrue(workbook.active["A4"].value.startswith("SELECT * FROM t -- "))

    def test_b5_whole_emoji_is_kept(self):
        text = "a\U0001F600ก"
        (ws,) = self.export_jobs(([text], [(text,)]))
        self.assert_text(ws["A1"], text)
        self.assert_text(ws["A2"], text)


class ZonedTimeTests(_B5Case):
    # AC B5
    def test_b5_time_with_timezone_is_exported_as_text(self):
        zoned = dt.time(1, 2, 3, tzinfo=x2.BANGKOK)
        utc = dt.time(23, 59, 59, tzinfo=dt.timezone.utc)
        (ws,) = self.export_jobs((["t", "n"], [(zoned, 1), (None, 2), (utc, 3)]))
        # whether the offset is shown is left to the developer
        for address, start in (("A2", "01:02:03"), ("A4", "23:59:59")):
            cell = ws[address]
            self.assertEqual(x2.kind(cell), "s", address)
            self.assertTrue(cell.value.startswith(start), ascii(cell.value))
        self.assertEqual(x2.content(ws["A3"]), x2.BLANK)
        self.assertEqual([ws["B2"].value, ws["B3"].value, ws["B4"].value], ["1", "2", "3"])
        self.assert_counts(ok=1)

    def test_b5_time_without_timezone_and_zoned_datetime_unchanged(self):
        stamp = x2.MOMENT.replace(tzinfo=x2.BANGKOK)
        (ws,) = self.export_jobs((["t", "d"], [(dt.time(1, 2, 3), stamp)]))
        self.assertEqual(x2.content(ws["A2"]), x2.t("01:02:03"))
        self.assertEqual(x2.content(ws["B2"]), x2.t(x2.MOMENT_TEXT + "+07:00"))


class OtherSheetsAndPathsTests(_B5Case):
    """AC B5: Skipped / Failed sheets, empty headers and the result-grid export."""

    def preloaded(self, frame, query="SELECT 1"):
        workbook = self.export([{"name": "J", "query": query, "_export_dataframe": frame}])
        self.assertEqual(self.engine.calls, [])
        return workbook.active

    def test_b5_skipped_sheet_with_surrogate(self):
        sql = "DELETE FROM t WHERE a = '" + HIGH + "'"
        workbook = self.export([{"name": "J" + LOW, "query": sql}])
        self.assert_text(workbook.active["A2"], "Skipped")
        self.assert_text(workbook.active["C2"], sql.replace(HIGH, "\ufffd"))
        self.assertEqual(workbook.active.title, "J\ufffd")
        self.assert_counts(skipped=1)

    def test_b5_failed_sheet_with_surrogate_in_error_and_query(self):
        self.results = {"boom": RuntimeError("bad " + HIGH), "ok": x2.table(["a"], [("v",)])}
        workbook = self.export(
            [
                {"name": "F", "query": "SELECT * FROM boom -- " + LOW},
                {"name": "K", "query": "SELECT * FROM ok"},
            ]
        )
        failed, good = workbook.worksheets
        self.assert_text(failed["A2"], "Failed")
        self.assert_text(failed["B2"], "bad \ufffd")
        self.assert_text(failed["C2"], "SELECT * FROM boom -- \ufffd")
        self.assert_text(good["A2"], "v")
        self.assert_counts(ok=1, failed=1)

    def test_b5_control_characters_in_empty_result_header(self):
        (ws,) = self.export_jobs((["a\x01b", "\x02=1", "#N/A\x1f", "c\x00d"], []))
        for cell, name in zip(ws[1], ["ab", "=1", "#N/A", "cd"]):
            self.assert_text(cell, name)
        self.assert_counts(ok=1)

    def test_b5_result_grid_export_keeps_values_as_text(self):
        values = list(ERROR_CODES) + ["=1+1", "a" + HIGH]
        ws = self.preloaded(x2.pd.DataFrame({"#REF!": pd_objects(values)}))
        self.assert_text(ws["A1"], "#REF!")
        for row, value in enumerate(values, 2):
            self.assert_text(ws.cell(row, 1), value.replace(HIGH, "\ufffd"))
        self.assert_counts(ok=1)

    def test_b5_result_grid_export_with_inferred_dtype(self):
        ws = self.preloaded(x2.pd.DataFrame({"a": list(ERROR_CODES)}))
        for row, code in enumerate(ERROR_CODES, 2):
            self.assert_text(ws.cell(row, 1), code)

    def test_b5_result_grid_export_of_empty_result(self):
        ws = self.preloaded(x2.pd.DataFrame(columns=["=1+1", "#N/A", "a" + HIGH]))
        for cell, name in zip(ws[1], ["=1+1", "#N/A", "a\ufffd"]):
            self.assert_text(cell, name)

    def test_b5_result_grid_export_of_zoned_time(self):
        zoned = dt.time(1, 2, 3, tzinfo=x2.BANGKOK)
        ws = self.preloaded(x2.pd.DataFrame({"t": pd_objects([None, zoned, None])}))
        self.assertEqual(x2.content(ws["A2"]), x2.BLANK)
        self.assert_text(ws["A3"], "01:02:03+07:00")
        self.assertEqual(x2.content(ws["A4"]), x2.BLANK)

    def test_b5_column_mixing_plain_zoned_time_and_null(self):
        zoned = dt.time(4, 5, 6, tzinfo=x2.BANGKOK)
        (ws,) = self.export_jobs((["t"], [(None,), (dt.time(1, 2, 3),), (zoned,), (None,)]))
        self.assertEqual(x2.content(ws["A2"]), x2.BLANK)
        self.assertEqual(x2.content(ws["A3"]), x2.t("01:02:03"))
        self.assert_text(ws["A4"], "04:05:06+07:00")
        self.assertEqual(x2.content(ws["A5"]), x2.BLANK)
        self.assert_counts(ok=1)


def pd_objects(values):
    return x2.pd.Series(values, dtype=object)


class ErrorCodeTextTests(_B5Case):
    def check_column(self, ws, column):
        for row, code in enumerate(ERROR_CODES, 2):
            with self.subTest(code=code):
                self.assert_text(ws.cell(row, column), code)

    # AC B5
    def test_b5_error_code_values_are_text(self):
        (ws,) = self.export_jobs((["a"], [(code,) for code in ERROR_CODES]))
        self.check_column(ws, 1)
        self.assert_counts(ok=1)

    # AC B5
    def test_b5_error_code_header_is_text(self):
        for rows in ([("v",)], []):
            with self.subTest(rows=len(rows)):
                (ws,) = self.export_jobs((["#N/A"], rows))
                self.assert_text(ws["A1"], "#N/A")

    def test_b5_similar_text_and_numbers_unchanged(self):
        (ws,) = self.export_jobs((["a", "b", "c"], [("#other", "N/A", 1.5)]))
        self.assert_text(ws["A2"], "#other")
        self.assert_text(ws["B2"], "N/A")
        self.assertEqual(x2.content(ws["C2"]), x2.t("1.5"))


if __name__ == "__main__":
    unittest.main()
