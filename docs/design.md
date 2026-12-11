# Design — database_connect_gui

> งานที่เสร็จแล้ว (Round 1–21) ถูกลบออกจากไฟล์นี้เพื่อลด token ตามคำสั่งผู้ใช้ — ดูย้อนหลังได้จาก git history (Round 1–15: `git show ef6d896:docs/<file>`, Round 16: `git show 1373c92:docs/<file>`, Round 17: `git show b790c74:docs/<file>`, Round 18: `git show 356eab5:docs/<file>`, Round 19: `git show ce76624:docs/<file>`, Round 20–21: `git show 5604d6e:docs/<file>`)

(ยังไม่มี Round ที่กำลังทำ)

## Live contract — Planning Progress handoff

ใช้ร่วมกับฝั่ง Planning Progress; แก้ข้อใดต้องแก้ทั้งสองฝั่ง. โค้ด: `handoff_protocol.py` (validate/resolve/ACK, pure), `handoff_windows.py` (named pipe server + reference client).

- **ชื่อ pipe:** `\\.\pipe\OFSAA_DatabaseConnector_Handoff_v1_<user SID>_<session id>` (`handoff_windows.pipe_name`).
- **Pipe:** `PIPE_TYPE_MESSAGE | PIPE_READMODE_MESSAGE`, `FILE_FLAG_FIRST_PIPE_INSTANCE`, `PIPE_REJECT_REMOTE_CLIENTS`, `nMaxInstances=1`; protected DACL `O:<SID>D:P(D;;GA;;;NU)(A;;GA;;;<SID>)`. ชื่อถูกจอง → Connector ปิด handoff (fail closed) แต่แอปทำงานต่อ.
- **Client ก่อนส่ง:** owner SID ของ pipe (`GetSecurityInfo`) = SID ตัวเอง และ `GetNamedPipeServerSessionId` = session ตัวเอง; ไม่ตรง → ไม่ส่ง. `ERROR_PIPE_BUSY` (231) → `WaitNamedPipeW` แล้วลองใหม่; `ERROR_FILE_NOT_FOUND` (2) → ไม่มี Connector ทำงาน (Planning Progress เปิด launcher จาก `connector_path` ใน `config.toml` ของตัวเอง ไม่มี/ไม่พบ → บอกผู้ใช้เปิดเอง).
- **หนึ่ง connection = หนึ่ง request + หนึ่ง ACK** (message ละหนึ่ง) แล้วปิด.
- **Request:** JSON UTF-8 ≤ 64 KiB, field ครบ 5 ตัวพอดี: `version` = `1`, `request_id` (`[A-Za-z0-9_-]{1,64}`), `profile_name`/`group_name`/`script_name` (str 1–256 ตัว, ไม่ว่าง/ไม่ใช่ whitespace ล้วน, ไม่มี control char, เทียบ exact ไม่ strip). field อื่น, key ซ้ำ, NaN → `invalid`. ไม่มี SQL/credentials/connection details/flag สั่งรัน.
- **ACK:** `{"request_id": <id|null>, "status": <s>}` โดย `s` ∈ `ok` / `not_found` / `ambiguous` / `profile_mismatch` / `invalid` / `busy`. `request_id: null` เมื่ออ่าน id ที่ถูกรูปแบบไม่ได้ (JSON เสีย, id ผิด, > 64 KiB) ⇒ ไม่มีการ apply เสมอ. ไม่มีผล execution ใน ACK.
- **เวลา:** server ตอบภายใน 2 วินาที (`ACK_TIMEOUT_SECONDS`); main thread เริ่ม apply ได้เมื่อเหลือ ≥ 0.25 วินาที มิฉะนั้น `busy` โดยไม่เปลี่ยนอะไร; เมื่อเริ่ม apply แล้ว รอผลจริงได้ถึง 3.5 วินาที (2 + `APPLY_GRACE_SECONDS` 1.5); ยังไม่เสร็จ → **ไม่ส่ง ACK** แล้วปิด — client ถือว่าผลไม่ทราบ (ไม่ใช่ `busy`). Client ACK timeout 5 วินาที.
- **`busy`** = ไม่มีอะไรถูก apply: Connector `_is_busy()` (มีงานรัน), มี modal grab/native dialog, `self.root` ถูกสลับเป็น dialog, queue เต็ม, หมดเวลา หรือ handler error ที่ไม่คาด.
- **Preselect เท่านั้น:** เปิด Script Groups, เลือก Group/Script, SQL preview แสดง, focus ที่ scripts listbox (ไม่ใช่ `▶ Run Script`), ยกหน้าต่างหลักเดิม. ไม่รัน SQL ไม่ connect ไม่สลับ Profile.
- **D3:** `profile_name` ≠ Profile ปัจจุบันของ Connector → `profile_mismatch` + ข้อความใน Execution Logs; ผู้ใช้สลับ Profile และกด Connect เอง.
- **D4:** identity = Profile + Group + Script name (exact); ไม่พบ → `not_found`, ชื่อซ้ำ → `ambiguous`; ไม่เดา, ไม่มี stable ID — rename ต้องแก้ mapping ฝั่ง Planning Progress.
- **Log:** เฉพาะ request_id + status; ไม่มีชื่อ Profile/Group/Script, SQL หรือ payload.
