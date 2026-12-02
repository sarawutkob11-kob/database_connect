# Spec — database_connect_gui

> งานที่เสร็จแล้ว (Round 1–17) ถูกลบออกจากไฟล์นี้เพื่อลด token ตามคำสั่งผู้ใช้ — ดูย้อนหลังได้จาก git history (Round 1–15: `git show ef6d896:docs/<file>`, Round 16: `git show 1373c92:docs/<file>`, Round 17: `git show b790c74:docs/<file>`)

## Round 18 — Refactor ตามข้อเสนอแนะ Code Review Round 15

### เป้าหมาย

เก็บหนี้โค้ด 2 ข้อที่ Code Review Round 15 เสนอไว้ (`docs/review.md`) เพื่อลดจุดที่ต้องแก้ซ้ำและทำให้โค้ดอ่านง่ายขึ้น ผู้ได้ประโยชน์คือนักพัฒนาที่ดูแลโค้ดต่อ ผู้ใช้แอปต้องไม่เห็นพฤติกรรมเปลี่ยน

1. **เงื่อนไขกรอง "ของ Profile" มีแหล่งเดียว**: ตอนนี้เงื่อนไข `isinstance(x, dict) and x.get("profile") == profile_name` เขียนซ้ำใน `delete_profile` (ตอนนับ Job และ Script Group เพื่อแสดงใน dialog) และใน `_delete_profile_jobs_and_groups` (ตอนลบ Job และ Script Group จริง) รวม 4 จุด ถ้าภายหลังเปลี่ยนกฎก็ต้องตามแก้หลายจุด
2. **branch quote ของแต่ละ DB เขียนให้ชัด**: `_quote_identifier_if_needed` เขียน branch ไว้แค่ `Oracle` ส่วนค่าอื่นทั้งหมดตกไป `else` ที่ใช้ PGDialect ทำให้ PostgreSQL กับ db_type ที่ไม่รู้จักใช้ branch เดียวกันโดยไม่เห็นชัดว่าตั้งใจ ส่วน `_tables_select_sql` มี branch ของ SQL Server และ MySQL แล้ว แต่ PostgreSQL / Oracle / ค่าที่ไม่รู้จักใช้ `return` ท้ายฟังก์ชันร่วมกัน

DB ที่แอปรองรับ (จาก combobox `self.db_type["values"]`) มี 4 ชนิด คือ `"PostgreSQL"`, `"MySQL"`, `"Microsoft SQL Server"`, `"Oracle"` (combobox เป็น `readonly` แต่ db_type ที่ไม่รู้จัก เช่น `"SQLite"` ยังเข้ามาได้ผ่าน profile ที่ import มาหรือแก้ไฟล์เอง ซึ่ง test เดิมใช้กรณีนี้อยู่)

### ขอบเขต (In scope)

- เพิ่ม predicate หรือ helper ตัวเล็กหนึ่งตัวที่ตัดสินว่า item เป็นของ profile ที่ระบุหรือไม่ แล้วให้ทั้ง `delete_profile` และ `_delete_profile_jobs_and_groups` ใช้ตัวนี้กรอง **ทั้ง Job และ Script Group** แทนการเขียนเงื่อนไขเอง (ทั้ง 4 จุด)
- ใน `_quote_identifier_if_needed` และ/หรือ `_tables_select_sql` ให้เขียน branch ของ DB ที่รองรับแยกกันชัดเจน (`PostgreSQL`, `Oracle`, `MySQL`, `Microsoft SQL Server`) และมี branch สำรองสำหรับ db_type ที่ไม่รู้จักแยกออกมาพร้อม comment ว่าตั้งใจใช้กฎของ PostgreSQL
- กรณี db_type ที่ไม่รู้จัก: **คงพฤติกรรมเดิม** คือใช้กฎ quote ของ PostgreSQL (ไม่ raise, ไม่ log, ไม่เปลี่ยนผล)
- ปรับ docstring ของฟังก์ชันที่แก้ให้ตรงกับโครงสร้างใหม่

### นอกขอบเขต (Out of scope)

