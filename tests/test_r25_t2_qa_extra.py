"""QA extra tests for R25-T2 (O7-O10): edge cases beyond the developer tests."""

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


class GroupsExtraTests(unittest.TestCase):
    def test_mixed_entries_good_ones_load_one_copy_and_save_keeps_copy(self):
        with tempfile.TemporaryDirectory() as d:
            stub, path = _groups_stub(d)
            original = {
                "version": 1,
                "groups": [
                    {"name": "g1", "scripts": []},
                    7,
                    None,
                    {"name": "g2", "scripts": []},
                    [],
                ],
            }
            _write(path, original)
            with mock.patch.object(app, "messagebox"):
                groups = stub.load_script_groups()
                self.assertEqual([g["name"] for g in groups], ["g1", "g2"])
                copies = glob.glob(os.path.join(d, "script_groups_unreadable_*.json"))
                self.assertEqual(len(copies), 1)
                stub.script_groups = groups
                self.assertTrue(stub.save_script_groups())
            self.assertEqual(_read(copies[0]), original)
            self.assertEqual(len(_read(path)["groups"]), 2)

    def test_groups_dict_blocks_save_if_copy_fails(self):
        with tempfile.TemporaryDirectory() as d:
            stub, path = _groups_stub(d)
            _write(path, {"groups": {"a": {"name": "x"}}})
            with mock.patch.object(app, "messagebox"), mock.patch.object(
                app, "preserve_unreadable_file", return_value=None
            ):
                stub.load_script_groups()
                self.assertFalse(stub.save_script_groups())
            self.assertEqual(_read(path), {"groups": {"a": {"name": "x"}}})

    def test_malformed_entry_copy_failure_blocks_save(self):
        with tempfile.TemporaryDirectory() as d:
            stub, path = _groups_stub(d)
            _write(path, {"groups": [{"name": "ok"}, "bad"]})
            with mock.patch.object(app, "messagebox"), mock.patch.object(
                app, "preserve_unreadable_file", return_value=None
            ):
                stub.load_script_groups()
            self.assertIs(stub._script_groups_save_blocked, True)

    def test_repeated_loads_copy_accumulation_report(self):
        # Behaviour report: each load of a file with a bad entry makes a copy
        # (timestamp has 1 s resolution, so same-second loads overwrite).
        with tempfile.TemporaryDirectory() as d:
            stub, path = _groups_stub(d)
            _write(path, {"groups": [{"name": "ok"}, "bad"]})
            with mock.patch.object(app, "messagebox"):
                for _ in range(3):
                    stub.load_script_groups()
            copies = glob.glob(os.path.join(d, "script_groups_unreadable_*.json"))
            print(f"\n[report] copies after 3 loads within same second: {len(copies)}")
            self.assertLessEqual(len(copies), 3)

    def test_bare_list_file_still_loads(self):
        with tempfile.TemporaryDirectory() as d:
            stub, path = _groups_stub(d)
            _write(path, [{"name": "a"}])
            with mock.patch.object(app, "messagebox"):
                self.assertEqual(len(stub.load_script_groups()), 1)
            self.assertEqual(os.listdir(d), ["script_groups.json"])


class SaveLastUsedExtraTests(unittest.TestCase):
    def _stub(self, d):
        stub = GUI.__new__(GUI)
        stub.config_file = os.path.join(d, "db_profiles.json")
        stub.saved_profiles = {}
        return stub

    def test_other_fields_and_password_untouched(self):
        with tempfile.TemporaryDirectory() as d:
            stub = self._stub(d)
            disk = {
                "a": {"db_user": "u", "db_password": "pw!x", "extra": [1, 2]},
                "new": {"db_type": "mysql"},
                "last_used_profile": "old",
            }
            _write(stub.config_file, disk)
            stub.save_last_used_profile("new")
            data = _read(stub.config_file)
            disk["last_used_profile"] = "new"
            self.assertEqual(data, disk)
            self.assertEqual([f for f in os.listdir(d)], ["db_profiles.json"])

    def test_non_object_file_not_overwritten(self):
        with tempfile.TemporaryDirectory() as d:
            stub = self._stub(d)
            _write(stub.config_file, ["x"])
            stub.save_last_used_profile("a")
            self.assertEqual(_read(stub.config_file), ["x"])

    def test_missing_file_is_created(self):
        with tempfile.TemporaryDirectory() as d:
            stub = self._stub(d)
            stub.saved_profiles = {"a": {"db_type": "oracle"}}
            stub.save_last_used_profile("a")
            self.assertEqual(_read(stub.config_file)["last_used_profile"], "a")


