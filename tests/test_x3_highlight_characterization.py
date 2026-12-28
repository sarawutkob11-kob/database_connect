"""X3: the SQL editor colours the user sees must stay the same.

The checks read the colour that is actually shown for each character (the
highest-priority tag with a foreground), so they do not depend on tag names,
tag ranges or which function applies them:

* short lines: every character of the text is checked
* long lines (> LONG_LINE characters): only the characters on screen are
  checked, because X3 may leave the rest uncoloured until it is scrolled to

The editor is mapped off screen, without activation, so that the "visible part"
is real. T38 tests already cover highlight_sql() itself and its tag ranges.
"""

import ctypes
import os
import random
import re
import sys
import tempfile
import time
import tkinter as tk
import unittest
from typing import List, Tuple
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import database_connect_gui as app  # noqa: E402

LONG_LINE = 4000  # below the ~5,000 limit of X3, to leave room for its exact value

# What the user sees: letter used in the masks below -> colour
COLOURS = {
    "K": "#7C3AED",  # keyword
    "P": "#C2410C",  # bind parameter :name / {name}
    "S": "#047857",  # string
    "C": "#94A3B8",  # comment
}
LETTERS = {colour: letter for letter, colour in COLOURS.items()}
PLAIN = "."

# Frozen copy of today's rules; a later rule is drawn over an earlier one.
_RULES = (
    (
        re.compile(
            r"\b(SELECT|FROM|WHERE|AND|OR|NOT|IN|IS|NULL|AS|ON|JOIN|LEFT|RIGHT|INNER|OUTER|FULL|"
            r"GROUP|BY|ORDER|HAVING|DISTINCT|UNION|ALL|INSERT|INTO|VALUES|UPDATE|SET|DELETE|"
            r"CREATE|DROP|ALTER|TABLE|WITH|CASE|WHEN|THEN|ELSE|END|LIKE|BETWEEN|EXISTS|ASC|DESC|"
            r"TRUNC|SYSDATE|COUNT|SUM|MIN|MAX|AVG)\b",
            re.IGNORECASE,
        ),
        "K",
    ),
    (re.compile(r"'[^'\n]*'"), "S"),
    (re.compile(r"\{\{?\s*\w+\s*\}\}?|:\w+"), "P"),  # shows through inside a string
    (re.compile(r"--[^\n]*"), "C"),
)


def expected_mask(text: str) -> str:
    """One letter per character: the colour of a full re-highlight of text."""
    mask = [PLAIN] * len(text)
    for pattern, letter in _RULES:
        for m in pattern.finditer(text):
            mask[m.start() : m.end()] = letter * (m.end() - m.start())
    return "".join(mask)


def shown_mask(widget: tk.Text, start: str, end: str) -> Tuple[str, str]:
    """(text, colour letters) really shown between two indices."""
    style = {}  # tag -> letter, or None when the tag has no visible effect
    for tag in widget.tag_names():
        if tag == "sel":
            continue
        colour = str(widget.tag_cget(tag, "foreground"))
        style[tag] = LETTERS.get(colour.upper(), "?") if colour else None
        for option in ("background", "font", "underline", "overstrike", "elide", "offset"):
            if str(widget.tag_cget(tag, option)) not in ("", "0"):
                style[tag] = "?"
    order = {tag: i for i, tag in enumerate(widget.tag_names())}  # low to high priority
    active = {tag for tag in widget.tag_names(start) if style.get(tag)}
    text, mask = [], []
    for key, value, _ in widget.dump(start, end, text=True, tag=True):
        if key == "text":
            top = max(active, key=order.__getitem__, default=None)
            text.append(value)
            mask.append((style[top] if top else PLAIN) * len(value))
        elif style.get(value):
            (active.add if key == "tagon" else active.discard)(value)
    return "".join(text), "".join(mask)


def visible_indices(widget: tk.Text) -> Tuple[str, str]:
    """First and one-past-last index shown on screen."""
    last = widget.index(f"@{widget.winfo_width() - 1},{widget.winfo_height() - 1}")
    return widget.index("@0,0"), widget.index(f"{last}+1c")


