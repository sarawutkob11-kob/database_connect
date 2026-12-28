"""D3 characterization (AC-37): the search boxes of Load Excel and Reset Parameter.

Both dialogs carry the same debounce / search code; D3 makes one helper of it. The
same cases run on both. Timers are a fake clock, so nothing depends on speed: a
burst of typing must leave one timer of 150 ms and filter once when it fires.

The clock takes every numeric `after()` in the program, whatever widget it is called
on. Values, ticks and SQL: test_x4_x5_value_dialogs_characterization.py, whose
off-screen dialog helpers are used here.
"""

import os
import sys
import tkinter as tk
import unittest
from tkinter import ttk
from unittest import mock

TESTS_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, TESTS_DIR)
sys.path.insert(0, os.path.dirname(TESTS_DIR))

import test_x4_x5_value_dialogs_characterization as x45  # noqa: E402  (module only)

DELAY_MS = 150
ACC = ["AB1", "AB2", "AC1", "XB1"]
BRANCH = ["B10", "B20"]
SQL = "SELECT * FROM t WHERE acc IN ('AB1', 'AB2', 'AC1', 'XB1') AND branch IN ('B10', 'B20')"


class FakeClock:
    """Stands in for Misc.after / after_cancel; "idle" callbacks stay real."""

    def __init__(self, test: unittest.TestCase) -> None:
        self.timers = {}
        self.count = 0
        real_after, real_cancel = tk.Misc.after, tk.Misc.after_cancel

        def after(widget, ms, func=None, *args):
            if func is None or not isinstance(ms, int):
                return real_after(widget, ms, func, *args)
            self.count += 1
            name = f"fake#{self.count}"
            self.timers[name] = (ms, lambda: func(*args))
            return name

        def after_cancel(widget, name):
            if str(name).startswith("fake#"):
                self.timers.pop(name, None)
            else:
                real_cancel(widget, name)

        for name, function in (("after", after), ("after_cancel", after_cancel)):
            patcher = mock.patch.object(tk.Misc, name, function)
            patcher.start()
            test.addCleanup(patcher.stop)

    def delays(self) -> list:
        return [ms for ms, _run in self.timers.values()]

    def fire(self) -> None:
        """Run what is waiting now, once."""
        for name in list(self.timers):
            if name in self.timers:
                self.timers.pop(name)[1]()


