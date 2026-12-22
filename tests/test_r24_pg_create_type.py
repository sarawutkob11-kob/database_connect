"""R24-T3 (B1): PostgreSQL CREATE TYPE splits at ';' (AC-1..7).

Pure functions plus _prepare_run_sql on a stub (messagebox patched); no DB.
Oracle TYPE / PL/SQL results must stay exactly as before.
"""

import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import database_connect_gui as app  # noqa: E402
from database_connect_gui import (  # noqa: E402
    SqlRisk,
    assess_sql,
    split_sql_statements,
    strip_sql_terminator,
)

_ORDER = app._SQL_RISK_ORDER

PG_FIRST = [
    "CREATE TYPE mood AS ENUM ('a','b')",
    "CREATE TYPE pt AS (x int, y int)",
    "CREATE TYPE s.mood AS ENUM ('a')",
    "CREATE TYPE r AS RANGE (subtype = int4)",
    "CREATE TYPE b (input = i, output = o)",
    "CREATE TYPE \"My Type\" AS ENUM ('a')",
    'CREATE TYPE "S"."My Type" AS (a int)',
    "create type mood as enum ('a')",
    "CREATE TYPE a.b.c AS ENUM ('x')",
]

ORACLE_ONE_BLOCK = [
    "CREATE OR REPLACE TYPE t AS OBJECT (a NUMBER);",
    "CREATE OR REPLACE EDITIONABLE TYPE sch.t AS OBJECT (a NUMBER);",
    "CREATE OR REPLACE NONEDITIONABLE TYPE sch.t AS OBJECT (a NUMBER);",
    "CREATE TYPE sch.t AS OBJECT (a NUMBER);",
    "CREATE TYPE t IS OBJECT (a NUMBER);",
    "CREATE TYPE BODY t AS MEMBER FUNCTION f RETURN NUMBER IS BEGIN RETURN 1; END; END;",
    "CREATE OR REPLACE TYPE BODY sch.t AS MEMBER FUNCTION f RETURN NUMBER IS BEGIN RETURN 1; END; END;",
    "CREATE TYPE t UNDER p (b NUMBER);",
    "CREATE TYPE t AS TABLE OF NUMBER;",
    "CREATE TYPE t AS VARRAY(5) OF NUMBER;",
    "CREATE TYPE t AS OPAQUE VARYING (*) USING LIBRARY l;",
    "CREATE TYPE x;",
]


class PgCreateTypeSplitTests(unittest.TestCase):
    def test_ac1_enum_then_delete(self):
        sql = "CREATE TYPE mood AS ENUM ('a','b'); DELETE FROM t;"
        self.assertEqual(
            split_sql_statements(sql),
            ["CREATE TYPE mood AS ENUM ('a','b')", "DELETE FROM t"],
        )

    def test_ac2_assess_count_and_risk(self):
        sql = "CREATE TYPE mood AS ENUM ('a','b'); DELETE FROM t;"
        a = assess_sql(sql)
        self.assertEqual(a.statement_count, 2)
        expected = max(
            (app._classify_sql_statement(s)[1] for s in split_sql_statements(sql)),
            key=lambda r: _ORDER[r],
        )
        self.assertIs(a.risk, expected)
        self.assertGreaterEqual(_ORDER[a.risk], _ORDER[SqlRisk.DATA_CHANGE])
        self.assertGreaterEqual(_ORDER[a.risk], _ORDER[SqlRisk.SCHEMA_CHANGE])

    def test_ac3_all_forms_split_in_two(self):
        for head in PG_FIRST:
            for tail in ("SELECT 1", "DELETE FROM t"):
                sql = f"{head}; {tail}"
                with self.subTest(sql=sql):
                    self.assertEqual(split_sql_statements(sql), [head, tail])
                    self.assertEqual(assess_sql(sql).statement_count, 2)

    def test_ac3_composite_and_schema_exact(self):
        self.assertEqual(
            split_sql_statements("CREATE TYPE pt AS (x int, y int); SELECT 1"),
            ["CREATE TYPE pt AS (x int, y int)", "SELECT 1"],
        )
        self.assertEqual(
            split_sql_statements("CREATE TYPE s.mood AS ENUM ('a'); SELECT 1"),
            ["CREATE TYPE s.mood AS ENUM ('a')", "SELECT 1"],
        )

    def test_trailing_semicolon_only_is_one_statement(self):
        for head in PG_FIRST:
            with self.subTest(head=head):
                self.assertEqual(split_sql_statements(head + ";"), [head])
                self.assertEqual(assess_sql(head + ";").statement_count, 1)

    def test_semicolon_inside_enum_string_not_split(self):
        sql = "CREATE TYPE m AS ENUM ('a;b', 'c'); SELECT 1"
        self.assertEqual(
            split_sql_statements(sql), ["CREATE TYPE m AS ENUM ('a;b', 'c')", "SELECT 1"]
        )

    def test_if_not_exists_style_modifiers_do_not_crash(self):
        # not valid PG, but must not raise
        self.assertIsInstance(
            split_sql_statements("CREATE OR REPLACE TYPE m AS ENUM ('a'); SELECT 1"), list
        )

    def test_ac5_strip_terminator(self):
        self.assertEqual(
            strip_sql_terminator("CREATE TYPE m AS ENUM ('a');"), "CREATE TYPE m AS ENUM ('a')"
        )
        self.assertEqual(
            strip_sql_terminator("CREATE TYPE pt AS (x int);"), "CREATE TYPE pt AS (x int)"
        )
        self.assertEqual(
            strip_sql_terminator("CREATE TYPE s.m AS ENUM ('a');;"), "CREATE TYPE s.m AS ENUM ('a')"
        )
        self.assertEqual(
            strip_sql_terminator("CREATE TYPE m AS ENUM ('a')"), "CREATE TYPE m AS ENUM ('a')"
        )


