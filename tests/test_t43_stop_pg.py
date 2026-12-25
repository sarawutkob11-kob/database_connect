"""T43: the Stop button cancels PostgreSQL queries (AC-69 to AC-72, AC-74).

The real program (hidden Tk root, real run paths, real `pg_session`) runs on
files in a temp folder against fake PostgreSQL servers on 127.0.0.1. The two
10 s ceilings are lowered with patches. No real database is used.
"""

import os
import subprocess
import sys
import textwrap
import threading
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
import test_t41_connect_background as t41  # noqa: E402  (module only: no re-run)
from _fake_pg import FakePgServer  # noqa: E402

tk = app.tk

CEILING_S = 1.0
FIRST = (
    "⏹ Stop requested — cancelling {} running query(ies); remaining jobs are skipped."
)
LAST = (
    "⏹ Stop requested — cancelled {} running query(ies); remaining jobs are skipped."
)
NO_CANCEL = "This database driver cannot cancel a running query"
CUT = "จึงตัด connection ของ query นี้"
NOT_CUT = "และตัด connection ไม่ได้ — งานอาจยังรอ server อยู่"
CHECK_DATA = (
    "⚠ ไม่ทราบว่า INSERT/UPDATE (หรือคำสั่งแก้ข้อมูลอื่น) สำเร็จบน server หรือไม่ "
    "— ตรวจสอบก่อนรันซ้ำ"
)
BUSY = "ทำไม่ได้ระหว่างที่มีงานรันอยู่ — รอให้งานเสร็จหรือกด ⏹ Stop ก่อน"


class _PgCase(t41._AppCase):
    CEILING = CEILING_S

    def setUp(self) -> None:
        super().setUp()
        self._patch("create_engine", t41.real_create_engine)
        if self.CEILING is not None:
            for name in ("CANCEL_REPLY_TIMEOUT_S", "QUERY_END_TIMEOUT_S"):
                patcher = mock.patch.object(pg_session, name, self.CEILING)
                patcher.start()
                self.addCleanup(patcher.stop)
        self.extra_threads: List[threading.Thread] = []
        self.pid = 0
        self.server = self.connect()
        self.gui.open_result_popups.set(False)

    def _destroy_app(self) -> None:
        # nothing may still be waiting on a fake server when the root goes
        for thread in self.extra_threads:
            thread.join(5)
        super()._destroy_app()

    # ---- helpers -----------------------------------------------------------
    def pump_until(self, done: Callable[[], Any], timeout: float = 5.0) -> bool:
        """Run a real mainloop: the run workers call root.after() from threads."""
        end = time.monotonic() + timeout
        outcome = [False]

        def tick() -> None:
            outcome[0] = bool(done())
            if outcome[0] or time.monotonic() > end:
                self.root.quit()
            else:
                self.root.after(10, tick)

        self.root.after(0, tick)
        self.root.mainloop()
        return outcome[0]

    def pump(self, seconds: float) -> None:
        self.pump_until(lambda: False, seconds)

    def new_server(self, **kwargs: Any) -> FakePgServer:
        server = FakePgServer(**kwargs)
        self.addCleanup(server.close)
        return server

    def connect(self) -> FakePgServer:
        server = self.new_server()
        self.set_entry(self.gui.db_host, "127.0.0.1")
        self.set_entry(self.gui.db_port, str(server.port))
        self.gui.connect_btn.invoke()
        self.assertTrue(self.pump_until(lambda: not self.gui._connecting))
        self.assertIn("Connected", self.status())
        return server

    def set_sql(self, sql: str) -> None:
        self.gui.sql_context.config(state="normal")
        self.gui.sql_context.delete("1.0", tk.END)
        self.gui.sql_context.insert("1.0", sql)

    def wait_hanging(self, server: FakePgServer, count: int = 1) -> List[int]:
        self.assertTrue(
            self.pump_until(lambda: len(server.hanging_pids()) == count),
            self.log_text(),
        )
        return server.hanging_pids()

    def run_hang(self) -> None:
        self.set_sql("select 'hang'")
        self.gui.execute_query()
        (self.pid,) = self.wait_hanging(self.server)

    def stop(self) -> None:
        self.gui.stop_running_queries()

    def idle(self, timeout: float = 6.0) -> None:
        self.assertTrue(
            self.pump_until(lambda: not self.gui._is_busy(), timeout), self.log_text()
        )
        self.pump(0.2)  # the worker's last root.after

    def stop_and_finish(self) -> str:
        self.stop()
        self.idle()
        return self.log_text()

    def works_again(self) -> None:
        """AC-69, AC-72: the next run succeeds and the old Stop leaves it alone."""
        cancels = len(self.server.cancels)
        self.set_sql("select 'after'")
        self.gui.execute_query()
        self.idle()
        self.assertIn("select 'after'", self.server.statements)
        self.assertEqual(len(self.server.cancels), cancels)
        self.assertIn("Query executed successfully", self.log_text())

    def targets(self, server: FakePgServer) -> List[int]:
        return sorted(target for _caller, target in server.cancels)

    def run_log(self) -> str:
        folder = os.path.join(self.folder, "logs")
        names = [n for n in os.listdir(folder) if n.startswith("run_")]
        self.assertTrue(names, "no Logs/run_*.log written")
        content = ""
        for name in names:
            with open(os.path.join(folder, name), encoding="utf-8") as handle:
                content += handle.read()
        return content

    def assert_no_password(self) -> None:
        self.assertNotIn(t41.OLD_PW, self.log_text())
        self.assertNotIn(t41.OLD_PW, self.run_log())

    def query_in_thread(self, engine: Any) -> threading.Thread:
        """One more statement on a tracked engine, beside the GUI's own run."""

        def run() -> None:
            try:
                with engine.connect() as conn:
                    conn.execute(text("select 'hang'")).scalar()
            except Exception:
                pass  # cancelled or cut: that is the point

        thread = threading.Thread(target=run, daemon=True)
        thread.start()
        self.extra_threads.append(thread)
        return thread

    def jobs(self) -> List[dict]:
        return [
            {"name": name, "profile": t41.MAIN, "query": query}
            for name, query in (("J1", "select 'hang'"), ("J2", "select 'second'"))
        ]


