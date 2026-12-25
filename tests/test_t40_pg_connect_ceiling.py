"""T40: the PostgreSQL reply limit covers the whole connect phase.

Connect (AC-60, AC-76) and Test Connection (AC-63) against a fake server on
127.0.0.1 that goes silent at different points; later queries have no limit
(AC-61). No real database is used.
"""

import os
import sys
import threading
import time
import unittest
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sqlalchemy import text  # noqa: E402

import database_connect_gui as app  # noqa: E402
from _connect import connect_and_wait  # noqa: E402
from _fake_pg import (  # noqa: E402
    SILENT_AFTER_READY,
    SILENT_AT_LOGIN,
    SILENT_AT_PROBE,
    FakePgServer,
)
from test_bugfix_m3 import _HeldThread, _Root, _TrackedWidget  # noqa: E402

LIMIT_S = 0.5  # reply limit used here instead of the app's 10 s
MARGIN_S = 2.0


class _FakeServerCase(unittest.TestCase):
    def setUp(self) -> None:
        # create=True: lets this file run against the code before T40
        patcher = mock.patch.object(app, "PG_RESPONSE_TIMEOUT_S", LIMIT_S, create=True)
        patcher.start()
        self.addCleanup(patcher.stop)

    def _server(self, silent_at=None) -> FakePgServer:
        server = FakePgServer(silent_at)
        self.addCleanup(server.close)
        return server

    def _stub(self, server: FakePgServer) -> mock.Mock:
        stub = mock.Mock()
        stub._block_if_busy.return_value = False
        for name, value in (
            ("db_type", "PostgreSQL"),
            ("db_user", "u"),
            ("db_password", "p"),
            ("db_host", "127.0.0.1"),
            ("db_port", str(server.port)),
            ("db_name", "d"),
        ):
            getattr(stub, name).get.return_value = value
        stub.get_connection_string.return_value = (
            f"postgresql+pg8000://u:p@127.0.0.1:{server.port}/d"
        )
        stub.get_connect_args.side_effect = (
            lambda db_type: app.DatabaseConnectorGUI.get_connect_args(None, db_type)
        )
        return stub

    def _finish_in_time(self, action):
        """Run `action` off the test thread so a hang fails instead of blocking."""
        result: list = []
        worker = threading.Thread(target=lambda: result.append(action()), daemon=True)
        worker.start()
        worker.join(LIMIT_S + MARGIN_S)
        self.assertFalse(worker.is_alive(), "still waiting for the server")
        return result[0]

    def _connect(self, stub: mock.Mock) -> None:
        with mock.patch.object(app, "messagebox"):
            self._finish_in_time(lambda: connect_and_wait(stub))

    def _test_connection(self, stub: mock.Mock):
        return self._finish_in_time(
            lambda: app.DatabaseConnectorGUI._run_connection_test(
                stub, "PostgreSQL", "u", "p", "127.0.0.1", "0", "d"
            )
        )


class SilentServerTests(_FakeServerCase):
    def _assert_connect_fails(self, silent_at: str) -> None:
        stub = self._stub(self._server(silent_at))
        self._connect(stub)
        stub._show_connection_error.assert_called_once()
        stub._replace_engine.assert_called_once_with(None)
        stub.status_label.config.assert_called_with(
            text="❌ Connection Failed", foreground="#e74c3c"
        )

    def _assert_test_fails(self, silent_at: str) -> None:
        stub = self._stub(self._server(silent_at))
        ok, message = self._test_connection(stub)
        self.assertFalse(ok, message)
        self.assertTrue(message.startswith("✕  เชื่อมต่อไม่สำเร็จ: "), message)
        stub._replace_engine.assert_not_called()

    def test_connect_silent_after_ready(self) -> None:
        self._assert_connect_fails(SILENT_AFTER_READY)

    def test_connect_silent_at_select_1(self) -> None:
        self._assert_connect_fails(SILENT_AT_PROBE)

    def test_connect_silent_from_the_start(self) -> None:
        self._assert_connect_fails(SILENT_AT_LOGIN)

    def test_test_connection_silent_after_ready(self) -> None:
        self._assert_test_fails(SILENT_AFTER_READY)

    def test_test_connection_silent_at_select_1(self) -> None:
        self._assert_test_fails(SILENT_AT_PROBE)

    def test_test_connection_silent_from_the_start(self) -> None:
        self._assert_test_fails(SILENT_AT_LOGIN)


class NoLimitAfterConnectTests(_FakeServerCase):
    SLOW_S = LIMIT_S + 0.7

    def setUp(self) -> None:
        super().setUp()
        self.server = self._server()
        stub = self._stub(self.server)
        self._connect(stub)
        stub._show_connection_error.assert_not_called()
        self.engine = stub._track_engine_connections.call_args[0][0]
        self.addCleanup(self.engine.dispose)
        self.server.delay_s = self.SLOW_S

    def _slow_query(self, conn) -> None:
        started = time.perf_counter()
        self.assertEqual(conn.execute(text("select 'slow'")).scalar(), "1")
        self.assertGreaterEqual(time.perf_counter() - started, self.SLOW_S)

    def test_first_and_newly_pooled_connections(self) -> None:
        with self.engine.connect() as first, self.engine.connect() as second:
            self.assertIsNot(
                first.connection.dbapi_connection, second.connection.dbapi_connection
            )
            self._slow_query(first)
            self._slow_query(second)

    def test_slow_pre_ping_and_the_query_after_it(self) -> None:
        with self.engine.connect() as conn:
            old = conn.connection.dbapi_connection
        # every statement is slow but under the limit, the pre-ping included (R1:
        # a pre-ping over the limit is a dead connection); the query is over it
        ping_delay = LIMIT_S * 0.5
        self.server.delay_match, self.server.delay_s = "", ping_delay
        started = time.perf_counter()
        with self.engine.connect() as conn:
            self.assertGreaterEqual(time.perf_counter() - started, ping_delay)
            self.assertIs(conn.connection.dbapi_connection, old)
            self.server.delay_match, self.server.delay_s = "slow", self.SLOW_S
            self._slow_query(conn)