def map_without_keeping_focus(root: tk.Tk) -> None:
    """Show root for the first time and give the focus straight back to the user.

    Tk activates the first window a thread maps, even an off-screen one.
    """
    if sys.platform != "win32":
        root.update()
        return
    user32 = ctypes.WinDLL("user32")
    user32.GetForegroundWindow.restype = ctypes.c_void_p
    user32.SetForegroundWindow.argtypes = (ctypes.c_void_p,)
    before = user32.GetForegroundWindow()
    root.update()
    if before and user32.GetForegroundWindow() == int(root.wm_frame(), 16):
        user32.SetForegroundWindow(before)


class EditorCase(unittest.TestCase):
    """One real app window (off screen) shared by the tests of a class."""

    @classmethod
    def setUpClass(cls) -> None:
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        for patch in (
            mock.patch.object(app, "APP_DIR", tmp.name),
            mock.patch.object(app, "messagebox"),
        ):
            patch.start()
            cls.addClassCleanup(patch.stop)
        cls.root = tk.Tk()
        cls.addClassCleanup(cls._destroy)
        cls.root.overrideredirect(True)  # no taskbar entry
        cls.root.geometry("+-6000+0")
        map_without_keeping_focus(cls.root)
        cls.gui = app.DatabaseConnectorGUI(cls.root)
        cls.root.geometry("1200x900+-6000+0")
        cls.editor = cls.gui.sql_context
        cls.pump(0.4)  # includes the delayed edit_reset() of the editor

    @classmethod
    def _destroy(cls) -> None:
        try:
            for after_id in cls.root.tk.splitlist(cls.root.tk.call("after", "info")):
                cls.root.tk.call("after", "cancel", after_id)
            cls.root.destroy()
        except tk.TclError:
            pass

    @classmethod
    def pump(cls, seconds: float) -> None:
        deadline = time.monotonic() + seconds
        while time.monotonic() < deadline:
            cls.root.update()
            time.sleep(0.01)

    def setUp(self) -> None:
        self.assertTrue(self.editor.winfo_viewable())
        self.assertGreater(self.editor.winfo_height(), 50)
        self.clear()
        self.editor.edit_reset()

    # -- editing --------------------------------------------------------
    def clear(self) -> None:
        """Empty the editor and let it notice (it only recolours when the text differs)."""
        self.editor.delete("1.0", tk.END)
        self.pump(0.2)

    def set_sql(self, value: str) -> None:
        self.editor.delete("1.0", tk.END)
        self.editor.insert("1.0", value)

    def type_text(self, value: str) -> None:
        """What a key press / paste does: replace the selection, insert, show the caret."""
        # _w: str() of a ScrolledText is its frame, not the text widget
        self.editor.tk.call("tk::TextInsert", self.editor._w, value)

    def caret(self, offset: int) -> None:
        self.editor.mark_set(tk.INSERT, f"1.0+{offset}c")
        self.editor.see(tk.INSERT)

    def text(self) -> str:
        return self.editor.get("1.0", "end-1c")

    # -- checks ---------------------------------------------------------
    def compare(self) -> Tuple[str, str, str]:
        """(checked text, shown mask, expected mask)."""
        whole = self.text()
        want = expected_mask(whole)
        if max(map(len, whole.split("\n"))) <= LONG_LINE:
            shown_text, shown = shown_mask(self.editor, "1.0", "end-1c")
            self.assertEqual(shown_text, whole)
            return whole, shown, want
        first, last = visible_indices(self.editor)
        at = len(self.editor.get("1.0", first))
        shown_text, shown = shown_mask(self.editor, first, last)
        self.assertGreater(len(shown_text), 100)
        self.assertEqual(shown_text.rstrip("\n"), whole[at : at + len(shown_text)].rstrip("\n"))
        size = min(len(shown_text), len(whole) - at)
        return whole[at : at + size], shown[:size], want[at : at + size]

    def check(self, timeout: float = 10.0) -> str:
        """Wait for the editor to recolour, then compare. Returns the shown mask."""
        deadline = time.monotonic() + timeout
        while True:
            self.root.update()
            text, shown, want = self.compare()
            if shown == want or time.monotonic() > deadline:
                break
            time.sleep(0.02)
        if shown != want:
            at = next(i for i, (a, b) in enumerate(zip(shown, want)) if a != b)
            part = slice(max(0, at - 30), at + 30)
            self.fail(
                f"wrong colour at checked character {at}\n text  {text[part]!r}\n"
                f" shown {shown[part]!r}\n want  {want[part]!r}"
            )
        return shown

    def check_settled(self) -> str:
        """check(), and the colours are still right after more poll cycles."""
        self.check()
        self.pump(0.3)
        return self.check(timeout=0)


