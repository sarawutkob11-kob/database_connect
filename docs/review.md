# Code Review — ข้อที่ยังเปิดอยู่

> ข้อที่แก้แล้วถูกลบออกเพื่อลด token — ดู git history (Review 15–17 Dec: `git show d35d6eb:docs/review.md`)

## 🔵 Suggestion (ยังไม่ได้ทำ)
- `get_connection_string`: Oracle ตัด host ที่ `:` ตัวแรก (`split(":")[0]`) จึงใช้ host แบบ IPv6 เช่น `::1` ไม่ได้
- มีหลายจุดใช้ `.get("profile") == ...` โดยไม่เช็ค `isinstance` (ค้างจาก Round 18)
- `database_connect_gui.py` ยาว ~15,000 บรรทัดในคลาสเดียว — พิจารณาแยก handoff glue เป็น mixin/โมดูล
