# Spec — database_connect_gui

> งานที่เสร็จแล้ว (Round 1–21) ถูกลบออกจากไฟล์นี้เพื่อลด token ตามคำสั่งผู้ใช้ — ดูย้อนหลังได้จาก git history (Round 1–15: `git show ef6d896:docs/<file>`, Round 16: `git show 1373c92:docs/<file>`, Round 17: `git show b790c74:docs/<file>`, Round 18: `git show 356eab5:docs/<file>`, Round 19: `git show ce76624:docs/<file>`, Round 20–21: `git show 5604d6e:docs/<file>`)

(ยังไม่มี Round ที่กำลังทำ)

## Refactor — แยก handoff glue ออกจาก `database_connect_gui.py`

### เป้าหมาย
`database_connect_gui.py` ยาว ~15,000 บรรทัดในคลาสเดียว (ข้อ Suggestion ใน `docs/review.md`). ย้ายโค้ดฝั่ง GUI ของ Planning Progress handoff ไปโมดูลใหม่ เพื่อให้ผู้ดูแลอ่าน/แก้/review handoff ได้เป็นไฟล์เดียว. เป็น refactor ล้วน: พฤติกรรม, ACK, ข้อความ log และ "Live contract" ใน `docs/design.md` ต้องเหมือนเดิม.

### ขอบเขต (In scope)
โมดูลใหม่ (ชื่อที่เสนอ: `handoff_gui.py` ที่ root) มี `class HandoffGlueMixin`; `DatabaseConnectorGUI(HandoffGlueMixin)`. ย้ายแบบไม่แก้เนื้อใน (ยกเว้นจุดเรียก `native_dialog_open` และ `_usable_profile_groups`) พร้อม comment banner ของ section.

- **Constant (10):** `HANDOFF_POLL_MS`, `_HANDOFF_MESSAGES`, `_HANDOFF_GROUP_OK`, `_HANDOFF_SWITCHED`, `_HANDOFF_RESTORED`, `_HANDOFF_NOT_FOUND_SWITCHED`, `_HANDOFF_SWITCH_FAILED`, `_HANDOFF_SWITCH_FAILED_CLOSED`, `_HANDOFF_SWITCH_FAILED_CLOSE_PENDING`, `_HANDOFF_RESTORE_FAILED`
- **Method (15):** `start_handoff_listener`, `stop_handoff_listener`, `_poll_handoff`, `_drain_handoff`, `_handoff_may_apply`, `_handoff_ui_blocked`, `_apply_handoff_request`, `_handoff_form_snapshot`, `_handoff_restore_form`, `_handoff_switch_profile`, `_handoff_switch_took_effect`, `_handoff_restore_profile`, `_raise_main_window`, `_report_handoff`, `_handoff_log`
  - `_raise_main_window` ไม่มีคำว่า handoff ในชื่อ แต่ผู้เรียกมีเฉพาะ `_apply_handoff_request` (ดู Q3)
- **State ที่ glue เป็นเจ้าของ (ไม่ได้ตั้งใน `__init__`):** `_handoff_dispatcher`, `_handoff_server`, `_handoff_note`, `_handoff_commit`, `_handoff_switching`, `_handoff_connection_closed`, `_handoff_close_pending`

### นอกขอบเขต (Out of scope)
- `handoff_protocol.py`, `handoff_windows.py` ไม่ย้าย ไม่แก้
- Native dialog guard (`_native_dialog_depth`, `_GuardedDialogCall`, `_NativeDialogGuard`, `_install_native_dialog_guard`, `_thread_has_native_dialog`, `native_dialog_open`) คงอยู่ไฟล์หลัก — guard เขียนทับ `globals()` ของโมดูลหลัก (`messagebox`, `filedialog`)
- `main()`, `_poll_root`, `log_suppressed`, `_suppressed_log_sink`, single-instance คงอยู่ไฟล์หลัก
- ไม่แยกส่วนอื่นของคลาส ไม่แก้บั๊ก/Suggestion อื่น ไม่เปลี่ยนชื่อ method
- `manual/capture_screens.py`, README

