# Design — database_connect_gui

> งานที่เสร็จแล้ว (Round 1–19) ถูกลบออกจากไฟล์นี้เพื่อลด token ตามคำสั่งผู้ใช้ — ดูย้อนหลังได้จาก git history (Round 1–15: `git show ef6d896:docs/<file>`, Round 16: `git show 1373c92:docs/<file>`, Round 17: `git show b790c74:docs/<file>`, Round 18: `git show 356eab5:docs/<file>`, Round 19: `git show ce76624:docs/<file>`)

Round ที่กำลังทำ: Round 20 + Round 21 (design draft รอ design review และ approval แยกก่อน implementation)

> **สถานะการอนุมัติ (2026-12-09):** ผู้ใช้อนุมัติ *behaviour* ของ Round 20 และ Round 21 แล้ว แต่ยังไม่อนุมัติ design/implementation. ข้อเสนอสำหรับคำถาม Round 21 ข้อ 4: **ต้องขอ approval แยก** หลัง design review นี้ และหลังปิด decisions ใน T1 ก่อนเริ่ม T2–T8. เส้นทางรัน Script เดียวในเอกสารนี้เป็น *ข้อเสนอ* ที่ยังต้องพิสูจน์ตาม AC-21 ไม่ใช่สิ่งที่โค้ดรองรับอยู่แล้ว.

**Decisions ที่ต้องปิดใน T1 — อัปเดตตามคำตอบผู้ใช้ 2026-12-09.** คำตอบเหล่านี้เป็น behaviour decision เท่านั้น; implementation ยังต้องขออนุมัติแยก.

| ID | เรื่อง | สถานะ |
|---|---|---|
| D1 | เส้นทางรัน Script เดียว | **อนุมัติ** — ใช้ `run_job(job)` ที่มีอยู่กับ job เดียว; ไม่ใช้ `run_selected_job` |
| D2 | การ log SQL/connection header vs AC-19 | **อนุมัติ option (a)** — เพิ่ม `log_sql=False` เฉพาะเส้นทาง Run Script; logging ส่วนอื่นของแอปไม่เปลี่ยน; header `user@host:port/database` ยอมรับว่าไม่ใช่ secret |
| D2-sub | เศษ SQL ใน error message ของ driver | **อนุมัติ** — เส้นทาง Run Script: log บันทึกเฉพาะชนิด exception และ error code (เช่น `ORA-00942`) ไม่บันทึกข้อความเต็ม; ข้อความเต็ม (ผ่าน `redact_secrets`) ยังแสดงให้ผู้ใช้ใน UI; มี unittest ว่า fake error ที่มี SQL ไม่ปรากฏใน log |
| D3 | handoff ระบุ Profile ต่างจาก Profile ปัจจุบันของ Connector | **อนุมัติ** — ปฏิเสธและแสดงข้อความ; ไม่เปลี่ยน selection ไม่สลับ Profile; ผู้ใช้สลับ Profile และกด Connect เอง |
| D4 | identity แบบ composite names (rename/ชื่อ Script ซ้ำ) | เปิด |
| D5 | same-user trust boundary + การกัน pipe squatting | เปิด |
| D6 | launcher absolute path ของ Planning Progress | เปิด |
| D7 | ACK `queued` เพียงพอหรือต้องส่งผลสุดท้ายกลับ | เปิด |
| D8 | ชื่อ/ตำแหน่ง/สีปุ่ม Run Script และ label ใน log | **อนุมัติ** — label `▶ Run Script` อยู่ **ซ้าย** ของ `▶ Run Group` ใน bottom toolbar ของ Script Groups, style/สีเดียวกับ Run Group, ไม่เป็น default button, ไม่รับ focus หลัง preselect; ข้อความใน log ใช้ "Run Script" แทน "Run Job" |

## Round 20 — Planning Progress handoff: เปิด Connector และ preselect Script

### สถานะและขอบเขต

นี่เป็น design proposal หลังอนุมัติ spec เท่านั้น ยังไม่อนุมัติ implementation. Task implementation ด้านล่างถูก block จนกว่าจะยืนยัน product decisions และ security boundary ตาม T1. ขอบเขตจำกัดที่เปิด/ยกหน้าต่าง, resolve และ preselect UI; ห้ามรัน Script/Query, เชื่อมต่อฐานข้อมูล หรือส่ง SQL, credentials และ connection details. (Round 21 เพิ่ม action รัน Script เดียวที่ผู้ใช้กดเอง แยกจาก handoff — ดูหัวข้อ Round 21)

### แนวทาง

