"""W20: malformed entries read from script_groups.json / saved_jobs.

Real (withdrawn) Tk root and real dialog, APP_DIR in a temporary directory and
messagebox / filedialog mocked, so no real file is touched. Skipped when no
display is available.
"""

import copy
import json
import os
import sys
import tempfile
import time
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import database_connect_gui as app  # noqa: E402
from handoff_protocol import HandoffRequest, HandoffStatus  # noqa: E402

PROFILE = "P1"

# dropped by the loader (it keeps dicts with a truthy "name" only)
DROPPED = ["text", 5, None, [], {"profile": PROFILE}, {"name": "", "profile": PROFILE}]

# pass the loader but cannot be shown / run
MALFORMED = [
    {"name": 7, "profile": PROFILE, "scripts": []},
    {"name": "StrScripts", "profile": PROFILE, "scripts": "x"},
    {"name": "DictScripts", "profile": PROFILE, "scripts": {}},
    {"name": "NullScripts", "profile": PROFILE, "scripts": None},
    {
        "name": "MixedScripts",
        "profile": PROFILE,
        "scripts": [{"name": "s", "query": "SELECT 1"}, "not a dict"],
    },
]

VALID = [
    {
        "name": "Alpha",
        "profile": PROFILE,
        "created": "c1",
        "scripts": [{"name": "a1", "query": "SELECT 1", "run_index": 3, "_runtime": 1}],
    },
    {
        "name": "Foreign",
        "profile": "P2",
        "created": "c2",
        "scripts": [{"name": "f1", "query": "SELECT 2"}],
    },
]
ALPHA_ON_DISK = {
    "name": "Alpha",
    "profile": PROFILE,
    "created": "c1",
    "scripts": [{"name": "a1", "query": "SELECT 1"}],
}


class _Case(unittest.TestCase):
    groups = DROPPED + MALFORMED + VALID

    def setUp(self):
        try:
            self.root = app.tk.Tk()
        except app.tk.TclError as error:  # pragma: no cover - no display
            self.skipTest(f"Tk not available: {error}")
        self.addCleanup(self._destroy_root)
        self.root.withdraw()
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = tmp.name
        self.messagebox = self._patch("messagebox")
        self.filedialog = self._patch("filedialog")
        self.messagebox.askyesno.return_value = True
        patcher = mock.patch.object(app, "APP_DIR", self.tmp)
        patcher.start()
        self.addCleanup(patcher.stop)

        self.path = os.path.join(self.tmp, "script_groups.json")
        with open(self.path, "w", encoding="utf-8") as handle:
            json.dump({"version": 1, "groups": copy.deepcopy(self.groups)}, handle)

        self.errors = []
        self.root.report_callback_exception = lambda *exc: self.errors.append(exc[1])
        self.gui = app.DatabaseConnectorGUI(self.root)
        self.gui.saved_profiles = {PROFILE: {}, "P2": {}}
        self.gui.profile_combo.set(PROFILE)
        self.addCleanup(lambda: self.assertEqual(self.errors, [], "Tk callback raised"))

    def _patch(self, name):
        patcher = mock.patch.object(app, name)
        self.addCleanup(patcher.stop)
        return patcher.start()

    def _destroy_root(self):
        try:
            for timer in self.root.tk.splitlist(self.root.tk.call("after", "info")):
                self.root.tk.call("after", "cancel", timer)
            self.root.destroy()
        except app.tk.TclError:
            pass

    # ---- helpers ---------------------------------------------------------
    def walk(self, widget):
        for child in widget.winfo_children():
            yield child
            yield from self.walk(child)

    def open_dialog(self):
        self.gui.show_script_groups_dialog()
        self.dialog = self.gui._script_groups_window
        self.root.update()
        boxes = [w for w in self.walk(self.dialog) if isinstance(w, app.tk.Listbox)]
        self.groups_box = next(w for w in boxes if int(w.cget("height")) != 9)

    def rows(self):
        return list(self.groups_box.get(0, app.tk.END))

    def press(self, text):
        found = [
            w
            for w in self.walk(self.dialog)
            if isinstance(w, app.ttk.Button) and w.cget("text") == text
        ]
        self.assertEqual(len(found), 1, f"button {text!r}")
        found[0].invoke()
        self.root.update()

    def new_group(self, name):
        self.gui._ask_group_text = mock.Mock(return_value=name)
        self.press("＋ New Group")

    def rename_selected(self, name):
        self.gui._ask_group_text = mock.Mock(return_value=name)
        self.press("✎  Rename")

    def disk(self):
        with open(self.path, encoding="utf-8") as handle:
            return json.load(handle)["groups"]

    def assert_malformed_kept(self):
        on_disk = self.disk()
        for entry in MALFORMED:
            self.assertIn(entry, on_disk)

    def import_file(self, groups, replace=None):
        source = os.path.join(self.tmp, "incoming.json")
        with open(source, "w", encoding="utf-8") as handle:
            json.dump({"groups": groups}, handle)
        self.filedialog.askopenfilename.return_value = source
        self.messagebox.askyesnocancel.return_value = replace
        return self.gui.sidebar_import_script_groups()


