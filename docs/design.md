# Design — database_connect_gui

> งานที่เสร็จแล้ว (Round 1–21) ถูกลบออกจากไฟล์นี้เพื่อลด token ตามคำสั่งผู้ใช้ — ดูย้อนหลังได้จาก git history (Round 1–15: `git show ef6d896:docs/<file>`, Round 16: `git show 1373c92:docs/<file>`, Round 17: `git show b790c74:docs/<file>`, Round 18: `git show 356eab5:docs/<file>`, Round 19: `git show ce76624:docs/<file>`, Round 20–21: `git show 5604d6e:docs/<file>`)

## Refactor — แยก handoff glue (กำลังทำ, commit ฐาน `b7da5b1`)

### แนวทาง
ย้ายส่วน "Planning Progress handoff" ท้าย `class DatabaseConnectorGUI` (comment banner + constant 10 + method 15 ตาม `docs/spec.md`) ไปไว้ใน `class HandoffGlueMixin` ในไฟล์ใหม่ `handoff_gui.py` ที่ root แล้วประกาศ `class DatabaseConnectorGUI(HandoffGlueMixin):`. ใช้ mixin (Q1) เพราะ test เดิมเรียกผ่าน `GUI.<ชื่อ>`, `GUI.__new__`, `patch.object(gui, ...)` และ `inspect.getmembers(GUI)` ซึ่งได้ผ่าน inheritance ทั้งหมด จึงไม่ต้องแก้ test เดิม. ย้ายแบบ cut/paste ไม่แก้เนื้อใน ยกเว้นจุดเรียก function ระดับโมดูลของไฟล์หลัก (ดูหัวข้อ Hook).

### ตรวจซ้ำบน `b7da5b1` (Grep + อ่านโค้ด)
- ส่วนที่ย้ายอยู่ต่อจาก `on_closing` จนจบคลาส (ก่อน `_SINGLE_INSTANCE_MUTEX_NAME`): constant 10 และ method 15 ตรงกับ spec ครบ ไม่มีเกิน/ขาด
- ชื่อระดับโมดูลที่ส่วนที่ย้ายใช้ (ตรวจด้วยการอ่านทุกบรรทัด ไม่ได้รัน AST script — developer ให้เดิน AST ยืนยันอีกรอบใน T2): `tk`, `Optional`, `handoff_windows`, `HandoffStatus`, `HandoffError`, `HandoffRequest`, `resolve_handoff_target`, `native_dialog_open`, **`_usable_profile_groups`** (ใน `_apply_handoff_request`) + builtin (`getattr`, `isinstance`, `print`, `type`, ...)
- **`_usable_profile_groups` ไม่อยู่ในรายการของ spec** — ดูข้อตัดสินใจ D1
- นอกส่วนที่ย้าย ไฟล์หลักไม่ใช้ `HandoffError` / `HandoffRequest` / `HandoffStatus` / `resolve_handoff_target` และใช้ `handoff_windows` เฉพาะใน glue → ลบ `from handoff_protocol import ...` ได้, `import handoff_windows` คงไว้แบบ `# noqa: F401` (Q2)
- `handoff_protocol.py` / `handoff_windows.py` ไม่ import ไฟล์หลัก → AC-5 ทำได้
- test เดิมที่เรียก `_apply_handoff_request` ตรง (เช่น `test_w20_malformed_entries.py::TestHandoffWithHiddenTwin`) จะจับได้ถ้าชื่อใดหลุด (NameError) — แต่ design ต้องกันไว้ก่อน

