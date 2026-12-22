"""R26-T5: writable-CTE scan only looks at "(" that opens a CTE body."""

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from database_connect_gui import SqlRisk, _classify_sql_statement  # noqa: E402


class CteClassifyTests(unittest.TestCase):
    def risk(self, sql):
        return _classify_sql_statement(sql)[1]

    def test_mysql_insert_function_is_read_only(self):
        sql = (
            "WITH x AS (SELECT 1) SELECT INSERT(c,1,2,'z') FROM t "
            "WHERE c IN (INSERT('a',1,1,'b'))"
        )
        self.assertEqual(self.risk(sql), SqlRisk.READ_ONLY)

    def test_writable_cte_delete(self):
        sql = "WITH d AS (DELETE FROM t RETURNING *) SELECT * FROM d"
        self.assertEqual(self.risk(sql), SqlRisk.DATA_CHANGE)

    def test_materialized_update(self):
        sql = "WITH u AS MATERIALIZED (UPDATE t SET a = 1 RETURNING *) SELECT * FROM u"
        self.assertEqual(self.risk(sql), SqlRisk.DATA_CHANGE)

    def test_not_materialized_insert(self):
        sql = (
            "WITH i AS NOT MATERIALIZED (INSERT INTO t VALUES (1) RETURNING *) "
            "SELECT * FROM i"
        )
        self.assertEqual(self.risk(sql), SqlRisk.DATA_CHANGE)

    def test_nested_cte_delete(self):
        sql = "WITH a AS (WITH b AS (DELETE FROM t RETURNING *) SELECT 1) SELECT 1"
        self.assertEqual(self.risk(sql), SqlRisk.DATA_CHANGE)

    def test_second_cte_writable(self):
        sql = "WITH a AS (SELECT 1), d AS (DELETE FROM t RETURNING *) SELECT * FROM d"
        self.assertEqual(self.risk(sql), SqlRisk.DATA_CHANGE)

    def test_writable_cte_variants_stay_data_change(self):
        # QA R26-T5: separators/columns/case between CTE name and body
        bodies = [
            "WITH d AS -- x\n (DELETE FROM t RETURNING *) SELECT * FROM d",
            "WITH d AS /* x */ (DELETE FROM t RETURNING *) SELECT * FROM d",
            "WITH d AS\n\n   (DELETE FROM t RETURNING *) SELECT 1",
            "WITH d AS   (  delete FROM t RETURNING *) SELECT 1",
            "WITH x(a,b) AS (DELETE FROM t RETURNING a,b) SELECT * FROM x",
            "WITH RECURSIVE x(a) AS (DELETE FROM t RETURNING a) SELECT 1",
            'WITH "My CTE" AS (DELETE FROM t RETURNING *) SELECT 1',
            'WITH "as" AS (DELETE FROM t RETURNING *) SELECT 1',
            "WiTh d As (DeLeTe FROM t RETURNING *) SeLeCt 1",
            "WITH d AS (/* c */ DELETE FROM t RETURNING *) SELECT 1",
            "WITH d AS (-- c\n DELETE FROM t RETURNING *) SELECT 1",
            "WITH d AS MATERIALIZED(DELETE FROM t RETURNING *) SELECT 1",
            "WITH d AS (SELECT 1), e AS (INSERT INTO t VALUES (1) RETURNING *) SELECT 1",
            "WITH d AS (MERGE INTO t USING s ON 1=1 WHEN MATCHED THEN DELETE RETURNING *) SELECT 1",
        ]
        for sql in bodies:
            with self.subTest(sql=sql):
                self.assertEqual(self.risk(sql), SqlRisk.DATA_CHANGE)

    def test_mysql_insert_function_many_positions_read_only(self):
        for sql in [
            "WITH d AS (SELECT 1) SELECT INSERT(c,1,2,'z') FROM t",
            "WITH d AS (SELECT 1) SELECT REPLACE(INSERT(a,1,1,'x'),'a','b') FROM t",
            "WITH d AS (SELECT INSERT(c,1,1,'q') FROM t) SELECT * FROM d",
            "WITH d AS (SELECT 1) SELECT UPDATE(c) FROM t",
        ]:
            with self.subTest(sql=sql):
                self.assertEqual(self.risk(sql), SqlRisk.READ_ONLY)

    def test_dml_in_non_cte_parens_is_read_only_invalid_sql(self):
        """DML inside non-CTE parentheses is invalid SQL in every DB, so
        classifying it READ_ONLY is acceptable (nothing can execute it)."""
        # Invalid in every DB (PG allows DML only as a CTE body); documented
        # behaviour change vs. before T5: now READ_ONLY. Pin it so a change
        # is noticed.
        sql = "WITH d AS (SELECT 1) SELECT * FROM t WHERE x IN (UPDATE t SET a=1)"
        self.assertEqual(self.risk(sql), SqlRisk.READ_ONLY)

    def test_double_paren_cte_body_dml_is_read_only_invalid_sql(self):
        """AS ((DELETE ...)) is a syntax error in every DB (a CTE body is one
        parenthesised statement and DML cannot be a parenthesised subquery), so
        the current READ_ONLY result is harmless. Pinned to notice a change."""
        sql = "WITH d AS ((DELETE FROM t RETURNING *)) SELECT * FROM d"
        self.assertEqual(self.risk(sql), SqlRisk.READ_ONLY)


if __name__ == "__main__":
    unittest.main()
