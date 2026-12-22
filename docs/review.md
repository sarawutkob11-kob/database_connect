# Code Review — ข้อที่ยังเปิดอยู่

> ข้อที่แก้แล้วถูกลบออกเพื่อลด token — ดู git history (Review 15–17 Dec: `git show d35d6eb:docs/review.md`, Review Round 24: `git show 2dbef2a:docs/review.md`, Review ทั้ง codebase + Round 25 ฉบับเต็ม: `git show 45f5e94:docs/review.md`)
> เลขบรรทัดด้านล่างอ้างอิงโค้ดก่อน Round 25 (อาจเลื่อน) — ค้นด้วยชื่อฟังก์ชัน

## 🟡 Warning (ควรแก้)
- `show_table_data_selection_dialog` (~424 บรรทัด) dead code ไม่มีผู้เรียก — ถูกแทนด้วย `show_enhanced_table_data_selection_dialog` แต่ยังมีตรรกะแทรกค่า/ตั้งชื่อ variable ของตัวเอง (และเรียก `format_sql_value_list` โดยไม่ส่ง db_type) — ลบทิ้ง; ต้องแก้ `tests/test_r25_t5_qa_extra.py` (`test_all_callers_pass_db_type` assert ว่าชื่อนี้ต้องพบ 1 ครั้งพอดี) ก่อน
- `fetch_tables_in_background` (เดิม 10094, 10224): bare `except: pass` — inspect database/schema ใดล้ม รายการตารางหายเงียบ ผู้ใช้เข้าใจว่า DB ว่าง — เปลี่ยนเป็น `except Exception as e: log_suppressed(...)`
- (เดิม 4870–4932, 5340–5368) สลับ state กลางชั่วคราว (`self.sql_context`, `self.root = dialog`, `self.sql_template`, `self._excel_*`) แล้วเปิด dialog แบบ `wait=True` (nested event loop) ซ้ำ 3 ชุด — callback อื่นระหว่างรอเห็น state ผิดตัว — รวมเป็น context manager เดียว
- (เดิม 6977–6979, 8091, 8169) สร้างชื่อ `{TABLE_..._...}` inline แทน `table_variable_name()` — ตอนนี้ผลเท่ากัน แต่แก้กฎที่เดียวแล้ว render ไม่เจอ — เรียก helper แทน
- handler Ctrl+key ตาม keycode 3 ชุด (`_entry_ctrl_key`, `_text_ctrl_key`, `search_ctrl_key`) ซ้ำกันและซ้อนกับ `install_thai_layout_clipboard_bindings`; magic keycode; ไม่เช็ค Alt/AltGr — ถ้ารวมต้องคง: search ตัด whitespace ตอน paste, Entry Ctrl+A ย้าย cursor ไปท้าย, Text Ctrl+A ไม่ย้าย, Ctrl+V ใน Execution Logs ใช้ `_results_text_raw_insert` (O14) — ต้องเขียน test ก่อน
- `context_cut/copy/paste` กับ `context_cut_text/copy_text/paste_text` เหมือนกันทุกบรรทัด และใช้ bare `except:` — รวม และเปลี่ยนเป็น `except tk.TclError`
- [handoff_gui.py] docstring ของ `HandoffGlueMixin` บอกว่า host ต้องมีแค่ 2 เมธอด แต่จริงใช้ของ host ~25 ตัว และ state `_handoff_*` อ่านด้วย `getattr(..., default)` — เขียน contract ใน docstring หรือ `typing.Protocol` และ init state ใน `start_handoff_listener`

