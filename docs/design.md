# Design — database_connect_gui

> งานที่เสร็จแล้ว (Round 1–21) ถูกลบออกจากไฟล์นี้เพื่อลด token ตามคำสั่งผู้ใช้ — ดูย้อนหลังได้จาก git history (Round 1–15: `git show ef6d896:docs/<file>`, Round 16: `git show 1373c92:docs/<file>`, Round 17: `git show b790c74:docs/<file>`, Round 18: `git show 356eab5:docs/<file>`, Round 19: `git show ce76624:docs/<file>`, Round 20–21: `git show 5604d6e:docs/<file>`; Refactor handoff glue: `git show 394427a:docs/<file>`)

## Round 24 — B1–B4 (SQL splitting / terminator / Export)

ทุกข้อแก้ใน `database_connect_gui.py` ระดับ module (ไม่มีไฟล์ใหม่ใน source; test ใหม่ใน `tests/test_r24_*.py`). ไม่เพิ่ม dependency, ไม่เปลี่ยนชื่อ/ลบฟังก์ชันเดิม (`_is_plsql_block` เพิ่ม parameter แบบมี default เท่านั้น).

### ลำดับและเหตุผล
1. **Golden ก่อนแก้** (qa): รันโค้ดปัจจุบันกับเคส Oracle/ไม่มี comment ของ AC-6, AC-7, AC-10, AC-25, AC-26 แล้วเขียนผลเป็นค่าคงที่ตายตัวใน `tests/test_r24_golden.py` (ห้ามคำนวณ expected จากฟังก์ชันตอนรัน test). Test ชุดนี้ต้องผ่านทั้งก่อนและหลังแก้.
2. **B4 q-quote** ก่อน เพราะ B1/B1b/B2 อ่าน token จาก `_scan_sql`.
3. **B1** → **B1b** (แก้ `split_sql_statements` จุดเดียวกัน) → **B2** (`strip_sql_terminator` ใช้ `split_sql_statements` ที่แก้แล้ว) → **B3** (อิสระ).

### B4 — Oracle q-quote ใน `_scan_sql`
- ก่อน `_SQL_WORD_RE.match`: ถ้าที่ตำแหน่ง `i` เป็น `q'`/`Q'` หรือ `nq'`/`NQ'`/`nQ'`/`Nq'` (ตรวจแค่ที่ต้น token — คำอย่าง `faq` ถูก word regex กินทั้งคำอยู่แล้ว จึงไม่มีทางเริ่ม token ที่ `q` กลางคำ) และอักษรถัดจาก `'` (delimiter) มีอยู่และไม่ใช่ whitespace:
  - ตัวปิด = `]`,`}`,`>`,`)` สำหรับ `[`,`{`,`<`,`(`; อื่นๆ ใช้ตัวเดียวกับ delimiter
  - หา `<ตัวปิด>'` ตัวแรกหลัง delimiter; ไม่พบ → **ไม่ถือเป็น q-quote** (helper คืน None) ทำแบบเดิมก่อน Round 24 (`q`/`nq` เป็น word, `'...'` เป็น string ปกติ) เพื่อไม่ให้กลืน SQL ของ dialect อื่นที่ใช้ `q'..'` เป็นชื่อ/alias (เช่น `SELECT q'Quantity' FROM t; DELETE FROM t` ยังได้ 2 statement)
  - yield `("string", sql[i:end], depth, i, end)` — value ขึ้นต้นด้วย `q`/`nq` ไม่ใช่ `'` จึงไม่เข้ากรณี "ทั้ง literal เป็น placeholder" ของ `_detect_sql_placeholders` (AC-20)
- ไม่ใช่ q-quote (เช่น `q` ตามด้วย `,`/space, หรือ `q'` ตามด้วย whitespace/ท้ายข้อความ) → ทำงานแบบเดิม (`q` เป็น word, `'...'` เป็น string ปกติ).
- interface คงเดิม: `_scan_sql(sql: str) -> Iterator[Tuple[str, str, int, int, int]]`. แนะนำแยก helper `_oracle_q_quote_end(sql: str, i: int) -> Optional[int]` (คืน end offset หรือ None ถ้าไม่ใช่ q-quote).
- ผลข้างเคียง (ตั้งใจ): ผู้ใช้ `_scan_sql` อื่น (Auto WHERE ~1075/1128, `_classify_sql_statement`, ~12639/12867/13797) มอง q-quote เป็น string เดียวด้วย.
- `_mark_oracle_slash_lines` ทำงานก่อน scan เหมือนเดิม: บรรทัด `/` ภายใน q-quote ถูกแทนด้วย mark แต่อยู่ในช่วง literal จึงไม่กลายเป็น `sep` (เหมือน string ปกติ).

