"""T44: the Stop button ends Tables (AC-65 to AC-68, AC-73).

Two layers:
- `StepTests`: stubbed engines and inspector. Stop is pressed during every single
  database step, for every database type, in both Tables modes.
- the PostgreSQL classes: the real program (hidden Tk root, real buttons, real
  pg8000, real inspector, real `pg_session`) against a fake server on 127.0.0.1.
No real database is used.
"""

import os
import sys
import threading
import time
import unittest
from typing import Any, List, Optional
from unittest import mock

TESTS_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, TESTS_DIR)
sys.path.insert(0, os.path.dirname(TESTS_DIR))

import database_connect_gui as app  # noqa: E402
import test_r16_stop_lines as r16  # noqa: E402  (module only: no re-run)
import test_t41_connect_background as t41  # noqa: E402
import test_t43_stop_pg as t43  # noqa: E402
from _fake_pg import FakePgServer  # noqa: E402

tk = app.tk

STOPPED = "⏹ Tables หยุดแล้ว — ผลไม่ครบ: พบ {} table ก่อนหยุด"
BUTTON_IDLE = ("▦  Tables", "normal")
DB_TYPES = ("PostgreSQL", "MySQL", "Microsoft SQL Server", "Oracle")


# ====================================================== stubbed inspector
class _Run:
    """One Tables run on a stub. Every database call is a numbered step."""

    def __init__(
        self,
        db_type: str,
        one_database: bool,
        stop_at: Any = None,
        fail_at: Optional[int] = None,
    ) -> None:
        self.calls: List[str] = []
        self.found = 0  # tables handed to the program
        self.engines: List[Any] = []
        self.stop_at, self.fail_at = stop_at, fail_at
        stub = self.stub = r16.make_stub()
        stub.db_type = r16._Var(db_type)
        stub.db_name = r16._Var("db" if one_database else "")
        for name in ("db_user", "db_password", "db_host", "db_port"):
            setattr(stub, name, r16._Var("x"))
        stub.get_connection_string = lambda *args: "cs/" + args[-1]
        stub.get_connect_args = lambda *_: {}
        stub.engine = self._engine("main")
        stub.root.after.side_effect = lambda _ms, fn, *a: stub.after_calls.append(
            lambda: fn(*a)
        )
        dialog = mock.MagicMock(name="loading_dialog")
        stub._create_list_tables_loading_dialog = mock.Mock(return_value=dialog)
        worker = r16._ThreadCapture()
        with mock.patch.object(app, "messagebox") as self.messagebox, mock.patch.object(
            app, "create_engine", self._create_engine
        ), mock.patch.object(app, "inspect", self._inspect), mock.patch.object(
            app.threading, "Thread", side_effect=worker
        ):
            stub.list_tables()
            if stop_at == "before":
                stub.stop_running_queries()
            worker.run()
            if stop_at == "after_worker":
                stub.stop_running_queries()
            r16.drain(stub)
        self.destroys = dialog.destroy.call_count
        self.popup = [
            c.args[0].to_dict("records") for c in stub.show_table_popup.call_args_list
        ]
        self.log = r16.logs(stub)
        self.button = (stub.inspect_btn.text, stub.inspect_btn.state)

    def _step(self, name: str, tables: int = 0) -> None:
        self.calls.append(name)
        number = len(self.calls)
        if self.stop_at == number:
            self.stub.stop_running_queries()
        if self.fail_at == number:
            raise RuntimeError("boom " + name)
        self.found += tables

    def _engine(self, tag: str) -> Any:
        engine = mock.MagicMock(name=tag)
        connection = engine.connect.return_value.__enter__.return_value
        engine.connect.return_value.__exit__.return_value = False

        def execute(*_args: Any) -> list:
            if tag == "main":
                self._step("list databases")
                return [("d1",), ("d2",)]
            self._step(tag + " tables by SQL", tables=2)  # SQL Server
            return [("a",), ("b",)]

        connection.execute.side_effect = execute
        return engine

    def _create_engine(self, url: str, **_kwargs: Any) -> Any:
        engine = self._engine(url)
        self._step("create_engine " + url)
        self.engines.append(engine)
        return engine

    def _inspect(self, _engine: Any) -> Any:
        inspector = mock.Mock(name="inspector")

        def schemas() -> list:
            self._step("get_schema_names")
            return ["public", "sys", "s2"]

        def tables(schema: str) -> list:
            self._step("get_table_names " + schema, tables=2)
            return ["a", "b"]

        inspector.get_schema_names.side_effect = schemas
        inspector.get_table_names.side_effect = tables
        self._step("inspect")
        return inspector


