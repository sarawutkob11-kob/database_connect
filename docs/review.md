# Code Review — 2026-12-15

> งานที่เสร็จแล้ว (Round 1–21) ถูกลบออกเพื่อลด token — ดู git history (Round 20–21: `git show 5604d6e:docs/<file>`)
> ขอบเขตรอบนี้: commit 5baf32a (T105 restore profile), 9e02028 (Round 23 group-only + profile switch), named-pipe listener (`handoff_windows.py`, `handoff_protocol.py`) และส่วน connection/credentials ใน `database_connect_gui.py`. อ่านโค้ดอย่างเดียว ไม่ได้รัน test

## สรุป
ผ่าน (มีข้อควรแก้) — 🔴 0, 🟡 5, 🔵 5

ส่วน pipe/protocol แข็งแรง: first-instance + reject remote + protected DACL, allowlist field, ตรวจ owner SID/session ฝั่ง client, ไม่ log payload, worker ไม่แตะ Tk, ไม่มีเส้นทางไปสู่ SQL/connect. ไม่พบ secret ในไฟล์ที่ track (`db_profiles.json`, `app_settings.json`, `preset_*.json` อยู่ใน .gitignore; password เก็บด้วย DPAPI).

## 🔴 Critical (ต้องแก้ก่อน merge)
ไม่มี

## 🟡 Warning (ควรแก้)

- [docs/design.md "Live contract" ทั้งหมด; database_connect_gui.py:15022-15024, 15084-15110] **Contract ที่ใช้ร่วมกับ Planning Progress ล้าสมัยหลัง Round 23.** design.md ยังเขียน "ไม่สลับ Profile", "D3: profile ≠ ปัจจุบัน → profile_mismatch", "script_name ครบ 5 field", "Log ไม่มีชื่อ Profile". โค้ดจริง: script_name เป็น optional, สลับ Profile ได้, `profile_mismatch` = Profile ไม่รู้จัก, ข้อความ log ใส่ชื่อ Profile ที่สลับไป (`_HANDOFF_SWITCHED`, `_HANDOFF_RESTORED`) — ฝั่ง Planning Progress ที่ยึดเอกสารจะตีความ ACK ผิด (เช่น ถือว่า mismatch = ต้องสลับเอง) — แก้ design.md (และ spec) ให้ตรงโค้ด รวมนิยามใหม่ของ `busy`/`not_found`

- [database_connect_gui.py:15118-15122, 15141-15160] **ACK `busy` ไม่ได้แปลว่า "ไม่มีอะไรถูก apply" เมื่อสลับ Profile ล้มเหลว.** `on_profile_selected` → `load_profile_data` → `_reset_profile_connection_state` ปิด/`dispose()` engine เดิมก่อนโหลด field; ถ้าโหลดล้มเหลวภายหลัง connection ของผู้ใช้หายไป (Not Connected) แต่ ACK = `busy` ซึ่ง contract บอกว่าไม่มีอะไรเปลี่ยน และ client อาจ retry แล้วทำลาย connection ซ้ำ — พิจารณาตรวจ field/profile ที่โหลดได้ (validate config) ก่อนปิด engine หรือบันทึกใน contract ว่า busy จากการสลับล้มเหลวอาจตัด connection

- [database_connect_gui.py:15163-15178] **restore ที่ล้มเหลวทิ้ง UI ผสม profile แต่ตั้ง `_active_profile = previous`.** ถ้า `load_profile_data(previous)` ล้มกลางทาง (field บางตัวเป็นของ profile ใหม่ เช่น host/user/password) ตัวแปร `_active_profile`/combo ถูกตั้งเป็น previous อยู่ดี ทั้งที่ `restored` เป็น False และไม่มี log บอก → ผู้ใช้กด Save Profile (บรรทัด 11905-11925 อ่านค่าจาก widget) จะเขียนค่าผสมทับ profile เดิม หรือ Connect ด้วย credential ผิดชุด — เมื่อ `restored` False ให้ log เตือนชัดเจนและ/หรือเคลียร์ field/ไม่ตั้ง `_active_profile` เป็น previous

- [database_connect_gui.py:15163-15173, 11754-11777] **restore ตัดสิน "ยัง connect อยู่" จาก `self.engine is engine_before` แต่ reset อาจถูกเลื่อน (`after(500)`).** ถ้า reset ถูกเลื่อนเพราะ `execute_btn` disabled ขณะมี engine และโหลดล้มเหลวหลังเขียน field ไปแล้ว engine ยังเป็นตัวเดิม → ไปสาขา "picker only" ทั้งที่ field ผู้ใช้/โฮสต์/รหัสผ่านถูกเขียนทับด้วยของ profile ใหม่ และ engine เก่ายังต่ออยู่ — Run/Save ภายหลังจะใช้ค่าไม่ตรงกับ connection. ควรเช็คว่า field ถูกแตะหรือยัง (เก็บ snapshot field ก่อนสลับ แล้วคืนค่าเมื่อล้มเหลว)

