"""R24-T5: strip_sql_terminator drops terminator + trailing comment (AC-8..13).

No real database: stub engines record the SQL sent to the driver.
"""

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import database_connect_gui as app  # noqa: E402
from database_connect_gui import strip_sql_terminator as strip  # noqa: E402

GUI = app.DatabaseConnectorGUI


class _Cursor:
    description = None

    def __init__(self, log):
        self.log = log

    def execute(self, sql):
        self.log.append(sql)

    def fetchall(self):
        return []

    def close(self):
        pass


class _Raw:
    def __init__(self, log):
        self.log = log

    def cursor(self):
        return _Cursor(self.log)

    def close(self):
        pass


class _Dialect:
    name = "postgresql"


class _Result:
    rowcount = 1


class _Conn:
    def __init__(self, log):
        self.log = log

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def exec_driver_sql(self, sql, execution_options=None):
        self.log.append(sql)
        return _Result()

    def commit(self):
        pass


class _Engine:
    dialect = _Dialect()

    def __init__(self):
        self.log = []

    def raw_connection(self):
        return _Raw(self.log)

    def connect(self):
        return _Conn(self.log)


class StripTerminatorTests(unittest.TestCase):
    def test_ac8_delete_semicolon_comment(self):
        self.assertEqual(
            strip("DELETE FROM t WHERE id = 1; -- ticket 123"),
            "DELETE FROM t WHERE id = 1",
        )

    def test_ac9_cases(self):
        self.assertEqual(strip("UPDATE t SET a = 1;\n/* done */"), "UPDATE t SET a = 1")
        self.assertEqual(strip("UPDATE t SET a = 1\n/\n-- end"), "UPDATE t SET a = 1")
        self.assertEqual(strip("SELECT * FROM t; -- note"), "SELECT * FROM t")

    def test_ac10_no_trailing_comment_unchanged(self):
        self.assertEqual(strip("UPDATE t SET a = 1;"), "UPDATE t SET a = 1")
        self.assertEqual(strip("UPDATE t SET a = 1\n/"), "UPDATE t SET a = 1")
        self.assertEqual(strip("SELECT 1;;"), "SELECT 1")
        self.assertEqual(strip("SELECT 1 /* x */"), "SELECT 1 /* x */")

    def test_ac11_plsql_keeps_end(self):
        r = strip("BEGIN NULL; END; -- done")
        self.assertIn("END;", r)
        self.assertTrue(r.startswith("BEGIN NULL; END;"))
        r = strip("BEGIN NULL; END;\n/\n-- end")
        self.assertEqual(r, "BEGIN NULL; END;")
        self.assertNotIn("\n/", r)

    def test_ac11_plsql_slash_then_other_statement_unchanged(self):
        text = "BEGIN NULL; END;\n/\nSELECT 1 FROM dual"
        self.assertEqual(strip(text), text)

    def test_ac13_semicolon_in_string_or_comment(self):
        self.assertEqual(strip("SELECT ';' FROM t; -- x"), "SELECT ';' FROM t")
        self.assertEqual(strip("SELECT 'a;' FROM t -- x;"), "SELECT 'a;' FROM t -- x")
        self.assertEqual(strip("SELECT 1 /* ; */"), "SELECT 1 /* ; */")
        self.assertEqual(strip("SELECT 1 FROM t; -- a; b / c"), "SELECT 1 FROM t")
        self.assertEqual(strip("SELECT 'a/' FROM t;"), "SELECT 'a/' FROM t")

    def test_leading_semicolon_old_path(self):
        self.assertEqual(strip(";SELECT 1"), ";SELECT 1")

    def test_multi_statement_unchanged(self):
        self.assertEqual(strip("SELECT 1; SELECT 2"), "SELECT 1; SELECT 2")

    def test_empty_and_none(self):
        self.assertEqual(strip(""), "")
        self.assertEqual(strip(None), "")
        self.assertEqual(strip("   \n "), "")

    def test_fast_path_edges(self):
        # No ';', '/', '--': returned as is (also unterminated literals)
        self.assertEqual(strip("  SELECT 'a b  "), "SELECT 'a b")
        self.assertEqual(strip("SELECT $$ x $$ FROM t"), "SELECT $$ x $$ FROM t")
        # Terminator-like text that is not at the end must still be scanned
        self.assertEqual(strip("SELECT 'a;--/' FROM t;"), "SELECT 'a;--/' FROM t")
        self.assertEqual(strip("SELECT q'[;]' FROM t;"), "SELECT q'[;]' FROM t")
        self.assertEqual(strip("SELECT 1 FROM t -- x"), "SELECT 1 FROM t -- x")
        self.assertEqual(strip("SELECT 1\x1e"), "SELECT 1")

    def test_many_statements_unchanged(self):
        text = "".join(f"INSERT INTO t VALUES ({i});\n" for i in range(50)).strip()
        self.assertEqual(strip(text), text[:-1])  # only the last ';' goes

    def test_pg_function_loses_trailing_semicolon(self):
        sql = "CREATE FUNCTION f() RETURNS int AS $$ BEGIN RETURN 1; END; $$ LANGUAGE plpgsql;"
        self.assertEqual(strip(sql), sql[:-1])


class DriverPathTests(unittest.TestCase):
    CASES = [
        ("SELECT * FROM t; -- note", "SELECT * FROM t"),
        ("DELETE FROM t WHERE id = 1; -- ticket 123", "DELETE FROM t WHERE id = 1"),
        ("UPDATE t SET a = 1\n/\n-- end", "UPDATE t SET a = 1"),
        ("SELECT * FROM t;", "SELECT * FROM t"),
        ("SELECT * FROM t", "SELECT * FROM t"),
        ("SELECT ';' FROM t; -- x", "SELECT ';' FROM t"),
    ]

    def test_ac12_read_sql_dataframe(self):
        for sql, expected in self.CASES:
            eng = _Engine()
            GUI.read_sql_dataframe(object(), sql, engine=eng)
            self.assertEqual(eng.log, [expected], sql)

    def test_ac12_execute_modification(self):
        for sql, expected in self.CASES:
            eng = _Engine()
            GUI._execute_modification(object(), sql, engine=eng)
            self.assertEqual(eng.log, [expected], sql)

    def test_ac12_both_paths_match_strip(self):
        for sql in [c[0] for c in self.CASES] + [
            "BEGIN NULL; END;\n/\n-- end",
            "BEGIN NULL; END; -- done",
            "CREATE FUNCTION f() RETURNS int AS $$ BEGIN RETURN 1; END; $$ LANGUAGE plpgsql;",
            "SELECT 1; SELECT 2",
        ]:
            e1, e2 = _Engine(), _Engine()
            GUI.read_sql_dataframe(object(), sql, engine=e1)
            GUI._execute_modification(object(), sql, engine=e2)
            self.assertEqual(e1.log, [strip(sql)], sql)
            self.assertEqual(e2.log, [strip(sql)], sql)


if __name__ == "__main__":
    unittest.main()
