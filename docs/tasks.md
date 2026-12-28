# Tasks — database_connect_gui

> งานที่เสร็จแล้วถูกลบออกจากไฟล์นี้เพื่อลด token ตามคำสั่งผู้ใช้ — ดูย้อนหลังได้จาก git history (Round 1–15: `git show ef6d896:docs/<file>`, Round 16: `git show 1373c92:docs/<file>`, Round 17: `git show b790c74:docs/<file>`, Round 18: `git show 356eab5:docs/<file>`, Round 19: `git show ce76624:docs/<file>`, Round 20–21: `git show 5604d6e:docs/<file>`, Review 15–17 Dec W1–W18: `git show d35d6eb:docs/<file>`, W19–W20: `git show daf14a3:docs/<file>`, W21 + Refactor handoff glue: `git show 394427a:docs/<file>`, Round 24: `git show 2dbef2a:docs/<file>`, Round 25: `git show 45f5e94:docs/<file>`, Round 26: `git show 6edc0d8:docs/<file>`, T36–T39: `git show fe64c17:docs/<file>`, Round 27 (T40–T44): `git show dd313f3:docs/<file>`, R1–R3: `git show 5cb8941:docs/<file>`, S1 + R4: `git show 704c8ef:docs/<file>`)

## งานเปิด

### ลำดับงาน (ผู้ใช้สั่ง "ทำให้หมด" 2026-12-25)
ผู้ใช้ยืนยันเป้าหมาย X1–X5 แล้ว (2026-12-25) ลำดับ: X1, X2, X5, X4, X3
Refactor D1–D4: ผู้ใช้สั่งเลื่อนออกจากรอบนี้ (2026-12-25) ไม่ต้องทำ
- [x] X1: Export CSV ข้อมูลใหญ่ไม่ทำหน้าจอค้าง (เดิม 100k แถวค้าง 3.3 s)
  - Baseline (a9eab33): 500k×10 ค้าง 6.75 s, 100k×20 ค้าง 2.6–3.5 s
  - เป้าหมาย: ค้าง ≤ 0.5 s ที่ 500k×10, เวลารวมช้าลง ≤ 10%, ไฟล์เหมือนเดิมทุก byte; ล็อกปุ่ม + แสดงสถานะระหว่าง export; เขียน temp แล้ว replace
- [x] X2: Export Excel ข้อมูลใหญ่ใช้หน่วยความจำน้อยลง (เดิม 100k แถว 1.3 GB) ผลในไฟล์ต้องเหมือนเดิม
  - ผู้ใช้ตัดสินใจ (2026-12-25): ถ้า error ระหว่างเขียนชีต ชีต Failed เหลือแค่ข้อความ error ไม่เก็บข้อมูลที่เขียนค้าง (เปลี่ยนจากเดิม) ชีตของงานที่สำเร็จไม่เปลี่ยน
  - ใช้ `tests/test_x2_export_excel_characterization.py` เช็คผล ค่าคาดหวังของชีต Failed ที่มีข้อมูลค้าง (`QuirkTests`) ให้ qa-tester แก้ตามการตัดสินใจนี้
  - Baseline: 100k×20 RAM เพิ่ม 883 MB, 45–57 s; 100k×10 452 MB, 22–23 s
  - เป้าหมาย: RAM เพิ่ม ≤ 100 MB ที่ 100k×20, ช้าลง ≤ 20%, ค่าและรูปแบบทุกเซลล์เหมือนเดิม; ระวัง error กลางชีต, ชีต Skipped/Failed/ว่าง, Stop, การแปลงค่า `time` ของ pandas
  - ผลวัด 2026-12-25 (เครื่องไม่ว่างสนิท คลาดได้ราว ±15%): X2 100k×20 +7% RAM 29 MB; 100k×10 +19% RAM 15 MB | X1 500k×10 ค้าง 0.54 s (เป้า 0.5), เวลา 9.4→13.2 s (+40%) ผู้ใช้ยอมรับตามนี้ (2026-12-25)
