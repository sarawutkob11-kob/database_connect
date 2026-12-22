"""QA for T101 (Planning Progress follow-ups 11-Dec): profile switch failure during a handoff.

Fake data only; reuses the GUI fixture of test_handoff_group (temp APP_DIR, in-memory fake Profiles,
messagebox Mock, run/connect spies). db_profiles.json is never read or written.
"""

import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import test_handoff_group as tg  # noqa: E402

P_A, P_B = tg.P_A, tg.P_B


class SwitchFailureQaTests(tg.GroupHandoffGuiTests):

    def _fail_on(self, entry_name):
        """Raise inside load_profile_data after some fields of P_B were already filled."""
        entry = getattr(self.gui, entry_name)
        real = entry.insert

        def insert(index, value):
            if value == self.gui.saved_profiles[P_B].get(entry_name, object()):
                raise RuntimeError("FAKE_SECRET_DETAIL")
            return real(index, value)

        return mock.patch.object(entry, "insert", side_effect=insert)

    def test_qa_midway_failure_acks_busy_without_box(self):
        self.gui.saved_profiles[P_B] = dict(
            tg.fake_profile(P_B), db_user="fake_user_b", db_host="b.fake.invalid"
        )
        with self._fail_on("db_host"):
            reply = self.send(self.request(profile_name=P_B, group_name="FAKE_GRP_B"))
        self.assertEqual(reply, {"request_id": "req-g", "status": "busy"})
        self.messagebox.showerror.assert_not_called()
        self.messagebox.showwarning.assert_not_called()
        self.messagebox.showinfo.assert_not_called()
        self.assertEqual(self.gui.profile_combo.get(), P_A)
        self.assertEqual(self.gui._active_profile, P_A)
        self.assertFalse(self.gui._handoff_switching)
        self.assertIsNone(getattr(self.gui, "_script_groups_window", None))
        log = self.gui.results_text.get(self.log_mark, tg.app.tk.END)
        self.assertIn("Failed to load profile: RuntimeError", log)
        self.assertIn(f"สลับเป็น Profile '{P_B}' ไม่สำเร็จ", log)
        self.assertNotIn("FAKE_SECRET_DETAIL", log)
        self.assertNotIn("b.fake.invalid", log)
        self.assert_nothing_ran()
        # T105: fields filled before the error are replaced by P_A's saved values
        self.assertEqual(self.gui.db_user.get(), "fake_user")
        self.assertEqual(self.gui.db_host.get(), "fake.invalid")
        self.assertIn("Not Connected", self.gui.status_label.cget("text"))
        self.assertIn(f"คืนค่า Profile เดิม '{P_A}' แล้ว", log)

    def test_qa_switch_works_after_a_failed_one(self):
        with mock.patch.object(
            self.gui, "_reset_profile_session_state", side_effect=RuntimeError("x")
        ):
            self.assertEqual(
                self.send(self.request(profile_name=P_B, group_name="FAKE_GRP_B"))["status"], "busy"
            )
        reply = self.send(
            self.request(request_id="req-2", profile_name=P_B, group_name="FAKE_GRP_B")
        )
        self.assertEqual(reply, {"request_id": "req-2", "status": "ok"})
        self.assertEqual(self.gui.profile_combo.get(), P_B)
        self.assertEqual(self.gui._active_profile, P_B)
        self.assertEqual(self.selected_group(), "FAKE_GRP_B  (3)")
        self.messagebox.showerror.assert_not_called()
        self.assert_nothing_ran()

    def test_qa_user_pick_failure_after_handoff_failure_shows_box(self):
        """The handoff flag is reset: a later user pick (combobox event) gets the normal error box."""
        with mock.patch.object(
            self.gui, "_reset_profile_session_state", side_effect=RuntimeError("x")
        ):
            self.send(self.request(profile_name=P_B, group_name="FAKE_GRP_B"))
            self.messagebox.showerror.assert_not_called()
            self.gui.profile_combo.set(P_B)
            self.gui.on_profile_selected()
        self.messagebox.showerror.assert_called_once()

    def test_qa_same_profile_request_never_loads_profile(self):
        with mock.patch.object(
            self.gui, "_reset_profile_session_state", side_effect=RuntimeError("x")
        ):
            reply = self.send(self.request())
        self.assertEqual(reply["status"], "ok")
        self.load_profile_data.assert_not_called()
        self.messagebox.showerror.assert_not_called()


