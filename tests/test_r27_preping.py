"""R1, R2 (review Round 27): PostgreSQL that stops answering before a run.

The app connects, the server then keeps accepting data without replying, and the
first Run / Job / Export / Tables sends SQLAlchemy's pre-ping into the silence.
That wait has a limit; the user's own statements never do. The real program runs
against a fake server on 127.0.0.1. No real database is used.
"""

import os
import ssl
import sys
import tempfile
import time
import unittest
from typing import Any, Callable, List
from unittest import mock

TESTS_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, TESTS_DIR)
sys.path.insert(0, os.path.dirname(TESTS_DIR))

from sqlalchemy import text  # noqa: E402

import database_connect_gui as app  # noqa: E402
import pg_session  # noqa: E402
import test_t41_connect_background as t41  # noqa: E402  (modules only: no re-run)
import test_t42_pg_session as t42  # noqa: E402
import test_t43_stop_pg as t43  # noqa: E402
from _fake_pg import SILENT_AT_LOGIN, FakePgServer  # noqa: E402

LIMIT_S = 1.0  # instead of the app's 10 s
MARGIN_S = 2.0
SLOW_S = LIMIT_S + 0.6
SKIPPED = "\n⏹ Stop requested — remaining jobs are skipped.\n"


class _LimitCase(t43._PgCase):
    """After setUp the app is connected and nothing has used the connection yet."""

    def setUp(self) -> None:
        patcher = mock.patch.object(app, "PG_RESPONSE_TIMEOUT_S", LIMIT_S)
        patcher.start()
        self.addCleanup(patcher.stop)
        super().setUp()

    def pooled_timeout(self) -> Any:
        """Socket timeout of the idle connection."""
        with self.gui.engine.pool._pool.mutex:
            (record,) = self.gui.engine.pool._pool.queue
        return record.dbapi_connection._usock.gettimeout()


class _SilenceCase(_LimitCase):
    def _run_against_silence(self, start: Callable[[], None]) -> None:
        self.server.hang_match = "begin"  # first statement of the pre-ping
        started = time.monotonic()
        start()
        (hung,) = self.wait_hanging(self.server)
        self.assertEqual(self.gui._pg_queries, {})  # nothing Stop could cancel
        self.assertTrue(
            self.pump_until(lambda: not self.gui._is_busy(), LIMIT_S + MARGIN_S),
            "still waiting for the pre-ping",
        )
        self.assertGreater(time.monotonic() - started, LIMIT_S * 0.8)
        self.pump(0.5)  # the run lock is refreshed every 0.3 s
        self._assert_usable_again()
        shown = self.log_text() + str(self.messagebox.mock_calls)
        self.assertRegex(shown, "timed out|TimeoutError")  # Tables logs the type only
        self.assert_no_password()
        self.assertNotIn(t41.OLD_PW, str(self.messagebox.mock_calls))

        self.works_again()  # the server answers again
        (session,) = [s for s in self.server.sessions if "select 'after'" in s.statements]
        self.assertNotEqual(session.pid, hung)

    def _assert_usable_again(self) -> None:
        for name in ("execute_btn", "export_excel_btn", "inspect_btn", "connect_btn"):
            self.assertEqual(t41.state_of(getattr(self.gui, name)), "normal", name)
        self.assertEqual(self.gui._active_db_connections, {})
        self.assertFalse(getattr(self.gui, "_running_job_ids", None))
        self.assertEqual(self.toplevels("Loading Tables..."), [])

    def _run(self) -> None:
        self.set_sql("select 'first'")
        self.gui.execute_query()

    def _export(self) -> None:
        self.filedialog.asksaveasfilename.return_value = os.path.join(
            self.folder, "out.xlsx"
        )
        self.gui.export_jobs_to_excel(self.one_job())

    def one_job(self) -> List[dict]:
        return [{"name": "J1", "profile": t41.MAIN, "query": "select 'first'"}]



