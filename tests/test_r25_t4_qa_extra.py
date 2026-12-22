"""QA extra tests for Round 25 T4 (O3): session-state statements and pooling."""

import os
import sys
import tempfile
import threading
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import database_connect_gui as app  # noqa: E402
from sqlalchemy import create_engine  # noqa: E402
from sqlalchemy.pool import QueuePool  # noqa: E402


class ChangesSessionStateEdgeTests(unittest.TestCase):
    def test_true_cases(self):
        for sql in (
            "-- c\nALTER SESSION SET x=1",
            "/* c */ alter session set x=1",
            "ALTER   SESSION SET x=1",
            "ALTER\n  SESSION\nSET x=1",
            "ALTER\tSESSION SET x=1",
            "use mydb",
            "set role x",
            "  \n SET search_path = a",
            "USE otherdb;",
        ):
            self.assertTrue(app.changes_session_state(sql), repr(sql))

    def test_false_cases(self):
        for sql in (
            "UPDATE t SET x = 1",
            "update t set x = 1",
            "MERGE INTO t USING s ON (t.a=s.a) WHEN MATCHED THEN UPDATE SET t.x = 1",
            "SELECT 'USE x' FROM dual",
            "SELECT use_flag, set_id FROM t",
            "INSERT INTO use_t VALUES (1)",
            "ALTER SYSTEM SET x=1",
            "ALTER TABLE session ADD c INT",
            "ALTER",
            "   ",
            "-- only comment",
            "/* only */",
            None,
        ):
            self.assertFalse(app.changes_session_state(sql), repr(sql))

    def test_no_crash_odd_input(self):
        for sql in ("'", "/*", ";", "USE", "SET"):
            app.changes_session_state(sql)


def _run(sql, engine):
    return app.DatabaseConnectorGUI._execute_modification(mock.Mock(), sql, engine=engine)


class PoolTests(unittest.TestCase):
    def _engine(self, d):
        return create_engine(
            "sqlite:///" + os.path.join(d, "t.db"),
            poolclass=QueuePool,
            connect_args={"check_same_thread": False},
        )

    def _raw_id(self, engine):
        with engine.connect() as c:
            return id(c.connection.dbapi_connection)

    def test_normal_reuses_session_replaces(self):
        with tempfile.TemporaryDirectory() as d:
            engine = self._engine(d)
            _run("CREATE TABLE t (x INT)", engine)
            a = self._raw_id(engine)
            _run("INSERT INTO t VALUES (1)", engine)
            self.assertEqual(a, self._raw_id(engine))  # reuse for normal SQL
            with engine.connect() as c:
                self.assertEqual(c.exec_driver_sql("SELECT count(*) FROM t").scalar(), 1)
            before = self._raw_id(engine)
            with mock.patch.object(app, "changes_session_state", return_value=True):
                _run("PRAGMA foreign_keys = ON", engine)
            # the pooled connection used for the PRAGMA is gone; next is fresh
            with engine.connect() as c:
                self.assertEqual(c.exec_driver_sql("PRAGMA foreign_keys").scalar(), 0)
            engine.dispose()

    def test_select_not_invalidate(self):
        with tempfile.TemporaryDirectory() as d:
            engine = self._engine(d)
            with mock.patch.object(app, "_discard_session_connection") as disc:
                _run("CREATE TABLE t (x INT)", engine)
                _run("UPDATE t SET x = 1", engine)
                disc.assert_not_called()
            engine.dispose()


class ExceptionTests(unittest.TestCase):
    def _mock(self):
        conn = mock.MagicMock()
        conn.__enter__.return_value = conn
        conn.__exit__.return_value = False
        engine = mock.Mock()
        engine.connect.return_value = conn
        return engine, conn

    def test_commit_failure_invalidates_and_propagates(self):
        engine, conn = self._mock()
        err = ValueError("commit failed")
        conn.commit.side_effect = err
        with self.assertRaises(ValueError) as cm:
            _run("SET ROLE x", engine)
        self.assertIs(cm.exception, err)
        conn.invalidate.assert_called_once()

    def test_execute_error_message_unchanged(self):
        engine, conn = self._mock()
        conn.exec_driver_sql.side_effect = RuntimeError("ORA-00942 table missing")
        with self.assertRaises(RuntimeError) as cm:
            _run("ALTER SESSION SET x=1", engine)
        self.assertEqual(str(cm.exception), "ORA-00942 table missing")

    def test_invalidate_failure_does_not_mask_result(self):
        engine, conn = self._mock()
        conn.exec_driver_sql.return_value.rowcount = 3
        conn.invalidate.side_effect = RuntimeError("inv fail")
        self.assertEqual(_run("USE db", engine), 3)

    def test_invalidate_failure_does_not_mask_original_error(self):
        engine, conn = self._mock()
        conn.exec_driver_sql.side_effect = KeyError("orig")
        conn.invalidate.side_effect = RuntimeError("inv fail")
        with self.assertRaises(KeyError):
            _run("USE db", engine)

    def test_invalidate_failure_logged_via_log_suppressed(self):
        conn = mock.Mock()
        conn.invalidate.side_effect = RuntimeError("secret-pw")
        with mock.patch.object(app, "log_suppressed") as ls:
            app._discard_session_connection(conn)
        ls.assert_called_once()
        self.assertNotIn("secret-pw", ls.call_args[0][0])

    def test_worker_thread_does_not_call_sink(self):
        sink = mock.Mock()
        conn = mock.Mock()
        with mock.patch.object(app, "_suppressed_log_sink", sink):
            t = threading.Thread(target=app._discard_session_connection, args=(conn,))
            t.start()
            t.join()
        conn.invalidate.assert_called_once()
        sink.assert_not_called()

    def test_main_thread_sink_gets_message(self):
        sink = mock.Mock()
        with mock.patch.object(app, "_suppressed_log_sink", sink):
            app._discard_session_connection(mock.Mock())
        sink.assert_called_once()
        self.assertIn("Session setting", sink.call_args[0][0])


if __name__ == "__main__":
    unittest.main()
