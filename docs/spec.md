# Spec — database_connect_gui

> งานที่เสร็จแล้ว (Round 1–21) ถูกลบออกจากไฟล์นี้เพื่อลด token ตามคำสั่งผู้ใช้ — ดูย้อนหลังได้จาก git history (Round 1–15: `git show ef6d896:docs/<file>`, Round 16: `git show 1373c92:docs/<file>`, Round 17: `git show b790c74:docs/<file>`, Round 18: `git show 356eab5:docs/<file>`, Round 19: `git show ce76624:docs/<file>`, Round 20–21: `git show 5604d6e:docs/<file>`; Refactor handoff glue: `git show 394427a:docs/<file>`)

## Round 24 — แก้บั๊ก 4 ข้อจาก bug-hunter (B1–B4)

### เป้าหมาย
แก้บั๊ก SQL splitting / terminator / Export 4 จุด โดยไม่เปลี่ยนผลลัพธ์ที่ผู้ใช้เห็นนอกเหนือจากที่แก้บั๊ก (ตาม `CLAUDE_CODE_FIX_PLAN.md`) ผู้ได้ประโยชน์: ผู้ใช้ PostgreSQL (กันรันเกินหนึ่งคำสั่งโดยไม่รู้ตัว), ผู้ใช้ Oracle (comment ท้ายคำสั่ง, q-quote), ผู้ใช้ Export Excel (job ที่ไฟล์ JSON แก้มือแล้วไม่มี `query`)

### ขอบเขต (In scope)
- B1: `CREATE TYPE` ของ PostgreSQL ถูกแยกที่ `;` ได้ตามปกติ (`_is_plsql_block` / `_SQL_PLSQL_OBJECTS` ใน `database_connect_gui.py`)
- B2: comment ท้ายหลัง terminator (`;` หรือ `/`) ไม่ขัดการตัด terminator ใน `strip_sql_terminator` และ `read_sql_dataframe`
- B3: job ที่ไม่มี key `"query"` ถือเป็น query ว่างใน Export และ Run All (`_jobs_with_text_query`)
- B4: Oracle q-quote literal (`q'[...]'` ฯลฯ) ใน `_scan_sql`
- B1b (ผู้ใช้ตัดสินแล้ว): ข้อความ SQL ที่ตามหลัง block ที่ถือเป็น PL/SQL ก้อนเดียว (เช่น PostgreSQL `CREATE FUNCTION ... $$ ... $$ LANGUAGE sql; DELETE FROM t;`) ถือเป็นหลาย statement → `_prepare_run_sql` ปฏิเสธ (ไม่ต้องรู้ dialect)

### นอกขอบเขต (Out of scope)
- การลบ dead code / Smart Table Data Manager (ผู้ใช้ยังไม่ตัดสินใจ)
- การเปลี่ยนพฤติกรรม PL/SQL ของ Oracle (`CREATE TYPE ... AS OBJECT`, `TYPE BODY`, PROCEDURE/FUNCTION/PACKAGE/TRIGGER, DECLARE/BEGIN) — ต้องเหมือนเดิมทุกประการ
- UI ใหม่ / dialog ใหม่ / ฟีเจอร์อื่นที่ไม่ได้ขอ

### User stories
- ในฐานะผู้ใช้ PostgreSQL ฉันต้องการให้ `CREATE TYPE mood AS ENUM (...); DELETE FROM t;` ถูกนับเป็น 2 คำสั่งและถูกปฏิเสธเมื่อรันแบบหลายคำสั่ง เพื่อไม่ให้ DELETE ถูกรันโดยไม่ตั้งใจ
- ในฐานะผู้ใช้ Oracle ฉันต้องการเขียน comment ต่อท้าย `;` หรือ `/` ได้โดยไม่เกิด ORA-00933/00911 เพื่อใช้ SQL ที่คัดลอกจาก DBeaver ได้ตรงๆ
- ในฐานะผู้ใช้ Export ฉันต้องการให้ job ที่ไม่มี `query` ไม่ทำให้ Export ทั้งไฟล์ล้ม เพื่อให้ job อื่นยัง export สำเร็จ
- ในฐานะผู้ใช้ Oracle ฉันต้องการให้ `q'[it's; ok]'` ถูกมองเป็น string เดียว เพื่อไม่ให้ query ถูกแยกผิด

