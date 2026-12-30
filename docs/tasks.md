# Tasks — database_connect_gui

> งานที่เสร็จแล้วถูกลบออกจากไฟล์นี้เพื่อลด token ตามคำสั่งผู้ใช้ — ดูย้อนหลังได้จาก git history (Round 1–15: `git show ef6d896:docs/<file>`, Round 16: `git show 1373c92:docs/<file>`, Round 17: `git show b790c74:docs/<file>`, Round 18: `git show 356eab5:docs/<file>`, Round 19: `git show ce76624:docs/<file>`, Round 20–21: `git show 5604d6e:docs/<file>`, Review 15–17 Dec W1–W18: `git show d35d6eb:docs/<file>`, W19–W20: `git show daf14a3:docs/<file>`, W21 + Refactor handoff glue: `git show 394427a:docs/<file>`, Round 24: `git show 2dbef2a:docs/<file>`, Round 25: `git show 45f5e94:docs/<file>`, Round 26: `git show 6edc0d8:docs/<file>`, T36–T39: `git show fe64c17:docs/<file>`, Round 27 (T40–T44): `git show dd313f3:docs/<file>`, R1–R3: `git show 5cb8941:docs/<file>`, S1 + R4: `git show 704c8ef:docs/<file>`, X1–X5 + B1 + B2 + S2: `git show 5f2df13:docs/<file>`, B3–B12, R1–R3, S3, S4, D1–D4: `git show 28ad6f2:docs/<file>`, B13 + B14: `git show faac127:docs/<file>`)

## งานเปิด

ไม่มี task ค้าง

## รอตรวจมือ (ยังไม่เคยลองกับฐานจริง)

- B13: Export Excel/CSV จาก Oracle (INTERVAL ทั้งสองแบบ, JSON) และ PostgreSQL (inet ที่มี mask, composite, point, multirange, int2vector, bytea) เทียบกับ `คอลัมน์::text` / รูปของฐานข้อมูล
- B14: PostgreSQL รัน `SELECT TIME '24:00:00'` ต้องได้ error แล้ว `SELECT 'next'` ต้องได้ `next`

## ตัดสินแล้วว่าไม่แก้ (2026-12-29)

- Export CSV: ค่าที่ขึ้นต้นด้วย `=` `+` `-` `@` Excel อาจรันเป็นสูตรตอนเปิดไฟล์ ผู้ใช้สั่งไม่ให้แก้ค่า (2026-12-29)
- Tables โหมดฐานเดียวบน Oracle เทียบชื่อ schema ระบบ (`SYSTEM`, `XDB`, `MDSYS`) แบบตัวใหญ่ ถ้า inspector คืนตัวเล็กจะยังแสดง (อนุมานจากโค้ด)
- เซลล์ TRUE/FALSE ในคอลัมน์ที่มีเซลล์ว่าง, NA หรือตัวเลข ได้ `1`/`0` ใน Load Excel
- เวลาในไฟล์ Export ที่เติม `.000` ผู้ใช้รับรูปนี้

- Oracle TIMESTAMP WITH TIME ZONE ไม่มี offset ในไฟล์ Export ผู้ใช้รับเป็นข้อจำกัด (2026-12-30) ใช้ `TO_CHAR` ถ้าต้องการ

## ข้อเปิดอื่น

- 🟢 ใน `docs/review.md`
