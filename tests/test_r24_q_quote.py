"""R24-T2: Oracle q-quote literals in _scan_sql (AC-18..AC-22)."""

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from database_connect_gui import (  # noqa: E402
    SqlRisk,
    _classify_sql_statement,
    _detect_sql_placeholders,
    _mark_oracle_slash_lines,
    _scan_sql,
    _sql_where_layout,
    _where_main_command,
    assess_sql,
    split_sql_statements,
    strip_sql_terminator,
)


def toks(sql):
    return list(_scan_sql(sql))


def strings(sql):
    return [t for t in toks(sql) if t[0] == "string"]


LITERALS = [
    "q'[x;y]'",
    "Q'{x;y}'",
    "q'<x;y>'",
    "q'(x;y)'",
    "q'!x;y!'",
    "nq'[x;y]'",
    "NQ'{x;y}'",
    "Nq'<x;y>'",
    "nQ'(x;y)'",
    "q'#x;y#'",
    "q'|x;y|'",
    "q'/x;y/'",
    "q'~x;y~'",
    "q'xx;yx'",
    "q'*x;y*'",
]


class TestDelimiters(unittest.TestCase):
    def test_ac19_single_string_token_with_offsets(self):
        for lit in LITERALS:
            with self.subTest(lit=lit):
                sql = f"SELECT {lit} FROM d"
                s = strings(sql)
                self.assertEqual(len(s), 1)
                self.assertEqual(s[0][1], lit)
                self.assertEqual(s[0][3], 7)
                self.assertEqual(s[0][4], 7 + len(lit))

    def test_ac19_split_does_not_break_inside(self):
        for lit in LITERALS:
            with self.subTest(lit=lit):
                sql = f"SELECT {lit} FROM d"
                self.assertEqual(split_sql_statements(sql), [sql])
                self.assertEqual(
                    split_sql_statements(f"SELECT {lit} FROM d; SELECT 2"),
                    [sql, "SELECT 2"],
                )

    def test_ac18_embedded_single_quote(self):
        sql = "SELECT * FROM t WHERE a = q'[it's; ok]'"
        self.assertEqual(split_sql_statements(sql), [sql])
        self.assertEqual(len(strings(sql)), 1)

    def test_ac21_two_statements(self):
        self.assertEqual(
            split_sql_statements("SELECT q'[a]' FROM d; SELECT 2"),
            ["SELECT q'[a]' FROM d", "SELECT 2"],
        )

    def test_closer_pairs_not_confused(self):
        # "]" inside a () literal / ")" inside [] literal do not close
        self.assertEqual(strings("SELECT q'(a]b)' FROM d")[0][1], "q'(a]b)'")
        self.assertEqual(strings("SELECT q'[a)b]' FROM d")[0][1], "q'[a)b]'")
        # bracket without closing quote right after does not close
        self.assertEqual(strings("SELECT q'[a]b]' FROM d")[0][1], "q'[a]b]'")

    def test_nested_open_bracket_inside(self):
        self.assertEqual(strings("SELECT q'[a[b]' FROM d")[0][1], "q'[a[b]'")

    def test_same_delim_needs_delim_plus_quote(self):
        # "!" alone inside does not close, "!'" does
        self.assertEqual(strings("SELECT q'!a!b!' FROM d")[0][1], "q'!a!b!'")

    def test_empty_content(self):
        self.assertEqual(strings("SELECT q'[]' FROM d")[0][1], "q'[]'")

    def test_literal_at_start_and_end(self):
        s = strings("q'[a;b]'")
        self.assertEqual((s[0][3], s[0][4]), (0, 8))
        self.assertEqual(split_sql_statements("q'[a;b]'"), ["q'[a;b]'"])

    def test_tokens_after_literal_continue(self):
        t = toks("SELECT q'[a]' FROM d")
        self.assertEqual([x[1] for x in t if x[0] == "word"], ["SELECT", "FROM", "D"])