### Acceptance criteria
(ทุกข้อทดสอบด้วย unittest โดยเรียกฟังก์ชันระดับ module โดยตรงหรือ stub/mock — ไม่ต่อ DB จริง)

**B1 — PostgreSQL CREATE TYPE**
- AC-1: Given `CREATE TYPE mood AS ENUM ('a','b'); DELETE FROM t;` When เรียก `split_sql_statements` Then ได้ 2 ชิ้น (`CREATE TYPE mood AS ENUM ('a','b')` และ `DELETE FROM t`)
- AC-2: Given SQL เดียวกับ AC-1 When เรียก `assess_sql` Then `statement_count == 2` และ risk เป็นระดับสูงสุดของทั้งสองคำสั่ง (DATA_CHANGE ไม่ต่ำกว่า SCHEMA_CHANGE ตาม `_SQL_RISK_ORDER`)
- AC-3: Given `CREATE TYPE pt AS (x int, y int); SELECT 1` และ `CREATE TYPE s.mood AS ENUM ('a'); SELECT 1` When `split_sql_statements` Then ได้ 2 ชิ้นทั้งสองกรณี (composite และ schema-qualified)
- AC-4: Given SQL ตาม AC-1 และ `ALLOW_MULTI_STATEMENT_SQL` เป็น False When `_prepare_run_sql` (stub `messagebox`) Then คืน None และข้อความ error มี "more than one SQL statement"
- AC-5: Given `CREATE TYPE mood AS ENUM ('a')` (คำสั่งเดียวมี `;` ท้าย) When `strip_sql_terminator` Then `;` ท้ายถูกตัด
- AC-6 (Oracle ไม่เปลี่ยน): Given `CREATE OR REPLACE TYPE t AS OBJECT (a NUMBER); DELETE FROM x;` และ `CREATE OR REPLACE EDITIONABLE TYPE sch.t AS OBJECT (a NUMBER);` และ `CREATE TYPE BODY t AS MEMBER FUNCTION f RETURN NUMBER IS BEGIN RETURN 1; END; END;` และ `CREATE TYPE t UNDER p (b NUMBER);` When `split_sql_statements` / `strip_sql_terminator` Then ผลเหมือนก่อนแก้ (ยังเป็นบล็อก PL/SQL ก้อนเดียว, `strip_sql_terminator` เก็บ `;` ท้าย) — ใช้ผลปัจจุบันเป็น golden
- AC-7: Given `CREATE PROCEDURE/FUNCTION/PACKAGE/TRIGGER ...` แบบ PL/SQL ที่มี `END;` When `split_sql_statements` Then ผลเหมือนเดิม (ไม่ถูกกระทบ)

**B2 — comment ท้ายหลัง terminator**
- AC-8: Given `DELETE FROM t WHERE id = 1; -- ticket 123` When `strip_sql_terminator` Then ได้ `DELETE FROM t WHERE id = 1` พอดี — ตัดทั้ง terminator และ comment ท้ายทิ้ง (ผู้ใช้ตัดสินแล้ว; ใช้ชิ้นเดียวจาก `split_sql_statements` เมื่อได้ 1 ชิ้น)
- AC-9: Given `UPDATE t SET a = 1;\n/* done */` , `UPDATE t SET a = 1\n/\n-- end` , `SELECT * FROM t; -- note` When `strip_sql_terminator` Then ได้ `UPDATE t SET a = 1`, `UPDATE t SET a = 1`, `SELECT * FROM t` ตามลำดับ (ไม่มี terminator และไม่มี comment ท้าย)
- AC-10: Given คำสั่งที่ไม่มี comment ท้าย (`UPDATE t SET a = 1;`, `UPDATE t SET a = 1\n/`, `SELECT 1;;`, `SELECT 1 /* x */`) When `strip_sql_terminator` Then ผลเหมือนเดิมทุกประการ (golden ก่อนแก้)
- AC-11: Given PL/SQL `BEGIN NULL; END; -- done` และ `BEGIN NULL; END;\n/\n-- end` When `strip_sql_terminator` Then `END;` ยังอยู่ (ไม่ถูกตัด `;` ของ END) — comment ท้ายหลัง `END;`/`/` ถูกตัดทิ้งหรือคงไว้ก็ได้ แต่ห้ามกระทบ `END;`
- AC-12: Given engine stub ที่ `dialect.name` ไม่ใช่ oracle และ cursor stub ที่บันทึก SQL ที่ `execute` When `read_sql_dataframe("SELECT * FROM t; -- note")` Then SQL ที่ส่งถึง `cursor.execute` ไม่มี `;` ท้ายและ `/` terminator (และกรณีไม่มี comment ท้ายได้ SQL เหมือนเดิม); `read_sql_dataframe` และ `_execute_modification` ต้องใช้พฤติกรรมตัด terminator ตัวเดียวกัน
- AC-13: Given comment/สตริงที่มี `;` หรือ `/` อยู่ภายใน (`SELECT 'a;' FROM t -- x;`, `SELECT 1 /* ; */`) When `strip_sql_terminator` Then เนื้อ SQL ไม่ถูกตัดผิดตำแหน่ง

