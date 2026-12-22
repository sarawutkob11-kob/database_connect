import ast
import re
import unittest
from pathlib import Path

import database_connect_gui as g

SRC = Path(g.__file__).read_text(encoding="utf-8")


def _inline(table, col):
    t = table.upper().replace(" ", "_").replace("-", "_")
    c = col.upper().replace(" ", "_").replace("-", "_")
    return "{TABLE_" + t + "_" + c + "}"


class TableVariableNameGolden(unittest.TestCase):
    def test_matches_old_inline_formula(self):
        for table in ("my table", "sch.tbl-1", "MiXeD", "T"):
            for col in ("col a", "co-l", "Col_1", "x y-z"):
                self.assertEqual(g.table_variable_name(table, col), _inline(table, col))

    def test_known_values(self):
        self.assertEqual(g.table_variable_name("my table", "a-b"), "{TABLE_MY_TABLE_A_B}")
        self.assertEqual(g.table_variable_name("sch.tbl-1", "c d"), "{TABLE_SCH.TBL_1_C_D}")


class NoInlineTableVarBuild(unittest.TestCase):
    def test_no_inline_fstring_outside_helper(self):
        tree = ast.parse(SRC)
        bad = []
        for fn in ast.walk(tree):
            if isinstance(fn, ast.FunctionDef) and fn.name == "table_variable_name":
                continue
        helper = [
            n
            for n in ast.walk(tree)
            if isinstance(n, ast.FunctionDef) and n.name == "table_variable_name"
        ][0]
        skip = {id(x) for x in ast.walk(helper)}
        for n in ast.walk(tree):
            if isinstance(n, ast.JoinedStr) and id(n) not in skip:
                first = n.values[0] if n.values else None
                if isinstance(first, ast.Constant) and "{TABLE_" in str(first.value):
                    bad.append(n.lineno)
        self.assertEqual(bad, [])

    def test_no_regex_match_in_source_text(self):
        hits = [m.start() for m in re.finditer(r'f"\{\{TABLE_', SRC)]
        self.assertEqual(len(hits), 1)


if __name__ == "__main__":
    unittest.main()
