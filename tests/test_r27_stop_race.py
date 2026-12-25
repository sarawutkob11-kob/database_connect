"""R3 (review Round 27), QA cases: Stop racing the send of a PostgreSQL statement.

Random and forced timing, session-changing statements, TLS, a second run started
right after Stop, Stop on a later job, and the other database types. The real
program runs against a fake server on 127.0.0.1. No real database is used.
"""

import os
import random
import ssl
import sys
import tempfile
import threading
import unittest
from typing import Any, Tuple
from unittest import mock

TESTS_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, TESTS_DIR)
sys.path.insert(0, os.path.dirname(TESTS_DIR))

import openpyxl  # noqa: E402

import database_connect_gui as app  # noqa: E402
import test_r27_preping as r27  # noqa: E402  (modules only: no re-run)
import test_r27_stop_before_send as sbs  # noqa: E402
import test_t42_pg_session as t42  # noqa: E402
import test_t43_stop_pg as t43  # noqa: E402

ROUNDS = 40


class RandomTimingTests(sbs._StopCase):
    """R3: every Stop is either "not sent" or "sent, with a cancel behind it"."""

    def test_r3_stop_at_random_moments_around_an_update(self) -> None:
        rng = random.Random(27)
        seen = {True: 0, False: 0}
        for number in range(ROUNDS):
            hangs = number % 2 == 0  # a statement that stays running until stopped
            sql = f"update t set a = {number}" + (" /* hang */" if hangs else "")
            with self.subTest(number=number, sql=sql):
                if rng.random() < 0.3:
                    self.gui.engine.dispose()  # "begin" after check-out, no pre-ping
                self.server.statements.clear()
                self.server.cancels.clear()
                self.server.delay_s = rng.uniform(0.0, 0.05)
                self.run_sql(sql)
                self.pump(rng.uniform(0.0, 0.15))
                self.stop()
                self.idle(10.0)
                log, statements = self.log_text(), list(self.server.statements)
                sent = sql in statements
                seen[sent] += 1
                if sent:
                    self.assertNotIn(sbs.NOT_SENT, log)
                    if hangs:
                        self.assertNotIn("commit", statements)
                        self.assertTrue(self.server.cancels, log)
                else:
                    self.assertEqual(log.count(sbs.NOT_SENT), 1, log)
                    self.assertNotIn("commit", statements)
                    self.assertNotIn(t43.CHECK_DATA, log)
                for pid in self.server.hanging_pids():
                    self.server.finish(pid)
        # both sides of the race were really exercised
        self.assertTrue(seen[True] and seen[False], seen)
        self.server.delay_s = 0.0
        self.works_again()

    def test_r3_cancel_that_arrives_before_the_statement(self) -> None:
        """The cancel finds nothing to end: the query is cut and reported."""
        sql = "update t set a = 'hang'"
        self.server.delay_match, self.server.delay_s = "hang", 0.4
        self.server.statements.clear()
        self.run_sql(sql)
        self.assertTrue(self.pump_until(lambda: sql in self.server.statements))
        self.stop()
        self.idle(10.0)
        log = self.log_text()
        self.assertTrue(self.server.cancels)
        self.assertIn(t43.CUT, log)
        self.assertIn(t43.CHECK_DATA, log)
        self.assertNotIn(sbs.NOT_SENT, log)
        self.assertNotIn("commit", self.server.statements)


class SessionStatementTests(sbs._StopCase):
    """R3: a stopped SET leaves no connection behind in a wrong state."""

    SQL = "set search_path to other"

    def test_r3_set_is_not_sent_and_its_connection_is_not_reused(self) -> None:
        for in_ping in (True, False):
            with self.subTest(in_ping=in_ping):
                if not in_ping:
                    self.gui.engine.dispose()
                before = len(self.server.sessions)
                log = self.stop_during_begin(
                    lambda: self.run_sql(self.SQL), in_ping=in_ping
                )
                self.assertNotIn(self.SQL, self.server.statements)
                self.assertNotIn("commit", self.server.statements)
                self.assertEqual(log.count(sbs.NOT_SENT), 1, log)
                used = [
                    s
                    for s in self.server.sessions[max(before - 1, 0) :]
                    if "begin transaction" in s.statements
                ][-1]
                self.assertTrue(used.closed.wait(5), "connection was kept")
                self.works_again()
                (after,) = [
                    s
                    for s in self.server.sessions[before - 1 :]
                    if "select 'after'" in s.statements and not s.closed.is_set()
                ]
                self.assertIsNot(after, used)


class SecondRunTests(sbs._StopCase):
    def test_r3_run_right_after_stop_waits_for_the_old_worker(self) -> None:
        self.server.delay_s = sbs.SLOW_REPLY_S
        self.server.statements.clear()
        self.run_sql(sbs.UPDATE)
        self.assertTrue(
            self.pump_until(lambda: "begin transaction" in self.server.statements)
        )
        self.stop()
        stopped = self.gui._stop_event
        self.run_sql("update t set a = 2")  # refused: the old worker is still alive
        self.assertIs(self.gui._stop_event, stopped)
        self.assertIn(t43.BUSY, self.log_text())
        self.idle()
        self.server.delay_s = 0.0
        for sql in (sbs.UPDATE, "update t set a = 2", "commit"):
            self.assertNotIn(sql, self.server.statements)
        self.works_again()