- ใช้ Windows named pipe แบบ local-only เป็น IPC; ไม่ใช้ UI automation, command-line payload, temp-file polling, loopback TCP หรือ public CLI/API. Planning Progress ส่ง request ผ่าน pipe แยกจากการ launch ตัวโปรแกรม.
- กำหนด pipe namespace จาก product namespace และ hash ของ `APP_DIR` ที่มีอยู่ใน `database_connect_gui.py` เพื่อแยก installation; ใช้ explicit DACL ที่ให้สิทธิ์เฉพาะ Windows SID ของผู้ใช้ที่เปิด Connector และเปิด `PIPE_REJECT_REMOTE_CLIENTS`. ไม่ถือว่า pipe ยืนยันตัวตนของแอป Planning Progress: process ใดใน account เดียวกันยังอาจส่ง request ได้ ซึ่งต้องได้รับ security-owner acceptance. ไม่เพิ่ม shared secret ที่ต้องเก็บ/แจกจ่าย.
    - **เพิ่มจากการตรวจโค้ด (Round 21 review):** single-instance mutex ปัจจุบันเป็น `Local\\OFSAA_DatabaseConnector_SingleInstance` (`_SINGLE_INSTANCE_MUTEX_NAME`, L14744) ซึ่งแยกตาม logon session แต่ชื่อ named pipe เป็น namespace ระดับเครื่อง. จึงเสนอให้ชื่อ pipe รวม user SID (และ session id) ด้วย, server สร้าง pipe ด้วย `FILE_FLAG_FIRST_PIPE_INSTANCE` เพื่อกัน pipe squatting และ client ตรวจว่า server process (`GetNamedPipeServerProcessId`) เป็น SID เดียวกันก่อนส่ง. ข้อนี้ต้องพิสูจน์ใน T1 พร้อม DACL.
- คงกลไก single-instance ปัจจุบันเป็น authority: instance ที่ได้ ownership เท่านั้นเริ่ม pipe listener; legacy launch ที่ไม่มี handoff ทำงานเหมือนเดิม. Planning Progress ลองต่อ pipe ก่อน; ถ้าไม่มี listener จึงเปิด launcher ที่กำหนดไว้และ retry แบบ bounded. เมื่อ startup แข่งกัน instance รองต้องผ่านกลไกเดิมที่ raise หน้าต่างหลักเดิม ส่วน request จะรอ listener ของ instance หลัก ไม่สร้าง Tk root ซ้ำ.
    - **หลักฐานจากโค้ด (แทนข้อความเดิมที่ว่ายังไม่ทราบชื่อฟังก์ชัน):** `main()` (L14786) เรียก `_acquire_single_instance()` (L14751, `CreateMutexW` + `ERROR_ALREADY_EXISTS`) ถ้าไม่ได้ ownership จะเรียก `_focus_existing_window()` (L14773, `FindWindowW("TkTopLevel", "Database Connector")` + `SetForegroundWindow`) แล้ว return ก่อนสร้าง `tk.Tk()`. จุดเริ่ม listener ที่เสนอคือหลัง `DatabaseConnectorGUI(root)` ใน `main()` และก่อน `root.mainloop()`; instance รองไม่ต้องแก้ (raise ผ่านกลไกเดิม). Packaged launcher/absolute path ยังต้องยืนยันใน T1.
- Pipe รับ bounded, versioned JSON request ที่มีเพียง `request_id`, `profile_name`, `group_name`, `script_name`; ปฏิเสธ field ที่ไม่รู้จัก, ค่าขาด/ผิดชนิด/ว่าง, payload เกิน limit และ request version ที่ไม่รองรับ. เริ่มต้นเสนอ payload limit 64 KiB, pipe connect timeout 2 วินาที และ startup retry deadline 10 วินาที (ค่าปรับได้ใน T1). ACK ระบุ `queued` หรือ error code ที่ไม่เปิดเผย payload; การใช้ final status ใน Planning Progress ยังเป็น product decision.
    - **Round 21:** schema **ไม่มี** field สั่งรัน (`run`, `auto_run`, `execute`, `action` ฯลฯ) และไม่มี field SQL (`sql`, `query`); field เหล่านี้ถูกปฏิเสธด้วยกฎ allowlist เดียวกับ field ที่ไม่รู้จัก และต้องมี unittest ยืนยัน (AC-13, AC-20). ไม่มีค่าใน request ที่ทำให้ handoff path ไปถึง execution ได้.
- ไม่มี stable IDs ใน schema ที่ตรวจพบ: `script_groups` ใช้ Group `profile`/`name` และ Script `name`/`query`; group name ตรวจซ้ำใน UI (`name_taken()` L5287 เทียบแบบ case-insensitive ภายใน Profile) แต่ Script name ไม่ได้บังคับ unique. จึงเสนอ composite identity `(profile_name, group_name, script_name)` โดยเทียบ string แบบ exact และไม่เพิ่ม schema migration. Resolver ต้องได้ Profile, Group และ Script อย่างละหนึ่งเป้าหมายเท่านั้น; ไม่พบหรือพบซ้ำให้ error โดยไม่เลือก/เปลี่ยน Profile หรือ selection. Rename ทำให้ identity เปลี่ยนได้; ต้องให้เจ้าของ Planning Progress ยืนยันการ mapping และยอมรับข้อจำกัดนี้.
- *(ข้อความเดิม — ถูกแทนด้วย D3 ด้านล่างในส่วนการสลับ Profile)* หลัง resolve ได้หนึ่งเป้าหมาย ให้เปลี่ยน Profile UI เฉพาะเมื่อ request ระบุ Profile ที่ตรงกันอย่างชัดเจน แล้ว preselect Group/Script ในหน้าต่าง Script Groups (มีอยู่แล้วเป็น `Toplevel`) และยกหน้าต่างหลัก/หน้าต่างกลุ่มขึ้น. การเปลี่ยน Profile ปัจจุบัน reset connection ตาม README; จะไม่ Connect ใหม่. ต้องยืนยันว่าผลข้างเคียงนี้ยอมรับได้. กรณี malformed, missing, ambiguous, profile mismatch หรือ request ไม่ผ่าน validation ต้องคง Profile และ selection เดิม พร้อมแจ้งใน Connector UI.
    - **หลักฐานจากโค้ด:** `show_script_groups_dialog()` (L5101) แสดงเฉพาะ Group ของ `self.profile_combo.get()` (`refresh_groups()` L5222–5228) และ `_on_focus` (L5536) refresh เมื่อ Profile หลักเปลี่ยน. ดังนั้นถ้า request ระบุ Profile อื่น จะ preselect ไม่ได้ถ้าไม่เปลี่ยน Profile. การเปลี่ยน Profile ผ่าน `on_profile_selected()` (L11479) ถูก block ขณะ busy และ `load_profile_data()` → `_reset_profile_session_state()` → `_reset_profile_connection_state()` (L11492–11534) ตั้ง `self.engine = None` (ตัด connection).
    - **D3 อนุมัติ (2026-12-09) — แทนแนวทางสลับ Profile เดิม:** ถ้า `profile_name` ใน request ≠ `self.profile_combo.get()` ให้ปฏิเสธ (error code `profile_mismatch`) และแสดงข้อความใน Connector UI ให้ผู้ใช้สลับ Profile และกด Connect เอง; **ไม่** เรียก `on_profile_selected()`/`load_profile_data()`, ไม่เปลี่ยน Profile, connection หรือ selection. Handoff จึงไม่ทำให้ connection หลุด และ resolver ค้นเฉพาะใน Profile ปัจจุบัน. ผลข้างเคียงเรื่อง reset connection ในข้อความเดิมจึงไม่เกิดอีก.