- เปลี่ยนกฎการจับคู่ profile (เช่นตัดช่องว่าง, ไม่สนตัวพิมพ์เล็ก/ใหญ่)
- เปลี่ยนข้อความใน dialog / results / messagebox หรือขั้นตอนการลบ / rollback
- เพิ่ม branch backtick / bracket ของ MySQL / SQL Server ใน `_quote_identifier_if_needed` (ผู้ใช้ตัดสินแล้วว่าไม่ต้องทำ — ดู D-2)
- เพิ่ม DB ชนิดใหม่ (เช่น SQLite) เข้า combobox หรือเพิ่มการรองรับจริง
- เปลี่ยนรูปแบบ SQL ที่ได้จาก `_tables_select_sql` ของ DB ใด ๆ
- refactor จุดอื่นที่มีการแยก branch ตาม db_type (เช่น connect, list tables)
- ข้อเสนอแนะจาก Code Review Round อื่นใน `docs/review.md`

### User stories

- ในฐานะนักพัฒนา ฉันต้องการให้กฎ "Job / Script Group ของ Profile" อยู่ที่เดียว เพื่อแก้กฎครั้งเดียวแล้วการนับใน dialog กับการลบจริงตรงกันเสมอ
- ในฐานะนักพัฒนา ฉันต้องการเห็น branch quote ของแต่ละ DB แยกกันชัด เพื่อรู้ทันทีว่า DB ไหนใช้กฎอะไร และรู้ว่าต้องเพิ่ม branch ตรงไหนเมื่อรองรับ DB ใหม่
- ในฐานะผู้ใช้แอป ฉันต้องการให้การลบ Profile และ SQL ที่ได้จากการ double-click ในหน้าต่าง Tables ทำงานเหมือนเดิมทุกอย่าง

### Acceptance criteria

#### ส่วนที่ 1 — predicate "ของ Profile" (Job และ Script Group)

- **AC-1** Given โค้ดหลังแก้ When ค้นหาใน `database_connect_gui.py` Then มี predicate/helper หนึ่งตัว (ชื่อให้ architect กำหนด เช่น `_belongs_to_profile(item, profile_name) -> bool`) ที่เรียกได้โดยไม่ต้องสร้าง GUI (ฟังก์ชันระดับ module หรือ `@staticmethod`) และใช้ตัวเดียวกันกรองทั้ง Job และ Script Group
- **AC-2** Given predicate จาก AC-1 When เรียกด้วยค่าต่อไปนี้ Then ได้ผลตามตาราง (เท่ากับเงื่อนไขเดิมทุกกรณี)

  | item | profile_name | ผล |
  | --- | --- | --- |
  | `{"profile": "P1"}` | `"P1"` | `True` |
  | `{"profile": "P2"}` | `"P1"` | `False` |
  | `{}` (ไม่มี key `profile`) | `"P1"` | `False` |
  | `{"profile": None}` | `"P1"` | `False` |
  | `{"profile": " P1"}` (มีช่องว่าง) | `"P1"` | `False` |
  | `{"profile": "p1"}` (ตัวพิมพ์ต่าง) | `"P1"` | `False` |
  | `"P1"` (str ไม่ใช่ dict) | `"P1"` | `False` |
  | `None` | `"P1"` | `False` |
  | `["profile", "P1"]` (list) | `"P1"` | `False` |

