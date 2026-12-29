"""R25-T5 QA extra: literal escaping safety, old/new equivalence, NOT IN variants."""

import ast
import os
import random
import re
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import database_connect_gui as m  # noqa: E402
from _value_dialogs import ValueDialogs  # noqa: E402
from test_x4_x5_value_dialogs_characterization import LOAD_CONFIRM  # noqa: E402
from database_connect_gui import DatabaseConnectorGUI as G  # noqa: E402

SRC_PATH = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "database_connect_gui.py"
)


def old_format(value):
    """Behaviour before R25-T5 (no db_type)."""
    if value is None or (isinstance(value, float) and value != value):
        return "NULL"
    if isinstance(value, str):
        return "'" + value.replace("'", "''") + "'"
    return m.format_sql_value(value)


def mysql_literal_end(lit):
    """Parse a MySQL string literal at start of lit; return index after closing quote."""
    assert lit[0] == "'"
    i = 1
    while i < len(lit):
        c = lit[i]
        if c == "\\":
            i += 2
            continue
        if c == "'":
            if i + 1 < len(lit) and lit[i + 1] == "'":
                i += 2
                continue
            return i + 1
        i += 1
    raise AssertionError("unterminated")


class MysqlInjectionTests(unittest.TestCase):
    PAYLOADS = ["x\\", "CORP\\nuser", "x\\') OR 1=1 #", "\\\\", "a\\'b", "'\\", "\\'", "''\\"]

    def test_literal_stays_closed_and_decodes_back(self):
        for p in self.PAYLOADS:
            for db in ("MySQL", "MariaDB", "mysql"):
                lit = m.format_sql_value(p, db)
                self.assertEqual(mysql_literal_end(lit), len(lit), (p, lit))
                # decode as MySQL would
                body, out, i = lit[1:-1], [], 0
                while i < len(body):
                    if body[i] == "\\":
                        out.append(body[i + 1])
                        i += 2
                    elif body[i] == "'":
                        out.append("'")
                        i += 2
                    else:
                        out.append(body[i])
                        i += 1
                self.assertEqual("".join(out), p)

    def test_list_in_sql_scanner_one_statement(self):
        vals = m.format_sql_value_list(self.PAYLOADS, "MySQL")
        sql = f"SELECT 1 WHERE c IN ({vals})"
        tokens = list(m._scan_sql(sql))
        # the scanner (standard quoting) may differ; the real guard is mysql_literal_end
        pos = sql.index("(") + 1
        for _ in self.PAYLOADS:
            pos += mysql_literal_end(sql[pos:])
            sql_rest = sql[pos:]
            pos += 2 if sql_rest.startswith(", ") else 0
        self.assertEqual(sql[pos:], ")")
        self.assertTrue(tokens)

    def test_excel_values_mysql_closed(self):
        out = G._format_excel_sql_values(None, ["x\\", "a'b\\", "CORP\\nuser"], "MySQL")
        self.assertEqual(out, "'x\\\\', 'a''b\\\\', 'CORP\\\\nuser'")

    def test_excel_numbers_untouched(self):
        self.assertEqual(G._format_excel_sql_values(None, [1.0, 2.5, 7], "MySQL"), "1, 2.5, 7")


class EquivalenceTests(unittest.TestCase):
    def test_non_mysql_identical_to_old(self):
        rnd = random.Random(7)
        alphabet = "ab'\\\"%_ \n;#-x1"
        for _ in range(2000):
            s = "".join(rnd.choice(alphabet) for _ in range(rnd.randint(0, 12)))
            for db in (None, "", "Oracle", "PostgreSQL", "Microsoft SQL Server", "SQLite"):
                self.assertEqual(m.format_sql_value(s, db), old_format(s), (s, db))
                self.assertEqual(m.escape_sql_string_body(s, db), s.replace("'", "''"))

    def test_mysql_no_backslash_identical_to_old(self):
        for s in ["", "abc", "O'Brien", "''", "a b"]:
            self.assertEqual(m.format_sql_value(s, "MySQL"), old_format(s))

    def test_non_strings_same_for_mysql(self):
        for v in (None, float("nan"), 3, 3.0, 2.5, True, False):
            self.assertEqual(
                m.format_sql_value(v, "MySQL"),
                old_format(v) if not isinstance(v, bool) else ("1" if v else "0"),
            )