- [database_connect_gui.py:7989-7997, 8013-8019] **Connection string ไม่ URL-encode user/host/database (เข้ารหัสเฉพาะ password).** user หรือ database ที่มี `@ : / ? #` (เช่น user `DOMAIN\x@y`, service name มี `?`) ทำให้ URL เพี้ยน/เชื่อมต่อผิด host หรือ inject query param (`?service_name=`) — ค่าจากผู้ใช้เองจึงไม่ใช่ช่องโหว่ระยะไกล แต่เป็นบั๊กความถูกต้อง; ใช้ `sqlalchemy.engine.URL.create(...)` แทนการต่อ string

## 🔵 Suggestion (ทางเลือก)

- [database_connect_gui.py:2962] ค่าเริ่มต้น password ใส่ `"test"` ใน Entry — ถ้าผู้ใช้กด Save โดยไม่ล้าง จะเก็บ "test" เป็น password จริง; ปล่อยว่างจะปลอดภัยกว่า
- [database_connect_gui.py:15155] บรรทัดเงื่อนไข `switched` ยาวเกิน 100 ตัวอักษร (PEP 8/ruff) และ `_profile_load_ok` เป็น side-channel state ที่เพิ่มคู่กับค่า return ของ `load_profile_data` — `on_profile_selected` ควรคืนผล หรือให้ `_handoff_switch_profile` เรียก `load_profile_data` ตรง ๆ แทนการอ่าน attribute
- [database_connect_gui.py:15129-15135] เมื่อสลับ Profile สำเร็จแต่ `select(...)` ล้มเหลว ACK = `not_found` แต่ Profile ถูกสลับไปแล้ว และข้อความ log บอก "ไม่ได้เปลี่ยนการเลือก" ซึ่งไม่ครบ — เพิ่ม note ว่าสลับ Profile แล้ว
- [handoff_windows.py:196-207, 254-259] `_with_deadline` ใช้ `CancelSynchronousIo` ระดับ thread: ถ้า Timer ยิงหลัง action จบ อาจยกเลิก I/O ถัดไป (ถูกจัดการด้วย `ERROR_OPERATION_ABORTED → continue` แล้ว จึงไม่ใช่บั๊ก) แต่ควรมี test/คอมเมนต์ระบุ invariant นี้; `stop()` เรียกจาก main thread ได้บล็อกสูงสุด 2 วินาทีตอนปิดแอป ซึ่งยอมรับได้
- [database_connect_gui.py:15234-15248] `_poll_handoff` ใช้ `print(...)` รายงาน error (ไม่มี console เมื่อ build PyInstaller แบบ windowed) — ควรส่งเข้า `_handoff_log` (ระบุเฉพาะชนิด exception ตามที่ทำอยู่แล้ว); ไฟล์มี `except Exception: pass` อีกราว 30 จุดที่กลืน error (เช่น `engine.dispose()` ที่ 11775) ควรอย่างน้อย log ชนิด error

## หมายเหตุอื่น
- ข้อสังเกตเก่าจาก Round 18 (`.get("profile") == ...` โดยไม่ `isinstance` หลายจุด) ยังไม่ได้ทำ — ไม่เกี่ยวกับ handoff เพราะ `handoff_protocol` ตรวจ `Mapping` เองแล้ว
- `database_connect_gui.py` ยาว ~15,000 บรรทัดในคลาสเดียว — ความเสี่ยงด้านบำรุงรักษา; แนะนำแยก handoff glue (บรรทัด ~15000-15200) เป็น mixin/โมดูล

---

# Code Review รอบ 2 — 2026-12-17 (ตรวจ W1-W6)

> ขอบเขต: git diff เทียบ HEAD ของ `database_connect_gui.py` และ `docs/design.md`. อ่านโค้ด + ลอง `URL.create`/`make_url` (SQLAlchemy 2.1.4) แบบ round-trip; ไม่ได้รอผล unittest ทั้งชุด (ช้าเกิน timeout)

## สรุป
ผ่าน — 🔴 0, 🟡 1, 🔵 4. 🟡 ทั้ง 5 ข้อรอบก่อนถูกแก้จริง ไม่พบบั๊กใหม่ระดับ Critical.

| 🟡 เดิม | สถานะ |
|---|---|
| #1 design.md ล้าสมัย | แก้แล้ว: design.md:15-23 ตรงโค้ด (script_name optional, profile_mismatch = ไม่รู้จัก, busy/not_found, log ชื่อ Profile) |
| #2 busy ไม่บอกว่า connection ถูกปิด | แก้แล้ว: `_HANDOFF_SWITCH_FAILED_CLOSED` (15056) + `_handoff_connection_closed` (15228-15233) + contract |
| #3 restore ทิ้ง UI ผสม | แก้แล้ว: snapshot field (15183-15200) คืนค่า; คืนไม่ได้ → เคลียร์ combo/`_active_profile` + log `_HANDOFF_RESTORE_FAILED` (15250-15257) |
| #4 ตัดสินจาก engine แต่ reset เลื่อน | แก้แล้ว: ตัดสินจาก snapshot ไม่ใช่ engine; cancel timer เมื่อ restore สำเร็จ |
| #5 URL ไม่ encode | แก้แล้ว: `_render_db_url` (7976-7994) |

