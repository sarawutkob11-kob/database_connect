"""R25-T2: Script Groups data loss (O7), malformed last_used_profile (O8),
on_closing must not overwrite db_profiles.json from memory (O9),
re-selecting the loaded profile does nothing (O10)."""

import glob
import json
import os
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import database_connect_gui as app  # noqa: E402

GUI = app.DatabaseConnectorGUI


def _write(path, data):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f)


def _read(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def _groups_stub(folder):
    stub = GUI.__new__(GUI)
    path = os.path.join(folder, "script_groups.json")
    stub._script_groups_path = lambda: path
    stub.script_groups = []
    return stub, path


def _profiles_stub(folder):
    stub = GUI.__new__(GUI)
    stub.config_file = os.path.join(folder, "db_profiles.json")
    stub.saved_profiles = {}
    return stub, stub.config_file


class ScriptGroupsNoSilentLossTests(unittest.TestCase):
    def _assert_original_preserved(self, folder, path, original):
        copies = glob.glob(os.path.join(folder, "script_groups_unreadable_*.json"))
        self.assertEqual(len(copies), 1)
        self.assertEqual(_read(copies[0]), original)

    def test_malformed_group_entry_keeps_copy_of_original(self):
        with tempfile.TemporaryDirectory() as d:
            stub, path = _groups_stub(d)
            original = {
                "version": 1,
                "groups": [{"name": "ok", "scripts": []}, "bad-entry", {"scripts": []}],
            }
            _write(path, original)
            with mock.patch.object(app, "messagebox") as mb:
                groups = stub.load_script_groups()
            self.assertEqual([g["name"] for g in groups], ["ok"])
            self._assert_original_preserved(d, path, original)

    def test_groups_not_a_list_is_not_silently_emptied(self):
        with tempfile.TemporaryDirectory() as d:
            stub, path = _groups_stub(d)
            original = {"version": 1, "groups": {"a": {"name": "x"}}}
            _write(path, original)
            with mock.patch.object(app, "messagebox") as mb:
                groups = stub.load_script_groups()
            self.assertEqual(groups, [])
            mb.showwarning.assert_called_once()
            self._assert_original_preserved(d, path, original)

    def test_clean_file_makes_no_copy_and_no_warning(self):
        with tempfile.TemporaryDirectory() as d:
            stub, path = _groups_stub(d)
            _write(path, {"version": 1, "groups": [{"name": "ok", "scripts": []}]})
            with mock.patch.object(app, "messagebox") as mb:
                groups = stub.load_script_groups()
            self.assertEqual(len(groups), 1)
            mb.showwarning.assert_not_called()
            self.assertEqual(os.listdir(d), ["script_groups.json"])

    def test_unreadable_copy_failure_blocks_save(self):
        with tempfile.TemporaryDirectory() as d:
            stub, path = _groups_stub(d)
            _write(path, {"groups": {"a": 1}})
            with mock.patch.object(app, "messagebox"), mock.patch.object(
                app, "preserve_unreadable_file", return_value=None
            ):
                stub.load_script_groups()
            self.assertIs(stub._script_groups_save_blocked, True)


class LastUsedProfileMalformedTests(unittest.TestCase):
    def test_get_last_used_profile_ignores_non_string(self):
        for bad in ({"db_type": "oracle"}, 5, ["a"], None):
            with self.subTest(bad=bad), tempfile.TemporaryDirectory() as d:
                stub, path = _profiles_stub(d)
                _write(path, {"p": {"db_type": "oracle"}, "last_used_profile": bad})
                self.assertIsNone(stub.get_last_used_profile())

    def test_get_last_used_profile_ignores_non_object_file(self):
        with tempfile.TemporaryDirectory() as d:
            stub, path = _profiles_stub(d)
            _write(path, ["x"])
            self.assertIsNone(stub.get_last_used_profile())

    def test_get_last_used_profile_valid(self):
        with tempfile.TemporaryDirectory() as d:
            stub, path = _profiles_stub(d)
            _write(path, {"p": {}, "last_used_profile": "p"})
            self.assertEqual(stub.get_last_used_profile(), "p")

    def test_auto_load_with_dict_value_does_not_crash(self):
        with tempfile.TemporaryDirectory() as d:
            stub, path = _profiles_stub(d)
            stub.saved_profiles = {"p": {"db_type": "oracle"}}
            _write(path, {"p": {"db_type": "oracle"}, "last_used_profile": {"x": 1}})
            stub.profile_combo = mock.Mock()
            stub.profile_combo.get.return_value = ""
            stub.load_profile_data = mock.Mock()
            stub.auto_load_last_profile()  # must not raise TypeError
            stub.load_profile_data.assert_not_called()

    def test_import_ignores_last_used_profile_inside_profiles(self):
        with tempfile.TemporaryDirectory() as d:
            stub, _ = _profiles_stub(d)
            src = os.path.join(d, "imp.json")
            _write(src, {"profiles": {"p": {"db_type": "oracle"}, "last_used_profile": "p"}})
            stub._block_if_busy = lambda *_a, **_k: False
            stub._show_import_preview_dialog = mock.Mock()
            with mock.patch.object(
                app.filedialog, "askopenfilename", return_value=src
            ), mock.patch.object(app, "messagebox") as mb:
                stub.import_profiles_dialog()
            mb.showerror.assert_not_called()
            shown = stub._show_import_preview_dialog.call_args[0][0]
            self.assertEqual(list(shown), ["p"])


class SaveLastUsedProfileTests(unittest.TestCase):
    def test_updates_only_last_used_and_keeps_disk_profiles(self):
        with tempfile.TemporaryDirectory() as d:
            stub, path = _profiles_stub(d)
            stub.saved_profiles = {"a": {"db_type": "oracle"}}  # stale memory
            disk = {"a": {"db_type": "oracle"}, "synced": {"db_type": "mysql"}}
            _write(path, disk)
            stub.save_last_used_profile("a")
            data = _read(path)
            self.assertEqual(data["synced"], {"db_type": "mysql"})
            self.assertEqual(data["a"], {"db_type": "oracle"})
            self.assertEqual(data["last_used_profile"], "a")

    def test_unreadable_file_is_not_overwritten(self):
        with tempfile.TemporaryDirectory() as d:
            stub, path = _profiles_stub(d)
            stub.saved_profiles = {"a": {"db_type": "oracle"}}
            with open(path, "w", encoding="utf-8") as f:
                f.write("{broken")
            stub.save_last_used_profile("a")
            with open(path, encoding="utf-8") as f:
                self.assertEqual(f.read(), "{broken")

    def test_non_string_name_is_not_written(self):
        with tempfile.TemporaryDirectory() as d:
            stub, path = _profiles_stub(d)
            _write(path, {"a": {}})
            stub.save_last_used_profile({"x": 1})
            self.assertEqual(_read(path), {"a": {}})


class ReselectSameProfileTests(unittest.TestCase):
    def _stub(self, selected, active):
        stub = GUI.__new__(GUI)
        stub._block_if_busy = lambda *_a, **_k: False
        stub.profile_combo = mock.Mock()
        stub.profile_combo.get.return_value = selected
        stub.saved_profiles = {"a": {}, "b": {}}
        stub._active_profile = active
        stub.load_profile_data = mock.Mock()
        stub.update_jobs_list = mock.Mock()
        return stub

    def test_same_profile_does_nothing(self):
        stub = self._stub("a", "a")
        stub.on_profile_selected()
        stub.load_profile_data.assert_not_called()
        stub.update_jobs_list.assert_not_called()

    def test_other_profile_still_loads(self):
        stub = self._stub("b", "a")
        stub.on_profile_selected()
        stub.load_profile_data.assert_called_once_with("b")


class ActiveProfileClearedTests(unittest.TestCase):
    def test_delete_only_active_profile_clears_active(self):
        stub = GUI.__new__(GUI)
        stub._active_profile = "a"
        stub.saved_profiles = {}
        stub.profile_combo = mock.MagicMock()
        stub.profile_combo.get.return_value = "a"
        stub.update_profile_list()
        self.assertIsNone(stub._active_profile)

    def test_import_overwrite_of_active_profile_reselect_reloads(self):
        # overwrite import keeps the same name in the combo; the loaded values
        # may differ, so the next pick of that name must load again
        stub = GUI.__new__(GUI)
        stub._block_if_busy = lambda *_a, **_k: False
        stub.profile_combo = mock.Mock()
        stub.profile_combo.get.return_value = "a"
        stub.saved_profiles = {"a": {"db_user": "NEW"}}
        stub.update_jobs_list = mock.Mock()
        stub.load_profile_data = mock.Mock()
        stub._active_profile = None  # what the import now sets before reloading
        stub.on_profile_selected()
        stub.load_profile_data.assert_called_once_with("a")

    def test_import_source_clears_active_before_refresh(self):
        import inspect

        src = inspect.getsource(GUI._show_import_preview_dialog)
        marker = "self._active_profile = None"
        self.assertIn(marker, src)
        self.assertLess(src.index(marker), src.index("self.update_profile_list()"))


if __name__ == "__main__":
    unittest.main()
