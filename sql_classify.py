"""SQL text classification helpers (no Tk, no database).

Text-based only: it decides how a statement is run (result set vs commit)
and what to ask the user. Database permissions remain the real guard.
Moved out of database_connect_gui.py without logic changes.
"""

import itertools
import re
from dataclasses import dataclass
from enum import Enum
from typing import List, Optional, Sequence, Tuple


class SqlRisk(Enum):
    READ_ONLY = "READ ONLY"
    DATA_CHANGE = "DATA CHANGE"
    SCHEMA_CHANGE = "SCHEMA CHANGE"
    ADMIN = "ADMIN"
    UNKNOWN = "UNKNOWN"


_SQL_RISK_ORDER = {
    SqlRisk.READ_ONLY: 0,
    SqlRisk.DATA_CHANGE: 1,
    SqlRisk.UNKNOWN: 2,
    SqlRisk.SCHEMA_CHANGE: 3,
    SqlRisk.ADMIN: 4,
}


@dataclass(frozen=True)
class SqlAssessment:
    command: str
    risk: SqlRisk
    statement_count: int
    reason: str = ""


_SQL_WORD_RE = re.compile(r"[^\W\d][\w$#@]*|[#@][\w$#@]*")
# MySQL: "#" starts a comment, also right after a name, so it is not part of a word
_MYSQL_WORD_RE = re.compile(r"[^\W\d][\w$@]*|@[\w$@]*")
_SQL_NUMBER_RE = re.compile(r"[\w.]+")
_SQL_DOLLAR_TAG_RE = re.compile(r"\$(?:[A-Za-z_]\w*)?\$")
# An Oracle "/" terminator: a line holding only "/" (LF or CRLF line endings;
# the "\r" is not captured, so the marked text keeps the same length)
_SQL_SLASH_LINE_RE = re.compile(r"(?m)^([ \t]*)/([ \t]*)(?=\r?$)")
_SQL_SLASH_MARK = "\x1e"


def _mark_oracle_slash_lines(sql: str) -> str:
    """Replace the '/' of every line holding only '/' with _SQL_SLASH_MARK.
    Same length as `sql`, so token offsets match the original text."""
    return _SQL_SLASH_LINE_RE.sub(lambda m: m.group(1) + _SQL_SLASH_MARK + m.group(2), sql)


_SQL_READ_ONLY_COMMANDS = {"SELECT", "SHOW", "DESCRIBE", "DESC", "VALUES"}
_SQL_DATA_CHANGE_COMMANDS = {"INSERT", "UPDATE", "DELETE", "MERGE", "UPSERT", "REPLACE"}
_SQL_SCHEMA_COMMANDS = {"CREATE", "ALTER", "DROP", "TRUNCATE", "RENAME", "COMMENT"}
_SQL_ADMIN_COMMANDS = {"GRANT", "REVOKE", "SHUTDOWN", "STARTUP"}
_SQL_ADMIN_OBJECTS = {
    "DATABASE",
    "USER",
    "ROLE",
    "LOGIN",
    "SYSTEM",
    "TABLESPACE",
    "SCHEMA",
    "PROFILE",
}
_SQL_DDL_MODIFIERS = {
    "OR",
    "REPLACE",
    "GLOBAL",
    "LOCAL",
    "PRIVATE",
    "TEMPORARY",
    "TEMP",
    "UNIQUE",
    "PUBLIC",
    "EDITIONABLE",
    "NONEDITIONABLE",
    "FORCE",
    "NOFORCE",
    "IF",
    "NOT",
    "EXISTS",
    "UNLOGGED",
}
_SQL_PLSQL_OBJECTS = {"PROCEDURE", "FUNCTION", "PACKAGE", "TRIGGER", "TYPE"}


_SQL_Q_QUOTE_CLOSERS = {"[": "]", "{": "}", "<": ">", "(": ")"}


def _oracle_q_quote_end(sql: str, i: int) -> Optional[int]:
    """If an Oracle q-quote literal (q'[..]', nq'!..!') starts at `i`, return its
    end offset; otherwise None (also None when no closer is found, so the text
    scans as a plain word + string exactly as before q-quote support)."""
    n = len(sql)
    p = i + 2 if sql[i : i + 2].lower() == "nq" else i + 1
    if sql[i:p].lower() not in ("q", "nq") or p + 1 >= n or sql[p] != "'":
        return None
    delim = sql[p + 1]
    if delim.isspace():
        return None
    j = sql.find(_SQL_Q_QUOTE_CLOSERS.get(delim, delim) + "'", p + 2)
    return None if j < 0 else j + 2


