"""B12: Load Excel takes each value as its cell holds it.

Text such as "00123" stays "00123" and a 17 digit text number keeps every digit,
also next to empty cells or NA texts. Real booleans and durations keep the text
they had before B12. Temporary workbooks only; same dialog harness as B8.
"""

import contextlib
import datetime as dt
import io
import os
import struct
import sys
import unittest
from unittest import mock

import openpyxl
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import test_b8_excel_na_text as b8  # noqa: E402
import test_x4_x5_value_dialogs_characterization as dialogs  # noqa: E402

LONG = "12345678901234567"
TEMPLATE = b8.TEMPLATE
expected_sql = b8.expected_sql


class TextCellsTests(b8._Case):
    def check(self, cells: list, *values: str) -> None:
        self.load(cells)
        self.assertEqual(self.confirm_all(), expected_sql(*b8.quoted(list(values))))

    def test_b12_leading_zeros_next_to_empty_and_na(self):
        for filler in (None, "NULL", "NA"):
            with self.subTest(filler=filler):
                kept = ["00123"] + ([filler] if filler else []) + ["007"]
                self.check(["00123", filler, "007"], *kept)

    def test_b12_long_text_number_next_to_empty_and_na(self):
        for filler in (None, "NULL", "NA"):
            with self.subTest(filler=filler):
                kept = [LONG] + ([filler] if filler else [])
                self.check([LONG, filler], *kept)

    def test_b12_text_that_looks_typed_is_not_converted(self):
        cells = ["1.50", "1e3", "TRUE", "false", "+5", "-0", "2026-01-02"]
        self.check(cells, *cells)

    def test_b12_auto_where(self):
        self.open_excel({"acc": ["00123", None, LONG, "NA"]}, sql="SELECT * FROM t")
        self.assertEqual(
            self.confirm_all(),
            f"SELECT * FROM t\nWHERE acc IN ('00123', '{LONG}', 'NA')",
        )


class NumberHeaderTests(unittest.TestCase):
    """B12: a header cell that is a number must not switch type guessing back on."""

    def test_b12_number_headers_keep_leading_zeros(self):
        for header in ([1, 2, 3], [1, "acc"], ["acc", 0], ["x", "acc", 0]):
            with self.subTest(header=header):
                book = openpyxl.Workbook()
                sheet = book.active
                sheet.title = "s"
                sheet.append(header)
                sheet.append(["00123"] * len(header))
                data = io.BytesIO()
                book.save(data)
                frame = dialogs.app.read_excel_keeping_na_text(data.getvalue(), "s")
                self.assertEqual(frame.iloc[0].tolist(), ["00123"] * len(header))


def _xlsx(sheets: dict) -> bytes:
    book = openpyxl.Workbook()
    book.remove(book.active)
    for name, rows in sheets.items():
        sheet = book.create_sheet(name)
        for row in rows:
            sheet.append(row)
    data = io.BytesIO()
    book.save(data)
    return data.getvalue()


def _xls(rows: list) -> bytes:
    """A minimal BIFF2 .xls with text, number and boolean cells (xlwt is not installed)."""

    def record(code: int, body: bytes) -> bytes:
        return struct.pack("<HH", code, len(body)) + body

    out = record(0x0009, struct.pack("<HH", 7, 0x0010))
    for r, row in enumerate(rows):
        for c, value in enumerate(row):
            if value is None:
                continue
            head = struct.pack("<HH", r, c) + b"\0\0\0"
            if isinstance(value, bool):
                out += record(0x0005, head + bytes([value, 0]))
            elif isinstance(value, str):
                out += record(0x0004, head + bytes([len(value)]) + value.encode("latin-1"))
            else:
                out += record(0x0003, head + struct.pack("<d", value))
    return out + record(0x000A, b"")


def _read(data: bytes, sheet: str = "s") -> tuple:
    frame = dialogs.app.read_excel_keeping_na_text(data, sheet)
    rows = [[None if pd.isna(v) else v for v in row] for row in frame.values.tolist()]
    return list(frame.columns), rows


