# Code Review รอบสุดท้าย (X3, X4, X5, B1, B2, S2) — 2026-12-27

## สรุป
ผ่าน (ไม่มี 🔴) — รอบนี้: 🔴 0, 🟠 0, 🟡 0, 🟢 2; รวมข้อที่ยังเปิดทั้งไฟล์: 🔴 0, 🟠 0, 🟡 0, 🟢 15 (ไม่นับ refactor D1–D4)

- ตรวจ `git diff HEAD` ของ `database_connect_gui.py`, `sql_reset.py`, `handoff_windows.py`, `README.md`, `requirements.txt` และอ่าน `tests/test_s2_small_items.py`
- รันเอง: 9 test ของ S2 ที่ไม่เปิดหน้าต่างแอป (ผ่าน), สุ่มแทนค่า 4,000 แบบแล้วรันบน SQLite ในหน่วยความจำ (ค่าที่มีขึ้นบรรทัดใหม่ / `*/` / `--` / quote / placeholder อื่น; ผลถูกทุกครั้ง) และจำลองการตัด connection กับ fake PostgreSQL เทียบโค้ดเดิม
- ไม่ได้รัน: test ทั้งชุด, test ที่เปิดหน้าต่าง (X3, X4, S2 ส่วน Connect / ปิดโปรแกรม), ฐานข้อมูลจริงของ Oracle / PostgreSQL / MySQL / SQL Server; X3 และ X4 ตรวจจากการอ่านโค้ด

## 🟢 Low (ทางเลือก)
- S2 [database_connect_gui.py:12896-12902, 15161-15164] (เหลือจากข้อ X1 และ X2 เดิม) ตอนปิดโปรแกรม ถ้าแทนไฟล์ Excel ไม่ได้เพราะถูกล็อก หรือ CSV ไม่หยุดใน 5 s แอปบอกผ่าน `logging` ซึ่งไม่มี handler; exe ที่ build ด้วย `--windowed` ไม่มี stderr ข้อความจึงหาย (ทดลองด้วย `sys.stderr = None`) — `*.tmp.xlsx` / `*.tmp.csv` ที่มีข้อมูล query ค้างข้างไฟล์ปลายทางโดยผู้ใช้ไม่รู้; ไฟล์เดิมไม่เสีย — เขียนลงไฟล์ run log หรือแสดง messagebox ก่อนปิด
- B1/B2 [sql_reset.py:31-33, 126-138] บน MySQL ค่าที่มีขึ้นบรรทัดใหม่ หรือ `*/` `/*` ภายใน `/*! ... */` หรือหลัง `--` ที่ไม่เว้นวรรค ถูกเปลี่ยนเป็นช่องว่าง ทั้งที่ server รันส่วนนั้นเป็นโค้ด จึงค้นหาคนละค่าโดยไม่เตือน (ทดลอง render `--{X}` แล้ว) — เป็นทางที่เลือกไว้เพื่อกันค่าหลุดจาก comment และโอกาสต่ำมาก; ยอมรับได้