def _is_mysql(db_type: Optional[str]) -> bool:
    """True when SQL for `db_type` is read the MySQL / MariaDB way."""
    return str(db_type or "").strip().lower() in ("mysql", "mariadb")


def _scan_sql(sql, db_type: Optional[str] = None):
    """Yield (kind, value, depth, start, end) for SQL text outside comments.

    kind: word (upper-cased), string, ident (quoted identifier), number,
    punct, semi, sep (an Oracle "/" line marked with _SQL_SLASH_MARK).
    Strings, quoted identifiers and comments are never split or searched.
    db_type MySQL / MariaDB: "#" also starts a comment and a backslash escapes
    the next character inside '...' and "...".
    """
    i, n, depth = 0, len(sql), 0
    mysql = _is_mysql(db_type)
    word_re = _MYSQL_WORD_RE if mysql else _SQL_WORD_RE
    while i < n:
        c = sql[i]
        # Before isspace(): the marker itself is a whitespace character
        if c == _SQL_SLASH_MARK:
            yield ("sep", "/", depth, i, i + 1)
            i += 1
            continue
        if c.isspace():
            i += 1
            continue
        if sql.startswith("--", i) or (mysql and c == "#"):
            j = sql.find("\n", i)
            i = n if j < 0 else j + 1
            continue
        if sql.startswith("/*", i):
            j = sql.find("*/", i + 2)
            i = n if j < 0 else j + 2
            continue
        if c in "'\"`":
            j = i + 1
            while j < n:
                if mysql and c != "`" and sql[j] == "\\":
                    j += 2
                    continue
                if sql[j] == c:
                    if j + 1 < n and sql[j + 1] == c:  # doubled quote = escaped
                        j += 2
                        continue
                    break
                j += 1
            end = min(j + 1, n)
            yield ("string" if c == "'" else "ident", sql[i:end], depth, i, end)
            i = end
            continue
        if c == "[":
            j = sql.find("]", i + 1)
            end = n if j < 0 else j + 1
            yield ("ident", sql[i:end], depth, i, end)
            i = end
            continue
        if c == "$":
            m = _SQL_DOLLAR_TAG_RE.match(sql, i)
            if m:  # PostgreSQL $tag$ ... $tag$ string
                tag = m.group(0)
                j = sql.find(tag, m.end())
                end = n if j < 0 else j + len(tag)
                yield ("string", sql[i:end], depth, i, end)
                i = end
                continue
        if c in "qQnN":
            end = _oracle_q_quote_end(sql, i)
            if end is not None:
                yield ("string", sql[i:end], depth, i, end)
                i = end
                continue
        m = word_re.match(sql, i)
        if m:
            yield ("word", m.group(0).upper(), depth, i, m.end())
            i = m.end()
            continue
        if c.isdigit():
            m = _SQL_NUMBER_RE.match(sql, i)
            yield ("number", m.group(0), depth, i, m.end())
            i = m.end()
            continue
        if c == "(":
            yield ("punct", c, depth, i, i + 1)
            depth += 1
        elif c == ")":
            depth = max(0, depth - 1)
            yield ("punct", c, depth, i, i + 1)
        elif c == ";":
            yield ("semi", c, depth, i, i + 1)
        else:
            yield ("punct", c, depth, i, i + 1)
        i += 1


_SQL_BRACED_PLACEHOLDER_RE = re.compile(r"\{\{?\s*[A-Za-z_][A-Za-z0-9_]*\s*\}\}?")
_SQL_COLON_PLACEHOLDER_RE = re.compile(r":[A-Za-z_][A-Za-z0-9_]*")


