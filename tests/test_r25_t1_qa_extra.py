"""R25-T1 QA extras: edge cases for settings, exports."""

import json
import os
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import database_connect_gui as app  # noqa: E402

GUI = app.DatabaseConnectorGUI


def _gui(folder):
    g = GUI.__new__(GUI)
    g.config_file = os.path.join(folder, "db_profiles.json")
    g._app_settings_path = lambda: os.path.join(folder, "app_settings.json")
    return g


def _raw(path, data: bytes):
    with open(path, "wb") as f:
        f.write(data)


def _rd(path):
    with open(path, "rb") as f:
        return f.read()


class SettingsEdge(unittest.TestCase):
    def test_list_settings_not_overwritten(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "app_settings.json")
            _raw(p, b"[1, 2]")
            _gui(d)._save_app_setting("k", 1)
            self.assertEqual(_rd(p), b"[1, 2]")

    def test_write_failure_keeps_file(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "app_settings.json")
            _raw(p, b'{"a": 1}')
            with mock.patch.object(app.os, "replace", side_effect=PermissionError("locked")):
                _gui(d)._save_app_setting("k", 1)
            self.assertEqual(_rd(p), b'{"a": 1}')
            self.assertEqual(os.listdir(d), ["app_settings.json"])


class ExportTests(unittest.TestCase):
    def test_export_profiles(self):
        with tempfile.TemporaryDirectory() as d:
            out = os.path.join(d, "out.json")
            g = _gui(d)
            g.saved_profiles = {"p": {"db_password": "secret", "host": "h"}}
            g.results_text = mock.MagicMock()
            with mock.patch.object(app, "filedialog") as fd, mock.patch.object(
                app, "messagebox"
            ) as mb:
                fd.asksaveasfilename.return_value = out
                mb.askyesnocancel.return_value = False
                g.export_profiles_dialog()
                mb.showinfo.assert_called_once()
                self.assertEqual(mb.showinfo.call_args[0][0], "Export Success")
            data = json.loads(_rd(out))
            self.assertEqual(data["total_profiles"], 1)
            self.assertEqual(data["profiles"]["p"]["db_password"], "")
            self.assertEqual(sorted(os.listdir(d)), ["out.json"])

    def test_export_profiles_write_failure(self):
        with tempfile.TemporaryDirectory() as d:
            out = os.path.join(d, "out.json")
            _raw(out, b"keep")
            g = _gui(d)
            g.saved_profiles = {"p": {"host": "h"}}
            g.results_text = mock.MagicMock()
            with mock.patch.object(app, "filedialog") as fd, mock.patch.object(
                app, "messagebox"
            ) as mb, mock.patch.object(app.os, "replace", side_effect=PermissionError("locked")):
                fd.asksaveasfilename.return_value = out
                mb.askyesnocancel.return_value = True
                g.export_profiles_dialog()
                mb.showerror.assert_called_once()
            self.assertEqual(_rd(out), b"keep")
            self.assertEqual(sorted(os.listdir(d)), ["out.json"])

    def test_export_script_groups(self):
        with tempfile.TemporaryDirectory() as d:
            out = os.path.join(d, "g.json")
            g = _gui(d)
            g.results_text = mock.MagicMock()
            groups = [{"name": "G", "created": None, "scripts": []}]
            with mock.patch.object(app, "filedialog") as fd, mock.patch.object(
                app, "messagebox"
            ) as mb:
                fd.asksaveasfilename.return_value = out
                path = g.export_script_groups(None, groups, "prof")
                mb.showinfo.assert_called_once()
            self.assertEqual(path, out)
            data = json.loads(_rd(out))
            self.assertEqual(data["profile"], "prof")
            self.assertEqual(sorted(os.listdir(d)), ["g.json"])

    def test_export_script_groups_write_failure(self):
        with tempfile.TemporaryDirectory() as d:
            out = os.path.join(d, "g.json")
            g = _gui(d)
            g.results_text = mock.MagicMock()
            groups = [{"name": "G", "created": None, "scripts": []}]
            with mock.patch.object(app, "filedialog") as fd, mock.patch.object(
                app, "messagebox"
            ) as mb, mock.patch.object(app.os, "replace", side_effect=PermissionError("locked")):
                fd.asksaveasfilename.return_value = out
                self.assertIsNone(g.export_script_groups(None, groups, "prof"))
                mb.showerror.assert_called_once()
            self.assertEqual(os.listdir(d), [])


if __name__ == "__main__":
    unittest.main()
