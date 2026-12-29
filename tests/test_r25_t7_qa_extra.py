"""R25-T7 QA extra: O11 export control chars, O14 Ctrl+V on EN / Thai keycodes."""

import os
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import database_connect_gui as app  # noqa: E402
from test_r7_excel_cell_limit import _ExportCase, LIMIT  # noqa: E402
from test_r25_t7_export_log import PasteNotLoggedTests  # noqa: E402

BAD = "\x00\x0b\x1f\x08\x0e\x01"


class ExportExtra(_ExportCase):
    def setUp(self):
        super().setUp()
        p = mock.patch.object(
            app.DatabaseConnectorGUI,
            "_block_if_job_profile_mismatch",
            return_value=False,
            create=True,
        )
        p.start()
        self.addCleanup(p.stop)

    def test_all_sheets_present_and_good_job_intact(self):
        self.read_sql = mock.Mock(side_effect=RuntimeError(f"e{BAD}rr"))
        jobs = [
            {
                "name": "Good",
                "query": "SELECT 1",
                "_export_dataframe": app.pd.DataFrame({"a": [1, 2]}),
            },
            {"name": "Skip", "query": f"UPDATE{BAD} t SET a=1"},
            {"name": "Fail", "query": f"SELECT{BAD} 1"},
            {
                "name": "Empty",
                "query": f"SELECT{BAD} 2",
                "_export_dataframe": app.pd.DataFrame(columns=["a"]),
            },
        ]
        wb = self.run_export(jobs)
        for n in ("Good", "Skip", "Fail", "Empty"):
            self.assertIn(n, wb.sheetnames)
        self.assertEqual(wb["Good"]["A3"].value, "2")
        self.assertEqual(wb["Fail"]["B2"].value, "err")
        self.assert_counts(ok=2, failed=1, skipped=1)

    def test_sheet_names_do_not_collide(self):
        jobs = [
            {"name": "A\x00", "query": "DELETE x"},
            {"name": "A", "query": "DELETE y"},
            {"name": "A\x0b", "query": "DELETE z"},
        ]
        wb = self.run_export(jobs)
        self.assertEqual(len(set(wb.sheetnames)), len(wb.sheetnames))
        self.assertEqual(len(wb.sheetnames), 3)

    def test_name_only_control_chars(self):
        wb = self.run_export([{"name": "\x00\x0b", "query": "DELETE x"}])
        self.assertEqual(wb.sheetnames, ["Job1"])

    def test_normal_text_preserved(self):
        q = "=A\tB\r\nC\nก\u0e01 'q'"
        wb = self.run_export([{"name": "N", "query": q}])
        self.assertEqual(wb["N"]["C2"].value, q)

    def test_oversized_still_blanked_after_strip(self):
        q = "DELETE " + "a" * (LIMIT + 10)
        wb = self.run_export([{"name": "Big", "query": f"{BAD}{q}"}])
        self.assertIn(wb["Big"]["C2"].value, (None, ""))
        self.assertTrue(self.limit_warnings())

    def test_just_under_limit_with_control_chars_kept(self):
        # control chars removed first -> length counted on cleaned text
        q = "x" * LIMIT
        wb = self.run_export([{"name": "Edge", "query": q[:100] + BAD + q[100:]}])
        self.assertEqual(wb["Edge"]["C2"].value, q)


class PasteExtra(PasteNotLoggedTests):
    # re-run inherited tests with Thai-layout keycode below
    def _ctrl_v_thai(self, widget, clip):
        self.root.geometry("+-3000+-3000")
        self.root.deiconify()
        self.root.update()
        widget.focus_force()
        self.root.update()
        self.root.clipboard_clear()
        self.root.clipboard_append(clip)
        widget.event_generate("<Control-KeyPress>", keycode=86)
        self.root.update()

    def test_thai_results_text_not_logged(self):
        logged = []
        self.gui._write_run_log = lambda t: logged.append(t)
        self._ctrl_v_thai(self.gui.results_text, "thai-clip")
        self.assertIn("thai-clip", self.gui.results_text.get("1.0", "end"))
        self.assertEqual([t for t in logged if "thai-clip" in t], [])

    def test_thai_sql_editor_inserts(self):
        self._ctrl_v_thai(self.gui.sql_context, "select 2")
        self.assertIn("select 2", self.gui.sql_context.get("1.0", "end"))


if __name__ == "__main__":
    unittest.main()