- Listener ทำงานนอก Tk main thread: อ่าน/ตรวจขนาดและ schema แล้ว enqueue request เท่านั้น; ห้ามเรียก Tk จาก worker. Main thread poll queue ผ่าน `root.after` ที่ลงทะเบียนจาก main thread และทำ resolution/raise/select ทั้งหมดเอง (ใช้ `_poll_root()` L8567 แบบเดียวกับ `_refresh_stop_buttons` เพื่อให้ poll ไม่หลุดเมื่อ `self.root` ถูกสลับชั่วคราว). ขณะ `_is_busy()` (L8322) เป็นจริง ให้พัก request ใน bounded queue และ apply ตามลำดับเมื่อ UI ว่าง; queue เต็มให้ตอบ `busy`, request ที่หมดอายุ/ยกเลิกต้องไม่ถูก apply. Queue capacity/expiry ให้กำหนดเป็น constants และยืนยันใน T1. ACK ว่า queued ไม่เท่ากับ target resolved; UI แสดงผลสุดท้าย. หากต้องรายงาน applied/not-found/ambiguous กลับ Planning Progress ต้องตัดสินใจ protocol/UX เพิ่มเติม.
    - การพัก request ขณะ busy ยังเป็นการรองรับ AC-16: handoff ใหม่จะไม่เปลี่ยน selection/Profile ระหว่างที่ Run Script กำลังทำงาน.
- เมื่อ syntax/schema ไม่ผ่าน ให้ worker ส่งเพียง sanitized error code เข้า UI notification queue และ ACK เป็น error; main thread แสดงข้อความทั่วไปโดยไม่เปลี่ยน Profile/selection และไม่แสดง/log payload. การถูก OS ปฏิเสธก่อนเข้า pipe (เช่น SID อื่น) ไม่ทำให้เกิด UI callback.
- Handoff ใช้ callback เลือก/preview เท่านั้น. ห้ามเรียก `run_group()`/`run_selected_job()`, `run_job()`, action ใหม่ `run_group_script()` (Round 21), `execute_query()` หรือ connection APIs; preselection ห้ามเปลี่ยน SQL editor ไปเป็นคำสั่งรัน และห้ามตั้งปุ่ม Run Script เป็น default button/ผูก `<Return>` หรือ focus ไปที่ปุ่ม (focus ไปที่ scripts listbox; double-click ของ listbox ยังเป็น `edit_script` ตามเดิม L5533). Log เฉพาะ request ID แบบสุ่ม, outcome/error code และเวลา; ไม่บันทึก request fields, SQL, credentials, connection details หรือ payload ดิบ.

**การ Run หลัง preselect (เดิมเป็น blocker — Round 21 ตอบ behaviour แล้ว):** ผู้ใช้ยืนยันว่าหลัง handoff ผู้ใช้ตรวจ SQL preview แล้วกด action แยกสำหรับรัน *เฉพาะ Script ที่เลือก* และห้ามใช้ Run Group เป็นเส้นทางนี้. การออกแบบ action อยู่ในหัวข้อ Round 21 ด้านล่าง; Round 20 handoff ยังคงไม่มีสิทธิ์เริ่ม execution ไม่ว่ากรณีใด.

### Modules และ interfaces

- `handoff_protocol.py` (ไฟล์ใหม่): pure validation/serialization/resolution ที่ทดสอบได้โดยไม่ใช้ Tk หรือ DB.
    - `parse_handoff_request(payload: bytes) -> HandoffRequest`: ตรวจ version, schema, size และ field allowlist (ปฏิเสธ field สั่งรัน/SQL ตาม Round 21).
    - `resolve_script_target(groups: Sequence[Mapping[str, object]], profile_name: str, group_name: str, script_name: str) -> ResolvedScriptTarget`: คืน target เมื่อ match เดียว; raise typed validation/not-found/ambiguous errors เมื่อไม่ตรง.
    - `HandoffRequest` มี `request_id`, `profile_name`, `group_name`, `script_name`; ไม่มี SQL, ข้อมูลเชื่อมต่อ หรือ flag สั่งรัน.
    - `ResolvedScriptTarget` (frozen dataclass): `profile_name: str`, `group_name: str`, `script_index: int` — index ภายใน `group["scripts"]` ณ เวลาที่ resolve บน main thread.