### การพึ่งพา (ตรวจจากโค้ดด้วย Grep)

**Glue เรียกใช้จากคลาสหลัก (ผ่าน `self`)**
- Method: `_poll_root`, `_is_busy`, `_ensure_script_groups_loaded`, `show_script_groups_dialog`, `on_profile_selected`, `_cancel_deferred_connection_reset`
- Widget: `root`, `profile_combo`, `db_type`, `db_user`, `db_password`, `db_host`, `db_port`, `db_name`, `sql_context`, `results_text`
- State: `engine`, `saved_profiles`, `_active_profile`, `_reset_after_id`, `_profile_load_ok` (ตั้งโดย `load_profile_data`), `_script_groups_select` (ตั้งใน `show_script_groups_dialog`), `loaded_excel_data`, `sql_template`, `_excel_parameter_values`, `_excel_parameterized_sql`, `_excel_selected_values`

**คลาสหลักเรียกกลับเข้า glue**
- `__init__`: ติดตั้ง `_install_native_dialog_guard()` (ไม่ตั้ง state ของ glue)
- `on_closing` → `stop_handoff_listener`
- `load_profile_data` อ่าน `_handoff_switching` และเรียก `_handoff_log`
- `main()` → `start_handoff_listener` / `stop_handoff_listener`, ตั้ง `app._handoff_server = None` เมื่อ start ล้มเหลว, และ `_suppressed_log_sink = app._handoff_log` (`_handoff_log` จึงเป็น log sink ของ error ที่ถูกกลืนทั่วแอปด้วย)

**Module-level name ที่ glue ใช้**
- โมดูลใหม่ import เอง: `tkinter as tk`, `typing.Optional`, `handoff_windows`, `HandoffError` / `HandoffRequest` / `HandoffStatus` / `resolve_handoff_target` จาก `handoff_protocol`
- `native_dialog_open` (ใช้ใน `_handoff_ui_blocked`) อยู่ไฟล์หลัก:
  - **ห้าม** โมดูลใหม่ import `database_connect_gui` ไม่ว่า top-level หรือใน function. Top-level = circular import. Lazy import อันตรายกว่า: แอปจริงรันเป็น `__main__` จึงได้สำเนาโมดูลที่สองซึ่ง `_native_dialog_depth` เป็น 0 เสมอ ทำให้การเช็ค busy เสียแบบเงียบ ขณะที่ test (import ด้วยชื่อ `database_connect_gui`) ยังผ่าน
  - **วิธีที่กำหนด:** คลาสหลักมี method `_native_dialog_open(self) -> bool` ที่คืน `native_dialog_open()` แล้ว `_handoff_ui_blocked` เรียก `self._native_dialog_open()`. mixin **ต้องไม่ประกาศ** hook นี้ (ไม่มี default/fallback) เพราะ default ที่คืน `False` จะปิดการเช็ค busy แบบเงียบ
- `_usable_profile_groups` (ใช้ใน `_apply_handoff_request`) อยู่ไฟล์หลัก (คลาสหลักใช้ด้วย) ห้าม import จากโมดูลใหม่ด้วยเหตุผลเดียวกับข้างบน:
  - **วิธีที่กำหนด (D1):** คลาสหลักมี method `_handoff_usable_groups(self, groups: list, profile: str) -> list` ที่คืน `_usable_profile_groups(groups, profile)` แล้ว `_apply_handoff_request` เรียก `self._handoff_usable_groups(groups, request.profile_name)` แทน. mixin **ต้องไม่ประกาศ** hook นี้ (แบบเดียวกับ `_native_dialog_open`)
