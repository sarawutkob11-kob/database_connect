"""Round 26 / T23 (C5): runtime state defaults - checks not in test_r26_t23_attr_defaults.

- group (a) getattr(self, X, default) fallbacks are gone from database_connect_gui.py
- class-level runtime defaults are immutable (None / bool / int / str)
- _init_runtime_state() is plain Python (no Tk) and its grid state equals the builder's
- a bare stub behaves the same as with the old fallbacks (popup cascade, deferred reset)
"""

import ast
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import database_connect_gui as app  # noqa: E402
from test_r26_t23_attr_defaults import (  # noqa: E402
    EXPECTED_DEFAULTS,
    GROUP_C,
    _class_level_defaults,
    _class_node,
    _method,
    _self_assigns,
)

SRC_PATH = os.path.join(os.path.dirname(__file__), "..", "database_connect_gui.py")

GROUP_A = {k for k, v in EXPECTED_DEFAULTS.items() if not isinstance(v, (list, dict, set))}
GROUP_B = {k for k, v in EXPECTED_DEFAULTS.items() if isinstance(v, (list, dict, set))}


def _getattr_self_names(tree):
    out = set()
    for n in ast.walk(tree):
        if (
            isinstance(n, ast.Call)
            and isinstance(n.func, ast.Name)
            and n.func.id in ("getattr", "hasattr")
            and len(n.args) >= 2
            and isinstance(n.args[0], ast.Name)
            and n.args[0].id == "self"
            and isinstance(n.args[1], ast.Constant)
        ):
            out.add(n.args[1].value)
    return out


def _bare():
    return app.DatabaseConnectorGUI.__new__(app.DatabaseConnectorGUI)


class FallbackRemovalTests(unittest.TestCase):
    def test_no_group_a_getattr_or_hasattr_left(self):
        left = _getattr_self_names(_class_node()) & GROUP_A
        self.assertEqual(sorted(left), [])

    def test_group_b_names_have_no_class_level_default(self):
        # mutable defaults must be per instance (shared class list = shared state)
        self.assertFalse(GROUP_B & set(_class_level_defaults(_class_node())))

    def test_group_c_hasattr_guards_still_present(self):
        names = _getattr_self_names(_class_node())
        self.assertTrue(GROUP_C <= names, GROUP_C - names)


class ClassDefaultTests(unittest.TestCase):
    def test_runtime_class_defaults_are_immutable(self):
        cls = app.DatabaseConnectorGUI
        defaults = _class_level_defaults(_class_node())
        rts = set(_self_assigns(_method(_class_node(), "_init_runtime_state")))
        for name in sorted(GROUP_A):
            with self.subTest(name=name):
                self.assertIn(name, defaults)
                self.assertNotIn(name, rts)
                self.assertIsInstance(getattr(cls, name), (type(None), bool, int, str))

    def test_bare_stub_has_no_instance_state(self):
        gui = _bare()
        self.assertEqual(vars(gui), {})
        self.assertIsNone(gui._active_profile)
        self.assertIsNone(gui.current_widget)
        self.assertIsNone(gui._rg_info)
        self.assertIsNone(gui.sync_status_label)


class InitRuntimeStateTests(unittest.TestCase):
    def test_body_uses_no_tk_or_root(self):
        body = ast.unparse(_method(_class_node(), "_init_runtime_state"))
        for word in ("tk.", "ttk.", "self.root", "self._main_root", "messagebox"):
            with self.subTest(word=word):
                self.assertNotIn(word, body)

    def test_runs_without_tk(self):
        gui = _bare()
        with mock.patch.object(app, "tk") as tk_mod, mock.patch.object(app, "ttk") as ttk_mod:
            gui._init_runtime_state()
        self.assertEqual(tk_mod.mock_calls, [])
        self.assertEqual(ttk_mod.mock_calls, [])
        self.assertFalse(hasattr(gui, "root"))

    def test_results_grid_state_matches_builder_literal(self):
        cls = _class_node()
        rts = _self_assigns(_method(cls, "_init_runtime_state"))["_results_grid_state"]
        builder_values = [
            v
            for f in cls.body
            if isinstance(f, ast.FunctionDef) and f.name != "_init_runtime_state"
            for k, v in _self_assigns(f).items()
            if k == "_results_grid_state" and isinstance(v, ast.Dict)  # skip state["x"] = ...
        ]
        self.assertTrue(builder_values)
        for v in builder_values:
            self.assertEqual(ast.literal_eval(v), ast.literal_eval(rts))

    def test_fresh_dict_per_instance(self):
        a, b = _bare(), _bare()
        a._init_runtime_state()
        b._init_runtime_state()
        self.assertIsNot(a._results_grid_state, b._results_grid_state)
        self.assertIsNot(a._results_grid_state["sets"], b._results_grid_state["sets"])
        self.assertEqual(a._excel_selected_values, [])


class SameBehaviourAsOldFallbackTests(unittest.TestCase):
    def test_popup_cascade_starts_at_zero_and_wraps(self):
        gui = _bare()
        seen = []
        for _ in range(9):
            gui._popup_cascade = (gui._popup_cascade + 1) % 8
            seen.append(gui._popup_cascade)
        self.assertEqual(seen, [0, 1, 2, 3, 4, 5, 6, 7, 0])
        self.assertEqual(app.DatabaseConnectorGUI._popup_cascade, -1)

    def test_instance_assignment_does_not_leak_to_class_or_other_instances(self):
        a, b = _bare(), _bare()
        a._batch_running = True
        a._active_profile = "P1"
        self.assertFalse(b._batch_running)
        self.assertIsNone(b._active_profile)
        self.assertFalse(app.DatabaseConnectorGUI._batch_running)

    def test_reuse_last_run_results_on_bare_stub(self):
        gui = _bare()
        jobs = [{"name": "a"}]
        self.assertIs(gui._reuse_last_run_results(jobs), jobs)

    def test_run_target_none_on_bare_stub(self):
        gui = _bare()
        self.assertIsNone(gui._run_target)


if __name__ == "__main__":
    unittest.main()
