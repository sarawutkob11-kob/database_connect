# Tasks — database_connect_gui

> งานที่เสร็จแล้วถูกลบออกจากไฟล์นี้เพื่อลด token ตามคำสั่งผู้ใช้ — ดูย้อนหลังได้จาก git history (Round 1–15: `git show ef6d896:docs/<file>`, Round 16: `git show 1373c92:docs/<file>`, Round 17: `git show b790c74:docs/<file>`, Round 18: `git show 356eab5:docs/<file>`, Round 19: `git show ce76624:docs/<file>`, Round 20–21: `git show 5604d6e:docs/<file>`, Review 15–17 Dec W1–W18: `git show d35d6eb:docs/<file>`)

## งานค้าง

- [x] W19: `get_connection_string` สาขา Oracle ต้องไม่ตัด IPv6 (`::1`, `[::1]`); ตัด `:port` เฉพาะ host ที่มี `:` ตัวเดียว หรือ `[ipv6]:port` (ใช้ helper ร่วมกับ PostgreSQL/MySQL)
- [x] W20: ป้องกัน entry ผิดรูปจากไฟล์ JSON (จุด `.get("profile")` และเส้นทางเดียวกัน): ข้าม ไม่ crash ไม่ทิ้งข้อมูลตอน save กลับ
