# Code Review — 2026-12-25 (Round 27: T40–T44, AC-52 ถึง AC-76)

## สรุป
**ผ่าน (ไม่มี 🔴)** — 🔴 0, 🟠 1, 🟡 2, 🟢 6 (นับเฉพาะรอบนี้ ข้อเปิดเดิมอยู่ด้านล่าง)

ขอบเขต: `git diff f9ebd2e` (b2789dd, 802d1b1 และ T44 ใน working tree) กับ `tests/test_t44_tables_stop.py`. ทดลองกับ fake server ในโฟลเดอร์ temp ไม่ได้ต่อ database จริง. AC-62 และ AC-75 ยังรอตรวจมือ

## 🔴 Critical (ต้องแก้ก่อน merge)
- ไม่มี

## 🟠 High (ผู้ใช้ตัดสินใจตอนอนุมัติ)
- [database_connect_gui.py:395-408, 936-944, 8603-8616, 8863-8898] Stop หยุดงาน PostgreSQL ที่ค้างในช่วง pre-ping ไม่ได้ และช่วงนี้ไม่มีเพดานเวลา
  - เกิดเมื่อ: Connect สำเร็จแล้วปล่อยว่าง ต่อมา server หรือ pooler ยังรับข้อมูลแต่ไม่ตอบ (เช่น pooler ค้าง) แล้วกด Run / Job / Export / Tables. SQLAlchemy ส่ง pre-ping (`begin transaction`, `;`) **ก่อน** event "checkout" จึงยังไม่มี `PgQuery` และ `unblock_pg_socket` ล้าง timeout ไปแล้ว
  - ผลกระทบ: งานค้างไม่มีกำหนด, Stop ขึ้น "This database driver cannot cancel…" โดยไม่ยกเลิกหรือตัด, ทุกปุ่มถูกล็อก ทางออกคือปิดโปรแกรม. ถ้าเครือข่ายหลุดจริง (ไม่มี ACK) TCP จะล้มเองในที่สุด จึงไม่ค้างถาวร
  - หลักฐาน: fake server ที่ตอบช้า 6 s ต่อคำสั่ง เพดาน 1 s: checkout รอ 18 s และ `_pg_queries` กับ `_active_db_connections` ว่างระหว่างรอ. `docs/design.md` หัวข้อความเสี่ยงเขียนว่าช่วงก่อน checkout มีเพดาน 10 s ซึ่งจริงเฉพาะการต่อ connection ใหม่
  - แนวทางแก้: ใน `unblock_pg_socket` ตั้ง `PG_RESPONSE_TIMEOUT_S` ที่ event "checkin" (ข้ามเมื่อ connection เป็น `None`) และล้างที่ event "checkout" ซึ่งยิงหลัง pre-ping. ลองแล้ว: จบด้วย `TimeoutError` ที่ 1 s และครั้งถัดไปได้ connection ใหม่ที่ไม่มีเพดาน

## 🟡 Medium (ควรแก้)
- [database_connect_gui.py:8893-8898] (รู้แล้ว) Stop บน PostgreSQL ตอนไม่มี query ที่ checkout อยู่ (เช่น Tables ระหว่างสอง query หรือกำลัง login) ขึ้น "This database driver cannot cancel a running query, so the current one finishes first" ซึ่งไม่จริงแล้ว — ผู้ใช้เข้าใจว่า Stop ใช้กับ PostgreSQL ไม่ได้ — ใช้ข้อความ "remaining jobs are skipped" อย่างเดียวเมื่อ engine เป็น pg8000
- [.gitignore:18] ignore เฉพาะ `robot_tests/results/` แต่มี `robot_tests/results_r27_*` และ `results_r37*` 9 โฟลเดอร์ (ประมาณ 30 MB) เป็น untracked; `log.html`, `output.xml`, `report.html` มี path ที่มีชื่อผู้ใช้ Windows — `git add -A` ตอน commit จะส่งชื่อและไฟล์ผลลัพธ์ขึ้น remote — เปลี่ยนเป็น `robot_tests/results*/` ก่อน commit

