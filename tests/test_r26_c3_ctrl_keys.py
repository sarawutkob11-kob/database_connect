"""R26 T20/T21: module-level Ctrl+key handler ``handle_ctrl_key`` (kinds entry/text/search).

Calls ``handle_ctrl_key`` directly with
real Tk widgets and fake events (keycode + EN/Thai keysym, state=0). Dispatch via
real bindings is covered by test_r26_ctrl_key_characterization.py.
"""

import ast
import os
import sys
import tkinter as tk
import unittest
from unittest import mock
from tkinter import ttk

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import database_connect_gui as app  # noqa: E402
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _fake_clipboard  # noqa: E402
from _live_window import LiveWindow  # noqa: E402
from _value_dialogs import ValueDialogs  # noqa: E402

KC_A, KC_C, KC_V, KC_X, KC_Y, KC_Z = 65, 67, 86, 88, 89, 90
EN = "c"
THAI = "Thai_sarakaa"
SRC = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), app.__file__)


def _entry(event, clipboard):
    return app.handle_ctrl_key(event, "entry", clipboard)


class FakeEvent:
    def __init__(self, widget, keycode, keysym=EN, state=0):
        self.widget = widget
        self.keycode = keycode
        self.keysym = keysym
        self.state = state


class _TkCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:
            cls.root = tk.Tk()
        except tk.TclError as exc:
            raise unittest.SkipTest(f"Tk unavailable: {exc}")
        _fake_clipboard.install(cls.root)
        cls.root.withdraw()

    @classmethod
    def tearDownClass(cls):
        cls.root.destroy()

    def setUp(self):
        self.root.clipboard_clear()
        self.root.clipboard_append("CLIP")


class EntryHandlerTests(_TkCase):
    def make(self, text="hello"):
        w = tk.Entry(self.root)
        w.insert(0, text)
        return w

    def test_copy_cut_paste_select_all_both_keysyms(self):
        for keysym in (EN, THAI):
            with self.subTest(keysym=keysym):
                w = self.make()
                w.select_range(0, 2)
                self.assertEqual(_entry(FakeEvent(w, KC_C, keysym), self.root), "break")
                self.assertEqual(self.root.clipboard_get(), "he")
                self.assertEqual(w.get(), "hello")
                self.assertEqual(_entry(FakeEvent(w, KC_X, keysym), self.root), "break")
                self.assertEqual(w.get(), "llo")
                self.assertEqual(_entry(FakeEvent(w, KC_V, keysym), self.root), "break")
                self.assertIn("he", w.get())
                self.assertEqual(_entry(FakeEvent(w, KC_A, keysym), self.root), "break")
                self.assertEqual(w.index(tk.INSERT), len(w.get()))
                self.assertTrue(w.selection_present())

    def test_paste_replaces_selection_without_strip(self):
        w = self.make("abcdef")
        w.select_range(1, 3)
        w.icursor(1)
        self.root.clipboard_clear()
        self.root.clipboard_append("  X  ")
        _entry(FakeEvent(w, KC_V), self.root)
        self.assertEqual(w.get(), "a  X  def")

    def test_undo_redo_and_other_keys_return_none(self):
        w = self.make()
        for kc in (KC_Z, KC_Y, 70):
            self.assertIsNone(_entry(FakeEvent(w, kc), self.root))

    def test_exception_is_swallowed_and_still_breaks(self):
        class Boom:
            def selection_get(self):
                raise RuntimeError("x")

            def delete(self, *a):
                raise RuntimeError("x")

            def insert(self, *a):
                raise RuntimeError("x")

            def select_range(self, *a):
                raise RuntimeError("x")

        for kc in (KC_C, KC_X, KC_V, KC_A):
            ev = FakeEvent(Boom(), kc)
            self.assertEqual(_entry(ev, self.root), "break")

    def test_clipboard_owner_is_the_argument(self):
        calls = []

        class Owner:
            def clipboard_clear(self):
                calls.append("clear")

            def clipboard_append(self, s):
                calls.append(("append", s))

        w = self.make()
        w.select_range(0, 5)
        _entry(FakeEvent(w, KC_C), Owner())
        self.assertEqual(calls, ["clear", ("append", "hello")])


