"""R1-R3 (review fixes): MySQL reading in _render_sql_template, U+FFFE / U+FFFF in
Export Excel, the "Cannot Run SQL" message and the STR_NA_VALUES import.

Stubs and the fake driver of test_x2_export_excel_characterization; temporary
folders only, no database, no real Tk.
"""

import io
import os
import subprocess
import sys
import unittest
from types import SimpleNamespace
from unittest import mock

TESTS_DIR = os.path.dirname(os.path.abspath(__file__))
ROOT_DIR = os.path.dirname(TESTS_DIR)
sys.path.insert(0, ROOT_DIR)
if TESTS_DIR not in sys.path:
    sys.path.append(TESTS_DIR)

from openpyxl import Workbook, load_workbook  # noqa: E402

import database_connect_gui as app  # noqa: E402
import test_x2_export_excel_characterization as x2  # noqa: E402  (module only: no re-run)

GUI = app.DatabaseConnectorGUI
NOT_MYSQL = ("", "Oracle", "PostgreSQL", "Microsoft SQL Server")


def make_stub(db_type: str, template: str):
    """The database type comes from the Details field, as when not connected."""
    stub = GUI.__new__(GUI)
    stub.engine = None
    stub.db_type = SimpleNamespace(get=lambda: db_type)
    stub.sql_template = template
    stub._excel_parameter_values = {}
    return stub


class R1MySqlReadingTests(unittest.TestCase):
    ESCAPED = "SELECT * FROM t WHERE a = 'it\\'s' AND id IN (1)"
    ESCAPED_DONE = "SELECT * FROM t WHERE a = 'it\\'s' AND id IN (7, 8)"
    BACKSLASH = "SELECT * FROM t WHERE a = 'C:\\' -- '"

    def render(self, db_type, template, key, parameter, values="7, 8"):
        return make_stub(db_type, template)._render_sql_template({key: (parameter, values)})

    def test_r1_named_in_list_after_escaped_quote(self):
        for db_type in ("MySQL", "MariaDB"):
            with self.subTest(db_type=db_type):
                sql = self.render(db_type, self.ESCAPED, "IN id", GUI.IN_COLUMN_PARAMETER)
                self.assertEqual(sql, self.ESCAPED_DONE)

    def test_r1_first_in_list_after_escaped_quote(self):
        sql = self.render("MySQL", self.ESCAPED, "__FIRST_IN_LIST__", "First IN (...) list")
        self.assertEqual(sql, self.ESCAPED_DONE)

    def test_r1_not_in_list_after_escaped_double_quote(self):
        template = 'SELECT * FROM t WHERE a = "x\\"(" AND id NOT IN (1)'
        sql = self.render("MySQL", template, "NOT IN id", GUI.IN_COLUMN_PARAMETER)
        self.assertEqual(sql, template.replace("(1)", "(7, 8)"))

    def test_r1_auto_where_stays_outside_the_mysql_string(self):
        sql = self.render("MySQL", self.BACKSLASH, "WHERE id", GUI.AUTO_WHERE_PARAMETER)
        self.assertEqual(
            sql, "SELECT * FROM t WHERE (a = 'C:\\' -- ')\nAND id IN (7, 8)"
        )
        assessment = app.assess_sql(sql, "MySQL")
        self.assertEqual(assessment.statement_count, 1)

    def test_r1_other_databases_read_backslash_as_text(self):
        # 'C:\' is a whole string there, so " -- '" is a comment
        for db_type in NOT_MYSQL:
            with self.subTest(db_type=db_type):
                sql = self.render(db_type, self.BACKSLASH, "WHERE id", GUI.AUTO_WHERE_PARAMETER)
                self.assertEqual(
                    sql, "SELECT * FROM t WHERE (a = 'C:\\')\nAND id IN (7, 8) -- '"
                )


HIGH_BAD = ("\ufffe", "\uffff")
SHOWN = "\ufffd"