## คำตอบจุดที่ตรวจ
- X3: จับคู่ quote / comment จากข้อความทั้งก้อนแล้วค่อยเลือกใส่สีช่วงที่เห็น สีจึงไม่เพี้ยน; `<<Modified>>` ไม่มีที่อื่นใช้ และยังเทียบข้อความเป็นทางสำรอง
- X4: `ValueCheckList` เก็บสถานะติ๊กตามค่า ไม่ใช่ตามแถว; Select All / Clear ครอบคลุมค่าที่เลื่อนพ้นจอ และเฉพาะค่าที่ตรงกับคำค้นเหมือนเดิม
- X5/B1/B2: ค่าใส่เป็น marker แล้วเติมครั้งเดียวตอนท้าย จึงไม่ถูกแทนซ้ำ; marker เลี่ยงอักขระที่ template ใช้
- S2 PostgreSQL: SELECT ที่ connection หลุดถูกทิ้งจาก pool และรอบถัดไปใช้ได้; เมื่อ Stop ตัด connection ผลเหมือนโค้ดเดิม; warning "socket timeout not changed" ไม่ขึ้นแล้วเมื่อ socket ถูกปิด (ลองกับ socket จริงที่ปิดแล้ว; การจำลอง Stop ของรอบนี้ไม่เกิด warning ทั้งโค้ดเดิมและใหม่)
- S2 pipe: worker ปิด handle เองแล้วตั้งเป็น None, `stop()` ปิดหลัง thread จบเท่านั้น จึงไม่ปิดซ้ำ
- ข้อที่ S2 ปิดแล้วและลบออกจากไฟล์นี้: หยุดบันทึกกลางชีต, ซ่อน Toplevel / `on_done` หลังปิด, Stop ไม่บันทึก workbook ที่จะทิ้ง, SELECT หลัง connection หลุด, warning ของ socket ที่ปิดแล้ว, Connect เมื่อสร้าง thread ไม่ได้, สีป้าย Connecting, `sql_template` ที่ไม่ใช่ str

# Code Review X2 — 2026-12-25

## สรุป
ผ่าน (ไม่มี 🔴) — X2: 🔴 0, 🟠 0, 🟡 0, 🟢 2 (ไม่รวม X1 และข้อเดิมด้านล่าง; ข้อที่ S2 ปิดแล้วลบออก 2026-12-27)

ตรวจซ้ำรอบแก้ที่ 2 (2026-12-25): 🟡 ทั้ง 2 ข้อปิดแล้ว ไม่พบ 🔴 ใหม่ เพิ่ม 🟢 3 ข้อ; รัน `tests/test_x2_export_excel_close.py` (3 ข้อ ผ่าน) และจำลองการปิดด้วย Tk mainloop จริงกับโค้ดเขียน/บันทึกของแอป ไม่ได้เปิดหน้าต่างแอปเต็ม

รอบแรก:

ตรวจส่วน Export Excel ใน `git diff HEAD -- database_connect_gui.py`, `tests/test_x2_export_excel_characterization.py` (43 ข้อ ผ่าน) และ `tests/test_r4_excel_row_limit.py` (8 ข้อ ผ่าน); ไม่ได้วัด RAM/เวลาซ้ำ ไม่ได้เปิดไฟล์ใน Excel จริง และไม่ได้รัน test ทั้งชุด

## 🟡 Medium (ควรแก้)
- X2 [database_connect_gui.py:808-864, 14787-14809] ปิดโปรแกรมระหว่าง Export Excel แล้วข้อมูล query ค้างเป็นไฟล์ `openpyxl.*` (XML ไม่เข้ารหัส) ใน `%TEMP%` — เดิมมีไฟล์นี้ทีละไฟล์เฉพาะช่วงบันทึก ตอนนี้มีหนึ่งไฟล์ต่อชีตตลอดการ export
  - หลักฐาน (จำลองด้วย thread แบบ daemon แล้วจบ process): ปิดระหว่างเขียนชีตที่ 4 เหลือไฟล์ของชีตนั้น; ปิดระหว่างบันทึกชีตที่ 2 จาก 3 เหลือชีตที่ 2 และ 3 เพราะ atexit ของ openpyxl หยุดที่ไฟล์แรกที่ยังเปิดอยู่ (`PermissionError [WinError 32]`) ไฟล์ถัดไปจึงไม่ถูกลบ; ถ้า process ถูก kill จะเหลือทุกชีต (atexit ไม่ทำงาน)
  - ผลกระทบ: ข้อมูลจากฐานข้อมูลค้างในเครื่องโดยผู้ใช้ไม่รู้ และกินดิสก์; ไฟล์ปลายทางเดิมไม่เสีย
  - แนวทางแก้: ทำพร้อม Y4 — ให้ `on_closing` สั่งยกเลิกและรอ export แบบเดียวกับ CSV โดยเช็คการยกเลิกทุกแถวใน `_write_export_table` แล้วให้ `_excel_writer_saved_on_success` ลบไฟล์; ช่วงบันทึกยกเลิกกลางทางไม่ได้ ต้องลบไฟล์ที่เหลือเองหลังรอครบเวลา
  - → ปิดแล้ว: จำลองปิดระหว่างเขียน (20,000×20) จบใน 0.03 s, ระหว่างบันทึก 60,000×20 ใน 1.4 s และ 250,000×20 ใน 4.6 s; ไม่มี temp ค้างและไฟล์เดิมไม่เปลี่ยนทุกกรณี (ชีตใหญ่กว่านี้: S2 ให้หยุดกลางชีตได้แล้ว)