class TextHandlerTests(_TkCase):
    def make(self, text="hello"):
        w = tk.Text(self.root, undo=True)
        w.insert("1.0", text)
        return w

    def call(self, w, kc, keysym=EN, raw=None, results=None):
        return app.handle_ctrl_key(FakeEvent(w, kc, keysym), "text", self.root, raw, results)

    def test_copy_cut_paste_both_keysyms(self):
        for keysym in (EN, THAI):
            with self.subTest(keysym=keysym):
                w = self.make()
                w.tag_add(tk.SEL, "1.0", "1.2")
                self.assertEqual(self.call(w, KC_C, keysym), "break")
                self.assertEqual(self.root.clipboard_get(), "he")
                self.assertEqual(self.call(w, KC_X, keysym), "break")
                self.assertEqual(w.get("1.0", "end-1c"), "llo")
                self.assertEqual(self.call(w, KC_V, keysym), "break")
                self.assertIn("he", w.get("1.0", "end-1c"))

    def test_select_all_does_not_move_cursor(self):
        w = self.make("abc")
        w.mark_set(tk.INSERT, "1.1")
        self.assertEqual(self.call(w, KC_A), "break")
        self.assertEqual(w.index(tk.INSERT), "1.1")
        self.assertEqual(w.tag_ranges(tk.SEL)[0].string, "1.0")

    def test_undo_redo(self):
        w = self.make("")
        w.edit_separator()
        w.insert("end", "abc")
        w.edit_separator()
        self.assertEqual(self.call(w, KC_Z), "break")
        self.assertEqual(w.get("1.0", "end-1c"), "")
        self.assertEqual(self.call(w, KC_Y), "break")
        self.assertEqual(w.get("1.0", "end-1c"), "abc")

    def test_other_key_returns_none(self):
        self.assertIsNone(self.call(self.make(), 70))

    def test_execution_logs_paste_uses_raw_insert(self):
        w = self.make("")
        got = []
        self.assertEqual(
            self.call(w, KC_V, raw=lambda idx, txt: got.append((idx, txt)), results=w), "break"
        )
        self.assertEqual(got, [(tk.INSERT, "CLIP")])
        self.assertEqual(w.get("1.0", "end-1c"), "")

    def test_paste_into_other_widget_ignores_raw_insert(self):
        w, other = self.make(""), self.make("")
        got = []
        self.call(w, KC_V, raw=lambda idx, txt: got.append(txt), results=other)
        self.assertEqual(got, [])
        self.assertEqual(w.get("1.0", "end-1c"), "CLIP")

    def test_paste_without_raw_insert_uses_widget_insert(self):
        w = self.make("")
        self.call(w, KC_V, raw=None, results=w)
        self.assertEqual(w.get("1.0", "end-1c"), "CLIP")

    def test_exception_is_swallowed_and_still_breaks(self):
        w = tk.Text(self.root, undo=False)  # edit_undo raises TclError (nothing to undo)
        for kc in (KC_Z, KC_Y, KC_C, KC_X, KC_A):
            self.assertEqual(self.call(w, kc), "break")