class NormalServerTests(_FakeServerCase):
    def test_test_connection_succeeds_with_the_same_message(self) -> None:
        stub = self._stub(self._server())
        ok, message = self._test_connection(stub)
        self.assertTrue(ok, message)
        self.assertRegex(message, r"^✓  ทดสอบเชื่อมต่อสำเร็จ · PostgreSQL · \d+ ms$")

    def test_postgresql_connect_args_follow_the_limit(self) -> None:
        got = app.DatabaseConnectorGUI.get_connect_args(None, "PostgreSQL")
        self.assertEqual(got, {"timeout": LIMIT_S})


class ConnectionTestButtonTests(_FakeServerCase):
    """AC-63 on the New Profile dialog, with fake widgets and a real engine."""

    def test_ac63_button_is_usable_again_and_main_connection_unchanged(self) -> None:
        server = self._server(SILENT_AFTER_READY)
        gui = app.DatabaseConnectorGUI.__new__(app.DatabaseConnectorGUI)
        gui.root = _Root()
        gui._block_if_busy = mock.Mock(return_value=False)
        gui._replace_engine = mock.Mock()
        main = (object(), object(), object())
        gui.engine, gui._run_target, gui._connected_password = main
        entries, labels, commands, buttons, workers = [], [], [], [], []

        def widget(*_args, **kwargs):
            made = _TrackedWidget(**kwargs)
            labels.append(made)
            return made

        def entry(*_args, **kwargs):
            made = _TrackedWidget(**kwargs)
            entries.append(made)
            return made

        def button(_parent, text, command, **kwargs):
            made = _TrackedWidget(text=text, command=command, **kwargs)
            if text.startswith("🔌"):
                commands.append(command)
                buttons.append(made)
            return made, made

        def held_thread(target, args=(), daemon=None):
            workers.append(_HeldThread(target, args, daemon))
            return workers[-1]

        patches = [
            mock.patch.object(app.tk, name, side_effect=widget)
            for name in ("Toplevel", "Frame", "Canvas", "Label")
        ]
        patches += [
            mock.patch.object(app.tk, "StringVar", side_effect=lambda **k: mock.Mock(
                get=mock.Mock(return_value=k.get("value")))),
            mock.patch.object(app.ttk, "Entry", side_effect=entry),
            mock.patch.object(app.ttk, "Label", side_effect=widget),
            mock.patch.object(app, "ui_round_frame",
                              side_effect=lambda *a, **k: (widget(), widget())),
            mock.patch.object(app, "ui_round_frame_set"),
            mock.patch.object(app, "ui_button", side_effect=button),
            # only the app's name: the fake server still needs real threads
            mock.patch.object(app, "threading", SimpleNamespace(Thread=held_thread)),
        ]
        for patch in patches:
            patch.start()
            self.addCleanup(patch.stop)

        gui.new_profile_dialog()
        for box, value in zip(entries[1:], ("127.0.0.1", str(server.port), "d", "u", "p")):
            box.value = value
        commands[0]()
        self.assertEqual(buttons[0].state, "disabled")
        self._finish_in_time(workers[0].target)
        gui.root.after_calls[0][1]()

        result = next(w for w in labels if w.kwargs.get("wraplength") == 540)
        self.assertTrue(result.text.startswith("✕  เชื่อมต่อไม่สำเร็จ: "), result.text)
        self.assertEqual(buttons[0].state, "normal")
        self.assertEqual((gui.engine, gui._run_target, gui._connected_password), main)
        gui._replace_engine.assert_not_called()


class OtherDatabaseTests(unittest.TestCase):
    """AC-64: other databases keep the same query and messages."""

    CASES = (
        ("Oracle", "SELECT 1 FROM DUAL"),
        ("MySQL", "SELECT 1"),
        ("Microsoft SQL Server", "SELECT 1"),
    )

    def _run_test(self, db_type: str, engine: mock.MagicMock):
        with mock.patch.object(app, "create_engine", return_value=engine):
            return app.DatabaseConnectorGUI._run_connection_test(
                mock.Mock(), db_type, "u", "S3cret", "h", "1", "d"
            )

    def test_ac64_success_query_and_message(self) -> None:
        for db_type, query in self.CASES:
            with self.subTest(db_type):
                engine = mock.MagicMock()
                ok, message = self._run_test(db_type, engine)
                self.assertTrue(ok, message)
                self.assertRegex(
                    message, rf"^✓  ทดสอบเชื่อมต่อสำเร็จ · {db_type} · \d+ ms$"
                )
                conn = engine.connect.return_value.__enter__.return_value
                self.assertEqual(str(conn.execute.call_args[0][0]), query)
                engine.dispose.assert_called_once_with()

    def test_ac64_failure_message_is_first_line_and_redacted(self) -> None:
        for db_type, _query in self.CASES:
            with self.subTest(db_type):
                engine = mock.MagicMock()
                engine.connect.side_effect = RuntimeError("\nrefused S3cret\nmore")
                ok, message = self._run_test(db_type, engine)
                self.assertFalse(ok)
                self.assertTrue(message.startswith("✕  เชื่อมต่อไม่สำเร็จ: refused "), message)
                self.assertNotIn("S3cret", message)
                self.assertNotIn("more", message)
                engine.dispose.assert_called_once_with()


if __name__ == "__main__":
    unittest.main()
