"""Round 26 T16: snapshot of names that T17-T19 move into new modules.

After the split every name must still be reachable from database_connect_gui
(module attribute or DatabaseConnectorGUI attribute).
"""

import unittest

import database_connect_gui as app

SQL_CLASSIFY_NAMES = [
    "SqlRisk",
    "_SQL_RISK_ORDER",
    "SqlAssessment",
    "_mark_oracle_slash_lines",
    "_oracle_q_quote_end",
    "_scan_sql",
    "_detect_sql_placeholders",
    "_is_pg_create_type",
    "_sql_statement_head",
    "_note_body_marker",
    "_sql_body_marks",
    "_begins_transaction",
    "_is_plsql_block",
    "_iter_sql_statements",
    "split_sql_statements",
    "_explain_option_analyze",
    "_classify_sql_statement",
    "strip_sql_terminator",
    "changes_session_state",
    "assess_sql",
    "_WhereLayout",
    "_where_main_index",
    "_where_tail_clause",
    "_sql_where_layout",
    "_where_main_command",
    # kept in the main file
    "ALLOW_MULTI_STATEMENT_SQL",
    "_discard_session_connection",
    "log_suppressed",
]

UI_THEME_NAMES = [
    "UI",
    "UI_FONT",
    "UI_FONT_SM",
    "UI_FONT_SEMI",
    "UI_FONT_LABEL",
    "UI_FONT_TITLE",
    "UI_FONT_MONO",
    "PASSWORD_ICON_SHOW",
    "PASSWORD_ICON_HIDE",
    "_UI_HOVER",
    "DIALOG_TONES",
    "ui_button_style",
    "_rgb",
    "_png_rgba",
    "_sdf_round_rect",
    "_seg_dist",
    "_make_image",
    "_image_rows",
]

SQL_RESET_CLASS_NAMES = [
    "AUTO_WHERE_PARAMETER",
    "IN_COLUMN_PARAMETER",
    "IN_KEY_PREFIX",
    "NOT_IN_KEY_PREFIX",
    "_IN_LIST_KEYWORDS",
    "_IN_LIST_LEAD_WORDS",
    "_MERGE_ON_REASON",
    "_OUTER_ON_REASON",
    "_PLSQL_HEADERS",
    "_PLSQL_HEADER_REASONS",
    "_PLSQL_PREFIX_WORDS",
    "_RESET_AGGREGATE_WORDS",
    "_RESET_CLAUSE_WORDS",
    "_RESET_DDL_OBJECT_WORDS",
    "_RESET_FOLLOW_WORDS",
    "_RESET_FROM_LEVEL_WORDS",
    "_RESET_FROM_NOT_ALIAS",
    "_RESET_OUTER_JOIN_WORDS",
    "_RESET_OWN_LEADS",
    "_RESET_POSITIVE_LEADS",
    "_RESET_UNSAFE_SUBQUERY_WORDS",
    "_RESET_WRITE_COMMANDS",
    "_RESET_WRITE_WORDS",
    "_ROW_COUNT_WORDS",
    "_append_where_conditions",
    "_in_list_close",
    "_in_list_column_start",
    "_in_list_key_parts",
    "_in_list_reset_refusal",
    "_in_list_value_tokens",
    "_reset_parameter_value",
    "_reset_sql_in_lists",
    "_split_sql_values",
    "_sql_column_identifier",
    "_sql_token_display",
]


class ModuleSurfaceTest(unittest.TestCase):
    def test_sql_classify_names_on_module(self):
        missing = [n for n in SQL_CLASSIFY_NAMES if not hasattr(app, n)]
        self.assertEqual(missing, [])

    def test_ui_theme_names_on_module(self):
        missing = [n for n in UI_THEME_NAMES if not hasattr(app, n)]
        self.assertEqual(missing, [])

    def test_sql_reset_names_on_class(self):
        cls = app.DatabaseConnectorGUI
        missing = [n for n in SQL_RESET_CLASS_NAMES if not hasattr(cls, n)]
        self.assertEqual(missing, [])

    def test_reset_helpers_callable_from_class(self):
        cls = app.DatabaseConnectorGUI
        for n in ("_in_list_key_parts", "_reset_sql_in_lists", "_split_sql_values"):
            self.assertTrue(callable(getattr(cls, n)), n)

    def test_sql_functions_callable(self):
        for n in (
            "assess_sql",
            "split_sql_statements",
            "strip_sql_terminator",
            "changes_session_state",
            "ui_button_style",
        ):
            self.assertTrue(callable(getattr(app, n)), n)

    def test_enum_and_dict_types(self):
        self.assertTrue(hasattr(app.SqlRisk, "__members__"))
        self.assertIsInstance(app.UI, dict)
        self.assertIsInstance(app.DIALOG_TONES, dict)


if __name__ == "__main__":
    unittest.main()