class StepTests(unittest.TestCase):
    """AC-65, AC-66, AC-67: nothing is read after the step Stop was pressed in."""

    def _cases(self, one_database: bool) -> None:
        for db_type in DB_TYPES:
            steps = len(_Run(db_type, one_database).calls)
            self.assertGreater(steps, 2)
            for stop_at in ["before", *range(1, steps + 1), "after_worker"]:
                # the step running at Stop ends normally, or raises as cancelled
                ends = [None, stop_at] if isinstance(stop_at, int) else [None]
                for fail_at in ends:
                    with self.subTest(db=db_type, stop=stop_at, raises=bool(fail_at)):
                        self._check(db_type, one_database, stop_at, fail_at, steps)

    def _check(self, db_type, one_database, stop_at, fail_at, steps) -> None:
        run = _Run(db_type, one_database, stop_at, fail_at)
        done = {"before": 0, "after_worker": steps}.get(stop_at, stop_at)
        self.assertEqual(len(run.calls), done, run.calls)
        lines = run.log.splitlines()
        self.assertEqual(lines[-1], STOPPED.format(run.found), run.log)
        self.assertEqual(run.log.count("Tables หยุดแล้ว"), 1)
        self.assertEqual(run.log.count("Stop requested"), 1, run.log)
        self.assertNotIn("❌", run.log)
        self.assertNotIn("✅ Found", run.log)
        self.assertEqual(run.popup, [])
        self.assertEqual(run.messagebox.mock_calls, [])
        self.assertEqual(run.button, BUTTON_IDLE)
        self.assertEqual(run.destroys, 1)
        for engine in run.engines:
            engine.dispose.assert_called_once_with()

    def test_ac65_ac67_all_databases(self) -> None:
        self._cases(one_database=False)

    def test_ac66_ac67_one_database(self) -> None:
        self._cases(one_database=True)

    def test_ac68_without_stop_everything_is_read_in_order(self) -> None:
        for db_type in DB_TYPES:
            for one_database in (True, False):
                with self.subTest(db=db_type, one=one_database):
                    run = _Run(db_type, one_database)
                    self.assertNotIn("Stop", run.log)
                    self.assertNotIn("หยุด", run.log)
                    self.assertEqual(len(run.popup), 1)
                    self.assertEqual(len(run.popup[0]), run.found)
                    self.assertIn(f"✅ Found {run.found} tables", run.log)
                    self.assertEqual(run.button, BUTTON_IDLE)

    def test_without_stop_a_failing_step_is_still_reported(self) -> None:
        run = _Run("PostgreSQL", True, fail_at=2)  # get_schema_names
        self.assertIn("❌ Error: boom get_schema_names", run.log)
        run.messagebox.showerror.assert_called_once()
        run = _Run("PostgreSQL", False, fail_at=1)  # the database list
        self.assertIn("❌ ERROR getting database list", run.log)


# =============================================== real program, fake PostgreSQL
DB_LIST = "from pg_database"
SCHEMA_LIST = "from pg_catalog.pg_namespace"
TABLE_LIST = "from pg_catalog.pg_class"
REPLIES = {
    DB_LIST: ["d1", "d2"],
    TABLE_LIST: ["t1", "t2", "t3"],  # before pg_namespace: it joins that too
    SCHEMA_LIST: ["public", "s2"],
}
ALL_TABLES = 12  # 2 databases x 2 schemas x 3 tables


