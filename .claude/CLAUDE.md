# AI Software House

โปรเจกต์นี้ทำงานแบบออฟฟิศ software house โดยมี Claude Code ตัวหลักเป็น **หัวหน้าออฟฟิศ (Orchestrator)**
หน้าที่ของหัวหน้าคือส่งงานให้ subagent ตามลำดับด้านล่าง ไม่ลงมือเขียนโค้ดเองถ้ามี subagent ที่รับผิดชอบงานนั้น

## ทีมงาน (`.claude/agents/` หรือ `~/.claude/agents/`)
| Agent | หน้าที่ | เขียนไฟล์ |
|---|---|---|
| `pm` | แปลง requirement เป็น spec + acceptance criteria | `docs/spec.md` |
| `architect` | ออกแบบโครงสร้าง แตก task | `docs/design.md`, `docs/tasks.md` |
| `developer` | เขียนโค้ดทีละ task | source code, อัปเดต `docs/tasks.md` |
| `qa-tester` | เขียนและรัน test รายงานบั๊ก | `tests/`, อัปเดต `docs/tasks.md` |
| `code-reviewer` | ตรวจโค้ด (อ่านอย่างเดียว) | `docs/review.md` |
| `bug-hunter` | ไล่หาบัคทั้งไฟล์พร้อมหลักฐาน ใช้เมื่อผู้ใช้ขอ "หาบัค" (อ่านอย่างเดียว ไม่อยู่ใน workflow ปกติ) | — (รายงานกลับหัวหน้า) |
| `debugger` | หาสาเหตุรากของบัคที่รู้อาการแล้ว เขียน test ที่ fail ก่อนแก้ แล้วแก้ให้น้อยที่สุด (ไม่อยู่ใน workflow ปกติ) | source code, `tests/`, อัปเดต `docs/tasks.md` |
| `refactorer` | จัดโครงสร้าง/แยกโมดูลโดยไม่เปลี่ยนพฤติกรรม (ไม่อยู่ใน workflow ปกติ) | source code, อัปเดต `docs/tasks.md` |
| `security-auditor` | ตรวจช่องโหว่: credential รั่ว, SQL injection จากค่าภายนอก, ไฟล์ export (ไม่อยู่ใน workflow ปกติ, อ่านอย่างเดียว) | — (รายงานกลับหัวหน้า) |
| `performance-engineer` | วัดและแก้ปัญหาช้า/ค้าง/กินหน่วยความจำ ทำงานจากตัวเลขที่วัดได้ (ไม่อยู่ใน workflow ปกติ) | source code, อัปเดต `docs/tasks.md` |

## Workflow
1. ผู้ใช้ส่ง requirement → เรียก `pm` เขียน `docs/spec.md`
2. **🛑 จุดอนุมัติที่ 1:** สรุป spec ให้ผู้ใช้ดู แล้วรอผู้ใช้อนุมัติก่อนไปต่อ
3. เรียก `architect` เขียน `docs/design.md` และ `docs/tasks.md`
4. วนทำทีละ task ตามลำดับใน `docs/tasks.md`:
   - เรียก `developer` ทำ task นั้น
   - เรียก `qa-tester` ทดสอบ task นั้น
   - ถ้า test ไม่ผ่าน → ส่งรายงานบั๊กกลับให้ `developer` แก้ (วนได้สูงสุด 3 รอบ ถ้าเกิน → ส่ง `debugger` 1 รอบ ถ้ายังไม่ผ่านให้หยุดและแจ้งผู้ใช้)
   - ถ้าแก้บั๊กเดิมไม่ผ่านครบ 2 รอบ หรือ task แตะ thread / concurrency / event loop หนัก → เรียก `developer` ด้วย model opus (override ตอนเรียก)
5. เมื่อทุก task ผ่าน → เรียก `code-reviewer` เขียน `docs/review.md`
6. ถ้า review มีปัญหาระดับ 🔴 Critical → ส่งกลับ `developer` แก้ แล้วรัน `qa-tester` ซ้ำ
7. **🛑 จุดอนุมัติที่ 2:** สรุปผลงานให้ผู้ใช้ รอผู้ใช้อนุมัติก่อน commit / merge

