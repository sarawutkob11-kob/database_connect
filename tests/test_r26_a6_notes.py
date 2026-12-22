"""R26-T13 (A6): characterization tests for AC-50 / AC-51 (behavior kept, Q9).

The comment check on _discard_session_connection is added with the app change.
"""

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import database_connect_gui as m  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class StripTerminatorOracleCharacterization(unittest.TestCase):
    """AC-50: terminator is stripped for non-block CREATE FUNCTION / TRIGGER."""

    def test_create_function_using_drops_semicolon(self):
        sql = "CREATE FUNCTION f(x NUMBER) RETURN NUMBER USING impl_t;"
        self.assertEqual(
            m.strip_sql_terminator(sql),
            "CREATE FUNCTION f(x NUMBER) RETURN NUMBER USING impl_t",
        )

    def test_trigger_call_drops_semicolon(self):
        sql = "CREATE TRIGGER trg BEFORE INSERT ON t FOR EACH ROW CALL p(1, 2);"
        self.assertEqual(
            m.strip_sql_terminator(sql),
            "CREATE TRIGGER trg BEFORE INSERT ON t FOR EACH ROW CALL p(1, 2)",
        )

    def test_plsql_block_keeps_semicolon(self):
        sql = "BEGIN\n  NULL;\nEND;"
        self.assertEqual(m.strip_sql_terminator(sql), sql)


class PickInListChoiceQuotedColumnCharacterization(unittest.TestCase):
    """AC-51: t."Acc" does not match Excel column acc (existing behavior)."""

    def test_quoted_qualified_column_not_matched(self):
        choices = {'t."Acc" IN (...)': ('t."Acc"', False)}
        self.assertEqual(m.pick_in_list_choice(choices, "x", "acc"), "x")

    def test_plain_qualified_column_matched(self):
        choices = {"t.acc IN (...)": ("t.acc", False)}
        self.assertEqual(m.pick_in_list_choice(choices, "x", "acc"), "t.acc IN (...)")


class DiscardSessionConnectionComment(unittest.TestCase):
    """AC-10: the last `except Exception:` has a comment explaining it."""

    def test_last_except_has_comment(self):
        import ast

        path = os.path.join(ROOT, "database_connect_gui.py")
        with open(path, encoding="utf-8") as f:
            source = f.read()
        lines = source.splitlines()
        func = next(
            n
            for n in ast.walk(ast.parse(source))
            if isinstance(n, ast.FunctionDef) and n.name == "_discard_session_connection"
        )
        handlers = [n for n in ast.walk(func) if isinstance(n, ast.ExceptHandler)]
        last = max(handlers, key=lambda h: h.lineno)
        # handler line itself or the lines before the first body statement
        window = lines[last.lineno - 1 : last.body[0].lineno - 1]
        self.assertTrue(any("#" in ln for ln in window), window)


class DesignNotesPresent(unittest.TestCase):
    def test_design_md_records_ac50_and_ac51(self):
        with open(os.path.join(ROOT, "docs", "design.md"), encoding="utf-8") as f:
            text = f.read()
        self.assertIn("AC-50", text)
        self.assertIn("AC-51", text)
        self.assertIn("strip_sql_terminator", text)
        self.assertIn("pick_in_list_choice", text)


if __name__ == "__main__":
    unittest.main()
