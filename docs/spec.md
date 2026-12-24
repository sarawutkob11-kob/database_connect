# Spec — database_connect_gui

> AC ล่าสุด: AC-76

> งานที่เสร็จแล้ว (Round 1–26) ถูกลบออกจากไฟล์นี้เพื่อลด token ตามคำสั่งผู้ใช้ — ดูย้อนหลังได้จาก git history (Round 1–15: `git show ef6d896:docs/<file>`, Round 16: `git show 1373c92:docs/<file>`, Round 17: `git show b790c74:docs/<file>`, Round 18: `git show 356eab5:docs/<file>`, Round 19: `git show ce76624:docs/<file>`, Round 20–21: `git show 5604d6e:docs/<file>`; Round 24: `git show 2dbef2a:docs/<file>`; Refactor handoff glue: `git show 394427a:docs/<file>`; Round 26: `git show 6edc0d8:docs/<file>`)

## Round 27 — Connect ไม่ทำให้หน้าจอค้าง (Y3) และปุ่ม Stop หยุด Tables / query PostgreSQL (Y2)

สถานะ: **อนุมัติแล้ว** (2026-12-24)

### เป้าหมาย
- ผู้ใช้ยังใช้งานหน้าต่างได้ (ย้าย, เลื่อน, ปิด) ระหว่าง Connect ที่ช้าหรือต่อไม่ติด (Oracle ปัจจุบันค้างได้ถึงประมาณ 20 s)
- Test Connection ของ PostgreSQL ได้ผลเสมอ ไม่รอไม่มีกำหนดเมื่อ server ไม่ตอบหลังต่อติดแล้ว
- ปุ่ม Stop หยุดงาน Tables ได้จริง และยกเลิก query PostgreSQL ที่กำลังรันได้

### ขอบเขต (In scope)
- Connect (ปุ่ม Connect และปุ่ม "ลองใหม่" ใน dialog error)
- เพดานเวลาของ Test Connection PostgreSQL (dialog New Profile)
- Stop ระหว่าง Tables (ทั้งโหมด database เดียว และโหมดทุก database)
- Stop ยกเลิก query PostgreSQL ที่กำลังรัน (Run, Job, Run all / Group, Export ที่กำลัง query, Tables)
- เมื่อส่งคำสั่งยกเลิก PostgreSQL ไม่สำเร็จหรือหมดเวลา หรือส่งสำเร็จแต่ query ไม่จบภายใน 10 s: ตัด connection ฝั่งโปรแกรมเพื่อให้งานจบ

### นอกขอบเขต (Out of scope)
- Y1, Y4, Y5, Export CSV/Excel, dialog ช้า, ไฮไลต์ SQL ช้า, กลุ่ม D (D1–D4 ยังเลื่อน)
- การยกเลิก query ของ MySQL และ SQL Server (ข้อความและพฤติกรรมคงเดิม)
- เพดานเวลาของ query PostgreSQL ปกติ (ผู้ใช้ตกลงแล้วว่าไม่มี)
- ปุ่มยกเลิกการ Connect
- การเปลี่ยนเพดานเวลา connect ของฐานข้อมูลอื่น

### User stories
- ในฐานะผู้ใช้ ฉันต้องการให้หน้าต่างไม่ค้างระหว่าง Connect เพื่อรู้ว่าโปรแกรมยังทำงานอยู่ และปิดได้ถ้าไม่อยากรอ
- ในฐานะผู้ใช้ ฉันต้องการให้ Test Connection จบด้วยผลสำเร็จหรือไม่สำเร็จ เพื่อไม่ต้องปิด dialog ทิ้ง
- ในฐานะผู้ใช้ ฉันต้องการกด Stop เพื่อเลิก Tables หรือ query PostgreSQL ที่ใช้เวลานาน เพื่อทำงานอื่นต่อ

### Acceptance criteria