class SilentBeforeRunTests(_SilenceCase):
    def test_run(self) -> None:
        self._run_against_silence(self._run)

    def test_job(self) -> None:
        self._run_against_silence(lambda: self.gui.run_job(self.one_job()[0]))

    def test_run_selected_jobs(self) -> None:
        self._run_against_silence(lambda: self.gui.run_selected_job(self.one_job()))

    def test_export(self) -> None:
        self._run_against_silence(self._export)

    def test_tables(self) -> None:  # one database: the profile has db_name
        self.assertEqual(self.gui.engine.url.database, "fake_db")
        self._run_against_silence(self.gui.list_tables)

    def test_tables_of_all_databases(self) -> None:  # connected without db_name
        self.set_entry(self.gui.db_name, "")
        self.server = self.connect()
        self._run_against_silence(self.gui.list_tables)
        self.assertIn("No tables found", str(self.messagebox.mock_calls))

    def test_server_stays_silent_then_recovers(self) -> None:
        self.server.hang_match = "begin"
        self.server.silent_at = SILENT_AT_LOGIN  # new connections get no answer either
        for _ in range(2):
            self._run()
            self.assertTrue(
                self.pump_until(lambda: not self.gui._is_busy(), LIMIT_S + MARGIN_S)
            )
            self.pump(0.5)  # the run lock is refreshed every 0.3 s
            self._assert_usable_again()
        self.assertNotIn("select 'first'", self.server.statements)
        self.server.silent_at = None
        self.works_again()

    def test_stop_during_the_silence(self) -> None:
        self.server.hang_match = "begin"
        self._run()
        self.wait_hanging(self.server)
        self.stop()
        self.assertIn(SKIPPED, self.log_text())
        self.assertNotIn(t43.NO_CANCEL, self.log_text())
        self.idle(LIMIT_S + MARGIN_S)
        self.works_again()


class RunAllSilentTests(_SilenceCase):
    """R1 + R2: several jobs against a server that stays silent, then Stop."""

    def test_stop_skips_the_remaining_jobs(self) -> None:
        jobs = [
            {"name": name, "profile": t41.MAIN, "query": f"select '{name}'"}
            for name in ("J1", "J2", "J3")
        ]
        self.server.hang_match = "begin"
        self.server.silent_at = SILENT_AT_LOGIN  # the reconnect gets no answer too
        started = time.monotonic()
        self.gui.run_selected_job(jobs)
        self.wait_hanging(self.server)
        self.assertEqual(str(self.gui.run_all_btn.cget("state")), "disabled")
        self.stop()
        self.assertIn(SKIPPED, self.log_text())
        # only J1 is waited for: its pre-ping, then one reconnect
        self.assertTrue(
            self.pump_until(lambda: not self.gui._is_busy(), 2 * (LIMIT_S + MARGIN_S))
        )
        self.assertLess(time.monotonic() - started, 2 * LIMIT_S + MARGIN_S)
        self.pump(0.5)
        log = self.log_text()
        self.assertIn(SKIPPED, log)
        self.assertNotIn(t43.NO_CANCEL, log)
        self.assertIn("2 job(s) not run", log)
        self._assert_usable_again()
        self.assertEqual(str(self.gui.run_all_btn.cget("state")), "normal")
        self.assertEqual(str(self.gui.save_job_btn.cget("state")), "normal")
        for name in ("J1", "J2", "J3"):
            self.assertNotIn(f"select '{name}'", self.server.statements)
        self.server.silent_at = None
        self.works_again()