class _TablesCase(t43._PgCase):
    DATABASE = ""  # "" = every database (one engine each, `temp_engine`)

    def new_server(self, **kwargs: Any) -> FakePgServer:
        server = super().new_server(**kwargs)
        server.replies = dict(REPLIES)
        return server

    def connect(self) -> FakePgServer:
        self.set_entry(self.gui.db_name, self.DATABASE)
        return super().connect()

    def setUp(self) -> None:
        super().setUp()
        self.engines: List[Any] = []  # opened by Tables runs
        self.disposed: List[Any] = []
        self.dispose_delay = 0.0
        self.gui.show_table_popup = mock.Mock(name="show_table_popup")
        self.messagebox.reset_mock()  # "Connected" from setUp

        def create_engine(*args: Any, **kwargs: Any) -> Any:
            engine = t41.real_create_engine(*args, **kwargs)
            dispose = engine.dispose

            def tracked(*a: Any, **k: Any) -> None:
                time.sleep(self.dispose_delay)
                self.disposed.append(engine)
                dispose(*a, **k)

            engine.dispose = tracked
            self.engines.append(engine)
            return engine

        self._patch("create_engine", create_engine)

    # ---- helpers -----------------------------------------------------------
    def tables(self) -> None:
        self.gui.inspect_btn.invoke()

    def hang_tables(self, part: str, skip: int = 0) -> None:
        self.server.hang_match, self.server.hang_skip = part, skip
        self.tables()
        (self.pid,) = self.wait_hanging(self.server)
        self.sent = len(self.server.statements)

    def loading_stop_button(self) -> Any:
        (dialog,) = self.toplevels("Loading Tables...")
        (button,) = [
            w
            for w in t41.walk(dialog)
            if isinstance(w, app.ttk.Button) and "Stop" in t41.text_of(w)
        ]
        return button

    def press_loading_stop(self) -> None:
        button = self.loading_stop_button()
        self.assertTrue(
            self.pump_until(lambda: t41.state_of(button) != "disabled"),
            "the Stop button of the Loading window never became usable",
        )
        button.invoke()

    def button(self) -> tuple:
        return (self.gui.inspect_btn.cget("text"), t41.state_of(self.gui.inspect_btn))

    def assert_stopped(self, count: int) -> str:
        """AC-67. Also: no connection or engine is left behind."""
        self.idle()
        # a stopped run keeps the Logs: look only at what this run wrote
        log = self.log_text()
        log = log[log.rindex("Fetching database schema information") :]
        self.assertEqual(
            [s for s in log.splitlines() if s.startswith("⏹")][-1],
            STOPPED.format(count),
            log,
        )
        self.assertEqual(log.count("Tables หยุดแล้ว"), 1, log)
        self.assertNotIn("❌", log)
        self.assertNotIn("✅ Found", log)
        self.gui.show_table_popup.assert_not_called()
        self.assertEqual(self.messagebox.showerror.call_args_list, [])
        self.assertEqual(self.messagebox.showinfo.call_args_list, [])
        self.assertEqual(self.messagebox.showwarning.call_args_list, [])
        self.assertEqual(self.toplevels(), [])
        self.assertEqual(self.button(), BUTTON_IDLE)
        self.assertEqual(self.disposed, self.engines)
        self.assertEqual(self.gui._pg_queries, {})
        self.assertEqual(self.gui._active_db_connections, {})
        self.assert_no_password()
        return log

    def assert_nothing_more_read(self) -> None:
        """AC-65, AC-66: after Stop only the cancel and clean-up are sent."""
        later = [s.lower() for s in self.server.statements[self.sent :]]
        for part in (DB_LIST, SCHEMA_LIST, TABLE_LIST):
            self.assertFalse([s for s in later if part in s], later)

    def rows(self) -> list:
        self.tables()
        self.assertTrue(self.pump_until(lambda: not self.gui._is_busy()))
        self.pump(0.2)
        self.gui.show_table_popup.assert_called_once()
        records = self.gui.show_table_popup.call_args.args[0].to_dict("records")
        self.gui.show_table_popup.reset_mock()
        return records

    # ---- one Stop on a waiting query ----------------------------------------
    def cancelled(self, part: str, count: int, skip: int = 0, engines: int = 0) -> None:
        self.hang_tables(part, skip)
        self.press_loading_stop()
        log = self.assert_stopped(count)
        self.assertEqual(self.targets(self.server), [self.pid])  # AC-73
        self.assertIn(t43.LAST.format(1), log)
        self.assertNotIn(t43.CUT, log)
        self.assertEqual(len(self.engines), engines)
        self.assert_nothing_more_read()

    def cut(self, part: str, mode: str, count: int, skip: int = 0) -> None:
        self.server.cancel_mode = mode
        self.hang_tables(part, skip)
        self.press_loading_stop()
        log = self.assert_stopped(count)
        self.assertIn(t43.CUT, log)
        self.assertIn(t43.CHECK_DATA, log)
        self.assert_nothing_more_read()
        # the cut connection is not used again, and the next run is complete
        self.server.cancel_mode = "true"
        self.server.finish(self.pid)
        cut = next(s for s in self.server.sessions if s.pid == self.pid)
        used = len(cut.statements)
        rows = self.rows()
        self.assertEqual(len(rows), self.TOTAL)
        self.assertEqual(len(cut.statements), used)


