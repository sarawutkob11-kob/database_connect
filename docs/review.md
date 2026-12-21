# Code Review — ข้อที่ยังเปิดอยู่

> ข้อที่แก้แล้วถูกลบออกเพื่อลด token — ดู git history (Review 15–17 Dec: `git show d35d6eb:docs/review.md`)

## 🔵 Suggestion (ยังไม่ได้ทำ)
- ยังไม่ได้ทดสอบส่ง handoff จริงจาก Planning Progress กับ exe ที่ build หลัง refactor (`dist/DatabaseConnector_2026-12-18`)

---

# Code Review — Round 24 (B1–B4) — 2026-12-18

## สรุป
ผ่าน (ไม่มี 🔴) แต่มี 🟡 ที่ควรแก้ก่อน merge — 🔴 0, 🟡 1, 🔵 5

วิธีตรวจ:
- อ่าน `git diff` ทุกไฟล์
- รัน `tests/test_r24_*.py` ได้ 123 test ผ่านทั้งหมด
- รัน `tests/test_r24_golden.py` กับโค้ด HEAD (ก่อนแก้) ใน scratchpad ก็ผ่าน แปลว่า golden ถูกบันทึกจากโค้ดก่อนแก้จริง ครอบคลุม AC-6, AC-7, AC-10, AC-25 และ AC-26
- เทียบ `split_sql_statements` / `strip_sql_terminator` / `assess_sql` ระหว่าง HEAD กับโค้ดใหม่ด้วยเคส 60+ แบบ ได้แก่ Oracle PL/SQL, `$$PLSQL_UNIT`, `$IF` conditional compilation, `v$session`, Oracle TYPE ทุกรูป (TABLE OF / VARRAY / FORCE / IS OBJECT / incomplete / quoted name), PG TYPE / FUNCTION, MySQL procedure และ trailing comment แบบต่างๆ

ผลการเทียบ:
- **ไม่พบ Oracle PL/SQL ที่ถูกแยกหรือถูกปฏิเสธผิด**
- ผลต่างที่พบตรงกับ AC หรือ design ที่ระบุไว้แล้วทุกข้อ ยกเว้นเรื่อง q-quote ด้านล่าง

## 🔴 Critical (ต้องแก้ก่อน merge)
- ไม่มี

