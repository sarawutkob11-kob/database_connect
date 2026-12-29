"""X2: what the Export Excel file looks like today, cell by cell.

Written before X2 changes how the workbook is written. Expected values are typed
out by hand, never computed by the app, so any change of a value, a cell type or
a format fails here.

B10 (user decision 2026-12-29): every exported cell is Text (string + "@") and
holds the database value; NULL is an empty cell.

The real export runs on a fake driver (DB-API cursor), so a switch from
fetchall() to fetchmany() needs no change in this file. The result is read back
with openpyxl. Temporary folders only; no database, no real Tk.

QuirkTests pins odd behaviour that users can see today. A failure there means the
file changed: ask the user before changing the expectation.
"""

import datetime as dt
import decimal
import os
import re
import sys
import tempfile
import types
import unittest
import uuid
import zipfile
from unittest import mock

TESTS_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(TESTS_DIR))
if TESTS_DIR not in sys.path:
    sys.path.append(TESTS_DIR)

from openpyxl import load_workbook  # noqa: E402

import test_r10_export_atomic_write as r10  # noqa: E402  (module only: no re-run)

app = r10.app
pd = app.pd
D = decimal.Decimal

TEXT = "@"
GENERAL = "General"
HEADER_COLOR = "00BC9BFF"
BLACK = "00000000"
BANGKOK = dt.timezone(dt.timedelta(hours=7))
MOMENT = dt.datetime(2026, 1, 2, 3, 4, 5, 678901)
MOMENT_TEXT = "2026-01-02 03:04:05.678901"
TZ_ERROR = "Excel does not support datetimes with timezones"


# ------------------------------------------------------------ fake driver
class _Cursor:
    """DB-API cursor. `fail_at`: reading that row number (0-based) raises."""

    arraysize = 1

    def __init__(self, result, calls):
        self._result = result
        self._calls = calls
        self._position = 0
        self.description = None

    def execute(self, sql, *_args, **_kwargs):
        self._calls.append(sql)
        columns, self._rows, self._fail_at, self._on_read = self._result(sql)
        self.description = [(name,) + (None,) * 6 for name in columns]

    def fetchmany(self, size=None):
        if self._on_read is not None:
            self._on_read()
        batch = []
        for _ in range(size or self.arraysize):
            if self._fail_at is not None and self._position == self._fail_at:
                raise RuntimeError("connection lost while reading")
            if self._position >= len(self._rows):
                break
            batch.append(tuple(self._rows[self._position]))
            self._position += 1
        return batch

    def fetchall(self):
        return self.fetchmany(len(self._rows) + 1)

    def fetchone(self):
        return (self.fetchmany(1) or [None])[0]

    def __iter__(self):
        return iter(self.fetchone, None)

    def close(self):
        pass


class _Engine:
    def __init__(self, result):
        self.dialect = types.SimpleNamespace(name="mysql", driver="fake")
        self.calls = []
        self._result = result

    def raw_connection(self):
        return types.SimpleNamespace(
            cursor=lambda *_a, **_k: _Cursor(self._result, self.calls), close=lambda: None
        )


# ---------------------------------------------------------------- helpers
def table(columns, rows, fail_at=None, on_read=None):
    return columns, rows, fail_at, on_read


def kind(cell):
    """'s' for every text cell, however the text is stored in the file."""
    return "s" if cell.data_type in ("s", "inlineStr") else cell.data_type


def content(cell):
    return cell.value, kind(cell), cell.number_format


def look(cell):
    """Everything visible except value and number format."""
    sides = [getattr(cell.border, side) for side in ("left", "right", "top", "bottom")]
    return {
        "fill": (cell.fill.fill_type, cell.fill.fgColor.rgb if cell.fill.fill_type else None),
        "border": [(s.style, s.color.rgb if s.color else None) for s in sides],
        "diagonal": cell.border.diagonal.style if cell.border.diagonal else None,
        "font": (
            cell.font.name,
            cell.font.sz,
            cell.font.b,
            cell.font.i,
            cell.font.u,
            cell.font.strike,
            cell.font.color.theme,
        ),
        "alignment": (
            cell.alignment.horizontal,
            cell.alignment.vertical,
            cell.alignment.wrap_text,
            cell.alignment.shrink_to_fit,
            cell.alignment.indent,
            cell.alignment.textRotation,
        ),
        "other": (cell.style, cell.protection.locked, cell.protection.hidden, cell.quotePrefix),
    }


def _expected_look(fill, border):
    return {
        "fill": fill,
        "border": [border] * 4,
        "diagonal": None,
        "font": ("Calibri", 11, False, False, None, None, 1),
        "alignment": (None, None, None, None, 0, 0),
        "other": ("Normal", True, False, False),
    }


PLAIN = _expected_look((None, None), (None, None))
DATA = _expected_look((None, None), ("thin", BLACK))
HEADER = _expected_look(("solid", HEADER_COLOR), ("thin", BLACK))


def grid(ws):
    """All values of the sheet, row by row."""
    return [[cell.value for cell in row] for row in ws.iter_rows()]


