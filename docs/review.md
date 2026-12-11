# Code Review — database_connect_gui

> งานที่เสร็จแล้ว (Round 1–19) ถูกลบออกจากไฟล์นี้เพื่อลด token ตามคำสั่งผู้ใช้ — ดูย้อนหลังได้จาก git history (Round 1–15: `git show ef6d896:docs/<file>`, Round 16: `git show 1373c92:docs/<file>`, Round 17: `git show b790c74:docs/<file>`, Round 18: `git show 356eab5:docs/<file>`, Round 19: `git show ce76624:docs/<file>`)

## ข้อสังเกตที่ยังไม่ได้ทำ (จาก Round 18, 2026-12-02 — ผล Round 18: ผ่าน 🔴 0, ข้อ 🟡/🟢 เรื่องไฟล์ test แก้แล้ว)

- [database_connect_gui.py] ยังมีจุดอื่นที่กรองด้วย `.get("profile") == ...` โดยไม่เช็ค `isinstance` (architect พบราวบรรทัด 1198, 4818, 5204, 5537, 5763, 10168) — นอกขอบเขต Round 18; ถ้าต้องการให้ใช้ `_belongs_to_profile` ทั้งไฟล์ต้องเปิด Round ใหม่

## ข้อเสนอแนะที่ยังไม่ได้ทำ (จาก Code Review Round 17, 2026-11-27 — ผล Round 17: ผ่าน 🔴 0 🟡 0)

- [database_connect_gui.py:984] docstring ยังเขียนแค่ "None/NaN as NULL" — อาจเติมว่าครอบ numpy float ทุกชนิด (float16/32/64) และ integral float → int เพื่อให้ผู้อ่านไม่ต้องดูโค้ด. ไม่กระทบผล

---

# Code Review — 2026-12-09 (Round 21: T6 Run Script + T7 logging)

ขอบเขต: `git diff -- database_connect_gui.py` (ปุ่ม `▶  Run Script`, `run_group_script()`, `run_job(..., log_sql, action)`, `update_job_status(..., log_sql, error_log)`, `_error_log_summary`/`_error_code_attr`) + `tests/test_r21_run_script.py`, `tests/test_r21_run_script_qa.py`. รัน `C:\Python314\python.exe -m unittest discover -s tests -p "test_*.py"` ซ้ำ → Ran 1647 tests — OK.

## สรุป
ผ่าน — 🔴 0, 🟡 1, 🟢 5

ตรวจแล้วถูกต้อง:
- AC-12/14/21: `run_group_script()` (L10222) สร้าง job เดียวด้วย `dict(scripts[i], profile=...)` แล้วเรียก `run_job(job, log_sql=False, action="Run Script")` ครั้งเดียว; ไม่มี call ไป `group_jobs`/`run_group`/`run_selected_job`; มี test spy ครบและ test `run_job` จริงที่ execute 1 statement
- AC-15/16/17/18: ลำดับ check ใน `run_job` เดิมไม่เปลี่ยน (busy → job profile vs selected → selected vs connected → engine → empty SQL → `_prepare_run_sql` → `_confirm_data_change`); `_confirm_data_change`, `_block_if_busy`, `_block_if_profile_mismatch` ไม่ถูกแก้; job เป็น copy จึงแก้ Script ระหว่างรันไม่กระทบ SQL ที่รันอยู่; ไม่มีจุดสลับ Profile
- AC-19: success path ข้ามบรรทัด `SQL :`; error path เขียนข้อความเต็มผ่าน `_results_text_raw_insert` (ไม่ผ่าน hook L8504) และ log เฉพาะ `error_log`; ตัวเขียน log อื่นบนเส้นทางนี้ (`_log_run_context` header, `_prepare_run_sql` ข้อความเติมตัวแปร, `_finish_job_result_report`, Stop line, `_log_blocked`) ไม่มี SQL/credential; popup/Results Grid เป็น UI ไม่เข้า run log
- Regression: default `log_sql=True`/`action="Run Job"` ทำให้ Saved Jobs, Run Group, Run All (`update_job_status` ที่เรียกจาก `run_all_jobs`) log เหมือนเดิม — มี regression test
- Thread-safety: worker คำนวณ `_error_log_summary` (pure) แล้วส่งเข้า UI ผ่าน `root.after` เหมือน pattern เดิม; ไม่มี widget call จาก worker เพิ่ม
- D8: ปุ่ม pack ก่อน Run Group, `takefocus=False`, ไม่มี `<Return>`/default; ลงทะเบียน `_register_run_lock_button` และอยู่ใน `update_buttons()`