class SearchHandlerTests(_TkCase):
    def make(self, text="hello world"):
        w = ttk.Entry(self.root)
        w.insert(0, text)
        return w

    def call(self, w, kc, keysym=EN, owner=None):
        return app.handle_ctrl_key(FakeEvent(w, kc, keysym), "search", owner or self.root)

    def test_copy_cut_both_keysyms(self):
        for keysym in (EN, THAI):
            with self.subTest(keysym=keysym):
                w = self.make()
                w.select_range(0, 5)
                self.assertEqual(self.call(w, KC_C, keysym), "break")
                self.assertEqual(self.root.clipboard_get(), "hello")
                self.assertEqual(self.call(w, KC_X, keysym), "break")
                self.assertEqual(w.get(), " world")

    def test_paste_strips_whitespace_and_replaces_selection(self):
        w = self.make("abcdef")
        w.select_range(1, 3)
        w.icursor(1)
        self.root.clipboard_clear()
        self.root.clipboard_append("  \n X Y \t")
        self.assertEqual(self.call(w, KC_V), "break")
        self.assertEqual(w.get(), "aX Ydef")

    def test_select_all_moves_cursor_to_end(self):
        w = self.make()
        w.icursor(0)
        self.assertEqual(self.call(w, KC_A), "break")
        self.assertEqual(w.index(tk.INSERT), len(w.get()))

    def test_undo_redo_and_other_keys_return_none(self):
        w = self.make()
        for kc in (KC_Z, KC_Y, 70):
            self.assertIsNone(self.call(w, kc))

    def test_only_tclerror_is_caught(self):
        class Bad:
            def delete(self, *a):
                raise RuntimeError("not a TclError")

        with self.assertRaises(RuntimeError):
            app.handle_ctrl_key(FakeEvent(Bad(), KC_V), "search", self.root)

    def test_clipboard_owner_is_the_argument(self):
        calls = []

        class Owner:
            def clipboard_clear(self):
                calls.append("clear")

            def clipboard_append(self, s):
                calls.append(("append", s))

        w = self.make()
        w.select_range(0, 5)
        self.call(w, KC_C, owner=Owner())
        self.assertEqual(calls, ["clear", ("append", "hello")])


class BindingShapeTests(unittest.TestCase):
    def test_no_closure_handlers_left_and_thai_name_kept(self):
        with open(SRC, encoding="utf-8") as fh:
            tree = ast.parse(fh.read())
        top = {n.name for n in tree.body if isinstance(n, ast.FunctionDef)}
        self.assertTrue({"handle_ctrl_key", "_ctrl_alt_held", "_thai_layout_ctrl_key"} <= top)
        old = {"_entry_ctrl_key", "_text_ctrl_key", "_search_ctrl_key", "search_ctrl_key"}
        self.assertFalse(old & top)
        for node in ast.walk(tree):
            if isinstance(node, ast.FunctionDef):
                self.assertNotIn(node.name, old)

    def test_no_functools_partial_for_ctrl_handlers(self):
        with open(SRC, encoding="utf-8") as fh:
            src = fh.read()
        self.assertNotIn("partial(handle_ctrl_key", src)


class LateBindingTests(unittest.TestCase):
    """Bindings must read self.root / raw insert / results_text at event time."""

    def _ctrl_key(self, widget):
        """Send Ctrl+key to the widget; the arguments handle_ctrl_key received."""
        with mock.patch.object(app, "handle_ctrl_key", return_value="break") as handler:
            widget.focus_force()
            widget.update()
            widget.event_generate("<Control-KeyPress>", keycode=KC_A, when="now")
        handler.assert_called_once()
        return handler.call_args.args[1:]

    def _window(self):
        live = LiveWindow(self, mapped=True)
        live.gui.creds_toggle_btn.invoke()  # the connection entries are in the drawer
        swapped = tk.Toplevel(live.root)  # as Edit Job does with self.root
        swapped.withdraw()
        return live, swapped

    def test_entry_binding_reads_self_root_inside_lambda(self):
        live, swapped = self._window()
        live.gui.root = swapped
        for name in ("db_user", "db_password", "db_host", "db_port", "db_name"):
            with self.subTest(entry=name):
                self.assertEqual(self._ctrl_key(getattr(live.gui, name)), ("entry", swapped))

    def test_text_binding_resolves_attributes_inside_closure(self):
        live, swapped = self._window()
        gui = live.gui
        gui.root = swapped
        raw, pane = mock.Mock(name="raw_insert"), mock.Mock(name="results_text")
        with mock.patch.object(gui, "_results_text_raw_insert", raw), mock.patch.object(
            gui, "results_text", pane
        ):
            self.assertEqual(self._ctrl_key(gui.sql_context), ("text", swapped, raw, pane))

    def test_search_binding_uses_dialog_in_lambda(self):
        stub = app.DatabaseConnectorGUI.__new__(app.DatabaseConnectorGUI)
        stub.sql_context = mock.Mock()
        stub.sql_context.get.return_value = "SELECT * FROM t"
        stub.sql_template = None
        stub._excel_parameter_values = {}
        stub._excel_parameterized_sql = None
        stub.debug_mode = mock.Mock(get=lambda: False)
        dialog = ValueDialogs.of(self).open_load_excel(stub, {"a": ["1"]})
        entries = [w for w in _walk(dialog.window) if isinstance(w, ttk.Entry)]
        entries = [w for w in entries if not isinstance(w, ttk.Combobox)]
        self.assertEqual(len(entries), 3)
        for entry in entries:
            self.assertEqual(self._ctrl_key(entry), ("search", dialog.window))