class CancelTests(_PgCase):
    def test_ac69_ac72_first_line_at_once_busy_until_done_no_resend(self) -> None:
        self.server.cancel_reply_delay_s = 0.6  # query ends, answer still pending
        touched: List[str] = []

        def profile(frame: Any, what: str, _arg: Any) -> None:
            if what == "call" and threading.current_thread().name.startswith("pg-"):
                if "tkinter" in frame.f_code.co_filename or isinstance(
                    frame.f_locals.get("self"), app.DatabaseConnectorGUI
                ):
                    touched.append(frame.f_code.co_name)

        self.run_hang()
        threading.setprofile(profile)
        self.addCleanup(threading.setprofile, None)
        self.stop()
        log = self.log_text()
        self.assertIn(FIRST.format(1), log)
        self.assertNotIn(LAST.format(1), log)
        self.assertEqual(self.server.cancels, [])  # before anything is known
        self.stop()  # pressed again while cancelling

        self.assertTrue(self.pump_until(lambda: not self.gui._pg_queries))
        self.pump(0.1)
        self.assertTrue(self.gui._cancelling and self.gui._is_busy())
        statements = list(self.server.statements)
        entry_points = (
            self.gui.execute_query,
            lambda: self.gui.run_job(self.jobs()[1]),
            lambda: self.gui.run_selected_job(self.jobs()),
            lambda: self.gui.export_jobs_to_excel(self.jobs()),
            self.gui.list_tables,
            self.gui.connect_database,
        )
        for number, start in enumerate(entry_points, 1):
            start()
            self.assertEqual(self.log_text().count(BUSY), number, self.log_text())
        self.stop()
        self.assertEqual(self.server.statements, statements)
        self.assertFalse(self.gui._connecting)

        self.idle()
        log = self.log_text()  # the end of the run has cleared the Logs
        self.assertEqual(log.count(FIRST.format(1)), 1, log)
        self.assertEqual(log.count(LAST.format(1)), 1, log)
        self.assertLess(log.index(FIRST.format(1)), log.index(LAST.format(1)))
        self.assertIn("57014", log)  # the query itself ended as cancelled
        self.assertNotIn(NO_CANCEL, log)
        self.assertNotIn(CUT, log)
        self.assertEqual(self.targets(self.server), [self.pid])
        self.assertNotEqual(self.server.cancels[0][0], self.pid)  # new connection
        self.assertEqual(touched, [])
        self.messagebox.showerror.assert_not_called()
        self.messagebox.showwarning.assert_not_called()
        self.assert_no_password()
        self.works_again()

    def test_ac69_single_job(self) -> None:
        self.gui.run_job(self.jobs()[0])
        (self.pid,) = self.wait_hanging(self.server)
        log = self.stop_and_finish()
        self.assertIn(FIRST.format(1), log)
        self.assertIn(LAST.format(1), log)
        self.assertNotIn(NO_CANCEL, log)
        self.assertEqual(self.targets(self.server), [self.pid])
        self.assertFalse(self.gui._running_job_ids)
        self.works_again()

    def test_ac69_run_script_from_script_groups(self) -> None:
        self.gui.run_job(self.jobs()[0], log_sql=False, action="Run Script")
        (self.pid,) = self.wait_hanging(self.server)
        log = self.stop_and_finish()
        self.assertIn(LAST.format(1), log)
        self.assertEqual(self.targets(self.server), [self.pid])
        self.works_again()

    def _batch_skips_the_rest(self, final_line: str) -> None:
        self.gui.run_selected_job(self.jobs())
        self.wait_hanging(self.server)
        log = self.stop_and_finish()
        self.assertIn(final_line, log)
        self.assertIn("1 job(s) not run", log)
        self.assertNotIn("select 'second'", self.server.statements)
        self.works_again()

    def test_ac69_run_all_skips_the_rest(self) -> None:
        self._batch_skips_the_rest(LAST.format(1))

    def test_ac71_run_all_skips_the_rest_after_a_cut(self) -> None:
        self.server.cancel_mode = "false"
        self._batch_skips_the_rest(CUT)

    def test_ac69_export_skips_the_rest(self) -> None:
        self.filedialog.asksaveasfilename.return_value = os.path.join(
            self.folder, "out.xlsx"
        )
        self.gui.export_jobs_to_excel(self.jobs())
        (self.pid,) = self.wait_hanging(self.server)
        log = self.stop_and_finish()
        self.assertIn(FIRST.format(1), log)
        self.assertIn(LAST.format(1), log)
        self.assertIn("1 job(s) not exported", log)
        self.assertNotIn("select 'second'", self.server.statements)
        self.assertEqual(self.targets(self.server), [self.pid])
        self.works_again()

    def test_ac69_several_queries_at_once(self) -> None:
        self.run_hang()
        for _ in range(2):
            self.query_in_thread(self.gui.engine)
        pids = self.wait_hanging(self.server, 3)
        self.stop()
        self.assertIn(FIRST.format(3), self.log_text())
        self.stop()
        self.idle()
        self.assertIn(LAST.format(3), self.log_text())
        self.assertEqual(self.targets(self.server), pids)
        self.works_again()

    def test_ac71_one_cancelled_and_one_cut_at_once(self) -> None:
        other = self.new_server(first_pid=9000)
        other.cancel_mode = "false"
        engine = t41.real_create_engine(
            f"postgresql+pg8000://u:Pw1@127.0.0.1:{other.port}/x"
        )
        self.addCleanup(engine.dispose)
        self.gui._track_engine_connections(engine)
        self.run_hang()
        self.query_in_thread(engine)
        other_pids = self.wait_hanging(other)
        log = self.stop_and_finish()
        self.assertIn(FIRST.format(2), log)
        self.assertIn(LAST.format(1), log)
        self.assertEqual(log.count(CUT), 1, log)
        self.assertEqual(log.count(CHECK_DATA), 1, log)
        self.assertEqual(self.targets(self.server), [self.pid])
        self.assertEqual(self.targets(other), other_pids)
        other.finish(other_pids[0])  # the fake server still holds the cut query

    def test_ac69_ac74_with_an_oracle_and_a_mysql_connection_running(self) -> None:
        oracle, mysql = mock.Mock(spec=["cancel"]), mock.Mock(spec=[])
        self.run_hang()
        with self.gui._active_db_lock:
            self.gui._active_db_connections["ora"] = oracle
            self.gui._active_db_connections["my"] = mysql
        self.stop()
        self.stop()
        oracle.cancel.assert_called_once_with()
        self.assertIn(FIRST.format(2), self.log_text())
        with self.gui._active_db_lock:
            del self.gui._active_db_connections["ora"]
            del self.gui._active_db_connections["my"]
        self.idle()
        self.assertIn(LAST.format(2), self.log_text())
        self.works_again()

    def test_ac70_query_of_the_previous_connection(self) -> None:
        self.run_hang()
        old, new = self.server, self.new_server(first_pid=9000)
        engine = t41.real_create_engine(
            f"postgresql+pg8000://other:Other1@127.0.0.1:{new.port}/x"
        )
        self.addCleanup(engine.dispose)
        self.gui._replace_engine(engine, None, password="Other1")
        self.set_entry(self.gui.db_port, str(new.port))
        self.stop()
        self.idle()
        self.assertEqual(self.targets(old), [self.pid])
        self.assertEqual(old.sessions[-1].params["user"], "fake_user")
        self.assertEqual(new.sessions, [])