## 🔴 Critical (ต้องแก้ก่อน merge)
- ไม่มี

## 🟡 Warning (ควรแก้)
- [database_connect_gui.py:184, :10380] `_error_log_summary(e)` เรียก `redact_secrets(str(source))` **โดยไม่ส่ง `run_password`** ขณะที่ `err_text` ที่บรรทัดก่อนหน้า (L10379) ส่ง — สถานการณ์: password ของ connection มีรูป `ORA-12345`/`DPY-1234` ฯลฯ ทั้งก้อน และ driver/ชั้นกลาง echo password แบบเปลือยในข้อความ error (ไม่อยู่ในรูป `PWD=`/`password=`/URL userinfo) → regex L157 ดึง password ไปเขียน `Error       : <Type> ORA-12345` ลง run log ซึ่งขัด AC-19 (ข้อสังเกตของ QA). ประเมินความรุนแรง: โอกาสเกิดต่ำมาก (ต้องตรงทั้ง prefix allowlist, ตัวเลข 4–5 หลัก, token boundary และ driver ต้อง echo password ซึ่ง Oracle/python-oracledb ไม่ทำ) และสิ่งที่หลุดคือ password ทั้งก้อนเฉพาะกรณีนั้น จึงไม่จัดเป็น 🔴 แต่แก้ง่ายและควรแก้ให้สอดคล้องกับ `err_text` — แนวทาง: เพิ่ม `*secrets: Optional[str]` ให้ `_error_log_summary` แล้วส่ง `redact_secrets(str(source), *secrets)`; ใน worker เรียก `_error_log_summary(e, run_password)`; เพิ่ม test password = `"ORA-12345"` ในข้อความ error → log ต้องเป็น `code=-`

## 🟢 Suggestion (ทางเลือก)
- [database_connect_gui.py:10378-10386, :173, :182] ถ้า `_error_log_summary` เองโยน exception (เช่น `__bool__` ของ `.orig` หรือ `str(value)` ของ attribute driver แปลก ๆ — L182/L173 ไม่ได้อยู่ใน try) worker thread จะตายก่อน `root.after(finish)` → `_running_job_ids` ค้าง แอป busy ถาวรจนปิดเปิดใหม่. โอกาสต่ำมาก (pattern เดียวกับ `redact_secrets(str(e))` เดิม) — อาจห่อทั้งฟังก์ชันด้วย `try/except Exception: return f"{type(exc).__name__} code=-"`
- [database_connect_gui.py:10276, :8276-8277] Run Script ส่งผ่าน `run_job` ซึ่ง `messagebox.showwarning("SQL Query is empty")` และ `_prepare_run_sql` → `messagebox.showerror("Cannot Run SQL", ...)` ไม่ระบุ `parent` — กรณี Script ใช้ `{TABLE_…}` แต่ไม่มี table data อาจได้ dialog ที่ไม่อยู่หน้าหน้าต่าง Script Groups (design ขอให้ตรวจ; dev แก้เฉพาะกรณีไม่มี engine ที่ L5530). พฤติกรรมเดียวกับ Run Group เดิม จึงไม่ใช่ regression — ถ้าแก้ควรทำแบบ optional `parent` เพื่อคง Saved Jobs
- [database_connect_gui.py:5524-5532] `run_script()` ตรวจ `self.engine` ก่อน `run_job` ซึ่งทำให้ลำดับต่างจาก `run_job` (engine ถูกตรวจก่อน busy/profile) และซ้ำกับ L10269-10271 — ไม่ผิดผลลัพธ์ (ไม่มี engine = รันไม่ได้อยู่แล้ว) แต่ถ้าต้องการให้ข้อความ blocked ของ busy/profile mismatch ขึ้นก่อน อาจย้าย parent ไปเป็น argument ของ `run_job` แทน
- [database_connect_gui.py:10245] `run_job(self, job, ...)` — `job` ยังไม่มี type hint ขณะที่ parameter ใหม่มี; เติม `job: Dict[str, Any]` ได้. [database_connect_gui.py:10685] บรรทัดยาว ~104 ตัวอักษร (`raw_insert = getattr(...) or ...`) เกินความยาวที่ไฟล์ใช้ทั่วไป
- [database_connect_gui.py:162-176] pyodbc (`args=('42S02', msg)`) และ pymysql (`args=(1146, msg)`) ได้ `code=-` เพราะ `_error_code_attr` อ่านเฉพาะ attribute ไม่อ่านค่า `args[0]` ที่เป็น str/int — ปลอดภัยต่อ AC-19 แต่ log วินิจฉัยได้น้อยสำหรับ SQL Server/MySQL; ถ้าต้องการ อาจรับ `args[0]` เมื่อผ่าน `_ERROR_CODE_VALUE` และ `len(args) >= 2` (ต้องระวังไม่รับข้อความ)

