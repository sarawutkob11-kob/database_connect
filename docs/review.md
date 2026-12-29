# Code Review — 2026-12-29 (B3–B12, R1–R3, S3, S4, D1–D4)

## สรุป
ผ่าน (ไม่มี 🔴 เปิด) — 🔴 0, 🟠 2, 🟡 3, 🟢 18 (นับเฉพาะข้อที่ยังเปิด รวม 🟢 9 ข้อที่ค้างจากรอบก่อนหน้า B3)

วิธีตรวจ รอบ B3–B8, S3, S4, D1–D4: เทียบ `git diff HEAD` และเทียบโค้ดเก่ากับใหม่ทีละ dialog / `__init__` / Tables / Export (D1–D4), อ่านสิ่งที่เปลี่ยนใน test เดิมบางไฟล์ (ไฟล์ที่เหลือเทียบแค่รายชื่อ test), ทดลองฟังก์ชันจริงด้วยสคริปต์, รัน test ใหม่ B3–B8 + S3 = 123 ข้อผ่าน. ไม่ได้รัน test ทั้งชุด, Robot หรือฐานข้อมูลจริง

วิธีตรวจ รอบ R1–R3, B9–B11: อ่านโค้ดที่เปลี่ยน, ทดลอง render / export ด้วยสคริปต์ผ่านตัวแปลงจริงของ pg8000 / PyMySQL และ object ที่ python-oracledb คืน, รัน 3 ไฟล์ test ของงานนี้ = 54 ข้อผ่าน. ไม่ได้รัน test ทั้งชุด, Robot หรือฐานข้อมูลจริง. R1–R3, B9, B10 ผ่านเกณฑ์ใน docs/tasks.md; B11 ผ่านสำหรับ PostgreSQL json/array/interval และ MySQL TIME แต่ยังไม่ครอบคลุม Oracle (ข้อ 🟠)

ไม่พบพฤติกรรมที่เปลี่ยนจากการแตกโค้ด D1–D4. S4 ลบเฉพาะโค้ดที่ไม่มีทางเรียก (ตรวจผู้เรียกในไฟล์เดิมแล้ว)

วิธีตรวจ รอบ B12 (งานเล็ก): เทียบ `git diff HEAD`, รันตัวอ่านเดิม (HEAD) กับตัวใหม่บน workbook ชั่วคราว 22 แบบ และวัดเวลา. ไม่ได้รัน test ซ้ำ (developer รายงาน 162 + 407 OK) และไม่ได้ทดลองไฟล์ .xls. ยังเข้าเงื่อนไขงานเล็ก

วิธีตรวจซ้ำ B12 (2026-12-29): อ่านโค้ดที่แก้, ทดลองหัวคอลัมน์ 19 แบบ (ตัวเลข, TRUE/FALSE, ซ้ำ, ว่าง, วันที่, error) บน workbook ชั่วคราว ได้ค่าตามเซลล์ครบ และผลเท่ากันทั้งเมื่อใช้และไม่ใช้ cache, วัดเวลา, รัน test หัวคอลัมน์ตัวเลข 1 ข้อผ่าน. ไม่ได้รัน test ที่เปิดหน้าต่าง (developer รายงาน 163 + 176 OK) และไม่ได้ทดลองไฟล์ .xls (ดูแค่ว่า signature ของตัวอ่าน .xls ใน pandas ตรงกัน)

