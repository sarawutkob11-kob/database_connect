"""Round 25 T4 (O3): statements that change session state must not return
their connection to the pool."""

import os
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import database_connect_gui as app  # noqa: E402
from sqlalchemy import create_engine  # noqa: E402


class ChangesSessionStateTests(unittest.TestCase):
    def test_session_statements(self):
        for sql in (
            "ALTER SESSION SET CURRENT_SCHEMA = OTHER",
            "alter session set nls_date_format='YYYY'",
            "USE otherdb",
            "SET search_path TO other;",
            "SET ROLE admin",
            "SET SESSION sql_mode = ''",
            "-- note\n/* x */ USE otherdb",
        ):
            self.assertTrue(app.changes_session_state(sql), sql)

    def test_other_statements(self):
        for sql in (
            "UPDATE t SET x = 1",
            "ALTER TABLE t ADD c INT",
            "INSERT INTO t VALUES (1)",
            "DELETE FROM t",
            "SELECT 'USE x' FROM dual",
            "",
        ):
            self.assertFalse(app.changes_session_state(sql), sql)


class ExecuteModificationTests(unittest.TestCase):
    def _run(self, sql, engine):
        return app.DatabaseConnectorGUI._execute_modification(mock.Mock(), sql, engine=engine)

    def _mock_engine(self, fail=False):
        conn = mock.MagicMock()
        conn.__enter__.return_value = conn
        if fail:
            conn.exec_driver_sql.side_effect = RuntimeError("boom")
        engine = mock.Mock()
        engine.connect.return_value = conn
        return engine, conn

    def test_session_statement_invalidates(self):
        engine, conn = self._mock_engine()
        self._run("ALTER SESSION SET CURRENT_SCHEMA = OTHER", engine)
        conn.invalidate.assert_called_once()
        engine.dispose.assert_not_called()

    def test_session_statement_invalidates_on_failure(self):
        engine, conn = self._mock_engine(fail=True)
        with self.assertRaises(RuntimeError):
            self._run("USE otherdb", engine)
        conn.invalidate.assert_called_once()

    def test_normal_statement_keeps_connection(self):
        engine, conn = self._mock_engine()
        self._run("UPDATE t SET x = 1", engine)
        conn.invalidate.assert_not_called()

    def test_real_sqlite_update_still_works(self):
        with tempfile.TemporaryDirectory() as d:
            engine = create_engine("sqlite:///" + os.path.join(d, "t.db"))
            self._run("CREATE TABLE t (x INT)", engine)
            self._run("INSERT INTO t VALUES (1)", engine)
            self.assertEqual(self._run("UPDATE t SET x = 2", engine), 1)
            engine.dispose()

    def test_real_sqlite_pragma_not_leaked(self):
        # sqlite has no SET/USE; the mechanism is shown with a patched check.
        with tempfile.TemporaryDirectory() as d:
            engine = create_engine("sqlite:///" + os.path.join(d, "t.db"))
            with mock.patch.object(app, "changes_session_state", return_value=True):
                self._run("PRAGMA foreign_keys = ON", engine)
            with engine.connect() as conn:
                value = conn.exec_driver_sql("PRAGMA foreign_keys").scalar()
            self.assertEqual(value, 0)
            engine.dispose()


if __name__ == "__main__":
    unittest.main()
