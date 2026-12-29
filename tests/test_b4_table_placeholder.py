"""B4: a value holding another {TABLE_...} placeholder is never filled a second time.

The value must reach the database as the text the user had. The SQL the app
would send is run on an in-memory SQLite database, so the tests do not depend
on how the value is protected. Temporary folders only; no real database, no Tk.
"""

import json
import os
import sqlite3
import sys
import unittest
from contextlib import closing
from unittest import mock

TESTS_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(TESTS_DIR))
if TESTS_DIR not in sys.path:
    sys.path.append(TESTS_DIR)

from openpyxl import load_workbook  # noqa: E402

import test_r10_export_atomic_write as r10  # noqa: E402  (module only: no re-run)

app = r10.app
Gui = app.DatabaseConnectorGUI

TOKEN = "{TABLE_T_C}"
TABLES = {
    "t": {"column_data": {"c": ["secret1", "secret2"], "d": ["x" + TOKEN]}},
}


def run_sql(sql):
    with closing(sqlite3.connect(":memory:")) as db:
        return db.execute(sql).fetchall()


class _Case(r10._R10Case):
    def write_tables(self):
        path = os.path.join(self.folder, "table_data.json")
        with open(path, "w", encoding="utf-8") as handle:
            json.dump({"timestamp": "T1", "tables": TABLES}, handle)
        return path

    def with_tables(self, stub):
        stub.table_data_file = self.write_tables()
        stub.loaded_table_data = None
        stub.last_table_data_mtime = None
        stub._sql_identifier_db_type = lambda: "PostgreSQL"
        return stub

    def excel_job(self, template, parameters):
        """The job as the app holds it after Load Excel: parameters is
        {name: cell text}; the query is the rendered SQL."""
        stub = self.with_tables(Gui.__new__(Gui))
        values = {
            name: ("{%s}" % name, stub._format_excel_sql_values([cell], "PostgreSQL"))
            for name, cell in parameters.items()
        }
        stub.sql_template = template
        stub._excel_parameter_values = values
        rendered = stub._render_sql_template()
        stub._excel_parameterized_sql = rendered
        job = {"name": "J", "query": rendered}
        job.update(Gui._excel_state_for_job(rendered, template, values, rendered))
        return stub, job

    def prepare(self, stub, job):
        stub.results_text = r10._FakeText()
        with mock.patch.object(app, "messagebox") as box:
            prepared = stub._prepare_run_sql([job])
        self.assertFalse(box.showerror.called, ascii(box.showerror.call_args))
        return prepared[0]


class RunTests(_Case):
    # AC B4
    def test_b4_excel_value_that_is_a_placeholder_stays_text(self):
        stub, job = self.excel_job("SELECT {V} AS v", {"V": TOKEN})
        self.assertEqual(run_sql(self.prepare(stub, job)), [(TOKEN,)])

    # AC B4
    def test_b4_placeholder_inside_longer_excel_value_stays_text(self):
        cell = "O'Brien " + TOKEN + " end"
        stub, job = self.excel_job("SELECT {V} AS v", {"V": cell})
        self.assertEqual(run_sql(self.prepare(stub, job)), [(cell,)])

    # AC B4
    def test_b4_real_placeholder_is_filled_and_excel_value_is_not(self):
        stub, job = self.excel_job(
            "SELECT {V} AS v WHERE 'secret2' IN (" + TOKEN + ")", {"V": TOKEN}
        )
        self.assertEqual(run_sql(self.prepare(stub, job)), [(TOKEN,)])

    # AC B4
    def test_b4_unknown_placeholder_in_excel_value_does_not_block_the_run(self):
        stub, job = self.excel_job("SELECT {V} AS v", {"V": "{TABLE_NO_SUCH}"})
        self.assertEqual(run_sql(self.prepare(stub, job)), [("{TABLE_NO_SUCH}",)])

    # AC B4
    def test_b4_run_from_the_editor_keeps_excel_placeholder_as_text(self):
        """The Run button passes only the editor text, without the job's Excel fields."""
        stub, job = self.excel_job("SELECT {V} AS v", {"V": TOKEN})
        editor_job = {"name": None, "query": job["query"]}
        self.assertEqual(run_sql(self.prepare(stub, editor_job)), [(TOKEN,)])

    def test_b4_table_value_holding_a_placeholder_is_filled_once(self):
        stub = self.with_tables(Gui.__new__(Gui))
        job = {"name": "J", "query": "SELECT {TABLE_T_D} AS v"}
        self.assertEqual(run_sql(self.prepare(stub, job)), [("x" + TOKEN,)])

    def test_b4_normal_excel_value_and_placeholder_unchanged(self):
        stub, job = self.excel_job(
            "SELECT {V} AS v WHERE 'secret1' IN (" + TOKEN + ")", {"V": "a{b}"}
        )
        self.assertEqual(
            self.prepare(stub, job),
            "SELECT 'a{b}' AS v WHERE 'secret1' IN ('secret1', 'secret2')",
        )


