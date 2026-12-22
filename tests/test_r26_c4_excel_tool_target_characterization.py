"""Round 26 / T22 (C4) characterization tests, written BEFORE the refactor.

Locks the behaviour of the three copies that swap self.sql_context / self.root /
self.sql_template / self._excel_parameter_values / self._excel_parameterized_sql
around a nested (wait=True) Excel dialog:

  * Edit Job dialog      -> "Load Excel" and "Reset SQL Template" buttons
  * Edit Group Script    -> "Load Excel" and "Reset SQL Template" buttons

Tests go through the buttons of the real dialogs (real Tk, withdrawn root; skipped
without a display).  load_excel_template_dialog / show_reset_parameter_dialog are
replaced by fakes, so no file dialog, no Excel file and no data file is touched.
They must keep passing unchanged after _excel_tool_target replaces the copies.

Locked quirks (current behaviour, intended):
  * the tool sees the dialog's own state (template/values/rendered) and, before it
    runs, the state is synced with the SQL box (edited text -> new template, values
    cleared, rendered None);
  * on success the tool's final state is written back to the dialog's state;
  * on exception / cancel nothing is written back for an exception; for a cancel
    (tool returns without changes) the dialog state is unchanged;
  * in every case the five main-window attributes are restored, and the dialog gets
    grab_set + focus_force only if it still exists.
"""

import os
import sys
import tkinter as tk
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import database_connect_gui as app  # noqa: E402

GUI = app.DatabaseConnectorGUI

T = "DELETE FROM t WHERE id IN ({IDS})"
R = "DELETE FROM t WHERE id IN (1, 2, 3)"
LOAD = "📗 Load Excel"
RESET = "↩ Reset SQL Template"

MAIN_TEMPLATE = "SELECT * FROM main WHERE x IN ({X})"
MAIN_VALUES = {"X": ("{X}", "'a'")}
MAIN_RENDERED = "SELECT * FROM main WHERE x IN ('a')"


class ToolError(Exception):
    pass


def _walk(widget):
    for child in widget.winfo_children():
        yield child
        yield from _walk(child)


def _button(dialog, text):
    for w in _walk(dialog):
        try:
            if w.cget("text") == text and hasattr(w, "invoke"):
                return w
        except tk.TclError:
            continue
    raise AssertionError(f"button {text!r} not found")


def _query_widget(dialog):
    texts = [w for w in _walk(dialog) if isinstance(w, tk.Text)]
    assert len(texts) == 1, texts
    return texts[0]


class FakeTool:
    """Replaces both nested-dialog methods; records what the tool sees."""

    def __init__(self, stub):
        self.stub = stub
        self.calls = []
        self.action = None  # callable(stub) run inside the tool

    def __call__(self, name):
        def fake(gui, *args, **kwargs):
            self.calls.append(
                {
                    "tool": name,
                    "kwargs": dict(kwargs),
                    "root": gui.root,
                    "context": gui.sql_context,
                    "template": gui.sql_template,
                    "values": dict(gui._excel_parameter_values),
                    "rendered": gui._excel_parameterized_sql,
                }
            )
            if self.action:
                self.action(gui)

        return fake


