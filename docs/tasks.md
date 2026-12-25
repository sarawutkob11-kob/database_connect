# Tasks — database_connect_gui

> งานที่เสร็จแล้วถูกลบออกจากไฟล์นี้เพื่อลด token ตามคำสั่งผู้ใช้ — ดูย้อนหลังได้จาก git history (Round 1–15: `git show ef6d896:docs/<file>`, Round 16: `git show 1373c92:docs/<file>`, Round 17: `git show b790c74:docs/<file>`, Round 18: `git show 356eab5:docs/<file>`, Round 19: `git show ce76624:docs/<file>`, Round 20–21: `git show 5604d6e:docs/<file>`, Review 15–17 Dec W1–W18: `git show d35d6eb:docs/<file>`, W19–W20: `git show daf14a3:docs/<file>`, W21 + Refactor handoff glue: `git show 394427a:docs/<file>`, Round 24: `git show 2dbef2a:docs/<file>`, Round 25: `git show 45f5e94:docs/<file>`, Round 26: `git show 6edc0d8:docs/<file>`, T36–T39: `git show fe64c17:docs/<file>`, Round 27 (T40–T44): `git show dd313f3:docs/<file>`)

## งานเปิด

### แก้จาก review Round 27 (ผู้ใช้อนุมัติ 2026-12-25)
- [x] R1: PostgreSQL ที่ค้างช่วง pre-ping ต้องจบเอง (🟠 ใน `docs/review.md`)
  - ไฟล์: `database_connect_gui.py` (`unblock_pg_socket`)
  - เกณฑ์ผ่าน: Connect สำเร็จแล้ว server รับข้อมูลแต่ไม่ตอบ เมื่อสั่ง Run / Job / Export / Tables งานจบแบบล้มเหลวภายใน 10 s ต่อการรอคำตอบหนึ่งครั้ง (เผื่อ 2 s), ปุ่มกลับมาใช้ได้, connection ที่ค้างไม่ถูกใช้ซ้ำ และรันใหม่ได้เมื่อ server กลับมาตอบ; query ที่ช้ากว่าเพดานยังสำเร็จทั้ง connection แรก, connection ใหม่ใน pool และหลังใช้ connection ซ้ำ (AC-61); ฐานข้อมูลอื่นไม่เปลี่ยน; test ต้อง fail กับโค้ดก่อนแก้
- [x] R2: Stop บน PostgreSQL ตอนไม่มี query รันอยู่ ไม่บอกว่า driver ยกเลิกไม่ได้ (🟡)
  - ไฟล์: `database_connect_gui.py` (`stop_running_queries`)
  - เกณฑ์ผ่าน: engine ที่เป็น pg8000 และไม่มี query ให้ยกเลิก Logs บอกแค่ว่างานที่เหลือถูกข้าม; ข้อความของ Oracle / MySQL / SQL Server และกรณี PostgreSQL มี query รันอยู่คงเดิมทุกตัวอักษร
- [x] R3: กด Stop ก่อนคำสั่ง PostgreSQL ถูกส่ง แล้วคำสั่งนั้นต้องไม่ถูกส่ง (🟡 ใน `docs/review.md`; ผู้ใช้อนุมัติ 2026-12-25; ทำหลัง R1/R2 ผ่าน)
  - ไฟล์: `database_connect_gui.py`
  - Thread: **แตะ thread — เรียก `developer` ด้วย model opus**
  - เกณฑ์ผ่าน: PostgreSQL ที่ pre-ping ช้าแต่ไม่ค้าง สั่ง Run / Job / Run all / Export ที่เป็น SELECT หรือ UPDATE แล้วกด Stop ก่อน pre-ping เสร็จ → server ไม่ได้รับคำสั่งนั้น ไม่มี commit, Logs บอกว่าหยุดก่อนส่งคำสั่ง ไม่ขึ้นเป็น error, งานที่เหลือถูกข้าม, ปุ่มกลับ และรันใหม่ได้; Stop ของงานก่อนไม่กระทบงานใหม่; กด Stop หลังคำสั่งถูกส่งแล้วทำงานเหมือนเดิม; ฐานข้อมูลอื่นไม่เปลี่ยน; test ต้อง fail กับโค้ดก่อนแก้

### รอผู้ใช้
- ตรวจมือ AC-62 และ AC-75 (ขั้นตอนใน `docs/spec.md`)

### งานเลื่อน (ยังไม่กำหนดรอบ)
- กลุ่ม D (D1–D4, AC-33..AC-39) ดู `docs/spec.md`; 🟢 ที่เหลือใน `docs/review.md`
- จากผลตรวจ 2026-12-24: Load Excel/Reset Parameter dialog ช้าเมื่อค่าหลายพัน (checkbox ต่อค่า; หน้าตาจะเปลี่ยน); บรรทัด SQL เดียวยาวมากยังไฮไลต์ช้า; Export CSV บน main thread (100k ค้าง 3.3 s); Export Excel write-only ตาม FIX_PLAN 11.4 (100k ใช้ 1.3 GB); Y1 auto-sync timer ผูก dialog ของ Excel tool; Y4 `*.tmp.xlsx` ค้างเมื่อปิดระหว่าง export; Y5 handoff ไม่ปิด pipe handle เมื่อ error ติดกัน