- [x] X3: ไฮไลต์ SQL บรรทัดเดียวที่ยาวมากไม่ช้า สีต้องเหมือนเดิม รวมแก้บั๊กเดิม: สี SQL หายเมื่อใส่ข้อความเดิมซ้ำภายในรอบตรวจ 120 ms (`_poll_line_numbers`) ผู้ใช้สั่งให้แก้ (2026-12-25) ผู้ใช้ยอมรับผลความเร็ว (2026-12-27): 40k ไฮไลต์+วาด ~2.6 s ไม่ถึงเป้า 0.5 s เพราะ Tk วาดบรรทัดเปล่าก็เกินแล้ว เหลือให้ qa ยืนยันการทำงาน
  - Baseline บรรทัดเดียว 40k ตัวอักษร: ไฮไลต์+วาด 1.4 s, เลื่อน caret 17 s; 100k: 6.3 s, > 150 s
  - เป้าหมาย: 40k ไฮไลต์+วาด ≤ 0.5 s, caret ≤ 2 s; 100k ขึ้นไปไม่รับประกันเพราะข้อจำกัดของ Tk; ใส่สีเฉพาะช่วงที่มองเห็นเมื่อบรรทัดยาวเกิน ~5k
  - แก้บั๊ก qa 3 ข้อแล้ว (performance-engineer รอ qa-tester): หาบรรทัดยาวแบบเชิงเส้น, poll ใช้กล่อง SQL หลักตัวเดิมตลอด, วาดเลขบรรทัดใหม่เมื่อข้อความเปลี่ยน; test ที่เกี่ยวข้อง 42 + 394 ผ่าน
- [x] X4: dialog Load Excel / Reset Parameter เร็วเมื่อมีค่าหลายพัน (หน้าตาคงเดิม จึงไม่ต้องทำภาพร่าง)
  - Baseline: 5,000 ค่า เปิด 10–27 s, Select All 2–3 s, Confirm 32 s; 10,000 ค่าใกล้เพดาน USER objects ของ Windows
  - บั๊กเดิม: เห็นค่าได้แค่ ~1,490 ค่าแรก (เพดานพิกัด 32,767 px ของ Tk) รอผู้ใช้ยืนยันบนจอจริง
  - เป้าหมาย: 10,000 ค่า เปิด/ค้นหา/Select All/ปิด ≤ 1 s ในส่วนรายการค่า และเห็นครบทุกค่า; ใช้ checkbox ชุดเดียวซ้ำตอนเลื่อน
  - คงไว้: แถวค่าเป็น `tk.Checkbutton` ที่ `text` เป็นค่าและมี `variable`, ช่องค้นหา `ttk.Entry` ใน panel เดียวกับ Select All, ข้อความปุ่มเดิม; หลังแก้ให้ qa-tester เพิ่ม test เลื่อน/เห็นครบ/สถานะติ๊กหลังเลื่อน
  - ทำแล้ว (performance-engineer รอ qa-tester): `ValueCheckList` เกิน 60 ค่าใช้ checkbox เท่าที่เต็มจอ (60 ค่าลงมาเหมือนเดิม); Selected values ใส่ Listbox ครั้งเดียว
  - 3,000 ค่า เดิม: เปิด 22 s, ค้นหา 6-22 s, Select All 5 s, ปิด 6-8 s | 10,000 ค่า หลังแก้: เปิด 1.3 s (reset) / 2.2 s (load, รวมเปิดครั้งแรกของ dialog เปล่า ~0.9 s และอ่าน Excel ~0.55 s), ค้นหา <= 0.2 s, Select All 0.15 / 0.6-0.9 s, ปิด <= 0.15 s
  - B2 Low-1 แก้แล้ว: marker เลือกอักขระที่ template ไม่ได้ใช้ (test `test_b2_template_holding_the_marker_characters`); test ที่เกี่ยวข้อง 636 + D2/D3 47 ผ่าน
  - แก้บั๊ก qa รอบที่ 1 (รอ qa-tester ตรวจซ้ำ): checkbox ที่เหลือจากรายการยาวกว่าถูกซ่อนเมื่อผลค้นหาน้อยกว่าจำนวนแถว (เดิม IndexError แถวค้าง ติ๊กผิดค่า); test ที่เกี่ยวข้อง 722 ผ่าน
  - รอตรวจมือ: X4 บนจอจริง — โหลด 10,000 ค่าใน Load Excel และ Reset Parameter แล้วเลื่อนด้วยล้อเมาส์ (ชี้บนแถว checkbox) และลาก scrollbar ถึงค่าสุดท้าย; เปิด/ค้นหา/Select All/ปิด ไม่หน่วง; หน้าตาเหมือนเดิม