## 🔴 Critical (ต้องแก้ก่อน merge)
- B12 [database_connect_gui.py:681-682] `converters` ใช้ลำดับคอลัมน์ (0, 1, 2, ...) เป็น key แต่ถ้าหัวคอลัมน์ในไฟล์เป็นตัวเลข (หรือ TRUE) ที่เท่ากับลำดับใดลำดับหนึ่ง pandas ถือว่า key นั้นคือ**ชื่อ**คอลัมน์ คอลัมน์ที่ลำดับนั้นจึงไม่ถูกห่อ และถูกแปลงเป็นตัวเลขเหมือนก่อนแก้ — เกิดได้ง่ายกับชีตที่ไม่มีแถวหัว เช่นแถวแรกเป็น `1 | A1`: ข้อความ `12345678901234567` กับ `12345678901234569` ที่มีเซลล์ว่างคั่น ได้ `12345678901234568` ทั้งคู่; หัว `1 | a | b`: `00123` ในคอลัมน์ a → `123`; หัว `1 | 2 | 3`: `003` ในคอลัมน์ 3 → `3` (ทดลองแล้วทุกตัวอย่าง) — ค่าใน IN list ผิดโดยไม่เตือน UPDATE/DELETE อาจโดนผิดแถว และไม่ผ่านเกณฑ์ B12 — ใช้ชื่อคอลัมน์จากการอ่านรอบแรกเป็น key: `converters=dict.fromkeys(workbook.parse(**options).columns, _wrap_cell)` (ทดลองแล้วได้ค่าตามเซลล์ครบทุกแบบ รวมหัวซ้ำ หัวว่าง และหัวเป็นวันที่) และเพิ่ม test หัวคอลัมน์เป็นตัวเลข ซึ่ง `tests/test_b12_excel_cell_values.py` ยังไม่มี → ปิดแล้ว (ใช้ชื่อคอลัมน์เป็น key ที่ :703-704 และมี `NumberHeaderTests`; ทดลองซ้ำ 2026-12-29)

