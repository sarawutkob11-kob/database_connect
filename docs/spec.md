# Spec — database_connect_gui

> AC ล่าสุด: AC-51

> งานที่เสร็จแล้ว (Round 1–24) ถูกลบออกจากไฟล์นี้เพื่อลด token ตามคำสั่งผู้ใช้ — ดูย้อนหลังได้จาก git history (Round 1–15: `git show ef6d896:docs/<file>`, Round 16: `git show 1373c92:docs/<file>`, Round 17: `git show b790c74:docs/<file>`, Round 18: `git show 356eab5:docs/<file>`, Round 19: `git show ce76624:docs/<file>`, Round 20–21: `git show 5604d6e:docs/<file>`; Round 24: `git show 2dbef2a:docs/<file>`; Refactor handoff glue: `git show 394427a:docs/<file>`)

## Round 26 — เคลียร์รายการเปิดทั้งหมดใน docs/review.md

### เป้าหมาย
ปิดทุกข้อที่ค้างใน review (Warning 7, Suggestion ทั้งหมดรวม [Round 25], ข้อเสนอจัดโครงสร้าง 1–7 + Formatter) โดยยึดกฎ `CLAUDE_CODE_FIX_PLAN.md`: **ห้ามเปลี่ยนผลลัพธ์ที่ผู้ใช้เห็น** เว้นข้อที่ระบุ "[USER-VISIBLE]" ซึ่งต้องได้รับการตัดสินจากผู้ใช้ก่อนทำ ผู้ได้ประโยชน์: ผู้ดูแลโค้ด (ลดความเสี่ยงบั๊ก/ขนาดไฟล์) และผู้ใช้ (error ไม่ถูกกลืนเงียบ)

### ขอบเขต / นอกขอบเขต
- In scope: ข้อใน A–E ด้านล่าง
- Out of scope: ฟีเจอร์ใหม่ใด ๆ, การเปลี่ยน schema ไฟล์ JSON, การเปลี่ยนสี/ฟอนต์ที่เห็นบนจอ, การแปลงสี hex 540 จุด/font 128 จุดทั้งหมด (ทำเฉพาะค่าคงที่ที่ผลเท่าเดิมแบบ 1:1 — ดู A5), การเติม type hints ให้ครบ 100% (ทำเฉพาะเมธอดที่แตะ)
- กฎทุกข้อ: ไม่แตะไฟล์ข้อมูลจริง (`db_profiles.json`, `saved_jobs.json`, `script_groups.json`, preset); test ใช้ `tempfile.TemporaryDirectory()`/stub; unittest ทั้งชุดต้องผ่านหลังจบแต่ละกลุ่ม; build exe หลังแก้โค้ด

### สถานะการตรวจโค้ด (ค้นด้วยชื่อ ณ ปัจจุบัน)
ทุกข้อยังเป็นจริง ไม่มีข้อไหนแก้ไปแล้ว ยกเว้นหมายเหตุ: `show_table_data_selection_dialog` (บรรทัด ~8004) ยังไม่มีผู้เรียก; bare `except:` เหลือ 14 จุด (context_* 8 จุด ~6521–6580, `update_sync_interval` ~6986, ~9577, `fetch_tables_in_background` ~10350/10480 และ ~10136, ~10605); `print(` 61 จุด; `reset_single_parameter` ~13077 (ใช้เฉพาะ test); Ctrl+key handler อยู่ที่ ~3380, ~3820, ~14899; `self.db_type.get()` 10 จุด; test_r25_t5_qa_extra.py บรรทัด 150 มี `and False` จริง

### กลุ่ม A — Cleanup ไม่เปลี่ยนพฤติกรรม (ความเสี่ยงต่ำ) — 7 ข้อ
- A1 ลบ dead code `show_table_data_selection_dialog` และปรับ `tests/test_r25_t5_qa_extra.py::test_all_callers_pass_db_type` (ไม่ assert ชื่อนี้ 1 ครั้งอีก; ลบเงื่อนไข `and False` ที่บรรทัด 150 ด้วย)
  - AC-1: Given โค้ดหลัง round, When ค้นชื่อ `show_table_data_selection_dialog` (เป็นคำเต็ม ไม่รวม `show_enhanced_...`), Then ไม่พบใน source; AC-2: test_r25_t5_qa_extra ผ่านและไม่มีโค้ด `and False`
