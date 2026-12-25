"""R3 (review Round 27): Stop pressed before a PostgreSQL statement is sent.

The server answers "begin" slowly, so Stop can land while the pre-ping waits (no
query to cancel yet) or between check-out and the statement. Either way the
statement must never reach the server. The real program runs against a fake
server on 127.0.0.1. No real database is used.
"""

import os
import sys
import threading
import unittest
from typing import Any, Callable, List, Tuple

TESTS_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, TESTS_DIR)
sys.path.insert(0, os.path.dirname(TESTS_DIR))

from sqlalchemy import text  # noqa: E402

import _fake_pg  # noqa: E402
import database_connect_gui as app  # noqa: E402
import test_r27_preping as r27  # noqa: E402  (modules only: no re-run)
import test_t41_connect_background as t41  # noqa: E402
import test_t43_stop_pg as t43  # noqa: E402

SLOW_REPLY_S = 0.6  # below LIMIT_S: slow, not silent
NOT_SENT = "หยุดก่อนส่งคำสั่งไปที่ server"
SELECT, UPDATE = "select 'first'", "update t set a = 1"


class _StopCase(r27._LimitCase):
    def setUp(self) -> None:
        super().setUp()
        self.server.delay_match = "begin"
        # a modal dialog: the user agrees to the data change
        self.gui._confirm_data_change = lambda *_args, **_kwargs: True

    def job(self, sql: str, name: str = "J1") -> dict:
        return {"name": name, "profile": t41.MAIN, "query": sql}

    def windows(self) -> list:
        return [
            w for w in self.root.winfo_children() if isinstance(w, app.tk.Toplevel)
        ]

    def run_sql(self, sql: str) -> None:
        self.set_sql(sql)
        self.gui.execute_query()

    def export(self, jobs: List[dict]) -> None:
        self.filedialog.asksaveasfilename.return_value = os.path.join(
            self.folder, "out.xlsx"
        )
        self.gui.export_jobs_to_excel(jobs)

    def stop_during_begin(self, start: Callable[[], None], in_ping: bool) -> str:
        """Stop while "begin" waits for its answer; returns the final Logs."""
        for window in self.windows():  # results of the previous subtest
            window.destroy()
        self.server.delay_s = SLOW_REPLY_S
        self.server.statements.clear()
        start()
        self.assertTrue(
            self.pump_until(lambda: "begin transaction" in self.server.statements),
            self.log_text(),
        )
        self.assertEqual(self.gui._pg_queries == {}, in_ping)
        self.stop()
        self.idle()
        self.server.delay_s = 0.0
        return self.log_text()

    def assert_not_sent(self, log: str, *statements: str) -> None:
        self.pump(0.5)  # the run lock is refreshed every 0.3 s
        for sql in (*statements, "commit"):
            self.assertNotIn(sql, self.server.statements)
        self.assertEqual(log.count(NOT_SENT), 1, log)
        for word in ("ERROR", "Error", "      : Fail", "Job Failed", "❌ Q"):
            self.assertNotIn(word, log)
        self.messagebox.showerror.assert_not_called()
        self.messagebox.showwarning.assert_not_called()
        # no loading, error or result window is left
        self.assertEqual(self.windows(), [])
        for name in (
            "execute_btn",
            "export_excel_btn",
            "inspect_btn",
            "connect_btn",
            "run_all_btn",
            "save_job_btn",
        ):
            self.assertEqual(str(getattr(self.gui, name).cget("state")), "normal", name)
        self.assertIn("Run", self.gui.execute_btn.cget("text"))
        self.assertEqual(self.gui._active_db_connections, {})
        self.works_again()


class StopDuringPrePingTests(_StopCase):
    def check(self, start: Callable[[str], None], sql: str) -> str:
        log = self.stop_during_begin(lambda: start(sql), in_ping=True)
        self.assertIn(r27.SKIPPED, log)
        self.assert_not_sent(log, sql)
        return log

    def test_run(self) -> None:
        for sql in (SELECT, UPDATE):
            with self.subTest(sql):
                self.check(self.run_sql, sql)

    def test_run_with_the_loading_dialog_closed(self) -> None:
        def start(sql: str) -> None:
            self.run_sql(sql)
            for window in self.windows():
                window.destroy()

        self.check(start, UPDATE)

    def test_job(self) -> None:
        for sql in (SELECT, UPDATE):
            with self.subTest(sql):
                self.check(lambda sql: self.gui.run_job(self.job(sql)), sql)
                self.assertFalse(self.gui._running_job_ids)

    def test_run_script(self) -> None:
        self.check(
            lambda sql: self.gui.run_job(
                self.job(sql), log_sql=False, action="Run Script"
            ),
            UPDATE,
        )
        self.assertNotIn("update t", self.run_log())

    def test_run_all(self) -> None:
        for sql in (SELECT, UPDATE):
            with self.subTest(sql):
                jobs = [self.job(sql), self.job("select 'second'", "J2")]
                log = self.check(lambda _sql: self.gui.run_selected_job(jobs), sql)
                self.assertNotIn("select 'second'", self.server.statements)
                self.assertIn("1 job(s) not run", log)
                self.assertIn("Success : 0\nFail    : 0\n", log)

    def test_run_all_stopped_on_the_last_job(self) -> None:
        log = self.check(lambda sql: self.gui.run_selected_job([self.job(sql)]), UPDATE)
        self.assertNotIn("job(s) not run", log)

    def test_export(self) -> None:
        jobs = [self.job(SELECT), self.job("select 'second'", "J2")]
        log = self.check(lambda _sql: self.export(jobs), SELECT)
        self.assertNotIn("select 'second'", self.server.statements)
        self.assertIn("1 job(s) not exported", log)
        self.assertIn("❌ Failed: 0", log)