def widths(ws):
    return {letter: dim.width for letter, dim in ws.column_dimensions.items()}


def short(value):
    text = ascii(value)
    return text if len(text) < 200 else f"{text[:80]}... ({len(text)} chars)"


class _Unprintable:
    """A driver value that cannot be turned into text."""

    def __str__(self):
        raise ValueError("value cannot be shown")

    __repr__ = object.__repr__


class _X2Case(r10._R10Case):
    SQL = "SELECT * FROM t"

    def setUp(self):
        super().setUp()
        self.results = {}  # text in the SQL -> table(...)

    def _result(self, sql):
        for word, result in self.results.items():
            if word in sql:
                if isinstance(result, Exception):
                    raise result
                return result
        raise AssertionError(f"unexpected SQL: {sql}")

    def make_stub(self):
        stub = super().make_stub()
        del stub.read_sql_dataframe  # the real method, on the fake driver
        self.engine = _Engine(self._result)
        stub.engine = self.engine
        stub._capture_run_target.return_value = app.RunTarget(self.engine, None)
        return stub

    def export(self, jobs):
        """Run the export and return the reopened workbook."""
        self.run_export(jobs)
        self.assertFalse(
            self.messagebox.showerror.called, short(self.messagebox.showerror.call_args)
        )
        workbook = load_workbook(self.export_path)
        self.addCleanup(workbook.close)
        return workbook

    def export_table(self, columns, rows, sql=SQL):
        self.results = {"t": table(columns, rows)}
        return self.export([{"name": "J", "query": sql}]).active

    def assert_content(self, cell, expected):
        actual = content(cell)
        self.assertTrue(
            actual == expected, f"{cell.coordinate}: {short(actual)} != {short(expected)}"
        )

    def assert_data_sheet(self, ws, columns, rows, sql_lines):
        """Whole sheet: header, data [(value, type, format)], blank row, SQL lines."""
        last = len(rows) + 1
        for index, name in enumerate(columns, 1):
            self.assert_content(ws.cell(1, index), (name, "s", TEXT))
        for r, row in enumerate(rows, 2):
            for c, expected in enumerate(row, 1):
                self.assert_content(ws.cell(r, c), expected)
        self.assertEqual(ws.max_column, len(columns))
        self.assertEqual(ws.max_row, last + 1 + len(sql_lines))
        for row in ws.iter_rows():
            for cell in row:
                expected = HEADER if cell.row == 1 else DATA if cell.row <= last else PLAIN
                self.assertEqual(look(cell), expected, cell.coordinate)
        below = [[None] * len(columns)] + [
            [line or None] + [None] * (len(columns) - 1) for line in sql_lines
        ]
        self.assertEqual(grid(ws)[last:], below)
        for r in range(last + 2, ws.max_row + 1):
            self.assertEqual((kind(ws.cell(r, 1)), ws.cell(r, 1).number_format), ("s", TEXT))
        self.assert_data_view(ws)

    def assert_data_view(self, ws):
        self.assertEqual(ws.freeze_panes, "A2")
        self.assertEqual(ws.sheet_view.pane.state, "frozen")
        self.assertEqual(ws.sheet_view.pane.ySplit, 1)
        self.assertFalse(ws.sheet_view.pane.xSplit)
        self.assert_common_view(ws)

    def assert_common_view(self, ws):
        self.assertIsNone(ws.auto_filter.ref)
        self.assertEqual(ws.sheet_state, "visible")
        self.assertEqual(list(ws.merged_cells.ranges), [])
        self.assertEqual([d.height for d in ws.row_dimensions.values() if d.height], [])

    def assert_plain_sheet(self, ws, rows):
        """Skipped / Failed / no-data sheet: text only, no style, default widths."""
        self.assertEqual(grid(ws), rows)
        for row in ws.iter_rows():
            for cell in row:
                self.assertEqual(look(cell), PLAIN, cell.coordinate)
                if cell.value is not None:
                    self.assertEqual(cell.number_format, TEXT, cell.coordinate)
                    self.assertEqual(kind(cell), "s", cell.coordinate)
        self.assertEqual(widths(ws), {})
        self.assertIsNone(ws.freeze_panes)
        self.assert_common_view(ws)

    def assert_counts(self, ok=0, warnings=0, failed=0, skipped=0):
        self.assertEqual(
            self.counts(), {"ok": ok, "warnings": warnings, "failed": failed, "skipped": skipped}
        )


# ------------------------------------------------------------------ values
def t(value):
    return value, "s", TEXT


BLANK = (None, "s", TEXT)  # a text cell holding "", not a missing cell


def texts(*values):
    """One Text cell per value; None = the empty cell of a NULL."""
    return [BLANK if v is None else t(v) for v in values]


