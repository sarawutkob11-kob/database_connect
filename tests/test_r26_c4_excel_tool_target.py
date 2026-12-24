"""Round 26 / T22 (C4): unit tests for DatabaseConnectorGUI._excel_tool_target.

Uses a GUI stub built with ``__new__`` (no Tk window) and a fake dialog that
records grab_set/focus_force calls, so no display, file or database is needed.
"""

import ast
import inspect
import os
import sys
import textwrap
import unittest
from typing import Any, Dict, List

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import database_connect_gui as app  # noqa: E402

GUI = app.DatabaseConnectorGUI

MAIN_CONTEXT = object()
MAIN_ROOT = object()
MAIN_TEMPLATE = "SELECT * FROM main WHERE x IN ({X})"
MAIN_RENDERED = "SELECT * FROM main WHERE x IN ('a')"


class ToolError(Exception):
    pass


class FakeDialog:
    def __init__(self, exists: bool = True) -> None:
        self.exists = exists
        self.calls: List[str] = []

    def winfo_exists(self) -> int:
        self.calls.append("winfo_exists")
        return 1 if self.exists else 0

    def grab_set(self) -> None:
        self.calls.append("grab_set")

    def focus_force(self) -> None:
        self.calls.append("focus_force")


def _stub() -> Any:
    stub = GUI.__new__(GUI)
    stub.sql_context = MAIN_CONTEXT
    stub.root = MAIN_ROOT
    stub.sql_template = MAIN_TEMPLATE
    stub._excel_parameter_values = {"X": ("{X}", "'a'")}
    stub._excel_parameterized_sql = MAIN_RENDERED
    return stub


def _state() -> Dict[str, Any]:
    return {
        "template": "DELETE FROM t WHERE id IN ({IDS})",
        "values": {"IDS": ("{IDS}", "1, 2")},
        "rendered": "DELETE FROM t WHERE id IN (1, 2)",
    }


