"""R25-T1: app settings must never overwrite unreadable or unloaded data."""

import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import database_connect_gui as app  # noqa: E402

GUI = app.DatabaseConnectorGUI


def _make_gui(folder):
    gui = GUI.__new__(GUI)
    gui.config_file = os.path.join(folder, "db_profiles.json")
    return gui


def _read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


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
