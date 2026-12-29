# Tasks — database_connect_gui

> งานที่เสร็จแล้วถูกลบออกจากไฟล์นี้เพื่อลด token ตามคำสั่งผู้ใช้ — ดูย้อนหลังได้จาก git history (Round 1–15: `git show ef6d896:docs/<file>`, Round 16: `git show 1373c92:docs/<file>`, Round 17: `git show b790c74:docs/<file>`, Round 18: `git show 356eab5:docs/<file>`, Round 19: `git show ce76624:docs/<file>`, Round 20–21: `git show 5604d6e:docs/<file>`, Review 15–17 Dec W1–W18: `git show d35d6eb:docs/<file>`, W19–W20: `git show daf14a3:docs/<file>`, W21 + Refactor handoff glue: `git show 394427a:docs/<file>`, Round 24: `git show 2dbef2a:docs/<file>`, Round 25: `git show 45f5e94:docs/<file>`, Round 26: `git show 6edc0d8:docs/<file>`, T36–T39: `git show fe64c17:docs/<file>`, Round 27 (T40–T44): `git show dd313f3:docs/<file>`, R1–R3: `git show 5cb8941:docs/<file>`, S1 + R4: `git show 704c8ef:docs/<file>`, X1–X5 + B1 + B2 + S2: `git show 5f2df13:docs/<file>`)

## งานเปิด

- [x] กลุ่ม D (D1–D4) เสร็จแล้ว (2026-12-29) รอ commit
  - characterization test: tests/test_d1_* ถึง test_d4_*
  - ลำดับที่เสนอ: D4, D3, D2, D1 (D1 เสี่ยงสุด: closure ใน `__init__` แชร์ตัวแปรข้ามพื้นที่ UI, hook ของ log ต้องติดก่อน flush และก่อนโหลด profile)
  - ต้องให้ผู้ใช้ตัดสินใจก่อนเริ่ม: (1) test เดิมราว 20 ไฟล์อ่าน source หรือดึง closure ด้วยชื่อ จะ fail แม้พฤติกรรมไม่เปลี่ยน ขัด AC-35: ให้ qa-tester แก้ test ก่อน หรือคงชื่อ closure (2) Smart Table Data Manager (`load_table_data_dialog`) ไม่มีทางเปิดจาก UI: ลบหรือแตก (3) ค่าเริ่มต้นของ state handoff ก่อน start (AC-39) อยู่ที่ class หรือ host
  - รายชื่อ test ที่ผูกกับ source: D1 = r11_connection_target_snapshot, r15_run_all_and_polls, r16_stop_lines, r26_t35_startup_logs, running_banner, run_entry_block, r3_script_groups_io, r26_t23_attr_defaults; D2/D3 = r26_t30_mapping_regex, r26_u2_mapping_saved, r26_b5_literal_db_type, r2_reset_parameter, r2_reset_parameter_qa, r15_reset_template_sync, r26_u3_in_labels, r25_t5_qa_extra, r3_script_groups_io, bugfix_c3, r2_oracle_slash, run_entry_block; D4 = handoff_gui_split

### รอบ 2026-12-28 (ผู้ใช้สั่ง "ทำให้หมดเลยที่อยู่ในด็อก ถ้าไหนทำพร้อมกันได้ก็ทำเลย")
ลำดับ: B3, B4, B5, B6, S3, กลุ่ม D (ท้ายสุด)
- [x] B3: MySQL comment `#` ต้องนับเป็น comment ในการแยก/จำแนกคำสั่งและตอนแทนค่า ค่าที่ลงใน comment ห้ามกลายเป็นคำสั่ง; db อื่นผลเหมือนเดิม (`#` ใน string/identifier และ `#temp` ของ SQL Server ไม่ใช่ comment)
- [x] B4: `{TABLE_...}` ค่าที่มี placeholder ของตัวอื่นต้องไม่ถูกแทนซ้อน
  - เพิ่ม: ทุกฐานข้อมูล ค่า {TABLE_...} ที่มีขึ้นบรรทัดใหม่ซึ่งลงใน comment `--` ต้องไม่หลุดออกมาเป็นคำสั่ง (developer B3 พบ) ; ครอบคลุมปุ่ม Run ใน editor ที่ส่งแค่ {name, query} ด้วย
