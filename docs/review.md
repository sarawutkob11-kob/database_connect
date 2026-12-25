# Code Review — ข้อที่ยังเปิด

> review ฉบับเต็ม Round 27 (T40–T44, ไม่มี 🔴): `git show dd313f3:docs/review.md`
> ตรวจซ้ำ R1–R3 (แก้แล้วทุกข้อ): `git show 5cb8941:docs/review.md`

## สรุป S1 (2026-12-25, โหมดงานเล็ก)
ผ่าน — ข้อใหม่จาก S1: 🔴 0, 🟠 0, 🟡 1, 🟢 1; ปิด 🟡 เดิม 1 ข้อ (ข้อ 🟢 เดิมด้านล่างยังเปิดทั้งหมด ไม่ได้ตรวจซ้ำรอบนี้)
- ยังเข้าเงื่อนไขงานเล็ก: source 1 ไฟล์, ไม่เปลี่ยน API / schema / concurrency
- ทดลองบนไฟล์ชั่วคราวด้วย stub ของ `test_r10` (ไม่ได้กดผ่าน GUI): Stop ก่อนงานแรก, query แรกถูกยกเลิก, Skipped แล้วถูกยกเลิก และทุกงาน Failed โดยไม่ Stop ได้ผลตามเกณฑ์

## 🟡 Medium (ควรแก้)
- S1 [database_connect_gui.py:12074-12077, 645-653] ลบไฟล์ temp ครั้งเดียวโดยไม่ลองซ้ำ ถ้า antivirus / OneDrive ถือไฟล์ที่เพิ่งปิดอยู่ จะเหลือ `<ชื่อ>.<สุ่ม>.tmp.xlsx` ข้างไฟล์ที่เลือก
  - เกิดเมื่อ: กด Stop ก่อนมีงานสำเร็จ แล้วโปรแกรมอื่นล็อก temp ชั่วขณะ. เดิมทางนี้จบด้วย `_replace_export_with_retry` ซึ่งลองซ้ำเพราะเหตุนี้ (คอมเมนต์ที่ 618-619) แต่ตอนนี้การลบเป็นทางจบปกติและไม่มีการลองซ้ำ
  - ผลกระทบ: ไม่ผ่านเกณฑ์ 1 "ไม่มีไฟล์ temp ค้าง" ในกรณีนี้; ไฟล์เดิมยังครบ และ Logs มี "Could not delete temporary file" แต่หน้าต่างผลไม่บอก
  - หลักฐาน: เปิด temp ค้างไว้ตอนลบ ได้ไฟล์ค้าง 1 ไฟล์จริง; ความถี่ที่เกิดกับ OneDrive จริงไม่ได้วัด
  - แนวทางแก้: ลองลบซ้ำเมื่อได้ `PermissionError` ด้วยช่วงรอ `EXPORT_REPLACE_RETRY_DELAYS` เดียวกัน
- [database_connect_gui.py:12043-12064 (เดิม 11734-11736, 11994-11996, 12020-12032)] กด Stop ก่อน Export งานแรกเสร็จ ไฟล์ Excel เดิมที่เลือกทับถูกแทนด้วยไฟล์ที่มีแค่ชีต "Stopped" แล้วยังขึ้น "✅ Export Excel เรียบร้อย" → ปิดแล้ว (S1)
  - เกิดเมื่อ: Export ทับไฟล์เดิม แล้วกด Stop ก่อนมีชีตแรก. โค้ดส่วนนี้มีอยู่ใน HEAD (11600, 11889) แต่เดิมเข้าได้เฉพาะเมื่อกดก่อนเริ่มวนงานแรก; หลัง R3 เข้าได้ตลอดช่วงที่ PostgreSQL รอ pre-ping / `begin` ของงานแรก จึงเจอง่ายขึ้น
  - ผลกระทบ: ผลลัพธ์รอบก่อนในไฟล์นั้นหาย (ผู้ใช้ยืนยันให้เขียนทับแล้วใน dialog และรันใหม่ได้ จึงไม่ใช่ 🔴)
  - หลักฐาน: วิเคราะห์จากโค้ด ไม่ได้กดผ่าน GUI; `test_export` ใน `tests/test_r27_stop_before_send.py` ไม่ได้ตรวจไฟล์ที่ได้
  - แนวทางแก้: ถ้าถูก Stop และยังไม่มีชีต ให้ลบไฟล์ temp ไม่แทนไฟล์เดิม และบอกว่าไม่ได้ export (เปลี่ยนผลที่ผู้ใช้เห็น จึงควรให้ผู้ใช้ตัดสินใจ)

