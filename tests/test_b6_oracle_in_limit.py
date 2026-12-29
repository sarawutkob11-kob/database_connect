"""B6: an IN list of more than 1,000 values runs on Oracle (ORA-01795).

Black box: the SQL is rendered the way the app does it, goes through
``_prepare_run_sql`` and ``read_sql_dataframe`` / ``_execute_modification``,
and what reaches the fake driver is checked. So it does not matter whether the
list is split while rendering or just before execution.

The fake engine runs the SQL on SQLite :memory: (same rows as Oracle for these
statements) and refuses an IN list of more than 1,000 items like Oracle does.
No Tk window, no real database.
"""

import os
import re
import sqlite3
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import database_connect_gui as app  # noqa: E402

GUI = app.DatabaseConnectorGUI

LIMIT = 1000
ROW_COUNT = 2600
_QUOTED_OR_COMMENT = re.compile(r"'(?:[^']|'')*'|\"[^\"]*\"|--[^\n]*|/\*.*?\*/", re.S)


def codes(first: int, last: int) -> list:
    return [f"A{n:05d}" for n in range(first, last + 1)]


def values_text(values: list) -> str:
    return app.join_sql_values(["'" + v.replace("'", "''") + "'" for v in values])


def in_list_sizes(sql: str) -> list:
    """Number of items of every literal IN (...) list."""
    bare = _QUOTED_OR_COMMENT.sub(lambda m: "v" if m.group()[0] in "'\"" else " ", sql)
    return [
        body.count(",") + 1
        for body in re.findall(r"\bIN\s*\(([^()]*)\)", bare, flags=re.IGNORECASE)
    ]


def new_database() -> sqlite3.Connection:
    """t(acc, grp): ROW_COUNT codes, odd / even groups, and one NULL acc."""
    db = sqlite3.connect(":memory:")
    db.execute("CREATE TABLE t (acc TEXT, grp INTEGER)")
    db.executemany(
        "INSERT INTO t VALUES (?, ?)",
        [(code, n % 2) for n, code in enumerate(codes(1, ROW_COUNT), 1)] + [(None, 0)],
    )
    db.commit()
    return db


class _Dialect:
    def __init__(self, name):
        self.name = name


class _Cursor:
    def __init__(self, engine):
        self.engine = engine
        self.result = None
        self.description = None

    def execute(self, sql):
        self.result = self.engine.run(sql)
        self.description = self.result.description

    def fetchall(self):
        return self.result.fetchall()

    def close(self):
        pass


class _Raw:
    def __init__(self, engine):
        self.engine = engine

    def cursor(self):
        return _Cursor(self.engine)

    def close(self):
        pass


class _Connection:
    def __init__(self, engine):
        self.engine = engine

    def __enter__(self):
        return self

    def __exit__(self, *_exc):
        return False

    def exec_driver_sql(self, sql, execution_options=None):
        return self.engine.run(sql)

    def commit(self):
        self.engine.db.commit()


class FakeEngine:
    def __init__(self, dialect: str, db: sqlite3.Connection):
        self.dialect = _Dialect(dialect)
        self.db = db
        self.sent = []

    def run(self, sql):
        self.sent.append(sql)
        if self.dialect.name == "oracle" and max(in_list_sizes(sql), default=0) > LIMIT:
            raise RuntimeError("ORA-01795: maximum number of expressions in a list is 1000")
        return self.db.execute(sql)

    def raw_connection(self):
        return _Raw(self)

    def connect(self):
        return _Connection(self)


DIALECTS = {
    "Oracle": "oracle",
    "PostgreSQL": "postgresql",
    "MySQL": "mysql",
    "Microsoft SQL Server": "mssql",
}


def bare_gui(db_type: str, tables=None) -> GUI:
    gui = GUI.__new__(GUI)
    gui.sql_template = None
    gui._excel_parameter_values = {}
    gui._excel_parameterized_sql = None
    gui._sql_identifier_db_type = lambda: db_type
    gui._current_table_data_tables = lambda: tables
    gui.results_text = mock.Mock()
    return gui