class CutTests(_PgCase):
    def _cut(self, *causes: str) -> str:
        """`causes`: the reasons accepted; exactly one of them has to be logged."""
        self.run_hang()
        self.stop()
        gaps, last = [0.0], [time.monotonic()]

        def done() -> bool:
            now = time.monotonic()
            gaps.append(now - last[0])
            last[0] = now
            return not self.gui._is_busy()

        self.assertTrue(self.pump_until(done, 6), self.log_text())
        self.assertLess(max(gaps), 0.5, "the window froze")
        self.pump(0.2)
        log = self.log_text()
        self.assertIn(FIRST.format(1), log)
        logged = [c for c in causes if f"⏹ Stop — {c} {CUT}" in log]
        self.assertEqual(len(logged), 1, log)
        (cause,) = logged
        self.assertEqual(log.count(CHECK_DATA), 1, log)
        self.assertNotIn(LAST.format(1), log)
        self.assertNotIn(NO_CANCEL, log)
        self.messagebox.showerror.assert_not_called()
        self.messagebox.showwarning.assert_not_called()
        run_log = self.run_log()
        self.assertIn(cause, run_log)
        self.assertIn(CHECK_DATA, run_log)
        self.assert_no_password()
        self.works_again()
        # the cut connection did not come back from the pool
        self.assertNotEqual(self.server.sessions[-1].pid, self.pid)
        self.assertNotIn("select 'after'", self._statements_of(self.pid))
        return log

    def _statements_of(self, pid: int) -> List[str]:
        return next(s.statements for s in self.server.sessions if s.pid == pid)

    def test_ac71_server_answers_false(self) -> None:
        self.server.cancel_mode = "false"
        self._cut("ยกเลิก query ไม่สำเร็จ (server answered false)")

    def test_ac71_server_answers_error(self) -> None:
        self.server.cancel_mode = "error"
        self._cut("ยกเลิก query ไม่สำเร็จ (permission denied to cancel)")

    def test_ac71_no_answer(self) -> None:
        self.server.cancel_mode = "silent"
        # The overall limit and the cancel socket's limit are the same length:
        # whichever is noticed first words the reason.
        self._cut(
            "ยกเลิก query ไม่สำเร็จ (no answer within 1 s)",
            "ยกเลิก query ไม่สำเร็จ (timed out)",
        )

    def test_ac71_no_answer_socket_limit_noticed_first(self) -> None:
        self.server.cancel_mode = "silent"
        # the coordinator wakes up late, as on a loaded machine
        with mock.patch.object(pg_session, "_POLL_S", CEILING_S + 0.6):
            self._cut("ยกเลิก query ไม่สำเร็จ (timed out)")

    def test_ac71_cancel_sent_but_query_does_not_end(self) -> None:
        self.server.cancel_mode = "noeffect"
        log = self._cut("ส่งคำสั่งยกเลิกแล้ว แต่ query ไม่จบภายใน 1 s")
        self.assertNotIn("ยกเลิก query ไม่สำเร็จ", log)

    def test_ac71_new_connection_refused_password_is_masked(self) -> None:
        self.run_hang()
        self.server.reject_login = f"too many clients, pw {t41.OLD_PW}"
        log = self.stop_and_finish()
        self.server.reject_login = ""
        self.assertIn(f"(too many clients, pw ***) {CUT}", log)
        self.assert_no_password()
        self.works_again()

    def test_ac71_data_change_is_cut_and_warned(self) -> None:
        self.server.cancel_mode = "noeffect"
        self.set_sql("update t set a='hang'")
        with mock.patch.object(self.gui, "_confirm_data_change", return_value=True):
            self.gui.execute_query()
        self.wait_hanging(self.server)
        log = self.stop_and_finish()
        self.assertIn(CUT, log)
        self.assertIn(CHECK_DATA, log)
        self.works_again()