- [x] B5: Export Excel ไม่ล้ม/ไม่เพี้ยน: หัวคอลัมน์ `=` ในผลว่างต้องเป็นข้อความ, ครึ่ง surrogate, `time` มี timezone, ข้อความ `#N/A` ต้องเป็นข้อความ; ค่าอื่นเหมือนเดิม
- [x] B6: IN list เกิน 1,000 ค่าบน Oracle ต้องรันได้ (รวม NOT IN) ผล query เท่าเดิม; db อื่นและไม่เกิน 1,000 ข้อความ SQL เหมือนเดิม
- [x] S3: Tables โหมดฐานเดียวข้าม schema `sys` แบบโหมดทุกฐาน และ 🟢 ใน `docs/review.md`
- [x] B7: กันสูตรใน Export CSV — ถูกถอดแล้วใน B9 ตามคำสั่งผู้ใช้
- [x] B8: Load Excel เก็บข้อความ NULL / NA / N/A / None / nan เป็นค่า ตัดเฉพาะเซลล์ว่างจริง ผู้ใช้เลือก (2026-12-28)
- [x] S4: ลบ Smart Table Data Manager (`load_table_data_dialog`) ที่เปิดจาก UI ไม่ได้ พร้อม timer (ปิด Y1) ผู้ใช้เลือกลบ (2026-12-28) ทำก่อนกลุ่ม D
- กลุ่ม D: ผู้ใช้เลือก (2026-12-28) ให้ qa-tester แก้ test ที่ผูกกับชื่อภายในก่อน แล้วค่อย refactor
- [x] D4: contract `HandoffHost` (typing.Protocol) และค่าเริ่มต้น state `_handoff_*` บน `HandoffGlueMixin` (AC-35, AC-38, AC-39) 2 ข้อใน `tests/test_d4_*` ออก
- [x] D3: helper เดียวสำหรับช่องค้นหา (debounce) และรายการค่าแบบ canvas ของ Reset Parameter / Load Excel (AC-35, AC-37)
- [x] D2: แตก `load_excel_template_dialog`, `export_jobs_to_excel`, `show_script_groups_dialog`, `show_reset_parameter_dialog`, `list_tables` เป็น class/เมธอดย่อยใน `database_connect_gui.py` ผลลัพธ์เดิม ไม่มีส่วนใดเยื้องเกิน 8 ระดับ (AC-35, AC-36); โค้ดเสร็จ รอ qa-tester ทดสอบและเอา expected failure 1 ข้อใน `tests/test_d2_*` ออก
- [x] D1: แตก `DatabaseConnectorGUI.__init__` เป็นเมธอด `_build_*()` หน้าจอ ลำดับเริ่มโปรแกรม และพฤติกรรมเดิม (AC-33, AC-34, AC-35); qa ผ่าน (unit เฉพาะส่วน + Robot 58/58)

- [x] R1: `_render_sql_template` ต้องส่งชนิดฐานข้อมูลให้ตัวอ่าน SQL เมื่อ template มี `\` ด้วย (หรือทุกครั้ง) บน MySQL: `id IN (...)` หลัง `'it\'s'` ต้องแทนค่าได้ และ Auto WHERE กับ `'C:\' -- '` ต้องไม่ใส่เงื่อนไขลงใน string; ฐานอื่นผลเท่าเดิม
- [x] R2: Export Excel ไม่ล้มเมื่อค่าหรือหัวคอลัมน์มี U+FFFE / U+FFFF (จัดการแบบเดียวกับ surrogate)
- [x] R3: ข้อความ error ไม่อ้าง table data dialog ที่ลบแล้ว และไม่ import `STR_NA_VALUES` จาก `pandas._libs` แบบที่ทำให้เปิดแอปไม่ได้ถ้าชื่อหายไป ผล Load Excel เท่าเดิม

- [x] B9: ถอด B7 ตามคำสั่งผู้ใช้ (2026-12-29): Export CSV ต้องเขียนค่าและหัวคอลัมน์ตามข้อมูลจากฐานข้อมูล ไม่เติม `'` หรือแก้อักขระใด (เท่าพฤติกรรมที่ HEAD)

