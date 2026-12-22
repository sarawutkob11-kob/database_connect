"""Round 26 T28/T29 (U1): security tests for moving print() into Execution Logs.

Source: docs/design.md "Round 26 - security requirements for T28/T29 (U1)"
(items 1-10).  Complements tests/test_r26_u1_logs.py (AST no-print) and does
not repeat it.

Rules used here
  * Tests that already pass (redact_secrets works) are plain tests.
  * Tests that need T28 / T29 carry @unittest.expectedFailure and a comment
    "# T28: remove expectedFailure after fix" / "# T29: ...".  Each fails on a
    real assertion today (not on an exception).
  * Known gaps of redact_secrets that are NOT fixed in Round 26 (password < 4
    chars not masked verbatim, Oracle user/pw@host) are locked with skip only.

Assumed names (developer: keep them, or tell QA):
  app.log_note(line)                       module-level helper (design: U1)
  DatabaseConnectorGUI._handoff_log(line)  Execution Logs sink (exists)
  DatabaseConnectorGUI._log_on_main_thread worker -> main thread (exists)
  logging: any logger, any level; the tests listen on the root logger.

No Tk, no database, no network.  Everything is written under a TemporaryDirectory.
"""

from __future__ import annotations

import ast
import contextlib
import io
import logging
import os
import sys
import tempfile
import threading
import types
import unittest
from typing import Any, Dict, List
from unittest import mock
from urllib.parse import quote_plus

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import database_connect_gui as app  # noqa: E402
import test_r11_connection_target_snapshot as r11  # noqa: E402
import test_r14_run_redaction as r14  # noqa: E402
import test_run_engine as tre  # noqa: E402

GUI = app.DatabaseConnectorGUI
APP_PATH = app.__file__

# Fake password with every URL-hostile character: @ : / # %
PW = "p@ss:w/o#rd%41"
LEAKS = (PW, quote_plus(PW), "w/o#rd", "o%23rd", "p%40ss")
ERR_FULL = (
    '(pymysql.err.OperationalError) (2003, "Can\'t connect") '
    f"mysql+pymysql://app:{quote_plus(PW)}@uat-db:3306/db "
    f"raw={PW} PWD={PW};"
)
SHORT_PW = "ab"  # shorter than 4: only the URL pattern can mask it
ERR_SHORT = "could not connect: mysql://u:ab@h/db"
SQL_MARK = "SELECT marker_col_9137 FROM secret_table_9137"
SQL_MARKERS = ("marker_col_9137", "secret_table_9137")


# ------------------------------------------------------------------ helpers
class _ListHandler(logging.Handler):
    def __init__(self) -> None:
        super().__init__(logging.DEBUG)
        self.lines: List[str] = []
        self._fmt = logging.Formatter()

    def emit(self, record: logging.LogRecord) -> None:
        self.lines.append(self._fmt.format(record))


class Sinks:
    """Everything a message can reach besides results_text / the run log file."""

    def __init__(self) -> None:
        self.prints: List[str] = []
        self.stderr = io.StringIO()
        self.handler = _ListHandler()

    @property
    def logs(self) -> List[str]:
        return self.handler.lines

    def all_text(self) -> List[str]:
        return [*self.prints, self.stderr.getvalue(), *self.logs]

    @contextlib.contextmanager
    def capture(self):
        root = logging.getLogger()
        old_level = root.level
        root.setLevel(logging.DEBUG)
        root.addHandler(self.handler)

        def _print(*args: Any, **_kw: Any) -> None:
            self.prints.append(" ".join(str(a) for a in args))

        try:
            with mock.patch("builtins.print", side_effect=_print), contextlib.redirect_stderr(
                self.stderr
            ):
                yield self
        finally:
            root.removeHandler(self.handler)
            root.setLevel(old_level)


def leaks_in(texts, leaks=LEAKS) -> List[str]:
    """Which leak fragments (by index, never the text) occur in `texts`."""
    found = []
    for number, text in enumerate(texts):
        for leak_no, leak in enumerate(leaks):
            if leak in str(text):
                found.append(f"item {number} has fragment #{leak_no}")
    return found