- `handoff_windows.py` (ไฟล์ใหม่): Windows named-pipe client/server, explicit user-SID DACL, remote-client rejection, first-instance flag, server-SID check ฝั่ง client, framing, bounded timeouts และ ACK. ไม่มี Tk imports; transport errors ต้องถูกแปลงเป็น sanitized error codes. Client function ในไฟล์นี้ใช้สำหรับ test/reference; การเรียกจริงฝั่ง Planning Progress เป็นงานใน repo ของ Planning Progress (นอก task list นี้).
- `database_connect_gui.py` (ไฟล์เดิม): เชื่อม listener ใน `main()` หลัง `_acquire_single_instance()` สำเร็จ, สร้าง main-thread request queue/poller, ยกหน้าต่าง และเพิ่มทางเลือก preselect ใน `show_script_groups_dialog()`. Resolver ใช้ `self.script_groups`; UI integration expose callback สำหรับเลือก Group/Script ในหน้าต่างที่เปิดอยู่ (ต่อยอดจาก pattern `self._script_groups_refresh` L5546 ซึ่งรับ `select_name` อยู่แล้ว โดยเพิ่ม script index). ห้ามเรียก execution functions ใน handoff path. ปิด listener เมื่อ root ปิด (`on_closing`).
- `tests/test_handoff_protocol.py` และ `tests/test_handoff_dispatch.py` (ไฟล์ใหม่): `unittest` กับข้อมูลจำลองและ fake transport/root/widgets; ไม่ใช้ live DB หรือ credentials. Windows API ACL behavior มี unit tests ผ่าน fake WinAPI และ Windows-only integration test แยกเมื่อ environment รองรับ.

### Tests และ acceptance coverage

- Validation/resolution tests ครอบคลุม schema ผิด, missing profile/group/script, duplicate Group/Script, exact Profile matching, ไม่เดา target, ไม่มีการเปลี่ยน state เมื่อ reject และปฏิเสธ field `run`/`sql`/`query`/credential-like (AC-4–7, AC-9, AC-20).
- Dispatch tests ใช้ fake single-instance gate/pipe/root ตรวจ startup race, second launch ยกหน้าต่างเดิม, request เข้า instance หลัก, busy queue, timeout/full queue, UI mutation เฉพาะ main thread, backward-compatible launch ที่ไม่มี request และ log ที่ไม่มี payload (AC-1, AC-2, AC-8–10).
- ยืนยันด้วย spies ว่า handoff ไม่เรียก `run_group()`, `run_selected_job()`, `run_job()`, `run_group_script()`, `execute_query()`, `_start_stoppable_run()` หรือ database connector; ใช้ fake UI และ fake profile/group/script data เท่านั้น (AC-1–3, AC-11, AC-13).

### ความเสี่ยงและ decisions ที่ต้องยืนยัน

- **Profile mapping:** เสนอ `profile_name` เท่ากับชื่อ Profile ใน Connector แบบ exact. D3 ปิดแล้ว (ปฏิเสธเมื่อ Profile ไม่ตรง ไม่สลับ Profile); การที่ Planning Progress ใช้ชื่อ Profile แบบ exact ยังผูกกับ D4.
- **Identity:** composite names รองรับ schema ปัจจุบัน แต่เปราะเมื่อ rename และ Script name ซ้ำ; เจ้าของต้องยืนยันว่ารับได้ก่อน implementation. หากต้องการ identity คงที่ ต้องเปิดงาน schema migration/compatibility แยก ไม่รวมไว้ใน design นี้.
- **Security boundary:** pipe ACL จำกัด Windows account ไม่ได้ยืนยัน process ว่ามาจาก Planning Progress; security owner ต้องยอมรับ same-user trust boundary หรือระบุ authentication เพิ่ม. ผลกระทบสูงสุดของ request ปลอมใน account เดียวกันถูกจำกัดที่ "เปลี่ยน selection ภายใน Profile ปัจจุบัน" (D3: ไม่สลับ Profile) เพราะ handoff ไม่มีทางไปถึง execution (Round 21). Pipe squatting ข้าม session ต้องปิดด้วย SID-in-name + first-instance + server-SID check.
- **Launcher:** ต้องระบุ absolute launcher path/installation channel ที่ Planning Progress ใช้; ห้ามค้นหา executable หรือเลือก path โดยเดา.
- **Response contract:** ยืนยันว่า `queued` ACK เพียงพอหรือ Planning Progress ต้องได้รับผล resolution สุดท้าย.
- **Startup integration:** จุดเชื่อมใน `main()` ระบุได้แล้ว (ด้านบน) แต่ต้องพิสูจน์ pipe ACL/remote rejection/squatting บน Windows ก่อนลงมือเชื่อม.
- **Run interaction:** ตอบแล้วโดย Round 21 (action รัน Script เดียว แยกจาก Run Group).

## Round 21 — รัน Script เดียวหลัง handoff (ผู้ใช้กดเอง)

### สถานะและขอบเขต (Round 21)