## 🟢 Low (ทางเลือก)
- S1 [database_connect_gui.py:12045-12049] เมื่อ `not_exported` ยังบันทึก workbook ที่จะทิ้งลง temp ถ้าบันทึกไม่ได้ (เช่น ดิสก์เต็ม) ผู้ใช้เห็น "Export Error" แทน "Export Stopped" ทั้งที่แค่กด Stop (ทดลองโดยให้ `save` ล้ม) — ไฟล์เดิมไม่ถูกเปลี่ยนและไม่มี temp ค้าง — ข้ามการบันทึกเมื่อ `not_exported` ซึ่งตัดชีตเปล่าที่ 12045-12047 ออกได้ด้วย
- [database_connect_gui.py:8402-8442] (มีอยู่ก่อน R3) SELECT บน PostgreSQL ที่ server ตัด connection ระหว่างรอคำตอบ `begin` ของ connection ใหม่: รอบนั้น fail ตามปกติ แต่รอบถัดไป fail อีกหนึ่งครั้งด้วย `ConnectionAbortedError` แล้วรอบที่สามใช้ได้
  - สาเหตุ: ยังไม่อยู่ใน transaction `rollback()` ของ pg8000 จึงไม่ทำอะไร connection ที่ตายกลับเข้า pool; pre-ping รอบถัดไปได้ `OSError` ตรง ๆ จาก pg8000 ซึ่ง SQLAlchemy ไม่นับเป็น connection หลุด
  - หลักฐาน: fake server ให้ผลเหมือนกันทั้ง HEAD และโค้ดปัจจุบัน; ถ้าตัดระหว่าง SELECT เอง, เป็น UPDATE หรือถูก reset ตอนว่าง รอบถัดไปใช้ได้ทันที
  - แนวทางแก้: เมื่อ `cursor.execute` ล้มด้วย "network error" ให้ `raw_connection.invalidate()` ก่อนคืน
- [database_connect_gui.py:385-393, 411-413] (ใหม่ จาก R1) ทุกครั้งที่ Stop ต้องตัด connection (AC-71) event "checkin" ไปตั้งเวลาบน socket ที่ปิดแล้ว จึงมี warning `PostgreSQL socket timeout not changed (OSError)` ใน stderr — ไม่มี error หลุดออกมา และ connection นั้นไม่ถูกใช้ซ้ำ (ทดลองแล้ว) แต่อาจทำให้คนอ่าน log เข้าใจผิด — ข้ามเมื่อ `sock.fileno() == -1`
- [database_connect_gui.py:8161] ตั้ง `_connecting = True` ก่อน `Thread.start()` โดยไม่จับ `RuntimeError` (thread หมด) — `_connecting` ค้างจนต้องปิดโปรแกรม (ปิดได้โดยไม่ถาม) — ส่ง `ConnectFailure(error)` ลง `results` แล้ว poll ตามปกติ แบบเดียวกับที่ `_cancel_pg_queries` จัดการแล้ว
- [pg_session.py:230-232] คำสั่งยกเลิกได้ `true` แต่คำสั่งเดิมจบสำเร็จเอง ยังได้ `CANCELLED` — Logs ขึ้น "cancelled 1 running query(ies)" คู่กับ "Statement Executed Successfully" ทั้งที่ข้อมูล commit แล้ว (จำลองได้ด้วย fake server; ของจริงเป็นช่วงสั้นมาก และผลของคำสั่งยังรายงานถูก) — ให้ผู้ใช้ยึดผลของคำสั่ง หรือเพิ่มข้อความว่าให้ดูผลด้านล่าง
  - ช่องที่เหลือจาก R3 ให้อาการเดียวกัน: Stop หลังการเช็คครั้งสุดท้าย (database_connect_gui.py:8510) แล้วคำสั่งยกเลิกถึง server ก่อนตัวคำสั่ง คำสั่งจึงรันจนจบและ commit (ถ้าเกิน 10 s จะถูกตัด connection). วัดบน 127.0.0.1: ส่งคำสั่งใช้ median 0.09 ms สูงสุด 0.56 ms แต่คำสั่งยกเลิกต้อง login ใหม่ก่อน อย่างน้อย 15 ms; เกิดได้เมื่อหน่วงการส่งเอง 50 ms ขึ้นไป แต่ไม่เกิดที่ 5 ms — ยอมรับได้
