# Tasks — database_connect_gui

> งานที่เสร็จแล้ว (Round 1–19) ถูกลบออกจากไฟล์นี้เพื่อลด token ตามคำสั่งผู้ใช้ — ดูย้อนหลังได้จาก git history (Round 1–15: `git show ef6d896:docs/<file>`, Round 16: `git show 1373c92:docs/<file>`, Round 17: `git show b790c74:docs/<file>`, Round 18: `git show 356eab5:docs/<file>`, Round 19: `git show ce76624:docs/<file>`)

## งานค้าง

ไม่มี

## Round 20 + Round 21 — Planning Progress handoff และ Run Script เดียว

> **Approval gate:** ผู้ใช้อนุมัติ behaviour ของ Round 20/21 แล้ว และตอบ D1, D2 (a), D2-sub, D3, D8 แล้ว (2026-12-09) แต่ **ยังไม่อนุมัติ implementation** — แม้ blocker ด้าน decision ของ task ใดหมดแล้ว (`[ ]`) ก็ยังต้องได้ approval implementation แยกก่อนเริ่ม. T1 ต้องเสร็จ (D4–D7 ใน `docs/design.md` ได้คำตอบ) และผู้ใช้ต้องอนุมัติ design แยกอีกครั้ง ก่อนเริ่ม T2–T8. `[!]` ด้านล่างหมายถึงติด blocker ไม่ใช่ได้รับอนุมัติให้เขียนโค้ด.
>
> **ลำดับทำงาน (ตาม dependency):** T1 → T6 → T7 → T2 → T3 → T4 → T8 → T5. Run Script (T6–T7) ไม่พึ่ง handoff จึงทำและพิสูจน์ AC-21 ได้ก่อน; handoff (T2–T4) ต่อท้าย แล้วพิสูจน์การแยก handoff/run ใน T8.

- [ ] T1: Gate — พิสูจน์/ออกแบบเส้นทาง execution ราย Script และปิด decisions ด้าน security/Profile mapping
    - ไฟล์: `docs/design.md` (อ่าน/อัปเดตผล), `database_connect_gui.py` (อ่านเท่านั้น), `README.md`, `docs/spec.md` (อ่าน)
    - ทำอะไร:
        - (เสร็จในรอบ design นี้) ตรวจโค้ด: Script Groups/Run Group (L5101–5555), `run_selected_job` (L10289), `run_job` (L10159), busy/run lock (L8322, L8573–8668), `_confirm_data_change` (L8679), Profile/connection checks (L7957, L8367, L11479–11534), single-instance (`_acquire_single_instance` L14751, `_focus_existing_window` L14773, `main` L14786) และ run log (L8441–8524, L10553, L10574). ผลอยู่ใน `docs/design.md` หัวข้อ Round 21.
        - (ปิดแล้ว 2026-12-09 — behaviour decision ของผู้ใช้) **D1** อนุมัติ: ใช้ `run_job(job)` กับ job เดียว ไม่ใช้ `run_selected_job`; **D2** อนุมัติ option (a): `log_sql=False` เฉพาะ Run Script, logging ส่วนอื่นไม่เปลี่ยน, header `user@host:port/database` ไม่ถือเป็น secret; **D3** อนุมัติ: Profile ใน handoff ≠ Profile ปัจจุบัน → ปฏิเสธพร้อมข้อความ ไม่สลับ Profile ไม่เปลี่ยน selection ผู้ใช้สลับ Profile/กด Connect เอง; **D2-sub** อนุมัติ: เส้นทาง Run Script log เฉพาะชนิด exception + error code (เช่น `ORA-00942`) ข้อความเต็มแสดงใน UI เท่านั้น; **D8** อนุมัติ: `▶ Run Script` ซ้ายของ Run Group, style/สีเดียวกัน, ไม่เป็น default button, ไม่รับ focus หลัง preselect, log ใช้ "Run Script".
        - (ยังเปิด — รอผู้ใช้/เจ้าของ) **D4** composite-name identity/rename/ชื่อ Script ซ้ำ; **D5** same-user trust boundary; **D6** launcher absolute path; **D7** ACK `queued` vs final status.
        - (spike หลังได้ approval ให้ทดลอง ไม่ใช่ production code) พิสูจน์บน Windows: named pipe ที่มี user-SID DACL, `PIPE_REJECT_REMOTE_CLIENTS`, `FILE_FLAG_FIRST_PIPE_INSTANCE`, ชื่อ pipe มี SID/session และ client ตรวจ server SID.
        - บันทึกคำตอบลง `docs/design.md` แล้วขอ approval implementation จากผู้ใช้.
    - AC ที่ครอบคลุม: AC-1, AC-2, AC-7, AC-8, AC-9, AC-15, AC-19, AC-20, AC-21
    - Dependency/blocker: D1, D2, D2-sub, D3, D8 ปิดแล้ว; ยังรอคำตอบ D4–D7 จากผู้ใช้/เจ้าของ Planning Progress/security owner และ approval implementation แยก

