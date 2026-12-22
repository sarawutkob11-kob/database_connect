"""Round 26 T18: sql_reset.py holds SqlInListResetMixin, mixed into DatabaseConnectorGUI."""

import ast
import json
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
for _path in (ROOT, ROOT / "tests"):
    if str(_path) not in sys.path:
        sys.path.insert(0, str(_path))

import database_connect_gui as app  # noqa: E402
import sql_reset  # noqa: E402
from handoff_gui import HandoffGlueMixin  # noqa: E402
from test_r26_module_surface import SQL_RESET_CLASS_NAMES  # noqa: E402

KEPT_IN_MAIN = (
    "_sql_identifier_db_type",
    "_render_sql_template",
    "reset_single_parameter",
    "reset_all_parameters",
    "show_reset_parameter_dialog",
)
PLSQL_BLOCK = ("_PLSQL_PREFIX_WORDS", "_PLSQL_HEADERS", "_PLSQL_HEADER_REASONS")


def _public_and_private(cls):
    return {n for n in vars(cls) if not (n.startswith("__") and n.endswith("__"))}


class SqlResetMixin(unittest.TestCase):
    def test_bases_in_order(self):
        bases = app.DatabaseConnectorGUI.__bases__
        self.assertEqual(bases, (HandoffGlueMixin, sql_reset.SqlInListResetMixin))

    def test_no_name_clash_between_mixins(self):
        clash = _public_and_private(HandoffGlueMixin) & _public_and_private(
            sql_reset.SqlInListResetMixin
        )
        self.assertEqual(clash, set())

    def test_main_class_does_not_redefine_mixin_members(self):
        again = _public_and_private(app.DatabaseConnectorGUI) & _public_and_private(
            sql_reset.SqlInListResetMixin
        )
        self.assertEqual(again, set())

    def test_listed_names_come_from_mixin(self):
        for name in SQL_RESET_CLASS_NAMES:
            self.assertIn(name, vars(sql_reset.SqlInListResetMixin), name)

    def test_kept_members_stay_in_main_class(self):
        for name in KEPT_IN_MAIN:
            self.assertIn(name, vars(app.DatabaseConnectorGUI), name)
            self.assertNotIn(name, vars(sql_reset.SqlInListResetMixin), name)

    def test_plsql_block_moves_together(self):
        for name in PLSQL_BLOCK:
            self.assertIn(name, vars(sql_reset.SqlInListResetMixin), name)
        reasons = sql_reset.SqlInListResetMixin._PLSQL_HEADER_REASONS
        self.assertEqual(reasons["ELSIF"], reasons["IF"])
        self.assertEqual(reasons["WHEN"], reasons["CASE"])
        self.assertEqual(reasons["CONTINUE"], reasons["EXIT"])

    def test_gui_inherits_same_objects(self):
        gui, mixin = app.DatabaseConnectorGUI, sql_reset.SqlInListResetMixin
        self.assertIs(gui._RESET_WRITE_WORDS, mixin._RESET_WRITE_WORDS)
        self.assertEqual(gui.IN_COLUMN_PARAMETER, mixin.IN_COLUMN_PARAMETER)

    def test_helper_still_works_through_gui(self):
        found = app.DatabaseConnectorGUI._detect_sql_in_lists("SELECT 1 FROM t WHERE a IN (1, 2)")
        self.assertTrue(found)


class SqlResetImports(unittest.TestCase):
    def test_imports_only_sql_classify_among_local_modules(self):
        tree = ast.parse((ROOT / "sql_reset.py").read_text(encoding="utf-8"))
        modules = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                modules.update(a.name.split(".")[0] for a in node.names)
            elif isinstance(node, ast.ImportFrom):
                modules.add((node.module or "").split(".")[0])
        self.assertNotIn("database_connect_gui", modules)
        self.assertNotIn("tkinter", modules)
        self.assertNotIn("handoff_gui", modules)
        self.assertIn("sql_classify", modules)

    def test_import_does_not_pull_gui_or_tk(self):
        code = (
            "import sys, json; sys.path.insert(0, sys.argv[1]); import sql_reset; "
            "print(json.dumps(['database_connect_gui' in sys.modules, 'tkinter' in sys.modules]))"
        )
        out = subprocess.run(
            [sys.executable, "-I", "-c", code, str(ROOT)],
            capture_output=True,
            text=True,
            check=True,
        )
        self.assertEqual(json.loads(out.stdout.strip()), [False, False])


if __name__ == "__main__":
    unittest.main()
