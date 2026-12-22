# Tasks — database_connect_gui

> งานที่เสร็จแล้วถูกลบออกจากไฟล์นี้เพื่อลด token ตามคำสั่งผู้ใช้ — ดูย้อนหลังได้จาก git history (Round 1–15: `git show ef6d896:docs/<file>`, Round 16: `git show 1373c92:docs/<file>`, Round 17: `git show b790c74:docs/<file>`, Round 18: `git show 356eab5:docs/<file>`, Round 19: `git show ce76624:docs/<file>`, Round 20–21: `git show 5604d6e:docs/<file>`, Review 15–17 Dec W1–W18: `git show d35d6eb:docs/<file>`, W19–W20: `git show daf14a3:docs/<file>`, W21 + Refactor handoff glue: `git show 394427a:docs/<file>`, Round 24: `git show 2dbef2a:docs/<file>`)

## Round 25 — แก้บั๊กจากการหาบั๊ก + review ทั้ง codebase (2026-12-21)

ผู้ใช้อนุมัติ: แก้ C1 + O1–O15 แล้วค่อยจัดโค้ดระดับ 1 (T8) — ข้อ 🟡 ไม่อยู่ในรอบนี้
กฎร่วมทุก task: แก้น้อยที่สุด, เขียน test ที่ fail ก่อนแก้ (tempfile + stub, ห้ามแตะไฟล์ข้อมูลจริง/DB จริง), ห้ามเปลี่ยนผลลัพธ์ที่ผู้ใช้เห็นนอกจากตัวบั๊กเอง, เลขบรรทัดอ้างอิงจาก commit bb63fb0 (อาจเลื่อนหลัง task ก่อนหน้า — ค้นด้วยชื่อฟังก์ชัน)

### T1 — ไฟล์ JSON ข้อมูลหาย (C1, O15)
- [x] C1 Save Template (`save_query_template` ~7210–7262, `self.query_templates = {}` ~3008, load ~7293–7313): ก่อน save ให้อ่านไฟล์เดิม + `validate_query_templates` แล้ว merge; ถ้าไฟล์มีอยู่แต่อ่าน/parse ไม่ได้ → ปฏิเสธ save พร้อม messagebox ไม่เขียนทับ; เขียนด้วย `write_json_atomic`
- [x] O15 `table_mappings.json` (~7170–7187) และ `_save_app_setting` / `app_settings.json` (~8693–8708): ถ้าไฟล์มีอยู่แต่อ่านไม่ได้ ห้ามเขียนทับด้วยค่าว่าง/ค่าเดียว (ปฏิเสธ + log); เปลี่ยนจุดเขียน JSON ที่ไม่ atomic ทั้ง 5 จุด (~4025, 5115, 7174, 7256, 8705) ให้ใช้ `write_json_atomic`

### T2 — profile / Script Groups (O7–O10)
- [x] O7 Script Groups (~5028–5071): group ที่โครงสร้างผิดถูกทิ้งตอนโหลดเงียบๆ แล้ว save ถัดไปทำให้หายถาวร; `"groups"` เป็น dict → `[]` เงียบ; backup "ครั้งเดียวต่อ session" ถูกเขียนทับใน session ถัดไป → ต้องไม่สูญข้อมูลเดิม (เช่น backup ชื่อมี timestamp หรือไม่ทับ backup ที่มีอยู่ และไม่ save ทับเมื่อโหลดแล้วต้องทิ้งข้อมูล โดยไม่แจ้ง)
- [x] O8 `last_used_profile` ผิดรูป (อยู่ใน `"profiles"` ตอน import หรือค่าไม่ใช่ str) → TypeError ตอนเปิดแอป (~4069–4071, 11906–11909, 12108–12109, main ~15328) → ต้องเปิดแอปได้ ข้ามค่าเสีย
- [x] O9 `on_closing` → `save_last_used_profile` (~15266, 11935–11954) เขียน `db_profiles.json` ทั้งไฟล์จาก memory → ต้องอ่านไฟล์ล่าสุดจากดิสก์แล้วอัปเดตเฉพาะ `last_used_profile` (atomic) ไม่ทับ profile ที่ OneDrive sync มา
- [x] O10 เลือก profile เดิมซ้ำใน combobox (~11981–11992, 12063, 12084–12089) → disconnect + ล้าง SQL ที่ยังไม่บันทึก + reset ช่อง → ถ้าชื่อเดิมกับที่โหลดอยู่ ให้ไม่ทำอะไร

