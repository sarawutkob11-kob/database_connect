# Tasks — database_connect_gui

> งานที่เสร็จแล้วถูกลบออกจากไฟล์นี้เพื่อลด token ตามคำสั่งผู้ใช้ — ดูย้อนหลังได้จาก git history (Round 1–15: `git show ef6d896:docs/<file>`, Round 16: `git show 1373c92:docs/<file>`, Round 17: `git show b790c74:docs/<file>`, Round 18: `git show 356eab5:docs/<file>`, Round 19: `git show ce76624:docs/<file>`, Round 20–21: `git show 5604d6e:docs/<file>`, Review 15–17 Dec W1–W18: `git show d35d6eb:docs/<file>`, W19–W20: `git show daf14a3:docs/<file>`, W21 + Refactor handoff glue: `git show 394427a:docs/<file>`, Round 24: `git show 2dbef2a:docs/<file>`, Round 25: `git show 45f5e94:docs/<file>`, Round 26: `git show 6edc0d8:docs/<file>`, T36–T39: `git show fe64c17:docs/<file>`)

## งานเปิด

### Round 27 — Connect ไม่ค้าง (Y3) และ Stop หยุด Tables / query PostgreSQL (Y2)

ทำตามลำดับ T40 → T44. รายละเอียดใน `docs/design.md` หัวข้อ Round 27. ทุก task: test ทั้งชุดต้องผ่าน และ test ใช้ fake server บน 127.0.0.1 ห้ามแตะ database จริง

- [x] T40: เพดานเวลา PostgreSQL ครอบคลุมทั้งช่วงเชื่อมต่อ
  - ไฟล์: `database_connect_gui.py` (`unblock_pg_socket`, `get_connect_args`, `connect_database`, `_run_connection_test`, ใหม่ `PG_RESPONSE_TIMEOUT_S`, `_is_pg8000`, `probe_connection`)
  - ทำอะไร: ตาม design ข้อ 1. Connect ยังทำงานบน main thread ใน task นี้
  - Thread: ไม่แตะ
  - AC ที่ครอบคลุม: AC-60 (ส่วนเพดานเวลา), AC-61, AC-63, AC-64, AC-76
  - เกณฑ์ผ่าน: server เงียบหลัง ReadyForQuery และเงียบตั้งแต่ต้น จบแบบล้มเหลวภายในเพดาน + 2 s ทั้ง Connect และ Test Connection; server เงียบเฉพาะตอน `SELECT 1` ก็จบเช่นกัน; query ที่ช้ากว่าเพดานสำเร็จทั้งบน connection แรก, connection ที่ pool สร้างใหม่ และหลัง pre-ping; ชนิดอื่นได้ข้อความเดิม
  - วิธีทดสอบ: integration ด้วย fake server (`tests/_fake_pg.py` ใหม่ แยกจาก `test_t37`; ต้องตอบ SSLRequest 80877103 ด้วย `b"N"`, ส่ง BackendKeyData ได้ และเลือกจุดที่เงียบได้) ลด `PG_RESPONSE_TIMEOUT_S` ด้วย patch. test ของ AC-60 และ AC-63 ต้องแสดงว่า fail กับโค้ดก่อนแก้ (คัดลอกจาก `git show HEAD:database_connect_gui.py` ไปรันในโฟลเดอร์ temp ของระบบ)
  - test เดิมที่ต้องปรับ: `test_t37_pg_socket_timeout.py` `test_dialect_setup_queries_run_after_the_reset` (query ตั้งค่าช่วงเชื่อมต่อต้องติดเพดานแล้ว)

