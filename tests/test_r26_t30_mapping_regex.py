"""T30: insert_and_save_mapping must treat values as literal text, not regex replacement.

The function is a closure inside show_enhanced_table_data_selection_dialog, so
its source is extracted with ast and executed against stubs (no Tk, no real data).
"""

import ast
import os
import re
import tempfile
import types
import unittest

import database_connect_gui as app

SRC_PATH = app.__file__


def _load_closure(globs):
    with open(SRC_PATH, encoding="utf-8") as fh:
        source = fh.read()
    tree = ast.parse(source)
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef) and node.name == "insert_and_save_mapping":
            mod = ast.Module(body=[node], type_ignores=[])
            ns = dict(globs)
            exec(compile(mod, SRC_PATH, "exec"), ns)
            return ns["insert_and_save_mapping"]
    raise AssertionError("insert_and_save_mapping not found")


class FakeText:
    def __init__(self, text):
        self.text = text

    def index(self, _mark):
        return "end"

    def get(self, *_a):
        return self.text + "\n"

    def delete(self, *_a):
        self.text = ""

    def insert(self, pos, s):
        self.text = s if pos == 1.0 else self.text + s


class FakeListbox:
    def __init__(self, sel):
        self.sel = sel

    def curselection(self):
        return self.sel


class FakeVar:
    def __init__(self, v):
        self.v = v

    def get(self):
        return self.v


class _Msg:
    def __getattr__(self, _n):
        return lambda *a, **k: None


class _Dlg:
    def destroy(self):
        pass


def run_mapping(sql, values, db_type="MySQL"):
    """Run the real closure; return the resulting SQL text."""
    with tempfile.TemporaryDirectory():
        text = FakeText(sql)
        fake_self = types.SimpleNamespace(
            sql_context=text,
            db_type=FakeVar(db_type),
            saved_table_mappings={},
            save_table_mappings=lambda: None,
            auto_sync_enabled=FakeVar(False),
            _sql_identifier_db_type=lambda: db_type,
        )
        globs = dict(
            table_listbox=FakeListbox((0,)),
            column_listbox=FakeListbox((0,)),
            table_names=["T"],
            tables={"T": {"column_data": {"Col": values}}},
            insert_mode_var=FakeVar("literal"),
            self=fake_self,
            tk=types.SimpleNamespace(INSERT="insert", END="end"),
            messagebox=_Msg(),
            dialog=_Dlg(),
            format_sql_value=app.format_sql_value,
            literal_db_type=app.literal_db_type,
            re=re,
        )
        _load_closure(globs)()
        return text.text


DB_TYPES = ["MySQL", "Oracle", "PostgreSQL", "SQL Server"]


class MappingNormalValues(unittest.TestCase):
    def test_existing_equals_replaced(self):
        for db in DB_TYPES:
            self.assertEqual(
                run_mapping("select * from t where col = 'x'", ["abc"], db),
                "select * from t where col = 'abc'",
            )

    def test_existing_in_replaced_multi(self):
        for db in DB_TYPES:
            self.assertEqual(
                run_mapping("where col in ('a')", ["a", 2.0], db),
                "where col in ('a', 2)",
            )

    def test_bare_column_appended(self):
        for db in DB_TYPES:
            self.assertEqual(run_mapping("where col", ["abc"], db), "where col = 'abc'")
            self.assertEqual(run_mapping("where col", ["a", "b"], db), "where col in ('a', 'b')")

    def test_no_match_inserts(self):
        self.assertEqual(run_mapping("select 1", ["abc"]), "select 1col = 'abc' ")


class MappingSpecialValues(unittest.TestCase):
    def test_backslash_cond_branch(self):
        for db in ("Oracle", "PostgreSQL", "SQL Server"):
            self.assertEqual(run_mapping("where col = 'x'", ["a\\b"], db), "where col = 'a\\b'")

    def test_backslash_cond_branch_mysql(self):
        # MySQL doubles the backslash in the literal; the output must keep it as-is
        lit = app.format_sql_value("a\\b", "MySQL")
        self.assertEqual(run_mapping("where col = 'x'", ["a\\b"], "MySQL"), f"where col = {lit}")

    def test_group_ref_cond_branch(self):
        for db in DB_TYPES:
            lit = app.format_sql_value("\\1", db)
            self.assertEqual(run_mapping("where col = 'x'", ["\\1"], db), f"where col = {lit}")

    def test_g_ref_cond_branch(self):
        for db in DB_TYPES:
            lit = app.format_sql_value("\\g<0>", db)
            self.assertEqual(run_mapping("where col = 'x'", ["\\g<0>"], db), f"where col = {lit}")

    def test_special_bare_branch(self):
        for db in DB_TYPES:
            for v in ("a\\b", "\\1", "\\g<0>"):
                lit = app.format_sql_value(v, db)
                self.assertEqual(run_mapping("where col", [v], db), f"where col = {lit}")


class MappingAllShapesLiteral(unittest.TestCase):
    VALUES = ("a\\b", "\\1", "\\g<0>", "C:\\dir", "\\\\srv\\share")
    SHAPES = ("where col = 'old'", "where col in ('a', 'b')", "where col")

    def test_single_value_all_shapes(self):
        for db in DB_TYPES:
            for sql in self.SHAPES:
                for v in self.VALUES:
                    lit = app.format_sql_value(v, db)
                    out = run_mapping(sql, [v], db)
                    self.assertEqual(out, f"where col = {lit}", (db, sql, v))
                    self.assertIn(lit, out)

    def test_multi_value_all_shapes(self):
        for db in DB_TYPES:
            for sql in self.SHAPES:
                lits = [app.format_sql_value(v, db) for v in self.VALUES]
                out = run_mapping(sql, list(self.VALUES), db)
                self.assertEqual(out, f"where col in ({', '.join(lits)})", (db, sql))

    def test_mysql_doubled_backslash_stays_doubled(self):
        out = run_mapping("where col = 'old'", ["C:\\dir"], "MySQL")
        self.assertIn("C:\\\\dir", out)
        self.assertNotIn("C:\\\\\\\\dir", out)

    def test_text_after_condition_preserved(self):
        out = run_mapping("where col = 'old' and x = 1", ["a\\b"], "Oracle")
        self.assertEqual(out, "where col = 'a\\b' and x = 1")


if __name__ == "__main__":
    unittest.main()
