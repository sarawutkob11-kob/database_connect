"""Round 23 T96: group-only handoff + Connector switches Profile (fake data only).

AC-G27 parse (script_name optional), AC-G28 resolve in the requested Profile,
AC-G29 apply group-only, AC-G29a Profile switch (real on_profile_selected ->
load_profile_data, no connect / run), AC-G29b request with a Script.

* Protocol tests: pure, no Tk.
* GUI tests: real (withdrawn) Tk root + real Script Groups window; APP_DIR is a
  temp dir, saved Profiles are fake and in memory only (db_profiles.json is
  never read), run/connect paths are spies, messagebox is a Mock.
"""

import copy
import gc
import json
import os
import sys
import tempfile
import threading
import time
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import database_connect_gui as app  # noqa: E402
import handoff_protocol as hp  # noqa: E402
import handoff_windows as hw  # noqa: E402
from handoff_protocol import HandoffRequest, HandoffStatus  # noqa: E402

S = HandoffStatus
P_A = "FAKE_PROFILE_A"
P_B = "FAKE_PROFILE_B"
P_UNKNOWN = "FAKE_PROFILE_UNKNOWN"
RUN_SCRIPT = "▶  Run Script"
GROUP_OK_TEXT = "เลือก Group ไว้ให้แล้ว"
SECRETS = ("FAKE_GRP", "FAKE_SCR", "FAKE_TBL", "SELECT", "DELETE", "fake_user", "fake.invalid")


def body(**over):
    data = {"version": 1, "request_id": "g-1", "profile_name": P_A, "group_name": "FAKE_GRP_1"}
    data.update(over)
    return data


def raw(data):
    return json.dumps(data).encode("utf-8")


def proto_groups():
    return [
        {
            "profile": P_A,
            "name": "FAKE_GRP_1",
            "scripts": [
                {"name": "FAKE_SCR_1", "query": "SELECT 1 FROM FAKE_TBL"},
                {"name": "FAKE_SCR_DUP", "query": "SELECT 2 FROM FAKE_TBL"},
                {"name": "FAKE_SCR_DUP", "query": "SELECT 3 FROM FAKE_TBL"},
            ],
        },
        {
            "profile": P_B,
            "name": "FAKE_GRP_1",
            "scripts": [{"name": "FAKE_SCR_B", "query": "SELECT 4 FROM FAKE_TBL"}],
        },
        {"profile": P_B, "name": "FAKE_GRP_ONLY_B", "scripts": []},
        {"profile": P_A, "name": "FAKE_GRP_DUP", "scripts": []},
        {"profile": P_A, "name": "FAKE_GRP_DUP", "scripts": []},
        {"profile": P_A, "name": "FAKE_GRP_NOSCRIPTS"},
    ]


# =========================================================== AC-G27 parse
class GroupOnlyParseTests(unittest.TestCase):

    def assert_invalid(self, payload, reason=None):
        with self.assertRaises(hp.HandoffInvalid) as ctx:
            hp.parse_handoff_request(payload)
        self.assertIs(ctx.exception.status, S.INVALID)
        if reason is not None:
            self.assertEqual(ctx.exception.reason, reason)

    def test_group_only_request_parsed(self):
        req = hp.parse_handoff_request(raw(body()))
        self.assertEqual(req, HandoffRequest("g-1", P_A, "FAKE_GRP_1", None))
        self.assertIsNone(req.script_name)

    def test_required_and_allowed_fields(self):
        self.assertEqual(
            hp.REQUIRED_FIELDS, {"version", "request_id", "profile_name", "group_name"}
        )
        self.assertEqual(hp.ALLOWED_FIELDS, hp.REQUIRED_FIELDS | {"script_name"})

    def test_with_script_still_parsed_like_round_22(self):
        req = hp.parse_handoff_request(raw(body(script_name="FAKE_SCR_1")))
        self.assertEqual(req.script_name, "FAKE_SCR_1")

    def test_script_name_null_empty_or_not_text_invalid(self):
        for value in (
            None,
            "",
            "   ",
            "\t",
            5,
            0,
            False,
            True,
            [],
            ["FAKE_SCR_1"],
            {"name": "FAKE_SCR_1"},
            "a" * 257,
            "x\x00y",
        ):
            with self.subTest(value=value):
                self.assert_invalid(raw(body(script_name=value)), "bad_name")

    def test_group_only_missing_other_fields_invalid(self):
        for field in ("version", "request_id", "profile_name", "group_name"):
            data = body()
            del data[field]
            with self.subTest(field=field):
                self.assert_invalid(raw(data), "missing_field")

    def test_group_only_forbidden_and_unknown_fields_invalid(self):
        for field in sorted(hp.FORBIDDEN_FIELDS):
            with self.subTest(field=field):
                self.assert_invalid(raw(body(**{field: True})), "forbidden_field")
        for field in ("script", "scripts", "Script_Name", "group", "profile", "x"):
            with self.subTest(field=field):
                self.assert_invalid(raw(body(**{field: "FAKE_SCR_1"})), "unknown_field")

    def test_group_only_bad_names_and_version_invalid(self):
        for field in ("profile_name", "group_name"):
            for value in (None, "", "  ", 3):
                with self.subTest(field=field, value=value):
                    self.assert_invalid(raw(body(**{field: value})), "bad_name")
        self.assert_invalid(raw(body(version=2)), "bad_version")
        self.assert_invalid(raw(body(request_id="bad id")), "bad_request_id")

    def test_dispatcher_answers_invalid_group_only_without_main_thread(self):
        dispatcher = hw.HandoffDispatcher()
        reply = json.loads(dispatcher.handle_message(raw(body(script_name=None))))
        self.assertEqual(reply, {"request_id": "g-1", "status": "invalid"})
        self.assertIsNone(dispatcher.next_request())


