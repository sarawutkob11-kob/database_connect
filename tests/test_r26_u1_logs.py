"""Round 26 T29 (U1b): AST check -- no print() in app source files.

Covers database_connect_gui.py, handoff_*.py (incl. handoff_gui.py) and the
new modules sql_classify.py, sql_reset.py, ui_theme.py (skipped if absent).
Allowlist is empty on purpose (design: security requirement U1 item 10).
"""

from __future__ import annotations

import ast
import unittest
from pathlib import Path
from typing import Dict, List

ROOT = Path(__file__).resolve().parent.parent

EXTRA_MODULES = ("sql_classify.py", "sql_reset.py", "ui_theme.py")

# {(file name, line)}: reason.  Must stay empty (U1 item 10).
PRINT_ALLOWLIST: Dict[tuple, str] = {}


def target_files() -> List[Path]:
    files = [ROOT / "database_connect_gui.py"]
    files += sorted(ROOT.glob("handoff_*.py"))
    files += [ROOT / n for n in EXTRA_MODULES]
    return [p for p in files if p.is_file()]


def find_prints(tree: ast.AST, name: str) -> List[str]:
    out = []
    for node in ast.walk(tree):
        if (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id == "print"
            and (name, node.lineno) not in PRINT_ALLOWLIST
        ):
            out.append(f"{name}:{node.lineno}: print() call")
    return sorted(out, key=lambda s: int(s.split(":")[1]))


class NoPrintAst(unittest.TestCase):
    def test_checker_detects_print(self):
        found = find_prints(ast.parse("def f():\n    print('x')\n"), "m.py")
        self.assertEqual(found, ["m.py:2: print() call"])

    def test_allowlist_is_empty(self):
        self.assertEqual(PRINT_ALLOWLIST, {})

    def test_handoff_files_covered(self):
        names = [p.name for p in target_files()]
        self.assertIn("database_connect_gui.py", names)
        if (ROOT / "handoff_gui.py").is_file():
            self.assertIn("handoff_gui.py", names)

    # T29: remove expectedFailure after fix
    @unittest.expectedFailure
    def test_no_print_in_app_files(self):
        v: List[str] = []
        for path in target_files():
            tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
            v += find_prints(tree, path.name)
        self.assertEqual(v, [], f"{len(v)} print() call(s):\n  " + "\n  ".join(v))


if __name__ == "__main__":
    unittest.main()
