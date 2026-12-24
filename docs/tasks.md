# Tasks — database_connect_gui

> งานที่เสร็จแล้วถูกลบออกจากไฟล์นี้เพื่อลด token ตามคำสั่งผู้ใช้ — ดูย้อนหลังได้จาก git history (Round 1–15: `git show ef6d896:docs/<file>`, Round 16: `git show 1373c92:docs/<file>`, Round 17: `git show b790c74:docs/<file>`, Round 18: `git show 356eab5:docs/<file>`, Round 19: `git show ce76624:docs/<file>`, Round 20–21: `git show 5604d6e:docs/<file>`, Review 15–17 Dec W1–W18: `git show d35d6eb:docs/<file>`, W19–W20: `git show daf14a3:docs/<file>`, W21 + Refactor handoff glue: `git show 394427a:docs/<file>`, Round 24: `git show 2dbef2a:docs/<file>`, Round 25: `git show 45f5e94:docs/<file>`, Round 26: `git show 6edc0d8:docs/<file>`)

## งานเปิด

### หลัง Round 26 — ผู้ใช้อนุมัติ 2026-12-24 "ทำเลย"
- [x] T36: test ที่ใช้ clipboard จริงของ Windows ให้ใช้ clipboard จำลอง (แก้เฉพาะ `tests/`, ไม่แตะ source, ไม่ต้อง build exe)
  - สาเหตุ: clipboard ใช้ร่วมทั้งเครื่อง → ล้มสุ่มด้วยค่า '' เมื่อมี process อื่นเขียน clipboard (ชุด test ขนาน/Robot/ผู้ใช้ copy); รันเดี่ยวผ่าน
  - ไฟล์: test_r15_treeview_duplicate_columns, test_thai_layout_clipboard, test_r14_run_redaction, test_r25_t7_export_log, test_r25_t7_qa_extra, test_r26_b3_context_menu, test_r26_c3_ctrl_keys, test_r26_ctrl_key_characterization
  - ทำอะไร: patch `clipboard_get`/`clipboard_append`/`clipboard_clear` (และ `selection_get(selection='CLIPBOARD')` ถ้ามี) ของ root/widget ด้วย fake ที่เก็บค่าใน memory; assertion เดิมต้องคงความเข้มเท่าเดิม; ถ้า test ใดตั้งใจตรวจ clipboard จริง/คีย์จริง (layout ไทย) ให้คงไว้และรายงาน
  - Test: รันทั้งชุดผ่าน + รัน 8 ไฟล์นี้ขณะมีสคริปต์อีก process เขียน clipboard ทุก 5 ms แล้วต้องผ่าน
  - QA T36: เพิ่ม tests/_fake_clipboard.py (fake ระดับ Tcl: clipboard, selection get CLIPBOARD, ::tk::GetSelection ใน memory ครอบคลุม <<Paste>> ของ Tk ด้วย) แล้วเรียก install(root) ใน 6 ไฟล์; test_r14 ใช้ mock อยู่แล้ว, test_r25_t7_qa_extra สืบทอด setUp จาก export_log. 8 ไฟล์ผ่าน 169 test (skipped 3 = layout); ทั้งชุด Ran 2848 OK (skipped=5). ข้อ hammer: root.update() หลัง focus_force บนหน้าต่างที่ map ค้าง/ช้าสุ่มเมื่อมี process เขียน clipboard ถี่ — เกิดกับ test เดิมด้วย (ตรวจกับ HEAD) ไม่เกี่ยวค่า clipboard แก้ใน tests ไม่ได้

### ผลตรวจความเร็ว/ความเสถียร 2026-12-24 — ผู้ใช้อนุมัติ "ทำต่อ" (แก้ 3 ข้อที่แนะนำ ที่เหลือ Round 27)
- [x] T37: PostgreSQL socket timeout 10 s ค้างตลอดอายุ connection (bug-hunter R1) — ถือว่าตั้งใจให้คุมเฉพาะตอน connect
  - ที่: `get_connect_args` (~7864) คืน `{"timeout": 10}` → pg8000 ตั้ง socket timeout ถาวร; query > 10 s ล้ม `TimeoutError` แล้วงานถัดไปล้ม `cannot read from timed out object`
  - แก้: หลัง connect สำเร็จคืน socket เป็น blocking (`event.listen(engine, "connect", ...)` → `settimeout(None)`) หรือวิธีที่ให้ผลเดียวกัน; connect ยังจำกัด 10 s; DB อื่นไม่เปลี่ยน
  - test: fake PG server บน 127.0.0.1 ตอบช้ากว่า timeout (ลด timeout ใน test) → query สำเร็จ, query ถัดไปสำเร็จ; host ไม่ตอบตอน connect ยัง timeout
  - developer (2026-12-24): เพิ่ม `unblock_pg_socket` (`settimeout(None)` บน `_usock` ของ pg8000 1.31.5) ใช้กับ engine ทั้ง 3 จุด (Connect, Tables temp engine, Test Connection); test `tests/test_t37_pg_socket_timeout.py` — รอ qa-tester
  - QA T37 (2026-12-24): ผ่าน — unittest ทั้งชุด 2863 (OK, skipped=5), import ผ่าน; เพิ่ม test ขอบ 7 เคส (ทุก connection/recycle/pre_ping/query ตอน initialize/ปุ่ม Connect/warning ไม่มีรหัส); ยังไม่ได้รัน Robot (fake SQLite จะมี warning `socket timeout not cleared` ต่อ connection ใหม่ ไม่กระทบผล)