- A2 ใช้ `table_variable_name()` แทนการสร้าง `{TABLE_...}` inline (3 จุดที่ review ระบุ)
  - AC-3: Given ชื่อตารางที่มี schema/อักขระพิเศษ/ตัวพิมพ์ต่าง, When สร้าง variable ผ่านทุกจุดเดิม, Then ผลเท่ากับ `table_variable_name()` และเท่ากับผลก่อนแก้ (golden); AC-4: ค้น source ไม่พบรูปแบบสร้าง `{TABLE_` ด้วย f-string นอก helper
- A3 `import` กลางไฟล์/`import time`/`import re as _re` ในฟังก์ชัน ย้ายขึ้นบนไฟล์; f-string ไม่มี placeholder เปลี่ยนเป็น string ธรรมดา; ตัวแปรไม่ใช้ (`preset_path` ที่ไม่ใช้, `val`, `fg` → `_`) 
  - AC-5: Given source, When รัน AST/pyflakes-style script (F541, E402, F841), Then ไม่พบรายการเหล่านี้ (ยกเว้นที่ import กลางไฟล์จำเป็นต้องอยู่ตำแหน่งนั้น ให้มี comment); AC-6: unittest ทั้งชุดผ่าน และ `python -c "import database_connect_gui"` ไม่ error
- A4 ลบ trailing whitespace ในสตริง SQL Server 2 บรรทัด
  - AC-7: Given SQL ที่ประกอบสำหรับ SQL Server, When เทียบ ผลหลัง `.strip()`/normalize whitespace, Then เท่าเดิม และไม่มีบรรทัดลงท้ายด้วยช่องว่างใน literal นั้น
- A5 ค่าคงที่ `SEPARATOR_LINE = "=" * 150` แทน 21 จุด (ผลลัพธ์เท่าเดิมทุกตัวอักษร); สี/ฟอนต์ ทำเฉพาะที่ map ไป `UI[...]` ค่าเดียวกันเป๊ะ
  - AC-8: Given Execution Logs/ข้อความที่ใช้ separator, When เทียบกับก่อนแก้, Then ข้อความเท่ากันทุกไบต์; AC-9: ไม่เหลือ literal `"=" * 150` ใน source
- A6 `_discard_session_connection`: ใส่ comment อธิบายเหตุผลของ `except Exception: pass` (ไม่เปลี่ยนโค้ด) — AC-10: source มี comment ติดกับ except นั้น
- A7 Test hygiene: ไม่มีเหลือ (ครอบใน A1)

### กลุ่ม B — แก้ bug / warning (ความเสี่ยงต่ำ–กลาง) — 7 ข้อ
- B1 `fetch_tables_in_background`: bare `except:` → `except Exception as e: log_suppressed(...)`
  - AC-11: Given inspect schema/database ตัวหนึ่ง raise, When fetch รัน, Then เรียก `log_suppressed` ด้วยข้อมูลที่ระบุ schema/db และรายการตารางของตัวอื่นยังมา ไม่ crash
- B2 bare `except:` ที่เหลือ (`update_sync_interval`, ~9577, ~10136, ~10605) → exception เจาะจง (tk.TclError / ValueError ตามบริบท) หรือ `Exception` + `log_suppressed`
  - AC-12: Given source, When AST scan, Then ไม่มี bare `except:` เหลือ; AC-13: Given ค่า sync interval ไม่ใช่ตัวเลข, When update, Then พฤติกรรมเดิม (ใช้ค่าเดิม/ค่า default ตามเดิม) ไม่ crash
- B3 รวม `context_cut/copy/paste` กับ `*_text` เป็น implementation เดียว (alias คงชื่อเดิมไว้), `except tk.TclError`
  - AC-14: Given Entry และ Text ที่มี selection/ไม่มี selection/clipboard ว่าง, When เรียกทั้ง 6 เมธอด, Then ผลเหมือนก่อนแก้ และไม่เกิด exception อื่นนอก TclError (ซึ่งถูกกลืน)
