"""X5 / X4 characterization of the Load Excel and Reset Parameter dialogs.

Locks what the user gets (SQL text, tracked values, lists shown) before
X5 (a line break every 100 values in generated IN lists of MORE than 100 values)
and X4 (a small pool of reused checkboxes) are made:

* up to 100 values: the SQL is compared character by character;
* more than 100 values: compared without regard to white space between values
  (all there, in order, none twice), so it holds before and after X5.

Real Tk with a withdrawn root. The dialogs are mapped off screen, fully
transparent and without a frame: they get a real size and real events (a reused
row pool needs both) without asking for the focus. No clipboard. Excel files are
temporary, the database is SQLite :memory:.

Value ticks go through the row checkbox found BY ITS TEXT; if it is not on a
row now, the panel's own search box is used to bring it up. Nothing depends on
one Checkbutton per value.
"""

import faulthandler
import os
import sqlite3
import sys
import tempfile
import time
import tkinter as tk
import unittest
from tkinter import ttk
from typing import Iterable, List, Optional
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import openpyxl  # noqa: E402

import database_connect_gui as app  # noqa: E402

GUI = app.DatabaseConnectorGUI

SELECT_ALL = "☑  Select All"
CLEAR = "ล้างที่เลือก"
CANCEL = "ยกเลิก"
LOAD_CONFIRM = "✓  Confirm · ใส่ค่าใน SQL"
RESET_CONFIRM = "↩  Confirm · Reset ค่าที่เลือก"
RESET_ALL = "Reset All Parameters"
NO_MATCH = "No matching values"
AUTO_WHERE = "Auto WHERE (Excel column)"

EXACT_COUNTS = (1, 2, 99, 100)
LONG_COUNTS = (101, 200, 201, 250)


def codes(count: int, prefix: str = "A") -> List[str]:
    """Fixed width, so no code is a part of another one."""
    return [f"{prefix}{n:04d}" for n in range(1, count + 1)]


def literals(values: Iterable[str]) -> List[str]:
    return ["'" + value.replace("'", "''") + "'" for value in values]


def one_line(values: Iterable[str]) -> str:
    """Today's text of a list; also the text after X5 up to 100 values."""
    return ", ".join(literals(values))


def walk(widget) -> list:
    found = []
    for child in widget.winfo_children():
        found.append(child)
        found.extend(walk(child))
    return found


def bare_gui() -> GUI:
    """The real class without __init__ (no main window, no profile files)."""
    gui = GUI.__new__(GUI)
    gui.sql_template = None
    gui._excel_parameter_values = {}
    gui._excel_parameterized_sql = None
    gui._sql_identifier_db_type = lambda: "Oracle"
    return gui


def render(template: str, values: dict) -> str:
    gui = bare_gui()
    gui.sql_template = template
    return gui._render_sql_template(values)


class ListAssertions(unittest.TestCase):
    def assert_values(self, sql_values: str, expected: List[str]) -> None:
        """The value list holds exactly `expected` literals, white space ignored."""
        self.assertEqual(GUI._split_sql_values(sql_values), expected)
        self.assertEqual("".join(sql_values.split()), ",".join(expected))

    def assert_single_list(self, sql: str, head: str, expected: List[str], tail: str) -> None:
        """sql == head + one value list + tail, and the app finds that list again."""
        self.assertTrue(sql.startswith(head), sql[:80])
        self.assertTrue(sql.endswith(tail), sql[-80:])
        self.assert_values(sql[len(head) : len(sql) - len(tail)], expected)
        found = GUI._detect_sql_in_lists_ex(sql)
        self.assertEqual([item["tokens"] for item in found], [expected])


# ---------------------------------------------------------------- X5: SQL text
class GeneratedListTextTests(ListAssertions):
    def test_x5_excel_values_up_to_100_exact(self):
        for count in EXACT_COUNTS:
            with self.subTest(count=count):
                values = codes(count)
                self.assertEqual(bare_gui()._format_excel_sql_values(values), one_line(values))

    def test_x5_excel_values_over_100_complete(self):
        for count in LONG_COUNTS:
            with self.subTest(count=count):
                values = codes(count)
                self.assert_values(bare_gui()._format_excel_sql_values(values), literals(values))

    def test_x5_blank_cells_do_not_count_towards_the_100(self):
        values = codes(100)
        with_blanks = values[:50] + [None, float("nan")] + values[50:]
        self.assertEqual(bare_gui()._format_excel_sql_values(with_blanks), one_line(values))

    def test_x5_numbers_up_to_100_exact(self):
        self.assertEqual(
            bare_gui()._format_excel_sql_values(list(range(1, 101))),
            ", ".join(str(n) for n in range(1, 101)),
        )
        self.assertEqual(bare_gui()._format_excel_sql_values([7.0, -2, 1.5]), "7, -2, 1.5")

    def test_x5_table_data_values_up_to_100_exact(self):
        """{TABLE_...} lists come from format_sql_value_list, not from the dialogs."""
        for count in EXACT_COUNTS:
            with self.subTest(count=count):
                values = codes(count)
                self.assertEqual(app.format_sql_value_list(values), one_line(values))

    def test_x5_table_data_values_over_100_complete(self):
        values = codes(250)
        self.assert_values(app.format_sql_value_list(values), literals(values))

    def test_x5_special_values_survive_a_long_list(self):
        special = ["O'Brien", "a,b", "x)y", "(z", "-- no", "/* no */", "two  spaces", "ไทย"]
        values = codes(97) + special + codes(97, "B")  # special ones straddle the 100th
        sql_values = bare_gui()._format_excel_sql_values(values)
        self.assertEqual(GUI._split_sql_values(sql_values), literals(values))
        sql = f"SELECT * FROM t WHERE acc IN ({sql_values}) ORDER BY 1"
        (item,) = GUI._detect_sql_in_lists_ex(sql)
        self.assertEqual(item["tokens"], literals(values))

    def test_x5_long_list_is_one_list_without_a_1000_split(self):
        """The app does not split at Oracle's 1,000 values: one IN list, no OR."""
        values = codes(1001)
        sql = render(
            "SELECT * FROM t WHERE acc IN ('x')",
            {
                "IN acc": (GUI.IN_COLUMN_PARAMETER, bare_gui()._format_excel_sql_values(values)),
            },
        )
        self.assert_single_list(sql, "SELECT * FROM t WHERE acc IN (", literals(values), ")")


class RenderedSqlTests(ListAssertions):
    """Each way a generated list gets into the SQL."""

    def cases(self, sql_values: str) -> list:
        in_column = GUI.IN_COLUMN_PARAMETER
        return [
            ("T {ACC} E", {"ACC": ("{ACC}", sql_values)}, "T ", " E"),
            ("x IN (:ACC) E", {"ACC": (":ACC", sql_values)}, "x IN (", ") E"),
            ("x IN (':ACC') E", {"ACC": (":ACC", sql_values)}, "x IN (", ") E"),
            (
                "SELECT * FROM t WHERE a IN (1,\n 2) AND b=1",
                {"IN a": (in_column, sql_values)},
                "SELECT * FROM t WHERE a IN (",
                ") AND b=1",
            ),
            (
                "SELECT * FROM t WHERE a NOT IN (1) AND b=1",
                {"NOT IN a": (in_column, sql_values)},
                "SELECT * FROM t WHERE a NOT IN (",
                ") AND b=1",
            ),
            (
                "SELECT * FROM t WHERE f(a) IN (1, 2)",
                {"__FIRST_IN_LIST__": ("First IN (...) list", sql_values)},
                "SELECT * FROM t WHERE f(a) IN (",
                ")",
            ),
            (
                "SELECT * FROM t ORDER BY 1",
                {"WHERE a": (GUI.AUTO_WHERE_PARAMETER, sql_values)},
                "SELECT * FROM t\nWHERE a IN (",
                ") ORDER BY 1",
            ),
        ]

    def test_x5_up_to_100_exact(self):
        for count in EXACT_COUNTS:
            text = one_line(codes(count))
            for template, values, head, tail in self.cases(text):
                with self.subTest(count=count, template=template):
                    self.assertEqual(render(template, values), head + text + tail)

    def test_x5_over_100_complete(self):
        expected = literals(codes(250))
        text = bare_gui()._format_excel_sql_values(codes(250))
        for template, values, head, tail in self.cases(text):
            with self.subTest(template=template):
                sql = render(template, values)
                self.assertTrue(sql.startswith(head) and sql.endswith(tail), sql[:80])
                self.assert_values(sql[len(head) : len(sql) - len(tail)], expected)

    def test_x5_placeholder_in_a_line_comment_stays_in_the_comment(self):
        """A template may also name the placeholder in a `--` comment. The list put
        there must not run on to a new line, where it would become live SQL."""
        db = sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        db.execute("CREATE TABLE t (acc TEXT)")
        db.executemany("INSERT INTO t VALUES (?)", [(code,) for code in codes(300)])
        for count in (100, 250):
            with self.subTest(count=count):
                sql_values = bare_gui()._format_excel_sql_values(codes(count))
                sql = render(
                    "SELECT COUNT(*) FROM t -- was IN ({ACC})\nWHERE acc IN ({ACC})",
                    {"ACC": ("{ACC}", sql_values)},
                )
                self.assertEqual(db.execute(sql).fetchone()[0], count)


