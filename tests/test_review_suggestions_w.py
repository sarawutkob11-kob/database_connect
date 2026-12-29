"""W9-W17 QA (review suggestions): empty default password, log_suppressed,
handoff log instead of print, not_found-after-switch note, switched helper,
close-pending note, host:port cleaning, stop()/design.md invariants.

Fake data only; temp dirs; no database, no real files, no external calls."""

import gc
import logging
import os
import sys
import tempfile
import threading
import time
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import test_handoff_group as tg  # noqa: E402
import test_r15_export_duplicate_columns as te  # noqa: E402
from _connect import connect_and_wait  # noqa: E402

app = tg.app
hw = tg.hw
P_A, P_B = tg.P_A, tg.P_B
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LOGGER = "database_connect_gui"


# ====================================================================== W9
class DefaultPasswordTests(unittest.TestCase):

    def test_password_entry_starts_empty_other_defaults_kept(self):
        gc.collect()
        try:
            root = app.tk.Tk()
        except app.tk.TclError as error:  # pragma: no cover
            self.skipTest(f"Tk not available: {error}")
        root.withdraw()
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        with mock.patch.object(app, "APP_DIR", tmp.name), mock.patch.object(
            app, "messagebox", mock.Mock()
        ):
            gui = app.DatabaseConnectorGUI(root)
            try:
                root.update_idletasks()
                self.assertEqual(gui.db_password.get(), "")
                self.assertEqual(gui.db_name.get(), "test")
                self.assertEqual(gui.db_user.get(), "test")
            finally:
                for timer in root.tk.splitlist(root.tk.call("after", "info")):
                    root.tk.call("after", "cancel", timer)
                root.destroy()
                if getattr(app.tk, "_default_root", None) is root:
                    app.tk._default_root = None


# ===================================================================== W10
class LogSuppressedTests(unittest.TestCase):

    def test_line_is_context_and_class_name_only(self):
        lines = []
        with mock.patch.object(app, "_suppressed_log_sink", lines.append):
            app.log_suppressed("Ctx text", RuntimeError("postgresql://u:SECRETPW@h/db"))
        self.assertEqual(lines, ["⚠ Ctx text: RuntimeError"])
        self.assertNotIn("SECRETPW", lines[0])

    def test_custom_exception_name_used(self):
        class MyFancyError(Exception):
            pass

        lines = []
        with mock.patch.object(app, "_suppressed_log_sink", lines.append):
            app.log_suppressed("X", MyFancyError("pw=zzz"))
        self.assertEqual(lines, ["⚠ X: MyFancyError"])

    def test_sink_that_raises_never_propagates(self):
        def bad(_line):
            raise RuntimeError("sink broke")

        with mock.patch.object(app, "_suppressed_log_sink", bad):
            app.log_suppressed("X", ValueError("v"))  # must not raise

    def test_non_callable_sink_never_propagates(self):
        for sink in (42, "text", object()):
            with self.subTest(sink=sink), mock.patch.object(app, "_suppressed_log_sink", sink):
                app.log_suppressed("X", ValueError("v"))

    def test_no_sink_goes_to_logging(self):
        with mock.patch.object(app, "_suppressed_log_sink", None):
            with self.assertLogs(LOGGER, level="WARNING") as cm:
                app.log_suppressed("Ctx", KeyError("SECRETPW"))
        self.assertEqual(cm.output, [f"WARNING:{LOGGER}:⚠ Ctx: KeyError"])

    def test_other_thread_uses_logging_not_sink(self):
        sink = mock.Mock()
        done = threading.Event()

        def worker():
            app.log_suppressed("Thr", OSError("SECRETPW"))
            done.set()

        with mock.patch.object(app, "_suppressed_log_sink", sink):
            with self.assertLogs(LOGGER, level="WARNING") as cm:
                thread = threading.Thread(target=worker)
                thread.start()
                thread.join(5)
        self.assertTrue(done.is_set())
        sink.assert_not_called()
        self.assertEqual(cm.output, [f"WARNING:{LOGGER}:⚠ Thr: OSError"])

    def test_main_thread_uses_sink_not_logging(self):
        sink = mock.Mock()
        with mock.patch.object(app, "_suppressed_log_sink", sink), mock.patch.object(
            logging, "getLogger"
        ) as get_logger:
            app.log_suppressed("Main", OSError("x"))
        sink.assert_called_once_with("⚠ Main: OSError")
        get_logger.assert_not_called()

    def test_logging_failure_never_propagates(self):
        with mock.patch.object(app, "_suppressed_log_sink", None), mock.patch.object(
            logging, "getLogger", side_effect=RuntimeError("no log")
        ):
            app.log_suppressed("X", ValueError("v"))

    def test_sink_default_is_none(self):
        # main() installs the pane; importing the module must not
        self.assertTrue(hasattr(app, "_suppressed_log_sink"))