# ========================================================= AC-G28 resolve
class ResolveHandoffTargetTests(unittest.TestCase):

    def setUp(self):
        self.groups = proto_groups()
        self.snapshot = copy.deepcopy(self.groups)

    def tearDown(self):
        self.assertEqual(self.groups, self.snapshot, "groups must not be mutated")

    def resolve(self, profile=P_A, group="FAKE_GRP_1", script=None, current=P_A, known=(P_A, P_B)):
        return hp.resolve_handoff_target(self.groups, profile, group, script, known, current)

    def assert_error(self, exc_type, reason, **kw):
        with self.assertRaises(exc_type) as ctx:
            self.resolve(**kw)
        self.assertEqual(ctx.exception.reason, reason)
        return ctx.exception

    def test_group_only_same_profile(self):
        self.assertEqual(self.resolve(), hp.ResolvedTarget(P_A, "FAKE_GRP_1", None, False))

    def test_group_only_other_profile_sets_switch(self):
        self.assertEqual(
            self.resolve(profile=P_B), hp.ResolvedTarget(P_B, "FAKE_GRP_1", None, True)
        )
        self.assertEqual(
            self.resolve(profile=P_B, group="FAKE_GRP_ONLY_B"),
            hp.ResolvedTarget(P_B, "FAKE_GRP_ONLY_B", None, True),
        )

    def test_with_script_other_profile_sets_switch(self):
        self.assertEqual(
            self.resolve(profile=P_B, script="FAKE_SCR_B"),
            hp.ResolvedTarget(P_B, "FAKE_GRP_1", 0, True),
        )
        self.assertEqual(
            self.resolve(script="FAKE_SCR_1", current=P_B),
            hp.ResolvedTarget(P_A, "FAKE_GRP_1", 0, True),
        )

    def test_switch_profile_is_exact_comparison(self):
        for current in ("", "fake_profile_a", P_A + " ", P_B):
            with self.subTest(current=current):
                self.assertTrue(self.resolve(current=current).switch_profile)

    def test_unknown_profile_is_profile_mismatch(self):
        for kw in (
            {"profile": P_UNKNOWN},
            {"profile": P_UNKNOWN, "script": "FAKE_SCR_1"},
            {"profile": P_UNKNOWN, "current": P_UNKNOWN},
            {"known": ()},
            {"known": (P_B,)},
            {"profile": P_A.lower()},
            {"profile": P_UNKNOWN, "group": "FAKE_NOPE"},
        ):
            with self.subTest(kw=kw):
                err = self.assert_error(hp.HandoffProfileMismatch, "profile_unknown", **kw)
                self.assertIs(err.status, S.PROFILE_MISMATCH)

    def test_known_profiles_accepts_dict_keys_like_saved_profiles(self):
        saved = {P_A: {"db_type": "FAKE"}, P_B: {"db_type": "FAKE"}}
        self.assertTrue(self.resolve(profile=P_B, known=saved).switch_profile)
        self.assertTrue(self.resolve(profile=P_B, known=tuple(saved)).switch_profile)

    def test_group_searched_only_in_requested_profile(self):
        # FAKE_GRP_ONLY_B exists only in P_B: requesting it in P_A is not found,
        # even when the current Profile is P_B
        for current in (P_A, P_B):
            with self.subTest(current=current):
                self.assert_error(
                    hp.HandoffNotFound, "group_not_found", group="FAKE_GRP_ONLY_B", current=current
                )
        # script of the P_A group is not found in the P_B group of the same name
        self.assert_error(hp.HandoffNotFound, "script_not_found", profile=P_B, script="FAKE_SCR_1")

    def test_group_not_found_and_ambiguous(self):
        self.assert_error(hp.HandoffNotFound, "group_not_found", group="FAKE_NOPE")
        self.assert_error(hp.HandoffNotFound, "group_not_found", group="fake_grp_1")
        self.assert_error(hp.HandoffAmbiguous, "group_ambiguous", group="FAKE_GRP_DUP")
        self.assert_error(
            hp.HandoffAmbiguous, "group_ambiguous", group="FAKE_GRP_DUP", script="FAKE_SCR_1"
        )

    def test_script_not_found_and_ambiguous(self):
        self.assert_error(hp.HandoffNotFound, "script_not_found", script="FAKE_NOPE")
        self.assert_error(hp.HandoffAmbiguous, "script_ambiguous", script="FAKE_SCR_DUP")
        self.assert_error(
            hp.HandoffNotFound, "script_not_found", group="FAKE_GRP_NOSCRIPTS", script="FAKE_SCR_1"
        )

    def test_group_only_ignores_duplicate_or_missing_scripts(self):
        # duplicate scripts inside the group do not matter when no script is asked
        self.assertIsNone(self.resolve().script_index)
        self.assertEqual(
            self.resolve(group="FAKE_GRP_NOSCRIPTS"),
            hp.ResolvedTarget(P_A, "FAKE_GRP_NOSCRIPTS", None, False),
        )

    def test_invalid_names_checked_first(self):
        for kw in (
            {"profile": ""},
            {"group": " "},
            {"script": ""},
            {"script": 7},
            {"current": None},
            {"current": 1},
            {"profile": None},
            {"profile": "", "known": ("",)},
        ):
            with self.subTest(kw=kw):
                self.assert_error(hp.HandoffInvalid, "bad_name", **kw)

    def test_groups_not_a_list_is_not_found(self):
        for value in (None, {"FAKE_GRP_1": {}}, "FAKE_GRP_1"):
            with self.subTest(value=type(value).__name__):
                with self.assertRaises(hp.HandoffNotFound):
                    hp.resolve_handoff_target(value, P_A, "FAKE_GRP_1", None, (P_A,), P_A)

    def test_errors_never_echo_names(self):
        mark = "ZZMARKZZ"
        for kw in ({"profile": mark}, {"group": mark}, {"script": mark}, {"group": mark + "\x00"}):
            with self.subTest(kw=kw):
                with self.assertRaises(hp.HandoffError) as ctx:
                    self.resolve(**kw)
                for text in (ctx.exception.reason, str(ctx.exception), repr(ctx.exception)):
                    self.assertNotIn(mark, text)

    def test_target_frozen(self):
        target = self.resolve()
        with self.assertRaises(Exception):
            target.switch_profile = False  # type: ignore[misc]

    def test_old_api_removed(self):
        self.assertFalse(hasattr(hp, "resolve_script_target"))
        self.assertFalse(hasattr(hp, "ResolvedScriptTarget"))

    def test_parse_then_resolve_group_only(self):
        req = hp.parse_handoff_request(raw(body(profile_name=P_B)))
        target = hp.resolve_handoff_target(
            self.groups, req.profile_name, req.group_name, req.script_name, (P_A, P_B), P_A
        )
        self.assertEqual(target, hp.ResolvedTarget(P_B, "FAKE_GRP_1", None, True))