## 🟠 High (ผู้ใช้ตัดสินใจตอนอนุมัติ)
- B3 [database_connect_gui.py:14295-14301] `_render_sql_template` ส่ง db_type ให้ตัวอ่าน SQL เฉพาะเมื่อ template มี `#` หรือค่ามีขึ้นบรรทัดใหม่ / `*/` แต่ B3 ทำให้ตัวอ่านแบบ MySQL ต่างกันที่ `\'` ด้วย — บน MySQL `... WHERE name = 'it\'s' AND id IN (1, 2)`: Load Excel แสดงตัวเลือก `id IN (...)` แต่ใส่ค่าไม่ได้ ขึ้น "SQL template no longer contains id IN (...)" (ทดลองแล้ว; เติม `# c` ท้าย SQL แล้วใช้ได้). กรณีหายากแต่อันตราย: `UPDATE t SET note = 'C:\' -- '` + Auto WHERE ใส่ `WHERE z IN (...)` ลงใน string คำสั่งจึงไม่มี WHERE และแก้ทุกแถว (ทดลอง render แล้ว; ก่อนรอบนี้ก็เป็น; หน้ายืนยันยังขึ้น) — ใช้ `_sql_identifier_db_type()` เมื่อ template มี `\` ด้วย หรือทุกครั้ง. ทางเลี่ยง: เขียน `''` แทน `\'` → ปิดแล้ว (R1; ทดลอง render UPDATE / DELETE / IN บน MySQL, MariaDB, Oracle 2026-12-29)
- B8 (ค้างจากรอบก่อน, มีอยู่ก่อนรอบนี้) [database_connect_gui.py:630-648] Load Excel แปลงเซลล์ข้อความที่เป็นตัวเลขล้วนเป็นตัวเลข: `"00123"` → `123` และเลข 17 หลักในคอลัมน์ที่มีเซลล์ว่างหรือ NULL/NA ถูกปัด (`12345678901234567` กับ `...569` กลายเป็น `...568` ทั้งคู่) (ทดลองแล้ว ผลเท่ากับโค้ดเดิม) — เลขบัญชีใน IN list ผิดโดยไม่เตือน ถ้าใช้กับ UPDATE/DELETE อาจโดนผิดแถว. ตามผลกระทบเข้าเกณฑ์ 🔴 แต่ไม่ได้เกิดจากรอบนี้ และการแก้เปลี่ยนค่าที่ผู้ใช้เคยได้ จึงให้ผู้ใช้ตัดสินใจ — อ่านด้วย `dtype=object` เพื่อเก็บข้อความตามเซลล์. ทางเลี่ยง: ตรวจค่าใน dialog ก่อนยืนยัน → ปิดแล้ว (B12; รวมหัวคอลัมน์ที่เป็นตัวเลข ทดลองแล้ว 2026-12-29)
- (ปิดแล้ว) Export CSV ข้อความยาว: การกันสูตร B7 ถูกถอดใน B9 ตามคำสั่งผู้ใช้
- B5 (จาก docs/tasks.md) [database_connect_gui.py:5164-5169] Export Excel ล้มทั้งไฟล์เมื่อค่ามี U+FFFE; ทดลองแล้ว U+FFFF ให้ error เดียวกัน (`All strings must be XML compatible`) — เพิ่ม `\ufffe\uffff` ใน `_SURROGATE_RE` (:593) → ปิดแล้ว (R2; ตรวจโค้ดและ test ผ่าน 2026-12-29)
- B11 [database_connect_gui.py:328-353, 10293-10303, 1340-1369] Oracle ไม่ได้เก็บรูปข้อความของฐานข้อมูล ไฟล์ Export จึงได้รูปของ Python (ทดลอง `export_db_text` กับ object ที่ driver คืน): INTERVAL DAY TO SECOND ลบ 23 ชม. → `-1 day, 1:00:00` (อ่านผิดเป็น 1 วัน 1 ชม. ได้ง่าย), INTERVAL YEAR TO MONTH → `IntervalYM(years=1, months=-2)`, คอลัมน์ชนิด JSON (Oracle 21c+) → `{'a': 1.0, 'b': None}` ซึ่งไม่ใช่ JSON. TIMESTAMP WITH TIME ZONE น่าจะไม่มี timezone ในไฟล์ เพราะ driver คืน datetime ที่ไม่มี timezone (จากเอกสาร driver ไม่ได้ทดลองกับ Oracle จริง). B11 สั่งให้รายงานส่วนที่กู้ไม่ได้ แต่ docs/tasks.md ยังไม่มีบันทึกนี้ — JSON ใช้ `json.dumps(..., ensure_ascii=False)`, interval จัดรูปจากค่า (`+DD HH:MM:SS.ffffff`, `+YY-MM`), timezone ให้บันทึกเป็นข้อจำกัด. ทางเลี่ยง: ใช้ `TO_CHAR(...)` / `JSON_SERIALIZE(...)` ใน SQL
- B10/B11 [database_connect_gui.py:338-340] PostgreSQL ชนิดที่ยังไม่เก็บข้อความเดิม: `inet` ที่มี mask ได้**ค่าผิด** `10.0.0.1/8` → `10.0.0.0/8` (pg8000 ตัด host ทิ้ง; ตารางผลบนหน้าจอก็ผิดเหมือนกัน), composite `(1,abc)` → `('1', 'abc')`, `point` → `(1.5, 2.0)`, multirange → `[<Range [1,3)>, ...]`, `int2vector` → `[1, 2, 3]`, `bytea` → `00FF` แทน `\x00ff` (ทดลองกับตัวแปลงของ pg8000 แล้ว; มีอยู่ก่อนรอบนี้แต่ไม่ตรงคำสั่ง "ต้องตรงกับข้อมูลจากฐานข้อมูล") — เพิ่ม type เหล่านี้ใน `type_codes` (ต้องให้ `_with_db_text` รองรับ tuple / IPv4Network / Range / bytes ด้วย). ทางเลี่ยง: `คอลัมน์::text` ใน SQL