## 🟢 Low (ทางเลือก)
- [database_connect_gui.py:8124-8131] ตั้ง `_connecting = True` ก่อน `Thread.start()` โดยไม่จับ `RuntimeError` (thread หมด) — `_connecting` ค้างจนต้องปิดโปรแกรม (ปิดได้โดยไม่ถาม) — ส่ง `ConnectFailure(error)` ลง `results` แล้ว poll ตามปกติ แบบเดียวกับที่ `_cancel_pg_queries` จัดการแล้ว
- [pg_session.py:230-232] คำสั่งยกเลิกได้ `true` แต่คำสั่งเดิมจบสำเร็จเอง ยังได้ `CANCELLED` — Logs ขึ้น "cancelled 1 running query(ies)" คู่กับ "Statement Executed Successfully" ทั้งที่ข้อมูล commit แล้ว (จำลองได้ด้วย fake server; ของจริงเป็นช่วงสั้นมาก และผลของคำสั่งยังรายงานถูก) — ให้ผู้ใช้ยึดผลของคำสั่ง หรือเพิ่มข้อความว่าให้ดูผลด้านล่าง
- [pg_session.py:73-79] connection ยกเลิกใช้ IP เดิม แต่ถ้า IP นั้นเป็น load balancer ที่กระจายไปหลาย server อาจไปคนละเครื่อง แล้ว pid เดียวกันเป็น session อื่นของ user เดียวกัน (วิเคราะห์จากโค้ด ไม่ได้ทดลอง; โอกาสต่ำ) — CancelRequest ของ protocol มี secret key กันกรณีนี้ แต่ต้องแก้ AC-69 ที่ระบุ `pg_cancel_backend`
- [pg_session.py:194-198] (รู้แล้ว) เหตุผลการตัดอาจเป็น "(timed out)" แทน "(no answer within 10 s)" เพราะ timeout ของ socket กับเวลารอรวมเท่ากันที่ 10 s — ความหมายเดียวกัน; แปลง `TimeoutError` เป็นข้อความเดียวกันได้
- [database_connect_gui.py:8125] (รู้แล้ว) ป้าย "⏳ Connecting..." แสดงเป็นสีแดง ทั้งที่โค้ดตั้ง `#f39c12` — อาจดูเหมือน error ชั่วขณะ
- [database_connect_gui.py:5110] (รู้แล้ว) Edit Job บันทึกด้วย `self.saved_jobs[job_idx]` — ไม่พบทางที่รายการเปลี่ยนขณะ dialog เปิด เพราะ dialog เป็น modal และรอบนี้คืน grab หลัง dialog error แล้ว; ถ้าจะกันให้เก็บ object ของ job แทนลำดับ

## จุดที่ขอให้เน้น — ผลตรวจ
- **Thread / สถานะ:** `_connect_worker` และ `pg_session` ไม่รู้จัก Tk; `_connecting` และ `_cancelling` คืนทุกทางออกที่ตรวจ ยกเว้น 🟢 ข้อแรก
- **Profile / engine:** ค่าทั้งหมดถูกเก็บตอนกด Connect; ทางเข้าที่รันงานหรือเปลี่ยน Profile ผ่าน `_is_busy()`; engine, `ConnectionInfo` และรหัสผ่านเปลี่ยนพร้อมกันใน `_replace_engine`
- **ยกเลิกไม่โดน query อื่น:** `PgQuery` สร้างใหม่ทุก checkout, ปิดสิทธิ์ส่งใต้ lock, record ที่ไม่รู้ผลถูก soft-invalidate, งานใหม่ถูกกันจนยกเลิกจบ
- **การตัด:** `sever` กับ `mark_finished` ใช้ lock เดียวกัน; record ถูก invalidate ก่อนปิด socket จึงไม่ถูกใช้ซ้ำ; มีคำเตือน INSERT/UPDATE ทุกครั้งที่ตัดจริง
- **รหัสผ่าน:** ข้อความ error, เหตุผลการตัด และ repr ของ `ConnectRequest` ไม่มีรหัสผ่าน
- **Tables:** ตัดสินผลที่ `finish()` จุดเดียว, event ใหม่ทุกการรัน, `temp_engine` ถูก dispose ใน `finally`
- **Test:** AC อัตโนมัติมี test ที่ assert ผลจริง; ที่ขาดคือ server เงียบตอน pre-ping (🟠)

---

# ข้อที่ยังเปิดจาก review ก่อนหน้า

> review ฉบับเต็ม: Round 26 `git show 6edc0d8:docs/review.md`, T37–T39 `git show fe64c17:docs/review.md`

## 🟢 จาก review T37–T39 (ทางเลือก)
- [database_connect_gui.py:400] Robot/test ที่ส่ง engine SQLite ภายใต้ db_type "PostgreSQL" จะได้ warning `socket timeout not changed (AttributeError)` ทุก connection ใหม่ใน stderr (QA บันทึกไว้แล้ว) — ไม่กระทบผล, ถ้ารำคาญให้เช็ค `engine.dialect.driver == "pg8000"` ก่อน listen
- [tests/test_t37_pg_socket_timeout.py:168-173, tests/test_t38_*.py time assert < 0.5 s] `test_without_the_reset_the_slow_query_fails` ทิ้ง socket ที่ timed out ไว้ (ResourceWarning ตอนรัน) และ assert เวลา < 0.5 s อาจสุ่ม fail บนเครื่องที่โหลดหนัก (วัดจริง ~0.06 s จึงเผื่อ ~8 เท่า) — ยอมรับได้; ถ้าเจอ flaky ให้ขยายเพดานหรือวัด min ของหลายรอบ
> review Round 26 ฉบับเต็ม (🔴 0; 🟡 2 แก้แล้วใน T34/T35) ดู `git show 6edc0d8:docs/review.md`; ฉบับก่อนหน้า `git show 8bb7848:docs/review.md`