### B1 — PostgreSQL `CREATE TYPE`
ปัญหา: `_is_plsql_block` ถือทุก `CREATE ... TYPE` เป็น PL/SQL จึงไม่แยกที่ `;`.

แนวทาง: **ตรวจรูปแบบ PostgreSQL แบบเจาะจง แล้วค่า default ยังเป็น PL/SQL** (ไม่ใช่ตรวจหา `OBJECT`/`TABLE`/... ของ Oracle) เพราะ `split_sql_statements` เก็บ word แค่ 8 ตัว และ `CREATE OR REPLACE EDITIONABLE TYPE sch.t AS OBJECT` มี `OBJECT` เป็น word ที่ 9 (`sch.t` = 2 word) — ถ้าตรวจหา keyword Oracle จะพลาดและทำให้ Oracle ถูกแยกผิด (AC-6). ตรวจรูป PG แทน Oracle ทุกรูป (`AS/IS OBJECT`, `AS TABLE OF`, `VARRAY`, `UNDER`, `BODY`, `FORCE`, `AUTHID`, `OID`, quoted name ฯลฯ) ตกไปที่ default จึงเหมือนเดิมแน่นอน.

```python
_SQL_HEAD_TOKENS = 16  # tokens kept per statement for the CREATE TYPE check

def _is_pg_create_type(head: Sequence[Tuple[str, str]]) -> bool:
    """True for PostgreSQL CREATE TYPE forms that end at ';':
    <name> AS ENUM / AS RANGE / AS ( ... ) and <name> ( ... ).
    head: first (kind, value) tokens of the statement (words upper-cased)."""

def _is_plsql_block(words: Sequence[str],
                    head: Optional[Sequence[Tuple[str, str]]] = None) -> bool:
    """... CREATE TYPE: PL/SQL unless head shows a PostgreSQL form.
    head None -> old behavior (TYPE is always PL/SQL)."""
```
- `_is_pg_create_type`: หา token word `TYPE` ตัวแรก (หลัง `CREATE` + `_SQL_DDL_MODIFIERS`) → อ่านชื่อ: token `word`/`ident` ตามด้วย (`punct "."` + `word`/`ident`) ได้หลายชั้น → token ถัดไปเป็น `punct "("` → True; หรือ `word "AS"` ตามด้วย `word` ∈ {`ENUM`,`RANGE`} หรือ `punct "("` → True; อื่นๆ False. (`CREATE TYPE BODY t AS MEMBER ...` → ชื่ออ่านได้ `BODY` แล้วตามด้วย word `T` → False → PL/SQL เหมือนเดิม.)
- `split_sql_statements`: เก็บ `head` (list ของ `(kind, value)` สูงสุด `_SQL_HEAD_TOKENS` ตัว, รีเซ็ตพร้อม `words`) แล้วเรียก `_is_plsql_block(words, head)`.
- `strip_sql_terminator`: สร้าง words 8 ตัว + head 16 ตัวจาก `_scan_sql` แล้วส่งทั้งคู่ (แนะนำ helper `_sql_statement_head(sql: str) -> Tuple[List[str], List[Tuple[str, str]]]`).
- caller ที่ ~13614 (`_is_procedural`) ไม่ส่ง head → พฤติกรรมเดิม (ไม่อยู่ใน spec).
- `_classify_sql_statement` ไม่ต้องแก้ (CREATE TYPE เป็น SCHEMA_CHANGE ทั้งสองแบบ); AC-2 ได้ DATA_CHANGE จากการแยกเป็น 2 statement.
- ไม่ครอบคลุม (ตาม spec): PG shell type `CREATE TYPE name;` และ base type ที่ไม่มี `(` ทันทีหลังชื่อ → ยังเป็น PL/SQL ก้อนเดียว.

### B1b — ข้อความต่อท้าย block PG dollar-quoted
ปัญหา: `CREATE FUNCTION ... AS $$ ... $$ LANGUAGE plpgsql; DELETE FROM t;` เป็น PL/SQL ก้อนเดียว → `statement_count == 1` ไม่ถูกปฏิเสธ.