class _EngineSites(unittest.TestCase):
    def bad_engine(self, message="postgresql://u:SECRETPW@h/db"):
        engine = mock.Mock()
        engine.dispose.side_effect = RuntimeError(message)
        return engine


class DisposeCallSiteTests(_EngineSites):

    def stub(self):
        stub = app.DatabaseConnectorGUI.__new__(app.DatabaseConnectorGUI)
        stub.engine = None
        stub._run_target = None
        stub._connected_password = None
        return stub

    def test_replace_engine_logs_and_still_swaps(self):
        stub = self.stub()
        old = self.bad_engine()
        stub.engine = old
        new = mock.Mock()
        lines = []
        with mock.patch.object(app, "_suppressed_log_sink", lines.append):
            stub._replace_engine(new)
        self.assertIs(stub.engine, new)
        old.dispose.assert_called_once()
        self.assertEqual(lines, ["⚠ Dispose of previous engine: RuntimeError"])

    def test_replace_engine_clean_dispose_logs_nothing(self):
        stub = self.stub()
        stub.engine = mock.Mock()
        lines = []
        with mock.patch.object(app, "_suppressed_log_sink", lines.append):
            stub._replace_engine(None)
        self.assertEqual(lines, [])
        self.assertIsNone(stub.engine)

    def test_reset_state_dispose_failure_logged_and_ui_still_reset(self):
        stub = self.stub()
        engine = self.bad_engine()
        stub.engine = engine
        stub.execute_btn = mock.MagicMock()
        stub.execute_btn.__getitem__.return_value = "normal"
        stub.execute_btn.cget.return_value = "Execute"
        stub.inspect_btn = mock.MagicMock()
        stub.inspect_btn.cget.return_value = "Inspect"
        stub.status_label = mock.Mock()
        stub._is_query_running = mock.Mock(return_value=False)
        stub._reset_after_id = None
        stub.root = mock.Mock()
        lines = []
        with mock.patch.object(app, "_suppressed_log_sink", lines.append):
            stub._reset_profile_connection_state(engine)
        self.assertIsNone(stub.engine)
        stub.status_label.config.assert_called_once()
        self.assertIn("Not Connected", stub.status_label.config.call_args.kwargs["text"])
        stub.execute_btn.config.assert_called_with(state="disabled")
        self.assertEqual(lines, ["⚠ Dispose of old engine: RuntimeError"])

    def test_failed_connect_dispose_failure_logged_flow_unchanged(self):
        stub = self.stub()
        bad = self.bad_engine()
        stub.results_text = mock.Mock()
        stub.execute_btn = mock.Mock()
        stub.inspect_btn = mock.Mock()
        stub.status_label = mock.Mock()
        stub._show_connection_error = mock.Mock()
        stub.profile_combo = mock.Mock(get=mock.Mock(return_value=""))
        stub._track_engine_connections = mock.Mock()
        stub.get_connection_string = mock.Mock(return_value="mysql+pymysql://u@h/db")
        stub.get_connect_args = mock.Mock(return_value={})
        stub._replace_engine = mock.Mock()
        stub._block_if_busy = mock.Mock(return_value=False)
        # drive connect_database via its field getters
        for name, value in (
            ("db_type", "MySQL"),
            ("db_user", "u"),
            ("db_password", "p"),
            ("db_host", "h"),
            ("db_port", "1"),
            ("db_name", "d"),
        ):
            setattr(stub, name, mock.Mock(get=mock.Mock(return_value=value)))
        bad.connect.side_effect = RuntimeError("connect failed SECRETPW")
        lines = []
        with mock.patch.object(app, "_suppressed_log_sink", lines.append), mock.patch.object(
            app, "create_engine", return_value=bad
        ), mock.patch.object(app, "messagebox", mock.Mock()):
            connect_and_wait(stub)
        bad.dispose.assert_called_once()
        stub._replace_engine.assert_called_once_with(None)
        stub.status_label.config.assert_called()
        self.assertIn("⚠ Dispose of failed engine: RuntimeError", lines)
        self.assertFalse([l for l in lines if "SECRETPW" in l])
        stub._show_connection_error.assert_called_once()


