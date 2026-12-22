"""Round 25 T6: Run All job-profile guard (O6), "ใช้ผลเดิม" after a Job is
edited during Run All (O12), Tables double-click keeps "007" as text (O13).

No database and no real thread: threading.Thread is replaced so the worker
runs when the test says so, root.after callbacks run immediately, widgets are
small fakes. O13 uses a hidden Tk root (skipped when Tk is not available).
"""

import os
import sys
import threading
import unittest
from unittest import mock

import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import database_connect_gui as app  # noqa: E402

GUI = app.DatabaseConnectorGUI


class _Btn:
    def __init__(self, text: str = "") -> None:
        self.text = text
        self.state = "normal"

    def cget(self, key):
        return self.text if key == "text" else self.state

    def __getitem__(self, key):
        return self.cget(key)

    def config(self, **kw) -> None:
        self.state = kw.get("state", self.state)
        self.text = kw.get("text", self.text)

    configure = config


class _Text:
    def __init__(self) -> None:
        self.inserted: list = []

    def insert(self, _index, value) -> None:
        self.inserted.append(value)

    def see(self, *_args) -> None:
        pass

    def delete(self, *_args) -> None:
        pass


class _Var:
    def __init__(self, value) -> None:
        self.value = value

    def get(self):
        return self.value


class _ThreadCapture:
    def __init__(self) -> None:
        self.targets: list = []

    def __call__(self, target=None, daemon=None, **_kw):
        self.targets.append(target)
        return mock.Mock()

    def run_all(self) -> None:
        for target in self.targets:
            target()


def make_stub(selected_profile: str = "P1"):
    stub = GUI.__new__(GUI)
    stub._running_job_ids = set()
    stub._batch_running = False
    stub._batch_popups = []
    stub._stop_event = threading.Event()
    stub.engine = object()
    for name in ("execute_btn", "inspect_btn", "save_job_btn", "run_all_btn"):
        setattr(stub, name, _Btn(name))
    stub.export_excel_btn = _Btn("Export")
    stub.results_text = _Text()
    stub.profile_combo = _Var(selected_profile)
    stub.open_result_popups = _Var(False)
    stub.root = mock.Mock(name="root")
    stub.root.after.side_effect = lambda _ms, fn: fn()
    stub._block_if_busy = mock.Mock(return_value=False)
    stub._capture_run_target = mock.Mock(return_value=app.RunTarget(stub.engine, None))
    stub._connected_password_for = mock.Mock(return_value=None)
    stub._prepare_run_sql = mock.Mock(side_effect=lambda jobs: [j["query"] for j in jobs])
    stub._confirm_data_change = mock.Mock(return_value=True)
    stub._start_stoppable_run = mock.Mock()
    stub._start_job_result_report = mock.Mock()
    stub._finish_job_result_report = mock.Mock()
    stub._clear_results_grid = mock.Mock()
    stub._show_results_grid_sets = mock.Mock()
    stub.update_job_status = mock.Mock()
    stub.show_batch_error = mock.Mock()
    stub.is_select_query = mock.Mock(return_value=True)
    stub._current_profile_jobs = mock.Mock(return_value=[])
    stub.get_jobs_to_run = mock.Mock(return_value=[])
    return stub


class _PatchedRun(unittest.TestCase):
    def setUp(self) -> None:
        self.threads = _ThreadCapture()
        patches = [
            mock.patch.object(app.threading, "Thread", self.threads),
            mock.patch.object(GUI, "_block_if_profile_mismatch", return_value=False),
            mock.patch.object(app, "messagebox"),
        ]
        for patcher in patches:
            patcher.start()
        self.addCleanup(mock.patch.stopall)


class TestRunAllJobProfileGuard(_PatchedRun):
    """O6: run_selected_job refuses jobs of another profile like run_job does."""

    def test_job_of_other_profile_is_refused_with_run_job_message(self) -> None:
        stub = make_stub("P1")
        jobs = [
            {"name": "A", "profile": "P1", "query": "SELECT 1"},
            {"name": "B", "profile": "P2", "query": "SELECT 2"},
        ]
        stub.run_selected_job(jobs_override=jobs)

        self.assertIn(
            "⛔ Run all ไม่ได้เริ่มงาน: Job Profile คือ 'P2' "
            "แต่ Profile ที่เลือกคือ 'P1'\n",
            stub.results_text.inserted,
        )
        stub._prepare_run_sql.assert_not_called()
        stub._confirm_data_change.assert_not_called()
        stub._start_stoppable_run.assert_not_called()
        self.assertEqual(self.threads.targets, [])
        self.assertFalse(stub._batch_running)
        self.assertEqual(stub.run_all_btn.state, "normal")

    def test_matching_profile_or_no_profile_still_runs(self) -> None:
        stub = make_stub("P1")
        jobs = [
            {"name": "A", "profile": "P1", "query": "SELECT 1"},
            {"name": "B", "query": "SELECT 2"},
        ]
        stub.run_selected_job(jobs_override=jobs)

        stub._prepare_run_sql.assert_called_once()
        self.assertEqual(len(self.threads.targets), 1)
        self.assertFalse(any("Job Profile" in str(t) for t in stub.results_text.inserted))