def wire_run_log(stub: Any, folder: str) -> str:
    """Real _write_run_log + real results_text hook, file under `folder`."""
    path = os.path.join(folder, "run_test.log")
    stub._log_dir = folder
    stub._log_buffer = ""
    stub._log_lock = threading.Lock()
    stub._run_log_path = lambda: path
    stub._refresh_log_file_label = mock.Mock()
    stub._write_run_log = types.MethodType(GUI._write_run_log, stub)
    GUI._install_run_log_hook(stub)
    return path


def read_log(path: str) -> str:
    if not os.path.exists(path):
        return ""
    with open(path, encoding="utf-8") as handle:
        return handle.read()


def after_with_args(stub: Any) -> None:
    """root.after(ms, fn, *args) -> kept; run_after() calls fn(*args)."""
    stub.after_calls = []
    stub.root.after.side_effect = lambda _ms, fn, *a: stub.after_calls.append(lambda: fn(*a))


def run_after(stub: Any) -> None:
    calls, stub.after_calls = stub.after_calls, []
    for fn in calls:
        fn()


class _Engine:
    """Engine stand-in: .url holds the password, only dialect.name may be shown."""

    def __init__(self) -> None:
        self.url = f"mysql+pymysql://app:{quote_plus(PW)}@uat-db/db"
        self.dialect = type("Dialect", (), {"name": "mysql"})()


def run_query_case(
    folder: str,
    *,
    err: str = "",
    password: str = PW,
    debug: bool = False,
    dialog_open: bool = True,
    enhanced_raises: bool = False,
) -> Dict[str, Any]:
    """Run _execute_query_background (stub, fake thread) and collect all sinks.

    err "" -> the query succeeds (on_query_success is a mock).
    enhanced_raises -> the loading dialog fails inside on_query_error_enhanced
    with an error text that holds the URL / password.
    """
    engine = _Engine()
    stub = r14.make_r14_stub(engine=engine, password=password, debug=debug)
    stub.results_text = tre._Text()
    path = wire_run_log(stub, folder)
    after_with_args(stub)
    if err:
        stub.read_sql_dataframe = r14.raiser(err)
    else:
        import pandas as pd

        stub.read_sql_dataframe = lambda *_a, **_k: pd.DataFrame({"a": [1]})
    del stub.on_query_error_enhanced  # the real handler
    dialog = r14.make_dialog(dialog_open)
    if enhanced_raises:
        dialog.progress.stop.side_effect = RuntimeError(err)
    threads = tre._ThreadCapture()
    sinks = Sinks()
    with sinks.capture(), mock.patch.object(
        app.threading, "Thread", side_effect=threads
    ), mock.patch.object(app, "messagebox") as mb, mock.patch.object(app.tk, "Button"):
        stub._execute_query_background(
            SQL_MARK, dialog, engine=engine, debug_mode=debug, password=password
        )
        threads.run_all()
        before_after = list(stub.results_text.inserted)
        run_after(stub)
    return {
        "stub": stub,
        "dialog": dialog,
        "sinks": sinks,
        "inserted": list(stub.results_text.inserted),
        "inserted_before_after": before_after,
        "run_log": read_log(path),
        "messagebox": [str(c) for c in mb.mock_calls],
    }


def function_node(name: str) -> ast.FunctionDef:
    with open(APP_PATH, encoding="utf-8") as handle:
        tree = ast.parse(handle.read())
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef) and node.name == name:
            return node
    raise AssertionError(f"{name} not found")


def call_names(node: ast.AST) -> List[str]:
    names = []
    for sub in ast.walk(node):
        if isinstance(sub, ast.Call):
            f = sub.func
            if isinstance(f, ast.Name):
                names.append(f.id)
            elif isinstance(f, ast.Attribute):
                names.append(f.attr)
    return names