def _detect_sql_placeholders(sql, db_type: Optional[str] = None):
    """Return placeholders found in SQL tokens, excluding comments and literals."""
    tokens = list(_scan_sql(sql, db_type))
    token_ends = {token[4] for token in tokens}
    placeholders = []
    covered_until = -1

    for index, (kind, value, _depth, start, end) in enumerate(tokens):
        if start < covered_until:
            continue
        if kind == "string":
            # A '...' literal whose whole content is one placeholder
            if len(value) >= 2 and value[0] == "'" and value[-1] == "'":
                inner = value[1:-1]
                if _SQL_COLON_PLACEHOLDER_RE.fullmatch(
                    inner
                ) or _SQL_BRACED_PLACEHOLDER_RE.fullmatch(inner):
                    placeholders.append(inner)
            continue
        if kind != "punct":
            continue

        if value == ":" and index + 1 < len(tokens):
            next_kind, _next_value, _next_depth, next_start, next_end = tokens[index + 1]
            previous = tokens[index - 1] if index else None
            previous_is_attached_value = (
                previous is not None
                and previous[4] == start
                and (previous[0] in {"word", "number"} or previous[1] == ":")
            )
            name = sql[next_start:next_end]
            if (
                next_kind == "word"
                and next_start == end
                and not previous_is_attached_value
                and re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", name)
            ):
                placeholders.append(sql[start:next_end])
                covered_until = next_end
        elif value == "{":
            match = _SQL_BRACED_PLACEHOLDER_RE.match(sql, start)
            if match and match.end() in token_ends:
                placeholders.append(match.group(0))
                covered_until = match.end()

    return list(dict.fromkeys(placeholders))


_SQL_HEAD_TOKENS = 16  # tokens kept per statement for the CREATE TYPE check


def _is_pg_create_type(head: Sequence[Tuple[str, str]]) -> bool:
    """True for PostgreSQL CREATE TYPE forms that end at ';':
    <name> AS ENUM / AS RANGE / AS ( ... ) and <name> ( ... ).
    head: first (kind, value) tokens of the statement (words upper-cased)."""
    if not head or head[0] != ("word", "CREATE"):
        return False
    i = 1
    while i < len(head) and head[i][0] == "word" and head[i][1] in _SQL_DDL_MODIFIERS:
        i += 1
    if i >= len(head) or head[i] != ("word", "TYPE"):
        return False
    i += 1
    if i >= len(head) or head[i][0] not in ("word", "ident"):
        return False
    i += 1
    while i + 1 < len(head) and head[i] == ("punct", ".") and head[i + 1][0] in ("word", "ident"):
        i += 2
    if i >= len(head):
        return False
    if head[i] == ("punct", "("):
        return True
    if head[i] == ("word", "AS") and i + 1 < len(head):
        nxt = head[i + 1]
        return nxt in {("word", "ENUM"), ("word", "RANGE"), ("punct", "(")}
    return False


def _sql_statement_head(
    sql: str, db_type: Optional[str] = None
) -> Tuple[List[str], List[Tuple[str, str]]]:
    """(first 8 words, first _SQL_HEAD_TOKENS (kind, value) tokens) of a statement."""
    words: List[str] = []
    head: List[Tuple[str, str]] = []
    for kind, value, _depth, _s, _e in _scan_sql(sql, db_type):
        if len(head) < _SQL_HEAD_TOKENS:
            head.append((kind, value))
        if kind == "word" and len(words) < 8:
            words.append(value)
        if len(head) >= _SQL_HEAD_TOKENS and len(words) >= 8:
            break
    return words, head


_SQL_BODY_MARKERS = {
    "BEGIN",
    "DECLARE",
    "COMPOUND",
    "OBJECT",
    "VARRAY",
    "VARYING",
    "UNDER",
    "BODY",
    "OF",
    "AS",
    "IS",
}
_SQL_BEGIN_TXN_WORDS = {
    "TRAN",
    "TRANSACTION",
    "WORK",
    "ISOLATION",
    "READ",
    "DEFERRABLE",
    "NOT",
}
# BEGIN <word> followed by one of these is Oracle code (read.proc(1), x := 1)
_SQL_BEGIN_NAME_PUNCT = {".", ":", "("}
_SQL_CURSOR_DECLARE_WORDS = {"CURSOR", "BINARY", "INSENSITIVE", "ASENSITIVE", "SCROLL", "NO"}
_SQL_ORACLE_TYPE_MARKS = {"OBJECT", "VARRAY", "VARYING", "UNDER", "BODY", "TABLE_OF"}


def _note_body_marker(marks: set, kind: str, value: str, depth: int, prev_value: str) -> None:
    """Record in `marks` the words seen so far that show a statement has a
    code body (BEGIN / DECLARE / AS / IS ...) or an Oracle CREATE TYPE form."""
    if kind != "word" or value not in _SQL_BODY_MARKERS:
        return
    if value == "OF":
        if prev_value == "TABLE":
            marks.add("TABLE_OF")
    elif value in ("AS", "IS"):
        if depth == 0:
            marks.add("AS")
    else:
        marks.add(value)