# ===================================================== GUI (AC-G29, G29a, G29b)
def gui_groups():
    return [
        {
            "name": "FAKE_GRP_FIRST",
            "profile": P_A,
            "scripts": [{"name": "FAKE_SCR_A0", "query": "SELECT 'a0' FROM FAKE_TBL"}],
        },
        {
            "name": "FAKE_GRP_1",
            "profile": P_A,
            "scripts": [
                {"name": "FAKE_SCR_1", "query": "SELECT 'one' FROM FAKE_TBL"},
                {"name": "FAKE_SCR_2", "query": "DELETE FROM FAKE_TBL"},
            ],
        },
        {"name": "FAKE_GRP_EMPTY", "profile": P_A, "scripts": []},
        {
            "name": "FAKE_GRP_B0",
            "profile": P_B,
            "scripts": [{"name": "FAKE_SCR_B0", "query": "SELECT 'b0' FROM FAKE_TBL"}],
        },
        {
            "name": "FAKE_GRP_B",
            "profile": P_B,
            "scripts": [
                {"name": "FAKE_SCR_B1", "query": "SELECT 'b1' FROM FAKE_TBL"},
                {"name": "FAKE_SCR_B2", "query": "SELECT 'b2' FROM FAKE_TBL"},
                {"name": "FAKE_SCR_B3", "query": "SELECT 'b3' FROM FAKE_TBL"},
            ],
        },
    ]


def fake_profile(name):
    return {
        "db_type": "MySQL",
        "db_user": "fake_user",
        "db_password": "",
        "db_host": "fake.invalid",
        "db_port": "1",
        "db_name": f"{name}_DB",
    }


class _FakeEngine:
    def __init__(self):
        self.disposed = 0

    def dispose(self):
        self.disposed += 1


