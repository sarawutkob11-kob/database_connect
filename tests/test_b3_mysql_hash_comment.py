"""B3: on MySQL / MariaDB "#" starts a comment, also for statement splitting,
classification and parameter rendering. Other databases are unchanged."""

import os
import sys
import unittest
from types import SimpleNamespace

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

from sqlalchemy import create_engine  # noqa: E402

import database_connect_gui as app  # noqa: E402

BAD = "x; DROP TABLE t; --"
OTHERS = (None, "", "Oracle", "PostgreSQL", "Microsoft SQL Server")


def make_stub(db_type, template=""):
    cls = app.DatabaseConnectorGUI
    stub = cls.__new__(cls)
    stub.sql_template = template
    stub._excel_parameter_values = {}
    stub._sql_identifier_db_type = lambda: db_type
    return stub


class SplitAndClassifyTests(unittest.TestCase):
    def test_hash_comment_is_not_split_on_mysql(self):
        sql = f"SELECT 1 # '{BAD}'\nFROM dual"
        for db_type in ("MySQL", "MariaDB"):
            self.assertEqual(app.split_sql_statements(sql, db_type), [sql])
            assessment = app.assess_sql(sql, db_type)
            self.assertEqual(assessment.statement_count, 1)
            self.assertIs(assessment.risk, app.SqlRisk.READ_ONLY)

    def test_leading_and_attached_hash_comment(self):
        self.assertEqual(app.assess_sql("# note\nSELECT 1", "MySQL").command, "SELECT")
        self.assertEqual(app.assess_sql("SELECT a#; DROP TABLE t\n", "MySQL").statement_count, 1)

    def test_statement_after_the_comment_line_still_counts(self):
        assessment = app.assess_sql("SELECT 1; # c\nDROP TABLE t", "MySQL")
        self.assertEqual(assessment.statement_count, 2)
        self.assertIs(assessment.risk, app.SqlRisk.SCHEMA_CHANGE)

    def test_hash_inside_quotes_is_not_a_comment(self):
        for sql in (
            "SELECT '#'; DROP TABLE t",
            'SELECT "#"; DROP TABLE t',
            "SELECT `a#`; DROP TABLE t",
            "SELECT 'it\\'s #1'; DROP TABLE t",
            "SELECT /* # */ 1; DROP TABLE t",
        ):
            with self.subTest(sql=sql):
                self.assertEqual(app.assess_sql(sql, "MySQL").statement_count, 2)

    def test_other_databases_unchanged(self):
        for db_type in OTHERS:
            with self.subTest(db_type=db_type):
                self.assertEqual(
                    app.split_sql_statements("SELECT * FROM #temp; DROP TABLE #temp", db_type),
                    ["SELECT * FROM #temp", "DROP TABLE #temp"],
                )
                self.assertEqual(
                    app.split_sql_statements("SELECT col# FROM t; SELECT 2", db_type),
                    ["SELECT col# FROM t", "SELECT 2"],
                )

    def test_strip_terminator_and_session_state(self):
        self.assertEqual(app.strip_sql_terminator("SELECT 1; # end", "MySQL"), "SELECT 1")
        self.assertTrue(app.changes_session_state("# c\nUSE other", "MySQL"))

    def test_engine_db_type(self):
        def engine(name):
            return SimpleNamespace(dialect=SimpleNamespace(name=name))

        self.assertEqual(app.engine_db_type(engine("mysql")), "MySQL")
        self.assertEqual(app.engine_db_type(engine("mariadb")), "MySQL")
        self.assertIsNone(app.engine_db_type(engine("oracle")))
        self.assertIsNone(app.engine_db_type(None))


