# Spec — database_connect_gui

> AC ล่าสุด: AC-76

> งานที่เสร็จแล้ว (Round 1–27) ถูกลบออกจากไฟล์นี้เพื่อลด token ตามคำสั่งผู้ใช้ — ดูย้อนหลังได้จาก git history (Round 1–15: `git show ef6d896:docs/<file>`, Round 16: `git show 1373c92:docs/<file>`, Round 17: `git show b790c74:docs/<file>`, Round 18: `git show 356eab5:docs/<file>`, Round 19: `git show ce76624:docs/<file>`, Round 20–21: `git show 5604d6e:docs/<file>`; Round 24: `git show 2dbef2a:docs/<file>`; Refactor handoff glue: `git show 394427a:docs/<file>`; Round 26: `git show 6edc0d8:docs/<file>`; Round 27 (T40–T44): `git show dd313f3:docs/<file>`)

## Round 27 — รอตรวจมือ (โค้ดเสร็จและ commit แล้ว)
- AC-62 [manual]: Connect Oracle ไปยัง host ที่ต่อไม่ติด (เช่น ปิด VPN) ด้วย exe; ระหว่างรอต้องลากหน้าต่างและเลื่อนหน้าจอได้ ไม่ขึ้น "Not Responding" และจบด้วย dialog error แล้ว Connect ใหม่ได้
- AC-75 [manual]: ต่อ PostgreSQL จริง รัน `SELECT pg_sleep(60)` แล้วกด Stop; query ต้องจบภายในไม่กี่วินาที, `pg_stat_activity` ไม่มี query นั้นค้าง และรัน `SELECT 1` ต่อได้

## งานเปิด — กลุ่ม D: Refactor เสี่ยงสูง (เลื่อนจาก Round 26 ตาม Q4; ยังไม่กำหนดรอบ; ต้องเขียน characterization test ก่อนทุกข้อ)
- D1 แตก `__init__` (~1,200 บรรทัด) เป็น `_build_*()` ตามพื้นที่ UI
  - AC-33: Given stub Tk/ttk, When สร้าง GUI, Then widget/attribute ชุดเดียวกัน (snapshot รายชื่อ attribute + ลำดับ pack/grid/bindings หลัก) กับก่อนแก้; AC-34: ลำดับ init ที่มี dependency (profile ก่อน jobs ก่อน listener) คงเดิม (test ลำดับเรียก)
- D2 แตก dialog ยักษ์: `show_enhanced_table_data_selection_dialog` (ไม่มี test — ต้องเขียน test ก่อน), `load_excel_template_dialog`, `export_jobs_to_excel`, `show_script_groups_dialog`, `show_reset_parameter_dialog`, `list_tables` (ลด indent จาก 15 ระดับ)
  - AC-35: Given test ใหม่ที่เขียนกับโค้ดเดิม (ผลลัพธ์ SQL/variable/ไฟล์ export ของแต่ละ dialog), When refactor, Then ผ่านโดยไม่แก้ test; AC-36: `list_tables` ไม่มี indent เกิน 8 ระดับ (AST check) และ `test_list_tables_stop.py` ผ่าน
- D3 รวมโค้ด debounce/search/values canvas ที่ซ้ำระหว่าง reset dialog กับ Excel dialog เป็น helper เดียว
  - AC-37: Given helper, When จำลอง event ค้นหาถี่ ๆ, Then เรียก filter 1 ครั้งหลัง delay และผลกรองเท่าเดิมทั้งสอง dialog
- D4 [handoff_gui.py] เขียน contract ของ `HandoffGlueMixin` เป็น `typing.Protocol` + docstring (ระบุของ host ที่ใช้จริง ~25 ตัว) และ init state `_handoff_*` ใน `start_handoff_listener` แทน `getattr(..., default)`
  - AC-38: Given host stub ที่ขาดเมธอดใน Protocol, When ตรวจด้วย test (hasattr ตามรายการ), Then รายการ contract ตรงกับที่ mixin ใช้จริง (test สแกน `self.<name>` ใน handoff_gui.py เทียบ Protocol); AC-39: Given เรียก method ก่อน `start_handoff_listener`, Then ไม่ AttributeError และค่าเริ่มต้นเท่าเดิม; `test_handoff_*` ทั้งหมดผ่าน