class ShortLineTest(EditorCase):
    """Hand-written masks: K keyword, P parameter, S string, C comment, . plain."""

    CASES = {
        "keywords": [
            ("SELECT a FROM t", "KKKKKK...KKKK.."),
            ("select A From t", "KKKKKK...KKKK.."),
            ("selected _from a1 fromx", "......................."),
            ("(select)*count(1)", ".KKKKKK..KKKKK..."),
            ("a.date begin commit", "..................."),
        ],
        "numbers_stay_plain": [("where 12.5 = 1e3", "KKKKK...........")],
        "strings": [
            ("'a b' x", "SSSSS.."),
            ("'' x", "SS.."),
            ("'it''s' x", "SSSSSSS.."),
            ("'from :p' x", "SSSSSSPPS.."),
            ('"from" x', '.KKKK...'),  # double quotes are not a string
        ],
        "unclosed_string": [
            ("'from a", ".KKKK.."),
            ("'a' 'from", "SSS..KKKK"),
            ("'a\nfrom 'b'", "...KKKK.SSS"),  # a string never crosses a line
        ],
        "quote_pairs_shift": [("a' from 'b", ".SSSSSSSS.")],
        "comments": [
            ("a -- from 'x' :p", "..CCCCCCCCCCCCCC"),
            ("--\nfrom", "CC.KKKK"),
            ("a - - from", "......KKKK"),
            ("'a -- b' from", "SSSCCCCCCCCCC"),  # "--" wins inside a string
            ("-- it's\nfrom 'a'", "CCCCCCC.KKKK.SSS"),
        ],
        "block_comments_stay_plain": [
            ("/* from */ a", "...KKKK....."),
            ("/* 'a'\nfrom :p */", "...SSS.KKKK.PP..."),
            ("/* from", "...KKKK"),
        ],
        "parameters": [
            (":p = :p_1", "PP...PPPP"),
            (":from {from}", "PPPPP.PPPPPP"),
            ("{a} {{b}} {{ c }}", "PPP.PPPPP.PPPPPPP"),
            ("{a b} { } {} :", ".............."),
            ("a::int", "..PPPP"),
            ("x:=1 '12:30'", ".....SSSPPPS"),
            ("{{\n a\n}} b", "PPPPPPPP.."),  # a {parameter} may cross lines
        ],
        "thai": [  # a parameter name ends at the first upper/lower vowel or tone mark
            ("select 'น้ำ' :รหัส", "KKKKKK.SSSSS.PPP.."),
            ("ก่อน from ชื่อ", ".....KKKK....."),
            ("-- ที่นี่", "CCCCCCCCC"),
        ],
        "emoji": [
            ("😀 from '😀😀' :p", "..KKKK.SSSS.PP"),
            ("😀 -- 😀 x\n😀 from", "..CCCCCC...KKKK"),
            (":a😀 and", "PP..KKK"),
        ],
    }

    def test_masks(self) -> None:
        for name, cases in self.CASES.items():
            for text, mask in cases:
                with self.subTest(name, text=text):
                    self.assertEqual(len(text), len(mask))
                    self.assertEqual(expected_mask(text), mask)
                    self.set_sql(text)
                    self.assertEqual(self.check(), mask)

    def test_every_keyword(self) -> None:
        words = _RULES[0][0].pattern[3:-3].split("|")
        self.assertEqual(len(words), 52)
        self.set_sql("\n".join(words))
        self.assertEqual(self.check(), "\n".join("K" * len(w) for w in words).replace("\n", "."))

    def test_many_lines_all_coloured_also_off_screen(self) -> None:
        self.set_sql("".join(f"select 'v{i}', :p{i} from t -- ก {i}\n" for i in range(300)))
        self.assertEqual(self.check_settled().count("K"), 300 * 10)

    def test_selection_colour_wins_and_colours_return(self) -> None:
        self.set_sql("select 'a' from t")
        self.check()
        self.editor.tag_add(tk.SEL, "1.0", "1.12")
        self.assertEqual(self.editor.tag_names("1.2")[-1], "sel")
        self.assertTrue(str(self.editor.cget("selectforeground")))
        self.check_settled()
        self.assertEqual(self.editor.get("sel.first", "sel.last"), "select 'a' f")

    def test_highlighting_leaves_text_undo_caret_and_modified_flag_alone(self) -> None:
        self.set_sql("select 'a'\n" * 100)
        self.editor.edit_reset()
        self.editor.edit_modified(False)
        self.caret(500)
        self.root.update()
        before = (self.text(), self.editor.index(tk.INSERT), self.editor.yview())
        self.check_settled()
        self.assertEqual(
            (self.text(), self.editor.index(tk.INSERT), self.editor.yview()), before
        )
        self.assertFalse(self.editor.edit_modified())
        self.assertFalse(self.editor.edit("canundo"))