- [pg_session.py:73-79] connection ยกเลิกใช้ IP เดิม แต่ถ้า IP นั้นเป็น load balancer ที่กระจายไปหลาย server อาจไปคนละเครื่อง แล้ว pid เดียวกันเป็น session อื่นของ user เดียวกัน (วิเคราะห์จากโค้ด ไม่ได้ทดลอง; โอกาสต่ำ) — CancelRequest ของ protocol มี secret key กันกรณีนี้ แต่ต้องแก้ AC-69 ที่ระบุ `pg_cancel_backend`
- [pg_session.py:194-198] (รู้แล้ว) เหตุผลการตัดอาจเป็น "(timed out)" แทน "(no answer within 10 s)" เพราะ timeout ของ socket กับเวลารอรวมเท่ากันที่ 10 s — ความหมายเดียวกัน; แปลง `TimeoutError` เป็นข้อความเดียวกันได้
- [database_connect_gui.py:8162] (รู้แล้ว) ป้าย "⏳ Connecting..." แสดงเป็นสีแดง ทั้งที่โค้ดตั้ง `#f39c12` — อาจดูเหมือน error ชั่วขณะ
- [database_connect_gui.py:5141] (รู้แล้ว) Edit Job บันทึกด้วย `self.saved_jobs[job_idx]` — ไม่พบทางที่รายการเปลี่ยนขณะ dialog เปิด เพราะ dialog เป็น modal และรอบนี้คืน grab หลัง dialog error แล้ว; ถ้าจะกันให้เก็บ object ของ job แทนลำดับ

# ข้อที่ยังเปิดจาก review ก่อนหน้า

> review ฉบับเต็ม: Round 26 `git show 6edc0d8:docs/review.md`, T37–T39 `git show fe64c17:docs/review.md`

## 🟢 จาก review T37–T39 (ทางเลือก)
- [database_connect_gui.py:385-393] Robot/test ที่ส่ง engine SQLite ภายใต้ db_type "PostgreSQL" จะได้ warning `socket timeout not changed (AttributeError)` ทุก connection ใหม่ใน stderr (QA บันทึกไว้แล้ว) — ไม่กระทบผล, ถ้ารำคาญให้เช็ค `engine.dialect.driver == "pg8000"` ก่อน listen
- [tests/test_t37_pg_socket_timeout.py:168-173, tests/test_t38_*.py time assert < 0.5 s] `test_without_the_reset_the_slow_query_fails` ทิ้ง socket ที่ timed out ไว้ (ResourceWarning ตอนรัน) และ assert เวลา < 0.5 s อาจสุ่ม fail บนเครื่องที่โหลดหนัก (วัดจริง ~0.06 s จึงเผื่อ ~8 เท่า) — ยอมรับได้; ถ้าเจอ flaky ให้ขยายเพดานหรือวัด min ของหลายรอบ
> review Round 26 ฉบับเต็ม (🔴 0; 🟡 2 แก้แล้วใน T34/T35) ดู `git show 6edc0d8:docs/review.md`; ฉบับก่อนหน้า `git show 8bb7848:docs/review.md`