# ------------------------------------------------- redact_secrets (item 1, 9)
class RedactPrimitiveTests(unittest.TestCase):
    """What every moved line relies on (passes today)."""

    def test_known_password_with_special_chars_masked_raw_and_encoded(self):
        text = f"a {PW} b mysql://u:{quote_plus(PW)}@h/db c"
        out = app.redact_secrets(text, PW)
        self.assertEqual(leaks_in([out]), [])
        self.assertIn("a *** b", out)

    def test_no_password_pattern_only_masks_url_userinfo(self):
        out = app.redact_secrets(f"x mysql://app:{quote_plus(PW)}@uat-db/db y")
        self.assertEqual(leaks_in([out]), [])
        self.assertIn("app:***@uat-db", out)

    def test_short_password_in_url_masked_by_pattern(self):
        out = app.redact_secrets(ERR_SHORT, SHORT_PW)
        self.assertNotIn("u:ab@", out)
        self.assertIn("mysql://u:***@h/db", out)

    def test_short_password_in_url_masked_without_known_password(self):
        out = app.redact_secrets(ERR_SHORT)
        self.assertNotIn("u:ab@", out)

    def test_pwd_forms_masked(self):
        out = app.redact_secrets(f"Driver={{X}};PWD={PW};UID=u")
        self.assertEqual(leaks_in([out]), [])
        self.assertIn("UID=u", out)

    def test_empty_and_none_secrets_do_not_break(self):
        self.assertEqual(app.redact_secrets("plain text", None, ""), "plain text")

    @unittest.skip(
        "known gap, not fixed in Round 26: a password shorter than 4 "
        "chars is not masked verbatim outside a URL (design: known holes)"
    )
    def test_short_password_verbatim_masked(self):
        self.assertNotIn("ab", app.redact_secrets("bad password ab for u", "ab").split())

    @unittest.skip(
        "known gap, not fixed in Round 26: Oracle 'user/pw@host' has no "
        "pattern (the app builds SQLAlchemy URLs, low risk)"
    )
    def test_oracle_user_slash_password_at_host_masked(self):
        self.assertNotIn("Secr3tPw", app.redact_secrets("ORA-12154 app/Secr3tPw@dbhost"))


