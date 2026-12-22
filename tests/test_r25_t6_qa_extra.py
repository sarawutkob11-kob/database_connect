"""Round 25 T6 QA extra: side effects of the O6 guard, O12 reuse paths,
O13 with a real (hidden) Tk Treeview, worker thread widget access."""

import ast
import os
import sys
import unittest
from unittest import mock

import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from tests.test_r25_t6_run_guards import (  # noqa: E402
    GUI,
    _PatchedRun,
    app,
    make_stub,
)


class TestO6NoSideEffects(_PatchedRun):
    def test_run_group_mixed_profiles_leaves_no_busy_state(self) -> None:
        stub = make_stub("P1")
        jobs = [
            {"name": "A", "profile": "P1", "query": "SELECT 1"},
            {"name": "B", "profile": "P2", "query": "SELECT 2"},
        ]
        stub.run_selected_job(jobs_override=jobs)
        self.assertFalse(stub._batch_running)
        for btn in ("execute_btn", "inspect_btn", "save_job_btn", "run_all_btn"):
            self.assertEqual(getattr(stub, btn).state, "normal", btn)
        stub._start_job_result_report.assert_not_called()
        stub._clear_results_grid.assert_not_called()
        stub._start_stoppable_run.assert_not_called()
        self.assertEqual(self.threads.targets, [])

    def test_export_mixed_profiles_no_thread_no_busy(self) -> None:
        stub = make_stub("P1")
        jobs = [{"name": "B", "profile": "P2", "query": "SELECT 2"}]
        with mock.patch.object(app, "filedialog") as dialog:
            stub.export_jobs_to_excel(jobs_override=jobs, file_prefix="G")
        dialog.asksaveasfilename.assert_not_called()
        self.assertEqual(self.threads.targets, [])
        stub._start_stoppable_run.assert_not_called()
        self.assertEqual(stub.export_excel_btn.state, "normal")

    def test_no_profile_combo_is_not_blocked(self) -> None:
        stub = make_stub("P1")
        del stub.profile_combo
        jobs = [{"name": "B", "profile": "P2", "query": "SELECT 2"}]
        self.assertFalse(GUI._block_if_job_profile_mismatch(stub, "Run all", jobs))

    def test_empty_job_list_not_blocked(self) -> None:
        stub = make_stub("P1")
        self.assertFalse(GUI._block_if_job_profile_mismatch(stub, "Run all", []))


class TestO12Paths(_PatchedRun):
    def _run(self, stub, jobs, **kw):
        stub.read_sql_dataframe = mock.Mock(
            side_effect=lambda sql, engine=None: pd.DataFrame({"a": [sql]})
        )
        stub.run_selected_job(jobs_override=jobs, **kw)
        self.threads.run_all()

    def test_run_group_then_export_group_reuses(self) -> None:
        stub = make_stub("P1")
        jobs = [
            {"name": "A", "profile": "P1", "query": "SELECT 1"},
            {"name": "B", "profile": "P1", "query": "SELECT 2"},
        ]
        self._run(stub, jobs)
        with mock.patch.object(app, "ui_dialog", return_value=True) as dialog:
            result = stub._reuse_last_run_results(jobs)
        dialog.assert_called_once()
        self.assertTrue(all("_export_dataframe" in j for j in result))

    def test_query_edited_with_whitespace_only_still_reused(self) -> None:
        stub = make_stub("P1")
        job = {"name": "A", "profile": "P1", "query": "SELECT 1"}
        self._run(stub, [job])
        job["query"] = "  SELECT 1  \n"
        with mock.patch.object(app, "ui_dialog", return_value=True):
            result = stub._reuse_last_run_results([job])
        self.assertIn("_export_dataframe", result[0])

    def test_summary_without_run_key_falls_back_to_old_formula(self) -> None:
        stub = make_stub("P1")
        stub.execute_btn = stub.run_all_btn
        stub.open_result_popups = mock.Mock(get=mock.Mock(return_value=False))
        job = {"name": "A", "query": " SELECT 1 "}
        res = {
            "Name": "A",
            "_job": job,
            "_error": None,
            "_query_type": "select",
            "_data": pd.DataFrame({"a": [1]}),
        }
        stub.show_batch_summary(1, 0, [res], 1)
        self.assertIn(("A", "SELECT 1"), stub._last_run_results["items"])

    def test_summary_prefers_run_key(self) -> None:
        stub = make_stub("P1")
        stub.open_result_popups = mock.Mock(get=mock.Mock(return_value=False))
        job = {"name": "A2", "query": "SELECT new"}
        res = {
            "Name": "A",
            "_job": job,
            "_error": None,
            "_query_type": "select",
            "_data": pd.DataFrame({"a": [1]}),
            "_run_key": ("A", "SELECT old"),
        }
        stub.show_batch_summary(1, 0, [res], 1)
        self.assertEqual(list(stub._last_run_results["items"]), [("A", "SELECT old")])


