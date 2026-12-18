# Code Review — ข้อที่ยังเปิดอยู่

> ข้อที่แก้แล้วถูกลบออกเพื่อลด token — ดู git history (Review 15–17 Dec: `git show d35d6eb:docs/review.md`)

## 🔵 Suggestion (ยังไม่ได้ทำ)
- มีหลายจุดใช้ `.get("profile") == ...` โดยไม่เช็ค `isinstance` (ค้างจาก Round 18)
- `database_connect_gui.py` ยาว ~15,000 บรรทัดในคลาสเดียว — พิจารณาแยก handoff glue เป็น mixin/โมดูล (กำลังทำในรอบนี้ ดู review ด้านล่าง — ลบข้อนี้ได้หลัง commit)

---

# Code Review — 2026-12-18 (Refactor แยก handoff glue, ฐาน `b7da5b1`)

## สรุป
ผ่าน — 🔴 0, 🟡 1, 🟢 4

ตรวจแล้ว:
- **AC-9 (diff):** ตัดบล็อกจาก `b7da5b1` (หลัง `on_closing` ถึงก่อน `_SINGLE_INSTANCE_MUTEX_NAME`) มาเทียบ `difflib` กับ body ของ `HandoffGlueMixin` — ต่างกันเฉพาะ 2 จุด: `handoff_gui.py:137` (`native_dialog_open()` → `self._native_dialog_open()`) และ `handoff_gui.py:154` (`_usable_profile_groups(...)` → `self._handoff_usable_groups(...)`) + class docstring `handoff_gui.py:14-18` (เพิ่มใหม่ ไม่ใช่ method body). Banner, constant 10, method 15, ข้อความ ACK/log ไม่เปลี่ยนแม้แต่ตัวอักษร
- **ไฟล์หลัก:** `git diff` ฝั่ง `+` มีเพียง import (`database_connect_gui.py:31-33`), `class DatabaseConnectorGUI(HandoffGlueMixin)` (`:2577`) และ hook 2 ตัว (`:15121`, `:15125`); ฝั่ง `-` คือบล็อกที่ย้าย, `from handoff_protocol import ...` และ `import handoff_windows` เดิม (ย้ายลงมาใต้ comment พร้อม `# noqa: F401`). ไม่มีการอ้าง `HandoffError/HandoffRequest/HandoffStatus/resolve_handoff_target` ในไฟล์หลักเหลืออยู่ และไม่มีไฟล์อื่นใน repo (รวม `robot_tests/`, `manual/`, ทุก alias) อ้างชื่อเหล่านี้ผ่านโมดูลหลัก — ที่พบทั้งหมดอ้างผ่าน `hp.` (`handoff_protocol`)
- **AC-8:** `git diff b7da5b1 -- tests/` ว่าง — ไม่มี test เดิมถูกแก้ มีเพียงไฟล์ใหม่ 2 ไฟล์
- **AC-3 / ชื่อหลุด:** เดิน AST ทุก `Name` (Load) ใน `handoff_gui.py` — ไม่มีชื่อที่ไม่ได้ import/ไม่ใช่ builtin; ไม่มี import `database_connect_gui` และไม่มี `from handoff_windows import`
- **D1 hook:** mixin ไม่ประกาศ hook ทั้งสอง (ไม่มี default) ตาม design; พฤติกรรมกรอง group ที่ซ่อนยังถูกตรวจโดย `tests/test_w20_malformed_entries.py::TestHandoffWithHiddenTwin` ซึ่งเรียก `_apply_handoff_request` จริง
- **AC-7:** ผ่าน — ดูผลรันในส่วนท้าย

## 🔴 Critical (ต้องแก้ก่อน merge)
- ไม่มี

## 🟡 Warning (ควรแก้)
- [database_connect_gui.py:31] ไม่ใช่ความเสี่ยงใหม่ในเชิงกลไก (ไฟล์หลัก import `handoff_protocol` / `handoff_windows` แบบ top-level อยู่แล้ว ขาดไฟล์ใดก็เปิดแอปไม่ได้อยู่ก่อน) แต่ตอนนี้มีไฟล์ที่ต้องแจกจ่ายเพิ่มอีกหนึ่งไฟล์ (`handoff_gui.py`) และยังไม่ได้ build exe ยืนยันว่า PyInstaller รวมโมดูลใหม่ (Q5 / ความเสี่ยงข้อ 4 ใน spec). สถานการณ์: ถ้าคำสั่ง build จริงระบุรายการไฟล์เอง exe จะ `ModuleNotFoundError` ตอนเปิด — แนวทาง: หัวหน้า build + เปิด exe + ส่ง handoff หนึ่งครั้งตามที่ design กำหนด. ข้อนี้ไม่บล็อก merge จากฝั่ง review (เป็นงานตรวจด้วยมือของหัวหน้า)

## 🟢 Suggestion (ทางเลือก)
- [tests/test_handoff_gui_split.py:122] `assertNotIn("database_connect_gui_copy", sys.modules)` ตรวจชื่อที่ไม่มีใครใช้ (สำเนาลงทะเบียนเป็น `_dbc_copy_for_handoff_split_test`) จึงผ่านเสมอและไม่ได้พิสูจน์อะไร — ถ้าต้องการตรวจว่าการโหลดสำเนาไม่ทับโมดูลจริง ให้ใช้ `assertIs(sys.modules["database_connect_gui"], app)` แทน (ส่วนที่เหลือของ AC-4 test assert จริงและมี control case ที่ `:139-142`)
- [docs/design.md:33, :40, :44, :72] ยังเขียนว่า D1 "รออนุมัติ" / "ถ้า D1 อนุมัติ" / "ถ้าผู้ใช้อนุมัติ D1 ตัวเลือก 1" ทั้งที่ spec บันทึกว่าอนุมัติแล้ว 2026-12-17 — โดยเฉพาะ Live contract (`:72`) ซึ่งเป็นเอกสารถาวร ควรเขียนเป็นข้อกำหนดตรง ๆ ว่าคลาสหลักต้องมี hook ทั้งสอง
- [docs/tasks.md:8] "T2 เริ่มได้หลังผู้ใช้ตัดสิน D1 เท่านั้น" ล้าสมัยแล้ว (ลบตอน trim docs หลัง commit ได้)
- [handoff_gui.py:14-18] class docstring ที่เพิ่มมาไม่ใช่ส่วนที่ย้าย — ไม่ขัด AC-9 (AC-9 คุม method body) และมีประโยชน์ในการบอกสัญญา hook จึงแนะนำให้คงไว้; บันทึกไว้ให้รู้ว่าเป็นส่วนต่างเพียงจุดเดียวนอกเหนือ 2 hook call site

## ผลรัน test (AC-7)
- `python -m unittest discover -s tests -p "test_*.py"` บนเครื่องนี้: `Ran 2050 tests` / `OK` (ไม่มี failure, error, skipped) = baseline 2033 + test ใหม่ 17 (`test_handoff_constants_char.py` 3, `test_handoff_gui_split.py` 14) — ผ่าน AC-7
