# Code Review (บางส่วน) — Round 26 T1–T12, T14, T16 — 2026-12-22

> สายข้าง: review ล่วงหน้าก่อนผู้ใช้อนุมัติ commit T1–T13. T12 (`[~]`) และ T13 ยังทำอยู่ในสายหลัก โค้ดส่วนนั้นอาจยังเปลี่ยน
> เลขบรรทัดอ้างอิงจาก working tree ณ เวลาที่ review (ไฟล์หลักยังถูกแก้อยู่ เลขอาจเลื่อน ใช้ชื่อฟังก์ชันค้นแทนได้)
> ขอบเขต: `git diff HEAD` ของ `database_connect_gui.py`, `pyproject.toml`, test ที่แก้ 6 ไฟล์ และ `tests/test_r26_*.py` ที่เกี่ยวกับ T1–T12/T14/T16

## สรุป
**ผ่าน (ไม่มีอะไรขวางการ commit T1–T13)**: 🔴 0, 🟡 2, 🔵 9

รัน test เฉพาะไฟล์ (ไม่ได้รันชุดเต็ม): `test_r26_a2/a5/b1/b2/b3/b4/b5/b6/b7/t8_qa_extra/lint/t11_t12_t24_prewritten/module_surface`, `test_r25_t5_qa_extra`, `test_r25_t7_export_log`, `test_r25_review_qa_extra` → `Ran 191 tests … OK (expected failures=2)` (expectedFailure 2 ตัวที่เหลือเป็นของ T24 ซึ่งยังไม่เริ่ม)

ตรวจตาม AC แล้ว:
- T1 (AC-1/2): ไม่พบ `show_table_data_selection_dialog` ใน source แล้ว ฟังก์ชัน/เมธอดที่ถูกเรียกจากก้อนที่ลบไปยังมีผู้เรียกอื่นอยู่ทุกตัว (`insert_data` เป็น closure ภายในก้อนนั้นเอง) และไม่มี `and False` เหลือ
- T2/T3/T4 (AC-11–14): ไม่มี bare `except:` เหลือใน `database_connect_gui.py` และ `handoff_*.py`. `log_suppressed` ใน worker ไปที่ `logging` (ไม่แตะ Tk) จึงปลอดภัยต่อ thread
- T5 (AC-15/16) **ความปลอดภัย**: ลองกับเคสเลี่ยงแล้วยังเป็น DATA_CHANGE ทุกเคส ได้แก่ comment ระหว่าง `AS` กับ `(` หรือระหว่าง `(` กับ DML, `d(a) AS (…)`, `MATERIALIZED` / `NOT MATERIALIZED`, ตัวพิมพ์เล็ก, CTE ตัวที่ 2, `WITH RECURSIVE`, CTE ซ้อน. เคสที่ตอนนี้กลายเป็น READ_ONLY (`AS ((DELETE …))`, DML ในวงเล็บที่ไม่ใช่ CTE) เป็น SQL ที่ผิดไวยากรณ์ในทุก DB (PG รับ DML ได้เฉพาะในตัว CTE ที่เป็น `'(' PreparableStmt ')'`) และ path READ_ONLY ก็รันแบบอ่านอย่างเดียวอยู่แล้ว จึงไม่มีทางเขียนข้อมูลผ่าน path นี้ได้
- T6 (AC-17): `literal_db_type(self)` → `_sql_identifier_db_type()` ใช้ snapshot ของ connection ซึ่งถูกเรียกจาก callback ของปุ่มบน main thread จึงไม่ติดกฎ thread
- T7 (AC-18/19) **ข้อมูลหาย**: ใช้ sha256 เทียบทั้งไฟล์ (สำเนาที่ถูกตัดกลางทางจะ hash ไม่ตรง จึงสร้างสำเนาใหม่). ถ้า hash ไม่ได้หรืออ่านไฟล์ไม่ได้ จะถือว่า "ไม่มีสำเนาเดิม" แล้วสร้างใหม่ (fail-safe). save ถูก block เฉพาะเมื่อไม่มีสำเนาจริงเท่านั้น. jobs/profiles ยังสร้างสำเนาทุกครั้งเหมือนเดิม และ `glob.escape` ครอบ path ที่มี `[ ]` ไว้แล้ว
- T8 (AC-20) export: `_excel_safe_lines` เป็นฟังก์ชันล้วน (ปลอดภัยต่อ thread), บรรทัดที่ขึ้นต้นด้วย `=` ยังเป็น literal string (`data_type == "s"`) และขีดจำกัด 32,767 ตัวอักษร / แถวเต็มยังทำงานกับบรรทัดที่ถูกแยก
- T9–T11: `table_variable_name` ให้ผลเท่าสูตร inline เดิม (`str(x).upper()`), ไม่มี `time_module` / `_time` / `_re` เหลือ และไม่มีตัวแปรชื่อ `time` มาบังโมดูล
- T12 (ทำถึงตอนนี้): font/สีที่แทนตรงกับ `UI[...]` / `UI_FONT_*` ทุกตัวอักษร และ `UI` ไม่ถูกแก้ระหว่างรัน จึงไม่มีอะไรที่ผู้ใช้เห็นเปลี่ยน
- T14: `pyproject.toml` มีค่าตาม design (ไม่มี `superpowers-main` แล้วเพราะลบออกใน 13ca1d2) และเครื่องนี้ติดตั้ง black 26.12.0 แล้ว
- พฤติกรรมที่ผู้ใช้เห็นเปลี่ยน มีเฉพาะส่วนที่อนุมัติ/ระบุใน design: B7 (`\x0b`/`\x0c`/`\x1c–\x1e` แยกบรรทัด) และ B2 (callback ของ double-click ที่ error จะมีบรรทัด `⚠ Table double-click action failed: <Name>` ใน Execution Logs)

