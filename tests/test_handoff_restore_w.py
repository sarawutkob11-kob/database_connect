"""W1-W5 QA: failed handoff switch restores the pre-switch form snapshot
(connected / not connected, unsaved edits), restore failure clears selection,
deferred-reset edge, and get_connection_string URL encoding.

Fake data only; real Tk window, no database, no real files."""

import os
import sys
import unittest
from unittest import mock
from urllib.parse import urlsplit

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import test_handoff_group as tg  # noqa: E402

P_A, P_B = tg.P_A, tg.P_B
TK_END = tg.app.tk.END


class SwitchRestoreTests(tg.GroupHandoffGuiTests):

    def _fail_hosts(self, *hosts):
        real_insert = tg.app.ttk.Entry.insert

        def insert(entry, index, text):
            if text == "b.fake.invalid" or text in hosts:
                raise RuntimeError("FAKE_SECRET_DETAIL")
            return real_insert(entry, index, text)

        return mock.patch.object(tg.app.ttk.Entry, "insert", autospec=True, side_effect=insert)

    def _log(self):
        return self.gui.results_text.get(self.log_mark, TK_END)

    def _unsaved_form(self):
        for entry, value in (
            (self.gui.db_user, "UNSAVED_USER"),
            (self.gui.db_password, "UNSAVED_PW"),
            (self.gui.db_host, "unsaved.fake.invalid"),
            (self.gui.db_port, "4242"),
            (self.gui.db_name, "UNSAVED_DB"),
        ):
            entry.delete(0, TK_END)
            entry.insert(0, value)
        self.gui.sql_context.delete("1.0", TK_END)
        self.gui.sql_context.insert("1.0", "SELECT 'unsaved' FROM FAKE_TBL")

    def _form(self):
        g = self.gui
        return (
            g.db_user.get(),
            g.db_password.get(),
            g.db_host.get(),
            g.db_port.get(),
            g.db_name.get(),
            g.sql_context.get("1.0", "end-1c"),
        )

    def _fail_switch(self):
        self.gui.saved_profiles[P_B] = dict(tg.fake_profile(P_B), db_host="b.fake.invalid")
        with self._fail_hosts():
            return self.send(self.request(profile_name=P_B, group_name="FAKE_GRP_B"))

    # ---- not connected ----------------------------------------------------
    def test_qa_w_not_connected_failure_restores_unsaved_form(self):
        self._unsaved_form()
        before = self._form()
        reply = self._fail_switch()
        self.assertEqual(reply, {"request_id": "req-g", "status": "busy"})
        self.assertEqual(self._form(), before)
        self.assertEqual(self.gui.profile_combo.get(), P_A)
        self.assertEqual(self.gui._active_profile, P_A)
        self.assertIsNone(self.gui.engine)
        self.load_profile_data.assert_called_once_with(self.gui, P_B)  # no reload
        log = self._log()
        self.assertIn(f"สลับเป็น Profile '{P_B}' ไม่สำเร็จ — คง Profile เดิมไว้", log)
        self.assertNotIn("connection เดิมถูกปิด", log)
        self.assertIn(f"คืนค่า Profile เดิม '{P_A}' แล้ว", log)
        self.assertNotIn("คืนค่า Profile เดิมไม่สำเร็จ", log)
        for secret in ("UNSAVED_PW", "UNSAVED_USER", "FAKE_SECRET_DETAIL"):
            self.assertNotIn(secret, log)
        self.messagebox.showerror.assert_not_called()
        self.assertIsNone(getattr(self.gui, "_script_groups_window", None))
        self.assert_nothing_ran()
        self.assertFalse(self.gui._handoff_switching)

    # ---- connected --------------------------------------------------------
    def test_qa_w_connected_failure_after_reset_restores_form_and_says_closed(self):
        engine = self.connect_fake()
        self._unsaved_form()
        before = self._form()
        reply = self._fail_switch()
        self.assertEqual(reply["status"], "busy")
        self.assertEqual(self._form(), before)
        self.assertEqual(self.gui.profile_combo.get(), P_A)
        self.assertEqual(self.gui._active_profile, P_A)
        self.assertIsNone(self.gui.engine)
        self.assertGreaterEqual(engine.disposed, 1)
        self.assertIn("Not Connected", self.gui.status_label.cget("text"))
        log = self._log()
        # W2: the ACK log tells the old connection was closed
        self.assertIn("connection เดิมถูกปิด", log)
        self.assertIn(f"สลับเป็น Profile '{P_B}' ไม่สำเร็จ", log)
        self.assertNotIn("UNSAVED_PW", log)
        self.spies["connect_database"].assert_not_called()  # never reconnects
        self.messagebox.showerror.assert_not_called()

    def test_qa_w_connected_failure_before_reset_keeps_connection_and_form(self):
        engine = self.connect_fake()
        self._unsaved_form()
        before = self._form()
        with mock.patch.object(
            self.gui, "_reset_profile_session_state", side_effect=RuntimeError("x")
        ):
            reply = self.send(self.request(profile_name=P_B, group_name="FAKE_GRP_B"))
        self.assertEqual(reply["status"], "busy")
        self.assertEqual(self._form(), before)
        self.assertIs(self.gui.engine, engine)
        self.assertEqual(engine.disposed, 0)
        self.assertEqual(self.gui._active_profile, P_A)
        log = self._log()
        self.assertNotIn("connection เดิมถูกปิด", log)
        self.assertIn(f"สลับเป็น Profile '{P_B}' ไม่สำเร็จ — คง Profile เดิมไว้", log)

    # ---- restore fails ----------------------------------------------------
    def test_qa_w_restore_failure_clears_selection_and_warns_without_secrets(self):
        self._unsaved_form()
        self.gui.saved_profiles[P_B] = dict(
            tg.fake_profile(P_B),
            db_user="FAKE_USER_B",
            db_password="FAKE_PW_B",
            db_host="b.fake.invalid",
        )
        with self._fail_hosts(), mock.patch.object(
            self.gui, "_handoff_restore_form", side_effect=RuntimeError("FAKE_SECRET_DETAIL")
        ):
            reply = self.send(self.request(profile_name=P_B, group_name="FAKE_GRP_B"))
        self.assertEqual(reply["status"], "busy")
        self.assertEqual(self.gui.profile_combo.get(), "")
        self.assertEqual(self.gui._active_profile, "")
        log = self._log()
        self.assertIn("⚠ คืนค่า Profile เดิมไม่สำเร็จ (RuntimeError)", log)
        self.assertNotIn("↩ คืนค่า Profile เดิม", log)
        for secret in (
            "FAKE_SECRET_DETAIL",
            "UNSAVED_PW",
            "UNSAVED_USER",
            "FAKE_PW_B",
            "FAKE_USER_B",
            "b.fake.invalid",
        ):
            self.assertNotIn(secret, log)
        self.messagebox.showerror.assert_not_called()
        self.assertFalse(self.gui._handoff_switching)

    def test_qa_w_snapshot_failure_means_restore_failure(self):
        with mock.patch.object(
            self.gui, "_handoff_form_snapshot", side_effect=tg.app.tk.TclError("x")
        ):
            reply = self._fail_switch()
        self.assertEqual(reply["status"], "busy")
        self.assertEqual(self.gui.profile_combo.get(), "")
        self.assertEqual(self.gui._active_profile, "")
        self.assertIn("คืนค่า Profile เดิมไม่สำเร็จ (RuntimeError)", self._log())

    def test_qa_w_restore_ignores_empty_db_type(self):
        snap = self.gui._handoff_form_snapshot()
        snap["db_type"] = ""
        self.gui.db_type.set("PostgreSQL")
        self.gui._handoff_restore_form(snap)
        self.assertEqual(self.gui.db_type.get(), "PostgreSQL")

    # ---- W6: deferred reset (after 500) -----------------------------------
    def _pending_afters(self):
        return set(self.root.tk.splitlist(self.root.tk.call("after", "info")))

    def _elapse_timer(self):
        self.root.update()
        self.root.tk.call("after", 600)  # let the 500 ms timer elapse
        self.root.update()

    def test_qa_w6_deferred_reset_then_failed_switch_keeps_connection(self):
        """Busy engine -> reset deferred; switch fails and the previous Profile
        is restored: the stale timer must not dispose the kept engine."""
        engine = self.connect_fake()
        self.gui.execute_btn.config(state="disabled")  # busy: reset is deferred
        self._unsaved_form()
        before = self._form()
        reply = self._fail_switch()
        self.assertEqual(reply["status"], "busy")
        self.assertEqual(self._form(), before)
        self.assertIs(self.gui.engine, engine)
        self.assertEqual(engine.disposed, 0)
        self.assertNotIn("connection เดิมถูกปิด", self._log())
        self.gui.execute_btn.config(state="normal")  # query finishes
        self._elapse_timer()
        self.assertIs(self.gui.engine, engine)  # timer was cancelled
        self.assertEqual(engine.disposed, 0)

    def test_qa_w6_timer_cancelled_after_successful_restore(self):
        engine = self.connect_fake()
        self.gui.execute_btn.config(state="disabled")
        self.gui.saved_profiles[P_B] = dict(tg.fake_profile(P_B), db_host="b.fake.invalid")
        seen = {}
        real_restore = self.gui._handoff_restore_profile

        def spy(previous, snapshot):
            seen["id"] = self.gui._reset_after_id  # timer queued by failed switch
            seen["queued"] = seen["id"] in self._pending_afters()
            return real_restore(previous, snapshot)

        with mock.patch.object(self.gui, "_handoff_restore_profile", side_effect=spy):
            self._fail_switch()
        self.assertTrue(seen["id"])
        self.assertTrue(seen["queued"])
        self.assertIsNone(self.gui._reset_after_id)
        self.assertNotIn(seen["id"], self._pending_afters())
        self.assertIs(self.gui.engine, engine)

    def test_qa_w6_normal_switch_while_busy_still_disposes_after_500ms(self):
        engine = self.connect_fake()
        self.gui.execute_btn.config(state="disabled")
        self.gui.saved_profiles[P_B] = tg.fake_profile(P_B)
        reply = self.send(self.request(profile_name=P_B, group_name="FAKE_GRP_B"))
        self.assertEqual(reply["status"], "ok")
        self.assertEqual(self.gui.profile_combo.get(), P_B)
        self.assertIs(self.gui.engine, engine)  # still busy: deferred
        self.assertEqual(engine.disposed, 0)
        self.assertIsNotNone(self.gui._reset_after_id)
        self.gui.execute_btn.config(state="normal")
        self._elapse_timer()
        self.assertIsNone(self.gui.engine)
        self.assertEqual(engine.disposed, 1)
        self.assertIsNone(self.gui._reset_after_id)

    def test_qa_w6_busy_reset_twice_leaves_single_timer(self):
        engine = self.connect_fake()
        self.gui.execute_btn.config(state="disabled")
        self.gui._cancel_deferred_connection_reset()
        base = self._pending_afters()
        self.gui._reset_profile_connection_state(engine)
        first = self.gui._reset_after_id
        self.gui._reset_profile_connection_state(engine)
        second = self.gui._reset_after_id
        self.assertTrue(first and second)
        self.assertNotEqual(first, second)
        self.assertEqual(self._pending_afters() - base, {second})
        self.gui.execute_btn.config(state="normal")
        self._elapse_timer()
        self.assertEqual(engine.disposed, 1)  # exactly once
        self.assertIsNone(self.gui.engine)

    def test_qa_w6_restore_failure_timer_still_closes_connection(self):
        engine = self.connect_fake()
        self.gui.execute_btn.config(state="disabled")
        with mock.patch.object(
            self.gui, "_handoff_form_snapshot", side_effect=AttributeError("no snapshot")
        ):
            reply = self._fail_switch()
        self.assertEqual(reply["status"], "busy")
        self.assertEqual(self.gui.profile_combo.get(), "")  # selection cleared
        self.assertIsNotNone(self.gui._reset_after_id)  # not cancelled
        self.assertEqual(engine.disposed, 0)
        self.gui.execute_btn.config(state="normal")
        self._elapse_timer()
        self.assertIsNone(self.gui.engine)
        self.assertEqual(engine.disposed, 1)

    def test_qa_w6_object_without_reset_after_id_does_not_crash(self):
        gui = tg.app.DatabaseConnectorGUI.__new__(tg.app.DatabaseConnectorGUI)
        gui._cancel_deferred_connection_reset()  # no _reset_after_id, no root
        self.assertIsNone(gui._reset_after_id)
        gui.root = mock.Mock()
        gui._reset_after_id = "after#1"
        gui.root.after_cancel.side_effect = RuntimeError("boom")
        gui._cancel_deferred_connection_reset()  # after_cancel failure swallowed
        self.assertIsNone(gui._reset_after_id)
        gui.root.after_cancel.assert_called_once_with("after#1")


