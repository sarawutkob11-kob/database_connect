"""R26 T20/T21 characterization of the three Ctrl+key handlers (pre-refactor).

Locks the CURRENT behaviour of
  * the Entry handler bound on the connection fields (db_user/db_password/...),
  * the Text handler bound on sql_context and results_text (Execution Logs),
  * the search-box handler of the "Load Excel SQL Parameters" dialog,
  * install_thai_layout_clipboard_bindings (class-level fallback).

Tests go through real Tk dispatch (event_generate on the widget that carries the
binding) so they survive T20/T21 moving the code into a module-level
``handle_ctrl_key``. Return values ("break" / None) are observed with a probe
bindtag placed right after the widget tag: the probe runs only when the widget
handler did NOT return "break".

Skipped when Tk cannot start. Ctrl+Alt behaviour is NOT locked: T21 changes it
(Ctrl+Alt tests at the bottom).
"""

import os
import sys
import tempfile
import tkinter as tk
import unittest
from tkinter import ttk
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import database_connect_gui as app  # noqa: E402
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _fake_clipboard  # noqa: E402

# Windows keycodes of the letter keys (locked here on purpose; T21 turns them
# into named constants but the values stay).
KC_A, KC_C, KC_V, KC_X, KC_Y, KC_Z, KC_F = 65, 67, 86, 88, 89, 90, 70
ALT_STATE = 0x20000


def dispatch(widget, keycode, keysym=None, state=None):
    """Fire <Control-KeyPress> with ``keycode`` on ``widget`` (needs focus).

    Returns "break" if the widget-level handler stopped propagation, else None.
    """
    reached = []
    tag = "R26Probe%d" % id(reached)
    widget.bind_class(tag, "<Control-KeyPress>", lambda _e: reached.append(1))
    old = widget.bindtags()
    widget.bindtags((old[0], tag) + tuple(old[1:]))
    try:
        widget.focus_force()
        widget.update()
        kw = {"keycode": keycode}
        if keysym is not None:
            kw["keysym"] = keysym
        if state is not None:
            kw["state"] = state
        try:
            widget.event_generate("<Control-KeyPress>", **kw)
        except tk.TclError as exc:
            if keysym is None:
                raise
            # keysym -> keycode mapping depends on the active keyboard layout
            raise unittest.SkipTest(
                "keysym %r has no keycode on the active keyboard layout: %s" % (keysym, exc)
            )
        widget.update()
    finally:
        widget.bindtags(old)
    return None if reached else "break"


def text_of(w):
    return w.get("1.0", "end-1c") if isinstance(w, tk.Text) else w.get()


class _MainWindowBase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:
            cls.root = tk.Tk()
        except tk.TclError as exc:
            raise unittest.SkipTest(f"no display: {exc}")
        _fake_clipboard.install(cls.root)
        cls.root.geometry("+0+0")
        cls._tmp = tempfile.TemporaryDirectory()
        cls._patches = [
            mock.patch.object(app, "APP_DIR", cls._tmp.name),
            mock.patch.object(app, "messagebox"),
        ]
        for p in cls._patches:
            p.start()
        cls.gui = app.DatabaseConnectorGUI(cls.root)
        cls.root.update()

    @classmethod
    def tearDownClass(cls):
        for p in cls._patches:
            p.stop()
        try:
            cls.root.destroy()
        except tk.TclError:
            pass
        cls._tmp.cleanup()

    def set_clip(self, value):
        self.root.clipboard_clear()
        if value is not None:
            self.root.clipboard_append(value)

    def clip(self):
        try:
            return self.root.clipboard_get()
        except tk.TclError:
            return None


