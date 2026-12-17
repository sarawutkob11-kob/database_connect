# Tasks — database_connect_gui

> งานที่เสร็จแล้วถูกลบออกจากไฟล์นี้เพื่อลด token ตามคำสั่งผู้ใช้ — ดูย้อนหลังได้จาก git history (Round 1–15: `git show ef6d896:docs/<file>`, Round 16: `git show 1373c92:docs/<file>`, Round 17: `git show b790c74:docs/<file>`, Round 18: `git show 356eab5:docs/<file>`, Round 19: `git show ce76624:docs/<file>`, Round 20–21: `git show 5604d6e:docs/<file>`, Review 15–17 Dec W1–W18: `git show d35d6eb:docs/<file>`, W19–W20: `git show daf14a3:docs/<file>`)

## งานค้าง

- [x] **W21** Saved Jobs ที่ "query" ไม่ใช่ str (เช่น 123, ["x"]) ทำให้ Export ค้างที่ "Exporting..." และ Run All พัง (TypeError ใน find_table_variables) — แก้ที่จุดเข้า `run_selected_job` / `export_jobs_to_excel` ด้วย `_jobs_with_text_query()` (สำเนา job ผ่าน `_query_text()` ค่าบน disk ไม่เปลี่ยน, query ว่างทำงานเหมือนเดิม)
