"""Round 26 T26 (U3, AC-45/46): Reset dialog labels `IN x` vs `NOT IN x`, and old
Excel state bound to `IN x` when the template only has `x NOT IN (...)`.

Entry points used: `column_label` (closure in show_reset_parameter_dialog,
compiled from source like test_r2_reset_parameter), `_excel_state_from_job`,
`_replace_column_in_list`, and the NEW `_excel_state_for_editing` /
`_drop_unrenderable_in_bindings` from docs/design.md (U3).

Assumptions (single place, adjust here if the developer's wording differs):
  * labels are exactly LABEL_IN / LABEL_NOT_IN formats below
  * skip warning contains SKIP_MARKER and the quoted key, one `_log_line` call per key
  * `_drop_unrenderable_in_bindings` returns (kept_values, [skipped keys])
"""

import ast
import inspect
import os
import sys
import textwrap
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import database_connect_gui as app  # noqa: E402

GUI = app.DatabaseConnectorGUI
IN_COL = GUI.IN_COLUMN_PARAMETER

# --- assumptions from docs/design.md (U3) ---------------------------------
LABEL_IN = "IN {col}"
LABEL_NOT_IN = "NOT IN {col}"
SKIP_MARKER = "ข้ามการผูก Excel เดิม"  # prefix of the Execution Logs warning


def skipped_keys_of(result):
    """Second item of _drop_unrenderable_in_bindings."""
    return list(result[1])


# ---------------------------------------------------------------------------

BOTH = "SELECT * FROM t WHERE acc IN ('1') AND acc NOT IN ('9')"
NOT_ONLY = "SELECT * FROM t WHERE acc NOT IN ('9')"


def make_column_label(stub, detected=None, detected_mode=False):
    tree = ast.parse(textwrap.dedent(inspect.getsource(GUI.show_reset_parameter_dialog)))
    func = next(
        n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == "column_label"
    )
    factory = ast.parse("def _factory(self, detected, detected_mode):\n    return column_label\n")
    factory.body[0].body.insert(0, func)
    ast.fix_missing_locations(factory)
    ns: dict = {}
    exec(compile(factory, "<column_label>", "exec"), vars(app).copy(), ns)
    return ns["_factory"](stub, detected or [], detected_mode)


def stub_with(values):
    stub = GUI.__new__(GUI)
    stub._excel_parameter_values = values
    return stub


def job_with(query, template, excel):
    return {"name": "j", "query": query, "sql_template": template, "excel_parameters": excel}


class ColumnLabelTests(unittest.TestCase):
    def test_in_and_not_in_labels_differ(self):
        stub = stub_with({"IN acc": (IN_COL, "'1'"), "NOT IN acc": (IN_COL, "'9'")})
        label = make_column_label(stub)
        a, b = label("IN acc"), label("NOT IN acc")
        self.assertNotEqual(a, b)
        self.assertEqual(a, LABEL_IN.format(col="acc"))
        self.assertEqual(b, LABEL_NOT_IN.format(col="acc"))

    def test_other_parameter_labels_unchanged(self):
        stub = stub_with(
            {
                "WHERE acc_no": (GUI.AUTO_WHERE_PARAMETER, "'1'"),
                ":ACC": ("':ACC'", "'1'"),
                "__FIRST_IN_LIST__": ("x", "'1'"),
            }
        )
        label = make_column_label(stub)
        self.assertEqual(label("WHERE acc_no"), "acc_no")
        self.assertEqual(label(":ACC"), ":ACC")
        self.assertEqual(label("__FIRST_IN_LIST__"), "First IN (...) list")

    def test_detected_mode_labels_unchanged(self):
        stub = stub_with({})
        detected = [{"column": "acc"}, {"column": "acc"}, {"column": "st"}]
        label = make_column_label(stub, detected, True)
        self.assertEqual(label("0"), "acc #1")
        self.assertEqual(label("1"), "acc #2")
        self.assertEqual(label("2"), "st")


class DropUnrenderableTests(unittest.TestCase):
    """Locks: the primitive the new code relies on already behaves as needed."""

    def test_replace_in_list_refuses_when_only_not_in(self):
        with self.assertRaises(ValueError):
            GUI._replace_column_in_list(NOT_ONLY, "acc", "", False)
        self.assertIn("NOT IN", GUI._replace_column_in_list(NOT_ONLY, "acc", "'1'", True))

    def test_excel_state_from_job_static_unchanged(self):
        job = job_with("q", NOT_ONLY, {"IN acc": [IN_COL, "'1'"]})
        self.assertEqual(
            GUI._excel_state_from_job(job), (NOT_ONLY, {"IN acc": (IN_COL, "'1'")}, "q")
        )

    # --- new (design U3) ---
    def test_drop_removes_only_unrenderable_in_binding(self):
        values = {
            "IN acc": (IN_COL, "'1'"),
            "NOT IN acc": (IN_COL, "'2'"),
            "WHERE x": (GUI.AUTO_WHERE_PARAMETER, "'1'"),
            ":P": ("':P'", "'1'"),
        }
        kept, skipped = GUI._drop_unrenderable_in_bindings(NOT_ONLY, values)
        self.assertEqual(skipped_keys_of((kept, skipped)), ["IN acc"])
        self.assertEqual(set(kept), {"NOT IN acc", "WHERE x", ":P"})

    def test_drop_keeps_everything_when_renderable(self):
        values = {"IN acc": (IN_COL, "'1'"), "NOT IN acc": (IN_COL, "'2'")}
        kept, skipped = GUI._drop_unrenderable_in_bindings(BOTH, values)
        self.assertEqual(kept, values)
        self.assertEqual(skipped, [])