class EntryCtrlKeyTests(_MainWindowBase):
    FIELDS = ("db_user", "db_password", "db_host", "db_port", "db_name")

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        # the credential fields live in a collapsed frame; unmapped widgets
        # cannot take focus, so open "Details" first
        if not cls.gui.creds_expanded:
            cls.gui.creds_toggle_btn.invoke()
        cls.root.update()

    def setUp(self):
        self.w = self.gui.db_user
        self.w.delete(0, tk.END)
        self.w.selection_clear()

    def _fill(self, text="hello"):
        self.w.delete(0, tk.END)
        self.w.insert(0, text)
        self.w.selection_clear()

    def test_all_five_fields_are_bound(self):
        for name in self.FIELDS:
            self.assertTrue(getattr(self.gui, name).bind("<Control-KeyPress>"), name)

    def test_paste_inserts_clipboard_and_breaks(self):
        self.set_clip("XYZ")
        self.assertEqual(dispatch(self.w, KC_V), "break")
        self.assertEqual(self.w.get(), "XYZ")

    def test_paste_does_not_strip_whitespace(self):
        self.set_clip("  XYZ \t")
        dispatch(self.w, KC_V)
        self.assertEqual(self.w.get(), "  XYZ \t")

    def test_paste_replaces_selection(self):
        self._fill("hello")
        self.w.select_range(1, 4)
        self.w.icursor(1)
        self.set_clip("Q")
        dispatch(self.w, KC_V)
        self.assertEqual(self.w.get(), "hQo")

    def test_paste_empty_clipboard_keeps_text_and_selection(self):
        self._fill("hello")
        self.w.select_range(0, 5)
        self.set_clip(None)
        self.assertEqual(dispatch(self.w, KC_V), "break")
        self.assertEqual(self.w.get(), "hello")

    def test_copy_with_selection(self):
        self._fill("hello")
        self.w.select_range(1, 3)
        self.set_clip("old")
        self.assertEqual(dispatch(self.w, KC_C), "break")
        self.assertEqual(self.clip(), "el")
        self.assertEqual(self.w.get(), "hello")

    def test_copy_without_selection_keeps_clipboard_and_breaks(self):
        self._fill("hello")
        self.set_clip("old")
        self.assertEqual(dispatch(self.w, KC_C), "break")
        self.assertEqual(self.clip(), "old")

    def test_cut_with_selection(self):
        self._fill("hello")
        self.w.select_range(1, 3)
        self.assertEqual(dispatch(self.w, KC_X), "break")
        self.assertEqual(self.clip(), "el")
        self.assertEqual(self.w.get(), "hlo")

    def test_cut_without_selection_changes_nothing(self):
        self._fill("hello")
        self.set_clip("old")
        self.assertEqual(dispatch(self.w, KC_X), "break")
        self.assertEqual(self.w.get(), "hello")
        self.assertEqual(self.clip(), "old")

    def test_select_all_selects_everything_and_moves_cursor_to_end(self):
        self._fill("hello")
        self.w.icursor(0)
        self.assertEqual(dispatch(self.w, KC_A), "break")
        self.assertEqual(self.w.selection_get(), "hello")
        self.assertEqual(self.w.index(tk.INSERT), 5)

    def test_undo_redo_and_other_keys_not_handled(self):
        for kc in (KC_Z, KC_Y, KC_F):
            self.assertIsNone(dispatch(self.w, kc), kc)

    def test_same_behaviour_on_every_bound_field(self):
        for name in self.FIELDS:
            w = getattr(self.gui, name)
            w.delete(0, tk.END)
            self.set_clip("v")
            self.assertEqual(dispatch(w, KC_V), "break", name)
            self.assertEqual(w.get(), "v", name)
            dispatch(w, KC_A)
            self.assertEqual(w.index(tk.INSERT), 1, name)
            w.delete(0, tk.END)

    def test_english_keysym_pastes_once(self):
        self.set_clip("XYZ")
        dispatch(self.w, KC_V, keysym="v")
        self.assertEqual(self.w.get(), "XYZ")

    def test_password_entry_paste_keeps_value_and_mask(self):
        pw = self.gui.db_password
        pw.delete(0, tk.END)
        self.set_clip("s3cret")
        dispatch(pw, KC_V)
        self.assertEqual(pw.get(), "s3cret")