# group -> {column: (database values, expected cells, column width)}
VALUES = {
    "null": {
        "all_null": ([None, None, None], [BLANK] * 3, 10),
        "int_null": ([1, None, 3], texts("1", None, "3"), 10),
        "nan": ([float("nan"), pd.NaT, D("NaN")], texts("NaN", None, "NaN"), 5),
        "infinite": (
            [float("inf"), float("-inf"), D("Infinity")],
            texts("Infinity", "-Infinity", "Infinity"),
            11,
        ),
    },
    "numbers": {
        "ints": ([1, -2, 0], texts("1", "-2", "0"), 6),
        "digits": (
            [123456789012345, 1234567890123456, -1234567890123456789012],
            texts("123456789012345", "1234567890123456", "-1234567890123456789012"),
            25,
        ),
        "thirty_digits": (
            [123456789012345678901234567890, D("0.000000000000000000000000000001"), 0],
            texts("123456789012345678901234567890", "0.000000000000000000000000000001", "0"),
            34,
        ),
        "float_null": ([1.5, 2.0, None], texts("1.5", "2", None), 12),
        "whole_floats": ([1.0, 2.0, -0.0], texts("1", "2", "0"), 14),
        "dec_null": ([D("10.250"), D("7.00"), None], texts("10.250", "7.00", None), 10),
        "whole_decs": ([D("5"), D("6.0"), D("1E+3")], texts("5", "6.0", "1000"), 12),
        "dec_long": (
            [D("1234567890.1234567"), D("0.123456789012345"), D("1.50")],
            texts("1234567890.1234567", "0.123456789012345", "1.50"),
            20,
        ),
    },
    "bool": {
        "flags": ([True, False, True], texts("true", "false", "true"), 7),
        "flags_null": ([True, None, False], texts("true", None, "false"), 12),
        "flag_int": ([True, 1, 0], texts("true", "1", "0"), 10),
    },
    "dates": {
        "days": (
            [dt.date(2026, 1, 2), dt.date(1900, 1, 1), dt.date(9999, 12, 31)],
            texts("2026-01-02", "1900-01-01", "9999-12-31"),
            12,
        ),
        "old_days": (
            [dt.date(1899, 12, 31), None, dt.date(2026, 1, 2)],
            texts("1899-12-31", None, "2026-01-02"),
            12,
        ),
        "stamps": (
            [MOMENT, MOMENT.replace(microsecond=0), dt.datetime(2026, 1, 2)],
            texts(MOMENT_TEXT, "2026-01-02 03:04:05.000", "2026-01-02 00:00:00.000"),
            28,
        ),
        "midnights": (
            [dt.datetime(2026, 1, 2)] * 3,
            [t("2026-01-02 00:00:00.000")] * 3,
            25,
        ),
        "old_stamps": (
            [MOMENT, dt.datetime(1800, 1, 1, 1, 2, 3), None],
            texts(MOMENT_TEXT, "1800-01-01 01:02:03.000", None),
            28,
        ),
        "day_and_stamp": (
            [dt.date(2026, 1, 1), MOMENT, None],
            texts("2026-01-01", MOMENT_TEXT, None),
            28,
        ),
        "zoned": (
            [MOMENT.replace(tzinfo=BANGKOK)] * 3,
            [t(MOMENT_TEXT + "+07:00")] * 3,
            34,
        ),
        "two_zones": (
            [MOMENT.replace(tzinfo=BANGKOK), None, MOMENT.replace(tzinfo=dt.timezone.utc)],
            texts(MOMENT_TEXT + "+07:00", None, MOMENT_TEXT + "+00:00"),
            34,
        ),
    },
    "times": {
        "times": (
            [dt.time(1, 2, 3), dt.time(1, 2, 3, 500000), None],
            texts("01:02:03", "01:02:03.500", None),
            14,
        ),
        "micro_times": (
            [dt.time(1, 2, 3, 1), dt.time(23, 59, 59, 999999), dt.time(0, 0)],
            texts("01:02:03.000001", "23:59:59.999999", "00:00:00"),
            17,
        ),
        "midnight_time": ([dt.time(0, 0)] * 3, [t("00:00:00")] * 3, 15),
        "spans": (
            [dt.timedelta(days=1, hours=2), dt.timedelta(seconds=1.5), dt.timedelta(days=-1)],
            texts("1 day, 2:00:00", "0:00:01.500000", "-1 day, 0:00:00"),
            17,
        ),
    },
    "binary": {
        "raw": ([b"\x00\xff", b"", None], [t("00FF"), BLANK, BLANK], 6),
        "raw_views": (
            [bytearray(b"ab"), memoryview(b"cd"), b"=1"],
            texts("6162", "6364", "3D31"),
            11,
        ),
    },
    "text": {
        "formula_like": (["=1+1", "=", "=SUM(A1)"], texts("=1+1", "=", "=SUM(A1)"), 14),
        "signs": (["-5", "+5", "@x"], texts("-5", "+5", "@x"), 7),
        "digits_text": (["007", "1e5", "2026-01-02"], texts("007", "1e5", "2026-01-02"), 13),
        "words": (["[NULL]", "NULL", "#N/A"], texts("[NULL]", "NULL", "#N/A"), 8),
        "spaces": (["  pad  ", "", " "], [t("  pad  "), BLANK, t(" ")], 9),
        "lines": (["a\nb\tc", "a\r\nb", "\n"], texts("a\nb\tc", "a\r\nb", "\n"), 7),
        "controls": (
            ["a\x00b\x07c\x0bd", "\x1f", "\x7f\x85"],
            [t("abcd"), BLANK, t("\x7f\x85")],
            10,
        ),
        "unicode": (["ไทย", "😀", "é"], texts("ไทย", "😀", "é"), 9),
        # openpyxl does not undo Excel's "_x005F_" escape: Excel shows "_x0041_"
        "markup": (["_x0041_", "<&>", "'q"], texts("_x005F_x0041_", "<&>", "'q"), 9),
        "too_long": (
            ["x" * 32768, "x" * 32767, "😀" * 16384],
            [BLANK, t("x" * 32767), BLANK],
            80,
        ),
        "only_too_long": (["x" * 32768] * 3, [BLANK] * 3, 15),
        "too_long_mix": ([1.5, "x" * 32768, 2.0], [t("1.5"), BLANK, t("2")], 14),
    },
    "other": {
        "ids": ([uuid.UUID(int=5)] * 3, [t("00000000-0000-0000-0000-000000000005")] * 3, 38),
        "json": ([[1, 2], {"a": 1}, (1,)], texts("[1, 2]", "{'a': 1}", "(1,)"), 10),
        "mixed": ([1, "a", dt.date(2026, 1, 1)], texts("1", "a", "2026-01-01"), 12),
    },
    "float columns": {
        "floats": ([2.0, 3.25, 4.0], texts("2", "3.25", "4"), 8),
        "decimals": ([D("7.00"), D("10.25"), D("0")], texts("7.00", "10.25", "0"), 10),
        "int_float": ([1, 2, 2.5], texts("1", "2", "2.5"), 11),
        "huge": (
            [1e14, 1e15, 1.23e20],
            texts("100000000000000", "1000000000000000", "123000000000000000000"),
            23,
        ),
    },
}