class PrepareRunSqlTests(unittest.TestCase):
    """AC-4"""

    def _prepare(self, jobs):
        stub = type("Stub", (), {})()
        stub.results_text = mock.Mock()
        stub._current_table_data_tables = mock.Mock(return_value={})
        with mock.patch.object(app, "messagebox") as mb:
            result = app.DatabaseConnectorGUI._prepare_run_sql(stub, jobs)
        return result, mb

    def test_ac4_rejected_for_every_pg_form(self):
        self.assertIs(app.ALLOW_MULTI_STATEMENT_SQL, False)
        for head in PG_FIRST:
            sql = f"{head}; DELETE FROM t;"
            with self.subTest(sql=sql):
                result, mb = self._prepare([{"name": "J", "query": sql}])
                self.assertIsNone(result)
                mb.showerror.assert_called_once()
                self.assertIn("more than one SQL statement", mb.showerror.call_args[0][1])

    def test_single_pg_create_type_passes(self):
        sql = "CREATE TYPE mood AS ENUM ('a');"
        result, mb = self._prepare([{"name": "J", "query": sql}])
        self.assertEqual(result, [sql])
        mb.showerror.assert_not_called()

    def test_oracle_object_type_not_rejected(self):
        sql = "CREATE OR REPLACE TYPE t AS OBJECT (a NUMBER);"
        result, mb = self._prepare([{"name": "J", "query": sql}])
        self.assertEqual(result, [sql])
        mb.showerror.assert_not_called()