class TestFallbackToOldBehaviour(unittest.TestCase):
    def test_q_quote_followed_by_whitespace(self):
        for sql in (
            "SELECT q' [x]' FROM d",
            "SELECT q'\t[x]' FROM d",
            "SELECT q'\n[x]' FROM d",
            "SELECT nq' x' FROM d",
        ):
            with self.subTest(sql=sql):
                t = toks(sql)
                words = [x[1] for x in t if x[0] == "word"]
                self.assertIn(words[1], ("Q", "NQ"))
                s = [x for x in t if x[0] == "string"]
                self.assertEqual(len(s), 1)
                self.assertTrue(s[0][1].startswith("'"))

    def test_q_quote_at_end_of_text(self):
        for sql in ("q'", "SELECT q'", "SELECT nq'"):
            with self.subTest(sql=sql):
                t = toks(sql)
                self.assertEqual(t[-1][0], "string")
                self.assertEqual(t[-1][1], "'")
                self.assertEqual(t[-2][0], "word")
                self.assertEqual(t[-2][1], sql.split()[-1][:-1].upper())

    def test_plain_q_without_quote(self):
        t = toks("SELECT q FROM t")
        self.assertEqual([x[1] for x in t], ["SELECT", "Q", "FROM", "T"])

    def test_q_then_other_char(self):
        t = toks("SELECT q[1] FROM t")
        self.assertEqual(t[1][:2], ("word", "Q"))


class TestUnterminated(unittest.TestCase):
    def test_ac22_unterminated_is_not_q_quote(self):
        for sql in (
            "q'[abc",
            "SELECT q'[abc; SELECT 2",
            "SELECT nq'{abc",
            "SELECT q'!abc!",
            "SELECT q'[abc]",
        ):
            with self.subTest(sql=sql):
                t = toks(sql)
                # old behaviour: q/nq is a word, the quote starts a plain string
                self.assertEqual(t[-1][0], "string")
                self.assertTrue(t[-1][1].startswith("'"))
                words = [x[1] for x in t if x[0] == "word"]
                self.assertTrue("Q" in words or "NQ" in words)
                # must not raise anywhere downstream
                split_sql_statements(sql)
                assess_sql(sql)
                _detect_sql_placeholders(sql)

    def test_unterminated_does_not_swallow_semicolon(self):
        self.assertEqual(
            split_sql_statements("SELECT q'[abc; SELECT 2"),
            ["SELECT q'[abc; SELECT 2"],  # the ';' is inside a plain string
        )

    def test_q_word_then_plain_string_splits_after_semicolon(self):
        for sql, risk in (
            ("SELECT q'Qty' FROM t; DELETE FROM t", SqlRisk.DATA_CHANGE),
            ("SELECT q'Quantity' FROM t; DELETE FROM t", SqlRisk.DATA_CHANGE),
            ("SELECT nq'abc' FROM t; DROP TABLE t", SqlRisk.SCHEMA_CHANGE),
        ):
            with self.subTest(sql=sql):
                self.assertEqual(len(split_sql_statements(sql)), 2)
                a = assess_sql(sql)
                self.assertEqual(a.statement_count, 2)
                self.assertEqual(a.risk, risk)

    def test_placeholder_after_non_closed_q_quote_kept(self):
        self.assertEqual(_detect_sql_placeholders("SELECT q'x' FROM t WHERE a = :id"), [":id"])

    def test_closed_q_quote_still_single_string_token(self):
        t = strings("SELECT q'xx' FROM t")
        self.assertEqual([x[1] for x in t], ["q'xx'"])

    def test_unterminated_same_as_old_plain_string_style(self):
        # an unterminated plain string also reads to the end (no error)
        t = toks("SELECT 'abc; SELECT 2")
        self.assertEqual(t[-1][4], len("SELECT 'abc; SELECT 2"))