Behaviour อนุมัติแล้ว (2026-12-09); design/implementation ยังไม่อนุมัติ. หัวข้อนี้ (1) สรุปหลักฐานจากโค้ดว่าเส้นทางปัจจุบันทำอะไรได้/ไม่ได้ (2) เสนอเส้นทางรัน Script เดียว ซึ่ง **ยังไม่ถือว่ารองรับ** จนกว่า T6 จะพิสูจน์ด้วย unittest ตาม AC-21 (3) ระบุ decisions ที่ต้องปิดก่อนเริ่มงาน.

### หลักฐานจากโค้ดปัจจุบัน (`database_connect_gui.py`)

- **Script Groups window:** `show_script_groups_dialog()` L5101–5555. เลือก Script → `on_script_select()` L5280 แสดง `script["query"]` ใน `preview` (read-only `ScrolledText`, L5198–5203) เท่านั้น ไม่มี run. Run bar ด้านล่างมี `▶ Run Group` (L5516), `⇩ Export Group to Excel` (L5517), `⏹ Stop` (L5525–5527) และ checkbox result windows. **ไม่มี action รัน Script เดียว** — ยืนยันข้อสังเกตใน spec.
- **Run Group:** `group_jobs(group)` L5467 คืน `[dict(script, profile=state["profile"]) for script in group["scripts"]]` (ทุก Script ในกลุ่ม); `run_group()` L5471 ตรวจ `self.engine` แล้วเรียก `self.run_selected_job(jobs_override=group_jobs(group))` L5479.
- **`run_selected_job(jobs_override=None)`** L10289: `_block_if_busy("Run all")` → `_capture_run_target()` → `_block_if_profile_mismatch("Run all")` → ตรวจว่ามี job/`self.engine` → `_prepare_run_sql()` → `_confirm_data_change()` → `_start_stoppable_run()` → `_batch_running = True` → worker thread `run_all_jobs()` วนทุก job และตรวจ `_stop_event` ระหว่าง job. **ไม่ตรวจว่า `job["profile"]` ตรงกับ Profile ที่เลือก** (ตรวจเฉพาะ selected vs connected).
- **`run_job(job)`** L10159 (ปุ่ม ▶ ของ Saved Job card) — pipeline สำหรับ *หนึ่ง job* ที่มีอยู่แล้ว: `_block_if_busy("Run Job")` L10162 → ตรวจ `job["profile"] == profile_combo` L10164–10173 (ปฏิเสธพร้อมข้อความ ไม่สลับ Profile) → `_block_if_profile_mismatch("Run Job")` L10175 → `self.engine` L10178 → SQL ว่าง L10184 → `_prepare_run_sql([job])` L10190 → `_confirm_data_change([...], target)` L10195 → เพิ่ม `id(job)` ใน `_running_job_ids` (busy) → `_start_stoppable_run()` → worker รัน SQL *หนึ่งคำสั่ง* ด้วย `target.engine` → `finish()` คืนปุ่มและล้าง busy ทั้งกรณี success/error (L10230–10261).
- **Busy state:** `_is_busy()` L8322 (`_is_query_running()` + `_running_job_ids` + Tables loading); `_refresh_stop_buttons()` L8573 poll ทุก 300 ms → `_apply_run_lock()` L8623 ล็อก connect/profile/run buttons และปุ่มที่ลงทะเบียนผ่าน `_register_run_lock_button()` L8602 (Run Group/Export ลงทะเบียนที่ L5523–5524).
- **Non-SELECT confirmation:** `_confirm_data_change(jobs, target)` L8679 ใช้ `assess_sql()`; ถ้าไม่ใช่ `SqlRisk.READ_ONLY` แสดง `ui_dialog` "Confirm Data Change" พร้อม Profile/Database จาก `RunTarget.info`; ยกเลิก → คืน `False` → caller return ก่อนเริ่ม run.
- **Cancel/Stop:** `stop_running_queries()` L8533 ตั้ง `_stop_event` และเรียก `dbapi_connection.cancel()` เฉพาะ driver ที่มี (python-oracledb); driver อื่นแจ้งว่าคำสั่งปัจจุบันจะรันจนจบ (L8552–8558).
- **Logging ปัจจุบัน (สำคัญต่อ AC-19):** `_install_run_log_hook()` L8441 คัดลอกทุกข้อความที่ insert ลง Execution Logs ไปที่ `logs/run_YYYY-MM-DD.log`; `_log_run_context()` L8511 เขียน header `profile=… db_type user@host:port/database` (ไม่มี password); `update_job_status()` **เขียน SQL text ลง run log** ที่ L10553 (success) และ L10574 (error) สำหรับทุก run ที่ใช้ `run_job()`/`run_selected_job()`. Error text ถูก `redact_secrets()` เฉพาะ password; ข้อความ error จาก driver อาจมีเศษ SQL ได้.

### คำตอบคำถาม Round 21 จากหลักฐานโค้ด