def _walk(widget):
    for child in widget.winfo_children():
        yield child
        yield from _walk(child)


class CtrlAltTests(_TkCase):
    """Alt/AltGr held: handler returns None and touches neither widget nor clipboard."""

    ALT = app._WIN_ALT_STATE_MASK | 0x4

    def test_all_kinds_ignore_alt_for_every_key(self):
        class Probe:
            def __getattr__(self, name):
                raise AssertionError(f"touched {name}")

        for kind in ("entry", "text", "search"):
            for kc in (KC_A, KC_C, KC_V, KC_X, KC_Y, KC_Z):
                with self.subTest(kind=kind, kc=kc):
                    ev = FakeEvent(Probe(), kc, state=self.ALT)
                    self.assertIsNone(app.handle_ctrl_key(ev, kind, Probe(), Probe(), Probe()))
        self.assertEqual(self.root.clipboard_get(), "CLIP")

    def test_plain_ctrl_state_is_still_handled(self):
        w = tk.Entry(self.root)
        w.insert(0, "x")
        ev = FakeEvent(w, KC_A, state=0x4)
        self.assertEqual(app.handle_ctrl_key(ev, "entry", self.root), "break")

    def test_ctrl_alt_held_helper(self):
        self.assertTrue(app._ctrl_alt_held(FakeEvent(None, KC_C, state=self.ALT)))
        self.assertFalse(app._ctrl_alt_held(FakeEvent(None, KC_C, state=0x4)))
        self.assertFalse(app._ctrl_alt_held(FakeEvent(None, KC_C, state="x")))


class SearchQuirkFixTests(_TkCase):
    def make(self, text="hello"):
        w = ttk.Entry(self.root)
        w.insert(0, text)
        return w

    def test_copy_cut_without_selection_keep_clipboard(self):
        for kc in (KC_C, KC_X):
            w = self.make()
            self.assertEqual(app.handle_ctrl_key(FakeEvent(w, kc), "search", self.root), "break")
            self.assertEqual(self.root.clipboard_get(), "CLIP")
            self.assertEqual(w.get(), "hello")

    def test_paste_with_empty_clipboard_keeps_selection(self):
        w = self.make()
        w.select_range(0, 5)
        self.root.clipboard_clear()
        self.assertEqual(app.handle_ctrl_key(FakeEvent(w, KC_V), "search", self.root), "break")
        self.assertEqual(w.get(), "hello")


class NoKeycodeLiteralsTests(unittest.TestCase):
    NAMES = {
        "handle_ctrl_key",
        "_ctrl_key_entry",
        "_ctrl_key_text",
        "_ctrl_key_search",
        "_thai_layout_ctrl_key",
    }

    def test_no_raw_keycodes_in_handlers(self):
        with open(SRC, encoding="utf-8") as fh:
            tree = ast.parse(fh.read())
        found = set()
        for node in tree.body:
            if isinstance(node, ast.FunctionDef) and node.name in self.NAMES:
                found.add(node.name)
                for sub in ast.walk(node):
                    if isinstance(sub, ast.Constant) and sub.value in (65, 67, 86, 88, 89, 90):
                        self.fail(f"literal {sub.value} in {node.name}")
        self.assertEqual(found, self.NAMES)

    def test_key_constants(self):
        self.assertEqual(
            [app.KEY_A, app.KEY_C, app.KEY_V, app.KEY_X, app.KEY_Y, app.KEY_Z],
            [65, 67, 86, 88, 89, 90],
        )


if __name__ == "__main__":
    unittest.main()