class LineBreakPlacementTests(ListAssertions):
    """X5: a list of more than 100 values starts new lines only where that cannot
    change the SQL."""

    def setUp(self):
        self.tokens = literals(codes(250))
        self.text = bare_gui()._format_excel_sql_values(codes(250))
        self.flat = ", ".join(self.tokens)

    def placed(self, template: str, parameter: str = "{ACC}") -> str:
        return render(template, {"ACC": (parameter, self.text)})

    def test_x5_new_lines_every_100_values(self):
        self.assertEqual(
            [len(GUI._split_sql_values(line.rstrip(","))) for line in self.text.split("\n")],
            [100, 100, 50],
        )

    def test_x5_code_positions_wrap(self):
        for template in (
            "x IN ({ACC})",
            "x IN ('{ACC}')",
            "x -- note\nIN ({ACC})",
            "/* note */ x IN ({ACC})",
            "a='--'\nAND b IN ({ACC})",
            "a='#'\nAND b IN ({ACC})",
        ):
            with self.subTest(template=template):
                sql = self.placed(template)
                self.assertIn(self.text, sql)
                self.assertNotIn(self.flat, sql)

    def test_x5_comment_string_and_quoted_identifier_stay_on_one_line(self):
        for template in (
            "x -- IN ({ACC})",
            "x -- IN ('{ACC}')",
            "/* IN ({ACC}) */",
            "x # IN ({ACC})",
            "SELECT 'ids {ACC}'",
            "SELECT '{ACC} x'",
            "SELECT 'it''s -- {ACC}'",
            "a='--' AND b IN ({ACC})",  # "--" earlier on the line: one line, to be safe
            'SELECT "c {ACC}"',
            "SELECT `c {ACC}`",
            "SELECT [c {ACC}]",
            "q'[ {ACC} ]'",
            "$$ x {ACC} $$",
        ):
            with self.subTest(template=template):
                sql = self.placed(template)
                self.assertIn(self.flat, sql)
                self.assertNotIn("\n", sql)

    def test_x5_only_the_live_copy_wraps(self):
        self.assertEqual(
            self.placed("-- was {ACC}\nIN ({ACC})"),
            f"-- was {self.flat}\nIN ({self.text})",
        )

    def test_x5_mysql_hash_comment_list_stays_on_its_line(self):
        self.assertEqual(
            GUI._replace_column_in_list("x # WHERE a IN (1)", "a", self.text),
            f"x # WHERE a IN ({self.flat})",
        )
        source = f"SELECT 1 # WHERE a IN ({self.flat})"
        result = GUI._reset_sql_in_lists(
            source, GUI._detect_sql_in_lists(source), {0: {self.tokens[0]}}
        )
        self.assertNotIn("\n", result)

    def test_x5_line_comment_after_mysql_only_syntax_stays_on_one_line(self):
        """_scan_sql does not know the MySQL "#" comment or backslash escape, so an
        apostrophe there shifts its idea of where the `--` comment starts."""
        for template in (
            "# don't remove\n-- user's list: {ACC}\nSELECT 1",
            "SELECT 'a\\'' AS x -- user's list: {ACC}\nFROM t",
        ):
            with self.subTest(template=template):
                self.assertNotIn(",\n", self.placed(template))

    def test_x5_line_comment_after_other_quote_readings_stays_on_one_line(self):
        for template in (
            "SELECT 'a\\'b' AS x -- {ACC}",
            "SELECT E'a\\'b' AS x -- {ACC}",
            "SELECT ARRAY[']'] AS x -- {ACC}",
        ):
            with self.subTest(template=template):
                self.assertNotIn(",\n", self.placed(template))

    def test_x5_double_quoted_text_with_apostrophe_does_not_join_values(self):
        text = app.join_sql_values(['"O\'x"'] + self.tokens)
        self.assertEqual(app.fit_sql_values("-- ", 3, text), ", ".join(['"O\'x"'] + self.tokens))

    def test_x5_split_and_assess_are_the_same_with_or_without_the_line_breaks(self):
        """Values holding a new line, quote, `--`, `;` or a lone `/` included."""
        special = ["O'Brien", "a\nb", "a,\nb", "\n/\n", "/", "-- x", "a;b", ";\n", "/* n", "ไทย"]
        values = codes(95) + special + codes(95, "B")
        text = bare_gui()._format_excel_sql_values(values)
        flat = ", ".join(literals(values))
        self.assertNotEqual(text, flat)
        for template in (
            "SELECT * FROM t WHERE a IN ({ACC});\nSELECT 2",
            "DELETE FROM t WHERE a IN ({ACC})\n/\nSELECT 1 FROM dual",
            "BEGIN\n  DELETE FROM t WHERE a IN ({ACC});\nEND;\n/",
        ):
            with self.subTest(template=template):
                sql = render(template, {"ACC": ("{ACC}", text)})
                before = template.replace("{ACC}", flat)
                self.assertEqual(
                    [part.replace(text, flat) for part in app.split_sql_statements(sql)],
                    app.split_sql_statements(before),
                )
                self.assertEqual(app.assess_sql(sql), app.assess_sql(before))

    def test_x5_long_list_returns_the_same_rows(self):
        db = sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        db.execute("CREATE TABLE t (acc TEXT)")
        db.executemany("INSERT INTO t VALUES (?)", [(code,) for code in codes(6000)])
        for count in (101, 1000, 5000):
            with self.subTest(count=count):
                text = bare_gui()._format_excel_sql_values(codes(count))
                sql = render(
                    "SELECT acc FROM t WHERE acc IN ({ACC}) ORDER BY 1", {"ACC": ("{ACC}", text)}
                )
                self.assertEqual([row[0] for row in db.execute(sql)], codes(count))


