# Code Review — ข้อที่ยังเปิดอยู่

> ข้อที่แก้แล้วถูกลบออกเพื่อลด token — ดู git history (Review 15–17 Dec: `git show d35d6eb:docs/review.md`)

## 🔵 Suggestion (ยังไม่ได้ทำ)
- มีหลายจุดใช้ `.get("profile") == ...` โดยไม่เช็ค `isinstance` (ค้างจาก Round 18)
- ยังไม่ได้ทดสอบส่ง handoff จริงจาก Planning Progress กับ exe ที่ build หลัง refactor (`dist/DatabaseConnector_2026-12-18`)
- `tests/test_handoff_gui_split.py` มี `assertNotIn("database_connect_gui_copy", sys.modules)` ที่ผ่านเสมอ — ควรเปลี่ยนเป็น `assertIs(sys.modules["database_connect_gui"], app)`