- [x] T38: `_highlight_sql` ช้าแบบกำลังสองเมื่อ SQL ยาว (bug-hunter O1, perf ข้อ 1)
  - ที่: `_highlight_sql` (~3580) `tag_add("1.0+{N}c")` ทีละ match
  - แก้: แปลง offset → `line.col` ไล่ครั้งเดียว + `tag_add` ทีละหลายช่วงต่อ tag; ผลสีต้องตรงเดิมทุกช่วง (ทดลองแล้ว 2,000 บรรทัด 5.77 s → 0.04 s)
  - test: tag ranges เท่าแบบเดิม (เทียบกับ implementation เดิมใน test) บน SQL ผสม, ภาษาไทย, emoji non-BMP, CRLF; เวลา 2,000 บรรทัด < 0.5 s
  - ไม่ทำรอบนี้: บรรทัดเดียวยาวมาก (IN-list หลายพันค่า) ยังช้า → Round 27
  - developer (2026-12-24): เพิ่ม `highlight_sql` + `_text_indexer` (ระดับ module) แปลง offset เป็น `line.col` ครั้งเดียวและ `tag_add` เป็นชุด; หลัง emoji ในบรรทัดเดียวกันใช้ `line.0+Nc` (Tk 8.6.15 นับ emoji เป็น 2 คอลัมน์); 2,000 บรรทัด 5.66 s → 0.06 s; test `tests/test_t38_highlight_speed.py` — รอ qa-tester
  - QA T38 (2026-12-24): ผ่าน — unittest ทั้งชุด 2874 (OK, skipped=5), import ผ่าน; เพิ่ม tests/test_t38_qa_extra.py 6 เคส (fuzz 3,000 กรณี seed คงที่เทียบ tag_ranges กับแบบเดิม, ขอบชุด 2,000 index, emoji 2,000 บรรทัด < 0.5 s, ผ่าน poll จริงของ editor รวมแก้ข้อความ, สี/priority); ยังไม่ได้รัน Robot
- [x] T39: Export Excel ตั้ง `number_format`/`border` ทีละเซลล์ช้า (perf ข้อ 3)
  - ที่: ~11456-11463
  - แก้: cache style ต่อ (number_format, border) ใช้ซ้ำ ผลไฟล์ต้องเหมือนเดิม (ทดลองแล้ว `styles.xml` + `sheet1.xml` ตรงกันทุกไบต์, ขั้น style 3.9 s → 0.4 s)
  - test: export ด้วยโค้ดใหม่เทียบกับผลแบบเดิม (เปิด xlsx เทียบ number_format/border ทุกเซลล์ + XML ของชีต) บนชนิดข้อมูลผสม (int, float, date, datetime, str, None, ค่าขึ้นต้น `=`)
  - developer (2026-12-24): เพิ่ม `style_export_cells` (cache `_style` ต่อ style ตั้งต้น + number_format, มี fallback ทีละเซลล์); ขั้น style 10k×10 2.0-3.2 s → 0.2-0.4 s, export ทั้งงาน 10k 5.04 → 2.73 s, 100k 50.1 → 26.9 s; test `tests/test_t39_export_style_cache.py` + test ที่เกี่ยวกับ export 376 ผ่าน — รอ qa-tester
  - QA T39 (2026-12-24): ผ่าน — unittest ทั้งชุด 2882 (OK, skipped=5), import ผ่าน; เพิ่ม tests/test_t39_qa_extra.py 3 เคส (ค่าทุกชนิดสลับกัน + ชีต Failed/Skipped/No Data/อ่านใหม่, style ตั้งต้นสุ่ม 40 seed เทียบลูปเดิมทุก attribute + ทุก part ใน xlsx); ไม่ได้เปิดด้วย Excel จริง, ไม่ได้รัน Robot

### Round 27 (เลื่อน)
- กลุ่ม D (D1–D4, AC-33..AC-39) ดู `docs/spec.md`; 🟢 6 ข้อใน `docs/review.md`
- จากผลตรวจ 2026-12-24: Load Excel/Reset Parameter dialog ช้าเมื่อค่าหลายพัน (checkbox ต่อค่า; หน้าตาจะเปลี่ยน); บรรทัด SQL เดียวยาวมากยังไฮไลต์ช้า; Export CSV บน main thread (100k ค้าง 3.3 s); Export Excel write-only ตาม FIX_PLAN 11.4 (100k ใช้ 1.3 GB); Y1 auto-sync timer ผูก dialog ของ Excel tool; Y2 Stop ไม่หยุด Tables; Y3 Connect บน main thread (Oracle ค้างถึง 20 s); Y4 `*.tmp.xlsx` ค้างเมื่อปิดระหว่าง export; Y5 handoff ไม่ปิด pipe handle เมื่อ error ติดกัน
- [x] Robot case ของ T35: `robot_tests/testcases/08_startup_log.robot` (R26_T35_1) + 4 keyword ใหม่ใน DBConnectorLibrary.py — ผ่าน; Robot ชุดเต็มหลัง T37–T39: 53/53 ผ่าน (WARN 54 ครั้งเป็น `PostgreSQL socket timeout not cleared` จาก fake SQLite connection)