1. **เส้นทาง execution ราย Script (ข้อเสนอ — ต้องพิสูจน์ตาม AC-21):** เพิ่ม action `▶ Run Script` ใน run bar ของ Script Groups ที่สร้าง job dict **หนึ่งรายการ** จาก Script ที่เลือกอยู่ แล้วส่งเข้า `run_job(job)` ที่มีอยู่ (ไม่ใช่ `run_selected_job`). เหตุผล: `run_job` รับได้เพียง job เดียวโดยโครงสร้าง (ส่ง Script อื่นไม่ได้), มีการตรวจ job-profile vs selected-profile ที่ `run_selected_job` ไม่มี, และใช้ busy/confirm/stop/finish เดิมครบ. ทางเลือกสำรอง: `run_selected_job(jobs_override=[job])` (list หนึ่งรายการ) — ไม่ใช่ `group_jobs(group)` แต่ใช้ sink เดียวกับ Run Group และไม่ตรวจ job profile จึงไม่แนะนำ. ทั้งสองทางยังไม่มี test ยืนยัน; ห้ามถือว่ารองรับจนกว่า T6 ผ่าน.
2. **การยกเลิก:** ก่อนเริ่ม — ผู้ใช้ยกเลิกได้ที่ confirm dialog (non-SELECT) และ `run_job` return ก่อนเพิ่ม busy/เริ่ม thread (L10195–10199). ระหว่างรัน — ปุ่ม `⏹ Stop` มีอยู่ใน Script Groups (L5525) และหน้าหลัก; ยกเลิก query ได้จริงเฉพาะ driver ที่มี `cancel()` (Oracle/python-oracledb); driver อื่นรันคำสั่งปัจจุบันจนจบ (สำหรับ Script เดียวหมายความว่า Stop ไม่มีผลกับ driver เหล่านี้). **ยังไม่ทราบ:** ผลของ `cancel()` ต่อ statement non-SELECT ที่ commit ไปบางส่วนในแต่ละ DB — ต้องระบุใน UI/เอกสารว่าไม่รับประกัน rollback; ไม่ทดสอบกับ DB จริงใน Round นี้.
3. **Profile/connection prerequisite และแหล่งสถานะ:** (ก) ไม่ busy — `_is_busy()`; (ข) Profile ของ job = `self.profile_combo.get()` — `run_job` L10164; (ค) Profile ที่เลือก = Profile ของ connection — `_block_if_profile_mismatch()` L8367 อ่าน `RunTarget.info.profile` จาก snapshot ตอน Connect (`self._run_target`, `_capture_run_target()` L7957); (ง) มี connection — `self.engine is not None`; (จ) SQL ไม่ว่าง, เติม `{TABLE_…}` ได้ และเป็น statement เดียว — `_prepare_run_sql()` L8160; (ฉ) non-SELECT ต้องยืนยัน — `_confirm_data_change()`. **ไม่มี** การ ping ตรวจว่า connection ยังใช้งานได้ก่อนรัน — "connected" หมายถึงมี engine object; connection เสียจะเป็น error ตอนรัน (จัดการโดย `finish("error")`). ไม่มีจุดใดสลับ Profile/connection อัตโนมัติ (สอดคล้อง AC-15).
4. **Approval แยก:** แนะนำให้ขอ approval แยกหลัง design review นี้และหลังปิด decisions D1–D8 ก่อนเริ่ม T2–T8 (ดูหมายเหตุสถานะด้านบน).

### แนวทาง Round 21 (ข้อเสนอ)

- (D8 อนุมัติ) เพิ่มปุ่ม `▶ Run Script` ใน `run_bar` **ทางซ้าย** ของ `▶ Run Group`: สร้างและ `pack(side="left")` ก่อน `run_btn` (L5516) ด้วย `_btn(run_bar, "▶  Run Script", run_script, "#27ae60", size="md", side="left", padx=(0, 8))` — style/สีเดียวกับ Run Group; ไม่ตั้งเป็น default button, ไม่ผูก `<Return>`, ไม่เรียก `focus_set()` ที่ปุ่ม. (ข้อเสนอเดิมเรื่องสีต่างจาก Run Group ถูกแทนด้วย D8)
- ปุ่มเปิดใช้เมื่อมี Script ถูกเลือก และไม่ busy: เพิ่มใน `update_buttons()` (L5269) และลงทะเบียน `_register_run_lock_button(btn, script_run_idle_state)` โดย idle state = `normal` เมื่อ `current_script_index() is not None`.
- Command ของปุ่มเรียก method ใหม่ระดับ class (ทดสอบได้ด้วย `DatabaseConnectorGUI.__new__` stub แบบเดียวกับ tests เดิม เช่น `tests/test_run_entry_block.py`, `tests/test_run_engine.py`) ส่งค่า `current_group()`, `current_script_index()`, `state["profile"]`.
- `run_group_script()` สร้าง job ใหม่จาก Script เดียวด้วย `dict(script, profile=profile)` (shallow copy ไม่แก้ `self.script_groups`) แล้วเรียก `self.run_job(job)` หนึ่งครั้ง; ไม่เรียก `group_jobs()`, `run_group()` หรือ `run_selected_job()`.
- SQL ที่รันคือ `script["query"]` เดียวกับที่ preview แสดง (หลังเติม `{TABLE_…}` โดย `_prepare_run_sql`; สำหรับ non-SELECT confirm dialog แสดง SQL ที่เติมแล้ว). หากเปิด Edit แล้วบันทึกระหว่างรัน job ที่กำลังรันไม่เปลี่ยน เพราะ `run_job` เก็บ `sql_query` ก่อนเริ่ม thread (AC-16).
- Label ใน log (D8): เพิ่ม keyword `action: str = "Run Job"` ให้ `run_job()` และใช้แทน literal "Run Job" ที่ `_block_if_busy("Run Job")` L10162, ข้อความ job-profile mismatch L10168 และ `_block_if_profile_mismatch(self, "Run Job", …)` L10175; `run_group_script()` ส่ง `action="Run Script"`. Saved Jobs ยังใช้ "Run Job" ตามเดิม.
- Error ของ driver (D2-sub): ใน worker ของ `run_job` (L10280–10285) เมื่อ `log_sql=False` ให้คำนวณ `error_log = _error_log_summary(e)` จาก exception object (ชนิด + code เท่านั้น) และส่งเข้า `finish()` คู่กับข้อความเต็มที่ redact แล้ว. ใน `update_job_status(..., status="error")` เมื่อ `log_sql=False`: เขียนข้อความเต็มลง Execution Logs ผ่าน `self._results_text_raw_insert` (insert ที่ไม่ผ่าน run-log hook L8452; fallback `results_text.insert` เมื่อไม่มี hook เช่นใน stub) และเขียน `_write_run_log(f"Error       : {error_log}\n")` แยก; popup error (`show_table_popup`) ยังแสดงข้อความเต็มตามเดิม. ข้อความสรุปใน `finish()` ("❌ … failed — see Execution Logs") ไม่มี SQL จึงใช้ได้ตามเดิม.
- การ log SQL (D2 = a อนุมัติแล้ว): เพิ่ม keyword `log_sql: bool = True` ให้ `run_job()` และส่งต่อไป `update_job_status()` เพื่อข้ามบรรทัด `SQL :` เฉพาะ action นี้; ค่า default คงพฤติกรรมเดิมของ Saved Jobs/Run Group.