- B4 [R25] writable-CTE scan: ตรวจเฉพาะ `(` หลัง `AS [NOT] MATERIALIZED` ของ CTE เท่านั้น
  - AC-15: Given MySQL `WITH x AS (SELECT ...) SELECT ... FROM t WHERE c IN (INSERT(...))`-แบบฟังก์ชัน `INSERT(str,pos,len,new)` ใน SELECT, When `assess_sql`, Then จัดเป็น READ ไม่ใช่ DATA_CHANGE; AC-16: Given PostgreSQL `WITH d AS (DELETE FROM t RETURNING *) SELECT ...`, Then ยังเป็น DATA_CHANGE (regression)
- B5 [R25] Table Data insert ใช้ `literal_db_type(self)` แทน `self.db_type.get()`
  - AC-17: Given stub gui ที่ `db_type.get()` ต่างจาก `literal_db_type` (เช่น profile snapshot), When สร้าง insert/literal, Then ใช้ค่าจาก `literal_db_type`
- B6 [R25] `script_groups_unreadable_*.json` ไม่สร้างซ้ำทุก session: ข้ามถ้ามีสำเนาเนื้อหา (hash) เดียวกันอยู่แล้ว (คงชื่อเดิมไว้ ไม่เปลี่ยนเป็น `_skipped_` เว้นผู้ใช้ตัดสินใน Q6)
  - AC-18: Given ไฟล์ script_groups เสียใน temp dir, When load 3 ครั้ง, Then มีไฟล์สำเนา 1 ไฟล์ และข้อมูลเดิมไม่ถูกแตะ; AC-19: Given เนื้อหาเสียต่างกัน, Then สร้างสำเนาใหม่
- B7 [R25] Export: แยกบรรทัดด้วย `splitlines()` ก่อน แล้วล้างอักขระควบคุมต่อบรรทัด (ให้ `\x0b`/`\x0c` แยกบรรทัดเหมือนเดิม) **[USER-VISIBLE: เปลี่ยนผล export ของ \x0b/\x0c กลับเป็นพฤติกรรมก่อน R25 — ดู Q7]**
  - AC-20: Given ข้อความมี `a\x0bb` และ `a\x0cb`, When export (ล้าง log/cell), Then ผลแยกเป็น 2 บรรทัดและไม่มีอักขระควบคุมเหลือ

### กลุ่ม C — Refactor / แยกโมดูล (ความเสี่ยงกลาง) — 5 ข้อ (ลำดับ: C1 → C2 → C3 → C4 → C5)
- C1 ย้ายกลุ่ม SQL in-list reset (~52 static/classmethod) ไป `sql_reset.py` คง alias ในคลาสเดิม
  - AC-21: Given test เดิมทั้งหมดของ reset (`test_r2_reset_*`, `test_r25_*`), When รัน, Then ผ่านโดยไม่แก้ test; AC-22: `DatabaseConnectorGUI.<ชื่อเดิม>` ยังเรียกได้ทุกชื่อ (test เทียบรายชื่อ attribute ก่อน/หลัง)
- C2 แยกฟังก์ชันระดับโมดูล SQL split/assess เป็นโมดูล และ UI theme (`UI`) เป็นโมดูล; ไฟล์หลัก re-export ชื่อเดิม
  - AC-23: Given `from database_connect_gui import <ชื่อเดิมทุกตัว>`, When import, Then สำเร็จ (test เทียบรายชื่อ public); AC-24: `tests/test_r24_golden.py` ผ่านไม่แก้; AC-25: PyInstaller build รวมโมดูลใหม่และ exe เปิดได้ (ตรวจมือ + `--hidden-import` ถ้าจำเป็น)
- C3 เขียน test ก่อน แล้วรวม Ctrl+key handler 3 ชุด คงพฤติกรรม: search ตัด whitespace ตอน paste, Entry Ctrl+A ย้าย cursor ไปท้าย, Text Ctrl+A ไม่ย้าย, Ctrl+V ใน Execution Logs ใช้ `_results_text_raw_insert`; เพิ่มเช็ค Alt/AltGr และแทน magic keycode ด้วยค่าคงที่ — **[USER-VISIBLE เล็กน้อย: การเช็ค Alt/AltGr ทำให้ Ctrl+Alt+key/AltGr ไม่ถูก intercept — ดู Q8]**
  - AC-26: Given event จำลอง (keycode/state) ต่อ widget 3 ชนิด, When ส่ง Ctrl+A/C/V/X (layout อังกฤษและไทย), Then ผลตรงกับตารางพฤติกรรมข้างต้น (test เขียนและผ่านกับโค้ดเดิมก่อน refactor); AC-27: `test_thai_layout_clipboard.py` ผ่านไม่แก้