class ExcelStateForEditingTests(unittest.TestCase):
    def _stub(self):
        stub = GUI.__new__(GUI)
        stub._log_line = mock.Mock()  # main-thread log sink (design: _log_line)
        return stub

    def test_stale_in_binding_skipped_and_logged(self):
        stub = self._stub()
        job = job_with(
            "SELECT * FROM t WHERE acc NOT IN ('9')", NOT_ONLY, {"IN acc": [IN_COL, "'1'"]}
        )
        result = stub._excel_state_for_editing(job)
        self.assertEqual(result, (job["query"], {}, None))
        stub._log_line.assert_called_once()
        message = stub._log_line.call_args.args[0]
        self.assertIn(SKIP_MARKER, message)
        self.assertIn("'IN acc'", message)

    def test_mixed_state_keeps_renderable_binding(self):
        template = "SELECT * FROM t WHERE acc NOT IN ('9') AND st IN ('A')"
        stub = self._stub()
        job = job_with("rendered", template, {"IN acc": [IN_COL, "'1'"], "IN st": [IN_COL, "'B'"]})
        tmpl, values, rendered = stub._excel_state_for_editing(job)
        self.assertEqual(tmpl, template)
        self.assertEqual(values, {"IN st": (IN_COL, "'B'")})
        self.assertEqual(rendered, "rendered")
        stub._log_line.assert_called_once()
        self.assertIn("'IN acc'", stub._log_line.call_args.args[0])

    def test_renderable_state_untouched_no_log(self):
        stub = self._stub()
        job = job_with("rendered", BOTH, {"IN acc": [IN_COL, "'1'"], "NOT IN acc": [IN_COL, "'9'"]})
        result = stub._excel_state_for_editing(job)
        self.assertEqual(result, GUI._excel_state_from_job(job))
        stub._log_line.assert_not_called()

    def test_job_without_excel_state_returns_query(self):
        stub = self._stub()
        result = stub._excel_state_for_editing({"query": "SELECT 1"})
        self.assertEqual(result, ("SELECT 1", {}, None))
        stub._log_line.assert_not_called()

    def test_two_stale_keys_log_one_line_each(self):
        stub = self._stub()
        job = job_with("q", NOT_ONLY, {"IN acc": [IN_COL, "'1'"], "IN other": [IN_COL, "'2'"]})
        result = stub._excel_state_for_editing(job)
        self.assertEqual(result, ("q", {}, None))
        self.assertEqual(stub._log_line.call_count, 2)

    def test_stale_not_in_binding_skipped_when_template_only_has_in(self):
        stub = self._stub()
        job = job_with("q", "SELECT * FROM t WHERE acc IN ('1')", {"NOT IN acc": [IN_COL, "'1'"]})
        self.assertEqual(stub._excel_state_for_editing(job), ("q", {}, None))
        stub._log_line.assert_called_once()
        message = stub._log_line.call_args.args[0]
        self.assertIn("'NOT IN acc'", message)
        self.assertIn("acc NOT IN (...)", message)

    def test_real_log_line_without_results_text_does_not_raise(self):
        stub = GUI.__new__(GUI)  # no results_text attribute at all
        job = job_with("q", NOT_ONLY, {"IN acc": [IN_COL, "'1'"]})
        with mock.patch("builtins.print") as printed, self.assertLogs(
            "database_connect_gui", level="WARNING"
        ) as logs:
            result = stub._excel_state_for_editing(job)
        self.assertEqual(result, ("q", {}, None))
        printed.assert_not_called()  # T28: no console print, the line goes to logging
        self.assertTrue(any(SKIP_MARKER in line for line in logs.output))

    def test_real_log_line_writes_to_results_text(self):
        stub = GUI.__new__(GUI)
        stub.results_text = mock.Mock()
        job = job_with("q", NOT_ONLY, {"IN acc": [IN_COL, "'1'"]})
        stub._excel_state_for_editing(job)
        text = stub.results_text.insert.call_args.args[1]
        self.assertIn(SKIP_MARKER, text)

    def test_apply_job_excel_state_sets_filtered_state(self):
        stub = GUI.__new__(GUI)
        stub._log_line = mock.Mock()
        job = job_with("q", NOT_ONLY, {"IN acc": [IN_COL, "'1'"]})
        stub._apply_job_excel_state(job)
        self.assertEqual(stub.sql_template, "q")
        self.assertEqual(stub._excel_parameter_values, {})
        self.assertIsNone(stub._excel_parameterized_sql)


if __name__ == "__main__":
    unittest.main()