- [x] B10: ผู้ใช้สั่ง (2026-12-29) ไฟล์ Export (Excel และ CSV ทุกเส้นทาง) ต้องตรงกับข้อมูลจากฐานข้อมูล
  - Excel: ทุกเซลล์ข้อมูลเป็น text (ชนิด string + number format `@`) ห้ามเป็น General / Number / Date; เลข 0 นำหน้า, ทศนิยมท้าย (`1.50`), เลขยาว ต้องครบ
  - ค่าเวลาคง microsecond และ timezone; NULL เป็นช่องว่าง ไม่ใช่ `[NULL]` (ตาราง result บนหน้าจอคงเดิม)
  - CSV: ค่าเป็นข้อความตามฐานข้อมูล ไม่เติมหรือห่ออะไร (CSV ไม่มี format)
  - ข้อจำกัดของไฟล์ Excel (อักขระควบคุม, U+FFFE, เกิน 32,767 ตัว, เกิน 1,048,576 แถว) คงการจัดการเดิมและเตือนใน log

- [x] B11: ผู้ใช้สั่ง (2026-12-29) ไฟล์ Export (Excel + CSV) เขียน json/jsonb, array ของ PostgreSQL, interval และ MySQL TIME ตามรูปข้อความของฐานข้อมูล
  - json/jsonb เป็น JSON; array เป็นรูป `{a,b}` (แยกจาก json ด้วย type ของคอลัมน์จาก cursor); interval / TIME ตามรูปของฐานข้อมูล รวมค่าติดลบและเกิน 24 ชม.
  - ส่วนที่กู้รูปเดิมแบบแน่นอนไม่ได้ ไม่เดา ให้รายงาน; ตาราง result บนหน้าจอคงเดิม

### งานถัดไป (ผู้ใช้สั่ง 2026-12-29 ทำหลัง commit รอบนี้)

- [x] B12: Load Excel ต้องได้ค่าตามเซลล์: ข้อความ `00123` ยังเป็น `00123`, เลขข้อความ 17 หลักครบทุกหลักแม้คอลัมน์มีเซลล์ว่างหรือ NULL/NA
- [ ] B13: Export จาก Oracle (INTERVAL, JSON, TIMESTAMP WITH TIME ZONE) และ PostgreSQL (inet ที่มี mask ได้ค่าผิด, composite, point, multirange, int2vector, bytea) ตรงรูปของฐานข้อมูล (🟠 ใน `docs/review.md`)

ผู้ใช้ให้คงไว้ (2026-12-29): เซลล์ TRUE/FALSE ในคอลัมน์ที่มีเซลล์ว่าง, NA หรือตัวเลข ได้ `1`/`0` ใน Load Excel

ผู้ใช้รับรูปเวลาที่เติม `.000` ในไฟล์ Export แล้ว และให้คง Tables บน Oracle ตามเดิม (2026-12-29)

### ยังไม่แก้ (ต้องให้ผู้ใช้สั่งก่อน)

- Export CSV: ค่าที่ขึ้นต้นด้วย `=` `+` `-` `@` Excel อาจรันเป็นสูตรตอนเปิดไฟล์ ผู้ใช้สั่งไม่ให้แก้ค่า (2026-12-29)

- ผู้ใช้สั่งไม่แก้ (2026-12-29): Tables โหมดฐานเดียวบน Oracle เทียบชื่อ schema ระบบ (`SYSTEM`, `XDB`, `MDSYS`) แบบตัวใหญ่ ถ้า inspector คืนตัวเล็กจะยังแสดง (อนุมานจากโค้ด)
- 🟢 ใน `docs/review.md`
