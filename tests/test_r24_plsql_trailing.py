"""R24-T4 (B1b): text after a PG "AS $$ ... $$" body is not swallowed (AC-23..26).

Pure functions plus _prepare_run_sql on a stub (messagebox patched); no DB.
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
)

_ORDER = app._SQL_RISK_ORDER

PG_FUNC = "CREATE FUNCTION f() RETURNS int AS $$ BEGIN RETURN 1; END; $$ LANGUAGE plpgsql;"
PG_PROC = "CREATE PROCEDURE p() AS $$ BEGIN NULL; END; $$ LANGUAGE plpgsql;"
PG_FUNC_TAG = (
    "CREATE OR REPLACE FUNCTION f(a int) RETURNS int AS $body$ "
    "BEGIN RETURN a + 1; END; $body$ LANGUAGE plpgsql;"
)


def _prepare(sql):
    stub = type("Stub", (), {})()
    stub.results_text = mock.Mock()
    stub._current_table_data_tables = mock.Mock(return_value={})
    with mock.patch.object(app, "messagebox") as mb:
        result = app.DatabaseConnectorGUI._prepare_run_sql(
            stub, [{"name": "J", "query": sql}]
        )
    return result, mb


class Ac23Tests(unittest.TestCase):
    def test_function_then_delete(self):
        sql = PG_FUNC + " DELETE FROM t;"
        self.assertEqual(split_sql_statements(sql), [PG_FUNC[:-1], "DELETE FROM t"])
        a = assess_sql(sql)
        self.assertEqual(a.statement_count, 2)
        self.assertGreaterEqual(_ORDER[a.risk], _ORDER[SqlRisk.DATA_CHANGE])

    def test_spec_literal(self):
        sql = (
            "CREATE FUNCTION f() RETURNS int AS $$ BEGIN RETURN 1; END; $$ "
            "LANGUAGE plpgsql; DELETE FROM t;"
        )
        self.assertEqual(assess_sql(sql).statement_count, 2)

    def test_procedure_and_tag_then_delete(self):
        for head in (PG_PROC, PG_FUNC_TAG):
            with self.subTest(head=head):
                sql = head + "\nDELETE FROM t;"
                self.assertEqual(assess_sql(sql).statement_count, 2)
                self.assertEqual(len(split_sql_statements(sql)), 2)

    def test_two_functions(self):
        sql = PG_FUNC + "\n" + PG_FUNC_TAG
        self.assertEqual(assess_sql(sql).statement_count, 2)

    def test_no_semicolon_after_language_then_trailing(self):
        sql = PG_FUNC[:-1] + "; SELECT 1"
        self.assertEqual(assess_sql(sql).statement_count, 2)

    def test_multiple_as_in_statement(self):
        sql = (
            "CREATE FUNCTION f(a int) RETURNS TABLE (x int) AS $f$ "
            "SELECT a AS x; $f$ LANGUAGE sql; SELECT 1 AS y;"
        )
        parts = split_sql_statements(sql)
        self.assertEqual(len(parts), 2)
        self.assertEqual(parts[1], "SELECT 1 AS y")

    def test_semicolons_inside_body_do_not_split(self):
        sql = "CREATE FUNCTION f() RETURNS void AS $$ BEGIN a; b; c; END; $$ LANGUAGE plpgsql"
        self.assertEqual(split_sql_statements(sql), [sql])


class Ac24Tests(unittest.TestCase):
    def test_flag_default_false(self):
        self.assertIs(app.ALLOW_MULTI_STATEMENT_SQL, False)

    def test_function_delete_rejected(self):
        result, mb = _prepare(PG_FUNC + " DELETE FROM t;")
        self.assertIsNone(result)
        mb.showerror.assert_called_once()
        self.assertIn("more than one SQL statement", mb.showerror.call_args[0][1])

    def test_procedure_select_rejected(self):
        result, mb = _prepare(
            "CREATE PROCEDURE p() AS $$ BEGIN NULL; END; $$ LANGUAGE plpgsql; SELECT 1"
        )
        self.assertIsNone(result)
        mb.showerror.assert_called_once()
        self.assertIn("more than one SQL statement", mb.showerror.call_args[0][1])

    def test_tagged_rejected(self):
        result, mb = _prepare(PG_FUNC_TAG + " SELECT 1;")
        self.assertIsNone(result)
        self.assertIn("more than one SQL statement", mb.showerror.call_args[0][1])


class Ac25Tests(unittest.TestCase):
    ORACLE = [
        "BEGIN NULL; END;",
        "BEGIN NULL; END;\n/",
        "BEGIN NULL; END;\n/\n-- end",
        "BEGIN NULL; END; -- done",
        "CREATE OR REPLACE PROCEDURE p IS BEGIN NULL; END;\n/",
        "DECLARE x NUMBER; BEGIN x := 1; END;",
        "BEGIN :a := $$PLSQL_UNIT; DBMS_OUTPUT.PUT_LINE($$PLSQL_UNIT); END;",
        "BEGIN DBMS_OUTPUT.PUT_LINE($$PLSQL_UNIT); DBMS_OUTPUT.PUT_LINE($$PLSQL_UNIT); END;\n/",
        "CREATE OR REPLACE PROCEDURE p AS BEGIN EXECUTE IMMEDIATE 'select 1 from v$session'; END;\n/",
        "CREATE OR REPLACE FUNCTION f RETURN VARCHAR2 AS BEGIN RETURN $$PLSQL_UNIT; END;",
        "CREATE PROCEDURE p AS BEGIN NULL; END; -- AS $$ trailing",
        "CREATE OR REPLACE TYPE t AS OBJECT (a NUMBER); DELETE FROM x;",
        "CREATE OR REPLACE PACKAGE pk IS PROCEDURE a; END pk;\n/",
    ]
    PG = [
        PG_FUNC,
        PG_FUNC[:-1],
        PG_FUNC + "\n",
        PG_FUNC + " ;;",
        PG_FUNC + " -- trailing comment",
        PG_FUNC + " /* c */",
        PG_FUNC + "\n-- c1\n/* c2 */\n",
        PG_PROC,
        PG_FUNC_TAG,
    ]

    def _one(self, sql):
        self.assertEqual(assess_sql(sql).statement_count, 1, sql)
        self.assertEqual(len(split_sql_statements(sql)), 1, sql)
        result, mb = _prepare(sql)
        self.assertIsInstance(result, list, sql)
        self.assertEqual(len(result), 1, sql)
        mb.showerror.assert_not_called()

    def test_oracle_blocks(self):
        for sql in self.ORACLE:
            with self.subTest(sql=sql):
                self._one(sql)

    def test_pg_single_functions(self):
        for sql in self.PG:
            with self.subTest(sql=sql):
                self._one(sql)

    def test_v_dollar_session(self):
        self._one("SELECT * FROM v$session;")

    def test_mysql_procedure_as_string_alias(self):
        sql = "CREATE PROCEDURE p() BEGIN SELECT 1 AS 'x'; SELECT 2; END"
        self.assertEqual(split_sql_statements(sql), [sql])
        self._one(sql)
        sql2 = "CREATE PROCEDURE p() BEGIN SELECT 1 AS 'x'; SELECT 2 AS 'y'; END;"
        self.assertEqual(len(split_sql_statements(sql2)), 1)


class Ac26Tests(unittest.TestCase):
    def test_slash_separates(self):
        self.assertEqual(
            split_sql_statements("BEGIN NULL; END;\n/\nDELETE FROM t"),
            ["BEGIN NULL; END;", "DELETE FROM t"],
        )

    def test_slash_after_pg_function(self):
        self.assertEqual(
            len(split_sql_statements(PG_FUNC[:-1] + "\n/\nDELETE FROM t")), 2
        )

    def test_oracle_proc_slash_delete(self):
        self.assertEqual(
            split_sql_statements(
                "CREATE OR REPLACE PROCEDURE p IS BEGIN NULL; END;\n/\nDELETE FROM t"
            ),
            ["CREATE OR REPLACE PROCEDURE p IS BEGIN NULL; END;", "DELETE FROM t"],
        )


class StateResetTests(unittest.TestCase):
    def test_body_closed_does_not_leak_to_next_statement(self):
        # after the PG function closes, an Oracle-style block in the next
        # statement must still be kept whole
        sql = PG_FUNC + " BEGIN NULL; END;\n/\nSELECT 1"
        parts = split_sql_statements(sql)
        self.assertEqual(parts[-1], "SELECT 1")
        self.assertEqual(parts[1], "BEGIN NULL; END;")
        self.assertEqual(len(parts), 3)

    def test_plain_select_with_as_and_dollar_string_unaffected(self):
        sql = "SELECT $$a;b$$ AS x; SELECT 2"
        self.assertEqual(len(split_sql_statements(sql)), 2)


if __name__ == "__main__":
    unittest.main()