class RenderTests(unittest.TestCase):
    def render(self, db_type, template, values):
        return make_stub(db_type, template)._render_sql_template(values)

    def assert_one_select(self, sql):
        assessment = app.assess_sql(sql, "MySQL")
        self.assertEqual(assessment.statement_count, 1, sql)
        self.assertIs(assessment.risk, app.SqlRisk.READ_ONLY, sql)

    def test_value_in_hash_comment_does_not_become_a_statement(self):
        template = "SELECT * FROM a # {ACC}\nWHERE 1 = 1"
        for value in (f"'{BAD}'", "'x\nDROP TABLE t; --'", BAD):
            with self.subTest(value=value):
                sql = self.render("MySQL", template, {"ACC": ("{ACC}", value)})
                self.assertEqual(len(sql.split("\n")), 2, sql)
                self.assert_one_select(sql)

    def test_in_list_of_a_hash_comment_is_not_replaced(self):
        template = "SELECT * FROM a # id IN (1)\nWHERE id IN (2)"
        values = {"IN id": (app.DatabaseConnectorGUI.IN_COLUMN_PARAMETER, "3")}
        sql = self.render("MySQL", template, values)
        self.assertEqual(sql, "SELECT * FROM a # id IN (1)\nWHERE id IN (3)")
        first = self.render("MySQL", template, {"__FIRST_IN_LIST__": ("x", "3")})
        self.assertEqual(first, sql)

    def test_auto_where_goes_before_the_hash_comment(self):
        values = {"WHERE id": (app.DatabaseConnectorGUI.AUTO_WHERE_PARAMETER, "1")}
        sql = self.render("MySQL", "SELECT * FROM a # WHERE old", values)
        self.assertEqual(sql, "SELECT * FROM a\nWHERE id IN (1) # WHERE old")

    def test_placeholders_in_hash_comment_are_not_offered(self):
        sql = "SELECT :a # :b\n"
        self.assertEqual(app._detect_sql_placeholders(sql, "MySQL"), [":a"])
        self.assertEqual(app._detect_sql_placeholders(sql, "Oracle"), [":a", ":b"])

    def test_table_variable_in_hash_comment(self):
        tables = {"t": {"column_data": {"c": ["x\nDROP TABLE t; --"]}}}
        template = "SELECT 1 # {TABLE_T_C}"
        result = app.render_table_variables(template, tables, "MySQL")
        self.assertTrue(result.ok)
        self.assertNotIn("\n", result.sql)
        self.assert_one_select(result.sql)
        other = app.render_table_variables(template, tables, "Oracle")
        self.assertEqual(other.sql, "SELECT 1 # 'x\nDROP TABLE t; --'")


class QaFlowTests(unittest.TestCase):
    """B3 through the app's flows: Load Excel, {TABLE_...}, Edit Job, Reset, run."""

    def assert_one_select(self, sql):
        assessment = app.assess_sql(sql, "MySQL")
        self.assertEqual(assessment.statement_count, 1, sql)
        self.assertIs(assessment.risk, app.SqlRisk.READ_ONLY, sql)

    def test_b3_load_excel_and_table_variable_values(self):
        for values in ([BAD], ["a'b", BAD], ["a\\", BAD], [f"{BAD} {i}" for i in range(150)]):
            with self.subTest(first=values[0], count=len(values)):
                gui = make_stub("MySQL", "# {ACC}\nSELECT * FROM a WHERE id IN ({ACC})")
                text = gui._format_excel_sql_values(values, "MySQL")
                self.assert_one_select(gui._render_sql_template({"ACC": ("{ACC}", text)}))
                result = app.render_table_variables(
                    "SELECT 1 # {TABLE_T_C}\nFROM a WHERE id IN ({TABLE_T_C})",
                    {"t": {"column_data": {"c": values}}},
                    "MySQL",
                )
                self.assertTrue(result.ok)
                self.assert_one_select(result.sql)

    def test_b3_edit_job_drops_a_binding_to_a_commented_list(self):
        cls = app.DatabaseConnectorGUI
        values = {"IN id": (cls.IN_COLUMN_PARAMETER, "1")}
        template = "SELECT 1 # WHERE id IN (9)"
        self.assertEqual(
            cls._drop_unrenderable_in_bindings(template, values, "MySQL"), ({}, ["IN id"])
        )
        self.assertEqual(
            cls._drop_unrenderable_in_bindings(template, values, "Oracle"), (values, [])
        )

    def test_b3_reset_leaves_the_commented_list_alone(self):
        cls = app.DatabaseConnectorGUI
        source = "SELECT * FROM a # id IN (9)\nWHERE id IN (1, 2)"
        detected = cls._detect_sql_in_lists(source, "MySQL")
        self.assertEqual([item["tokens"] for item in detected], [["1", "2"]])
        self.assertEqual(
            cls._reset_sql_in_lists(source, detected, {0: {"1"}}, "MySQL"),
            "SELECT * FROM a # id IN (9)\nWHERE id IN (2)",
        )

    def test_b3_backslash_quote_and_hash_only_sql(self):
        self.assertEqual(app.assess_sql("SELECT 'a\\\\'; DROP TABLE t", "MySQL").statement_count, 2)
        self.assertEqual(app.split_sql_statements("# only a comment; DROP TABLE t", "MySQL"), [])
        self.assertIs(app.assess_sql("#x", "MySQL").risk, app.SqlRisk.UNKNOWN)
        self.assertEqual(app.assess_sql("# DROP TABLE t\nSELECT 1", "MySQL").command, "SELECT")

    def test_b3_real_sqlalchemy_dialect_names(self):
        for url, expected in (
            ("mysql+pymysql://u@localhost/d", "MySQL"),
            ("sqlite://", None),
        ):
            try:
                engine = create_engine(url)
            except ImportError:
                self.skipTest(f"driver not installed for {url}")
            self.addCleanup(engine.dispose)
            self.assertEqual(app.engine_db_type(engine), expected)


if __name__ == "__main__":
    unittest.main()