### ไฟล์
| ไฟล์ | การเปลี่ยน |
|---|---|
| `handoff_gui.py` (ใหม่) | `class HandoffGlueMixin` บรรจุ banner + constant 10 + method 15 ตามลำดับเดิม; import เอง: `import tkinter as tk`, `from typing import Optional`, `import handoff_windows`, `from handoff_protocol import HandoffError, HandoffRequest, HandoffStatus, resolve_handoff_target`. ห้าม import `database_connect_gui` (ทุกรูปแบบ) และห้าม `from handoff_windows import ...` |
| `database_connect_gui.py` | ลบส่วนที่ย้าย; `from handoff_gui import HandoffGlueMixin`; ลบ `from handoff_protocol import ...`; คง `import handoff_windows  # noqa: F401` + comment ว่าคงไว้เพื่อ test ที่ patch `app.handoff_windows`; `class DatabaseConnectorGUI(HandoffGlueMixin):`; เพิ่ม hook (ดูล่าง) ไว้ท้ายคลาสตรงตำแหน่งเดิมของ banner. คง comment `# handoff: see native_dialog_open()` ใน `__init__`, `on_closing`, `load_profile_data`, `main()` ไม่แตะ |
| `tests/test_handoff_constants_char.py` (ใหม่, T1) | characterization AC-2 — ห้ามแก้หลังเขียน |
| `tests/test_handoff_gui_split.py` (ใหม่, T3) | AC-1, AC-3, AC-4, AC-5, AC-6 |

### Hook ที่คลาสหลักต้องมี (mixin ไม่ประกาศ ไม่มี default)
```python
class DatabaseConnectorGUI(HandoffGlueMixin):
    def _native_dialog_open(self) -> bool:
        """Handoff busy check: the dialog guard counts in this module's globals."""
        return native_dialog_open()

    # D1 (รออนุมัติ) — ทางที่แนะนำ:
    def _handoff_usable_groups(self, groups: list, profile: str) -> list:
        """Handoff resolve: the same usable-group filter the Script Groups window uses."""
        return _usable_profile_groups(groups, profile)
```
ใน mixin เปลี่ยนเฉพาะ:
- `_handoff_ui_blocked`: `native_dialog_open()` → `self._native_dialog_open()` (ตาม spec)
- `_apply_handoff_request`: `_usable_profile_groups(groups, request.profile_name)` → `self._handoff_usable_groups(groups, request.profile_name)` (ถ้า D1 อนุมัติ)

hook ใน mixin ห้ามมี stub/fallback: default ของ `_native_dialog_open` ที่คืน `False` ปิด busy check แบบเงียบ; default ของ `_handoff_usable_groups` ที่คืน `groups` ทั้งหมดทำให้ group ที่หน้าต่างซ่อนกลับมาทำให้ชื่อ ambiguous. ไม่มี hook → `AttributeError` ใน apply → log `Handoff apply failed` + `busy` (fail closed).

### D1 — ช่องว่างใน spec (ต้องให้ผู้ใช้ตัดสิน ก่อน T2)
`_apply_handoff_request` เรียก `_usable_profile_groups` (function ระดับโมดูลของไฟล์หลัก, เพิ่มใน W20) ซึ่ง spec ไม่ได้ระบุ. ทางเลือก:
1. **(แนะนำ)** hook ที่สอง `_handoff_usable_groups` ตามข้างบน — แบบเดียวกับ `_native_dialog_open`. ขัด AC-9 ตามตัวอักษร (AC-9 ให้ต่างได้เฉพาะจุด `native_dialog_open` และ "method hook" หนึ่งตัว) → ต้องขยาย AC-9 ให้รวมจุดนี้
2. ย้าย `_belongs_to_profile` / `_is_usable_group` / `_usable_profile_groups` ไปโมดูลอื่น — **ใช้ไม่ได้**: `test_r18_profile_predicate_quote.py` ตรวจ `_belongs_to_profile.__module__ == app.__name__` และ `mock.patch("database_connect_gui._belongs_to_profile")` ต้องมีผลกับผู้เรียกในไฟล์หลัก → ต้องแก้ test เดิม (AC-8)
3. import จาก `database_connect_gui` ใน mixin — ห้ามตาม AC-3
4. ไฟล์หลักเขียนชื่อใส่ globals ของ `handoff_gui` ตอน import (monkeypatch) — ไม่แนะนำ: ซ่อน dependency, สำเนาโมดูลที่สอง (`__main__`) เขียนทับกันได้