class TlsSilentTests(_SilenceCase):
    """R1 over TLS: the limit is set on the SSL socket pg8000 reads from."""

    @classmethod
    def setUpClass(cls) -> None:
        with tempfile.TemporaryDirectory() as folder:
            made = t42._write_certificate(folder)
            if made is None:
                raise unittest.SkipTest("no cryptography package or openssl")
            cls.context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            cls.context.load_cert_chain(*made)

    def new_server(self, **kwargs: Any) -> FakePgServer:
        return super().new_server(ssl_context=self.context, **kwargs)

    def test_silent_pre_ping(self) -> None:
        with self.gui.engine.connect() as conn:
            self.assertIsInstance(conn.connection.dbapi_connection._usock, ssl.SSLSocket)
        self.assertEqual(self.pooled_timeout(), LIMIT_S)
        self._run_against_silence(self._run)

    def test_slow_query_is_not_limited(self) -> None:
        self.server.delay_s = SLOW_S
        self.set_sql("select 'slow'")
        self.gui.execute_query()
        self.idle(SLOW_S + 5)
        self.assertIn("Query executed successfully", self.log_text())
        self.assertEqual(len(self.server.sessions), 1)  # not cut, not replaced


class ConnectProbeTests(_LimitCase):
    """The rollback that ends the probe is still limited (AC-60, AC-63)."""

    def _hang_after_probe(self) -> FakePgServer:
        server = self.new_server()
        execute = server._execute

        def watched(sql: str, session: Any) -> Any:
            if sql.strip() == "SELECT 1":
                server.hang_match = "rollback"
            return execute(sql, session)

        server._execute = watched
        return server

    def test_connect(self) -> None:
        server = self._hang_after_probe()
        self.set_entry(self.gui.db_port, str(server.port))
        self.gui._show_connection_error = mock.Mock()  # a modal dialog
        self.gui.connect_btn.invoke()
        self.wait_hanging(server)
        self.assertTrue(
            self.pump_until(lambda: not self.gui._connecting, LIMIT_S + MARGIN_S)
        )
        self.gui._show_connection_error.assert_called_once()

    def test_test_connection(self) -> None:
        server = self._hang_after_probe()
        started = time.monotonic()
        ok, message = self.gui._run_connection_test(
            "PostgreSQL", "u", "p", "127.0.0.1", str(server.port), "d"
        )
        self.assertFalse(ok, message)
        self.assertEqual(len(server.hanging_pids()), 1)
        self.assertLess(time.monotonic() - started, LIMIT_S + MARGIN_S)

    def test_idle_connection_is_limited_right_after_connect(self) -> None:
        self.assertEqual(self.pooled_timeout(), LIMIT_S)


class NoLimitOnUserStatementsTests(_LimitCase):
    """AC-61."""

    def _slow(self, conn: Any) -> None:
        self.assertIsNone(conn.connection.dbapi_connection._usock.gettimeout())
        started = time.monotonic()
        self.assertEqual(conn.execute(text("select 'slow'")).scalar(), "1")
        self.assertGreaterEqual(time.monotonic() - started, SLOW_S)

    def test_first_new_and_reused_connections(self) -> None:
        self.server.delay_s = SLOW_S
        engine = self.gui.engine
        with engine.connect() as first, engine.connect() as second:
            used = first.connection.dbapi_connection
            self.assertIsNot(used, second.connection.dbapi_connection)
            self._slow(first)
            self._slow(second)
        with engine.connect() as again:
            self._slow(again)

    def test_slow_commit_and_rollback(self) -> None:
        for word in ("commit", "rollback"):
            with self.subTest(word):
                self.server.delay_s = 0.0
                with self.gui.engine.connect() as conn:
                    used = conn.connection.dbapi_connection
                    conn.execute(text("update t set a = 1"))
                    self.server.delay_match, self.server.delay_s = word, SLOW_S
                    if word == "commit":
                        conn.commit()
                self.server.delay_s = 0.0
                with self.gui.engine.connect() as conn:  # kept, not replaced
                    self.assertIs(conn.connection.dbapi_connection, used)

    def test_tables_engine_connections(self) -> None:
        engine = t41.real_create_engine(
            self.gui.engine.url, connect_args={"timeout": LIMIT_S}
        )
        self.addCleanup(engine.dispose)
        app.unblock_pg_socket(engine, "PostgreSQL")  # as list_tables does: no pre-ping
        self.gui._track_engine_connections(engine)
        self.server.delay_s = SLOW_S
        for _ in range(2):
            with engine.connect() as conn:
                self._slow(conn)