class CellValueTests(_X2Case):
    def check(self, group):
        columns = VALUES[group]
        names = list(columns)
        rows = list(zip(*(values for values, _cells, _width in columns.values())))
        ws = self.export_table(names, rows)
        for index, (name, (_values, cells, width)) in enumerate(columns.items(), 1):
            with self.subTest(column=name):
                self.assert_content(ws.cell(1, index), (name, "s", TEXT))
                for r, expected in enumerate(cells, 2):
                    self.assert_content(ws.cell(r, index), expected)
                    self.assertEqual(look(ws.cell(r, index)), DATA)
                self.assertEqual(ws.column_dimensions[ws.cell(1, index).column_letter].width, width)

    def test_null_nan_nat_infinity(self):
        self.check("null")

    def test_int_float_decimal(self):
        self.check("numbers")

    def test_whole_numbers_in_a_fractional_column(self):
        self.check("float columns")

    def test_bool(self):
        self.check("bool")

    def test_date_datetime_timezone(self):
        self.check("dates")

    def test_time_and_timedelta_are_text(self):
        self.check("times")

    def test_bytes(self):
        self.check("binary")

    def test_text(self):
        self.check("text")

    def test_other_objects(self):
        self.check("other")

    def test_b10_date_and_datetime_are_stored_as_text_with_microseconds(self):
        ws = self.export_table(["d", "ts"], [(dt.date(2026, 1, 2), MOMENT)])
        self.assert_content(ws["A2"], t("2026-01-02"))
        self.assert_content(ws["B2"], t(MOMENT_TEXT))
        with zipfile.ZipFile(self.export_path) as archive:
            xml = archive.read("xl/worksheets/sheet1.xml").decode("utf-8")
        types = dict(re.findall(r'<c r="([AB]2)"[^>]*?t="([^"]*)"', xml))
        self.assertEqual(types, {"A2": "inlineStr", "B2": "inlineStr"})

    def test_reused_run_result_gives_the_same_sheet(self):
        """Export of the last run's result (no query) equals export by query."""
        columns = {n: spec for group in VALUES.values() for n, spec in group.items()}
        rows = list(zip(*(spec[0] for spec in columns.values())))
        self.results = {"t": table(list(columns), rows)}
        frame = pd.DataFrame(rows, columns=list(columns), dtype=object)
        wb = self.export(
            [
                {"name": "Query", "query": self.SQL},
                {"name": "Reused", "query": self.SQL, "_export_dataframe": frame},
            ]
        )
        self.assertEqual(len(self.engine.calls), 1)
        first, second = wb.worksheets
        self.assertEqual(first.dimensions, second.dimensions)
        for row_a, row_b in zip(first.iter_rows(), second.iter_rows()):
            for a, b in zip(row_a, row_b):
                self.assert_content(b, content(a))
                self.assertEqual(look(a), look(b), a.coordinate)
        self.assertEqual(widths(first), widths(second))
        self.assertEqual(len(widths(first)), len(columns))