class ValuesInCommentTests(ListAssertions):
    """B1: an Excel value with CR / LF or "*/" must not get out of a comment."""

    BAD = ["a\nDROP TABLE t; --", "b\r\nDELETE FROM t", "c\rx", "d */ DELETE FROM t /* e", "*/*"]

    def render_as(self, db_type: str, template: str, values: list, parameter="{ACC}") -> str:
        gui = bare_gui()
        gui._sql_identifier_db_type = lambda: db_type
        gui.sql_template = template
        text = gui._format_excel_sql_values(values, db_type)
        key = "ACC" if parameter == "{ACC}" else parameter
        return gui._render_sql_template({key: (parameter, text)})

    def assert_harmless(self, comment: str) -> None:
        for mark in ("\n", "\r", "*/", "/*"):
            self.assertNotIn(mark, comment)

    def test_b1_line_comment(self):
        for db_type in ("Oracle", "PostgreSQL", "MySQL", "Microsoft SQL Server", ""):
            with self.subTest(db_type=db_type):
                sql = self.render_as(db_type, "SELECT 1 -- {ACC}", self.BAD)
                self.assert_harmless(sql[len("SELECT 1 -- ") :])

    def test_b1_hash_comment_is_mysql_only(self):
        sql = self.render_as("MySQL", "# don't {ACC}", self.BAD)
        self.assert_harmless(sql[len("# don't ") :])
        sql = self.render_as("Oracle", "x# IN ({ACC})", ["a\nb"])
        self.assertEqual(sql, "x# IN ('a\nb')")

    def test_b1_block_comment_and_function_body(self):
        cases = (
            ("Oracle", "/* list:\n {ACC}\n */ SELECT 1"),
            ("PostgreSQL", "/* /* n */ {ACC} */ SELECT 1"),
            ("PostgreSQL", "DO $$ BEGIN\n -- {ACC}\n END $$"),
        )
        for db_type, template in cases:
            with self.subTest(template=template):
                sql = self.render_as(db_type, template, self.BAD)
                head, tail = template.split("{ACC}")
                self.assert_harmless(sql[len(head) : len(sql) - len(tail)])

    def test_b1_values_outside_comments_are_unchanged(self):
        text = bare_gui()._format_excel_sql_values(self.BAD)
        for template in (
            "SELECT * FROM t WHERE a IN ({ACC})",
            "-- note\nSELECT * FROM t WHERE a='--' AND b='/*' AND c IN ({ACC})",
            "/* note */ SELECT {ACC} -- tail",
            "SELECT q'[ /* ]', {ACC}",
        ):
            with self.subTest(template=template):
                sql = self.render_as("Oracle", template, self.BAD)
                self.assertEqual(sql, template.replace("{ACC}", text))

    def test_b1_in_list_paths(self):
        """B3: on MySQL a list inside a "#" comment is not a list, so no value
        goes into the comment; a real list after it takes the values as they are."""
        commented = "SELECT 1 # WHERE a IN (1)"
        for parameter, key in (
            (GUI.IN_COLUMN_PARAMETER, "IN a"),
            ("First IN (...) list", "__FIRST_IN_LIST__"),
        ):
            with self.subTest(parameter=parameter):
                gui = bare_gui()
                gui._sql_identifier_db_type = lambda: "MySQL"
                text = gui._format_excel_sql_values(self.BAD, "MySQL")
                gui.sql_template = commented
                with self.assertRaises(ValueError):
                    gui._render_sql_template({key: (parameter, text)})
                gui.sql_template = commented + "\nWHERE a IN (2)"
                sql = gui._render_sql_template({key: (parameter, text)})
                self.assertEqual(sql, f"{commented}\nWHERE a IN ({text})")
                self.assertEqual(len(app.split_sql_statements(sql, "MySQL")), 1)

    def test_b1_mysql_hint_and_dash_without_space(self):
        """MySQL reads these as code, the app's statement splitter as comments:
        a value must not turn into a statement of its own there."""
        for template, value in (
            ("SELECT /*+ {ACC} */ 1", "x */ DROP TABLE t; /*"),
            ("SELECT /*! {ACC} */ 1", "x */ DROP TABLE t; /*"),
            ("SELECT 1 --{ACC}", "x\n/\nDROP TABLE t"),
        ):
            with self.subTest(template=template):
                sql = self.render_as("MySQL", template, [value, value])
                drops = [
                    part
                    for part in app.split_sql_statements(sql)
                    if app.assess_sql(part).command.startswith("DROP")
                ]
                self.assertEqual(drops, [], sql)

    def test_b1_auto_where_after_a_trailing_comment(self):
        for template in ("SELECT * FROM t -- note", "SELECT * FROM t /* note */;"):
            with self.subTest(template=template):
                gui = bare_gui()
                gui.sql_template = template
                text = gui._format_excel_sql_values(self.BAD)
                sql = gui._render_sql_template({"WHERE a": (GUI.AUTO_WHERE_PARAMETER, text)})
                self.assertIn(f"\nWHERE a IN ({text})", sql)
                self.assertEqual(len(app.split_sql_statements(sql)), 1)


class PlaceholderInValueTests(ListAssertions):
    """B2: a value holding the text of another placeholder stays as it is."""

    def render_all(self, template: str, values: dict) -> str:
        return render(template, values)

    def test_b2_value_with_another_placeholder(self):
        for first, second in (("{A}", "{B}"), (":A", ":B")):
            with self.subTest(first=first):
                sql = self.render_all(
                    f"x IN ({first}) AND y IN ({second})",
                    {
                        "A": (first, f"'k {second}'"),
                        "B": (second, "'x; DELETE FROM t;--'"),
                    },
                )
                self.assertEqual(sql, f"x IN ('k {second}') AND y IN ('x; DELETE FROM t;--')")
                self.assertEqual(len(app.split_sql_statements(sql)), 1)

    def test_b2_value_in_a_replaced_in_list(self):
        for key, parameter in (
            ("IN x", GUI.IN_COLUMN_PARAMETER),
            ("__FIRST_IN_LIST__", "First IN (...) list"),
        ):
            with self.subTest(key=key):
                sql = self.render_all(
                    "x IN (1) AND y IN (:B)",
                    {key: (parameter, "':B'"), "B": (":B", "2")},
                )
                self.assertEqual(sql, "x IN (':B') AND y IN (2)")

    def test_b2_placeholder_only_inside_a_value_is_not_present(self):
        with self.assertRaisesRegex(ValueError, "Parameter :B is not present"):
            self.render_all("x IN ({A})", {"A": ("{A}", "':B'"), "B": (":B", "1")})

    def test_b2_template_holding_the_marker_characters(self):
        """Private-use characters already in the template stay as they are."""
        for odd in ("\ue000", "\ue001", "\ue0000\ue001", "\ue0007\ue001", "\ue002\ue003"):
            with self.subTest(odd=ascii(odd)):
                sql = self.render_all(
                    f"SELECT '{odd}' FROM t WHERE a IN ({{A}}) AND b = {{B}}",
                    {"A": ("{A}", "1"), "B": ("{B}", "2")},
                )
                self.assertEqual(sql, f"SELECT '{odd}' FROM t WHERE a IN (1) AND b = 2")

    def test_b2_value_holding_the_marker_characters(self):
        value = "'\ue0000\ue001 {B}'"
        sql = render("x={A} y={B}", {"A": ("{A}", value), "B": ("{B}", "'b'")})
        self.assertEqual(sql, "x=" + value + " y='b'")

    def test_b2_sql_server_double_bracket(self):
        gui = bare_gui()
        gui._sql_identifier_db_type = lambda: "Microsoft SQL Server"
        gui.sql_template = "SELECT [a]]'b] -- {ACC}"
        sql = gui._render_sql_template({"ACC": ("{ACC}", "'x\nDROP TABLE t'")})
        self.assertEqual(sql, "SELECT [a]]'b] -- 'x DROP TABLE t'")


