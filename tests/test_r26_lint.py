"""Round 26 T10 (A3): AST lint checks (E402 / local imports / F541 / F841).

Pure source analysis: nothing is imported except in the final smoke test.
Files checked: database_connect_gui.py, handoff_*.py and the new modules
sql_classify.py, sql_reset.py, ui_theme.py, pg_session.py (skipped when absent).
"""

from __future__ import annotations

import ast
import io
import subprocess
import sys
import tokenize
import unittest
from pathlib import Path
from typing import Dict, List

ROOT = Path(__file__).resolve().parent.parent

EXTRA_MODULES = ("sql_classify.py", "sql_reset.py", "ui_theme.py", "pg_session.py")

# Allowlists: {(file name, "reason")} -- an import that truly must sit mid-file.
# Key = (file name, imported module name). Keep empty unless a real need exists
# and the source line carries an explanatory comment.
E402_ALLOWLIST: Dict[tuple, str] = {}

# Names flagged by the review as unused locals (T10).
UNUSED_NAMES = ("preset_path", "val", "fg")


def target_files() -> List[Path]:
    files = [ROOT / "database_connect_gui.py"]
    files += sorted(ROOT.glob("handoff_*.py"))
    files += [ROOT / n for n in EXTRA_MODULES]
    return [p for p in files if p.is_file()]


def parse(path: Path) -> ast.Module:
    return ast.parse(path.read_text(encoding="utf-8"), filename=str(path))


def _is_docstring(node: ast.stmt) -> bool:
    return (
        isinstance(node, ast.Expr)
        and isinstance(node.value, ast.Constant)
        and isinstance(node.value.value, str)
    )


def _import_names(node: ast.stmt) -> List[str]:
    if isinstance(node, ast.Import):
        return [a.name for a in node.names]
    if isinstance(node, ast.ImportFrom):
        return [node.module or ""]
    return []


def find_e402(tree: ast.Module, name: str) -> List[str]:
    """Module-level imports placed after real code (pycodestyle E402)."""
    out: List[str] = []
    seen_code = False

    def visit(stmts: List[ast.stmt]) -> None:
        nonlocal seen_code
        for node in stmts:
            if isinstance(node, (ast.Import, ast.ImportFrom)):
                if seen_code:
                    for mod in _import_names(node):
                        if (name, mod) not in E402_ALLOWLIST:
                            out.append(
                                f"{name}:{node.lineno}: module-level "
                                f"import '{mod}' after code (E402)"
                            )
            elif isinstance(node, ast.Try):
                visit(node.body)
                for h in node.handlers:
                    visit(h.body)
                visit(node.orelse)
                visit(node.finalbody)
            elif isinstance(node, ast.If):
                visit(node.body)
                visit(node.orelse)
            elif _is_docstring(node) or isinstance(node, ast.Pass):
                continue
            elif isinstance(node, ast.Assign) and all(
                isinstance(t, ast.Name) and t.id.startswith("__") and t.id.endswith("__")
                for t in node.targets
            ):
                continue
            else:
                seen_code = True

    visit(tree.body)
    return out


def _function_nodes(tree: ast.AST):
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            yield node


def find_local_imports(tree: ast.Module, name: str, modules) -> List[str]:
    """Imports of the given modules inside function bodies (any alias)."""
    out: List[str] = []
    for fn in _function_nodes(tree):
        for node in ast.walk(fn):
            if isinstance(node, (ast.Import, ast.ImportFrom)):
                for mod in _import_names(node):
                    if mod.split(".")[0] in modules:
                        alias = ""
                        if isinstance(node, ast.Import):
                            alias = ",".join(a.asname or "" for a in node.names if a.name == mod)
                        out.append(
                            f"{name}:{node.lineno}: 'import {mod}"
                            f"{' as ' + alias if alias else ''}' inside "
                            f"function {fn.name}()"
                        )
    return sorted(set(out), key=lambda s: int(s.split(":")[1]))


def find_f541(tree: ast.Module, name: str, source: str = "") -> List[str]:
    """f-strings without any placeholder (pyflakes F541).

    Token based: implicit concatenation ("a" f"b" f"{x}") is merged into one
    JoinedStr by the AST, so each f-string piece is inspected via tokenize.
    ``tree`` is unused (kept for a uniform finder signature).
    """
    if not source:
        return []
    out = []
    depth = 0
    start_line = 0
    has_field = False
    for tok in tokenize.generate_tokens(io.StringIO(source).readline):
        if tok.type == tokenize.FSTRING_START:
            if depth == 0:
                start_line, has_field = tok.start[0], False
            depth += 1
        elif tok.type == tokenize.FSTRING_END:
            depth -= 1
            if depth == 0 and not has_field:
                out.append(f"{name}:{start_line}: f-string without placeholder (F541)")
        elif depth and tok.type == tokenize.OP and tok.string == "{":
            has_field = True
    return out