# ------------------------------------------------------------ whole sheets
class DataSheetTests(_X2Case):
    def test_whole_sheet_layout(self):
        ws = self.export_table(
            ["ID", "ชื่อ", "=1+1"],
            [(1, "ก", None), (2, "=x", MOMENT)],
            sql="SELECT *\n=note\n\n  FROM t -- x\x07y",
        )
        self.assert_data_sheet(
            ws,
            ["ID", "ชื่อ", "=1+1"],
            [[t("1"), t("ก"), BLANK], [t("2"), t("=x"), t(MOMENT_TEXT)]],
            ["SELECT *", "=note", "", "  FROM t -- xy"],
        )
        self.assertEqual(widths(ws), {"A": 4, "B": 6, "C": 28})
        self.assert_counts(ok=1)

    def test_one_cell_sheet(self):
        ws = self.export_table(["n"], [(None,)])
        self.assert_data_sheet(ws, ["n"], [[BLANK]], [self.SQL])

    def test_duplicate_blank_and_odd_column_names(self):
        ws = self.export_table(["a", "a", "  ", "x\ny", "b\x07c", ""], [(1, "z", 3, 4, 5, 6)])
        self.assertEqual([c.value for c in ws[1]], ["a", "a", "  ", "x\ny", "bc", None])
        self.assertEqual([kind(c) for c in ws[1]], ["s"] * 6)
        self.assertEqual([c.value for c in ws[2]], ["1", "z", "3", "4", "5", "6"])
        for cell in ws[1]:
            self.assertEqual(look(cell), HEADER)
        self.assertEqual(widths(ws), {"A": 3, "B": 3, "C": 4, "D": 5, "E": 4, "F": 3})

    def test_wide_sheet_past_column_z(self):
        names = [f"c{n}" for n in range(60)]
        ws = self.export_table(names, [tuple(range(60))])
        self.assert_data_sheet(ws, names, [[t(str(n)) for n in range(60)]], [self.SQL])
        self.assertEqual(widths(ws)["BH"], 5)
        self.assertEqual(len(widths(ws)), 60)


class ManyRowsTests(_X2Case):
    """Enough rows to cross a fetch batch: nothing lost, repeated or reformatted."""

    ROWS = 2100

    def test_every_row_in_order(self):
        ws = self.export_table(["n", "s"], [(n, f"r{n}") for n in range(self.ROWS)])
        body = list(ws.iter_rows(min_row=2, max_row=self.ROWS + 1))
        self.assertEqual(
            [tuple(c.value for c in row) for row in body],
            [(str(n), f"r{n}") for n in range(self.ROWS)],
        )
        formats = {(c.column, kind(c), c.number_format) for row in body for c in row}
        self.assertEqual(formats, {(1, "s", TEXT), (2, "s", TEXT)})
        self.assertEqual(look(body[-1][0]), DATA)
        self.assertEqual(ws.cell(self.ROWS + 2, 1).value, None)
        self.assertEqual(ws.cell(self.ROWS + 3, 1).value, self.SQL)
        self.assertEqual(ws.max_row, self.ROWS + 3)

    def test_b10_a_late_value_does_not_change_earlier_rows(self):
        last = self.ROWS - 1
        rows = [
            (2.5 if n == last else 1, None if n == last else 1.0, D("0.50") if n == last else D(3))
            for n in range(self.ROWS)
        ]
        ws = self.export_table(["late_fraction", "late_null", "late_decimal"], rows)
        self.assertEqual([content(c) for c in ws[2]], texts("1", "1", "3"))
        self.assertEqual([content(c) for c in ws[self.ROWS + 1]], texts("2.5", None, "0.50"))
        formats = [
            {ws.cell(r, c).number_format for r in range(2, self.ROWS + 1)} for c in (1, 2, 3)
        ]
        self.assertEqual(formats, [{TEXT}] * 3)

    def test_late_fraction_does_not_widen_the_column(self):
        """Whole numbers keep their own text, so "123456" is measured, not "123456.0"."""
        rows = [(123456,)] * (self.ROWS - 1) + [(0.5,)]
        self.assertEqual(widths(self.export_table(["n"], rows)), {"A": 8})
        self.assertEqual(widths(self.export_table(["n"], [(123456,)])), {"A": 8})

    def test_width_uses_the_first_1000_rows_only(self):
        for position, expected in ((1000, 52), (1001, 3)):
            with self.subTest(long_value_in_row=position):
                rows = [("x",)] * (position - 1) + [("y" * 50,)] + [("x",)] * 5
                self.assertEqual(widths(self.export_table(["a"], rows)), {"A": expected})

    def test_width_limits(self):
        ws = self.export_table(["h" * 90, "b", "c"], [("x", "y" * 78, "z" * 79)])
        self.assertEqual(widths(ws), {"A": 80, "B": 80, "C": 80})
        ws = self.export_table(["h" * 77, "b"], [("x", "y" * 77)])
        self.assertEqual(widths(ws), {"A": 79, "B": 79})