## 🟡 Medium (ควรแก้)
- S4 [database_connect_gui.py:10472-10473] ข้อความ "Cannot Run SQL" บอกให้ "open the table data dialog first" แต่ S4 ลบ dialog นั้นแล้ว — ผู้ใช้ที่ SQL มี `{TABLE_...}` และไม่มีข้อมูล หาหน้าจอนั้นไม่เจอ — เปลี่ยนเป็นชื่อไฟล์ที่ต้องมี (`mail_table_data.json`) → ปิดแล้ว (R3; ตรวจโค้ด 2026-12-29)
- B8 [database_connect_gui.py:47, requirements.txt] import `STR_NA_VALUES` จาก `pandas._libs.parsers` ซึ่งเป็น private ตั้งแต่เปิดโปรแกรม และ pandas ไม่อยู่ใน requirements.txt — ถ้า pandas ย้ายชื่อนี้ โปรแกรมเปิดไม่ได้เลย (เครื่องนี้ 3.0.6 ใช้ได้) — ระบุช่วงเวอร์ชัน pandas แบบเดียวกับ pg8000 / openpyxl หรือเก็บรายการคำไว้ในโค้ด → ปิดแล้ว (R3; ตรวจโค้ดและ test เปิดแอปโดยไม่มีชื่อนี้; pandas ยังไม่ได้ระบุเวอร์ชันใน requirements.txt แต่ไม่ทำให้เปิดแอปไม่ได้จากชื่อนี้แล้ว 2026-12-29)
- B3/B4 (ค้างจากรอบก่อน) [sql_reset.py:253; database_connect_gui.py:1988, 10478] บรรทัดยาวเกิน 100; `sql_classify.py` และ `sql_reset.py` ผ่าน black ที่ HEAD แต่ตอนนี้ไม่ผ่าน (รวม docstring ที่ขึ้นต้น `""""` ที่ sql_classify.py:806, database_connect_gui.py:1937); test ใหม่ `test_r1_r3_review_fixes.py` และ `test_b10_b11_export_text.py` ก็ไม่ผ่าน — จัดด้วย black (`-l 100`)
- B10 [README.md:112] คู่มือยังบอกว่า Export Excel ได้ "`NULL` → `[NULL]`, ตัวเลข/วันที่เป็นชนิดจริงใน Excel" แต่ตอนนี้ NULL เป็นช่องว่างและทุกเซลล์เป็น Text — ผู้ใช้ที่ใช้ SUM หรือเรียงวันที่ใน Excel จะได้ผลไม่ตรงคู่มือ (SUM ของเซลล์ Text ได้ 0) — แก้บรรทัดนี้ และบอกว่า Export CSV ก็ให้ NULL เป็นช่องว่าง
- B12 [database_connect_gui.py:680-682] อ่านชีตเต็มสองรอบทุกครั้ง จึงช้าลงราว 2 เท่า และรันบน main thread ตอนเลือก sheet หน้าจอจึงค้าง: 10 คอลัมน์ 20,000 แถว 4.1 → 7.7 s, 100,000 แถว 16.6 → 32.8 s (วัดครั้งเดียวขณะมีงานอื่นรันอยู่) — ถ้าจะลด ให้หาชื่อคอลัมน์โดยไม่แปลงข้อมูลทั้งชีต; ห้ามใช้ `nrows=0` ตรง ๆ เพราะพลาดคอลัมน์ที่หัวว่าง (ทดลองแล้ว `003` → `3`) → ปิดแล้ว (`_reuse_sheet_data` อ่านเซลล์รอบเดียว; 10 คอลัมน์ 20,000 แถว วัด 2 ครั้ง: 4.0 / 3.9 s, ไม่มี cache 8.0 / 11.1 s, `read_excel` รอบเดียว 3.7 / 5.0 s, 2026-12-29)
- B12 [database_connect_gui.py:648-670] เซลล์ TRUE/FALSE ในคอลัมน์ที่มีเซลล์ว่าง, NA หรือตัวเลข ยังได้ `1`/`0` แต่ถ้าไม่มีเซลล์ว่างได้ `True`/`False` — ตั้งใจคงผลเดิม แต่ไม่ตรงคำสั่ง "ให้ได้ค่าตามเซลล์" ตามตัวอักษร — ให้ผู้ใช้ยืนยันว่าจะคงไว้ไหม ถ้าไม่ ลบ `_keep_bool_and_duration_text` ได้ทั้งฟังก์ชัน