**Connect (Y3)**
- AC-52: Given การเชื่อมต่อจำลองที่ค้าง, When กด Connect, Then ภายใน 1 s event loop ยังประมวลผล callback ที่ตั้งเวลาไว้ได้ และงานเครือข่ายรันนอก main thread โดย thread นั้นไม่อ่านหรือเขียน widget / `tk.Variable`
- AC-53: Given Connect สำเร็จ, When งานจบ, Then ผลเหมือนเดิมทุกอย่าง: status label, ปุ่ม Run/Tables เปิด, ข้อความและลำดับใน Execution Logs (รวมบรรทัด ODBC driver ของ SQL Server), popup Success, engine และรหัสผ่านผูกกับ connection ใหม่, engine เก่าถูก dispose
- AC-54: Given Connect ล้มเหลว, When งานจบ, Then ผลเหมือนเดิม: connection เก่าถูกปิด, status "Connection Failed", ปุ่ม Run/Tables ปิด, ข้อความ error ปิดบังรหัสผ่าน, dialog มี "แก้ไขข้อมูลเชื่อมต่อ" / "ลองใหม่" และ "ลองใหม่" เริ่ม Connect ใหม่แบบไม่ค้าง
- AC-55: Given กำลัง Connect, Then status label แสดง "⏳ Connecting..." และปุ่ม Connect / Run / Tables ถูกปิดชั่วคราว; เมื่อสำเร็จหรือล้มเหลว สถานะและปุ่มเป็นไปตาม AC-53 / AC-54 (ปุ่ม Connect กดได้อีก)
- AC-56: Given กำลัง Connect, When สั่ง Run (ปุ่มและ Ctrl+Enter), Tables, Export, รัน Job / Group, Connect ซ้ำ, เปลี่ยน / สร้าง / บันทึก / ลบ Profile หรือมี handoff เข้ามา, Then ไม่มีงานใดเริ่ม (ไม่รันบน connection เก่า), Profile ที่เลือกไม่เปลี่ยน, มีการเชื่อมต่อเกิดขึ้นครั้งเดียว, handoff ได้สถานะ busy
- AC-57: Given กำลัง Connect, When ผู้ใช้แก้ช่องเชื่อมต่อ, Then ปลายทาง, ConnectionInfo (รวมชื่อ Profile) และรหัสผ่านใช้ค่า ณ ตอนกด Connect และหลังสำเร็จมีคำเตือนว่าช่อง Details ต่างจาก connection ตามเดิม โดย Profile, `self.engine` และรายการ Jobs เป็นของ Profile เดียวกัน
- AC-58: Given กำลัง Connect และไม่มีงานอื่น, Then ปุ่ม Stop กดไม่ได้ และไม่แสดง banner "กำลังรัน SQL"
- AC-59: Given กำลัง Connect, When ปิดโปรแกรม, Then หน้าต่างปิดทันทีโดยไม่ถามยืนยัน, ผลที่กลับมาทีหลังไม่แตะ widget ไม่เกิด exception และไม่แสดง popup, process จบได้
- AC-60: Given server PostgreSQL จำลองที่ตอบ login สำเร็จ (ส่งถึง ReadyForQuery) แล้วเงียบ, When กด Connect, Then ภายใน 10 s ต่อการรอคำตอบหนึ่งครั้ง (เผื่อ 2 s) Connect จบแบบล้มเหลวตาม AC-54 (test ของข้อนี้ต้อง fail กับโค้ดก่อนแก้)
- AC-61: Given PostgreSQL ที่ Connect สำเร็จแล้ว, When รัน query นานเกินเพดานเวลาของ Connect (รวมบน connection ที่ pool สร้างใหม่ภายหลัง), Then query จบสำเร็จ ไม่ถูกตัด
- AC-62 [manual]: Connect Oracle ไปยัง host ที่ต่อไม่ติด (เช่น ปิด VPN) ด้วย exe; ระหว่างรอต้องลากหน้าต่างและเลื่อนหน้าจอได้ ไม่ขึ้น "Not Responding" และจบด้วย dialog error