### Modules และ interfaces (Round 21)

- `database_connect_gui.py` (แก้):
    - `def run_group_script(self, group: Optional[Mapping[str, Any]], script_index: Optional[int], profile: str) -> None` — ตรวจ group/index อยู่ในช่วง (ไม่ผ่าน → return เงียบ ๆ เหมือน `run_group()` L5473); สร้าง `job: Dict[str, Any] = dict(group["scripts"][script_index], profile=profile)`; เรียก `self.run_job(job, log_sql=False, action="Run Script")` (D1, D2, D8 อนุมัติ). ไม่มีค่าคืน.
    - `def _error_log_summary(exc: BaseException) -> str` (ฟังก์ชันระดับ module, pure) — คืน `"<ExceptionType> <code>"` โดย code มาจาก attribute ของ driver ถ้ามี (เช่น `exc.orig` ของ SQLAlchemy, `.code`/`.pgcode`/SQLSTATE) หรือ regex แบบ `\b[A-Z]{2,5}-\d{4,5}\b` บนข้อความ (เช่น `ORA-00942`); ไม่พบ code → `"<ExceptionType> code=-"`. ห้ามคืนส่วนอื่นของข้อความ error.
    - ใน `show_script_groups_dialog()`: closure `run_script()` เรียก `self.run_group_script(current_group(), current_script_index(), state["profile"])`; เพิ่มปุ่ม, `update_buttons()`, `_register_run_lock_button`.
    - (D2, D2-sub, D8) `run_job(self, job: Dict[str, Any], log_sql: bool = True, action: str = "Run Job") -> None` และ `update_job_status(..., log_sql: bool = True, error_log: Optional[str] = None)`; ค่า default คงพฤติกรรมเดิมทุกจุด.
    - ไม่แก้ `group_jobs()`, `run_group()`, `run_selected_job()`, `_confirm_data_change()`, `_block_if_busy()`, `_block_if_profile_mismatch()` (AC-17: ไม่ลดระดับ confirmation).
- `tests/test_r21_run_script.py` (ใหม่): `unittest` + `DatabaseConnectorGUI.__new__` stub, fake engine/`read_sql_dataframe`/`_execute_modification`, patch `threading.Thread` ให้รัน synchronous, fake `root.after` ที่เรียกทันที; ไม่มี DB/credentials จริง.
- ไม่มี data model/schema change (`script_groups.json` คงเดิม).

### Tests และ acceptance coverage (AC-21 proof)

- Spy `run_job` → ถูกเรียก 1 ครั้งด้วย job ที่ `name`/`query` ตรงกับ Script ที่เลือก และ `profile` = Profile ของหน้าต่าง; spy `run_selected_job` ไม่ถูกเรียก; Script อื่นในกลุ่ม (fixture ≥ 3 scripts) ไม่ปรากฏใน argument ใด ๆ (AC-12, AC-14, AC-21).
- ใช้ `run_job` จริงกับ fake engine: `read_sql_dataframe`/`_execute_modification` ถูกเรียกรวม 1 ครั้งด้วย SQL ของ Script ที่เลือก (AC-12, AC-21).
- Non-SELECT: `_confirm_data_change` ได้รับ list หนึ่งรายการ; คืน `False` → ไม่มี execution, `_running_job_ids` ว่าง, ไม่เรียก `_start_stoppable_run` (AC-17, AC-18).
- Busy → `_block_if_busy` บล็อกและ log; Profile ของ job ≠ selected → ปฏิเสธ; selected ≠ connected → ปฏิเสธ; `engine is None` → error; ทุกกรณีไม่มี execution และไม่เปลี่ยน `profile_combo` (AC-15, AC-16, AC-18).
- Worker error → `finish("error")` ล้าง busy และคืนปุ่ม; error text redacted (AC-18, AC-19).
- Index ผิด/ไม่มี group → no-op (AC-18).
- Log capture: run log ไม่มีบรรทัด `SQL :` ของ action นี้ และไม่มี password (AC-19).
- D2-sub: fake driver error ที่ข้อความมี SQL (เช่น `"ORA-00942: table or view does not exist: SELECT * FROM FAKE_T"`) → run log มีเพียงชนิด exception + `ORA-00942` และ **ไม่มี** ข้อความ SQL; Execution Logs/UI ยังแสดงข้อความเต็ม (redacted); error ที่ไม่มี code → `code=-`. มี unit test ของ `_error_log_summary` แยก (AC-18, AC-19).
- D8: ข้อความ blocked/mismatch ของ action นี้ใช้ "Run Script"; Saved Jobs ยังใช้ "Run Job"; ปุ่มอยู่ซ้าย Run Group (ลำดับ pack) และไม่ได้รับ focus/ไม่เป็น default.
- Regression: tests เดิมของ `run_job`/`run_selected_job`/Run Group ผ่านทั้งหมดและ Saved Jobs/Run Group ยัง log SQL ตามเดิม.

