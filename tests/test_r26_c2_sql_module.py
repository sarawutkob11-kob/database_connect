"""Round 26 T17: sql_classify.py is a standalone module re-exported by the main file."""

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
import sql_classify  # noqa: E402
from test_r26_module_surface import SQL_CLASSIFY_NAMES  # noqa: E402

KEPT_IN_MAIN = ("ALLOW_MULTI_STATEMENT_SQL", "_discard_session_connection", "log_suppressed")
EXTRA_MOVED = (
    "_SQL_BEGIN_TXN_WORDS",
    "_SQL_CTE_WRITE_COMMANDS",
    "_is_cte_body_open",
    "_WHERE_MAIN_COMMANDS",
    "_WHERE_SUPPORTED_COMMANDS",
    "_WHERE_SET_OPERATORS",
    "_WHERE_TAIL_PAIRS",
    "_WHERE_TAIL_WORDS",
)


def _moved_names():
    return [n for n in SQL_CLASSIFY_NAMES if n not in KEPT_IN_MAIN] + list(EXTRA_MOVED)


class SqlClassifyModule(unittest.TestCase):
    def test_import_does_not_pull_gui_or_tk(self):
        code = (
            "import sys, json; sys.path.insert(0, sys.argv[1]); import sql_classify; "
            "print(json.dumps(['database_connect_gui' in sys.modules, 'tkinter' in sys.modules]))"
        )
        out = subprocess.run(
            [sys.executable, "-I", "-c", code, str(ROOT)],
            capture_output=True,
            text=True,
            check=True,
        ).stdout
        self.assertEqual(json.loads(out), [False, False])

    def test_main_reexports_same_objects(self):
        for name in _moved_names():
            with self.subTest(name=name):
                self.assertTrue(hasattr(sql_classify, name))
                self.assertIs(getattr(app, name), getattr(sql_classify, name))

    def test_assess_sql_identity(self):
        self.assertIs(app.assess_sql, sql_classify.assess_sql)
        self.assertIs(app.SqlRisk, sql_classify.SqlRisk)

    def test_kept_names_stay_in_main_only(self):
        for name in KEPT_IN_MAIN:
            with self.subTest(name=name):
                self.assertTrue(hasattr(app, name))
                self.assertFalse(hasattr(sql_classify, name))

    def test_assess_sql_still_works(self):
        result = app.assess_sql("SELECT 1 FROM dual")
        self.assertEqual(result.risk, sql_classify.SqlRisk.READ_ONLY)

    def test_module_does_not_import_forbidden_modules(self):
        tree = ast.parse((ROOT / "sql_classify.py").read_text(encoding="utf-8"))
        imported = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                imported.update(a.name.split(".")[0] for a in node.names)
            elif isinstance(node, ast.ImportFrom):
                imported.add((node.module or "").split(".")[0])
        for bad in ("database_connect_gui", "tkinter", "handoff_gui"):
            self.assertNotIn(bad, imported)

    def test_does_not_call_changes_session_state(self):
        tree = ast.parse((ROOT / "sql_classify.py").read_text(encoding="utf-8"))
        callers = [
            f.name
            for f in ast.walk(tree)
            if isinstance(f, ast.FunctionDef)
            and any(
                isinstance(c, ast.Call)
                and isinstance(c.func, ast.Name)
                and c.func.id == "changes_session_state"
                for c in ast.walk(f)
            )
        ]
        self.assertEqual(callers, [])


if __name__ == "__main__":
    unittest.main()