## 🟢 Low (ทางเลือก) — รอบนี้
- B12 [database_connect_gui.py:673-690, requirements.txt] `_reuse_sheet_data` แทน method ภายในของ pandas (`_reader.get_sheet_data`) ถ้าชื่อหายไป โปรแกรมแค่กลับไปอ่านสองรอบ ค่ายังถูก แต่ถ้า pandas รุ่นใหม่เรียกด้วย keyword argument `read_once` จะ error และ Load Excel ขึ้น "Excel Import Error" ทุกไฟล์ (วิเคราะห์จากโค้ด; 3.0.6 เรียกแบบ positional ใช้ได้) — requirements.txt ยังไม่ระบุช่วง pandas และยังไม่มี test ทาง fallback — ระบุ `pandas>=3.0,<3.1` พร้อมเหตุผลแบบเดียวกับ openpyxl หรือให้ `read_once` รับ `**kwargs`
- B6 [sql_classify.py:733-737, 773-802] IN list เกิน 1,000 ค่ายังได้ ORA-01795 เหมือนเดิมเมื่อด้านซ้ายเป็น `a || b`, `-x`, `CASE ... END` หรือค่าเป็น `TO_DATE(...)` (ทดลองแล้ว SQL ไม่ถูกแบ่ง) — ตั้งใจไม่แตะเมื่อไม่แน่ใจ; ยอมรับได้
- B4 [database_connect_gui.py:1952-1963, 14274-14276] ค่าจาก Excel ที่เป็นข้อความ `{TABLE_...}` จำไว้ในหน่วยความจำเท่านั้น ถ้าแก้ SQL แล้วบันทึกเป็น Job และเปิดโปรแกรมใหม่ จะถูกแทนเป็นตัวแปรอีก (วิเคราะห์จากโค้ด; โอกาสต่ำมาก)
- B5 [database_connect_gui.py:1338-1340] `time` ที่มี timezone export เป็น `01:02:03` โดยไม่มี `+07:00` และไม่เตือน — ตรงกับ `format_db_value` ที่ตารางผลใช้; ยอมรับได้หรือเติม offset ทั้งสองที่ → ปิดแล้ว (B10; ไฟล์ Export มี offset แล้ว ตารางบนหน้าจอคงเดิมตามคำสั่ง 2026-12-29)
- B3 [database_connect_gui.py:1937-1938] docstring ของ `engine_db_type` บอกว่า MySQL ต่างแค่ `#` ทั้งที่ backslash ต่างด้วย (comment ใน `_render_sql_template` แก้แล้วใน R1) — แก้ข้อความ
- S3 [database_connect_gui.py:167] `log_suppressed` ยังเรียก `logging.getLogger(...)` เอง เพราะ `_LOG` ประกาศถัดลงไป — ย้าย `_LOG` ขึ้นก่อนได้
- D2 [database_connect_gui.py:5923-5924] `selected_buttons` เป็น frame ว่างที่ย้ายมาจากโค้ดเดิม มีผลแค่ระยะห่าง — ลบได้ถ้ายอมให้ระยะเปลี่ยน
- B10 [database_connect_gui.py:1357-1367] วันเวลาที่ไม่มีเศษวินาทีถูกเติม `.000` (`2026-01-02 03:04:05` → `2026-01-02 03:04:05.000` รวม Oracle DATE) — ค่าเท่าเดิมและตรงกับตารางผลแบบ DBeaver แต่ไม่ตรงข้อความของฐานข้อมูลทุกตัวอักษร; ให้ผู้ใช้ยืนยันรูปนี้ หรือใช้ `timespec="seconds"` เมื่อไม่มีเศษ
- B10 [database_connect_gui.py:1383-1385, 1148-1152, 1407-1410] `excel_number_format(value)` คืน `@` เสมอโดยไม่ใช้ `value` และ `_keep_as_text` ซ้ำกับ `_text_cell` ที่ตั้งชนิด `s` แล้ว — ใช้ `EXCEL_TEXT_FORMAT` ตรง ๆ และลบได้
- B9 (มีอยู่ก่อนรอบนี้) [database_connect_gui.py:1249, 1315] Export CSV ล้มทั้งไฟล์เมื่อค่ามีครึ่ง surrogate (`UnicodeEncodeError`, ทดลองแล้ว) ขณะที่ Excel แทนด้วย U+FFFD; ไฟล์เดิมไม่เสีย และฐานข้อมูลส่งค่าแบบนี้ได้ยากมาก — ยอมรับได้

---

