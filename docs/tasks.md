# Tasks — database_connect_gui

> งานที่เสร็จแล้วถูกลบออกจากไฟล์นี้เพื่อลด token ตามคำสั่งผู้ใช้ — ดูย้อนหลังได้จาก git history (Round 1–15: `git show ef6d896:docs/<file>`, Round 16: `git show 1373c92:docs/<file>`, Round 17: `git show b790c74:docs/<file>`, Round 18: `git show 356eab5:docs/<file>`, Round 19: `git show ce76624:docs/<file>`, Round 20–21: `git show 5604d6e:docs/<file>`, Review 15–17 Dec W1–W18: `git show d35d6eb:docs/<file>`, W19–W20: `git show daf14a3:docs/<file>`, W21 + Refactor handoff glue: `git show 394427a:docs/<file>`, Round 24: `git show 2dbef2a:docs/<file>`, Round 25: `git show 45f5e94:docs/<file>`, Round 26: `git show 6edc0d8:docs/<file>`, T36–T39: `git show fe64c17:docs/<file>`, Round 27 (T40–T44): `git show dd313f3:docs/<file>`, R1–R3: `git show 5cb8941:docs/<file>`, S1 + R4: `git show 704c8ef:docs/<file>`, X1–X5 + B1 + B2 + S2: `git show 5f2df13:docs/<file>`)

## งานเปิด

- [ ] (เลื่อน ยังไม่กำหนดรอบ) กลุ่ม D (D1–D4) มี characterization test ก่อนทุกข้อ
  - test เขียนแล้ว: `tests/test_d1_*`, `test_d2_*`, `test_d3_*`, `test_d4_*` (78 ข้อ: ผ่าน 75, expected failure 3 รอ D2/D4 ให้ qa-tester เอาเครื่องหมายออกตอนทดสอบ)
  - ลำดับที่เสนอ: D4, D3, D2, D1 (D1 เสี่ยงสุด: closure ใน `__init__` แชร์ตัวแปรข้ามพื้นที่ UI, hook ของ log ต้องติดก่อน flush และก่อนโหลด profile)
  - ต้องให้ผู้ใช้ตัดสินใจก่อนเริ่ม: (1) test เดิมราว 20 ไฟล์อ่าน source หรือดึง closure ด้วยชื่อ จะ fail แม้พฤติกรรมไม่เปลี่ยน ขัด AC-35: ให้ qa-tester แก้ test ก่อน หรือคงชื่อ closure (2) Smart Table Data Manager (`load_table_data_dialog`) ไม่มีทางเปิดจาก UI: ลบหรือแตก (3) ค่าเริ่มต้นของ state handoff ก่อน start (AC-39) อยู่ที่ class หรือ host
  - รายชื่อ test ที่ผูกกับ source: D1 = r11_connection_target_snapshot, r15_run_all_and_polls, r16_stop_lines, r26_t35_startup_logs, running_banner, run_entry_block, r3_script_groups_io, r26_t23_attr_defaults; D2/D3 = r26_t30_mapping_regex, r26_u2_mapping_saved, r26_b5_literal_db_type, r2_reset_parameter, r2_reset_parameter_qa, r15_reset_template_sync, r26_u3_in_labels, r25_t5_qa_extra, r3_script_groups_io, bugfix_c3, r2_oracle_slash, run_entry_block; D4 = handoff_gui_split

### ยังไม่แก้ (ต้องให้ผู้ใช้สั่งก่อน)
- MySQL: placeholder ใน comment `#` ถูกตัวแยกคำสั่งมองไม่เป็น comment ค่าอย่าง `x; DROP TABLE t; --` จึงกลายเป็นคำสั่งที่รันได้ (แนะนำให้แก้ก่อน)
- `{TABLE_...}`: ค่าจาก Excel ยังถูกแทนซ้อนได้
- Export CSV: ค่าที่ขึ้นต้นด้วย `=` `+` `-` `@` อาจถูก Excel รันเป็นสูตร
- Export Excel: หัวคอลัมน์ `=` ในผลว่างเป็นสูตร; emoji ครึ่งตัว และ `time` ที่มี timezone ทำ export ล้ม; ข้อความ `#N/A` เป็นเซลล์ error
- Load Excel: ข้อความ `NULL` / `NA` / `N/A` / `None` / `nan` ถูกตัดทิ้ง; IN list เกิน 1,000 ค่าใช้กับ Oracle ไม่ได้
- ต้องถามผู้ใช้: Tables โหมดฐานเดียวไม่ข้าม schema ระบบ `sys` ตัวเล็ก (โหมดทุกฐานข้าม)
- Y1: auto-sync timer อยู่ใน Smart Table Data Manager ที่เปิดจาก UI ไม่ได้ (รอตัดสินใจลบหรือแตก)
- 🟢 ใน `docs/review.md`
