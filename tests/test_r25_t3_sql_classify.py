"""R25-T3 (O1, O2): multi-statement guard and writable CTE / EXPLAIN (ANALYZE).

Pure functions only; no DB, no files.
"""

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from database_connect_gui import (  # noqa: E402
    SqlRisk,
    assess_sql,
    split_sql_statements,
    strip_sql_terminator,
)

SPLIT_CASES = [
    (
        "CREATE TRIGGER trg BEFORE INSERT ON t FOR EACH ROW EXECUTE FUNCTION f(); DELETE FROM t;",
        [
            "CREATE TRIGGER trg BEFORE INSERT ON t FOR EACH ROW EXECUTE FUNCTION f()",
            "DELETE FROM t",
        ],
    ),
    (
        "BEGIN ISOLATION LEVEL SERIALIZABLE; DELETE FROM t; COMMIT;",
        ["BEGIN ISOLATION LEVEL SERIALIZABLE", "DELETE FROM t", "COMMIT"],
    ),
    ("BEGIN READ ONLY; DELETE FROM t;", ["BEGIN READ ONLY", "DELETE FROM t"]),
    ("BEGIN NOT DEFERRABLE; DELETE FROM t;", ["BEGIN NOT DEFERRABLE", "DELETE FROM t"]),
    ("BEGIN DEFERRABLE; DELETE FROM t;", ["BEGIN DEFERRABLE", "DELETE FROM t"]),
    (
        "DECLARE c CURSOR FOR SELECT 1; DELETE FROM t;",
        ["DECLARE c CURSOR FOR SELECT 1", "DELETE FROM t"],
    ),
    (
        "CREATE FUNCTION f(a int) RETURNS int LANGUAGE sql RETURN a + 1; DELETE FROM t;",
        ["CREATE FUNCTION f(a int) RETURNS int LANGUAGE sql RETURN a + 1", "DELETE FROM t"],
    ),
    (
        "CREATE TYPE dbo.T AS TABLE (id int); DELETE FROM t;",
        ["CREATE TYPE dbo.T AS TABLE (id int)", "DELETE FROM t"],
    ),
    (
        "CREATE TYPE ssn FROM varchar(11); DELETE FROM t;",
        ["CREATE TYPE ssn FROM varchar(11)", "DELETE FROM t"],
    ),
]

ONE_BLOCK = [
    "BEGIN NULL; END;",
    "BEGIN\n  UPDATE t SET a = 1;\n  COMMIT;\nEND;",
    "DECLARE v NUMBER; BEGIN v := 1; END;",
    "DECLARE CURSOR c IS SELECT 1 FROM dual; BEGIN NULL; END;",
    "CREATE OR REPLACE PROCEDURE p IS BEGIN NULL; END;",
    "CREATE OR REPLACE FUNCTION f RETURN NUMBER AS BEGIN RETURN 1; END;",
    "CREATE OR REPLACE TRIGGER trg BEFORE INSERT ON t FOR EACH ROW BEGIN :new.a := 1; END;",
    "CREATE OR REPLACE TRIGGER trg BEFORE INSERT ON t FOR EACH ROW\nDECLARE v NUMBER;\nBEGIN v := 1; END;",
    "CREATE OR REPLACE TRIGGER trg FOR INSERT ON t COMPOUND TRIGGER "
    "BEFORE STATEMENT IS BEGIN NULL; END BEFORE STATEMENT; END trg;",
    "CREATE OR REPLACE PACKAGE pk AS PROCEDURE p; END pk;",
    "CREATE OR REPLACE PACKAGE BODY pk AS PROCEDURE p IS BEGIN NULL; END; END pk;",
    "CREATE TYPE t AS OBJECT (a NUMBER, MEMBER FUNCTION f RETURN NUMBER);",
    "CREATE TYPE t AUTHID DEFINER AS OBJECT (a NUMBER);",
    "CREATE TYPE BODY t AS MEMBER FUNCTION f RETURN NUMBER IS BEGIN RETURN 1; END; END;",
    "CREATE TYPE t AS TABLE OF NUMBER;",
    "CREATE TYPE t AS VARRAY(5) OF NUMBER;",
    "CREATE TYPE t UNDER p (b NUMBER);",
    "CREATE FUNCTION f RETURN NUMBER IS BEGIN RETURN 1; END;",
    "CREATE PROCEDURE p AS LANGUAGE JAVA NAME 'X.y()';",
    "CREATE TYPE x;",
]