class TextCtrlKeyTests(_MainWindowBase):
    def setUp(self):
        self.t = self.gui.sql_context
        self.t.delete("1.0", tk.END)
        self.t.tag_remove(tk.SEL, "1.0", tk.END)
        self.t.edit_reset()

    def _fill(self, text="hello\nworld"):
        self.t.delete("1.0", tk.END)
        self.t.insert("1.0", text)
        self.t.tag_remove(tk.SEL, "1.0", tk.END)

    def test_both_text_widgets_are_bound(self):
        self.assertTrue(self.gui.sql_context.bind("<Control-KeyPress>"))
        self.assertTrue(self.gui.results_text.bind("<Control-KeyPress>"))

    def test_paste_inserts_at_cursor_and_breaks(self):
        self._fill("ab")
        self.t.mark_set(tk.INSERT, "1.1")
        self.set_clip("XYZ")
        self.assertEqual(dispatch(self.t, KC_V), "break")
        self.assertEqual(text_of(self.t), "aXYZb")

    def test_paste_does_not_strip_whitespace(self):
        self._fill("")
        self.set_clip("  XYZ\n")
        dispatch(self.t, KC_V)
        self.assertEqual(text_of(self.t), "  XYZ\n")

    def test_paste_replaces_selection(self):
        self._fill("hello")
        self.t.tag_add(tk.SEL, "1.1", "1.4")
        self.t.mark_set(tk.INSERT, "1.1")
        self.set_clip("Q")
        dispatch(self.t, KC_V)
        self.assertEqual(text_of(self.t), "hQo")

    def test_paste_empty_clipboard_changes_nothing(self):
        self._fill("hello")
        self.t.tag_add(tk.SEL, "1.0", "1.3")
        self.set_clip(None)
        self.assertEqual(dispatch(self.t, KC_V), "break")
        self.assertEqual(text_of(self.t), "hello")

    def test_copy_cut_with_selection(self):
        self._fill("hello")
        self.t.tag_add(tk.SEL, "1.1", "1.3")
        self.assertEqual(dispatch(self.t, KC_C), "break")
        self.assertEqual(self.clip(), "el")
        self.assertEqual(text_of(self.t), "hello")
        self.assertEqual(dispatch(self.t, KC_X), "break")
        self.assertEqual(self.clip(), "el")
        self.assertEqual(text_of(self.t), "hlo")

    def test_copy_cut_without_selection_keep_clipboard(self):
        self._fill("hello")
        self.set_clip("old")
        self.assertEqual(dispatch(self.t, KC_C), "break")
        self.assertEqual(dispatch(self.t, KC_X), "break")
        self.assertEqual(self.clip(), "old")
        self.assertEqual(text_of(self.t), "hello")

    def test_select_all_selects_everything_but_does_not_move_cursor(self):
        self._fill("hello\nworld")
        self.t.mark_set(tk.INSERT, "1.2")
        self.assertEqual(dispatch(self.t, KC_A), "break")
        self.assertEqual(self.t.tag_ranges(tk.SEL)[0].string, "1.0")
        self.assertEqual(self.t.get("sel.first", "sel.last"), "hello\nworld\n")
        self.assertEqual(self.t.index(tk.INSERT), "1.2")

    def test_undo_and_redo(self):
        self.assertTrue(str(self.t.cget("undo")) in ("1", "true", "True"))
        self.t.insert("1.0", "abc")
        self.t.edit_separator()
        self.assertEqual(dispatch(self.t, KC_Z), "break")
        self.assertEqual(text_of(self.t), "")
        self.assertEqual(dispatch(self.t, KC_Y), "break")
        self.assertEqual(text_of(self.t), "abc")

    def test_undo_with_empty_stack_does_not_raise(self):
        self.assertEqual(dispatch(self.t, KC_Z), "break")
        self.assertEqual(dispatch(self.t, KC_Y), "break")

    def test_other_keys_not_handled(self):
        self.assertIsNone(dispatch(self.t, KC_F))

    def test_english_keysym_pastes_once(self):
        self._fill("")
        self.set_clip("XYZ")
        dispatch(self.t, KC_V, keysym="v")
        self.assertEqual(text_of(self.t), "XYZ")

    # ---- Execution Logs: paste must bypass the run-log hook (O14) ----
    def test_execution_logs_paste_uses_raw_insert_not_run_log(self):
        logs = self.gui.results_text
        logs.delete("1.0", tk.END)
        self.set_clip("pasted")
        with mock.patch.object(self.gui, "_write_run_log") as write_log:
            self.assertEqual(dispatch(logs, KC_V), "break")
            self.assertEqual(text_of(logs), "pasted")
            write_log.assert_not_called()
            # sanity: the normal insert still logs (so the test can fail)
            logs.insert(tk.END, "normal")
            write_log.assert_called_once_with("normal")

    def test_execution_logs_paste_calls_the_raw_insert_attribute(self):
        logs = self.gui.results_text
        logs.delete("1.0", tk.END)
        self.set_clip("pasted")
        real = self.gui._results_text_raw_insert
        spy = mock.Mock(side_effect=real)
        with mock.patch.object(self.gui, "_results_text_raw_insert", spy):
            dispatch(logs, KC_V)
        spy.assert_called_once_with(tk.INSERT, "pasted")

    def test_sql_editor_paste_uses_plain_insert(self):
        self._fill("")
        self.set_clip("pasted")
        spy = mock.Mock(side_effect=self.gui._results_text_raw_insert)
        with mock.patch.object(self.gui, "_results_text_raw_insert", spy):
            dispatch(self.t, KC_V)
        spy.assert_not_called()
        self.assertEqual(text_of(self.t), "pasted")

    def test_execution_logs_other_keys_behave_like_sql_editor(self):
        logs = self.gui.results_text
        logs.insert(tk.END, "hello")
        logs.tag_add(tk.SEL, "1.0", "1.5")
        self.assertEqual(dispatch(logs, KC_C), "break")
        self.assertEqual(self.clip(), "hello")
        self.assertEqual(dispatch(logs, KC_A), "break")
        logs.delete("1.0", tk.END)


