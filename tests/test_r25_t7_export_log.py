"""R25-T7: O11 export with control characters in Skipped / Failed text,
O14 Ctrl+V into Execution Logs must not reach the run log file.

Everything is written to a temporary directory; Tk (O14) is a withdrawn root.
"""

import os
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import database_connect_gui as app  # noqa: E402
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _fake_clipboard  # noqa: E402
from test_r7_excel_cell_limit import _ExportCase  # noqa: E402

BAD = "\x0b\x00\x01\x08\x0e\x1f"


class ExportControlCharTests(_ExportCase):
    def setUp(self):
        super().setUp()
        # T6 guard needs real widgets; this stub has none
        patch = mock.patch.object(
            app.DatabaseConnectorGUI,
            "_block_if_job_profile_mismatch",
            return_value=False,
            create=True,
        )
        patch.start()
        self.addCleanup(patch.stop)

    def test_skipped_query_with_control_chars(self):
        wb = self.run_export([{"name": "Skip", "query": f"DELETE{BAD} FROM t"}])
        self.assertEqual(wb["Skip"]["C2"].value, "DELETE FROM t")
        self.assert_counts(skipped=1)

    def test_failed_error_and_query_with_control_chars(self):
        self.read_sql = mock.Mock(side_effect=RuntimeError(f"bo{BAD}om"))
        jobs = [
            {
                "name": "Good",
                "query": "SELECT 1",
                "_export_dataframe": app.pd.DataFrame({"a": [1]}),
            },
            {"name": "Bad", "query": f"SELECT{BAD} c FROM t"},
        ]
        wb = self.run_export(jobs)
        self.assertEqual(wb["Bad"]["B2"].value, "boom")
        self.assertEqual(wb["Bad"]["C2"].value, "SELECT c FROM t")
        self.assertEqual(wb["Good"]["A2"].value, "1")
        self.assert_counts(ok=1, failed=1)

    def test_annotation_and_no_data_sql_lines(self):
        jobs = [
            {
                "name": "Data",
                "query": f"SELECT{BAD} a\nFROM t",
                "_export_dataframe": app.pd.DataFrame({"a": ["v"]}),
            },
            {
                "name": "Empty",
                "query": f"SELECT{BAD} a",
                "_export_dataframe": app.pd.DataFrame(columns=["a"]),
            },
        ]
        wb = self.run_export(jobs)
        # R26 Q7: BAD starts with \x0b, which splits the line again
        self.assertEqual(wb["Data"]["A4"].value, "SELECT")
        self.assertEqual(wb["Data"]["A5"].value, " a")
        self.assertEqual(wb["Data"]["A6"].value, "FROM t")
        self.assertEqual(wb["Empty"]["A3"].value, "SELECT")
        self.assertEqual(wb["Empty"]["A4"].value, " a")
        self.assert_counts(ok=2)

    def test_job_name_with_control_chars(self):
        wb = self.run_export([{"name": f"Jo{BAD}b", "query": "DELETE FROM t"}])
        self.assertEqual(wb.sheetnames, ["Job"])

    def test_normal_text_unchanged(self):
        wb = self.run_export([{"name": "N", "query": "=DELETE\tFROM\r\nt ก"}])
        self.assertEqual(wb["N"]["C2"].value, "=DELETE\tFROM\r\nt ก")


class PasteNotLoggedTests(unittest.TestCase):
    def setUp(self):
        try:
            self.root = app.tk.Tk()
        except app.tk.TclError as e:  # pragma: no cover
            self.skipTest(f"Tk not available: {e}")
        _fake_clipboard.install(self.root)
        self.root.withdraw()
        self.addCleanup(self._destroy)
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        for p in (
            mock.patch.object(app, "APP_DIR", tmp.name),
            mock.patch.object(app, "messagebox"),
        ):
            p.start()
            self.addCleanup(p.stop)
        self.gui = app.DatabaseConnectorGUI(self.root)

    def _destroy(self):
        try:
            self.root.destroy()
        except app.tk.TclError:
            pass

    def _ctrl_v(self, widget, clip):
        # real key dispatch needs a mapped window; park it off-screen
        self.root.geometry("+-3000+-3000")
        self.root.deiconify()
        self.root.update()
        widget.focus_force()
        self.root.update()
        self.root.clipboard_clear()
        self.root.clipboard_append(clip)
        widget.event_generate("<Control-KeyPress>", keycode=86)
        self.root.update()

    def test_ctrl_v_into_results_text_not_written_to_run_log(self):
        logged = []
        self.gui._write_run_log = lambda text: logged.append(text)
        self._ctrl_v(self.gui.results_text, "s3cret-clip")
        self.assertIn("s3cret-clip", self.gui.results_text.get("1.0", "end"))
        self.assertEqual([t for t in logged if "s3cret" in t], [])

    def test_system_text_still_logged(self):
        logged = []
        self.gui._write_run_log = lambda text: logged.append(text)
        self.gui.results_text.insert(app.tk.END, "system line\n")
        self.assertIn("system line\n", logged)

    def test_ctrl_v_into_sql_editor_still_inserts(self):
        self._ctrl_v(self.gui.sql_context, "select 1")
        self.assertIn("select 1", self.gui.sql_context.get("1.0", "end"))


if __name__ == "__main__":
    unittest.main()