class TestDialogWithMalformedGroups(_Case):
    def test_open_shows_only_usable_groups_of_profile(self):
        self.open_dialog()
        self.assertEqual(self.rows(), ["Alpha  (1)"])

    def test_add_rename_delete_keep_malformed_on_disk_and_after_reload(self):
        self.open_dialog()
        self.new_group("Beta")
        self.assert_malformed_kept()
        self.assertEqual(self.rows(), ["Alpha  (1)", "Beta  (0)"])
        self.rename_selected("Beta2")
        self.assert_malformed_kept()
        self.assertEqual(self.rows(), ["Alpha  (1)", "Beta2  (0)"])
        self.press("\U0001f5d1  Delete")
        self.assert_malformed_kept()
        self.assertEqual(self.rows(), ["Alpha  (1)"])
        self.assertEqual(self.disk(), MALFORMED + [ALPHA_ON_DISK, VALID[1]])
        # reload from disk, then open again
        self.gui.script_groups = self.gui.load_script_groups()
        self.assertEqual(self.gui.script_groups, self.disk())
        self.gui._script_groups_refresh(None)
        self.assertEqual(self.rows(), ["Alpha  (1)"])

    def test_export_has_only_usable_groups_of_profile(self):
        target = os.path.join(self.tmp, "out.json")
        self.filedialog.asksaveasfilename.return_value = target
        self.assertEqual(self.gui.sidebar_export_script_groups(), target)
        with open(target, encoding="utf-8") as handle:
            exported = json.load(handle)["groups"]
        self.assertEqual(exported, [{k: ALPHA_ON_DISK[k] for k in ("name", "created", "scripts")}])

    def test_dialog_export_button(self):
        target = os.path.join(self.tmp, "out.json")
        self.filedialog.asksaveasfilename.return_value = target
        self.open_dialog()
        self.press("⇩  Export Groups")
        with open(target, encoding="utf-8") as handle:
            self.assertEqual([g["name"] for g in json.load(handle)["groups"]], ["Alpha"])

    def test_import_new_group_keeps_malformed(self):
        self.open_dialog()
        self.assertEqual(self.import_file([{"name": "Imp", "scripts": []}]), "Imp")
        self.assert_malformed_kept()
        self.assertEqual(self.rows(), ["Alpha  (1)", "Imp  (0)"])
        self.assertIn(
            "Imp", [g["name"] for g in self.gui.load_script_groups() if isinstance(g["name"], str)]
        )

    def test_import_replace_of_usable_group_leaves_malformed_twin(self):
        self.import_file(
            [{"name": "StrScripts", "scripts": []}, {"name": "Alpha", "scripts": []}],
            replace=True,
        )
        self.assert_malformed_kept()
        names = [g["name"] for g in self.disk() if g.get("profile") == PROFILE]
        self.assertEqual(names.count("Alpha"), 1)
        self.assertEqual(names.count("StrScripts"), 2)

    def test_hidden_group_name_does_not_block_new_group(self):
        self.open_dialog()
        self.new_group("StrScripts")
        self.messagebox.showwarning.assert_not_called()
        self.assertEqual(self.rows(), ["Alpha  (1)", "StrScripts  (0)"])
        self.assert_malformed_kept()

    def test_delete_profile_counts_and_removes_malformed_of_that_profile(self):
        self.assertEqual(self.gui._delete_profile_jobs_and_groups(PROFILE), [])
        self.assertEqual(self.disk(), [VALID[1]])


class TestHandoffWithHiddenTwin(_Case):
    """A group the window hides must be skipped by handoff too: the user sees
    one group of that name and cannot remove the other one."""

    def apply(self, name):
        return self.gui._apply_handoff_request(HandoffRequest("r1", PROFILE, name, None))

    def test_handoff_usable_group_is_ok(self):
        self.assertEqual(self.apply("Alpha"), HandoffStatus.OK)

    def test_handoff_group_created_over_hidden_name_is_ok(self):
        self.open_dialog()
        self.new_group("StrScripts")
        self.assertEqual(self.rows(), ["Alpha  (1)", "StrScripts  (0)"])
        self.assertEqual(self.apply("StrScripts"), HandoffStatus.OK)

    def test_handoff_group_imported_over_hidden_name_is_ok(self):
        self.import_file([{"name": "DictScripts", "scripts": []}])
        self.assertEqual(self.apply("DictScripts"), HandoffStatus.OK)


