# Code Review — ข้อที่ยังเปิด (🟢 เท่านั้น ไม่มี 🔴 / 🟠 / 🟡)

> review ฉบับเต็มของ X1–X5, B1, B2, S2: `git show 5f2df13:docs/review.md`

## 🟢 รอบ X1–X5, B1, B2, S2
- S2 [database_connect_gui.py:12896-12902, 15161-15164] (เหลือจากข้อ X1 และ X2 เดิม) ตอนปิดโปรแกรม ถ้าแทนไฟล์ Excel ไม่ได้เพราะถูกล็อก หรือ CSV ไม่หยุดใน 5 s แอปบอกผ่าน `logging` ซึ่งไม่มี handler; exe ที่ build ด้วย `--windowed` ไม่มี stderr ข้อความจึงหาย (ทดลองด้วย `sys.stderr = None`) — `*.tmp.xlsx` / `*.tmp.csv` ที่มีข้อมูล query ค้างข้างไฟล์ปลายทางโดยผู้ใช้ไม่รู้; ไฟล์เดิมไม่เสีย — เขียนลงไฟล์ run log หรือแสดง messagebox ก่อนปิด
- B1/B2 [sql_reset.py:31-33, 126-138] บน MySQL ค่าที่มีขึ้นบรรทัดใหม่ หรือ `*/` `/*` ภายใน `/*! ... */` หรือหลัง `--` ที่ไม่เว้นวรรค ถูกเปลี่ยนเป็นช่องว่าง ทั้งที่ server รันส่วนนั้นเป็นโค้ด จึงค้นหาคนละค่าโดยไม่เตือน (ทดลอง render `--{X}` แล้ว) — เป็นทางที่เลือกไว้เพื่อกันค่าหลุดจาก comment และโอกาสต่ำมาก; ยอมรับได้
- X2 [database_connect_gui.py:830-852] ไฟล์ชั่วคราวของทุกชีตอยู่ใน `%TEMP%` พร้อมกันแบบไม่บีบอัด จึงใช้พื้นที่ drive ของ `%TEMP%` มากกว่าเดิม (วิเคราะห์จากโค้ด) — ถ้าเต็ม export ทั้งไฟล์ล้มพร้อมข้อความ "No space left" แต่ไม่บอกว่าเป็น drive ไหน; ไฟล์เดิมไม่เสีย — เติมตำแหน่ง `%TEMP%` ในข้อความ หรือยอมรับ
- X2 [tests/test_x2_export_excel_characterization.py:802-803, tests/test_r4_excel_row_limit.py:49] ขาดบรรทัดว่างระหว่าง method และมีบรรทัดยาว 102 ตัว (กำหนด 100); `tests/test_s2_small_items.py:205-207` ก็ไม่ตรง black — จัดรูปแบบด้วย black (`-l 100`)

> review ฉบับเต็ม Round 27 (T40–T44, ไม่มี 🔴): `git show dd313f3:docs/review.md`
> ตรวจซ้ำ R1–R3 (แก้แล้วทุกข้อ): `git show 5cb8941:docs/review.md`
> S1 (🟡 แก้แล้วใน R4): `git show 704c8ef:docs/review.md`

## 🟢 Low (ทางเลือก)
- [pg_session.py:230-232] คำสั่งยกเลิกได้ `true` แต่คำสั่งเดิมจบสำเร็จเอง ยังได้ `CANCELLED` — Logs ขึ้น "cancelled 1 running query(ies)" คู่กับ "Statement Executed Successfully" ทั้งที่ข้อมูล commit แล้ว (จำลองได้ด้วย fake server; ของจริงเป็นช่วงสั้นมาก และผลของคำสั่งยังรายงานถูก) — ให้ผู้ใช้ยึดผลของคำสั่ง หรือเพิ่มข้อความว่าให้ดูผลด้านล่าง
  - ช่องที่เหลือจาก R3 ให้อาการเดียวกัน: Stop หลังการเช็คครั้งสุดท้าย (database_connect_gui.py:8510) แล้วคำสั่งยกเลิกถึง server ก่อนตัวคำสั่ง คำสั่งจึงรันจนจบและ commit (ถ้าเกิน 10 s จะถูกตัด connection). วัดบน 127.0.0.1: ส่งคำสั่งใช้ median 0.09 ms สูงสุด 0.56 ms แต่คำสั่งยกเลิกต้อง login ใหม่ก่อน อย่างน้อย 15 ms; เกิดได้เมื่อหน่วงการส่งเอง 50 ms ขึ้นไป แต่ไม่เกิดที่ 5 ms — ยอมรับได้
- [pg_session.py:73-79] connection ยกเลิกใช้ IP เดิม แต่ถ้า IP นั้นเป็น load balancer ที่กระจายไปหลาย server อาจไปคนละเครื่อง แล้ว pid เดียวกันเป็น session อื่นของ user เดียวกัน (วิเคราะห์จากโค้ด ไม่ได้ทดลอง; โอกาสต่ำ) — CancelRequest ของ protocol มี secret key กันกรณีนี้ แต่ต้องแก้ AC-69 ที่ระบุ `pg_cancel_backend`
- [pg_session.py:194-198] (รู้แล้ว) เหตุผลการตัดอาจเป็น "(timed out)" แทน "(no answer within 10 s)" เพราะ timeout ของ socket กับเวลารอรวมเท่ากันที่ 10 s — ความหมายเดียวกัน; แปลง `TimeoutError` เป็นข้อความเดียวกันได้
- [database_connect_gui.py:5951] (รู้แล้ว) Edit Job บันทึกด้วย `self.saved_jobs[job_idx]` — ไม่พบทางที่รายการเปลี่ยนขณะ dialog เปิด เพราะ dialog เป็น modal และรอบนี้คืน grab หลัง dialog error แล้ว; ถ้าจะกันให้เก็บ object ของ job แทนลำดับ