class ExportTests(_Case):
    """Export Excel runs the job's SQL again and fills placeholders itself."""

    def export_rows(self, template, parameters):
        _stub, job = self.excel_job(template, parameters)
        self.on_query = lambda sql: app.pd.DataFrame(run_sql(sql), columns=["v"])
        make_stub = super().make_stub
        with mock.patch.object(self, "make_stub", lambda: self.with_tables(make_stub())):
            self.run_export([job])
        self.assert_success_dialog()
        workbook = load_workbook(self.export_path)
        self.addCleanup(workbook.close)
        return workbook.active["A2"].value

    # AC B4
    def test_b4_export_keeps_excel_placeholder_as_text(self):
        self.assertEqual(self.export_rows("SELECT {V} AS v", {"V": TOKEN}), TOKEN)

    def test_b4_export_fills_table_value_once(self):
        self.assertEqual(self.export_rows("SELECT {TABLE_T_D} AS v", {}), "x" + TOKEN)


class SessionAndSavedJobTests(_Case):
    """AC B4: the value stays text after the SQL is edited, saved, or reloaded."""

    def test_b4_edited_sql_after_load_excel_keeps_value_as_text(self):
        cell = "O'Brien " + TOKEN
        stub, job = self.excel_job("SELECT {V} AS v", {"V": cell})
        edited = job["query"] + " WHERE 'secret1' IN (" + TOKEN + ")"
        stub._excel_parameter_values = {}  # an edit drops the editor's Excel state
        sql = self.prepare(stub, {"name": None, "query": edited})
        self.assertEqual(run_sql(sql), [(cell,)])

    def test_b4_job_saved_after_edit_runs_in_same_session(self):
        stub, job = self.excel_job("SELECT {V} AS v", {"V": TOKEN})
        edited = job["query"] + " WHERE 1 = 1"
        saved = {"name": "S", "query": edited}
        saved.update(
            Gui._excel_state_for_job(
                edited, stub.sql_template, stub._excel_parameter_values, job["query"]
            )
        )
        self.assertNotIn("excel_parameters", saved)
        stub._excel_parameter_values = {}
        self.assertEqual(run_sql(self.prepare(stub, saved)), [(TOKEN,)])

    def reloaded_job(self, template, parameters):
        _stub, job = self.excel_job(template, parameters)
        return json.loads(json.dumps(job))

    def test_b4_run_all_of_jobs_loaded_from_json(self):
        jobs = [
            self.reloaded_job("SELECT {V} AS v", {"V": TOKEN}),
            {"name": "plain", "query": "SELECT {TABLE_T_D} AS v"},
            self.reloaded_job("SELECT {V} AS v", {"V": "{TABLE_NO_SUCH}"}),
        ]
        stub = self.with_tables(Gui.__new__(Gui))  # new session: nothing remembered
        stub.results_text = r10._FakeText()
        with mock.patch.object(app, "messagebox") as box:
            prepared = stub._prepare_run_sql(jobs)
        self.assertFalse(box.showerror.called, ascii(box.showerror.call_args))
        self.assertEqual(
            [run_sql(sql) for sql in prepared],
            [[(TOKEN,)], [("x" + TOKEN,)], [("{TABLE_NO_SUCH}",)]],
        )

    def test_b4_export_of_job_loaded_from_json(self):
        job = self.reloaded_job("SELECT {V} AS v", {"V": TOKEN})
        self.on_query = lambda sql: app.pd.DataFrame(run_sql(sql), columns=["v"])
        make_stub = super().make_stub
        with mock.patch.object(self, "make_stub", lambda: self.with_tables(make_stub())):
            self.run_export([job])
        self.assert_success_dialog()
        workbook = load_workbook(self.export_path)
        self.addCleanup(workbook.close)
        self.assertEqual(workbook.active["A2"].value, TOKEN)

    def test_b4_typed_placeholder_is_filled_although_excel_value_has_same_name(self):
        stub, _job = self.excel_job("SELECT {V} AS v", {"V": TOKEN})
        typed = {"name": None, "query": "SELECT 1 WHERE 'secret2' IN (" + TOKEN + ")"}
        sql = self.prepare(stub, typed)
        self.assertEqual(sql, "SELECT 1 WHERE 'secret2' IN ('secret1', 'secret2')")


