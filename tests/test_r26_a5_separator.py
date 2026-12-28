"""Round 26 T12 (A5): SEPARATOR_LINE constant + equal-valued colour/font constants."""

from __future__ import annotations

import ast
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
SRC = (ROOT / "database_connect_gui.py").read_text(encoding="utf-8")
TREE = ast.parse(SRC)
EQ150 = "=" * 150


def _mod():
    import database_connect_gui as m

    return m


def _is_mult(n):
    if isinstance(n, ast.BinOp) and isinstance(n.op, ast.Mult):
        vals = [getattr(n.left, "value", None), getattr(n.right, "value", None)]
        return "=" in vals and 150 in vals
    return False


def _fstring_eq150_sites(tree):
    """Line numbers of f-string fields whose expression is "=" * 150."""
    return [
        fv.lineno
        for js in ast.walk(tree)
        if isinstance(js, ast.JoinedStr)
        for fv in js.values
        if isinstance(fv, ast.FormattedValue) and _is_mult(fv.value)
    ]


class SeparatorConstant(unittest.TestCase):
    def test_value(self):
        self.assertEqual(_mod().SEPARATOR_LINE, EQ150)
        self.assertEqual(len(_mod().SEPARATOR_LINE), 150)

    def test_defined_once_as_literal_mult_only(self):
        mults = [n for n in ast.walk(TREE) if _is_mult(n)]
        self.assertEqual(len(mults), 1)  # only the definition
        self.assertEqual(SRC.count("SEPARATOR_LINE: Final[str]"), 1)

    def test_no_fstring_equals_150_left(self):
        # AST based, so quote style / spacing (black) cannot hide a regression.
        self.assertEqual(_fstring_eq150_sites(TREE), [])

    def test_fstring_detector_catches_reintroduced_expression(self):
        """Self-check: put `"=" * 150` back into a copy of the source."""
        for expr in ('"=" * 150', "'='*150", '"="  *  150', "150 * '='"):
            mutated = SRC + '\n_x = f"{' + expr + '}\\n"\n'
            sites = _fstring_eq150_sites(ast.parse(mutated))
            self.assertEqual(len(sites), 1, expr)
        # and a plain (non f-string) copy is caught by the mult count check
        plain = ast.parse(SRC + '\n_y = "=" * 150\n')
        self.assertEqual(len([n for n in ast.walk(plain) if _is_mult(n)]), 2)

    def test_use_count_16(self):
        # 14 from R26 + 2 in the S1 "Export Stopped" log
        uses = [
            n
            for n in ast.walk(TREE)
            if isinstance(n, ast.Name) and n.id == "SEPARATOR_LINE" and isinstance(n.ctx, ast.Load)
        ]
        self.assertEqual(len(uses), 16)

    def test_every_use_yields_same_text_as_old_expression(self):
        """Evaluate each enclosing str expression; it must be one of the old shapes."""
        parents = {}
        for p in ast.walk(TREE):
            for c in ast.iter_child_nodes(p):
                parents[c] = p
        allowed = {EQ150 + "\n", EQ150 + "\n\n", "\n" + EQ150 + "\n", "\n" + EQ150, EQ150}
        checked = 0
        for n in ast.walk(TREE):
            if not (
                isinstance(n, ast.Name) and n.id == "SEPARATOR_LINE" and isinstance(n.ctx, ast.Load)
            ):
                continue
            top = n
            while isinstance(parents.get(top), (ast.JoinedStr, ast.FormattedValue, ast.BinOp)):
                top = parents[top]
            expr = ast.Expression(top)
            ast.fix_missing_locations(expr)
            val = eval(compile(expr, "<e>", "eval"), {"SEPARATOR_LINE": EQ150})
            self.assertIn(val, allowed, f"line {n.lineno}")
            checked += 1
        self.assertEqual(checked, 16)

    def test_behaviour_modification_success_log(self):
        m = _mod()
        gui = mock.MagicMock()
        gui.results_text = mock.MagicMock()
        with mock.patch.object(m.messagebox, "showinfo"):  # no real modal dialog
            m.DatabaseConnectorGUI.on_modification_success(
                gui, 3, "UPDATE t SET a=1", mock.MagicMock()
            )
        calls = [c.args[1] for c in gui.results_text.insert.call_args_list]
        self.assertEqual(calls[0], EQ150 + "\n")
        self.assertIn("MODIFY" if False else "UPDATE", calls[1])
        self.assertEqual(calls[2], EQ150 + "\n\n")

    def test_behaviour_query_error_log(self):
        m = _mod()
        gui = mock.MagicMock()
        gui._connected_password_for.return_value = None
        gui.results_text = mock.MagicMock()
        with mock.patch.object(m.messagebox, "showerror"):
            m.DatabaseConnectorGUI.on_query_error(gui, "boom", mock.MagicMock())
        calls = [c.args[1] for c in gui.results_text.insert.call_args_list]
        self.assertEqual(calls[0], "❌ QUERY ERROR\n")
        self.assertEqual(calls[1], EQ150 + "\n\n")
        self.assertEqual(calls[2], "Error: boom\n\n")


class EqualValuedConstants(unittest.TestCase):
    def test_values_unchanged(self):
        m = _mod()
        self.assertEqual(m.UI_FONT_TITLE, ("Segoe UI Semibold", 13))
        self.assertEqual(m.UI_FONT_SEMI, ("Segoe UI Semibold", 10))
        self.assertEqual(m.UI_FONT_MONO, ("Consolas", 10))
        self.assertEqual(m.UI_FONT_SM, ("Segoe UI", 9))
        self.assertEqual(m.UI["muted"], "#64748B")
        self.assertEqual(m.UI["primary_soft"], "#EFF6FF")

    def test_constants_defined_before_use_at_module_level(self):
        defs = {}
        for n in TREE.body:
            if isinstance(n, ast.Assign):
                for t in n.targets:
                    if isinstance(t, ast.Name):
                        defs.setdefault(t.id, n.lineno)
            elif isinstance(n, ast.AnnAssign) and isinstance(n.target, ast.Name):
                defs.setdefault(n.target.id, n.lineno)
        # first use inside a def body is fine; module/class-level uses must follow the def
        for cls in [n for n in TREE.body if isinstance(n, ast.ClassDef)]:
            for stmt in cls.body:
                if isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    continue
                for n in ast.walk(stmt):
                    if isinstance(n, ast.Name) and n.id in (
                        "SEPARATOR_LINE",
                        "UI_FONT_TITLE",
                        "UI_FONT_SEMI",
                        "UI_FONT_MONO",
                        "UI_FONT_SM",
                    ):
                        self.assertLess(defs[n.id], n.lineno)

    def test_no_old_literals_at_replaced_sites(self):
        self.assertEqual(SRC.count('_step_font = ("Segoe UI Semibold", 10)'), 0)
        self.assertEqual(SRC.count('font=("Segoe UI Semibold", 13)'), 0)


if __name__ == "__main__":
    unittest.main()