- **AC-3 (Job — นับ)** Given `delete_profile` ถูกเรียกบน stub ที่ `saved_jobs` มี Job ของ profile เป้าหมาย When patch predicate ด้วย `mock.patch` (wraps ตัวจริง) Then predicate ถูกเรียกกับ Job แต่ละตัวระหว่างการนับ และจำนวน Job ที่แสดงใน dialog (`askyesnocancel`) เท่ากับจำนวน Job ที่ predicate คืน `True`
- **AC-4 (Job — ลบ)** Given `_delete_profile_jobs_and_groups` ถูกเรียกบน stub When patch predicate ให้คืน `True` เฉพาะ Job ที่เลือกไว้ (ต่างจากเงื่อนไขเดิม) Then Job ที่ถูกลบคือชุดที่ predicate คืน `True` เท่านั้น — พิสูจน์ว่าฟังก์ชันใช้ predicate ไม่ได้เขียนเงื่อนไขเอง
- **AC-5 (Job — ผลรวม)** Given `saved_jobs` ผสมกัน (Job ของ profile เป้าหมาย, Job ของ profile อื่น, Job ที่ไม่มี key `profile`, ค่าที่ไม่ใช่ dict) When ผู้ใช้กด Yes ลบ Profile พร้อม Job Then จำนวน Job ใน dialog กับจำนวน Job ที่ถูกลบจริงเท่ากัน, Job ที่เหลืออยู่ตรงตามลำดับเดิม และค่าที่ไม่ใช่ dict ยังอยู่ครบ
- **AC-6 (Script Group — นับ)** Given `delete_profile` ถูกเรียกบน stub ที่ `_ensure_script_groups_loaded()` คืน list ที่มี Script Group ของ profile เป้าหมาย When patch predicate ด้วย `mock.patch` (wraps ตัวจริง) Then predicate ถูกเรียกกับ Script Group แต่ละตัวระหว่างการนับ และจำนวน Script Group ที่แสดงใน dialog (`askyesnocancel`) เท่ากับจำนวน Script Group ที่ predicate คืน `True`
- **AC-7 (Script Group — ลบ)** Given `_delete_profile_jobs_and_groups` ถูกเรียกบน stub When patch predicate ให้คืน `True` เฉพาะ Script Group ที่เลือกไว้ (ต่างจากเงื่อนไขเดิม) Then Script Group ที่ถูกลบคือชุดที่ predicate คืน `True` เท่านั้น — พิสูจน์ว่าฟังก์ชันใช้ predicate ไม่ได้เขียนเงื่อนไขเอง
- **AC-8 (Script Group — ผลรวม)** Given รายการ Script Group ผสมกัน (ของ profile เป้าหมาย, ของ profile อื่น, ไม่มี key `profile`, ค่าที่ไม่ใช่ dict) When ผู้ใช้กด Yes ลบ Profile พร้อม Script Group Then จำนวน Script Group ใน dialog กับจำนวนที่ถูกลบจริงเท่ากัน, Script Group ที่เหลืออยู่ตรงตามลำดับเดิม, ค่าที่ไม่ใช่ dict ยังอยู่ครบ และเมื่อไม่มี Script Group ของ profile เป้าหมายเลย จะไม่เรียก `save_script_groups` (เหมือนเดิม)
- **AC-9** Given test เดิมของการลบ Profile (`tests/test_r15_delete_profile_cascade.py`, `tests/test_bugfix_h3.py`, `tests/test_profile_connect_block.py`, `tests/test_r7_console_print.py`) When รันโดยไม่แก้ test Then ผ่านทั้งหมด (พฤติกรรมเรื่อง dialog, rollback เมื่อ save ล้มเหลว, `_checked_job_ids`, `_refresh_script_groups_window`, ข้อความ notes ไม่เปลี่ยน)

#### ส่วนที่ 2 — branch quote ของแต่ละ DB

