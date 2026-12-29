"""S3: Tables skips the `sys` schema in one-database mode; review.md leftovers.

No real database: stubbed engines / inspector (test_t44_tables_stop._Run).
"""

import os
import sys
import unittest
from types import SimpleNamespace
from typing import Any
from unittest import mock

TESTS_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, TESTS_DIR)
sys.path.insert(0, os.path.dirname(TESTS_DIR))

import database_connect_gui as app  # noqa: E402
import test_t44_tables_stop as t44  # noqa: E402  (module only: no re-run)

GUI = app.DatabaseConnectorGUI

SCHEMAS = ["public", "sys", "SYS", "sysadmin", "my_sys", "s2"]


class _SchemaRun(t44._Run):
    def _inspect(self, engine: Any) -> Any:
        inspector = super()._inspect(engine)

        def schemas() -> list:
            self._step("get_schema_names")
            return list(SCHEMAS)

        inspector.get_schema_names.side_effect = schemas
        return inspector


def listed(db_type: str) -> list:
    run = _SchemaRun(db_type, one_database=True)
    return list(dict.fromkeys(row["Schema"] for popup in run.popup for row in popup))


class TablesOneDatabaseSysTests(unittest.TestCase):
    def test_s3_sys_is_skipped_but_similar_names_are_listed(self) -> None:
        for db_type in ("MySQL", "Microsoft SQL Server", "Oracle"):
            with self.subTest(db=db_type):
                self.assertEqual(listed(db_type), ["public", "sysadmin", "my_sys", "s2"])

    def test_s3_postgresql_keeps_a_user_schema_named_sys(self) -> None:
        self.assertEqual(listed("PostgreSQL"), ["public", "sys", "sysadmin", "my_sys", "s2"])


class _Now:
    """threading.Thread stand-in that runs the target on start()."""

    def __init__(self, target: Any, **_kwargs: Any) -> None:
        self.target = target

    def start(self) -> None:
        self.target()


class ErrorHandlerPasswordTests(unittest.TestCase):
    """The handler's own error is masked with the password of the failed run,
    even after the user has connected somewhere else."""

    def test_s3_masks_the_run_password_after_a_reconnect(self) -> None:
        old_password, new_password = "OldRunPw#81", "NewPw#52"
        old_engine, new_engine = mock.MagicMock(name="old"), mock.MagicMock(name="new")
        pending, logged = [], []
        gui = SimpleNamespace(
            engine=old_engine,
            _stop_event=None,
            root=SimpleNamespace(after=lambda _ms, fn: pending.append(fn)),
            execute_btn=mock.Mock(),
            _log_line=logged.append,
            _connected_password_for=lambda engine: (
                old_password if engine is old_engine else new_password
            ),
            is_select_query=mock.Mock(side_effect=RuntimeError("query failed")),
        )
        gui.on_query_error_enhanced = lambda *args: GUI.on_query_error_enhanced(gui, *args)
        dialog = mock.MagicMock()
        # the handler itself fails, with the old password in its message
        dialog.progress.stop.side_effect = RuntimeError(f"widget gone {old_password}")

        with mock.patch.object(app.threading, "Thread", _Now):
            GUI._execute_query_background(
                gui, "SELECT 1", dialog, engine=old_engine, password=old_password
            )
        gui.engine = new_engine  # Connect pressed before the handler runs
        with self.assertLogs("database_connect_gui", "ERROR") as captured:
            for callback in pending:
                callback()

        text = "\n".join(logged + captured.output)
        self.assertIn("Error in error handler", text)
        self.assertIn("widget gone", text)
        self.assertNotIn(old_password, text)
        dialog.destroy.assert_called_once_with()


if __name__ == "__main__":
    unittest.main()