## 🔴 Critical (ต้องแก้ก่อน merge)
- ไม่มี

## 🟡 Warning (ควรแก้)
- [tests/test_r26_t8_qa_extra.py:14, :32] (เรื่องที่รู้แล้ว) `from test_r26_b7_export_lines import ExportLinesTests as _Base` ทำให้ unittest loader เห็น `_Base` เป็น TestCase ใน module นี้ และ `RealWorkbookTests(_Base)` ก็สืบทอด test ทั้ง 7 ตัวมาด้วย ผลคือ test 7 ตัวของ `ExportLinesTests` ถูกรัน 3 ครั้งในชุดเต็ม (รันไฟล์นี้ไฟล์เดียวได้ `Ran 21` ซึ่ง 14 ตัวเป็นตัวซ้ำ) — ผลกระทบ: จำนวน test เกินจริง, ใช้เวลาเพิ่ม (export จริง + openpyxl) และถ้า test ใน b7 fail จะเห็น fail 3 ครั้งจนสับสน — แนวทางแก้: ย้าย helper (`_data_job`, `_empty_job`, `_sql_cells`, `_assert_no_control`, setUp ที่ patch) ไปไว้ใน mixin ที่ไม่ใช่ TestCase แล้วให้ทั้งสองไฟล์สืบทอด หรือ `import test_r26_b7_export_lines as b7` แล้วสืบทอด mixin นั้น (ห้ามให้ชื่อคลาส TestCase อยู่ใน namespace ของ module)
- [tests/test_r2_reset_parameter.py:665–692 (`_dialog_reset_column`), tests/test_r2_auto_where.py:16–17] test ของ U5 (T25) ที่ย้ายไปแล้ว ดึง closure 5 ตัวของ `show_reset_parameter_dialog` ด้วยชื่อ (`selected_of`, `build_reset_values`, `render_sql`, `write_sql`, `reset_selected`) แล้วป้อนตัวแปรอิสระผ่าน dict `env` ที่เขียนตายตัว (`column_var`, `column_selected`, `close_after_selected`, `render_values`, …). ส่วน T26 (U3 แก้ `column_label` และ Excel state ใน dialog เดียวกัน) และ T21 กำลังจะแตะ dialog นี้ — ผลกระทบ: ถ้า closure เหล่านี้อ้างตัวแปรใหม่ test จะล้มด้วย `NameError` แบบเห็นชัด (ไม่ผ่านแบบผิด ๆ) แต่ test ราว 125 ตัวของ reset จะแดงพร้อมกันจนต้องไล่หาว่าเป็นบั๊กจริงหรือแค่ harness — แนวทางแก้: ใน T26 ให้ developer อัปเดต `env` ไปพร้อมกัน หรือให้ harness สร้าง `env` จากชื่อตัวแปรอิสระที่ AST หาได้ (ใส่ `mock.Mock()` ให้ชื่อที่ไม่รู้จัก) แล้ว assert เฉพาะชื่อที่ test สนใจ. ไม่กระทบ T15 (AST ไม่ขึ้นกับรูปแบบ black)