class ExistingSqlTests(ListAssertions):
    """SQL already written or saved: old one-line lists and lists over lines."""

    LAYOUTS = {
        "one line": ", ",
        "no space": ",",
        "one per line": ",\n    ",
        "comma first": "\n  , ",
        "windows lines": ",\r\n",
    }
    MIXED = ["'O''Brien'", "'a,b'", "'x)y'", "'(z'", "12", "-3.5", "NULL", "'-- no'", "'IN (1)'"]

    def test_x5_detect_every_layout(self):
        for keyword in ("IN", "NOT IN"):
            for layout, separator in self.LAYOUTS.items():
                with self.subTest(keyword=keyword, layout=layout):
                    sql = (
                        f"SELECT * FROM t WHERE t.c {keyword} ({separator.join(self.MIXED)})"
                        " AND d = 1"
                    )
                    (item,) = GUI._detect_sql_in_lists_ex(sql)
                    self.assertEqual(item["tokens"], self.MIXED)
                    self.assertEqual(
                        (item["column"], item["negated"]), ("t.c", keyword == "NOT IN")
                    )

    def test_x5_reset_every_layout_gives_one_line(self):
        """Up to 100 values left: the list is written as `a, b, c` on one line."""
        left = [token for token in self.MIXED if token not in ("12", "'a,b'")]
        for keyword in ("IN", "NOT IN"):
            for layout, separator in self.LAYOUTS.items():
                with self.subTest(keyword=keyword, layout=layout):
                    head, tail = f"SELECT * FROM t WHERE c {keyword} (", ") AND d = 1"
                    sql = head + separator.join(self.MIXED) + tail
                    found = GUI._detect_sql_in_lists(sql)
                    self.assertEqual(
                        GUI._reset_sql_in_lists(sql, found, {0: {"12", "'a,b'"}}),
                        head + ", ".join(left) + tail,
                    )

    def test_x5_comments_between_values(self):
        head, tail = "SELECT * FROM t WHERE c IN (", "\n) -- end, 'x'"
        sql = head + "\n 'a', -- first, not 'z'\n /* 'y', */ 'b',\n 'c' -- last" + tail
        found = GUI._detect_sql_in_lists(sql)
        self.assertEqual(found[0]["tokens"], ["'a'", "'b'", "'c'"])
        self.assertEqual(
            GUI._reset_sql_in_lists(sql, found, {0: {"'b'"}}),
            head + "'a', 'c'" + ") -- end, 'x'",
        )

    def test_x5_replace_multi_line_list(self):
        sql = "SELECT * FROM t\nWHERE a IN (1,\n 2)\n  AND b NOT IN ('p',\n 'q')"
        self.assertEqual(
            GUI._replace_column_in_list(sql, "a", "'n'"),
            "SELECT * FROM t\nWHERE a IN ('n')\n  AND b NOT IN ('p',\n 'q')",
        )
        self.assertEqual(
            GUI._replace_column_in_list(sql, "b", "'n'", True),
            "SELECT * FROM t\nWHERE a IN (1,\n 2)\n  AND b NOT IN ('n')",
        )

    def test_x5_reset_long_list_over_and_under_100(self):
        for separator in (", ", ",\n"):
            for count, removed in ((250, 1), (250, 150), (101, 1), (100, 1)):
                with self.subTest(separator=separator, count=count, removed=removed):
                    tokens = literals(codes(count))
                    head = "SELECT * FROM t WHERE c IN ("
                    sql = head + separator.join(tokens) + ")"
                    result = GUI._reset_sql_in_lists(
                        sql, GUI._detect_sql_in_lists(sql), {0: set(tokens[:removed])}
                    )
                    left = tokens[removed:]
                    self.assert_single_list(result, head, left, ")")
                    if len(left) <= 100:
                        self.assertEqual(result, head + ", ".join(left) + ")")

    def test_x5_tracked_reset_value_text(self):
        for count in EXACT_COUNTS + LONG_COUNTS:
            with self.subTest(count=count):
                tokens = literals(codes(count))
                parameter, text = GUI._reset_parameter_value("SELECT 1", "{ACC}", tokens)
                self.assertEqual(parameter, "{ACC}")
                self.assert_values(text, tokens)
                if count <= 100:
                    self.assertEqual(text, ", ".join(tokens))

    def test_x5_job_saved_state_round_trip(self):
        """Old saved jobs (one line) and long new ones restore the same values."""
        template = "SELECT * FROM t WHERE acc IN ({ACC})"
        texts = {
            "old one line": one_line(codes(250)),
            "over lines": ",\n".join(literals(codes(250))),
            "generated now": bare_gui()._format_excel_sql_values(codes(250)),
        }
        for name, text in texts.items():
            with self.subTest(saved=name):
                values = {"ACC": ("{ACC}", text)}
                rendered = render(template, values)
                job = {"name": "J", "query": rendered}
                job.update(GUI._excel_state_for_job(rendered, template, values, rendered))
                self.assertEqual(GUI._excel_state_from_job(job), (template, values, rendered))
                self.assertEqual(GUI._split_sql_values(text), literals(codes(250)))
                self.assertEqual(render(template, values), rendered)


# ------------------------------------------------------- X4 / X5: the dialogs
class OffScreenToplevel(tk.Toplevel):
    """Mapped (real size, real events) but invisible and never activated."""

    def __init__(self, *args, **options):
        super().__init__(*args, **options)
        self.wm_overrideredirect(True)  # Tk shows such a window without activating it
        self.wm_attributes("-alpha", 0.0)
        self.wm_geometry("+20000+20000")

    def transient(self, master=None):
        """Skipped: a transient window of a withdrawn root is never mapped."""

    def geometry(self, size=None):
        return self.wm_geometry(f"{size}+20000+20000" if size else None)


class DialogTestCase(ListAssertions):
    @classmethod
    def setUpClass(cls):
        try:
            cls.root = tk.Tk()
        except tk.TclError as error:
            raise unittest.SkipTest(f"no display: {error}")
        cls.root.withdraw()
        cls.addClassCleanup(cls.root.destroy)
        cls._tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls._tmp.cleanup)

    def setUp(self):
        self.buttons = {}
        self.dialog: Optional[tk.Toplevel] = None

        def ui_button(parent, text, command, **_options):
            button = tk.Button(parent, text=text, command=command)
            self.buttons[text] = button
            return button, button

        def ui_round_frame(parent, **_options):
            frame = tk.Frame(parent)
            return frame, frame

        for name, value in (
            ("ui_button", ui_button),
            ("ui_round_frame", ui_round_frame),
            ("messagebox", mock.MagicMock(name="messagebox")),
            ("filedialog", mock.MagicMock(name="filedialog")),
        ):
            patcher = mock.patch.object(app, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)
        patcher = mock.patch.object(app.tk, "Toplevel", OffScreenToplevel)
        patcher.start()
        self.addCleanup(patcher.stop)

        self.gui = bare_gui()
        self.gui.root = self.root
        self.gui.debug_mode = mock.Mock(get=lambda: False)
        self.gui.sql_context = tk.Text(self.root)
        self.addCleanup(self.gui.sql_context.destroy)
        self.addCleanup(self.close)

    # ---- editor / dialog
    def set_sql(self, sql: str) -> None:
        self.gui.sql_context.delete("1.0", "end")
        self.gui.sql_context.insert("1.0", sql)

    def sql(self) -> str:
        return self.gui.sql_context.get("1.0", "end-1c")

    def _opened(self) -> None:
        dialogs = [w for w in self.root.winfo_children() if isinstance(w, OffScreenToplevel)]
        self.assertEqual(len(dialogs), 1)
        self.dialog = dialogs[0]
        self.root.update()
        self.assertGreater(self.dialog.winfo_height(), 500)  # laid out for real

    def is_open(self) -> bool:
        return bool(self.dialog is not None and self.dialog.winfo_exists())

    def close(self) -> None:
        if self.is_open():
            self.dialog.destroy()

    def open_excel(self, columns: dict, sql: Optional[str] = None) -> None:
        """Load Excel on a temporary workbook: {header: [cells]}."""
        if sql is not None:
            self.set_sql(sql)
        book = openpyxl.Workbook()
        for number, (header, cells) in enumerate(columns.items(), 1):
            for row, value in enumerate([header] + list(cells), 1):
                cell = book.active.cell(row=row, column=number)
                cell.value = value
        path = os.path.join(self._tmp.name, "values.xlsx")
        book.save(path)
        app.filedialog.askopenfilename.return_value = path
        self.gui.load_excel_template_dialog()
        self._opened()

    def open_reset(self, **options) -> None:
        self.gui.show_reset_parameter_dialog(**options)
        self._opened()

    def press(self, text: str) -> None:
        self.buttons[text].invoke()
        self.root.update()

    # ---- panels (found by what they hold, not by index of a checkbox)
    def values_panel(self):
        return self.buttons[SELECT_ALL].master.master

    def listboxes(self) -> list:
        """[columns, selected values]"""
        return [w for w in walk(self.dialog) if isinstance(w, tk.Listbox)]

    def search(self, panel, text: str) -> None:
        """Type in the panel's search box and wait for its delayed filter."""
        (entry,) = [w for w in walk(panel) if isinstance(w, ttk.Entry)]
        if entry.get() == text:
            return
        entry.delete(0, "end")
        entry.insert(0, text)
        until = time.monotonic() + 0.25  # the dialog filters 150 ms after typing
        while time.monotonic() < until:
            self.root.update()
            time.sleep(0.01)

    def row(self, text: str):
        for widget in walk(self.values_panel()):
            if (
                isinstance(widget, tk.Checkbutton)
                and widget.winfo_manager()
                and widget.cget("text") == text
            ):
                return widget
        return None

    def toggle(self, *texts: str) -> None:
        """Click the row checkbox of each value, searching for it when not shown."""
        for text in texts:
            row = self.row(text)
            if row is None:
                self.search(self.values_panel(), text)
                row = self.row(text)
            self.assertIsNotNone(row, f"value {text!r} cannot be reached")
            row.invoke()
            self.root.update()

    def is_ticked(self, text: str) -> bool:
        row = self.row(text)
        if row is None:
            self.search(self.values_panel(), text)
            row = self.row(text)
        self.assertIsNotNone(row, f"value {text!r} cannot be reached")
        return bool(int(row.getvar(str(row.cget("variable")))))

    def pick_column(self, label: str) -> None:
        columns = self.listboxes()[0]
        names = [str(name) for name in columns.get(0, "end")]
        index = next(i for i, name in enumerate(names) if name.split("   (")[0] == label)
        columns.selection_clear(0, "end")
        columns.selection_set(index)
        columns.event_generate("<<ListboxSelect>>")
        self.root.update()

    def pick_parameter(self, text: str) -> None:
        combo = [w for w in walk(self.dialog) if isinstance(w, ttk.Combobox)][1]
        self.assertIn(text, combo.cget("values"))
        combo.set(text)
        combo.event_generate("<<ComboboxSelected>>")
        self.root.update()

    def selected(self) -> list:
        return [str(value) for value in self.listboxes()[1].get(0, "end")]

    def title(self) -> str:
        (label,) = [
            w
            for w in walk(self.dialog)
            if isinstance(w, tk.Label) and str(w.cget("text")).startswith("③")
        ]
        return label.cget("text")

    def preview(self) -> str:
        (text,) = [w for w in walk(self.dialog) if isinstance(w, tk.Text)]
        return text.get("1.0", "end-1c")


