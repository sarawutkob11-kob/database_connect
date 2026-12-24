# Code Review — ข้อที่ยังเปิด

## Review T37–T39 — 2026-12-24

### สรุป
ผ่าน — 🔴 0, 🟡 0, 🟢 5 (เทียบ `git diff HEAD -- database_connect_gui.py` + test ใหม่ 5 ไฟล์; รัน 5 ไฟล์นี้ Ran 34 OK)
- T37 `unblock_pg_socket` (:373): ใช้ `_usock` ของ pg8000 1.31.5 ตรงกับ source จริง (`_make_socket` คืน socket/SSLSocket ที่ `makefile()` อ่านผ่าน จึง `settimeout(None)` มีผลกับการอ่านทุกครั้ง); `insert=True` ทำให้รันก่อน query ตอน initialize ของ dialect; ครบทั้ง 3 `create_engine` (มี test AST กัน); ถ้า attribute หายจะ log ชื่อ exception อย่างเดียว ไม่มี URL/รหัสผ่าน และกลับไปพฤติกรรมเดิม (fail-safe ไม่ crash); connect ยังจำกัด 10 s; DB อื่นไม่แตะ
- T38 `highlight_sql` (:823): ลำดับ rule/tag และ priority เหมือนเดิม, ช่วงคู่ต่อ chunk ถูก (2000 เป็นเลขคู่), รันบน main thread ใน poll เดิม; หลัง emoji ใช้ `line.0+Nc` จึงถูกทั้ง Tk ที่นับ emoji 1 หรือ 2 คอลัมน์; fuzz 3,000 กรณีเทียบ implementation เดิมครอบคลุมดี
- T39 `style_export_cells` (:647): key = 9 ฟิลด์ของ `StyleArray` + number_format ครบทุกอย่างที่ setter เปลี่ยน, border คงที่ต่อการเรียก, cache ต่อชีต (index ของ workbook เดียวกัน), `copy.copy` ให้ array แยกต่อเซลล์ (มี test), `_style is None` (openpyxl สร้าง cell โดยไม่มี style array) map เป็น `b""` ถูก, attribute หายจะ fallback ทีละเซลล์; test เทียบทุกไบต์ของ `styles.xml`/ชีตกับลูปเดิม — ผลที่ผู้ใช้เห็นไม่เปลี่ยน
- ไม่มีโค้ด worker แตะ widget เพิ่ม, ไม่มี `except` กว้างที่กลืนเงียบ (T37 จับเฉพาะ `AttributeError`/`OSError` และ log)

### 🔴 Critical
- ไม่มี

### 🟡 Medium
- ไม่มี

### 🟢 Low (ทางเลือก)
- [database_connect_gui.py:386] `import logging` ซ้ำในฟังก์ชัน ทั้งที่ import ระดับโมดูลแล้ว (:10) — ลบได้ (รวมกับข้อ logger ตัวเดียวด้านล่าง)
- [database_connect_gui.py:373-393 + stop_running_queries :8708] tradeoff ที่ผู้ใช้ตกลงแล้ว: query PostgreSQL ไม่มีเพดานเวลาอีก และ Stop ยกเลิก query PG ไม่ได้ (pg8000 ไม่มี `cancel`) — ถ้าเครือข่ายหลุดกลางคำสั่ง/แถว lock ค้าง ปุ่ม Stop แค่ข้ามงานถัดไป ต้องรอ TCP ล้มเอง; ถ้าต้องการ ให้เพิ่ม cancel ของ PG (เปิด connection ใหม่ส่ง `pg_cancel_backend(pid)`) ใน Round 27 คู่กับ Y2
- [database_connect_gui.py:384] พึ่ง private `_usock` ของ pg8000 และ `pyproject.toml` ไม่ได้ pin เวอร์ชัน — ถ้า build exe ด้วย pg8000 ที่เปลี่ยนชื่อ attribute ปัญหา T37 จะกลับมาเงียบๆ (มีแค่ warning ใน stderr ซึ่ง exe แบบ windowed ไม่แสดง); พิจารณา pin `pg8000>=1.31,<2` หรือเพิ่ม test ที่ assert `hasattr(pg8000.Connection(...), "_usock")` (test T37 ปัจจุบันจะ fail อยู่แล้วถ้าชื่อเปลี่ยน เพราะ fake server ใช้ pg8000 จริง — ข้อนี้จึงเป็นแค่การกันฝั่ง build)
- [database_connect_gui.py:380] Robot/test ที่ส่ง engine SQLite ภายใต้ db_type "PostgreSQL" จะได้ warning `socket timeout not cleared (AttributeError)` ทุก connection ใหม่ใน stderr (QA บันทึกไว้แล้ว) — ไม่กระทบผล, ถ้ารำคาญให้เช็ค `engine.dialect.driver == "pg8000"` ก่อน listen
- [tests/test_t37_pg_socket_timeout.py:168-173, tests/test_t38_*.py time assert < 0.5 s] `test_without_the_reset_the_slow_query_fails` ทิ้ง socket ที่ timed out ไว้ (ResourceWarning ตอนรัน) และ assert เวลา < 0.5 s อาจสุ่ม fail บนเครื่องที่โหลดหนัก (วัดจริง ~0.06 s จึงเผื่อ ~8 เท่า) — ยอมรับได้; ถ้าเจอ flaky ให้ขยายเพดานหรือวัด min ของหลายรอบ