class EditTest(EditorCase):
    """After any edit the colours equal those of a full re-highlight."""

    BASE = "SELECT a, 'x y' FROM t -- note\nWHERE b = :p AND c = {d}\nORDER BY 'z'"

    def start(self, value: str) -> None:
        self.clear()
        self.set_sql(value)
        self.check()
        self.editor.edit_reset()

    def test_typing_one_character_at_a_time(self) -> None:
        for char in "or 'it''s' --x\n:p{a}😀น้":
            self.type_text(char)
            self.check()
        self.assertEqual(self.text(), "or 'it''s' --x\n:p{a}😀น้")

    def test_edits_in_the_middle_of_a_line(self) -> None:
        # (find, delete n characters there, insert)
        edits = {
            "break_keyword": ("LECT", 0, "x"),
            "make_keyword": ("a, ", 1, "sum"),
            "join_keywords": (" FROM", 1, ""),
            "open_quote": ("a, ", 0, "'"),
            "remove_closing_quote": ("' FROM", 1, ""),
            "quote_inside_string": (" y'", 0, "'"),
            "comment_before_all": ("SELECT", 0, "--"),
            "remove_comment_mark": ("- note", 1, ""),
            "newline_ends_comment": ("note", 0, "\n"),
            "newline_splits_string": (" y'", 0, "\n"),
            "join_lines_into_comment": ("\nWHERE", 1, " "),
            "remove_colon": (":p", 1, ""),
            "remove_brace": ("}", 1, ""),
            "emoji_before_all": ("SELECT", 0, "😀"),
            "thai_after_keyword": (" b =", 0, "ก"),
        }
        for name, (find, count, insert) in edits.items():
            with self.subTest(name):
                self.start(self.BASE)
                at = self.BASE.index(find)
                self.caret(at)
                if count:
                    self.editor.delete("insert", f"insert+{count}c")
                if insert:
                    self.type_text(insert)
                self.assertEqual(self.text(), self.BASE[:at] + insert + self.BASE[at + count :])
                self.assertNotEqual(self.text(), self.BASE)
                self.check()

    def test_paste_over_selection_undo_and_redo(self) -> None:
        self.start(self.BASE)
        self.editor.edit_separator()
        at = self.BASE.index("x y")
        self.caret(at)
        self.editor.tag_add(tk.SEL, f"1.0+{at}c", f"1.0+{self.BASE.index('b =')}c")
        self.type_text("q' from 😀 -- c\nselect ':z")
        pasted = self.text()
        self.assertNotEqual(pasted, self.BASE)
        self.check()
        while self.editor.edit("canundo"):
            self.editor.edit_undo()
        self.assertEqual(self.text(), self.BASE)
        self.check()
        while self.editor.edit("canredo"):
            self.editor.edit_redo()
        self.assertEqual(self.text(), pasted)
        self.check_settled()

    def test_random_edits(self) -> None:
        rng = random.Random(1225)
        pieces = ("select", "from", "x", " ", "\n", "'", "--", ":p", "{a}", "{", "}", "ก้", "😀")
        self.start(self.BASE)
        for step in range(40):
            length = len(self.text())
            at = rng.randint(0, length)
            self.caret(at)
            if rng.random() < 0.4:
                self.editor.delete("insert", f"insert+{rng.randint(1, 6)}c")
            else:
                self.type_text("".join(rng.choice(pieces) for _ in range(rng.randint(1, 4))))
            with self.subTest(step=step, text=self.text()):
                self.check()