## 🟡 Warning (ควรแก้)
- **[database_connect_gui.py:763-775, :831-836] q-quote ไปกิน SQL ของ MySQL / SQL Server / PG ที่ถูกต้อง ทำให้ guard หลายคำสั่งและการยืนยัน DATA_CHANGE ไม่ทำงาน**
  - **ที่มา:** design (`docs/design.md` หัวข้อความเสี่ยง "q-quote ใน dialect อื่น") ให้เหตุผลว่ารูป `q'...'` ไม่ใช่ SQL ที่ถูกต้องใน PG/MySQL/SQL Server แต่ข้อนี้ไม่จริง
    - MySQL และ SQL Server: `SELECT q'Qty' FROM t` คือคอลัมน์ `q` ที่ตั้ง alias เป็นสตริง `'Qty'` ซึ่งถูกไวยากรณ์
    - PG: เป็นรูป typed literal
  - **ผลที่เกิด:** delimiter `Q` หาตัวปิด `Q'` ไม่เจอ จึงถือเป็น q-quote ที่ไม่ปิดและอ่านไปถึงท้ายข้อความ หลักฐานจากการเทียบ HEAD กับโค้ดใหม่:

    | SQL | HEAD | โค้ดใหม่ |
    |---|---|---|
    | `SELECT q'Quantity' FROM t; DELETE FROM t` | 2 statement, DATA_CHANGE | 1 statement, READ_ONLY |
    | `SELECT nq'abc' FROM t; DROP TABLE t` | 2 statement, SCHEMA_CHANGE | 1 statement, READ_ONLY |
    | `SELECT q'x', id FROM t WHERE id = :id; DELETE FROM t` | placeholder `[':id']` | placeholder `[]` |
    | `SELECT q'' FROM t; SELECT 2` | 2 statement | 1 statement |

  - **ผลกระทบ:**
    - `_prepare_run_sql` (~8584) ไม่ปฏิเสธ SQL หลายคำสั่ง
    - `_confirm_data_change` (~9056) ไม่ถาม เพราะเห็นเป็น SELECT ล้วน
    - ข้อความทั้งก้อนถูกส่งเข้า `read_sql_dataframe` → `cursor.execute` และ SQL Server/pyodbc รันได้ทั้ง batch
    - DELETE น่าจะถูก rollback เพราะ path นี้ไม่ commit จึงจัดเป็น 🟡 ไม่ใช่ 🔴
    - ถึงอย่างนั้นก็ยังผิด spec "ห้ามเปลี่ยนผลลัพธ์ที่ผู้ใช้เห็น" เพราะ placeholder หาย, Auto WHERE / ผลการจำแนกเปลี่ยน และข้อความเตือนหายไป
  - **เงื่อนไขที่ทำให้เกิด:** ต้องมีคอลัมน์ชื่อ `q` หรือ `nq` และตามด้วย `'` ทันทีโดยไม่มีช่องว่าง ซึ่งพบไม่บ่อย
  - **แนวทางแก้ (เลือกได้):**
    - (a) ถือเป็น q-quote เฉพาะเมื่อหาตัวปิด `<closer>'` เจอ ถ้าไม่เจอให้กลับไปทำแบบเดิม คือ word + string ปกติ
      - `q'[abc` ยังอ่านถึงท้ายโดยไม่ error ในฐานะ string ปกติ จึงยังตรงถ้อยคำ AC-22
      - ต้องแก้ assertion รูป token ใน `tests/test_r24_q_quote.py` (~129-144)
    - (b) เพิ่มเงื่อนไขไม่รับ delimiter ที่เป็นตัวอักษรหรือตัวเลข
      - กันเคส `q'Qty'` ได้เกือบหมด
      - ต้องตัดเคส `q'xx;yx'` ออกจาก test
    - (c) ใช้ทั้งสองข้อ
  - เพิ่ม test เคส `SELECT q'Qty' FROM t; DELETE FROM t` ต้องได้ `statement_count == 2`

## 🔵 Suggestion (ทางเลือก)
- **[database_connect_gui.py:1078] performance ของ `strip_sql_terminator`:** ตอนนี้ scan ทั้งข้อความเพิ่มอีก 1 รอบผ่าน `split_sql_statements` (เดิมหยุดหลังเจอ 8 word)
  - วัดได้: SQL 1 MB (INSERT 20,000 คำสั่ง) ใช้ 0.27s จากเดิม ~0s; SELECT เดี่ยว 0.5 MB ใช้ 0.10s
  - ถูกเรียกครั้งเดียวต่อ job ใน worker thread และ `assess_sql` ก็ scan เต็มอยู่แล้ว จึงรับได้
  - ถ้าต้องการลดเวลา ให้เรียก split เฉพาะเมื่อข้อความท้ายมี `--`, `/*` หรือ `;`/`/` ตามด้วยอักขระที่ไม่ใช่ whitespace
- **[database_connect_gui.py:13705] `_is_procedural` ยังไม่ส่ง `head`:** PG `CREATE TYPE ... AS ENUM` จึงยังถูกมองเป็น procedural ใน path นั้น
  - design ระบุว่าอยู่นอก scope
  - ควรจดเป็นข้อจำกัดที่รู้แล้ว เพื่อไม่ให้หลุดตอนแก้รอบถัดไป
