# Code Review — 2026-12-23 (Round 26 T24–T33, working tree เทียบ HEAD 1d018d0)

> review ฉบับก่อน (ข้อเปิดเดิมที่ Round 26 ปิด) ดูได้จาก `git show 8bb7848:docs/review.md`; ข้อเก่าที่ยังเปิดอยู่จริงเหลือเฉพาะกลุ่ม D (เลื่อนไป Round 27) — ดูหัวข้อท้ายไฟล์
> ขอบเขตที่ตรวจ: `database_connect_gui.py`, `handoff_gui.py`, test ที่แก้/เพิ่มใน `tests/`, `robot_tests/DBConnectorLibrary.py`, `robot_tests/testcases/07_round26.robot` (ไม่รวม `robot_tests/results_r26/`)

## สรุป
ผ่าน — 🔴 0, 🟡 2, 🟢 6

ตรวจแล้วไม่พบปัญหา:
- worker thread: Tables worker ส่งทุกบรรทัดผ่าน `_log_on_main_thread` (`root.after(0, _handoff_log, line)`) ใช้ `credentials[1]` ไม่มี `.get()`; `_execute_query_background` ไม่อ่าน `self.debug_mode.get()` อีก (ลบ default ที่เคยอ่าน Tk var); ทุกจุดที่เรียก `_log_line` (AST ไล่ 26 จุด) อยู่บน main thread; `log_note` / `log_suppressed` ไม่แตะ Tk เมื่อไม่ใช่ main thread
- credential: `on_query_error_enhanced` เลิก print ดิบและ `traceback.print_exc()` แล้ว (redact ทั้งข้อความและ traceback); ไม่มี SQL/รหัสผ่านใน debug block อีก (ลบทิ้ง); Tables error ลง Execution Logs/run log แค่ `<Type> <code>`
- T30: replacement เป็นฟังก์ชันทั้ง 2 branch (`group(1)`, `count=1`, flags เดิม) ผลของค่าที่ไม่มี `\` เท่าเดิม
- T31: `dict(state["values"])` ส่งสำเนาให้ tool, write-back เดิม
- USER-VISIBLE ที่เปลี่ยนตรงตามที่อนุมัติ (Q1–Q3, Q10, T28 ก/ข, T32, T33); ข้อความใน messagebox ทุกจุดไม่เปลี่ยน
- test: decorator `expectedFailure` ที่ถอดออกทั้งหมดมี assertion จริง; test ที่แก้ (r11/r13/r14/r7/r8/r9/m3/run_engine) ย้ายจากตรวจ stdout ไปตรวจ `results_text`/logging และยังตรวจ no-leak ครบ ไม่พบ test ที่ตรวจอ่อนลง (ยกเว้นข้อ 🟢 ด้านล่าง)
- unittest ทั้งชุดรันระหว่าง review 2 ครั้ง: ครั้งแรก `FAILED (errors=1, skipped=5)` (ไม่ได้เก็บรายละเอียด เพราะตัด output เหลือ 5 บรรทัดท้าย), ครั้งที่สอง `Ran 2833 tests ... OK (skipped=5)` — น่าจะเป็น test ที่ไม่เสถียร (Tk/เวลา) ให้ qa-tester จับตาว่ามีตัวไหนล้มเป็นระยะ

## 🔴 Critical (ต้องแก้ก่อน merge)
- ไม่มี

## 🟡 Warning (ควรแก้)
- [database_connect_gui.py:160-185 `_PATH_IN_TEXT_RE` / `_file_error_text`] path ในรูป repr (backslash คู่ เช่น `'C:\\Users\\bob\\x.json'`) ไม่ถูกตัดเหลือ basename — ข้อความ error ที่ Python ใส่ path ผ่าน `repr()` และไม่มี `filename` เช่น `shutil.SameFileError` (เป็น `OSError` แต่ `strerror=None` จึงตกไปใช้ `text`), `shutil.Error`, `KeyError(path)` จะลง Execution Logs/run log พร้อม path เต็ม (ยืนยันด้วยสคริปต์: `_file_error_text(shutil.SameFileError(f"{p!r} and {p!r} are the same file"))` คืน path เต็มทั้งสองตัว) — กระทบเฉพาะ error ที่ไม่ค่อยเกิด (เช่น `preserve_unreadable_file` → `shutil.copy2`, preset/jobs ที่ raise KeyError) และไม่มีรหัสผ่านรั่ว จึงไม่ถึง 🔴 — แนวทาง: ให้ส่วน folder ของ regex รับตัวคั่น `\\{1,2}` หรือ `[\\/]+` (เช่น `[A-Za-z]:(?:\\\\|[\\/])...`) และเพิ่ม test รูป repr ใน `tests/test_r26_t32_file_error_path.py`
- [database_connect_gui.py:3007-3045 (`load_profiles`/`load_jobs`/`load_table_mappings` ใน `__init__`) เทียบกับ 3706 (`self.results_text = ...`)] บรรทัดที่ย้ายไป `_log_line` ใน T28 แต่เกิดตอนเปิดโปรแกรม ("Error loading profiles", "Error loading jobs", "Cannot write migrated jobs back to ...", "Cannot load table_mappings.json") ยังไม่มี `results_text` → `_handoff_log` ตกไป `logging` ซึ่งไม่มี handler ใน exe `--windowed` (stderr = None) ข้อความจึงหายเหมือนตอนเป็น `print` — ไม่ผิด AC-43 ตามตัวอักษร (test ตรวจ "ไม่มี results_text → logging ไม่ raise") แต่ไม่ได้ผลตามเป้าหมาย U1 ("exe มองไม่เห็น") สำหรับกรณีที่ผู้ใช้น่าจะอยากรู้มากที่สุด (กรณีไฟล์อ่านไม่ได้ยังมี messagebox จาก `_handle_unreadable_file`; กรณี migrate เขียนกลับไม่ได้ไม่มีทางรู้เลย) — แนวทาง (ต้องถามผู้ใช้ก่อน เพราะเปลี่ยนสิ่งที่เห็น): เก็บบรรทัดที่เกิดก่อนสร้าง `results_text` ไว้ใน list แล้วเติมลง Execution Logs หลังสร้าง widget หรือบันทึกเป็นข้อเปิดของ Round 27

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
