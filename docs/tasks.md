# Tasks — database_connect_gui

> งานที่เสร็จแล้วถูกลบออกจากไฟล์นี้เพื่อลด token ตามคำสั่งผู้ใช้ — ดูย้อนหลังได้จาก git history (Round 1–15: `git show ef6d896:docs/<file>`, Round 16: `git show 1373c92:docs/<file>`, Round 17: `git show b790c74:docs/<file>`, Round 18: `git show 356eab5:docs/<file>`, Round 19: `git show ce76624:docs/<file>`, Round 20–21: `git show 5604d6e:docs/<file>`, Review 15–17 Dec W1–W18: `git show d35d6eb:docs/<file>`, W19–W20: `git show daf14a3:docs/<file>`, W21 + Refactor handoff glue: `git show 394427a:docs/<file>`)

## Round 24 — B1–B4 (ดู `docs/design.md` หัวข้อ Round 24)

ทุก task: ไฟล์ source = `database_connect_gui.py`; test รันด้วย `python -m unittest discover -s tests -p "test_*.py"` และ test เดิมทั้งหมด (โดยเฉพาะ `test_r2_oracle_slash.py`, `test_database_connect_gui_core.py`, `test_r2_auto_where.py`, `test_w20_malformed_entries.py`) ต้องผ่าน.

- [x] R24-T1: Golden ก่อนแก้ (qa-tester ทำ, ห้ามแตะ source)
  - ไฟล์: `tests/test_r24_golden.py` (ใหม่)
  - ทำอะไร: รัน **โค้ดปัจจุบัน** แล้ว hardcode ผลเป็นค่าคงที่ (ห้ามคำนวณ expected ตอนรัน test) สำหรับ `split_sql_statements`, `strip_sql_terminator`, `assess_sql(...).statement_count`/`.risk` ของ:
    - AC-6: 4 เคส Oracle TYPE ใน spec (รวม `CREATE OR REPLACE EDITIONABLE TYPE sch.t AS OBJECT (a NUMBER);`)
    - AC-7: `CREATE [OR REPLACE] PROCEDURE/FUNCTION/PACKAGE/PACKAGE BODY/TRIGGER ... END;` (มี/ไม่มี `/`, ตามด้วยคำสั่งอื่นหลัง `/`)
    - AC-10: `UPDATE t SET a = 1;`, `UPDATE t SET a = 1\n/`, `SELECT 1;;`, `SELECT 1 /* x */`
    - AC-25/AC-26 ฝั่ง Oracle: `BEGIN NULL; END;`, `BEGIN NULL; END;\n/`, `CREATE OR REPLACE PROCEDURE p IS BEGIN NULL; END;\n/`, `DECLARE x NUMBER; BEGIN x := 1; END;`, `BEGIN NULL; END;\n/\nDELETE FROM t`
    - เคสเสี่ยงเพิ่ม: PL/SQL ที่ใช้ `$$PLSQL_UNIT` สองครั้ง, `SELECT * FROM v$session;`, MySQL `CREATE PROCEDURE p() BEGIN SELECT 1 AS 'x'; SELECT 2; END`
  - ต้องผ่านบนโค้ดปัจจุบันก่อน commit task ถัดไป และต้องผ่านต่อไปหลังทุก task
  - AC ที่ครอบคลุม: AC-6, AC-7, AC-10, AC-25 (ส่วน Oracle), AC-26

- [x] R24-T2: B4 — Oracle q-quote ใน `_scan_sql`
  - ไฟล์: `database_connect_gui.py` — `_scan_sql` (~760), helper ใหม่ `_oracle_q_quote_end(sql: str, i: int) -> Optional[int]`
  - ทำอะไร: ก่อน word match ตรวจ `q'`/`nq'` (ไม่สนตัวพิมพ์) + delimiter ที่ไม่ใช่ whitespace; ตัวปิดคู่ `[]{}<>()` หรือตัวเดียวกัน; ไม่ปิด → ถึงท้ายข้อความ; yield token `string` เดียว
  - test (`tests/test_r24_q_quote.py`): AC-18 1 ชิ้น; AC-19 delimiter ทุกแบบ + `nq`/`NQ` เป็น token string เดียว (ตรวจ start/end) และ split ไม่แยก; AC-20 `_detect_sql_placeholders("SELECT q'[ -- :id {{x}} ]' FROM d")` == `[]` และ `... WHERE a = :id` หลัง literal ยังเจอ `:id`; AC-21 2 ชิ้น; AC-22 `faq`/`q`/`nq` เป็น word, `'a;b'` เป็น string, `q'[abc` ไม่ error และเป็น string ถึงท้าย
  - AC ที่ครอบคลุม: AC-18, AC-19, AC-20, AC-21, AC-22