class LongLineTest(EditorCase):
    """One line longer than the X3 limit: what is on screen has the right colours."""

    LINE = "select 'a b', :p, first_column_name, second_column_name from tab and "
    SIZE = 5600  # drawing cost grows fast with the length, keep it just over the limit

    def fill(self, piece: str, size: int = SIZE) -> str:
        return (piece * (size // len(piece) + 1))[:size]

    def scroll_everywhere(self, stops: int = 4) -> List[str]:
        """Check at several scroll positions; the last one is the end of the text."""
        masks = []
        for i in range(stops):
            self.editor.yview_moveto(i / (stops - 1))
            self.root.update()
            masks.append(self.check())
        self.assertGreater(len(self.editor.get("1.0", "@0,0")), 3000)
        return masks

    def test_mixed_line_at_every_scroll_position(self) -> None:
        self.set_sql(self.fill(self.LINE + "{q} 12.5 "))
        for mask in self.scroll_everywhere(6):
            self.assertLessEqual(set("KPS."), set(mask))

    def test_scrolling_in_small_steps_and_back(self) -> None:
        self.set_sql(self.fill("select 'abcdefgh ijkl' from :param_name and "))
        self.check()
        for step in [3] * 4 + [-5] * 2:
            self.editor.yview_scroll(step, "units")
            self.root.update()
            self.check()

    def test_string_opened_before_the_visible_part(self) -> None:
        # one string over the whole line: no keyword colour inside, only :p shows
        self.set_sql("x = '" + self.fill("from :p + column_1 * column_2_with_long_name and ") + "' and y")
        masks = self.scroll_everywhere()
        self.assertEqual(set(masks[2]), {"S", "P"})
        self.assertTrue(masks[-1].endswith("S.KKK.."))

    def test_unclosed_string_before_the_visible_part(self) -> None:
        self.set_sql("x = '" + self.fill("from :p + column_1 * column_2_with_long_name and "))
        for mask in self.scroll_everywhere():
            self.assertNotIn("S", mask)
            self.assertIn("K", mask)

    def test_quote_far_before_changes_every_later_pair(self) -> None:
        body = self.fill("'from' and first_column_name * second_column_name + ")
        self.set_sql(body)
        self.scroll_everywhere()
        self.editor.insert("1.0", "'")
        self.scroll_everywhere()

    def test_comment_started_before_the_visible_part(self) -> None:
        body = self.fill("from 'a' :p + column_1 * column_2_with_long_name and ")
        self.set_sql("select 1 -- " + body + "\nselect 'b'")
        masks = self.scroll_everywhere()
        self.assertEqual(set(masks[2]), {"C"})
        self.assertTrue(masks[-1].endswith("C.KKKKKK.SSS"))

    def test_comment_mark_inside_an_early_string(self) -> None:
        self.set_sql("'--' " + self.fill("from 'a' :p + column_1 * column_2_with_long_name and "))
        self.assertEqual(set(self.scroll_everywhere()[2]), {"C"})

    def test_very_long_words_and_parameters(self) -> None:
        # the visible part is the middle of one word: "from" there is no keyword
        for prefix, letter in (("x", "."), (":", "P")):
            with self.subTest(prefix):
                self.set_sql(prefix + self.fill("from"))
                self.assertEqual(set(self.scroll_everywhere()[1]), {letter})

    def test_thai_and_emoji_line(self) -> None:
        self.set_sql(self.fill("select '😀 น้ำใจ' ชื่อคอลัมน์ที่หนึ่ง, column_2 😀 :รหัส😀 from "))
        for mask in self.scroll_everywhere():
            self.assertLessEqual(set("KPS."), set(mask))

    def test_short_lines_around_the_long_line(self) -> None:
        short = "select 'a', :p from t -- note\n" * 40
        self.set_sql(short + self.fill(self.LINE) + "\n" + short)
        self.scroll_everywhere(5)

    def test_edits_at_a_visible_place_far_into_the_line(self) -> None:
        self.set_sql(self.fill(self.LINE))
        self.check()
        self.editor.edit_reset()
        self.caret(4500)
        self.check()
        for insert in ("'", " from ", "--", "😀", "\n"):
            with self.subTest(insert):
                before = self.text()
                self.editor.edit_separator()
                self.type_text(insert)
                self.assertEqual(len(self.text()), len(before) + len(insert))
                self.check()
                self.editor.edit_undo()
                self.assertEqual(self.text(), before)
                self.caret(4500)
                self.check()

    def test_line_growing_over_and_shrinking_under_the_limit(self) -> None:
        self.set_sql(self.fill(self.LINE, 3900))
        self.check()
        self.editor.insert("1.0", self.fill(self.LINE, 1736))
        self.check()
        self.editor.yview_moveto(1.0)
        self.check()
        self.editor.delete("1.0", "1.1736")
        self.assertEqual(len(self.text()), 3900)
        self.check_settled()  # short again: every character is checked

    def test_taller_window_shows_more_coloured_text(self) -> None:
        self.set_sql(self.fill(self.LINE))
        self.check()
        shown = len(self.compare()[0])
        self.addCleanup(self.root.geometry, "1200x900")
        self.root.geometry("1200x1300")
        self.pump(0.1)
        self.check()
        self.assertGreater(len(self.compare()[0]), shown)

    def test_scroll_position_and_undo_not_changed_by_highlighting(self) -> None:
        self.set_sql(self.fill(self.LINE))
        self.check()
        self.editor.edit_reset()
        self.editor.yview_moveto(0.5)
        self.root.update()
        top = self.editor.index("@0,0")
        self.check_settled()
        self.assertEqual(self.editor.index("@0,0"), top)
        self.assertFalse(self.editor.edit("canundo"))


class LostColourTest(EditorCase):
    """X3: an edit that ends with the same text inside one poll keeps the colours."""

    SQL = "select 'a', :p from t -- note"

    def setUp(self) -> None:
        super().setUp()
        self.set_sql(self.SQL)
        self.check()
        self.editor.edit_reset()

    def test_same_text_put_back(self) -> None:
        for round_ in range(3):  # the flag must be reported again every time
            with self.subTest(round=round_):
                self.set_sql(self.SQL)
                self.assertEqual(self.text(), self.SQL)
                self.check_settled()

    def test_delete_then_undo(self) -> None:
        for round_ in range(3):
            with self.subTest(round=round_):
                self.editor.edit_separator()
                self.editor.delete("1.0", tk.END)
                self.editor.edit_undo()
                self.assertEqual(self.text(), self.SQL)
                self.check_settled()

    def test_same_word_typed_over_selection(self) -> None:
        for round_ in range(3):
            with self.subTest(round=round_):
                self.caret(0)
                self.editor.tag_add(tk.SEL, "1.0", "1.6")
                self.type_text("select")
                self.assertEqual(self.text(), self.SQL)
                self.check_settled()

    def test_after_excel_tool_of_an_edit_dialog(self) -> None:
        """The Excel tools point sql_context at the dialog box while a dialog is open."""
        other = tk.Text(self.root)
        self.addCleanup(other.destroy)
        other.insert("1.0", "select 1")
        dialog = mock.MagicMock()
        dialog.winfo_exists.return_value = False
        state = {"template": None, "values": {}, "rendered": None}
        with self.gui._excel_tool_target(dialog, other, state, lambda: None):
            self.pump(0.4)  # the poll runs while the tool's dialog waits
        self.pump(0.4)
        self.check()
        self.set_sql(self.SQL)
        self.check_settled()

    def test_undo_stack_survives_highlighting(self) -> None:
        for piece in (" or", " 'b'"):
            self.editor.edit_separator()
            self.caret(len(self.text()))
            self.type_text(piece)
            self.check_settled()
        self.editor.edit_undo()
        self.assertEqual(self.text(), self.SQL + " or")
        self.check_settled()
        self.editor.edit_undo()
        self.assertEqual(self.text(), self.SQL)
        self.check_settled()
        self.assertFalse(self.editor.edit("canundo"))
        self.editor.edit_redo()
        self.assertEqual(self.text(), self.SQL + " or")
        self.check_settled()


class LineNumberTest(EditorCase):
    """X3: the line numbers stay beside their lines when a long line is edited."""

    def drawn(self) -> List[Tuple[str, int]]:
        border = self.editor.master.master
        gutter = next(w for w in border.winfo_children() if isinstance(w, tk.Canvas))
        return [
            (str(gutter.itemcget(i, "text")), int(gutter.coords(i)[1]))
            for i in gutter.find_all()
            if gutter.type(i) == "text"
        ]

    def wanted(self) -> List[Tuple[str, int]]:
        result, index = [], self.editor.index("@0,0")
        while True:
            info = self.editor.dlineinfo(index)
            if info is None:
                break
            result.append((index.split(".")[0], info[1] + info[4] // 2))
            following = self.editor.index(f"{index}+1line")
            if following == index:
                break
            index = following
        return result

    def check_numbers(self) -> None:
        self.pump(0.4)
        self.assertEqual(self.drawn(), self.wanted())

    def test_forward_delete_shortens_a_long_line_above_other_lines(self) -> None:
        self.set_sql("select a, " * 700 + "\nfrom t" * 60)  # still a long line afterwards
        self.editor.yview("1.end -600c")
        self.root.update()
        self.editor.mark_set(tk.INSERT, "@60,60")  # caret lower than the top row
        self.check_numbers()
        before = self.drawn()
        lines = self.editor.index("end")
        self.editor.delete("insert", "insert+100c")  # Delete key: caret stays, one row less
        self.assertEqual(self.editor.index("end"), lines)
        self.check_numbers()
        self.assertNotEqual(self.drawn(), before)

    def test_numbers_follow_scrolling_and_window_width(self) -> None:
        self.set_sql("select 1\n" * 5 + "select a, " * 560 + "\nfrom t" * 5)
        self.addCleanup(self.root.geometry, "1200x900")
        for position, size in ((0.0, "1200x900"), (1.0, "1200x900"), (0.9, "1500x900")):
            with self.subTest(position=position, size=size):
                self.root.geometry(size)
                self.pump(0.1)
                self.editor.yview_moveto(position)
                self.check_numbers()
                self.check()


class ManyLinesUnderTheLimitTest(unittest.TestCase):
    """X3: finding the long lines must not slow down text that has none."""

    def test_lines_just_under_the_limit_are_not_slow(self) -> None:
        root = tk.Tk()
        self.addCleanup(root.destroy)
        root.withdraw()
        widget = tk.Text(root)
        value = ("x" * 4900 + "\n") * 200  # nothing to colour; 0.1 s at a9eab33
        widget.insert("1.0", value)
        start = time.perf_counter()
        app.highlight_sql(widget, value)
        self.assertLess(time.perf_counter() - start, 1.0)


if __name__ == "__main__":
    unittest.main()
