# Code Review — ข้อที่ยังเปิด

> ข้อที่ปิดแล้วถูกลบออก: B3–B12, R1–R3, S3, S4, D1–D4: `git show 28ad6f2:docs/<file>`; X1–X5, B1, B2, S2: `git show 5f2df13:docs/review.md`; Round 27: `git show dd313f3:docs/review.md`; Round 26: `git show 6edc0d8:docs/review.md`; T37–T39: `git show fe64c17:docs/review.md`
> เลขบรรทัดในข้อเก่าอาจคลาดจากโค้ดปัจจุบัน

## สรุป (B13, 2026-12-30)
ตัวโค้ดของ B13 ผ่าน ไม่มี 🔴/🟠 ที่เกิดจาก B13. ข้อที่เปิดทั้งไฟล์: 🟠 1, 🟡 4, 🟢 24 (🔴 เรื่อง connection เหลื่อมแก้แล้วใน B14)

## 🟠 High (มีอยู่ก่อน B13)
- B13 [database_connect_gui.py:383-390] PostgreSQL `timestamp` ก่อนคริสตกาลได้**ค่าผิด**โดยไม่เตือน: `0044-03-15 00:00:00 BC` → ปี ค.ศ. 44 ทั้งบนหน้าจอและไฟล์ Export เพราะ pg8000 ทิ้ง `BC` (ทดลองกับตัวแปลงจริง; `date` และ `timestamptz` ไม่เป็น) โอกาสพบต่ำมาก — คืนข้อความเดิมเมื่อค่าลงท้ายด้วย ` BC`. ทางเลี่ยง: `คอลัมน์::text`

## 🟡 Medium
- (มีมาก่อน B14) PostgreSQL: ปุ่ม Tables อ่านชื่อ database / schema / table (`database_names`, `read_database`, `read_schemas`, `schema_tables`, `read_connected_database`) ไม่ได้ทิ้ง connection ที่เหลื่อม เกิดเมื่อ pg8000 decode ชื่อไม่ได้ (เช่น ฐาน `SQL_ASCII`) จำลองแล้ว ยังไม่ยืนยันกับ server จริง แก้ด้วย event `handle_error` บน engine
- B13 (ข้อจำกัด) [database_connect_gui.py:489-525] Oracle TIMESTAMP WITH TIME ZONE ไม่มี offset ในไฟล์ Export เพราะ driver ทิ้งก่อนถึงโปรแกรม (จากเอกสาร driver ไม่ได้ทดลองกับ Oracle จริง) — กู้ในโปรแกรมไม่ได้. ทางเลี่ยง: `TO_CHAR(คอลัมน์, 'YYYY-MM-DD HH24:MI:SS.FF TZH:TZM')`
- B13 [database_connect_gui.py:383-386] `tsrange` / `tstzrange` ค่าเดี่ยวไม่ตรงรูป server: `["2026-01-02 03:04:05","2026-01-03 00:00:00")` → `[2026-01-02 03:04:05,2026-01-03 00:00:00)` (ทดลองแล้ว; array และ multirange เก็บข้อความเดิมถูกแล้ว) — เพิ่ม type `*RANGE` ใน `type_codes` และให้ `_with_db_text` รองรับ `Range`. ทางเลี่ยง: `::text`
- B3/B4 (ค้างจากรอบก่อน) [sql_reset.py:253; database_connect_gui.py:1988, 10478] บรรทัดยาวเกิน 100; `sql_classify.py` และ `sql_reset.py` ผ่าน black ที่ HEAD แต่ตอนนี้ไม่ผ่าน (รวม docstring ที่ขึ้นต้น `""""` ที่ sql_classify.py:806, database_connect_gui.py:1937); test ใหม่ `test_r1_r3_review_fixes.py` และ `test_b10_b11_export_text.py` ก็ไม่ผ่าน — จัดด้วย black (`-l 100`)