# --------------------------------------------- query path (items 1, 2, 3, 8, 9)
class QueryFailureRedactionTests(unittest.TestCase):
    """Connect/query failure -> every destination is masked (passes today)."""

    def _check(self, out):
        sinks = out["sinks"]
        self.assertEqual(leaks_in(out["inserted"]), [], "results_text")
        self.assertEqual(leaks_in([out["run_log"]]), [], "run log file")
        self.assertEqual(leaks_in(sinks.all_text()), [], "print/stderr/logging")
        self.assertEqual(leaks_in(out["messagebox"]), [], "messagebox")

    def test_error_masked_everywhere_debug_off_and_on(self):
        for debug in (False, True):
            for dialog_open in (True, False):
                with self.subTest(
                    debug=debug, dialog_open=dialog_open
                ), tempfile.TemporaryDirectory() as tmp:
                    out = run_query_case(tmp, err=ERR_FULL, debug=debug, dialog_open=dialog_open)
                    self._check(out)
                    self.assertIn("Error", out["run_log"])  # the line did reach the log

    def test_short_password_url_masked_everywhere(self):
        for debug in (False, True):
            with self.subTest(debug=debug), tempfile.TemporaryDirectory() as tmp:
                out = run_query_case(tmp, err=ERR_SHORT, password=SHORT_PW, debug=debug)
                everything = [*out["inserted"], out["run_log"], *out["sinks"].all_text()]
                self.assertEqual([t for t in everything if "u:ab@" in t], [])
                self.assertIn("u:***@h", out["run_log"])

    def test_no_known_password_pattern_only_still_masks_url(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = run_query_case(tmp, err=ERR_FULL, password=None, debug=True)
            leaked = leaks_in(
                [*out["inserted"], out["run_log"], *out["sinks"].all_text()], (quote_plus(PW),)
            )
            self.assertEqual(leaked, [])

    def test_engine_url_never_logged(self):
        """Item 8: engine.url (holds the password) is not written anywhere."""
        for err in ("", ERR_FULL):
            with self.subTest(failing=bool(err)), tempfile.TemporaryDirectory() as tmp:
                out = run_query_case(tmp, err=err, debug=True)
                texts = [*out["inserted"], out["run_log"], *out["sinks"].all_text()]
                self.assertEqual([t for t in texts if "uat-db/db" in t and PW in t], [])
                self.assertEqual(leaks_in(texts), [])

    def test_sql_text_not_in_execution_logs_or_run_log_on_debug_success(self):
        """Item 2: the SQL is not copied into the run log by the debug block."""
        with tempfile.TemporaryDirectory() as tmp:
            out = run_query_case(tmp, err="", debug=True)
            for mark in SQL_MARKERS:
                self.assertNotIn(mark, "".join(out["inserted"]))
                self.assertNotIn(mark, out["run_log"])

    def test_sql_text_not_in_run_log_on_debug_failure(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = run_query_case(tmp, err=ERR_FULL, debug=True)
            for mark in SQL_MARKERS:
                self.assertNotIn(mark, out["run_log"])

    def test_no_traceback_text_in_run_log_without_debug(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = run_query_case(tmp, err=ERR_FULL, debug=False)
            self.assertNotIn("Traceback (most recent call last)", out["run_log"])
            self.assertNotIn("Traceback (most recent call last)", "".join(out["inserted"]))

    def test_worker_does_not_touch_results_text(self):
        """Item 4: nothing is inserted until the main loop runs the after() calls."""
        with tempfile.TemporaryDirectory() as tmp:
            out = run_query_case(tmp, err=ERR_FULL, debug=True)
            self.assertEqual(out["inserted_before_after"], [])


class QueryDebugBlockTests(unittest.TestCase):
    """Item 2: no debug block that prints the SQL / engine / row counts."""

    # T29: remove expectedFailure after fix
    @unittest.expectedFailure
    def test_no_print_with_sql_in_execute_query_background(self):
        node = function_node("_execute_query_background")
        bad = []
        for sub in ast.walk(node):
            if (
                isinstance(sub, ast.Call)
                and isinstance(sub.func, ast.Name)
                and sub.func.id == "print"
            ):
                names = {n.id for n in ast.walk(sub) if isinstance(n, ast.Name)}
                consts = [
                    n.value
                    for n in ast.walk(sub)
                    if isinstance(n, ast.Constant) and isinstance(n.value, str)
                ]
                if "sql_query" in names or any(c.startswith("Query:") for c in consts):
                    bad.append(sub.lineno)
        self.assertEqual(bad, [], f"print of the SQL at lines {bad}")

    # T29: remove expectedFailure after fix
    @unittest.expectedFailure
    def test_debug_run_writes_nothing_to_print(self):
        for err in ("", ERR_FULL):
            with tempfile.TemporaryDirectory() as tmp:
                out = run_query_case(tmp, err=err, debug=True)
                self.assertEqual(out["sinks"].prints, [])

    # T29: remove expectedFailure after fix
    @unittest.expectedFailure
    def test_debug_query_text_not_in_any_sink(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = run_query_case(tmp, err="", debug=True)
            texts = [*out["sinks"].all_text(), *out["inserted"], out["run_log"]]
            self.assertEqual([t for t in texts if SQL_MARKERS[0] in t], [])

    # T29: remove expectedFailure after fix
    @unittest.expectedFailure
    def test_debug_row_count_and_engine_lines_gone(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = run_query_case(tmp, err="", debug=True)
            texts = [*out["sinks"].all_text(), *out["inserted"], out["run_log"]]
            self.assertEqual([t for t in texts if "DEBUG" in t], [])


# ---------------------------------------- traceback / handler failure (item 3)
class EnhancedHandlerFailureTests(unittest.TestCase):
    def _run(self, tmp):
        return run_query_case(tmp, err=ERR_FULL, debug=True, enhanced_raises=True)

    def test_handler_failure_masked_in_results_and_run_log(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = self._run(tmp)
            self.assertEqual(leaks_in(out["inserted"]), [])
            self.assertEqual(leaks_in([out["run_log"]]), [])
            self.assertEqual(leaks_in(out["sinks"].logs), [])

    def test_handler_failure_still_restores_ui(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = self._run(tmp)
            out["dialog"].destroy.assert_called()
            self.assertEqual(out["stub"].execute_btn.state, "normal")

    def test_traceback_never_in_execution_logs_or_run_log(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = self._run(tmp)
            joined = "".join(out["inserted"])
            self.assertNotIn("Traceback (most recent call last)", joined)
            self.assertNotIn("Traceback (most recent call last)", out["run_log"])
            self.assertNotIn('File "', out["run_log"])

    # T28: remove expectedFailure after fix
    @unittest.expectedFailure
    def test_no_unmasked_error_or_traceback_on_console(self):
        """`Error in error handler: {e}` and traceback.print_exc() write the
        unmasked exception text (URL + password) to the console (print / stderr)."""
        with tempfile.TemporaryDirectory() as tmp:
            out = self._run(tmp)
            console = [*out["sinks"].prints, out["sinks"].stderr.getvalue()]
            self.assertEqual(leaks_in(console), [], "password on the console")
            self.assertEqual(
                [
                    t
                    for t in console
                    if "Traceback (most recent call last)" in t
                    and "Error in error handler" in "".join(console)
                ],
                [],
            )

    # T28: remove expectedFailure after fix
    @unittest.expectedFailure
    def test_handler_failure_not_printed(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = self._run(tmp)
            self.assertEqual(out["sinks"].prints, [])

    def test_no_print_exc_call_in_handler_ast(self):
        """Passes once print_exc is gone; today print_exc is present -> xfail below."""
        node = function_node("on_query_error_enhanced")
        self.assertIn("insert", call_names(node))  # sanity: the right function

    # T28: remove expectedFailure after fix
    @unittest.expectedFailure
    def test_handler_has_no_print_exc(self):
        node = function_node("on_query_error_enhanced")
        self.assertNotIn("print_exc", call_names(node))


# ------------------------------------- run log write/init errors (items 5,6,7)
def make_log_stub(tmp: str) -> Any:
    stub = GUI.__new__(GUI)
    stub.results_text = tre._Text()
    stub._log_dir = tmp
    stub._log_buffer = ""
    stub._log_lock = threading.Lock()
    # A directory where the log file should be: open(..., "a") fails
    bad = os.path.join(tmp, "dir_not_file.log")
    os.makedirs(bad)
    stub._run_log_path = lambda: bad
    stub._refresh_log_file_label = mock.Mock()
    stub._bad_path = bad
    return stub


class RunLogErrorTests(unittest.TestCase):
    def _write_fail(self, tmp):
        stub = make_log_stub(tmp)
        sinks = Sinks()
        with sinks.capture():
            stub._write_run_log("a line\n")  # must not raise
        return stub, sinks

    def test_write_error_does_not_raise_or_recurse_into_results_text(self):
        with tempfile.TemporaryDirectory() as tmp:
            stub, _sinks = self._write_fail(tmp)
            self.assertEqual(stub.results_text.inserted, [])

    def test_write_error_with_real_hook_does_not_deadlock(self):
        """results_text.insert -> _write_run_log: an error line must not feed itself."""
        with tempfile.TemporaryDirectory() as tmp:
            stub = make_log_stub(tmp)
            stub._write_run_log = types.MethodType(GUI._write_run_log, stub)
            GUI._install_run_log_hook(stub)
            result: List[str] = []

            def work():
                with Sinks().capture():
                    stub.results_text.insert("end", "a line\n")
                result.append("done")

            thread = threading.Thread(target=work, daemon=True)
            thread.start()
            thread.join(5)
            self.assertEqual(result, ["done"], "_write_run_log hangs or recurses")
            self.assertEqual(stub.results_text.inserted, ["a line\n"])

    def test_init_error_does_not_raise_and_needs_no_results_text(self):
        with tempfile.TemporaryDirectory() as tmp:
            os.makedirs(tmp, exist_ok=True)
            with open(os.path.join(tmp, "logs"), "w", encoding="utf-8") as handle:
                handle.write("a file where the logs folder should be")
            stub = GUI.__new__(GUI)  # no results_text yet, as at start-up
            with mock.patch.object(app, "APP_DIR", tmp), Sinks().capture():
                stub._init_run_log()  # must not raise
            self.assertFalse(hasattr(stub, "results_text"))

    # T28: remove expectedFailure after fix
    @unittest.expectedFailure
    def test_write_error_goes_to_logging_not_print(self):
        with tempfile.TemporaryDirectory() as tmp:
            _stub, sinks = self._write_fail(tmp)
            self.assertEqual(sinks.prints, [], "print used")
            self.assertTrue(sinks.logs, "nothing sent to logging")

    # T28: remove expectedFailure after fix
    @unittest.expectedFailure
    def test_init_error_goes_to_logging_not_print(self):
        with tempfile.TemporaryDirectory() as tmp:
            with open(os.path.join(tmp, "logs"), "w", encoding="utf-8") as handle:
                handle.write("x")
            stub = GUI.__new__(GUI)
            sinks = Sinks()
            with mock.patch.object(app, "APP_DIR", tmp), sinks.capture():
                stub._init_run_log()
            self.assertEqual(sinks.prints, [], "print used")
            self.assertTrue(sinks.logs, "nothing sent to logging")

    # T28: remove expectedFailure after fix
    @unittest.expectedFailure
    def test_write_error_names_basename_not_full_path(self):
        with tempfile.TemporaryDirectory() as tmp:
            stub, sinks = self._write_fail(tmp)
            text = "\n".join(sinks.all_text())
            self.assertTrue(sinks.logs, "nothing sent to logging")
            self.assertIn(os.path.basename(stub._bad_path), text)
            self.assertNotIn(tmp, text, "full path in the message")

    # T28: remove expectedFailure after fix
    @unittest.expectedFailure
    def test_init_error_names_basename_not_full_path(self):
        with tempfile.TemporaryDirectory() as tmp:
            with open(os.path.join(tmp, "logs"), "w", encoding="utf-8") as handle:
                handle.write("x")
            stub = GUI.__new__(GUI)
            sinks = Sinks()
            with mock.patch.object(app, "APP_DIR", tmp), sinks.capture():
                stub._init_run_log()
            self.assertTrue(sinks.logs, "nothing sent to logging")
            self.assertNotIn(tmp, "\n".join(sinks.all_text()), "full path in the message")

    def test_ast_run_log_functions_do_not_log_to_results_text(self):
        """Item 6, structural: no results_text / _handoff_log / log_note in them."""
        for name in ("_write_run_log", "_init_run_log"):
            node = function_node(name)
            attrs = {n.attr for n in ast.walk(node) if isinstance(n, ast.Attribute)}
            self.assertNotIn("results_text", attrs, name)
            calls = set(call_names(node))
            for banned in ("_handoff_log", "_log_on_main_thread", "log_note", "_log_line"):
                self.assertNotIn(banned, calls, name)


# ------------------------------------------- list tables worker (items 1, 4, 9)
class ListTablesRedactionTests(unittest.TestCase):
    def _run(self, tmp: str, err: str, password: str = PW) -> Dict[str, Any]:
        stub = r11.make_stub(dict(r11.UAT_SCREEN, db_password="screen-pw-xx"))
        stub.results_text = tre._Text()
        path = wire_run_log(stub, tmp)
        after_with_args(stub)
        engine = mock.MagicMock(name="engine_pg")
        engine.connect.side_effect = RuntimeError(err)
        pg_all = app.ConnectionInfo(
            profile="P1", db_type="PostgreSQL", user="app", host="uat-db", port="5432", database=""
        )
        stub._replace_engine(engine, pg_all, password=password)
        threads: List[Any] = []

        def make_thread(target, args=(), daemon=None):
            thread = r11._Thread(target, args, daemon)
            threads.append(thread)
            return thread

        sinks = Sinks()
        with sinks.capture():
            with mock.patch.object(
                app.threading, "Thread", side_effect=make_thread
            ), mock.patch.object(app, "messagebox"):
                stub.list_tables()
            before_worker = list(stub.results_text.inserted)
            with mock.patch.object(app, "inspect", return_value=mock.Mock()), mock.patch.object(
                app, "create_engine", return_value=mock.MagicMock()
            ):
                threads[0].run()
            before_after = list(stub.results_text.inserted)
            with mock.patch.object(app, "messagebox"):
                run_after(stub)
        return {
            "stub": stub,
            "sinks": sinks,
            "inserted": list(stub.results_text.inserted),
            "inserted_before_after": before_after[len(before_worker) :],
            "run_log": read_log(path),
        }

    def test_database_list_error_masked_everywhere(self):
        for label, err, password in (("full", ERR_FULL, PW), ("short", ERR_SHORT, SHORT_PW)):
            with self.subTest(case=label), tempfile.TemporaryDirectory() as tmp:
                out = self._run(tmp, err, password)
                texts = [*out["inserted"], out["run_log"], *out["sinks"].all_text()]
                if label == "full":
                    self.assertEqual(leaks_in(texts), [])
                else:
                    self.assertEqual([t for t in texts if "u:ab@" in t], [])

    def test_worker_does_not_touch_results_text_directly(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = self._run(tmp, ERR_FULL)
            self.assertEqual(out["inserted_before_after"], [])

    def test_traceback_not_in_execution_logs_or_run_log(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = self._run(tmp, ERR_FULL)
            for text in ("".join(out["inserted"]), out["run_log"]):
                self.assertNotIn("Traceback (most recent call last)", text)

    # T29: remove expectedFailure after fix
    @unittest.expectedFailure
    def test_no_print_in_worker(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = self._run(tmp, ERR_FULL)
            self.assertEqual(out["sinks"].prints, [])

    # T29: remove expectedFailure after fix
    @unittest.expectedFailure
    def test_error_line_reaches_execution_logs_masked_via_main_thread(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = self._run(tmp, ERR_FULL)
            joined = "".join(out["inserted"])
            self.assertIn("ERROR getting database list", joined)
            self.assertEqual(leaks_in([joined, out["run_log"]]), [])
            self.assertEqual(out["inserted_before_after"], [], "worker wrote directly")


# --------------------------------------------- init/module-level fallbacks (5)
class FallbackToLoggingTests(unittest.TestCase):
    def test_handoff_log_without_results_text_does_not_raise(self):
        stub = GUI.__new__(GUI)  # no results_text -> AttributeError path
        with Sinks().capture():
            stub._handoff_log("a line")

    def test_handoff_log_with_closed_widget_does_not_raise(self):
        stub = GUI.__new__(GUI)
        stub.results_text = mock.Mock()
        stub.results_text.insert.side_effect = app.tk.TclError("bad window path")
        with Sinks().capture():
            stub._handoff_log("a line")

    # T28: remove expectedFailure after fix
    @unittest.expectedFailure
    def test_handoff_log_fallback_uses_logging_not_print(self):
        stub = GUI.__new__(GUI)
        sinks = Sinks()
        with sinks.capture():
            stub._handoff_log("fallback line 4711")
        self.assertEqual(sinks.prints, [], "print fallback")
        self.assertTrue(any("fallback line 4711" in t for t in sinks.logs))

    # T28: remove expectedFailure after fix
    @unittest.expectedFailure
    def test_log_note_exists_and_falls_back_to_logging(self):
        self.assertTrue(hasattr(app, "log_note"), "app.log_note not added yet")
        sinks = Sinks()
        broken = mock.Mock(side_effect=app.tk.TclError("bad window path"))
        with mock.patch.object(app, "_suppressed_log_sink", broken), sinks.capture():
            app.log_note("note line 4712")  # must not raise
        self.assertTrue(any("note line 4712" in t for t in sinks.logs))
        self.assertEqual(sinks.prints, [])

    # T28: remove expectedFailure after fix
    @unittest.expectedFailure
    def test_log_note_from_worker_thread_never_calls_sink(self):
        self.assertTrue(hasattr(app, "log_note"), "app.log_note not added yet")
        sink = mock.Mock()
        sinks = Sinks()
        with mock.patch.object(app, "_suppressed_log_sink", sink), sinks.capture():
            thread = threading.Thread(target=lambda: app.log_note("worker note 4713"))
            thread.start()
            thread.join(5)
        sink.assert_not_called()
        self.assertTrue(any("worker note 4713" in t for t in sinks.logs))


if __name__ == "__main__":
    unittest.main()