- C4 context manager เดียวแทนการสลับ `self.sql_context`/`self.root`/`self.sql_template`/`self._excel_*` (3 ชุด) ก่อนเปิด dialog `wait=True`
  - AC-28: Given dialog จำลองที่ raise ระหว่างรอ, When ออกจาก context, Then state ทุกตัวกลับค่าเดิม; AC-29: Given สำเร็จ, Then state คืนค่าเดิม และ dialog ได้ state ที่ตั้งไว้เหมือนก่อนแก้; AC-30: test เดิมของ dialog ผ่าน
- C5 จัดลำดับเมธอด: กลุ่ม SQL reset ออกจากกลาง class (ครอบด้วย C1) และ attribute ที่สร้างนอก `__init__` (39 ตัว) กำหนดค่าเริ่มต้นใน `__init__` (ลดการใช้ `getattr/hasattr` เฉพาะที่ปลอดภัย)
  - AC-31: Given สร้าง GUI ด้วย stub, When ตรวจ attribute 39 ตัว, Then มีอยู่ตั้งแต่หลัง `__init__` ด้วยค่า default เท่ากับที่โค้ดเดิม fallback; AC-32: unittest ทั้งชุดผ่าน

### กลุ่ม D — Refactor เสี่ยงสูง — 4 ข้อ — **[เลื่อนไป Round 27 ตาม Q4 — ไม่ทำรอบนี้; AC-33..AC-39 ไม่อยู่ใน tasks รอบนี้]** (ต้องเขียน characterization test ก่อนทุกข้อ)
- D1 แตก `__init__` (~1,200 บรรทัด) เป็น `_build_*()` ตามพื้นที่ UI
  - AC-33: Given stub Tk/ttk, When สร้าง GUI, Then widget/attribute ชุดเดียวกัน (snapshot รายชื่อ attribute + ลำดับ pack/grid/bindings หลัก) กับก่อนแก้; AC-34: ลำดับ init ที่มี dependency (profile ก่อน jobs ก่อน listener) คงเดิม (test ลำดับเรียก)
- D2 แตก dialog ยักษ์: `show_enhanced_table_data_selection_dialog` (ไม่มี test — ต้องเขียน test ก่อน), `load_excel_template_dialog`, `export_jobs_to_excel`, `show_script_groups_dialog`, `show_reset_parameter_dialog`, `list_tables` (ลด indent จาก 15 ระดับ)
  - AC-35: Given test ใหม่ที่เขียนกับโค้ดเดิม (ผลลัพธ์ SQL/variable/ไฟล์ export ของแต่ละ dialog), When refactor, Then ผ่านโดยไม่แก้ test; AC-36: `list_tables` ไม่มี indent เกิน 8 ระดับ (AST check) และ `test_list_tables_stop.py` ผ่าน
- D3 รวมโค้ด debounce/search/values canvas ที่ซ้ำระหว่าง reset dialog กับ Excel dialog เป็น helper เดียว
  - AC-37: Given helper, When จำลอง event ค้นหาถี่ ๆ, Then เรียก filter 1 ครั้งหลัง delay และผลกรองเท่าเดิมทั้งสอง dialog
- D4 [handoff_gui.py] เขียน contract ของ `HandoffGlueMixin` เป็น `typing.Protocol` + docstring (ระบุของ host ที่ใช้จริง ~25 ตัว) และ init state `_handoff_*` ใน `start_handoff_listener` แทน `getattr(..., default)`
  - AC-38: Given host stub ที่ขาดเมธอดใน Protocol, When ตรวจด้วย test (hasattr ตามรายการ), Then รายการ contract ตรงกับที่ mixin ใช้จริง (test สแกน `self.<name>` ใน handoff_gui.py เทียบ Protocol); AC-39: Given เรียก method ก่อน `start_handoff_listener`, Then ไม่ AttributeError และค่าเริ่มต้นเท่าเดิม; `test_handoff_*` ทั้งหมดผ่าน