## 🟢 Low (ทางเลือก)
- B13 [database_connect_gui.py:267-275] float ค่าใหญ่ได้รูปเต็ม เช่น `1000000000000000000000000000000` แทน `1e+30` ของ server — ค่าเท่ากัน ต่างแค่รูป
- B13 [database_connect_gui.py:489-525] Oracle `RAW`/`BLOB` ที่เป็น IS JSON และ `VECTOR` ยังไม่เก็บรูปของฐานข้อมูล — ทางเลี่ยง: `JSON_SERIALIZE` / `VECTOR_SERIALIZE`
- B13 [database_connect_gui.py:528-545] ค่าข้างในออบเจกต์และ collection ของ Oracle ยังได้รูปของ Python
- B13 [database_connect_gui.py:346-358, 393-400] `bytea` เก็บทั้ง bytes และข้อความ hex จึงใช้หน่วยความจำมากขึ้น (ข้อความยาวราว 2 เท่าของข้อมูล) เห็นผลเมื่อดึงไฟล์ใหญ่หลายแถว
- B13 [database_connect_gui.py:407-423] INTERVAL ของ Oracle จัดเป็นวัน/ปี 2 หลักและเศษวินาที 6 หลักเสมอ ไม่ตามความละเอียดที่ประกาศ: `DAY(9)` ไม่มีศูนย์นำครบ และ `SECOND(7-9)` หลักที่ 7-9 หาย เพราะ timedelta เก็บได้แค่ไมโครวินาที (วิเคราะห์จากโค้ด) — ทางเลี่ยง: `TO_CHAR`
- B13 [database_connect_gui.py:543] คอลัมน์ JSON ของ Oracle ที่ทั้งค่าเป็น JSON `null` ได้เซลล์ว่างเหมือน SQL NULL เพราะ driver คืน None ทั้งคู่ (IS JSON และ PostgreSQL ได้ `null` ถูกแล้ว)
- B13 [database_connect_gui.py:440-443] จัดบรรทัดไม่ตรง black (`-l 100`) 1 จุด
- B12 [database_connect_gui.py:673-690, requirements.txt] `_reuse_sheet_data` แทน method ภายในของ pandas (`_reader.get_sheet_data`) ถ้าชื่อหายไป โปรแกรมแค่กลับไปอ่านสองรอบ ค่ายังถูก แต่ถ้า pandas รุ่นใหม่เรียกด้วย keyword argument `read_once` จะ error และ Load Excel ขึ้น "Excel Import Error" ทุกไฟล์ (วิเคราะห์จากโค้ด; 3.0.6 เรียกแบบ positional ใช้ได้) — requirements.txt ยังไม่ระบุช่วง pandas และยังไม่มี test ทาง fallback — ระบุ `pandas>=3.0,<3.1` พร้อมเหตุผลแบบเดียวกับ openpyxl หรือให้ `read_once` รับ `**kwargs`
- B6 [sql_classify.py:733-737, 773-802] IN list เกิน 1,000 ค่ายังได้ ORA-01795 เหมือนเดิมเมื่อด้านซ้ายเป็น `a || b`, `-x`, `CASE ... END` หรือค่าเป็น `TO_DATE(...)` (ทดลองแล้ว SQL ไม่ถูกแบ่ง) — ตั้งใจไม่แตะเมื่อไม่แน่ใจ; ยอมรับได้
- B4 [database_connect_gui.py:1952-1963, 14274-14276] ค่าจาก Excel ที่เป็นข้อความ `{TABLE_...}` จำไว้ในหน่วยความจำเท่านั้น ถ้าแก้ SQL แล้วบันทึกเป็น Job และเปิดโปรแกรมใหม่ จะถูกแทนเป็นตัวแปรอีก (วิเคราะห์จากโค้ด; โอกาสต่ำมาก)
- B3 [database_connect_gui.py:1937-1938] docstring ของ `engine_db_type` บอกว่า MySQL ต่างแค่ `#` ทั้งที่ backslash ต่างด้วย (comment ใน `_render_sql_template` แก้แล้วใน R1) — แก้ข้อความ
- S3 [database_connect_gui.py:167] `log_suppressed` ยังเรียก `logging.getLogger(...)` เอง เพราะ `_LOG` ประกาศถัดลงไป — ย้าย `_LOG` ขึ้นก่อนได้
- D2 [database_connect_gui.py:5923-5924] `selected_buttons` เป็น frame ว่างที่ย้ายมาจากโค้ดเดิม มีผลแค่ระยะห่าง — ลบได้ถ้ายอมให้ระยะเปลี่ยน
- B10 [database_connect_gui.py:1383-1385, 1148-1152, 1407-1410] `excel_number_format(value)` คืน `@` เสมอโดยไม่ใช้ `value` และ `_keep_as_text` ซ้ำกับ `_text_cell` ที่ตั้งชนิด `s` แล้ว — ใช้ `EXCEL_TEXT_FORMAT` ตรง ๆ และลบได้
- B9 (มีอยู่ก่อนรอบนี้) [database_connect_gui.py:1249, 1315] Export CSV ล้มทั้งไฟล์เมื่อค่ามีครึ่ง surrogate (`UnicodeEncodeError`, ทดลองแล้ว) ขณะที่ Excel แทนด้วย U+FFFD; ไฟล์เดิมไม่เสีย และฐานข้อมูลส่งค่าแบบนี้ได้ยากมาก — ยอมรับได้
- B1/B2 [sql_reset.py:31-33, 126-138] บน MySQL ค่าที่มีขึ้นบรรทัดใหม่ หรือ `*/` `/*` ภายใน `/*! ... */` หรือหลัง `--` ที่ไม่เว้นวรรค ถูกเปลี่ยนเป็นช่องว่าง ทั้งที่ server รันส่วนนั้นเป็นโค้ด จึงค้นหาคนละค่าโดยไม่เตือน (ทดลอง render `--{X}` แล้ว) — เป็นทางที่เลือกไว้เพื่อกันค่าหลุดจาก comment และโอกาสต่ำมาก; ยอมรับได้
- X2 [database_connect_gui.py:830-852] ไฟล์ชั่วคราวของทุกชีตอยู่ใน `%TEMP%` พร้อมกันแบบไม่บีบอัด จึงใช้พื้นที่ drive ของ `%TEMP%` มากกว่าเดิม (วิเคราะห์จากโค้ด) — ถ้าเต็ม export ทั้งไฟล์ล้มพร้อมข้อความ "No space left" แต่ไม่บอกว่าเป็น drive ไหน; ไฟล์เดิมไม่เสีย — เติมตำแหน่ง `%TEMP%` ในข้อความ หรือยอมรับ
- [pg_session.py:230-232] คำสั่งยกเลิกได้ `true` แต่คำสั่งเดิมจบสำเร็จเอง ยังได้ `CANCELLED` — Logs ขึ้น "cancelled 1 running query(ies)" คู่กับ "Statement Executed Successfully" ทั้งที่ข้อมูล commit แล้ว (จำลองได้ด้วย fake server; ของจริงเป็นช่วงสั้นมาก และผลของคำสั่งยังรายงานถูก) — ให้ผู้ใช้ยึดผลของคำสั่ง หรือเพิ่มข้อความว่าให้ดูผลด้านล่าง
  - ช่องที่เหลือจาก R3 ให้อาการเดียวกัน: Stop หลังการเช็คครั้งสุดท้าย (database_connect_gui.py:8510) แล้วคำสั่งยกเลิกถึง server ก่อนตัวคำสั่ง คำสั่งจึงรันจนจบและ commit (ถ้าเกิน 10 s จะถูกตัด connection). วัดบน 127.0.0.1: ส่งคำสั่งใช้ median 0.09 ms สูงสุด 0.56 ms แต่คำสั่งยกเลิกต้อง login ใหม่ก่อน อย่างน้อย 15 ms; เกิดได้เมื่อหน่วงการส่งเอง 50 ms ขึ้นไป แต่ไม่เกิดที่ 5 ms — ยอมรับได้
