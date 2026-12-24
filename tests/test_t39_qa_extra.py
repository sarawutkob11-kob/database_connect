"""T39 (QA): edge cases for the Export Excel style cache.

Every case is compared with the per-cell loop used before T39: all cell
attributes and every byte of the saved parts. Temporary directories and
in-memory workbooks only; no database, no real Tk.
"""

import datetime as dt
import decimal
import io
import os
import random
import sys
import unittest
import zipfile
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import test_r15_export_duplicate_columns as harness  # noqa: E402
import test_t39_export_style_cache as base  # noqa: E402

app = harness.app
pd = app.pd


def _cell_dump(workbook) -> dict:
    return {
        (ws.title, cell.coordinate): (
            type(cell.value).__name__,
            cell.value,
            cell.data_type,
            cell.number_format,
            cell.style,
            repr(cell.font),
            repr(cell.fill),
            repr(cell.border),
            repr(cell.alignment),
            repr(cell.protection),
            cell.quotePrefix,
            cell.pivotButton,
        )
        for ws in workbook.worksheets
        for row in ws.iter_rows()
        for cell in row
    }


def _parts(source) -> dict:
    with zipfile.ZipFile(source) as archive:
        return {
            name: archive.read(name)
            for name in archive.namelist()
            if name != "docProps/core.xml"  # holds the save time
        }


VALUES = [
    None,
    True,
    False,
    0,
    -7,
    10**12,
    1.0,
    1234.5,
    decimal.Decimal("10.25"),
    decimal.Decimal("42"),
    decimal.Decimal("123456789012345678901234.5"),
    decimal.Decimal("Infinity"),
    dt.date(2026, 1, 2),
    dt.date(1800, 1, 1),
    dt.datetime(2026, 1, 2, 3, 4, 5, 678000),
    dt.time(23, 59, 59),
    pd.Timestamp("2026-03-04 05:06:07"),
    pd.NaT,
    float("nan"),
    "",
    "  padded  ",
    "ไทย 😀",
    "=1+1",
    "=",
    "x" * 32767,
    "=" + "y" * 32766,
    "z" * 32768,
    b"\x00\xff",
]


def _shuffled_frame(seed: int, rows: int = 60) -> "pd.DataFrame":
    """Types alternate both along a row and down a column."""
    rng = random.Random(seed)
    columns = ["A", "B", "C", "=D", "E", "F"]
    data = [[rng.choice(VALUES) for _ in columns] for _ in range(rows)]
    return pd.DataFrame(data, columns=columns, dtype=object)


def _jobs() -> list:
    def job(name, frame=None, query="SELECT * FROM t"):
        item = {"name": name, "query": query}
        if frame is not None:
            item["_export_dataframe"] = frame
        return item

    every = pd.DataFrame({"V": pd.Series(VALUES, dtype=object)})
    return [
        job("Every value", every),
        job("Shuffle 1", _shuffled_frame(1)),
        job("Not select", query="DELETE FROM t"),
        job("Boom", query="SELECT boom FROM t"),
        job("No data", pd.DataFrame(columns=["A", "B"])),
        job("Shuffle 2", _shuffled_frame(2), "=SELECT 1\n=2"),
        job("Read", query="SELECT read_me FROM t"),
    ]


def _differences(actual: dict, expected: dict) -> list:
    """Keys that differ (a full assertEqual diff takes minutes on 32k texts)."""
    return [key for key in {**expected, **actual} if actual.get(key) != expected.get(key)][:5]


class ExportAllSheetKindsTests(harness._ExportCase):
    def _export(self, *patches):
        def read_sql(query, *_args, **_kwargs):
            if "boom" in str(query):
                raise RuntimeError("=boom")
            return _shuffled_frame(3)

        self.read_sql = mock.Mock(side_effect=read_sql)
        for patch in patches:
            patch.start()
        try:
            workbook = self.run_export(_jobs())  # reopens with load_workbook
        finally:
            for patch in reversed(patches):
                patch.stop()
        return _cell_dump(workbook), _parts(self.export_path), workbook.sheetnames

    def test_every_value_and_sheet_kind_matches_the_old_loop(self):
        reference = self._export(
            mock.patch.object(app, "style_export_cells", base._style_one_by_one)
        )
        actual = self._export()

        self.assertEqual(actual[2], reference[2])
        self.assertEqual(len(actual[2]), len(_jobs()))
        self.assertEqual(_differences(actual[0], reference[0]), [])
        self.assertEqual(sorted(actual[1]), sorted(reference[1]))
        for name, data in reference[1].items():
            self.assertTrue(actual[1][name] == data, name)
        self.assertIn("Job Failed : Boom", self.output)
        self.assertFalse([k for k, v in actual[0].items() if v[2] == "f"])


class StartingStyleTests(unittest.TestCase):
    """Cells that are already styled in different ways before the helper runs."""

    @staticmethod
    def _build(seed: int):
        from openpyxl import Workbook
        from openpyxl.styles import Alignment, Border, Font, PatternFill, Protection, Side

        decorations = [
            ("font", Font(bold=True)),
            ("fill", PatternFill(fill_type="solid", fgColor="BC9BFF")),
            ("border", Border(top=Side(border_style="thick"))),
            ("alignment", Alignment(horizontal="center", wrap_text=True)),
            ("protection", Protection(locked=False)),
            ("number_format", "0.00%"),
            ("number_format", "@"),
            ("number_format", "General"),
            ("style", "Good"),
            ("quotePrefix", None),
        ]
        values = [v for v in VALUES if v is not pd.NaT and not isinstance(v, bytes)]
        rng = random.Random(seed)
        workbook = Workbook()
        for ws in (workbook.active, workbook.create_sheet("second")):
            for row in range(1, 41):
                for column in range(1, 9):
                    cell = ws.cell(row=row, column=column, value=rng.choice(values))
                    for name, style in rng.sample(decorations, rng.choice((0, 0, 1, 2, 3))):
                        if name == "quotePrefix":
                            cell.style = "Normal"
                            cell._style.quotePrefix = 1
                        else:
                            setattr(cell, name, style)
        return workbook

    def _styled(self, seed, helper):
        from openpyxl.styles import Border, Side

        workbook = self._build(seed)
        thin = Side(border_style="thin", color="000000")
        border = Border(left=thin, right=thin, top=thin, bottom=thin)
        for ws in workbook.worksheets:
            helper(ws.iter_rows(), border)
        dump = _cell_dump(workbook)
        output = io.BytesIO()
        workbook.save(output)
        return dump, _parts(output)

    def test_random_starting_styles_match_the_old_loop(self):
        for seed in range(40):
            with self.subTest(seed=seed):
                reference = self._styled(seed, base._style_one_by_one)
                actual = self._styled(seed, app.style_export_cells)
                self.assertEqual(_differences(actual[0], reference[0]), [])
                self.assertEqual(_differences(actual[1], reference[1]), [])

    def test_same_number_format_keeps_each_starting_style(self):
        from openpyxl import Workbook
        from openpyxl.styles import Border, Font

        ws = Workbook().active
        ws.append([1, 2, 3, 4])
        ws["A1"].font = Font(bold=True)
        ws["C1"].font = Font(italic=True)
        app.style_export_cells(ws.iter_rows(), Border())

        self.assertEqual(
            [(c.font.bold, c.font.italic) for c in ws[1]],
            [(True, False), (False, False), (False, True), (False, False)],
        )


if __name__ == "__main__":
    unittest.main()