HEAD = "SELECT * FROM t WHERE acc IN ("
TEMPLATE = HEAD + "{ACC})"


class LoadExcelDialogTests(DialogTestCase):
    def test_x4_tick_some_values_keeps_excel_order(self):
        self.open_excel({"ACC": codes(30)}, TEMPLATE)
        self.toggle("A0029", "A0002", "A0015")
        self.assertEqual(self.selected(), ["A0002", "A0015", "A0029"])
        self.assertEqual(self.title(), "③ Selected values (3 / 30)")
        expected = HEAD + "'A0002', 'A0015', 'A0029')"
        self.assertEqual(self.preview(), expected)
        self.assertEqual(self.sql(), TEMPLATE)  # nothing written before Confirm
        self.press(LOAD_CONFIRM)
        self.assertEqual(self.sql(), expected)
        self.assertEqual(self.gui._excel_parameterized_sql, expected)
        self.assertEqual(self.gui.sql_template, TEMPLATE)
        self.assertEqual(
            self.gui._excel_parameter_values, {"ACC": ("{ACC}", "'A0002', 'A0015', 'A0029'")}
        )
        self.assertEqual(self.gui._excel_selected_values, ["A0002", "A0015", "A0029"])
        app.messagebox.showinfo.assert_called_once_with(
            "Excel Parameters Loaded", "Loaded 3 values from ACC into {ACC}.", parent=self.dialog
        )
        self.assertFalse(self.is_open())

    def test_x4_x5_select_all_up_to_100_exact(self):
        for count in EXACT_COUNTS:
            with self.subTest(count=count):
                self.open_excel({"ACC": codes(count)}, TEMPLATE)
                self.press(SELECT_ALL)
                self.assertEqual(self.selected(), codes(count))
                expected = HEAD + one_line(codes(count)) + ")"
                self.assertEqual(self.preview(), expected)
                self.press(LOAD_CONFIRM)
                self.assertEqual(self.sql(), expected)

    def test_x4_x5_select_all_over_100(self):
        self.open_excel({"ACC": codes(250)}, TEMPLATE)
        self.press(SELECT_ALL)
        self.assertEqual(self.selected(), codes(250))
        self.assertEqual(self.title(), "③ Selected values (250 / 250)")
        preview = self.preview()
        self.press(LOAD_CONFIRM)
        self.assertEqual(self.sql(), preview)
        self.assert_single_list(self.sql(), HEAD, literals(codes(250)), ")")

    def test_x4_untick_after_select_all_and_retick(self):
        self.open_excel({"ACC": codes(30)}, TEMPLATE)
        self.press(SELECT_ALL)
        self.toggle("A0001", "A0030")
        self.assertEqual(self.selected(), codes(30)[1:-1])
        self.assertFalse(self.is_ticked("A0001"))
        self.toggle("A0030")
        self.assertTrue(self.is_ticked("A0030"))
        self.press(LOAD_CONFIRM)
        self.assertEqual(self.sql(), HEAD + one_line(codes(30)[1:]) + ")")

    def test_x4_search_then_select_all_ticks_only_matches(self):
        """The search ignores case; hidden values keep their own state."""
        self.open_excel({"ACC": codes(30, "A") + codes(30, "B")}, TEMPLATE)
        self.toggle("A0007")
        self.search(self.values_panel(), " b00 ")
        self.press(SELECT_ALL)
        self.assertEqual(self.selected(), ["A0007"] + codes(30, "B"))
        self.search(self.values_panel(), "B001")
        self.press(CLEAR)  # clears B0010..B0019 only
        self.search(self.values_panel(), "")
        expected = ["A0007"] + [v for v in codes(30, "B") if not v.startswith("B001")]
        self.assertEqual(self.selected(), expected)
        self.assertTrue(self.is_ticked("A0007"))
        self.assertFalse(self.is_ticked("B0010"))
        self.press(LOAD_CONFIRM)
        self.assertEqual(self.sql(), HEAD + one_line(expected) + ")")

    def test_x4_search_without_match(self):
        self.open_excel({"ACC": codes(3)}, TEMPLATE)
        self.toggle("A0002")
        self.search(self.values_panel(), "zzz")
        labels = [
            w.cget("text")
            for w in walk(self.values_panel())
            if isinstance(w, tk.Label) and w.winfo_manager()
        ]
        self.assertIn(NO_MATCH, labels)
        self.press(SELECT_ALL)  # nothing shown: nothing changes
        self.press(CLEAR)
        self.assertEqual(self.selected(), ["A0002"])

    def test_x4_clear_all_then_confirm_warns(self):
        self.open_excel({"ACC": codes(3)}, TEMPLATE)
        self.press(SELECT_ALL)
        self.press(CLEAR)
        self.assertEqual(self.selected(), [])
        self.assertEqual(self.preview(), TEMPLATE)
        self.press(LOAD_CONFIRM)
        app.messagebox.showwarning.assert_called_once_with(
            "Excel Import", "Please select values first", parent=self.dialog
        )
        self.assertTrue(self.is_open())
        self.assertEqual(self.sql(), TEMPLATE)

    def test_x4_cancel_changes_nothing(self):
        self.open_excel({"ACC": codes(3)}, TEMPLATE)
        self.press(SELECT_ALL)
        self.press(CANCEL)
        self.assertFalse(self.is_open())
        self.assertEqual(self.sql(), TEMPLATE)
        self.assertEqual(self.gui._excel_parameter_values, {})
        self.assertIsNone(self.gui._excel_parameterized_sql)
        app.messagebox.showinfo.assert_not_called()

    def test_x4_ticks_are_kept_per_column(self):
        self.open_excel({"ACC": codes(3), "OTHER": codes(3, "B")}, TEMPLATE)
        self.toggle("A0001")
        self.pick_column("OTHER")
        self.assertEqual(self.selected(), [])
        self.toggle("B0002")
        self.pick_column("ACC")
        self.assertEqual(self.selected(), ["A0001"])
        self.assertTrue(self.is_ticked("A0001"))
        self.pick_column("OTHER")
        self.press(LOAD_CONFIRM)  # a named parameter takes the shown column only
        self.assertEqual(self.sql(), HEAD + "'B0002')")

    def test_x4_auto_where_uses_every_ticked_column(self):
        self.open_excel({"ACC": codes(3), "My Col": codes(3, "B")}, "SELECT * FROM t")
        self.press(SELECT_ALL)
        self.pick_column("My Col")
        self.toggle("B0002")
        self.assertEqual(self.title(), "③ Selected values (1 / 3)  ·  2 columns, 4 total")
        self.press(LOAD_CONFIRM)
        self.assertEqual(
            self.sql(),
            "SELECT * FROM t\nWHERE ACC IN ('A0001', 'A0002', 'A0003')\n"
            "AND \"My Col\" IN ('B0002')",
        )

    def test_x4_special_cells(self):
        """Blank cells are left out, doubles shown once, numbers become text literals."""
        cells = ["O'Brien", None, "a,b", "x)y", "O'Brien", 1001, 2.5, "'Q'", "-- c", "007"]
        self.open_excel({"ACC": cells}, TEMPLATE)
        self.press(SELECT_ALL)
        shown = ["O'Brien", "a,b", "x)y", "1001", "2.5", "'Q'", "-- c", "007"]
        self.assertEqual(self.selected(), shown)
        self.press(LOAD_CONFIRM)
        self.assertEqual(
            self.sql(),
            HEAD + "'O''Brien', 'a,b', 'x)y', '1001', '2.5', 'Q', '-- c', '007')",
        )

    def test_x5_multi_line_in_and_not_in_lists_are_targets(self):
        sql = "SELECT * FROM t\nWHERE acc IN ('1',\n  '2')\n  AND seg NOT IN ('p',\n  'q')"
        self.open_excel({"acc": codes(2), "seg": codes(2, "S")}, sql)
        self.press(SELECT_ALL)
        self.press(LOAD_CONFIRM)
        first = "SELECT * FROM t\nWHERE acc IN ('A0001', 'A0002')\n  AND seg NOT IN "
        self.assertEqual(self.sql(), first + "('p',\n  'q')")
        # second load on top of the first one
        self.open_excel({"acc": codes(2), "seg": codes(2, "S")})
        self.pick_column("seg")
        self.toggle("S0002")
        self.press(LOAD_CONFIRM)
        self.assertEqual(self.sql(), first + "('S0002')")
        self.assertEqual(
            self.gui._excel_parameter_values,
            {
                "IN acc": (GUI.IN_COLUMN_PARAMETER, "'A0001', 'A0002'"),
                "NOT IN seg": (GUI.IN_COLUMN_PARAMETER, "'S0002'"),
            },
        )

    def test_x4_switch_parameter_to_auto_where(self):
        self.open_excel({"ACC": codes(2)}, "SELECT * FROM t WHERE x IN (1)")
        self.toggle("A0002")
        self.assertEqual(self.preview(), "SELECT * FROM t WHERE x IN ('A0002')")
        self.pick_parameter(AUTO_WHERE)
        self.assertEqual(self.preview(), "SELECT * FROM t WHERE (x IN (1))\nAND ACC IN ('A0002')")
        self.press(LOAD_CONFIRM)
        self.assertEqual(self.sql(), "SELECT * FROM t WHERE (x IN (1))\nAND ACC IN ('A0002')")