## 🔵 Suggestion (ทางเลือก)
- [database_connect_gui.py:259, :274] `_file_sha256` / `_identical_unreadable_copy` เพิ่ม `import hashlib` / `import glob` ใน function ใหม่ ซึ่งสวนกับแนวทางของ T10 (A3) ที่เพิ่งย้าย import ขึ้นบนไฟล์ แม้ `test_r26_lint` จะไม่จับเพราะตรวจเฉพาะ `time`/`re` — ควรย้ายไป top-level (เป็น stdlib ไม่มีผลกับเวลาเริ่ม exe)
- [database_connect_gui.py:5262–5268] ใน path "group entries malformed" ถ้า `_identical_unreadable_copy(path) or preserve_unreadable_file(path)` ล้มทั้งคู่ จะเรียก `_handle_unreadable_file(..., dedupe=True)` ซึ่ง hash ซ้ำแล้วลอง copy อีกรอบ — ผลไม่ผิด (รอบสองอาจสำเร็จถ้าไฟล์ถูกล็อกชั่วคราว) แต่ซ้ำซ้อน ถ้าตั้งใจให้ลองซ้ำควรใส่ comment ไว้
- [database_connect_gui.py:268–289] `_identical_unreadable_copy` hash สำเนา `script_groups_unreadable_*.json` ทุกไฟล์ทุกครั้งที่โหลด ซึ่งสำเนาที่สะสมจากก่อน Round 26 (ที่สร้างทุก session) อาจมีหลายสิบไฟล์ใน OneDrive และถ้าเป็นไฟล์แบบ online-only การอ่านจะทำให้ต้องดาวน์โหลด — ไฟล์ JSON เล็กจึงยังรับได้ แต่ถ้าจะลดได้ให้เทียบ `os.path.getsize` ก่อน hash
- [database_connect_gui.py:326] `_excel_safe_lines` คืน `[]` เมื่อ `text` ไม่ใช่ str ขณะที่เดิม `strip_illegal(x).splitlines()` จะ raise `AttributeError` (job นั้นถูกนับ Failed) ซึ่งเปลี่ยนผลเฉพาะกรณี `query` ไม่ใช่ str (ตอนนี้ไม่มีทางเกิดจาก UI) แต่ควรบันทึกไว้ใน docstring. นอกจากนี้ annotation `list[str]` ต่างจากที่อื่นในไฟล์ที่ใช้ `List[...]` จาก typing
- [database_connect_gui.py:6603] comment "หรือไม่รองรับ select_range" ไม่ตรงกับโค้ด เพราะ widget ที่ไม่มี `select_range` จะ raise `AttributeError` ซึ่งไม่ถูกจับแล้ว (ปัจจุบัน entry menu ผูกกับ Entry 5 ช่องเท่านั้น จึงไม่เกิดจริง) — แก้ comment ให้เหลือแค่ "widget ปิดไปแล้ว"
- [database_connect_gui.py:7025–7031] `update_sync_interval` เดิมกลืนทุก exception รวมถึงที่มาจาก `schedule_next_sync_check()` ตอนนี้กลืนแค่ `ValueError`/`TclError` ซึ่งตรงตาม design (B2) แต่ควรรู้ว่า error อื่นจาก scheduler จะไปที่ `report_callback_exception` (ใน exe แบบ windowed จะเงียบ)
- [tests/test_r26_a5_separator.py:37–40, :124–126] การตรวจแบบ `assertNotIn("{'='*150}", SRC)` / `SRC.count('font=("Segoe UI Semibold", 13)') == 0` เป็นการตรวจข้อความแบบปฏิเสธ หลัง black (T15) อาจเปลี่ยนรูปแบบ (เช่นเว้นวรรค) จนการตรวจนี้ผ่านเสมอโดยไม่ตรวจอะไรจริง ส่วน AST check (`_is_mult`, use count) ยังครอบอยู่จึงไม่เสียหาย. อีกเรื่องคือ `test_use_count_14` (:41) ล็อกจำนวน 14 ตายตัว ถ้า T29 (U1b) ลบ/ย้าย `print` ของรายชื่อ database SQL Server ที่ใช้ `SEPARATOR_LINE` 2 จุดใน `fetch_tables_in_background` ต้องแก้จำนวนนี้พร้อมกัน
- [tests/test_r26_lint.py:129] `tokenize.FSTRING_START` มีเฉพาะ Python ≥ 3.12 (เครื่องนี้ 3.14 จึงผ่าน) แต่ถ้ารันบน 3.11 หรือต่ำกว่าจะเป็น `AttributeError` ไม่ใช่ skip — ใส่ `skipUnless(hasattr(tokenize, "FSTRING_START"))` หรือระบุเวอร์ชันขั้นต่ำใน CLAUDE.md
- [tests/test_r26_b4_cte.py:78–85] test ล็อกว่า DML ในวงเล็บที่ไม่ใช่ CTE เป็น READ_ONLY ซึ่งถูกต้องตามเหตุผลที่เขียนไว้ใน docstring แต่ควรเพิ่มอีกเคส `AS ((DELETE …))` (ตอนนี้ได้ READ_ONLY และก่อน T5 ได้ DATA_CHANGE) เพื่อให้พฤติกรรมที่เปลี่ยนเห็นได้ใน test เดียวกัน