### ความเสี่ยง / ผลกระทบ
- ชื่อระดับโมดูลหลุด → NameError ตอน apply แต่ถูกกลืนเป็น `busy` + log (ACK ยังส่ง) — กันด้วย AST check ใน T2 และ test handoff เดิม (AC-7)
- `patch.object(app, "<ชื่อ>")` ไม่มีผลกับโค้ดใน `handoff_gui` อีกต่อไป (เช่น `app.tk`); ปัจจุบันไม่พบ test ที่พึ่งพาแบบนี้ (spec ตาราง). test ใหม่ในอนาคตต้อง patch ที่ `handoff_gui`
- `patch.object(app, "tk", ...)` ใน 5 ไฟล์ (`test_profile_password.py`, `test_r15_*`, `test_r2_reset_*`): `_handoff_log` จะใช้ `tk` จริงแทน `app.tk` ที่ถูก patch. ตรวจแล้ว: ทางเดียวที่ไฟล์หลักเรียก `_handoff_log` นอก glue คือ `load_profile_data` เมื่อ `_handoff_switching is True` ซึ่ง test เหล่านั้นไม่ได้ตั้ง → คาดว่าไม่กระทบ. ถ้า test ใดล้มเพราะเรื่องนี้ให้หยุดและรายงาน (AC-8) ห้ามแก้ test และห้าม re-export `tk` เพื่อแก้
- `inspect.getsource(GUI)` จะไม่เห็นโค้ด glue — test ที่มีอยู่ไม่ตรวจข้อความ glue
- Exe: `handoff_gui` ถูก import แบบ top-level จึงควรถูก PyInstaller รวมเอง — หัวหน้าตรวจด้วยการ build + เปิด exe + ส่ง handoff หนึ่งครั้งหลัง test ผ่าน (Q5) ไม่ใช่ task ของ developer
- `manual/capture_screens.py` copy เฉพาะไฟล์หลัก — ข้อจำกัดเดิมเหมือน `handoff_*` (นอกขอบเขต)

## Connection string (`get_connection_string` / `_render_db_url`)

- สร้างด้วย `sqlalchemy.engine.URL.create` (user/password/host/database ถูก percent-encode).
- **Port ว่าง:** ไม่ใส่ port ใน URL (driver ใช้ default) — เดิมได้ `host:` ซึ่งพัง. Port ไม่ใช่ตัวเลข → `ValueError("Port must be a number")` ก่อนสร้าง engine (ทุก caller อยู่ใน try).
- **Password `None`:** ผ่านโดยไม่ error (URL ไม่มี password) — เดิม `quote_plus(None)` ล้ม. ช่อง PASSWORD ในฟอร์มไม่มีค่าเริ่มต้น (ว่าง); `connect_database` ยังบังคับให้กรอกครบก่อน connect.
- **Host ที่มี `:port` ปน:** Oracle/PostgreSQL/MySQL ใช้ `_host_without_port`: ตัดเฉพาะเมื่อ host มี `:` เพียงตัวเดียว (PostgreSQL/MySQL ต้องมีค่าในช่อง Port ด้วย; Oracle ตัดเสมอ). IPv6 เช่น `::1` ไม่ถูกตัด; `[ipv6]` / `[ipv6]:port` ถอดวงเล็บและ port ออกทุก db type ที่ใช้ helper นี้ ไม่ว่าช่อง Port จะมีค่าหรือไม่ (`URL.create` ใส่วงเล็บให้เอง). Port ช่องแยกมีค่าเหนือกว่า port ใน host เสมอ.

## ข้อมูลผิดรูปจากไฟล์ JSON

- Script Group ที่ใช้ได้ (`_is_usable_group`): dict, `name` เป็น str, `scripts` (ถ้ามี) เป็น list ของ dict. ที่เหลือไม่แสดง/ไม่รัน/ไม่นับตอนชนชื่อ แต่ `save_script_groups` เขียนกลับตามเดิม (`_group_for_disk`).

## Live contract — Planning Progress handoff

ใช้ร่วมกับฝั่ง Planning Progress; แก้ข้อใดต้องแก้ทั้งสองฝั่ง. โค้ด: `handoff_protocol.py` (validate/resolve/ACK, pure), `handoff_windows.py` (named pipe server + reference client), `handoff_gui.py` (`HandoffGlueMixin`: poll/apply/ACK log บน main thread; คลาสหลักต้องมี hook `_native_dialog_open` และ `_handoff_usable_groups` (ถ้าผู้ใช้อนุมัติ D1 ตัวเลือก 1) — mixin ไม่มี default).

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