class MultiStatementGuardTests(unittest.TestCase):
    def test_split_into_separate_statements(self):
        for sql, expected in SPLIT_CASES:
            with self.subTest(sql=sql):
                self.assertEqual(split_sql_statements(sql), expected)
                self.assertGreaterEqual(assess_sql(sql).statement_count, 2)

    def test_multi_statement_risk_is_riskiest(self):
        sql = "BEGIN READ ONLY; DELETE FROM t;"
        self.assertIsNot(assess_sql(sql).risk, SqlRisk.READ_ONLY)

    def test_oracle_blocks_stay_whole(self):
        for sql in ONE_BLOCK:
            with self.subTest(sql=sql):
                self.assertEqual(split_sql_statements(sql), [sql.strip()])
                self.assertEqual(assess_sql(sql).statement_count, 1)
                self.assertEqual(strip_sql_terminator(sql), sql.strip())

    def test_oracle_block_then_slash_then_statement(self):
        for sql in ONE_BLOCK:
            with self.subTest(sql=sql):
                self.assertEqual(
                    split_sql_statements(sql + "\n/\nDELETE FROM t"),
                    [sql.strip(), "DELETE FROM t"],
                )

    def test_strip_terminator_non_block_forms(self):
        self.assertEqual(strip_sql_terminator("BEGIN READ ONLY;"), "BEGIN READ ONLY")
        self.assertEqual(
            strip_sql_terminator("CREATE TYPE ssn FROM varchar(11);"),
            "CREATE TYPE ssn FROM varchar(11)",
        )
        self.assertEqual(
            strip_sql_terminator(
                "CREATE TRIGGER t AFTER INSERT ON x FOR EACH ROW EXECUTE FUNCTION f();"
            ),
            "CREATE TRIGGER t AFTER INSERT ON x FOR EACH ROW EXECUTE FUNCTION f()",
        )

    def test_pg_dollar_function_still_one_statement(self):
        sql = "CREATE FUNCTION f() RETURNS int AS $$ BEGIN RETURN 1; END; $$ LANGUAGE plpgsql;"
        self.assertEqual(split_sql_statements(sql + " DELETE FROM t;"), [sql[:-1], "DELETE FROM t"])


class WritableCteTests(unittest.TestCase):
    def assertRisk(self, sql, risk):
        self.assertIs(assess_sql(sql).risk, risk, sql)

    def test_cte_with_dml_is_data_change(self):
        for sql in (
            "WITH d AS (DELETE FROM t RETURNING *) SELECT * FROM d",
            "WITH u AS (UPDATE t SET a = 1 RETURNING *) SELECT * FROM u",
            "WITH i AS (INSERT INTO t VALUES (1) RETURNING *) SELECT * FROM i",
            "WITH a AS (SELECT 1), d AS (delete from t returning id) SELECT * FROM d",
            "WITH a AS (WITH d AS (DELETE FROM t RETURNING *) SELECT * FROM d) SELECT * FROM a",
            "WITH d AS (MERGE INTO t USING s ON (1=1) WHEN MATCHED THEN DELETE RETURNING *) "
            "SELECT * FROM d",
        ):
            with self.subTest(sql=sql):
                self.assertRisk(sql, SqlRisk.DATA_CHANGE)

    def test_plain_cte_stays_read_only(self):
        for sql in (
            "WITH a AS (SELECT 1) SELECT * FROM a",
            "WITH a AS (SELECT REPLACE(x, 'a', 'b') AS y FROM t) SELECT * FROM a",
            "WITH a AS (SELECT * FROM t WHERE updated > 1) SELECT * FROM a",
        ):
            with self.subTest(sql=sql):
                self.assertRisk(sql, SqlRisk.READ_ONLY)

    def test_cte_with_final_dml_unchanged(self):
        self.assertRisk("WITH a AS (SELECT 1) DELETE FROM t", SqlRisk.DATA_CHANGE)
        self.assertRisk("WITH a AS (SELECT 1 x) SELECT x INTO n FROM a", SqlRisk.SCHEMA_CHANGE)


class ExplainAnalyzeOptionTests(unittest.TestCase):
    def assertNotReadOnly(self, sql):
        self.assertIsNot(assess_sql(sql).risk, SqlRisk.READ_ONLY, sql)

    def test_analyze_in_option_list(self):
        for sql in (
            "EXPLAIN (FORMAT JSON, ANALYZE) DELETE FROM t",
            "EXPLAIN (ANALYZE) DELETE FROM t",
            "EXPLAIN (ANALYZE true, BUFFERS) UPDATE t SET a = 1",
            "EXPLAIN (VERBOSE, COSTS OFF, ANALYSE) DELETE FROM t",
            "explain (buffers, analyze) delete from t",
        ):
            with self.subTest(sql=sql):
                self.assertNotReadOnly(sql)

    def test_existing_explain_behavior(self):
        self.assertIs(assess_sql("EXPLAIN SELECT 1").risk, SqlRisk.READ_ONLY)
        self.assertIs(assess_sql("EXPLAIN (FORMAT JSON) SELECT 1").risk, SqlRisk.READ_ONLY)
        self.assertIs(assess_sql("EXPLAIN (VERBOSE) SELECT 1").risk, SqlRisk.READ_ONLY)
        self.assertIs(assess_sql("EXPLAIN ANALYZE DELETE FROM t").risk, SqlRisk.UNKNOWN)
        self.assertIs(assess_sql("EXPLAIN PLAN FOR SELECT 1 FROM dual").risk, SqlRisk.UNKNOWN)

    def test_analyze_outside_option_list_is_not_flagged(self):
        self.assertIs(assess_sql("EXPLAIN (VERBOSE) SELECT analyze FROM t").risk, SqlRisk.READ_ONLY)


if __name__ == "__main__":
    unittest.main()
