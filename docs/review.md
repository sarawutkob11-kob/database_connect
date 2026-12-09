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