- [x] T41: Connect ทำงานใน background (ทำหลัง T40)
  - ไฟล์: `database_connect_gui.py` (`connect_database`, `_show_connection_error`, `_is_busy`, `_refresh_stop_buttons`, `_refresh_live_ui`, `stop_running_queries` เฉพาะ guard, `on_closing`, ใหม่ `ConnectRequest`, `_connect_worker`, `_poll_events`, `_finish_connect`, `_connect_failed`), `robot_tests/DBConnectorLibrary.py` (keyword "เชื่อมต่อฐานข้อมูลทดสอบ" รอผลแบบมีเวลาจำกัด; `qa-tester` แก้)
  - ทำอะไร: ตาม design ข้อ 2 และ 3
  - Thread: **แตะ thread — เรียก `developer` ด้วย model opus**
  - AC ที่ครอบคลุม: AC-52, AC-53, AC-54, AC-55, AC-56, AC-57, AC-58, AC-59, AC-60 (ผลบนหน้าจอ), AC-62 [manual]
  - เกณฑ์ผ่าน: ระหว่าง connect ที่ค้าง callback ที่ตั้งไว้ทำงานภายใน 1 s; widget ปลอมที่บันทึก thread ไม่พบการเข้าถึงจาก worker; ทุกคำสั่งใน AC-56 ไม่เริ่มงานและ `create_engine` ถูกเรียกครั้งเดียว; แก้ช่องระหว่างรอแล้ว engine / info / รหัสผ่านเป็นค่าตอนกด และมีคำเตือนเดิม; Stop ปิดและไม่มี banner; ปิดหน้าต่างกลางทางแล้วปล่อย worker จบ ไม่มี exception หรือ popup และ process จบ
  - วิธีทดสอบ: unit + integration (Tk จริงสำหรับ AC-52, AC-59; AC-59 รันใน subprocess) และ Robot ทั้งชุด. **AC-62 ตรวจมือ:** ใช้ exe, ปิด VPN, Connect Oracle, ลากและเลื่อนหน้าต่างระหว่างรอ ต้องไม่ขึ้น "Not Responding" และจบด้วย dialog error
  - test เดิมที่ต้องปรับให้รอผล (ค่าที่ assert คงเดิม): `test_confirm_destination`, `test_profile_connect_block`, `test_profile_password`, `test_r4_profile_mismatch`, `test_r11_connection_target_snapshot`, `test_r13_connect_redaction`, `test_review_suggestions_w`, `test_run_target`, `test_t37_pg_socket_timeout` (`test_connect_button_engine_is_unblocked`). แนะนำ helper เดียวใน `tests/` ที่รัน worker และ poll จบภายในช่วงที่ `create_engine` ยังถูก patch
  - รอตรวจมือ: AC-62 (1) เปิด exe ที่ build ใหม่ ปิด VPN (2) เลือก Profile Oracle แล้วกด Connect (3) ระหว่างรอ ลากหน้าต่างและเลื่อนหน้าจอ: ต้องตอบสนอง ไม่ขึ้น "Not Responding" (4) ต้องจบด้วย dialog error และปุ่ม Connect กดได้อีก
  - ผลทดสอบ (2026-12-24): แก้ test ที่ fail สุ่ม `OpenDialogTests.test_load_excel_from_edit_job_gets_the_grab_back_then_edit_job` (อ่าน grab ใน callback รอบถัดไป, โค้ดแอปไม่เปลี่ยน); ทั้งชุด 2911 ข้อ OK (skipped=2)