class ClosedSocketTests(_LimitCase):
    def test_check_in_after_the_socket_was_cut_or_closed(self) -> None:
        def cut(conn: Any) -> None:
            (query,) = self.gui._pg_queries.values()
            self.assertTrue(pg_session.sever(query))

        def close(conn: Any) -> None:
            conn.connection.dbapi_connection.close()

        for end in (cut, close):
            with self.subTest(end.__name__):
                with self.gui.engine.connect() as conn:
                    old = conn.connection.dbapi_connection
                    end(conn)
                self.assertEqual(self.gui._pg_queries, {})
                with self.gui.engine.connect() as conn:
                    self.assertIsNot(conn.connection.dbapi_connection, old)
                    self.assertEqual(conn.execute(text("select 1")).scalar(), "1")


class StopMessageTests(_LimitCase):
    """R2: Stop with no PostgreSQL query to cancel."""

    def _stop_text(self) -> str:
        self.gui.results_text.delete("1.0", "end")
        self.gui._batch_running = True
        self.stop()
        self.gui._batch_running = False
        return self.log_text()

    def test_no_query_running(self) -> None:
        self.assertEqual(self._stop_text(), SKIPPED + "\n")

    def test_query_of_a_driver_without_cancel_keeps_the_old_text(self) -> None:
        with self.gui._active_db_lock:
            self.gui._active_db_connections["my"] = mock.Mock(spec=[])
        log = self._stop_text()
        with self.gui._active_db_lock:
            self.gui._active_db_connections.clear()
        self.assertIn(t43.NO_CANCEL, log)


class _FakeOracle:
    def __init__(self) -> None:
        self.cancel = mock.Mock()


class StopTextUnchangedTests(_LimitCase):
    """R2: every other Stop text is the same, character for character."""

    OLD = (
        "\n⏹ Stop requested — remaining jobs are skipped. "
        "This database driver cannot cancel a running query, "
        "so the current one finishes first.\n"
    )

    def _stop_text(self, engine: Any, connections: dict) -> str:
        original = self.gui.engine
        self.gui.results_text.delete("1.0", "end")
        self.gui.engine = engine
        with self.gui._active_db_lock:
            self.gui._active_db_connections.update(connections)
        self.gui._batch_running = True
        try:
            self.stop()
            return self.gui.results_text.get("1.0", "end-1c")
        finally:
            self.gui._batch_running = False
            with self.gui._active_db_lock:
                self.gui._active_db_connections.clear()
            self.gui.engine = original

    def test_oracle_mysql_sql_server(self) -> None:
        for url in (
            "oracle+oracledb://u:p@127.0.0.1:1/?service_name=x",
            "mysql+pymysql://u:p@127.0.0.1:1/d",
            "mssql+pyodbc://u:p@dsn",
        ):
            with self.subTest(url.split(":")[0]):
                engine = t41.real_create_engine(url)  # nothing is connected
                self.addCleanup(engine.dispose)
                self.assertEqual(self._stop_text(engine, {}), self.OLD)
                running = {"r": mock.Mock(spec=[])}
                self.assertEqual(self._stop_text(engine, running), self.OLD)

    def test_oracle_query_that_can_be_cancelled(self) -> None:
        connection = _FakeOracle()
        self.assertEqual(
            self._stop_text(None, {"r": connection}),
            "\n⏹ Stop requested — cancelled 1 running query(ies); "
            "remaining jobs are skipped.\n",
        )
        connection.cancel.assert_called_once_with()

    def test_postgresql_query_running(self) -> None:
        self.run_hang()
        log = self.stop_and_finish()
        for line in (t43.FIRST.format(1), t43.LAST.format(1)):
            self.assertIn(f"\n{line}\n", log)
        self.assertNotIn(SKIPPED, log)
        self.assertNotIn(t43.NO_CANCEL, log)


if __name__ == "__main__":
    unittest.main()