class NotCutAndFailureTests(_PgCase):
    def _assert_not_cut(self) -> str:
        self.assertTrue(self.pump_until(lambda: not self.gui._cancelling))
        log = self.log_text()
        self.assertIn(NOT_CUT, log)
        self.assertNotIn(CUT, log)
        self.assertNotIn(CHECK_DATA, log)
        self.assertTrue(self.gui._is_busy())  # the query is still running
        self.server.finish(self.pid)
        self.idle()
        self.works_again()
        return log

    def test_ac71_socket_could_not_be_closed(self) -> None:
        self.server.cancel_mode = "false"
        self.run_hang()
        with mock.patch.object(pg_session, "_close_socket", side_effect=OSError("x")):
            self.stop()
            self._assert_not_cut()

    def test_ac71_connection_already_without_socket(self) -> None:
        self.run_hang()
        (query,) = self.gui._pg_queries.values()
        connection = query.dbapi_connection
        used, connection._usock = connection._usock, None
        self.stop()
        self.assertTrue(self.pump_until(lambda: not self.gui._cancelling))
        connection._usock = used  # so the query can end normally
        self.assertIn("(connection is already closed)", self._assert_not_cut())

    def test_ac72_query_ends_by_itself_while_cancelling(self) -> None:
        self.server.cancel_mode = "silent"
        self.run_hang()
        self.stop()
        self.assertTrue(self.pump_until(lambda: self.server.cancels))
        self.server.finish(self.pid)
        self.idle()
        log = self.log_text()
        self.assertIn("⏹ Stop — query จบก่อนที่คำสั่งยกเลิกมีผล", log)
        self.assertNotIn(CUT, log)
        self.works_again()
        # the cancel may still land: the next query got another backend
        self.assertNotEqual(self.server.sessions[-1].pid, self.pid)

    def _stop_without_threads(self, refuse: Callable[[threading.Thread], bool]) -> None:
        self.run_hang()
        real_start = threading.Thread.start

        def start(thread: threading.Thread) -> None:
            if refuse(thread):
                raise RuntimeError("can't start new thread")
            real_start(thread)

        with mock.patch.object(threading.Thread, "start", start):
            log = self.stop_and_finish()
        self.assertFalse(self.gui._cancelling)
        self.assertIn(f"(can't start new thread) {CUT}", log)
        self.works_again()

    def test_ac72_coordinator_thread_cannot_start(self) -> None:
        self._stop_without_threads(
            lambda t: getattr(t, "_target", None) is pg_session.stop_queries
        )

    def test_ac72_worker_threads_cannot_start(self) -> None:
        self._stop_without_threads(lambda t: t.name in ("pg-stop", "pg-cancel"))