- [x] R24-T3: B1 — PostgreSQL `CREATE TYPE` แยกที่ `;`
  - ไฟล์: `database_connect_gui.py` — `_SQL_HEAD_TOKENS`, `_is_pg_create_type` (ใหม่), `_is_plsql_block` (เพิ่ม `head=None`), `split_sql_statements` (เก็บ head), `strip_sql_terminator` (ส่ง head; helper `_sql_statement_head`)
  - ทำอะไร: ตาม design — default ของ TYPE ยังเป็น PL/SQL, เป็น non-PL/SQL เฉพาะ `<name> AS ENUM|RANGE|(` และ `<name> (`; ห้ามแก้ด้วยการหา `OBJECT`/`TABLE` ใน `words`; `_is_procedural` (~13614) ไม่ต้องแก้
  - test (`tests/test_r24_pg_create_type.py`): AC-1, AC-2 (`statement_count == 2`, risk DATA_CHANGE), AC-3 (composite + schema-qualified), AC-4 (`_prepare_run_sql` บน stub ตามแบบ `test_r2_oracle_slash.py`, patch `messagebox`, `ALLOW_MULTI_STATEMENT_SQL=False` → None + ข้อความ "more than one SQL statement"), AC-5; รัน golden R24-T1 ผ่าน (AC-6, AC-7)
  - AC ที่ครอบคลุม: AC-1, AC-2, AC-3, AC-4, AC-5, AC-6, AC-7

- [x] R24-T4: B1b — ข้อความต่อท้าย PG dollar-quoted body
  - ไฟล์: `database_connect_gui.py` — `split_sql_statements`
  - ทำอะไร: เก็บ `prev` token + flag `body_closed`; ตั้ง flag เมื่อ statement เป็น PL/SQL และเจอ `string` ที่ขึ้นต้นด้วย `$` ที่ depth 0 โดย token ก่อนหน้าเป็น word `AS`; หลังนั้น `semi` ปิด statement; รีเซ็ตเมื่อเริ่ม statement ใหม่. ห้ามขยายไปที่ `'...'` หรือ Oracle `END;`
  - test (`tests/test_r24_plsql_trailing.py`): AC-23 (`statement_count == 2`, DATA_CHANGE); AC-24 (`_prepare_run_sql` ปฏิเสธทั้ง FUNCTION+DELETE และ `CREATE PROCEDURE ... AS $$ ... $$; SELECT 1`); AC-25 ทุกเคส `statement_count == 1` และ `_prepare_run_sql` คืน list (รวม PG function เดี่ยวที่มี `;`/whitespace/comment ท้าย, `BEGIN NULL; END; -- done`, `BEGIN NULL; END;\n/\n-- end`); AC-26; golden R24-T1 ผ่าน (รวมเคส `$$PLSQL_UNIT` และ MySQL procedure)
  - AC ที่ครอบคลุม: AC-23, AC-24, AC-25, AC-26

- [x] R24-T5: B2 — ตัด terminator + comment ท้าย
  - ไฟล์: `database_connect_gui.py` — `strip_sql_terminator` (~979), `read_sql_dataframe` (~8370)
  - ทำอะไร: `strip_sql_terminator` ใช้ชิ้นเดียวจาก `split_sql_statements` เมื่อได้ 1 ชิ้นและเป็น prefix ของข้อความ แล้วทำ logic เดิม (loop non-PL/SQL ตัด `;`/`/` สลับกัน); `read_sql_dataframe` เรียก `strip_sql_terminator(sql_query)` แทน loop เดิม; `_execute_modification` ไม่ต้องแก้
  - test (`tests/test_r24_trailing_comment.py`): AC-8 (ผลตรงตัว `DELETE FROM t WHERE id = 1`), AC-9 สามเคส, AC-10 (golden R24-T1), AC-11 (`END;` ยังอยู่ และไม่มีบรรทัด `/` เหลือในเคส `\n/\n-- end`), AC-12 (stub engine `dialect.name="postgresql"`, `raw_connection().cursor()` บันทึก SQL ที่ `execute` → `SELECT * FROM t`; เคสไม่มี comment ได้ SQL เหมือนเดิม; และ `_execute_modification` บน stub engine ได้ SQL เดียวกับ `strip_sql_terminator`), AC-13
  - AC ที่ครอบคลุม: AC-8, AC-9, AC-10, AC-11, AC-12, AC-13

- [x] R24-T6: B3 — job ไม่มี `"query"` = query ว่าง
  - ไฟล์: `database_connect_gui.py` — `_jobs_with_text_query` (~649) + docstring
  - ทำอะไร: เงื่อนไขเป็น `not isinstance(job.get("query"), str)` → `dict(job, query=_query_text(job))`; str คืน object เดิม; caller ไม่ต้องแก้
  - test (`tests/test_r24_job_missing_query.py`): AC-14 (copy ใหม่ `query == ""`, ต้นฉบับไม่มี key `query`), AC-15 (`None`/`123` → `""`, str → `is` object เดิม), AC-16 (`export_jobs_to_excel` บน stub: `tempfile.TemporaryDirectory`, patch `filedialog`/`messagebox`, `threading.Thread` แบบ sync, `read_sql_dataframe` mock → ไม่มี KeyError, ไฟล์ถูกสร้าง, ชีต job ปกติมีข้อมูล, job ไม่มี query ถูกจัดการเหมือน `"query": None`), AC-17 (Run All กับ job ไม่มี query: ไม่มี KeyError, ผลเหมือน job `"query": None`) — ดูรูปแบบ stub จาก `test_w20_malformed_entries.py` / test ของ W21
  - AC ที่ครอบคลุม: AC-14, AC-15, AC-16, AC-17