class GroupHandoffGuiTests(unittest.TestCase):
    """Real Tk window; on_profile_selected / load_profile_data run for real."""

    EXEC_SPIES = (
        "run_job",
        "run_selected_job",
        "execute_query",
        "_start_stoppable_run",
        "connect_database",
    )

    def setUp(self):
        gc.collect()
        try:
            self.root = app.tk.Tk()
        except app.tk.TclError as error:  # pragma: no cover - no display
            self.skipTest(f"Tk not available: {error}")
        self.addCleanup(self._destroy_root)
        self.root.withdraw()
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = tmp.name
        self.messagebox = mock.Mock()
        for target, attr, value in (
            (app, "APP_DIR", tmp.name),
            (app, "messagebox", self.messagebox),
        ):
            patcher = mock.patch.object(target, attr, value)
            patcher.start()
            self.addCleanup(patcher.stop)
        with open(os.path.join(tmp.name, "script_groups.json"), "w", encoding="utf-8") as handle:
            json.dump({"version": 1, "groups": gui_groups()}, handle)

        self.spies = {}
        for name in self.EXEC_SPIES:
            patcher = mock.patch.object(app.DatabaseConnectorGUI, name, autospec=True)
            self.spies[name] = patcher.start()
            self.addCleanup(patcher.stop)
        self.run_group_script = mock.patch.object(
            app.DatabaseConnectorGUI,
            "run_group_script",
            autospec=True,
            side_effect=app.DatabaseConnectorGUI.run_group_script,
        ).start()
        # call-through spies: the real Profile switch steps run
        self.on_profile_selected = mock.patch.object(
            app.DatabaseConnectorGUI,
            "on_profile_selected",
            autospec=True,
            side_effect=app.DatabaseConnectorGUI.on_profile_selected,
        ).start()
        self.load_profile_data = mock.patch.object(
            app.DatabaseConnectorGUI,
            "load_profile_data",
            autospec=True,
            side_effect=app.DatabaseConnectorGUI.load_profile_data,
        ).start()
        self.addCleanup(mock.patch.stopall)

        self.gui = app.DatabaseConnectorGUI(self.root)
        self.root.update_idletasks()
        # fake Profiles in memory only (never written: no save is triggered)
        self.gui.saved_profiles = {P_A: fake_profile(P_A), P_B: fake_profile(P_B)}
        self.gui.profile_combo["values"] = [P_A, P_B]
        self.gui.profile_combo.set(P_A)
        self.gui.load_profile_data(P_A)
        self.load_profile_data.reset_mock()
        self.on_profile_selected.reset_mock()
        self.gui._handoff_dispatcher = hw.HandoffDispatcher()
        self.log_mark = self.gui.results_text.index("end-1c")

    def _destroy_root(self):
        try:
            for timer in self.root.tk.splitlist(self.root.tk.call("after", "info")):
                # raw Tcl cancel: some timers carry a list script (tuple)
                self.root.tk.call("after", "cancel", timer)
            self.root.destroy()
        except app.tk.TclError:
            pass
        if getattr(app.tk, "_default_root", None) is self.root:
            app.tk._default_root = None

    # ---- helpers ---------------------------------------------------------
    def send(self, data):
        gc.collect()
        replies = []
        worker = threading.Thread(
            target=lambda: replies.append(self.gui._handoff_dispatcher.handle_message(data)),
            daemon=True,
        )
        worker.start()
        deadline = time.monotonic() + 5
        while not replies and time.monotonic() < deadline:
            self.gui._drain_handoff()
            self.root.update()
            time.sleep(0.01)
        worker.join(1)
        self.gui._drain_handoff()
        return json.loads(replies[0].decode("ascii"))

    def request(self, **over):
        data = {
            "version": 1,
            "request_id": "req-g",
            "profile_name": P_A,
            "group_name": "FAKE_GRP_1",
        }
        data.update(over)
        return raw(data)

    def _walk(self, widget):
        for child in widget.winfo_children():
            yield child
            yield from self._walk(child)

    def widgets(self):
        dialog = self.gui._script_groups_window
        boxes = [w for w in self._walk(dialog) if isinstance(w, app.tk.Listbox)]
        scripts_box = next(w for w in boxes if int(w.cget("height")) == 9)
        groups_box = next(w for w in boxes if w is not scripts_box)
        run_script = next(
            w
            for w in self._walk(dialog)
            if isinstance(w, app.ttk.Button) and w.cget("text") == RUN_SCRIPT
        )
        return groups_box, scripts_box, run_script

    def selected_group(self):
        groups_box, _, _ = self.widgets()
        sel = groups_box.curselection()
        return groups_box.get(sel[0]) if sel else None

    def script_items(self):
        _, scripts_box, _ = self.widgets()
        return list(scripts_box.get(0, app.tk.END))

    def script_selection(self):
        _, scripts_box, _ = self.widgets()
        return scripts_box.curselection()

    def handoff_lines(self):
        text = self.gui.results_text.get(self.log_mark, app.tk.END)
        return [line for line in text.splitlines() if "handoff" in line]

    def assert_nothing_ran(self):
        for name, spy in self.spies.items():
            self.assertFalse(spy.called, f"{name} called by handoff")
        self.run_group_script.assert_not_called()
        self.assertFalse(getattr(self.gui, "_running_job_ids", None))

    def connect_fake(self):
        """Simulate an open connection of the current Profile (no database)."""
        engine = _FakeEngine()
        self.gui.engine = engine
        self.gui.execute_btn.config(state="normal")
        self.gui.inspect_btn.config(state="normal")
        self.gui.status_label.config(text="✅ Connected", foreground="#27ae60")
        return engine

    # ---- AC-G29 group-only, same Profile ----------------------------------
    def test_group_only_selects_group_and_no_script(self):
        reply = self.send(self.request())
        self.assertEqual(reply, {"request_id": "req-g", "status": "ok"})
        self.assertEqual(self.selected_group(), "FAKE_GRP_1  (2)")
        self.assertEqual(self.script_items(), ["1. FAKE_SCR_1", "2. FAKE_SCR_2"])
        self.assertEqual(self.script_selection(), ())
        _, _, run_script = self.widgets()
        self.assertIn("disabled", run_script.state())  # nothing selected to run
        self.assert_nothing_ran()
        self.load_profile_data.assert_not_called()
        self.on_profile_selected.assert_not_called()
        self.assertEqual(self.gui.profile_combo.get(), P_A)

    def test_group_only_clears_previous_script_selection(self):
        self.assertEqual(self.send(self.request(script_name="FAKE_SCR_2"))["status"], "ok")
        self.assertEqual(self.script_selection(), (1,))
        first = self.gui._script_groups_window
        self.assertEqual(self.send(self.request(request_id="req-g2"))["status"], "ok")
        self.assertIs(self.gui._script_groups_window, first)
        self.assertEqual(self.selected_group(), "FAKE_GRP_1  (2)")
        self.assertEqual(self.script_selection(), ())
        self.assert_nothing_ran()

    def test_group_only_group_without_scripts(self):
        reply = self.send(self.request(group_name="FAKE_GRP_EMPTY"))
        self.assertEqual(reply["status"], "ok")
        self.assertEqual(self.selected_group(), "FAKE_GRP_EMPTY  (0)")
        self.assertEqual(self.script_items(), [])
        self.assert_nothing_ran()

    def test_group_only_keeps_existing_connection(self):
        engine = self.connect_fake()
        self.assertEqual(self.send(self.request())["status"], "ok")
        self.assertIs(self.gui.engine, engine)
        self.assertEqual(engine.disposed, 0)
        self.assertIn("Connected", self.gui.status_label.cget("text"))
        self.assertNotIn("Not Connected", self.gui.status_label.cget("text"))
        self.load_profile_data.assert_not_called()

    def test_group_only_log_line(self):
        self.send(self.request())
        lines = self.handoff_lines()
        self.assertEqual(len(lines), 1)
        line = lines[0]
        self.assertIn("[req-g] ok:", line)
        self.assertIn(GROUP_OK_TEXT, line)
        self.assertIn("Run Group", line)
        self.assertNotIn("สลับเป็น Profile", line)
        for secret in SECRETS + (P_A, P_B):
            self.assertNotIn(secret, line)

    def test_group_only_busy_does_not_change_anything(self):
        self.assertEqual(self.send(self.request(script_name="FAKE_SCR_2"))["status"], "ok")
        self.gui._running_job_ids = {1}
        reply = self.send(self.request(request_id="req-busy"))
        self.assertEqual(reply, {"request_id": "req-busy", "status": "busy"})
        self.assertEqual(self.script_selection(), (1,))
        self.gui._running_job_ids = set()
        self.assertIsNone(self.gui._handoff_dispatcher.next_request())

    def test_group_only_not_found_and_ambiguous(self):
        self.assertEqual(self.send(self.request(group_name="FAKE_NOPE"))["status"], "not_found")
        self.gui.script_groups.append({"name": "FAKE_GRP_1", "profile": P_A, "scripts": []})
        self.assertEqual(self.send(self.request(request_id="req-amb"))["status"], "ambiguous")
        self.assertIsNone(getattr(self.gui, "_script_groups_window", None))
        self.assert_nothing_ran()

    # ---- AC-G29a switch Profile -------------------------------------------
    def test_switch_profile_group_only(self):
        engine = self.connect_fake()
        reply = self.send(self.request(profile_name=P_B, group_name="FAKE_GRP_B"))
        self.assertEqual(reply, {"request_id": "req-g", "status": "ok"})
        # same steps as a user pick, with the requested Profile
        self.on_profile_selected.assert_called_once()
        self.load_profile_data.assert_called_once_with(self.gui, P_B)
        self.assertEqual(self.gui.profile_combo.get(), P_B)
        self.assertEqual(self.gui._active_profile, P_B)
        # old connection closed, Not Connected, nothing connected / run
        self.assertIsNone(self.gui.engine)
        self.assertEqual(engine.disposed, 1)
        self.assertIn("Not Connected", self.gui.status_label.cget("text"))
        self.messagebox.showerror.assert_not_called()
        self.assert_nothing_ran()
        # then the Group of the new Profile is selected, no Script
        self.assertEqual(self.selected_group(), "FAKE_GRP_B  (3)")
        self.assertEqual(
            self.script_items(), ["1. FAKE_SCR_B1", "2. FAKE_SCR_B2", "3. FAKE_SCR_B3"]
        )
        self.assertEqual(self.script_selection(), ())

    def test_switch_profile_log_names_profile_and_connect(self):
        self.send(self.request(profile_name=P_B, group_name="FAKE_GRP_B"))
        lines = self.handoff_lines()
        self.assertEqual(len(lines), 1)
        line = lines[0]
        self.assertIn("[req-g] ok:", line)
        self.assertIn(GROUP_OK_TEXT, line)
        self.assertIn(f"สลับเป็น Profile '{P_B}'", line)
        self.assertIn("Not Connected", line)
        self.assertIn("Connect", line)
        for secret in SECRETS + (P_A,):
            self.assertNotIn(secret, line)

    def test_switch_profile_with_script(self):  # AC-G29b + AC-G29a
        reply = self.send(
            self.request(profile_name=P_B, group_name="FAKE_GRP_B", script_name="FAKE_SCR_B3")
        )
        self.assertEqual(reply["status"], "ok")
        self.load_profile_data.assert_called_once_with(self.gui, P_B)
        self.assertEqual(self.gui.profile_combo.get(), P_B)
        self.assertEqual(self.selected_group(), "FAKE_GRP_B  (3)")
        self.assertEqual(self.script_selection(), (2,))
        self.assert_nothing_ran()
        line = self.handoff_lines()[0]
        self.assertIn("เลือก Script ไว้ให้แล้ว", line)
        self.assertIn(f"สลับเป็น Profile '{P_B}'", line)
        self.assertNotIn("FAKE_SCR", line)

    def test_script_same_profile_like_round_22(self):  # AC-G29b
        engine = self.connect_fake()
        reply = self.send(self.request(script_name="FAKE_SCR_2"))
        self.assertEqual(reply["status"], "ok")
        self.assertEqual(self.selected_group(), "FAKE_GRP_1  (2)")
        self.assertEqual(self.script_selection(), (1,))
        self.load_profile_data.assert_not_called()
        self.assertIs(self.gui.engine, engine)
        line = self.handoff_lines()[0]
        self.assertIn("เลือก Script ไว้ให้แล้ว", line)
        self.assertNotIn("สลับเป็น Profile", line)

    def test_switch_then_user_runs_only_after_connect(self):
        """After a switch the user must Connect: Run Script stays guarded."""
        self.send(
            self.request(profile_name=P_B, group_name="FAKE_GRP_B", script_name="FAKE_SCR_B1")
        )
        self.assertIsNone(self.gui.engine)
        self.assert_nothing_ran()
        # user connects (fake) and presses Run Script: only that script runs
        self.gui.engine = object()
        _, _, run_script = self.widgets()
        run_script.invoke()
        self.root.update()
        self.spies["run_job"].assert_called_once()
        job = self.spies["run_job"].call_args.args[1]
        self.assertEqual((job["name"], job["profile"]), ("FAKE_SCR_B1", P_B))

    def test_switch_back_and_forth(self):
        self.assertEqual(
            self.send(self.request(profile_name=P_B, group_name="FAKE_GRP_B"))["status"], "ok"
        )
        self.assertEqual(
            self.send(self.request(request_id="req-back", group_name="FAKE_GRP_1"))["status"], "ok"
        )
        self.assertEqual([c.args[1] for c in self.load_profile_data.call_args_list], [P_B, P_A])
        self.assertEqual(self.gui.profile_combo.get(), P_A)
        self.assertEqual(self.selected_group(), "FAKE_GRP_1  (2)")
        self.assertEqual(self.script_selection(), ())

    def test_busy_does_not_switch_profile(self):
        engine = self.connect_fake()
        self.gui._running_job_ids = {1}
        reply = self.send(self.request(profile_name=P_B, group_name="FAKE_GRP_B"))
        self.gui._running_job_ids = set()
        self.assertEqual(reply["status"], "busy")
        self.on_profile_selected.assert_not_called()
        self.load_profile_data.assert_not_called()
        self.assertEqual(self.gui.profile_combo.get(), P_A)
        self.assertIs(self.gui.engine, engine)
        self.assertIsNone(getattr(self.gui, "_script_groups_window", None))

    def test_modal_grab_does_not_switch_profile(self):
        seen = {}

        def probe():
            req = HandoffRequest("req-grab", P_B, "FAKE_GRP_B", None)
            seen["status"] = self.gui._apply_handoff_request(req)
            for widget in self.root.winfo_children():
                if isinstance(widget, app.tk.Toplevel) and widget.title() == "Confirm":
                    widget.destroy()

        self.root.after(150, probe)
        app.ui_dialog(
            self.root,
            "Confirm",
            "h",
            "s",
            buttons=(("No", False, "secondary"), ("Yes", True, "danger")),
            cancel_value=False,
            focus_value=False,
            message="m",
        )
        self.assertIs(seen["status"], S.BUSY)
        self.load_profile_data.assert_not_called()
        self.assertEqual(self.gui.profile_combo.get(), P_A)

    def test_commit_refused_does_not_switch_profile(self):
        self.gui._handoff_commit = lambda: False
        req = HandoffRequest("req-late", P_B, "FAKE_GRP_B", None)
        self.assertIs(self.gui._apply_handoff_request(req), S.BUSY)
        self.gui._handoff_commit = None
        self.load_profile_data.assert_not_called()
        self.assertEqual(self.gui.profile_combo.get(), P_A)

    def test_unresolved_request_does_not_switch_profile(self):
        engine = self.connect_fake()
        cases = (
            (self.request(profile_name=P_UNKNOWN, group_name="FAKE_GRP_B"), "profile_mismatch"),
            (self.request(profile_name=P_B, group_name="FAKE_NOPE"), "not_found"),
            (self.request(profile_name=P_B, group_name="FAKE_GRP_1"), "not_found"),
            (
                self.request(profile_name=P_B, group_name="FAKE_GRP_B", script_name="FAKE_NOPE"),
                "not_found",
            ),
            (
                self.request(profile_name=P_B, group_name="FAKE_GRP_B", script_name="FAKE_SCR_1"),
                "not_found",
            ),
        )
        for data, expected in cases:
            with self.subTest(expected=expected, data=data):
                self.assertEqual(self.send(data)["status"], expected)
                self.on_profile_selected.assert_not_called()
                self.load_profile_data.assert_not_called()
                self.assertEqual(self.gui.profile_combo.get(), P_A)
                self.assertIs(self.gui.engine, engine)
        self.assertIsNone(getattr(self.gui, "_script_groups_window", None))
        self.assert_nothing_ran()

    def test_profile_mismatch_log_message(self):
        self.send(self.request(request_id="req-pm", profile_name=P_UNKNOWN))
        line = self.handoff_lines()[0]
        self.assertIn("[req-pm] profile_mismatch:", line)
        self.assertIn("Profile ของ Group ไม่มีใน Connector", line)
        self.assertNotIn(P_UNKNOWN, line)

    def test_switch_failure_reports_not_found_and_selects_nothing(self):
        # (name kept from Round 23) load_profile_data does not take effect:
        # switch failed -> 'busy' (not 'not_found'), own log text, Script
        # Groups not opened, picker back on the loaded Profile
        self.load_profile_data.side_effect = lambda gui, name: None
        reply = self.send(self.request(profile_name=P_B, group_name="FAKE_GRP_B"))
        self.assertEqual(reply, {"request_id": "req-g", "status": "busy"})
        self.assertIsNone(getattr(self.gui, "_script_groups_window", None))
        self.assertEqual(self.gui.profile_combo.get(), P_A)
        self.assertEqual(self.gui._active_profile, P_A)
        line = self.handoff_lines()[0]
        self.assertIn("[req-g] busy:", line)
        self.assertIn(f"สลับเป็น Profile '{P_B}' ไม่สำเร็จ", line)
        self.assertNotIn("not found", line.lower())
        self.assertNotIn("ไม่พบ", line)
        self.assert_nothing_ran()

    def test_switch_failure_restores_combo_without_messagebox(self):
        # load_profile_data raises inside (real except path): no native box
        # during the handoff apply; error type logged; picker restored
        with mock.patch.object(
            self.gui, "_reset_profile_session_state", side_effect=RuntimeError("FAKE_SECRET_DETAIL")
        ):
            reply = self.send(self.request(profile_name=P_B, group_name="FAKE_GRP_B"))
        self.assertEqual(reply["status"], "busy")
        # W3/W4: restore puts back the pre-switch form snapshot; no reload from disk
        self.load_profile_data.assert_called_once_with(self.gui, P_B)
        self.messagebox.showerror.assert_not_called()
        self.assertEqual(self.gui.profile_combo.get(), P_A)
        self.assertEqual(self.gui._active_profile, P_A)
        self.assertFalse(getattr(self.gui, "_handoff_switching", False))
        log = self.gui.results_text.get(self.log_mark, app.tk.END)
        self.assertIn("Failed to load profile: RuntimeError", log)
        self.assertNotIn("FAKE_SECRET_DETAIL", log)
        self.assertIsNone(getattr(self.gui, "_script_groups_window", None))
        self.assert_nothing_ran()

    # ---- T105: failed switch restores the previous Profile ------------------
    def _fail_inserts_of(self, value):
        """Raise inside load_profile_data when a field gets `value` (fake)."""
        real_insert = app.ttk.Entry.insert

        def insert(entry, index, text):
            if text == value:
                raise RuntimeError("FAKE_SECRET_DETAIL")
            return real_insert(entry, index, text)

        return mock.patch.object(app.ttk.Entry, "insert", autospec=True, side_effect=insert)

    def test_t105_midway_failure_reloads_previous_profile_fields(self):
        self.gui.saved_profiles[P_B] = dict(
            fake_profile(P_B), db_user="fake_user_b", db_host="b.fake.invalid"
        )
        with self._fail_inserts_of("b.fake.invalid"):
            reply = self.send(self.request(profile_name=P_B, group_name="FAKE_GRP_B"))
        self.assertEqual(reply, {"request_id": "req-g", "status": "busy"})
        self.assertEqual(self.gui.db_user.get(), "fake_user")
        self.assertEqual(self.gui.db_host.get(), "fake.invalid")
        self.assertEqual(self.gui.db_name.get(), f"{P_A}_DB")
        self.assertEqual(self.gui.profile_combo.get(), P_A)
        self.assertEqual(self.gui._active_profile, P_A)
        self.assertIsNone(self.gui.engine)
        self.assertIn("Not Connected", self.gui.status_label.cget("text"))
        log = self.gui.results_text.get(self.log_mark, app.tk.END)
        self.assertIn(f"คืนค่า Profile เดิม '{P_A}' แล้ว (Not Connected)", log)
        self.assertIn("กด Connect", log)
        self.messagebox.showerror.assert_not_called()
        self.assert_nothing_ran()

    def test_t105_failure_after_active_profile_set_is_not_reported_switched(self):
        # load_profile_data fails after _active_profile = P_B (update_jobs_list):
        # load returns False -> busy + restore, never "สลับเป็น ... แล้ว"
        real = app.DatabaseConnectorGUI.update_jobs_list
        calls = {"n": 0}

        def flaky(gui):
            calls["n"] += 1
            if calls["n"] == 1:
                raise RuntimeError("FAKE_SECRET_DETAIL")
            return real(gui)

        with mock.patch.object(
            app.DatabaseConnectorGUI, "update_jobs_list", autospec=True, side_effect=flaky
        ):
            reply = self.send(self.request(profile_name=P_B, group_name="FAKE_GRP_B"))
        self.assertEqual(reply["status"], "busy")
        self.assertEqual(self.gui.profile_combo.get(), P_A)
        self.assertEqual(self.gui._active_profile, P_A)
        self.assertEqual(self.gui.db_name.get(), f"{P_A}_DB")
        log = self.gui.results_text.get(self.log_mark, app.tk.END)
        self.assertNotIn(f"สลับเป็น Profile '{P_B}' แล้ว", log)
        self.assertIn(f"สลับเป็น Profile '{P_B}' ไม่สำเร็จ", log)
        self.assertIn(f"คืนค่า Profile เดิม '{P_A}'", log)
        self.assertNotIn("FAKE_SECRET_DETAIL", log)
        self.assertIsNone(getattr(self.gui, "_script_groups_window", None))

    def test_t105_failure_before_reset_keeps_open_connection(self):
        # nothing touched yet (connection still open) -> picker only, no reload
        engine = self.connect_fake()
        with mock.patch.object(
            self.gui, "_reset_profile_session_state", side_effect=RuntimeError("x")
        ):
            reply = self.send(self.request(profile_name=P_B, group_name="FAKE_GRP_B"))
        self.assertEqual(reply["status"], "busy")
        self.load_profile_data.assert_called_once_with(self.gui, P_B)
        self.assertIs(self.gui.engine, engine)
        self.assertEqual(engine.disposed, 0)
        self.assertEqual(self.gui.profile_combo.get(), P_A)
        self.assertEqual(self.gui._active_profile, P_A)
        self.assertEqual(self.gui.db_name.get(), f"{P_A}_DB")
        log = self.gui.results_text.get(self.log_mark, app.tk.END)
        self.assertNotIn("คืนค่า Profile เดิม", log)
        self.messagebox.showerror.assert_not_called()

    def test_t105_load_profile_data_returns_success_flag(self):
        self.assertIs(self.gui.load_profile_data(P_B), True)
        with mock.patch.object(
            self.gui, "_reset_profile_session_state", side_effect=RuntimeError("x")
        ):
            self.assertIs(self.gui.load_profile_data(P_A), False)

    def test_user_profile_load_error_still_shows_messagebox(self):
        # outside a handoff the user pick keeps its error box
        with mock.patch.object(
            self.gui, "_reset_profile_session_state", side_effect=RuntimeError("x")
        ):
            self.gui.load_profile_data(P_B)
        self.messagebox.showerror.assert_called_once()

    def test_open_window_follows_switched_profile(self):
        self.assertEqual(self.send(self.request())["status"], "ok")
        window = self.gui._script_groups_window
        self.assertEqual(
            self.send(self.request(request_id="req-sw", profile_name=P_B, group_name="FAKE_GRP_B"))[
                "status"
            ],
            "ok",
        )
        self.assertIs(self.gui._script_groups_window, window)
        groups_box, _, _ = self.widgets()
        self.assertEqual(
            list(groups_box.get(0, app.tk.END)), ["FAKE_GRP_B0  (1)", "FAKE_GRP_B  (3)"]
        )
        self.assertEqual(self.selected_group(), "FAKE_GRP_B  (3)")
        self.assertEqual(self.script_selection(), ())

    def test_handoff_never_writes_profiles_or_groups_files(self):
        before = sorted(os.listdir(self.tmp))
        groups_path = os.path.join(self.tmp, "script_groups.json")
        with open(groups_path, "rb") as handle:
            groups_bytes = handle.read()
        self.send(self.request(profile_name=P_B, group_name="FAKE_GRP_B"))
        self.send(self.request(request_id="req-2", script_name="FAKE_SCR_1"))
        with open(groups_path, "rb") as handle:
            self.assertEqual(handle.read(), groups_bytes)
        self.assertNotIn("db_profiles.json", set(os.listdir(self.tmp)) - set(before))


if __name__ == "__main__":
    unittest.main()