- [x] B1: ค่าจาก Excel ที่มีขึ้นบรรทัดใหม่หรือ `*/` ต้องไม่หลุดออกจาก comment (บั๊กก่อน X5; ผู้ใช้สั่งแก้ 2026-12-25) ทำพร้อม 🟢 2 ข้อของ X5 (`fit_sql_values`: scanner อ่าน quote ต่างจาก DB, `'` ใน double quote) หลัง qa X5 จบ
- [x] B2: placeholder ที่อยู่ในค่าของ parameter อื่นต้องไม่ถูกแทนซ้ำ (`_render_sql_template`, บั๊กเดิม; ผู้ใช้สั่งแก้ 2026-12-25) ทำพร้อม 🟢 จากการตรวจซ้ำ: MySQL `--` ไม่เว้นวรรค / `/*!` / `/*+`, `]]` ใน SQL Server หลัง qa X5+B1 จบ
  - ทำแล้ว (รอ qa-tester): แทนค่าเป็น marker แล้วเติมพร้อมกันตอนท้าย; MySQL `--x` `/*!` `/*+` นับเป็น comment; `]]` ของ SQL Server; เอา expected failure "รอ B2" ออก (979 test ที่เกี่ยวข้องผ่าน)
  - ทำแล้ว (รอ qa-tester, พร้อม X5 รอบแก้ที่ 1): ใน comment ค่าเป็นบรรทัดเดียว CR/LF เป็นช่องว่าง และแยก `*/` `/*`; นอก comment ค่าไม่เปลี่ยน; list คงบรรทัดเดียวเมื่อมี `--` หรือ `#` ก่อนหน้าในบรรทัด (972 test ที่เกี่ยวข้องผ่าน)
- [x] X5: IN list ที่แอปสร้างขึ้นบรรทัดใหม่ทุก 100 ค่า (ผู้ใช้อนุมัติ)
  - ไม่เกิน 100 ค่า: ข้อความ SQL เหมือนเดิมทุกตัวอักษร; เกิน 100: ผล query เท่าเดิม, เปิด Job/Script เดิมและที่บันทึกใหม่แล้วตรวจจับ/แก้/Reset IN list ได้เหมือนเดิม
  - วัดเวลา Confirm ที่ 5,000 ค่า เทียบ baseline 32 s
  - 🔴 ต้องกัน: placeholder ในคอมเมนต์ `--` (เช่น `-- was IN ({ACC})`) ห้ามได้ค่าที่ขึ้นบรรทัดใหม่ ไม่อย่างนั้นค่าหลุดจากคอมเมนต์มาเป็น SQL (test: `test_x5_placeholder_in_a_line_comment_stays_in_the_comment`)
  - ขอบเขต: `_format_excel_sql_values`, `_reset_parameter_value`, `_reset_sql_in_lists`; ไม่รวม `format_sql_value_list` (`{TABLE_...}`) เพราะไม่ได้มาจากสอง dialog นี้
  - ทำแล้ว (developer รอ qa-tester): helper `join_sql_values` / `fit_sql_values` ใน `sql_reset.py`; `_render_sql_template` คงบรรทัดเดียวเมื่อค่าลงในคอมเมนต์ / string; Confirm 5,000 ค่า 37.4 -> 15-17 s (ที่เหลือคือ `dialog.destroy()` ของ checkbox = X4)
  - test: `tests/test_x4_x5_value_dialogs_characterization.py` (42 ข้อ ผ่านกับโค้ดเดิม; เปิด dialog จริง ห้ามรันพร้อม Robot)
