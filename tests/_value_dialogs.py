"""Drive the real Load Excel / Reset Parameter dialogs as a user does.

Only what the user sees is used: the list boxes, the check boxes (by their text),
the buttons (by their text) and the SQL preview. Nothing depends on the names or
the layout of the code behind them.

Real Tk with a withdrawn root; the dialog is off screen and transparent. The
caller's `gui` only needs what the dialog reads (sql_context, the Excel state).
"""

import os
import tempfile
import time
import tkinter as tk
import unittest
from tkinter import ttk
from typing import Any, Optional
from unittest import mock

import database_connect_gui as app
import test_x4_x5_value_dialogs_characterization as x45  # module only: no re-run

_SUFFIX = "   ("  # "acc_no   (1/2)" in the Reset dialog's column list


class ValueDialogs:
    """One hidden root per test; `open_reset` / `open_load_excel` return a Dialog."""

    def __init__(self, test: unittest.TestCase) -> None:
        try:
            self.root = tk.Tk()
        except tk.TclError as error:  # pragma: no cover - no display
            raise unittest.SkipTest(f"no display: {error}")
        self.closed = False
        test.addCleanup(self._destroy)
        self.root.withdraw()
        self.test = test

    @classmethod
    def of(cls, test: unittest.TestCase) -> "ValueDialogs":
        """The test's screen (one root only: Tk variables bind to the first one)."""
        screen = getattr(test, "_value_dialogs", None)
        if screen is None or screen.test is not test or screen.closed:
            screen = test._value_dialogs = cls(test)
        return screen

    def _destroy(self) -> None:
        self.closed = True
        for timer in self.root.tk.splitlist(self.root.tk.call("after", "info")):
            self.root.tk.call("after", "cancel", timer)
        self.root.destroy()

    def open_reset(self, gui: Any, **options: Any) -> Optional["Dialog"]:
        """None when the app refused to open a window (nothing to reset)."""
        gui.root = self.root
        return self._open(lambda: gui.show_reset_parameter_dialog(**options))

    def open_load_excel(self, gui: Any, workbook: Any) -> "Dialog":
        """`workbook`: a path, or {header: [cells]} written to a temporary file."""
        gui.root = self.root
        if isinstance(workbook, dict):
            folder = tempfile.TemporaryDirectory()
            self.test.addCleanup(folder.cleanup)
            path = os.path.join(folder.name, "book.xlsx")
            _write_book(path, workbook)
        else:
            path = workbook
        with mock.patch.object(app.filedialog, "askopenfilename", return_value=path):
            dialog = self._open(gui.load_excel_template_dialog)
        self.test.assertIsNotNone(dialog, "Load Excel did not open")
        return dialog

    def _open(self, call) -> Optional["Dialog"]:
        buttons: dict = {}

        def ui_button(parent, text, command, **_options):
            button = tk.Button(parent, text=text, command=command)
            buttons[text] = button
            return button, button

        def ui_round_frame(parent, **_options):
            frame = tk.Frame(parent)
            return frame, frame

        # a real message box would stop the run: replace it unless the caller did
        if not isinstance(app.messagebox, mock.NonCallableMock):
            patcher = mock.patch.object(app, "messagebox")
            patcher.start()
            self.test.addCleanup(patcher.stop)
        before = set(self.root.winfo_children())
        with mock.patch.object(app, "ui_button", ui_button), mock.patch.object(
            app, "ui_round_frame", ui_round_frame
        ), mock.patch.object(app.tk, "Toplevel", x45.OffScreenToplevel):
            call()
        opened = [
            w
            for w in self.root.winfo_children()
            if w not in before and isinstance(w, x45.OffScreenToplevel)
        ]
        if not opened:
            return None
        (window,) = opened
        self.root.update()
        return Dialog(self, window, buttons)


def _write_book(path: str, columns: dict) -> None:
    book = x45.openpyxl.Workbook()
    for number, (header, cells) in enumerate(columns.items(), 1):
        for row, value in enumerate([header] + list(cells), 1):
            book.active.cell(row=row, column=number).value = value
    book.save(path)


class Dialog:
    def __init__(self, screen: ValueDialogs, window: tk.Toplevel, buttons: dict) -> None:
        self.screen, self.window, self.buttons = screen, window, buttons
        self.test, self.root = screen.test, screen.root

    @property
    def is_open(self) -> bool:
        return bool(self.window.winfo_exists())

    def press(self, text: str) -> None:
        self.buttons[text].invoke()
        self.root.update()

    def _widgets(self, kind) -> list:
        return [w for w in x45.walk(self.window) if isinstance(w, kind)]

    def labels(self) -> list:
        return [str(w.cget("text")) for w in x45.walk(self.window) if isinstance(w, tk.Label)]

    # ---- panel 1 / 3
    def column_rows(self) -> list:
        return [str(row) for row in self._widgets(tk.Listbox)[0].get(0, "end")]

    def columns(self) -> list:
        return [row.split(_SUFFIX)[0] for row in self.column_rows()]

    def pick(self, column: str) -> None:
        box = self._widgets(tk.Listbox)[0]
        box.selection_clear(0, "end")
        box.selection_set(self.columns().index(column))
        box.winfo_id()
        box.event_generate("<<ListboxSelect>>")
        self.root.update()

    def selected(self) -> list:
        return [str(value) for value in self._widgets(tk.Listbox)[1].get(0, "end")]

    # ---- panel 2
    def _values_panel(self):
        return self.buttons[x45.SELECT_ALL].master.master

    def _rows(self) -> list:
        return [
            w
            for w in x45.walk(self._values_panel())
            if isinstance(w, tk.Checkbutton) and w.winfo_manager()
        ]

    def values(self) -> list:
        """Check boxes of the picked column that are on screen (short lists only)."""
        return [str(w.cget("text")) for w in self._rows()]

    def tick(self, *values: str) -> None:
        for value in values:
            row = next((w for w in self._rows() if w.cget("text") == value), None)
            if row is None:
                self._search(value)
                row = next((w for w in self._rows() if w.cget("text") == value), None)
            self.test.assertIsNotNone(row, f"value {value!r} cannot be reached")
            row.invoke()
            self.root.update()

    def _search(self, text: str) -> None:
        (entry,) = [w for w in x45.walk(self._values_panel()) if isinstance(w, ttk.Entry)]
        entry.delete(0, "end")
        entry.insert(0, text)
        until = time.monotonic() + 0.25  # filtered 150 ms after typing
        while time.monotonic() < until:
            self.root.update()
            time.sleep(0.01)

    def tick_all(self) -> None:
        self.press(x45.SELECT_ALL)

    # ---- Load Excel: "which parameter gets the values"
    def _parameter_box(self) -> ttk.Combobox:
        (box,) = [
            w for w in self._widgets(ttk.Combobox) if x45.AUTO_WHERE in w.cget("values")
        ]
        return box

    def parameter(self) -> str:
        return self._parameter_box().get()

    def parameters(self) -> list:
        return list(self._parameter_box().cget("values"))

    def set_parameter(self, text: str) -> None:
        box = self._parameter_box()
        self.test.assertIn(text, box.cget("values"))
        box.set(text)
        box.winfo_id()
        box.event_generate("<<ComboboxSelected>>")
        self.root.update()

    # ---- SQL preview
    def preview(self) -> str:
        (text,) = self._widgets(tk.Text)
        return text.get("1.0", "end-1c")
