"""T38: highlight_sql gives the same tag ranges as the old code, but fast."""

import os
import re
import sys
import time
import tkinter as tk
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import database_connect_gui as app  # noqa: E402

TAGS = ("sql_kw", "sql_str", "sql_param", "sql_comment")

_OLD_SQL_KW = re.compile(
    r"\b(SELECT|FROM|WHERE|AND|OR|NOT|IN|IS|NULL|AS|ON|JOIN|LEFT|RIGHT|INNER|OUTER|FULL|"
    r"GROUP|BY|ORDER|HAVING|DISTINCT|UNION|ALL|INSERT|INTO|VALUES|UPDATE|SET|DELETE|"
    r"CREATE|DROP|ALTER|TABLE|WITH|CASE|WHEN|THEN|ELSE|END|LIKE|BETWEEN|EXISTS|ASC|DESC|"
    r"TRUNC|SYSDATE|COUNT|SUM|MIN|MAX|AVG)\b",
    re.IGNORECASE,
)


def old_highlight_sql(w, text_value):
    """The implementation before T38, kept as the reference."""
    for tag in ("sql_kw", "sql_str", "sql_param", "sql_comment"):
        w.tag_remove(tag, "1.0", tk.END)
    for pattern, tag in (
        (_OLD_SQL_KW, "sql_kw"),
        (re.compile(r"\{\{?\s*\w+\s*\}\}?|:\w+"), "sql_param"),
        (re.compile(r"'[^'\n]*'"), "sql_str"),
        (re.compile(r"--[^\n]*"), "sql_comment"),
    ):
        for m in pattern.finditer(text_value):
            w.tag_add(tag, f"1.0+{m.start()}c", f"1.0+{m.end()}c")


MIXED = """SELECT a.id, 'it''s', 12.5, :p_id, {name}, {{ other }}
  FROM t a LEFT JOIN u ON u.id = a.id -- comment 'x' :y SELECT
 WHERE a.x BETWEEN 1 AND 10 /* block
 select :z */ AND d = TRUNC(SYSDATE)
DECLARE
  v NUMBER := 0;
BEGIN
  UPDATE t SET c = 'END -- not a comment' WHERE id = :id;
END;
/
"""

CASES = {
    "mixed": MIXED,
    "thai": "SELECT 'ก้ำ น้ำใจ' AS ชื่อ, :รหัส FROM ตาราง -- หมายเหตุ ที่นี่\nWHERE x='ไทย'",
    "emoji": "😀 select '😀😀' from t -- 😀 :a\n:b 😀 where x = '😀' and {y}\n"
    "from 𝔘 where 1\n\nselect 2 😀",
    "emoji_at_ends": "'😀'\n😀\n--😀\n:a😀 select",
    "crlf_blank": "\r\n\r\nSELECT 1\r\n\r\n-- c\r\nFROM 'a'\r\n\n\n",
    "lone_cr_and_separators": "select\r'a'\u2028from\x0cwhere\tand\x00 or :p",
    "trailing_newlines": "select\n\n\n",
    "only_newlines": "\n\n",
    "empty": "",
}


class HighlightTest(unittest.TestCase):
    def setUp(self):
        self.root = tk.Tk()
        self.root.withdraw()
        self.addCleanup(self.root.destroy)
        self.text = tk.Text(self.root)

    def _ranges(self, highlight, value):
        self.text.delete("1.0", tk.END)
        for tag in TAGS:
            self.text.tag_remove(tag, "1.0", tk.END)
        self.text.insert("1.0", value)
        current = self.text.get("1.0", "end-1c")
        highlight(self.text, current)
        return {
            tag: [
                (str(a), str(b), self.text.get(a, b))
                for a, b in zip(*[iter(self.text.tag_ranges(tag))] * 2)
            ]
            for tag in TAGS
        }

    def test_same_ranges_as_old_implementation(self):
        for name, value in CASES.items():
            with self.subTest(name):
                self.assertEqual(
                    self._ranges(app.highlight_sql, value),
                    self._ranges(old_highlight_sql, value),
                )

    def test_emoji_ranges_cover_the_right_characters(self):
        ranges = self._ranges(app.highlight_sql, "😀 'x' 😀 :p -- z")
        self.assertEqual([r[2] for r in ranges["sql_str"]], ["'x'"])
        self.assertEqual([r[2] for r in ranges["sql_param"]], [":p"])
        self.assertEqual([r[2] for r in ranges["sql_comment"]], ["-- z"])

    def test_more_matches_than_one_chunk(self):
        value = "select :a from 'b' 😀 and {c} -- d\n" * 1200
        self.assertEqual(
            self._ranges(app.highlight_sql, value),
            self._ranges(old_highlight_sql, value),
        )

    def test_old_tags_are_removed(self):
        self.text.insert("1.0", "select 'a'")
        app.highlight_sql(self.text, "select 'a'")
        self.text.delete("1.0", tk.END)
        self.text.insert("1.0", "xxxxxx xxx")
        app.highlight_sql(self.text, "xxxxxx xxx")
        for tag in TAGS:
            self.assertEqual(self.text.tag_ranges(tag), ())

    def test_2000_lines_are_fast(self):
        value = "".join(
            f"SELECT col{i}, 'v{i}', :p{i} FROM t{i} WHERE a = 1 -- note {i}\n" for i in range(2000)
        )
        self.text.insert("1.0", value)
        current = self.text.get("1.0", "end-1c")
        start = time.perf_counter()
        app.highlight_sql(self.text, current)
        self.assertLess(time.perf_counter() - start, 0.5)


if __name__ == "__main__":
    unittest.main()