**Test Connection PostgreSQL**
- AC-63: Given server PostgreSQL จำลองที่ตอบ login สำเร็จ (ส่งถึง ReadyForQuery) แล้วเงียบ, When กดทดสอบการเชื่อมต่อ, Then ภายใน 10 s ต่อการรอคำตอบหนึ่งครั้ง (เผื่อ 2 s) แสดง "เชื่อมต่อไม่สำเร็จ", ปุ่มทดสอบกดได้อีก และ connection หลักไม่เปลี่ยน (test ของข้อนี้ต้อง fail กับโค้ดก่อนแก้)
- AC-64: Given server ตอบปกติ หรือเป็นฐานข้อมูลชนิดอื่น, When ทดสอบ, Then ข้อความและผลเหมือนเดิม
- AC-76: (regression) Given server PostgreSQL จำลองที่รับ TCP แล้วเงียบตั้งแต่ต้น (ไม่ตอบ login), When กด Connect หรือทดสอบการเชื่อมต่อ, Then ยังจบแบบล้มเหลวภายใน 10 s (เผื่อ 2 s) เช่นเดียวกับโค้ดก่อนแก้

**Stop กับ Tables (Y2)**
- AC-65: Given Tables โหมดทุก database กำลังรัน, When กด Stop ในหน้าต่าง Loading, Then หลังคำสั่งที่กำลังทำอยู่จบหรือถูกยกเลิก ไม่มีการต่อ database หรืออ่าน schema ถัดไป
- AC-66: Given Tables โหมด database เดียว, When กด Stop, Then ไม่มีการอ่าน schema ถัดไป
- AC-67: Given Tables ถูก Stop, When งานจบ, Then หน้าต่าง Loading ปิด, ปุ่ม Tables กลับเป็นปกติ, Execution Logs บอกว่าหยุดแล้วและผลไม่ครบ, ไม่เปิดหน้าต่างผลของรายการบางส่วน แต่แจ้งจำนวน table ที่พบแล้วใน Logs, ไม่มี dialog error และ error ที่เกิดจากการยกเลิกไม่ถูกรายงานเป็นความล้มเหลว
- AC-68: Given เคยกด Stop มาก่อน (Tables หรืองานอื่น), When รัน Tables ใหม่โดยไม่กด Stop, Then ได้รายการครบเหมือนเดิมทั้งข้อมูล ลำดับ และข้อความ

**Stop กับ query PostgreSQL**
- AC-69: Given query PostgreSQL กำลังรัน (Run, Job, Run all / Group, Export), When กด Stop, Then Logs ขึ้นทันที (ก่อนรู้ผล) ว่ากำลังยกเลิกและงานที่เหลือจะถูกข้าม, มีการส่ง `pg_cancel_backend` ของ backend ที่รัน query นั้นผ่าน connection ใหม่, เมื่อรู้ผลจึงขึ้นผลและจำนวน query ที่ยกเลิกในรูปแบบเดียวกับ Oracle, ไม่ขึ้นข้อความเดิมว่า driver ยกเลิก query ที่กำลังรันไม่ได้, query จบด้วยสถานะถูกยกเลิก, งานที่เหลือถูกข้าม, บรรทัดของ Stop ไม่หายเมื่อ Logs ถูกล้างตอนจบงาน, รันครั้งถัดไปทำได้ปกติ
- AC-70: Given query ที่ยังรันอยู่เป็นของ connection ก่อนหน้า (server / user อื่น), When กด Stop, Then คำสั่งยกเลิกส่งไปยังปลายทางของ query นั้นเท่านั้น ไม่ใช้ปลายทางของ connection ปัจจุบันหรือช่อง Details และยกเลิกเฉพาะ backend ที่โปรแกรมนี้กำลังใช้
- AC-71: Given query PostgreSQL กำลังรัน และ (ก) คำสั่งยกเลิกส่งไม่สำเร็จ (ต่อใหม่ไม่ได้, server ตอบ error หรือ `false`) หรือไม่ได้คำตอบใน 10 s หรือ (ข) คำสั่งยกเลิกส่งสำเร็จ แต่ query เดิมยังไม่จบภายใน 10 s หลังจากนั้น, When กด Stop, Then
  - หน้าจอไม่ค้าง และ Logs บอกสาเหตุที่ตัด connection (ไม่มีรหัสผ่าน): กรณี (ก) บอกว่ายกเลิกไม่สำเร็จ; กรณี (ข) บอกว่า query ไม่จบภายใน 10 s หลังส่งคำสั่งยกเลิก และไม่บอกว่าส่งคำสั่งยกเลิกไม่สำเร็จ
  - โปรแกรมตัด connection ฝั่งโปรแกรมของ query นั้น; งานจบ (เผื่อ 2 s หลังเข้าเงื่อนไข ก หรือ ข), งานที่เหลือถูกข้าม และรันงานใหม่ได้
  - connection ที่ถูกตัดไม่ถูกนำกลับมาใช้อีก
  - Logs เตือนว่าไม่ทราบว่า INSERT/UPDATE (หรือคำสั่งแก้ข้อมูลอื่น) สำเร็จบน server หรือไม่ ให้ตรวจสอบก่อนรันซ้ำ
  - ไม่มี dialog เพิ่มจากการยกเลิก
  - ถ้าคำสั่งยกเลิกส่งสำเร็จ และ query จบภายใน 10 s หลังจากนั้น จะไม่ตัด connection
