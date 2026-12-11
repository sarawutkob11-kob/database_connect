# Code Review — database_connect_gui

> งานที่เสร็จแล้ว (Round 1–21) ถูกลบออกจากไฟล์นี้เพื่อลด token ตามคำสั่งผู้ใช้ — ดูย้อนหลังได้จาก git history (Round 1–15: `git show ef6d896:docs/<file>`, Round 16: `git show 1373c92:docs/<file>`, Round 17: `git show b790c74:docs/<file>`, Round 18: `git show 356eab5:docs/<file>`, Round 19: `git show ce76624:docs/<file>`, Round 20–21: `git show 5604d6e:docs/<file>`)

## ข้อสังเกตที่ยังไม่ได้ทำ (จาก Round 18, 2026-12-02 — ผล Round 18: ผ่าน 🔴 0, ข้อ 🟡/🟢 เรื่องไฟล์ test แก้แล้ว)

- [database_connect_gui.py] ยังมีจุดอื่นที่กรองด้วย `.get("profile") == ...` โดยไม่เช็ค `isinstance` (architect พบราวบรรทัด 1198, 4818, 5204, 5537, 5763, 10168) — นอกขอบเขต Round 18; ถ้าต้องการให้ใช้ `_belongs_to_profile` ทั้งไฟล์ต้องเปิด Round ใหม่

## ข้อเสนอแนะที่ยังไม่ได้ทำ (จาก Code Review Round 17, 2026-11-27 — ผล Round 17: ผ่าน 🔴 0 🟡 0)

- [database_connect_gui.py:984] docstring ยังเขียนแค่ "None/NaN as NULL" — อาจเติมว่าครอบ numpy float ทุกชนิด (float16/32/64) และ integral float → int เพื่อให้ผู้อ่านไม่ต้องดูโค้ด. ไม่กระทบผล