class _Case(unittest.TestCase):
    def database(self) -> sqlite3.Connection:
        db = new_database()
        self.addCleanup(db.close)
        return db

    def prepared(self, gui: GUI, template: str, values: dict) -> str:
        gui.sql_template = template
        sql = gui._render_sql_template(values) if values else template
        with mock.patch.object(app, "messagebox"):
            prepared = gui._prepare_run_sql([{"name": None, "query": sql}])
        self.assertIsNotNone(prepared)
        return prepared[0]

    def select(self, db_type: str, template: str, values: dict, tables=None):
        """(SQL sent to the driver, sorted rows)."""
        gui = bare_gui(db_type, tables)
        engine = FakeEngine(DIALECTS[db_type], self.database())
        frame = gui.read_sql_dataframe(self.prepared(gui, template, values), engine=engine)
        self.assertEqual(len(engine.sent), 1)
        return engine.sent[0], sorted(map(tuple, frame.values.tolist()), key=repr)

    def expected_rows(self, sql: str) -> list:
        """Rows of the unsplit SQL (SQLite has no list limit)."""
        return sorted(self.database().execute(sql).fetchall(), key=repr)

    def check_oracle(self, template: str, values: dict, unsplit: str, tables=None) -> str:
        sent, rows = self.select("Oracle", template, values, tables)
        self.assertLessEqual(max(in_list_sizes(sent)), LIMIT)
        expected = self.expected_rows(unsplit)
        self.assertTrue(expected, "the case must select something")
        self.assertEqual(rows, expected)
        return sent


def placeholder(values: list) -> dict:
    return {"ACC": ("{ACC}", values_text(values))}


def in_column(values: list, negated: bool = False, column: str = "acc") -> dict:
    key = (GUI.NOT_IN_KEY_PREFIX if negated else GUI.IN_KEY_PREFIX) + column
    return {key: (GUI.IN_COLUMN_PARAMETER, values_text(values))}