# ข้อที่ยังเปิดจาก review ก่อนหน้า

> review ฉบับเต็ม: Round 26 `git show 6edc0d8:docs/review.md`, T37–T39 `git show fe64c17:docs/review.md`

## 🟢 จาก review T37–T39 (ทางเลือก)
- [database_connect_gui.py:393-402, 416-425] Robot/test ที่ส่ง engine SQLite ภายใต้ db_type "PostgreSQL" จะได้ warning `socket timeout not changed (AttributeError)` ทุก connection ใหม่ใน stderr (QA บันทึกไว้แล้ว) — ไม่กระทบผล, ถ้ารำคาญให้เช็ค `engine.dialect.driver == "pg8000"` ก่อน listen
- [tests/test_t37_pg_socket_timeout.py:168-173, tests/test_t38_*.py time assert < 0.5 s] `test_without_the_reset_the_slow_query_fails` ทิ้ง socket ที่ timed out ไว้ (ResourceWarning ตอนรัน) และ assert เวลา < 0.5 s อาจสุ่ม fail บนเครื่องที่โหลดหนัก (วัดจริง ~0.06 s จึงเผื่อ ~8 เท่า) — ยอมรับได้; ถ้าเจอ flaky ให้ขยายเพดานหรือวัด min ของหลายรอบ
> review Round 26 ฉบับเต็ม (🔴 0; 🟡 2 แก้แล้วใน T34/T35) ดู `git show 6edc0d8:docs/review.md`; ฉบับก่อนหน้า `git show 8bb7848:docs/review.md`

## 🟢 Suggestion (ทางเลือก)
- [database_connect_gui.py:157, 205, 391, 1148, 7335, 7341, 7373, 7906, 8892, 8927, 9094, 9116, 10184; handoff_gui.py:338] เรียก `logging.getLogger("database_connect_gui")` ซ้ำ ~10 จุด (บางจุดยังมี `import logging` ในฟังก์ชันเก่า `log_suppressed`/`_discard_session_connection`) — ใช้ `_LOG = logging.getLogger(__name__ or "database_connect_gui")` ระดับโมดูลตัวเดียว (ระวังชื่อ logger ต้องคงเดิมเพราะ test จับชื่อนี้)
- [database_connect_gui.py:8545 `_execute_query_background(debug_mode=None)`] พารามิเตอร์ `debug_mode` ไม่ถูกใช้แล้ว (docstring บอก "kept for callers") — ลบใน round ถัดไปพร้อมปรับผู้เรียก/test ที่ส่งค่านี้
- [database_connect_gui.py:8716 `on_query_error_enhanced` except] mask ด้วยรหัสผ่านของ `self.engine` ปัจจุบัน ไม่ใช่ engine ของการรันที่ล้ม (ถ้าผู้ใช้ Connect ใหม่ระหว่างรัน รหัสผ่านอาจไม่ match) — exception ตรงนี้มาจากโค้ด Tk ของ handler โอกาสมีรหัสผ่านต่ำมาก และ `redact_secrets` ยัง mask รูป URL/PWD= อยู่; ถ้าจะให้แน่นให้ส่ง password ของรันมากับ `error_details` (ไม่ใช่ค่าใน dict ที่เก็บไว้ retry)
- [tests/test_r26_ctrl_key_characterization.py:407-445, robot_tests/DBConnectorLibrary.py:1368-1396] `LoadKeyboardLayoutW(..., KLF_ACTIVATE)` โหลด layout ไทยเข้า session ของผู้ใช้โดยไม่ `UnloadKeyboardLayout` — เครื่องที่ไม่ได้ติดตั้งภาษาไทยจะเห็นภาษาไทยโผล่ในแถบภาษาหลังรัน test; restore ทำแค่ `ActivateKeyboardLayout(previous)` — พิจารณา unload เมื่อเป็นคนโหลดเอง (เช็คจาก `GetKeyboardLayoutList` ก่อนโหลด)
- [tests/test_r8_load_jobs_writeback.py:1033-1037 `_LogPane.insert`] `except Exception: pass` ใน stub กลืน error ของ stdout ที่ patch ไว้ — ถ้า test ตั้งใจจำลอง console เสีย (cp874) ให้เขียน comment ว่าทำไม หรือใช้ list แยกแทนการเขียนลง `sys.stdout`

## ข้อเปิดจาก review เดิม (ยังไม่ทำ — ยังไม่กำหนดรอบ)
- D1 แตก `__init__` (~1,200 บรรทัด) เป็น `_build_*()`
- D2 แตก dialog ยักษ์ (`show_enhanced_table_data_selection_dialog` ยังไม่มี test, `load_excel_template_dialog`, `export_jobs_to_excel`, `show_script_groups_dialog`, `show_reset_parameter_dialog`, `list_tables` indent 15 ระดับ)
- D3 รวม debounce/search/values canvas ที่ซ้ำระหว่าง reset dialog กับ Excel dialog
- D4 [handoff_gui.py] contract ของ `HandoffGlueMixin` เป็น `typing.Protocol` + init state `_handoff_*` ใน `start_handoff_listener`
- นอก scope ที่ตัดสินแล้ว: สี hex / font `"Arial"` ที่ไม่ map 1:1 กับ `UI[...]`, type hints ครบ 100%