แนวทาง (ไม่ต้องรู้ dialect): ใน `split_sql_statements` เมื่อ statement ปัจจุบันเป็น PL/SQL (`_is_plsql_block(words, head)`) และพบ token `string` ที่ **value ขึ้นต้นด้วย `$`** (dollar-quoted body) ที่ depth 0 และ **token ก่อนหน้าเป็น `word "AS"`** → ตั้ง flag `body_closed = True`; หลังจากนั้น `semi` ปิด statement ตามปกติ. เงื่อนไข split เป็น:
`kind == "sep" or (kind == "semi" and (body_closed or not _is_plsql_block(words, head)))`; flag รีเซ็ตเมื่อเริ่ม statement ใหม่. ต้องเก็บ `prev` token (kind, value) ของ statement ปัจจุบัน.

เหตุผลของเงื่อนไขแคบ:
- เฉพาะ `$...$`: ถ้ารวม `'...'` หลัง `AS` จะพัง MySQL procedure `BEGIN SELECT 1 AS 'x'; ... END` (MySQL อนุญาต alias เป็น `'x'`) และ Oracle ไม่มี `AS $$`.
- ต้องมี `AS` นำหน้า: Oracle inquiry directive `$$PLSQL_UNIT` ถูก scanner ปัจจุบันอ่านเป็น dollar string (`$$` เปิด) — ถ้าไม่บังคับ `AS` บล็อก Oracle ที่ใช้ `$$PLSQL_UNIT` สองครั้งจะถูกตัดและถูกปฏิเสธ (ละเมิด AC-25).
- Oracle block ที่ลงท้าย `END;` ไม่ถูกแตะเลย → AC-25 ผ่าน, AC-6 ข้อแรก (`CREATE OR REPLACE TYPE t AS OBJECT (...); DELETE FROM x;`) ยังเป็นก้อนเดียวตาม golden, AC-26 (`/` แยก) เหมือนเดิม.
- ไม่ครอบคลุม: Oracle block ตามด้วยคำสั่งอื่นโดยไม่มี `/` (`BEGIN NULL; END; DELETE FROM t`), PG function body แบบ `'...'` หรือ `BEGIN ATOMIC ... END;` — ยังนับเป็น 1 statement (ต้องรู้ขอบเขต BEGIN/END ซึ่งเสี่ยงต่อ AC-25).
- `_prepare_run_sql` ไม่ต้องแก้: ปฏิเสธเองจาก `assess_sql(sql).statement_count > 1` (AC-24).

### B2 — comment ท้ายหลัง terminator
```python
def strip_sql_terminator(sql: Optional[str]) -> str:
    sql = (sql or "").strip()
    pieces = split_sql_statements(sql)
    if len(pieces) == 1 and sql.startswith(pieces[0]):
        sql = pieces[0]          # drops trailing terminator(s) + trailing comments
    # ---- เดิม ----
    while sql.endswith("/") and not sql.endswith("*/"):
        sql = sql[:-1].rstrip()
    words, head = _sql_statement_head(sql)
    if _is_plsql_block(words, head):
        return sql
    while sql.endswith(";") or (sql.endswith("/") and not sql.endswith("*/")):
        sql = sql[:-1].rstrip()
    return sql
```
- ชิ้นจาก `split_sql_statements` = ข้อความเดิมตั้งแต่ต้นถึงก่อน terminator; comment หลัง terminator ไม่มี token จึงไม่เกิดชิ้นใหม่ → ได้ 1 ชิ้นที่ไม่มีทั้ง terminator และ comment (AC-8/AC-9).
- เงื่อนไข `sql.startswith(pieces[0])` = ตัดได้เฉพาะ "ส่วนท้าย"; ถ้ามีอะไรถูกตัดจากด้านหน้า (เช่น `;SELECT 1`) ใช้ทางเดิม → ไม่เปลี่ยนผล.
- 0 ชิ้น หรือ ≥ 2 ชิ้น (multi-statement ตอน `ALLOW_MULTI_STATEMENT_SQL`) → ทางเดิมทั้งหมด.
- comment ภายในหรือก่อน terminator ไม่มี terminator ตามหลัง (`UPDATE t SET a = 1 /* x */`, `SELECT 1 /* ; */`) → ชิ้นเดียว = ข้อความทั้งหมด → ผลเดิม (AC-10, AC-13, test เดิม `test_r2_oracle_slash` / core).
- PL/SQL: ชิ้นของ `BEGIN NULL; END;\n/\n-- end` = `BEGIN NULL; END;` (ตัด `/` และ comment, `END;` อยู่ครบ); `BEGIN NULL; END; -- done` → ชิ้นเดียวรวม comment (`;` ใน PL/SQL ไม่ปิด) → คืนตามเดิมโดยมี comment — AC-11 อนุญาต.
- loop ตัด `;` ฝั่ง non-PL/SQL เปลี่ยนเป็นแบบสลับ `;`/`/` (เหมือน loop เดิมใน `read_sql_dataframe`) เพื่อให้ `read_sql_dataframe` ได้ผลเดิมทุกกรณีที่ไม่มี comment; สำหรับ `_execute_modification` ต่างจากเดิมเฉพาะข้อความท้ายแปลกๆ แบบ `...;\n/\n;` ที่เดิมส่ง `/` ค้างไปให้ driver (ผิดอยู่แล้ว).
- `read_sql_dataframe` (~8370): แทน `sql_query.strip()` + loop ด้วย `sql = strip_sql_terminator(sql_query)` (AC-12). `_execute_modification` ใช้อยู่แล้ว — ไม่ต้องแก้.
- ผลข้างเคียงที่ตั้งใจ: PG function เดี่ยว `... $$ LANGUAGE plpgsql;` (หลัง B1b แยกที่ `;` ได้) จะถูกส่งไปโดยไม่มี `;` ท้าย — PostgreSQL รับได้ทั้งสองแบบ; PG `CREATE TYPE ... AS ENUM (...);` ถูกตัด `;` (AC-5).