def _sql_body_marks(sql: str, db_type: Optional[str] = None) -> set:
    """Body markers of a whole statement (see _note_body_marker)."""
    marks: set = set()
    prev_value = ""
    after_semi = False
    for kind, value, depth, _s, _e in _scan_sql(sql, db_type):
        if after_semi:
            marks.add("SEMI")  # more text follows a ';' inside the statement
        after_semi = kind == "semi"
        _note_body_marker(marks, kind, value, depth, prev_value)
        prev_value = value
    return marks


def _begins_transaction(words: Sequence[str], head: Optional[Sequence[Tuple[str, str]]]) -> bool:
    """BEGIN TRAN / WORK / ISOLATION LEVEL / READ ONLY ... (a transaction
    statement), but not Oracle code that calls or assigns a name like READ
    (BEGIN read.proc(1); / BEGIN isolation(2); / BEGIN work := 1;)."""
    if len(words) < 2 or words[1] not in _SQL_BEGIN_TXN_WORDS:
        return False
    if head is None:
        return True
    seen_words = 0
    for at, (kind, _value) in enumerate(head):
        if kind != "word":
            continue
        seen_words += 1
        if seen_words == 2:
            after = head[at + 1] if at + 1 < len(head) else None
            return not (
                after is not None and after[0] == "punct" and after[1] in _SQL_BEGIN_NAME_PUNCT
            )
    return True


def _is_plsql_block(
    words: Sequence[str],
    head: Optional[Sequence[Tuple[str, str]]] = None,
    marks: Optional[set] = None,
) -> bool:
    """True when ';' inside this statement does not end it (PL/SQL code).
    CREATE TYPE is PL/SQL unless head shows a PostgreSQL / SQL Server form;
    head None keeps the old behavior (TYPE is always PL/SQL). marks (see
    _note_body_marker) lets CREATE TRIGGER / FUNCTION / PROCEDURE without a
    code body end at ';'; marks None keeps them always PL/SQL."""
    if not words:
        return False
    if words[0] == "DECLARE":
        # PostgreSQL / T-SQL "DECLARE name CURSOR ..." is one statement
        return not (len(words) > 2 and words[2] in _SQL_CURSOR_DECLARE_WORDS)
    if words[0] == "BEGIN":
        # BEGIN [TRAN|WORK|ISOLATION LEVEL|READ ONLY|...] are transaction statements
        return len(words) > 1 and not _begins_transaction(words, head)
    if words[0] == "CREATE":
        obj = next((w for w in words[1:] if w not in _SQL_DDL_MODIFIERS), "")
        if obj == "TYPE" and head is not None:
            if _is_pg_create_type(head):
                return False
            if marks is not None and not (marks & _SQL_ORACLE_TYPE_MARKS):
                # SQL Server: AS TABLE (...) / FROM <base type>
                return "SEMI" in marks or not ("AS" in words or "FROM" in words)
            return True
        if marks is not None:
            if obj == "TRIGGER":
                return bool(marks & {"BEGIN", "DECLARE", "COMPOUND"})
            if obj in ("FUNCTION", "PROCEDURE"):
                return bool(marks & {"BEGIN", "DECLARE", "AS"})
        return obj in _SQL_PLSQL_OBJECTS
    return False


def _iter_sql_statements(sql, db_type: Optional[str] = None):
    """Lazily yield the statements of split_sql_statements, in order."""
    sql = sql or ""
    marked = _mark_oracle_slash_lines(sql)
    start, has_content, words, head = 0, False, [], []
    marks: set = set()
    prev: Tuple[str, str] = ("", "")
    body_closed = False  # PG "AS $$ ... $$" body ended: next ';' ends the statement

    for kind, value, depth, s, e in _scan_sql(marked, db_type):
        if kind == "sep" or (
            kind == "semi" and (body_closed or not _is_plsql_block(words, head, marks))
        ):
            if has_content:
                yield sql[start:s].strip()
            start, has_content, words, head = e, False, [], []
            marks = set()
            prev, body_closed = ("", ""), False
            continue
        if (
            kind == "string"
            and depth == 0
            and value.startswith("$")
            and prev == ("word", "AS")
            and _is_plsql_block(words, head, marks)
        ):
            body_closed = True
        if kind == "semi":
            marks.add("SEMI")  # ';' did not end the statement: it is a block
        _note_body_marker(marks, kind, value, depth, prev[1])
        prev = (kind, value)
        has_content = True
        if len(head) < _SQL_HEAD_TOKENS:
            head.append((kind, value))
        if kind == "word" and len(words) < 8:
            words.append(value)
    if has_content:
        yield sql[start:].strip()