class LaterJobTests(sbs._StopCase):
    """R3: Stop while the second job waits keeps what the first one did."""

    def _slow_after(self, marker: str) -> None:
        received = self.server._received
        self.server.delay_s = 0.0
        begins: list = []
        self.begins_after_marker = begins

        def spy(sql: str, session: Any) -> bool:
            if marker in self.server.statements and sql.startswith("begin"):
                self.server.delay_s = sbs.SLOW_REPLY_S
                begins.append(sql)
            return received(sql, session)

        self.server._received = spy

    def test_r3_run_all(self) -> None:
        first, second = sbs.UPDATE, "update t set a = 2"
        self._slow_after("commit")
        self.server.statements.clear()
        self.gui.run_selected_job([self.job(first), self.job(second, "J2")])
        self.assertTrue(self.pump_until(lambda: bool(self.begins_after_marker)))
        self.stop()
        self.idle()
        log = self.log_text()
        self.assertEqual(self.server.statements.count("commit"), 1)
        self.assertNotIn(second, self.server.statements)
        self.assertIn(f"Stopped — J2: {sbs.NOT_SENT}", log)
        self.assertIn("Success : 1\nFail    : 0\n", log)

    def test_r3_export(self) -> None:
        second = "select 'second'"
        self._slow_after(sbs.SELECT)
        self.server.statements.clear()
        self.export([self.job(sbs.SELECT), self.job(second, "J2")])
        self.assertTrue(self.pump_until(lambda: bool(self.begins_after_marker)))
        self.stop()
        self.idle()
        self.assertNotIn(second, self.server.statements)
        self.assertIn(f"Stopped — J2: {sbs.NOT_SENT}", self.log_text())
        book = openpyxl.load_workbook(os.path.join(self.folder, "out.xlsx"))
        self.addCleanup(book.close)
        self.assertEqual(book.sheetnames, ["J1"])
        self.messagebox.showerror.assert_not_called()


class TlsStopBeforeSendTests(sbs._StopCase):
    """R3 over TLS: pg8000 uses it whenever the server offers it."""

    @classmethod
    def setUpClass(cls) -> None:
        with tempfile.TemporaryDirectory() as folder:
            made = t42._write_certificate(folder)
            if made is None:
                raise unittest.SkipTest("no cryptography package or openssl")
            cls.context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            cls.context.load_cert_chain(*made)

    def new_server(self, **kwargs: Any) -> Any:
        return super().new_server(ssl_context=self.context, **kwargs)

    def test_r3_stop_during_the_pre_ping(self) -> None:
        log = self.stop_during_begin(lambda: self.run_sql(sbs.UPDATE), in_ping=True)
        self.assertTrue(self.server.sessions[-1].tls)
        self.assertIn(r27.SKIPPED, log)
        self.assert_not_sent(log, sbs.UPDATE)

    def test_r3_stop_after_checkout(self) -> None:
        self.gui.engine.dispose()
        log = self.stop_during_begin(lambda: self.run_sql(sbs.UPDATE), in_ping=False)
        self.assert_not_sent(log, sbs.UPDATE)

    def test_r3_begin_ended_by_the_cut(self) -> None:
        self.gui.engine.dispose()
        self.server.hang_match, self.server.cancel_mode = "begin", "false"
        self.server.statements.clear()
        self.run_sql(sbs.UPDATE)
        self.wait_hanging(self.server)
        log = self.stop_and_finish()
        self.assertIn(t43.CUT, log)
        self.assertNotIn(t43.CHECK_DATA, log)
        self.assert_not_sent(log, sbs.UPDATE)


class OtherDatabaseTests(unittest.TestCase):
    """R3 is PostgreSQL only: a set Stop holds nothing back elsewhere."""

    def engine(self, name: str, driver: str) -> Tuple[Any, Any, Any]:
        engine = mock.MagicMock()
        engine.dialect.name, engine.dialect.driver = name, driver
        conn = engine.connect.return_value.__enter__.return_value
        conn.exec_driver_sql.return_value.rowcount = 3
        cursor = engine.raw_connection.return_value.cursor.return_value
        cursor.description = [("A",)]
        cursor.fetchall.return_value = [(1,)]
        return engine, conn, cursor

    def test_r3_statements_still_run(self) -> None:
        gui = object.__new__(app.DatabaseConnectorGUI)
        stopped = threading.Event()
        stopped.set()
        for name, driver in (
            ("oracle", "oracledb"),
            ("mysql", "pymysql"),
            ("mssql", "pyodbc"),
        ):
            with self.subTest(name):
                engine, conn, cursor = self.engine(name, driver)
                change = app._with_stop_event(
                    stopped,
                    lambda: gui._execute_modification("update t set a=1", engine=engine),
                )
                self.assertEqual(change(), 3)
                conn.exec_driver_sql.assert_called_once()
                conn.commit.assert_called_once()
                read = app._with_stop_event(
                    stopped,
                    lambda: gui.read_sql_dataframe("select a from t", engine=engine),
                )
                self.assertEqual(len(read()), 1)
                cursor.execute.assert_called_once_with("select a from t")


if __name__ == "__main__":
    unittest.main()