class ExcelToolTargetTests(unittest.TestCase):
    def setUp(self) -> None:
        self.gui = _stub()
        self.main_values = self.gui._excel_parameter_values
        self.dialog = FakeDialog()
        self.query_text = object()
        self.state = _state()
        self.sync_calls: List[tuple] = []

    def _sync(self) -> None:
        # record what sync sees: root/context already swapped, state not yet set
        self.sync_calls.append((self.gui.root, self.gui.sql_context, self.gui.sql_template))

    def _target(self):
        return self.gui._excel_tool_target(self.dialog, self.query_text, self.state, self._sync)

    def assert_main_restored(self) -> None:
        self.assertIs(self.gui.sql_context, MAIN_CONTEXT)
        self.assertIs(self.gui.root, MAIN_ROOT)
        self.assertEqual(self.gui.sql_template, MAIN_TEMPLATE)
        self.assertEqual(self.gui._excel_parameter_values, {"X": ("{X}", "'a'")})
        self.assertIsNot(self.gui._excel_parameter_values, self.main_values)
        self.assertEqual(self.gui._excel_parameterized_sql, MAIN_RENDERED)

    def test_is_a_class_method(self) -> None:
        self.assertIn("_excel_tool_target", GUI.__dict__)

    def test_inside_body_targets_the_dialog(self) -> None:
        state_values = self.state["values"]
        with self._target():
            self.assertIs(self.gui.root, self.dialog)
            self.assertIs(self.gui.sql_context, self.query_text)
            self.assertEqual(self.gui.sql_template, self.state["template"])
            # T31: the tool gets an equal copy, not the dialog's own dict
            self.assertEqual(self.gui._excel_parameter_values, state_values)
            self.assertIsNot(self.gui._excel_parameter_values, state_values)
            self.assertEqual(self.gui._excel_parameterized_sql, self.state["rendered"])

    def test_sync_runs_after_swap_before_state_is_set(self) -> None:
        with self._target():
            pass
        self.assertEqual(self.sync_calls, [(self.dialog, self.query_text, MAIN_TEMPLATE)])

    def test_success_writes_tool_result_back_and_restores(self) -> None:
        with self._target():
            self.gui.sql_template = "NEW {A}"
            self.gui._excel_parameter_values = {"A": ("{A}", "9")}
            self.gui._excel_parameterized_sql = "NEW 9"
        self.assertEqual(self.state["template"], "NEW {A}")
        self.assertEqual(self.state["values"], {"A": ("{A}", "9")})
        self.assertEqual(self.state["rendered"], "NEW 9")
        self.assert_main_restored()
        self.assertEqual(self.dialog.calls, ["winfo_exists", "grab_set", "focus_force"])

    def test_written_back_values_is_a_copy(self) -> None:
        tool_values = {"A": ("{A}", "9")}
        with self._target():
            self.gui._excel_parameter_values = tool_values
        self.assertEqual(self.state["values"], tool_values)
        self.assertIsNot(self.state["values"], tool_values)

    def test_tool_raising_restores_all_and_skips_write_back(self) -> None:
        before = {k: v for k, v in self.state.items()}
        with self.assertRaises(ToolError):
            with self._target():
                self.gui.sql_template = "CHANGED"
                self.gui._excel_parameter_values = {"Z": ("{Z}", "0")}
                self.gui._excel_parameterized_sql = "CHANGED 0"
                raise ToolError("boom")
        self.assert_main_restored()
        self.assertEqual(self.state, before)
        self.assertEqual(self.dialog.calls, ["winfo_exists", "grab_set", "focus_force"])

    def test_t31_inplace_edit_then_raise_leaves_state_values_untouched(self) -> None:
        original = {"IDS": ("{IDS}", "1, 2")}
        values_obj = self.state["values"]
        with self.assertRaises(ToolError):
            with self._target():
                self.gui._excel_parameter_values["IDS"] = ("{IDS}", "999")
                self.gui._excel_parameter_values["LEAK"] = ("{LEAK}", "x")
                raise ToolError("boom")
        self.assertIs(self.state["values"], values_obj)
        self.assertEqual(self.state["values"], original)
        self.assertEqual(self.state["template"], _state()["template"])
        self.assertEqual(self.state["rendered"], _state()["rendered"])
        self.assert_main_restored()

    def test_t31_inplace_update_success_is_written_back(self) -> None:
        with self._target():
            self.gui._excel_parameter_values.update({"IDS": ("{IDS}", "7"), "N": ("{N}", "1")})
        self.assertEqual(self.state["values"], {"IDS": ("{IDS}", "7"), "N": ("{N}", "1")})
        self.assert_main_restored()

    def test_t31_other_state_keys_unaffected(self) -> None:
        self.state["extra"] = ["keep"]
        extra = self.state["extra"]
        with self._target():
            self.gui._excel_parameter_values["A"] = ("{A}", "1")
        self.assertIs(self.state["extra"], extra)
        self.assertEqual(self.state["extra"], ["keep"])

    def test_sync_raising_restores_all(self) -> None:
        def bad_sync() -> None:
            raise ToolError("sync")

        before = dict(self.state)
        body_ran = []
        with self.assertRaises(ToolError):
            with self.gui._excel_tool_target(self.dialog, self.query_text, self.state, bad_sync):
                body_ran.append(True)
        self.assertEqual(body_ran, [])
        self.assert_main_restored()
        self.assertEqual(self.state, before)
        self.assertIn("grab_set", self.dialog.calls)

    def test_destroyed_dialog_skips_grab_and_focus(self) -> None:
        self.dialog.exists = False
        with self._target():
            pass
        self.assert_main_restored()
        self.assertEqual(self.dialog.calls, ["winfo_exists"])

    def test_destroyed_dialog_and_raise(self) -> None:
        self.dialog.exists = False
        with self.assertRaises(ToolError):
            with self._target():
                raise ToolError("boom")
        self.assert_main_restored()
        self.assertEqual(self.dialog.calls, ["winfo_exists"])

    def test_nested_use_restores_each_level(self) -> None:
        inner_dialog = FakeDialog()
        inner_state = _state()
        with self._target():
            with self.gui._excel_tool_target(inner_dialog, "inner", inner_state, lambda: None):
                self.assertIs(self.gui.root, inner_dialog)
            self.assertIs(self.gui.root, self.dialog)
            self.assertIs(self.gui.sql_context, self.query_text)
        self.assert_main_restored()


class CallSitesTests(unittest.TestCase):
    """The three swap copies are gone; each caller is a single ``with`` block."""

    SITES = {
        "edit_job": ("load_excel_for_edit", "reset_parameter_for_edit"),
        "_edit_group_script_dialog": ("run_excel_tool",),
    }

    def _inner(self, method: str, name: str) -> ast.FunctionDef:
        tree = ast.parse(textwrap.dedent(inspect.getsource(getattr(GUI, method))))
        for node in ast.walk(tree):
            if isinstance(node, ast.FunctionDef) and node.name == name:
                return node
        raise AssertionError(f"{name} not found in {method}")

    def test_each_site_uses_excel_tool_target(self) -> None:
        for method, names in self.SITES.items():
            for name in names:
                with self.subTest(site=name):
                    func = self._inner(method, name)
                    body = [n for n in func.body if not isinstance(n, ast.Expr)]
                    self.assertEqual(len(body), 1)
                    self.assertIsInstance(body[0], ast.With)
                    call = body[0].items[0].context_expr
                    self.assertEqual(call.func.attr, "_excel_tool_target")
                    self.assertNotIn("backup_", ast.unparse(func))

    def test_state_swap_lives_only_in_excel_tool_target(self) -> None:
        source = inspect.getsource(GUI)
        self.assertEqual(source.count("backup_rendered = self._excel_parameterized_sql"), 1)


if __name__ == "__main__":
    unittest.main()