> review Round 26 ฉบับเต็ม (🔴 0; 🟡 2 แก้แล้วใน T34/T35) ดู `git show 6edc0d8:docs/review.md`; ฉบับก่อนหน้า `git show 8bb7848:docs/review.md`

## 🟢 Suggestion (ทางเลือก)
- [database_connect_gui.py:7094, 7100, 7133, 8553, 8588, 8661, 8683, 9535; handoff_gui.py:337] เรียก `logging.getLogger("database_connect_gui")` ซ้ำ ~10 จุด (บางจุดยังมี `import logging` ในฟังก์ชันเก่า `log_suppressed`/`_discard_session_connection`) — ใช้ `_LOG = logging.getLogger(__name__ or "database_connect_gui")` ระดับโมดูลตัวเดียว (ระวังชื่อ logger ต้องคงเดิมเพราะ test จับชื่อนี้)
- [database_connect_gui.py:7499 `_execute_query_background(debug_mode=None)`] พารามิเตอร์ `debug_mode` ไม่ถูกใช้แล้ว (docstring บอก "kept for callers") — ลบใน round ถัดไปพร้อมปรับผู้เรียก/test ที่ส่งค่านี้
- [database_connect_gui.py:12406-12420 `_drop_unrenderable_in_bindings`] ถ้า `sql_template` ใน `saved_jobs.json` ไม่ใช่ str (ไฟล์ถูกแก้มือ) และมี binding IN-list, `_detect_sql_in_lists_ex` จะ raise `TypeError` ตอนเปิด Edit Job/Edit Script (เดิมเปิด dialog ได้) — กรณีหายาก; ถ้าจะกัน ให้ `_excel_state_from_job` คืน `query, {}, None` เมื่อ template ไม่ใช่ str
- [database_connect_gui.py:7658 `on_query_error_enhanced` except] mask ด้วยรหัสผ่านของ `self.engine` ปัจจุบัน ไม่ใช่ engine ของการรันที่ล้ม (ถ้าผู้ใช้ Connect ใหม่ระหว่างรัน รหัสผ่านอาจไม่ match) — exception ตรงนี้มาจากโค้ด Tk ของ handler โอกาสมีรหัสผ่านต่ำมาก และ `redact_secrets` ยัง mask รูป URL/PWD= อยู่; ถ้าจะให้แน่นให้ส่ง password ของรันมากับ `error_details` (ไม่ใช่ค่าใน dict ที่เก็บไว้ retry)
- [tests/test_r26_ctrl_key_characterization.py:407-445, robot_tests/DBConnectorLibrary.py:1368-1396] `LoadKeyboardLayoutW(..., KLF_ACTIVATE)` โหลด layout ไทยเข้า session ของผู้ใช้โดยไม่ `UnloadKeyboardLayout` — เครื่องที่ไม่ได้ติดตั้งภาษาไทยจะเห็นภาษาไทยโผล่ในแถบภาษาหลังรัน test; restore ทำแค่ `ActivateKeyboardLayout(previous)` — พิจารณา unload เมื่อเป็นคนโหลดเอง (เช็คจาก `GetKeyboardLayoutList` ก่อนโหลด)
- [tests/test_r8_load_jobs_writeback.py:1033-1037 `_LogPane.insert`] `except Exception: pass` ใน stub กลืน error ของ stdout ที่ patch ไว้ — ถ้า test ตั้งใจจำลอง console เสีย (cp874) ให้เขียน comment ว่าทำไม หรือใช้ list แยกแทนการเขียนลง `sys.stdout`

## ข้อเปิดจาก review เดิม (ยังไม่ทำ — เลื่อนไป Round 27 ตาม Q4)
- D1 แตก `__init__` (~1,200 บรรทัด) เป็น `_build_*()`
- D2 แตก dialog ยักษ์ (`show_enhanced_table_data_selection_dialog` ยังไม่มี test, `load_excel_template_dialog`, `export_jobs_to_excel`, `show_script_groups_dialog`, `show_reset_parameter_dialog`, `list_tables` indent 15 ระดับ)
- D3 รวม debounce/search/values canvas ที่ซ้ำระหว่าง reset dialog กับ Excel dialog
- D4 [handoff_gui.py] contract ของ `HandoffGlueMixin` เป็น `typing.Protocol` + init state `_handoff_*` ใน `start_handoff_listener`
- นอก scope ที่ตัดสินแล้ว: สี hex / font `"Arial"` ที่ไม่ map 1:1 กับ `UI[...]`, type hints ครบ 100%
