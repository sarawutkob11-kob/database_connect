"""R26-T7 (B6): script_groups_unreadable_*.json is not created again when a copy
with identical content already exists. Jobs/profiles keep a copy every time.

Everything happens in a temporary directory (APP_DIR patched); the clock used for
the copy name is faked so every call gets a different timestamp.
"""

import datetime
import glob
import json
import os
import sys
import tempfile
import types
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import database_connect_gui as app  # noqa: E402

G = app.DatabaseConnectorGUI
BROKEN_A = b'{"version": 1, "groups": [ {"name": "x"'  # truncated JSON
BROKEN_B = b'{"version": 1, "groups": [ {"name": "y"'


class _Clock:
    """datetime stand-in: every now() is one second later."""

    def __init__(self):
        self.t = datetime.datetime(2026, 1, 1, 0, 0, 0)

    def now(self):
        self.t += datetime.timedelta(seconds=1)
        return self.t


class _Case(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = tmp.name
        clock = _Clock()
        for p in (
            mock.patch.object(app, "APP_DIR", self.dir),
            mock.patch.object(app, "messagebox"),
            mock.patch.object(app, "_dt", types.SimpleNamespace(datetime=clock)),
        ):
            p.start()
            self.addCleanup(p.stop)
        self.gui = G.__new__(G)
        self.path = os.path.join(self.dir, "script_groups.json")

    def write(self, data: bytes, name="script_groups.json"):
        path = os.path.join(self.dir, name)
        with open(path, "wb") as fh:
            fh.write(data)
        return path

    def copies(self, prefix="script_groups"):
        return sorted(glob.glob(os.path.join(self.dir, f"{prefix}_unreadable_*.json")))

    def original(self):
        with open(self.path, "rb") as fh:
            return fh.read()


class BrokenJsonTests(_Case):
    def test_first_load_creates_one_copy_and_keeps_original(self):
        self.write(BROKEN_A)
        self.assertEqual(self.gui.load_script_groups(), [])
        copies = self.copies()
        self.assertEqual(len(copies), 1)
        with open(copies[0], "rb") as fh:
            self.assertEqual(fh.read(), BROKEN_A)
        self.assertEqual(self.original(), BROKEN_A)
        self.assertFalse(getattr(self.gui, "_script_groups_save_blocked", False))

    def test_three_loads_leave_one_copy(self):
        self.write(BROKEN_A)
        for _ in range(3):
            self.gui.load_script_groups()
        self.assertEqual(len(self.copies()), 1)

    def test_three_loads_never_touch_original_and_do_not_block_save(self):
        self.write(BROKEN_A)
        for _ in range(3):
            self.gui.load_script_groups()
            self.assertEqual(self.original(), BROKEN_A)
            self.assertFalse(getattr(self.gui, "_script_groups_save_blocked", False))

    def test_different_broken_content_gets_new_copy(self):
        self.write(BROKEN_A)
        self.gui.load_script_groups()
        self.write(BROKEN_B)
        self.gui.load_script_groups()
        contents = set()
        for c in self.copies():
            with open(c, "rb") as fh:
                contents.add(fh.read())
        self.assertEqual(contents, {BROKEN_A, BROKEN_B})
        self.assertEqual(len(self.copies()), 2)

    def test_content_seen_before_is_not_copied_again(self):
        self.write(BROKEN_A)
        self.gui.load_script_groups()
        self.write(BROKEN_B)
        self.gui.load_script_groups()
        self.write(BROKEN_A)
        self.gui.load_script_groups()
        self.assertEqual(len(self.copies()), 2)

    def test_same_size_different_bytes_still_copied(self):
        a = b'{"groups": [1,'
        b = b'{"groups": [2,'
        self.assertEqual(len(a), len(b))
        self.write(a)
        self.gui.load_script_groups()
        self.write(b)
        self.gui.load_script_groups()
        self.write(a)
        self.gui.load_script_groups()  # a again: no third copy
        self.assertEqual(len(self.copies()), 2)


class MalformedEntryTests(_Case):
    DATA = {"version": 1, "groups": [{"name": "ok", "scripts": []}, "bad-entry", {"no": "name"}]}

    def _write_data(self):
        return self.write(json.dumps(self.DATA).encode("utf-8"))

    def test_first_load_keeps_good_group_and_one_copy(self):
        self._write_data()
        kept = self.gui.load_script_groups()
        self.assertEqual([g["name"] for g in kept], ["ok"])
        self.assertEqual(len(self.copies()), 1)

    def test_three_loads_leave_one_copy(self):
        self._write_data()
        for _ in range(3):
            kept = self.gui.load_script_groups()
            self.assertEqual([g["name"] for g in kept], ["ok"])
        self.assertEqual(len(self.copies()), 1)

    def test_original_bytes_unchanged_and_not_blocked(self):
        self._write_data()
        before = self.original()
        for _ in range(3):
            self.gui.load_script_groups()
        self.assertEqual(self.original(), before)
        self.assertFalse(getattr(self.gui, "_script_groups_save_blocked", False))

    def test_different_malformed_content_gets_new_copy(self):
        self._write_data()
        self.gui.load_script_groups()
        other = {"version": 1, "groups": [{"name": "ok2"}, 42]}
        self.write(json.dumps(other).encode("utf-8"))
        self.gui.load_script_groups()
        self.assertEqual(len(self.copies()), 2)

    def test_valid_file_makes_no_copy(self):
        self.write(json.dumps({"version": 1, "groups": [{"name": "ok"}]}).encode("utf-8"))
        self.gui.load_script_groups()
        self.assertEqual(self.copies(), [])


class CopyFailureTests(_Case):
    def test_copy_failure_blocks_save_broken_json(self):
        self.write(BROKEN_A)
        with mock.patch("shutil.copy2", side_effect=OSError("locked")):
            self.assertEqual(self.gui.load_script_groups(), [])
        self.assertTrue(self.gui._script_groups_save_blocked)
        self.assertEqual(self.copies(), [])
        self.assertEqual(self.original(), BROKEN_A)

    def test_copy_failure_blocks_save_malformed_entry(self):
        self.write(json.dumps({"groups": [{"name": "ok"}, 7]}).encode("utf-8"))
        with mock.patch("shutil.copy2", side_effect=OSError("locked")):
            self.gui.load_script_groups()
        self.assertTrue(self.gui._script_groups_save_blocked)

    def test_copy_failure_after_earlier_different_copy_still_blocks(self):
        self.write(BROKEN_A)
        self.gui.load_script_groups()
        self.write(BROKEN_B)
        with mock.patch("shutil.copy2", side_effect=OSError("locked")):
            self.gui.load_script_groups()
        self.assertTrue(self.gui._script_groups_save_blocked)


class JobsAndProfilesUnchangedTests(_Case):
    """dedupe is for script_groups only: jobs/profiles copy on every call."""

    def test_jobs_copy_every_time(self):
        path = self.write(BROKEN_A, "saved_jobs.json")
        for _ in range(3):
            self.assertFalse(self.gui._handle_unreadable_file(path, "Saved Jobs", "bad"))
        self.assertEqual(len(self.copies("saved_jobs")), 3)

    def test_profiles_copy_every_time(self):
        path = self.write(BROKEN_A, "db_profiles.json")
        for _ in range(3):
            self.gui._handle_unreadable_file(path, "Profiles", "bad")
        self.assertEqual(len(self.copies("db_profiles")), 3)

    def test_jobs_copy_failure_returns_blocked(self):
        path = self.write(BROKEN_A, "saved_jobs.json")
        with mock.patch("shutil.copy2", side_effect=OSError("locked")):
            self.assertTrue(self.gui._handle_unreadable_file(path, "Saved Jobs", "bad"))

    def test_preserve_unreadable_file_default_always_copies(self):
        path = self.write(BROKEN_A, "other.json")
        first = app.preserve_unreadable_file(path)
        second = app.preserve_unreadable_file(path)
        self.assertTrue(first and second)
        self.assertNotEqual(first, second)
        self.assertTrue(os.path.basename(first).startswith("other_unreadable_"))


class QaExtraTests(_Case):
    def test_same_name_pattern_but_different_content_makes_new_copy(self):
        self.write(BROKEN_A)
        self.write(BROKEN_B, "script_groups_unreadable_20200101_000000.json")
        self.gui.load_script_groups()
        self.assertEqual(len(self.copies()), 2)
        self.assertFalse(getattr(self.gui, "_script_groups_save_blocked", False))

    def test_unreadable_candidate_copy_means_new_copy(self):
        self.write(BROKEN_A)
        self.gui.load_script_groups()
        real = app._file_sha256
        orig = self.path

        def flaky(p):
            if p == orig:
                return real(p)
            raise PermissionError("locked")

        with mock.patch.object(app, "_file_sha256", side_effect=flaky):
            self.gui.load_script_groups()
        self.assertEqual(len(self.copies()), 2)

    def test_source_hash_failure_means_new_copy(self):
        self.write(BROKEN_A)
        self.gui.load_script_groups()
        with mock.patch.object(app, "_file_sha256", side_effect=OSError("x")):
            self.gui.load_script_groups()
        self.assertEqual(len(self.copies()), 2)

    def test_copy_deleted_between_loads_is_recreated(self):
        self.write(BROKEN_A)
        self.gui.load_script_groups()
        os.remove(self.copies()[0])
        self.gui.load_script_groups()
        self.assertEqual(len(self.copies()), 1)
        with open(self.copies()[0], "rb") as fh:
            self.assertEqual(fh.read(), BROKEN_A)

    def test_deleted_copy_and_copy_failure_blocks_save(self):
        self.write(BROKEN_A)
        self.gui.load_script_groups()
        os.remove(self.copies()[0])
        with mock.patch("shutil.copy2", side_effect=OSError("locked")):
            self.gui.load_script_groups()
        self.assertTrue(self.gui._script_groups_save_blocked)

    def test_malformed_entry_copy_failure_after_old_different_copy_blocks(self):
        self.write(BROKEN_A)
        self.gui.load_script_groups()
        self.write(json.dumps({"groups": [{"name": "ok"}, 7]}).encode("utf-8"))
        with mock.patch("shutil.copy2", side_effect=OSError("locked")):
            self.gui.load_script_groups()
        self.assertTrue(self.gui._script_groups_save_blocked)

    def test_reused_copy_state_same_as_new_copy_state(self):
        self.write(BROKEN_A)
        self.gui.load_script_groups()
        first = getattr(self.gui, "_script_groups_save_blocked", False)
        self.gui.load_script_groups()
        second = getattr(self.gui, "_script_groups_save_blocked", False)
        self.assertEqual(first, second)
        self.assertFalse(second)

    def test_reuse_does_not_unblock_after_copy_failure_in_new_instance(self):
        # fresh instance, copy exists with identical bytes -> not blocked even if
        # copy2 would fail (nothing needs copying)
        self.write(BROKEN_A)
        self.gui.load_script_groups()
        g2 = G.__new__(G)
        with mock.patch("shutil.copy2", side_effect=OSError("locked")):
            g2.load_script_groups()
        self.assertFalse(g2._script_groups_save_blocked)
        self.assertEqual(len(self.copies()), 1)

    def test_pattern_ignores_other_files(self):
        self.write(BROKEN_A)
        self.write(BROKEN_A, "script_groups_unreadable_x.json.bak")
        self.write(BROKEN_A, "saved_jobs_unreadable_20200101_000000.json")
        self.write(BROKEN_A, "db_profiles_unreadable_20200101_000000.json")
        self.gui.load_script_groups()
        self.assertEqual(len(self.copies()), 1)

    def test_pattern_ignores_bak_only(self):
        self.write(BROKEN_A)
        self.write(BROKEN_A, "script_groups_unreadable_x.json.bak")
        self.assertIsNone(app._identical_unreadable_copy(self.path))

    def test_warning_shown_every_time(self):
        self.write(BROKEN_A)
        for _ in range(3):
            self.gui.load_script_groups()
        self.assertEqual(app.messagebox.showwarning.call_count, 3)

    def test_empty_file_dedupes_too(self):
        self.write(b"")
        for _ in range(2):
            self.gui.load_script_groups()
        self.assertEqual(len(self.copies()), 1)

    def test_special_chars_in_dir_name(self):
        sub = os.path.join(self.dir, "a[b]c")
        os.makedirs(sub)
        with mock.patch.object(app, "APP_DIR", sub):
            with open(os.path.join(sub, "script_groups.json"), "wb") as fh:
                fh.write(BROKEN_A)
            for _ in range(2):
                self.gui.load_script_groups()
        self.assertEqual(
            len(glob.glob(os.path.join(glob.escape(sub), "script_groups_unreadable_*.json"))), 1
        )


if __name__ == "__main__":
    unittest.main()