class OracleOverLimitTests(_Case):
    """Over the limit: must run on Oracle with the same rows."""

    TEMPLATE = "SELECT acc FROM t WHERE acc IN ({ACC})"

    def unsplit(self, values: list, template: str = TEMPLATE) -> str:
        return template.replace("{ACC}", values_text(values))

    def test_b6_boundary_1001_2000_2001(self):
        for count in (1001, 2000, 2001):
            with self.subTest(count=count):
                values = codes(1, count)
                self.check_oracle(self.TEMPLATE, placeholder(values), self.unsplit(values))

    def test_b6_not_in(self):
        template = "SELECT acc FROM t WHERE acc NOT IN ({ACC})"
        values = codes(1, 1500)
        self.check_oracle(template, placeholder(values), self.unsplit(values, template))

    def test_b6_not_column_in(self):
        template = "SELECT acc FROM t WHERE NOT acc IN ({ACC})"
        values = codes(1, 1500)
        self.check_oracle(template, placeholder(values), self.unsplit(values, template))

    def test_b6_neighbour_conditions_keep_their_meaning(self):
        """A split list joined with OR / AND must not change precedence."""
        values = codes(1, 1500)
        for template in (
            "SELECT acc FROM t WHERE grp = 1 AND acc IN ({ACC})",
            "SELECT acc FROM t WHERE acc IN ({ACC}) AND grp = 1",
            "SELECT acc FROM t WHERE grp = 1 AND acc NOT IN ({ACC})",
            "SELECT acc FROM t WHERE acc NOT IN ({ACC}) OR grp = 1",
            "SELECT acc FROM t x WHERE x.grp = 1 AND x.acc IN ({ACC}) ORDER BY 1",
        ):
            with self.subTest(template=template):
                self.check_oracle(template, placeholder(values), self.unsplit(values, template))

    def test_b6_in_column_choice(self):
        for negated in (False, True):
            word = "NOT IN" if negated else "IN"
            with self.subTest(word=word):
                values = codes(1, 1200)
                self.check_oracle(
                    f"SELECT acc FROM t WHERE acc {word} ('x') AND grp = 1",
                    in_column(values, negated),
                    f"SELECT acc FROM t WHERE acc {word} ({values_text(values)}) AND grp = 1",
                )

    def test_b6_auto_where(self):
        values = codes(1, 1200)
        self.check_oracle(
            "SELECT acc FROM t WHERE grp = 1 OR grp = 0",
            {"WHERE acc": (GUI.AUTO_WHERE_PARAMETER, values_text(values))},
            f"SELECT acc FROM t WHERE acc IN ({values_text(values)})",
        )

    def test_b6_table_variable(self):
        values = codes(1, 1200)
        token = app.table_variable_name("orders", "acc")
        self.check_oracle(
            f"SELECT acc FROM t WHERE acc IN ({token})",
            {},
            f"SELECT acc FROM t WHERE acc IN ({values_text(values)})",
            tables={"orders": {"column_data": {"acc": values}}},
        )

    def test_b6_list_typed_in_the_editor(self):
        sql = f"SELECT acc FROM t WHERE acc IN ({values_text(codes(1, 1200))})"
        self.check_oracle(sql, {}, sql)

    def test_b6_values_with_quotes_commas_and_parentheses(self):
        special = ["O'Brien", "a,b", "x)y", "(z", "-- no", "/* no", "IN (1)"]
        values = codes(1, 996) + special + codes(997, 1500)
        sent = self.check_oracle(self.TEMPLATE, placeholder(values), self.unsplit(values))
        for value in special:
            self.assertIn(values_text([value]), sent)

    def test_b6_delete_and_update_change_the_same_rows(self):
        values = codes(1, 1500)
        for template in (
            "DELETE FROM t WHERE grp = 1 AND acc IN ({ACC})",
            "DELETE FROM t WHERE acc NOT IN ({ACC})",
            "UPDATE t SET grp = 9 WHERE acc IN ({ACC})",
        ):
            with self.subTest(template=template):
                gui = bare_gui("Oracle")
                engine = FakeEngine("oracle", self.database())
                sql = self.prepared(gui, template, placeholder(values))
                count = gui._execute_modification(sql, engine=engine)
                self.assertLessEqual(max(in_list_sizes(engine.sent[0])), LIMIT)
                reference = self.database()
                expected = reference.execute(self.unsplit(values, template)).rowcount
                self.assertEqual(count, expected)
                dump = "SELECT acc, grp FROM t ORDER BY rowid"
                self.assertEqual(
                    engine.db.execute(dump).fetchall(), reference.execute(dump).fetchall()
                )