- [x] S2 จุดเล็ก: Y1, Y4, Y5 และ 🟢 ใน `docs/review.md` ที่แก้ได้โดยพฤติกรรมที่ผู้ใช้เห็นไม่เปลี่ยน (หรือเป็นการแก้บั๊กชัดเจน) พร้อม test; ข้อที่ต้องตัดสินใจ, เป็น refactor, หรือเสี่ยงสูง ให้ข้ามและรายงาน
  - เพิ่ม: `format_db_value` พังกับ `np.float64` (ผล query จริงไม่เจอ กันไว้): ใช้ `float.__repr__(value)` + test `1.5`, `1e20`, `inf`
  - ถามผู้ใช้ก่อน: Tables โหมดฐานเดียวไม่ข้าม schema ระบบ `sys` ตัวเล็ก (โหมดทุกฐานข้าม)
  - ทำแล้ว (developer รอ qa-tester, test: `tests/test_s2_small_items.py`): np.float64; path ใน "kept at" ไม่มี `\\?\`; SE_DACL_PROTECTED; README openpyxl; หยุดบันทึกกลางชีตตอนปิด; ปิดตอนไฟล์ถูกล็อก เก็บ tmp ไว้และ log path; ค่าเริ่มต้น `_excel_export`; ซ่อน Toplevel ตอนปิด; log เมื่อ CSV ไม่หยุดใน 5 s; Stop ไม่บันทึก workbook ที่จะทิ้ง; SELECT PostgreSQL ที่ connection หลุดไม่กลับเข้า pool; warning socket ปิดแล้ว; Connect เมื่อสร้าง thread ไม่ได้; ป้าย Connecting สีส้ม; `sql_template` ไม่ใช่ str; Y5
  - ข้าม: Y1 (timer อยู่ใน Smart Table Data Manager ที่เปิดจาก UI ไม่ได้ รอตัดสินใจลบ/แตก), Y4 (ปิดแล้วใน X2), และ 🟢 ที่ต้องตัดสินใจ / refactor / กระทบแค่ test (รายละเอียดในรายงานส่งงาน)
- [ ] ท้ายสุด: กลุ่ม D (D1–D4) มี characterization test ก่อนทุกข้อ
  - test เขียนแล้ว: `tests/test_d1_*`, `test_d2_*`, `test_d3_*`, `test_d4_*` (78 ข้อ: ผ่าน 75, expected failure 3 รอ D2/D4 ให้ qa-tester เอาเครื่องหมายออกตอนทดสอบ)
  - ลำดับที่เสนอ: D4, D3, D2, D1 (D1 เสี่ยงสุด: closure ใน `__init__` แชร์ตัวแปรข้ามพื้นที่ UI, hook ของ log ต้องติดก่อน flush และก่อนโหลด profile)
  - ต้องให้ผู้ใช้ตัดสินใจก่อนเริ่ม: (1) test เดิมราว 20 ไฟล์อ่าน source หรือดึง closure ด้วยชื่อ จะ fail แม้พฤติกรรมไม่เปลี่ยน ขัด AC-35: ให้ qa-tester แก้ test ก่อน หรือคงชื่อ closure (2) Smart Table Data Manager (`load_table_data_dialog`) ไม่มีทางเปิดจาก UI: ลบหรือแตก (3) ค่าเริ่มต้นของ state handoff ก่อน start (AC-39) อยู่ที่ class หรือ host
  - รายชื่อ test ที่ผูกกับ source: D1 = r11_connection_target_snapshot, r15_run_all_and_polls, r16_stop_lines, r26_t35_startup_logs, running_banner, run_entry_block, r3_script_groups_io, r26_t23_attr_defaults; D2/D3 = r26_t30_mapping_regex, r26_u2_mapping_saved, r26_b5_literal_db_type, r2_reset_parameter, r2_reset_parameter_qa, r15_reset_template_sync, r26_u3_in_labels, r25_t5_qa_extra, r3_script_groups_io, bugfix_c3, r2_oracle_slash, run_entry_block; D4 = handoff_gui_split

### รอผู้ใช้
- ตรวจมือ AC-62 และ AC-75 (ขั้นตอนใน `docs/spec.md`)

### งานเลื่อน (ยังไม่กำหนดรอบ)
- กลุ่ม D (D1–D4, AC-33..AC-39) ดู `docs/spec.md`; 🟢 ที่เหลือใน `docs/review.md`
- จากผลตรวจ 2026-12-24: Load Excel/Reset Parameter dialog ช้าเมื่อค่าหลายพัน (checkbox ต่อค่า; หน้าตาจะเปลี่ยน); บรรทัด SQL เดียวยาวมากยังไฮไลต์ช้า; Export CSV บน main thread (100k ค้าง 3.3 s); Export Excel write-only ตาม FIX_PLAN 11.4 (100k ใช้ 1.3 GB); Y1 auto-sync timer ผูก dialog ของ Excel tool; Y4 `*.tmp.xlsx` ค้างเมื่อปิดระหว่าง export; Y5 handoff ไม่ปิด pipe handle เมื่อ error ติดกัน