class SearchCases:
    """The same cases for both dialogs; `open_dialog` is the difference."""

    def setUp(self):
        super().setUp()
        self.open_dialog()
        self.root.update()
        self.clock = FakeClock(self)

    # ---- the three panels
    def panel(self, name: str):
        columns, selected = self.listboxes()
        return {
            "columns": columns.master,
            "values": self.values_panel(),
            "selected": selected.master.master,
        }[name]

    def entry(self, name: str) -> ttk.Entry:
        (entry,) = [w for w in x45.walk(self.panel(name)) if isinstance(w, ttk.Entry)]
        return entry

    def shown(self, name: str) -> list:
        self.root.update()
        if name == "values":
            rows = [
                w
                for w in x45.walk(self.values_panel())
                if isinstance(w, (tk.Checkbutton, tk.Label))
                and w.winfo_ismapped()
                and w.cget("text") != "🔍"
            ]
            rows.sort(key=lambda w: w.winfo_rooty())
            return [w.cget("text") for w in rows]
        box = self.listboxes()[0 if name == "columns" else 1]
        return [str(text).split("   (")[0].upper() for text in box.get(0, "end")]

    def type(self, name: str, text: str) -> None:
        for letter in text:
            self.entry(name).insert("end", letter)

    # ---- cases
    def test_ac37_opened_lists(self):
        self.assertEqual(self.shown("columns"), ["ACC", "BRANCH"])
        self.assertEqual(self.shown("values"), ACC)
        self.assertEqual(self.shown("selected"), [])

    def test_ac37_fast_typing_filters_once_after_the_delay(self):
        self.press(x45.SELECT_ALL)
        for name, text, before, after in (
            ("values", " ab ", ACC, ["AB1", "AB2"]),
            ("selected", "b1", ACC, ["AB1", "XB1"]),
            ("columns", "ran", ["ACC", "BRANCH"], ["BRANCH"]),
        ):
            with self.subTest(panel=name):
                self.assertEqual(self.clock.delays(), [])
                self.type(name, text)
                self.assertEqual(self.clock.delays(), [DELAY_MS])
                self.assertEqual(self.shown(name), before)  # nothing yet
                self.clock.fire()
                self.assertEqual(self.shown(name), after)
                self.assertEqual(self.clock.delays(), [])

    def test_ac37_the_last_text_counts(self):
        self.type("values", "zzz")
        self.entry("values").delete(0, "end")
        self.type("values", "ac")
        self.clock.fire()
        self.assertEqual(self.shown("values"), ["AC1"])

    def test_ac37_each_box_has_its_own_timer_and_list(self):
        self.press(x45.SELECT_ALL)
        self.type("values", "ab")
        self.type("selected", "xb")
        self.type("columns", "acc")
        self.assertEqual(self.clock.delays(), [DELAY_MS] * 3)
        self.clock.fire()
        self.assertEqual(self.shown("values"), ["AB1", "AB2"])
        self.assertEqual(self.shown("selected"), ["XB1"])
        self.assertEqual(self.shown("columns"), ["ACC"])

    def test_ac37_no_match(self):
        self.press(x45.SELECT_ALL)
        for name, expected in (
            ("values", [x45.NO_MATCH]),
            ("selected", [x45.NO_MATCH.upper()]),
            ("columns", []),
        ):
            with self.subTest(panel=name):
                self.type(name, "zzz")
                self.clock.fire()
                self.assertEqual(self.shown(name), expected)

    def test_ac37_clear_button_shows_everything_again(self):
        self.press(x45.SELECT_ALL)
        for name, everything in (
            ("values", ACC),
            ("selected", ACC),
            ("columns", ["ACC", "BRANCH"]),
        ):
            with self.subTest(panel=name):
                self.type(name, "zzz")
                self.clock.fire()
                (clear,) = [w for w in x45.walk(self.panel(name)) if x45_text(w) == "✕"]
                clear.invoke()
                self.assertEqual(self.entry(name).get(), "")
                self.assertEqual(self.clock.delays(), [DELAY_MS])
                self.clock.fire()
                self.assertEqual(self.shown(name), everything)
                self.assertTrue(self.entry(name).bind("<Escape>"))

    def test_ac37_another_column_ends_the_waiting_value_search(self):
        columns = self.listboxes()[0]
        self.type("values", "ab")
        columns.selection_clear(0, "end")
        columns.selection_set(1)
        columns.event_generate("<<ListboxSelect>>")
        self.assertEqual(self.entry("values").get(), "")
        self.assertEqual(self.shown("values"), BRANCH)
        self.assertEqual(self.clock.delays(), [])

    def test_ac37_closing_leaves_no_timer(self):
        for name in ("columns", "values", "selected"):
            self.type(name, "a")
        self.assertEqual(len(self.clock.delays()), 3)
        self.press(x45.CANCEL)
        self.assertFalse(self.is_open())
        self.assertEqual(self.clock.delays(), [])


def x45_text(widget) -> str:
    try:
        return str(widget.cget("text"))
    except tk.TclError:
        return ""


class LoadExcelSearchTests(SearchCases, x45.DialogTestCase):
    def open_dialog(self) -> None:
        self.open_excel({"ACC": ACC, "BRANCH": BRANCH}, SQL)


class ResetDetectedSearchTests(SearchCases, x45.DialogTestCase):
    """Values typed into the SQL."""

    def open_dialog(self) -> None:
        self.set_sql(SQL)
        self.open_reset()


class ResetTrackedSearchTests(SearchCases, x45.DialogTestCase):
    """Values that came from Load Excel."""

    def open_dialog(self) -> None:
        values = {
            name: (f"{{{name}}}", x45.one_line(items))
            for name, items in (("ACC", ACC), ("BRANCH", BRANCH))
        }
        self.gui.sql_template = "SELECT * FROM t WHERE acc IN ({ACC}) AND branch IN ({BRANCH})"
        self.gui._excel_parameter_values = values
        rendered = x45.render(self.gui.sql_template, values)
        self.gui._excel_parameterized_sql = rendered
        self.set_sql(rendered)
        self.open_reset()


if __name__ == "__main__":
    unittest.main()