class LiteralDbTypeTests(unittest.TestCase):
    def test_no_method_none(self):
        self.assertIsNone(m.literal_db_type(object()))

    def test_uses_method(self):
        class F:
            def _sql_identifier_db_type(self):
                return "MySQL"

        self.assertEqual(m.literal_db_type(F()), "MySQL")


class CallSiteTests(unittest.TestCase):
    """Static guard: every live caller passes db_type."""

    @classmethod
    def setUpClass(cls):
        with open(SRC_PATH, encoding="utf-8") as fh:
            cls.tree = ast.parse(fh.read())

    def _calls(self, names):
        for node in ast.walk(self.tree):
            if isinstance(node, ast.Call):
                f = node.func
                n = f.id if isinstance(f, ast.Name) else getattr(f, "attr", None)
                if n in names:
                    yield node

    def test_all_callers_pass_db_type(self):
        # (function, minimum positional args that include db_type)
        need = {
            "format_sql_value": 2,
            "format_sql_value_list": 2,
            "render_table_variables": 3,
            "_format_excel_sql_values": 2,
        }
        bad = []
        src = open(SRC_PATH, encoding="utf-8").read()
        self.assertEqual(len(re.findall(r"\bshow_table_data_selection_dialog\b", src)), 0)
        for node in self._calls(set(need)):
            f = node.func
            n = f.id if isinstance(f, ast.Name) else f.attr
            ok = len(node.args) >= need[n] or any(k.arg == "db_type" for k in node.keywords)
            if not ok:
                bad.append((n, node.lineno))
        self.assertEqual(bad, [], f"callers missing db_type: {bad}")


class NotInVariantTests(unittest.TestCase):
    def test_spacing_case_newline(self):
        for sql in (
            "SELECT 1 WHERE a  NOT   IN (1) AND a IN (2)",
            "SELECT 1 WHERE a not\nin (1) AND a in (2)",
            "SELECT 1 WHERE a NOT\tIN (1) AND a IN (2)",
        ):
            found = G._detect_sql_in_lists_ex(sql)
            self.assertEqual([i["negated"] for i in found], [True, False], sql)
            self.assertEqual(found[0]["column"], "a")
            neg = G._replace_column_in_list(sql, "a", "9", True)
            pos = G._replace_column_in_list(sql, "a", "9", False)
            self.assertIn("(9)", neg)
            self.assertIn("(2)", neg)
            self.assertIn("(1)", pos)
            self.assertNotEqual(neg, pos)

    def test_detect_wrapper_has_no_negated_key(self):
        for item in G._detect_sql_in_lists("SELECT 1 WHERE a NOT IN (1)"):
            self.assertNotIn("negated", item)

    def test_not_in_before_in_same_column_both_modes(self):
        sql = "SELECT * FROM t WHERE acc NOT IN (999) AND acc IN (1,2,3)"
        gui = G.__new__(G)
        gui.sql_template = sql
        gui._excel_parameter_values = {}
        both = gui._render_sql_template(
            {
                "IN acc": (G.IN_COLUMN_PARAMETER, "'A'"),
                "NOT IN acc": (G.IN_COLUMN_PARAMETER, "'B'"),
            }
        )
        self.assertEqual(both, "SELECT * FROM t WHERE acc NOT IN ('B') AND acc IN ('A')")

    def test_first_in_list_not_in_subquery_leading(self):
        gui = G.__new__(G)
        gui.sql_template = "NOT IN (SELECT 1)"
        gui._excel_parameter_values = {}
        try:
            out = gui._render_sql_template({"__FIRST_IN_LIST__": ("First", "'Z'")})
        except ValueError:
            return  # no usable list -> refused, not corrupted
        self.assertEqual(out, "NOT IN (SELECT 1)")

    def test_first_in_list_after_not_in_with_spacing(self):
        gui = G.__new__(G)
        gui.sql_template = "SELECT 1 WHERE a NOT\n  IN (1) AND b in (2)"
        gui._excel_parameter_values = {}
        out = gui._render_sql_template({"__FIRST_IN_LIST__": ("First", "'Z'")})
        self.assertEqual(out, "SELECT 1 WHERE a NOT\n  IN (1) AND b in ('Z')")

    def test_legacy_key_in_only_not_in_present_raises(self):
        gui = G.__new__(G)
        gui.sql_template = "SELECT 1 WHERE a NOT IN (1)"
        gui._excel_parameter_values = {}
        with self.assertRaises(ValueError):
            gui._render_sql_template({"IN a": (G.IN_COLUMN_PARAMETER, "'A'")})

    def test_key_parts_edge(self):
        self.assertEqual(G._in_list_key_parts('IN "my col"'), ('"my col"', False))
        self.assertEqual(G._in_list_key_parts("NOT IN t.c"), ("t.c", True))