class ExcelSessionRestoreTests(SwitchRestoreTests):
    """W8: Excel session + disabled sql_context survive a failed switch."""

    def _load_excel(self):
        g = self.gui
        self.fake_df = object()  # identity is what matters
        g.loaded_excel_data = self.fake_df
        g._excel_parameter_values.clear()
        g._excel_parameter_values.update(
            {
                "{ID}": ("ID", "1,2,3"),
                "{CODE}": ("CODE", "'A','B'"),
            }
        )
        g._excel_parameterized_sql = "SELECT * FROM FAKE_T WHERE ID IN (1,2,3)"
        g.sql_template = "SELECT * FROM FAKE_T WHERE ID IN ({ID})"
        g._excel_selected_values = ["a", "b"]
        self._settle_ui()

    def _settle_ui(self):
        self.root.update()
        self.root.tk.call("after", 350)  # let the 300 ms poll run
        self.root.update()

    def _excel_state(self):
        g = self.gui
        return (
            g.loaded_excel_data,
            dict(g._excel_parameter_values),
            g._excel_parameterized_sql,
            g.sql_template,
            list(g._excel_selected_values),
        )

    def _labels(self):
        return [
            str(w.cget("text")) for w in self._walk(self.root) if isinstance(w, tg.app.tk.Label)
        ]

    def _strip_text(self):
        # the strip is hidden with grid_forget (label text stays): count shown ones
        return [
            str(w.cget("text"))
            for w in self._walk(self.root)
            if isinstance(w, tg.app.tk.Label)
            and str(w.cget("text")).startswith("Excel parameter:")
            and w.master.winfo_manager() == "grid"
        ]

    def _statusbar_excel(self):
        return [t for t in self._labels() if t.startswith("Excel: ") or t == "No Excel"]

    def test_qa_w8_failed_switch_restores_excel_session(self):
        self._load_excel()
        values_obj = self.gui._excel_parameter_values
        before = self._excel_state()
        strip_before, bar_before = self._strip_text(), self._statusbar_excel()
        self.assertTrue(strip_before)
        self.assertEqual(bar_before, ["Excel: 2 parameter"])
        reply = self._fail_switch()
        self.assertEqual(reply["status"], "busy")
        self.assertIs(self.gui.loaded_excel_data, self.fake_df)
        self.assertEqual(self._excel_state(), before)
        self.assertIs(self.gui._excel_parameter_values, values_obj)  # same dict
        self.assertEqual(self.gui.profile_combo.get(), P_A)
        self._settle_ui()
        self.assertEqual(self._strip_text(), strip_before)
        self.assertEqual(self._statusbar_excel(), bar_before)

    def test_qa_w8_snapshot_is_copy_not_cleared_by_reset(self):
        self._load_excel()
        snap = self.gui._handoff_form_snapshot()
        self.gui._excel_parameter_values.clear()  # what the reset does
        self.gui._excel_selected_values.append("z")
        self.assertEqual(
            snap["excel"]["parameter_values"],
            {"{ID}": ("ID", "1,2,3"), "{CODE}": ("CODE", "'A','B'")},
        )
        self.assertEqual(snap["excel"]["selected_values"], ["a", "b"])

    def test_qa_w8_restore_copies_so_snapshot_not_aliased(self):
        self._load_excel()
        snap = self.gui._handoff_form_snapshot()
        self.gui._handoff_restore_form(snap)
        self.gui._excel_parameter_values["{X}"] = ("X", "9")
        self.gui._excel_selected_values.append("z")
        self.assertNotIn("{X}", snap["excel"]["parameter_values"])
        self.assertEqual(snap["excel"]["selected_values"], ["a", "b"])

    def test_qa_w8_restore_works_when_selected_values_is_none(self):
        self.gui._excel_selected_values = None
        snap = self.gui._handoff_form_snapshot()
        self.assertEqual(snap["excel"]["selected_values"], [])
        self.gui._handoff_restore_form(snap)
        self.assertEqual(self.gui._excel_selected_values, [])

    def test_qa_w8_connected_failed_switch_restores_excel_and_closes_engine(self):
        self._load_excel()
        before = self._excel_state()
        engine = self.connect_fake()
        reply = self._fail_switch()
        self.assertEqual(reply["status"], "busy")
        self.assertEqual(self._excel_state(), before)
        self.assertIsNone(self.gui.engine)
        self.assertGreaterEqual(engine.disposed, 1)

    def test_qa_w8_restore_failure_still_clears_excel_and_profile(self):
        self._load_excel()
        self.gui.saved_profiles[P_B] = dict(tg.fake_profile(P_B), db_host="b.fake.invalid")
        with self._fail_hosts(), mock.patch.object(
            self.gui, "_handoff_restore_form", side_effect=RuntimeError("FAKE_SECRET_DETAIL")
        ):
            self.send(self.request(profile_name=P_B, group_name="FAKE_GRP_B"))
        g = self.gui
        self.assertIsNone(g.loaded_excel_data)
        self.assertEqual(g._excel_parameter_values, {})
        self.assertIsNone(g._excel_parameterized_sql)
        self.assertIsNone(g.sql_template)
        self.assertEqual(g._excel_selected_values, [])
        self.assertEqual(g.profile_combo.get(), "")
        self.assertEqual(g._active_profile, "")
        self.assertIn("⚠ คืนค่า Profile เดิมไม่สำเร็จ (RuntimeError)", self._log())
        self.assertNotIn("FAKE_SECRET_DETAIL", self._log())
        self._settle_ui()
        # (strip hiding needs a mapped window; the withdrawn root never maps it,
        # so the status bar is the observable "no Excel" signal here)
        self.assertEqual(self._statusbar_excel(), ["No Excel"])

    def test_qa_w8_successful_switch_still_clears_excel(self):
        self._load_excel()
        self.gui.saved_profiles[P_B] = tg.fake_profile(P_B)
        reply = self.send(self.request(profile_name=P_B, group_name="FAKE_GRP_B"))
        self.assertEqual(reply["status"], "ok")
        g = self.gui
        self.assertIsNone(g.loaded_excel_data)
        self.assertEqual(g._excel_parameter_values, {})
        self.assertIsNone(g._excel_parameterized_sql)
        self.assertIsNone(g.sql_template)
        self.assertEqual(g._excel_selected_values, [])
        self._settle_ui()
        # (strip hiding needs a mapped window; the withdrawn root never maps it,
        # so the status bar is the observable "no Excel" signal here)
        self.assertEqual(self._statusbar_excel(), ["No Excel"])

    def test_qa_w8_snapshot_without_excel_key_does_not_break(self):
        self._unsaved_form()
        snap = self.gui._handoff_form_snapshot()
        snap.pop("excel")
        self.gui._excel_parameter_values["{K}"] = ("K", "1")
        self.gui.sql_context.delete("1.0", TK_END)
        self.gui._handoff_restore_form(snap)  # no KeyError
        self.assertEqual(
            self.gui.sql_context.get("1.0", "end-1c"), "SELECT 'unsaved' FROM FAKE_TBL"
        )
        self.assertEqual(self.gui._excel_parameter_values, {"{K}": ("K", "1")})  # untouched
        snap["excel"] = None
        self.gui._handoff_restore_form(snap)

    # ---- sql_context disabled ---------------------------------------------
    def _disable_sql(self, text):
        self.gui.sql_context.config(state="normal")
        self.gui.sql_context.delete("1.0", TK_END)
        if text:
            self.gui.sql_context.insert("1.0", text)
        self.gui.sql_context.config(state="disabled")

    def test_qa_w8_failed_switch_with_disabled_sql_restores_text_and_stays_disabled(self):
        self._disable_sql("SELECT 'locked' FROM FAKE_T")
        reply = self._fail_switch()
        self.assertEqual(reply["status"], "busy")
        self.assertEqual(str(self.gui.sql_context.cget("state")), "disabled")
        self.assertEqual(self.gui.sql_context.get("1.0", "end-1c"), "SELECT 'locked' FROM FAKE_T")
        self.assertEqual(self.gui.profile_combo.get(), P_A)

    def test_qa_w8_failed_switch_with_disabled_empty_sql(self):
        """previous == "" : empty text, box stays disabled, no exception."""
        self._disable_sql("")
        reply = self._fail_switch()
        self.assertEqual(reply["status"], "busy")
        self.assertEqual(str(self.gui.sql_context.cget("state")), "disabled")
        self.assertEqual(self.gui.sql_context.get("1.0", "end-1c"), "")
        self.assertNotIn("คืนค่า Profile เดิมไม่สำเร็จ", self._log())

    def test_qa_w8_failed_switch_with_no_previous_profile(self):
        """_active_profile empty: restore puts "" back and still works."""
        self.gui._active_profile = ""
        self.gui.profile_combo.set("")
        self._disable_sql("SELECT 1 FROM FAKE_T")
        reply = self._fail_switch()
        self.assertEqual(reply["status"], "busy")
        self.assertEqual(self.gui.profile_combo.get(), "")
        self.assertEqual(str(self.gui.sql_context.cget("state")), "disabled")
        self.assertEqual(self.gui.sql_context.get("1.0", "end-1c"), "SELECT 1 FROM FAKE_T")

    def test_qa_w8_state_restored_even_if_text_write_raises(self):
        self._disable_sql("SELECT 2 FROM FAKE_T")
        snap = self.gui._handoff_form_snapshot()
        real_insert = self.gui.sql_context.insert

        def boom(*a, **k):
            raise RuntimeError("x")

        with mock.patch.object(type(self.gui.sql_context), "insert", side_effect=boom):
            with self.assertRaises(RuntimeError):
                self.gui._handoff_restore_form(snap)
        self.assertEqual(str(self.gui.sql_context.cget("state")), "disabled")  # finally
        self.assertTrue(real_insert)

    def test_qa_w8_normal_state_sql_stays_normal(self):
        self._unsaved_form()
        self._fail_switch()
        self.assertEqual(str(self.gui.sql_context.cget("state")), "normal")
        self.assertEqual(
            self.gui.sql_context.get("1.0", "end-1c"), "SELECT 'unsaved' FROM FAKE_TBL"
        )