def split_sql_statements(sql, db_type: Optional[str] = None):
    """Split SQL into statements on ';' (or an Oracle '/' line) outside
    strings and comments. PL/SQL blocks stay whole. Returns the original
    text of each non-empty statement, without its terminator."""
    return list(_iter_sql_statements(sql, db_type))


_SQL_CTE_WRITE_COMMANDS = {"INSERT", "UPDATE", "DELETE", "MERGE"}


def _explain_option_analyze(tokens) -> bool:
    """True for PostgreSQL EXPLAIN (... ANALYZE ...) — ANALYZE inside the
    parenthesised option list that follows EXPLAIN."""
    at = next((i for i, t in enumerate(tokens) if t[0] == "word"), None)
    if at is None or at + 1 >= len(tokens) or tokens[at + 1][1] != "(":
        return False
    for kind, value, depth, _s, _e in tokens[at + 2 :]:
        if depth == 0:
            return False
        if kind == "word" and value in ("ANALYZE", "ANALYSE"):
            return True
    return False


def _is_cte_body_open(tokens, paren_index: int) -> bool:
    """True if tokens[paren_index] is the "(" that opens a CTE body, i.e. it
    follows AS, AS MATERIALIZED or AS NOT MATERIALIZED."""
    if paren_index < 0 or paren_index >= len(tokens) or tokens[paren_index][1] != "(":
        return False
    at = paren_index - 1
    while at >= 0 and tokens[at][0] == "word" and tokens[at][1] in ("MATERIALIZED", "NOT"):
        at -= 1
    return at >= 0 and tokens[at][0] == "word" and tokens[at][1] == "AS"


def _classify_sql_statement(statement, db_type: Optional[str] = None):
    """(command, risk, reason) for one statement."""
    tokens = list(_scan_sql(statement, db_type))
    words = [(v, d) for k, v, d, _s, _e in tokens if k == "word"]
    if not words:
        return "", SqlRisk.UNKNOWN, "no SQL keyword found"
    first, first_depth = words[0]
    plain = [w for w, _d in words]

    if first == "WITH":
        # A writable CTE "(DELETE ... RETURNING ...)" changes data whatever
        # the main command is (a plain SELECT would be run read-only)
        for at in range(1, len(tokens)):
            kind, value = tokens[at][0], tokens[at][1]
            if (
                kind == "word"
                and value in _SQL_CTE_WRITE_COMMANDS
                and _is_cte_body_open(tokens, at - 1)
            ):
                return value, SqlRisk.DATA_CHANGE, ""
        # The statement's real command follows the CTE list at the same depth
        for word, depth in words[1:]:
            if depth == first_depth and word in ({"SELECT"} | _SQL_DATA_CHANGE_COMMANDS):
                first = word
                break
        else:
            return "WITH", SqlRisk.UNKNOWN, "no command after WITH"

    if first == "SELECT":
        # SELECT ... INTO new_table (SQL Server / PostgreSQL) creates a table
        top = [w for w, d in words if d == first_depth]
        if "INTO" in top and ("FROM" not in top or top.index("INTO") < top.index("FROM")):
            return "SELECT INTO", SqlRisk.SCHEMA_CHANGE, "SELECT ... INTO creates a table"
        return "SELECT", SqlRisk.READ_ONLY, ""
    if first in _SQL_READ_ONLY_COMMANDS:
        return first, SqlRisk.READ_ONLY, ""
    if first == "EXPLAIN":
        if "ANALYZE" in plain[1:3] or "PLAN" in plain[1:2] or _explain_option_analyze(tokens):
            return first, SqlRisk.UNKNOWN, "EXPLAIN ANALYZE / PLAN runs or writes"
        return first, SqlRisk.READ_ONLY, ""
    if first in _SQL_DATA_CHANGE_COMMANDS:
        return first, SqlRisk.DATA_CHANGE, ""
    if first in _SQL_ADMIN_COMMANDS:
        return first, SqlRisk.ADMIN, ""
    if first in _SQL_SCHEMA_COMMANDS:
        if first in {"CREATE", "ALTER", "DROP"}:
            obj = next((w for w in plain[1:] if w not in _SQL_DDL_MODIFIERS), "")
            if obj in _SQL_ADMIN_OBJECTS:
                return f"{first} {obj}", SqlRisk.ADMIN, ""
            if first == "CREATE" and obj in _SQL_PLSQL_OBJECTS:
                return f"{first} {obj}", SqlRisk.SCHEMA_CHANGE, ""
        return first, SqlRisk.SCHEMA_CHANGE, ""
    return first, SqlRisk.UNKNOWN, "effect cannot be determined from the text"