- `handoff_windows`: mixin ต้องเรียกแบบ `handoff_windows.<name>` ตอน runtime (ห้าม `from handoff_windows import ...`) และไฟล์หลักยังต้องมีชื่อ `handoff_windows` เพราะ test patch ผ่าน `app.handoff_windows`
- ไฟล์หลักไม่ต้องคง import `HandoffError`, `HandoffRequest`, `HandoffStatus`, `resolve_handoff_target` (ไม่พบ test อ้างผ่าน `app.`)

### ผลต่อ test เดิม (คาดว่าแก้ 0 บรรทัด — ยังไม่ได้รันยืนยัน)

| การอ้าง/patch | ที่พบ | การจัดการ |
|---|---|---|
| `patch.object(app.handoff_windows, "start_handoff_server")` | `test_handoff_dispatch.py` (4 จุด) | คง `import handoff_windows` ในไฟล์หลัก — patch ที่ object ของโมดูลที่ใช้ร่วมกัน จึงมีผลกับ mixin |
| `patch.object(app.handoff_windows, "HandoffPipeServer")` | `test_handoff_qa.py` (1 จุด) | เหมือนข้อบน |
| `app.native_dialog_open`, `app._native_dialog_depth`, `app._GuardedDialogCall`, `app._install_native_dialog_guard`, patch `app.messagebox` / `app.filedialog` | `test_handoff_dispatch.py`, `test_handoff_qa.py` ฯลฯ | ไม่ย้าย ไม่กระทบ |
| ตาราง patch ใน `setUp`: `(app, "APP_DIR")`, `(app, "messagebox")` | `test_handoff_e2e.py`, `test_handoff_group.py` | glue ไม่ใช้ชื่อเหล่านี้ |
| `patch.object(app, "tk", ...)` | `test_profile_password.py`, `test_r15_profile_save_load.py`, `test_r15_reset_template_sync.py`, `test_r2_reset_nested_whitelist.py`, `test_r2_reset_t2t_plsql.py` | ไฟล์เหล่านี้ไม่อ้าง handoff; `tk` ของ mixin จะไม่ถูก patch — คาดว่าไม่กระทบ |
| `patch.object(app.tk, "Tk")`, `patch.object(app.ttk.Entry, "insert")`, `patch("builtins.print")` | test handoff / review suggestions | patch ที่ object ร่วม จึงยังมีผล |
| `patch.object(app, "DatabaseConnectorGUI" / "_acquire_single_instance" / "_focus_existing_window")` | test ของ `main()` | `main()` ไม่ย้าย |
| `GUI.<_HANDOFF_*>`, `GUI.HANDOFF_POLL_MS`, `patch.object(gui, "_handoff_...")`, `GUI.__new__` | test handoff หลายไฟล์ | ได้ผ่าน inheritance |
| `inspect.getsource(GUI)` (ได้เฉพาะ body ของคลาสหลัก) | `test_r2_auto_where.py`, `test_r15_profile_save_load.py` | pattern ที่ตรวจไม่อยู่ใน glue |
| อ่าน source ทั้งโมดูล/ไฟล์ | `test_r3_script_groups_io.py`, `test_run_lock.py`, `test_ctrl_enter.py`, test `redact_secrets` | ไม่ได้ตรวจข้อความใน glue |
| `inspect.getmembers(GUI)` | `test_run_entry_block.py` | รวม method ที่ inherit ไม่กระทบ |
| `test_design_md_matches_code` | `test_review_suggestions_w.py` | อ่าน `docs/design.md`; ตอนอัปเดต design ต้องคงคำที่ test ตรวจ |
| `import database_connect_gui as appmod`, patch เฉพาะ `__file__` | `robot_tests/DBConnectorLibrary.py` | ไม่อ้าง handoff ไม่กระทบ |

ไม่พบ `mock.patch("database_connect_gui.…")` แบบ string ที่ชี้ชื่อซึ่ง glue ใช้ (พบเฉพาะ `_belongs_to_profile`). หลักทั่วไป: re-export ชื่อในไฟล์หลัก **ไม่ทำให้** `patch.object(app, "<ชื่อ>")` มีผลกับโค้ดในโมดูลใหม่ — ถ้าพบกรณีเช่นนี้ตอนทำ ให้รายงานก่อนแก้ test.