class OracleWiderContextTests(_Case):
    """QA additions: lists away from a plain WHERE column."""

    VALUES = codes(1, 1500)

    def test_b6_subquery_case_when_join_and_having(self):
        for template in (
            "SELECT acc FROM t WHERE acc IN (SELECT acc FROM t WHERE acc IN ({ACC}) AND grp = 1)",
            "SELECT acc FROM t o WHERE NOT EXISTS "
            "(SELECT 1 FROM t i WHERE i.acc = o.acc AND i.acc NOT IN ({ACC}))",
            "SELECT acc, CASE WHEN acc IN ({ACC}) THEN 1 ELSE 0 END FROM t",
            "SELECT acc, CASE WHEN grp = 1 AND acc NOT IN ({ACC}) THEN 1 END FROM t",
            "SELECT a.acc FROM t a JOIN t b ON a.acc IN ({ACC}) AND b.acc = a.acc",
            "SELECT acc FROM t GROUP BY acc HAVING acc IN ({ACC})",
        ):
            with self.subTest(template=template):
                self.check_oracle(
                    template,
                    placeholder(self.VALUES),
                    template.replace("{ACC}", values_text(self.VALUES)),
                )

    def test_b6_function_and_parenthesised_operand(self):
        for template in (
            "SELECT acc FROM t WHERE upper(acc) IN ({ACC})",
            "SELECT acc FROM t WHERE grp = 0 AND coalesce(acc, 'A00002') NOT IN ({ACC})",
            "SELECT acc FROM t WHERE (acc) IN ({ACC})",
            "SELECT acc FROM t WHERE NOT (acc || '') IN ({ACC}) AND grp = 1",
            "SELECT acc FROM t WHERE(t.acc)IN({ACC})AND grp = 1",
        ):
            with self.subTest(template=template):
                self.check_oracle(
                    template,
                    placeholder(self.VALUES),
                    template.replace("{ACC}", values_text(self.VALUES)),
                )

    def test_b6_long_list_inside_a_long_list_operand(self):
        inner = values_text(codes(1, 1200))
        outer = values_text(["y"] + codes(1, 1100))
        sql = (
            "SELECT acc FROM t WHERE "
            f"(CASE WHEN acc IN ({inner}) THEN 'y' ELSE 'n' END) IN ({outer})"
        )
        self.check_oracle(sql, {}, sql)

    def test_b6_not_in_with_null_still_selects_nothing(self):
        listed = values_text(self.VALUES) + ", NULL"
        for template in (
            "SELECT acc FROM t WHERE acc NOT IN ({ACC})",
            "SELECT acc FROM t WHERE NOT acc IN ({ACC})",
        ):
            with self.subTest(template=template):
                sql = template.replace("{ACC}", listed)
                sent, rows = self.select("Oracle", sql, {})
                self.assertLessEqual(max(in_list_sizes(sent)), LIMIT)
                self.assertEqual(rows, self.expected_rows(sql))
                self.assertEqual(rows, [])

    def test_b6_comments_around_and_inside_the_list(self):
        first, second = values_text(codes(1, 999)), values_text(codes(1000, 1500))
        sql = (
            "SELECT acc FROM t WHERE grp = 1 AND acc /* a */ NOT /* b */ IN ( -- c (\n"
            f"{first}, -- d, IN (\n/* e) */ {second} -- f\n) -- g\nOR acc = 'A00001'"
        )
        self.check_oracle(sql, {}, sql)


class SplitDifferentialTests(_Case):
    """Small limit: the rewritten SQL must give the rows of the original,
    including three-valued logic with NULL."""

    def test_b6_split_keeps_rows(self):
        db = sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        db.execute("CREATE TABLE t (a TEXT, n INTEGER)")
        db.executemany(
            "INSERT INTO t VALUES (?, ?)",
            [(a, n) for a in ("a", "b", "c", None) for n in (1, 2, 3, None)],
        )
        conditions = (
            "a {op} ({v})",
            "NOT a {op} ({v})",
            "NOT (a {op} ({v}))",
            "n = 1 OR a {op} ({v}) AND n = 2",
            "a {op} ({v}) OR n = 3",
            "lower(a) {op} ({v}) AND n = 1",
            "CASE WHEN a {op} ({v}) THEN 1 ELSE 0 END = 0",
            "EXISTS (SELECT 1 FROM t u WHERE u.n = t.n AND u.a {op} ({v}))",
        )
        for values in ("'a', 'b', 'zz'", "'zz', 'q', 'a'", "'a', 'q', NULL", "NULL, 'q', 'r'"):
            for op in ("IN", "NOT IN"):
                for condition in conditions:
                    sql = "SELECT rowid FROM t WHERE " + condition.format(op=op, v=values)
                    with self.subTest(sql=sql):
                        split = app.split_long_in_lists(sql, limit=2)
                        self.assertNotEqual(split, sql)
                        self.assertEqual(
                            db.execute(split).fetchall(), db.execute(sql).fetchall()
                        )