- AC-72: Given กด Stop แล้วการยกเลิกยังไม่จบ (แม้ query เดิมจบไปแล้ว), When ผู้ใช้สั่งรันงานใหม่, Then งานใหม่ยังไม่เริ่ม และ Logs ขึ้นข้อความ busy เดิม ("⏳ <งาน>: ทำไม่ได้ระหว่างที่มีงานรันอยู่ — รอให้งานเสร็จหรือกด ⏹ Stop ก่อน"); "การยกเลิกจบ" รวมช่วงรอ query เดิมจบหรือถูกตัดตาม AC-71 ใช้เวลารวมไม่เกินประมาณ 20 s (เผื่อ 2 s) นับจากกด Stop และถ้า query จบแล้วไม่ต้องรอจนครบเวลา; หลังจากนั้นเริ่มงานใหม่ได้ และ query ของงานใหม่ไม่ถูกยกเลิกหรือถูกตัดโดย Stop ครั้งก่อน
- AC-73: Given Tables บน PostgreSQL กำลังรอ query (ทั้งบน connection หลักและ connection ราย database), When กด Stop, Then query นั้นถูกยกเลิก (หรือถูกตัดตาม AC-71 ถ้ายกเลิกไม่สำเร็จ หรือยกเลิกสำเร็จแต่ query ไม่จบภายใน 10 s) และจบตาม AC-67
- AC-74: Given Oracle, MySQL หรือ SQL Server, When กด Stop ระหว่างรัน query / Job, Then การยกเลิกและข้อความเหมือนเดิม
- AC-75 [manual]: ต่อ PostgreSQL จริง รัน `SELECT pg_sleep(60)` แล้วกด Stop; query ต้องจบภายในไม่กี่วินาที, `pg_stat_activity` ไม่มี query นั้นค้าง และรัน `SELECT 1` ต่อได้

### ข้อจำกัด / สมมติฐาน
- ตาม `CLAUDE_CODE_FIX_PLAN.md`: ห้ามเปลี่ยนผลลัพธ์ที่ผู้ใช้เห็น ยกเว้นที่ระบุใน AC และการตัดสินใจด้านล่าง; worker thread ห้ามแตะ widget / `tk.Variable`
- test เดิมที่เรียก `connect_database` แล้วคาดผลทันที และ keyword Connect ของ Robot อาจต้องปรับให้รอผล โดยค่าที่ assert คงเดิม
- `pg_cancel_backend` ใช้ user เดียวกับ connection เดิม; ถ้า server ไม่อนุญาตหรือ connection เต็ม จะเข้ากรณี AC-71
- การตัด connection ฝั่งโปรแกรม (AC-71) ไม่ได้หยุดคำสั่งบน server เสมอไป คำสั่งอาจยังรันและสำเร็จต่อได้
- MySQL / SQL Server: Stop ระหว่าง Tables มีผลหลังคำสั่งที่กำลังทำอยู่จบ
- การยกเลิก DML ที่ commit ไปแล้วไม่ได้ย้อนข้อมูลกลับ