class TestNotQQuote(unittest.TestCase):
    def test_ac22_words_ending_in_q(self):
        t = toks("SELECT faq FROM t WHERE x = 'a'")
        self.assertEqual(
            [x[1] for x in t if x[0] == "word"], ["SELECT", "FAQ", "FROM", "T", "WHERE", "X"]
        )
        self.assertEqual([x[1] for x in t if x[0] == "string"], ["'a'"])

    def test_ac22_bare_q_and_nq_columns(self):
        t = toks("SELECT nq, 'a;b' FROM t")
        self.assertEqual(t[1][:2], ("word", "NQ"))
        self.assertEqual([x[1] for x in t if x[0] == "string"], ["'a;b'"])
        self.assertEqual(
            split_sql_statements("SELECT nq, 'a;b' FROM t"), ["SELECT nq, 'a;b' FROM t"]
        )

    def test_faq_followed_by_quote_not_q_quote(self):
        # word chars glue: "faq'[a;b]'" -> word FAQ then plain string "'[a;b]'"
        t = toks("SELECT faq'[a;b]' FROM d")
        self.assertEqual(t[1][:2], ("word", "FAQ"))
        self.assertEqual(t[2][:2], ("string", "'[a;b]'"))

    def test_word_ending_nq_followed_by_quote(self):
        t = toks("SELECT xnq'[a;b]' FROM d")
        self.assertEqual(t[1][:2], ("word", "XNQ"))
        self.assertEqual(t[2][0], "string")
        self.assertTrue(t[2][1].startswith("'"))

    def test_underscore_and_digit_prefix(self):
        t = toks("SELECT a_q'[x]' FROM d")
        self.assertEqual(t[1][:2], ("word", "A_Q"))
        t = toks("SELECT 1q'[x]' FROM d")
        self.assertEqual(t[1][0], "number")

    def test_dotted_prefix(self):
        # t.q'[x]'  : "q" after "." starts a word boundary in the scanner;
        # just must not raise and must keep the semicolon rule consistent
        split_sql_statements("SELECT t.q'[x;y]' FROM d")

    def test_other_n_words(self):
        t = toks("SELECT n'a;b' FROM d")  # national string, not q-quote
        self.assertEqual(split_sql_statements("SELECT n'a;b' FROM d"), ["SELECT n'a;b' FROM d"])
        self.assertEqual(t[1][:2], ("word", "N"))
        self.assertEqual(t[2][1], "'a;b'")

    def test_plain_strings_unchanged(self):
        t = toks("SELECT 'it''s; ok' FROM d")
        self.assertEqual([x[1] for x in t if x[0] == "string"], ["'it''s; ok'"])

    def test_q_equals_string_not_q_quote(self):
        sql = "SELECT * FROM t WHERE q='[a;b]'"
        self.assertEqual(split_sql_statements(sql), [sql])
        self.assertEqual([x[1] for x in toks(sql) if x[0] == "string"], ["'[a;b]'"])