class ResetDialogTests(DialogTestCase):
    """Values typed in the SQL (detected) and values loaded from Excel (tracked)."""

    def track(self, count: int, template: str = TEMPLATE) -> None:
        text = self.gui._format_excel_sql_values(codes(count))
        self.gui.sql_template = template
        self.gui._excel_parameter_values = {"ACC": ("{ACC}", text)}
        rendered = self.gui._render_sql_template()
        self.gui._excel_parameterized_sql = rendered
        self.set_sql(rendered)

    # ---- detected
    def test_x4_detected_tick_some(self):
        for separator in (", ", ",\n  "):
            with self.subTest(separator=separator):
                self.set_sql(HEAD + separator.join(literals(codes(30))) + ") AND d = 1")
                self.open_reset()
                self.toggle("A0030", "A0002")
                self.assertEqual(self.selected(), ["A0002", "A0030"])
                self.assertEqual(self.title(), "③ ค่าที่จะ Reset (2 / 30)")
                left = [v for v in codes(30) if v not in ("A0002", "A0030")]
                expected = HEAD + one_line(left) + ") AND d = 1"
                self.assertEqual(self.preview(), expected)
                self.press(RESET_CONFIRM)
                self.assertEqual(self.sql(), expected)
                self.assertFalse(self.is_open())

    def test_x4_detected_mixed_values_shown_without_quotes(self):
        self.set_sql(HEAD + "'O''Brien', 'a,b',\n 'x)y', 12, NULL, -- c, 'no'\n -3)")
        self.open_reset()
        self.press(SELECT_ALL)
        self.assertEqual(self.selected(), ["O'Brien", "a,b", "x)y", "12", "NULL", "-3"])
        self.toggle("O'Brien", "NULL")
        self.press(RESET_CONFIRM)
        self.assertEqual(self.sql(), HEAD + "'O''Brien', NULL)")

    def test_x4_detected_select_all_in_becomes_1_eq_0(self):
        self.set_sql(HEAD + ",\n".join(literals(codes(120))) + ") AND d = 1")
        self.open_reset()
        self.press(SELECT_ALL)
        self.press(RESET_CONFIRM)
        self.assertEqual(self.sql(), "SELECT * FROM t WHERE 1=0 AND d = 1")

    def test_x4_detected_not_in(self):
        sql = "SELECT * FROM t WHERE acc NOT IN ('A0001',\n'A0002')"
        self.set_sql(sql)
        self.open_reset()
        self.press(SELECT_ALL)
        self.press(RESET_CONFIRM)  # would match every row: refused
        self.assertEqual(app.messagebox.showerror.call_count, 1)
        self.assertTrue(self.is_open())
        self.assertEqual(self.sql(), sql)
        self.toggle("A0002")
        self.press(RESET_CONFIRM)
        self.assertEqual(self.sql(), "SELECT * FROM t WHERE acc NOT IN ('A0002')")

    def test_x4_detected_two_columns(self):
        self.set_sql("SELECT * FROM t WHERE a IN ('x', 'y') AND b IN ('x', 'y')")
        self.open_reset()
        self.toggle("x")
        self.pick_column("b")
        self.assertFalse(self.is_ticked("x"))
        self.toggle("y")
        self.assertEqual(self.title(), "③ ค่าที่จะ Reset (1 / 2)  ·  2 columns, 2 total")
        self.press(RESET_CONFIRM)
        self.assertEqual(self.sql(), "SELECT * FROM t WHERE a IN ('y') AND b IN ('x')")

    def test_x4_search_select_all_and_clear(self):
        self.set_sql(HEAD + one_line(codes(30, "A") + codes(30, "B")) + ")")
        self.open_reset()
        self.toggle("A0007")
        self.search(self.values_panel(), "b00")
        self.press(SELECT_ALL)
        self.search(self.values_panel(), "B001")
        self.press(CLEAR)
        self.search(self.values_panel(), "")
        gone = ["A0007"] + [v for v in codes(30, "B") if not v.startswith("B001")]
        self.assertEqual(self.selected(), gone)
        self.press(RESET_CONFIRM)
        left = [v for v in codes(30, "A") + codes(30, "B") if v not in gone]
        self.assertEqual(self.sql(), HEAD + one_line(left) + ")")

    def test_x4_cancel_and_nothing_ticked(self):
        sql = HEAD + "'A0001',\n'A0002')"
        self.set_sql(sql)
        self.open_reset()
        self.toggle("A0001")
        self.toggle("A0001")
        self.press(RESET_CONFIRM)
        app.messagebox.showwarning.assert_called_once_with(
            "Reset Parameter", "Please select at least one value to reset", parent=self.dialog
        )
        self.toggle("A0001")
        self.press(CANCEL)
        self.assertFalse(self.is_open())
        self.assertEqual(self.sql(), sql)

    # ---- tracked
    def test_x4_x5_tracked_reset_across_the_100_limit(self):
        for count in (100, 101, 102):
            with self.subTest(count=count):
                self.track(count)
                self.open_reset(close_after_selected=True)
                self.assertEqual(self.title(), f"③ ค่าที่จะ Reset (0 / {count})")
                self.toggle("A0001")
                self.press(RESET_CONFIRM)
                left = codes(count)[1:]
                self.assert_single_list(self.sql(), HEAD, literals(left), ")")
                self.assert_values(self.gui._excel_parameter_values["ACC"][1], literals(left))
                self.assertEqual(self.gui._excel_parameterized_sql, self.sql())
                if len(left) <= 100:
                    self.assertEqual(self.sql(), HEAD + one_line(left) + ")")
                self.assertFalse(self.is_open())

    def test_x4_tracked_dialog_stays_open_and_continues(self):
        self.track(5)
        self.open_reset()
        self.toggle("A0002")
        self.press(RESET_CONFIRM)
        self.assertTrue(self.is_open())
        self.assertEqual(self.title(), "③ ค่าที่จะ Reset (0 / 4)")
        self.assertIsNone(self.row("A0002"))
        self.assertFalse(self.is_ticked("A0003"))
        self.press(SELECT_ALL)
        self.assertEqual(self.selected(), ["A0001", "A0003", "A0004", "A0005"])
        self.press(RESET_CONFIRM)
        self.assertEqual(self.sql(), TEMPLATE)
        self.assertEqual(self.gui._excel_parameter_values, {})
        self.assertFalse(self.is_open())

    def test_x4_tracked_reset_all_restores_template(self):
        self.track(120)
        self.open_reset()
        self.press(RESET_ALL)
        self.assertEqual(self.sql(), TEMPLATE)
        self.assertEqual(self.gui._excel_parameter_values, {})
        self.assertFalse(self.is_open())

    def test_x5_load_excel_then_reset_long_list(self):
        """The text the editor hands back must still count as the rendered SQL:
        otherwise Reset would forget the template (tracked -> detected)."""
        self.open_excel({"ACC": codes(120)}, TEMPLATE)
        self.press(SELECT_ALL)
        self.press(LOAD_CONFIRM)
        self.open_reset(close_after_selected=True)
        self.press(SELECT_ALL)
        self.press(RESET_CONFIRM)
        self.assertEqual(self.sql(), TEMPLATE)