---

# Code Review — 2026-12-11 (Round 20/21 handoff (T2–T5, T8))

ขอบเขต: `handoff_protocol.py`, `handoff_windows.py`, `git diff -- database_connect_gui.py` (native dialog guard L2411–2487, `select_target` L5710, handoff listener/poll/apply L14995–15105, `main()` L15156, `on_closing`) และ `tests/test_handoff_protocol*.py`, `test_handoff_dispatch.py`, `test_handoff_e2e.py`, `test_handoff_qa.py`. รัน `C:\Python314\python.exe -m unittest discover -s tests -p "test_*.py"` ซ้ำ → Ran 1817 tests — OK.

## สรุป
ผ่าน — 🔴 0, 🟡 1, 🟢 9

ตรวจแล้วถูกต้อง:
- **Security / no execution:** request เป็น allowlist 5 field พอดี (ปฏิเสธ duplicate key, NaN/Infinity, control char, field run/sql/credential); handoff path เรียกได้แค่ `resolve_script_target` → `show_script_groups_dialog` → `select_target` (refresh + focus listbox) ไม่มี call ไป `run_*`, `execute_query`, connect หรือ `on_profile_selected` (มี spy ใน e2e). Profile ไม่ตรง → `profile_mismatch` ไม่สลับ Profile (D3)
- **Pipe:** ชื่อ/SDDL สร้างจาก SID ที่ผ่าน `S-1-\d+(-\d+)+` fullmatch (ไม่มี SDDL injection); `O:<SID>D:P(D;;GA;;;NU)(A;;GA;;;<SID>)` protected, ไม่มี ACE อื่น (Low-IL/AppContainer เปิดไม่ได้ด้วย default mandatory policy); `FIRST_PIPE_INSTANCE` + `nMaxInstances=1` กัน squatting ตลอดอายุ listener; ชื่อถูกจอง → fail closed; client ใช้ `SECURITY_IDENTIFICATION` และตรวจ owner SID + server session ก่อนเขียน
- **ctypes 64-bit:** ทุกฟังก์ชันมี `argtypes`/`restype`, HANDLE เป็น `c_void_p`, เทียบ `INVALID_HANDLE_VALUE` ด้วย `c_void_p(-1).value`, `OpenThread(THREAD_TERMINATE)` ถูกสิทธิ์สำหรับ `CancelSynchronousIo`, `LocalFree` ครบทั้ง SD/SID string, `ERROR_MORE_DATA` → ACK `invalid` (null id), 109/995 → ไม่ตอบ
- **Threads:** worker ไม่แตะ Tk (ยกเว้น finalizer ของ gc — ดู 🟢); `PendingRequest.claim`/timeout-cancel เป็น exclusive ภายใต้ lock; `stop()` ปิด handle ครั้งเดียวและเฉพาะเมื่อ thread จบแล้ว (ไม่มี double close / use-after-close); poll หยุดเมื่อ `_handoff_server=None`
- **Log:** เขียนเฉพาะ request_id (ผ่าน regex `[A-Za-z0-9_-]{1,64}`) + status + ข้อความคงที่; reason ตอนเปิด listener ไม่มี SID/ชื่อ pipe; `print` มีแค่ชื่อชนิด exception
- **Native dialog guard:** คืนค่าเดิม, ส่ง `*args/**kwargs` (รวม `parent=`) ตรงตัว, `finally` ลด counter ทั้งกรณี exception; ใช้งานบน main thread เท่านั้น; การ patch ด้วย `mock.patch.object(app, "messagebox", Mock())` ยังใช้ได้ (Mock ถูกห่อ, `assert_*`/`return_value` ส่งต่อผ่าน `__getattr__`/`__setattr__`)
- **Single instance / regression:** listener เริ่มใน `main()` หลัง `_acquire_single_instance()` เท่านั้น; instance รองยังใช้ `_focus_existing_window()`; Run Script / Saved Jobs / Run Group ไม่ถูกแก้ (ต่างกันเฉพาะ messagebox ผ่าน proxy)