### กลุ่ม E — Formatter (กลาง ต้องทำตามลำดับ) — 1 ข้อ
- E1 รัน black `line-length = 100` ใน `pyproject.toml` เป็น commit "format only" แยก + `.git-blame-ignore-revs` ทำ **หลัง A1 (ลบ dead code) และก่อน C1/C2 (แยกโมดูล)**
  - AC-40: Given ก่อน/หลัง black, When เทียบ AST (`ast.dump` ไม่รวม line/col) ของทุกไฟล์ .py, Then เท่ากัน; AC-41: unittest ทั้งชุดผ่าน; AC-42: มีไฟล์ `.git-blame-ignore-revs` และ commit format แยกจาก commit อื่น (ตรวจมือ)
  - หมายเหตุ: black ยังไม่ได้ติดตั้ง/ต้องตรวจก่อน; ไม่ format `dist/`, `superpowers-main/`

### กลุ่ม U — เปลี่ยนสิ่งที่ผู้ใช้เห็น (ต้องให้ผู้ใช้ตัดสินก่อน) — 5 ข้อ
- U1 `print()` 61 จุด (รวม debug print ใน `_execute_query_background` และการปฏิเสธ save mapping/template/app setting) → ส่งลง Execution Logs (ลบ debug print) **[USER-VISIBLE: Execution Logs มีบรรทัดใหม่]**
  - AC-43: Given save ถูกปฏิเสธ (stub), When เกิดเหตุการณ์, Then ข้อความถูกเขียนลง Execution Logs และไม่มี `print` เหลือใน source (AST) ยกเว้น `__main__`/CLI ที่ระบุ; test_r7_console_print.py ปรับตามนี้
- U2 ไม่แสดง "📌 Mapping saved for future use" เมื่อ save ถูกปฏิเสธ (บรรทัด ~7206) **[USER-VISIBLE]**
  - AC-44: Given save mapping ถูกปฏิเสธ, When แสดง success message, Then ไม่มีข้อความ "📌 Mapping saved"; Given save สำเร็จ, Then ยังมี
- U3 Reset dialog: label `IN x` กับ `NOT IN x` ต้องต่างกัน และจัดการ Excel state เก่าที่ผูก `IN x` กับ template ที่มีแต่ NOT IN (แจ้งเตือน/ล้างผูกแทน render ไม่ได้เงียบ ๆ) **[USER-VISIBLE]**
  - AC-45: Given template มีทั้ง `IN x` และ `NOT IN x`, When สร้าง label, Then 2 label ไม่ซ้ำกัน; AC-46: Given Excel state ผูก IN แต่ template มีแต่ NOT IN, When load, Then ไม่ crash และแจ้งผู้ใช้/ข้ามการผูกตามตัวเลือกใน Q3
- U4 `insert_mode` ใน `update_preview`: ตัดสินใจแสดงโหมดใน preview **หรือ** ลบ trace (Q1) **[USER-VISIBLE ถ้าเลือกแสดงโหมด]**
  - AC-47 (ทางเลือกแสดง): Given insert_mode เปลี่ยน, When refresh, Then preview ต่างตามโหมด; AC-48 (ทางเลือกลบ): Then ไม่มี trace/ตัวแปร `insert_mode` ใน `update_preview` และ preview เท่าเดิมทุกโหมด
- U5 `reset_single_parameter` (~13077) ใช้เฉพาะ test: ลบ + ปรับ test (Q2) — ไม่เปลี่ยนที่ผู้ใช้เห็น แต่แตะ test
  - AC-49: Given ลบแล้ว, When ค้น source/test, Then ไม่มีการอ้างถึง และ test ที่เคยครอบเปลี่ยนไปครอบเมธอดที่ใช้งานจริง

### Review ข้อ [R25] อื่นที่ต้องการตัดสิน (ไม่มีโค้ดเปลี่ยนจนกว่าจะตอบ)
- `strip_sql_terminator` Oracle `CREATE FUNCTION … USING impl_t;` / trigger `… CALL p(...);` — ทางเลือก (ก) บันทึกลง design.md เป็นพฤติกรรมที่ยังไม่ยืนยันกับ Oracle จริง (ไม่แก้โค้ด; AC-50: design.md มีหัวข้อนี้) หรือ (ข) เปลี่ยนพฤติกรรม (ต้อง Oracle จริงยืนยัน)
- คอลัมน์ `t."Acc"` จับคู่ Excel `acc` ไม่ได้ใน `pick_in_list_choice` — คงพฤติกรรมเดิม บันทึกใน design.md (AC-51: มีบันทึก; test ยัง assert พฤติกรรมเดิม)