class CommentValueDialogTests(DialogTestCase):
    def test_b1_load_excel_then_reset_keeps_comment_values_in_the_comment(self):
        """Confirm and Reset, through the dialogs, with a placeholder in a comment."""
        template = "SELECT 1 -- was {ACC}\nFROM t WHERE a IN ({ACC})"
        cells = ["a\nDROP TABLE t; --", "b */ x", "c"]
        self.open_excel({"ACC": cells}, template)
        self.press(SELECT_ALL)
        self.press(LOAD_CONFIRM)

        def check(sql):
            comment = sql.split("\nFROM t", 1)[0]
            self.assertNotIn("\n", comment)
            self.assertNotIn("*/", comment)
            self.assertEqual(len(app.split_sql_statements(sql)), 1)

        check(self.sql())
        self.assertIn("IN ('a\nDROP TABLE t; --', 'b */ x', 'c')", self.sql())
        self.open_reset()
        self.toggle("c")
        self.press(RESET_CONFIRM)
        check(self.sql())
        self.assertIn("IN ('a\nDROP TABLE t; --', 'b */ x')", self.sql())


class PlaceholderInValueDialogTests(DialogTestCase):
    def test_b2_load_excel_then_reset_with_a_placeholder_inside_a_value(self):
        """Confirm and Reset through the dialogs: the value's text is left alone."""
        template = "SELECT * FROM t WHERE a IN ({ACC}) AND b = '{OTHER}'"
        self.open_excel({"ACC": ["{OTHER}", "{ACC}", "plain"]}, template)
        self.press(SELECT_ALL)
        self.press(LOAD_CONFIRM)
        self.assertEqual(self.sql(), template.replace("{ACC}", "'{OTHER}', '{ACC}', 'plain'"))
        self.open_reset()
        self.toggle("plain")
        self.press(RESET_CONFIRM)
        self.assertEqual(self.sql(), template.replace("{ACC}", "'{OTHER}', '{ACC}'"))


# ------------------------------------------------- X4: the reused row checkboxes
class ScrollingListCase(DialogTestCase):
    """Looks at what is really on the screen of panel 2 while it scrolls."""

    def setUp(self):
        super().setUp()
        self.callback_errors = []
        self.root.report_callback_exception = lambda _t, value, _tb: self.callback_errors.append(
            repr(value)
        )
        self.addCleanup(lambda: self.assertEqual(self.callback_errors, []))

    def canvas(self) -> tk.Canvas:
        (canvas,) = [w for w in walk(self.values_panel()) if isinstance(w, tk.Canvas)]
        return canvas

    def scrollbar(self) -> ttk.Scrollbar:
        (bar,) = [w for w in walk(self.values_panel()) if isinstance(w, ttk.Scrollbar)]
        return bar

    def checkboxes(self) -> list:
        return [w for w in walk(self.values_panel()) if isinstance(w, tk.Checkbutton)]

    def on_screen(self) -> list:
        """(text, ticked) of the rows inside the view, top to bottom. Fails on a
        gap between rows or an empty strip in a list longer than the view."""
        self.root.update()
        canvas = self.canvas()
        top, height = canvas.winfo_rooty(), canvas.winfo_height()
        rows = []
        for box in self.checkboxes():
            if not box.winfo_ismapped():
                continue
            y = box.winfo_rooty() - top
            if y + box.winfo_height() > 0 and y < height:
                ticked = bool(int(box.getvar(str(box.cget("variable")))))
                rows.append((y, box.winfo_height(), box.cget("text"), ticked))
        rows.sort()
        self.assertTrue(rows, "the value list is blank")
        for before, after in zip(rows, rows[1:]):
            self.assertEqual(before[0] + before[1], after[0], "gap or overlap between rows")
        self.assertLessEqual(rows[0][0], 0, "blank strip above the rows")
        if canvas.yview() != (0.0, 1.0):
            self.assertGreaterEqual(rows[-1][0] + rows[-1][1], height, "blank strip below")
        return [(text, ticked) for _y, _h, text, ticked in rows]

    def texts(self) -> list:
        return [text for text, _ticked in self.on_screen()]

    def assert_window_of(self, values: list) -> list:
        """The rows on screen are consecutive values of `values`."""
        shown = self.texts()
        start = values.index(shown[0])
        self.assertEqual(shown, values[start : start + len(shown)])
        return shown

    def page_through(self, values: list, ticked: Iterable[str] = ()) -> None:
        """Every value is met, in order, with its own tick, paging down."""
        ticked, seen = set(ticked), []
        self.canvas().yview_moveto(0)
        for _step in range(len(values) + 5):
            rows = self.on_screen()
            self.assert_window_of(values)
            for text, state in rows:
                self.assertEqual(state, text in ticked, text)
                if text not in seen:
                    seen.append(text)
            if self.canvas().yview()[1] >= 1.0:
                break
            self.canvas().yview_scroll(1, "pages")
        self.assertEqual(seen, values)

    def wheel(self, delta: int, times: int) -> None:
        canvas = self.canvas()
        canvas.event_generate("<Enter>")
        for _ in range(times):
            canvas.event_generate("<MouseWheel>", delta=delta)
            self.root.update()

    def click(self, widget, x: int, y: int) -> None:
        widget.event_generate("<Enter>", x=x, y=y)
        widget.event_generate("<Motion>", x=x, y=y)
        widget.event_generate("<ButtonPress-1>", x=x, y=y)
        widget.event_generate("<ButtonRelease-1>", x=x, y=y)
        self.root.update()

    def resize(self, height: int) -> None:
        self.dialog.geometry(f"1150x{height}")
        self.root.update()


