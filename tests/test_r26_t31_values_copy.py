"""Round 26 / T31 tests, written BEFORE the fix.

T31: the Excel tool must get a copy of the dialog's `values` dict, so a tool that edits
it in place and then raises cannot leak half-edited values into the dialog's state.

Driven through the real buttons of Edit Job and Edit Group Script (same harness as
test_r26_c4_excel_tool_target_characterization), so the tests survive T22 moving the
three sites into `_excel_tool_target`.
"""

import os
import sys
import tkinter as tk
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# module alias on purpose: importing its TestCase classes would re-run them here
import test_r26_c4_excel_tool_target_characterization as c4  # noqa: E402

GUI = c4.GUI
ORIGINAL = {"IDS": ("{IDS}", "1, 2, 3")}


class _Base:
    @classmethod
    def setUpClass(cls):
        try:
            cls.tk_root = tk.Tk()
        except tk.TclError as exc:  # no display
            raise unittest.SkipTest(f"no Tk display: {exc}")
        cls.tk_root.withdraw()

    @classmethod
    def tearDownClass(cls):
        cls.tk_root.destroy()

    def setUp(self):
        self.stub = GUI.__new__(GUI)
        self.stub.root = self.tk_root
        self.stub.sql_context = mock.MagicMock(name="main_editor")
        self.stub.sql_template = c4.MAIN_TEMPLATE
        self.stub._excel_parameter_values = dict(c4.MAIN_VALUES)
        self.stub._excel_parameterized_sql = c4.MAIN_RENDERED
        self.fake = c4.FakeTool(self.stub)
        for name, attr in (
            (c4.LOAD, "load_excel_template_dialog"),
            (c4.RESET, "show_reset_parameter_dialog"),
        ):
            p = mock.patch.object(GUI, attr, self.fake(attr))
            p.start()
            self.addCleanup(p.stop)
        self.errors = []
        self.tk_root.report_callback_exception = lambda *e: self.errors.append(e[1])
        self.addCleanup(self._close_dialogs)

    def _close_dialogs(self):
        for w in list(self.tk_root.winfo_children()):
            if isinstance(w, tk.Toplevel):
                w.destroy()

    def open(self):
        dialog = self.open_dialog(self.stub, c4.R, c4.T, {"IDS": ("{IDS}", "1, 2, 3")}, c4.R)
        dialog.grab_set = mock.MagicMock(name="grab_set")
        dialog.focus_force = mock.MagicMock(name="focus_force")
        return dialog

    def press(self, dialog, text):
        c4._button(dialog, text).invoke()

    # -- tests -----------------------------------------------------------
    # T31: remove expectedFailure after fix
    @unittest.expectedFailure
    def test_inplace_edit_then_raise_does_not_leak_into_dialog_state(self):
        def action(gui):
            gui._excel_parameter_values["IDS"] = ("{IDS}", "999")  # change existing
            gui._excel_parameter_values["LEAK"] = ("{LEAK}", "x")  # add new
            raise c4.ToolError("boom")

        for button, _tool in ((c4.LOAD, 0), (c4.RESET, 0)):
            with self.subTest(button=button):
                self.fake.calls.clear()
                self.errors.clear()
                self.fake.action = action
                dialog = self.open()
                self.press(dialog, button)
                # setup check: the tool really ran and its error reached Tk
                self.assertEqual([type(e) for e in self.errors], [c4.ToolError])
                self.fake.action = None
                self.press(dialog, button)
                call = self.fake.calls[-1]
                # behaviour: the failed tool's half edits must not be visible
                self.assertEqual(call["values"], ORIGINAL)
                self.assertEqual(call["template"], c4.T)
                self.assertEqual(call["rendered"], c4.R)
                dialog.destroy()

    def test_inplace_edit_then_success_is_written_back(self):
        def action(gui):
            gui._excel_parameter_values["IDS"] = ("{IDS}", "7, 8")
            gui._excel_parameter_values["EXTRA"] = ("{EXTRA}", "'z'")
            gui.sql_template = "NEW_T"
            gui._excel_parameterized_sql = "NEW_R"

        expected = {"IDS": ("{IDS}", "7, 8"), "EXTRA": ("{EXTRA}", "'z'")}
        for button, _tool in ((c4.LOAD, 0), (c4.RESET, 0)):
            with self.subTest(button=button):
                self.fake.calls.clear()
                self.fake.action = action
                dialog = self.open()
                self.press(dialog, button)
                self.assertEqual(self.errors, [])
                self.fake.action = None
                box = c4._query_widget(dialog)
                box.delete("1.0", tk.END)
                box.insert("1.0", "NEW_R")
                self.press(dialog, button)
                call = self.fake.calls[-1]
                self.assertEqual(call["values"], expected)
                self.assertEqual(call["template"], "NEW_T")
                self.assertEqual(call["rendered"], "NEW_R")
                dialog.destroy()

    def test_replaced_values_object_is_written_back(self):
        def action(gui):
            gui._excel_parameter_values = {"K": ("{K}", "9")}

        for button, _tool in ((c4.LOAD, 0), (c4.RESET, 0)):
            with self.subTest(button=button):
                self.fake.calls.clear()
                self.fake.action = action
                dialog = self.open()
                self.press(dialog, button)
                self.fake.action = None
                self.press(dialog, button)
                self.assertEqual(self.fake.calls[-1]["values"], {"K": ("{K}", "9")})
                dialog.destroy()

    def test_tool_sees_equal_values_and_main_values_restored(self):
        dialog = self.open()
        self.press(dialog, c4.LOAD)
        (call,) = self.fake.calls
        self.assertEqual(call["values"], ORIGINAL)
        self.assertEqual(self.stub._excel_parameter_values, c4.MAIN_VALUES)
        dialog.destroy()


class EditJobValuesCopyTests(_Base, unittest.TestCase):
    open_dialog = c4.EditJobDialogTests.open_dialog


class EditGroupScriptValuesCopyTests(_Base, unittest.TestCase):
    open_dialog = c4.EditGroupScriptDialogTests.open_dialog


if __name__ == "__main__":
    unittest.main()