class RealCeilingTests(_PgCase):
    CEILING = None

    def test_ac72_a_cancelled_query_does_not_wait_for_the_ceilings(self) -> None:
        self.assertEqual(
            (pg_session.CANCEL_REPLY_TIMEOUT_S, pg_session.QUERY_END_TIMEOUT_S),
            (10.0, 10.0),
        )
        self.run_hang()
        started = time.monotonic()
        self.stop()
        self.idle()
        self.assertLess(time.monotonic() - started, 3.0)
        self.works_again()


class BusyAndButtonTests(t41._AppCase):
    def test_busy_message_during_connect_does_not_suggest_stop(self) -> None:
        self.start_connect()
        self.gui.execute_query()
        self.gui.list_tables()
        for action in ("Run", "Tables"):
            self.assertRegex(
                self.log_text(),
                f"⏳ {action}[^\n]*: ทำไม่ได้ระหว่างที่มีงานรันอยู่ — รอให้ Connect เสร็จก่อน\n",
            )
        self.assertNotIn("กด ⏹ Stop", self.log_text())
        self.finish()


class OtherDatabaseMessageTests(t41._AppCase):
    """AC-74: no PostgreSQL query running means the old cancel path and lines."""

    def _stop(self, connection: Any) -> str:
        self.gui.results_text.delete("1.0", tk.END)
        with self.gui._active_db_lock:
            self.gui._active_db_connections["r"] = connection
        with mock.patch.object(pg_session, "stop_queries") as stop_queries:
            self.gui.stop_running_queries()
        stop_queries.assert_not_called()
        self.assertFalse(self.gui._cancelling)
        with self.gui._active_db_lock:
            self.gui._active_db_connections.clear()
        return self.log_text()

    def test_ac74_oracle(self) -> None:
        connection = mock.Mock(spec=["cancel"])
        log = self._stop(connection)
        connection.cancel.assert_called_once_with()
        self.assertEqual(log, f"\n{LAST.format(1)}\n\n")

    def test_ac74_mysql_and_sql_server(self) -> None:
        log = self._stop(mock.Mock(spec=[]))
        self.assertEqual(
            log,
            "\n⏹ Stop requested — remaining jobs are skipped. This database driver "
            "cannot cancel a running query, so the current one finishes first.\n\n",
        )