### Build
- ใน repo ไม่พบ build script หรือไฟล์ `.spec` (`.gitignore` มี `*.spec`). หลักฐานว่าใช้ PyInstaller คือ comment เรื่อง `sys.frozen` ในไฟล์หลักและ `dist/*/DatabaseConnector.exe`
- โดยอนุมาน `handoff_protocol.py` / `handoff_windows.py` ถูกรวมผ่านการวิเคราะห์ static import ของ PyInstaller; โมดูลใหม่ที่ import แบบ top-level จะถูกรวมด้วยวิธีเดียวกัน ไม่ต้องตั้ง hidden import — **ยังไม่ได้ยืนยันด้วยการ build** (ดู Q5)
- ถ้ารันจาก source ต้องมีไฟล์ใหม่อยู่โฟลเดอร์เดียวกับ `database_connect_gui.py`

### User stories
- ในฐานะผู้ดูแลโค้ด ฉันต้องการให้ handoff glue อยู่โมดูลของตัวเอง เพื่อแก้และ review โดยไม่ต้องค้นในไฟล์ 15,000 บรรทัด
- ในฐานะผู้ใช้ Connector / Planning Progress ฉันต้องการให้ handoff ทำงานเหมือนเดิมทุกประการ เพื่อไม่ต้องแก้ฝั่งใดตาม

### Acceptance criteria
- **AC-1** Given โค้ดหลัง refactor, When ตรวจ `vars(HandoffGlueMixin)` และ `vars(DatabaseConnectorGUI)`, Then ชื่อ constant 10 และ method 15 ข้างต้นอยู่ใน mixin และไม่อยู่ใน `vars(DatabaseConnectorGUI)`, `issubclass(DatabaseConnectorGUI, HandoffGlueMixin)` เป็นจริง และไม่มีชื่อ non-dunder ที่ประกาศซ้ำทั้งสองคลาส
- **AC-2** Given characterization test ที่เขียน**ก่อนย้ายโค้ด** บน commit ฐาน ซึ่งบันทึกค่า constant ทั้ง 10 จาก `DatabaseConnectorGUI` และผ่านแล้ว, When รัน test เดิมนั้นหลัง refactor โดยไม่แก้, Then ผ่าน. รายการต่อไปนี้เป็น snapshot อ้างอิง ณ วันเขียน spec (ถ้าไม่ตรงกับ commit ฐาน ให้ยึด commit ฐาน): `HANDOFF_POLL_MS = 100` และข้อความ (`_HANDOFF_MESSAGES` เรียงตาม status):
  - `OK`: `เลือก Script ไว้ให้แล้ว — ตรวจ SQL แล้วกด ▶ Run Script เอง`
  - `NOT_FOUND`: `ไม่พบ Group/Script ที่ขอใน Profile ที่ขอ — ไม่ได้เปลี่ยนการเลือก`
  - `AMBIGUOUS`: `พบ Group/Script ชื่อซ้ำ ระบุไม่ได้ว่าตัวไหน — ไม่ได้เปลี่ยนการเลือก`
  - `PROFILE_MISMATCH`: `Profile ของ Group ไม่มีใน Connector — ไม่ได้เปลี่ยนการเลือก`
  - `INVALID`: `คำขอไม่ถูกต้อง — ไม่ได้เปลี่ยนการเลือก`
  - `BUSY`: `Connector ไม่ว่าง (มีงานรันหรือหน้าต่างค้างอยู่) — คำขอถูกยกเลิก`
  - `_HANDOFF_GROUP_OK`: `เลือก Group ไว้ให้แล้ว — กด Connect ถ้ายังไม่ได้เชื่อมต่อ แล้วกด ▶ Run Group หรือเลือก Script แล้วกด ▶ Run Script เอง`
  - `_HANDOFF_SWITCHED`: ` · สลับเป็น Profile '{profile}' แล้ว (Not Connected) — กด Connect เอง` (มีช่องว่างนำหน้า)
  - `_HANDOFF_RESTORED`: `↩ คืนค่า Profile เดิม '{profile}' แล้ว (Not Connected) — กด Connect ใหม่เอง`
  - `_HANDOFF_NOT_FOUND_SWITCHED`: `ไม่พบ Group/Script ที่ขอ — ไม่ได้เปลี่ยนการเลือก แต่สลับเป็น Profile '{profile}' แล้ว (Not Connected) — กด Connect เอง`
  - `_HANDOFF_SWITCH_FAILED`: `สลับเป็น Profile '{profile}' ไม่สำเร็จ — คง Profile เดิมไว้ ไม่ได้เปลี่ยนการเลือก`
  - `_HANDOFF_SWITCH_FAILED_CLOSED`: `สลับเป็น Profile '{profile}' ไม่สำเร็จ — คืนค่า Profile เดิมแล้ว แต่ connection เดิมถูกปิด (Not Connected) กด Connect ใหม่เอง ไม่ได้เปลี่ยนการเลือก`
  - `_HANDOFF_SWITCH_FAILED_CLOSE_PENDING`: `สลับเป็น Profile '{profile}' ไม่สำเร็จ — คืนค่า Profile เดิมไม่ได้ครบ connection เดิมอาจถูกปิดภายหลัง (Not Connected) ตรวจสถานะก่อนกด Run ไม่ได้เปลี่ยนการเลือก`
  - `_HANDOFF_RESTORE_FAILED`: `⚠ คืนค่า Profile เดิมไม่สำเร็จ ({error}) — เคลียร์การเลือก Profile แล้ว ตรวจค่าในฟอร์มก่อน Save/Connect`