## 🟢 Suggestion (ทางเลือก)
- [database_connect_gui.py:157, 205, 391, 1148, 7335, 7341, 7373, 7906, 8892, 8927, 9094, 9116, 10184; handoff_gui.py:338] เรียก `logging.getLogger("database_connect_gui")` ซ้ำ ~10 จุด (บางจุดยังมี `import logging` ในฟังก์ชันเก่า `log_suppressed`/`_discard_session_connection`) — ใช้ `_LOG = logging.getLogger(__name__ or "database_connect_gui")` ระดับโมดูลตัวเดียว (ระวังชื่อ logger ต้องคงเดิมเพราะ test จับชื่อนี้)
- [database_connect_gui.py:7735 `_execute_query_background(debug_mode=None)`] พารามิเตอร์ `debug_mode` ไม่ถูกใช้แล้ว (docstring บอก "kept for callers") — ลบใน round ถัดไปพร้อมปรับผู้เรียก/test ที่ส่งค่านี้
- [database_connect_gui.py:12929 `_drop_unrenderable_in_bindings`] ถ้า `sql_template` ใน `saved_jobs.json` ไม่ใช่ str (ไฟล์ถูกแก้มือ) และมี binding IN-list, `_detect_sql_in_lists_ex` จะ raise `TypeError` ตอนเปิด Edit Job/Edit Script (เดิมเปิด dialog ได้) — กรณีหายาก; ถ้าจะกัน ให้ `_excel_state_from_job` คืน `query, {}, None` เมื่อ template ไม่ใช่ str
- [database_connect_gui.py:7903 `on_query_error_enhanced` except] mask ด้วยรหัสผ่านของ `self.engine` ปัจจุบัน ไม่ใช่ engine ของการรันที่ล้ม (ถ้าผู้ใช้ Connect ใหม่ระหว่างรัน รหัสผ่านอาจไม่ match) — exception ตรงนี้มาจากโค้ด Tk ของ handler โอกาสมีรหัสผ่านต่ำมาก และ `redact_secrets` ยัง mask รูป URL/PWD= อยู่; ถ้าจะให้แน่นให้ส่ง password ของรันมากับ `error_details` (ไม่ใช่ค่าใน dict ที่เก็บไว้ retry)
- [tests/test_r26_ctrl_key_characterization.py:407-445, robot_tests/DBConnectorLibrary.py:1368-1396] `LoadKeyboardLayoutW(..., KLF_ACTIVATE)` โหลด layout ไทยเข้า session ของผู้ใช้โดยไม่ `UnloadKeyboardLayout` — เครื่องที่ไม่ได้ติดตั้งภาษาไทยจะเห็นภาษาไทยโผล่ในแถบภาษาหลังรัน test; restore ทำแค่ `ActivateKeyboardLayout(previous)` — พิจารณา unload เมื่อเป็นคนโหลดเอง (เช็คจาก `GetKeyboardLayoutList` ก่อนโหลด)
- [tests/test_r8_load_jobs_writeback.py:1033-1037 `_LogPane.insert`] `except Exception: pass` ใน stub กลืน error ของ stdout ที่ patch ไว้ — ถ้า test ตั้งใจจำลอง console เสีย (cp874) ให้เขียน comment ว่าทำไม หรือใช้ list แยกแทนการเขียนลง `sys.stdout`

## ข้อเปิดจาก review เดิม (ยังไม่ทำ — ยังไม่กำหนดรอบ)
- D1 แตก `__init__` (~1,200 บรรทัด) เป็น `_build_*()`
- D2 แตก dialog ยักษ์ (`show_enhanced_table_data_selection_dialog` ยังไม่มี test, `load_excel_template_dialog`, `export_jobs_to_excel`, `show_script_groups_dialog`, `show_reset_parameter_dialog`, `list_tables` indent 15 ระดับ)
- D3 รวม debounce/search/values canvas ที่ซ้ำระหว่าง reset dialog กับ Excel dialog
- D4 [handoff_gui.py] contract ของ `HandoffGlueMixin` เป็น `typing.Protocol` + init state `_handoff_*` ใน `start_handoff_listener`
- นอก scope ที่ตัดสินแล้ว: สี hex / font `"Arial"` ที่ไม่ map 1:1 กับ `UI[...]`, type hints ครบ 100%
