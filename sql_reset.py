"""In-list / auto-WHERE parameter reset logic (no Tk, no database).

Moved out of database_connect_gui.py without logic changes. The mixin holds
constants plus static/class methods only and needs no instance state.
"""

import re
from typing import Optional, Tuple

from sql_classify import (
    _WHERE_SET_OPERATORS,
    _is_plsql_block,
    _scan_sql,
    _sql_where_layout,
    _where_main_command,
)

# A generated IN list starts a new line after this many values: the editor is very
# slow with one huge line
SQL_VALUES_PER_LINE = 100
# A quoted value (kept as it is) or a line break added by join_sql_values
_SQL_VALUE_OR_BREAK_RE = re.compile(r"""('[^']*'|"[^"]*")|,\n""")
# What inside a value would end a comment (CR / LF), or end / open a /* */ one
_SQL_COMMENT_UNSAFE_RE = re.compile(r"[\r\n]|\*/|/\*")
_SQL_COMMENT_GLUE_RE = re.compile(r"(?<=\*)(?=/)|(?<=/)(?=\*)")
# What can start a comment or a quoted text, per database ("" = not known)
_SQL_OPENER_PATTERNS = {
    "": r"--|/\*|['\"`\[]",
    "oracle": r"--|/\*|(?<![A-Za-z0-9_$#])[nN]?[qQ]'|['\"]",
    "postgresql": r"--|/\*|['\"]|(?<![A-Za-z0-9_$])\$(?:[A-Za-z_]\w*)?\$",
    # MySQL: also "--x", /*! and /*+, which the server reads as code but the app's
    # statement splitter as comments
    "mysql": r"--|#|/\*|['\"`]",
    "microsoft sql server": r"--|/\*|['\"\[]",
}
_SQL_OPENER_RES = {name: re.compile(text) for name, text in _SQL_OPENER_PATTERNS.items()}
_SQL_BLOCK_MARK_RE = re.compile(r"/\*|\*/")


def join_sql_values(tokens: list) -> str:
    """SQL value tokens -> "a, b, c", on a new line every SQL_VALUES_PER_LINE values."""
    return ",\n".join(
        ", ".join(tokens[start : start + SQL_VALUES_PER_LINE])
        for start in range(0, len(tokens), SQL_VALUES_PER_LINE)
    )


def _quoted_end(sql: str, start: int, closer: str, backslash: bool, doubled: bool = False) -> int:
    """Index after the quote closing the text that starts at `start`, or len + 1.
    doubled: two closers in a row are one character of the text (SQL Server ]])."""
    i = start
    while i < len(sql):
        if backslash and sql[i] == "\\":
            i += 2
            continue
        if doubled and sql.startswith(closer * 2, i):
            i += 2
            continue
        if sql.startswith(closer, i):
            return i + len(closer)
        i += 1
    return len(sql) + 1


def _in_sql_comment(sql: str, position: int, db_type: Optional[str] = None) -> bool:
    """True when text put into sql at `position` would be part of a comment, read
    the way the database `db_type` reads quotes and comments."""
    kind = str(db_type or "").strip().lower()
    kind = "mysql" if kind == "mariadb" else kind
    opener = _SQL_OPENER_RES.get(kind, _SQL_OPENER_RES[""])
    i = 0
    while True:
        match = opener.search(sql, i)
        if match is None or match.start() >= position:
            return False
        token, start = match.group(), match.end()
        if token in ("--", "#"):
            breaks = "\n" if kind == "mysql" else "\r\n"
            ends = [at for at in (sql.find(char, start) for char in breaks) if at >= 0]
            if not ends or position <= min(ends):
                return True
            i = min(ends)
            continue
        if token == "/*":
            depth, i = 1, start
            while depth:
                mark = _SQL_BLOCK_MARK_RE.search(sql, i)
                if mark is None:
                    return True
                if mark.group() == "*/":
                    depth -= 1
                elif kind in ("postgresql", "microsoft sql server"):
                    depth += 1
                i = mark.end()
            if position < i:
                return True
            continue
        if token.startswith("$"):
            close = sql.find(token, start)
            close = len(sql) if close < 0 else close
            if position <= close:  # a function body has its own comments
                return _in_sql_comment(sql[start:close], position - start, db_type)
            i = close + len(token)
            continue
        if token.endswith("'") and len(token) > 1:  # Oracle q'[...]'
            delimiter = sql[start : start + 1]
            closer = {"[": "]", "{": "}", "(": ")", "<": ">"}.get(delimiter, delimiter) + "'"
            i = _quoted_end(sql, start + 1, closer, False)
        else:
            backslash = kind == "mysql" and token in "'\""
            if kind == "postgresql" and token == "'":  # E'...' reads backslashes
                before = sql[max(match.start() - 2, 0) : match.start()]
                backslash = re.search(r"(?<![A-Za-z0-9_$])[eE]$", before) is not None
            closer = "]" if token == "[" else token
            doubled = token == "[" and kind == "microsoft sql server"
            i = _quoted_end(sql, start, closer, backslash, doubled)
        if position < i:
            return False  # inside quoted text, not a comment


def sql_values_need_fit(sql_values: str) -> bool:
    """True when fit_sql_values could change sql_values somewhere."""
    return _SQL_COMMENT_UNSAFE_RE.search(str(sql_values)) is not None


def fit_sql_values(sql: str, position: int, sql_values: str, db_type: Optional[str] = None) -> str:
    """sql_values as it may be put into sql at `position`.

    In a comment the list is one line, and a CR / LF or "*/" inside a value
    cannot end the comment. Elsewhere the values are never changed (see
    fit_list_breaks for the line breaks between them).
    """
    if sql_values_need_fit(sql_values) and _in_sql_comment(sql, position, db_type):
        flat = _one_line_list(sql_values)
        flat = re.sub(r"\r\n|\r|\n", " ", flat)
        return _SQL_COMMENT_GLUE_RE.sub(" ", flat)
    return fit_list_breaks(sql, position, sql_values, db_type)


def _one_line_list(sql_values: str) -> str:
    """Take out the line breaks join_sql_values put between values."""
    return _SQL_VALUE_OR_BREAK_RE.sub(lambda match: match.group(1) or ", ", sql_values)


def fit_list_breaks(
    sql: str, position: int, sql_values: str, db_type: Optional[str] = None
) -> str:
    """sql_values, on one line where a line break between values would change sql:
    after "--" or "#" on the same line (whatever the quotes before say: databases
    read them differently) and inside a comment, string or quoted identifier."""
    if ",\n" not in sql_values:
        return sql_values
    line = sql[sql.rfind("\n", 0, position) + 1 : position]
    if "#" not in line and "--" not in line:
        # Code put at `position` is a token of its own only outside comments / quotes
        last = None
        for last in _scan_sql(sql[:position] + "{", db_type):
            pass
        if last is not None and last[3] == position:
            return sql_values
    return _one_line_list(sql_values)