class CommentTests(_Case):
    """AC B4: a line break or comment mark in a table value stays inside the comment."""

    VALUES = (
        "a\nDROP TABLE x",
        "a\r\nDROP TABLE x",
        "a\rDROP TABLE x",
        "*/ DROP TABLE x; /*",
        "/* DROP TABLE x",
    )

    def test_b4_value_cannot_leave_a_comment_on_any_database(self):
        for db_type in ("Oracle", "PostgreSQL", "Microsoft SQL Server", "MySQL"):
            for value in self.VALUES:
                for template in (
                    "SELECT 1 -- {TABLE_T_N}",
                    "SELECT 1 /* {TABLE_T_N} */",
                    "SELECT 1 /*\n {TABLE_T_N}\n*/",
                ):
                    with self.subTest(db=db_type, value=value, template=template):
                        result = app.render_table_variables(
                            template, {"t": {"column_data": {"n": [value]}}}, db_type
                        )
                        self.assertTrue(result.ok)
                        # SQLite ends "--" at LF only, so CR is checked on the text
                        self.assertEqual(run_sql(result.sql), [(1,)])
                        self.assertEqual(result.sql.count("\n"), template.count("\n"))
                        self.assertNotIn("\r", result.sql)
                        self.assertEqual(result.sql.count("*/"), template.count("*/"))
                        self.assertEqual(result.sql.count("/*"), template.count("/*"))
                        self.assertEqual(app.assess_sql(result.sql, db_type).statement_count, 1)

    def test_b4_mysql_hash_comment_keeps_the_value_inside(self):
        for value in self.VALUES:
            with self.subTest(value=value):
                result = app.render_table_variables(
                    "SELECT 1 # {TABLE_T_N}", {"t": {"column_data": {"n": [value]}}}, "MySQL"
                )
                self.assertNotIn("\n", result.sql)
                self.assertNotIn("\r", result.sql)
                self.assertTrue(result.sql.startswith("SELECT 1 # '"))

    def test_b4_value_with_line_break_outside_comment_is_unchanged(self):
        result = app.render_table_variables(
            "SELECT {TABLE_T_N}", {"t": {"column_data": {"n": ["a\nb"]}}}, "Oracle"
        )
        self.assertEqual(run_sql(result.sql), [("a\nb",)])


if __name__ == "__main__":
    unittest.main()