class SearchCtrlKeyTests(unittest.TestCase):
    """Search boxes of load_excel_template_dialog (3 of them: columns/values/selected)."""

    @classmethod
    def setUpClass(cls):
        try:
            cls.root = tk.Tk()
        except tk.TclError as exc:
            raise unittest.SkipTest(f"no display: {exc}")
        _fake_clipboard.install(cls.root)
        cls.root.geometry("+0+0")
        cls._tmp = tempfile.TemporaryDirectory()
        cls._patches = [
            mock.patch.object(app, "APP_DIR", cls._tmp.name),
            mock.patch.object(app, "messagebox"),
        ]
        for p in cls._patches:
            p.start()
        cls.gui = app.DatabaseConnectorGUI(cls.root)
        import pandas as pd

        xlsx = os.path.join(cls._tmp.name, "src.xlsx")
        pd.DataFrame({"A": ["1", "2"], "B": ["x", "y"]}).to_excel(xlsx, index=False)
        before = set(cls.root.winfo_children())
        with mock.patch.object(app.filedialog, "askopenfilename", return_value=xlsx):
            cls.gui.load_excel_template_dialog(wait=False)
        cls.root.update()
        new = [
            w for w in cls.root.winfo_children() if w not in before and isinstance(w, tk.Toplevel)
        ]
        if not new:
            raise unittest.SkipTest("Excel dialog did not open")
        cls.dialog = new[-1]
        cls.entries = cls._find_search_entries(cls.dialog)
        if not cls.entries:
            raise unittest.SkipTest("search entries not found")

    @staticmethod
    def _find_search_entries(widget):
        found = []
        for child in widget.winfo_children():
            if isinstance(child, ttk.Entry) and child.bind("<Control-KeyPress>"):
                found.append(child)
            found.extend(SearchCtrlKeyTests._find_search_entries(child))
        return found

    @classmethod
    def tearDownClass(cls):
        for p in cls._patches:
            p.stop()
        try:
            cls.root.destroy()
        except tk.TclError:
            pass
        cls._tmp.cleanup()

    def setUp(self):
        self.w = self.entries[0]
        self.w.delete(0, tk.END)
        self.w.selection_clear()

    def set_clip(self, value):
        self.dialog.clipboard_clear()
        if value is not None:
            self.dialog.clipboard_append(value)

    def clip(self):
        try:
            return self.dialog.clipboard_get()
        except tk.TclError:
            return None

    def test_three_search_boxes(self):
        self.assertEqual(len(self.entries), 3)

    def test_paste_strips_surrounding_whitespace(self):
        for w in self.entries:
            w.delete(0, tk.END)
            self.set_clip("  \tabc def \r\n")
            self.assertEqual(dispatch(w, KC_V), "break")
            self.assertEqual(w.get(), "abc def")  # inner space kept

    def test_paste_replaces_selection(self):
        self.w.insert(0, "hello")
        self.w.select_range(1, 4)
        self.w.icursor(1)
        self.set_clip(" Q ")
        dispatch(self.w, KC_V)
        self.assertEqual(self.w.get(), "hQo")

    def test_copy_with_selection(self):
        self.w.insert(0, "hello")
        self.w.select_range(1, 3)
        self.set_clip("old")
        self.assertEqual(dispatch(self.w, KC_C), "break")
        self.assertEqual(self.clip(), "el")
        self.assertEqual(self.w.get(), "hello")

    def test_cut_with_selection(self):
        self.w.insert(0, "hello")
        self.w.select_range(1, 3)
        self.assertEqual(dispatch(self.w, KC_X), "break")
        self.assertEqual(self.clip(), "el")
        self.assertEqual(self.w.get(), "hlo")

    def test_select_all_moves_cursor_to_end(self):
        self.w.insert(0, "hello")
        self.w.icursor(0)
        self.assertEqual(dispatch(self.w, KC_A), "break")
        self.assertEqual(self.w.selection_get(), "hello")
        self.assertEqual(self.w.index(tk.INSERT), 5)

    def test_undo_redo_and_other_keys_not_handled(self):
        for kc in (KC_Z, KC_Y, KC_F):
            self.assertIsNone(dispatch(self.w, kc), kc)

    def test_copy_without_selection_breaks_and_keeps_clipboard(self):
        """T21 (approved): like Entry, no selection must not touch the clipboard."""
        self.w.insert(0, "hello")
        self.set_clip("old")
        self.assertEqual(dispatch(self.w, KC_C), "break")
        self.assertEqual(self.clip(), "old")
        self.assertEqual(self.w.get(), "hello")

    def test_cut_without_selection_breaks_and_keeps_clipboard(self):
        self.w.insert(0, "hello")
        self.set_clip("old")
        self.assertEqual(dispatch(self.w, KC_X), "break")
        self.assertEqual(self.clip(), "old")
        self.assertEqual(self.w.get(), "hello")

    def test_paste_with_empty_clipboard_keeps_selection(self):
        """T21 (approved): clipboard is read before the selection is deleted."""
        self.w.insert(0, "hello")
        self.w.select_range(0, 5)
        self.set_clip(None)
        self.assertEqual(dispatch(self.w, KC_V), "break")
        self.assertEqual(self.w.get(), "hello")


