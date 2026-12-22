"""R25-T3 QA extra: guard in _prepare_run_sql (mock), CTE/EXPLAIN edge cases,
Oracle/SQL Server regression checks. Pure functions + stubs; no DB, no files."""

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import database_connect_gui as app  # noqa: E402
from database_connect_gui import (
    SqlRisk,
    assess_sql,
    split_sql_statements,
    strip_sql_terminator,
)  # noqa: E402

MULTI = [
    "CREATE TRIGGER trg BEFORE INSERT ON t FOR EACH ROW EXECUTE FUNCTION f(); DELETE FROM t;",
    "BEGIN ISOLATION LEVEL SERIALIZABLE; DELETE FROM t; COMMIT;",
    "BEGIN READ ONLY; DELETE FROM t;",
    "DECLARE c CURSOR FOR SELECT 1; DELETE FROM t;",
    "CREATE FUNCTION f(a int) RETURNS int LANGUAGE sql RETURN a + 1; DELETE FROM t;",
    "CREATE TYPE dbo.T AS TABLE (id int); DELETE FROM t;",
    "CREATE TYPE ssn FROM varchar(11); DELETE FROM t;",
]


class _FakeText:
    def insert(self, *_a, **_k):
        pass


class GuardTests(unittest.TestCase):
    def prepare(self, query):
        stub = type("Stub", (), {})()
        stub.results_text = _FakeText()
        errors = []
        original = app.messagebox.showerror
        app.messagebox.showerror = lambda *a, **k: errors.append(a)
        try:
            return (
                app.DatabaseConnectorGUI._prepare_run_sql(stub, [{"name": "J", "query": query}]),
                errors,
            )
        finally:
            app.messagebox.showerror = original

    def test_guard_blocks_every_t3_input(self):
        for sql in MULTI:
            with self.subTest(sql=sql):
                prepared, errors = self.prepare(sql)
                self.assertIsNone(prepared)
                self.assertIn("more than one", errors[0][1])

    def test_guard_passes_oracle_blocks(self):
        for sql in (
            "BEGIN NULL; END;",
            "DECLARE v NUMBER; BEGIN v := 1; END;",
            "CREATE OR REPLACE EDITIONABLE PROCEDURE p IS BEGIN NULL; END;",
            "CREATE OR REPLACE NONEDITIONABLE FUNCTION f RETURN NUMBER AS BEGIN RETURN 1; END;",
            "CREATE OR REPLACE PACKAGE pk AS PROCEDURE p; END pk;",
            "CREATE OR REPLACE FUNCTION f RETURN NUMBER AS LANGUAGE JAVA NAME 'X.y() return int';",
            "CREATE PROCEDURE dbo.p @a int AS\nBEGIN\nSELECT 1;\nEND;",
            "CREATE PROCEDURE p AS\nSELECT 1;\nDELETE FROM t;",
        ):
            with self.subTest(sql=sql):
                prepared, errors = self.prepare(sql)
                self.assertEqual(errors, [])
                self.assertEqual(len(prepared), 1)


class OracleSqlServerRegression(unittest.TestCase):
    def test_declare_block_slash_statement(self):
        sql = "DECLARE\n v NUMBER;\nBEGIN\n v:=1;\nEND;\n/\nDELETE FROM t;"
        self.assertEqual(
            split_sql_statements(sql), ["DECLARE\n v NUMBER;\nBEGIN\n v:=1;\nEND;", "DELETE FROM t"]
        )

    def test_strip_terminator_keeps_end_semicolon(self):
        for sql in (
            "BEGIN NULL; END;",
            "CREATE OR REPLACE EDITIONABLE PROCEDURE p IS BEGIN NULL; END;",
            "CREATE OR REPLACE TYPE t AS OBJECT (a NUMBER);",
            "CREATE OR REPLACE TYPE BODY t IS MEMBER FUNCTION f RETURN NUMBER IS BEGIN RETURN 1; END; END;",
        ):
            with self.subTest(sql=sql):
                self.assertEqual(strip_sql_terminator(sql), sql)
                self.assertEqual(strip_sql_terminator(sql + "\n/"), sql)

    def test_oracle_trigger_call_no_begin(self):
        sql = "CREATE OR REPLACE TRIGGER trg BEFORE INSERT ON t FOR EACH ROW CALL proc"
        self.assertEqual(split_sql_statements(sql), [sql])

    def test_tsql_create_proc_as_multi_statement_same_as_before(self):
        # CREATE PROC (abbreviation) was never a PL/SQL object: split at first ';' (unchanged)
        self.assertEqual(
            split_sql_statements("CREATE PROC p AS SELECT 1; DELETE FROM t; SELECT 2"),
            ["CREATE PROC p AS SELECT 1", "DELETE FROM t", "SELECT 2"],
        )

    def test_tsql_create_procedure_as_stays_one_block(self):
        sql = "CREATE PROCEDURE p AS\nSELECT 1;\nDELETE FROM t;"
        self.assertEqual(split_sql_statements(sql), [sql])


class WritableCteEdge(unittest.TestCase):
    def test_every_dml_in_cte(self):
        for dml in (
            "INSERT INTO t VALUES (1)",
            "UPDATE t SET a=1",
            "DELETE FROM t",
            "MERGE INTO t USING s ON (1=1) WHEN MATCHED THEN DELETE",
        ):
            for main in ("SELECT * FROM d", "SELECT 1"):
                sql = f"WITH d AS ({dml} RETURNING *) {main}"
                with self.subTest(sql=sql):
                    self.assertIs(assess_sql(sql).risk, SqlRisk.DATA_CHANGE)

    def test_read_only_ctes(self):
        for sql in (
            "WITH a AS (SELECT 1) SELECT * FROM a",
            "WITH a AS (SELECT REPLACE(x,'a','b') r FROM t) SELECT r FROM a",
            "WITH a AS (SELECT update_date, delete_flag, insert_ts FROM t) SELECT * FROM a",
            "WITH a AS (SELECT * FROM t FOR UPDATE) SELECT * FROM a",
            "WITH a AS (SELECT 1) SELECT * FROM t FOR UPDATE",
            "WITH a AS (SELECT 'x (DELETE FROM t)' s) SELECT s FROM a",
            "WITH a AS (SELECT 1 /* (DELETE FROM t) */) SELECT * FROM a",
        ):
            with self.subTest(sql=sql):
                self.assertIs(assess_sql(sql).risk, SqlRisk.READ_ONLY)

    def test_explain_option_dml_is_unknown_and_needs_confirmation(self):
        for sql in (
            "EXPLAIN (ANALYZE) DELETE FROM t",
            "EXPLAIN (FORMAT JSON, ANALYZE) UPDATE t SET a=1",
        ):
            a = assess_sql(sql)
            self.assertIs(a.risk, SqlRisk.UNKNOWN, sql)
        self.assertIs(assess_sql("EXPLAIN (ANALYZE) DELETE FROM t; SELECT 1").risk, SqlRisk.UNKNOWN)

    def test_explain_option_with_nested_parens_and_select(self):
        self.assertIs(assess_sql("EXPLAIN (FORMAT JSON) SELECT (1+2)").risk, SqlRisk.READ_ONLY)


if __name__ == "__main__":
    unittest.main()