- X2 [database_connect_gui.py:830-884; requirements.txt] โค้ดพึ่งส่วนภายในของ openpyxl (`ws._writer`, `ws._rows`, `_writer.xf`, `_writer.out`, `WorksheetWriter`, `create_temporary_file`) แต่ไม่ได้ระบุเวอร์ชัน และ README ให้ติดตั้งโดยไม่ระบุเวอร์ชัน
  - ผลกระทบ: ถ้าติดตั้งหรือ build ด้วย openpyxl ที่เปลี่ยนชื่อเหล่านี้ `_open_export_sheet_file` จะล้มที่แถวแรก และ Export Excel ใช้ไม่ได้ทั้งไฟล์ (ตรวจกับ 3.1.5 เท่านั้น)
  - แนวทางแก้: เพิ่ม `openpyxl>=3.1.5,<3.2` ใน `requirements.txt` พร้อมเหตุผล แบบเดียวกับ pg8000 → ปิดแล้ว (README แก้ใน S2)

## 🟢 Low (ทางเลือก)
- X2 [database_connect_gui.py:867-869] `_discard_export_sheet` เรียก `writer.sheets` สองครั้ง ซึ่ง pandas สร้าง dict ของทุกชีตใหม่ทุกครั้ง — 200 job ที่ fail ใช้ 2.6 s จาก 3.8 s ในส่วนนี้ (มี profiler) และ test 1,100 ชีตใช้ 94 s; งานปกติไม่กี่สิบ job ไม่รู้สึก — ใช้ `writer.book.sheetnames` และ `writer.book[sheet]` แทน → ปิดแล้ว
- X2 [database_connect_gui.py:830-852] ไฟล์ชั่วคราวของทุกชีตอยู่ใน `%TEMP%` พร้อมกันแบบไม่บีบอัด จึงใช้พื้นที่ drive ของ `%TEMP%` มากกว่าเดิม (วิเคราะห์จากโค้ด) — ถ้าเต็ม export ทั้งไฟล์ล้มพร้อมข้อความ "No space left" แต่ไม่บอกว่าเป็น drive ไหน; ไฟล์เดิมไม่เสีย — เติมตำแหน่ง `%TEMP%` ในข้อความ หรือยอมรับ
- X2 [tests/test_x2_export_excel_characterization.py:802-803, tests/test_r4_excel_row_limit.py:49] ขาดบรรทัดว่างระหว่าง method และมีบรรทัดยาว 102 ตัว (กำหนด 100); `tests/test_s2_small_items.py:205-207` ก็ไม่ตรง black — จัดรูปแบบด้วย black (`-l 100`)

