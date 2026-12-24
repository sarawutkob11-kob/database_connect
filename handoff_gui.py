"""GUI side of the Planning Progress handoff (select only, never run).

Mixed into DatabaseConnectorGUI. Never import database_connect_gui here: the
app runs as __main__, so an import would load a second copy of the module.
"""

import logging
import tkinter as tk
from typing import Optional

import handoff_windows
from handoff_protocol import HandoffError, HandoffRequest, HandoffStatus, resolve_handoff_target


class HandoffGlueMixin:
    """Handoff poll/apply/log, all on the Tk main thread.

    The host class must provide _native_dialog_open() and
    _handoff_usable_groups(); there is deliberately no default here.
    """

    # ==================================================================
    # Planning Progress handoff (Round 20 T3/T4, Round 23): preselect a Group
    # or a Script only. The pipe worker never touches Tk; this main-thread
    # poll takes each request, resolves it in the requested Profile (switching
    # Profile like a user pick when needed) and selects it in Script Groups.
    # Nothing here runs SQL or connects. Logs: request_id + status.
    # ==================================================================
    HANDOFF_POLL_MS = 100

    _HANDOFF_MESSAGES = {
        HandoffStatus.OK: "เลือก Script ไว้ให้แล้ว — ตรวจ SQL แล้วกด ▶ Run Script เอง",
        HandoffStatus.NOT_FOUND: "ไม่พบ Group/Script ที่ขอใน Profile ที่ขอ — ไม่ได้เปลี่ยนการเลือก",
        HandoffStatus.AMBIGUOUS: "พบ Group/Script ชื่อซ้ำ ระบุไม่ได้ว่าตัวไหน — ไม่ได้เปลี่ยนการเลือก",
        HandoffStatus.PROFILE_MISMATCH: "Profile ของ Group ไม่มีใน Connector — ไม่ได้เปลี่ยนการเลือก",
        HandoffStatus.INVALID: "คำขอไม่ถูกต้อง — ไม่ได้เปลี่ยนการเลือก",
        HandoffStatus.BUSY: "Connector ไม่ว่าง (มีงานรันหรือหน้าต่างค้างอยู่) — คำขอถูกยกเลิก",
    }
    _HANDOFF_GROUP_OK = (
        "เลือก Group ไว้ให้แล้ว — กด Connect ถ้ายังไม่ได้เชื่อมต่อ แล้วกด ▶ Run Group "
        "หรือเลือก Script แล้วกด ▶ Run Script เอง"
    )
    _HANDOFF_SWITCHED = " · สลับเป็น Profile '{profile}' แล้ว (Not Connected) — กด Connect เอง"
    _HANDOFF_RESTORED = (
        "↩ คืนค่า Profile เดิม '{profile}' แล้ว (Not Connected) — กด Connect ใหม่เอง"
    )
    _HANDOFF_NOT_FOUND_SWITCHED = (
        "ไม่พบ Group/Script ที่ขอ — ไม่ได้เปลี่ยนการเลือก แต่สลับเป็น Profile "
        "'{profile}' แล้ว (Not Connected) — กด Connect เอง"
    )
    _HANDOFF_SWITCH_FAILED = (
        "สลับเป็น Profile '{profile}' ไม่สำเร็จ — คง Profile เดิมไว้ ไม่ได้เปลี่ยนการเลือก"
    )
    _HANDOFF_SWITCH_FAILED_CLOSED = (
        "สลับเป็น Profile '{profile}' ไม่สำเร็จ — คืนค่า Profile เดิมแล้ว แต่ connection เดิมถูกปิด "
        "(Not Connected) กด Connect ใหม่เอง ไม่ได้เปลี่ยนการเลือก"
    )
    _HANDOFF_SWITCH_FAILED_CLOSE_PENDING = (
        "สลับเป็น Profile '{profile}' ไม่สำเร็จ — คืนค่า Profile เดิมไม่ได้ครบ "
        "connection เดิมอาจถูกปิดภายหลัง (Not Connected) ตรวจสถานะก่อนกด Run "
        "ไม่ได้เปลี่ยนการเลือก"
    )
    _HANDOFF_RESTORE_FAILED = (
        "⚠ คืนค่า Profile เดิมไม่สำเร็จ ({error}) — เคลียร์การเลือก Profile แล้ว "
        "ตรวจค่าในฟอร์มก่อน Save/Connect"
    )

    def start_handoff_listener(self) -> bool:
        """Start the pipe listener (Windows). Fail closed: on error the app
        keeps working without handoff and a non-secret warning is logged."""
        self._handoff_dispatcher = handoff_windows.HandoffDispatcher()
        server, reason = handoff_windows.start_handoff_server(
            self._handoff_dispatcher.handle_message
        )
        self._handoff_server = server
        if server is None:
            if reason:
                self._handoff_log(f"⚠ Planning Progress handoff ปิดใช้งาน ({reason})")
            return False
        self._poll_root().after(self.HANDOFF_POLL_MS, self._poll_handoff)
        return True

    def stop_handoff_listener(self) -> None:
        """Stop and join the listener thread; safe to call more than once."""
        server = getattr(self, "_handoff_server", None)
        self._handoff_server = None
        if server is not None:
            server.stop()

    def _poll_handoff(self) -> None:
        server = getattr(self, "_handoff_server", None)
        if server is None:
            return
        try:
            self._drain_handoff()
        except Exception as e:  # never let one request stop the poll
            self._handoff_log(f"⚠ Handoff poll failed: {type(e).__name__}")
        if not server.running:  # listener gave up after repeated pipe errors
            self._handoff_server = None
            self._handoff_log(
                "⚠ Planning Progress handoff หยุดทำงาน "
                f"(listener_error_{int(getattr(server, 'last_error', 0) or 0)})"
            )
            return
        self._poll_root().after(self.HANDOFF_POLL_MS, self._poll_handoff)

    def _drain_handoff(self) -> None:
        dispatcher = self._handoff_dispatcher
        for request_id, status in dispatcher.drain_notices():
            self._report_handoff(request_id, status)
        while True:
            pending = dispatcher.next_request()
            if pending is None:
                return
            status = HandoffStatus.BUSY
            self._handoff_note = None
            self._handoff_commit = pending.commit
            try:
                status = self._apply_handoff_request(pending.request)
            except Exception as e:
                self._handoff_log(f"⚠ Handoff apply failed: {type(e).__name__}")
            finally:
                self._handoff_commit = None
                pending.finish(status)
            # note: OK text, or the switch-failed text sent with BUSY
            note = getattr(self, "_handoff_note", None)
            self._handoff_note = None
            self._report_handoff(pending.request.request_id, status, note)

    def _handoff_may_apply(self) -> bool:
        """Last check before the first UI change: the worker is still waiting
        with enough time left, so the ACK will report what really happens."""
        commit = getattr(self, "_handoff_commit", None)
        return True if commit is None else bool(commit())

    def _handoff_ui_blocked(self) -> bool:
        """Busy run, a native dialog (messagebox/file dialog: no grab), a modal
        dialog (grab) or self.root swapped to a dialog."""
        if self._is_busy() or self.root is not self._poll_root() or self._native_dialog_open():
            return True
        try:
            return self._poll_root().grab_current() is not None
        except tk.TclError:
            return True

    def _apply_handoff_request(self, request: HandoffRequest) -> HandoffStatus:
        """Main thread: resolve in the requested Profile (D4, D23-6), switch to
        it when needed (same steps as a user pick: Not Connected) and
        preselect the Group (+ Script). Never connects, never runs anything."""
        if self._handoff_ui_blocked():
            return HandoffStatus.BUSY
        groups = self._ensure_script_groups_loaded()
        try:
            target = resolve_handoff_target(
                # groups the window hides must not make a name ambiguous
                self._handoff_usable_groups(groups, request.profile_name),
                request.profile_name,
                request.group_name,
                request.script_name,
                known_profiles=tuple(getattr(self, "saved_profiles", {}) or ()),
                current_profile=self.profile_combo.get(),
            )
        except HandoffError as exc:
            self._raise_main_window()
            return exc.status  # Profile untouched (AC-G29a)
        if not self._handoff_may_apply():
            return HandoffStatus.BUSY  # worker gave up / too late: nothing changed
        self._raise_main_window()
        if target.switch_profile and not self._handoff_switch_profile(target.profile_name):
            # no protocol change: 'busy' = nothing selected (the old connection
            # may have been closed, see note), try again (D23)
            if getattr(self, "_handoff_connection_closed", False) is True:
                failed = self._HANDOFF_SWITCH_FAILED_CLOSED
            elif getattr(self, "_handoff_close_pending", False) is True:
                failed = self._HANDOFF_SWITCH_FAILED_CLOSE_PENDING
            else:
                failed = self._HANDOFF_SWITCH_FAILED
            self._handoff_note = failed.format(profile=target.profile_name)
            return HandoffStatus.BUSY
        self.show_script_groups_dialog()
        select = getattr(self, "_script_groups_select", None)
        if select is None or not select(target.group_name, target.script_index):
            if target.switch_profile:
                # not_found says "selection unchanged", but the Profile did switch
                self._handoff_note = self._HANDOFF_NOT_FOUND_SWITCHED.format(
                    profile=target.profile_name
                )
            return HandoffStatus.NOT_FOUND
        note = self._HANDOFF_GROUP_OK if target.script_index is None else None
        if target.switch_profile:
            base = note or self._HANDOFF_MESSAGES[HandoffStatus.OK]
            note = base + self._HANDOFF_SWITCHED.format(profile=target.profile_name)
        self._handoff_note = note
        return HandoffStatus.OK

    def _handoff_form_snapshot(self) -> dict:
        """Connection fields as they are now (incl. unsaved edits), so a failed
        switch can put exactly these back instead of reloading from disk."""
        return {
            "db_type": self.db_type.get(),
            "entries": [
                (w, w.get())
                for w in (self.db_user, self.db_password, self.db_host, self.db_port, self.db_name)
            ],
            "sql": self.sql_context.get("1.0", "end-1c"),
            # Excel session that _reset_profile_session_state clears at the
            # start of a switch (the Excel strip / status bar read from these).
            "excel": {
                "loaded_excel_data": self.loaded_excel_data,
                "parameter_values": dict(self._excel_parameter_values),
                "parameterized_sql": self._excel_parameterized_sql,
                "sql_template": self.sql_template,
                "selected_values": list(self._excel_selected_values or []),
            },
        }

    def _handoff_restore_form(self, snap: dict) -> None:
        if snap["db_type"]:
            self.db_type.set(snap["db_type"])
        for widget, value in snap["entries"]:
            widget.delete(0, tk.END)
            widget.insert(0, value)
        # A disabled Text ignores delete/insert: enable while writing, then put back
        sql_state = str(self.sql_context.cget("state"))
        self.sql_context.config(state="normal")
        try:
            self.sql_context.delete("1.0", tk.END)
            self.sql_context.insert("1.0", snap["sql"])
        finally:
            self.sql_context.config(state=sql_state)
        excel = snap.get("excel")
        if excel is not None:
            self.loaded_excel_data = excel["loaded_excel_data"]
            self._excel_parameter_values.clear()
            self._excel_parameter_values.update(excel["parameter_values"])
            self._excel_parameterized_sql = excel["parameterized_sql"]
            self.sql_template = excel["sql_template"]
            self._excel_selected_values = list(excel["selected_values"])

    def _handoff_switch_profile(self, profile_name: str) -> bool:
        """Switch Profile the same way a user pick does (on_profile_selected ->
        load_profile_data: old connection closed, Not Connected, Excel and
        parameters cleared). Never connects or runs. True when it took effect;
        on failure the form is put back (_handoff_restore_profile) and
        self._handoff_connection_closed says whether the old engine is gone."""
        previous = getattr(self, "_active_profile", None) or ""
        engine_before = getattr(self, "engine", None)
        try:
            snapshot = self._handoff_form_snapshot()
        except (AttributeError, tk.TclError):
            snapshot = None
        self.profile_combo.set(profile_name)
        self._profile_load_ok = False  # set True only by a complete load_profile_data
        self._handoff_switching = True
        try:
            self.on_profile_selected()
        finally:
            self._handoff_switching = False
        switched = self._handoff_switch_took_effect(profile_name)
        self._handoff_connection_closed = False
        self._handoff_close_pending = False
        if not switched:
            self._handoff_restore_profile(previous, snapshot)
            self._handoff_connection_closed = (
                engine_before is not None and self.engine is not engine_before
            )
            # A deferred reset still queued (restore failed, so it was not
            # cancelled; fail-safe: it keeps running) closes the old
            # connection a moment later even though it is still open now.
            self._handoff_close_pending = not self._handoff_connection_closed and isinstance(
                getattr(self, "_reset_after_id", None), str
            )
        return switched

    def _handoff_switch_took_effect(self, profile_name: str) -> bool:
        """True only when load_profile_data finished completely (its result is
        left in _profile_load_ok because on_profile_selected is an event
        handler and returns nothing) and combo + active Profile both show
        the requested Profile."""
        if getattr(self, "_profile_load_ok", False) is not True:
            return False
        if self.profile_combo.get() != profile_name:
            return False
        return getattr(self, "_active_profile", None) == profile_name

    def _handoff_restore_profile(self, previous: str, snapshot: Optional[dict]) -> None:
        """Failed handoff switch: put back the fields the user had (snapshot
        taken before the switch) and the previous Profile. Decided by the
        snapshot, not by the engine: the reset of the old connection can be
        deferred (after 500 ms) while the fields were already overwritten.
        Cannot restore -> clear Profile selection so a Save/Connect does not
        mix two Profiles, and warn in the log."""
        try:
            if snapshot is None:
                raise RuntimeError("no snapshot")
            self._handoff_restore_form(snapshot)
            self.profile_combo.set(previous)
            self._active_profile = previous
            # Previous Profile is back: its still-open connection must stay,
            # so the deferred reset queued by the failed switch is dropped.
            self._cancel_deferred_connection_reset()
        except Exception as e:
            self.profile_combo.set("")
            self._active_profile = ""
            self._handoff_log(self._HANDOFF_RESTORE_FAILED.format(error=type(e).__name__))
            return
        if previous and self.engine is None:
            self._handoff_log(self._HANDOFF_RESTORED.format(profile=previous))

    def _raise_main_window(self) -> None:
        """Bring the existing main window to the front (single instance kept)."""
        root = self._poll_root()
        try:
            if root.state() == "iconic":
                root.deiconify()
            root.lift()
            root.attributes("-topmost", True)
            root.attributes("-topmost", False)
            root.focus_force()
        except tk.TclError:
            pass

    def _report_handoff(
        self, request_id: Optional[str], status: HandoffStatus, note: Optional[str] = None
    ) -> None:
        """Non-blocking message: request_id + status (+ fixed note text; the
        only name it may carry is the Profile switched to). No SQL/payload."""
        message = note or self._HANDOFF_MESSAGES.get(status, status.value)
        self._handoff_log(
            f"🔗 Planning Progress handoff [{request_id or '-'}] {status.value}: {message}"
        )

    def _handoff_log(self, line: str) -> None:
        try:
            self.results_text.insert(tk.END, line + "\n")
            self.results_text.see(tk.END)
        except (AttributeError, tk.TclError):
            logging.getLogger("database_connect_gui").warning(line)