class TestExportGroupJobProfileGuard(_PatchedRun):
    """O6: Export of Script Group jobs (jobs_override) refuses another profile."""

    def _export(self, stub, **kwargs):
        with mock.patch.object(app, "filedialog") as dialog:
            dialog.asksaveasfilename.return_value = ""  # cancel at the file dialog
            stub.export_jobs_to_excel(**kwargs)
        return dialog

    def test_group_job_of_other_profile_is_refused_before_file_dialog(self) -> None:
        stub = make_stub("P1")
        stub._reuse_last_run_results = mock.Mock()
        jobs = [{"name": "B", "profile": "P2", "query": "SELECT 2"}]

        dialog = self._export(stub, jobs_override=jobs, file_prefix="G")

        self.assertIn(
            "⛔ Export ไม่ได้เริ่มงาน: Job Profile คือ 'P2' "
            "แต่ Profile ที่เลือกคือ 'P1'\n",
            stub.results_text.inserted,
        )
        dialog.asksaveasfilename.assert_not_called()
        stub._reuse_last_run_results.assert_not_called()
        stub._start_stoppable_run.assert_not_called()

    def test_group_job_of_selected_profile_reaches_file_dialog(self) -> None:
        stub = make_stub("P1")
        jobs = [{"name": "A", "profile": "P1", "query": "SELECT 1"}]

        dialog = self._export(stub, jobs_override=jobs, file_prefix="G")

        dialog.asksaveasfilename.assert_called_once()
        self.assertFalse(any("Job Profile" in str(t) for t in stub.results_text.inserted))

    def test_export_without_override_is_unchanged(self) -> None:
        stub = make_stub("P1")
        stub.get_jobs_to_run.return_value = [
            {"name": "B", "profile": "P2", "query": "SELECT 2"}
        ]

        dialog = self._export(stub)

        dialog.asksaveasfilename.assert_called_once()
        self.assertFalse(any("Job Profile" in str(t) for t in stub.results_text.inserted))


class TestReuseAfterEditDuringRunAll(_PatchedRun):
    """O12: a Job edited while Run All runs must not reuse the old result."""

    def _run_all(self, stub, job, edit=None) -> None:
        def read(sql, engine=None):
            if edit is not None:
                edit(job)  # the Edit Job dialog saves while this job runs
            return pd.DataFrame({"a": [sql]})

        stub.read_sql_dataframe = mock.Mock(side_effect=read)
        stub.get_jobs_to_run.return_value = [job]
        stub._current_profile_jobs.return_value = [job]
        stub.run_selected_job()
        self.threads.run_all()

    def _reuse(self, stub, job):
        with mock.patch.object(app, "ui_dialog", return_value=True) as dialog:
            result = stub._reuse_last_run_results([job])
        return result, dialog

    def test_query_edited_during_run_is_not_reused(self) -> None:
        stub = make_stub()
        job = {"name": "J", "profile": "P1", "query": "SELECT old"}
        self._run_all(stub, job, edit=lambda j: j.update(query="SELECT new"))

        result, dialog = self._reuse(stub, job)

        dialog.assert_not_called()
        self.assertEqual(result, [job])
        self.assertNotIn("_export_dataframe", result[0])

    def test_name_edited_during_run_is_not_reused(self) -> None:
        stub = make_stub()
        job = {"name": "J", "profile": "P1", "query": "SELECT old"}
        self._run_all(stub, job, edit=lambda j: j.update(name="J2"))

        result, dialog = self._reuse(stub, job)

        dialog.assert_not_called()
        self.assertNotIn("_export_dataframe", result[0])

    def test_unchanged_job_is_still_offered_for_reuse(self) -> None:
        stub = make_stub()
        job = {"name": "J", "profile": "P1", "query": "SELECT old"}
        self._run_all(stub, job)

        result, dialog = self._reuse(stub, job)

        dialog.assert_called_once()
        self.assertEqual(list(result[0]["_export_dataframe"]["a"]), ["SELECT old"])


class TestTablesDoubleClickKeepsText(unittest.TestCase):
    """O13: names that look like numbers reach the callback as inserted."""

    def setUp(self) -> None:
        import tkinter as tk
        from tkinter import ttk

        try:
            self.root = tk.Tk()
        except tk.TclError as exc:  # pragma: no cover - no display
            self.skipTest(f"Tk not available: {exc}")
        self.root.withdraw()
        self.addCleanup(self.root.destroy)
        self.tree = ttk.Treeview(self.root, columns=("c0", "c1", "c2"), show="headings")
        self.gui = GUI.__new__(GUI)

    def test_leading_zero_and_number_like_names_stay_text(self) -> None:
        item = self.tree.insert("", "end", values=["007", "1e3", "00123"])
        self.tree.selection_set([item])
        callback = mock.Mock()

        self.gui.on_tree_double_click(None, self.tree, callback)

        callback.assert_called_once()
        self.assertEqual(list(callback.call_args[0][0]), ["007", "1e3", "00123"])

    def test_plain_names_unchanged(self) -> None:
        item = self.tree.insert("", "end", values=["db1", "dbo", "My Table"])
        self.tree.selection_set([item])
        callback = mock.Mock()

        self.gui.on_tree_double_click(None, self.tree, callback)

        self.assertEqual(list(callback.call_args[0][0]), ["db1", "dbo", "My Table"])


if __name__ == "__main__":
    unittest.main()