ตรวจ round-trip `URL.create(...).render_as_string(hide_password=False)` → `make_url`: user `a@b`, password `p w:/?#` / `a+b` / `100%` / `x@y`, service_name `x?y` ได้ค่ากลับเท่าเดิมทั้งหมด. Oracle รูปใหม่ `host:port?service_name=X` (ไม่มี `/` ก่อน `?`) parse ได้เหมือนเดิม; ไม่มีโค้ดอื่นใน repo ที่ parse/ค้นสตริง `service_name` หรือ `/?` จากผล `get_connection_string`. ไม่มี secret ใน log (ใส่แค่ `type(e).__name__` และชื่อ Profile ที่ design ระบุไว้).

## 🔴 Critical
ไม่มี

## 🟡 Warning
- [database_connect_gui.py:15183-15200, 15250-15257, 11756-11763] **restore คืนเฉพาะ field/SQL แต่ Excel session (`loaded_excel_data`, `_excel_parameter_values`, `sql_template` ฯลฯ) ถูกล้างโดย `_reset_profile_session_state` ตั้งแต่ต้นการสลับ และไม่ถูกคืน** — handoff ที่สลับ Profile ล้มเหลว (ACK busy) ทำให้ผู้ใช้ที่โหลด Excel/เลือกพารามิเตอร์ไว้ในเซสชันที่ยัง Connected เสียงานโดยเงียบ ๆ; ข้อความ log (`_HANDOFF_SWITCH_FAILED`, `_HANDOFF_RESTORED`) ไม่บอกเรื่องนี้ แม้ field กลับมาครบ. แนวทาง: เพิ่ม Excel state ใน snapshot หรืออย่างน้อยเพิ่มประโยค "Excel/พารามิเตอร์ถูกล้าง" ในข้อความ และใน design.md

## 🔵 Suggestion
- [database_connect_gui.py:7982-7984 กับ 8000] ผล ValueError จากพอร์ตไม่ใช่ตัวเลขเปลี่ยนจาก "ไปล้มตอน connect" เป็น "ล้มก่อนสร้าง engine" — ตรวจ 3 caller แล้ว (8067 ใน try ของ connect, 9859 ในลูปรายฐานข้อมูล, 11994 ใน try ของ test connection) ทั้งหมดอยู่ใน try จึงไม่ crash; ข้อความ "Port must be a number" ชัดกว่าเดิม. หมายเหตุ: พอร์ตว่างเดิมได้ `host:` (พัง) ตอนนี้ได้ URL ไม่มีพอร์ต (ใช้ default driver) — พฤติกรรมดีขึ้น แต่ควรมี test ระบุไว้. password เป็น `None` เดิม `quote_plus` ล้ม ตอนนี้ผ่านเงียบ ๆ
- [database_connect_gui.py:7998-8000, 8008] PostgreSQL/MySQL ไม่ตัด `:port` ออกจาก host (Oracle ตัด) และบรรทัด MySQL ยาว >100 ตัวอักษร; host แบบ IPv6 (`::1`) จะถูกตัดที่ Oracle (`split(":")[0]`) ขณะที่ `URL.create` รองรับวงเล็บเอง — ปัญหาเดิม ไม่ใช่ regression
- [database_connect_gui.py:11779-11797, 15250-15262] timer `_reset_after_id` ทำงานถูกต้อง (ไม่ซ้อน, เคลียร์ id เมื่อยิง, cancel ทั้งสองทางโดยกลืน TclError ได้). ช่องเล็ก ๆ: ถ้า restore ล้มเหลว (สาขา except) timer ที่ค้างไม่ถูก cancel และจะปิด engine ภายหลัง ขณะที่ `_handoff_connection_closed` ถูกคำนวณทันทีเป็น False → ข้อความ log "คง Profile เดิมไว้" ไม่ตรงความจริงในกรณีนี้ (เกิดได้ยาก: ต้อง busy + restore exception). ถ้าแก้ ให้ cancel/คำนวณหลังเคลียร์
- [database_connect_gui.py:15192-15199] `_handoff_restore_form` ใช้ `sql_context.delete/insert` — ถ้า widget อยู่ state `disabled` การ delete/insert จะไม่มีผลโดยไม่ error ควรยืนยันว่า widget นี้ editable เสมอ (หรือ set state ชั่วคราว); ควรมี test ครอบ restore ที่ `previous == ""`
