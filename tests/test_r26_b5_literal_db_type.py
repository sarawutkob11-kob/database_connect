"""R26-T6 (B5): Table Data "insert" mode builds literals with literal_db_type(self),
not self.db_type.get().

The nested insert_and_save_mapping of show_enhanced_table_data_selection_dialog is
extracted with ast/exec (same technique as test_r25_t5_qa_extra) and run with stubs.
"""

import ast
import inspect
import os
import sys
import textwrap
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import database_connect_gui as m  # noqa: E402
from database_connect_gui import DatabaseConnectorGUI as G  # noqa: E402


def _nested_source_tree():
    src = textwrap.dedent(inspect.getsource(G.show_enhanced_table_data_selection_dialog))
    tree = ast.parse(src)
    return next(
        n
        for n in ast.walk(tree)
        if isinstance(n, ast.FunctionDef) and n.name == "insert_and_save_mapping"
    )


class _Var:
    def __init__(self, value):
        self.value = value

    def get(self):
        return self.value


class _Listbox:
    def __init__(self, selection):
        self.selection = selection

    def curselection(self):
        return self.selection


class _FakeSql:
    def __init__(self):
        self.text = ""

    def index(self, _where):
        return "1.0"

    def get(self, *_a):
        return self.text + "\n"

    def delete(self, *_a):
        self.text = ""

    def insert(self, _pos, s):
        self.text = s + self.text


class _FakeGui:
    """Profile snapshot says MySQL, the Details field still says PostgreSQL."""

    def __init__(self, snapshot_type="MySQL", field_type="PostgreSQL"):
        self.db_type = _Var(field_type)
        self._snapshot = snapshot_type
        self.sql_context = _FakeSql()
        self.saved_table_mappings = {}
        self.auto_sync_enabled = _Var(False)
        self.save_table_mappings = mock.Mock()

    def _sql_identifier_db_type(self):
        return self._snapshot


def run_insert(gui, values):
    """Run the real insert_and_save_mapping for table T, column C holding `values`."""
    fn = _nested_source_tree()
    factory = ast.parse(
        "def _f(self, table_listbox, column_listbox, table_names, tables, "
        "insert_mode_var, dialog):\n    return insert_and_save_mapping\n"
    )
    factory.body[0].body.insert(0, fn)
    ast.fix_missing_locations(factory)
    ns = {}
    exec(compile(factory, "<insert>", "exec"), vars(m).copy(), ns)
    tables = {"T": {"column_data": {"C": values}}}
    with mock.patch.object(m, "messagebox"):
        # module globals were copied into the exec namespace: patch there too
        fn_obj = ns["_f"](
            gui, _Listbox((0,)), _Listbox((0,)), ["T"], tables, _Var("value"), mock.Mock()
        )
        fn_obj.__globals__["messagebox"] = mock.Mock()
        fn_obj()
    return gui.sql_context.text


class InsertLiteralDbTypeTests(unittest.TestCase):
    def test_literal_db_type_prefers_snapshot_over_field(self):
        # lock: the helper itself already works
        self.assertEqual(m.literal_db_type(_FakeGui()), "MySQL")

    def test_same_type_in_both_places_escapes_mysql_backslash(self):
        # lock: current behaviour when field and snapshot agree
        out = run_insert(_FakeGui("MySQL", "MySQL"), ["CORP\\user"])
        self.assertIn("c = 'CORP\\\\user'", out)

    def test_same_type_postgres_keeps_backslash(self):
        out = run_insert(_FakeGui("PostgreSQL", "PostgreSQL"), ["CORP\\user"])
        self.assertIn("c = 'CORP\\user'", out)

    def test_snapshot_mysql_field_postgres_uses_mysql_escape(self):
        out = run_insert(_FakeGui("MySQL", "PostgreSQL"), ["CORP\\user"])
        self.assertIn("c = 'CORP\\\\user'", out)

    def test_snapshot_postgres_field_mysql_does_not_double_backslash(self):
        out = run_insert(_FakeGui("PostgreSQL", "MySQL"), ["CORP\\user"])
        self.assertIn("c = 'CORP\\user'", out)

    def test_in_list_uses_snapshot_type(self):
        out = run_insert(_FakeGui("MySQL", "PostgreSQL"), ["a\\", "b"])
        self.assertIn("c in ('a\\\\', 'b')", out)


class InsertSourceTests(unittest.TestCase):
    def test_source_uses_literal_db_type_not_field(self):
        src = ast.unparse(_nested_source_tree())
        self.assertIn("literal_db_type(self)", src)

    def test_source_has_no_self_db_type_get(self):
        src = ast.unparse(_nested_source_tree())
        self.assertNotIn("self.db_type.get()", src)


if __name__ == "__main__":
    unittest.main()
