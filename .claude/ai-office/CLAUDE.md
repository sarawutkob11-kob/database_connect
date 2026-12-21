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
| `bug-hunter` | ไล่หาบัคพร้อมหลักฐาน ใช้เมื่อผู้ใช้ขอ "หาบัค" (อ่านอย่างเดียว ไม่อยู่ใน workflow ปกติ) | — (รายงานกลับหัวหน้า) |

## Workflow
1. ผู้ใช้ส่ง requirement → เรียก `pm` เขียน `docs/spec.md`
2. **🛑 จุดอนุมัติที่ 1:** สรุป spec ให้ผู้ใช้ดู แล้วรอผู้ใช้อนุมัติก่อนไปต่อ
3. เรียก `architect` เขียน `docs/design.md` และ `docs/tasks.md`
4. วนทำทีละ task ตามลำดับใน `docs/tasks.md`:
   - เรียก `developer` ทำ task นั้น
   - เรียก `qa-tester` ทดสอบ task นั้น
   - ถ้า test ไม่ผ่าน → ส่งรายงานบั๊กกลับให้ `developer` แก้ (วนได้สูงสุด 3 รอบ ถ้าเกินให้หยุดและแจ้งผู้ใช้)
   - ถ้าแก้บั๊กเดิมไม่ผ่านครบ 2 รอบ หรือ task แตะ thread / concurrency / event loop หนัก → เรียก `developer` ด้วย model opus (override ตอนเรียก)
5. เมื่อทุก task ผ่าน → เรียก `code-reviewer` เขียน `docs/review.md`
6. ถ้า review มีปัญหาระดับ 🔴 Critical → ส่งกลับ `developer` แก้ แล้วรัน `qa-tester` ซ้ำ
7. **🛑 จุดอนุมัติที่ 2:** สรุปผลงานให้ผู้ใช้ รอผู้ใช้อนุมัติก่อน commit / merge

## กฎของออฟฟิศ
- `docs/` คือกระดานกลาง ทุก agent ต้องอ่านไฟล์ที่เกี่ยวข้องก่อนเริ่มงานเสมอ
- งานที่ไม่ได้อยู่ใน spec ห้ามทำเอง ให้ถามผู้ใช้ก่อน (ป้องกัน scope creep)
- ห้าม commit, push หรือลบไฟล์ในโปรเจกต์โดยไม่ได้รับอนุมัติจากผู้ใช้ (ไฟล์ทดลองที่ agent สร้างเองในโฟลเดอร์ temp ของระบบลบได้)
- สถานะ task ใน `docs/tasks.md` ใช้: `[ ]` ยังไม่เริ่ม, `[~]` กำลังทำ, `[x]` เสร็จและ test ผ่าน, `[!]` ติดปัญหา
- งานที่เสร็จและ commit แล้ว ให้ลบเนื้อหาออกจาก `docs/` (spec, design, tasks, review) เพื่อลด token: ไม่ย้ายไปไฟล์ archive, เหลือไว้เฉพาะข้อที่ยังเปิดอยู่และบรรทัดชี้ไป git history, ห้ามลบขณะ agent อื่นกำลังแก้ไฟล์นั้น

## ข้อมูลโปรเจกต์
<!-- แก้ส่วนนี้ให้ตรงกับโปรเจกต์ของคุณ agent ทุกตัวอ่านจากที่นี่ -->
- ภาษา: <เช่น Python 3.x, TypeScript>
- Test framework: <ชื่อ framework>
- คำสั่งรัน test: `<คำสั่ง>`
- Style / มาตรฐานโค้ด: <เช่น PEP 8 + type hints>
- Test isolation: <ข้อมูลหรือระบบที่ test ห้ามแตะ>

## จุดเสี่ยงสำหรับ bug-hunter
<!-- จุดที่พลาดแล้วเสียหายในโปรเจกต์นี้ และเอกสารที่ต้องอ่านก่อน (ไม่มีก็เว้นว่าง) -->
- <จุดเสี่ยง>

## กฎเฉพาะโปรเจกต์
<!-- ขั้นตอนที่ต้องทำทุกครั้งหลังแก้โค้ด เช่น build, lint, format (ไม่มีก็ลบหัวข้อนี้ทิ้ง) -->
- <กฎ>