## คำตอบจุดที่ให้ดู (ตรวจซ้ำรอบแก้ที่ 2)
- Worker แตะ widget: ไม่มี ใช้แค่ `root.after` เหมือนเดิม และหยุดเรียกเมื่อ `closing` ถูกตั้ง; การรอด้วย `after` ไม่ deadlock เพราะ main loop ยังทำงาน
- ปิดซ้ำ: หน้าต่างหลักถูกซ่อนจึงกด X ซ้ำไม่ได้; ถ้า `on_closing` ถูกเรียกซ้ำ จะตั้ง event เดิมและ `destroy` ทำงานครั้งเดียว เพราะ callback ที่เหลือหายไปกับหน้าต่าง
- ปิดตอนมี CSV พร้อมกัน: ตั้งยกเลิก Excel ก่อน แล้ว `join` CSV ≤ 5 s; worker ของ Excel ที่ค้างใน `root.after` ได้ทำต่อหลัง `join` รวมรอไม่เกิน ~10 s. Run/Batch เริ่มพร้อม Excel ไม่ได้เพราะ `_block_if_busy`
- ไฟล์ปลายทาง: เช็ค `closing` ก่อนแทนไฟล์ และ `os.replace` แทนทั้งไฟล์ จึงไม่มีไฟล์ครึ่งเดียว
- ลบ temp ผิดตัว: ไม่เกิด `ALL_TEMP_FILES` เป็นรายชื่อของ process นี้เท่านั้น และมี Export Excel ได้ทีละงาน; โปรแกรมอื่นที่ใช้ openpyxl ไม่ถูกแตะ
- `_ExportCancelled` เป็น `BaseException` จึงไม่ถูกบันทึกเป็น job ที่ fail และ `finally` ยังลบ temp ของไฟล์ปลายทาง

## คำตอบจุดที่ให้ดู (รอบแรก)
- ค่าเซลล์: `_pandas_excel_value` ให้ชนิดและค่าตรงกับ pandas 3.0.6 ครบ 37 แบบที่ลอง (numpy, Decimal, NaN/NaT/NA, inf, วันที่, `time`, timezone, bytes, list); หัวคอลัมน์ที่ขึ้นต้นด้วย `=`, ชีตว่าง และ Skipped เหมือนเดิม
- ชีต Failed เหลือแค่ข้อความ error ตามที่ผู้ใช้ตัดสินใจ ลำดับและชื่อชีตไม่เปลี่ยน
- เกิน 509 ชีต: ทุกทางที่เขียนชีตเรียก `_finish_export_sheet` แล้ว ยกเว้นชีตเปล่า "Export" ตอน Stop ซึ่งมีชีตเดียว; test 600 และ 1,100 ชีต ผ่าน
- Error ตอนเขียนไฟล์ทำให้ export ล้มทั้งไฟล์ ไม่ใช่เฉพาะ job; ไฟล์เดิมไม่เปลี่ยนและไม่มี temp ค้าง (มี test)
- `tests/test_r4_excel_row_limit.py` เปลี่ยนจาก fake เป็น workbook จริง ครอบคลุมกรณีเดิมครบ แต่กรณีพอดี limit ใช้ limit ที่ลดเหลือ 50 แถว ไม่ได้เขียน 1,048,575 แถวจริง

# Code Review X1 — 2026-12-25

## สรุป
ผ่าน (ไม่มี 🔴) — X1: 🔴 0, 🟠 0, 🟡 0, 🟢 0 (ไม่รวมข้อเดิมด้านล่าง; ข้อที่ค้างรวมไว้ในหัวข้อรอบสุดท้ายด้านบน; ข้อที่ปิดเช็คจากโค้ดและชื่อ test ตอนตรวจ X2 ไม่ได้รัน test X1 ซ้ำ)

ตรวจ `git diff HEAD -- database_connect_gui.py` และ `tests/test_x1_export_csv_thread.py` (รัน 18 ข้อ ผ่าน); ไม่ได้วัดเวลาค้างหรือเปิดหน้าต่าง Tk จริง

