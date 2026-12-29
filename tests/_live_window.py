"""The real main window for tests of what __init__ sets up (polls, wrappers, wiring).

Built on test_d1's hidden window on a temporary APP_DIR. Timers are a fake clock:
nothing runs until a test asks for it, so no test depends on speed. Only the
window, its widgets and methods of the class are used, never a function defined
inside __init__.
"""

import os
import sys
import tkinter as tk
import unittest
from typing import Any, List, Optional
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import database_connect_gui as app  # noqa: E402
import test_d1_main_window_characterization as d1  # noqa: E402  (module only: no re-run)


class FakeClock:
    """Stands in for Misc.after / after_cancel; "idle" callbacks stay real."""

    def __init__(self, test: unittest.TestCase) -> None:
        self.timers: dict = {}  # name -> (widget, ms, run)
        self.count = 0
        real_after, real_cancel = tk.Misc.after, tk.Misc.after_cancel

        def after(widget, ms, func=None, *args):
            if func is None or not isinstance(ms, int):
                return real_after(widget, ms, func, *args)
            self.count += 1
            name = f"fake#{self.count}"
            self.timers[name] = (widget, ms, lambda: func(*args))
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

    def names(self, ms: int) -> List[str]:
        return [name for name, timer in self.timers.items() if timer[1] == ms]

    def run(self, name: str) -> list:
        """Fire one timer; returns [(widget, ms), ...] of the timers it started."""
        _widget, _ms, func = self.timers.pop(name)
        before = set(self.timers)
        func()
        return [self.timers[n][:2] for n in self.timers if n not in before]

    def tick(self) -> None:
        """Fire everything that is waiting now, once."""
        for name in list(self.timers):
            if name in self.timers:
                self.timers.pop(name)[2]()


class LiveWindow:
    def __init__(
        self,
        test: unittest.TestCase,
        files: Optional[dict] = None,
        mapped: bool = False,
    ) -> None:
        self.clock = FakeClock(test)
        self.window = d1.MainWindow(test, files)
        self.gui, self.root = self.window.gui, self.window.root
        if mapped:  # really on screen for winfo_ismapped, but never seen or activated
            self.root.wm_overrideredirect(True)
            self.root.wm_attributes("-alpha", 0.0)
            self.root.wm_geometry("1400x900+20000+20000")
            self.root.deiconify()
        self.root.update()

    def tick(self) -> None:
        self.root.update()
        self.clock.tick()
        self.root.update()

    def texts(self, under: Any = None) -> List[str]:
        return [d1.option(w, "text") for w in d1.walk(under or self.root)]

    def set_field(self, name: str, value: str) -> None:
        widget = getattr(self.gui, name)
        if hasattr(widget, "set") and not isinstance(widget, tk.Scale):
            widget.set(value)
        else:
            widget.delete(0, "end")
            widget.insert(0, value)


class TargetPoll:
    """The poll that keeps the two header lines under the profile picker up to date.

    Create before the window: it watches the calls of _update_target_summary.
    """

    def __init__(self, test: unittest.TestCase, **options: Any) -> None:
        options.setdefault("side_effect", app.DatabaseConnectorGUI._update_target_summary)
        patcher = mock.patch.object(
            app.DatabaseConnectorGUI, "_update_target_summary", autospec=True, **options
        )
        self.spy = patcher.start()
        test.addCleanup(patcher.stop)

    def labels(self) -> tuple:
        """(main line, sub line)."""
        return self.spy.call_args.args[1:]

    def fire(self, clock: FakeClock) -> Optional[list]:
        """Fire the poll; the [(widget, ms)] it scheduled, None when it is not waiting."""
        for name in clock.names(500):
            before = self.spy.call_count
            started = clock.run(name)
            if self.spy.call_count > before:
                return started
        return None