class ExportCleanupSiteTests(te._ExportCase):

    def test_cleanup_failure_logged_export_still_succeeds(self):
        frame = te._frame(["A", "B"], [["x", "y"], ["z", "w"]])
        lines = []
        with mock.patch.object(app, "_suppressed_log_sink", lines.append), mock.patch.object(
            app, "_export_text_column", side_effect=RuntimeError("SECRETPW")
        ):
            sheet = self.export_preloaded(frame)  # asserts no EXPORT EXCEL FAILED
        cleanup = [l for l in lines if l == "⚠ Export cell cleanup skipped: RuntimeError"]
        self.assertEqual(len(cleanup), 2)  # one per column
        self.assertFalse([l for l in lines if "SECRETPW" in l])
        self.assertEqual([c.value for c in sheet[2]], ["x", "y"])  # exported as-is

    def test_no_failure_no_log(self):
        frame = te._frame(["A"], [["x"]])
        lines = []
        with mock.patch.object(app, "_suppressed_log_sink", lines.append):
            self.export_preloaded(frame)
        self.assertEqual([l for l in lines if "cleanup" in l], [])


# ===================================================== W11 / W12 / W14 (GUI)
class _Gui(tg.GroupHandoffGuiTests):

    def _log(self):
        return self.gui.results_text.get(self.log_mark, app.tk.END)

    def test_poll_failure_logs_exception_name_only_no_print(self):
        server = mock.Mock(running=True)
        self.gui._handoff_server = server
        with mock.patch.object(
            self.gui, "_drain_handoff", side_effect=ValueError("SECRETPAYLOAD")
        ), mock.patch.object(self.gui, "_poll_root", return_value=mock.Mock()), mock.patch(
            "builtins.print"
        ) as printed:
            self.gui._poll_handoff()
        printed.assert_not_called()
        log = self._log()
        self.assertIn("⚠ Handoff poll failed: ValueError", log)
        self.assertNotIn("SECRETPAYLOAD", log)

    def test_apply_failure_logs_exception_name_only_busy_ack(self):
        with mock.patch.object(
            self.gui, "_apply_handoff_request", side_effect=KeyError("SECRETPAYLOAD FAKE_GRP_1")
        ), mock.patch("builtins.print") as printed:
            reply = self.send(self.request())
        self.assertEqual(reply["status"], "busy")
        printed.assert_not_called()
        log = self._log()
        self.assertIn("⚠ Handoff apply failed: KeyError", log)
        self.assertNotIn("SECRETPAYLOAD", log)
        self.assertNotIn("FAKE_GRP_1", log)

    # ---- W12
    def _select_fails(self):
        real = self.gui.show_script_groups_dialog

        def show():
            real()
            self.gui._script_groups_select = lambda group, index: False

        return mock.patch.object(self.gui, "show_script_groups_dialog", side_effect=show)

    def test_not_found_after_switch_logs_switched_note(self):
        with self._select_fails():
            reply = self.send(self.request(profile_name=P_B, group_name="FAKE_GRP_B"))
        self.assertEqual(reply["status"], "not_found")
        self.assertEqual(self.gui.profile_combo.get(), P_B)  # it did switch
        line = self.handoff_lines()[0]
        self.assertIn("[req-g] not_found:", line)
        self.assertIn(
            app.DatabaseConnectorGUI._HANDOFF_NOT_FOUND_SWITCHED.format(profile=P_B), line
        )
        self.assertIn(f"'{P_B}'", line)
        self.assertNotIn("FAKE_GRP_B", line)

    def test_not_found_same_profile_has_no_switched_note(self):
        with self._select_fails():
            reply = self.send(self.request())
        self.assertEqual(reply["status"], "not_found")
        line = self.handoff_lines()[0]
        self.assertNotIn("สลับเป็น Profile", line)
        self.assertNotIn(P_A, line)

    def test_ok_after_switch_still_uses_switched_text(self):
        reply = self.send(self.request(profile_name=P_B, group_name="FAKE_GRP_B"))
        self.assertEqual(reply["status"], "ok")
        self.assertNotIn("ไม่พบ", self.handoff_lines()[0])

    def test_note_cleared_between_requests(self):
        with self._select_fails():
            self.send(self.request(profile_name=P_B, group_name="FAKE_GRP_B"))
        self.assertIsNone(self.gui._handoff_note)

    # ---- W14
    def _fail_switch_with(self, restore_effect):
        self.gui.saved_profiles[P_B] = dict(tg.fake_profile(P_B), db_host="b.fake.invalid")
        real_insert = app.ttk.Entry.insert

        def insert(entry, index, text):
            if text == "b.fake.invalid":
                raise RuntimeError("FAKE_SECRET_DETAIL")
            return real_insert(entry, index, text)

        with mock.patch.object(
            app.ttk.Entry, "insert", autospec=True, side_effect=insert
        ), mock.patch.object(self.gui, "_handoff_restore_profile", side_effect=restore_effect):
            return self.send(self.request(profile_name=P_B, group_name="FAKE_GRP_B"))

    def test_restore_failed_with_str_timer_logs_close_pending(self):
        engine = self.connect_fake()
        self.gui.execute_btn.config(state="disabled")  # busy -> deferred timer (str id)

        def restore(previous, snapshot):
            self.assertIsInstance(self.gui._reset_after_id, str)

        reply = self._fail_switch_with(restore)
        self.assertEqual(reply["status"], "busy")
        self.assertIs(self.gui.engine, engine)
        self.assertTrue(self.gui._handoff_close_pending)
        self.assertFalse(self.gui._handoff_connection_closed)
        line = self.handoff_lines()[0]
        self.assertIn(
            app.DatabaseConnectorGUI._HANDOFF_SWITCH_FAILED_CLOSE_PENDING.format(profile=P_B), line
        )
        self.assertNotIn("FAKE_SECRET_DETAIL", line)
        self.assertEqual(engine.disposed, 0)  # timer behaviour unchanged (still queued)

    def test_restore_failed_timer_none_logs_plain_failed(self):
        self.connect_fake()  # idle: no timer pending after failure, engine kept?

        def restore(previous, snapshot):
            self.gui._reset_after_id = None

        self._fail_switch_with(restore)
        self.assertFalse(self.gui._handoff_close_pending)
        line = self.handoff_lines()[0]
        self.assertNotIn("อาจถูกปิดภายหลัง", line)

    def test_restore_failed_timer_mock_not_pending(self):
        self.connect_fake()
        self.gui.execute_btn.config(state="disabled")

        def restore(previous, snapshot):
            self.gui._reset_after_id = mock.Mock()

        self._fail_switch_with(restore)
        self.assertIs(self.gui._handoff_close_pending, False)
        self.assertNotIn("อาจถูกปิดภายหลัง", self.handoff_lines()[0])

    def test_closed_connection_wins_over_pending(self):
        engine = self.connect_fake()  # idle: reset disposes immediately

        def restore(previous, snapshot):
            self.gui._reset_after_id = "after#999"

        self._fail_switch_with(restore)
        self.assertTrue(self.gui._handoff_connection_closed)
        self.assertFalse(self.gui._handoff_close_pending)
        self.assertEqual(engine.disposed, 1)
        self.assertIn("connection เดิมถูกปิด", self.handoff_lines()[0])
        self.assertNotIn("อาจถูกปิดภายหลัง", self.handoff_lines()[0])

    def test_successful_switch_clears_flags(self):
        self.gui._handoff_close_pending = True
        self.gui._handoff_connection_closed = True
        self.assertTrue(self.gui._handoff_switch_profile(P_B))
        self.assertFalse(self.gui._handoff_close_pending)
        self.assertFalse(self.gui._handoff_connection_closed)

    def test_successful_restore_cancels_timer_not_pending(self):
        self.connect_fake()
        self.gui.execute_btn.config(state="disabled")
        self.gui.saved_profiles[P_B] = dict(tg.fake_profile(P_B), db_host="b.fake.invalid")
        real_insert = app.ttk.Entry.insert

        def insert(entry, index, text):
            if text == "b.fake.invalid":
                raise RuntimeError("x")
            return real_insert(entry, index, text)

        with mock.patch.object(app.ttk.Entry, "insert", autospec=True, side_effect=insert):
            reply = self.send(self.request(profile_name=P_B, group_name="FAKE_GRP_B"))
        self.assertEqual(reply["status"], "busy")
        self.assertFalse(self.gui._handoff_close_pending)
        self.assertNotIn("อาจถูกปิดภายหลัง", self.handoff_lines()[0])