- [x] T6: เพิ่ม action "Run Script" (รันเฉพาะ Script ที่เลือก) ใน Script Groups และพิสูจน์ AC-21
    - ไฟล์: `database_connect_gui.py`, `tests/test_r21_run_script.py`
    - ทำอะไร: เพิ่ม `run_group_script(self, group: Optional[Mapping[str, Any]], script_index: Optional[int], profile: str) -> None` ที่สร้าง job เดียวด้วย `dict(group["scripts"][script_index], profile=profile)` และเรียก `self.run_job(job, log_sql=False, action="Run Script")` ครั้งเดียว (D1, D8 อนุมัติ; `log_sql` มาจาก T7); ห้ามเรียก `group_jobs()`/`run_group()`/`run_selected_job()`. เพิ่ม keyword `action: str = "Run Job"` ให้ `run_job()` แทน literal "Run Job" ในข้อความ blocked/mismatch (L10162, L10168, L10175) — Saved Jobs คงเดิม. ใน `show_script_groups_dialog()` เพิ่มปุ่ม `▶  Run Script` ใน `run_bar` **ทางซ้ายของ** `▶ Run Group` (สร้าง/pack ก่อน `run_btn` L5516) style/สีเดียวกับ Run Group, ไม่เป็น default button, ไม่ผูก `<Return>`, ไม่รับ focus หลัง preselect; รวมใน `update_buttons()` (เปิดเมื่อมี Script ถูกเลือกและไม่ busy) และ `_register_run_lock_button`. ไม่แก้ `_confirm_data_change`, busy/profile checks เดิม. ตรวจว่า messagebox ของ `run_job` ไม่ไปอยู่หลังหน้าต่าง Script Groups; ถ้าต้องแก้ ให้คงพฤติกรรม Saved Jobs. Tests (unittest, `__new__` stub, fake engine, synchronous thread, ไม่มี DB จริง): spy `run_job` ถูกเรียก 1 ครั้งด้วย Script ที่เลือก, `run_selected_job` ไม่ถูกเรียก, Script อื่นในกลุ่ม (≥ 3 scripts) ไม่ถูก execute; `run_job` จริงเรียก `read_sql_dataframe`/`_execute_modification` รวม 1 ครั้ง; non-SELECT → confirm ได้ 1 รายการ และ cancel → ไม่มี execution/busy; busy, job-profile ≠ selected, selected ≠ connected, `engine is None` → ไม่รันและไม่เปลี่ยน `profile_combo`; worker error → ล้าง busy คืนปุ่ม; index/group ไม่ถูกต้อง → no-op; ข้อความ blocked/mismatch ใช้ "Run Script" (Saved Jobs ยังเป็น "Run Job"); ปุ่มอยู่ซ้าย Run Group และไม่ถูก focus/ไม่เป็น default.
    - AC ที่ครอบคลุม: AC-12, AC-14, AC-15, AC-16, AC-17, AC-18, AC-21
    - Dependency/blocker: ไม่มี decision blocker แล้ว (D1, D8 ปิด) — **ยังต้องได้ approval implementation แยกจากผู้ใช้ก่อนเริ่ม**. หมายเหตุ: ถ้าจะทำ T6 ก่อน T7 ให้เรียก `run_job(job)` ไปก่อนแล้วเปลี่ยนเป็น `log_sql=False` ใน T7; หรือรวม T6+T7 ในรอบเดียว
    - สถานะ developer (2026-12-09): ผู้ใช้อนุมัติ implementation T6+T7; ทำรวมกับ T7 แล้ว — `run_group_script()`, keyword `action`/`log_sql` ของ `run_job()`, ปุ่ม `▶  Run Script` + tests ใน `tests/test_r21_run_script.py`; full suite ผ่าน — รอ qa-tester