class ConnectionStringEncodingTests(unittest.TestCase):
    SPECIAL = "u@s:e/r?x#y"

    def setUp(self):
        self.gui = tg.app.DatabaseConnectorGUI.__new__(tg.app.DatabaseConnectorGUI)

    def cs(
        self,
        db_type,
        user="fake_user",
        password="fake_pw",
        host="fake.invalid",
        port="1",
        database="fake_db",
    ):
        return self.gui.get_connection_string(db_type, user, password, host, port, database)

    def assert_safe(self, url, scheme, host, port, path, query):
        parts = urlsplit(url)
        self.assertEqual(parts.scheme, scheme)
        self.assertEqual(parts.hostname, host)
        self.assertEqual(parts.port, port)
        self.assertEqual(parts.path, path)
        self.assertEqual(parts.query, query)
        self.assertEqual(parts.fragment, "")

    def test_postgresql_special_chars_in_user_and_database(self):
        for db_type, scheme in (("PostgreSQL", "postgresql+pg8000"), ("MySQL", "mysql+pymysql")):
            with self.subTest(db_type=db_type):
                url = self.cs(
                    db_type,
                    user=self.SPECIAL,
                    password=self.SPECIAL,
                    database=self.SPECIAL,
                    port="5432",
                )
                self.assert_safe(
                    url, scheme, "fake.invalid", 5432, "/u%40s%3Ae/r%3Fx%23y", ""
                )  # '/' stays literal in a path
                self.assertNotIn(self.SPECIAL, url)
                self.assertEqual(url.count("@"), 1)
                from sqlalchemy.engine import make_url

                parsed = make_url(url)
                self.assertEqual(parsed.username, self.SPECIAL)
                self.assertEqual(parsed.password, self.SPECIAL)
                self.assertEqual(parsed.database, self.SPECIAL)
                self.assertEqual(parsed.host, "fake.invalid")

    def test_database_and_port_empty(self):
        for db_type, scheme in (("PostgreSQL", "postgresql+pg8000"), ("MySQL", "mysql+pymysql")):
            with self.subTest(db_type=db_type, case="no database"):
                url = self.cs(db_type, database="", port="3306")
                self.assert_safe(url, scheme, "fake.invalid", 3306, "", "")
            with self.subTest(db_type=db_type, case="no port"):
                url = self.cs(db_type, port="")
                self.assert_safe(url, scheme, "fake.invalid", None, "/fake_db", "")
            with self.subTest(db_type=db_type, case="neither"):
                url = self.cs(db_type, port=" ", database="")
                self.assert_safe(url, scheme, "fake.invalid", None, "", "")

    def test_oracle_service_name_is_encoded_in_query(self):
        from sqlalchemy.engine import make_url

        url = self.cs(
            "Oracle", user=self.SPECIAL, password=self.SPECIAL, database=self.SPECIAL, port="1521"
        )
        parts = urlsplit(url)
        self.assertEqual(parts.scheme, "oracle+oracledb")
        self.assertEqual(parts.hostname, "fake.invalid")
        self.assertEqual(parts.port, 1521)
        self.assertEqual(parts.fragment, "")
        self.assertEqual(url.count("@"), 1)
        self.assertEqual(url.count("?"), 1)
        parsed = make_url(url)
        self.assertEqual(parsed.username, self.SPECIAL)
        self.assertEqual(parsed.password, self.SPECIAL)
        self.assertEqual(dict(parsed.query), {"service_name": self.SPECIAL})
        self.assertIsNone(parsed.database)

    def test_oracle_plain_and_empty_service_name(self):
        url = self.cs("Oracle", port="1521", database="ORCLPDB1")
        self.assertIn("service_name=ORCLPDB1", url)
        url = self.cs("Oracle", port="1521", database="")
        self.assertNotIn("service_name", url)
        self.assertNotIn("?", url)
        self.assertEqual(urlsplit(url).port, 1521)

    def test_oracle_host_with_port_suffix_is_cleaned(self):
        url = self.cs("Oracle", host="fake.invalid:9999", port="1521")
        self.assertEqual(urlsplit(url).hostname, "fake.invalid")
        self.assertEqual(urlsplit(url).port, 1521)

    def test_port_with_colon_suffix_cleaned_and_non_numeric_rejected(self):
        self.assertEqual(urlsplit(self.cs("PostgreSQL", port="5432:x")).port, 5432)
        with self.assertRaises(ValueError):
            self.cs("MySQL", port="abc")
        with self.assertRaises(ValueError):
            self.cs("PostgreSQL", port="54 32")

    def test_unsupported_type_still_raises(self):
        with self.assertRaises(ValueError):
            self.cs("FakeDB")


# run only the new tests here (inherited ones run in test_handoff_group)
for _name in dir(tg.GroupHandoffGuiTests):
    if _name.startswith("test_") and not _name.startswith("test_qa_"):
        setattr(SwitchRestoreTests, _name, None)
# the W8 class inherits helpers only: run its own test_qa_w8_* tests
for _name in dir(SwitchRestoreTests):
    if _name.startswith("test_") and not _name.startswith("test_qa_w8_"):
        setattr(ExcelSessionRestoreTests, _name, None)

if __name__ == "__main__":
    unittest.main()
