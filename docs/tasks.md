# Tasks — database_connect_gui

> งานที่เสร็จแล้วถูกลบออกจากไฟล์นี้เพื่อลด token ตามคำสั่งผู้ใช้ — ดูย้อนหลังได้จาก git history (Round 1–15: `git show ef6d896:docs/<file>`, Round 16: `git show 1373c92:docs/<file>`, Round 17: `git show b790c74:docs/<file>`, Round 18: `git show 356eab5:docs/<file>`, Round 19: `git show ce76624:docs/<file>`, Round 20–21: `git show 5604d6e:docs/<file>`, Review 15–17 Dec W1–W18: `git show d35d6eb:docs/<file>`, W19–W20: `git show daf14a3:docs/<file>`, W21 + Refactor handoff glue: `git show 394427a:docs/<file>`, Round 24: `git show 2dbef2a:docs/<file>`, Round 25: `git show 45f5e94:docs/<file>`, Round 26: `git show 6edc0d8:docs/<file>`, T36–T39: `git show fe64c17:docs/<file>`)

## งานเปิด

### Round 27 (เลื่อน)
- กลุ่ม D (D1–D4, AC-33..AC-39) ดู `docs/spec.md`; 🟢 6 ข้อใน `docs/review.md`
- จากผลตรวจ 2026-12-24: Load Excel/Reset Parameter dialog ช้าเมื่อค่าหลายพัน (checkbox ต่อค่า; หน้าตาจะเปลี่ยน); บรรทัด SQL เดียวยาวมากยังไฮไลต์ช้า; Export CSV บน main thread (100k ค้าง 3.3 s); Export Excel write-only ตาม FIX_PLAN 11.4 (100k ใช้ 1.3 GB); Y1 auto-sync timer ผูก dialog ของ Excel tool; Y2 Stop ไม่หยุด Tables; Y3 Connect บน main thread (Oracle ค้างถึง 20 s); Y4 `*.tmp.xlsx` ค้างเมื่อปิดระหว่าง export; Y5 handoff ไม่ปิด pipe handle เมื่อ error ติดกัน
- จาก review T37–T39: Stop ยกเลิก query PostgreSQL ไม่ได้ (pg8000 ไม่มี cancel → `pg_cancel_backend` คู่กับ Y2); Test Connection ของ PostgreSQL ไม่มีเพดานเวลาหลัง connect (ผู้ใช้เลือกทำคู่กับ Y3); 🟢 อื่นใน `docs/review.md`