class _SyncThread:
    """Run the worker on the calling thread, so its errors reach the test."""

    def __init__(self, target=None, args=(), kwargs=None, **_ignored):
        self.target, self.args, self.kwargs = target, args, kwargs or {}

    def start(self):
        self.target(*self.args, **self.kwargs)


class TestScriptWithNullQuery(_Case):
    """'"query": null' passes the loader and the group filter."""

    groups = [
        {
            "name": "A",
            "profile": PROFILE,
            "scripts": [
                {"name": "a", "query": None},
                {"name": "b", "query": "SELECT 1"},
            ],
        }
    ]

    def setUp(self):
        super().setUp()
        patcher = mock.patch.object(app.threading, "Thread", _SyncThread)
        patcher.start()
        self.addCleanup(patcher.stop)
        # connected, with no real database behind it
        self.gui.engine = mock.MagicMock()
        self.gui.read_sql_dataframe = mock.Mock(return_value=app.pd.DataFrame({"x": [1]}))
        self.gui._execute_modification = mock.Mock(return_value=0)
        self.gui.show_table_popup = mock.Mock()
        self.gui._confirm_data_change = mock.Mock(return_value=False)

    def bytes_on_disk(self):
        with open(self.path, "rb") as handle:
            return handle.read()

    def pump(self):
        for _ in range(3):
            self.root.update()

    def test_open_dialog_does_not_crash(self):
        self.open_dialog()
        self.assertEqual(self.rows(), ["A  (2)"])

    def test_run_script_says_sql_is_empty(self):
        before = self.bytes_on_disk()
        self.open_dialog()
        self.press("\u25b6  Run Script")
        self.messagebox.showwarning.assert_called_once_with("Warning", "SQL Query is empty")
        self.messagebox.showerror.assert_not_called()
        self.gui.read_sql_dataframe.assert_not_called()
        self.gui._execute_modification.assert_not_called()
        self.assertFalse(self.gui._is_busy())
        self.assertIsNone(self.gui.script_groups[0]["scripts"][0]["query"])
        self.assertEqual(self.bytes_on_disk(), before)

    def test_run_group_declined_confirmation_runs_nothing(self):
        self.open_dialog()
        self.press("\u25b6  Run Group")
        self.pump()
        self.gui._confirm_data_change.assert_called_once()
        asked = self.gui._confirm_data_change.call_args.args[0]
        self.assertEqual([j["query"] for j in asked], ["", "SELECT 1"])
        self.gui.read_sql_dataframe.assert_not_called()
        self.gui._execute_modification.assert_not_called()
        self.assertFalse(self.gui._is_busy())

    def test_run_group_confirmed_completes_and_runs_the_valid_script(self):
        before = self.bytes_on_disk()
        self.gui._confirm_data_change.return_value = True
        self.open_dialog()
        self.press("\u25b6  Run Group")
        self.pump()
        self.gui.read_sql_dataframe.assert_called_once()
        self.assertEqual(self.gui.read_sql_dataframe.call_args.args[0], "SELECT 1")
        self.assertFalse(self.gui._is_busy())
        self.assertIsNone(self.gui.script_groups[0]["scripts"][0]["query"])
        self.assertEqual(self.bytes_on_disk(), before)

    def test_export_group_skips_the_null_script(self):
        before = self.bytes_on_disk()
        target = os.path.join(self.tmp, "out.xlsx")
        self.filedialog.asksaveasfilename.return_value = target
        self.open_dialog()
        self.press("\u21e9  Export Group to Excel")
        self.pump()
        self.assertTrue(os.path.isfile(target))
        self.messagebox.showerror.assert_not_called()
        self.messagebox.showinfo.assert_called_once()
        self.assertIn(
            "Success: 1 | Warning: 0 | Failed: 0 | Skipped: 1",
            self.messagebox.showinfo.call_args.args[1],
        )
        self.gui.read_sql_dataframe.assert_called_once()
        self.assertFalse(self.gui._is_busy())
        self.assertEqual(self.bytes_on_disk(), before)

    def test_edit_then_cancel_keeps_null(self):
        before = self.bytes_on_disk()
        self.open_dialog()
        seen = []

        def cancel():
            editors = [
                w
                for w in self.walk(self.dialog)
                if isinstance(w, app.tk.Toplevel) and w.title() == "Edit Script"
            ]
            if not editors:
                self.root.after(20, cancel)
                return
            text = next(w for w in self.walk(editors[0]) if isinstance(w, app.tk.Text))
            seen.append(text.get("1.0", "end-1c"))
            next(
                w
                for w in self.walk(editors[0])
                if isinstance(w, app.tk.Button) and w.cget("text") == "Cancel"
            ).invoke()

        self.root.after(20, cancel)
        self.press("\u270e Edit")
        self.assertEqual(seen, [""])
        self.assertIsNone(self.gui.script_groups[0]["scripts"][0]["query"])
        self.assertEqual(self.bytes_on_disk(), before)
        # a later, unrelated save must still write null
        self.new_group("Other")
        self.assertIsNone(self.disk()[0]["scripts"][0]["query"])


