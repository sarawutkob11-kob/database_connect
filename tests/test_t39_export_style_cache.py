"""T39: Export Excel reuses cell styles; the file must equal cell-by-cell styling.

The real export runs twice on the same jobs, once with the app's
``style_export_cells`` and once with the previous per-cell loop, and the two
workbooks are compared. Temporary directories only; no database, no real Tk.
"""

import datetime as dt
import decimal
import os
import sys
import unittest
import zipfile
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import test_r15_export_duplicate_columns as harness  # noqa: E402

app = harness.app
pd = app.pd


def _style_one_by_one(rows, border) -> None:
    """The loop as it was before T39 (reference)."""
    for row in rows:
        for cell in row:
            if cell.data_type == "f":
                cell.data_type = "s"
            cell.number_format = app.excel_number_format(cell.value)
            cell.border = border


def _mixed_frame() -> "pd.DataFrame":
    stamp = dt.datetime(2026, 1, 2, 3, 4, 5, 678000)
    rows = [
        (1, 1.5, decimal.Decimal("10.25"), dt.date(2026, 1, 2), stamp, "text", None),
        (2, 2.0, decimal.Decimal("7"), dt.date(1800, 1, 1), stamp, "=1+1", True),
        (None, float("nan"), None, None, None, None, False),
        (10**20, -0.25, decimal.Decimal("NaN"), dt.time(1, 2, 3), "=A1", "", b"\x00\x01"),
        ("=SUM(A1)", "x", 3, 4.5, dt.date(2026, 5, 6), 7, stamp),
    ]
    columns = ["=HEAD", "F", "DEC", "D", "TS", "S", "MIX"]
    frame = pd.DataFrame([list(r) for r in rows], columns=columns, dtype=object)
    frame["INT"] = range(len(rows))
    frame["FLOAT"] = [0.5, 1.0, 2.5, None, 4.0]
    frame["DT64"] = pd.to_datetime([stamp] * 4 + [None])
    return frame


def _jobs() -> list:
    job = lambda name, frame: {  # noqa: E731
        "name": name,
        "query": "SELECT *\n=not a formula\nFROM t",
        "_export_dataframe": frame,
    }
    return [
        job("Mixed", _mixed_frame()),
        job("Again", _mixed_frame().iloc[::-1].reset_index(drop=True)),
        job("Empty", pd.DataFrame(columns=["A", "B"])),
    ]


class StyleCacheTests(harness._ExportCase):
    def _export(self, *patches):
        for patch in patches:
            patch.start()
        try:
            workbook = self.run_export(_jobs())
        finally:
            for patch in reversed(patches):
                patch.stop()
        cells = {
            (ws.title, cell.coordinate): (
                type(cell.value).__name__,
                cell.value,
                cell.data_type,
                cell.number_format,
                repr(cell.border),
                repr(cell.fill),
                repr(cell.font),
                repr(cell.alignment),
            )
            for ws in workbook.worksheets
            for row in ws.iter_rows()
            for cell in row
        }
        widths = {
            (ws.title, letter): dim.width
            for ws in workbook.worksheets
            for letter, dim in ws.column_dimensions.items()
        }
        with zipfile.ZipFile(self.export_path) as archive:
            parts = {
                name: archive.read(name)
                for name in archive.namelist()
                if name == "xl/styles.xml" or name.startswith("xl/worksheets/")
            }
        return cells, widths, parts

    def assert_same_as_reference(self, *patches):
        reference = self._export(mock.patch.object(app, "style_export_cells", _style_one_by_one))
        actual = self._export(*patches)
        self.assertEqual(actual[0], reference[0])
        self.assertEqual(actual[1], reference[1])
        self.assertIn("xl/styles.xml", actual[2])
        self.assertIn("xl/worksheets/sheet1.xml", actual[2])
        self.assertEqual(sorted(actual[2]), sorted(reference[2]))
        for name, data in reference[2].items():
            self.assertEqual(actual[2][name], data, name)

    def test_same_file_as_cell_by_cell_styling(self):
        self.assert_same_as_reference()

    def test_fallback_without_private_style_attribute(self):
        fallback = mock.patch.object(app, "_cell_style_key", return_value=None)
        self.assert_same_as_reference(fallback)


class StyleHelperTests(unittest.TestCase):
    def test_cells_without_style_attribute_are_styled_one_by_one(self):
        class Cell:
            __slots__ = ("value", "data_type", "number_format", "border")

            def __init__(self, value, data_type):
                self.value, self.data_type = value, data_type

        cells = [Cell(1, "n"), Cell(2, "n"), Cell("=1", "f")]
        app.style_export_cells([cells], "border")

        self.assertEqual([c.number_format for c in cells], ["@", "@", "@"])
        self.assertEqual([c.border for c in cells], ["border"] * 3)
        self.assertEqual(cells[2].data_type, "s")

    def test_unstyled_cells_use_the_cache(self):
        from openpyxl import Workbook
        from openpyxl.styles import Border
        from openpyxl.styles.styleable import StyleDescriptor

        ws = Workbook().active
        for _ in range(50):
            ws.append([1, "a"])
        original = StyleDescriptor.__set__
        calls = []

        def counting(descriptor, instance, value):
            calls.append(instance)
            original(descriptor, instance, value)

        with mock.patch.object(StyleDescriptor, "__set__", counting):
            app.style_export_cells(ws.iter_rows(), Border())

        self.assertEqual(len(calls), 1)  # one border assignment per number format

    def test_cached_cells_own_their_style(self):
        from openpyxl import Workbook
        from openpyxl.styles import Border, Side

        ws = Workbook().active
        ws.append([1, 2])
        app.style_export_cells(ws.iter_rows(), Border(left=Side(border_style="thin")))
        ws["A1"].number_format = "0.00"

        self.assertEqual(ws["B1"].number_format, "@")
        self.assertEqual(ws["B1"].border.left.style, "thin")


if __name__ == "__main__":
    unittest.main()