**B3 — job ไม่มี "query"**
- AC-14: Given jobs `[{"name":"A"}, {"name":"B","query":"SELECT 1"}]` When `_jobs_with_text_query` Then job A ได้ `query == ""` (copy ใหม่), job B เหมือนเดิม, และ dict ต้นฉบับของ A ไม่ถูกแก้ (ไม่มี key "query" เพิ่ม)
- AC-15: Given job non-string query (`None`, `123`) When `_jobs_with_text_query` Then ยังได้ `""` เหมือน W21 (ไม่ถดถอย); job ที่ query เป็น str คืน object เดิม
- AC-16: Given `export_jobs_to_excel` (stub DB/engine, `tempfile.TemporaryDirectory`, stub messagebox) กับ jobs ที่มี job ไม่มี `"query"` ปนกับ job ปกติ When Export Then ไม่เกิด KeyError, ไฟล์ Excel ถูกสร้าง และชีตของ job ปกติมีข้อมูลครบ; job ที่ไม่มี query ถูกจัดการเหมือน query ว่าง (พฤติกรรมเดียวกับ W21)
- AC-17: Given Run All (path ที่เรียก `_jobs_with_text_query` ที่บรรทัด ~10647) กับ job ไม่มี `"query"` When ประมวลผล Then ไม่เกิด KeyError และถูกจัดการเหมือน query ว่างเช่นเดียวกับ Export

**B4 — Oracle q-quote**
- AC-18: Given `SELECT * FROM t WHERE a = q'[it's; ok]'` When `split_sql_statements` Then ได้ 1 ชิ้น
- AC-19: Given delimiter ทุกแบบ `q'[x;y]'`, `Q'{x;y}'`, `q'<x;y>'`, `q'(x;y)'`, `q'!x;y!'`, และ national `nq'[x;y]'` / `NQ'{x;y}'` When `_scan_sql` Then ทั้ง literal เป็น token `string` เดียว (ตั้งแต่ `q`/`nq` ถึง `'` ปิด) และ `split_sql_statements` ไม่แยกที่ `;` ข้างใน
- AC-20: Given q-quote ที่มี `'`, `--`, `/*`, `:name`, `{{x}}` ข้างใน (เช่น `q'[ -- :id {{x}} ]'`) When `_detect_sql_placeholders` Then ไม่พบ placeholder จากภายใน literal และ comment ข้างในไม่ถูกตีความ
- AC-21: Given q-quote ตามด้วย `;` และคำสั่งถัดไป (`SELECT q'[a]' FROM d; SELECT 2`) When `split_sql_statements` Then ได้ 2 ชิ้น
- AC-22 (ไม่ถดถอย): Given identifier/คำที่ลงท้ายด้วย q หรือ nq ที่ไม่ใช่ q-quote (`SELECT faq FROM t WHERE x = 'a'`, `SELECT q FROM t`, `SELECT nq, 'a;b' FROM t`) และ q-quote ที่ไม่ปิด (`q'[abc`, `q'Quantity'`, `nq'abc'`) When `_scan_sql` Then string ปกติ `'...'` ยังทำงานเหมือนเดิม, `faq`/`q`/`nq` ยังเป็น word, และ q-quote ที่ไม่มีตัวปิด (`<ตัวปิด>'`) ไม่ถือเป็น q-quote ทำแบบเดิมก่อน Round 24 โดยไม่ error (เช่น `SELECT q'Quantity' FROM t; DELETE FROM t` ได้ 2 statement)