# --------------------------------------------------- sheets without data
class PlainSheetTests(_X2Case):
    def test_no_rows(self):
        self.results = {"t": table(["A", "ข", "A"], [])}
        ws = self.export([{"name": "J", "query": "SELECT *\n=x\n\nFROM t"}]).active
        blank = [None, None]
        self.assert_plain_sheet(
            ws,
            [
                ["A", "ข", "A"],
                [None] * 3,
                ["SELECT *"] + blank,
                ["=x"] + blank,
                [None] * 3,
                ["FROM t"] + blank,
            ],
        )
        self.assert_counts(ok=1)

    def test_skipped(self):
        query = "UPDATE t\nSET c = '=1'"
        ws = self.export([{"name": "J", "query": query}]).active
        self.assertEqual(self.engine.calls, [])
        self.assert_plain_sheet(
            ws,
            [
                ["Status", "Message", "Query"],
                ["Skipped", "Not a SELECT query - not executed during export", query],
            ],
        )
        self.assert_counts(skipped=1)

    def test_failed_query(self):
        self.results = {"t": RuntimeError("=no such table\nline 2")}
        ws = self.export([{"name": "J", "query": self.SQL}]).active
        self.assert_plain_sheet(
            ws, [["Status", "Error", "Query"], ["Failed", "=no such table\nline 2", self.SQL]]
        )
        self.assert_counts(failed=1)


# -------------------------------------------------------- errors and limits
class PartWayErrorTests(_X2Case):
    FAILED = ["Status", "Error", "Query"]

    def test_read_error_after_many_rows_leaves_only_the_failed_row(self):
        rows = [(n, "x") for n in range(2500)]
        self.results = {"t": table(["a", "b"], rows, fail_at=2400)}
        ws = self.export([{"name": "J", "query": self.SQL}]).active
        self.assert_plain_sheet(
            ws, [self.FAILED, ["Failed", "connection lost while reading", self.SQL]]
        )
        self.assert_counts(failed=1)

    def test_too_many_rows_leaves_only_the_failed_row(self):
        """The row limit is lowered; the real one needs a million rows."""
        with mock.patch.object(app, "EXCEL_MAX_DATA_ROWS", 5):
            ws = self.export_table(["a", "b"], [(n, "x") for n in range(6)])
        self.assert_plain_sheet(
            ws,
            [self.FAILED, ["Failed", "Excel worksheet limit is 5 data rows; got 6.", self.SQL]],
        )
        self.assert_counts(failed=1)

    def test_full_sheet_has_no_sql_below(self):
        with mock.patch.object(app, "EXCEL_MAX_DATA_ROWS", 5):
            ws = self.export_table(["a"], [(n,) for n in range(5)])
        self.assertEqual(grid(ws), [["a"], ["0"], ["1"], ["2"], ["3"], ["4"]])
        self.assertEqual(look(ws["A6"]), DATA)
        self.assert_data_view(ws)
        self.assert_output_has("SQL annotation not added because the worksheet is full")
        self.assert_counts(ok=1)

    def test_value_error_on_a_later_row_is_a_failed_sheet_and_the_rest_continues(self):
        rows = [("x", 1), ("y", 2), (_Unprintable(), 3), ("z", 4)]
        self.results = {"bad_t": table(["a", "b"], rows), "good_t": table(["a"], [(1,)])}
        wb = self.export(
            [
                {"name": "Before", "query": "SELECT 1 FROM good_t"},
                {"name": "Bad", "query": "SELECT 2 FROM bad_t"},
                {"name": "After", "query": "SELECT 3 FROM good_t"},
            ]
        )
        self.assertEqual(wb.sheetnames, ["Before", "Bad", "After"])
        for name, sql in (("Before", "SELECT 1 FROM good_t"), ("After", "SELECT 3 FROM good_t")):
            self.assert_data_sheet(wb[name], ["a"], [[t("1")]], [sql])
        ws = wb["Bad"]
        self.assertEqual(
            grid(ws)[:2],
            [self.FAILED, ["Failed", "value cannot be shown", "SELECT 2 FROM bad_t"]],
        )
        for row in ws.iter_rows():
            for cell in row:
                self.assertEqual(look(cell), PLAIN, cell.coordinate)
                if cell.value is not None:
                    self.assertEqual(cell.number_format, TEXT, cell.coordinate)
        self.assertIsNone(ws.freeze_panes)
        self.assertEqual(widths(ws), {})
        self.assert_counts(ok=2, failed=1)

    def test_x2_failed_sheet_keeps_only_the_error_row_after_a_later_column_fails(self):
        """User decision 2026-12-25: nothing written before the error stays."""
        ws = self.export_table(["a", "b"], [(1, "x"), (2, _Unprintable()), (3, "z")])
        self.assert_plain_sheet(ws, [self.FAILED, ["Failed", "value cannot be shown", self.SQL]])
        self.assert_counts(failed=1)


