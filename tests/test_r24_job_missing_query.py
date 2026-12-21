"""R24-T6: a job without a "query" key is an empty query (B3, AC-14..AC-17).

Pure-function checks, Export through the R10 stub harness and Run All through
the W20 connected harness. Every file lives in a temporary directory; nothing
touches the real saved_jobs.json or a database.
"""

import copy
import json
import os
import sys
import unittest
from unittest import mock

TESTS_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(TESTS_DIR))
if TESTS_DIR not in sys.path:
    sys.path.append(TESTS_DIR)

from openpyxl import load_workbook  # noqa: E402

import database_connect_gui as app  # noqa: E402
import test_r10_export_atomic_write as r10  # noqa: E402  (module only)
import test_w20_malformed_entries as w20  # noqa: E402  (module only)


class JobsWithTextQueryTests(unittest.TestCase):
    def test_ac14_missing_key_gets_empty_query_copy(self):
        job_a = {"name": "A"}
        job_b = {"name": "B", "query": "SELECT 1"}
        result = app._jobs_with_text_query([job_a, job_b])
        self.assertEqual(len(result), 2)
        self.assertEqual(result[0], {"name": "A", "query": ""})
        self.assertIsNot(result[0], job_a)
        self.assertEqual(job_a, {"name": "A"})
        self.assertNotIn("query", job_a)
        self.assertIs(result[1], job_b)
        self.assertEqual(result[1], {"name": "B", "query": "SELECT 1"})

    def test_ac15_non_string_queries_and_str_identity(self):
        for value in (None, 123, ["x"], 1.5):
            with self.subTest(query=value):
                job = {"name": "J", "query": value}
                original = copy.deepcopy(job)
                result = app._jobs_with_text_query([job])
                self.assertEqual(result[0]["query"], "")
                self.assertIsNot(result[0], job)
                self.assertEqual(job, original)
        for text in ("SELECT 1", ""):
            with self.subTest(text=text):
                job = {"name": "J", "query": text}
                self.assertIs(app._jobs_with_text_query([job])[0], job)

    def test_keeps_other_keys_order_and_empty_list(self):
        job = {"name": "A", "profile": "P1", "extra": [1]}
        result = app._jobs_with_text_query([job, {"name": "Z", "query": "SELECT 2"}])
        self.assertEqual(result[0], {"name": "A", "profile": "P1", "extra": [1], "query": ""})
        self.assertEqual([j["name"] for j in result], ["A", "Z"])
        self.assertEqual(app._jobs_with_text_query([]), [])


class ExportJobMissingQueryTests(r10._R10Case):
    def test_ac16_export_mixed_jobs_succeeds(self):
        jobs = [
            {"name": "NoQuery"},
            {"name": "Good", "query": "SELECT id, name FROM data_table"},
        ]
        original = copy.deepcopy(jobs)
        self.before_names = self.listing()
        self.run_export(jobs)

        self.assert_success_dialog()
        self.assertEqual(self.counts(), {"ok": 1, "warnings": 0, "failed": 0, "skipped": 1})
        self.assertEqual(self.read_sql_calls, ["SELECT id, name FROM data_table"])
        self.assertEqual(jobs, original)
        self.assertNotIn("KeyError", self.output)
        self.assertEqual(r10.sheet_names(self.export_path), ["NoQuery", "Good"])
        workbook = load_workbook(self.export_path)
        try:
            good = workbook["Good"]
            self.assertEqual([c.value for c in good[1]], ["id", "name"])
            self.assertEqual([c.value for c in good[2]][:2], [1, "alpha"])
            self.assertEqual([c.value for c in good[3]][:2], [2, "=1+1"])
            skipped = workbook["NoQuery"]
            self.assertEqual(skipped["A2"].value, "Skipped")
        finally:
            workbook.close()
        self.assert_no_temp_left(expected_new=["export.xlsx"])

    def test_ac16_only_job_without_query_is_skipped_not_fatal(self):
        self.run_export([{"name": "NoQuery"}])
        self.assert_success_dialog()
        self.assertEqual(self.counts(), {"ok": 0, "warnings": 0, "failed": 0, "skipped": 1})
        self.assertEqual(self.read_sql_calls, [])
        self.assertEqual(r10.sheet_names(self.export_path), ["NoQuery"])

    def test_ac16_same_result_as_empty_query_job(self):
        self.run_export([{"name": "J"}])
        missing = (self.counts(), r10.workbook_cells(self.export_path))
        self.new_subfolder("empty")
        self.run_export([{"name": "J", "query": ""}])
        empty = (self.counts(), r10.workbook_cells(self.export_path))
        self.assertEqual(missing, empty)

    def test_ac16_non_string_query_still_skipped(self):
        for value in (None, 123):
            with self.subTest(query=value):
                self.new_subfolder(f"v{value}")
                self.run_export([{"name": "J", "query": value}])
                self.assert_success_dialog()
                self.assertEqual(self.counts()["skipped"], 1)


class RunAllJobMissingQueryTests(w20._ConnectedCase):
    def setUp(self):
        super().setUp()
        jobs = [
            {"name": "nokey", "profile": w20.PROFILE},
            {"name": "ok", "query": "SELECT 1", "profile": w20.PROFILE},
        ]
        self.gui.jobs_file = os.path.join(self.tmp, "saved_jobs.json")
        with open(self.gui.jobs_file, "w", encoding="utf-8") as handle:
            json.dump(jobs, handle)
        self.before = self.read_bytes(self.gui.jobs_file)
        self.gui.saved_jobs = self.gui.load_jobs()
        self.gui.update_jobs_list()

    def assert_jobs_unchanged(self):
        self.assertEqual(self.read_bytes(self.gui.jobs_file), self.before)
        self.assertNotIn("query", self.gui.saved_jobs[0])

    def test_ac17_run_all_treats_missing_query_as_empty(self):
        self.gui.run_selected_job()
        self.assert_not_stuck()
        self.messagebox.showerror.assert_not_called()
        self.gui.read_sql_dataframe.assert_called_once()
        self.assertEqual(self.gui.read_sql_dataframe.call_args.args[0], "SELECT 1")
        self.assertEqual(
            [c.args[0] for c in self.gui._execute_modification.call_args_list], [""])
        self.assert_jobs_unchanged()

    def test_ac17_export_consistent_with_run_all(self):
        self.gui.export_jobs_to_excel()
        self.assert_not_stuck()
        self.assert_export_summary("Success: 1 | Warning: 0 | Failed: 0 | Skipped: 1")
        self.gui.read_sql_dataframe.assert_called_once()
        self.gui._execute_modification.assert_not_called()
        self.assert_jobs_unchanged()


if __name__ == "__main__":
    unittest.main()