## 🔴 Critical (ต้องแก้ก่อน merge)
- ไม่มี

## 🟡 Warning (ควรแก้)
- [handoff_windows.py:114-125, database_connect_gui.py:15031-15045, :15073] **ACK `busy` ทั้งที่ apply ไปแล้ว** — worker รอ 2.0 วินาทีนับจาก enqueue; ถ้า main thread claim ช้า (เช่น main thread ทำงานยาวอยู่ ~1.9 วินาที แล้วค่อยถึง poll) แล้ว `_apply_handoff_request` ใช้เวลาเกิน grace 0.5 วินาที (สร้างหน้าต่าง Script Groups ครั้งแรก L15073) → worker คืน `busy` ให้ client แต่ main thread ยัง select Script และเขียน `ok` ลง Execution Logs (ไม่มี busy notice เพราะไม่ใช่ `cancelled`). ขัด contract ใน design ("busy → request ถูกทิ้ง ไม่ apply ภายหลัง") และทำให้ Planning Progress แจ้งผู้ใช้ผิด. ผลกระทบจำกัด (preselect อย่างเดียว ไม่มี execution) จึงไม่ใช่ 🔴 — แนวทาง: (ก) ให้ `claim()` รับ deadline และปฏิเสธเมื่อเวลาที่เหลือ < งบ apply (เช่น 1 วินาที) หรือ (ข) หลัง claim แล้วให้ worker รอ `_done` จนจบโดยไม่ตัดเป็น busy (main thread apply ไม่รอ worker จึงไม่ deadlock) โดยคุมให้รวมแล้ว < `CLIENT_ACK_TIMEOUT_SECONDS`; เพิ่ม test ที่ apply ช้ากว่า grace