class TempAndSaveErrorTests(_X2Case):
    """openpyxl's per-sheet temp files and the old file when an export does not finish."""

    def setUp(self):
        super().setUp()
        self.make_old_file()
        system_temp = tempfile.TemporaryDirectory()  # not the export folder
        self.addCleanup(system_temp.cleanup)
        self.temp_dir = system_temp.name
        patcher = mock.patch.object(tempfile, "tempdir", self.temp_dir)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.results = {"t": table(["a"], [(n,) for n in range(100)])}
        self.jobs = [{"name": "One", "query": self.SQL}, {"name": "Two", "query": self.SQL}]

    def assert_nothing_left(self):
        self.assert_target_unchanged()
        self.assert_no_temp_left()
        self.assertEqual(os.listdir(self.temp_dir), [])

    def assert_export_failed_cleanly(self):
        self.run_export(self.jobs)
        self.assertIn("No space left", self.messagebox.showerror.call_args[0][1])
        self.assert_nothing_left()

    def test_x2_error_while_writing_a_row_of_the_second_sheet(self):
        from openpyxl.worksheet._write_only import WriteOnlyWorksheet

        real_append, seen = WriteOnlyWorksheet.append, []

        def append(ws, row):
            seen.append(ws.title)
            if ws.title == "Two" and seen.count("Two") == 50:
                raise OSError(28, "No space left on device")
            return real_append(ws, row)

        with mock.patch.object(WriteOnlyWorksheet, "append", append):
            self.assert_export_failed_cleanly()

    def test_x2_error_while_closing_a_finished_sheet(self):
        from openpyxl.worksheet._write_only import WriteOnlyWorksheet

        real_close = WriteOnlyWorksheet.close

        def close(ws):
            if ws.title == "Two":
                raise OSError(28, "No space left on device")
            return real_close(ws)

        with mock.patch.object(WriteOnlyWorksheet, "close", close):
            self.assert_export_failed_cleanly()

    def test_x2_error_while_saving_the_workbook(self):
        from openpyxl.writer.excel import ExcelWriter

        full = OSError(28, "No space left on device")
        with mock.patch.object(ExcelWriter, "_write_worksheets", side_effect=full):
            self.assert_export_failed_cleanly()

    def test_x2_stop_before_anything_is_exported(self):
        self.stop_event.set()
        self.run_export(self.jobs)
        self.assert_nothing_left()


class SeveralJobsTests(_X2Case):
    def test_x2_more_sheets_than_the_open_file_limit(self):
        """One job = one sheet. Windows allows 512 open C streams: finished sheets
        must not stay open until the workbook is saved."""
        self.results = {"t": table(["a"], [(1,)])}
        self.run_export([{"name": f"J{n}", "query": self.SQL} for n in range(600)])
        self.assertFalse(
            self.messagebox.showerror.called, short(self.messagebox.showerror.call_args)
        )
        workbook = load_workbook(self.export_path, read_only=True)
        self.addCleanup(workbook.close)
        self.assertEqual(len(workbook.sheetnames), 600)

    def test_every_sheet_kind_in_one_file(self):
        self.results = {
            "one_t": table(["a", "b"], [(1, "=x"), (None, "y")]),
            "empty_t": table(["a"], []),
            "broken_t": RuntimeError("table is broken"),
            "two_t": table(["d"], [(dt.date(2026, 1, 2),)]),
        }
        queries = {
            "First": "SELECT 1 FROM one_t",
            "Empty": "SELECT 2 FROM empty_t",
            "Skip": "DELETE FROM x",
            "Broken": "SELECT 3 FROM broken_t",
            "Last": "SELECT 4 FROM two_t",
        }
        wb = self.export([{"name": n, "query": q} for n, q in queries.items()])
        self.assertEqual(wb.sheetnames, list(queries))
        self.assertEqual(wb.active.title, "First")
        self.assert_data_sheet(
            wb["First"],
            ["a", "b"],
            [[t("1"), t("=x")], [BLANK, t("y")]],
            [queries["First"]],
        )
        self.assert_plain_sheet(wb["Empty"], [["a"], [None], [queries["Empty"]]])
        self.assertEqual(grid(wb["Skip"])[1][::2], ["Skipped", queries["Skip"]])
        self.assert_plain_sheet(
            wb["Broken"],
            [["Status", "Error", "Query"], ["Failed", "table is broken", queries["Broken"]]],
        )
        self.assert_data_sheet(wb["Last"], ["d"], [[t("2026-01-02")]], [queries["Last"]])
        self.assertEqual(widths(wb["Last"]), {"A": 12})
        self.assert_counts(ok=3, failed=1, skipped=1)

    def test_sheet_names(self):
        self.results = {"t": table(["a"], [(1,)])}
        names = {
            "Report": "Report",
            "REPORT": "REPORT_2",
            "report": "report_3",
            "[a]:b*c?d/e\\f": "_a__b_c_d_e_f",
            "'quoted'": "quoted",
            "": "Job6",
            "\x07": "Job7",
            "x" * 40: "x" * 31,
            "x" * 31 + "y": "x" * 29 + "_2",
            "งาน 😀": "งาน 😀",
        }
        wb = self.export([{"name": n, "query": self.SQL} for n in names])
        self.assertEqual(wb.sheetnames, list(names.values()))

    def test_x2_many_sheets_of_every_kind_past_the_open_file_limit(self):
        self.results = {
            "one_t": table(["a"], [(1,)]),
            "empty_t": table(["a"], []),
            "broken_t": RuntimeError("table is broken"),
            "half_t": table(["a"], [(1,), (_Unprintable(),)]),
        }
        queries = [
            "SELECT 1 FROM one_t",
            "SELECT 2 FROM empty_t",
            "DELETE FROM x",
            "SELECT 3 FROM broken_t",
            "SELECT 4 FROM half_t",
        ]
        jobs = [{"name": f"J{n}", "query": queries[n % 5]} for n in range(1100)]
        self.run_export(jobs)
        self.assertFalse(
            self.messagebox.showerror.called, short(self.messagebox.showerror.call_args)
        )
        self.assert_counts(ok=440, failed=440, skipped=220)
        workbook = load_workbook(self.export_path, read_only=True)
        self.addCleanup(workbook.close)
        self.assertEqual(workbook.sheetnames, [job["name"] for job in jobs])
        second_rows = [workbook[f"J{n}"] for n in range(1095, 1100)]
        firsts = [list(ws.iter_rows(values_only=True))[1][0] for ws in second_rows]
        self.assertEqual(firsts, ["1", None, "Skipped", "Failed", "Failed"])