def strip_sql_terminator(sql, db_type: Optional[str] = None):
    """Statement text as the driver wants it: no trailing Oracle '/' line and
    no trailing ';' — except for PL/SQL blocks, whose final 'END;' needs it.
    Comments after the terminator are dropped too (single statement only)."""
    sql = (sql or "").strip()
    if not sql:
        return sql
    # Fast path: with no ';', '/', '--' or marker char there is no terminator,
    # comment or separator, so the scan below would give the text back as is.
    if ";" not in sql and "/" not in sql and "--" not in sql and _SQL_SLASH_MARK not in sql:
        return sql
    # At most 2 statements are needed: more than one leaves the text alone
    pieces = list(itertools.islice(_iter_sql_statements(sql, db_type), 2))
    if len(pieces) == 1 and sql.startswith(pieces[0]):
        sql = pieces[0]  # drops trailing terminator(s) and trailing comments
    while sql.endswith("/") and not sql.endswith("*/"):
        sql = sql[:-1].rstrip()
    words, head = _sql_statement_head(sql, db_type)
    marks = _sql_body_marks(sql, db_type) if words[:1] == ["CREATE"] else None
    if _is_plsql_block(words, head, marks):
        return sql
    while sql.endswith(";") or (sql.endswith("/") and not sql.endswith("*/")):
        sql = sql[:-1].rstrip()
    return sql


def changes_session_state(sql: str, db_type: Optional[str] = None) -> bool:
    """True when the statement changes the connection's session (ALTER SESSION,
    USE <db>, SET ...). Only the first word counts, so 'UPDATE t SET x = 1'
    is not a session change; leading comments are skipped."""
    words, _head = _sql_statement_head(sql or "", db_type)
    if not words:
        return False
    first = words[0].upper()
    if first == "ALTER":
        return len(words) > 1 and words[1].upper() == "SESSION"
    return first in ("USE", "SET")


def assess_sql(sql, db_type: Optional[str] = None):
    """Classify SQL text. Multi-statement text gets the riskiest category."""
    statements = split_sql_statements(sql, db_type)
    if not statements:
        return SqlAssessment("", SqlRisk.UNKNOWN, 0, "empty SQL")
    command, risk, reason = _classify_sql_statement(statements[0], db_type)
    for statement in statements[1:]:
        _cmd, other, other_reason = _classify_sql_statement(statement, db_type)
        if _SQL_RISK_ORDER[other] > _SQL_RISK_ORDER[risk]:
            risk, reason = other, other_reason
    return SqlAssessment(command, risk, len(statements), reason)


# ----------------------------------------------------------------------
# Auto WHERE: where extra "<column> IN (...)" conditions may go
# ----------------------------------------------------------------------
_WHERE_MAIN_COMMANDS = {"SELECT", "UPDATE", "DELETE", "INSERT", "MERGE"}
_WHERE_SUPPORTED_COMMANDS = {"SELECT", "UPDATE", "DELETE"}
_WHERE_SET_OPERATORS = {"UNION", "INTERSECT", "EXCEPT", "MINUS"}
# Clauses that come after the WHERE condition: (word, word that must follow or None)
_WHERE_TAIL_PAIRS = {"GROUP": "BY", "ORDER": "BY", "CONNECT": "BY", "START": "WITH"}
_WHERE_TAIL_WORDS = {"HAVING", "LIMIT", "OFFSET", "FETCH", "FOR", "RETURNING", "WINDOW", "OPTION"}


@dataclass(frozen=True)
class _WhereLayout:
    # Offset right after the last token of the main statement's filter part
    # (before trailing clauses / terminators / comments)
    insert_at: int
    # (start, end) of the existing top-level WHERE condition; None when there is none
    condition: Optional[Tuple[int, int]]