## 🟡 Medium (ควรแก้)
- X1 [database_connect_gui.py:10119-10142] เช็ค `_csv_export_thread` ก่อนเปิด Save dialog เท่านั้น และปุ่มยังไม่ล็อกตอน dialog เปิด — ถ้าหน้าต่างผลลัพธ์อื่นยังกดได้ระหว่างนั้น (dialog ไม่ได้ส่ง `parent`; popup เป็น Toplevel ที่ไม่ grab) จะได้ export 2 งานซ้อนกัน
  - หลักฐาน: จำลองด้วย fake Tk ให้กดครั้งที่สองขณะ dialog แรกเปิด งานแรกจบแล้ว `_csv_export_thread` เป็น None และปุ่มกลับมากดได้ ทั้งที่อีกงานยังเขียนอยู่; `sys.getswitchinterval()` ค้างที่ 0.001 แทน 0.005 จนปิดโปรแกรม (ยังไม่ได้ลองกับ dialog จริงของ Windows)
  - ผลกระทบ: ปิดโปรแกรมช่วงนั้นจะไม่ถามและไม่ยกเลิกงานที่เหลือ งานนั้นหายเงียบ ๆ และ `*.tmp.csv` อาจค้าง (ไฟล์เดิมไม่เสีย)
  - แนวทางแก้: เช็ค `self._csv_export_thread is not None` ซ้ำหลัง dialog คืนค่า ก่อนเริ่ม thread แล้วเพิ่ม test กรณีนี้; เมื่อมีงานเดียวเสมอ การคืนค่า switch interval ก็ถูกต้องด้วย → ปิดแล้ว (`_csv_export_choosing`)

## 🟢 Low (ทางเลือก)
- X1 [database_connect_gui.py:682, 10154] ถ้าไฟล์ปลายทางเปิดค้างแบบเขียนร่วมได้แต่ลบ/เปลี่ยนชื่อไม่ได้ การเช็คก่อนเขียนผ่าน แต่ replace ล้มหลังเขียนครบ ผู้ใช้เห็น `[WinError 5] Access is denied: '...tmp.csv' -> '...csv'` ซึ่งไม่บอกว่าต้องปิดไฟล์ (ทดลองแล้ว; เดิมเขียนทับตรง ๆ ได้) — ห่อ error เป็น "Could not replace <ไฟล์> ... may be open in another program" แบบ Export Excel (12161) → ปิดแล้ว
- X1 [database_connect_gui.py:673-680] ชื่อไฟล์ลงท้าย `.gz` / `.zip` (เลือก All files แล้วพิมพ์เอง): เดิม pandas บีบอัดให้ตามนามสกุล ตอนนี้ได้ CSV ธรรมดาในชื่อเดิม จึงไม่ "เหมือนเดิมทุก byte" ในกรณีนี้ (ทดลองแล้ว) — โอกาสต่ำ; ยอมรับ หรือกันนามสกุลเหล่านี้ → ปิดแล้ว (บีบอัดตามนามสกุลเหมือนเดิม)

## คำตอบจุดที่ให้ดู
- `sys.setswitchinterval(0.001)`: **เก็บไว้ได้** เป็นแค่ความถี่ในการสลับ thread ไม่เปลี่ยนความถูกต้องของ Run / Export Excel; loop Python 2 thread พร้อมกันใช้ 2.0–2.2 s ที่ 5 ms และ 2.1–2.3 s ที่ 1 ms (อยู่ในช่วงแกว่ง) คืนค่าใน `finally` ถูกต้องเมื่อ error หรือยกเลิก ผิดเฉพาะเมื่อ export ซ้อนกันตามข้อ 🟡
- Thread และการปิดโปรแกรม: worker ไม่แตะ Tk จึงไม่ deadlock กับ `join`; `poll` หยุดเองเมื่อ cancel; การรอปกติจบภายใน chunk เดียว และหาก replace กับลบ temp ถูกล็อกทั้งคู่ เวลา sleep รวมไม่เกิน 3.4 s; ถ้ากดปิดตอน replace เริ่มแล้ว ไฟล์ใหม่ที่ครบสมบูรณ์อาจถูกสลับเข้าไป
- Snapshot `df.copy()` แยกจากผล query ใหม่และการ sort; ปุ่มของหน้าต่างที่ปิดแล้วถูกกรองด้วย `_widget_alive`; ปุ่มกลับสถานะเดิมทั้งตอนสำเร็จและ error
- CSV: BOM ครั้งเดียว, newline และ quoting ตรงกับเดิม (มี test เทียบ byte ที่ขอบ chunk); helper ของ Excel ยังได้ `.tmp.xlsx` เป็นค่าเริ่มต้น ไม่เปลี่ยน