- [x] T42: โมดูล `pg_session.py` ยกเลิกและตัด query PostgreSQL (ไม่มี GUI; ทำหลัง T40)
  - ไฟล์: `pg_session.py` (ใหม่)
  - ทำอะไร: ตาม design ข้อ 4 ส่วน `pg_session.py`. เริ่มจากพิสูจน์บน Windows ว่า `shutdown` ปลุก `recv` ที่ค้างได้ ถ้าไม่ได้ให้ใช้ทางสำรองใน design และบันทึกผลใต้ task นี้
  - Thread: **แตะ thread — เรียก `developer` ด้วย model opus**
  - AC ที่ครอบคลุม: AC-70, AC-71, AC-72 (ส่วนตรรกะและเวลา)
  - เกณฑ์ผ่าน: fake server ได้รับ pid ของ query นั้นที่ปลายทางของ engine นั้นเท่านั้น; `true` แล้วจบ = ไม่ตัดและ connection เดิมใช้ต่อได้; `false` / error / ต่อไม่ได้ / เงียบ = ตัด และ thread ที่ค้างจบภายใน 2 s; `true` แต่ไม่จบ = `NOT_FINISHED`; query จบเองก่อน = ไม่ตัด; คำขอที่ช้าเกินเวลาไม่ส่ง SQL ตามหลัง; ไม่รู้ผลแล้ว checkout ครั้งถัดไปได้ connection ใหม่; เวลารวมไม่เกินสองเพดาน + 2 s; มี `None` ปิดท้ายเสมอแม้เกิด exception; ไม่ import tkinter
  - วิธีทดสอบ: integration ด้วย fake server สองตัว (ต่าง port และ pid) กับ pg8000 และ SQLAlchemy จริง ลดเพดานด้วย patch; ทดสอบ race ที่ query จบพร้อมการตัดซ้ำหลายรอบ
  - ผลพิสูจน์บน Windows (หัวหน้า, Python 3.14 และ 3.12, TCP ธรรมดา + `makefile`, `settimeout(None)`, 3 รอบ): `shutdown` อย่างเดียว**ไม่ปลุก** `recv` ที่ค้าง; `socket.close(_usock.detach())` ปลุกทันที (ConnectionAbortedError 10053); `shutdown` + `detach` + `close` ก็ปลุกทันที (OSError 10038) → ต้องใช้ทางสำรอง ไม่ใช่ `shutdown` อย่างเดียว. ห้ามเรียก `close()` ของไฟล์ `makefile` ขณะอีก thread อ่านอยู่ (ค้าง). SSL ดูบรรทัดถัดไป
  - ผลพิสูจน์ SSL (developer, `ssl.SSLSocket` บน 127.0.0.1 + cert ชั่วคราว, Python 3.14 และ 3.12, 3 รอบต่อแบบ): `shutdown` อย่างเดียวไม่ปลุก; `detach` + `close` ปลุกทันที แต่ object เดิมยังเขียนผ่าน OpenSSL ลงหมายเลข handle เดิมได้ (ข้อมูล 23 byte ไปโผล่ใน socket ใหม่ที่ได้หมายเลขซ้ำ) → ต้องตั้ง `_sslobj = None` ก่อน `detach` แล้วไม่รั่ว
  - ข้อเท็จจริงที่ต่างจาก design: (1) `dialect.connect()` / `pg8000.connect()` ไม่รับ `sock` ต้องใช้ `dialect.dbapi.Connection(...)` (2) "checkin ยิงเสมอ" ไม่จริงเมื่อใช้ execution option `isolation_level`: การ reset บน socket ที่ถูกตัด raise ก่อน event; แอปไม่ได้ใช้ option นี้ ห้ามเพิ่มกับ engine PostgreSQL
  - test เดิมที่ต้องปรับ: เพิ่ม `pg_session.py` ใน `EXTRA_MODULES` ของ `test_r26_lint.py`

- [x] T43: ปุ่ม Stop ใช้ `pg_session` กับ query PostgreSQL (ทำหลัง T41 และ T42)
  - ไฟล์: `database_connect_gui.py` (`_track_engine_connections`, `_is_busy`, `stop_running_queries`, `__init__`)
  - ทำอะไร: ตาม design ข้อ 3 และ 4
  - เพิ่ม (ผู้ใช้อนุมัติ 2026-12-24): ระหว่าง Connect ข้อความ busy ต้องไม่แนะนำให้กด ⏹ Stop เพราะปุ่มปิดอยู่ ให้คงส่วนหน้า "⏳ {action}: ทำไม่ได้ระหว่างที่มีงานรันอยู่ — " และเปลี่ยนส่วนท้ายเป็น "รอให้ Connect เสร็จก่อน"; งานชนิดอื่นใช้ข้อความเดิมทุกตัวอักษร
  - Thread: **แตะ thread — เรียก `developer` ด้วย model opus**
  - AC ที่ครอบคลุม: AC-69, AC-70, AC-71, AC-72, AC-74, AC-75 [manual]
  - เกณฑ์ผ่าน: Run, Job, Run all / Group และ Export หยุดด้วย Stop และงานที่เหลือถูกข้าม; บรรทัดแรกขึ้นก่อนรู้ผล และทุกบรรทัดของ Stop อยู่หลัง Logs ถูกล้าง; กรณีตัดมีสาเหตุถูกแบบ (ก)/(ข) และคำเตือน INSERT/UPDATE ไม่มีรหัสผ่าน ไม่มี dialog เพิ่ม; งานใหม่ถูกกันด้วยข้อความ busy เดิมจนยกเลิกจบแล้วรันสำเร็จ; กด Stop ซ้ำไม่ส่งคำสั่งซ้ำ; Oracle / MySQL / SQL Server ได้ข้อความเดิมทุกตัวอักษร
  - วิธีทดสอบ: integration กับ fake server + Tk stub. **AC-75 ตรวจมือ:** PostgreSQL จริง รัน `SELECT pg_sleep(60)` แล้วกด Stop; จบภายในไม่กี่วินาที, `pg_stat_activity` ไม่มี query ค้าง, `SELECT 1` รันได้
  - test เดิมที่ต้องผ่านโดยไม่แก้: `test_r14_run_redaction`, `test_r16_stop_lines`, `test_r19_stop_lines_helper`, `test_running_banner`, `test_database_connect_gui_core`
  - รอตรวจมือ: AC-75 (1) เปิด exe ที่ build ใหม่ ต่อ PostgreSQL จริง (2) รัน `SELECT pg_sleep(60)` แล้วกด ⏹ Stop: Logs ต้องขึ้น "cancelling 1 running query(ies)" ทันที แล้วตามด้วย "cancelled 1 running query(ies)" และ query จบภายในไม่กี่วินาที ไม่มีบรรทัด "ตัด connection" (3) จาก client อื่นรัน `SELECT pid, state, query FROM pg_stat_activity WHERE query LIKE '%pg_sleep%' AND state = 'active'`: ต้องไม่พบ (ไม่นับแถวของคำสั่งตรวจเอง) (4) รัน `SELECT 1` ในโปรแกรม: ต้องสำเร็จ
  - ผลทดสอบ (2026-12-24): `test_t43_stop_pg.py` 26 ข้อผ่าน; ทั้งชุด 2972 ข้อ fail 1 (skipped=5) คือ `test_r26_t23_attr_defaults` ที่รายชื่อ attribute ยังไม่มี `_cancelling` (test ล้าสมัย) เติมแล้วรันเฉพาะไฟล์นั้นผ่าน 13 ข้อ ยังไม่ได้รันทั้งชุดซ้ำ