def _where_main_index(body: list) -> int:
    """Index in `body` of the main SELECT / UPDATE / DELETE word (ValueError otherwise)."""
    kind, value, depth = body[0][0], body[0][1], body[0][2]
    if kind != "word" or depth != 0:
        raise ValueError("Auto WHERE: the SQL must start with SELECT / UPDATE / DELETE / WITH")
    main = 0
    if value == "WITH":
        main = next(
            (
                i
                for i, t in enumerate(body)
                if i > 0 and t[0] == "word" and t[2] == 0 and t[1] in _WHERE_MAIN_COMMANDS
            ),
            None,
        )
        if main is None:
            raise ValueError("Auto WHERE: no SELECT / UPDATE / DELETE found after WITH")
    command = body[main][1]
    if command not in _WHERE_SUPPORTED_COMMANDS:
        raise ValueError(f"Auto WHERE supports SELECT / UPDATE / DELETE only (found {command})")
    return main


def _where_tail_clause(body: list, top: list, search_from: int) -> Optional[int]:
    """Index in `body` of the first trailing clause (GROUP BY, ORDER BY, ...) after
    position `search_from` of `top`, or None."""
    for pos in range(search_from + 1, len(top)):
        kind, value = body[top[pos]][0], body[top[pos]][1]
        if kind != "word":
            continue
        if value in _WHERE_TAIL_WORDS:
            return top[pos]
        follow = _WHERE_TAIL_PAIRS.get(value)
        if follow and pos + 1 < len(top):
            nxt = body[top[pos + 1]]
            if nxt[0] == "word" and nxt[1] == follow:
                return top[pos]
    return None


def _sql_where_layout(sql: str, db_type: Optional[str] = None) -> _WhereLayout:
    """Where Auto WHERE may add conditions to `sql` (pure).

    Only tokens at depth 0 of the main statement count, so WHERE inside a
    subquery / CTE / string / comment is ignored. Raises ValueError (the
    message says why) whenever the place is not certain.
    """
    tokens = list(_scan_sql(_mark_oracle_slash_lines(sql or ""), db_type))
    opened = sum(1 for t in tokens if t[0] == "punct" and t[1] == "(")
    closed = sum(1 for t in tokens if t[0] == "punct" and t[1] == ")")
    if opened != closed:
        raise ValueError("Auto WHERE: unbalanced parentheses")

    body = list(tokens)
    while body and body[-1][0] in ("semi", "sep"):
        body.pop()
    if not body:
        raise ValueError("Auto WHERE: SQL is empty")
    # Statement type first, so a PL/SQL block reports "found BEGIN / DECLARE"
    main = _where_main_index(body)
    if any(t[0] in ("semi", "sep") for t in body):
        raise ValueError("Auto WHERE: the SQL has more than one statement")

    command = body[main][1]
    top = [i for i in range(main, len(body)) if body[i][2] == 0]
    top_words = [(pos, body[i][1]) for pos, i in enumerate(top) if body[i][0] == "word"]
    set_ops = sorted({w for _p, w in top_words if w in _WHERE_SET_OPERATORS})
    if set_ops:
        raise ValueError(f"Auto WHERE: cannot add conditions to a {' / '.join(set_ops)} query")
    wheres = [pos for pos, w in top_words if w == "WHERE"]
    if len(wheres) > 1:
        raise ValueError("Auto WHERE: more than one top-level WHERE")

    if wheres:
        search_from = wheres[0]
    elif command == "SELECT":
        search_from = next((pos for pos, w in top_words if w == "FROM"), None)
        if search_from is None:
            raise ValueError("Auto WHERE: SELECT without FROM")
    elif command == "UPDATE":
        search_from = next((pos for pos, w in top_words if w == "SET"), None)
        if search_from is None:
            raise ValueError("Auto WHERE: UPDATE without SET")
    else:  # DELETE
        search_from = 0

    clause = _where_tail_clause(body, top, search_from)
    last = (clause if clause is not None else len(body)) - 1
    insert_at = body[last][4]
    if not wheres:
        return _WhereLayout(insert_at, None)
    where_index = top[wheres[0]]
    if where_index >= last:
        raise ValueError("Auto WHERE: WHERE has no condition")
    return _WhereLayout(insert_at, (body[where_index + 1][3], insert_at))


def _where_main_command(sql: str, db_type: Optional[str] = None) -> Optional[str]:
    """SELECT / UPDATE / DELETE of the statement Auto WHERE works on, or None
    when it cannot be told (same rules as _sql_where_layout)."""
    marked = _mark_oracle_slash_lines(sql or "")
    body = [t for t in _scan_sql(marked, db_type) if t[0] not in ("semi", "sep")]
    if not body:
        return None
    try:
        return body[_where_main_index(body)][1]
    except ValueError:
        return None