class SqlInListResetMixin:
    # Marker stored as the "parameter" of an auto WHERE condition built from
    # an Excel column name (key = "WHERE <column>")
    AUTO_WHERE_PARAMETER = "__AUTO_WHERE__"
    # Marker for "replace the IN (...) list of a named column" (key = "IN <column>")
    IN_COLUMN_PARAMETER = "__IN_COLUMN__"

    # Parameter-key prefixes of an IN-list parameter: "IN <column>" (the first
    # `<column> IN (...)`, as before) and "NOT IN <column>" (the first NOT IN list)
    IN_KEY_PREFIX = "IN "
    NOT_IN_KEY_PREFIX = "NOT IN "

    @classmethod
    def _in_list_key_parts(cls, key):
        """Parameter key -> (column, negated)."""
        if key.startswith(cls.NOT_IN_KEY_PREFIX):
            return key[len(cls.NOT_IN_KEY_PREFIX) :], True
        return key[len(cls.IN_KEY_PREFIX) :], False

    @classmethod
    def _replace_column_in_list(
        cls,
        sql,
        column,
        sql_values,
        negated=False,
        place=fit_sql_values,
        db_type: Optional[str] = None,
    ):
        """Replace the values of the first `<column> IN (...)` list in sql
        (negated=True: the first `<column> NOT IN (...)` list)."""
        wanted = re.sub(r"\s+", "", column).lower()
        for item in cls._detect_sql_in_lists_ex(sql, db_type):
            if item["column"].lower() == wanted and item["negated"] == negated:
                start, end = item["vals_span"]
                values = place(sql, start, sql_values)
                return sql[:start] + values + sql[end:]
        kind = "NOT IN" if negated else "IN"
        raise ValueError(f"SQL template no longer contains {column} {kind} (...)")

    @staticmethod
    def _sql_column_identifier(column_name, db_type: Optional[str] = None):
        """Excel header -> SQL column (quoted only if it is not a plain name;
        MySQL uses backticks, other databases double quotes)."""
        column_name = str(column_name).strip()
        if re.fullmatch(r"[A-Za-z_][A-Za-z0-9_$#]*(\.[A-Za-z_][A-Za-z0-9_$#]*)*", column_name):
            return column_name
        if db_type == "MySQL":
            return "`" + column_name.replace("`", "``") + "`"
        return '"' + column_name.replace('"', '""') + '"'

    @staticmethod
    def _append_where_conditions(sql, conditions, db_type: Optional[str] = None):
        """Add "<column> IN (...)" conditions to the main statement's WHERE.

        An existing top-level WHERE condition is wrapped in parentheses (so an
        OR inside it cannot widen the result); new conditions go before
        GROUP BY / ORDER BY / ... and before a trailing ';' or '/' line.
        A condition with no values (all reset in an UPDATE / DELETE) becomes
        1=0, so the statement affects no row instead of more rows.
        Raises ValueError (from _sql_where_layout) when the place is not certain.
        """
        if not conditions:
            return sql
        layout = _sql_where_layout(sql, db_type)
        added = "\nAND ".join(
            f"{column} IN ({sql_values})" if str(sql_values).strip() else "1=0"
            for column, sql_values in conditions
        )
        if layout.condition is not None:
            start, end = layout.condition
            return sql[:start] + "(" + sql[start:end] + ")" + "\nAND " + added + sql[end:]
        at = layout.insert_at
        return sql[:at] + "\nWHERE " + added + sql[at:]

    @classmethod
    def _reset_parameter_value(
        cls, sql_template, parameter, remaining, db_type: Optional[str] = None
    ):
        """Parameter entry after a Reset left `remaining` SQL tokens, or None
        when the parameter goes back to its placeholder.

        An Auto WHERE column left with no values in an UPDATE / DELETE (or a
        statement whose type cannot be told) stays as an empty entry, which
        _append_where_conditions renders as 1=0: dropping it would widen the
        statement. In a SELECT the condition is dropped as before.
        """
        if remaining:
            return (parameter, join_sql_values(remaining))
        if parameter == cls.AUTO_WHERE_PARAMETER and _where_main_command(sql_template, db_type) != "SELECT":
            return (parameter, "")
        return None

    @staticmethod
    def _split_sql_values(sql_values):
        """Split "'a', 'O''Brien', 12" into its SQL tokens (quotes kept)."""
        tokens, current, in_quote, i = [], [], False, 0
        text = str(sql_values or "")
        while i < len(text):
            char = text[i]
            if in_quote:
                current.append(char)
                if char == "'":
                    if i + 1 < len(text) and text[i + 1] == "'":
                        current.append("'")
                        i += 1
                    else:
                        in_quote = False
            elif char == "'":
                in_quote = True
                current.append(char)
            elif char == ",":
                token = "".join(current).strip()
                if token:
                    tokens.append(token)
                current = []
            else:
                current.append(char)
            i += 1
        token = "".join(current).strip()
        if token:
            tokens.append(token)
        return tokens

    @staticmethod
    def _sql_token_display(token):
        """SQL token -> value text shown to the user ('O''Brien' -> O'Brien)."""
        if len(token) >= 2 and token.startswith("'") and token.endswith("'"):
            return token[1:-1].replace("''", "'")
        return token

    # SQL keywords never taken as an IN-list column name
    _IN_LIST_KEYWORDS = frozenset(
        {
            "SELECT",
            "FROM",
            "WHERE",
            "AND",
            "OR",
            "NOT",
            "IN",
            "ON",
            "CASE",
            "WHEN",
            "THEN",
            "ELSE",
            "END",
            "HAVING",
            "BY",
            "IS",
            "NULL",
            "EXISTS",
            "BETWEEN",
            "LIKE",
            "AS",
            "DISTINCT",
            "ALL",
            "ANY",
            "SOME",
            "UNION",
            "JOIN",
            "SET",
            "VALUES",
            "WITH",
            "GROUP",
            "ORDER",
            "INTERSECT",
            "EXCEPT",
            "MINUS",
            "IF",
            "ELSIF",
            "WHILE",
        }
    )
    # Tokens allowed right before an IN-list column (besides the SQL start,
    # "(" and ","): anything else, e.g. `1 - n IN (5)`, makes the column part
    # of a larger expression, so the list is not detected. IF / ELSIF / WHILE
    # (PL/SQL conditions) are detected so the dialog can say why they are refused.
    _IN_LIST_LEAD_WORDS = frozenset(
        {
            "NOT",
            "AND",
            "OR",
            "WHERE",
            "WHEN",
            "ON",
            "HAVING",
            "IF",
            "ELSIF",
            "WHILE",
        }
    )

    @classmethod
    def _is_name_token(cls, token: tuple) -> bool:
        """A column-name part: a non-keyword word or a quoted identifier."""
        if token[0] == "word":
            return token[1] not in cls._IN_LIST_KEYWORDS
        return token[0] == "ident"

    @classmethod
    def _is_in_list_lead(cls, token: Optional[tuple]) -> bool:
        """True when token (None = SQL start) may come right before a column."""
        if token is None:
            return True
        if token[0] == "punct":
            return token[1] in ("(", ",")
        return token[0] == "word" and token[1] in cls._IN_LIST_LEAD_WORDS

    @classmethod
    def _in_list_column_start(cls, tokens: list, in_index: int) -> Optional[int]:
        """Index of the first token of the (dotted) column before
        `[NOT] IN` at in_index, or None when there is no plain column or the
        column is part of a larger expression (`1 - n IN (`)."""
        index = in_index - 1
        if index >= 0 and cls._is_not_word(tokens[index]):
            index -= 1
        if index < 0 or not cls._is_name_token(tokens[index]):
            return None
        while (
            index >= 2
            and tokens[index - 1][:2] == ("punct", ".")
            and cls._is_name_token(tokens[index - 2])
        ):
            index -= 2
        if not cls._is_in_list_lead(tokens[index - 1] if index > 0 else None):
            return None
        return index

    @staticmethod
    def _in_list_value_tokens(
        sql: str, tokens: list, open_index: int, close_index: int
    ) -> Optional[list]:
        """Value texts of the list between tokens[open_index] '(' and
        tokens[close_index] ')', split on ',' tokens of _scan_sql, so commas
        in comments and strings never split a value. Comments between values
        are dropped. None (skip the list) when it is empty, a subquery
        (SELECT / WITH), has an empty value or a comment inside a value."""
        inner = tokens[open_index + 1 : close_index]
        if not inner or (inner[0][0] == "word" and inner[0][1] in ("SELECT", "WITH")):
            return None
        groups, current = [], []
        for token in inner:
            if token[:2] == ("punct", ","):
                groups.append(current)
                current = []
            else:
                current.append(token)
        groups.append(current)
        values = []
        for group in groups:
            if not group:
                return None
            if any(sql[a[4] : b[3]].strip() for a, b in zip(group, group[1:])):
                return None  # a comment inside one value
            values.append(sql[group[0][3] : group[-1][4]])
        return values

    @staticmethod
    def _in_list_close(tokens: list, open_index: int) -> Optional[int]:
        """Index of the ')' closing tokens[open_index], or None when the list
        has nested parentheses or is not closed."""
        depth = tokens[open_index][2]
        for index in range(open_index + 1, len(tokens)):
            kind, value = tokens[index][0], tokens[index][1]
            if kind == "punct" and value == "(":
                return None
            if kind == "punct" and value == ")" and tokens[index][2] == depth:
                return index
        return None

    @classmethod
    def _detect_sql_in_lists(cls, sql, db_type: Optional[str] = None):
        """_detect_sql_in_lists_ex without the "negated" key."""
        return [
            {key: value for key, value in item.items() if key != "negated"}
            for item in cls._detect_sql_in_lists_ex(sql, db_type)
        ]

    @classmethod
    def _detect_sql_in_lists_ex(cls, sql, db_type: Optional[str] = None):
        """Find literal `<column> [NOT] IN (<values>)` lists in SQL that has
        no tracked Excel parameters.

        Uses _scan_sql tokens, so text inside comments and string literals is
        never detected, and a comment between the column and IN is skipped.
        """
        sql = sql or ""
        tokens = list(_scan_sql(sql, db_type))
        found = []
        for index, token in enumerate(tokens):
            if token[:2] != ("punct", "(") or index == 0 or tokens[index - 1][:2] != ("word", "IN"):
                continue
            column_index = cls._in_list_column_start(tokens, index - 1)
            close_index = cls._in_list_close(tokens, index)
            if column_index is None or close_index is None:
                continue
            vals_span = (token[4], tokens[close_index][3])
            values = cls._in_list_value_tokens(sql, tokens, index, close_index)
            if not values:
                continue
            values_tokens = list(dict.fromkeys(values))
            column_end = index - 1
            negated = cls._is_not_word(tokens[column_end - 1])
            if negated:
                column_end -= 1
            found.append(
                {
                    "negated": negated,
                    "column": "".join(sql[t[3] : t[4]] for t in tokens[column_index:column_end]),
                    "span": (tokens[column_index][3], tokens[close_index][4]),
                    "vals_span": vals_span,
                    "tokens": values_tokens,
                }
            )
        return found

    @staticmethod
    def _is_not_word(token: Optional[tuple]) -> bool:
        return token is not None and token[0] == "word" and token[1] == "NOT"

    # Reset (detected mode) of an IN list nested in parentheses is allowed only
    # when every enclosing level provably keeps "fewer values -> fewer rows".
    # Leads (besides the SQL start, "(" and ",") of a positive group / predicate
    _RESET_POSITIVE_LEADS = frozenset({"AND", "OR", "WHERE", "WHEN", "ON", "HAVING"})
    # Leads of a nested list's own predicate inside its subquery / group
    _RESET_OWN_LEADS = frozenset({"AND", "OR", "WHERE", "ON"})
    # Words that may follow a positive group: it is not compared or computed with
    _RESET_FOLLOW_WORDS = frozenset(
        {
            "AND",
            "OR",
            "GROUP",
            "ORDER",
            "HAVING",
            "UNION",
            "INTERSECT",
            "MINUS",
            "EXCEPT",
            "FETCH",
            "LIMIT",
            "OFFSET",
            "RETURNING",
            "FOR",
            "WINDOW",
            "CONNECT",
            "START",
            "WHERE",
            "JOIN",
            "INNER",
            "LEFT",
            "RIGHT",
            "FULL",
            "CROSS",
            "NATURAL",
        }
    )
    # Clause words: the nearest one before a token tells which clause it is in
    _RESET_CLAUSE_WORDS = frozenset(
        {
            "SELECT",
            "FROM",
            "WHERE",
            "ON",
            "HAVING",
            "SET",
            "GROUP",
            "ORDER",
            "USING",
            "VALUES",
            "INTO",
            "CONNECT",
            "START",
            "RETURNING",
            "UPDATE",
            "DELETE",
            "MERGE",
            "INSERT",
            "WITH",
            "UNION",
            "INTERSECT",
            "MINUS",
            "EXCEPT",
            "FETCH",
            "LIMIT",
            "OFFSET",
            "WINDOW",
        }
    )
    # Words in a subquery that make its rows depend on other rows (not monotone)
    _RESET_UNSAFE_SUBQUERY_WORDS = frozenset(
        {
            "GROUP",
            "HAVING",
            "ROWNUM",
            "LIMIT",
            "FETCH",
            "OFFSET",
            "TOP",
            "CONNECT",
            "START",
        }
    )
    _RESET_AGGREGATE_WORDS = frozenset(
        {
            "COUNT",
            "SUM",
            "MIN",
            "MAX",
            "AVG",
            "LISTAGG",
            "MEDIAN",
            "STDDEV",
            "VARIANCE",
            "GROUP_CONCAT",
            "STRING_AGG",
            "ARRAY_AGG",
            "ROW_NUMBER",
            "RANK",
            "DENSE_RANK",
            "FIRST_VALUE",
            "LAST_VALUE",
            "LAG",
            "LEAD",
            "NTILE",
            "OVER",
            "KEEP",
        }
    )

    @staticmethod
    def _token_before(tokens: list, index: int) -> Optional[tuple]:
        return tokens[index - 1] if index > 0 else None

    @staticmethod
    def _is_word(token: Optional[tuple], words) -> bool:
        return token is not None and token[0] == "word" and token[1] in words

    @staticmethod
    def _matching_close(tokens: list, open_index: int) -> Optional[int]:
        """Index of the ")" closing tokens[open_index], or None."""
        depth = tokens[open_index][2]
        for index in range(open_index + 1, len(tokens)):
            if tokens[index][:2] == ("punct", ")") and tokens[index][2] == depth:
                return index
        return None

    @staticmethod
    def _enclosing_parens(tokens: list, index: int) -> list:
        """Indexes of the unclosed "(" before tokens[index], innermost first."""
        found, balance = [], 0
        for at in range(index - 1, -1, -1):
            if tokens[at][:2] == ("punct", ")"):
                balance += 1
            elif tokens[at][:2] == ("punct", "("):
                if balance:
                    balance -= 1
                else:
                    found.append(at)
        return found

    @classmethod
    def _clause_before(cls, tokens: list, index: int) -> Optional[int]:
        """Index of the clause word (WHERE, ON, SELECT, ...) tokens[index] is in.
        Enclosing parentheses that are not a subquery are looked through."""
        balance = 0
        for at in range(index - 1, -1, -1):
            kind, value = tokens[at][0], tokens[at][1]
            if (kind, value) == ("punct", ")"):
                balance += 1
            elif (kind, value) == ("punct", "("):
                balance = max(0, balance - 1)
            elif not balance and kind == "word" and value in cls._RESET_CLAUSE_WORDS:
                return at
        return None

    @classmethod
    def _is_outer_join_on(cls, tokens: list, on_index: int) -> bool:
        """True unless the ON at on_index provably belongs to a plain / INNER JOIN."""
        balance = 0
        for at in range(on_index - 1, -1, -1):
            kind, value = tokens[at][0], tokens[at][1]
            if (kind, value) == ("punct", ")"):
                balance += 1
            elif (kind, value) == ("punct", "("):
                if not balance:
                    return True
                balance -= 1
            elif not balance and kind == "word" and value == "JOIN":
                if cls._is_word(cls._token_before(tokens, at), cls._RESET_OUTER_JOIN_WORDS):
                    return True
                # an inner join, but a later RIGHT / FULL JOIN (or an earlier
                # outer join) of the same FROM can turn it into an anti-join
                return cls._from_has_outer_join(tokens, on_index)
            elif not balance and kind == "word" and value in cls._RESET_CLAUSE_WORDS:
                return True  # ON of MERGE or an unknown shape
        return True

    _RESET_OUTER_JOIN_WORDS = ("LEFT", "RIGHT", "FULL", "OUTER")

    @classmethod
    def _from_has_outer_join(cls, tokens: list, on_index: int) -> bool:
        """True when the FROM that the ON at on_index belongs to (same
        parentheses level) has any LEFT / RIGHT / FULL / OUTER JOIN."""
        depth = tokens[on_index][2]
        start = on_index
        while start > 0 and not (
            tokens[start - 1][2] < depth
            or cls._is_word(tokens[start - 1], ("FROM",))
            and tokens[start - 1][2] == depth
        ):
            start -= 1
        for at in range(start, len(tokens)):
            kind, value, level = tokens[at][:3]
            if level < depth or kind in ("semi", "sep"):
                break  # the ")" closing this level / the end of the statement
            if level != depth or kind != "word":
                continue
            if value in cls._RESET_CLAUSE_WORDS and value not in ("ON", "USING"):
                break  # WHERE / GROUP / UNION ...: the end of this FROM
            if value == "JOIN" and cls._is_word(
                cls._token_before(tokens, at), cls._RESET_OUTER_JOIN_WORDS
            ):
                return True
        return False

    @classmethod
    def _inside_case(cls, tokens: list, index: int) -> bool:
        """True when tokens[index] lies in a CASE expression that is still
        open at its own parentheses level (looking back to the clause word or
        the enclosing "(")."""
        balance = ends = 0
        for at in range(index - 1, -1, -1):
            kind, value = tokens[at][0], tokens[at][1]
            if (kind, value) == ("punct", ")"):
                balance += 1
            elif (kind, value) == ("punct", "("):
                if not balance:
                    return False
                balance -= 1
            elif balance or kind != "word":
                continue
            elif value == "END":
                ends += 1
            elif value == "CASE":
                if not ends:
                    return True
                ends -= 1
            elif value in cls._RESET_CLAUSE_WORDS:
                return False
        return False

    @classmethod
    def _is_positive_lead(cls, token: Optional[tuple]) -> bool:
        if token is None:
            return True
        if token[0] == "punct":
            return token[1] in ("(", ",")
        return cls._is_word(token, cls._RESET_POSITIVE_LEADS)

    @classmethod
    def _is_positive_follow(cls, token: Optional[tuple]) -> bool:
        if token is None or token[0] in ("semi", "sep"):
            return True
        if token[0] == "punct":
            return token[1] == ")"
        return cls._is_word(token, cls._RESET_FOLLOW_WORDS)

    _MERGE_ON_REASON = (
        "in the MERGE ON condition (removing values can change which rows "
        "are matched / inserted)"
    )
    _OUTER_ON_REASON = "in the ON condition of an outer (LEFT / RIGHT / FULL) JOIN"

    @classmethod
    def _is_merge_on(cls, tokens: list, on_index: int) -> bool:
        """True when the ON at on_index is the ON of MERGE ... USING src ON."""
        balance = 0
        for at in range(on_index - 1, -1, -1):
            kind, value = tokens[at][0], tokens[at][1]
            if (kind, value) == ("punct", ")"):
                balance += 1
            elif (kind, value) == ("punct", "("):
                if not balance:
                    return False
                balance -= 1
            elif not balance and kind == "word" and value == "JOIN":
                return False
            elif not balance and kind == "word" and value in cls._RESET_CLAUSE_WORDS:
                return value == "USING" and any(cls._is_word(t, ("MERGE",)) for t in tokens[:at])
        return False

    @classmethod
    def _on_refusal(cls, tokens: list, on_index: int) -> Optional[str]:
        """Why a list in the ON at on_index may not be reset, or None."""
        if cls._is_merge_on(tokens, on_index):
            return cls._MERGE_ON_REASON
        if cls._is_outer_join_on(tokens, on_index):
            return cls._OUTER_ON_REASON
        return None

    @classmethod
    def _positive_clause_refusal(cls, tokens: list, index: int) -> Optional[str]:
        """Why tokens[index] is not in a WHERE / inner-JOIN ON condition, or None."""
        clause = cls._clause_before(tokens, index)
        word = tokens[clause][1] if clause is not None else None
        if word == "ON":
            reason = cls._on_refusal(tokens, clause)
            if reason:
                return reason
        if word not in ("WHERE", "ON"):
            return f"in a {word or 'non-WHERE'} clause, not a WHERE / JOIN ON condition"
        return None

    @classmethod
    def _subquery_body_refusal(
        cls, tokens: list, open_index: int, close_index: int, list_index: int
    ) -> Optional[str]:
        """Why removing rows inside this subquery could add rows outside, or None."""
        depth = tokens[open_index][2] + 1
        for at in range(open_index + 1, close_index):
            kind, value, level = tokens[at][:3]
            if kind != "word":
                continue
            if level == depth and value in ("MINUS", "EXCEPT", "INTERSECT") and at < list_index:
                return f"inside a subquery with {value} before it"
            if level == depth and value in cls._RESET_UNSAFE_SUBQUERY_WORDS:
                return f"inside a subquery that uses {value}"
            if value in cls._RESET_AGGREGATE_WORDS and (
                value == "OVER" or tokens[at + 1][:2] == ("punct", "(")
            ):
                return f"inside a subquery that uses {value}"
        return None

    @classmethod
    def _enclosing_paren_refusal(
        cls, tokens: list, open_index: int, list_index: int, scope: Optional[Tuple[int, int]] = None
    ) -> Optional[str]:
        """Why the "(" at open_index is not a provably positive level, or None.

        Positive: `col IN (subquery)`, `EXISTS (subquery)` or a grouping "("
        after a lead (start, "(", ",", AND, OR, WHERE, WHEN, ON, HAVING), none
        of them after NOT or inside an open CASE, not followed by a
        comparison / operator, in a WHERE / inner-JOIN ON condition (no outer
        join anywhere in that FROM), and a subquery without MINUS /
        EXCEPT / INTERSECT before the list, grouping, aggregates or row limits.

        `scope` (start, end) of the statement is given only for UPDATE /
        DELETE / INSERT / MERGE: then an inline view / parenthesised join in
        an inner-joined FROM (_from_item_refusal) and a WITH (CTE) body used
        only in positive places (_cte_refusal) are positive too.
        """
        close_index = cls._matching_close(tokens, open_index)
        if close_index is None:
            return "inside unbalanced parentheses"
        if cls._inside_case(tokens, open_index):
            return "inside a CASE expression"
        prev = cls._token_before(tokens, open_index)
        is_query = cls._is_word(tokens[open_index + 1], ("SELECT", "WITH"))
        if cls._is_word(prev, ("ON",)) and cls._is_merge_on(tokens, open_index - 1):
            return cls._MERGE_ON_REASON
        if cls._is_from_item(tokens, open_index):
            if scope is not None:
                return cls._from_item_refusal(tokens, open_index, close_index, list_index, is_query)
            what = "an inline view" if is_query else "a parenthesised join"
            return (
                f"inside {what} after {prev[1]} (only UPDATE / DELETE / INSERT / MERGE "
                "can reset one)"
            )
        if cls._is_word(prev, ("AS",)):
            info = cls._cte_info(tokens, open_index)
            if info is not None:
                if scope is None:
                    return (
                        f"inside the WITH (CTE) body of {info['cte']['name']} "
                        "(only UPDATE / DELETE / INSERT / MERGE can reset one)"
                    )
                return cls._cte_refusal(tokens, info, list_index, scope)
        if cls._is_word(prev, ("IN",)):
            if cls._is_not_word(cls._token_before(tokens, open_index - 1)):
                return "inside NOT IN (subquery)"
            column = cls._in_list_column_start(tokens, open_index - 1)
            if column is None or not is_query:
                return "inside an IN (...) that is not `column IN (subquery)`"
            lead = cls._token_before(tokens, column)
            if cls._is_not_word(lead):
                return "inside NOT column IN (subquery)"
        elif cls._is_word(prev, ("EXISTS",)):
            lead = cls._token_before(tokens, open_index - 1)
            if cls._is_not_word(lead):
                return "inside NOT EXISTS (subquery)"
            if not is_query:
                return "inside EXISTS without a subquery"
        else:
            lead = prev
            if cls._is_not_word(lead):
                return "inside NOT (...)"
            if cls._is_word(lead, ("ALL", "ANY", "SOME")):
                return f"inside a quantified comparison ({lead[1]} (subquery))"
            if is_query and cls._is_positive_lead(lead):
                return "inside a compared scalar subquery (its result is compared or computed with)"
            if is_query and lead[0] != "word":
                return f"inside a compared scalar subquery (after {lead[1]})"
            if is_query:
                return f"inside a subquery after {lead[1]} (not in a WHERE condition)"
        if not cls._is_positive_lead(lead):
            return "inside parentheses used in a comparison, function or expression"
        follow = tokens[close_index + 1] if close_index + 1 < len(tokens) else None
        if not cls._is_positive_follow(follow):
            return "inside parentheses whose result is compared or used in an expression"
        reason = cls._positive_clause_refusal(tokens, open_index)
        if reason or not is_query:
            return reason
        return cls._subquery_body_refusal(tokens, open_index, close_index, list_index)

    @classmethod
    def _nested_own_refusal(cls, tokens: list, column: int, open_index: int) -> Optional[str]:
        """Why a nested list's own predicate is not a plain condition, or None."""
        if cls._inside_case(tokens, column):
            return "inside a CASE expression"
        lead = cls._token_before(tokens, column)
        if cls._is_not_word(lead):
            lead = cls._token_before(tokens, column - 1)
        if not (
            lead is not None
            and (lead[:2] == ("punct", "(") or cls._is_word(lead, cls._RESET_OWN_LEADS))
        ):
            return "part of a CASE, function or expression"
        reason = cls._positive_clause_refusal(tokens, column)
        if reason:
            return reason
        close_index = cls._matching_close(tokens, open_index)
        if close_index is None:
            return "inside unbalanced parentheses"
        follow = tokens[close_index + 1] if close_index + 1 < len(tokens) else None
        if not cls._is_positive_follow(follow):
            return "compared or used in an expression"
        return None

    @classmethod
    def _is_pure_select(
        cls, sql: str, tokens: list, db_type: Optional[str] = None
    ) -> bool:
        """True for one plain SELECT (optionally WITH ... SELECT) that writes
        nothing: not INSERT ... SELECT, MERGE, CREATE TABLE AS, SELECT INTO,
        several statements, or a statement whose type cannot be told."""
        body = list(tokens)
        while body and body[-1][0] in ("semi", "sep"):
            body.pop()
        if any(t[0] in ("semi", "sep") for t in body):
            return False
        if _where_main_command(sql, db_type) != "SELECT":
            return False
        return not any(cls._is_word(t, cls._RESET_WRITE_WORDS) for t in body)

    # Words that make a statement more than a read (any depth, fail safe)
    _RESET_WRITE_WORDS = frozenset(
        {
            "INSERT",
            "UPDATE",
            "DELETE",
            "MERGE",
            "CREATE",
            "INTO",
            "TRUNCATE",
            "DROP",
            "ALTER",
        }
    )

    @classmethod
    def _statement_level_refusal(
        cls, tokens: list, top_index: int, start: int = 0, end: Optional[int] = None
    ) -> Optional[str]:
        """Why a list at depth-0 position top_index (the list itself or its
        outermost "(") could add rows through the statement's own query, or
        None: its SELECT branch comes after MINUS / EXCEPT, or that branch has
        a HAVING after it (rows removed before GROUP BY change the groups).
        Only tokens of the statement [start, end) are looked at."""
        end = len(tokens) if end is None else end
        for at in range(top_index - 1, start - 1, -1):
            if tokens[at][2] == 0 and cls._is_word(tokens[at], ("MINUS", "EXCEPT")):
                return f"in a query after {tokens[at][1]} (rows it no longer removes come back)"
        for at in range(top_index + 1, end):
            if tokens[at][2] != 0:
                continue
            if cls._is_word(tokens[at], _WHERE_SET_OPERATORS):
                break
            if cls._is_word(tokens[at], ("HAVING",)):
                return (
                    "in a query with GROUP BY ... HAVING "
                    "(fewer rows can change which groups match)"
                )
        return None

    @classmethod
    def _whitelist_refusal(
        cls,
        tokens: list,
        column: int,
        open_index: int,
        enclosing: list,
        scope: Optional[Tuple[int, int]] = None,
    ) -> Optional[str]:
        """Nested: the list's own predicate and every enclosing level must be
        provably positive. Top level: not inside a CASE, not in the ON of an
        outer JOIN (or of an inner JOIN in a FROM with any outer join) or of
        MERGE. `scope`: see _enclosing_paren_refusal."""
        if enclosing:
            reason = cls._nested_own_refusal(tokens, column, open_index)
            for paren in enclosing:
                if reason:
                    break
                reason = cls._enclosing_paren_refusal(tokens, paren, column, scope)
            return reason
        if cls._inside_case(tokens, column):
            return "inside a CASE expression"
        clause = cls._clause_before(tokens, column)
        if clause is not None and tokens[clause][1] == "ON":
            return cls._on_refusal(tokens, clause)
        return None

    # ---- FROM items: inline views and parenthesised joins (R2-T-fix2) ------
    # Words at a FROM level that make its rows depend on other rows
    _RESET_FROM_LEVEL_WORDS = frozenset(
        {
            "APPLY",
            "LATERAL",
            "PIVOT",
            "UNPIVOT",
            "MATCH_RECOGNIZE",
        }
    )
    # Words after a FROM item that are not an alias
    _RESET_FROM_NOT_ALIAS = frozenset(
        {
            "PIVOT",
            "UNPIVOT",
            "MATCH_RECOGNIZE",
            "SAMPLE",
            "TABLESAMPLE",
            "PARTITION",
            "MODEL",
            "OUTER",
        }
    )

    @classmethod
    def _is_from_item(cls, tokens: list, index: int) -> bool:
        """True when tokens[index] (a "(" or a name) starts an item of a FROM
        list: right after FROM (not IS DISTINCT FROM), after JOIN, or after
        a "," of a FROM clause."""
        prev = cls._token_before(tokens, index)
        if cls._is_word(prev, ("JOIN",)):
            return True
        if cls._is_word(prev, ("FROM",)):
            return not cls._is_word(cls._token_before(tokens, index - 1), ("DISTINCT",))
        if prev is not None and prev[:2] == ("punct", ","):
            clause = cls._clause_before(tokens, index)
            return clause is not None and tokens[clause][1] == "FROM"
        return False

    @staticmethod
    def _level_range(tokens: list, index: int) -> Tuple[int, int]:
        """(start, end) of the tokens at tokens[index]'s parentheses level
        (deeper tokens included), stopping at ";" / "/"."""
        depth = tokens[index][2]
        start = index
        while (
            start > 0
            and tokens[start - 1][2] >= depth
            and tokens[start - 1][0] not in ("semi", "sep")
        ):
            start -= 1
        end = index
        while (
            end < len(tokens) and tokens[end][2] >= depth and tokens[end][0] not in ("semi", "sep")
        ):
            end += 1
        return start, end

    @classmethod
    def _from_level_refusal(cls, tokens: list, index: int) -> Optional[str]:
        """Why the FROM level holding tokens[index] may lose rows of an outer
        side when this item loses rows (outer join, Oracle (+), APPLY,
        LATERAL, PIVOT ...), or None."""
        if cls._from_has_outer_join(tokens, index):
            return "in a FROM that has an outer (LEFT / RIGHT / FULL) JOIN"
        depth = tokens[index][2]
        start, end = cls._level_range(tokens, index)
        for at in range(start, end):
            token = tokens[at]
            if token[2] != depth:
                continue
            if cls._is_word(token, cls._RESET_FROM_LEVEL_WORDS):
                return f"in a FROM that uses {token[1]}"
            if (
                token[:2] == ("punct", "(")
                and at + 2 < end
                and tokens[at + 1][:2] == ("punct", "+")
                and tokens[at + 2][:2] == ("punct", ")")
            ):
                return "in a query with an Oracle (+) outer join"
        return None

    @classmethod
    def _from_item_follow_ok(cls, tokens: list, last: int) -> bool:
        """True when the FROM item ending at tokens[last] is followed only by
        an optional [AS] alias and then the end, ")", ",", a JOIN / WHERE /
        ON / USING or another clause (no PIVOT, column list, sampling ...)."""

        def plain_follow(token: Optional[tuple]) -> bool:
            return (
                cls._is_positive_follow(token)
                or cls._is_word(token, ("ON", "USING", "WHERE"))
                or (token is not None and token[:2] == ("punct", ","))
            )

        at = last + 1
        token = tokens[at] if at < len(tokens) else None
        if cls._is_word(token, ("AS",)):
            at += 1
            token = tokens[at] if at < len(tokens) else None
            if token is None or not cls._is_name_token(token):
                return False
        if (
            token is not None
            and not plain_follow(token)
            and cls._is_name_token(token)
            and not cls._is_word(token, cls._RESET_FROM_NOT_ALIAS)
        ):
            at += 1
            token = tokens[at] if at < len(tokens) else None
        return plain_follow(token)

    @classmethod
    def _from_position_refusal(cls, tokens: list, first: int, last: int) -> Optional[str]:
        """Why the FROM item tokens[first..last] is not a provably positive
        FROM item (inner / plain JOIN or comma list, FROM without outer
        joins, nothing unchecked after it), or None."""
        prev = cls._token_before(tokens, first)
        if cls._is_word(prev, ("JOIN",)):
            kind = cls._token_before(tokens, first - 1)
            if cls._is_word(kind, cls._RESET_OUTER_JOIN_WORDS):
                return f"in a FROM item of a {kind[1]} JOIN (outer join)"
        reason = cls._from_level_refusal(tokens, first)
        if reason:
            return reason
        if not cls._from_item_follow_ok(tokens, last):
            return "in a FROM item followed by PIVOT, sampling or another unchecked clause"
        return None

    @classmethod
    def _from_item_refusal(
        cls, tokens: list, open_index: int, close_index: int, list_index: int, is_query: bool
    ) -> Optional[str]:
        """Inline view `(SELECT ...)` or parenthesised join `(b JOIN c ON ...)`
        in a FROM: positive when its JOIN is inner / plain (or a comma list),
        that FROM has no outer join at all, and a view body has no set
        operator before the list, grouping, aggregates, window functions or
        row limits (_subquery_body_refusal)."""
        reason = cls._from_position_refusal(tokens, open_index, close_index)
        if reason:
            return reason
        if not is_query:
            return None  # parenthesised join: its own ON / items are checked level by level
        if any(
            cls._is_word(t, cls._RESET_WRITE_COMMANDS) for t in tokens[open_index + 1 : close_index]
        ):
            return "inside an inline view that is not a plain SELECT"
        return cls._subquery_body_refusal(tokens, open_index, close_index, list_index)

    # ---- WITH (CTE) bodies (R2-T-fix2) --------------------------------------
    @staticmethod
    def _name_key(token: tuple) -> str:
        """Upper-cased name of a word / quoted identifier token."""
        return token[1].strip('"`[]').upper()

    @classmethod
    def _parse_ctes(cls, tokens: list, with_index: int) -> Optional[dict]:
        """The CTE list after the WITH at with_index: {"ctes": [{name,
        name_index, open, close}], "main": index after the list, "recursive"},
        or None when it is not a plain `WITH name [(cols)] AS (...) [, ...]`."""
        count = len(tokens)
        at = with_index + 1
        recursive = at < count and cls._is_word(tokens[at], ("RECURSIVE",))
        if recursive:
            at += 1
        ctes = []
        while True:
            if at >= count or not cls._is_name_token(tokens[at]):
                return None
            name_index = at
            at += 1
            if at < count and tokens[at][:2] == ("punct", "("):
                close = cls._matching_close(tokens, at)
                if close is None:
                    return None
                at = close + 1
            if (
                at + 1 >= count
                or not cls._is_word(tokens[at], ("AS",))
                or tokens[at + 1][:2] != ("punct", "(")
            ):
                return None
            close = cls._matching_close(tokens, at + 1)
            if close is None:
                return None
            ctes.append(
                {
                    "name": cls._name_key(tokens[name_index]),
                    "name_index": name_index,
                    "open": at + 1,
                    "close": close,
                }
            )
            at = close + 1
            if at < count and tokens[at][:2] == ("punct", ","):
                at += 1
                continue
            return {"ctes": ctes, "main": at, "recursive": recursive}

    @classmethod
    def _cte_info(cls, tokens: list, open_index: int) -> Optional[dict]:
        """The CTE whose body opens at open_index (with its WITH list), or None."""
        depth = tokens[open_index][2]
        for at in range(open_index - 1, -1, -1):
            if tokens[at][2] < depth:
                return None
            if tokens[at][2] == depth and cls._is_word(tokens[at], ("WITH",)):
                parsed = cls._parse_ctes(tokens, at)
                if parsed is None:
                    return None
                cte = next((c for c in parsed["ctes"] if c["open"] == open_index), None)
                if cte is None:
                    return None
                return dict(parsed, cte=cte, with_index=at)
        return None

    @classmethod
    def _is_name_reference(cls, tokens: list, index: int, name: str) -> bool:
        """tokens[index] is the bare name `name` (not `name.col` / `x.name`)."""
        token = tokens[index]
        if token[0] not in ("word", "ident") or cls._name_key(token) != name:
            return False
        dot = ("punct", ".")
        before = cls._token_before(tokens, index)
        after = tokens[index + 1] if index + 1 < len(tokens) else None
        return not (
            (before is not None and before[:2] == dot) or (after is not None and after[:2] == dot)
        )

    @classmethod
    def _cte_refusal(
        cls, tokens: list, info: dict, list_index: int, scope: Tuple[int, int]
    ) -> Optional[str]:
        """A list in a CTE body is positive when the CTE is not recursive,
        its body is a plain SELECT passing _subquery_body_refusal, no other
        CTE uses it, and every use of its name in the statement is a
        positive FROM item (_cte_reference_refusal)."""
        cte = info["cte"]
        name, open_index, close_index = cte["name"], cte["open"], cte["close"]
        if info["recursive"]:
            return f"inside a recursive WITH (CTE {name})"
        if not cls._is_word(tokens[open_index + 1], ("SELECT", "WITH")) or any(
            cls._is_word(t, cls._RESET_WRITE_COMMANDS) for t in tokens[open_index + 1 : close_index]
        ):
            return f"inside CTE {name}, which is not a plain SELECT"
        reason = cls._subquery_body_refusal(tokens, open_index, close_index, list_index)
        if reason:
            return f"{reason} (CTE {name})"
        depth = tokens[info["with_index"]][2]
        scope_end = scope[1] if depth == 0 else cls._level_range(tokens, info["with_index"])[1]
        for ref in range(info["with_index"] + 1, scope_end):
            if ref == cte["name_index"] or not cls._is_name_reference(tokens, ref, name):
                continue
            if open_index < ref < close_index:
                return f"inside a recursive WITH (CTE {name} uses itself)"
            other = next((c for c in info["ctes"] if c["open"] < ref < c["close"]), None)
            if other is not None:
                return f"inside CTE {name}, which another CTE ({other['name']}) uses"
            if ref < info["main"]:
                continue  # the WITH list itself (another CTE's name)
            reason = cls._cte_reference_refusal(tokens, ref, info, scope)
            if reason:
                return f"inside CTE {name}, which is used {reason}"
        return None

    @classmethod
    def _cte_reference_refusal(
        cls, tokens: list, ref: int, info: dict, scope: Tuple[int, int]
    ) -> Optional[str]:
        """Why the use of a CTE name at ref is not a positive FROM item: not
        a FROM / inner-JOIN item, a FROM with an outer join, inside NOT
        EXISTS / NOT IN / ALL / ANY / a compared scalar / CASE, or after
        MINUS / EXCEPT / before HAVING. None when positive."""
        if not cls._is_from_item(tokens, ref):
            prev = cls._token_before(tokens, ref)
            where = prev[1] if prev is not None else "the start"
            return f"after {where} (not as a FROM / inner JOIN item)"
        reason = cls._from_position_refusal(tokens, ref, ref)
        if reason:
            return reason
        with_index = info["with_index"]
        enclosing = [p for p in cls._enclosing_parens(tokens, ref) if p > with_index]
        for paren in enclosing:
            reason = cls._enclosing_paren_refusal(tokens, paren, ref, scope)
            if reason:
                return reason
        top = enclosing[-1] if enclosing else ref
        if tokens[with_index][2] == 0:
            return cls._statement_level_refusal(tokens, top, scope[0], scope[1])
        container = cls._enclosing_parens(tokens, with_index)[0]
        close_index = cls._matching_close(tokens, container)
        if close_index is None:
            return "inside unbalanced parentheses"
        return cls._subquery_body_refusal(tokens, container, close_index, top)

    # ---- the statement a list belongs to; PL/SQL blocks (R2-T-fix2) ---------
    _RESET_WRITE_COMMANDS = frozenset({"DELETE", "UPDATE", "INSERT", "MERGE"})
    _RESET_DDL_OBJECT_WORDS = frozenset(
        {
            "TABLE",
            "VIEW",
            "INDEX",
            "SCHEMA",
            "SEQUENCE",
            "DATABASE",
            "PROCEDURE",
            "FUNCTION",
            "TRIGGER",
            "TYPE",
            "USER",
            "ROLE",
            "EXTENSION",
            "PACKAGE",
            "SYNONYM",
        }
    )
    # Words that may start a PL/SQL piece before its statement
    _PLSQL_PREFIX_WORDS = frozenset({"BEGIN", "DECLARE", "ELSE", "LOOP", "EXCEPTION", "THEN"})
    # Control-flow header word -> word that ends its condition (None: the ";")
    _PLSQL_HEADERS = {
        "IF": "THEN",
        "ELSIF": "THEN",
        "CASE": "THEN",
        "WHEN": "THEN",
        "WHILE": "LOOP",
        "FOR": "LOOP",
        "EXIT": None,
        "CONTINUE": None,
    }
    _PLSQL_HEADER_REASONS = {
        "IF": "in a PL/SQL IF / ELSIF condition (removing values can switch which branch runs)",
        "CASE": "in a PL/SQL CASE / WHEN condition (removing values can switch which "
        "branch runs)",
        "WHILE": "in a PL/SQL WHILE condition (removing values can change how the loop runs)",
        "FOR": "in a PL/SQL FOR loop / cursor (removing values changes the rows the "
        "loop works on)",
        "EXIT": "in a PL/SQL EXIT / CONTINUE WHEN condition (removing values can change "
        "how the loop runs)",
    }
    _PLSQL_HEADER_REASONS.update(
        {
            "ELSIF": _PLSQL_HEADER_REASONS["IF"],
            "WHEN": _PLSQL_HEADER_REASONS["CASE"],
            "CONTINUE": _PLSQL_HEADER_REASONS["EXIT"],
        }
    )
    _ROW_COUNT_WORDS = frozenset({"ROWCOUNT", "FOUND", "NOTFOUND", "BULK_ROWCOUNT"})

    @staticmethod
    def _statement_bounds(tokens: list, index: int) -> Tuple[int, int]:
        """(start, end) of the ";"-separated piece holding tokens[index]."""
        start, end = 0, len(tokens)
        for at in range(index - 1, -1, -1):
            if tokens[at][0] in ("semi", "sep") and tokens[at][2] == 0:
                start = at + 1
                break
        for at in range(index, len(tokens)):
            if tokens[at][0] in ("semi", "sep") and tokens[at][2] == 0:
                end = at
                break
        return start, end

    @staticmethod
    def _statement_count(tokens: list) -> int:
        """Number of non-empty ";"-separated pieces."""
        count, has_content = 0, False
        for token in tokens:
            if token[0] in ("semi", "sep") and token[2] == 0:
                count += has_content
                has_content = False
            else:
                has_content = True
        return count + has_content

    @classmethod
    def _is_procedural(cls, tokens: list) -> bool:
        """True for PL/SQL / T-SQL code: DECLARE, a BEGIN block (not BEGIN
        TRANSACTION), IF / ELSIF / WHILE / LOOP at the top level (not DROP
        TABLE IF EXISTS), @@ROWCOUNT, or CREATE PROCEDURE / FUNCTION ..."""
        for at, token in enumerate(tokens):
            if token[0] != "word" or token[2] != 0:
                continue
            value = token[1]
            after = tokens[at + 1] if at + 1 < len(tokens) else None
            if value == "BEGIN":
                if not (
                    after is None
                    or after[0] in ("semi", "sep")
                    or cls._is_word(after, ("TRAN", "TRANSACTION", "WORK"))
                ):
                    return True
            elif value in ("DECLARE", "ELSIF", "WHILE", "LOOP") or value == "@@ROWCOUNT":
                return True
            elif value == "IF" and not cls._is_word(
                cls._token_before(tokens, at), cls._RESET_DDL_OBJECT_WORDS
            ):
                return True
        return _is_plsql_block([t[1] for t in tokens if t[0] == "word"][:8])

    @classmethod
    def _statement_command(cls, tokens: list, start: int, end: int) -> Optional[str]:
        """First command word of the statement [start, end) (the one after
        the CTE list for WITH), or None when it cannot be told."""
        if start >= end or tokens[start][0] != "word":
            return None
        command = tokens[start][1]
        if command != "WITH":
            return command
        return next(
            (
                tokens[at][1]
                for at in range(start + 1, end)
                if tokens[at][2] == tokens[start][2]
                and cls._is_word(tokens[at], cls._RESET_WRITE_COMMANDS | {"SELECT"})
            ),
            None,
        )

    @classmethod
    def _plsql_statement(
        cls, tokens: list, target: int, start: int, end: int
    ) -> Tuple[Optional[str], int]:
        """(refusal or None, index where the SQL statement holding
        tokens[target] starts) for the PL/SQL piece [start, end): BEGIN /
        DECLARE / ELSE / LOOP / THEN are skipped, IF / ELSIF / CASE / WHEN
        ... THEN, WHILE / FOR ... LOOP and EXIT WHEN conditions are skipped
        (refused when the list is in one), then the statement must be SQL."""
        at = start
        while at < end:
            token = tokens[at]
            word = token[1] if token[0] == "word" and token[2] == 0 else None
            if word in cls._PLSQL_PREFIX_WORDS:
                at += 1
                continue
            if word in cls._PLSQL_HEADERS:
                stop = cls._PLSQL_HEADERS[word]
                close = (
                    end
                    if stop is None
                    else next(
                        (
                            i
                            for i in range(at + 1, end)
                            if tokens[i][2] == 0 and cls._is_word(tokens[i], (stop,))
                        ),
                        end,
                    )
                )
                if target < close:
                    return cls._PLSQL_HEADER_REASONS[word], at
                at = close + 1
                continue
            if word in cls._RESET_WRITE_COMMANDS or word in ("SELECT", "WITH"):
                return None, at
            if word == "CURSOR":
                return "in a PL/SQL cursor definition (its rows can steer the block)", at
            return (
                "in a PL/SQL statement that is not UPDATE / DELETE / INSERT / MERGE "
                "(its effect on the block cannot be told)"
            ), at
        return "in a PL/SQL block where its statement cannot be told", start

    @classmethod
    def _plsql_command_refusal(cls, tokens: list, start: int, end: int) -> Optional[str]:
        """Why the SQL statement [start, end) inside a PL/SQL block can steer
        the block: a SELECT (INTO), RETURNING ... INTO, or a block that
        reads SQL%ROWCOUNT / %FOUND / %NOTFOUND / @@ROWCOUNT."""
        command = cls._statement_command(tokens, start, end)
        top = [t for t in tokens[start:end] if t[2] == 0]
        if command not in cls._RESET_WRITE_COMMANDS:
            if any(cls._is_word(t, ("INTO",)) for t in top):
                return (
                    "in a SELECT ... INTO inside a PL/SQL block (fewer rows can change "
                    "the variables and which branch runs)"
                )
            return "in a query inside a PL/SQL block (its rows can steer the block)"
        if any(cls._is_word(t, ("RETURNING",)) for t in top):
            return (
                "in a statement with RETURNING ... INTO inside a PL/SQL block (the "
                "returned values can steer the block)"
            )
        for at, token in enumerate(tokens):
            if (
                token[0] == "word"
                and token[1] == "@@ROWCOUNT"
                or (
                    token[:2] == ("punct", "%")
                    and at + 1 < len(tokens)
                    and cls._is_word(tokens[at + 1], cls._ROW_COUNT_WORDS)
                )
            ):
                return (
                    "in a block that reads SQL%ROWCOUNT / %FOUND / %NOTFOUND / "
                    "@@ROWCOUNT (fewer rows changed can switch which branch runs)"
                )
        return None

    @classmethod
    def _write_target(cls, tokens: list, start: int, end: int) -> Optional[str]:
        """Upper-cased (last part of the) name of the table the statement
        [start, end) writes: INSERT / MERGE / SELECT INTO t, UPDATE t,
        DELETE [FROM] t, CREATE ... TABLE t; None when it cannot be told."""
        top = [at for at in range(start, end) if tokens[at][2] == 0]
        found = next(
            (at for at in top if cls._is_word(tokens[at], ("INTO", "UPDATE", "DELETE", "TABLE"))),
            None,
        )
        if found is None:
            return None
        before = cls._token_before(tokens, found)
        if cls._is_word(before, ("ALL", "FIRST")):
            return None  # multi-table INSERT ALL / FIRST
        at = found + 1
        if tokens[found][1] == "DELETE" and at < end and cls._is_word(tokens[at], ("FROM",)):
            at += 1
        if at < end and cls._is_word(tokens[at], ("ALL", "FIRST", "ONLY", "TOP")):
            return None
        name = None
        while at < end and cls._is_name_token(tokens[at]):
            name = cls._name_key(tokens[at])
            if at + 2 < end and tokens[at + 1][:2] == ("punct", "."):
                at += 2
                continue
            break
        return name

    @classmethod
    def _other_statement_refusal(cls, tokens: list, start: int, end: int) -> Optional[str]:
        """With several statements (or a PL/SQL block): a statement that
        writes a table another statement also names could feed it fewer
        rows (e.g. INSERT INTO tmp ...; DELETE ... WHERE k NOT IN (SELECT k
        FROM tmp)), so it is refused; None when no other statement uses it."""
        command = cls._statement_command(tokens, start, end)
        top = [t for t in tokens[start:end] if t[2] == 0]
        if command == "SELECT" and not any(cls._is_word(t, ("INTO",)) for t in top):
            return None  # writes nothing
        target = cls._write_target(tokens, start, end)
        if target is None:
            return (
                "in a statement whose target table cannot be told, next to other "
                "statements that could read it"
            )
        for at, token in enumerate(tokens):
            if start <= at < end:
                continue
            if token[0] in ("word", "ident") and cls._name_key(token) == target:
                return (
                    f"in a statement that writes {target}, which another statement in "
                    "the SQL also uses (fewer rows written there can make it affect "
                    "more rows)"
                )
        return None

    @classmethod
    def _statement_scope_refusal(
        cls, tokens: list, column: int, start: int, end: int
    ) -> Tuple[Optional[str], int]:
        """(refusal or None, statement start) of the list at tokens[column]
        whose ";"-separated piece is [start, end). PL/SQL / T-SQL blocks:
        only a list of an UPDATE / DELETE / INSERT / MERGE statement may be
        reset (not SELECT ... INTO, cursor / FOR loops, IF / ELSIF / WHILE /
        EXIT WHEN / CASE conditions, RETURNING INTO, %ROWCOUNT readers).
        Several statements: one that writes a table another one names is
        refused (_other_statement_refusal)."""
        several = cls._statement_count(tokens) > 1
        if cls._is_procedural(tokens):
            reason, start = cls._plsql_statement(tokens, column, start, end)
            if not reason:
                reason = cls._plsql_command_refusal(tokens, start, end)
            if reason:
                return reason, start
            several = True
        if several:
            return cls._other_statement_refusal(tokens, start, end), start
        return None, start

    @classmethod
    def _enclosing_negation(cls, tokens: list, enclosing: list) -> Optional[str]:
        """NOT (...), NOT EXISTS (...), NOT IN (...) or NOT col IN (...) that
        encloses the list, or None (the emptied-list rule of pure SELECT)."""
        for paren in enclosing:
            prev = cls._token_before(tokens, paren)
            if cls._is_not_word(prev):
                return "NOT (...)"
            before = cls._token_before(tokens, paren - 1)
            if cls._is_word(prev, ("EXISTS",)) and cls._is_not_word(before):
                return "NOT EXISTS (subquery)"
            if cls._is_word(prev, ("IN",)):
                if cls._is_not_word(before):
                    return "NOT IN (subquery)"
                column = cls._in_list_column_start(tokens, paren - 1)
                if column is not None and cls._is_not_word(cls._token_before(tokens, column)):
                    return "NOT column IN (subquery)"
        return None

    @classmethod
    def _in_list_reset_refusal(
        cls, sql: str, item: dict, emptied: bool, db_type: Optional[str] = None
    ) -> Optional[str]:
        """Error text when resetting the detected IN list `item` of sql could
        make the statement match more rows, or None when the reset is safe.

        Every statement: the statement-level rules (_statement_level_refusal:
        after MINUS / EXCEPT, before a HAVING). UPDATE / DELETE / INSERT ...
        SELECT / MERGE / unknown statements also get the whitelist
        (_whitelist_refusal): any reset (partial or empty) that is not
        provably positive is refused. A pure SELECT only reads, so (user
        decision) it skips the whitelist. Then, for every statement, an
        emptied `col NOT IN (` / `NOT col IN (` or a list emptied under NOT
        (...) / NOT EXISTS / NOT IN is refused. `_scan_sql` skips strings and
        comments.

        R2-T-fix2: the rules look at the statement holding the list
        (_statement_scope_refusal: PL/SQL control flow, several statements).
        Only in UPDATE / DELETE / INSERT / MERGE may the list sit in an
        inner-joined inline view / parenthesised join or a positively used
        WITH (CTE) body.
        """
        tokens = list(_scan_sql(sql, db_type))
        column = next(i for i, t in enumerate(tokens) if t[3] >= item["span"][0])
        open_index = next(i for i, t in enumerate(tokens) if t[4] >= item["vals_span"][0])
        name = item["column"]
        enclosing = cls._enclosing_parens(tokens, column)
        start, end = cls._statement_bounds(tokens, column)
        reason = None
        if not cls._is_pure_select(sql, tokens, db_type):
            procedural = cls._is_procedural(tokens)
            scope_reason, start = cls._statement_scope_refusal(tokens, column, start, end)
            writes = cls._statement_command(tokens, start, end) in cls._RESET_WRITE_COMMANDS
            scope = (start, end) if writes and not scope_reason else None
            reason = cls._whitelist_refusal(tokens, column, open_index, enclosing, scope)
            if procedural and not reason and not enclosing:
                reason = cls._positive_clause_refusal(tokens, column)
            if scope_reason:
                reason = f"{scope_reason}; also {reason}" if reason else scope_reason
        if not reason:
            reason = cls._statement_level_refusal(
                tokens, enclosing[-1] if enclosing else column, start, end
            )
        if reason:
            return (
                f"Cannot reset {name} IN (...): it is {reason}, so removing values "
                "could make the statement affect more rows (up to every row) — "
                "edit the SQL by hand"
            )
        if not emptied:
            return None
        if cls._is_not_word(tokens[open_index - 2]):
            negated = f"{name} NOT IN (...)"
        elif cls._is_not_word(cls._token_before(tokens, column)):
            negated = f"NOT {name} IN (...)"
        else:
            outer = cls._enclosing_negation(tokens, enclosing)
            if outer is None:
                return None
            return (
                f"Cannot reset {name} IN (...): it is inside {outer}; with no values "
                "left it would match every row — keep at least one value or edit "
                "the SQL by hand"
            )
        return (
            f"{negated} would have no values left, which matches every row — "
            "keep at least one value or edit the SQL by hand"
        )

    @classmethod
    def _reset_sql_in_lists(
        cls, sql: str, in_lists: list, selected: dict, db_type: Optional[str] = None
    ) -> str:
        """Drop selected[i] tokens from in_lists[i] directly in the SQL text.

        A list left empty becomes 1=0 (IN: matches no row, in place, so the
        WHERE / AND / OR around it stay valid). A reset that could make the
        statement match more rows (see _in_list_reset_refusal: an emptied
        negated list, a list nested in a level that is not provably positive,
        an outer-JOIN ON) raises ValueError instead; then no SQL is returned.
        """
        for index in sorted(range(len(in_lists)), key=lambda i: -in_lists[i]["span"][0]):
            chosen = selected.get(index)
            if not chosen:
                continue
            item = in_lists[index]
            remaining = [token for token in item["tokens"] if token not in chosen]
            error = cls._in_list_reset_refusal(
                sql, item, emptied=not remaining, db_type=db_type
            )
            if error:
                raise ValueError(error)
            if remaining:
                start, end = item["vals_span"]
                values = fit_list_breaks(sql, start, join_sql_values(remaining), db_type)
                sql = sql[:start] + values + sql[end:]
                continue
            span_start, span_end = item["span"]
            sql = sql[:span_start] + "1=0" + sql[span_end:]
        return sql