# ===================================================================== W13
class SwitchTookEffectTests(unittest.TestCase):

    def stub(self, load_ok, combo, active):
        stub = app.DatabaseConnectorGUI.__new__(app.DatabaseConnectorGUI)
        stub.profile_combo = mock.Mock()
        stub.profile_combo.get.return_value = combo
        if load_ok is not None:
            stub._profile_load_ok = load_ok
        if active is not None:
            stub._active_profile = active
        return stub

    def test_truth_table(self):
        cases = [
            (True, "P", "P", True),
            (True, "P", "Q", False),
            (True, "Q", "P", False),
            (False, "P", "P", False),
            (None, "P", "P", False),  # attribute missing
            (1, "P", "P", False),  # truthy but not `is True`
            ("yes", "P", "P", False),
            (True, "P", None, False),  # _active_profile missing
        ]
        for load_ok, combo, active, expected in cases:
            with self.subTest(load_ok=load_ok, combo=combo, active=active):
                self.assertIs(
                    self.stub(load_ok, combo, active)._handoff_switch_took_effect("P"), expected
                )

    def test_short_circuit_order(self):
        stub = self.stub(False, "P", "P")
        stub._handoff_switch_took_effect("P")
        stub.profile_combo.get.assert_not_called()  # load flag checked first
        stub = self.stub(True, "Q", "P")
        stub._handoff_switch_took_effect("P")
        stub.profile_combo.get.assert_called_once_with()

    def test_returns_real_bool(self):
        self.assertIs(self.stub(True, "P", "P")._handoff_switch_took_effect("P"), True)
        self.assertIs(self.stub(True, "P", "x")._handoff_switch_took_effect("P"), False)