class _Base:
    """Shared tests; subclasses define open_dialog(stub, query) -> dialog."""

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
        self.stub.sql_template = MAIN_TEMPLATE
        self.stub._excel_parameter_values = dict(MAIN_VALUES)
        self.stub._excel_parameterized_sql = MAIN_RENDERED
        self.main_context = self.stub.sql_context
        self.fake = FakeTool(self.stub)
        for name, attr in (
            (LOAD, "load_excel_template_dialog"),
            (RESET, "show_reset_parameter_dialog"),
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

    # -- helpers ---------------------------------------------------------
    def open(self, query=R, template=T, values=None, rendered=R):
        if values is None:
            values = {"IDS": ("{IDS}", "1, 2, 3")}
        dialog = self.open_dialog(self.stub, query, template, values, rendered)
        dialog.grab_set = mock.MagicMock(name="grab_set")
        dialog.focus_force = mock.MagicMock(name="focus_force")
        return dialog

    def press(self, dialog, text):
        _button(dialog, text).invoke()

    def assert_main_restored(self):
        self.assertIs(self.stub.root, self.tk_root)
        self.assertIs(self.stub.sql_context, self.main_context)
        self.assertEqual(self.stub.sql_template, MAIN_TEMPLATE)
        self.assertEqual(self.stub._excel_parameter_values, MAIN_VALUES)
        self.assertEqual(self.stub._excel_parameterized_sql, MAIN_RENDERED)

    TOOLS = ((LOAD, "load_excel_template_dialog"), (RESET, "show_reset_parameter_dialog"))

    # -- tests -----------------------------------------------------------
    def test_state_during_tool(self):
        for button, tool in self.TOOLS:
            with self.subTest(button=button):
                self.fake.calls.clear()
                dialog = self.open()
                self.press(dialog, button)
                self.assertEqual(self.errors, [])
                (call,) = self.fake.calls
                self.assertEqual(call["tool"], tool)
                self.assertIs(call["root"], dialog)
                self.assertIs(call["context"], _query_widget(dialog))
                self.assertEqual(call["template"], T)
                self.assertEqual(call["values"], {"IDS": ("{IDS}", "1, 2, 3")})
                self.assertEqual(call["rendered"], R)
                self.assertIs(call["kwargs"].get("wait"), True)
                if tool == "show_reset_parameter_dialog":
                    self.assertIs(call["kwargs"].get("close_after_selected"), True)
                self.assert_main_restored()
                dialog.destroy()

    def test_no_excel_state_during_tool(self):
        dialog = self.open(query="SELECT 1", template=None, values={}, rendered=None)
        self.press(dialog, LOAD)
        (call,) = self.fake.calls
        self.assertEqual(call["template"], "SELECT 1")  # plain query becomes the template
        self.assertEqual(call["values"], {})
        self.assertIsNone(call["rendered"])
        self.assert_main_restored()

    def test_edited_query_is_synced_before_tool(self):
        edited = R + " AND branch='BKK'"
        for button, _tool in self.TOOLS:
            with self.subTest(button=button):
                self.fake.calls.clear()
                dialog = self.open()
                box = _query_widget(dialog)
                box.insert(tk.END, " AND branch='BKK'")
                self.press(dialog, button)
                (call,) = self.fake.calls
                self.assertEqual(call["template"], edited)
                self.assertEqual(call["values"], {})
                self.assertIsNone(call["rendered"])
                self.assert_main_restored()
                dialog.destroy()

    def test_success_writes_back_and_restores_main(self):
        def action(gui):
            gui.sql_template = "NEW_T"
            gui._excel_parameter_values = {"K": ("{K}", "9")}
            gui._excel_parameterized_sql = "NEW_R"

        for button, _tool in self.TOOLS:
            with self.subTest(button=button):
                self.fake.calls.clear()
                self.fake.action = action
                dialog = self.open()
                self.press(dialog, button)
                self.assert_main_restored()
                dialog.grab_set.assert_called_once_with()
                dialog.focus_force.assert_called_once_with()
                # second press: the dialog state is what the first tool left
                self.fake.action = None
                # the box must show the rendered SQL, else the sync sees an edit
                box = _query_widget(dialog)
                box.delete("1.0", tk.END)
                box.insert("1.0", "NEW_R")
                self.press(dialog, button)
                call = self.fake.calls[-1]
                self.assertEqual(call["template"], "NEW_T")
                self.assertEqual(call["values"], {"K": ("{K}", "9")})
                self.assertEqual(call["rendered"], "NEW_R")
                self.assert_main_restored()
                dialog.destroy()

    def test_cancel_keeps_dialog_state(self):
        # tool returns without touching anything (user closed the Excel dialog)
        for button, _tool in self.TOOLS:
            with self.subTest(button=button):
                self.fake.calls.clear()
                dialog = self.open()
                self.press(dialog, button)
                self.press(dialog, button)
                first, second = self.fake.calls
                for key in ("template", "values", "rendered"):
                    self.assertEqual(first[key], second[key], key)
                self.assertEqual(second["template"], T)
                self.assertEqual(second["values"], {"IDS": ("{IDS}", "1, 2, 3")})
                self.assertEqual(second["rendered"], R)
                self.assertEqual(self.errors, [])
                self.assert_main_restored()
                self.assertEqual(dialog.grab_set.call_count, 2)
                self.assertEqual(dialog.focus_force.call_count, 2)
                dialog.destroy()

    def test_exception_restores_main_and_does_not_write_back(self):
        def action(gui):
            gui.sql_template = "BAD_T"  # new objects, not in-place edits
            gui._excel_parameter_values = {"BAD": ("{BAD}", "0")}
            gui._excel_parameterized_sql = "BAD_R"
            raise ToolError("boom")

        for button, _tool in self.TOOLS:
            with self.subTest(button=button):
                self.fake.calls.clear()
                self.errors.clear()
                self.fake.action = action
                dialog = self.open()
                self.press(dialog, button)
                # the exception propagates out of the button command (Tk reports it)
                self.assertEqual([type(e) for e in self.errors], [ToolError])
                self.assert_main_restored()
                dialog.grab_set.assert_called_once_with()
                dialog.focus_force.assert_called_once_with()
                # dialog state not overwritten by the failed tool
                self.fake.action = None
                self.press(dialog, button)
                call = self.fake.calls[-1]
                self.assertEqual(call["template"], T)
                self.assertEqual(call["values"], {"IDS": ("{IDS}", "1, 2, 3")})
                self.assertEqual(call["rendered"], R)
                dialog.destroy()

    def test_dialog_destroyed_during_tool_skips_grab_and_focus(self):
        holder = {}

        def action(gui):
            holder["dialog"].destroy()

        for button, _tool in self.TOOLS:
            with self.subTest(button=button):
                self.errors.clear()
                self.fake.action = action
                dialog = self.open()
                holder["dialog"] = dialog
                self.press(dialog, button)
                self.assertEqual(self.errors, [])
                self.assert_main_restored()
                dialog.grab_set.assert_not_called()
                dialog.focus_force.assert_not_called()

    def test_exception_with_destroyed_dialog_still_restores(self):
        holder = {}

        def action(gui):
            holder["dialog"].destroy()
            raise ToolError("boom")

        self.fake.action = action
        dialog = self.open()
        holder["dialog"] = dialog
        self.press(dialog, LOAD)
        self.assertEqual([type(e) for e in self.errors], [ToolError])
        self.assert_main_restored()
        dialog.grab_set.assert_not_called()


class EditJobDialogTests(_Base, unittest.TestCase):
    def open_dialog(self, stub, query, template, values, rendered):
        job = {"name": "job1", "query": query}
        if template is not None and values:
            job["sql_template"] = template
            job["excel_parameters"] = {k: list(v) for k, v in values.items()}
        stub.saved_jobs = [job]
        before = set(self.tk_root.winfo_children())
        stub.edit_job(0)
        (dialog,) = [
            w
            for w in self.tk_root.winfo_children()
            if isinstance(w, tk.Toplevel) and w not in before
        ]
        # tool state when the job has no Excel parameters starts from the query
        return dialog


class EditGroupScriptDialogTests(_Base, unittest.TestCase):
    def open_dialog(self, stub, query, template, values, rendered):
        script = {"name": "s1", "query": query}
        if template is not None and values:
            script["sql_template"] = template
            script["excel_parameters"] = {k: list(v) for k, v in values.items()}
        before = set(self.tk_root.winfo_children())
        # wait_window would block on the nested loop: return at once, dialog stays open
        with mock.patch.object(tk.Misc, "wait_window", lambda self_, *a, **k: None):
            stub._edit_group_script_dialog(self.tk_root, "Edit Script", script)
        (dialog,) = [
            w
            for w in self.tk_root.winfo_children()
            if isinstance(w, tk.Toplevel) and w not in before
        ]
        return dialog


if __name__ == "__main__":
    unittest.main()