class TestInsideLiteralNotInterpreted(unittest.TestCase):
    CONTENT = [
        ("semicolon", "a;b"),
        ("dash comment", "a -- b"),
        ("block comment", "a /* b"),
        ("colon", "a :id b"),
        ("braced", "a {{x}} b"),
        ("single brace", "{x}"),
        ("quote", "it's"),
        ("dq", 'say "hi"'),
        ("multi", " -- :id {{x}} ; /* '"),
        ("newline", "line1\nline2;\n"),
    ]

    def test_ac20_placeholders_ignored(self):
        for name, c in self.CONTENT:
            with self.subTest(name=name):
                sql = f"SELECT q'[{c}]' FROM d"
                self.assertEqual(_detect_sql_placeholders(sql), [])

    def test_ac20_spec_example(self):
        self.assertEqual(_detect_sql_placeholders("SELECT q'[ -- :id {{x}} ]' FROM d"), [])

    def test_ac20_placeholders_after_literal_still_found(self):
        sql = "SELECT q'[ -- :id {{x}} ]' FROM d WHERE a = :id AND b = {{y}}"
        self.assertEqual(_detect_sql_placeholders(sql), [":id", "{{y}}"])

    def test_ac20_placeholders_before_literal_still_found(self):
        sql = "SELECT :a, q'[:b]' FROM d"
        self.assertEqual(_detect_sql_placeholders(sql), [":a"])

    def test_ac20_whole_literal_placeholder_rule_not_triggered(self):
        # plain '...' whole-placeholder is found; q'[..]' is not
        self.assertEqual(_detect_sql_placeholders("SELECT ':id' FROM d"), [":id"])
        self.assertEqual(_detect_sql_placeholders("SELECT q'[:id]' FROM d"), [])
        self.assertEqual(_detect_sql_placeholders("SELECT q'[{{x}}]' FROM d"), [])
        self.assertEqual(_detect_sql_placeholders("SELECT nq'[{x}]' FROM d"), [])

    def test_ac20_comment_inside_not_interpreted(self):
        sql = "SELECT q'[ -- not comment ]' FROM d WHERE a = :id"
        self.assertEqual(_detect_sql_placeholders(sql), [":id"])
        self.assertEqual(len(strings(sql)), 1)
        sql = "SELECT q'[ /* not ]' , :x FROM d"
        self.assertEqual(_detect_sql_placeholders(sql), [":x"])

    def test_real_comment_around_literal_still_comment(self):
        sql = "SELECT q'[a]' -- :c\nFROM d WHERE x = :id"
        self.assertEqual(_detect_sql_placeholders(sql), [":id"])

    def test_split_content_not_separated(self):
        for name, c in self.CONTENT:
            with self.subTest(name=name):
                sql = f"SELECT q'[{c}]' FROM d"
                self.assertEqual(split_sql_statements(sql), [sql.strip()])
                self.assertEqual(assess_sql(sql).statement_count, 1)

    def test_comment_marker_after_literal_in_same_text(self):
        sql = "SELECT q'[--]' FROM d; SELECT 2"
        self.assertEqual(split_sql_statements(sql), ["SELECT q'[--]' FROM d", "SELECT 2"])


class TestSlashLines(unittest.TestCase):
    def test_slash_line_inside_q_quote_not_separator(self):
        sql = "SELECT q'[a\n/\nb]' FROM d"
        self.assertEqual(split_sql_statements(sql), [sql])
        self.assertEqual(assess_sql(sql).statement_count, 1)
        s = strings(_mark_oracle_slash_lines(sql))
        self.assertEqual(len(s), 1)
        self.assertFalse([t for t in toks(_mark_oracle_slash_lines(sql)) if t[0] == "sep"])

    def test_slash_line_crlf_inside_q_quote(self):
        sql = "SELECT q'[a\r\n/\r\nb]' FROM d"
        self.assertEqual(split_sql_statements(sql), [sql])

    def test_slash_line_inside_nq_quote_other_delim(self):
        sql = "SELECT nq'!a\n  /  \nb!' FROM d"
        self.assertEqual(split_sql_statements(sql), [sql])

    def test_slash_line_outside_still_separates(self):
        sql = "SELECT q'[a]' FROM d\n/\nSELECT 2"
        self.assertEqual(split_sql_statements(sql), ["SELECT q'[a]' FROM d", "SELECT 2"])

    def test_slash_inside_and_outside(self):
        sql = "SELECT q'[x\n/\ny]' FROM d\n/\nSELECT 2"
        self.assertEqual(split_sql_statements(sql), ["SELECT q'[x\n/\ny]' FROM d", "SELECT 2"])

    def test_q_quote_containing_slash_line_in_plsql(self):
        sql = "BEGIN\n  v := q'[a\n/\nb]';\nEND;\n/\nSELECT 2"
        parts = split_sql_statements(sql)
        self.assertEqual(len(parts), 2)
        self.assertIn("q'[a\n/\nb]'", parts[0])

    def test_strip_terminator_keeps_q_quote(self):
        self.assertEqual(strip_sql_terminator("SELECT q'[a;]' FROM d;"), "SELECT q'[a;]' FROM d")
        self.assertEqual(strip_sql_terminator("SELECT q'[a;]' FROM d\n/"), "SELECT q'[a;]' FROM d")