# ข้อจากรอบก่อน (🟢 ทั้งหมด)
> ข้อที่ไม่มี `→ ปิดแล้ว` คือค้างจากรอบก่อน; เลขบรรทัดในข้อเก่าเป็นของก่อน D1–D4

> review ฉบับเต็มของ X1–X5, B1, B2, S2: `git show 5f2df13:docs/review.md`

## 🟢 รอบ X1–X5, B1, B2, S2
- (แก้แล้วใน S3 รอ commit) S2 [database_connect_gui.py:12896-12902, 15161-15164] (เหลือจากข้อ X1 และ X2 เดิม) ตอนปิดโปรแกรม ถ้าแทนไฟล์ Excel ไม่ได้เพราะถูกล็อก หรือ CSV ไม่หยุดใน 5 s แอปบอกผ่าน `logging` ซึ่งไม่มี handler; exe ที่ build ด้วย `--windowed` ไม่มี stderr ข้อความจึงหาย (ทดลองด้วย `sys.stderr = None`) — `*.tmp.xlsx` / `*.tmp.csv` ที่มีข้อมูล query ค้างข้างไฟล์ปลายทางโดยผู้ใช้ไม่รู้; ไฟล์เดิมไม่เสีย — เขียนลงไฟล์ run log หรือแสดง messagebox ก่อนปิด → ปิดแล้ว (ตรวจโค้ด 2026-12-29)
- B1/B2 [sql_reset.py:31-33, 126-138] บน MySQL ค่าที่มีขึ้นบรรทัดใหม่ หรือ `*/` `/*` ภายใน `/*! ... */` หรือหลัง `--` ที่ไม่เว้นวรรค ถูกเปลี่ยนเป็นช่องว่าง ทั้งที่ server รันส่วนนั้นเป็นโค้ด จึงค้นหาคนละค่าโดยไม่เตือน (ทดลอง render `--{X}` แล้ว) — เป็นทางที่เลือกไว้เพื่อกันค่าหลุดจาก comment และโอกาสต่ำมาก; ยอมรับได้
- X2 [database_connect_gui.py:830-852] ไฟล์ชั่วคราวของทุกชีตอยู่ใน `%TEMP%` พร้อมกันแบบไม่บีบอัด จึงใช้พื้นที่ drive ของ `%TEMP%` มากกว่าเดิม (วิเคราะห์จากโค้ด) — ถ้าเต็ม export ทั้งไฟล์ล้มพร้อมข้อความ "No space left" แต่ไม่บอกว่าเป็น drive ไหน; ไฟล์เดิมไม่เสีย — เติมตำแหน่ง `%TEMP%` ในข้อความ หรือยอมรับ
- (แก้แล้วใน S3 รอ commit) X2 [tests/test_x2_export_excel_characterization.py:802-803, tests/test_r4_excel_row_limit.py:49] ขาดบรรทัดว่างระหว่าง method และมีบรรทัดยาว 102 ตัว (กำหนด 100); `tests/test_s2_small_items.py:205-207` ก็ไม่ตรง black — จัดรูปแบบด้วย black (`-l 100`) → ปิดแล้ว (ตรวจโค้ด 2026-12-29)

> review ฉบับเต็ม Round 27 (T40–T44, ไม่มี 🔴): `git show dd313f3:docs/review.md`
> ตรวจซ้ำ R1–R3 (แก้แล้วทุกข้อ): `git show 5cb8941:docs/review.md`
> S1 (🟡 แก้แล้วใน R4): `git show 704c8ef:docs/review.md`