### T3 — guard หลายคำสั่ง / การจำแนก SQL (O1, O2)
- [x] O1 `_is_plsql_block` (~965–984): ข้อความต่อไปนี้ต้องแยกได้ ≥2 statement (ไม่ถูกนับเป็น block เดียว): PG `CREATE TRIGGER ... EXECUTE FUNCTION f(); DELETE FROM t;`, `BEGIN ISOLATION LEVEL SERIALIZABLE; DELETE ...; COMMIT;`, `BEGIN READ ONLY; ...`, `DECLARE c CURSOR FOR SELECT 1; DELETE ...;`, PG `CREATE FUNCTION f(a int) RETURNS int LANGUAGE sql RETURN a + 1; DELETE ...;`, SQL Server `CREATE TYPE dbo.T AS TABLE (id int); DELETE ...;`, `CREATE TYPE ssn FROM varchar(11); DELETE ...;` — แนวทาง: BEGIN เป็น block เฉพาะเมื่อคำถัดไปไม่ใช่ ISOLATION/READ/DEFERRABLE/NOT/TRANSACTION/WORK; CREATE TRIGGER เป็น block เฉพาะเมื่อมี BEGIN/DECLARE/COMPOUND; CREATE TYPE เป็น block เฉพาะรูป Oracle (`AS|IS OBJECT|TABLE OF|VARRAY|VARYING ARRAY`, `UNDER`, `BODY`); `DECLARE <name> CURSOR` ไม่ใช่ block. Oracle PL/SQL/trigger/type ที่เคยผ่านต้องผ่านเหมือนเดิม (test r24 golden ทุกตัว)
- [x] O2 สาขา WITH ใน `_classify_sql_statement` (~1038–1054): CTE ที่ body ขึ้นต้นด้วย INSERT/UPDATE/DELETE/MERGE → DATA_CHANGE; `EXPLAIN (... ANALYZE ...) <DML>` (ANALYZE ใน option วงเล็บ) → จัดเหมือน EXPLAIN ANALYZE เดิม

### T4 — session state ค้างใน pool (O3)
- [x] O3 `_execute_modification` (~8570–8587): หลังรันคำสั่งที่เปลี่ยน session (`ALTER SESSION`, `USE <db>`, `SET search_path`/`SET SCHEMA`/`SET ROLE`/`SET SESSION ...` ฯลฯ) ให้ invalidate connection นั้น (ไม่คืนเข้า pool พร้อม state) + เขียน log บอกว่าค่า session ไม่ถูกเก็บไว้ใช้กับการรันครั้งถัดไป; คำสั่งเหล่านี้ต้องไม่ถูกจัดเป็น SCHEMA_CHANGE พร้อมคำเตือน DDL ผิดๆ ถ้าแก้ได้โดยไม่กระทบส่วนอื่น (ถ้ากระทบให้คงหมวดเดิม)