### B3 — job ไม่มี `"query"`
`_jobs_with_text_query` เปลี่ยนเงื่อนไขเป็น `not isinstance(job.get("query"), str)` → job ที่ไม่มี key หรือ non-str ได้ copy `dict(job, query=_query_text(job))` (= `""`); job ที่ query เป็น str คืน object เดิม; ต้นฉบับไม่ถูกแก้. แก้ docstring ด้วย. caller สองจุด (Run All ~10647, Export ~11120) ไม่ต้องแก้ — `job["query"]` ที่ ~11294 จึงไม่ KeyError; Run All ตั้ง `run_index` บนต้นฉบับก่อน copy และ copy พา `run_index` ไปด้วย (เหมือน W21).

### ความเสี่ยง
- **AC-25 / Oracle ถูกปฏิเสธผิด:** B1b จำกัดที่ `AS $...$` เท่านั้น; golden test ต้องมีเคส Oracle ที่มี `$$PLSQL_UNIT` และ `v$session` ด้วย (ต้องได้ผลเหมือนก่อนแก้).
- **8-word limit:** อย่าแก้ B1 ด้วยการหา `OBJECT`/`TABLE` ใน `words`; ใช้ head tokens + ตรวจรูป PG.
- **q-quote ใน dialect อื่น:** token ที่เป็นคำ `q`/`nq` ล้วนๆ ตามด้วย `'` ทันทีจะถูกอ่านเป็น q-quote ทุก dialect (ใน PG/MySQL/SQL Server รูปนี้ไม่ใช่ SQL ที่ถูกอยู่แล้ว).
- **`strip_sql_terminator` เรียก `split_sql_statements`:** ต้องไม่มี recursion (split ห้ามเรียก strip); ค่าใช้จ่าย scan สองรอบ — ข้อความสั้น ยอมรับได้.
- **ข้อจำกัดที่เหลือ (ควรแจ้งผู้ใช้):** Oracle block + คำสั่งอื่นโดยไม่มี `/`, PG shell type `CREATE TYPE x;`, PG function body `'...'`/`BEGIN ATOMIC` ยังนับเป็น 1 statement.

## Connection string (`get_connection_string` / `_render_db_url`)

- สร้างด้วย `sqlalchemy.engine.URL.create` (user/password/host/database ถูก percent-encode).
- **Port ว่าง:** ไม่ใส่ port ใน URL (driver ใช้ default) — เดิมได้ `host:` ซึ่งพัง. Port ไม่ใช่ตัวเลข → `ValueError("Port must be a number")` ก่อนสร้าง engine (ทุก caller อยู่ใน try).
- **Password `None`:** ผ่านโดยไม่ error (URL ไม่มี password) — เดิม `quote_plus(None)` ล้ม. ช่อง PASSWORD ในฟอร์มไม่มีค่าเริ่มต้น (ว่าง); `connect_database` ยังบังคับให้กรอกครบก่อน connect.
- **Host ที่มี `:port` ปน:** Oracle/PostgreSQL/MySQL ใช้ `_host_without_port`: ตัดเฉพาะเมื่อ host มี `:` เพียงตัวเดียว (PostgreSQL/MySQL ต้องมีค่าในช่อง Port ด้วย; Oracle ตัดเสมอ). IPv6 เช่น `::1` ไม่ถูกตัด; `[ipv6]` / `[ipv6]:port` ถอดวงเล็บและ port ออกทุก db type ที่ใช้ helper นี้ ไม่ว่าช่อง Port จะมีค่าหรือไม่ (`URL.create` ใส่วงเล็บให้เอง). Port ช่องแยกมีค่าเหนือกว่า port ใน host เสมอ.