## 🟢 Suggestion (ทางเลือก)
- [handoff_windows.py:308] **คำตอบเรื่อง null + busy:** Connector ส่ง `{"request_id": null, "status": "busy"}` เฉพาะใน `_safe_handle` เมื่อ handler โยน exception ที่ไม่ใช่ `HandoffError` (บั๊ก/MemoryError) — ทางปกติทุกทาง (queue เต็ม, timeout, UI blocked) echo id เสมอ; null มีแค่ `invalid` (id ผิดรูปแบบ, > 64 KiB/`ERROR_MORE_DATA`). การที่ Planning Progress map null+busy → BAD_REPLY จึงรับได้ (ถือเป็นล้มเหลว/ไม่ apply). ถ้าอยากให้ id ตรงกัน: ใน `_safe_handle` ใช้ `encode_ack(_request_id_hint(data), HandoffStatus.BUSY)` และระบุใน shared contract ว่า "request_id null = request ไม่ถูก apply ไม่ว่าจะเป็น status ใด"
- [database_connect_gui.py:15156] `app.start_handoff_listener()` ไม่ได้ห่อ try — `start_handoff_server` จับเฉพาะ `OSError/ValueError/AttributeError` ช่วง identity; exception อื่นตอน `server.start()` (เช่น `ctypes.ArgumentError`, `RuntimeError` จาก `Thread.start`) จะทำให้แอปเปิดไม่ขึ้นแทน fail closed. แนะนำห่อ `except Exception` แล้ว log reason แบบไม่ลับ
- [handoff_windows.py:285-288] listener หยุดเงียบ ๆ เมื่อ error ติดกัน 5 ครั้ง (`last_error`) — ไม่มีข้อความใน UI และ poll ยังวนต่อ; อาจแจ้ง `⚠ handoff ปิดใช้งาน (<code>)` ครั้งเดียว
- [database_connect_gui.py:5711-5714] `select_target` เรียก `refresh_groups(select_name=...)` ก่อนตรวจว่าเจอ Group — ถ้าไม่เจอ (`refresh_groups` เลือก index 0) จะคืน `not_found` แต่ selection เปลี่ยนแล้ว. ปัจจุบันแทบเกิดไม่ได้เพราะ resolve ใช้ list/Profile เดียวกัน แต่ถ้าแก้ควรตรวจชื่อใน `state`/`self.script_groups` ก่อน refresh
- [handoff_windows.py:314-326, :578-585] race ของ `threading.Timer` กับ `timer.cancel()`: ถ้า callback เริ่มทำงานพอดีตอน I/O จบ `CancelSynchronousIo` จะไปโดน I/O ถัดไปของ thread เดียวกัน — ฝั่ง server ผลคือ `ConnectNamedPipe` ได้ 995 แล้ว `continue` (ไม่เสียหาย); ฝั่ง reference client (ถ้า Planning Progress ลอกไปใช้) อาจยกเลิก sync I/O อื่นของ caller thread — ควรมี flag/lock "io_active" ก่อนเรียก cancel
- [database_connect_gui.py:2470] callback `EnumThreadWindows` ใช้ restype `c_bool` (1 byte) ขณะที่ Win32 คาด `BOOL` (int) — ผลแย่สุดคือ enumeration ไม่หยุดเร็ว (ผลยังถูกเพราะ append ไปแล้ว); ใช้ `ctypes.c_int`/`wintypes.BOOL` จะตรงกว่า และควรตั้ง `argtypes` ให้ `GetClassNameW`/`IsWindowVisible`/`EnumThreadWindows`
- [tests/test_handoff_e2e.py:99-113] (ข้อสังเกตของ QA) `send()` สร้าง worker thread โดยไม่ `gc.collect()` บน main thread ก่อน — ถ้า gc ไปทำงานใน worker แล้ว finalize `PhotoImage`/Tk object ของ test ก่อนหน้า worker จะค้างรอ main thread (ทำให้หมด deadline 5 วินาที → `replies[0]` IndexError) หรือร้ายสุด `Tcl_AsyncDelete` ถ้าเป็น interpreter ที่ถูกทิ้ง — flaky ตามลำดับ test. ใส่ `gc.collect()` เหมือน `tests/test_handoff_qa.py`. (ใน production main thread อยู่ใน mainloop จึงแค่หน่วงสั้น ๆ และเป็นพฤติกรรมเดียวกับ worker thread อื่นของแอป)
- [database_connect_gui.py:5725, :5727, :14991, :14992; tests/test_handoff_protocol.py:64; tests/test_handoff_protocol_qa.py:127, :276-278] บรรทัดยาว 102–141 ตัวอักษร เกินความยาวที่ไฟล์ส่วนใหญ่ใช้ (≤ 100)
- [database_connect_gui.py:15079-15090] `_raise_main_window` ใช้ topmost toggle + `focus_force`; Windows foreground lock อาจทำให้แค่กระพริบ taskbar เมื่อ Connector ไม่ใช่ foreground — ฝั่ง Planning Progress ควรเรียก `AllowSetForegroundWindow(<Connector PID>)` ก่อนส่ง (บันทึกไว้ใน shared contract)
