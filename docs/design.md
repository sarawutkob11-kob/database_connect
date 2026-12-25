# Design — database_connect_gui

> งานที่เสร็จแล้ว (Round 1–27) ถูกลบออกจากไฟล์นี้เพื่อลด token ตามคำสั่งผู้ใช้ — ดูย้อนหลังได้จาก git history (Round 1–15: `git show ef6d896:docs/<file>`, Round 16: `git show 1373c92:docs/<file>`, Round 17: `git show b790c74:docs/<file>`, Round 18: `git show 356eab5:docs/<file>`, Round 19: `git show ce76624:docs/<file>`, Round 20–21: `git show 5604d6e:docs/<file>`; Round 24: `git show 2dbef2a:docs/<file>`; Refactor handoff glue: `git show 394427a:docs/<file>`; Round 26: `git show 6edc0d8:docs/<file>`; Round 27 (T40–T44): `git show dd313f3:docs/<file>`)

## ข้อจำกัดที่รู้แล้ว — Stop กับ PostgreSQL (`pg_session.py`, Round 27)
- พึ่ง private attribute ของ pg8000 (`_usock`, `_backend_key_data`); ถ้าหาย Stop จะยกเลิกหรือตัดไม่ได้
- ห้ามใช้ execution option `isolation_level` กับ engine PostgreSQL
- ช่วงก่อน checkout ไม่มี query ให้ยกเลิก: การต่อ connection ใหม่และ pre-ping มีเพดาน 10 s ต่อการรอคำตอบหนึ่งครั้ง และถ้ากด Stop แล้ว `_hold_when_stopped` จะไม่ส่งคำสั่ง (Run / Job / Run all / Export; ไม่รวม Tables)

## ข้อจำกัดที่รู้แล้ว — การแยก/จำแนก SQL (หลัง Round 24)

เคสต่อไปนี้ยังนับเป็น 1 statement จึงไม่ถูกปฏิเสธโดย guard หลายคำสั่ง:
- Oracle block ตามด้วยคำสั่งอื่นโดยไม่มี `/` เช่น `BEGIN NULL; END; DELETE FROM t`
- PG function ที่ body เป็น `'...'` หรือ `BEGIN ATOMIC`; PG shell type `CREATE TYPE x;`
- Oracle `CREATE TYPE t AS OBJECT (...); DELETE FROM x;` (ตาม golden AC-6)
- `_is_procedural` ยังไม่ส่ง `head` → PG `CREATE TYPE ... AS ENUM` ถูกมองเป็น procedural ใน path นั้น
- (Round 25 T3) การตัดสินว่า statement เป็น block ใช้ "marker" ที่เห็นมาแล้วใน statement (`_note_body_marker`): trigger เป็น block เมื่อมี BEGIN/DECLARE/COMPOUND; FUNCTION/PROCEDURE เมื่อมี BEGIN/DECLARE หรือ AS/IS ที่ depth 0; `CREATE TYPE` ที่มี `AS`/`FROM` แต่ไม่มี OBJECT/VARRAY/VARYING/UNDER/BODY/TABLE OF ถือเป็นแบบ SQL Server (จบที่ `;`); `BEGIN ISOLATION|READ|DEFERRABLE|NOT ...` และ `DECLARE x CURSOR` ไม่ใช่ block. ยังจำกัด: PG `CREATE FUNCTION ... AS '...' LANGUAGE sql;` (body เป็น string ธรรมดา) ยังเป็น block; T-SQL trigger/procedure ที่ไม่มี BEGIN แต่มีหลายคำสั่งหลัง `AS` ถูกแยกที่ `;` แรก
- `WITH` ที่มี DML ใน CTE (`(DELETE|UPDATE|INSERT|MERGE ...)`) จัดเป็น DATA_CHANGE; `EXPLAIN (... ANALYZE ...)` จัดเป็น UNKNOWN เหมือน `EXPLAIN ANALYZE` (ไม่ใช่ READ_ONLY → ขึ้นหน้ายืนยันและไป path ที่ commit); ถ้า ANALYZE อยู่หลังวงเล็บ option แรกที่ไม่ใช่ option list (เช่นชื่อคอลัมน์) ไม่นับ
- q-quote (`q'<c>...<c>'`) ถือเป็น q-quote เฉพาะเมื่อหาตัวปิดเจอ ไม่งั้นอ่านแบบคำ + string ปกติ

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

## พฤติกรรมที่บันทึกไว้ ไม่แก้ (Round 26)

- **AC-50 `strip_sql_terminator` กับ Oracle `CREATE FUNCTION … USING impl_t;` / trigger `… CALL p(...);`:** ปัจจุบันตัด `;` ท้ายออก (ก่อน Round 25 คงไว้) เพราะไม่มี BEGIN/DECLARE และ `AS/IS` ที่ depth 0 จึงไม่ถือเป็น PL/SQL block. ยังไม่ได้ยืนยันกับ Oracle จริงว่า driver ต้องการ `;` หรือไม่ — ตัดสินใจ (Q9) คงพฤติกรรมนี้ไว้; ถ้าผู้ใช้พบ ORA error กับคำสั่งรูปนี้ ให้เปิดงานใหม่พร้อมผลจาก Oracle จริง.
- **AC-51 `pick_in_list_choice` กับคอลัมน์ `t."Acc"`:** เทียบด้วย `strip('"')` ทั้งก้อนแล้ว `split(".")[-1]` → `t."Acc"` ได้ `"acc` ซึ่งไม่ตรงกับคอลัมน์ Excel `acc` จึงไม่เลือกให้อัตโนมัติ (ผู้ใช้เลือกเองใน combobox ได้). คงพฤติกรรมเดิม; มี characterization test ล็อกไว้ (T13).
- **Execution Logs ตอนเปิดโปรแกรม (Round 26 T35):** `_log_line` ที่เรียกก่อนสร้าง `results_text` เก็บลง `_startup_log_buffer` (ยังส่ง `logging`) แล้ว `_flush_startup_logs()` เขียนลง Execution Logs ตามลำดับครั้งเดียวหลัง `_install_run_log_hook()`.