- **AC-3** Given ไฟล์โมดูลใหม่, When parse ด้วย `ast` และเดินทุก node (รวมใน function), Then ไม่มี `import database_connect_gui` / `from database_connect_gui import ...` และไม่มี `from handoff_windows import ...`
- **AC-4** Given โหลด `database_connect_gui.py` ด้วย `spec_from_file_location` ในชื่ออื่น, และ GUI stub ที่ไม่ busy และ `root` เป็น main root, When เพิ่ม `_native_dialog_depth` ของสำเนานั้นเป็น 1 แล้วเรียก `_handoff_ui_blocked()`, Then ได้ `True`
- **AC-5** Given interpreter ใหม่ (subprocess), When import โมดูลใหม่อย่างเดียว, Then สำเร็จ และ `database_connect_gui` ไม่อยู่ใน `sys.modules`
- **AC-6** Given ไฟล์หลักหลัง refactor, When import, Then `app.handoff_windows is handoff_windows`
- **AC-7** Given จำนวน test `Ran N` และ skip `S` ที่บันทึกจาก commit ฐานก่อนเริ่ม refactor (หลังงาน W19/W20 รวมแล้ว) บนเครื่องเดียวกัน, When รัน `python -m unittest discover -s tests -p "test_*.py"`, Then 0 failure, 0 error, จำนวน test ≥ N + test ใหม่ของ AC ข้างต้น และ skip ไม่เกิน S
- **AC-8** (ตรวจด้วย diff ตอน review ไม่ใช่ unittest) ไม่มีการแก้ไฟล์ test เดิมใน `tests/` (เพิ่มไฟล์ใหม่ได้). ถ้าจำเป็นต้องแก้ ให้หยุดและแจ้งผู้ใช้พร้อมเหตุผลก่อน; ห้ามลบ test หรือผ่อน assertion
- **AC-9** (ตรวจด้วย diff ตอน review) เนื้อใน method ที่ย้ายเหมือนเดิม ต่างได้เฉพาะจุดเรียก `native_dialog_open` (เป็น `self._native_dialog_open()`) และ `_usable_profile_groups` (เป็น `self._handoff_usable_groups(...)`); ไฟล์หลักเปลี่ยนเฉพาะการลบส่วนที่ย้าย, import, ประกาศ base class และ method hook ทั้งสอง