- **[tests/test_r10_export_atomic_write.py:125-138, :637] test ที่แก้ยังรักษา intent เดิม:** `ValueError` จาก `_UnprintableName` เกิดที่ f-string `log(f"DEBUG Job Name : {job_name}\n")` (database_connect_gui.py:11386) ซึ่งอยู่นอก `try` ราย job ตำแหน่งเดียวกับ `job["query"]` เดิม จึงยังเป็น fatal ก่อน/หลัง sheet จริง
  - แต่ test ผูกกับบรรทัด log นี้ ถ้าวันหลังย้าย `str(job_name)` เข้าไปใน `try` test จะกลายเป็นเคส non-fatal โดยไม่มีใครรู้
  - ควรเพิ่ม comment ชี้จุดนี้ และเปลี่ยนชื่อ `assert_fatal_keyerror` ให้ตรงกับของที่ assert จริง เช่น `assert_fatal_job_error`
  - ส่วน `tests/test_w20_malformed_entries.py:504` ที่เปลี่ยนเป็น "not fatal" ตรงตามที่ผู้ใช้ตัดสินใน B3 ถูกต้องแล้ว
- **[docs/tasks.md R24-T5] ชื่อไฟล์ test ไม่ตรง:** tasks ระบุ `tests/test_r24_trailing_comment.py` แต่ไฟล์จริงคือ `tests/test_r24_strip_terminator.py`
- **ข้อจำกัดที่เหลือ (ควรแจ้งผู้ใช้ตอนสรุป ตาม design หัวข้อความเสี่ยง):** เคสต่อไปนี้ยังนับเป็น 1 statement และจึงไม่ถูกปฏิเสธ (ยืนยันจากการรันแล้ว)
  - Oracle block ตามด้วยคำสั่งอื่นโดยไม่มี `/`: `BEGIN NULL; END; DELETE FROM t`
  - PG function ที่ body เป็น `'...'`: `CREATE FUNCTION f() ... AS 'select 1' LANGUAGE sql; DELETE FROM t;`
  - PG shell type `CREATE TYPE x;`
  - `BEGIN ATOMIC`
  - Oracle `CREATE TYPE t AS OBJECT (...); DELETE FROM x;` (เป็นแบบนี้ตาม golden AC-6)

### ข้อที่ตรวจแล้วไม่พบปัญหา
- **B1 `_is_pg_create_type`:** Oracle ทุกรูปตกไปที่ค่า default คือเป็น PL/SQL (`AS/IS OBJECT`, `AS TABLE OF`, `AS VARRAY`, `FORCE`, `TYPE BODY`, ชื่อแบบมี `"..."`, `CREATE TYPE t;`) ส่วน `EDITIONABLE sch.t` ใส่ head ได้พอภายใน 16 token
- **B1b `body_closed`:** ต้องมี `prev == AS` และ `depth == 0`
  - Oracle `$$PLSQL_UNIT`, `$IF $$debug $THEN` และ MySQL `AS 'x'` ไม่ถูกแตะ
  - `DEFAULT $$x;$$` ใน argument ไม่ทำให้ตั้ง flag
  - flag ถูกรีเซ็ตเมื่อเริ่ม statement ใหม่
- **B2:** การตรวจด้วย `startswith(pieces[0])` กันเคส `;SELECT 1` ไว้ได้
  - PL/SQL `END;` ไม่ถูกตัด
  - comment ใน string, comment ที่ไม่ปิด และ `--` ที่มี `'` ใน comment ท้ายทำงานถูกต้อง
  - `read_sql_dataframe` กับ `_execute_modification` ส่ง SQL เดียวกัน (AC-12)
- **B3:** caller ทั้งสองจุดส่ง list ของ dict มาอยู่แล้ว (Run All ตั้ง `job["run_index"]` ก่อน) `.get` จึงไม่ทำให้เกิดปัญหาใหม่ และไม่แก้ dict ต้นฉบับ
- **ความปลอดภัย:** ไม่พบ secret หรือข้อมูลจริงใน diff และ test ใช้ stub กับ `TemporaryDirectory`