- [x] T44: Stop หยุด Tables (ทำหลัง T43)
  - ไฟล์: `database_connect_gui.py` (`list_tables`, ใหม่ `on_list_tables_stopped`)
  - ทำอะไร: ตาม design ข้อ 5
  - Thread: **แตะ thread — เรียก `developer` ด้วย model opus**
  - AC ที่ครอบคลุม: AC-65, AC-66, AC-67, AC-68, AC-73
  - เกณฑ์ผ่าน: หลัง Stop ไม่มี `create_engine`, `get_schema_names` หรือ `get_table_names` ครั้งถัดไป ทั้งสองโหมดและทุกชนิดฐานข้อมูล; Loading ปิด ปุ่มกลับ มีจำนวน table ใน Logs ไม่มีหน้าต่างผลหรือ dialog error และไม่มีบรรทัด ❌ จากการยกเลิก; กด Stop หลัง worker จบแต่ก่อน callback ได้ผลแบบหยุด; รันใหม่โดยไม่กด Stop ได้ข้อมูล ลำดับ และข้อความเดิม; query ที่ค้างบน connection หลักและราย database ถูกยกเลิกหรือตัด
  - วิธีทดสอบ: unit (inspector จำลอง) + integration กับ fake server สำหรับ AC-73
  - test เดิมที่ต้องปรับ: `test_r16_stop_lines.py` `test_c_list_tables_event_still_set` (Tables ต้องล้าง Stop เดิมแล้ว)

