# Code Review — database_connect_gui

> งานที่เสร็จแล้ว (Round 1–17) ถูกลบออกจากไฟล์นี้เพื่อลด token ตามคำสั่งผู้ใช้ — ดูย้อนหลังได้จาก git history (Round 1–15: `git show ef6d896:docs/<file>`, Round 16: `git show 1373c92:docs/<file>`, Round 17: `git show b790c74:docs/<file>`)

## Code Review Round 18 — 2026-12-02

### สรุป
ผ่าน — 🔴 0, 🟡 1, 🟢 6

ตรวจ `git diff database_connect_gui.py` และ `tests/test_r18_profile_predicate_quote.py` (ไฟล์ใหม่, 1404 บรรทัด, 89 test) — ทั้งชุด `Ran 1629 tests ... OK`; ไม่มี test เดิมถูกแก้ (`git status` มีแค่ไฟล์ test ใหม่)

ผลตรวจประเด็นที่หัวหน้าขอ:
- **AC-10 ผ่าน** — `_quote_identifier_if_needed` (database_connect_gui.py:543-558) มี `elif db_type == "PostgreSQL"` แยกจาก `else` และ `else` มี comment "Intentional fallback: apply PostgreSQL quoting rules to unknown db_type values, and to MySQL / SQL Server when called directly." (:549-550); `_tables_select_sql` (:561-586) มี `if db_type == "PostgreSQL"` / `elif "Oracle"` / `else` พร้อม comment "Fallback: unknown db_type intentionally uses PostgreSQL quoting rules." (:580); branch SQL Server / MySQL ไม่ถูกแตะและยังอยู่บนสุด docstring ทั้งสองตัวอัปเดตตรงโครงสร้างใหม่ ไม่มี branch backtick / bracket เพิ่ม (D-2)
- **predicate 4 จุดผ่าน** — `delete_profile` :11982, :11986 และ `_delete_profile_jobs_and_groups` :12036, :12055 เรียก `_belongs_to_profile(...)` ผ่านชื่อ global ตรง ๆ ไม่มี alias / default argument ทำให้ `mock.patch("database_connect_gui._belongs_to_profile")` ติดทุกจุด; ตัว predicate (:536-540) เท่ากับเงื่อนไขเดิมทุกตัวอักษร กลไก `id()`, rollback, `_checked_job_ids`, การข้าม `save_script_groups`, notes คงเดิม
- ความถูกต้องของ refactor: `_tables_select_sql` ส่ง `"PostgreSQL"` แทน db_type ที่ไม่รู้จักให้ helper ซึ่งลงเอยที่ PGDialect เหมือนเดิม ผลเท่าเดิม (test เทียบกับสำเนา logic เดิมยืนยัน)
- ความปลอดภัย / scope: ไม่มี secret หรือข้อมูลจริงใน diff, ไม่มีงานเกิน spec; จุดอื่นที่กรอง `.get("profile")` (design.md หมายเหตุ) ไม่ถูกแตะตามขอบเขต

### 🔴 Critical (ต้องแก้ก่อน merge)
- ไม่มี

### 🟡 Warning (ควรแก้)
- [tests/test_r18_profile_predicate_quote.py:442-450] `TestDeleteProfileSourceUsesPredicate` ตรวจ `inspect.getsource(delete_profile)` — `assertNotIn("isinstance(", src)` และ `assertNotIn('.get("profile")', src)` จะ fail ทันทีถ้าในอนาคตมีคนเพิ่ม `isinstance(...)` ที่ไม่เกี่ยวข้องใน `delete_profile` (เช่นเช็คชนิดของ `saved_profiles[name]`) หรือเปลี่ยนชื่อตัวแปร `job` / `group` ใน comprehension แม้พฤติกรรมถูกต้องทุกอย่าง — เป็นรูปแบบเดียวกับที่ Round 16 เตือน และขัดกับบันทึก qa-tester ของ T3–T5 ที่ตั้งใจ "ไม่ใช้ inspect.getsource". พฤติกรรมที่ test นี้ต้องการพิสูจน์ (นับผ่าน predicate ไม่ได้เขียนเงื่อนไขเอง) ถูกครอบด้วย test เชิงพฤติกรรมแล้วที่ :314-325 (`test_counts_follow_patched_predicate_not_inline_condition` — patch predicate ให้ต่างจากเงื่อนไขเดิมแล้วตัวเลขใน dialog ตาม predicate) และ :252-271 (predicate ถูกเรียกกับทุก Job / Group) — **แนะนำลบ class นี้ทั้ง class** (แล้ว `import inspect` ยังใช้อยู่ใน T1 จึงไม่ต้องลบ import)