class TestWorkerWidgetAccess(unittest.TestCase):
    def test_run_all_worker_does_not_touch_tk_variables_or_widgets(self) -> None:
        src_path = app.__file__
        with open(src_path, encoding="utf-8") as fh:
            tree = ast.parse(fh.read())
        worker = None
        for node in ast.walk(tree):
            if isinstance(node, ast.FunctionDef) and node.name == "run_selected_job":
                for inner in ast.walk(node):
                    if isinstance(inner, ast.FunctionDef) and inner.name == "run_all_jobs":
                        worker = inner
        self.assertIsNotNone(worker)
        bad = []
        for node in ast.walk(worker):
            if (
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Attribute)
                and node.func.attr in ("get", "set")
                and isinstance(node.func.value, ast.Attribute)
                and isinstance(node.func.value.value, ast.Name)
                and node.func.value.value.id == "self"
            ):
                bad.append(ast.unparse(node))
            if isinstance(node, ast.Attribute) and node.attr in ("profile_combo",):
                bad.append(ast.unparse(node))
        self.assertEqual(bad, [])
        # _run_key is a plain dict lookup of a main-thread snapshot
        self.assertIn("run_keys", ast.unparse(worker))


class TestO13RealTk(unittest.TestCase):
    NAMES = [
        ["007", "1e3", "0x1F"],
        ["  spaced ", "a b", "{x}"],
        ["{a b}", "ตาราง", "00"],
        ["1.0", "-0", "+5"],
    ]

    def setUp(self) -> None:
        import tkinter as tk
        from tkinter import ttk

        try:
            self.root = tk.Tk()
        except tk.TclError as exc:
            self.skipTest(f"Tk not available: {exc}")
        self.root.withdraw()
        self.addCleanup(self.root.destroy)
        self.tree = ttk.Treeview(self.root, columns=("c0", "c1", "c2"), show="headings")
        self.gui = GUI.__new__(GUI)

    def test_tricky_names_match_what_tree_set_returns(self) -> None:
        for row in self.NAMES:
            with self.subTest(row=row):
                item = self.tree.insert("", "end", values=row)
                self.tree.selection_set([item])
                cb = mock.Mock()
                self.gui.on_tree_double_click(None, self.tree, cb)
                cb.assert_called_once()
                got = cb.call_args[0][0]
                self.assertTrue(all(isinstance(v, str) for v in got), got)
                self.assertEqual(got, [self.tree.set(item, c) for c in ("c0", "c1", "c2")])

    def test_leading_zero_and_hex_exact(self) -> None:
        item = self.tree.insert("", "end", values=["007", "1e3", "0x1F"])
        self.tree.selection_set([item])
        cb = mock.Mock()
        self.gui.on_tree_double_click(None, self.tree, cb)
        self.assertEqual(cb.call_args[0][0], ["007", "1e3", "0x1F"])

    def test_double_click_after_sort_gets_correct_row(self) -> None:
        rows = [["b", "x", "2"], ["007", "y", "1"], ["a", "z", "3"]]
        for r in rows:
            self.tree.insert("", "end", values=r)
        data = [(self.tree.set(i, "c0"), i) for i in self.tree.get_children("")]
        data.sort(reverse=True)
        for idx, (_v, i) in enumerate(data):
            self.tree.move(i, "", idx)
        first = self.tree.get_children("")[-1]  # "007" sorts last in reverse
        self.tree.selection_set([first])
        cb = mock.Mock()
        self.gui.on_tree_double_click(None, self.tree, cb)
        self.assertEqual(cb.call_args[0][0], ["007", "y", "1"])

    def test_no_selection_does_not_call_back(self) -> None:
        cb = mock.Mock()
        self.gui.on_tree_double_click(None, self.tree, cb)
        cb.assert_not_called()


if __name__ == "__main__":
    unittest.main()
