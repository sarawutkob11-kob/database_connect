"""B8: Load Excel keeps the text NULL / NA / N/A / None / nan as a value; only
really empty cells are left out.

Drives the Load Excel dialog with the harness of the X4 / X5 characterization
tests (withdrawn root, invisible off-screen dialog). Temporary workbooks only.
"""

import datetime as dt
import io
import os
import sys
import unittest
from tkinter import ttk

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import openpyxl  # noqa: E402

import test_x4_x5_value_dialogs_characterization as dialogs  # noqa: E402

NAMED = ["NULL", "NA", "N/A", "None", "nan"]
# Other spellings pandas treats as missing by default: also text, not empty cells
OTHER = ["null", "n/a", "NaN", "-nan", "<NA>"]
TEMPLATE = "SELECT * FROM t WHERE acc IN ({ACC})"


def expected_sql(*literals: str) -> str:
    return TEMPLATE.replace("{ACC}", ", ".join(literals))


def quoted(values: list) -> list:
    return [f"'{value}'" for value in values]


class _Case(dialogs.DialogTestCase):
    def load(self, cells: list, sql: str = TEMPLATE) -> None:
        self.open_excel({"acc": cells}, sql=sql)

    def confirm_all(self) -> str:
        self.press(dialogs.SELECT_ALL)
        self.press(dialogs.LOAD_CONFIRM)
        return self.sql()


class NaTextIsAValueTests(_Case):
    """The NA texts are values."""

    def test_b8_named_texts_reach_the_sql(self):
        cells = ["A1"] + NAMED + ["A2"]
        self.load(cells)
        self.assertEqual(self.confirm_all(), expected_sql(*quoted(cells)))

    def test_b8_other_na_spellings_reach_the_sql(self):
        cells = ["A1"] + OTHER
        self.load(cells)
        self.assertEqual(self.confirm_all(), expected_sql(*quoted(cells)))

    def test_b8_empty_cells_are_still_left_out(self):
        self.load(["NULL", None, "A1", None, "NA"])
        self.assertEqual(self.confirm_all(), expected_sql("'NULL'", "'A1'", "'NA'"))

    def test_b8_column_of_only_na_text(self):
        self.load(["NA", "NA", "None"])
        self.assertEqual(self.confirm_all(), expected_sql("'NA'", "'None'"))

    def test_b8_numbers_keep_their_text_next_to_na_text(self):
        self.load([1001, "NA", None, 1002])
        self.assertEqual(self.confirm_all(), expected_sql("'1001'", "'NA'", "'1002'"))

    def test_b8_auto_where(self):
        self.open_excel({"acc": ["N/A", None, "A1"]}, sql="SELECT * FROM t")
        self.assertEqual(
            self.confirm_all(), "SELECT * FROM t\nWHERE acc IN ('N/A', 'A1')"
        )


class EmptyCellTests(_Case):
    """Holds before and after B8."""

    def test_b8_text_column_with_empty_cells(self):
        self.load(["A1", None, "A2", None])
        self.assertEqual(self.confirm_all(), expected_sql("'A1'", "'A2'"))

    def test_b8_number_column_with_empty_cells_has_no_dot_zero(self):
        self.load([1234, None, 5678])
        self.assertEqual(self.confirm_all(), expected_sql("'1234'", "'5678'"))

    def test_b8_date_column_with_empty_cells(self):
        self.load([dt.datetime(2026, 1, 2), None, dt.datetime(2026, 1, 3)])
        self.assertEqual(self.confirm_all(), expected_sql("'2026-01-02'", "'2026-01-03'"))


class OtherCellTypeTests(_Case):
    """Other cells in a column holding NA text."""

    def test_b8_dates_next_to_na_text(self):
        self.load([dt.datetime(2026, 1, 2), "NA", None, dt.datetime(2026, 1, 3, 10, 30)])
        self.assertEqual(
            self.confirm_all(),
            expected_sql("'2026-01-02'", "'NA'", "'2026-01-03 10:30:00'"),
        )

    def test_b8_bools_next_to_na_text(self):
        self.load([True, "NA", False])
        self.assertEqual(self.confirm_all(), expected_sql("'1'", "'NA'", "'0'"))

    def test_b8_digit_text_next_to_na_text_stays_text(self):  # B12
        self.load(["00123", "NA", "00456"])
        self.assertEqual(self.confirm_all(), expected_sql("'00123'", "'NA'", "'00456'"))

    def test_b8_nan_text_next_to_numbers(self):
        for text in ("nan", "NaN", "-nan"):
            with self.subTest(text=text):
                self.load([1001, text, None, 1002])
                self.assertEqual(
                    self.confirm_all(), expected_sql("'1001'", f"'{text}'", "'1002'")
                )

    def test_b8_single_column_rows_stay_aligned(self):
        self.load(["NA", None, "NULL", 1, None, "None"])
        self.assertEqual(
            self.confirm_all(), expected_sql("'NA'", "'NULL'", "'1'", "'None'")
        )