class SheetShapeTests(unittest.TestCase):
    """B12: unusual headers and sheets keep the cell values."""

    def test_b12_bool_duplicate_blank_and_same_looking_headers(self):
        for header in ([True, "a"], [True, 1], [1, True], ["a", "a"], [1, "1"], ["1", 1],
                       [None, "a"], [None, None], ["NA", "NULL"]):
            with self.subTest(header=header):
                _, rows = _read(_xlsx({"s": [header, ["00123", "007"]]}))
                self.assertEqual(rows, [["00123", "007"]])

    def test_b12_data_under_a_missing_header(self):
        columns, rows = _read(_xlsx({"s": [["a"], ["1", "00123"]]}))
        self.assertEqual((columns, rows), (["a", "Unnamed: 1"], [["1", "00123"]]))

    def test_b12_empty_sheet_and_header_only(self):
        self.assertEqual(_read(_xlsx({"s": []})), ([], []))
        self.assertEqual(_read(_xlsx({"s": [["a", 1]]})), (["a", 1], []))

    def test_b12_sheets_read_in_turn(self):
        data = _xlsx({"s": [["a"], ["001"]], "t": [[1], ["002"], ["003"]]})
        for name, rows in (("s", [["001"]]), ("t", [["002"], ["003"]]), ("s", [["001"]])):
            self.assertEqual(_read(data, name)[1], rows)

    def test_b12_same_result_without_the_pandas_internal(self):
        data = _xlsx({"s": [[True, 1, None, "a"], ["00123", 1, "NA", True], [None] * 4,
                            ["007", True, 2.5, 0]]})
        expected = _read(data)
        with mock.patch.object(dialogs.app, "_reuse_sheet_data", lambda workbook: None):
            self.assertEqual(repr(_read(data)), repr(expected))

        class NoInternal:
            _reader = object()

        dialogs.app._reuse_sheet_data(NoInternal())  # must not raise

    def test_b12_xls_cells(self):
        data = _xls([["acc", 1, "flag", "long"],
                     ["00123", "007", True, "12345678901234567"],
                     [None, "NA", None, "NULL"],
                     ["NA", "1.50", False, None]])
        with contextlib.redirect_stdout(io.StringIO()):  # xlrd notes the missing codepage
            columns, rows = _read(data, "Sheet 1")
        self.assertEqual(columns, ["acc", 1, "flag", "long"])
        self.assertEqual(rows, [["00123", "007", 1, "12345678901234567"],
                                [None, "NA", None, "NULL"],
                                ["NA", "1.50", 0, None]])


class NotInAndResetTests(b8._Case):
    def test_b12_in_and_not_in_then_reset(self):
        for operator in ("IN", "NOT IN"):
            with self.subTest(operator=operator):
                template = f"SELECT * FROM t WHERE acc {operator} ('x')"
                head = f"SELECT * FROM t WHERE acc {operator} ("
                self.load(["00123", None, LONG], sql=template)
                self.assertEqual(self.confirm_all(), head + f"'00123', '{LONG}')")
                self.open_reset()
                self.toggle("00123")
                self.press(dialogs.RESET_CONFIRM)
                self.assertEqual(self.sql(), head + f"'{LONG}')")
                self.close()
                self.open_reset()
                self.press(dialogs.RESET_ALL)
                self.assertEqual(self.sql(), template)
                self.close()


class RealBoolAndDurationTests(b8._Case):
    """Expected texts are what the reader of the previous commit gave."""

    def check(self, cells: list, *values: str) -> None:
        self.load(cells)
        self.assertEqual(self.confirm_all(), expected_sql(*b8.quoted(list(values))))

    def test_b12_bool_only_column(self):
        self.check([True, False], "True", "False")

    def test_b12_bool_column_with_empty_or_na(self):
        self.check([True, None, False], "1", "0")
        self.check([True, "NA", False], "1", "NA", "0")

    def test_b12_bool_with_text(self):
        self.check(["abc", True, False], "abc", "True", "False")

    def test_b12_number_before_bool(self):
        self.check([1, True, 0], "1", "0")

    def test_b12_number_after_bool_stays_a_number(self):
        for cells, values in (([True, 1], ["1"]), ([False, 0], ["0"]),
                              ([True, 1, None], ["1"])):
            with self.subTest(cells=cells):
                self.check(cells, *values)

    def test_b12_duration_only_column(self):
        day = dt.timedelta(days=1, hours=2)
        self.check([day, None, dt.timedelta(hours=3)], "1 days 02:00:00", "0 days 03:00:00")
        self.check([day, "NA"], "1 days 02:00:00", "NA")

    def test_b12_duration_in_mixed_column(self):
        self.check([dt.timedelta(days=1, hours=2), "abc"], "1 day, 2:00:00", "abc")


if __name__ == "__main__":
    unittest.main()