class ThaiLayoutBindingTests(unittest.TestCase):
    """install_thai_layout_clipboard_bindings is a stable entry point (T20/T21 keep it)."""

    @classmethod
    def setUpClass(cls):
        try:
            cls.root = tk.Tk()
        except tk.TclError as exc:
            raise unittest.SkipTest(f"no display: {exc}")
        _fake_clipboard.install(cls.root)
        cls.root.geometry("+0+0")

    @classmethod
    def tearDownClass(cls):
        cls.root.destroy()

    def test_installs_once_for_all_classes_and_is_idempotent(self):
        app.install_thai_layout_clipboard_bindings(self.root)
        first = {
            c: self.root.bind_class(c, "<Control-KeyPress>")
            for c in ("Entry", "TEntry", "TCombobox", "Spinbox", "TSpinbox", "Text")
        }
        for script in first.values():
            self.assertTrue(script)
            self.assertEqual(script.count("_thai_layout_ctrl_key"), 1)
        app.install_thai_layout_clipboard_bindings(self.root)
        second = {c: self.root.bind_class(c, "<Control-KeyPress>") for c in first}
        self.assertEqual(first, second)
        self.assertTrue(self.root._thai_layout_clipboard_installed)

    def test_main_window_installs_it(self):
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(
            app, "APP_DIR", tmp
        ), mock.patch.object(app, "messagebox"), mock.patch.object(
            app, "install_thai_layout_clipboard_bindings"
        ) as inst:
            root = tk.Tk()
            try:
                app.DatabaseConnectorGUI(root)
            finally:
                root.destroy()
        inst.assert_called_once()

    def test_handler_maps_keycodes_to_virtual_events(self):
        class Ev:
            def __init__(self, w, kc, ks="Thai_sarau", state=0):
                self.widget, self.keycode, self.keysym, self.state = w, kc, ks, state

        expected = {
            67: "<<Copy>>",
            88: "<<Cut>>",
            86: "<<Paste>>",
            65: "<<SelectAll>>",
            90: "<<Undo>>",
            89: "<<Redo>>",
        }
        for kc, virtual in expected.items():
            widget = mock.Mock()
            self.assertEqual(app._thai_layout_ctrl_key(Ev(widget, kc)), "break")
            widget.event_generate.assert_called_once_with(virtual, when="now")
        widget = mock.Mock()
        self.assertIsNone(app._thai_layout_ctrl_key(Ev(widget, 70)))
        self.assertIsNone(app._thai_layout_ctrl_key(Ev(widget, 86, "v")))
        self.assertIsNone(app._thai_layout_ctrl_key(Ev(widget, 86, "V")))
        widget.event_generate.assert_not_called()