class AllDatabasesTests(_TablesCase):
    TOTAL = ALL_TABLES

    def test_ac73_database_list(self) -> None:
        self.cancelled(DB_LIST, 0)

    def test_ac73_schema_names_of_one_database(self) -> None:
        self.cancelled(SCHEMA_LIST, 0, engines=1)

    def test_ac73_table_names_of_one_database(self) -> None:
        self.cancelled(TABLE_LIST, 0, engines=1)

    def test_ac65_count_keeps_what_was_read(self) -> None:
        # d1 complete (6) + first schema of d2 (3)
        self.cancelled(TABLE_LIST, 9, skip=3, engines=2)

    def test_ac73_cut_database_list_answer_false(self) -> None:
        self.cut(DB_LIST, "false", 0)

    def test_ac73_cut_schema_names_cancel_error(self) -> None:
        self.cut(SCHEMA_LIST, "error", 0)

    def test_ac73_cut_table_names_no_answer(self) -> None:
        self.cut(TABLE_LIST, "silent", 3, skip=1)

    def test_ac73_cut_table_names_cancel_without_effect(self) -> None:
        self.cut(TABLE_LIST, "noeffect", 0)

    def _ends_normally(self, part: str, count: int) -> None:
        """The waiting query answers normally after Stop: nothing further."""
        self.server.cancel_mode = "silent"
        self.hang_tables(part)
        self.press_loading_stop()
        self.assertTrue(self.pump_until(lambda: self.server.cancels))
        self.server.finish(self.pid)
        log = self.assert_stopped(count)
        self.assertNotIn(t43.CUT, log)
        self.assert_nothing_more_read()

    def test_ac65_database_list_ends_normally(self) -> None:
        self._ends_normally(DB_LIST, 0)
        self.assertEqual(self.engines, [])

    def test_ac65_schema_names_end_normally(self) -> None:
        self._ends_normally(SCHEMA_LIST, 0)
        self.assertEqual(len(self.engines), 1)

    def test_ac65_table_names_end_normally(self) -> None:
        self._ends_normally(TABLE_LIST, 3)
        self.assertEqual(len(self.engines), 1)

    def test_ac65_stop_while_a_database_is_logging_in(self) -> None:
        real = app.create_engine

        def stalled(*args: Any, **kwargs: Any) -> Any:
            self.server.login_gate.clear()
            return real(*args, **kwargs)

        self._patch("create_engine", stalled)
        sessions = len(self.server.sessions)
        statements = len(self.server.statements)
        self.tables()
        self.assertTrue(self.pump_until(lambda: self.engines))
        self.pump(0.3)
        self.press_loading_stop()
        self.pump(0.3)
        self.assertEqual(self.button()[1], "disabled")
        self.server.login_gate.set()
        self.assert_stopped(0)
        self.assertEqual(len(self.engines), 1)
        later = " ".join(self.server.statements[statements:]).lower()
        self.assertNotIn(TABLE_LIST, later)
        self.assertGreater(len(self.server.sessions), sessions)

    def test_ac67_tables_ends_before_the_cancel_does(self) -> None:
        self.server.cancel_reply_delay_s = 0.6
        self.hang_tables(TABLE_LIST)
        self.press_loading_stop()
        self.assertTrue(self.pump_until(lambda: self.disposed))  # the worker is done
        self.pump(0.15)
        self.assertTrue(self.gui._cancelling)
        self.assertEqual(self.button()[1], "disabled")
        self.assertEqual(len(self.toplevels("Loading Tables...")), 1)
        self.assertNotIn("Tables หยุดแล้ว", self.log_text())
        self.tables()  # a second run cannot start yet
        self.assertEqual(len(self.engines), 1)
        log = self.assert_stopped(0)
        self.assertLess(log.index(t43.LAST.format(1)), log.index(STOPPED.format(0)))

    def test_ac67_cancel_ends_before_tables_does(self) -> None:
        self.dispose_delay = 0.8
        self.hang_tables(TABLE_LIST)
        self.press_loading_stop()
        self.assertTrue(
            self.pump_until(lambda: t43.LAST.format(1) in self.log_text())
        )
        self.assertFalse(self.gui._cancelling)
        self.assertEqual(self.button()[1], "disabled")
        self.assertEqual(self.disposed, [])
        self.tables()  # still busy
        self.assertEqual(len(self.engines), 1)
        self.assert_stopped(0)

    def test_ac67_stop_after_the_worker_ended(self) -> None:
        workers: List[threading.Thread] = []
        with mock.patch.object(
            threading.Thread, "start", lambda thread: workers.append(thread)
        ):
            self.tables()
        (worker,) = workers
        worker.run()  # to the end; its last callback is still queued
        self.assertEqual(len(self.toplevels("Loading Tables...")), 1)
        self.gui.stop_running_queries()
        self.assert_stopped(ALL_TABLES)

    def test_ac68_after_a_stopped_run_the_result_is_the_same(self) -> None:
        before_rows = self.rows()
        before_log = self.log_text()
        self.assertEqual(len(before_rows), ALL_TABLES)
        self.engines.clear()
        self.disposed.clear()
        self.cancelled(TABLE_LIST, 3, skip=1, engines=1)
        cancels = len(self.server.cancels)
        self.assertEqual(self.rows(), before_rows)
        self.assertEqual(self.log_text(), before_log)
        self.assertEqual(len(self.server.cancels), cancels)

    def test_ac68_after_a_stopped_query_run(self) -> None:
        before_rows = self.rows()
        before_log = self.log_text()
        self.run_hang()
        self.stop_and_finish()
        self.assertTrue(self.gui._stop_event.is_set())
        # not busy can come before the Run has given the Tables button back
        self.assertTrue(
            self.pump_until(lambda: t41.state_of(self.gui.inspect_btn) == "normal")
        )
        self.assertEqual(self.rows(), before_rows)
        self.assertEqual(self.log_text(), before_log)


class OneDatabaseTests(_TablesCase):
    """Tables of the connected database: the main connection (`self.engine`)."""

    DATABASE = "one"
    TOTAL = 6

    def test_ac73_schema_names(self) -> None:
        self.cancelled(SCHEMA_LIST, 0)

    def test_ac73_table_names(self) -> None:
        self.cancelled(TABLE_LIST, 0)

    def test_ac66_count_keeps_what_was_read(self) -> None:
        self.cancelled(TABLE_LIST, 3, skip=1)

    def test_ac73_cut_schema_names(self) -> None:
        self.cut(SCHEMA_LIST, "false", 0)

    def test_ac73_cut_table_names(self) -> None:
        self.cut(TABLE_LIST, "noeffect", 3, skip=1)

    def test_ac68_after_a_stopped_run_the_result_is_the_same(self) -> None:
        before_rows = self.rows()
        before_log = self.log_text()
        self.assertEqual(len(before_rows), 6)
        self.cancelled(SCHEMA_LIST, 0)
        self.assertEqual(self.rows(), before_rows)
        self.assertEqual(self.log_text(), before_log)


if __name__ == "__main__":
    unittest.main()