class R2ExcelTests(x2._X2Case):
    def saved(self, jobs):
        workbook = self.export(jobs)
        self.assertEqual(self.counts()["failed"] + self.counts()["skipped"], 0)
        return workbook

    def test_r2_value_and_header(self):
        for bad in HIGH_BAD:
            with self.subTest(code=ascii(bad)):
                ws = self.export_table(
                    ["h" + bad, "n"], [("a" + bad + "b", 1), (bad, 2), (b"\xef\xbf\xbe", 3)]
                )
                self.assertEqual(ws["A1"].value, "h" + SHOWN)
                self.assertEqual(ws["A2"].value, "a" + SHOWN + "b")
                self.assertEqual(ws["A3"].value, SHOWN)
                self.assertEqual([ws["B2"].value, ws["B3"].value, ws["B4"].value], ["1", "2", "3"])

    def test_r2_header_of_empty_result(self):
        for bad in HIGH_BAD:
            with self.subTest(code=ascii(bad)):
                ws = self.export_table(["h" + bad, "=x" + bad], [])
                self.assertEqual([c.value for c in ws[1]], ["h" + SHOWN, "=x" + SHOWN])

    def test_r2_job_name_and_sql_text(self):
        for bad in HIGH_BAD:
            with self.subTest(code=ascii(bad)):
                self.results = {"t": x2.table(["a"], [("v",)])}
                ws = self.saved(
                    [{"name": "J" + bad, "query": "SELECT * FROM t -- " + bad}]
                ).active
                self.assertEqual(ws.title, "J" + SHOWN)
                self.assertEqual(ws["A4"].value, "SELECT * FROM t -- " + SHOWN)

    def test_r2_skipped_and_failed_sheets(self):
        self.results = {"boom": RuntimeError("bad \ufffe \uffff")}
        workbook = self.export(
            [
                {"name": "S", "query": "DELETE FROM t WHERE a = '\ufffe'"},
                {"name": "F", "query": "SELECT * FROM boom -- \uffff"},
            ]
        )
        self.assert_counts(skipped=1, failed=1)
        skipped, failed = workbook.worksheets
        self.assertEqual(skipped["C2"].value, "DELETE FROM t WHERE a = '" + SHOWN + "'")
        texts = [c.value for row in failed.iter_rows() for c in row if isinstance(c.value, str)]
        self.assertTrue(any(SHOWN in text for text in texts), ascii(texts))
        self.assertFalse(any(ch in text for text in texts for ch in HIGH_BAD))

    def test_r2_result_grid_export(self):
        frame = app.pd.DataFrame({"h\ufffe": ["v\uffff"]})
        ws = self.saved([{"name": "J", "query": "SELECT 1", "_export_dataframe": frame}]).active
        self.assertEqual([ws["A1"].value, ws["A2"].value], ["h" + SHOWN, "v" + SHOWN])

    def test_r2_neighbouring_characters_are_kept(self):
        text = "\ufffc\ufffd\U0001F600ก"
        ws = self.export_table([text], [(text,)])
        self.assertEqual([ws["A1"].value, ws["A2"].value], [text, text])


class R3MessageTests(unittest.TestCase):
    def test_r3_cannot_run_sql_does_not_mention_the_removed_dialog(self):
        stub = GUI.__new__(GUI)
        stub.engine = None
        stub.db_type = SimpleNamespace(get=lambda: "Oracle")
        with mock.patch.object(app, "messagebox") as box:
            result = stub._prepare_run_sql([{"name": "J", "query": "SELECT 1; SELECT 2"}])
        self.assertIsNone(result)
        title, message = box.showerror.call_args.args[:2]
        self.assertEqual(title, "Cannot Run SQL")
        self.assertNotIn("dialog", message.lower())
        self.assertIn("mail_table_data.json", message)


# Run in a child process: the app module must be imported fresh without the name
_WITHOUT_STR_NA = """
import io, sys
sys.path.insert(0, sys.argv[1])
import pandas, openpyxl
import pandas._libs.parsers as parsers
original = sorted(parsers.STR_NA_VALUES)
if sys.argv[2] == "drop":
    del parsers.STR_NA_VALUES
import database_connect_gui as app
book = openpyxl.Workbook()
book.active.title = "S"
for value in ["acc"] + original + [None, "00123", 5]:
    book.active.append([value])
data = io.BytesIO()
book.save(data)
frame = app.read_excel_keeping_na_text(data.getvalue(), "S")
print(ascii(sorted(app.STR_NA_VALUES)))
print(ascii(frame["acc"].astype(str).tolist()))
"""


class R3ImportTests(unittest.TestCase):
    def child(self, mode: str) -> list:
        done = subprocess.run(
            [sys.executable, "-c", _WITHOUT_STR_NA, ROOT_DIR, mode],
            capture_output=True,
            text=True,
            timeout=120,
        )
        self.assertEqual(done.returncode, 0, done.stderr[-2000:])
        return done.stdout.splitlines()[-2:]

    def test_r3_app_starts_and_load_excel_reads_the_same_without_the_name(self):
        self.assertEqual(self.child("drop"), self.child("keep"))


if __name__ == "__main__":
    unittest.main()