# ---------------------------------------------------------------------------
# T21: Ctrl+Alt / AltGr must not trigger a shortcut.
# The app handler ignores any event whose state has the Alt bit.
# ---------------------------------------------------------------------------
_added_layouts = []  # HKLs that were not loaded before the tests asked for them


def _activate_layout(lang_id):
    """Make ``lang_id`` the calling thread's keyboard layout (Windows only).

    Tk derives the keysym from the keycode with the thread's ACTIVE layout; the ``keysym=``
    argument of event_generate has no effect. Returns the previous HKL, or 0 when nothing was
    changed (off-Windows, already active, or the layout could not be loaded).
    """
    if sys.platform != "win32":
        return 0
    try:
        import ctypes

        user32 = ctypes.windll.user32
        user32.GetKeyboardLayout.restype = ctypes.c_void_p
        user32.LoadKeyboardLayoutW.restype = ctypes.c_void_p
        user32.ActivateKeyboardLayout.argtypes = [ctypes.c_void_p, ctypes.c_uint]
        user32.ActivateKeyboardLayout.restype = ctypes.c_void_p
        previous = user32.GetKeyboardLayout(0) or 0
        if previous & 0xFFFF == lang_id:
            return 0
        loaded = (ctypes.c_void_p * 64)()
        count = user32.GetKeyboardLayoutList(len(loaded), loaded)
        target = user32.LoadKeyboardLayoutW(f"{lang_id:08X}", 1)
        if not target:
            return 0
        if target not in loaded[:count]:
            _added_layouts.append(target)
        user32.ActivateKeyboardLayout(target, 0)
        return previous
    except (AttributeError, OSError):
        return 0


def _restore_layout(hkl):
    """Re-activate the HKL returned by ``_activate_layout`` (no-op for 0)."""
    if not hkl or sys.platform != "win32":
        return
    import ctypes

    user32 = ctypes.windll.user32
    user32.ActivateKeyboardLayout.argtypes = [ctypes.c_void_p, ctypes.c_uint]
    user32.ActivateKeyboardLayout(hkl, 0)
    user32.UnloadKeyboardLayout.argtypes = [ctypes.c_void_p]
    while _added_layouts:
        user32.UnloadKeyboardLayout(_added_layouts.pop())


def dispatch_alt(widget, keycode):
    """Ctrl+Alt press whose keysym is NOT the Latin letter.

    With keycode only, Tk derives the keysym from the ACTIVE layout (en-US -> 'v'), and Tk's own
    <Control-v> class binding then pastes even with Alt held. A non-Latin keysym (Thai layout)
    or a non-letter fallback keeps the check layout-independent (same as the Robot keyword).
    """
    last = None
    previous = _activate_layout(0x041E)
    try:
        for keysym in ("Thai_oang", "exclam", "plus", "1"):
            try:
                return dispatch(widget, keycode, keysym=keysym, state=ALT_STATE | 0x4)
            except unittest.SkipTest as exc:
                last = exc
    finally:
        _restore_layout(previous)
    raise last


class CtrlAltTests(_MainWindowBase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        # credential fields are unmapped until "Details" is opened
        if not cls.gui.creds_expanded:
            cls.gui.creds_toggle_btn.invoke()
        cls.root.update()

    def test_entry_ctrl_alt_v_is_ignored(self):
        w = self.gui.db_user
        w.delete(0, tk.END)
        self.set_clip("XYZ")
        self.assertIsNone(dispatch_alt(w, KC_V))
        self.assertEqual(w.get(), "")

    def test_text_ctrl_alt_v_is_ignored(self):
        t = self.gui.sql_context
        t.delete("1.0", tk.END)
        self.set_clip("XYZ")
        self.assertIsNone(dispatch_alt(t, KC_V))
        self.assertEqual(text_of(t), "")


if __name__ == "__main__":
    unittest.main()
