# Tasks — database_connect_gui

> งานที่เสร็จแล้วถูกลบออกจากไฟล์นี้เพื่อลด token ตามคำสั่งผู้ใช้ — ดูย้อนหลังได้จาก git history (Round 1–15: `git show ef6d896:docs/<file>`, Round 16: `git show 1373c92:docs/<file>`, Round 17: `git show b790c74:docs/<file>`, Round 18: `git show 356eab5:docs/<file>`, Round 19: `git show ce76624:docs/<file>`, Round 20–21: `git show 5604d6e:docs/<file>`, Review 15–17 Dec W1–W18: `git show d35d6eb:docs/<file>`, W19–W20: `git show daf14a3:docs/<file>`, W21 + Refactor handoff glue: `git show 394427a:docs/<file>`, Round 24: `git show 2dbef2a:docs/<file>`, Round 25: `git show 45f5e94:docs/<file>`, Round 26: `git show 6edc0d8:docs/<file>`, T36–T39: `git show fe64c17:docs/<file>`, Round 27 (T40–T44): `git show dd313f3:docs/<file>`, R1–R3: `git show 5cb8941:docs/<file>`)

## งานเปิด

- [x] S1: กด Stop ก่อน Export ได้งานสำเร็จสักงาน ต้องเก็บไฟล์ Excel เดิมไว้ (ผู้ใช้อนุมัติ 2026-12-25)
  - เงื่อนไข: กด Stop แล้ว และยังไม่มีงานใด export ข้อมูลสำเร็จ (ok + warnings = 0) รวมกรณี query แรกถูกยกเลิกกลางทางจนนับเป็น Failed
  - เกณฑ์ผ่าน 1: ไฟล์เดิมเหมือนเดิมทุก byte; ถ้าเดิมไม่มีไฟล์ ต้องไม่สร้างไฟล์; ไม่มีไฟล์ temp ค้าง
  - เกณฑ์ผ่าน 2: Logs / สถานะ / หน้าต่างผล บอกว่าหยุดแล้วและไม่ได้ export ไม่ขึ้น "✅ Export Excel เรียบร้อย" และไม่ขึ้นเป็น error
  - เกณฑ์ผ่าน 3: หยุดหลังมีงานสำเร็จอย่างน้อยหนึ่งงาน และ Export ที่ไม่ได้กด Stop (รวมทุกงาน Failed) ได้ผลเหมือนเดิม

- [x] R4: ลบไฟล์ temp ของ Export Excel ต้องลองซ้ำเมื่อไฟล์ถูกล็อกชั่วคราว (🟡 จาก review ของ S1)
  - เกณฑ์ผ่าน 1: ถ้าการลบได้ `PermissionError` แล้วหายล็อกภายในช่วงลองซ้ำ (`EXPORT_REPLACE_RETRY_DELAYS`) ต้องไม่มี `*.tmp.xlsx` ค้างและไม่มีคำเตือน
  - เกณฑ์ผ่าน 2: ถ้ายังล็อกอยู่หลังลองครบ ให้เตือนใน Logs เหมือนเดิม ไฟล์เดิมไม่ถูกแตะ และปุ่ม Export กลับมาใช้ได้

### รอผู้ใช้
- ตรวจมือ AC-62 และ AC-75 (ขั้นตอนใน `docs/spec.md`)

### งานเลื่อน (ยังไม่กำหนดรอบ)
- กลุ่ม D (D1–D4, AC-33..AC-39) ดู `docs/spec.md`; 🟢 ที่เหลือใน `docs/review.md`
- จากผลตรวจ 2026-12-24: Load Excel/Reset Parameter dialog ช้าเมื่อค่าหลายพัน (checkbox ต่อค่า; หน้าตาจะเปลี่ยน); บรรทัด SQL เดียวยาวมากยังไฮไลต์ช้า; Export CSV บน main thread (100k ค้าง 3.3 s); Export Excel write-only ตาม FIX_PLAN 11.4 (100k ใช้ 1.3 GB); Y1 auto-sync timer ผูก dialog ของ Excel tool; Y4 `*.tmp.xlsx` ค้างเมื่อปิดระหว่าง export; Y5 handoff ไม่ปิด pipe handle เมื่อ error ติดกัน
