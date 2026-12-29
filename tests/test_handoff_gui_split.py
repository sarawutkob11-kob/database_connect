"""Structure tests for the handoff glue split (T3: AC-1, 3, 4, 5, 6).

AC-7 (whole suite count) is checked by running the full discover command.
Only a temp-free, in-memory copy of the app module is loaded; no Tk root,
files, database or network are touched.
"""

import ast
import importlib.util
import os
import subprocess
import sys
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import database_connect_gui as app  # noqa: E402
import handoff_gui  # noqa: E402
import handoff_windows  # noqa: E402

CONSTANTS = (
    "HANDOFF_POLL_MS",
    "_HANDOFF_MESSAGES",
    "_HANDOFF_GROUP_OK",
    "_HANDOFF_SWITCHED",
    "_HANDOFF_RESTORED",
    "_HANDOFF_NOT_FOUND_SWITCHED",
    "_HANDOFF_SWITCH_FAILED",
    "_HANDOFF_SWITCH_FAILED_CLOSED",
    "_HANDOFF_SWITCH_FAILED_CLOSE_PENDING",
    "_HANDOFF_RESTORE_FAILED",
)
METHODS = (
    "start_handoff_listener",
    "stop_handoff_listener",
    "_poll_handoff",
    "_drain_handoff",
    "_handoff_may_apply",
    "_handoff_ui_blocked",
    "_apply_handoff_request",
    "_handoff_form_snapshot",
    "_handoff_restore_form",
    "_handoff_switch_profile",
    "_handoff_switch_took_effect",
    "_handoff_restore_profile",
    "_raise_main_window",
    "_report_handoff",
    "_handoff_log",
)
HOOKS = ("_native_dialog_open", "_handoff_usable_groups")
# State the mixin keeps on its host; D4 may give it defaults (AC-39)
STATE = (
    "_handoff_close_pending",
    "_handoff_commit",
    "_handoff_connection_closed",
    "_handoff_dispatcher",
    "_handoff_note",
    "_handoff_server",
    "_handoff_switching",
)


class TestAc1Structure(unittest.TestCase):
    def test_counts(self) -> None:
        self.assertEqual(len(CONSTANTS), 10)
        self.assertEqual(len(METHODS), 15)

    def test_names_live_in_mixin_only(self) -> None:
        mixin_vars = vars(handoff_gui.HandoffGlueMixin)
        main_vars = vars(app.DatabaseConnectorGUI)
        for name in CONSTANTS + METHODS:
            with self.subTest(name=name):
                self.assertIn(name, mixin_vars)
                self.assertNotIn(name, main_vars)

    def test_main_class_inherits_mixin(self) -> None:
        self.assertTrue(issubclass(app.DatabaseConnectorGUI, handoff_gui.HandoffGlueMixin))
        self.assertIs(app.HandoffGlueMixin, handoff_gui.HandoffGlueMixin)

    def test_no_duplicate_non_dunder_names(self) -> None:
        def public(cls: type) -> set:
            return {n for n in vars(cls) if not (n.startswith("__") and n.endswith("__"))}

        dup = public(handoff_gui.HandoffGlueMixin) & public(app.DatabaseConnectorGUI)
        self.assertEqual(dup, set())

    def test_hooks_only_in_main_class(self) -> None:
        for name in HOOKS:
            with self.subTest(name=name):
                self.assertNotIn(name, vars(handoff_gui.HandoffGlueMixin))
                self.assertIn(name, vars(app.DatabaseConnectorGUI))
                self.assertFalse(hasattr(handoff_gui.HandoffGlueMixin, name))

    def test_mixin_has_nothing_else_public(self) -> None:
        extra = (
            {
                n
                for n in vars(handoff_gui.HandoffGlueMixin)
                if not (n.startswith("__") and n.endswith("__"))
            }
            - set(CONSTANTS)
            - set(METHODS)
            - set(STATE)
        )
        self.assertEqual(extra, set())


class TestAc3NoForbiddenImports(unittest.TestCase):
    def setUp(self) -> None:
        with open(os.path.join(ROOT, "handoff_gui.py"), encoding="utf-8") as f:
            self.tree = ast.parse(f.read())

    def test_no_import_of_main_module(self) -> None:
        for node in ast.walk(self.tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    self.assertNotEqual(alias.name.split(".")[0], "database_connect_gui")
            elif isinstance(node, ast.ImportFrom):
                self.assertNotEqual((node.module or "").split(".")[0], "database_connect_gui")

    def test_no_from_import_of_handoff_windows(self) -> None:
        for node in ast.walk(self.tree):
            if isinstance(node, ast.ImportFrom):
                self.assertNotEqual((node.module or "").split(".")[0], "handoff_windows")

    def test_no_dynamic_import_of_main_module(self) -> None:
        for node in ast.walk(self.tree):
            if isinstance(node, ast.Call):
                fn = node.func
                name = fn.id if isinstance(fn, ast.Name) else getattr(fn, "attr", "")
                if name in ("__import__", "import_module"):
                    for arg in node.args:
                        if isinstance(arg, ast.Constant):
                            self.assertNotIn("database_connect_gui", str(arg.value))


class TestAc4BlockedByNativeDialogInSecondCopy(unittest.TestCase):
    NAME = "_dbc_copy_for_handoff_split_test"

    def setUp(self) -> None:
        spec = importlib.util.spec_from_file_location(
            self.NAME, os.path.join(ROOT, "database_connect_gui.py")
        )
        self.copy = importlib.util.module_from_spec(spec)
        sys.modules[self.NAME] = self.copy
        self.addCleanup(sys.modules.pop, self.NAME, None)
        spec.loader.exec_module(self.copy)
        self.assertIsNot(self.copy, app)
        self.assertIs(sys.modules["database_connect_gui"], app)

        self.root = mock.Mock()
        self.root.grab_current.return_value = None
        self.gui = self.copy.DatabaseConnectorGUI.__new__(self.copy.DatabaseConnectorGUI)
        self.gui.root = self.root
        self.gui._is_busy = lambda: False
        self.gui._poll_root = lambda: self.root

    def test_depth_one_blocks(self) -> None:
        self.assertEqual(self.copy._native_dialog_depth, 0)
        self.copy._native_dialog_depth = 1
        try:
            self.assertTrue(self.gui._handoff_ui_blocked())
        finally:
            self.copy._native_dialog_depth = 0

    def test_depth_zero_does_not_block(self) -> None:
        # control: proves the True above comes from the copy's own counter
        with mock.patch.object(self.copy, "_thread_has_native_dialog", return_value=False):
            self.assertFalse(self.gui._handoff_ui_blocked())

    def test_original_module_counter_is_independent(self) -> None:
        self.copy._native_dialog_depth = 1
        try:
            self.assertEqual(app._native_dialog_depth, 0)
        finally:
            self.copy._native_dialog_depth = 0


class TestAc5StandaloneImport(unittest.TestCase):
    def test_import_does_not_load_main_module(self) -> None:
        code = "import sys, handoff_gui; " "print('database_connect_gui' in sys.modules)"
        result = subprocess.run(
            [sys.executable, "-c", code],
            cwd=ROOT,
            capture_output=True,
            text=True,
            timeout=60,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.strip(), "False")


class TestAc6HandoffWindowsShared(unittest.TestCase):
    def test_same_module_object(self) -> None:
        self.assertIs(app.handoff_windows, handoff_windows)
        self.assertIs(handoff_gui.handoff_windows, handoff_windows)


if __name__ == "__main__":
    unittest.main()