Test ใหม่ต้องครอบคลุม AC-1 ถึง AC-6. พฤติกรรม ACK/log ตรวจด้วย test handoff เดิม (AC-7).

### ข้อจำกัด / สมมติฐาน
- Python 3.x, `unittest`, PEP 8, type hints
- มีอีกงานกำลังแก้ `database_connect_gui.py` (W19: `get_connection_string` สาขา Oracle, W20: entry ผิดรูปจากไฟล์ JSON — ดู `docs/tasks.md`) จึงอ้างเป็นชื่อ method ไม่อ้างเลขบรรทัด. ตามคำอธิบาย task ไม่ได้ระบุว่าแตะ glue แต่ก่อนเริ่มให้ Grep ซ้ำทั้งรายการ method/constant/attribute และการอ้าง/patch ใน `tests/` (W19/W20 อาจเพิ่ม test ใหม่); จำนวนใน AC-1 ยึดตาม commit ฐาน
- **งานตาม (architect):** `docs/design.md` "Live contract" ระบุโค้ดไว้แค่ `handoff_protocol.py` / `handoff_windows.py` ต้องเพิ่มโมดูลใหม่

### ความเสี่ยง
1. **Merge conflict** กับ W19/W20: การย้าย ~300 บรรทัดออกจากไฟล์ที่กำลังถูกแก้ และอาจเผลอย้ายโค้ดเวอร์ชันเก่าทับการแก้ใหม่
2. **Busy check เสียแบบเงียบ** ถ้าโมดูลใหม่ lazy import ไฟล์หลัก (AC-3, AC-4)
3. **Patch ไม่มีผล** ถ้าอนาคต test patch `app.<ชื่อ>` โดยคาดว่าจะกระทบ glue; ต้อง patch ที่โมดูลใหม่แทน
4. **Exe ขาดโมดูล** ถ้าคำสั่ง build จริงระบุไฟล์เอง — ต้อง build และลองเปิด exe + ส่ง handoff หนึ่งครั้ง (ตรวจด้วยมือ)
5. **เครื่องมือที่ copy เฉพาะไฟล์หลัก:** `manual/capture_screens.py` copy แค่ `database_connect_gui.py` ไป temp และไม่ตั้ง `sys.path` — จากการอ่านโค้ด การหา `handoff_*` น่าจะมีข้อจำกัดอยู่ก่อนแล้ว (ยังไม่ได้รันยืนยัน); โมดูลใหม่จะอยู่ในเงื่อนไขเดียวกัน
6. Mixin แยกแค่ไฟล์ ไม่ได้ลด coupling — glue ยังพึ่ง attribute ของคลาสหลักตามรายการข้างต้น

### การตัดสินใจของผู้ใช้ (อนุมัติ spec แล้ว 2026-12-17)
- Q1 mixin · Q2 คง `import handoff_windows` (`# noqa: F401` + comment) · Q3 ย้าย `_handoff_log` และ `_raise_main_window` ไป mixin · Q4 เริ่มได้เลย · Q5 build exe ตรวจหนึ่งครั้ง (คำสั่ง build ยังไม่ทราบ)
- D1 (อนุมัติ 2026-12-17): เพิ่ม hook ที่สอง `_handoff_usable_groups(self, groups: list, profile: str) -> list` บน `DatabaseConnectorGUI` คืน `_usable_profile_groups(groups, profile)`; mixin ไม่ประกาศ และ `_apply_handoff_request` เรียก hook นี้แทน
- commit ฐาน: `b7da5b1` (รวม W19–W21 แล้ว ข้อจำกัด/ความเสี่ยงเรื่องงานขนานด้านบนจึงหมดไป)
- AC-7 baseline บนเครื่องนี้: `Ran 2033`, skip 0, OK