## 🟢 Low (ทางเลือก)
- [pg_session.py:230-232] คำสั่งยกเลิกได้ `true` แต่คำสั่งเดิมจบสำเร็จเอง ยังได้ `CANCELLED` — Logs ขึ้น "cancelled 1 running query(ies)" คู่กับ "Statement Executed Successfully" ทั้งที่ข้อมูล commit แล้ว (จำลองได้ด้วย fake server; ของจริงเป็นช่วงสั้นมาก และผลของคำสั่งยังรายงานถูก) — ให้ผู้ใช้ยึดผลของคำสั่ง หรือเพิ่มข้อความว่าให้ดูผลด้านล่าง
  - ช่องที่เหลือจาก R3 ให้อาการเดียวกัน: Stop หลังการเช็คครั้งสุดท้าย (database_connect_gui.py:8510) แล้วคำสั่งยกเลิกถึง server ก่อนตัวคำสั่ง คำสั่งจึงรันจนจบและ commit (ถ้าเกิน 10 s จะถูกตัด connection). วัดบน 127.0.0.1: ส่งคำสั่งใช้ median 0.09 ms สูงสุด 0.56 ms แต่คำสั่งยกเลิกต้อง login ใหม่ก่อน อย่างน้อย 15 ms; เกิดได้เมื่อหน่วงการส่งเอง 50 ms ขึ้นไป แต่ไม่เกิดที่ 5 ms — ยอมรับได้
- [pg_session.py:73-79] connection ยกเลิกใช้ IP เดิม แต่ถ้า IP นั้นเป็น load balancer ที่กระจายไปหลาย server อาจไปคนละเครื่อง แล้ว pid เดียวกันเป็น session อื่นของ user เดียวกัน (วิเคราะห์จากโค้ด ไม่ได้ทดลอง; โอกาสต่ำ) — CancelRequest ของ protocol มี secret key กันกรณีนี้ แต่ต้องแก้ AC-69 ที่ระบุ `pg_cancel_backend`
- [pg_session.py:194-198] (รู้แล้ว) เหตุผลการตัดอาจเป็น "(timed out)" แทน "(no answer within 10 s)" เพราะ timeout ของ socket กับเวลารอรวมเท่ากันที่ 10 s — ความหมายเดียวกัน; แปลง `TimeoutError` เป็นข้อความเดียวกันได้
- [database_connect_gui.py:5951] (รู้แล้ว) Edit Job บันทึกด้วย `self.saved_jobs[job_idx]` — ไม่พบทางที่รายการเปลี่ยนขณะ dialog เปิด เพราะ dialog เป็น modal และรอบนี้คืน grab หลัง dialog error แล้ว; ถ้าจะกันให้เก็บ object ของ job แทนลำดับ

# ข้อที่ยังเปิดจาก review ก่อนหน้า

> review ฉบับเต็ม: Round 26 `git show 6edc0d8:docs/review.md`, T37–T39 `git show fe64c17:docs/review.md`

## 🟢 จาก review T37–T39 (ทางเลือก)
- [database_connect_gui.py:393-402, 416-425] Robot/test ที่ส่ง engine SQLite ภายใต้ db_type "PostgreSQL" จะได้ warning `socket timeout not changed (AttributeError)` ทุก connection ใหม่ใน stderr (QA บันทึกไว้แล้ว) — ไม่กระทบผล, ถ้ารำคาญให้เช็ค `engine.dialect.driver == "pg8000"` ก่อน listen
- [tests/test_t37_pg_socket_timeout.py:168-173, tests/test_t38_*.py time assert < 0.5 s] `test_without_the_reset_the_slow_query_fails` ทิ้ง socket ที่ timed out ไว้ (ResourceWarning ตอนรัน) และ assert เวลา < 0.5 s อาจสุ่ม fail บนเครื่องที่โหลดหนัก (วัดจริง ~0.06 s จึงเผื่อ ~8 เท่า) — ยอมรับได้; ถ้าเจอ flaky ให้ขยายเพดานหรือวัด min ของหลายรอบ
> review Round 26 ฉบับเต็ม (🔴 0; 🟡 2 แก้แล้วใน T34/T35) ดู `git show 6edc0d8:docs/review.md`; ฉบับก่อนหน้า `git show 8bb7848:docs/review.md`

