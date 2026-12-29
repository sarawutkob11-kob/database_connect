"""Round 26 / T23 (C5) tests, written BEFORE the change.

Attributes of DatabaseConnectorGUI that are first assigned outside __init__ must
get a default from construction: immutable defaults as class attributes (group a),
mutable ones in _init_runtime_state() called first in __init__ (group b); names
whose "not set yet" state is meaningful (hasattr) stay untouched (group c).

Part 1 (pass now): current fallback behaviour on a bare GUI.__new__ stub.
Part 2 (after T23): AST checks of the new structure and default values.
"""

import ast
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import database_connect_gui as app  # noqa: E402

SRC_PATH = os.path.join(os.path.dirname(__file__), "..", "database_connect_gui.py")

# Group (c): hasattr() distinguishes "not created yet" -> must stay unset until built.
# (hasattr sites: script_groups ~5306, _log_lock ~8790, _rg_tree ~9339/9357)
GROUP_C = {"script_groups", "_log_lock", "_rg_tree"}

# Names first assigned outside __init__ today (AST scan of the current file).
# Design says 39; the scan finds 40 (see report).
FOUND_OUTSIDE_INIT = {
    "_active_profile",
    "_batch_popups",
    "_batch_running",
    "_cancelling",  # T43, class-level default
    "_connect_closing",  # T41, class-level default
    "_connecting",  # T41, class-level default
    "_dbg_details_btn",
    "_excel_selected_values",
    "_job_run_buttons",
    "_jobs_save_blocked",
    "_last_run_results",
    "_log_buffer",
    "_log_dir",
    "_log_lock",
    "_popup_cascade",
    "_profile_load_ok",
    "_profiles_save_blocked",
    "_reset_after_id",
    "_results_grid_state",
    "_results_text_raw_insert",
    "_rg_export_csv_btn",
    "_rg_export_xlsx_btn",
    "_rg_info",
    "_rg_next_btn",
    "_rg_page_label",
    "_rg_prev_btn",
    "_rg_set_box",
    "_rg_set_btn",
    "_rg_set_menu",
    "_rg_set_var",
    "_rg_tree",
    "_run_lock_extra",
    "_run_target",
    "_script_groups_backup_done",
    "_script_groups_refresh",
    "_script_groups_save_blocked",
    "_script_groups_select",
    "_script_groups_window",
    "current_widget",
    "script_groups",
    "sqlserver_odbc_driver",
}

# Defaults = the fallbacks the code uses today (getattr(self, X, <default>)).
EXPECTED_DEFAULTS = {
    "_active_profile": None,
    "_batch_popups": [],
    "_batch_running": False,
    "_cancelling": False,
    "_connect_closing": None,
    "_connecting": False,
    "_jobs_save_blocked": False,
    "_last_run_results": None,
    "_popup_cascade": -1,
    "_profiles_save_blocked": False,
    "_reset_after_id": None,
    "_results_text_raw_insert": None,
    "_run_lock_extra": [],
    "_job_run_buttons": [],
    "_run_target": None,
    "_script_groups_backup_done": False,
    "_script_groups_refresh": None,
    "_script_groups_save_blocked": False,
    "_script_groups_select": None,
    "_script_groups_window": None,
    "sqlserver_odbc_driver": "",
}


def _class_node():
    with open(SRC_PATH, encoding="utf-8") as fh:
        tree = ast.parse(fh.read())
    return next(
        n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == "DatabaseConnectorGUI"
    )


def _self_assigns(func):
    """name -> value node (or None) for every self.X assignment inside func."""
    out = {}
    for n in ast.walk(func):
        if isinstance(n, ast.Assign):
            targets, value = n.targets, n.value
        elif isinstance(n, ast.AnnAssign):
            targets, value = [n.target], n.value
        else:
            continue
        for tg in targets:
            for x in ast.walk(tg):
                if (
                    isinstance(x, ast.Attribute)
                    and isinstance(x.value, ast.Name)
                    and x.value.id == "self"
                ):
                    out.setdefault(x.attr, value)
    return out


def _method(cls, name):
    return next((n for n in cls.body if isinstance(n, ast.FunctionDef) and n.name == name), None)


def _class_level_defaults(cls):
    out = {}
    for n in cls.body:
        if isinstance(n, ast.Assign):
            for t in n.targets:
                if isinstance(t, ast.Name):
                    out[t.id] = n.value
        elif isinstance(n, ast.AnnAssign) and isinstance(n.target, ast.Name):
            out[n.target.id] = n.value
    return out


def _construction_methods(cls):
    """__init__ and every self._build_*() it calls, directly or through another one."""
    found, waiting = {}, ["__init__"]
    while waiting:
        name = waiting.pop()
        func = _method(cls, name)
        if func is None or name in found:
            continue
        found[name] = func
        for n in ast.walk(func):
            if (
                isinstance(n, ast.Attribute)
                and n.attr.startswith("_build_")
                and isinstance(n.value, ast.Name)
                and n.value.id == "self"
            ):
                waiting.append(n.attr)
    return found


def _first_assigned_outside_init(cls):
    construction = _construction_methods(cls)
    init_names = set()
    for func in construction.values():
        init_names |= set(_self_assigns(func))
    found = {}
    for f in cls.body:
        if isinstance(f, ast.FunctionDef) and f.name not in (*construction, "_init_runtime_state"):
            for k in _self_assigns(f):
                found.setdefault(k, f.name)
    return {k: v for k, v in found.items() if k not in init_names}