class KeptAsWrittenTests(unittest.TestCase):
    """Where the meaning of a split is not certain the text is not touched."""

    LIST = ", ".join(str(n) for n in range(1500))

    def assert_kept(self, template: str) -> None:
        engine = FakeEngine("oracle", None)
        sql = template.format(v=self.LIST)
        self.assertEqual(app.fit_sql_to_engine(sql, engine), sql)

    def test_b6_operand_not_certain(self):
        for template in (
            "SELECT 1 FROM t WHERE a || b IN ({v})",
            "SELECT 1 FROM t WHERE n + 1 IN ({v})",
            "SELECT 1 FROM t WHERE n - 1 NOT IN ({v})",
            "SELECT 1 FROM t WHERE -n IN ({v})",
            "SELECT 1 FROM t WHERE :x IN ({v})",
            "SELECT 1 FROM t WHERE CASE WHEN n = 1 THEN 2 END IN ({v})",
            "SELECT * FROM t PIVOT (SUM(v) FOR k IN ({v}))",
            "SELECT * FROM t PIVOT (SUM(v) FOR (k) IN ({v}))",
        ):
            with self.subTest(template=template):
                self.assert_kept(template)

    def test_b6_values_that_are_not_literals(self):
        for item in ("b", '"b"', ":b", "SYSDATE", "f(1)", "1 + 1", "'a' || 'b'", "(1, 2)"):
            with self.subTest(item=item):
                self.assert_kept("SELECT 1 FROM t WHERE a IN ({v}, " + item + ")")

    def test_b6_list_inside_q_quote_or_comment(self):
        for template in (
            "SELECT q'[it's x IN ({v})]' FROM t",
            "SELECT nq'!x) ' IN ({v})!' FROM t",
            "SELECT 1 FROM t -- WHERE a IN ({v})",
            "SELECT 1 FROM t /* WHERE a IN ({v}) */",
        ):
            with self.subTest(template=template):
                self.assert_kept(template)


class UnchangedSqlTests(_Case):
    """Holds before and after B6: the SQL text stays exactly as today."""

    def test_b6_oracle_up_to_1000_is_unchanged(self):
        for count in (1, 999, 1000):
            for word in ("IN", "NOT IN"):
                with self.subTest(count=count, word=word):
                    values = codes(1, count)
                    template = f"SELECT acc FROM t WHERE acc {word} ({{ACC}})"
                    sent, _rows = self.select("Oracle", template, placeholder(values))
                    self.assertEqual(sent, template.replace("{ACC}", values_text(values)))

    def test_b6_other_databases_over_1000_are_unchanged(self):
        values = codes(1, 1500)
        for db_type in ("PostgreSQL", "MySQL", "Microsoft SQL Server"):
            for word in ("IN", "NOT IN"):
                with self.subTest(db_type=db_type, word=word):
                    template = f"SELECT acc FROM t WHERE acc {word} ({{ACC}})"
                    sent, _rows = self.select(db_type, template, placeholder(values))
                    self.assertEqual(sent, template.replace("{ACC}", values_text(values)))

    def test_b6_oracle_two_short_lists_are_unchanged(self):
        """The limit is per list, not per statement."""
        first, second = values_text(codes(1, 800)), values_text(codes(801, 1600))
        sql = f"SELECT acc FROM t WHERE acc IN ({first}) OR acc IN ({second})"
        sent, _rows = self.select("Oracle", sql, {})
        self.assertEqual(sent, sql)

    def test_b6_oracle_in_text_inside_a_string_is_unchanged(self):
        inner = ", ".join(["1"] * 1500)
        sql = f"SELECT 'x IN ({inner})' AS note FROM t WHERE acc = 'A00001'"
        sent, _rows = self.select("Oracle", sql, {})
        self.assertEqual(sent, sql)


if __name__ == "__main__":
    unittest.main()
