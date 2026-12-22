"""QA R25-T2 O10 round 2: _active_profile vs import / delete / save / failed load.

Drives the real do_import closure of _show_import_preview_dialog with tk mocked."""

import os
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import database_connect_gui as app  # noqa: E402

GUI = app.DatabaseConnectorGUI


class Combo:
    def __init__(self):
        self.value = ""
        self.values = []

    def get(self):
        return self.value

    def set(self, v):
        self.value = v

    def current(self, i):
        self.value = self.values[i]

    def __setitem__(self, k, v):
        if k == "values":
            self.values = list(v)


def make_gui(profiles, active):
    g = GUI.__new__(GUI)
    g._block_if_busy = lambda *_a, **_k: False
    g.profile_combo = Combo()
    g.profile_combo.values = list(profiles)
    g.profile_combo.value = active
    g.saved_profiles = dict(profiles)
    g._active_profile = active
    g.jobs_container = object()
    g.update_jobs_list = mock.Mock()
    g.engine = None
    g._reset_profile_connection_state = mock.Mock()
    g.save_profiles = mock.Mock(return_value=True)
    g.results_text = mock.MagicMock()
    g.root = mock.MagicMock()
    g.loads = []

    def load(name):
        g.loads.append(name)
        g._active_profile = name
        return True

    g.load_profile_data = load
    return g


def run_import(g, imported, load_ok=True):
    captured = {}

    class Btn(mock.MagicMock):
        pass

    def button(*a, **kw):
        if kw.get("command") is not None and "Import" in str(kw.get("text", "")):
            captured["do_import"] = kw["command"]
        return mock.MagicMock()

    if not load_ok:
        def failing(name):
            g.loads.append(name)
            return False  # leaves _active_profile untouched, like the real failure path
        g.load_profile_data = failing

    with mock.patch.object(app, "tk", mock.MagicMock()) as tkm, \
            mock.patch.object(app, "ttk", mock.MagicMock()), \
            mock.patch.object(app, "messagebox") as mb:
        tkm.Button.side_effect = button
        tkm.END = "end"
        tkm.BooleanVar.return_value.get.return_value = True  # merge
        g._show_import_preview_dialog(imported, "f.json", "d", len(imported))
        captured["do_import"]()
    return mb


class ImportOverwriteActiveTests(unittest.TestCase):
    def test_overwrite_active_then_reselect_gets_new_values(self):
        g = make_gui({"a": {"db_user": "OLD"}, "b": {}}, "a")
        mb = run_import(g, {"a": {"db_user": "NEW"}})
        mb.showerror.assert_not_called()
        self.assertEqual(g.saved_profiles["a"]["db_user"], "NEW")
        self.assertEqual(g.loads, ["a"])  # reloaded by import
        # explicit reselect of other then back loads again
        g.profile_combo.set("b")
        g.on_profile_selected()
        g.profile_combo.set("a")
        g.on_profile_selected()
        self.assertEqual(g.loads, ["a", "b", "a"])

    def test_overwrite_active_with_stale_active_none_reselect_loads(self):
        g = make_gui({"a": {"db_user": "OLD"}}, "a")
        g.load_profile_data = lambda n: False
        run_import(g, {"a": {"db_user": "NEW"}}, load_ok=False)
        self.assertIsNone(g._active_profile)  # failed load: not stuck on the old one

    def test_failed_load_after_import_then_select_retries(self):
        g = make_gui({"a": {"db_user": "OLD"}}, "a")
        run_import(g, {"a": {"db_user": "NEW"}}, load_ok=False)
        self.assertIsNone(g._active_profile)
        n = len(g.loads)
        g.on_profile_selected()  # combo still shows "a"
        self.assertEqual(len(g.loads), n + 1)

    def test_import_of_other_profile_keeps_active(self):
        g = make_gui({"a": {"db_user": "OLD"}}, "a")
        run_import(g, {"c": {"db_user": "X"}})
        self.assertEqual(g._active_profile, "a")
        self.assertEqual(g.loads, [])
        g.on_profile_selected()  # same name: still a no-op
        self.assertEqual(g.loads, [])


class NoOpCasesTests(unittest.TestCase):
    def test_plain_reselect_is_noop(self):
        g = make_gui({"a": {}, "b": {}}, "a")
        g.on_profile_selected()
        self.assertEqual(g.loads, [])
        g.update_jobs_list.assert_not_called()

    def test_after_save_reselect_is_noop(self):
        g = make_gui({"a": {}}, "a")
        g.saved_profiles["a"] = {"db_user": "saved"}
        g.update_profile_list()  # as save_profile_dialog does
        g._active_profile = "a"  # set by save_profile_dialog
        g.loads.clear()
        g.on_profile_selected()
        self.assertEqual(g.loads, [])

    def test_delete_only_then_recreate_loads(self):
        g = make_gui({"a": {}}, "a")
        g.saved_profiles = {}
        g.update_profile_list()
        self.assertIsNone(g._active_profile)
        g.saved_profiles = {"a": {"db_user": "NEW"}}
        g.profile_combo.set("a")
        g.on_profile_selected()
        self.assertEqual(g.loads, ["a"])

    def test_delete_active_with_others_then_recreate_loads(self):
        g = make_gui({"a": {}, "b": {}}, "a")
        del g.saved_profiles["a"]
        g.update_profile_list()
        self.assertEqual(g.loads, ["b"])
        g.saved_profiles["a"] = {"db_user": "NEW"}
        g.profile_combo.set("a")
        g.on_profile_selected()
        self.assertEqual(g.loads, ["b", "a"])


if __name__ == "__main__":
    unittest.main()