class _V:
    def __init__(self, value=""):
        self.value = value

    def get(self):
        return self.value

    def set(self, value):
        self.value = value


class SelectColumnRealCodeTests(unittest.TestCase):
    """Click a column in the real Load Excel dialog: which IN list gets the values."""

    SQL = "SELECT * FROM t WHERE acc NOT IN (999) AND acc IN (1,2,3)"
    COLUMNS = {"first": ["0"], "acc": ["7"], "other": ["8"]}

    def _open(self):
        stub = G.__new__(G)
        stub.sql_context = _Editor(self.SQL)
        stub.sql_template = None
        stub._excel_parameter_values = {}
        stub._excel_parameterized_sql = None
        stub.debug_mode = _V(False)
        dialog = ValueDialogs.of(self).open_load_excel(stub, self.COLUMNS)
        return stub, dialog

    def _select(self, start_choice, clicked):
        _stub, dialog = self._open()
        dialog.set_parameter(start_choice)
        dialog.pick(clicked)
        return dialog.parameter(), dialog

    def test_in_stays_in(self):
        got, dialog = self._select("acc IN (...)", "acc")
        self.assertEqual(got, "acc IN (...)")
        self.assertEqual(dialog.values(), ["7"])

    def test_not_in_stays_not_in(self):
        got, _ = self._select("acc NOT IN (...)", "acc")
        self.assertEqual(got, "acc NOT IN (...)")

    def test_nonmatching_current_prefers_in(self):
        self.SQL = "SELECT * FROM t WHERE acc NOT IN (999) AND acc IN (1,2,3) AND z IN (1)"
        got, _ = self._select("z IN (...)", "acc")
        self.assertEqual(got, "acc IN (...)")

    def test_no_match_keeps_current_no_tuple_error(self):
        got, _ = self._select("acc IN (...)", "other")
        self.assertEqual(got, "acc IN (...)")

    def test_value_lands_in_chosen_list(self):
        stub, dialog = self._open()
        dialog.set_parameter("acc NOT IN (...)")
        dialog.pick("acc")
        dialog.tick("7")
        with mock.patch.object(m, "messagebox") as mb:
            dialog.press(LOAD_CONFIRM)
        mb.showwarning.assert_not_called()
        self.assertEqual(
            stub.sql_context.content, "SELECT * FROM t WHERE acc NOT IN ('7') AND acc IN (1,2,3)"
        )


class _Editor:
    def __init__(self, content):
        self.content = content

    def get(self, *_args):
        return self.content

    def delete(self, *_args):
        self.content = ""

    def insert(self, _index, value):
        self.content += value


if __name__ == "__main__":
    unittest.main()