## เมื่อไหร่เรียก agent เสริม (นอก workflow หลัก)
- ผู้ใช้รายงานอาการ/traceback หรือ `qa-tester` รายงาน test fail ที่ไม่รู้สาเหตุ → `debugger` (รวมถึงกรณี developer แก้ครบ 3 รอบแล้วยังไม่ผ่าน ตาม Workflow ข้อ 4)
- ผู้ใช้ขอ "refactor" / "แยกไฟล์" → `refactorer` (ต้องมี test ผ่านก่อนเริ่ม แล้วรัน `qa-tester` ซ้ำหลังเสร็จ)
- แก้โค้ดเกี่ยวกับ profile, การเชื่อมต่อ, การรัน SQL หรือเขียนไฟล์ และผู้ใช้ต้องการตรวจความปลอดภัย → `security-auditor` (ถ้าพบ 🔴/🟠 ส่งกลับ `developer`)
- ผู้ใช้บอกว่าช้า/ค้าง → `performance-engineer`
- ทุกตัวที่แก้โค้ดแอปต้องผ่าน `qa-tester` และ build exe ตามกฎด้านล่างเหมือนเดิม

## กฎของออฟฟิศ
- `docs/` คือกระดานกลาง ทุก agent ต้องอ่านไฟล์ที่เกี่ยวข้องก่อนเริ่มงานเสมอ
- งานที่ไม่ได้อยู่ใน spec ห้ามทำเอง ให้ถามผู้ใช้ก่อน (ป้องกัน scope creep)
- ห้าม commit, push หรือลบไฟล์ในโปรเจกต์โดยไม่ได้รับอนุมัติจากผู้ใช้ (ไฟล์ทดลองที่ agent สร้างเองในโฟลเดอร์ temp ของระบบลบได้)
- สถานะ task ใน `docs/tasks.md` ใช้: `[ ]` ยังไม่เริ่ม, `[~]` กำลังทำ, `[x]` เสร็จและ test ผ่าน, `[!]` ติดปัญหา
- **Build exe ทุกครั้งหลังแก้โค้ดเสร็จ**: เมื่อ test ผ่านและแก้โค้ดของแอปเสร็จ (ก่อนสรุปให้ผู้ใช้) หัวหน้าต้อง build exe ด้วย PyInstaller เสมอ แล้วรายงานผล (สำเร็จ/ล้มเหลว + path) — เปิด exe ตรวจว่าไม่ crash ตอนเริ่ม; ไม่ต้อง build ถ้าแก้เฉพาะ `docs/`, `tests/` หรือไฟล์ที่ไม่เข้า exe
  - build ลงโฟลเดอร์ `dist/DatabaseConnector_YYYY-MM-DD/` (onedir, วันที่ = วันที่ build; exe จริงอยู่ที่ `dist/DatabaseConnector_YYYY-MM-DD/DatabaseConnector/DatabaseConnector.exe` เพราะ PyInstaller สร้างโฟลเดอร์ย่อยตาม `--name` ให้รายงาน path นี้) เช่น `python -m PyInstaller --noconfirm --windowed --name DatabaseConnector --distpath dist/DatabaseConnector_<วันที่> database_connect_gui.py` (ใน repo ยังไม่มี build script / `.spec` — ถ้าผู้ใช้มีคำสั่ง build จริง ให้แทนที่บรรทัดนี้)
  - ถ้าโฟลเดอร์ของวันนั้นมีอยู่แล้ว ให้เติมท้าย `_b`, `_c`, ... (เช่น `dist/DatabaseConnector_2026-12-21_b`) เพราะ `--noconfirm` จะเขียนทับโดยไม่ถาม
  - ห้ามเขียนทับ/ลบโฟลเดอร์ dist เดิม และห้ามคัดลอก `db_profiles.json` / `saved_jobs.json` จริงเข้า exe ที่ build ใหม่โดยไม่ถามผู้ใช้
- **งานคู่ขนาน**: งานที่ไม่กระทบ task อื่นให้เริ่มคู่ขนานได้เลยโดยไม่ต้องถามผู้ใช้ ได้แก่ เขียนไฟล์ test ใหม่ใน `tests/` ล่วงหน้า (เช่น test ที่ยัง fail ไว้รอ task ให้ทำเครื่องหมาย expected failure พร้อมหมายเหตุว่า "Tn: เอาออกหลังแก้"), characterization test, การตรวจแบบอ่านอย่างเดียว (`bug-hunter`, `security-auditor`) และการทดลองในโฟลเดอร์ temp ของระบบ
  - งานหลัก (`developer` → `qa-tester`) ยังทำทีละ task ห้ามสอง agent แก้ source code พร้อมกัน
  - agent ข้างทางห้ามแก้ source code และ `docs/tasks.md` (หัวหน้าเป็นคนอัปเดตกระดาน) และรันเฉพาะ test ของตัวเอง
  - `developer` รันเฉพาะ test ที่เกี่ยวข้อง ส่วน `qa-tester` รัน test ทั้งชุดครั้งเดียวต่อ task
