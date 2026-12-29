"""B9 (replaces B7): Export CSV writes values and header names exactly as they
come from the database. Nothing is put in front of text that starts with
= + - @, tab or CR, and no character is changed.

Temporary directories only; no database, no Tk.
"""

import csv
import datetime as dt
import decimal
import gzip
import io
import os
import sys
import tempfile
import threading
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import database_connect_gui as app  # noqa: E402

pd = app.pd

FORMULAS = {
    "=": ["=1+1", "=A1", '=HYPERLINK("http://x.invalid","a")', "=cmd|' /C calc'!A0", "=a,b\nc"],
    "+": ["+1+1", "+A1", "+SUM(A1:A2)"],
    "-": ["-1+1", "-A1", "-SUM(A1:A2)", "-2*3"],
    "@": ["@SUM(A1)", "@A1"],
}
NOT_FORMULAS = [
    "",
    "abc",
    "a=1",
    "x-1",
    "a@b.com",
    " =1+1",
    "'=1+1",
    "ไทย = 1",
]
NUMBER_TEXTS = ["-5", "+5", "-1.5", "+0.25", "-1.5E+3", "-0"]
NUMBERS = [-5, -(10**20), -1.5, decimal.Decimal("-10.250"), -0.0, 7]


class _Case(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = folder.name

    def export(self, frame: "pd.DataFrame", name: str = "out.csv") -> list:
        """Rows (header first) of the exported file."""
        path = os.path.join(self.folder, name)
        app._write_csv_export(frame, path, threading.Event(), [])
        opener = gzip.open if name.endswith(".gz") else open
        with opener(path, "rb") as handle:
            data = handle.read()
        return list(csv.reader(io.StringIO(data.decode("utf-8-sig"), newline="")))

    def column(self, values: list) -> list:
        frame = pd.DataFrame({"V": pd.Series(values, dtype=object), "K": range(len(values))})
        return [row[0] for row in self.export(frame)[1:]]


class FormulaTextTests(_Case):
    """Formula-like text is written as it is."""

    def check(self, prefix: str) -> None:
        values = FORMULAS[prefix]
        self.assertEqual(self.column(values), values)

    def test_b9_equals_sign(self):
        self.check("=")

    def test_b9_plus_sign(self):
        self.check("+")

    def test_b9_minus_sign(self):
        self.check("-")

    def test_b9_at_sign(self):
        self.check("@")

    def test_b9_every_column_row_and_chunk(self):
        """Duplicate column names, and rows after the first written chunk."""
        count = app.CSV_EXPORT_CHUNK_ROWS + 3
        frame = pd.DataFrame([["=A1", -1, "@B2"]] * count, columns=["X", "X", "Y"], dtype=object)
        rows = self.export(frame)
        self.assertEqual(rows[0], ["X", "X", "Y"])
        self.assertEqual(len(rows), count + 1)
        self.assertEqual({tuple(row) for row in rows[1:]}, {("=A1", "-1", "@B2")})

    def test_b9_compressed_file(self):
        frame = pd.DataFrame({"V": ["=1+1"]})
        self.assertEqual(self.export(frame, "out.csv.gz"), [["V"], ["=1+1"]])


class ExtraCaseTests(_Case):
    """Header names, leading tab / CR, pandas dtypes and duplicate columns."""

    def test_b9_formula_header_names(self):
        frame = pd.DataFrame([[1, 2, 3, 4]], columns=["=A1", "-5", "@x", 7])
        self.assertEqual(self.export(frame)[0], ["=A1", "-5", "@x", "7"])

    def test_b9_formula_header_of_an_empty_result(self):
        frame = pd.DataFrame(columns=["=A1", "ok", "=A1"])
        self.assertEqual(self.export(frame), [["=A1", "ok", "=A1"]])

    def test_b9_header_is_written_once_over_chunks(self):
        count = app.CSV_EXPORT_CHUNK_ROWS * 2 + 1
        rows = self.export(pd.DataFrame({"=A1": ["a"] * count}))
        self.assertEqual(len(rows), count + 1)
        self.assertEqual(rows.count(["=A1"]), 1)
        self.assertEqual(rows[0], ["=A1"])

    def test_b9_leading_tab_and_carriage_return(self):
        values = ["\t=1+1", "\r=1+1"]
        self.assertEqual(self.column(values), values)

    def test_b9_str_dtype_column(self):
        frame = pd.DataFrame({"V": pd.Series(["=A1", "-5", None, "a"], dtype="str")})
        self.assertEqual(self.export(frame)[1:], [["=A1"], ["-5"], [""], ["a"]])

    def test_b9_category_column(self):
        frame = pd.DataFrame({"V": pd.Series(["=A1", "-5", "=A1", "a"], dtype="category")})
        self.assertEqual(self.export(frame)[1:], [["=A1"], ["-5"], ["=A1"], ["a"]])

    def test_b9_duplicate_columns_of_different_dtypes(self):
        frame = pd.DataFrame([[-5, "=A1", -1.5]], columns=["X", "X", "X"])
        self.assertEqual(self.export(frame), [["X", "X", "X"], ["-5", "=A1", "-1.5"]])


class NotReadAsFormulaTests(_Case):
    """Lone signs and formatted negative numbers are written as they are."""

    def test_b9_lone_sign_placeholders_are_not_changed(self):
        values = ["-", "+", "=", "@", "--", "---"]
        self.assertEqual(self.column(values), values)

    def test_b9_formatted_negative_number_text_is_not_changed(self):
        values = ["-1,234.50", "-50%", "-$5.00"]
        self.assertEqual(self.column(values), values)


class UnchangedTests(_Case):
    """Numbers, other types and the source frame."""

    def test_b9_numbers_are_not_changed(self):
        self.assertEqual(self.column(NUMBERS), [app.format_db_value(v) for v in NUMBERS])

    def test_b9_numeric_dtype_columns_are_not_changed(self):
        rows = self.export(pd.DataFrame({"I": [-5, 3], "F": [-1.5, float("nan")]}))
        self.assertEqual(rows, [["I", "F"], ["-5", "-1.5"], ["3", ""]])

    def test_b9_text_that_is_a_number_is_not_changed(self):
        self.assertEqual(self.column(NUMBER_TEXTS), NUMBER_TEXTS)

    def test_b9_other_text_is_not_changed(self):
        self.assertEqual(self.column(NOT_FORMULAS), NOT_FORMULAS)

    def test_b9_null_date_bytes_and_bool_are_not_changed(self):
        values = [None, dt.date(2026, 1, 2), dt.datetime(2026, 1, 2, 3, 4, 5), b"-=", True]
        self.assertEqual(
            self.column(values),
            ["", "2026-01-02", "2026-01-02 03:04:05.000", "2D3D", "true"],
        )

    def test_b9_exported_frame_and_grid_text_are_not_changed(self):
        frame = pd.DataFrame({"V": ["=1+1", "-A1", -5]}, dtype=object)
        self.export(frame)
        self.assertEqual(frame["V"].tolist(), ["=1+1", "-A1", -5])
        self.assertEqual(app.format_db_value("=1+1"), "=1+1")


if __name__ == "__main__":
    unittest.main()