# ----------------------------------------------------------------------
# Oracle: an IN list holds at most 1,000 values (ORA-01795)
# ----------------------------------------------------------------------
ORACLE_IN_LIST_LIMIT = 1000
# Only after one of these (or "(") is the text left of IN the whole operand,
# so that "a || b IN (...)" or PIVOT's "FOR x IN (...)" are left alone
_SQL_BEFORE_CONDITION = {"WHERE", "AND", "OR", "NOT", "ON", "WHEN", "HAVING", "IF", "ELSIF", "WITH"}
_SQL_NUMBER_OR_NULL_RE = re.compile(
    r"(?:[+-]\s*)?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?|NULL", re.IGNORECASE
)


def _is_literal(sql: str, item: list) -> bool:
    """True when the tokens of one list item are a constant value."""
    if not item:
        return False
    if item[-1][0] == "string":
        return len(item) == 1 or (
            len(item) == 2 and item[0][0] == "word" and item[0][1] in ("N", "DATE", "TIMESTAMP")
        )
    return _SQL_NUMBER_OR_NULL_RE.fullmatch(sql[item[0][3] : item[-1][4]]) is not None


def _literal_list(sql: str, tokens: list, opening: int) -> Optional[Tuple[list, int]]:
    """([(start, end) of each value], index of the ")") for the list opened at
    tokens[opening]; None unless every item is a constant."""
    values: list = []
    item: list = []
    for at in range(opening + 1, len(tokens)):
        token = tokens[at]
        if token[0] == "punct" and token[1] in ",()":
            if token[1] == "(" or not _is_literal(sql, item):
                return None
            values.append((item[0][3], item[-1][4]))
            if token[1] == ")":
                return values, at
            item = []
        else:
            item.append(token)
    return None


def _condition_operand_start(tokens: list, last: int) -> Optional[int]:
    """Index of the first token of the operand ending at tokens[last] (a column,
    function call or parenthesised expression); None when it is not certain."""

    def is_name(at: int) -> bool:
        if at < 0:
            return False
        kind, value = tokens[at][0], tokens[at][1]
        return kind == "ident" or (
            kind == "word" and value not in _SQL_BEFORE_CONDITION and value != "END"
        )

    start = last
    if last >= 0 and tokens[last][1] == ")":
        depth = tokens[last][2]
        while start >= 0 and not (tokens[start][1] == "(" and tokens[start][2] == depth):
            start -= 1
        if start < 0:
            return None
        if is_name(start - 1):  # function call
            start -= 1
    elif not is_name(last):
        return None
    while is_name(start) and start >= 2 and tokens[start - 1][1] == "." and is_name(start - 2):
        start -= 2
    if start < 1:
        return None
    kind, value = tokens[start - 1][0], tokens[start - 1][1]
    if (kind == "punct" and value == "(") or (kind == "word" and value in _SQL_BEFORE_CONDITION):
        return start
    return None


def split_long_in_lists(sql: str, limit: int = ORACLE_IN_LIST_LIMIT) -> str:
    """"x IN (...)" with more than `limit` constants -> "(x IN (...) OR x IN (...))"
    and NOT IN -> the same joined with AND. Anything else, and any list whose
    meaning is not certain, stays as written."""
    if sql.count(",") < limit:
        return sql
    tokens = list(_scan_sql(sql))
    edits: list = []  # (start, end, replacement), in text order
    for at in range(1, len(tokens) - 1):
        if tokens[at][:2] != ("word", "IN") or tokens[at + 1][1] != "(":
            continue
        found = _literal_list(sql, tokens, at + 1)
        if found is None or len(found[0]) <= limit:
            continue
        values, closing = found
        negated = tokens[at - 1][:2] == ("word", "NOT")
        last = at - 2 if negated else at - 1
        first = _condition_operand_start(tokens, last)
        if first is None:
            continue
        start, end = tokens[first][3], tokens[closing][4]
        # The operand may hold a long list of its own
        operand = split_long_in_lists(sql[start : tokens[last][4]], limit)
        word, joiner = ("NOT IN", " AND ") if negated else ("IN", " OR ")
        parts = []
        for low in range(0, len(values), limit):
            chunk = values[low : low + limit]
            parts.append(f"{operand} {word} ({sql[chunk[0][0] : chunk[-1][1]]})")
        while edits and edits[-1][0] >= start:
            edits.pop()
        edits.append((start, end, "(" + joiner.join(parts) + ")"))
    for start, end, replacement in reversed(edits):
        sql = sql[:start] + replacement + sql[end:]
    return sql
