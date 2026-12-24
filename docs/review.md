# Code Review — ข้อที่ยังเปิด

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
