"""Round 26 T33: Tables error lines show only '<Type> code=<n|->'.

Execution Logs + run log get the prefix and the summary; the masked full message
and the traceback go to logging only. Stubs only - no real database.
"""

from __future__ import annotations

import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import test_r26_t29_worker_tables as t29  # noqa: E402
import test_r26_u1_redaction as red  # noqa: E402


class TablesErrorSummaryTests(unittest.TestCase):
    def _run(self):
        with tempfile.TemporaryDirectory() as tmp:
            return t29._run_tables(tmp, "PostgreSQL", ["d1"], conn_str_error=red.ERR_FULL)

    def test_screen_and_run_log_hold_type_and_code_only(self):
        out = self._run()
        shown = "".join(out["inserted"])
        for text in (shown, out["run_log"]):
            self.assertIn("ERROR accessing database d1: RuntimeError code=-", text)
            self.assertNotIn("Can't connect", text)
        self.assertEqual(red.leaks_in([shown, out["run_log"]]), [])

    def test_full_text_goes_to_logging_masked(self):
        out = self._run()
        logged = "\n".join(out["sinks"].logs)
        self.assertIn("Can't connect", logged)
        self.assertIn("Traceback (most recent call last)", logged)
        self.assertEqual(red.leaks_in([logged]), [])
        shown = "".join(out["inserted"])
        self.assertNotIn("Can't connect", shown)
        self.assertNotIn("Can't connect", out["run_log"])
        self.assertNotIn("mysql+pymysql", shown + out["run_log"])

    def test_unrenderable_error_still_gets_a_line(self):
        class Bad(Exception):
            def __str__(self):
                raise ValueError("boom")

        line = t29.app._error_log_summary(Bad(), red.PW)
        self.assertTrue(line.startswith("Bad"))

    def test_ora_code_shown_and_path_and_special_password_not_leaked(self):
        err = (
            "ORA-12514: listener error for C:\\Users\\bob\\secret_dir\\a.sql "
            f"pw={red.PW} PWD=p@ss;w=rd%"
        )
        with tempfile.TemporaryDirectory() as tmp:
            out = t29._run_tables(tmp, "PostgreSQL", ["d1"], conn_str_error=err)
        shown = "".join(out["inserted"])
        self.assertIn("ERROR accessing database d1: RuntimeError ORA-12514", shown)
        self.assertIn("ORA-12514", out["run_log"])
        for text in (shown, out["run_log"]):
            self.assertNotIn("secret_dir", text)
            self.assertNotIn("p@ss;w=rd%", text)
            self.assertNotIn("listener error", text)
        logged = "\n".join(out["sinks"].logs)
        self.assertNotIn("p@ss;w=rd%", logged)
        self.assertEqual(red.leaks_in([shown, out["run_log"], logged]), [])

    def test_sqlstate_attribute_gives_code(self):
        class Db(Exception):
            sqlstate = "42P01"

        self.assertEqual(t29.app._error_log_summary(Db("x"), red.PW), "Db 42P01")


if __name__ == "__main__":
    unittest.main()
