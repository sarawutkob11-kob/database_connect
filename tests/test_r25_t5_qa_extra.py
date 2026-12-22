"""R25-T5 QA extra: literal escaping safety, old/new equivalence, NOT IN variants."""

import ast
import os
import random
import re
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import database_connect_gui as m  # noqa: E402
from database_connect_gui import DatabaseConnectorGUI as G  # noqa: E402

SRC_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                        "database_connect_gui.py")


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
                        out.append(body[i + 1]); i += 2
                    elif body[i] == "'":
                        out.append("'"); i += 2
                    else:
                        out.append(body[i]); i += 1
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
            self.assertEqual(m.format_sql_value(v, "MySQL"), old_format(v) if not isinstance(v, bool) else ("1" if v else "0"))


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
        need = {"format_sql_value": 2, "format_sql_value_list": 2,
                "render_table_variables": 3, "_format_excel_sql_values": 2}
        bad = []
        # show_table_data_selection_dialog is never called (dead code): skipped
        dead = set()
        for fn in ast.walk(self.tree):
            if isinstance(fn, ast.FunctionDef) and fn.name == "show_table_data_selection_dialog":
                dead.update(id(n) for n in ast.walk(fn))
        src = open(SRC_PATH, encoding="utf-8").read()
        self.assertEqual(len(re.findall(r"show_table_data_selection_dialog\(", src)), 1)
        for node in self._calls(set(need)):
            if id(node) in dead:
                continue
            f = node.func
            n = f.id if isinstance(f, ast.Name) else f.attr
            ok = len(node.args) >= need[n] or any(k.arg == "db_type" for k in node.keywords)
            if n == "format_sql_value" and isinstance(f, ast.Name) and node.args and False:
                ok = True
            if not ok:
                bad.append((n, node.lineno))
        # show_table_data_selection_dialog is dead code (never called) - ignored if so
        self.assertEqual(bad, [], f"callers missing db_type: {bad}")


class NotInVariantTests(unittest.TestCase):
    def test_spacing_case_newline(self):
        for sql in ("SELECT 1 WHERE a  NOT   IN (1) AND a IN (2)",
                    "SELECT 1 WHERE a not\nin (1) AND a in (2)",
                    "SELECT 1 WHERE a NOT\tIN (1) AND a IN (2)"):
            found = G._detect_sql_in_lists_ex(sql)
            self.assertEqual([i["negated"] for i in found], [True, False], sql)
            self.assertEqual(found[0]["column"], "a")
            neg = G._replace_column_in_list(sql, "a", "9", True)
            pos = G._replace_column_in_list(sql, "a", "9", False)
            self.assertIn("(9)", neg); self.assertIn("(2)", neg); self.assertIn("(1)", pos)
            self.assertNotEqual(neg, pos)

    def test_detect_wrapper_has_no_negated_key(self):
        for item in G._detect_sql_in_lists("SELECT 1 WHERE a NOT IN (1)"):
            self.assertNotIn("negated", item)

    def test_not_in_before_in_same_column_both_modes(self):
        sql = "SELECT * FROM t WHERE acc NOT IN (999) AND acc IN (1,2,3)"
        gui = G.__new__(G)
        gui.sql_template = sql
        gui._excel_parameter_values = {}
        both = gui._render_sql_template({
            "IN acc": (G.IN_COLUMN_PARAMETER, "'A'"),
            "NOT IN acc": (G.IN_COLUMN_PARAMETER, "'B'"),
        })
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
        self.assertEqual(G._in_list_key_parts('NOT IN t.c'), ("t.c", True))


class _V:
    def __init__(self, value=""):
        self.value = value

    def get(self):
        return self.value

    def set(self, value):
        self.value = value


class SelectColumnRealCodeTests(unittest.TestCase):
    """Runs the real nested select_column of load_excel_template_dialog (stubbed widgets)."""

    SQL = "SELECT * FROM t WHERE acc NOT IN (999) AND acc IN (1,2,3)"

    def _select(self, start_choice, clicked):
        import inspect
        import textwrap
        tree = ast.parse(textwrap.dedent(inspect.getsource(G.load_excel_template_dialog)))
        fn = next(n for n in ast.walk(tree)
                  if isinstance(n, ast.FunctionDef) and n.name == "select_column")
        choices = {}
        for item in G._detect_sql_in_lists_ex(self.SQL):
            kind = "NOT IN" if item["negated"] else "IN"
            choices.setdefault(f"{item['column']} {kind} (...)", (item["column"], item["negated"]))
        param, col = _V(start_choice), _V("")
        calls = []
        search = _V("")
        factory = ast.parse("def _f(column_var, load_column_values, values_search, "
                            "parameter_var, in_list_choices, render_values, re):\n"
                            "    return select_column\n")
        factory.body[0].body.insert(0, fn)
        ast.fix_missing_locations(factory)
        ns = {}
        exec(compile(factory, "<sc>", "exec"), vars(m).copy(), ns)
        sc = ns["_f"](col, lambda c: calls.append(c), search, param, choices,
                      lambda: calls.append("render"), re)
        sc(clicked)
        return param.get(), choices, calls

    def test_in_stays_in(self):
        got, _, calls = self._select("acc IN (...)", "acc")
        self.assertEqual(got, "acc IN (...)")
        self.assertIn("render", calls)

    def test_not_in_stays_not_in(self):
        got, _, _ = self._select("acc NOT IN (...)", "acc")
        self.assertEqual(got, "acc NOT IN (...)")

    def test_nonmatching_current_prefers_in(self):
        self.SQL = "SELECT * FROM t WHERE acc NOT IN (999) AND acc IN (1,2,3) AND z IN (1)"
        got, _, _ = self._select("z IN (...)", "acc")
        self.assertEqual(got, "acc IN (...)")

    def test_no_match_keeps_current_no_tuple_error(self):
        got, _, _ = self._select("acc IN (...)", "other")
        self.assertEqual(got, "acc IN (...)")

    def test_value_lands_in_chosen_list(self):
        sql = "SELECT * FROM t WHERE acc NOT IN (999) AND acc IN (1,2,3)"
        _, choices, _ = self._select("acc NOT IN (...)", "acc")
        col, neg = choices["acc NOT IN (...)"]
        self.assertEqual(G._replace_column_in_list(sql, col, "'A'", neg),
                         "SELECT * FROM t WHERE acc NOT IN ('A') AND acc IN (1,2,3)")
        col, neg = choices["acc IN (...)"]
        self.assertEqual(G._replace_column_in_list(sql, col, "'A'", neg),
                         "SELECT * FROM t WHERE acc NOT IN (999) AND acc IN ('A')")

    def test_quoted_and_dotted_columns(self):
        for col in ('t.acc', '"Acc"'):
            ch = {f"{col} IN (...)": (col, False)}
            self.assertEqual(m.pick_in_list_choice(ch, "x", "acc"), f"{col} IN (...)")


if __name__ == "__main__":
    unittest.main()