class ImportExtraTests(unittest.TestCase):
    def _run(self, payload):
        with tempfile.TemporaryDirectory() as d:
            stub = GUI.__new__(GUI)
            stub.config_file = os.path.join(d, "p.json")
            stub.saved_profiles = {}
            src = os.path.join(d, "imp.json")
            _write(src, payload)
            stub._block_if_busy = lambda *_a, **_k: False
            stub._show_import_preview_dialog = mock.Mock()
            with mock.patch.object(
                app.filedialog, "askopenfilename", return_value=src
            ), mock.patch.object(app, "messagebox") as mb:
                stub.import_profiles_dialog()
            return stub, mb

    def test_non_dict_values_filtered(self):
        stub, mb = self._run(
            {
                "profiles": {
                    "p": {"db_type": "oracle"},
                    "q": "str",
                    "r": 5,
                    "last_used_profile": {"x": 1},
                }
            }
        )
        shown = stub._show_import_preview_dialog.call_args[0][0]
        self.assertEqual(list(shown), ["p"])

    def test_profiles_not_dict_no_crash(self):
        stub, mb = self._run({"profiles": ["a"]})
        # must not raise; no profile named last_used_profile
        for call in stub._show_import_preview_dialog.call_args_list:
            self.assertNotIn("last_used_profile", call[0][0])


class ReselectEdgeTests(unittest.TestCase):
    def _gui(self):
        g = GUI.__new__(GUI)
        g._block_if_busy = lambda *_a, **_k: False
        g.profile_combo = mock.Mock()
        g.load_profile_data = mock.Mock()
        g.update_jobs_list = mock.Mock()
        g.jobs_container = object()
        return g

    def test_delete_only_profile_then_recreate_same_name_loads_new_values(self):
        """Delete the active (only) profile, recreate same name, select it -> must load."""
        # Simulate real flow using real update_profile_list + on_profile_selected
        g = self._gui()
        g._active_profile = "a"  # loaded by load_profile_data earlier
        g.saved_profiles = {}  # profile deleted
        combo_state = {"v": "a"}
        g.profile_combo.get.side_effect = lambda: combo_state["v"]
        g.profile_combo.set.side_effect = lambda v: combo_state.__setitem__("v", v)
        g.profile_combo.__setitem__ = mock.Mock()
        g.engine = None
        g._reset_profile_connection_state = mock.Mock()
        g.update_profile_list()  # after delete: combo cleared
        self.assertEqual(combo_state["v"], "")
        g.saved_profiles = {"a": {"db_user": "NEW"}}  # re-created / imported
        combo_state["v"] = "a"  # user picks it
        g.on_profile_selected()
        g.load_profile_data.assert_called_once_with("a")

    def test_delete_active_with_others_loads_first(self):
        g = self._gui()
        g._active_profile = "a"
        g.saved_profiles = {"b": {}}
        combo_state = {"v": "a"}
        g.profile_combo.get.side_effect = lambda: combo_state["v"]
        g.profile_combo.current.side_effect = lambda i: combo_state.__setitem__("v", "b")
        g.profile_combo.__setitem__ = mock.Mock()
        g.engine = None
        g.update_profile_list()
        g.load_profile_data.assert_called_once_with("b")


if __name__ == "__main__":
    unittest.main()