class TestHandoffSwitchProfileWithMalformedTwins(_Case):
    """The request is for another Profile that has a usable group and
    malformed groups with the same name."""

    groups = [
        {"name": "X", "profile": "P2", "scripts": "x"},
        {"name": "X", "profile": "P2", "scripts": [{"name": "s", "query": "SELECT 9"}, 5]},
        {"name": "X", "profile": "P2", "scripts": [{"name": "s", "query": "SELECT 1"}]},
    ]

    def assert_switched_and_selected(self, script_name):
        status = self.gui._apply_handoff_request(HandoffRequest("r1", "P2", "X", script_name))
        self.root.update()
        self.assertEqual(status, HandoffStatus.OK)
        self.assertEqual(self.gui.profile_combo.get(), "P2")
        self.dialog = self.gui._script_groups_window
        boxes = [w for w in self.walk(self.dialog) if isinstance(w, app.tk.Listbox)]
        groups_box = next(w for w in boxes if int(w.cget("height")) != 9)
        self.assertEqual(groups_box.get(0, app.tk.END), ("X  (1)",))
        self.assertEqual(groups_box.curselection(), (0,))

    def test_group_only(self):
        self.assert_switched_and_selected(None)

    def test_group_and_script(self):
        self.assert_switched_and_selected("s")

    def test_window_already_open_on_the_other_profile(self):
        self.open_dialog()
        self.assert_switched_and_selected("s")


class TestSavedJobsWithNonDictEntries(_Case):
    def setUp(self):
        super().setUp()
        self.job = {"name": "j1", "query": "SELECT 1", "profile": PROFILE}
        self.gui.saved_jobs = ["text", None, 5, [], self.job]
        self.gui.jobs_file = os.path.join(self.tmp, "saved_jobs.json")

    def test_list_and_current_profile_jobs_skip_non_dicts(self):
        self.gui.update_jobs_list()
        self.assertEqual(self.gui._current_profile_jobs(), [self.job])

    def test_loader_refuses_file_with_non_dict_and_keeps_it(self):
        with open(self.gui.jobs_file, "w", encoding="utf-8") as handle:
            json.dump(["text", self.job], handle)
        with open(self.gui.jobs_file, "rb") as handle:
            before = handle.read()
        self.assertEqual(self.gui.load_jobs(), [])
        with open(self.gui.jobs_file, "rb") as handle:
            self.assertEqual(handle.read(), before)


NON_TEXT_QUERIES = [123, ["x"], None]


class _ConnectedCase(_Case):
    """Connected with no real database; the run/export worker is synchronous."""

    def setUp(self):
        super().setUp()
        patcher = mock.patch.object(app.threading, "Thread", _SyncThread)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.gui.engine = mock.MagicMock()
        self.gui.read_sql_dataframe = mock.Mock(return_value=app.pd.DataFrame({"x": [1]}))
        self.gui._execute_modification = mock.Mock(return_value=0)
        self.gui.show_table_popup = mock.Mock()
        self.gui._confirm_data_change = mock.Mock(return_value=True)
        self.target = os.path.join(self.tmp, "out.xlsx")
        self.filedialog.asksaveasfilename.return_value = self.target

    def pump(self):
        for _ in range(3):
            self.root.update()

    def read_bytes(self, path):
        with open(path, "rb") as handle:
            return handle.read()

    def assert_not_stuck(self):
        self.pump()
        self.assertFalse(self.gui._is_busy())
        # buttons are unlocked by a 300 ms poll (_refresh_stop_buttons)
        deadline = time.monotonic() + 0.7
        while time.monotonic() < deadline:
            self.root.update()
            time.sleep(0.02)
        for name in (
            "run_all_btn",
            "execute_btn",
            "inspect_btn",
            "save_job_btn",
            "export_excel_btn",
        ):
            self.assertEqual(str(getattr(self.gui, name).cget("state")), "normal", name)
        self.assertNotIn("Exporting", self.gui.export_excel_btn.cget("text"))

    def assert_export_summary(self, summary):
        self.messagebox.showerror.assert_not_called()
        self.assertTrue(os.path.isfile(self.target))
        self.assertIn(summary, self.messagebox.showinfo.call_args.args[1])