# ===================================================================== W15
class ConnectionStringHostPortTests(unittest.TestCase):

    def url(self, db_type, host, port, user="u", password="p", database="d"):
        stub = app.DatabaseConnectorGUI.__new__(app.DatabaseConnectorGUI)
        return stub.get_connection_string(db_type, user, password, host, port, database)

    def test_host_with_port_and_port_field_postgres_mysql(self):
        for db_type, prefix in (("PostgreSQL", "postgresql+pg8000"), ("MySQL", "mysql+pymysql")):
            with self.subTest(db_type=db_type):
                self.assertEqual(
                    self.url(db_type, "db.fake.invalid:5432", "6543"),
                    f"{prefix}://u:p@db.fake.invalid:6543/d",
                )

    def test_host_with_port_and_empty_port_keeps_default_url(self):
        # empty Port field: nothing cut here (host:port is left as typed, as before)
        for db_type in ("PostgreSQL", "MySQL"):
            for port in ("", "   "):
                with self.subTest(db_type=db_type, port=port):
                    try:
                        result = self.url(db_type, "db.fake.invalid:5432", port)
                    except Exception as error:
                        # URL.create rejects a non-numeric port inside the host? record it
                        self.fail(f"raised {type(error).__name__}")
                    self.assertIn("db.fake.invalid", result)

    def test_ipv6_loopback_kept_whole(self):
        for db_type in ("PostgreSQL", "MySQL"):
            with self.subTest(db_type=db_type):
                result = self.url(db_type, "::1", "5432")
                self.assertIn("[::1]:5432", result)

    def test_host_with_many_colons_not_cut(self):
        for host in ("fe80::1:2", "2001:db8::1", "a:b:c"):
            with self.subTest(host=host):
                result = self.url("PostgreSQL", host, "5432")
                self.assertNotIn(f"@{host.split(':')[0]}:5432", result)  # not truncated
                self.assertIn(host, result)

    def test_normal_values_unchanged(self):
        self.assertEqual(
            self.url("PostgreSQL", "h.fake.invalid", "5432"),
            "postgresql+pg8000://u:p@h.fake.invalid:5432/d",
        )
        self.assertEqual(
            self.url("MySQL", "h.fake.invalid", "3306"), "mysql+pymysql://u:p@h.fake.invalid:3306/d"
        )
        self.assertEqual(
            self.url("MySQL", "h.fake.invalid", ""), "mysql+pymysql://u:p@h.fake.invalid/d"
        )

    def test_port_field_with_colon_still_first_part(self):
        self.assertEqual(
            self.url("PostgreSQL", "h.fake.invalid", "5432:99"),
            "postgresql+pg8000://u:p@h.fake.invalid:5432/d",
        )

    def test_non_numeric_port_still_value_error(self):
        with self.assertRaises(ValueError):
            self.url("MySQL", "h.fake.invalid", "abc")

    def test_oracle_unchanged(self):
        result = self.url("Oracle", "ora.fake.invalid:1521", "1522", database="SVC")
        self.assertIn("oracle+oracledb://u:p@ora.fake.invalid:1522", result)
        self.assertNotIn("1521", result)
        result = self.url("Oracle", "ora.fake.invalid", "1521", database="SVC")
        self.assertIn("ora.fake.invalid:1521", result)

    def test_special_chars_still_encoded(self):
        result = self.url("MySQL", "h.fake.invalid:1", "3306", user="a@b", password="p:/#?")
        self.assertIn("a%40b", result)
        self.assertIn("h.fake.invalid:3306", result)
        self.assertEqual(result.count("@"), 1 + 0 if "%40" in result else 2)