class TestAssessAndClassify(unittest.TestCase):
    def test_assess_select_with_q_quote_is_read_only(self):
        a = assess_sql("SELECT q'[DROP TABLE x; DELETE FROM y]' FROM dual")
        self.assertEqual(a.statement_count, 1)
        self.assertEqual(a.risk, SqlRisk.READ_ONLY)

    def test_keywords_inside_literal_not_words(self):
        cmd, risk, _ = _classify_sql_statement("SELECT q'[DELETE INTO FROM]' FROM d")
        self.assertEqual((cmd, risk), ("SELECT", SqlRisk.READ_ONLY))

    def test_select_into_keyword_in_literal_not_seen(self):
        cmd, risk, _ = _classify_sql_statement("SELECT q'[ INTO ]' AS a FROM d")
        self.assertEqual(cmd, "SELECT")
        self.assertEqual(risk, SqlRisk.READ_ONLY)

    def test_update_with_q_quote(self):
        a = assess_sql("UPDATE t SET a = q'[x;y]' WHERE id = 1")
        self.assertEqual(a.statement_count, 1)
        self.assertEqual(a.risk, SqlRisk.DATA_CHANGE)

    def test_two_statements_riskiest_wins(self):
        a = assess_sql("SELECT q'[a;b]' FROM d; DELETE FROM t")
        self.assertEqual(a.statement_count, 2)
        self.assertEqual(a.risk, SqlRisk.DATA_CHANGE)

    def test_literal_first_token_no_keyword(self):
        cmd, risk, _ = _classify_sql_statement("q'[SELECT]'")
        self.assertEqual(cmd, "")
        self.assertEqual(risk, SqlRisk.UNKNOWN)

    def test_unterminated_literal_hides_following_text(self):
        a = assess_sql("SELECT 1 FROM d WHERE a = q'[x; DELETE FROM t")
        self.assertEqual(a.statement_count, 1)
        self.assertEqual(a.risk, SqlRisk.READ_ONLY)


class TestAutoWhere(unittest.TestCase):
    def test_where_keyword_in_literal_ignored(self):
        sql = "SELECT q'[ WHERE x ORDER BY ]' AS a FROM d"
        layout = _sql_where_layout(sql)
        self.assertIsNone(layout.condition)
        self.assertEqual(layout.insert_at, len(sql))

    def test_existing_where_with_q_quote_condition(self):
        sql = "SELECT * FROM d WHERE a = q'[x;y]' ORDER BY 1"
        layout = _sql_where_layout(sql)
        self.assertEqual(sql[layout.condition[0] : layout.condition[1]], "a = q'[x;y]'")
        self.assertEqual(sql[layout.insert_at :], " ORDER BY 1")

    def test_semicolon_in_literal_not_multi_statement(self):
        sql = "SELECT * FROM d WHERE a = q'[x;y]'"
        layout = _sql_where_layout(sql)
        self.assertEqual(layout.insert_at, len(sql))
        self.assertEqual(_where_main_command(sql), "SELECT")

    def test_trailing_semicolon_after_literal(self):
        sql = "SELECT * FROM d WHERE a = q'[x;y]';"
        layout = _sql_where_layout(sql)
        self.assertEqual(layout.insert_at, len(sql) - 1)

    def test_parentheses_in_literal_not_counted(self):
        sql = "SELECT * FROM d WHERE a = q'[(((]'"
        layout = _sql_where_layout(sql)
        self.assertEqual(layout.insert_at, len(sql))

    def test_second_where_in_literal_not_counted(self):
        sql = "SELECT * FROM d WHERE a = q'[ WHERE ]'"
        self.assertIsNotNone(_sql_where_layout(sql).condition)

    def test_main_command_with_literal_first_word_none(self):
        self.assertIsNone(_where_main_command("q'[SELECT]'"))

    def test_slash_line_in_literal_with_auto_where(self):
        sql = "SELECT * FROM d WHERE a = q'[x\n/\ny]'"
        layout = _sql_where_layout(sql)
        self.assertEqual(layout.insert_at, len(sql))


if __name__ == "__main__":
    unittest.main()
