"""R25-T1 QA extras: edge cases for templates, mappings, settings, exports."""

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
    g.query_templates = {}
    g.saved_table_mappings = {}
    g._app_settings_path = lambda: os.path.join(folder, "app_settings.json")
    return g


def _raw(path, data: bytes):
    with open(path, "wb") as f:
        f.write(data)


def _rd(path):
    with open(path, "rb") as f:
        return f.read()


class TemplateEdge(unittest.TestCase):
    def _store(self, d, content):
        p = os.path.join(d, "query_templates.json")
        _raw(p, content)
        with mock.patch.object(app, "messagebox") as mb:
            ok = _gui(d)._store_query_template("n", "select 1")
        return p, ok, mb

    def test_list_file_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            p, ok, mb = self._store(d, b"[]")
            self.assertFalse(ok)
            mb.showerror.assert_called_once()
            self.assertEqual(_rd(p), b"[]")

    def test_empty_file_rejected_and_kept(self):
        with tempfile.TemporaryDirectory() as d:
            p, ok, mb = self._store(d, b"")
            self.assertFalse(ok)
            mb.showerror.assert_called_once()
            self.assertEqual(_rd(p), b"")

    def test_bom_file_not_destroyed(self):
        with tempfile.TemporaryDirectory() as d:
            content = b"\xef\xbb\xbf" + b'{"a": {"query": "select 1"}}'
            p, ok, mb = self._store(d, content)
            # either merged or rejected, but the old template must survive
            self.assertIn(b'"a"', _rd(p))

    def test_invalid_utf8_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            p, ok, mb = self._store(d, b"\xff\xfe\x00bad")
            self.assertFalse(ok)
            self.assertEqual(_rd(p), b"\xff\xfe\x00bad")

    def test_duplicate_name_overwrites_only_that(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "query_templates.json")
            _raw(p, json.dumps({"a": {"query": "old a"}, "b": {"query": "old b"}}).encode())
            with mock.patch.object(app, "messagebox"):
                self.assertTrue(_gui(d)._store_query_template("a", "new a"))
            data = json.loads(_rd(p))
            self.assertEqual(data["a"]["query"], "new a")
            self.assertEqual(data["b"]["query"], "old b")

    def test_write_failure_keeps_original_no_tmp(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "query_templates.json")
            orig = json.dumps({"a": {"query": "x"}}).encode()
            _raw(p, orig)
            g = _gui(d)
            with mock.patch.object(app, "messagebox") as mb, mock.patch.object(
                app.os, "replace", side_effect=PermissionError("locked")
            ):
                self.assertFalse(g._store_query_template("n", "select 1"))
                mb.showerror.assert_called_once()
                mb.showinfo.assert_not_called()
            self.assertEqual(_rd(p), orig)
            self.assertEqual(os.listdir(d), ["query_templates.json"])
            self.assertEqual(g.query_templates, {})

    def test_success_shows_same_message(self):
        with tempfile.TemporaryDirectory() as d:
            with mock.patch.object(app, "messagebox") as mb:
                _gui(d)._store_query_template("n", "select 1", "P")
            mb.showinfo.assert_called_once_with("Success", "Template 'n' saved!", parent="P")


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


class MappingsEdge(unittest.TestCase):
    def test_list_mappings_not_overwritten(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "table_mappings.json")
            _raw(p, b"[1]")
            g = _gui(d)
            g.load_table_mappings()
            self.assertEqual(g.saved_table_mappings, {})
            g.saved_table_mappings["t"] = ["a"]
            g.save_table_mappings()
            self.assertEqual(_rd(p), b"[1]")

    def test_missing_file_is_not_flagged(self):
        with tempfile.TemporaryDirectory() as d:
            g = _gui(d)
            g.load_table_mappings()
            self.assertFalse(getattr(g, "_table_mappings_unreadable", False))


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
