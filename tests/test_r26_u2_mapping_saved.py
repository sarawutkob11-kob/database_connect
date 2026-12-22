"""Round 26 T27 (U2, AC-44): save_table_mappings returns bool; "📌 Mapping saved"
is shown only when the save really happened.

Assumptions (single place): SAVED_LINE is the text from docs/design.md; the
dialog's insert_and_save_mapping closure is compiled from source with fakes.
"""

import ast
import contextlib
import inspect
import io
import json
import os
import sys
import tempfile
import textwrap
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import database_connect_gui as app  # noqa: E402

GUI = app.DatabaseConnectorGUI

SAVED_LINE = "📌 Mapping saved for future use"  # design U2


def make_saver(tmp, mappings=None, unreadable=False):
    stub = GUI.__new__(GUI)
    stub.config_file = os.path.join(tmp, "db_profiles.json")
    stub.saved_table_mappings = mappings if mappings is not None else {"T": ["A"]}
    if unreadable:
        stub._table_mappings_unreadable = True
    return stub


def run_save(stub):
    # the current code prints; T28 moves it to logs -> swallow stdout either way
    with contextlib.redirect_stdout(io.StringIO()):
        return stub.save_table_mappings()


class SaveTableMappingsTests(unittest.TestCase):
    def test_success_writes_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            stub = make_saver(tmp, {"T": ["A", "B"]})
            run_save(stub)
            path = os.path.join(tmp, "table_mappings.json")
            with open(path, encoding="utf-8") as f:
                self.assertEqual(json.load(f), {"T": ["A", "B"]})

    def test_success_returns_true(self):
        # T26/T27: remove expectedFailure after fix
        with tempfile.TemporaryDirectory() as tmp:
            self.assertIs(run_save(make_saver(tmp)), True)

    test_success_returns_true = unittest.expectedFailure(test_success_returns_true)

    def test_unreadable_does_not_write(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "table_mappings.json")
            with open(path, "w", encoding="utf-8") as f:
                f.write("{broken")
            run_save(make_saver(tmp, unreadable=True))
            with open(path, encoding="utf-8") as f:
                self.assertEqual(f.read(), "{broken")
            self.assertEqual(os.listdir(tmp), ["table_mappings.json"])

    def test_unreadable_returns_false(self):
        # T26/T27: remove expectedFailure after fix
        with tempfile.TemporaryDirectory() as tmp:
            self.assertIs(run_save(make_saver(tmp, unreadable=True)), False)

    test_unreadable_returns_false = unittest.expectedFailure(test_unreadable_returns_false)

    def test_write_failure_returns_false_without_raising(self):
        # T26/T27: remove expectedFailure after fix
        with tempfile.TemporaryDirectory() as tmp:
            with mock.patch.object(app, "write_json_atomic", side_effect=OSError("locked")):
                self.assertIs(run_save(make_saver(tmp)), False)

    test_write_failure_returns_false_without_raising = unittest.expectedFailure(
        test_write_failure_returns_false_without_raising
    )

    def test_write_failure_does_not_raise(self):
        with tempfile.TemporaryDirectory() as tmp:
            with mock.patch.object(app, "write_json_atomic", side_effect=OSError("locked")):
                run_save(make_saver(tmp))  # must not raise


def compile_insert_and_save(env):
    tree = ast.parse(
        textwrap.dedent(inspect.getsource(GUI.show_enhanced_table_data_selection_dialog))
    )
    func = next(
        n
        for n in ast.walk(tree)
        if isinstance(n, ast.FunctionDef) and n.name == "insert_and_save_mapping"
    )
    names = sorted(env)
    factory = ast.parse(f"def _factory({', '.join(names)}):\n    return insert_and_save_mapping\n")
    factory.body[0].body.insert(0, func)
    ast.fix_missing_locations(factory)
    ns: dict = {}
    exec(compile(factory, "<insert_and_save_mapping>", "exec"), vars(app).copy(), ns)
    return ns["_factory"](**env)


class _Editor:
    def __init__(self):
        self.text = ""

    def index(self, _i):
        return "1.0"

    def insert(self, _i, value):
        self.text += value


def run_insert(save_result=None, real_stub=None):
    """Press 'Insert & Save Mapping' (variable mode, one column); return showinfo text."""
    stub = real_stub if real_stub is not None else GUI.__new__(GUI)
    stub.sql_context = _Editor()
    stub.saved_table_mappings = {}
    stub.auto_sync_enabled = mock.Mock(get=lambda: False)
    if real_stub is None:
        stub.save_table_mappings = mock.Mock(return_value=save_result)
    env = {
        "self": stub,
        "dialog": mock.Mock(name="dialog"),
        "table_listbox": mock.Mock(curselection=lambda: (0,)),
        "column_listbox": mock.Mock(curselection=lambda: (0,)),
        "table_names": ["TBL"],
        "tables": {"TBL": {"column_data": {"COL": ["x"]}}},
        "insert_mode_var": mock.Mock(get=lambda: "variable"),
    }
    with mock.patch.object(app, "messagebox") as mb:
        compile_insert_and_save(env)()
    mb.showinfo.assert_called_once()
    return mb.showinfo.call_args.args[1], stub


class InsertAndSaveMappingTests(unittest.TestCase):
    def test_success_still_shows_saved_line(self):
        msg, stub = run_insert(save_result=True)
        self.assertIn(SAVED_LINE, msg)
        self.assertIn("✅ Inserted 1 column(s)!", msg)
        self.assertIn("{TABLE_TBL_COL}", msg)
        stub.save_table_mappings.assert_called_once_with()
        self.assertEqual(stub.saved_table_mappings, {"TBL": ["COL"]})

    def test_failed_save_hides_saved_line_but_keeps_rest(self):
        # T26/T27: remove expectedFailure after fix
        msg, stub = run_insert(save_result=False)
        self.assertNotIn("Mapping saved", msg)
        self.assertIn("✅ Inserted 1 column(s)!", msg)
        self.assertIn("{TABLE_TBL_COL}", msg)
        self.assertIn("{TABLE_TBL_COL} ", stub.sql_context.text)

    test_failed_save_hides_saved_line_but_keeps_rest = unittest.expectedFailure(
        test_failed_save_hides_saved_line_but_keeps_rest
    )

    def test_end_to_end_unreadable_mappings_file_no_saved_line(self):
        # T26/T27: remove expectedFailure after fix
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "table_mappings.json")
            with open(path, "w", encoding="utf-8") as f:
                f.write("{broken")
            real = make_saver(tmp, unreadable=True)
            with contextlib.redirect_stdout(io.StringIO()):
                msg, _ = run_insert(real_stub=real)
            self.assertNotIn("Mapping saved", msg)
            with open(path, encoding="utf-8") as f:
                self.assertEqual(f.read(), "{broken")

    test_end_to_end_unreadable_mappings_file_no_saved_line = unittest.expectedFailure(
        test_end_to_end_unreadable_mappings_file_no_saved_line
    )

    def test_end_to_end_success_shows_saved_line_and_writes(self):
        with tempfile.TemporaryDirectory() as tmp:
            real = make_saver(tmp)
            with contextlib.redirect_stdout(io.StringIO()):
                msg, _ = run_insert(real_stub=real)
            self.assertIn(SAVED_LINE, msg)
            with open(os.path.join(tmp, "table_mappings.json"), encoding="utf-8") as f:
                self.assertEqual(json.load(f), {"TBL": ["COL"]})


if __name__ == "__main__":
    unittest.main()