### ความเสี่ยงและ decisions ที่ต้องยืนยัน (Round 21)

- **D1 — เส้นทาง: อนุมัติ (2026-12-09)** ใช้ `run_job(job)` กับ job เดียว ไม่ใช้ `run_selected_job`. สถานะ "รองรับ" ได้เมื่อ T6 ผ่าน AC-21 เท่านั้น.
- **D2 — อนุมัติ option (a) (2026-12-09):** `log_sql=False` เฉพาะ Run Script; logging ส่วนอื่นไม่เปลี่ยน; header `user@host:port/database` ไม่ถือเป็น secret. **D2-sub อนุมัติ (2026-12-09):** เส้นทาง Run Script log เฉพาะชนิด exception + error code; ข้อความเต็มแสดงใน UI เท่านั้น (ดูแนวทาง Round 21). ความเสี่ยงที่เหลือ: ข้อความที่ insert ลง Execution Logs ผ่าน `results_text.insert` ปกติจะเข้า run log อัตโนมัติ (hook L8441) — ต้องใช้ raw insert เฉพาะข้อความ error เต็มของ action นี้ และมี test กันการถดถอย. ข้อความเดิมด้านล่างเก็บไว้เป็นบริบท.
- *(บริบทเดิม)* **D2 — ขัดแย้งด้าน logging (AC-19):** pipeline ปัจจุบันเขียน SQL text ลง run log (L10553, L10574) และ header มี `user@host:port/database` (L499–512); error จาก driver อาจมีเศษ SQL. ทางเลือก: (a) ปิดการ log SQL เฉพาะ action Run Script (แนะนำ — เปลี่ยนน้อย ไม่กระทบพฤติกรรมเดิม); (b) ปิดทั้งแอป — เปลี่ยนพฤติกรรมเดิมของ Saved Jobs/Run Group/SQL Editor = นอก spec ต้องให้ผู้ใช้อนุมัติ; (c) ถือว่า AC-19 ครอบเฉพาะ log ของ handoff/IPC และยอมรับ run log เดิม. ต้องยืนยันด้วยว่า header `user@host` ไม่นับเป็น "connection secrets" และจะจัดการเศษ SQL ใน error text อย่างไร. **T6/T7 ถูก block จนกว่าจะได้คำตอบ.**
- **D3 — Profile ใน handoff: อนุมัติ (2026-12-09)** ปฏิเสธพร้อมข้อความเมื่อ Profile ไม่ตรง ไม่สลับ Profile/selection (ดู Round 20). Run Script เองไม่สลับ Profile ในทุกกรณี.
- **D8 — UI: อนุมัติ (2026-12-09)** `▶ Run Script` ซ้ายของ Run Group, style/สีเดียวกัน, ไม่เป็น default/ไม่รับ focus, log ใช้ "Run Script". ความเสี่ยง: สองปุ่มหน้าตาเหมือนกันวางติดกัน — label เป็นตัวแยกเพียงอย่างเดียว (ผู้ใช้เลือกแล้ว).
- **Dialog ซ้อน:** `run_job` ใช้ `messagebox` โดยไม่ระบุ `parent` (L10179, L10185) ขณะที่ Script Groups เป็น `Toplevel` transient — ข้อความอาจไปอยู่หลังหน้าต่าง Script Groups. ให้ตรวจใน T6; ถ้าต้องแก้ ต้องคงพฤติกรรมเดิมของ Saved Jobs.
- **Stop ไม่ครอบทุก driver:** Script เดียวบน driver ที่ไม่มี `cancel()` จะ Stop ไม่ได้จริง (พฤติกรรมเดิม ไม่เปลี่ยนใน Round นี้).
- **Label ใน log:** ปิดโดย D8 — ใช้ "Run Script" ผ่าน keyword `action`. (Banner สีเหลือง `กำลังรัน Job · <name>` ใน `_running_banner_state` L8355 เป็น UI ไม่ใช่ log จึงคงเดิม)
- **ผลกระทบส่วนเดิม:** ถ้าไม่เพิ่ม `log_sql` จะไม่มีการแก้ `run_job`/`update_job_status` เลย; ถ้าเพิ่ม ใช้ keyword default `True` เพื่อ backward compatibility และต้องมี regression test.