## 🟢 Suggestion (ทางเลือก)
- (แก้แล้วใน S3 รอ commit) [database_connect_gui.py:157, 205, 391, 1148, 7335, 7341, 7373, 7906, 8892, 8927, 9094, 9116, 10184; handoff_gui.py:338] เรียก `logging.getLogger("database_connect_gui")` ซ้ำ ~10 จุด (บางจุดยังมี `import logging` ในฟังก์ชันเก่า `log_suppressed`/`_discard_session_connection`) — ใช้ `_LOG = logging.getLogger(__name__ or "database_connect_gui")` ระดับโมดูลตัวเดียว (ระวังชื่อ logger ต้องคงเดิมเพราะ test จับชื่อนี้) → ปิดแล้ว (ตรวจโค้ด 2026-12-29)
- [database_connect_gui.py:8545 `_execute_query_background(debug_mode=None)`] พารามิเตอร์ `debug_mode` ไม่ถูกใช้แล้ว (docstring บอก "kept for callers") — ลบใน round ถัดไปพร้อมปรับผู้เรียก/test ที่ส่งค่านี้
- (แก้แล้วใน S3 รอ commit) [database_connect_gui.py:8716 `on_query_error_enhanced` except] mask ด้วยรหัสผ่านของ `self.engine` ปัจจุบัน ไม่ใช่ engine ของการรันที่ล้ม (ถ้าผู้ใช้ Connect ใหม่ระหว่างรัน รหัสผ่านอาจไม่ match) — exception ตรงนี้มาจากโค้ด Tk ของ handler โอกาสมีรหัสผ่านต่ำมาก และ `redact_secrets` ยัง mask รูป URL/PWD= อยู่; ถ้าจะให้แน่นให้ส่ง password ของรันมากับ `error_details` (ไม่ใช่ค่าใน dict ที่เก็บไว้ retry) → ปิดแล้ว (ตรวจโค้ด 2026-12-29)
- (แก้แล้วใน S3 รอ commit) [tests/test_r26_ctrl_key_characterization.py:407-445, robot_tests/DBConnectorLibrary.py:1368-1396] `LoadKeyboardLayoutW(..., KLF_ACTIVATE)` โหลด layout ไทยเข้า session ของผู้ใช้โดยไม่ `UnloadKeyboardLayout` — เครื่องที่ไม่ได้ติดตั้งภาษาไทยจะเห็นภาษาไทยโผล่ในแถบภาษาหลังรัน test; restore ทำแค่ `ActivateKeyboardLayout(previous)` — พิจารณา unload เมื่อเป็นคนโหลดเอง (เช็คจาก `GetKeyboardLayoutList` ก่อนโหลด) → ปิดแล้ว (ตรวจโค้ด 2026-12-29)
- (แก้แล้วใน S3 รอ commit) [tests/test_r8_load_jobs_writeback.py:1033-1037 `_LogPane.insert`] `except Exception: pass` ใน stub กลืน error ของ stdout ที่ patch ไว้ — ถ้า test ตั้งใจจำลอง console เสีย (cp874) ให้เขียน comment ว่าทำไม หรือใช้ list แยกแทนการเขียนลง `sys.stdout` → ปิดแล้ว (ตรวจโค้ด 2026-12-29)

## ข้อเปิดจาก review เดิม (ยังไม่ทำ — ยังไม่กำหนดรอบ)
- D1 แตก `__init__` (~1,200 บรรทัด) เป็น `_build_*()` → ปิดแล้ว (ตรวจโค้ด 2026-12-29)
- D2 แตก dialog ยักษ์ (`show_enhanced_table_data_selection_dialog` ยังไม่มี test, `load_excel_template_dialog`, `export_jobs_to_excel`, `show_script_groups_dialog`, `show_reset_parameter_dialog`, `list_tables` indent 15 ระดับ) → ปิดแล้ว (ตรวจโค้ด 2026-12-29)
- D3 รวม debounce/search/values canvas ที่ซ้ำระหว่าง reset dialog กับ Excel dialog → ปิดแล้ว (ตรวจโค้ด 2026-12-29)
- D4 [handoff_gui.py] contract ของ `HandoffGlueMixin` เป็น `typing.Protocol` + init state `_handoff_*` ใน `start_handoff_listener` → ปิดแล้ว (ตรวจโค้ด 2026-12-29)
- นอก scope ที่ตัดสินแล้ว: สี hex / font `"Arial"` ที่ไม่ map 1:1 กับ `UI[...]`, type hints ครบ 100%
