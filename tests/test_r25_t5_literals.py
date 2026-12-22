"""R25-T5 (O4, O5): MySQL backslash escaping; IN vs NOT IN list targeting.

Pure functions / unbound methods only; no DB, no files.
"""

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from database_connect_gui import (  # noqa: E402
    DatabaseConnectorGUI as G,
    format_sql_value,
    pick_in_list_choice,
    render_table_variables,
)


class MysqlBackslashTests(unittest.TestCase):
    def test_format_sql_value_mysql_doubles_backslash(self):
        self.assertEqual(format_sql_value("CORP\\nuser", "MySQL"), "'CORP\\\\nuser'")
        self.assertEqual(format_sql_value("C:\\temp\\", "MariaDB"), "'C:\\\\temp\\\\'")
        self.assertEqual(format_sql_value("O'B\\", "MySQL"), "'O''B\\\\'")

    def test_other_databases_unchanged(self):
        for db in (None, "", "Oracle", "PostgreSQL", "Microsoft SQL Server"):
            self.assertEqual(format_sql_value("CORP\\nuser", db), "'CORP\\nuser'")

    def test_excel_values(self):
        fmt = G._format_excel_sql_values
        self.assertEqual(fmt(None, ["C:\\temp\\", "a'b"], "MySQL"), "'C:\\\\temp\\\\', 'a''b'")
        self.assertEqual(fmt(None, ["C:\\temp\\", "a'b"], "Oracle"), "'C:\\temp\\', 'a''b'")
        self.assertEqual(fmt(None, ["C:\\temp\\"]), "'C:\\temp\\'")

    def test_table_variables(self):
        tables = {"T": {"column_data": {"C": ["x\\y"]}}}
        sql = "SELECT 1 WHERE c IN ({TABLE_T_C})"
        self.assertEqual(render_table_variables(sql, tables, "MySQL").sql,
                         "SELECT 1 WHERE c IN ('x\\\\y')")
        self.assertEqual(render_table_variables(sql, tables).sql,
                         "SELECT 1 WHERE c IN ('x\\y')")


class InListTargetTests(unittest.TestCase):
    SQL = "SELECT * FROM t WHERE acc NOT IN (999) AND acc IN (1, 2, 3)"

    def test_detect_marks_negated(self):
        found = G._detect_sql_in_lists_ex(self.SQL)
        self.assertEqual([i["negated"] for i in found], [True, False])

    def test_in_key_skips_not_in(self):
        out = G._replace_column_in_list(self.SQL, "acc", "'X'")
        self.assertEqual(out, "SELECT * FROM t WHERE acc NOT IN (999) AND acc IN ('X')")

    def test_not_in_key_targets_not_in(self):
        out = G._replace_column_in_list(self.SQL, "acc", "'X'", True)
        self.assertEqual(out, "SELECT * FROM t WHERE acc NOT IN ('X') AND acc IN (1, 2, 3)")

    def test_key_parts(self):
        self.assertEqual(G._in_list_key_parts("IN acc"), ("acc", False))
        self.assertEqual(G._in_list_key_parts("NOT IN acc"), ("acc", True))

    def test_missing_not_in_raises(self):
        with self.assertRaises(ValueError):
            G._replace_column_in_list("SELECT 1 WHERE a IN (1)", "a", "2", True)

    @staticmethod
    def _gui(sql):
        gui = G.__new__(G)  # no __init__: no Tk
        gui.sql_template = sql
        gui._excel_parameter_values = {}
        return gui

    def test_render_first_in_list_skips_not_in(self):
        gui = self._gui("SELECT 1 WHERE st NOT IN (SELECT s FROM x) AND a IN (1, 2)")
        out = gui._render_sql_template({"__FIRST_IN_LIST__": ("First IN (...) list", "'Z'")})
        self.assertEqual(out, "SELECT 1 WHERE st NOT IN (SELECT s FROM x) AND a IN ('Z')")

    def test_render_in_column_keys(self):
        gui = self._gui("SELECT 1 WHERE acc NOT IN (999) AND acc IN (1, 2)")
        out = gui._render_sql_template({"IN acc": (G.IN_COLUMN_PARAMETER, "'A'")})
        self.assertEqual(out, "SELECT 1 WHERE acc NOT IN (999) AND acc IN ('A')")
        out = gui._render_sql_template({"NOT IN acc": (G.IN_COLUMN_PARAMETER, "'A'")})
        self.assertEqual(out, "SELECT 1 WHERE acc NOT IN ('A') AND acc IN (1, 2)")


class PickChoiceTests(unittest.TestCase):
    CH = {"acc NOT IN (...)": ("acc", True), "acc IN (...)": ("acc", False),
          "x IN (...)": ("x", False)}

    def test_keeps_current_matching_choice(self):
        self.assertEqual(pick_in_list_choice(self.CH, "acc IN (...)", "acc"), "acc IN (...)")
        self.assertEqual(pick_in_list_choice(self.CH, "acc NOT IN (...)", "ACC"),
                         "acc NOT IN (...)")

    def test_prefers_in_over_not_in_when_switching(self):
        self.assertEqual(pick_in_list_choice(self.CH, "x IN (...)", "acc"), "acc IN (...)")
        only_not = {"acc NOT IN (...)": ("acc", True), "x IN (...)": ("x", False)}
        self.assertEqual(pick_in_list_choice(only_not, "x IN (...)", "acc"), "acc NOT IN (...)")

    def test_no_match_keeps_current(self):
        self.assertEqual(pick_in_list_choice(self.CH, "x IN (...)", "zzz"), "x IN (...)")


if __name__ == "__main__":
    unittest.main()
