"""T38 QA: random equivalence with the old highlighter, and the real editor poll path."""

import os
import random
import sys
import tempfile
import time
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import database_connect_gui as app  # noqa: E402
from test_t38_highlight_speed import TAGS, old_highlight_sql  # noqa: E402

PIECES = (
    "select", "SeLeCt", "from", "where", "and", "or", "in", "is", "null", "trunc", "sysdate",
    "count", "end", "selected", "_from", "a1", "1", " ", " ", " ", "  ", "\t", "\n", "\n",
    "\r\n", "\r", "'", "'", "''", '"', "--", "--", "-", "/*", "*/", "/", ";", ":", ":p", ":1",
    "{", "}", "{{", "}}", "{name}", "{{ x }}", "(", ")", ",", ".", "=", "\\", "%",
    "ก", "น้ำ", "ที่", "ํ", "้", "ſ", "K", "İ", "e\u0301", "\u0301", "\u200d", "\ufe0f",
    "😀", "😀", "😀😀", "👨\u200d👩\u200d👧", "🇹🇭", "𝔘", "𠮷", "\U0010ffff",
    "\u2028", "\x0c", "\x00", "\ufeff",
)


def random_sql(rng: random.Random) -> str:
    return "".join(rng.choice(PIECES) for _ in range(rng.randint(0, 120)))


def ranges_of(widget) -> dict:
    return {
        tag: [
            (str(a), str(b), widget.get(a, b))
            for a, b in zip(*[iter(widget.tag_ranges(tag))] * 2)
        ]
        for tag in TAGS
    }


class _Reference(unittest.TestCase):
    def setUp(self):
        self.root = app.tk.Tk()
        self.root.withdraw()
        self.addCleanup(self._destroy)
        self.ref = app.tk.Text(self.root)

    def _destroy(self):
        try:
            for after_id in self.root.tk.splitlist(self.root.tk.call("after", "info")):
                self.root.tk.call("after", "cancel", after_id)
            self.root.destroy()
        except app.tk.TclError:
            pass

    def old_ranges(self, value: str) -> dict:
        self.ref.delete("1.0", app.tk.END)
        self.ref.insert("1.0", value)
        old_highlight_sql(self.ref, self.ref.get("1.0", "end-1c"))
        return ranges_of(self.ref)


class FuzzTest(_Reference):
    def test_fuzz_same_ranges_as_old(self):
        rng = random.Random(3824)
        widget = app.tk.Text(self.root)
        for case in range(3000):
            value = random_sql(rng)
            widget.delete("1.0", app.tk.END)
            widget.insert("1.0", value)
            app.highlight_sql(widget, widget.get("1.0", "end-1c"))
            new = ranges_of(widget)
            old = self.old_ranges(value)
            self.assertEqual(new, old, f"case {case}: {value!r}")

    def test_chunk_boundaries(self):
        widget = app.tk.Text(self.root)
        for count in (999, 1000, 1001, 2000, 2001):  # 2 indices per match
            with self.subTest(count):
                value = "😀 :p\n" * count
                widget.delete("1.0", app.tk.END)
                widget.insert("1.0", value)
                app.highlight_sql(widget, widget.get("1.0", "end-1c"))
                new = ranges_of(widget)
                self.assertEqual(len(new["sql_param"]), count)
                self.assertEqual(new, self.old_ranges(value))

    def test_2000_lines_with_emoji_are_fast(self):
        widget = app.tk.Text(self.root)
        value = "".join(f"SELECT '😀{i}', :p{i} FROM t{i} -- 😀 note\n" for i in range(2000))
        widget.insert("1.0", value)
        current = widget.get("1.0", "end-1c")
        start = time.perf_counter()
        app.highlight_sql(widget, current)
        self.assertLess(time.perf_counter() - start, 0.5)


class EditorPollTest(_Reference):
    """The real editor: highlighting is driven by _poll_line_numbers only."""

    def setUp(self):
        super().setUp()
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        for patch in (
            mock.patch.object(app, "APP_DIR", tmp.name),
            mock.patch.object(app, "messagebox"),
        ):
            patch.start()
            self.addCleanup(patch.stop)
        self.gui = app.DatabaseConnectorGUI(self.root)
        self.editor = self.gui.sql_context

    def set_sql(self, value: str) -> None:
        self.editor.delete("1.0", app.tk.END)
        self.editor.insert("1.0", value)

    def wait_for(self, expected: dict, timeout: float = 3.0) -> None:
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            self.root.update()
            if ranges_of(self.editor) == expected:
                break
            time.sleep(0.02)
        self.assertEqual(ranges_of(self.editor), expected)

    def test_poll_highlights_and_rehighlights_after_edits(self):
        value = "SELECT 'ไทย 😀', :p\nFROM t -- note"
        self.set_sql(value)
        expected = self.old_ranges(value)
        self.assertTrue(all(expected.values()))
        self.wait_for(expected)

        self.editor.insert("1.0", "-- ")
        self.wait_for(self.old_ranges("-- " + value))

        self.set_sql("zzz")
        self.wait_for({tag: [] for tag in TAGS})

        self.set_sql(value)
        self.wait_for(expected)

    def test_poll_handles_long_sql(self):
        value = "".join(f"SELECT c{i}, 'v', :p FROM t -- n\n" for i in range(2000))
        self.set_sql(value)
        start = time.monotonic()
        self.wait_for(self.old_ranges(value), timeout=10.0)
        self.assertEqual(self.editor.get("1.0", "end-1c"), value)
        self.assertLess(time.monotonic() - start, 10.0)

    def test_colours_and_selection_priority_unchanged(self):
        colours = {
            "sql_kw": "#7C3AED",
            "sql_str": "#047857",
            "sql_param": "#C2410C",
            "sql_comment": "#94A3B8",
        }
        for tag, colour in colours.items():
            self.assertEqual(str(self.editor.tag_cget(tag, "foreground")), colour)
        self.set_sql("-- select ':x'")
        self.wait_for(self.old_ranges("-- select ':x'"))
        order = [t for t in self.editor.tag_names() if t in colours or t == "sel"]
        self.assertEqual(order, ["sql_kw", "sql_str", "sql_param", "sql_comment", "sel"])


if __name__ == "__main__":
    unittest.main()