class ValueListScrollTests(ScrollingListCase):
    def test_x4_mouse_wheel_reaches_both_ends(self):
        values = codes(150)
        self.open_excel({"ACC": values}, TEMPLATE)
        seen = set(self.texts())
        canvas = self.canvas()
        for _ in range(300):
            if canvas.yview()[1] >= 1.0:
                break
            self.wheel(-120, 1)
            seen.update(self.assert_window_of(values))
        self.assertEqual(sorted(seen), values)
        self.assertEqual(self.texts()[-1], values[-1])
        self.wheel(120, 300)
        self.assertEqual(self.texts()[0], values[0])

    def test_x4_scrollbar_click_and_drag(self):
        values = codes(10000)
        self.open_excel({"ACC": values}, TEMPLATE)
        bar = self.scrollbar()
        x, height = bar.winfo_width() // 2, bar.winfo_height()
        first = self.texts()
        self.click(bar, x, height - 40)  # trough below the thumb: one page down
        self.assertGreater(values.index(self.texts()[0]), values.index(first[0]))
        self.click(bar, x, 40)  # trough / thumb near the top
        self.assert_window_of(values)
        self.canvas().yview_moveto(0)
        self.root.update()
        thumb = next(y for y in range(height) if "thumb" in bar.identify(x, y))
        bar.event_generate("<ButtonPress-1>", x=x, y=thumb + 2)
        for target in (height // 4, height // 2, height - 1, height * 3, -height, height * 3):
            bar.event_generate("<B1-Motion>", x=x, y=target, state=0x100)
            self.root.update()
            self.assert_window_of(values)
        bar.event_generate("<ButtonRelease-1>", x=x, y=height * 3)
        self.assertEqual(self.texts()[-1], values[-1])

    def test_x4_scrollbar_command_positions(self):
        values = codes(10000)
        self.open_excel({"ACC": values}, TEMPLATE)
        bar = self.scrollbar()
        for fraction in (0.999, 0.5, 0.1234, 0.0, 1.0, 0.33):
            bar.tk.call(str(bar.cget("command")), "moveto", fraction)
            self.root.update()
            shown = self.assert_window_of(values)
            if fraction < 0.9:
                self.assertAlmostEqual(values.index(shown[0]), fraction * len(values), delta=2)
        self.assertLess(len(self.checkboxes()), 80)

    def test_x4_ticks_follow_their_value_while_scrolling(self):
        values = codes(300)
        self.open_excel({"ACC": values}, TEMPLATE)
        picked = ["A0001", "A0150", "A0151", "A0300"]
        self.toggle(*picked)  # through the search box
        self.search(self.values_panel(), "")
        self.page_through(values, picked)
        self.canvas().yview_moveto(0.5)  # tick / untick rows that were refilled
        self.root.update()
        text = self.texts()[2]
        self.row(text).invoke()
        self.root.update()
        self.page_through(values, picked + [text])
        self.canvas().yview_moveto(0.5)
        self.root.update()
        self.row(text).invoke()
        self.root.update()
        self.page_through(values, picked)
        self.assertEqual(self.selected(), picked)

    def test_x4_select_all_search_and_clear_while_scrolled(self):
        values = codes(150) + codes(150, "B")
        self.open_excel({"ACC": values}, TEMPLATE)
        self.canvas().yview_moveto(0.7)
        self.press(SELECT_ALL)
        self.page_through(values, values)
        self.search(self.values_panel(), "B")  # a long search result
        self.assertEqual(self.canvas().yview()[0], 0.0)
        self.page_through(codes(150, "B"), values)
        self.press(CLEAR)
        self.page_through(codes(150, "B"))
        self.search(self.values_panel(), "")
        self.page_through(values, codes(150))
        self.press(LOAD_CONFIRM)
        self.assertEqual(self.sql().count("'A"), 150)
        self.assertEqual(self.sql().count("'B"), 0)

    def test_x4_boundary_60_and_61_values(self):
        for count in (59, 60, 61, 62):
            with self.subTest(count=count):
                values = codes(count)
                self.open_excel({"ACC": values}, TEMPLATE)
                if count <= app.ValueCheckList.PLAIN_ROWS:
                    mapped = [w for w in self.checkboxes() if w.winfo_manager()]
                    self.assertEqual([w.cget("text") for w in mapped], values)
                else:
                    self.assertLess(len(self.checkboxes()), count)
                self.page_through(values)
                self.press(SELECT_ALL)
                self.page_through(values, values)
                self.assertEqual(self.selected(), values)
                self.close()

    def test_x4_switching_between_short_long_and_empty_lists(self):
        values = codes(61) + codes(60, "B")
        self.open_excel({"ACC": values, "N": codes(3, "N")}, TEMPLATE)
        self.press(SELECT_ALL)
        for query, shown in (
            ("B", codes(60, "B")),
            ("A", codes(61)),
            ("zzz", None),
            ("", values),
            ("A000", codes(9)),
            ("", values),
        ):
            with self.subTest(query=query):
                self.search(self.values_panel(), query)
                if shown is None:
                    self.assertEqual([w for w in self.checkboxes() if w.winfo_ismapped()], [])
                else:
                    self.page_through(shown, values)
        self.canvas().yview_moveto(1)
        self.pick_column("N")
        self.page_through(codes(3, "N"))
        self.pick_column("ACC")
        self.page_through(values, values)

    def test_x4_special_values_in_a_long_list(self):
        """Duplicates and blank cells, Thai, line breaks, leading spaces."""
        special = [
            "บัญชีออมทรัพย์ ที่ปิดแล้ว",
            "กู้ยืม ปั๊ม ฐี่",
            "two\nlines",
            "a\nb\nc\nd\ne",
            "  leading",
            "tab\there",
            "x" * 300,
            "漢字 value",
        ]
        cells = []
        for number, code in enumerate(codes(160)):
            cells.append(code)
            if number % 20 == 3:
                cells.extend([special[number // 20], None, code])
        values = list(dict.fromkeys(c for c in cells if c is not None))
        self.assertTrue(set(special) <= set(values))
        self.open_excel({"ACC": cells}, TEMPLATE)
        self.page_through(values)
        self.press(SELECT_ALL)
        self.page_through(values, values)
        self.assertEqual(self.title(), f"③ Selected values ({len(values)} / {len(values)})")
        self.canvas().yview_moveto(1)
        self.assertEqual(self.texts()[-1], values[-1])

    def test_x4_crlf_values_leave_no_blank_and_reach_the_end(self):
        """Text with CR LF (possible in a value typed in the SQL)."""
        values = [f"{code}\r\nsecond" for code in codes(100)]
        self.set_sql(HEAD + ", ".join(literals(values)) + ")")
        self.open_reset()
        self.page_through(values)
        self.canvas().yview_moveto(1)
        self.assertEqual(self.texts()[-1], values[-1])

    def test_x4_resize_keeps_every_value_reachable(self):
        values = codes(400)
        self.open_excel({"ACC": values}, TEMPLATE)
        for height in (580, 700, 1000, 1400, 640, 900, 581):
            with self.subTest(height=height):
                self.canvas().yview_moveto(0.5)
                self.resize(height)
                self.assert_window_of(values)
                self.canvas().yview_moveto(1)
                self.assertEqual(self.texts()[-1], values[-1])
                self.resize(height + 57)  # taller while at the bottom
                self.assertEqual(self.texts()[-1], values[-1])
        self.page_through(values)

    def test_x4_very_tall_window_then_a_result_of_61(self):
        """More reused rows than the next list has values."""
        values = codes(400) + codes(61, "B")
        self.open_excel({"ACC": values}, TEMPLATE)
        self.resize(2400)
        self.page_through(values)
        self.press(SELECT_ALL)
        self.search(self.values_panel(), "B")
        self.page_through(codes(61, "B"), values)
        self.press(CLEAR)
        self.page_through(codes(61, "B"))
        self.search(self.values_panel(), "")
        self.page_through(values, codes(400))

    def test_x4_tall_window_every_row_ticks_what_it_says(self):
        """A search result shorter than the rows kept from the longer list: no
        row may be left over that shows one value and ticks another."""
        values = codes(400) + codes(61, "B")
        self.open_excel({"ACC": values}, TEMPLATE)
        self.resize(2400)
        self.search(self.values_panel(), "B")
        shown = [box.cget("text") for box in self.checkboxes() if box.winfo_ismapped()]
        self.assertEqual(shown, codes(61, "B"))

    def test_x4_every_window_height_settles(self):
        """A layout that keeps re-arranging itself would never leave update()."""
        faulthandler.dump_traceback_later(240, exit=True)
        self.addCleanup(faulthandler.cancel_dump_traceback_later)
        values = codes(500)
        values[7] = "wide " * 30  # widest row only while it is on screen
        self.open_excel({"ACC": values}, TEMPLATE)
        for height in range(580, 901, 3):
            self.resize(height)
            for fraction in (0.0, 0.0137, 1.0):
                self.canvas().yview_moveto(fraction)
                self.root.update()
        self.assert_window_of(values)

    def test_x4_reset_dialog_scroll_reset_and_continue(self):
        self.set_sql(HEAD + ", ".join(literals(codes(200))) + ") AND b IN ('q')")
        self.open_reset()
        self.canvas().yview_moveto(1)
        self.root.update()
        self.row("A0200").invoke()
        self.root.update()
        self.page_through(codes(200), ["A0200"])
        self.pick_column("b")
        self.page_through(["q"])
        self.pick_column("acc")
        self.page_through(codes(200), ["A0200"])
        self.press(RESET_CONFIRM)
        self.assertNotIn("A0200", self.sql())
        self.assertEqual(self.sql().count("'A"), 199)

    def test_x4_focused_row_does_not_tick_the_value_that_moved_in(self):
        values = codes(200)
        self.open_excel({"ACC": values}, TEMPLATE)
        row = self.row("A0001")
        row.focus_force()
        self.root.update()
        self.canvas().yview_moveto(0.5)
        self.root.update()
        focus = self.root.focus_get()
        if focus is not None:
            focus.event_generate("<space>")
            self.root.update()
        self.assertEqual(self.selected(), [])


if __name__ == "__main__":
    unittest.main()
