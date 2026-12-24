"""Ctrl+C/X/V/A/Z/Y must work on every Entry/Text/Combobox with a Thai keyboard layout.

On a Thai layout the keysym of the V key is a Thai letter, so Tk's standard
<Control-Key-v> (<<Paste>>) binding does not fire. The app installs one
class-level handler keyed on the Windows keycode.
"""

import os
import sys
import unittest
import tkinter as tk
from tkinter import ttk

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import database_connect_gui as app  # noqa: E402
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _fake_clipboard  # noqa: E402

THAI = "Thai_sarau"  # any non-latin keysym


class _FakeEvent:
    def __init__(self, widget, keycode, keysym, state=0):
        self.widget, self.keycode, self.keysym, self.state = widget, keycode, keysym, state


def _fire(widget, keycode, keysym):
    """Tk cannot synthesise a Thai keysym on Windows, so run the class binding
    script's handler with a fake event; returns the handler result."""
    ev = _FakeEvent(widget, keycode, keysym)
    res = app._thai_layout_ctrl_key(ev)
    widget.update()
    return res


class ThaiLayoutClipboardTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:
            cls.root = tk.Tk()
        except tk.TclError:
            raise unittest.SkipTest("no display")
        _fake_clipboard.install(cls.root)
        cls.root.geometry("200x100+0+0")
        app.install_thai_layout_clipboard_bindings(cls.root)
        app.install_thai_layout_clipboard_bindings(cls.root)  # idempotent

    @classmethod
    def tearDownClass(cls):
        cls.root.destroy()

    def setUp(self):
        self.top = tk.Toplevel(self.root)  # created after install
        self.root.clipboard_clear()
        self.root.clipboard_append("XYZ")

    def tearDown(self):
        self.root.clipboard_clear()
        self.top.destroy()

    def _widgets(self):
        e = tk.Entry(self.top)
        c = ttk.Combobox(self.top, values=["a"])
        te = ttk.Entry(self.top)
        t = tk.Text(self.top, undo=False)
        for w in (e, c, te, t):
            w.pack()
            w.focus_force()
        self.top.update()
        return e, c, te, t

    @staticmethod
    def _val(w):
        return w.get("1.0", "end-1c") if isinstance(w, tk.Text) else w.get()

    def test_paste_thai_keysym_once(self):
        for w in self._widgets():
            w.focus_force()
            _fire(w, 86, THAI)
            self.assertEqual(self._val(w), "XYZ", type(w).__name__)

    def test_paste_english_keysym_not_doubled(self):
        for w in self._widgets():
            w.focus_force()
            # handler declines Latin keysyms -> Tk's own <<Paste>> does the work
            self.assertIsNone(_fire(w, 86, "v"))
            w.event_generate("<<Paste>>")
            self.assertEqual(self._val(w), "XYZ", type(w).__name__)

    def test_copy_cut_selectall_thai(self):
        e = tk.Entry(self.top)
        e.pack()
        e.insert(0, "hello")
        e.focus_force()
        self.top.update()
        _fire(e, 65, THAI)
        self.assertTrue(e.selection_present())
        _fire(e, 88, THAI)
        self.assertEqual(e.get(), "")
        self.assertEqual(self.root.clipboard_get(), "hello")

    def test_readonly_entry_and_disabled_text_not_modified(self):
        e = tk.Entry(self.top, state="readonly")
        t = tk.Text(self.top, state="disabled", undo=False)
        cb = ttk.Combobox(self.top, state="readonly", values=["a"])
        for w in (e, t, cb):
            w.pack()
            w.focus_force()
            _fire(w, 86, THAI)
            _fire(w, 90, THAI)  # undo with undo=False must not raise
            _fire(w, 89, THAI)
        self.assertEqual(e.get(), "")
        self.assertEqual(t.get("1.0", "end-1c"), "")
        self.assertEqual(cb.get(), "")

    def test_class_binding_registered_for_all_classes(self):
        for cls in ("Entry", "TEntry", "TCombobox", "Text", "Spinbox", "TSpinbox"):
            script = self.root.bind_class(cls, "<Control-KeyPress>")
            self.assertIn("_thai_layout_ctrl_key", script, cls)

    def test_alt_gr_and_other_keys_ignored(self):
        e = tk.Entry(self.top)
        e.pack()
        self.assertIsNone(app._thai_layout_ctrl_key(_FakeEvent(e, 86, THAI, 0x20000)))
        self.assertIsNone(app._thai_layout_ctrl_key(_FakeEvent(e, 70, THAI)))
        self.assertEqual(e.get(), "")

    # ---- extra checks: real Tk dispatch / widget-level handler precedence ----
    def _skip_unless_latin_layout(self):
        """event_generate('<Control-v>') needs Tk to map keysym 'v' to a key on
        the current layout; on a Thai layout the event comes out broken."""
        seen = []
        probe = tk.Frame(self.top)
        probe.pack()
        probe.bind("<KeyPress>", lambda ev: seen.append((ev.keysym, ev.keycode)))
        probe.focus_force()
        self.top.update()
        probe.event_generate("<Control-v>")
        self.top.update()
        probe.destroy()
        if not seen or seen[-1][0] != "v" or seen[-1][1] == 0:
            self.skipTest("current keyboard layout is not Latin")

    def test_english_ctrl_v_real_event_pastes_once(self):
        self._skip_unless_latin_layout()
        e, c, te, t = self._widgets()
        for w in (e, c, te, t):
            w.focus_force()
            self.top.update()
            w.event_generate("<Control-v>")
            self.top.update()
            self.assertEqual(self._val(w), "XYZ", type(w).__name__)

    def test_ctrl_keycode_86_real_dispatch_pastes_once(self):
        """Real Tk dispatch by keycode, independent of keyboard layout: Latin
        layout -> standard <<Paste>> binding, Thai -> class handler. Never twice."""
        for w in self._widgets():
            w.focus_force()
            self.top.update()
            w.event_generate("<Control-KeyPress>", keycode=86)
            self.top.update()
            self.assertEqual(self._val(w), "XYZ", type(w).__name__)

    def test_english_ctrl_v_with_widget_level_handler_pastes_once(self):
        """App-style widget <Control-KeyPress> (keycode based, returns break)
        plus the class handler: real English Ctrl+V must paste exactly once."""
        e = tk.Entry(self.top)
        e.pack()
        e.focus_force()
        self.top.update()

        def own(ev):
            if ev.keycode == 86:
                e.insert(tk.INSERT, self.root.clipboard_get())
                return "break"

        e.bind("<Control-KeyPress>", own)
        e.event_generate("<Control-v>", keycode=86)
        self.top.update()
        self.assertEqual(e.get(), "XYZ")

    def test_widget_handler_break_stops_class_handler(self):
        """With a Thai keysym the widget-level handler runs first (bindtags
        order) and returning 'break' means the class handler is never run."""
        e = tk.Entry(self.top)
        tags = e.bindtags()
        self.assertLess(tags.index(str(e)), tags.index("Entry"))
        calls = []
        orig = app._thai_layout_ctrl_key

        def own(ev):
            calls.append("own")
            return "break"

        # emulate dispatch order: widget tag first, stop on "break"
        for handler in (own, orig):
            if handler(_FakeEvent(e, 86, THAI)) == "break":
                break
        self.assertEqual(calls, ["own"])
        self.assertEqual(e.get(), "")

    def test_thai_ctrl_v_does_not_fall_through_to_keypress(self):
        """Class <Control-KeyPress> is more specific than <KeyPress>, so Tk
        picks it for the Entry class; the handler returns 'break'."""
        e = tk.Entry(self.top)
        e.pack()
        e.focus_force()
        self.top.update()
        res = _fire(e, 86, THAI)
        self.assertEqual(res, "break")
        self.assertEqual(e.get(), "XYZ")  # only the clipboard, no Thai char
        cls_script = self.root.bind_class("Entry", "<Control-KeyPress>")
        self.assertTrue(cls_script)

    def test_readonly_combobox_state_unchanged(self):
        cb = ttk.Combobox(self.top, state="readonly", values=["a"])
        cb.pack()
        cb.focus_force()
        for kc in (86, 88, 67, 65, 90, 89):
            _fire(cb, kc, THAI)
        self.assertEqual(cb.get(), "")
        self.assertEqual(str(cb.cget("state")), "readonly")


if __name__ == "__main__":
    unittest.main()
