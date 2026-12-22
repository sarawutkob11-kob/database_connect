"""R24-T1: golden outputs captured from the pre-fix code (Round 24).

Expected values are hardcoded (recorded by running the unmodified functions);
they must stay green after every R24 task.
Tuple layout: (sql, split_sql_statements, strip_sql_terminator,
assess_sql.statement_count, assess_sql.risk.name).
Covers AC-6, AC-7, AC-10, AC-25 (Oracle side), AC-26 and risky cases
($$PLSQL_UNIT, v$session, MySQL procedure with AS 'x').
"""

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from database_connect_gui import (  # noqa: E402
    assess_sql,
    split_sql_statements,
    strip_sql_terminator,
)

CASES = [
    (
        "CREATE OR REPLACE TYPE t AS OBJECT (a NUMBER); DELETE FROM x;",
        ["CREATE OR REPLACE TYPE t AS OBJECT (a NUMBER); DELETE FROM x;"],
        "CREATE OR REPLACE TYPE t AS OBJECT (a NUMBER); DELETE FROM x;",
        1,
        "SCHEMA_CHANGE",
    ),
    (
        "CREATE OR REPLACE EDITIONABLE TYPE sch.t AS OBJECT (a NUMBER);",
        ["CREATE OR REPLACE EDITIONABLE TYPE sch.t AS OBJECT (a NUMBER);"],
        "CREATE OR REPLACE EDITIONABLE TYPE sch.t AS OBJECT (a NUMBER);",
        1,
        "SCHEMA_CHANGE",
    ),
    (
        "CREATE TYPE BODY t AS MEMBER FUNCTION f RETURN NUMBER IS BEGIN RETURN 1; END; END;",
        ["CREATE TYPE BODY t AS MEMBER FUNCTION f RETURN NUMBER IS BEGIN RETURN 1; END; END;"],
        "CREATE TYPE BODY t AS MEMBER FUNCTION f RETURN NUMBER IS BEGIN RETURN 1; END; END;",
        1,
        "SCHEMA_CHANGE",
    ),
    (
        "CREATE TYPE t UNDER p (b NUMBER);",
        ["CREATE TYPE t UNDER p (b NUMBER);"],
        "CREATE TYPE t UNDER p (b NUMBER);",
        1,
        "SCHEMA_CHANGE",
    ),
    (
        "CREATE PROCEDURE p IS BEGIN NULL; END;",
        ["CREATE PROCEDURE p IS BEGIN NULL; END;"],
        "CREATE PROCEDURE p IS BEGIN NULL; END;",
        1,
        "SCHEMA_CHANGE",
    ),
    (
        "CREATE OR REPLACE PROCEDURE p IS BEGIN NULL; END;\n/",
        ["CREATE OR REPLACE PROCEDURE p IS BEGIN NULL; END;"],
        "CREATE OR REPLACE PROCEDURE p IS BEGIN NULL; END;",
        1,
        "SCHEMA_CHANGE",
    ),
    (
        "CREATE OR REPLACE PROCEDURE p IS BEGIN NULL; END;\n/\nDELETE FROM t",
        ["CREATE OR REPLACE PROCEDURE p IS BEGIN NULL; END;", "DELETE FROM t"],
        "CREATE OR REPLACE PROCEDURE p IS BEGIN NULL; END;\n/\nDELETE FROM t",
        2,
        "SCHEMA_CHANGE",
    ),
    (
        "CREATE FUNCTION f RETURN NUMBER IS BEGIN RETURN 1; END;",
        ["CREATE FUNCTION f RETURN NUMBER IS BEGIN RETURN 1; END;"],
        "CREATE FUNCTION f RETURN NUMBER IS BEGIN RETURN 1; END;",
        1,
        "SCHEMA_CHANGE",
    ),
    (
        "CREATE OR REPLACE FUNCTION f RETURN NUMBER IS BEGIN RETURN 1; END;\n/",
        ["CREATE OR REPLACE FUNCTION f RETURN NUMBER IS BEGIN RETURN 1; END;"],
        "CREATE OR REPLACE FUNCTION f RETURN NUMBER IS BEGIN RETURN 1; END;",
        1,
        "SCHEMA_CHANGE",
    ),
    (
        "CREATE OR REPLACE PACKAGE pk IS PROCEDURE a; END pk;",
        ["CREATE OR REPLACE PACKAGE pk IS PROCEDURE a; END pk;"],
        "CREATE OR REPLACE PACKAGE pk IS PROCEDURE a; END pk;",
        1,
        "SCHEMA_CHANGE",
    ),
    (
        "CREATE OR REPLACE PACKAGE pk IS PROCEDURE a; END pk;\n/\nSELECT 1 FROM dual",
        ["CREATE OR REPLACE PACKAGE pk IS PROCEDURE a; END pk;", "SELECT 1 FROM dual"],
        "CREATE OR REPLACE PACKAGE pk IS PROCEDURE a; END pk;\n/\nSELECT 1 FROM dual",
        2,
        "SCHEMA_CHANGE",
    ),
    (
        "CREATE OR REPLACE PACKAGE BODY pk IS PROCEDURE a IS BEGIN NULL; END; END pk;\n/",
        ["CREATE OR REPLACE PACKAGE BODY pk IS PROCEDURE a IS BEGIN NULL; END; END pk;"],
        "CREATE OR REPLACE PACKAGE BODY pk IS PROCEDURE a IS BEGIN NULL; END; END pk;",
        1,
        "SCHEMA_CHANGE",
    ),
    (
        "CREATE OR REPLACE TRIGGER tg BEFORE INSERT ON t FOR EACH ROW BEGIN NULL; END;",
        ["CREATE OR REPLACE TRIGGER tg BEFORE INSERT ON t FOR EACH ROW BEGIN NULL; END;"],
        "CREATE OR REPLACE TRIGGER tg BEFORE INSERT ON t FOR EACH ROW BEGIN NULL; END;",
        1,
        "SCHEMA_CHANGE",
    ),
    (
        "CREATE OR REPLACE TRIGGER tg BEFORE INSERT ON t FOR EACH ROW BEGIN NULL; END;\n"
        "/\n"
        "UPDATE t SET a = 1",
        [
            "CREATE OR REPLACE TRIGGER tg BEFORE INSERT ON t FOR EACH ROW BEGIN NULL; END;",
            "UPDATE t SET a = 1",
        ],
        "CREATE OR REPLACE TRIGGER tg BEFORE INSERT ON t FOR EACH ROW BEGIN NULL; END;\n"
        "/\n"
        "UPDATE t SET a = 1",
        2,
        "SCHEMA_CHANGE",
    ),
    ("UPDATE t SET a = 1;", ["UPDATE t SET a = 1"], "UPDATE t SET a = 1", 1, "DATA_CHANGE"),
    ("UPDATE t SET a = 1\n/", ["UPDATE t SET a = 1"], "UPDATE t SET a = 1", 1, "DATA_CHANGE"),
    ("SELECT 1;;", ["SELECT 1"], "SELECT 1", 1, "READ_ONLY"),
    ("SELECT 1 /* x */", ["SELECT 1 /* x */"], "SELECT 1 /* x */", 1, "READ_ONLY"),
    ("BEGIN NULL; END;", ["BEGIN NULL; END;"], "BEGIN NULL; END;", 1, "UNKNOWN"),
    ("BEGIN NULL; END;\n/", ["BEGIN NULL; END;"], "BEGIN NULL; END;", 1, "UNKNOWN"),
    (
        "DECLARE x NUMBER; BEGIN x := 1; END;",
        ["DECLARE x NUMBER; BEGIN x := 1; END;"],
        "DECLARE x NUMBER; BEGIN x := 1; END;",
        1,
        "UNKNOWN",
    ),
    (
        "BEGIN NULL; END;\n/\nDELETE FROM t",
        ["BEGIN NULL; END;", "DELETE FROM t"],
        "BEGIN NULL; END;\n/\nDELETE FROM t",
        2,
        "UNKNOWN",
    ),
    (
        "BEGIN :a := $$PLSQL_UNIT; DBMS_OUTPUT.PUT_LINE($$PLSQL_UNIT); END;",
        ["BEGIN :a := $$PLSQL_UNIT; DBMS_OUTPUT.PUT_LINE($$PLSQL_UNIT); END;"],
        "BEGIN :a := $$PLSQL_UNIT; DBMS_OUTPUT.PUT_LINE($$PLSQL_UNIT); END;",
        1,
        "UNKNOWN",
    ),
    (
        "BEGIN DBMS_OUTPUT.PUT_LINE($$PLSQL_UNIT); DBMS_OUTPUT.PUT_LINE($$PLSQL_UNIT); END;\n/",
        ["BEGIN DBMS_OUTPUT.PUT_LINE($$PLSQL_UNIT); DBMS_OUTPUT.PUT_LINE($$PLSQL_UNIT); END;"],
        "BEGIN DBMS_OUTPUT.PUT_LINE($$PLSQL_UNIT); DBMS_OUTPUT.PUT_LINE($$PLSQL_UNIT); END;",
        1,
        "UNKNOWN",
    ),
    (
        "SELECT * FROM v$session;",
        ["SELECT * FROM v$session"],
        "SELECT * FROM v$session",
        1,
        "READ_ONLY",
    ),
    (
        "CREATE PROCEDURE p() BEGIN SELECT 1 AS 'x'; SELECT 2; END",
        ["CREATE PROCEDURE p() BEGIN SELECT 1 AS 'x'; SELECT 2; END"],
        "CREATE PROCEDURE p() BEGIN SELECT 1 AS 'x'; SELECT 2; END",
        1,
        "SCHEMA_CHANGE",
    ),
]


class GoldenTests(unittest.TestCase):
    def test_golden_cases(self):
        self.assertEqual(len(CASES), 26)
        for sql, split, strip, count, risk in CASES:
            with self.subTest(sql=sql):
                self.assertEqual(split_sql_statements(sql), split)
                self.assertEqual(strip_sql_terminator(sql), strip)
                a = assess_sql(sql)
                self.assertEqual(a.statement_count, count)
                self.assertEqual(a.risk.name, risk)


if __name__ == "__main__":
    unittest.main()