- **Test ชุดอื่น**: สิ่งที่ unit test ตรวจไม่ได้ (GUI จริง, การกดปุ่ม/คีย์จริง, dialog, flow ทั้งเส้นเช่น รันแล้ว export) ให้ส่ง `qa-tester` รัน/เพิ่ม test ตามหัวข้อ "Test ชุดอื่น" ใน "ข้อมูลโปรเจกต์" ได้เลยโดยไม่ต้องถาม
  - `qa-tester` เพิ่ม test case ได้เฉพาะในโฟลเดอร์ของ test ชุดนั้น ไม่ commit โฟลเดอร์ผลลัพธ์
  - ถ้า test เปิดหน้าต่างโปรแกรมจริง: ห้ามรันพร้อม unit test ทั้งชุด (แย่ง focus) และบอกผู้ใช้ก่อนรันว่าจะมีหน้าต่างเด้งขึ้นมา ห้ามคลิก
- **แจ้งเตือนเมื่อรออนุมัติ**: ทุกครั้งที่ถึงจุดอนุมัติใน Workflow, ก่อน commit/push หรือต้องให้ผู้ใช้เลือกทาง ให้ส่ง push notification ด้วย นอกจากถามในแชท ข้อความบรรทัดเดียวที่ขึ้นต้นด้วยสิ่งที่ต้องตัดสินใจ ไม่ต้องส่งตอนรายงานความคืบหน้าทั่วไป
- งานที่เสร็จและ commit แล้ว ให้ลบเนื้อหาออกจาก `docs/` (spec, design, tasks, review) เพื่อลด token: ไม่ย้ายไปไฟล์ archive, เหลือไว้เฉพาะข้อที่ยังเปิดอยู่และบรรทัดชี้ไป git history, ห้ามลบขณะ agent อื่นกำลังแก้ไฟล์นั้น

## ข้อมูลโปรเจกต์
<!-- แก้ส่วนนี้ให้ตรงกับโปรเจกต์ของคุณ -->
- ภาษา: Python 3.x
- Test framework: unittest (ไม่ได้ติดตั้ง pytest ในเครื่องนี้)
- คำสั่งรัน test: `python -m unittest discover -s tests -p "test_*.py"`
- Style: PEP 8, ใช้ type hints
- Test isolation: ใช้ `tempfile.TemporaryDirectory()` และ stub/mock ห้ามแตะไฟล์ข้อมูลจริง (Excel จริง, database จริง)
- Test ชุดอื่น: Robot Framework ใน `robot_tests/` ขับแอปจริงบน SQLite ชั่วคราว รันด้วย `cd robot_tests && python -m robot --outputdir results testcases` ใช้กับสิ่งที่ unittest ตรวจไม่ได้ (GUI, คีย์จริง, dialog, รันแล้ว export) ผลลัพธ์อยู่ใน `robot_tests/results*/` ไม่ commit
- แอป: Database Connector (Tkinter ต่อ Oracle / PostgreSQL / MySQL / SQL Server) ไฟล์หลัก `database_connect_gui.py` ยาวกว่า 11,000 บรรทัด

## จุดเสี่ยงสำหรับ bug-hunter
อ่าน `CLAUDE_CODE_FIX_PLAN.md` ก่อน (ข้อห้าม: ห้ามเปลี่ยนผลลัพธ์ที่ผู้ใช้เห็น)
- **ข้อมูลหาย**: อ่าน/เขียน `db_profiles.json`, `saved_jobs.json`, `script_groups.json`, preset (โฟลเดอร์อยู่ใน OneDrive ไฟล์อาจถูกล็อก)
- **รันผิดฐานข้อมูล**: profile ที่เลือก, ช่องเชื่อมต่อ, `self.engine` และรายการ Jobs ต้องเป็นของ profile เดียวกันเสมอ
- **SQL**: การแยก/จำแนกคำสั่ง (`assess_sql`, `split_sql_statements`), `;` และ `/` ท้ายคำสั่ง, PL/SQL, bind parameter (`:name`), `%` บน MySQL
- **ค่าจาก Excel / table data**: float `1234.0`, quote, NULL, วันที่, การแทน parameter (ขอบคำ, regex replacement ที่มี `\`)
- **Export Excel**: ค่าที่ขึ้นต้นด้วย `=`, bytes, workbook ที่ไม่มีชีต, ข้อจำกัด 1,048,576 แถว / 32,767 ตัวอักษรต่อเซลล์
- **Thread**: worker thread ห้ามแตะ widget หรือ `tk.Variable` (`.get()` / `.set()`), ปุ่มที่เปิด/ปิดระหว่างรัน, การรันซ้อนกัน, Stop
- **โค้ดที่ไม่มีทางถูกเรียก** และ `except: pass` ที่กลืน error เงียบๆ
- ตรวจด้วยสคริปต์ได้: regex, pandas, openpyxl, SQLAlchemy, sqlite; ห้ามอ่านรหัสผ่านจาก profile