### การตัดสินใจของผู้ใช้
- Q1: ระหว่าง Connect ใช้ status label "⏳ Connecting..." และปิดปุ่ม Connect / Run / Tables ชั่วคราว
- Q2: ปิดโปรแกรมระหว่าง Connect ได้เลย ไม่ถามยืนยัน
- Q3: Connect ของ PostgreSQL มีเพดาน 10 s ต่อการรอคำตอบแต่ละครั้งเฉพาะช่วงเชื่อมต่อ หลังเชื่อมต่อสำเร็จ query ไม่มีเพดาน
- Q4: Test Connection ของ PostgreSQL ใช้เพดาน 10 s ต่อการรอคำตอบแต่ละครั้ง
- Q5: Stop ระหว่าง Tables ไม่เปิดหน้าต่างผล แจ้งจำนวนที่พบใน Logs
- Q6: ไม่ทำปุ่มยกเลิกการ Connect ในรอบนี้
- Q7: ตัด connection ฝั่งโปรแกรมเมื่อส่งคำสั่งยกเลิกไม่สำเร็จหรือหมดเวลา หรือส่งสำเร็จแต่ query ไม่จบภายใน 10 s หลังจากนั้น

### คำถามที่ยังไม่มีคำตอบ
- ไม่มี

## งานเปิด — กลุ่ม D: Refactor เสี่ยงสูง (เลื่อนจาก Round 26 ตาม Q4; ยังไม่กำหนดรอบ; ต้องเขียน characterization test ก่อนทุกข้อ)
- D1 แตก `__init__` (~1,200 บรรทัด) เป็น `_build_*()` ตามพื้นที่ UI
  - AC-33: Given stub Tk/ttk, When สร้าง GUI, Then widget/attribute ชุดเดียวกัน (snapshot รายชื่อ attribute + ลำดับ pack/grid/bindings หลัก) กับก่อนแก้; AC-34: ลำดับ init ที่มี dependency (profile ก่อน jobs ก่อน listener) คงเดิม (test ลำดับเรียก)
- D2 แตก dialog ยักษ์: `show_enhanced_table_data_selection_dialog` (ไม่มี test — ต้องเขียน test ก่อน), `load_excel_template_dialog`, `export_jobs_to_excel`, `show_script_groups_dialog`, `show_reset_parameter_dialog`, `list_tables` (ลด indent จาก 15 ระดับ)
  - AC-35: Given test ใหม่ที่เขียนกับโค้ดเดิม (ผลลัพธ์ SQL/variable/ไฟล์ export ของแต่ละ dialog), When refactor, Then ผ่านโดยไม่แก้ test; AC-36: `list_tables` ไม่มี indent เกิน 8 ระดับ (AST check) และ `test_list_tables_stop.py` ผ่าน
- D3 รวมโค้ด debounce/search/values canvas ที่ซ้ำระหว่าง reset dialog กับ Excel dialog เป็น helper เดียว
  - AC-37: Given helper, When จำลอง event ค้นหาถี่ ๆ, Then เรียก filter 1 ครั้งหลัง delay และผลกรองเท่าเดิมทั้งสอง dialog
- D4 [handoff_gui.py] เขียน contract ของ `HandoffGlueMixin` เป็น `typing.Protocol` + docstring (ระบุของ host ที่ใช้จริง ~25 ตัว) และ init state `_handoff_*` ใน `start_handoff_listener` แทน `getattr(..., default)`
  - AC-38: Given host stub ที่ขาดเมธอดใน Protocol, When ตรวจด้วย test (hasattr ตามรายการ), Then รายการ contract ตรงกับที่ mixin ใช้จริง (test สแกน `self.<name>` ใน handoff_gui.py เทียบ Protocol); AC-39: Given เรียก method ก่อน `start_handoff_listener`, Then ไม่ AttributeError และค่าเริ่มต้นเท่าเดิม; `test_handoff_*` ทั้งหมดผ่าน

