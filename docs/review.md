# Code Review — database_connect_gui

> งานที่เสร็จแล้ว (Round 1–18) ถูกลบออกจากไฟล์นี้เพื่อลด token ตามคำสั่งผู้ใช้ — ดูย้อนหลังได้จาก git history (Round 1–15: `git show ef6d896:docs/<file>`, Round 16: `git show 1373c92:docs/<file>`, Round 17: `git show b790c74:docs/<file>`, Round 18: `git show 356eab5:docs/<file>`)

## ข้อสังเกตที่ยังไม่ได้ทำ (จาก Round 18, 2026-12-02 — ผล Round 18: ผ่าน 🔴 0, ข้อ 🟡/🟢 เรื่องไฟล์ test แก้แล้ว)

- [database_connect_gui.py] ยังมีจุดอื่นที่กรองด้วย `.get("profile") == ...` โดยไม่เช็ค `isinstance` (architect พบราวบรรทัด 1198, 4818, 5204, 5537, 5763, 10168) — นอกขอบเขต Round 18; ถ้าต้องการให้ใช้ `_belongs_to_profile` ทั้งไฟล์ต้องเปิด Round ใหม่

## ข้อเสนอแนะที่ยังไม่ได้ทำ (จาก Code Review Round 16, 2026-11-27 — ผล Round 16: ผ่าน 🔴 0 🟡 0)

- [database_connect_gui.py:8517] `self.__dict__.setdefault("_stop_lines", []).append(msg)` ใช้รูปแบบต่างจากจุดอื่น (`getattr` ที่ :8385 และ attribute ตรง ๆ ที่ :8378) — มีไว้เพื่อ stub ที่สร้างด้วย `__new__` ทำงานได้ถูกต้อง แต่อ่านยาก; ถ้าต้องการให้สม่ำเสมออาจทำ helper เล็ก ๆ หรือใส่ comment สั้น ๆ. ไม่กระทบผล
- [database_connect_gui.py:8392-8396] `_stop_lines` ยังค้างอยู่หลังงานจบจนกว่างานถัดไปจะเริ่ม — ตอนนี้ถูกต้องเพราะผู้เรียก helper ทุกตัวเป็น callback ตอนจบของงานที่ล้างรายการตอนเริ่มแล้ว แต่ถ้าในอนาคตมีจุดใหม่เรียก `_clear_results_keep_stop_lines` นอกงานที่เริ่มผ่าน `_start_stoppable_run` / `list_tables` จะนำบรรทัด Stop ของงานเก่ากลับมา; อาจเพิ่มข้อความใน docstring ว่า "เรียกได้เฉพาะตอนจบงาน"
- [tests/test_r16_import_saved_jobs.py:447-455] `TestSourceShape` ตรวจ source code / docstring (`inspect.getsource`, `"Saved Job" in __doc__`) แทนพฤติกรรม — พังได้เมื่อ refactor หรือแก้คำใน docstring แม้พฤติกรรมไม่เปลี่ยน; พฤติกรรมเดียวกันมี test แบบ dialog / sidebar ครอบอยู่แล้ว (:338-365) จึงลบหรือลดได้

## ข้อเสนอแนะที่ยังไม่ได้ทำ (จาก Code Review Round 17, 2026-11-27 — ผล Round 17: ผ่าน 🔴 0 🟡 0)

- [database_connect_gui.py:984] docstring ยังเขียนแค่ "None/NaN as NULL" — อาจเติมว่าครอบ numpy float ทุกชนิด (float16/32/64) และ integral float → int เพื่อให้ผู้อ่านไม่ต้องดูโค้ด. ไม่กระทบผล
