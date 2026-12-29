"""R5-T5: bytes in Excel exports use the database value formatter."""

import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import database_connect_gui as app  # noqa: E402
import test_x2_export_excel_characterization as x2  # noqa: E402  (module only: no re-run)


class CleanValueBytesTests(unittest.TestCase):
    """Run through a real export of the value into a workbook."""

    def setUp(self):
        class Export(x2._X2Case):
            def runTest(self):
                pass

        self.case = Export()
        self.case.setUp()
        self.addCleanup(self.case.doCleanups)

    def test_bytes_are_passed_directly_to_format_db_value(self):
        value = b"\x00\xff\x80"
        with mock.patch.object(app, "format_db_value", return_value="formatted-hex") as formatter:
            ws = self.case.export_table(["c"], [(value,)])
        formatter.assert_any_call(value)
        self.assertEqual(ws["A2"].value, "formatted-hex")

    def test_bytes_result_is_formatter_hex_and_non_bytes_are_text(self):
        ws = self.case.export_table(["b", "n"], [(b"\x00\xff\x80", 42)])
        self.assertEqual(ws["A2"].value, "00FF80")
        self.assertEqual(ws["B2"].value, "42")


if __name__ == "__main__":
    unittest.main()