- **AC-10** Given โค้ดหลังแก้ When อ่าน `_quote_identifier_if_needed` / `_tables_select_sql` Then มี branch ที่เช็ค `db_type == "PostgreSQL"` แยกออกมาเอง (ไม่ใช่ `else` ร่วมกับค่าที่ไม่รู้จัก) และมี branch สำรองสำหรับ db_type ที่ไม่รู้จักแยกพร้อม comment ว่าใช้กฎ PostgreSQL (ข้อนี้ตรวจด้วย code review; ส่วนที่ทดสอบได้อยู่ใน AC-11 ถึง AC-15)
- **AC-11** Given db_type = `"PostgreSQL"` When เรียก `_tables_select_sql` กับข้อมูลชุดเดียวกับ test เดิม (`("mydb","public","orders")`, `("d","Sales","Order Items")`, `("d","public",'a"b')`, `("d","public","order")`, `("d","public",2024)`, `("d","my schema","t")`, `("d","public","Orders")`, `("d","public","a-b")`, `("d","public","order_items")`) Then ผลเหมือนเดิมทุกตัว เช่น `SELECT * FROM public.orders`, `SELECT * FROM "Sales"."Order Items"`, `SELECT * FROM public."a""b"`, `SELECT * FROM public."order"`, `SELECT * FROM public."2024"`
- **AC-12** Given db_type = `"Oracle"` When เรียก `_tables_select_sql` Then ผลเหมือนเดิม เช่น `("ORCLPDB","hr","employees")` → `SELECT * FROM hr.employees`, `("P","HR","EMPLOYEES")` → `SELECT * FROM "HR"."EMPLOYEES"`, `("X","hr","My Table")` → `SELECT * FROM hr."My Table"`, `("P","hr","select")` → `SELECT * FROM hr."select"`
- **AC-13** Given db_type = `"MySQL"` และ `"Microsoft SQL Server"` When เรียก `_tables_select_sql` Then ผลเหมือนเดิม เช่น `("appdb","sales","orders")` → ``SELECT * FROM `sales`.`orders` ``, `("db1","dbo","Orders")` → `SELECT * FROM [db1].[dbo].[Orders]`, `("db","dbo","t]x")` → `SELECT * FROM [db].[dbo].[t]]x]`, `("","","")` (MySQL) → ``SELECT * FROM ``.`` ``
- **AC-14** Given db_type ที่ไม่รู้จัก ได้แก่ `"SQLite"`, `""`, `"oracle"`, `"mysql"`, `"Unknown DB"` When เรียก `_tables_select_sql` กับแถวใน AC-11 Then ผลเท่ากับ db_type `"PostgreSQL"` ทุกกรณี (เช่น `("SQLite", ("d","public","order"))` → `SELECT * FROM public."order"`) และไม่ raise exception
- **AC-15** Given `_quote_identifier_if_needed` When เรียกด้วย `("employees","Oracle")`, `("EMP","Oracle")`, `("orders","PostgreSQL")`, `("Orders","PostgreSQL")`, `(2024,"PostgreSQL")`, `("order","Whatever")` Then ได้ `employees`, `"EMP"`, `orders`, `"Orders"`, `"2024"`, `"order"` ตามลำดับ (เหมือนเดิม) และเมื่อเรียกด้วย db_type `"MySQL"` หรือ `"Microsoft SQL Server"` โดยตรง ผลยังเป็นกฎ PostgreSQL เหมือนก่อนแก้ (เช่น `("order","MySQL")` → `"order"`, `("orders","Microsoft SQL Server")` → `orders`) ไม่ใช่ backtick / bracket
- **AC-16** Given `sys.modules` ถูก patch ให้ `oracledb`, `cx_Oracle`, `psycopg2` เป็น `None` When เรียก `_tables_select_sql` ด้วย `"Oracle"`, `"PostgreSQL"` และ `"SQLite"` Then ทำงานได้ไม่ error (ยังใช้ base dialect ไม่ต้องมี driver)
- **AC-17** Given test เดิม `tests/test_r15_tables_select_sql.py` When รันโดยไม่แก้ test Then ผ่านทั้งหมด

#### รวม

- **AC-18** Given โค้ดหลังแก้ When รัน `python -m unittest discover -s tests -p "test_*.py"` Then ผ่านทั้งหมด ไม่มี test เดิมใดถูกแก้เพื่อให้ผ่าน

### ข้อจำกัด / สมมติฐาน

- เป็น refactor ล้วน: ผลลัพธ์ภายนอก (SQL ที่สร้าง, dialog, ข้อความ, ไฟล์ที่ save) ต้องเหมือนเดิมทุกตัวอักษร
- ผลของ `_tables_select_sql` สำหรับ MySQL / SQL Server ยังมาจาก branch เดิม (backtick / bracket) ไม่ผ่าน `_quote_identifier_if_needed`
- โค้ดใหม่ใช้ type hints และ PEP 8 ตามกฎโปรเจกต์

### การตัดสินใจของผู้ใช้ (ปิดแล้ว)

- **D-1 (db_type ที่ไม่รู้จัก)**: คงพฤติกรรมเดิม — ใช้กฎ quote ของ PostgreSQL โดยแยกเป็น branch สำรองที่มี comment อธิบาย (AC-10, AC-14)
- **D-2 (`_quote_identifier_if_needed` กับ MySQL / SQL Server)**: ไม่เพิ่ม branch backtick / bracket ใน helper นี้ ถ้าเรียกตรงด้วย MySQL / SQL Server ยังได้กฎ PostgreSQL เหมือนเดิม (AC-15)
- **D-3 (Script Group)**: รวมเงื่อนไขกรอง Script Group ของ Profile ไว้ใน predicate ตัวเดียวกับ Job ด้วย พฤติกรรมไม่เปลี่ยน (AC-1, AC-6 ถึง AC-8)

### คำถามที่ยังไม่มีคำตอบ

- ไม่มี