### ลำดับที่แนะนำ
A1 → B → A2–A6 → E1 (format) → C1–C5 → U — รัน unittest ทั้งชุดหลังจบแต่ละข้อ (กลุ่ม D เลื่อนไป Round 27; ลำดับละเอียดใน `docs/tasks.md`)

### ข้อจำกัด / สมมติฐาน
- เลขบรรทัดใน review เก่า ใช้ชื่อฟังก์ชันค้นแทน; ไม่มี Oracle/DB จริงให้ทดสอบ (ใช้ stub/sqlite)
- Test ที่ต้องแก้ (A1, U1, U5) แก้เพียงเท่าที่จำเป็น ไม่ลด coverage
- งาน C2 ต้องตรวจ PyInstaller (โมดูลใหม่ถูกรวมใน exe) และ build exe ตามกฎ

### การตัดสินของผู้ใช้ (อนุมัติแล้ว — เลือกค่าแนะนำทั้ง 10 ข้อ)
- Q1: ลบ trace `insert_mode` ใน `update_preview` → ใช้ AC-48 (AC-47 ไม่ใช้)
- Q2: ลบ `reset_single_parameter` + ปรับ test
- Q3: label `IN x` / `NOT IN x` ต่างกัน; การผูก Excel เก่าที่ render ไม่ได้ → ข้ามการผูกและแจ้งใน Execution Logs
- Q4: รอบนี้ทำ A, B, C, E, U — กลุ่ม D เลื่อนไป Round 27
- Q5: รัน black `line-length = 100` เป็น commit "format only" แยก + `.git-blame-ignore-revs` หลัง A1 ก่อน C1/C2 (ถ้า black ยังไม่ได้ติดตั้ง ต้องถามผู้ใช้ก่อนติดตั้ง)
- Q6: คงชื่อ `script_groups_unreadable_*` + กันซ้ำด้วย hash
- Q7: Export `\x0b`/`\x0c` แยกบรรทัดก่อนล้าง (B7)
- Q8: Ctrl+key เช็ค Alt/AltGr (C3)
- Q9: `strip_sql_terminator` Oracle → (ก) บันทึกใน design.md ไม่เปลี่ยนพฤติกรรม
- Q10: ทำทั้ง U1 (print → Execution Logs) และ U2

### คำถามที่ผู้ใช้ต้องตัดสิน (ตอบแล้ว — ดูหัวข้อด้านบน)
1. Q1 `insert_mode` ใน `update_preview`: แสดงโหมด หรือลบ trace — แนะนำ **ลบ trace** (ไม่เปลี่ยนที่เห็น)
2. Q2 ลบ `reset_single_parameter` + ปรับ test — แนะนำ **ลบ**
3. Q3 Reset dialog IN/NOT IN (U3): label ต่างกันและ state เก่า — แนะนำ **label ต่างกัน (`IN x` / `NOT IN x`) และข้ามการผูกเก่าพร้อมแจ้งใน Execution Logs**
4. Q4 กลุ่ม D (เสี่ยงสูง): ทำรอบนี้หรือแยกรอบ — แนะนำ **แยกเป็น Round 27** ทำ A, B, C, E, U ก่อน
5. Q5 black (E1): รัน `line-length = 100` commit แยก + `.git-blame-ignore-revs` — แนะนำ **รัน**
6. Q6 ชื่อไฟล์ `script_groups_unreadable_*` — แนะนำ **คงชื่อเดิม + กันซ้ำด้วย hash**
7. Q7 Export `\x0b/\x0c` (B7) — แนะนำ **ทำ** (กลับเป็นแยกบรรทัดเหมือนก่อน R25)
8. Q8 Ctrl+key เช็ค Alt/AltGr (C3) — แนะนำ **ทำ** แต่ถ้าไม่มั่นใจกับแป้นพิมพ์ไทย ให้คงเดิมแล้วแค่รวมโค้ด
9. Q9 `strip_sql_terminator` Oracle — แนะนำ **(ก) บันทึกใน design.md ไม่เปลี่ยนพฤติกรรม**
10. Q10 U1 print → Execution Logs และ U2 ซ่อน "Mapping saved" เมื่อถูกปฏิเสธ — แนะนำ **ทำทั้งคู่**