- [pg_session.py:73-79] connection ยกเลิกใช้ IP เดิม แต่ถ้า IP นั้นเป็น load balancer ที่กระจายไปหลาย server อาจไปคนละเครื่อง แล้ว pid เดียวกันเป็น session อื่นของ user เดียวกัน (วิเคราะห์จากโค้ด ไม่ได้ทดลอง; โอกาสต่ำ) — CancelRequest ของ protocol มี secret key กันกรณีนี้ แต่ต้องแก้ AC-69 ที่ระบุ `pg_cancel_backend`
- [pg_session.py:194-198] (รู้แล้ว) เหตุผลการตัดอาจเป็น "(timed out)" แทน "(no answer within 10 s)" เพราะ timeout ของ socket กับเวลารอรวมเท่ากันที่ 10 s — ความหมายเดียวกัน; แปลง `TimeoutError` เป็นข้อความเดียวกันได้
- [database_connect_gui.py:5951] (รู้แล้ว) Edit Job บันทึกด้วย `self.saved_jobs[job_idx]` — ไม่พบทางที่รายการเปลี่ยนขณะ dialog เปิด เพราะ dialog เป็น modal และรอบนี้คืน grab หลัง dialog error แล้ว; ถ้าจะกันให้เก็บ object ของ job แทนลำดับ
- [database_connect_gui.py:393-402, 416-425] Robot/test ที่ส่ง engine SQLite ภายใต้ db_type "PostgreSQL" จะได้ warning `socket timeout not changed (AttributeError)` ทุก connection ใหม่ใน stderr (QA บันทึกไว้แล้ว) — ไม่กระทบผล, ถ้ารำคาญให้เช็ค `engine.dialect.driver == "pg8000"` ก่อน listen
- [tests/test_t37_pg_socket_timeout.py:168-173, tests/test_t38_*.py time assert < 0.5 s] `test_without_the_reset_the_slow_query_fails` ทิ้ง socket ที่ timed out ไว้ (ResourceWarning ตอนรัน) และ assert เวลา < 0.5 s อาจสุ่ม fail บนเครื่องที่โหลดหนัก (วัดจริง ~0.06 s จึงเผื่อ ~8 เท่า) — ยอมรับได้; ถ้าเจอ flaky ให้ขยายเพดานหรือวัด min ของหลายรอบ
- [database_connect_gui.py:8545 `_execute_query_background(debug_mode=None)`] พารามิเตอร์ `debug_mode` ไม่ถูกใช้แล้ว (docstring บอก "kept for callers") — ลบใน round ถัดไปพร้อมปรับผู้เรียก/test ที่ส่งค่านี้
