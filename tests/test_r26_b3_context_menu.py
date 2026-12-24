"""R26-T4 (AC-12, AC-14): context menu helpers use a shared event helper and narrow excepts."""

import ast
import glob
import os
import sys
import tkinter as tk
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import database_connect_gui as app  # noqa: E402
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _fake_clipboard  # noqa: E402

GUI = app.DatabaseConnectorGUI


def _fake(widget):
    gui = mock.Mock()
    gui.current_widget = widget
    gui._context_event = lambda seq: GUI._context_event(gui, seq)
    return gui


class NoDisplayTests(unittest.TestCase):
    def test_none_widget_does_nothing(self):
        gui = _fake(None)
        for name in (
            "context_cut",
            "context_copy",
            "context_paste",
            "context_select_all",
            "context_cut_text",
            "context_copy_text",
            "context_paste_text",
            "context_select_all_text",
        ):
            getattr(GUI, name)(gui)

    def test_event_names(self):
        for name, seq in (("cut", "<<Cut>>"), ("copy", "<<Copy>>"), ("paste", "<<Paste>>")):
            for suffix in ("", "_text"):
                widget = mock.Mock()
                getattr(GUI, "context_" + name + suffix)(_fake(widget))
                widget.event_generate.assert_called_once_with(seq)

    def test_tcl_error_swallowed_other_propagates(self):
        widget = mock.Mock()
        widget.event_generate.side_effect = tk.TclError("gone")
        GUI.context_cut(_fake(widget))
        widget.select_range.side_effect = tk.TclError("gone")
        GUI.context_select_all(_fake(widget))
        widget.event_generate.side_effect = AttributeError("bug")
        with self.assertRaises(AttributeError):
            GUI.context_copy(_fake(widget))


class RealTkTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:
            cls.root = tk.Tk()
            _fake_clipboard.install(cls.root)
            cls.root.withdraw()
        except tk.TclError as exc:
            raise unittest.SkipTest(f"no display: {exc}")

    @classmethod
    def tearDownClass(cls):
        cls.root.destroy()

    def test_entry_select_all_cut_copy_paste(self):
        entry = tk.Entry(self.root)
        entry.insert(0, "hello")
        gui = _fake(entry)
        GUI.context_select_all(gui)
        self.assertEqual(entry.selection_get(), "hello")
        GUI.context_copy(gui)
        self.assertEqual(self.root.clipboard_get(), "hello")
        GUI.context_cut(gui)
        self.assertEqual(entry.get(), "")
        GUI.context_paste(gui)
        self.assertEqual(entry.get(), "hello")

    def test_text_select_all_and_no_selection(self):
        text = tk.Text(self.root)
        text.insert("1.0", "abc")
        gui = _fake(text)
        GUI.context_cut_text(gui)  # no selection: no exception, text unchanged
        GUI.context_copy_text(gui)
        self.assertEqual(text.get("1.0", "end-1c"), "abc")
        GUI.context_select_all_text(gui)
        self.assertEqual(text.get("sel.first", "sel.last"), "abc\n")

    def test_destroyed_widget_no_exception(self):
        entry = tk.Entry(self.root)
        gui = _fake(entry)
        entry.destroy()
        GUI.context_cut(gui)
        GUI.context_select_all(gui)


class NoBareExceptTests(unittest.TestCase):
    def test_no_bare_except(self):
        files = [os.path.join(ROOT, "database_connect_gui.py")]
        files += glob.glob(os.path.join(ROOT, "handoff_*.py"))
        for path in files:
            with open(path, encoding="utf-8") as fh:
                tree = ast.parse(fh.read())
            bare = [
                n.lineno
                for n in ast.walk(tree)
                if isinstance(n, ast.ExceptHandler) and n.type is None
            ]
            self.assertEqual(bare, [], os.path.basename(path))


if __name__ == "__main__":
    unittest.main()