class TestSavedJobsWithNonTextQuery(_ConnectedCase):
    def setUp(self):
        super().setUp()
        queries = NON_TEXT_QUERIES + ["SELECT 1"]
        jobs = [{"name": f"j{i}", "query": q, "profile": PROFILE} for i, q in enumerate(queries)]
        self.gui.jobs_file = os.path.join(self.tmp, "saved_jobs.json")
        with open(self.gui.jobs_file, "w", encoding="utf-8") as handle:
            json.dump(jobs, handle)
        self.before = self.read_bytes(self.gui.jobs_file)
        self.gui.saved_jobs = self.gui.load_jobs()
        self.gui.update_jobs_list()

    def assert_jobs_unchanged(self):
        self.assertEqual(self.read_bytes(self.gui.jobs_file), self.before)
        self.assertEqual([j["query"] for j in self.gui.saved_jobs], NON_TEXT_QUERIES + ["SELECT 1"])

    def test_run_all_completes(self):
        self.gui.run_selected_job()
        self.assert_not_stuck()
        self.messagebox.showerror.assert_not_called()
        self.gui.read_sql_dataframe.assert_called_once()
        self.assertEqual(
            [c.args[0] for c in self.gui._execute_modification.call_args_list], ["", "", ""]
        )
        self.assert_jobs_unchanged()

    def test_export_completes(self):
        self.gui.export_jobs_to_excel()
        self.assert_not_stuck()
        self.assert_export_summary("Success: 1 | Warning: 0 | Failed: 0 | Skipped: 3")
        self.gui.read_sql_dataframe.assert_called_once()
        self.gui._execute_modification.assert_not_called()
        self.assert_jobs_unchanged()

    def test_export_of_one_non_text_job(self):
        for job in self.gui.saved_jobs[:3]:
            with self.subTest(query=job["query"]):
                self.gui.export_jobs_to_excel(jobs_override=[job])
                self.assert_not_stuck()
                self.assert_export_summary("Success: 0 | Warning: 0 | Failed: 0 | Skipped: 1")
        self.gui.read_sql_dataframe.assert_not_called()
        self.assert_jobs_unchanged()

    def test_export_after_run_all_reuses_cached_result(self):
        self.gui.run_selected_job()
        self.assert_not_stuck()
        with mock.patch.object(app, "ui_dialog", return_value=True) as dialog:
            self.gui.export_jobs_to_excel()
            self.assert_not_stuck()
        dialog.assert_called_once()
        self.assert_export_summary("Success: 1 | Warning: 0 | Failed: 0 | Skipped: 3")
        self.gui.read_sql_dataframe.assert_called_once()  # by Run All only
        self.assert_jobs_unchanged()

    def test_export_job_without_query_key_is_not_fatal(self):
        # R24-B3: a job without "query" is an empty query (same as W21), not a KeyError
        self.gui.export_jobs_to_excel(jobs_override=[{"name": "nokey", "profile": PROFILE}])
        self.assert_not_stuck()
        self.assert_export_summary("Success: 0 | Warning: 0 | Failed: 0 | Skipped: 1")
        self.gui.read_sql_dataframe.assert_not_called()
        self.assert_jobs_unchanged()


class TestScriptGroupWithNonTextQuery(_ConnectedCase):
    groups = [
        {
            "name": "A",
            "profile": PROFILE,
            "scripts": [
                {"name": f"s{i}", "query": q} for i, q in enumerate(NON_TEXT_QUERIES + ["SELECT 1"])
            ],
        }
    ]

    def test_run_group(self):
        before = self.read_bytes(self.path)
        self.open_dialog()
        self.press("▶  Run Group")
        self.assert_not_stuck()
        self.messagebox.showerror.assert_not_called()
        self.gui.read_sql_dataframe.assert_called_once()
        self.assertEqual(self.read_bytes(self.path), before)

    def test_export_group(self):
        before = self.read_bytes(self.path)
        self.open_dialog()
        self.press("⇩  Export Group to Excel")
        self.assert_not_stuck()
        self.assert_export_summary("Success: 1 | Warning: 0 | Failed: 0 | Skipped: 3")
        self.assertEqual(self.read_bytes(self.path), before)


if __name__ == "__main__":
    unittest.main()