def find_unused(tree: ast.Module, name: str, names=UNUSED_NAMES) -> List[str]:
    """Listed names bound in a function but never read there (F841)."""
    out = []
    for fn in _function_nodes(tree):
        stored: Dict[str, int] = {}
        loaded = set()
        for node in ast.walk(fn):
            if isinstance(node, ast.Name) and node.id in names:
                if isinstance(node.ctx, ast.Store):
                    stored.setdefault(node.id, node.lineno)
                else:
                    loaded.add(node.id)
        for ident, line in stored.items():
            if ident not in loaded:
                out.append(
                    f"{name}:{line}: local '{ident}' assigned but never "
                    f"used in {fn.name}() (F841)"
                )
    return sorted(set(out), key=lambda s: int(s.split(":")[1]))


def _collect(finder, *args) -> List[str]:
    out: List[str] = []
    for path in target_files():
        if finder is find_f541:
            out += finder(None, path.name, path.read_text(encoding="utf-8"))
        else:
            out += finder(parse(path), path.name, *args)
    return out


def _fmt(items: List[str]) -> str:
    return f"{len(items)} violation(s):\n  " + "\n  ".join(items)


class CheckerSelfTest(unittest.TestCase):
    """The checkers themselves must detect what they claim to."""

    def test_e402(self):
        src = "import os\nx = 1\nimport sys\ntry:\n    import json\nexcept Exception:\n    pass\n"
        self.assertEqual(len(find_e402(ast.parse(src), "m.py")), 2)
        ok = '"""doc"""\nimport os\n__all__ = []\ntry:\n    import json\nexcept ImportError:\n    pass\nimport sys\n'
        self.assertEqual(find_e402(ast.parse(ok), "m.py"), [])

    def test_local_imports(self):
        src = "def f():\n    import time\n    import re as _re\n    import os\n"
        found = find_local_imports(ast.parse(src), "m.py", ("time", "re"))
        self.assertEqual(len(found), 2)

    @unittest.skipUnless(
        hasattr(tokenize, "FSTRING_START"), "tokenize.FSTRING_START needs Python >= 3.12"
    )
    def test_f541(self):
        src = "a = f'x'\nb = f'{a}'\nc = f'{a:>10}'\nd = f'{a:{a}}'\n"
        self.assertEqual(len(find_f541(None, "m.py", src)), 1)
        cat = "x = ('a'\n     f'b'\n     f'{x}')\n"
        self.assertEqual(len(find_f541(None, "m.py", cat)), 1)

    def test_unused(self):
        src = (
            "def f():\n    val = 1\n    fg = 2\n    return fg\n"
            "def g():\n    for _ in []:\n        pass\n"
        )
        found = find_unused(ast.parse(src), "m.py")
        self.assertEqual(len(found), 1)
        self.assertIn("'val'", found[0])


class AppLint(unittest.TestCase):
    def test_target_files_found(self):
        names = [p.name for p in target_files()]
        self.assertIn("database_connect_gui.py", names)

    def test_no_e402_mid_file_imports(self):
        v = _collect(find_e402)
        self.assertEqual(v, [], _fmt(v))

    def test_no_function_local_import_time_or_re(self):
        v = _collect(find_local_imports, ("time", "re"))
        self.assertEqual(v, [], _fmt(v))

    @unittest.skipUnless(
        hasattr(tokenize, "FSTRING_START"), "tokenize.FSTRING_START needs Python >= 3.12"
    )
    def test_no_f_string_without_placeholder(self):
        v = _collect(find_f541)
        self.assertEqual(v, [], _fmt(v))

    def test_no_unused_preset_path_val_fg(self):
        v = _collect(find_unused)
        self.assertEqual(v, [], _fmt(v))

    def test_no_trailing_whitespace_in_multiline_sql_literals(self):
        """T11/AC-7: multi-line SQL literals have no line ending in whitespace."""
        import re

        v = []
        for path in target_files():
            tree = ast.parse(path.read_text(encoding="utf-8"))
            for n in ast.walk(tree):
                if (
                    isinstance(n, ast.Constant)
                    and isinstance(n.value, str)
                    and "\n" in n.value
                    and re.search(r"\b(SELECT|FROM)\b", n.value)
                ):
                    # last segment is indent before the closing quotes
                    for ln in n.value.split("\n")[:-1]:
                        if ln != ln.rstrip():
                            v.append(f"{path.name}:{n.lineno}: {ln!r}")
        self.assertEqual(v, [], "\n".join(v))

    def test_sqlserver_databases_sql_unchanged(self):
        src = (ROOT / "database_connect_gui.py").read_text(encoding="utf-8")
        lits = [
            n.value
            for n in ast.walk(ast.parse(src))
            if isinstance(n, ast.Constant)
            and isinstance(n.value, str)
            and "sys.databases" in n.value
        ]
        self.assertEqual(len(lits), 1)
        self.assertEqual(
            " ".join(lits[0].split()),
            "SELECT name FROM sys.databases WHERE state_desc = 'ONLINE' ORDER BY name",
        )

    def test_import_app_module_no_error(self):
        proc = subprocess.run(
            [sys.executable, "-c", "import database_connect_gui"],
            cwd=str(ROOT),
            capture_output=True,
            text=True,
            timeout=120,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr[-1500:])


if __name__ == "__main__":
    unittest.main()