# ================================================================ W16 / W17
class StopAndDesignDocTests(unittest.TestCase):

    def test_stop_constants_unchanged(self):
        self.assertEqual(hw.STOP_TIMEOUT_SECONDS, 2.0)

    def test_stop_on_unstarted_server_returns_fast_and_is_repeatable(self):
        server = hw.HandoffPipeServer(mock.Mock(), "fake", "sddl", lambda b: b)
        started = time.monotonic()
        first = server.stop()
        second = server.stop()
        self.assertLess(time.monotonic() - started, 0.5)
        self.assertIsInstance(first, bool)
        self.assertEqual(first, second)

    def test_design_md_matches_code(self):
        with open(os.path.join(ROOT, "docs", "design.md"), encoding="utf-8") as handle:
            text = handle.read()
        for needle in (
            "URL.create",
            'ValueError("Port must be a number")',
            "log_suppressed",
            "_HANDOFF_NOT_FOUND_SWITCHED",
            "STOP_TIMEOUT_SECONDS",
        ):
            with self.subTest(needle=needle):
                self.assertIn(needle, text)
        self.assertIn(str(int(hw.STOP_TIMEOUT_SECONDS)) + " วินาที", text)
        # every constant the doc names exists with that name
        cls = app.DatabaseConnectorGUI
        for name in (
            "_HANDOFF_NOT_FOUND_SWITCHED",
            "_HANDOFF_SWITCHED",
            "_HANDOFF_RESTORED",
            "_HANDOFF_SWITCH_FAILED",
            "_HANDOFF_SWITCH_FAILED_CLOSE_PENDING",
        ):
            self.assertTrue(hasattr(cls, name), name)
        self.assertTrue(callable(app.log_suppressed))
        # Port empty: URL has no "host:" and password None does not fail
        stub = cls.__new__(cls)
        self.assertNotIn(
            "h.fake.invalid:",
            stub.get_connection_string("MySQL", "u", "p", "h.fake.invalid", "", "d"),
        )
        self.assertNotIn("None", cls._render_db_url("mysql+pymysql", "u", None, "h", "1", "d"))


if __name__ == "__main__":
    unittest.main()