def _bare():
    return app.DatabaseConnectorGUI.__new__(app.DatabaseConnectorGUI)


class CurrentBehaviourTests(unittest.TestCase):
    """Pass before and after T23."""

    def test_scan_finds_only_known_names_plus_new_ones_never_fewer_than_group_c(self):
        # Before the fix the scan result equals the recorded list; after the fix the
        # scan result shrinks (names moved to __init__/_init_runtime_state/class level).
        found = set(_first_assigned_outside_init(_class_node()))
        self.assertTrue(found <= FOUND_OUTSIDE_INIT, found - FOUND_OUTSIDE_INIT)
        self.assertTrue(GROUP_C <= FOUND_OUTSIDE_INIT)

    def test_reuse_last_run_results_without_attribute_returns_jobs(self):
        gui = _bare()
        jobs = [{"name": "a"}]
        self.assertIs(gui._reuse_last_run_results(jobs), jobs)

    def test_reuse_last_run_results_with_none_returns_jobs(self):
        gui = _bare()
        gui._last_run_results = None
        jobs = [{"name": "a"}]
        self.assertIs(gui._reuse_last_run_results(jobs), jobs)

    def test_cancel_deferred_reset_without_attribute_is_noop(self):
        gui = _bare()
        gui.root = mock.Mock()
        gui._cancel_deferred_connection_reset()
        gui.root.after_cancel.assert_not_called()
        self.assertIsNone(gui._reset_after_id)

    def test_cancel_deferred_reset_cancels_pending_timer(self):
        gui = _bare()
        gui.root = mock.Mock()
        gui._reset_after_id = "after#1"
        gui._cancel_deferred_connection_reset()
        gui.root.after_cancel.assert_called_once_with("after#1")
        self.assertIsNone(gui._reset_after_id)

    def test_fallback_defaults_read_by_getattr_on_bare_stub(self):
        gui = _bare()
        for name, default in EXPECTED_DEFAULTS.items():
            with self.subTest(name=name):
                sentinel = object()
                value = getattr(gui, name, sentinel)
                # Either not set (fallback applies) or already the same default.
                if value is not sentinel:
                    self.assertEqual(value, default)

    def test_group_c_names_are_not_defined_on_bare_stub(self):
        # hasattr() distinguishes "not yet created" for these -> must stay unset.
        gui = _bare()
        for name in GROUP_C:
            with self.subTest(name=name):
                self.assertFalse(hasattr(gui, name))

    def test_group_c_is_not_added_to_class_or_runtime_state_after_fix_either(self):
        cls = _class_node()
        rts = _method(cls, "_init_runtime_state")
        covered = set(_class_level_defaults(cls))
        if rts is not None:
            covered |= set(_self_assigns(rts))
        self.assertFalse(GROUP_C & covered)


class AfterFixTests(unittest.TestCase):
    """Pass after T23."""

    def test_init_runtime_state_exists_and_called_before_any_widget(self):
        cls = _class_node()
        self.assertIsNotNone(_method(cls, "_init_runtime_state"), "missing _init_runtime_state")
        init = _method(cls, "__init__")
        body = [
            s
            for s in init.body
            if not (isinstance(s, ast.Expr) and isinstance(s.value, ast.Constant))
        ]
        first = body[0]
        self.assertTrue(
            isinstance(first, ast.Expr)
            and isinstance(first.value, ast.Call)
            and ast.unparse(first.value.func) == "self._init_runtime_state",
            ast.unparse(first),
        )

    def test_every_outside_init_attribute_has_a_default_or_is_group_c(self):
        cls = _class_node()
        rts = _method(cls, "_init_runtime_state")
        covered = set(_class_level_defaults(cls))
        if rts is not None:
            covered |= set(_self_assigns(rts))
        remaining = _first_assigned_outside_init(cls)
        missing = sorted(k for k in remaining if k not in covered and k not in GROUP_C)
        self.assertEqual(missing, [])

    def test_default_values_equal_old_fallbacks(self):
        cls = _class_node()
        defaults = dict(_class_level_defaults(cls))
        rts = _method(cls, "_init_runtime_state")
        if rts is not None:
            defaults.update(_self_assigns(rts))
        for name, expected in EXPECTED_DEFAULTS.items():
            with self.subTest(name=name):
                self.assertIn(name, defaults)
                self.assertEqual(ast.literal_eval(defaults[name]), expected)

    def test_immutable_defaults_visible_on_bare_stub(self):
        gui = _bare()
        for name, expected in EXPECTED_DEFAULTS.items():
            if isinstance(expected, (list, dict, set)):
                continue
            with self.subTest(name=name):
                self.assertTrue(hasattr(gui, name))
                self.assertEqual(getattr(gui, name), expected)

    def test_init_runtime_state_gives_fresh_mutable_lists(self):
        a, b = _bare(), _bare()
        self.assertTrue(hasattr(a, "_init_runtime_state"), "missing _init_runtime_state")
        a._init_runtime_state()
        b._init_runtime_state()
        for name, expected in EXPECTED_DEFAULTS.items():
            if isinstance(expected, list):
                with self.subTest(name=name):
                    self.assertEqual(getattr(a, name), [])
                    self.assertIsNot(getattr(a, name), getattr(b, name))
        for name in GROUP_C:
            self.assertFalse(hasattr(a, name), name)


if __name__ == "__main__":
    unittest.main()
