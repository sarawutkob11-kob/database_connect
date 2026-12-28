"""D4 characterization (AC-38, AC-39): what HandoffGlueMixin needs from its host and
how it behaves when the listener was never started.

No pipe is opened. Real Tk with a withdrawn root for the host checks.
The rest of the handoff is covered by the other test_handoff_* files.
"""

import ast
import os
import sys
import unittest
from unittest import mock

TESTS_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, TESTS_DIR)
sys.path.insert(0, os.path.dirname(TESTS_DIR))

import handoff_gui  # noqa: E402
import test_d1_main_window_characterization as d1  # noqa: E402  (module only: no re-run)
import test_d2_dialogs_characterization as d2  # noqa: E402
from handoff_protocol import HandoffRequest, HandoffStatus  # noqa: E402

Mixin = handoff_gui.HandoffGlueMixin

# State the mixin keeps on the host itself
STATE = {
    "_handoff_close_pending",
    "_handoff_commit",
    "_handoff_connection_closed",
    "_handoff_dispatcher",
    "_handoff_note",
    "_handoff_server",
    "_handoff_switching",
}
# Everything it takes from the host: the contract the Protocol must list
HOST = {
    "_active_profile",
    "_cancel_deferred_connection_reset",
    "_ensure_script_groups_loaded",
    "_excel_parameter_values",
    "_excel_parameterized_sql",
    "_excel_selected_values",
    "_handoff_usable_groups",
    "_is_busy",
    "_native_dialog_open",
    "_poll_root",
    "_profile_load_ok",
    "_reset_after_id",
    "_script_groups_select",
    "db_host",
    "db_name",
    "db_password",
    "db_port",
    "db_type",
    "db_user",
    "engine",
    "loaded_excel_data",
    "on_profile_selected",
    "profile_combo",
    "results_text",
    "root",
    "saved_profiles",
    "show_script_groups_dialog",
    "sql_context",
    "sql_template",
}


def names_on_self() -> set:
    """self.<name> and getattr/hasattr/setattr(self, "<name>") in handoff_gui.py."""
    with open(handoff_gui.__file__, encoding="utf-8") as handle:
        tree = ast.parse(handle.read())
    found = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Attribute):
            if isinstance(node.value, ast.Name) and node.value.id == "self":
                found.add(node.attr)
        elif (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id in ("getattr", "hasattr", "setattr")
            and isinstance(node.args[0], ast.Name)
            and node.args[0].id == "self"
        ):
            found.add(node.args[1].value)
    return found


class ContractTests(unittest.TestCase):
    """AC-38"""

    maxDiff = None

    def test_ac38_names_used_from_the_host(self):
        own = {name for name in vars(Mixin) if name not in STATE}  # STATE may get defaults
        self.assertEqual(sorted(names_on_self() - own - STATE), sorted(HOST))

    def test_ac38_the_program_provides_all_of_them(self):
        gui = d1.MainWindow(self).gui
        self.assertEqual([name for name in sorted(HOST) if not hasattr(gui, name)], [])

    @unittest.expectedFailure  # รอ D4: remove this line when D4 is tested
    def test_ac38_protocol_lists_the_same_names(self):
        protocols = [
            value
            for value in vars(handoff_gui).values()
            if getattr(value, "_is_protocol", False) and value.__module__ == handoff_gui.__name__
        ]
        self.assertTrue(protocols, "no typing.Protocol in handoff_gui.py")
        listed = set()
        for protocol in protocols:
            listed |= set(getattr(protocol, "__annotations__", {}))
            listed |= {
                name
                for name in vars(protocol)
                if not name.startswith(("__", "_abc_", "_is_")) or name in HOST
            }
        self.assertEqual(sorted(listed - STATE), sorted(HOST))


class BareHost(Mixin):
    """Nothing but the mixin: any use of the host is an AttributeError."""


class BeforeStartTests(unittest.TestCase):
    """AC-39: the listener was never started (other platform, start failed, tests)."""

    def test_ac39_stop_and_poll_do_nothing(self):
        host = BareHost()
        host.stop_handoff_listener()
        host.stop_handoff_listener()
        host._poll_handoff()  # no server: does not even look for the root window
        self.assertIsNone(host._handoff_server)

    def test_ac39_apply_is_allowed_without_a_waiting_worker(self):
        self.assertIs(BareHost()._handoff_may_apply(), True)

    @unittest.expectedFailure  # รอ D4: _handoff_dispatcher has no default today
    def test_ac39_drain_without_a_dispatcher(self):
        BareHost()._drain_handoff()


class BeforeStartWindowTests(d2.WindowCase):
    """AC-39 on the real window; nothing ever connects or runs."""

    def setUp(self):
        super().setUp()
        self.gui.script_groups = d2.script_groups()
        self.gui.profile_combo.set("P1")
        self.gui.on_profile_selected()
        self.gui.results_text.delete("1.0", "end")
        vars(self.gui).pop("_handoff_note", None)  # as if no request ever came
        # a withdrawn root must stay hidden and must not take the focus
        patcher = mock.patch.object(self.gui, "_raise_main_window")
        patcher.start()
        self.addCleanup(patcher.stop)

    def apply(self, profile: str, group: str, script: str) -> HandoffStatus:
        request = HandoffRequest(
            request_id="r-1", profile_name=profile, group_name=group, script_name=script
        )
        return self.gui._apply_handoff_request(request)

    def note(self):
        return getattr(self.gui, "_handoff_note", None)

    def test_ac39_select_in_the_same_profile(self):
        self.assertEqual(self.apply("P1", "Alpha", "a2"), HandoffStatus.OK)
        self.assertIsNone(self.note())
        groups, scripts = self.listboxes()
        self.assertEqual((groups.curselection(), scripts.curselection()), ((0,), (1,)))

    def test_ac39_unknown_script_changes_nothing(self):
        self.assertEqual(self.apply("P1", "Alpha", "zz"), HandoffStatus.NOT_FOUND)
        self.assertIsNone(self.note())
        self.assertEqual(self.dialogs(), [])

    def test_ac39_select_with_a_profile_switch(self):
        self.assertEqual(self.apply("P2", "Other", "o1"), HandoffStatus.OK)
        self.assertEqual(self.gui._active_profile, "P2")
        self.assertEqual(self.gui.db_host.get(), "h2")
        self.assertIn("สลับเป็น Profile 'P2' แล้ว", self.note())
        self.assertIsNone(self.gui.engine)

    def test_ac39_failed_switch_uses_the_plain_text(self):
        """No connection was closed and none is pending: the short message."""
        with mock.patch.object(self.gui, "on_profile_selected"):  # the switch has no effect
            self.assertEqual(self.apply("P2", "Other", "o1"), HandoffStatus.BUSY)
        self.assertEqual(self.note(), Mixin._HANDOFF_SWITCH_FAILED.format(profile="P2"))
        self.assertEqual(self.gui.profile_combo.get(), "P1")
        self.assertEqual(self.gui.db_host.get(), "h1")
        self.assertEqual(self.gui.sql_context.get("1.0", "end-1c"), "SELECT 1 FROM p1")


class CloseWithoutStartTests(unittest.TestCase):
    def test_ac39_window_can_be_closed(self):
        gui = d1.MainWindow(self).gui
        with mock.patch.object(gui.root, "destroy") as destroy:
            gui.on_closing()
        destroy.assert_called_once_with()


if __name__ == "__main__":
    unittest.main()