class StopAfterCheckoutTests(_StopCase):
    """A new connection is not pre-pinged: "begin" goes out after check-out."""

    def setUp(self) -> None:
        super().setUp()
        self.gui.engine.dispose()

    def test_slow_begin(self) -> None:
        for sql in (SELECT, UPDATE):
            with self.subTest(sql):
                self.gui.engine.dispose()
                log = self.stop_during_begin(lambda: self.run_sql(sql), in_ping=False)
                self.assertNotIn("query จบก่อน", log)  # it never started
                self.assert_not_sent(log, sql)

    def test_begin_ended_by_the_cancel(self) -> None:
        self.server.hang_match = "begin"
        self.server.statements.clear()
        self.run_sql(UPDATE)
        self.wait_hanging(self.server)
        self.assert_not_sent(self.stop_and_finish(), UPDATE)

    def test_begin_ended_by_the_cut(self) -> None:
        self.server.hang_match = "begin"
        self.server.cancel_mode = "false"
        self.server.statements.clear()
        self.run_sql(UPDATE)
        self.wait_hanging(self.server)
        log = self.stop_and_finish()
        self.assertIn(t43.CUT, log)
        self.assertNotIn(t43.CHECK_DATA, log)  # nothing was sent
        self.assert_not_sent(log, UPDATE)


class UnchangedTests(_StopCase):
    def test_stop_after_the_statement_was_sent(self) -> None:
        sql = "update t set a = 'hang'"
        self.run_sql(sql)
        self.wait_hanging(self.server)
        log = self.stop_and_finish()
        self.assertIn(sql, self.server.statements)
        self.assertNotIn("commit", self.server.statements)
        self.assertIn(t43.LAST.format(1), log)
        self.assertIn("57014", log)
        self.assertNotIn(NOT_SENT, log)

    def test_same_statements_on_the_wire(self) -> None:
        for fresh in (True, False):
            with self.subTest(fresh=fresh):
                if fresh:
                    self.gui.engine.dispose()
                self.server.statements.clear()
                self.run_sql(UPDATE)
                self.idle()
                sent = self.server.statements
                self.assertEqual(sent.count("begin transaction"), 1)
                self.assertEqual(sent[-2:], [UPDATE, "commit"])

    def _error_of(self, call: Callable[[], Any], bound: bool) -> Tuple[str, str]:
        self.gui.engine.dispose()  # a new connection: "begin" comes after check-out
        worker = app._with_stop_event(threading.Event() if bound else None, call)
        with self.assertRaises(Exception) as caught:
            worker()
        return type(caught.exception).__name__, str(caught.exception)

    def test_failing_begin_is_reported_as_before(self) -> None:
        """bound=False is the plain driver path, without the Stop check."""
        execute = self.server._execute
        calls = (
            lambda: self.gui._execute_modification(UPDATE),
            lambda: self.gui.read_sql_dataframe(SELECT),
        )
        for refuse, expected in ((True, "out of memory"), (False, "network error")):

            def begin_fails(sql: str, session: Any) -> Any:
                if not sql.startswith("begin"):
                    return execute(sql, session)
                if refuse:
                    return _fake_pg._error("53200", "out of memory")
                raise OSError("server closes the connection")

            for call in calls:
                with self.subTest(expected):
                    self.server._execute = begin_fails
                    plain = self._error_of(call, bound=False)
                    self.assertIn(expected, plain[1])
                    self.assertEqual(self._error_of(call, bound=True), plain)
        self.assertNotIn(UPDATE, self.server.statements)

    def test_the_connection_is_left_as_it_was(self) -> None:
        worker = app._with_stop_event(
            self.gui._stop_event, lambda: self.gui._execute_modification(UPDATE)
        )
        worker()
        with self.gui.engine.connect() as conn:
            self.assertNotIn("execute_simple", vars(conn.connection.dbapi_connection))


class StopBelongsToOneRunTests(_StopCase):
    def test_a_new_run_keeps_the_old_stop(self) -> None:
        old = self.gui._stop_event
        old.set()
        self.gui._start_stoppable_run()
        self.assertTrue(old.is_set())
        self.assertFalse(self.gui._stop_event.is_set())

        # the old run's worker is only now about to send
        def late() -> int:
            return self.gui._execute_modification(UPDATE)

        with self.assertRaises(app.StoppedBeforeSend):
            app._with_stop_event(old, late)()
        self.assertNotIn(UPDATE, self.server.statements)
        app._with_stop_event(self.gui._stop_event, late)()
        self.assertIn(UPDATE, self.server.statements)

    def test_other_databases_still_run(self) -> None:
        engine = t41.real_create_engine("sqlite://")
        self.addCleanup(engine.dispose)
        with engine.begin() as conn:
            conn.execute(text("create table t (a integer)"))
        stopped = threading.Event()
        stopped.set()
        sql = "insert into t values (1)"
        insert = app._with_stop_event(
            stopped, lambda: self.gui._execute_modification(sql, engine=engine)
        )
        self.assertEqual(insert(), 1)
        read = app._with_stop_event(
            stopped, lambda: self.gui.read_sql_dataframe("select a from t", engine=engine)
        )
        self.assertEqual(len(read()), 1)


if __name__ == "__main__":
    unittest.main()