## ข้อมูลผิดรูปจากไฟล์ JSON

- Script Group ที่ใช้ได้ (`_is_usable_group`): dict, `name` เป็น str, `scripts` (ถ้ามี) เป็น list ของ dict. ที่เหลือไม่แสดง/ไม่รัน/ไม่นับตอนชนชื่อ แต่ `save_script_groups` เขียนกลับตามเดิม (`_group_for_disk`).

## Live contract — Planning Progress handoff

ใช้ร่วมกับฝั่ง Planning Progress; แก้ข้อใดต้องแก้ทั้งสองฝั่ง. โค้ด: `handoff_protocol.py` (validate/resolve/ACK, pure), `handoff_windows.py` (named pipe server + reference client), `handoff_gui.py` (`HandoffGlueMixin`: poll/apply/ACK log บน main thread; คลาสหลักต้องมี hook `_native_dialog_open` และ `_handoff_usable_groups` — mixin ไม่มี default).

- **ชื่อ pipe:** `\\.\pipe\OFSAA_DatabaseConnector_Handoff_v1_<user SID>_<session id>` (`handoff_windows.pipe_name`).
- **Pipe:** `PIPE_TYPE_MESSAGE | PIPE_READMODE_MESSAGE`, `FILE_FLAG_FIRST_PIPE_INSTANCE`, `PIPE_REJECT_REMOTE_CLIENTS`, `nMaxInstances=1`; protected DACL `O:<SID>D:P(D;;GA;;;NU)(A;;GA;;;<SID>)`. ชื่อถูกจอง → Connector ปิด handoff (fail closed) แต่แอปทำงานต่อ.
- **Client ก่อนส่ง:** owner SID ของ pipe (`GetSecurityInfo`) = SID ตัวเอง และ `GetNamedPipeServerSessionId` = session ตัวเอง; ไม่ตรง → ไม่ส่ง. `ERROR_PIPE_BUSY` (231) → `WaitNamedPipeW` แล้วลองใหม่; `ERROR_FILE_NOT_FOUND` (2) → ไม่มี Connector ทำงาน (Planning Progress เปิด launcher จาก `connector_path` ใน `config.toml` ของตัวเอง ไม่มี/ไม่พบ → บอกผู้ใช้เปิดเอง).
- **หนึ่ง connection = หนึ่ง request + หนึ่ง ACK** (message ละหนึ่ง) แล้วปิด.
- **Request:** JSON UTF-8 ≤ 64 KiB, field ที่ต้องมี: `version` = `1`, `request_id` (`[A-Za-z0-9_-]{1,64}`), `profile_name`, `group_name`; `script_name` เป็น optional (ไม่ส่ง = เลือกแค่ Group). ค่า `profile_name`/`group_name`/`script_name` เป็น str 1–256 ตัว (ไม่ว่าง/ไม่ใช่ whitespace ล้วน, ไม่มี control char, เทียบ exact ไม่ strip). field อื่น, key ซ้ำ, NaN → `invalid`. ไม่มี SQL/credentials/connection details/flag สั่งรัน.
- **ACK:** `{"request_id": <id|null>, "status": <s>}` โดย `s` ∈ `ok` / `not_found` / `ambiguous` / `profile_mismatch` / `invalid` / `busy`. `profile_mismatch` = ไม่รู้จัก Profile นี้ใน Connector (ไม่ใช่ "ไม่ตรงกับปัจจุบัน"). `request_id: null` เมื่ออ่าน id ที่ถูกรูปแบบไม่ได้ (JSON เสีย, id ผิด, > 64 KiB) ⇒ ไม่มีการ apply เสมอ. ไม่มีผล execution ใน ACK.
- **เวลา:** server ตอบภายใน 2 วินาที (`ACK_TIMEOUT_SECONDS`); main thread เริ่ม apply ได้เมื่อเหลือ ≥ 0.25 วินาที มิฉะนั้น `busy` โดยไม่เปลี่ยนอะไร; เมื่อเริ่ม apply แล้ว รอผลจริงได้ถึง 3.5 วินาที (2 + `APPLY_GRACE_SECONDS` 1.5); ยังไม่เสร็จ → **ไม่ส่ง ACK** แล้วปิด — client ถือว่าผลไม่ทราบ (ไม่ใช่ `busy`). Client ACK timeout 5 วินาที.
- **`busy`** = ไม่มี Group/Script ถูกเลือก: Connector `_is_busy()` (มีงานรัน), มี modal grab/native dialog, `self.root` ถูกสลับเป็น dialog, queue เต็ม, หมดเวลา, handler error ที่ไม่คาด, หรือ **สลับ Profile ล้มเหลว**. กรณีสลับ Profile ล้มเหลว Connector คืนค่า field/Profile เดิม แต่ connection เดิมอาจถูกปิดไปแล้ว หรืออาจถูกปิดภายหลัง (deferred reset ที่ค้างอยู่เมื่อ restore ล้มเหลว — fail-safe ปล่อยให้ทำงาน) (Not Connected) — ผู้ใช้ต้อง Connect ใหม่เอง; client retry ได้ (ไม่มีอะไรถูกเลือก) แต่ต้องไม่ถือว่า connection เดิมยังอยู่. กรณีอื่นของ `busy` ไม่แตะ Profile/connection.
- **`not_found`** = ไม่พบ Group/Script ใน Profile ที่ขอ (ชื่อ Profile ที่รู้จักแล้ว) หรือเลือกใน Script Groups ไม่สำเร็จ (กรณีหลังนี้ Profile อาจถูกสลับไปแล้ว — log ระบุ "สลับเป็น Profile '<ชื่อ>' แล้ว" ด้วย).
- **Preselect เท่านั้น:** เปิด Script Groups, เลือก Group (+ Script ถ้าส่งมา), SQL preview แสดง, focus ที่ scripts listbox (ไม่ใช่ `▶ Run Script`), ยกหน้าต่างหลักเดิม. ไม่รัน SQL ไม่ connect.
- **สลับ Profile (Round 23):** `profile_name` ที่รู้จักและ ≠ Profile ปัจจุบัน → Connector สลับให้เหมือนผู้ใช้เลือกเอง (ปิด connection เดิม, Not Connected, ล้าง Excel/parameters) แล้ว preselect; ผู้ใช้กด Connect เอง. ไม่รู้จัก Profile → `profile_mismatch` (ไม่แตะอะไร). ก่อนสลับเก็บ snapshot field + SQL + Excel session (loaded_excel_data, parameter values, rendered SQL, sql_template, selected values); ล้มเหลว → คืน field/SQL/Excel + Profile เดิม (SQL box เป็น state disabled ก็คืนได้) (คืนไม่ได้ → เคลียร์การเลือก Profile + log เตือน).
- **D4:** identity = Profile + Group + Script name (exact); ไม่พบ → `not_found`, ชื่อซ้ำ → `ambiguous`; ไม่เดา, ไม่มี stable ID — rename ต้องแก้ mapping ฝั่ง Planning Progress.
- **Log:** request_id + status + ข้อความคงที่; ชื่อเดียวที่อาจอยู่ใน log คือ **ชื่อ Profile ที่สลับไป/คืนค่า** (`_HANDOFF_SWITCHED`, `_HANDOFF_RESTORED`, `_HANDOFF_SWITCH_FAILED*`, `_HANDOFF_NOT_FOUND_SWITCHED`); ไม่มีชื่อ Group/Script, SQL หรือ payload. Error ที่ไม่คาดใน poll/apply ลง log ผ่าน `_handoff_log` เป็นชื่อ exception เท่านั้น (ไม่ใช้ `print`). `HandoffPipeServer.stop()` บล็อกสูงสุด `STOP_TIMEOUT_SECONDS` (2 วินาที) เฉพาะกรณี worker ค้างใน I/O ปกติคืนทันที.
- **Error ที่กลืนโดยตั้งใจ:** `log_suppressed(context, exc)` (module-level) เขียนบรรทัดเดียว `⚠ <context>: <ExceptionName>` (ไม่มี `str(exc)`) ลง result pane (main thread) หรือ `logging` (thread อื่น) — ใช้กับ `engine.dispose()` และขั้น clean cell ตอน export; `except Exception: pass` ที่เหลือเป็น UI/clipboard/cleanup ที่เงียบโดยตั้งใจและมี comment.
