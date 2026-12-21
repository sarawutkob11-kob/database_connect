# Code Review — ข้อที่ยังเปิดอยู่

> ข้อที่แก้แล้วถูกลบออกเพื่อลด token — ดู git history (Review 15–17 Dec: `git show d35d6eb:docs/review.md`, Review Round 24: `git show 2dbef2a:docs/review.md`)

## 🔵 Suggestion (ยังไม่ได้ทำ)
- ยังไม่ได้ทดสอบส่ง handoff จริงจาก Planning Progress กับ exe ที่ build หลัง refactor (`dist/DatabaseConnector_2026-12-18`)
- **[tests/test_r10_export_atomic_write.py:637]** เปลี่ยนชื่อ `assert_fatal_keyerror` → `assert_fatal_job_error` และใส่ comment ว่า test ผูกกับบรรทัด `log(f"DEBUG Job Name : {job_name}\n")` (อยู่นอก `try` ราย job) ถ้าย้ายเข้า `try` test จะกลายเป็นเคส non-fatal
- **[database_connect_gui.py `strip_sql_terminator`]** scan เพิ่ม 1 รอบผ่าน `split_sql_statements` (1 MB ≈ 0.27s) — รับได้; ถ้าจะลด ให้ split เฉพาะเมื่อท้ายข้อความมี `--`, `/*` หรือ `;`/`/` ตามด้วยอักขระที่ไม่ใช่ whitespace