### T5 — ค่า Excel ลง SQL (O4, O5)
- [x] O4 `_format_excel_sql_values` (~12679–12709) และ `format_sql_value` (~1260–1270): db_type MySQL/MariaDB → escape `\` เป็น `\\` ใน literal (DB อื่นไม่เปลี่ยน)
- [x] O5 `_detect_sql_in_lists` / label (~14555) / `_replace_column_in_list` (~12718–12725) / `__FIRST_IN_LIST__` (~12789–12810): label ต้องแสดง `NOT IN` เมื่อเป็น NOT IN; การแทนค่าต้องลงรายการที่ผู้ใช้เลือกจริง (ไม่ใช่รายการแรกที่ชื่อคอลัมน์ตรง); โหมด First IN list ต้องข้ามรายการ NOT IN

### T6 — รันผิด profile / Run All / Tables (O6, O12, O13) — แตะ thread → developer opus
- [x] O6 `run_selected_job` (~10775–10797) ต้องมี guard profile mismatch แบบเดียวกับ `run_job` (~10630–10639)
- [x] O12 แก้ Job ระหว่าง Run All (`edit_job` ~4782 ไม่ block ตอน busy; cache key ~11099, 4956–4962) → "ใช้ผลเดิม" ต้องไม่จับคู่ query ใหม่กับข้อมูลเก่า (เช่น block edit/delete job ระหว่าง busy แบบเดียวกับ entry อื่น หรือ cache key ใช้ query ที่รันจริง)
- [x] O13 `tree.item(item)["values"]` (~9877) แปลง "007" → 7 → ใช้ `tree.item(item, "values")` หรือค่าที่เก็บเป็น str

### T7 — Export / log (O11, O14)
- [x] O11 export (~11487–11500, 11729–11736): SQL / error ของ Job ที่ Skipped/Failed มีอักขระควบคุม (`\x0b` ฯลฯ) → export ต้องไม่ล้ม (ล้างอักขระผิดกฎ openpyxl แบบเดียวกับที่ทำกับค่าข้อมูล)
- [x] O14 Ctrl+V ใน `results_text` (`_text_ctrl_key` ~3694–3704, 3813; hook log ~8878–8890): ข้อความจาก clipboard ต้องไม่ถูกเขียนลงไฟล์ `logs/run_*.log`

### T8 — จัดโค้ดระดับ 1 (refactorer, หลัง T1–T7 ผ่าน)
- [x] ลบ dead code ที่ยืนยันแล้วว่าไม่มีผู้เรียก (`run_single_job`, `load_job_to_editor`, `show_table_data_selection_dialog`, `show_critical_error`, `load_selected_job`, `delete_selected_job`, `show_excel_value_selector`, `ui_bind_hover`, `ui_card`, `ui_card_header`, `preserve_illegal_chars`) — grep ยืนยันซ้ำก่อนลบ; คง `reset_single_parameter` (test ใช้)
- [x] เก็บกวาด: f-string ไม่มี placeholder, ตัวแปรไม่ใช้, import ซ้ำ/ไม่ใช้ (`base64`, `quote_plus` ซ้ำ, `Font`, `import re` ซ้ำ), trailing whitespace นอกสตริง SQL — ไม่เปลี่ยนพฤติกรรม ไม่รัน black

### R1–R4 — แก้ 🟡1–4 จาก review Round 25
- [x] R1 (🟡1, T4/O3) ข้อความ "Session setting applies only to this statement…" ของ `_discard_session_connection` ต้องถึง Execution Logs + `logs/run_*.log` เมื่อเรียกจาก worker thread (ส่งผ่านกลไก thread-safe เดิม ห้าม worker แตะ widget/`tk.Variable`)
- [x] R2 (🟡2, T3) Oracle `BEGIN read.proc(1); END;` / `BEGIN isolation.p; END;` ฯลฯ ต้องเป็น 1 block เหมือน bb63fb0 (token ถัดจากคำที่ 2 เป็น `.` / `:=` / `(` → block) โดย `BEGIN TRANSACTION;` / `BEGIN ISOLATION LEVEL …` ยังแยกเหมือน T3
- [~] R3 (🟡3, T2/O10) `load_profile_data` ล้มกลางทาง → `_active_profile` ต้องไม่ค้างค่าเก่า (เลือก A กลับต้องโหลดช่อง A คืน) — ตั้ง `None` หลัง `_reset_profile_session_state()` ก่อนเขียนช่องแรก เพื่อให้ test เดิม `test_failed_load_keeps_previous_active_profile` (ล้มก่อนแตะช่อง → คงค่าเดิม) ยังผ่าน; รอบแก้ 1: `on_profile_selected` สาขา busy ใช้ `_active_profile or ""` (Tk โยน TclError เมื่อ `set(None)`)
- [x] R4 (🟡4, T1/C1) `_store_query_template` ต้องตรวจกฎเดียวกับ `validate_query_templates` ก่อนเขียน ถ้าผิดกฎ showerror และไม่เขียนไฟล์
