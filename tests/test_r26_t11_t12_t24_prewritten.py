"""Round 26 pre-written tests for T11 (A4), T12 (A5), T24 (U4).

Lock tests pass now; tests marked expectedFailure start passing once the
developer applies the fix (remove the decorator then).
"""

import ast
import os
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC_PATH = os.path.join(ROOT, "database_connect_gui.py")
with open(SRC_PATH, encoding="utf-8") as _f:
    SRC = _f.read()
TREE = ast.parse(SRC)

SQL_EXPECTED = "SELECT name FROM sys.databases WHERE state_desc = 'ONLINE' ORDER BY name"


def _sqlserver_literals():
    out = []
    for n in ast.walk(TREE):
        if isinstance(n, ast.Constant) and isinstance(n.value, str) and "sys.databases" in n.value:
            out.append(n)
    return out


def _funcs(name):
    return [n for n in ast.walk(TREE) if isinstance(n, ast.FunctionDef) and n.name == name]


class T11SqlServerLiteral(unittest.TestCase):
    def test_sql_unchanged_after_whitespace_normalisation(self):
        lits = _sqlserver_literals()
        self.assertEqual(len(lits), 1)
        self.assertEqual(" ".join(lits[0].value.split()), SQL_EXPECTED)

    def test_no_trailing_whitespace_in_literal_lines(self):
        lit = _sqlserver_literals()[0]
        # last segment = indentation before closing quotes, not SQL text
        bad = [ln for ln in lit.value.split("\n")[:-1] if ln != ln.rstrip()]
        self.assertEqual(bad, [])


def _is_sep_mult(n):
    """True for '=' * 150 (any operand order) incl. inside f-strings."""
    if isinstance(n, ast.BinOp) and isinstance(n.op, ast.Mult):
        vals = [getattr(n.left, "value", None), getattr(n.right, "value", None)]
        return "=" in vals and 150 in vals
    return False


class T12Separator(unittest.TestCase):
    def test_separator_still_150_equals_visible_text(self):
        self.assertEqual(len("=" * 150), 150)
        mod = _load_module_names()
        if "SEPARATOR_LINE" in mod:
            self.assertEqual(mod["SEPARATOR_LINE"], "=" * 150)

    def test_ui_colour_dict_present_with_hex_values(self):
        with open(os.path.join(ROOT, "ui_theme.py"), encoding="utf-8") as f:
            ui_tree = ast.parse(f.read())
        ui = next(
            n
            for n in ui_tree.body
            if isinstance(n, ast.Assign) and any(getattr(t, "id", "") == "UI" for t in n.targets)
        )
        d = ast.literal_eval(ui.value)
        self.assertTrue(d)
        for k in ("primary", "card", "text", "border"):
            self.assertIn(k, d)
            self.assertRegex(d[k], r"^#[0-9a-fA-F]{6}$")

    def test_separator_use_count_unchanged(self):
        uses = 0
        for n in ast.walk(TREE):
            if _is_sep_mult(n) and n not in _sep_definition_nodes():
                uses += 1
            elif (
                isinstance(n, ast.Name) and n.id == "SEPARATOR_LINE" and isinstance(n.ctx, ast.Load)
            ):
                uses += 1
        self.assertEqual(uses, 14)

    def test_no_literal_equals_150_left(self):
        left = [
            n.lineno for n in ast.walk(TREE) if _is_sep_mult(n) and n not in _sep_definition_nodes()
        ]
        self.assertEqual(left, [])

    def test_separator_line_constant_defined(self):
        mod = _load_module_names()
        self.assertEqual(mod.get("SEPARATOR_LINE"), "=" * 150)


def _sep_definition_value_node():
    """Value node of the module-level SEPARATOR_LINE assignment (design: "=" * 150)."""
    for n in TREE.body:
        if isinstance(n, ast.AnnAssign) and getattr(n.target, "id", "") == "SEPARATOR_LINE":
            return n.value
        if isinstance(n, ast.Assign) and any(
            getattr(t, "id", "") == "SEPARATOR_LINE" for t in n.targets
        ):
            return n.value
    return None


def _sep_definition_nodes():
    node = _sep_definition_value_node()
    return [node] if node is not None else []


def _load_module_names():
    node = _sep_definition_value_node()
    if node is None:
        return {}
    expr = ast.Expression(node)
    ast.fix_missing_locations(expr)
    return {"SEPARATOR_LINE": eval(compile(expr, "<sep>", "eval"), {"__builtins__": {}})}


def _names_in(node):
    return {n.id for n in ast.walk(node) if isinstance(n, ast.Name)}


class T24UpdatePreview(unittest.TestCase):
    def _previews(self):
        fs = _funcs("update_preview")
        self.assertTrue(fs, "update_preview not found")
        return fs

    def test_update_preview_still_uses_other_state(self):
        # preview still driven by selections / column data
        for f in self._previews():
            names = _names_in(f)
            self.assertIn("column_data_dict", names)
            self.assertIn("preview_text", names)

    def test_selection_events_still_bound_to_update_preview(self):
        self.assertIn('column_listbox.bind("<<ListboxSelect>>", update_preview)', SRC)
        self.assertIn("update_preview()", SRC)

    def test_insert_and_save_mapping_still_reads_insert_mode_var(self):
        fs = _funcs("insert_and_save_mapping")
        self.assertTrue(fs)
        src = ast.get_source_segment(SRC, fs[0])
        self.assertIn("insert_mode_var.get()", src)

    def test_insert_mode_var_still_defined_for_radiobuttons(self):
        self.assertIn('insert_mode_var = tk.StringVar(value="raw")', SRC)
        self.assertIn("variable=insert_mode_var", SRC)

    # T11/T12/T24: remove expectedFailure after fix
    @unittest.expectedFailure
    def test_update_preview_does_not_reference_insert_mode(self):
        for f in self._previews():
            self.assertFalse({"insert_mode", "insert_mode_var"} & _names_in(f))

    # T11/T12/T24: remove expectedFailure after fix
    @unittest.expectedFailure
    def test_no_insert_mode_var_trace(self):
        self.assertNotIn("insert_mode_var.trace_add", SRC)


if __name__ == "__main__":
    unittest.main()