- [x] T7: Logging ของ Run Script ไม่มี SQL text/credentials ตาม AC-19
    - ไฟล์: `database_connect_gui.py`, `tests/test_r21_run_script.py`
    - ทำอะไร: D2 = option (a) อนุมัติแล้ว: เพิ่ม keyword `log_sql: bool = True` ให้ `run_job()` และ `update_job_status()` เพื่อข้ามบรรทัด `SQL :` (L10553, L10574) เฉพาะเมื่อเรียกจาก `run_group_script()` (`log_sql=False`); default คงพฤติกรรมเดิม — logging ส่วนอื่นของแอปไม่เปลี่ยน, header `user@host:port/database` คงเดิม (ไม่ถือเป็น secret). D2-sub อนุมัติแล้ว: เพิ่ม `_error_log_summary(exc: BaseException) -> str` (ชนิด exception + error code เช่น `ORA-00942`, ไม่พบ code → `code=-`, ห้ามคืนข้อความส่วนอื่น); เมื่อ `log_sql=False` worker ส่ง `error_log` เข้า `finish()`/`update_job_status(..., error_log=...)` แล้วเขียนข้อความ error เต็ม (redacted) ลง Execution Logs ผ่าน `_results_text_raw_insert` (ไม่ผ่าน run-log hook) และเขียนเฉพาะ `error_log` ลง run log; popup error ยังแสดงข้อความเต็ม. Tests ใช้ fake run log (patch `_write_run_log`/`_run_log_path` ไป temp dir) ยืนยันว่าไม่มีบรรทัด SQL ของ Script และไม่มี password ใน log ทั้งกรณี success/error/cancel; **fake driver error ที่ข้อความมี SQL (เช่น `"ORA-00942: ... SELECT * FROM FAKE_T"`) ต้องไม่ปรากฏใน log — log มีเพียงชนิด exception + `ORA-00942`** ขณะที่ UI ยังแสดงข้อความเต็ม; unit test `_error_log_summary` (มี code/ไม่มี code); regression: Saved Jobs/Run Group ยัง log SQL และ error เต็มตามเดิม.
    - AC ที่ครอบคลุม: AC-18, AC-19
    - Dependency/blocker: ไม่มี decision blocker แล้ว (D2, D2-sub ปิด); ต้องทำหลังหรือพร้อม T6 — **ยังต้องได้ approval implementation แยกจากผู้ใช้ก่อนเริ่ม**
    - สถานะ developer (2026-12-09): ทำรวมกับ T6 แล้ว — `_error_log_summary()`, keyword `log_sql`/`error_log` ของ `update_job_status()`; full suite ผ่าน — รอ qa-tester
    - แก้ตาม code review (2026-12-09, ผู้ใช้อนุมัติ): `_error_log_summary(exc, *secrets)` ปิด password ของ run (`run_password`) ก่อนหา code และไม่คืน password ที่หน้าตาเหมือน code; ไม่ raise ทุกกรณี (worker ถึง `finish()` และล้าง busy เสมอ); code แบบ `XXX-nnnnn` รับเฉพาะ prefix ORA/DPY/DPI/PLS/TNS/SP2 (QA fix round 1)
    - QA fix round 3 (2026-12-09): worker ของ `run_job` ครอบ `redact_secrets(str(e))`/`_error_log_summary` ด้วย try/except (fallback = ชื่อชนิด exception / `<Type> code=-`) จึงเรียก `finish("error")` และล้าง busy เสมอ
    - สถานะ qa-tester (2026-12-09): **ไม่ผ่าน** — full suite 1643 tests, 3 failures (ทั้งหมดใน `tests/test_r21_run_script_qa.py`, ส่วนของ T7). T6 ผ่านครบ (AC-12/13/14/15/16/17/18/21, D1, D8).
    ### บั๊ก: `_error_log_summary` ดึงข้อความที่ไม่ใช่ error code ลง run log (เศษ password / SQL literal)
    - Test: `tests/test_r21_run_script_qa.py::ErrorLogSummaryExtraTests::test_password_fragment_never_returned`, `::test_sql_literal_never_returned`, `::RunLogExtraTests::test_password_in_error_without_code`
    - คาดหวัง: error ที่ไม่มี driver code → `"<Type> code=-"`; ห้ามคืนส่วนอื่นของข้อความ (D2-sub) และห้ามมี credentials ใน run log (AC-19)
    - ได้จริง: `_error_log_summary(RuntimeError("login failed for Fake-PW-2121"))` → `"RuntimeError PW-2121"` (เศษ password เข้า run log: `Error       : RuntimeError PW-2121`); `ValueError("... WHERE ref = 'INV-20241'")` → `"ValueError INV-20241"` (ค่า literal จาก SQL)
    - สาเหตุ: regex `_ERROR_CODE_TEXT = \b[A-Z]{2,5}-\d{4,5}\b` ค้นทั้งข้อความ error ดิบ (ก่อน redact) และรับ token ใดก็ได้ที่หน้าตาเหมือน code; `run_job` คำนวณ `_error_log_summary(e)` จาก exception ดิบ ไม่ใช่ข้อความที่ผ่าน `redact_secrets`
    - ขั้นตอนทำซ้ำ: `C:\Python314\python.exe -m unittest tests.test_r21_run_script_qa`
    - AC ที่เกี่ยวข้อง: AC-19 (D2-sub)
    - หมายเหตุ (ไม่ใช่บั๊ก): pyodbc (`args=('42S02', msg)`) และ pymysql (`args=(1146, msg)`) ได้ `code=-` เพราะ code อยู่ใน args เป็น str/int ไม่ใช่ attribute — ปลอดภัยแต่ไม่ได้ code; test ยอมรับทั้ง `42S02` และ `code=-`
    - สถานะ qa-tester รอบ 2 (2026-12-09, หลัง developer fix round 1): **ผ่าน** — prefix allowlist `ORA|DPY|DPI|PLS|TNS|SP2` + token boundary + `redact_secrets` ก่อนค้น; 3 tests ที่ตกรอบก่อนผ่านแล้ว; เพิ่ม `ErrorCodeBoundaryTests` (4 tests: X-ORA-01234/ORA-1/6 หลัก/lowercase/suffix ติด → `code=-`; `(ORA-00942)`, `ORA-00942:`, ขึ้นบรรทัดใหม่, DPY/DPI/PLS/TNS/SP2 → ดึง code ได้; redact password แล้วยังได้ `ORA-01017`). Full suite: Ran 1647 tests — OK.
    - สถานะ qa-tester รอบ 3 (2026-12-09, หลัง review fix: review 🟡 + 🟢#1): ส่วน review fix **ผ่าน** — `_error_log_summary(exc, run_password)` ปิด password ของ run (password `ORA-12345` → `code=-` ทั้ง run log และหน้าจอ), exception ที่ทำให้ summary พัง (`orig` property raise) → `Broken code=-` และ worker จบปกติ. แต่ **ไม่ผ่าน** robustness ของ worker: full suite Ran 1655, errors=2.
    ### บั๊ก: worker ของ `run_job` ไม่ถึง `finish()` ถ้าการแปลง error เป็นข้อความ raise — busy ค้าง
    - Test: `tests/test_r21_run_script_qa.py::RunLogExtraTests::test_worker_finishes_when_driver_error_str_raises`, `::test_worker_finishes_when_summary_raises`
    - คาดหวัง: worker error ทุกแบบ → `finish("error")` ถูกเรียก, `_running_job_ids` ว่าง, ปุ่ม Run/Tables/Save กลับเป็น `normal`, run log มี `Status : Fail` โดยไม่มี SQL/password (AC-18)
    - ได้จริง: driver exception ที่ `__str__` raise → `redact_secrets(str(e), run_password)` (บรรทัดก่อน `_error_log_summary` ใน `except` ของ `run_in_background`) raise ออกจาก worker thread → ไม่เรียก `root.after(..., finish)` → `_running_job_ids` ค้าง 1 รายการ, `execute_btn` = `disabled` ถาวร (แอปเป็น busy จนปิดโปรแกรม). กรณี patch `_error_log_summary` ให้ raise ก็ผลเดียวกัน (ปัจจุบัน `_error_log_summary` ไม่ raise เองแล้ว แต่ worker ไม่มี guard)
    - ขั้นตอนทำซ้ำ: `C:\Python314\python.exe -m unittest tests.test_r21_run_script_qa.RunLogExtraTests`
    - AC ที่เกี่ยวข้อง: AC-18 (คืน UI จาก busy state เมื่อจบ); เป็นพฤติกรรมเดิมของ `run_job` ที่ Saved Jobs ใช้ร่วม (ไม่ใช่ regression จาก R21)
    - แนวทางเสนอ: ใน `except` ของ worker ห่อการสร้าง `err_text`/`err_log` ด้วย try/except (fallback เช่น `f"{type(e).__name__}"` และ `"<Type> code=-"`) แล้วเรียก `root.after(0, finish("error", ...))` เสมอ
    - สถานะ qa-tester รอบ 4 (2026-12-09, หลัง developer fix round 3): **ผ่าน** — worker `run_job` ห่อ `redact_secrets(str(e))`/`_error_log_summary` ด้วย fallback และเรียก `finish("error", ...)` เสมอ; 2 tests ที่ตกรอบ 3 ผ่านแล้ว; Saved Jobs (`log_sql=True`) เมื่อ `str(e)` ปกติยังได้ `err_text = redact_secrets(str(e), run_password)` และ `error_log=None` เหมือนเดิม (regression tests ผ่าน). Full suite: Ran 1655 tests — OK.

- [!] T2: เพิ่ม protocol validation และ resolve เป้าหมายแบบไม่เดา
    - ไฟล์: `handoff_protocol.py`, `tests/test_handoff_protocol.py`
    - ทำอะไร: หลัง T1 และ approval ที่จำเป็น เพิ่ม versioned allowlisted request (`request_id`, `profile_name`, `group_name`, `script_name` เท่านั้น), bounded payload, typed errors และ resolver ด้วย `(profile_name, group_name, script_name)` แบบ exact คืน `ResolvedScriptTarget(profile_name, group_name, script_index)`; ปฏิเสธ missing/ambiguous โดยไม่ mutation. **Round 21:** ปฏิเสธ field สั่งรัน (`run`, `auto_run`, `execute`, `action`) และ field SQL/credential (`sql`, `query`, `password`, `host` ฯลฯ) ด้วยกฎ allowlist พร้อม test. **D3:** resolver รับ Profile ปัจจุบันเป็น input; `profile_name` ≠ Profile ปัจจุบัน → error `profile_mismatch` (ไม่ค้นใน Profile อื่น ไม่ mutation). ใช้ `unittest` fixtures; ไม่อ่าน/ส่ง SQL หรือ credentials.
    - AC ที่ครอบคลุม: AC-4, AC-5, AC-6, AC-7, AC-9, AC-11, AC-13, AC-20
    - Dependency/blocker: T1 (D4, D7) + approval implementation

- [!] T3: เพิ่ม Windows named-pipe transport โดยรักษา single-instance startup เดิม
    - ไฟล์: `handoff_windows.py`, `database_connect_gui.py`, `tests/test_handoff_dispatch.py`
    - ทำอะไร: หลัง T1 security-owner acceptance และ T2 เพิ่ม local named pipe ที่จำกัด SID/ปฏิเสธ remote/first-instance, ชื่อ pipe มี SID+session, client ตรวจ server SID, bounded connect/startup timeout, ACK/error codes และ sanitized logging; start listener ใน `main()` หลัง `_acquire_single_instance()` สำเร็จและก่อน `root.mainloop()`, ปิดใน `on_closing`; instance รองยังใช้ `_focus_existing_window()` เดิม. ทดสอบ concurrent startup/second instance, queue limit/expiry, fake WinAPI security flags และ legacy launch ไม่มี handoff.
    - AC ที่ครอบคลุม: AC-1, AC-2, AC-8, AC-9, AC-10, AC-11
    - Dependency/blocker: T1 (D5, D6, ผล spike pipe security) + T2

- [!] T4: เชื่อม request เข้ากับ Tk mainloop และ preselect UI เท่านั้น
    - ไฟล์: `database_connect_gui.py`, `tests/test_handoff_dispatch.py`
    - ทำอะไร: worker enqueue เท่านั้น; main-thread poll ผ่าน `_poll_root().after` ยก main window/Script Groups window (เปิดผ่าน `show_script_groups_dialog()`) และเลือก Group/Script หลัง resolve สำเร็จ (ขยาย callback `_script_groups_refresh` ให้รับ script index). Profile handling ตาม D3 (อนุมัติ): Profile ใน request ≠ Profile ปัจจุบัน → แสดงข้อความให้ผู้ใช้สลับ Profile และกด Connect เอง ไม่เรียก `on_profile_selected()`/`load_profile_data()` ไม่เปลี่ยน selection; มี spy ยืนยัน. ขณะ `_is_busy()` ให้ queue ตาม policy ที่อนุมัติ (กันเปลี่ยน selection ระหว่าง Run Script — AC-16); errors แสดงใน Connector UI; invalid/missing/ambiguous ไม่เปลี่ยน Profile/selection. Focus ไปที่ scripts listbox ไม่ใช่ปุ่ม Run Script และไม่ผูก default/`<Return>` กับปุ่มรัน. Spies ยืนยันว่าไม่มี call ไป `run_group()`, `run_selected_job()`, `run_job()`, `run_group_script()`, `execute_query()`, `_start_stoppable_run()` หรือ database APIs.
    - AC ที่ครอบคลุม: AC-1, AC-2, AC-3, AC-4, AC-5, AC-6, AC-7, AC-11, AC-13, AC-16
    - Dependency/blocker: D3 ปิดแล้ว; ยังติด T2 + T3 + T6 (ต้องมีปุ่ม Run Script เพื่อตรวจว่าไม่ถูก trigger/focus) + approval implementation

- [!] T8: ทดสอบการแยก handoff กับ Run Script แบบ end-to-end (ด้วย fakes)
    - ไฟล์: `tests/test_handoff_dispatch.py`, `tests/test_r21_run_script.py`
    - ทำอะไร: จำลอง flow: handoff ที่ถูกต้อง → preselect Script ในกลุ่มที่มีหลาย Script → ยืนยันว่าไม่มี execution/`_running_job_ids`/`_batch_running`/`_start_stoppable_run` → จำลองผู้ใช้กด Run Script → `run_job` ถูกเรียกครั้งเดียวด้วย Script ที่ preselect; handoff ที่มี field `run`/`sql` ถูกปฏิเสธและไม่เปลี่ยน selection; handoff ระหว่าง busy ถูกพักและไม่เปลี่ยนเป้าหมายของงานที่กำลังรัน; log ของ handoff ไม่มี payload/SQL/credentials.
    - AC ที่ครอบคลุม: AC-3, AC-12, AC-13, AC-14, AC-16, AC-19, AC-20, AC-21
    - Dependency/blocker: T4, T6, T7

- [!] T5: ทำ regression/security unittest สำหรับ handoff + Run Script ทั้ง flow
    - ไฟล์: `tests/test_handoff_protocol.py`, `tests/test_handoff_dispatch.py`, `tests/test_r21_run_script.py`
    - ทำอะไร: หลัง T2–T4 และ T6–T8 รัน `python -m unittest discover -s tests -p "test_*.py"` ด้วย fakes เท่านั้น; ครอบคลุม startup race/second-instance raise, request validation/resolution, no-run assertions, backward compatibility, timeout/ACK/error, UI thread ownership, Run Script เดียว, Run Group/Saved Jobs เดิมไม่เปลี่ยน และยืนยันว่า logs ไม่เก็บ SQL (ตาม D2), credentials, connection details จาก handoff หรือ payload.
    - AC ที่ครอบคลุม: AC-1–AC-21
    - Dependency/blocker: T2, T3, T4, T6, T7, T8

> Planning Progress ฝั่ง client (เรียก pipe/launcher) อยู่นอก repo นี้ — ต้องเปิดงาน/approval แยกใน repo ของ Planning Progress. การนำผลลัพธ์กลับ Planning Progress อยู่นอกขอบเขต Round 20/21.
