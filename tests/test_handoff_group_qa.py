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
        self.gui.saved_profiles[P_B] = dict(tg.fake_profile(P_B), db_user="fake_user_b",
                                            db_host="b.fake.invalid")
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
        # known limitation (report only, no assertion): fields filled before the error stay from P_B
        sys.stderr.write(f"\n[QA note] after mid-way failure db_user={self.gui.db_user.get()!r} "
                         f"(P_A has 'fake_user'), status={self.gui.status_label.cget('text')!r}\n")

    def test_qa_switch_works_after_a_failed_one(self):
        with mock.patch.object(self.gui, "_reset_profile_session_state",
                               side_effect=RuntimeError("x")):
            self.assertEqual(self.send(self.request(profile_name=P_B,
                                                    group_name="FAKE_GRP_B"))["status"], "busy")
        reply = self.send(self.request(request_id="req-2", profile_name=P_B, group_name="FAKE_GRP_B"))
        self.assertEqual(reply, {"request_id": "req-2", "status": "ok"})
        self.assertEqual(self.gui.profile_combo.get(), P_B)
        self.assertEqual(self.gui._active_profile, P_B)
        self.assertEqual(self.selected_group(), "FAKE_GRP_B  (3)")
        self.messagebox.showerror.assert_not_called()
        self.assert_nothing_ran()

    def test_qa_user_pick_failure_after_handoff_failure_shows_box(self):
        """The handoff flag is reset: a later user pick (combobox event) gets the normal error box."""
        with mock.patch.object(self.gui, "_reset_profile_session_state",
                               side_effect=RuntimeError("x")):
            self.send(self.request(profile_name=P_B, group_name="FAKE_GRP_B"))
            self.messagebox.showerror.assert_not_called()
            self.gui.profile_combo.set(P_B)
            self.gui.on_profile_selected()
        self.messagebox.showerror.assert_called_once()

    def test_qa_same_profile_request_never_loads_profile(self):
        with mock.patch.object(self.gui, "_reset_profile_session_state",
                               side_effect=RuntimeError("x")):
            reply = self.send(self.request())
        self.assertEqual(reply["status"], "ok")
        self.load_profile_data.assert_not_called()
        self.messagebox.showerror.assert_not_called()


# run only the QA tests here (the inherited ones run in test_handoff_group)
for _name in dir(tg.GroupHandoffGuiTests):
    if _name.startswith("test_") and not _name.startswith("test_qa_"):
        setattr(SwitchFailureQaTests, _name, None)

if __name__ == "__main__":
    unittest.main()