class StopTests(_X2Case):
    def test_stop_during_a_query_that_finishes_keeps_its_whole_sheet(self):
        rows = [(n,) for n in range(1500)]
        self.results = {
            "one_t": table(["a"], [(1,)]),
            "two_t": table(["n"], rows, on_read=self.stop_event.set),
        }
        wb = self.export(
            [
                {"name": "One", "query": "SELECT 1 FROM one_t"},
                {"name": "Two", "query": "SELECT 2 FROM two_t"},
                {"name": "Three", "query": "SELECT 3 FROM one_t"},
            ]
        )
        self.assertEqual(wb.sheetnames, ["One", "Two"])
        self.assert_data_sheet(wb["One"], ["a"], [[t("1")]], ["SELECT 1 FROM one_t"])
        ws = wb["Two"]
        self.assertEqual([ws.cell(r, 1).value for r in range(2, 1502)], [str(n) for n in range(1500)])
        self.assertEqual(ws["A1503"].value, "SELECT 2 FROM two_t")
        self.assert_data_view(ws)
        self.assert_counts(ok=2)

    def test_stop_that_cancels_a_query_part_way(self):
        self.results = {
            "one_t": table(["a"], [(1,)]),
            "two_t": table(["n"], [(1,), (2,)], fail_at=1, on_read=self.stop_event.set),
        }
        wb = self.export(
            [
                {"name": "One", "query": "SELECT 1 FROM one_t"},
                {"name": "Two", "query": "SELECT 2 FROM two_t"},
                {"name": "Three", "query": "SELECT 3 FROM one_t"},
            ]
        )
        self.assertEqual(wb.sheetnames, ["One", "Two"])
        self.assert_data_sheet(wb["One"], ["a"], [[t("1")]], ["SELECT 1 FROM one_t"])
        self.assert_plain_sheet(
            wb["Two"],
            [
                ["Status", "Error", "Query"],
                ["Failed", "connection lost while reading", "SELECT 2 FROM two_t"],
            ],
        )
        self.assert_counts(ok=1, failed=1)


# ------------------------------------------------------------------ quirks
class QuirkTests(_X2Case):
    """Odd, probably unintended, but in users' files today (see the module docstring)."""

    # changed on purpose by B5 (was: the job failed)
    def test_b5_time_with_timezone_is_text(self):
        ws = self.export_table(["t"], [(dt.time(1, 2, 3, tzinfo=BANGKOK),)])
        self.assert_content(ws["A2"], t("01:02:03+07:00"))
        self.assert_counts(ok=1)

    # changed on purpose by B5 (was: Excel error cells)
    def test_b5_error_code_text_stays_text(self):
        ws = self.export_table(["a"], [("#N/A",), ("#DIV/0!",), ("#other",)])
        self.assertEqual(
            [content(ws.cell(r, 1)) for r in (2, 3, 4)],
            [t("#N/A"), t("#DIV/0!"), t("#other")],
        )

    # changed on purpose by B5 (was: a formula)
    def test_b5_column_name_with_equals_is_text_when_there_are_no_rows(self):
        ws = self.export_table(["=1+1"], [])
        self.assertEqual((ws["A1"].value, kind(ws["A1"])), ("=1+1", "s"))

    def test_quirk_duplicate_columns_get_the_header_width(self):
        ws = self.export_table(["dup", "dup", "one"], [("y" * 30, "z" * 60, "w" * 30)])
        self.assertEqual(widths(ws), {"A": 5, "B": 5, "C": 32})

    # changed on purpose by B5 (was: UnicodeEncodeError, no file at all)
    def test_b5_half_an_emoji_is_replaced(self):
        ws = self.export_table(["a"], [("\ud800",)])
        self.assert_content(ws["A2"], t("\ufffd"))
        self.assert_counts(ok=1)


if __name__ == "__main__":
    unittest.main()