class OracleUnchangedTests(unittest.TestCase):
    """AC-6: Oracle TYPE stays one PL/SQL block, terminator kept."""

    def test_single_blocks_stay_whole(self):
        for sql in ORACLE_ONE_BLOCK:
            with self.subTest(sql=sql):
                self.assertEqual(split_sql_statements(sql), [sql])
                self.assertEqual(assess_sql(sql).statement_count, 1)
                self.assertEqual(strip_sql_terminator(sql), sql)

    def test_object_then_delete_stays_one_block(self):
        sql = "CREATE OR REPLACE TYPE t AS OBJECT (a NUMBER); DELETE FROM x;"
        self.assertEqual(split_sql_statements(sql), [sql])
        self.assertEqual(assess_sql(sql).statement_count, 1)
        self.assertEqual(strip_sql_terminator(sql), sql)

    def test_nine_word_editionable_header(self):
        sql = "CREATE OR REPLACE EDITIONABLE TYPE sch.t AS OBJECT (a NUMBER); DELETE FROM x;"
        self.assertEqual(split_sql_statements(sql), [sql])
        self.assertEqual(assess_sql(sql).statement_count, 1)

    def test_oracle_slash_still_separates(self):
        sql = "CREATE TYPE t AS OBJECT (a NUMBER);\n/\nDELETE FROM x"
        self.assertEqual(
            split_sql_statements(sql),
            ["CREATE TYPE t AS OBJECT (a NUMBER);", "DELETE FROM x"],
        )

    def test_shell_type_stays_one_block(self):
        sql = "CREATE TYPE x; DELETE FROM t;"
        self.assertEqual(split_sql_statements(sql), [sql])
        self.assertEqual(assess_sql(sql).statement_count, 1)

    def test_oracle_types_pass_prepare(self):
        stub = type("Stub", (), {})()
        stub.results_text = mock.Mock()
        stub._current_table_data_tables = mock.Mock(return_value={})
        for sql in ORACLE_ONE_BLOCK:
            with self.subTest(sql=sql), mock.patch.object(app, "messagebox") as mb:
                self.assertEqual(
                    app.DatabaseConnectorGUI._prepare_run_sql(stub, [{"name": "J", "query": sql}]),
                    [sql],
                )
                mb.showerror.assert_not_called()


class PlsqlObjectsUnchangedTests(unittest.TestCase):
    """AC-7"""

    CASES = [
        "CREATE OR REPLACE PROCEDURE p IS BEGIN NULL; END;",
        "CREATE PROCEDURE p AS BEGIN NULL; END;",
        "CREATE OR REPLACE FUNCTION f RETURN NUMBER IS BEGIN RETURN 1; END;",
        "CREATE OR REPLACE PACKAGE pk IS PROCEDURE a; END pk;",
        "CREATE OR REPLACE PACKAGE BODY pk IS PROCEDURE a IS BEGIN NULL; END; END pk;",
        "CREATE OR REPLACE TRIGGER tr BEFORE INSERT ON t BEGIN NULL; END;",
    ]

    def test_one_block_with_trailing_statement(self):
        for sql in self.CASES:
            with self.subTest(sql=sql):
                self.assertEqual(split_sql_statements(sql), [sql])
                self.assertEqual(strip_sql_terminator(sql), sql)
                self.assertEqual(assess_sql(sql).statement_count, 1)
                self.assertIs(assess_sql(sql).risk, SqlRisk.SCHEMA_CHANGE)
                sql2 = sql + "\n/\nDELETE FROM t"
                self.assertEqual(split_sql_statements(sql2), [sql, "DELETE FROM t"])


class HelperTests(unittest.TestCase):
    def test_is_plsql_block_default_head_keeps_type_plsql(self):
        self.assertTrue(app._is_plsql_block(["CREATE", "TYPE", "M", "AS", "ENUM"]))
        self.assertTrue(app._is_plsql_block(["CREATE", "TYPE", "M", "AS", "ENUM"], None))

    def test_is_plsql_block_with_pg_head(self):
        words, head = app._sql_statement_head("CREATE TYPE m AS ENUM ('a')")
        self.assertFalse(app._is_plsql_block(words, head))
        words, head = app._sql_statement_head("CREATE TYPE m AS OBJECT (a NUMBER)")
        self.assertTrue(app._is_plsql_block(words, head))

    def test_is_pg_create_type_empty_and_other(self):
        self.assertFalse(app._is_pg_create_type([]))
        self.assertFalse(app._is_pg_create_type([("word", "SELECT")]))

    def test_is_procedural_unchanged_for_create_type(self):
        for sql in ("CREATE TYPE m AS ENUM ('a')", "CREATE TYPE t AS OBJECT (a NUMBER)"):
            with self.subTest(sql=sql):
                tokens = list(app._scan_sql(sql))
                self.assertTrue(app.DatabaseConnectorGUI._is_procedural(tokens))
        tokens = list(app._scan_sql("SELECT 1 FROM t"))
        self.assertFalse(app.DatabaseConnectorGUI._is_procedural(tokens))

    def test_none_and_empty(self):
        self.assertEqual(split_sql_statements(None), [])
        self.assertEqual(strip_sql_terminator(None), "")


if __name__ == "__main__":
    unittest.main()