class NullThroughInListAndResetTests(_Case):
    def check(self, operator: str) -> None:
        template = f"SELECT * FROM t WHERE acc {operator} ('x')"
        head = f"SELECT * FROM t WHERE acc {operator} ("
        self.load(["NULL", "A1", "nan"], sql=template)
        self.assertEqual(self.confirm_all(), head + "'NULL', 'A1', 'nan')")

        # edit the SQL, then reset one value: the others stay quoted text
        self.set_sql(self.sql() + " AND d = 1")
        self.open_reset()
        self.toggle("A1")
        self.press(dialogs.RESET_CONFIRM)
        self.assertEqual(self.sql(), head + "'NULL', 'nan') AND d = 1")

        self.close()
        self.open_reset()
        self.toggle("NULL")
        self.press(dialogs.RESET_CONFIRM)
        self.assertEqual(self.sql(), head + "'nan') AND d = 1")

    def test_b8_in_list_edit_and_reset(self):
        self.check("IN")

    def test_b8_not_in_list_edit_and_reset(self):
        self.check("NOT IN")

    def test_b8_tracked_reset_all_restores_template(self):
        self.load(["NULL", "NA"])
        self.confirm_all()
        self.open_reset()
        self.press(dialogs.RESET_ALL)
        self.assertEqual(self.sql(), TEMPLATE)


class SheetAndHeaderTests(_Case):
    def open_book(self, sheets: dict) -> None:
        self.set_sql(TEMPLATE)
        book = openpyxl.Workbook()
        book.remove(book.active)
        for title, rows in sheets.items():
            sheet = book.create_sheet(title)
            for row in rows:
                sheet.append(row)
        path = os.path.join(self._tmp.name, "sheets.xlsx")
        book.save(path)
        dialogs.app.filedialog.askopenfilename.return_value = path
        self.gui.load_excel_template_dialog()
        self._opened()

    def pick_sheet(self, title: str) -> None:
        combo = [w for w in dialogs.walk(self.dialog) if isinstance(w, ttk.Combobox)][0]
        combo.set(title)
        combo.event_generate("<<ComboboxSelected>>")
        self.root.update()

    def test_b8_switching_sheets(self):
        self.open_book(
            {
                "plain": [["acc"], [1], [None], [2]],
                "na": [["code"], ["NULL"], ["N/A"]],
            }
        )
        self.pick_sheet("na")
        self.press(dialogs.SELECT_ALL)
        self.assertEqual(self.selected(), ["NULL", "N/A"])
        self.pick_sheet("plain")
        self.assertEqual(self.selected(), [])
        self.assertEqual(self.confirm_all(), expected_sql("'1'", "'2'"))

    def test_b8_duplicate_and_na_headers(self):
        self.open_book({"s": [["NA", "NA", "None"], ["NULL", 1, "x"], [2, "N/A", None]]})
        names = [str(n) for n in self.listboxes()[0].get(0, "end")]
        self.assertEqual(names, ["NA", "NA.1", "None"])
        self.press(dialogs.SELECT_ALL)
        self.assertEqual(self.selected(), ["NULL", "2"])
        self.pick_column("NA.1")
        self.press(dialogs.SELECT_ALL)
        self.assertEqual(self.selected(), ["1", "N/A"])


class ReaderTests(unittest.TestCase):
    def test_b8_error_cell_is_empty_but_typed_text_is_kept(self):
        book = openpyxl.Workbook()
        sheet = book.active
        sheet.title = "s"
        sheet.append(["acc"])
        sheet.append(["#N/A"])  # openpyxl writes this as an error cell
        sheet.append(["#N/A"])
        sheet["A3"].data_type = "s"  # the same characters typed as text
        sheet.append(["A1"])
        data = io.BytesIO()
        book.save(data)
        frame = dialogs.app.read_excel_keeping_na_text(data.getvalue(), "s")
        self.assertEqual(frame["acc"].dropna().tolist(), ["#N/A", "A1"])

    def test_b8_sheet_without_na_text_keeps_cell_values(self):  # B12
        book = openpyxl.Workbook()
        sheet = book.active
        sheet.title = "s"
        sheet.append(["n", "d", "t", "b"])
        sheet.append([1, dt.datetime(2026, 1, 2), "00123", True])
        sheet.append([None, None, None, None])
        sheet.append([2.5, dt.datetime(2026, 1, 3), "00456", False])
        data = io.BytesIO()
        book.save(data)
        frame = dialogs.app.read_excel_keeping_na_text(data.getvalue(), "s")
        texts = {
            name: [dialogs.app.excel_value_text(v) for v in frame[name].dropna()]
            for name in frame.columns
        }
        self.assertEqual(
            texts,
            {
                "n": ["1", "2.5"],
                "d": ["2026-01-02", "2026-01-03"],
                "t": ["00123", "00456"],
                "b": ["1", "0"],
            },
        )


if __name__ == "__main__":
    unittest.main()