**B1b — ข้อความต่อท้าย block PL/SQL (ปฏิเสธ)**
- AC-23: Given `CREATE FUNCTION f() RETURNS int AS $$ BEGIN RETURN 1; END; $$ LANGUAGE plpgsql; DELETE FROM t;` When `assess_sql` Then `statement_count == 2` และ risk สูงสุดเป็น DATA_CHANGE
- AC-24: Given SQL ตาม AC-23 และ `ALLOW_MULTI_STATEMENT_SQL` เป็น False When `_prepare_run_sql` (stub `messagebox`) Then คืน None และข้อความมี "more than one SQL statement"; กรณี `CREATE PROCEDURE ... $$ ... $$ ...; SELECT 1` ก็ถูกปฏิเสธเช่นกัน
- AC-25 (Oracle ไม่ถูกปฏิเสธ): Given PL/SQL เดี่ยวที่ถูกต้อง ได้แก่ `BEGIN NULL; END;`, `BEGIN NULL; END;\n/`, `BEGIN NULL; END;\n/\n-- end`, `BEGIN NULL; END; -- done`, `CREATE OR REPLACE PROCEDURE p IS BEGIN NULL; END;\n/`, `DECLARE x NUMBER; BEGIN x := 1; END;` และ PG function เดี่ยว `CREATE FUNCTION ... $$ ... $$ LANGUAGE plpgsql;` (มี `;`/whitespace/comment ท้ายได้) When `assess_sql` Then `statement_count == 1` และ `_prepare_run_sql` ไม่ปฏิเสธ
- AC-26: Given block PL/SQL ตามด้วย `/` แล้วคำสั่งอื่น (`BEGIN NULL; END;\n/\nDELETE FROM t`) When `split_sql_statements` Then ได้ 2 ชิ้น (พฤติกรรมเดิมไม่เปลี่ยน)

### ข้อจำกัด / สมมติฐาน
- ต้องไม่เปลี่ยนผลลัพธ์ที่ผู้ใช้เห็นนอกเหนือจากที่แก้บั๊ก; ใช้ standard library เท่านั้น ไม่เพิ่ม SQL parser dependency
- `split_sql_statements` เก็บเฉพาะ 8 word แรกของแต่ละ statement ใน `words` — `CREATE OR REPLACE EDITIONABLE TYPE sch.t AS OBJECT` มี 9 word ต้องไม่ทำให้ Oracle object type ถูกมองเป็น non-PL/SQL (AC-6)
- เกณฑ์ B1 ที่เสนอ: `CREATE TYPE` เป็น PL/SQL เฉพาะเมื่อพบ `OBJECT`/`TABLE`/`VARRAY`/`OPAQUE`/`UNDER`/`BODY` ในชื่อ keyword ต้นประโยค; รูปแบบ PostgreSQL (`AS ENUM`, `AS RANGE`, `AS (...)`, `(INPUT=...)`) แยกที่ `;` ปกติ — รายละเอียดเป็นของ architect
- พฤติกรรมปัจจุบันของ AC-6/AC-10 ใช้ผลก่อนแก้เป็น golden
- B2: ผลของ `strip_sql_terminator` ใช้ร่วมกับ `read_sql_dataframe` และ `_execute_modification`
- Test ใช้ stub/mock ห้ามแตะไฟล์ข้อมูลจริง; ใช้ `tempfile.TemporaryDirectory()`

### คำถามที่ยังไม่มีคำตอบ
(ไม่มี — ผู้ใช้ตัดสินครบแล้ว: B1b ปฏิเสธ, B2 ตัด terminator และ comment ท้ายทิ้ง, B3 เหมือน W21)
- รายละเอียดวิธีตรวจ "ข้อความต่อท้าย block PL/SQL" (AC-23 ถึง AC-26) เป็นของ architect โดยต้องผ่าน AC-25 (Oracle PL/SQL ปกติไม่ถูกปฏิเสธ)