## 🟢 Suggestion (ทางเลือก)
- [database_connect_gui.py:156, 204, 390, 1117, 7304, 7310, 7342, 7869, 8801, 8836, 8996, 9018, 10075; handoff_gui.py:338] เรียก `logging.getLogger("database_connect_gui")` ซ้ำ ~10 จุด (บางจุดยังมี `import logging` ในฟังก์ชันเก่า `log_suppressed`/`_discard_session_connection`) — ใช้ `_LOG = logging.getLogger(__name__ or "database_connect_gui")` ระดับโมดูลตัวเดียว (ระวังชื่อ logger ต้องคงเดิมเพราะ test จับชื่อนี้)
- [database_connect_gui.py:7704 `_execute_query_background(debug_mode=None)`] พารามิเตอร์ `debug_mode` ไม่ถูกใช้แล้ว (docstring บอก "kept for callers") — ลบใน round ถัดไปพร้อมปรับผู้เรียก/test ที่ส่งค่านี้
- [database_connect_gui.py:12792 `_drop_unrenderable_in_bindings`] ถ้า `sql_template` ใน `saved_jobs.json` ไม่ใช่ str (ไฟล์ถูกแก้มือ) และมี binding IN-list, `_detect_sql_in_lists_ex` จะ raise `TypeError` ตอนเปิด Edit Job/Edit Script (เดิมเปิด dialog ได้) — กรณีหายาก; ถ้าจะกัน ให้ `_excel_state_from_job` คืน `query, {}, None` เมื่อ template ไม่ใช่ str
- [database_connect_gui.py:7776 `on_query_error_enhanced` except] mask ด้วยรหัสผ่านของ `self.engine` ปัจจุบัน ไม่ใช่ engine ของการรันที่ล้ม (ถ้าผู้ใช้ Connect ใหม่ระหว่างรัน รหัสผ่านอาจไม่ match) — exception ตรงนี้มาจากโค้ด Tk ของ handler โอกาสมีรหัสผ่านต่ำมาก และ `redact_secrets` ยัง mask รูป URL/PWD= อยู่; ถ้าจะให้แน่นให้ส่ง password ของรันมากับ `error_details` (ไม่ใช่ค่าใน dict ที่เก็บไว้ retry)
- [tests/test_r26_ctrl_key_characterization.py:407-445, robot_tests/DBConnectorLibrary.py:1368-1396] `LoadKeyboardLayoutW(..., KLF_ACTIVATE)` โหลด layout ไทยเข้า session ของผู้ใช้โดยไม่ `UnloadKeyboardLayout` — เครื่องที่ไม่ได้ติดตั้งภาษาไทยจะเห็นภาษาไทยโผล่ในแถบภาษาหลังรัน test; restore ทำแค่ `ActivateKeyboardLayout(previous)` — พิจารณา unload เมื่อเป็นคนโหลดเอง (เช็คจาก `GetKeyboardLayoutList` ก่อนโหลด)
- [tests/test_r8_load_jobs_writeback.py:1033-1037 `_LogPane.insert`] `except Exception: pass` ใน stub กลืน error ของ stdout ที่ patch ไว้ — ถ้า test ตั้งใจจำลอง console เสีย (cp874) ให้เขียน comment ว่าทำไม หรือใช้ list แยกแทนการเขียนลง `sys.stdout`

## ข้อเปิดจาก review เดิม (ยังไม่ทำ — เลื่อนไป Round 27 ตาม Q4)
- D1 แตก `__init__` (~1,200 บรรทัด) เป็น `_build_*()`
- D2 แตก dialog ยักษ์ (`show_enhanced_table_data_selection_dialog` ยังไม่มี test, `load_excel_template_dialog`, `export_jobs_to_excel`, `show_script_groups_dialog`, `show_reset_parameter_dialog`, `list_tables` indent 15 ระดับ)
- D3 รวม debounce/search/values canvas ที่ซ้ำระหว่าง reset dialog กับ Excel dialog
- D4 [handoff_gui.py] contract ของ `HandoffGlueMixin` เป็น `typing.Protocol` + init state `_handoff_*` ใน `start_handoff_listener`
- นอก scope ที่ตัดสินแล้ว: สี hex / font `"Arial"` ที่ไม่ map 1:1 กับ `UI[...]`, type hints ครบ 100%