class T105RestoreQaTests(tg.GroupHandoffGuiTests):
    """T105 (follow-ups 14-Dec): restore of the previous Profile after a failed handoff switch."""

    def _fail_hosts(self, *hosts):
        """Raise inside load_profile_data when db_host gets one of `hosts` (fake values)."""
        real_insert = tg.app.ttk.Entry.insert

        def insert(entry, index, text):
            if text in hosts:
                raise RuntimeError("FAKE_SECRET_DETAIL")
            return real_insert(entry, index, text)

        return mock.patch.object(tg.app.ttk.Entry, "insert", autospec=True, side_effect=insert)

    def _log(self):
        return self.gui.results_text.get(self.log_mark, tg.app.tk.END)

    def _secret_profiles(self):
        self.gui.saved_profiles[P_A] = dict(
            tg.fake_profile(P_A), db_user="FAKE_USER_A", db_password="FAKE_PW_A"
        )
        self.gui.saved_profiles[P_B] = dict(
            tg.fake_profile(P_B),
            db_user="FAKE_USER_B",
            db_password="FAKE_PW_B",
            db_host="b.fake.invalid",
        )

    def test_qa_t105_restore_load_also_fails(self):
        # W3/W4: restore no longer reloads; when putting the snapshot back
        # fails, the Profile selection is cleared and a warning is logged
        self._secret_profiles()
        with self._fail_hosts("b.fake.invalid"), mock.patch.object(
            self.gui, "_handoff_restore_form", side_effect=RuntimeError("FAKE_SECRET_DETAIL")
        ):
            reply = self.send(self.request(profile_name=P_B, group_name="FAKE_GRP_B"))
        self.assertEqual(reply, {"request_id": "req-g", "status": "busy"})
        self.load_profile_data.assert_called_once_with(self.gui, P_B)
        self.assertEqual(self.gui.profile_combo.get(), "")
        self.assertEqual(self.gui._active_profile, "")
        self.assertFalse(self.gui._handoff_switching)
        self.assertIs(self.gui._profile_load_ok, False)
        self.messagebox.showerror.assert_not_called()
        log = self._log()
        self.assertIn("คืนค่า Profile เดิมไม่สำเร็จ (RuntimeError)", log)
        self.assertNotIn("↩ คืนค่า Profile เดิม", log)
        self.assertIn(f"สลับเป็น Profile '{P_B}' ไม่สำเร็จ", log)
        self.assertNotIn(f"สลับเป็น Profile '{P_B}' แล้ว", log)
        for secret in (
            "FAKE_SECRET_DETAIL",
            "FAKE_PW_A",
            "FAKE_PW_B",
            "FAKE_USER_A",
            "FAKE_USER_B",
            "b.fake.invalid",
        ):
            self.assertNotIn(secret, log)
        self.assertIsNone(getattr(self.gui, "_script_groups_window", None))
        self.assert_nothing_ran()
        # app still usable: the next handoff switch works
        reply = self.send(
            self.request(request_id="req-2", profile_name=P_B, group_name="FAKE_GRP_B")
        )
        self.assertEqual(reply["status"], "ok")
        self.assertEqual(self.gui._active_profile, P_B)

    def test_qa_t105_restore_log_has_no_credentials(self):
        self._secret_profiles()
        # the form (not the saved copy) is what gets restored
        for entry, value in (
            (self.gui.db_user, "FAKE_USER_A"),
            (self.gui.db_password, "FAKE_PW_A"),
        ):
            entry.delete(0, tg.app.tk.END)
            entry.insert(0, value)
        with self._fail_hosts("b.fake.invalid"):
            reply = self.send(self.request(profile_name=P_B, group_name="FAKE_GRP_B"))
        self.assertEqual(reply["status"], "busy")
        self.load_profile_data.assert_called_once_with(self.gui, P_B)
        self.assertEqual(self.gui.db_user.get(), "FAKE_USER_A")
        self.assertEqual(self.gui.db_password.get(), "FAKE_PW_A")
        log = self._log()
        self.assertIn(
            f"↩ คืนค่า Profile เดิม '{P_A}' แล้ว (Not Connected) — กด Connect ใหม่เอง", log
        )
        for secret in (
            "FAKE_SECRET_DETAIL",
            "FAKE_PW_A",
            "FAKE_PW_B",
            "FAKE_USER_A",
            "FAKE_USER_B",
            "b.fake.invalid",
        ):
            self.assertNotIn(secret, log)
        self.assertEqual(log.count("Failed to load profile: RuntimeError"), 1)

    def test_qa_t105_connected_failure_after_reset_reloads_and_never_reconnects(self):
        engine = self.connect_fake()
        self.gui.saved_profiles[P_B] = dict(tg.fake_profile(P_B), db_host="b.fake.invalid")
        with self._fail_hosts("b.fake.invalid"):
            reply = self.send(self.request(profile_name=P_B, group_name="FAKE_GRP_B"))
        self.assertEqual(reply["status"], "busy")
        self.assertIsNone(self.gui.engine)
        self.assertGreaterEqual(engine.disposed, 1)
        self.assertIn("Not Connected", self.gui.status_label.cget("text"))
        self.assertEqual(self.gui.db_host.get(), "fake.invalid")
        self.assertEqual(self.gui._active_profile, P_A)
        self.assertIn(f"คืนค่า Profile เดิม '{P_A}' แล้ว", self._log())
        self.spies["connect_database"].assert_not_called()
        self.messagebox.showerror.assert_not_called()

    def test_qa_t105_connected_failure_before_reset_never_disposes_later(self):
        engine = self.connect_fake()
        with mock.patch.object(
            self.gui, "_reset_profile_session_state", side_effect=RuntimeError("x")
        ):
            reply = self.send(self.request(profile_name=P_B, group_name="FAKE_GRP_B"))
        self.assertEqual(reply["status"], "busy")
        for _ in range(5):  # let pending after() callbacks run
            self.root.update()
        self.assertIs(self.gui.engine, engine)
        self.assertEqual(engine.disposed, 0)
        self.assertEqual(str(self.gui.execute_btn["state"]), "normal")
        self.assertIn("Connected", self.gui.status_label.cget("text"))
        self.assertNotIn("Not Connected", self.gui.status_label.cget("text"))
        self.load_profile_data.assert_called_once_with(self.gui, P_B)

    def test_qa_t105_previous_profile_empty(self):
        self.gui._active_profile = ""
        self.gui.profile_combo.set("")
        with mock.patch.object(
            self.gui, "_reset_profile_session_state", side_effect=RuntimeError("x")
        ):
            reply = self.send(self.request(profile_name=P_B, group_name="FAKE_GRP_B"))
        self.assertEqual(reply["status"], "busy")
        self.assertEqual(self.gui.profile_combo.get(), "")
        self.assertEqual(self.gui._active_profile, "")
        self.load_profile_data.assert_called_once_with(self.gui, P_B)
        self.assertNotIn("คืนค่า Profile เดิม", self._log())
        self.messagebox.showerror.assert_not_called()

    def test_qa_t105_previous_profile_attribute_missing(self):
        del self.gui._active_profile
        self.gui.profile_combo.set("")
        with self._fail_hosts("fake.invalid"):
            reply = self.send(self.request(profile_name=P_B, group_name="FAKE_GRP_B"))
        self.assertEqual(reply["status"], "busy")
        self.assertEqual(self.gui.profile_combo.get(), "")
        self.assertEqual(self.gui._active_profile, "")
        log = self._log()
        # the insert stub also breaks the snapshot restore ("fake.invalid"):
        # selection cleared + warning, never the "restored" line
        self.assertIn("คืนค่า Profile เดิมไม่สำเร็จ", log)
        self.assertNotIn("↩ คืนค่า Profile เดิม", log)
        self.messagebox.showerror.assert_not_called()

    def test_qa_t105_user_pick_failure_shows_box_and_no_restore(self):
        with mock.patch.object(
            self.gui, "_reset_profile_session_state", side_effect=RuntimeError("x")
        ):
            self.gui.profile_combo.set(P_B)
            self.gui.on_profile_selected()
        self.messagebox.showerror.assert_called_once()
        self.load_profile_data.assert_called_once_with(self.gui, P_B)
        self.assertIs(self.gui._profile_load_ok, False)
        self.assertNotIn("คืนค่า Profile เดิม", self._log())

    def test_qa_t105_success_flag_tracks_last_load(self):
        self.assertIs(self.gui.load_profile_data(P_B), True)
        self.assertIs(self.gui._profile_load_ok, True)
        with mock.patch.object(
            self.gui, "_reset_profile_session_state", side_effect=RuntimeError("x")
        ):
            self.assertIs(self.gui.load_profile_data(P_A), False)
        self.assertIs(self.gui._profile_load_ok, False)
        self.assertIs(self.gui.load_profile_data("FAKE_MISSING_PROFILE"), False)
        self.assertIs(self.gui._profile_load_ok, False)


# run only the QA tests here (the inherited ones run in test_handoff_group)
for _name in dir(tg.GroupHandoffGuiTests):
    if _name.startswith("test_") and not _name.startswith("test_qa_"):
        setattr(SwitchFailureQaTests, _name, None)
        setattr(T105RestoreQaTests, _name, None)

if __name__ == "__main__":
    unittest.main()