## 🔵 Suggestion (ทางเลือก)
- `reset_single_parameter` ถูกเรียกเฉพาะใน test — ถ้าลบต้องแก้ test
- import กลางไฟล์ (E402); `import time` ในฟังก์ชันหลายจุด; `import re as _re` ในเมธอด 1 จุด; f-string ไม่มี placeholder ที่เหลือ (~34 ชิ้น ส่วนใหญ่อยู่ในการต่อ string)
- ตัวแปรไม่ได้ใช้: `preset_path`, `val`, `fg` (ใช้ `_`); `insert_mode` ใน `update_preview` — preview ไม่แสดงต่างตามโหมดทั้งที่ trace ให้ refresh (ตัดสินใจแสดงโหมด หรือลบ trace)
- ฟังก์ชันใหญ่/ซ้อนลึก: `__init__` (~1,200 บรรทัด), `show_enhanced_table_data_selection_dialog` (**ไม่มี test**), `load_excel_template_dialog`, `export_jobs_to_excel`, `show_script_groups_dialog`, `show_reset_parameter_dialog`, `list_tables` (indent 15 ระดับ); โค้ด debounce/search/values canvas ซ้ำระหว่าง reset dialog กับ Excel dialog
- Magic values: `"=" * 150` 21 จุด, สี hex 540 จุด ทั้งที่มี `UI[...]`, font `"Arial"` 128 จุด
- Type hints ครบเพียง ~39%; attribute 39 ตัวสร้างนอก `__init__` → `getattr/hasattr` ป้องกัน ~70 จุด
- `print()` ~57 จุด (exe `--windowed` มองไม่เห็น) รวม debug print ใน `_execute_query_background`; การปฏิเสธ save mapping / template / app setting แจ้งด้วย `print` และยังขึ้น "📌 Mapping saved for future use" แม้ save ถูกปฏิเสธ — ส่งลง Execution Logs
- bare `except:` ที่เหลือ (`update_sync_interval` ฯลฯ) — เปลี่ยนเป็น exception เจาะจง
- trailing whitespace ในสตริง SQL ของ SQL Server (2 บรรทัด) — ลบได้ (เปลี่ยน literal แต่ไม่กระทบผล)
- ลำดับเมธอด: กลุ่ม SQL in-list reset (~52 static/classmethod) วางปนกลางคลาส GUI
- [Round 25] writable-CTE scan จับ `INSERT(...)` ของ MySQL ในวงเล็บเป็น DATA_CHANGE — จำกัดให้ตรวจเฉพาะ `(` หลัง `AS [NOT] MATERIALIZED` ของ CTE
- [Round 25] `_discard_session_connection`: `except Exception: pass` ไม่มี comment
- [Round 25] `strip_sql_terminator` ตัด `;` ท้าย Oracle `CREATE FUNCTION … USING impl_t;` และ trigger `… CALL p(...);` (เดิมคงไว้) — ยังไม่ได้ยืนยันกับ Oracle จริง; เพิ่มใน design.md หรือทดสอบมือ
- [Round 25] Export: ล้างอักขระควบคุมก่อน `splitlines()` ทำให้ `\x0b`/`\x0c` ไม่แยกบรรทัดเหมือนเดิม — สลับเป็นแยกบรรทัดก่อนแล้วล้าง
- [Round 25] Table Data insert ใช้ `self.db_type.get()` ต่างจากจุดอื่นที่ใช้ `literal_db_type(self)` — ใช้ให้เหมือนกัน
- [Round 25] `script_groups_unreadable_*.json` สร้างซ้ำทุก session จนกว่าจะ save — ไม่ทำซ้ำถ้ามีสำเนาเนื้อหาเดียวกัน / ใช้ชื่อ `_skipped_`
- [Round 25] Reset dialog: label ของ `IN x` กับ `NOT IN x` แสดงเหมือนกัน; Excel state เก่าที่ผูก `IN x` กับ template ที่มีแต่ NOT IN render ไม่ได้แล้ว
- [Round 25] `tests/test_r25_t5_qa_extra.py`: เงื่อนไข `... and False` เป็นโค้ดตาย; คอลัมน์แบบ `t."Acc"` จับคู่กับคอลัมน์ Excel `acc` ไม่ได้ใน `pick_in_list_choice` (พฤติกรรมเดิม)

## ข้อเสนอการจัดโครงสร้างที่ยังไม่ทำ (เรียงตามคุ้มค่า/ความเสี่ยง)
1. ใช้ `table_variable_name()` แทน inline, รวม `context_*`, ค่าคงที่ `"=" * 150` — ไม่เปลี่ยนพฤติกรรม, ต่ำ
2. แยกกลุ่ม SQL in-list reset ไปโมดูล `sql_reset.py` โดยคง alias ในคลาส — test ดีมาก, ต่ำ–กลาง
3. แยกฟังก์ชันระดับโมดูล SQL split/assess และ UI theme เป็นโมดูล; ไฟล์หลัก re-export — กลาง (ตรวจ PyInstaller)
4. รวม Ctrl+key handler 3 ชุด — ต้องเขียน test ก่อน, กลาง
5. context manager แทนการสลับ `self.root`/`self.sql_context` — กลาง
6. แตก `__init__` เป็น `_build_*()` — กลาง–สูง
7. แตก dialog ยักษ์ — สูง ทำหลังข้ออื่นและต้องเขียน test ก่อน
- Formatter: ยังไม่รัน black; ถ้าจะใช้ ตั้ง `line-length = 100` แล้วทำเป็น commit "format only" แยก + `.git-blame-ignore-revs`; ทำหลังลบ dead code และก่อนแยกโมดูล