CLOSE_SCRIPT = """
import sys, tempfile
from unittest import mock
sys.path[:0] = [{tests!r}, {root!r}]
import test_t41_connect_background as t41
import database_connect_gui as app
import pg_session
from _fake_pg import FakePgServer

folder = tempfile.TemporaryDirectory()
t41.write_files(folder.name)
app.APP_DIR = folder.name
app.__file__ = folder.name + "/database_connect_gui.py"
app.messagebox = mock.Mock()
app.messagebox.askyesno.side_effect = [False, True]
server = FakePgServer()
server.cancel_mode = "silent"
window = app.tk.Tk()
window.withdraw()
gui = app.DatabaseConnectorGUI(window)
for entry, value in ((gui.db_host, "127.0.0.1"), (gui.db_port, str(server.port))):
    entry.delete(0, "end")
    entry.insert(0, value)

def wait(done, then):
    window.after(20, lambda: then() if done() else wait(done, then))

def run():
    gui.sql_context.delete("1.0", "end")
    gui.sql_context.insert("1.0", "select 'hang'")
    gui.execute_query()
    wait(server.hanging_pids, stop)

def stop():
    gui.stop_running_queries()
    assert gui._cancelling
    gui.on_closing()  # answered No: the window stays
    assert window.winfo_exists() and gui._cancelling
    print("kept", flush=True)
    gui.on_closing()  # answered Yes

gui.connect_btn.invoke()
wait(lambda: not gui._connecting, run)
window.mainloop()
print("closed", app.messagebox.askyesno.call_count, flush=True)
"""


class CloseWhileCancellingTests(unittest.TestCase):
    def test_closing_asks_first_and_the_process_ends(self) -> None:
        script = textwrap.dedent(CLOSE_SCRIPT).format(
            tests=TESTS_DIR, root=os.path.dirname(TESTS_DIR)
        )
        done = subprocess.run(
            [sys.executable, "-c", script],
            capture_output=True,
            text=True,
            timeout=30,
        )
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(done.stdout.split(), ["kept", "closed", "2"], done.stderr)
        self.assertNotIn("Traceback", done.stderr)


if __name__ == "__main__":
    unittest.main()