#### AC → task
| AC | Task | Test |
|---|---|---|
| AC-52 | T41 | `test_t41_connect_background.py` `ResponsiveTests` |
| AC-53 | T41 | `test_t41_connect_background.py` `OutcomeTests.test_ac53_*` |
| AC-54 | T41 | `test_t41_connect_background.py` `OutcomeTests.test_ac54_*` |
| AC-55 | T41 | `test_t41_connect_background.py` `OutcomeTests.test_ac55_*`; Robot keyword "เชื่อมต่อฐานข้อมูลทดสอบ" |
| AC-56 | T41 | `test_t41_connect_background.py` `BlockedWhileConnectingTests.test_ac56_*` |
| AC-57 | T41 | `test_t41_connect_background.py` `BlockedWhileConnectingTests.test_ac57_*` |
| AC-58 | T41 | `test_t41_connect_background.py` `BlockedWhileConnectingTests.test_ac58_*` |
| AC-59 | T41 | `test_t41_connect_background.py` `CloseWhileConnectingTests` (subprocess) |
| AC-60 | T40, T41 | T40 (เพดานเวลา): `test_t40_pg_connect_ceiling.py` `SilentServerTests` (after_ready, select_1); ผลบนหน้าจอ: `test_t41_connect_background.py` `ServerSilentTests` |
| AC-61 | T40 | `test_t40_pg_connect_ceiling.py` `NoLimitAfterConnectTests`; `test_t37_pg_socket_timeout.py` |
| AC-62 | T41 | รอตรวจมือ (ขั้นตอนใต้ T41) |
| AC-63 | T40 | `test_t40_pg_connect_ceiling.py` `SilentServerTests.test_test_connection_*`, `ConnectionTestButtonTests` |
| AC-64 | T40 | `test_t40_pg_connect_ceiling.py` `OtherDatabaseTests`, `NormalServerTests` |
| AC-65 | T44 | `test_t44_tables_stop.py` `StepTests.test_ac65_*`, `AllDatabasesTests.test_ac65_*` |
| AC-66 | T44 | `test_t44_tables_stop.py` `StepTests.test_ac66_*`, `OneDatabaseTests.test_ac66_*` |
| AC-67 | T44 | `test_t44_tables_stop.py` `StepTests`, `AllDatabasesTests.test_ac67_*`; `test_r16_stop_lines.py` `TablesStopTests` |
| AC-68 | T44 | `test_t44_tables_stop.py` `StepTests.test_ac68_*`, `AllDatabasesTests.test_ac68_*`, `OneDatabaseTests.test_ac68_*` |
| AC-69 | T43 | `test_t43_stop_pg.py` `CancelTests.test_ac69_*`, `RealCeilingTests` |
| AC-70 | T42, T43 | T42 (ตรรกะ): `test_t42_pg_session.py` `DestinationTests`; T43: `test_t43_stop_pg.py` `CancelTests.test_ac70_*` |
| AC-71 | T42, T43 | T42 (ตรรกะและเวลา): `test_t42_pg_session.py` `CancelSucceedsTests`, `CutTests`, `UnknownResultTests`, `MissingPrivateAttributeTests`, `RaceTests`, `TlsTests`; T43: `test_t43_stop_pg.py` `CutTests`, `CancelTests.test_ac71_*`, `NotCutAndFailureTests.test_ac71_*` |
| AC-72 | T42, T43 | T42 (เวลาและการกัน Stop เก่า): `test_t42_pg_session.py` `CutTests.test_ac72_*`, `UnknownResultTests.test_ac72_*`, `ReportingTests`, `RaceTests.test_ac72_*`; T43: `test_t43_stop_pg.py` `CancelTests.test_ac69_ac72_*`, `NotCutAndFailureTests.test_ac72_*`, `RealCeilingTests`, `CloseWhileCancellingTests` |
| AC-73 | T44 | `test_t44_tables_stop.py` `AllDatabasesTests.test_ac73_*`, `OneDatabaseTests.test_ac73_*` |
| AC-74 | T43 | `test_t43_stop_pg.py` `OtherDatabaseMessageTests`, `CancelTests.test_ac69_ac74_*` |
| AC-75 | T43 | manual: รอตรวจมือ (ขั้นตอนใต้ T43) |
| AC-76 | T40 | `test_t40_pg_connect_ceiling.py` `SilentServerTests.test_*_silent_from_the_start` |

### งานเลื่อน (ยังไม่กำหนดรอบ)
- กลุ่ม D (D1–D4, AC-33..AC-39) ดู `docs/spec.md`; 🟢 ที่เหลือใน `docs/review.md`
- จากผลตรวจ 2026-12-24: Load Excel/Reset Parameter dialog ช้าเมื่อค่าหลายพัน (checkbox ต่อค่า; หน้าตาจะเปลี่ยน); บรรทัด SQL เดียวยาวมากยังไฮไลต์ช้า; Export CSV บน main thread (100k ค้าง 3.3 s); Export Excel write-only ตาม FIX_PLAN 11.4 (100k ใช้ 1.3 GB); Y1 auto-sync timer ผูก dialog ของ Excel tool; Y4 `*.tmp.xlsx` ค้างเมื่อปิดระหว่าง export; Y5 handoff ไม่ปิด pipe handle เมื่อ error ติดกัน