# Code Review — ข้อที่ยังเปิด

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
- [database_connect_gui.py:157, 205, 391, 1148, 7335, 7341, 7373, 7906, 8892, 8927, 9094, 9116, 10184; handoff_gui.py:338] เรียก `logging.getLogger("database_connect_gui")` ซ้ำ ~10 จุด (บางจุดยังมี `import logging` ในฟังก์ชันเก่า `log_suppressed`/`_discard_session_connection`) — ใช้ `_LOG = logging.getLogger(__name__ or "database_connect_gui")` ระดับโมดูลตัวเดียว (ระวังชื่อ logger ต้องคงเดิมเพราะ test จับชื่อนี้)
- [database_connect_gui.py:8545 `_execute_query_background(debug_mode=None)`] พารามิเตอร์ `debug_mode` ไม่ถูกใช้แล้ว (docstring บอก "kept for callers") — ลบใน round ถัดไปพร้อมปรับผู้เรียก/test ที่ส่งค่านี้
- [database_connect_gui.py:8716 `on_query_error_enhanced` except] mask ด้วยรหัสผ่านของ `self.engine` ปัจจุบัน ไม่ใช่ engine ของการรันที่ล้ม (ถ้าผู้ใช้ Connect ใหม่ระหว่างรัน รหัสผ่านอาจไม่ match) — exception ตรงนี้มาจากโค้ด Tk ของ handler โอกาสมีรหัสผ่านต่ำมาก และ `redact_secrets` ยัง mask รูป URL/PWD= อยู่; ถ้าจะให้แน่นให้ส่ง password ของรันมากับ `error_details` (ไม่ใช่ค่าใน dict ที่เก็บไว้ retry)
- [tests/test_r26_ctrl_key_characterization.py:407-445, robot_tests/DBConnectorLibrary.py:1368-1396] `LoadKeyboardLayoutW(..., KLF_ACTIVATE)` โหลด layout ไทยเข้า session ของผู้ใช้โดยไม่ `UnloadKeyboardLayout` — เครื่องที่ไม่ได้ติดตั้งภาษาไทยจะเห็นภาษาไทยโผล่ในแถบภาษาหลังรัน test; restore ทำแค่ `ActivateKeyboardLayout(previous)` — พิจารณา unload เมื่อเป็นคนโหลดเอง (เช็คจาก `GetKeyboardLayoutList` ก่อนโหลด)
- [tests/test_r8_load_jobs_writeback.py:1033-1037 `_LogPane.insert`] `except Exception: pass` ใน stub กลืน error ของ stdout ที่ patch ไว้ — ถ้า test ตั้งใจจำลอง console เสีย (cp874) ให้เขียน comment ว่าทำไม หรือใช้ list แยกแทนการเขียนลง `sys.stdout`

## ข้อเปิดจาก review เดิม (ยังไม่ทำ — ยังไม่กำหนดรอบ)
- D1 แตก `__init__` (~1,200 บรรทัด) เป็น `_build_*()`
- D2 แตก dialog ยักษ์ (`show_enhanced_table_data_selection_dialog` ยังไม่มี test, `load_excel_template_dialog`, `export_jobs_to_excel`, `show_script_groups_dialog`, `show_reset_parameter_dialog`, `list_tables` indent 15 ระดับ)
- D3 รวม debounce/search/values canvas ที่ซ้ำระหว่าง reset dialog กับ Excel dialog
- D4 [handoff_gui.py] contract ของ `HandoffGlueMixin` เป็น `typing.Protocol` + init state `_handoff_*` ใน `start_handoff_listener`
- นอก scope ที่ตัดสินแล้ว: สี hex / font `"Arial"` ที่ไม่ map 1:1 กับ `UI[...]`, type hints ครบ 100%