### 🟢 Suggestion (ทางเลือก)
- [tests/test_r18_profile_predicate_quote.py:1321-1340] `test_quote_helper_gets_postgresql_rules` assert ว่า `_tables_select_sql` เรียก helper ด้วย argument `"PostgreSQL"` ตรง ๆ — ผูกกับรายละเอียดภายใน (ตัวแปร `quote_rules`) ไม่ใช่ผลลัพธ์; ถ้าภายหลังเปลี่ยนเป็นส่ง dialect class หรือส่ง db_type ต่อไปตรง ๆ (ผล SQL เหมือนเดิม) test นี้จะพัง ทั้งที่ `test_ac11_rows_equal_postgresql` / `test_wide_grid_equal_postgresql` / `test_lookalike_types_not_matched` ยืนยันผลเชิงพฤติกรรมไว้แล้ว — ลบได้ (ต่างจาก `test_mysql_sqlserver_do_not_call_quote_helper` :1263 ที่ตรงกับข้อจำกัดใน spec จึงเก็บไว้ได้)
- [tests/test_r18_profile_predicate_quote.py:1347-1360] `test_grid_matches_legacy` (16 db_type × 33 × 33 × 2 ≈ 34,800 subTest) ครอบ `test_matches_pgdialect_grid` (:1149), `test_matches_oracledialect_grid` (:1186), `test_wide_grid_equal_postgresql` (:1291) และ `test_ac11_rows_equal_postgresql` (:1282) ทั้งหมดอยู่แล้ว — ซ้ำซ้อน 4 ตัว; นอกจากนี้ `_legacy_tables_select_sql` (:1067-1081) เป็นสำเนาโค้ดก่อน refactor ซึ่งมีค่าแค่ตอน refactor รอบนี้ ถ้าวันหน้าตั้งใจเปลี่ยนกฎ quote จะต้องลบ/แก้สำเนานี้ด้วย — เลือกเก็บอย่างใดอย่างหนึ่ง (grid เทียบ dialect ตรง หรือ grid เทียบ legacy) ก็พอ (ตอนนี้ไฟล์ทั้งไฟล์รัน ~1.2 วินาที จึงไม่ใช่ปัญหาเรื่องเวลา)
- [tests/test_r18_profile_predicate_quote.py:222-223, :437-439] `_expected_count` ไม่ถูกใช้ที่ไหนนอกจาก `test_expected_count_helper_agrees` ซึ่งทดสอบ helper ของ test เอง ไม่ได้ทดสอบโค้ดแอป — ลบทั้งคู่ได้
- [tests/test_r18_profile_predicate_quote.py:1032-1045 / :970-978] ซ้ำซ้อน: `TestQuoteIdentifierNoDriver.test_tables_select_sql_without_drivers` ซ้ำกับ `TestTablesSelectSqlNoDriver` (:1370-1396); `test_case_rules_per_spec` ซ้ำค่ากับ `test_spec_values` (:904-917) เกือบทุกบรรทัด — ลดได้
- [tests/test_r18_profile_predicate_quote.py:55-61] `test_signature_and_type_hints` ใช้ `assertIs(hints.get("item"), Any)` — ถ้าวันหน้าใส่ `from __future__ import annotations` ใน `database_connect_gui.py` annotation จะกลายเป็น string `"Any"` และ test พังทั้งที่ signature ไม่เปลี่ยน; ถ้าจะเก็บให้ใช้ `typing.get_type_hints(app._belongs_to_profile)` แทน `__annotations__`
- [tests/test_r18_profile_predicate_quote.py:1-9, :188-190, :231, :468, :491, :695, :742, :787, :802, :870-880] สไตล์ของไฟล์ test: docstring ต้นไฟล์ยังเขียน "T1 (this section) … Later tasks (T2-T5) add their tests" ซึ่งล้าสมัยแล้ว; `from unittest import mock` / `import copy` / `import re` import ซ้ำในหลายฟังก์ชันขณะที่ :877 import `mock` ระดับ module อยู่แล้ว; import กลางไฟล์ (:877-880, ต้องใส่ `noqa: E402`) และบรรทัดว่าง 3 บรรทัดที่ :870-872 (E303) — ย้าย import ทั้งหมดขึ้นต้นไฟล์และอัปเดต docstring จะอ่านง่ายขึ้น. ไม่กระทบผล

## ข้อเสนอแนะที่ยังไม่ได้ทำ (จาก Code Review Round 16, 2026-11-27 — ผล Round 16: ผ่าน 🔴 0 🟡 0)

- [database_connect_gui.py:8517] `self.__dict__.setdefault("_stop_lines", []).append(msg)` ใช้รูปแบบต่างจากจุดอื่น (`getattr` ที่ :8385 และ attribute ตรง ๆ ที่ :8378) — มีไว้เพื่อ stub ที่สร้างด้วย `__new__` ทำงานได้ถูกต้อง แต่อ่านยาก; ถ้าต้องการให้สม่ำเสมออาจทำ helper เล็ก ๆ หรือใส่ comment สั้น ๆ. ไม่กระทบผล
- [database_connect_gui.py:8392-8396] `_stop_lines` ยังค้างอยู่หลังงานจบจนกว่างานถัดไปจะเริ่ม — ตอนนี้ถูกต้องเพราะผู้เรียก helper ทุกตัวเป็น callback ตอนจบของงานที่ล้างรายการตอนเริ่มแล้ว แต่ถ้าในอนาคตมีจุดใหม่เรียก `_clear_results_keep_stop_lines` นอกงานที่เริ่มผ่าน `_start_stoppable_run` / `list_tables` จะนำบรรทัด Stop ของงานเก่ากลับมา; อาจเพิ่มข้อความใน docstring ว่า "เรียกได้เฉพาะตอนจบงาน"
- [tests/test_r16_import_saved_jobs.py:447-455] `TestSourceShape` ตรวจ source code / docstring (`inspect.getsource`, `"Saved Job" in __doc__`) แทนพฤติกรรม — พังได้เมื่อ refactor หรือแก้คำใน docstring แม้พฤติกรรมไม่เปลี่ยน; พฤติกรรมเดียวกันมี test แบบ dialog / sidebar ครอบอยู่แล้ว (:338-365) จึงลบหรือลดได้

## ข้อเสนอแนะที่ยังไม่ได้ทำ (จาก Code Review Round 17, 2026-11-27 — ผล Round 17: ผ่าน 🔴 0 🟡 0)

- [database_connect_gui.py:984] docstring ยังเขียนแค่ "None/NaN as NULL" — อาจเติมว่าครอบ numpy float ทุกชนิด (float16/32/64) และ integral float → int เพื่อให้ผู้อ่านไม่ต้องดูโค้ด. ไม่กระทบผล
