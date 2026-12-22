"""R25-T1: templates/mappings/app settings must never overwrite unreadable or unloaded data."""

import json
import os
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import database_connect_gui as app  # noqa: E402

GUI = app.DatabaseConnectorGUI


def _make_gui(folder):
    gui = GUI.__new__(GUI)
    gui.config_file = os.path.join(folder, "db_profiles.json")
    gui.query_templates = {}
    gui.saved_table_mappings = {}
    return gui


def _read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


class TemplateSaveTests(unittest.TestCase):
    def test_save_before_load_keeps_existing_templates(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "query_templates.json")
            old = {"old": {"query": "select 1", "created": "x"}}
            with open(path, "w", encoding="utf-8") as f:
                json.dump(old, f)
            gui = _make_gui(d)
            with mock.patch.object(app, "messagebox"):
                self.assertTrue(gui._store_query_template("new", "select 2"))
            saved = json.loads(_read(path))
            self.assertEqual(set(saved), {"old", "new"})
            self.assertEqual(set(gui.query_templates), {"old", "new"})

    def test_unreadable_file_is_not_overwritten(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "query_templates.json")
            with open(path, "w", encoding="utf-8") as f:
                f.write("{broken")
            gui = _make_gui(d)
            with mock.patch.object(app, "messagebox") as mb:
                self.assertFalse(gui._store_query_template("new", "select 2"))
                mb.showerror.assert_called_once()
            self.assertEqual(_read(path), "{broken")

    def test_invalid_schema_is_not_overwritten(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "query_templates.json")
            with open(path, "w", encoding="utf-8") as f:
                f.write('{"a": 5}')
            gui = _make_gui(d)
            with mock.patch.object(app, "messagebox"):
                self.assertFalse(gui._store_query_template("new", "select 2"))
            self.assertEqual(_read(path), '{"a": 5}')

    def test_no_file_creates_it(self):
        with tempfile.TemporaryDirectory() as d:
            gui = _make_gui(d)
            with mock.patch.object(app, "messagebox"):
                self.assertTrue(gui._store_query_template("n", "select 1"))
            self.assertIn("n", json.loads(_read(os.path.join(d, "query_templates.json"))))


class TableMappingsTests(unittest.TestCase):
    def test_corrupt_file_not_overwritten_on_save(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "table_mappings.json")
            with open(path, "w", encoding="utf-8") as f:
                f.write("{broken")
            gui = _make_gui(d)
            gui.load_table_mappings()
            gui.saved_table_mappings["t"] = ["a"]
            gui.save_table_mappings()
            self.assertEqual(_read(path), "{broken")

    def test_normal_roundtrip(self):
        with tempfile.TemporaryDirectory() as d:
            gui = _make_gui(d)
            gui.load_table_mappings()
            gui.saved_table_mappings["t"] = ["a"]
            gui.save_table_mappings()
            gui2 = _make_gui(d)
            gui2.load_table_mappings()
            self.assertEqual(gui2.saved_table_mappings, {"t": ["a"]})


class AppSettingTests(unittest.TestCase):
    def _gui(self, d):
        gui = _make_gui(d)
        gui._app_settings_path = lambda: os.path.join(d, "app_settings.json")
        return gui

    def test_unreadable_settings_not_overwritten(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "app_settings.json")
            with open(path, "w", encoding="utf-8") as f:
                f.write("{broken")
            self._gui(d)._save_app_setting("k", 1)
            self.assertEqual(_read(path), "{broken")

    def test_merge_and_create(self):
        with tempfile.TemporaryDirectory() as d:
            gui = self._gui(d)
            gui._save_app_setting("a", 1)
            gui._save_app_setting("b", 2)
            self.assertEqual(
                json.loads(_read(os.path.join(d, "app_settings.json"))), {"a": 1, "b": 2}
            )


if __name__ == "__main__":
    unittest.main()
