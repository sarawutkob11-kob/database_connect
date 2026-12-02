# Tasks — database_connect_gui

> งานที่เสร็จแล้ว (Round 1–17) ถูกลบออกจากไฟล์นี้เพื่อลด token ตามคำสั่งผู้ใช้ — ดูย้อนหลังได้จาก git history (Round 1–15: `git show ef6d896:docs/<file>`, Round 16: `git show 1373c92:docs/<file>`, Round 17: `git show b790c74:docs/<file>`)

## Round 18 — Refactor predicate "ของ Profile" และ branch quote ของแต่ละ DB

ดูรายละเอียดใน `docs/design.md` หัวข้อ Round 18 — ทุก task เป็น refactor ห้ามเปลี่ยนพฤติกรรม และห้ามแก้ test เดิม

- [x] T1: เพิ่ม predicate `_belongs_to_profile`
  - ไฟล์: `database_connect_gui.py` (ระดับ module ใกล้ `_quote_identifier_if_needed`)
  - ทำอะไร: เพิ่ม `def _belongs_to_profile(item: Any, profile_name: str) -> bool` คืน `isinstance(item, dict) and item.get("profile") == profile_name` พร้อม docstring (ยังไม่ต้องเปลี่ยนจุดที่เรียก)
  - AC ที่ครอบคลุม: AC-1, AC-2
  - บันทึก developer: เพิ่มฟังก์ชันระดับ module ระหว่าง `_target_summary_text` กับ `_quote_identifier_if_needed` ตาม design ทุกตัวอักษร ยังไม่เปลี่ยนจุดที่เรียก (T2/T3) — รอ qa-tester

- [x] T2: ให้ `delete_profile` ใช้ predicate ตอนนับ Job และ Script Group
  - ไฟล์: `database_connect_gui.py` (`DatabaseGUI.delete_profile`)
  - ทำอะไร: แทนเงื่อนไขใน list comprehension ของ `profile_jobs` และ `profile_groups` ด้วย `_belongs_to_profile(job/group, profile_name)` เรียกผ่านชื่อ global ตรง ๆ ไม่แตะ dialog / rollback / notes
  - AC ที่ครอบคลุม: AC-1, AC-3, AC-6, AC-9
  - บันทึก developer: แทนเงื่อนไข inline 2 จุดใน `delete_profile` ด้วย `_belongs_to_profile(...)` (เรียกชื่อ global ตรง ๆ, patch ได้) ไม่แตะ dialog / rollback / notes และ `_delete_profile_jobs_and_groups` (T3) — รอ qa-tester
  - บันทึก qa-tester: เพิ่ม 17 test ใน `tests/test_r18_profile_predicate_quote.py` (predicate ถูกเรียกกับทุก Job/Group ผ่าน `mock.patch(wraps=...)`, ตัวเลขใน dialog ตรงกับจำนวนที่ predicate คืน True, non-dict ไม่ถูกนับ, ไม่มี Job/Group ยังใช้ askyesno, patch predicate ให้ต่างจากเงื่อนไขเดิมแล้วตัวเลขตาม predicate) — ทั้งชุด 1568 test ผ่าน

- [x] T3: ให้ `_delete_profile_jobs_and_groups` ใช้ predicate ตอนลบ Job และ Script Group
  - ไฟล์: `database_connect_gui.py` (`DatabaseGUI._delete_profile_jobs_and_groups`)
  - ทำอะไร: `removed_jobs` ใช้ `_belongs_to_profile(job, profile_name)`; การกรอง `groups[:]` ใช้ `not _belongs_to_profile(group, profile_name)`; คงกลไก `id()`, rollback, `_checked_job_ids`, การข้าม `save_script_groups` เมื่อไม่มีอะไรถูกลบ, `_refresh_script_groups_window(None)` และข้อความ notes; ปรับ docstring ให้อ้างถึง predicate
  - AC ที่ครอบคลุม: AC-1, AC-4, AC-5, AC-7, AC-8, AC-9
  - บันทึก developer: แทนเงื่อนไข inline 2 จุด (`removed_jobs` และการกรอง `groups[:]`) ด้วย `_belongs_to_profile(...)` เรียกผ่านชื่อ global ตรง ๆ, ปรับ docstring ให้อ้างถึง predicate; กลไก `id()`, rollback, `_checked_job_ids`, การข้าม `save_script_groups`, `_refresh_script_groups_window(None)` และ notes คงเดิม — ทั้งชุด 1568 test ผ่าน รอ qa-tester
  - บันทึก qa-tester: เพิ่ม 24 test (ทดสอบจากพฤติกรรม ไม่ใช้ inspect.getsource) ใน `tests/test_r18_profile_predicate_quote.py` — patch predicate ด้วย side_effect แล้ว Job/Script Group ที่ถูกลบตรงกับชุดที่เลือกเท่านั้น, predicate False ทุก group → ไม่เรียก save_script_groups/refresh, rollback เมื่อ save_jobs/save_script_groups คืน False, `_checked_job_ids` เอาออกเฉพาะ id ที่ลบ, non-dict ไม่ถูกลบ, ตัวเลขใน dialog = จำนวนที่ลบจริง — ทั้งชุด 1592 test ผ่าน

- [x] T4: แยก branch ใน `_quote_identifier_if_needed`
  - ไฟล์: `database_connect_gui.py` (`_quote_identifier_if_needed`)
  - ทำอะไร: branch `Oracle` → OracleDialect, `elif db_type == "PostgreSQL"` → PGDialect, `else` (fallback) → PGDialect พร้อม comment ว่าตั้งใจใช้กฎ PostgreSQL สำหรับ db_type ที่ไม่รู้จัก และ MySQL / SQL Server ที่เรียกตรง; ห้ามเพิ่ม backtick / bracket; ยัง import จาก `...base` (ไม่ต้องมี driver); ปรับ docstring
  - AC ที่ครอบคลุม: AC-10, AC-15, AC-16
  - บันทึก (developer): แยก if Oracle / elif PostgreSQL / else (fallback PGDialect + comment) แล้ว ปรับ docstring พฤติกรรมเหมือนเดิม รอ qa-tester
  - บันทึก qa-tester: เพิ่ม 15 test (ทดสอบจากพฤติกรรม ไม่ใช้ inspect.getsource) ใน `tests/test_r18_profile_predicate_quote.py` — ค่าตาม AC-15 ครบ, PostgreSQL/Oracle ตรงกับ PGDialect/OracleDialect, MySQL / SQL Server / "" / db_type ที่ไม่รู้จัก (รวม "oracle", "Oracle ") ได้ผลเท่ากับ PostgreSQL และไม่มี backtick / bracket, ไม่ log, ทำงานได้เมื่อ block driver ใน sys.modules (AC-16); AC-10 และ comment ของ fallback ต้องตรวจตอน code review — ทั้งชุด 1607 test ผ่าน

- [x] T5: แยก branch PostgreSQL / Oracle / fallback ใน `_tables_select_sql`
  - ไฟล์: `database_connect_gui.py` (`_tables_select_sql`)
  - ทำอะไร: คง branch SQL Server และ MySQL เดิมทุกตัวอักษร; เพิ่มการเลือก `quote_rules` แบบ `if db_type == "PostgreSQL"` / `elif db_type == "Oracle"` / `else` (fallback พร้อม comment ว่าใช้กฎ PostgreSQL) แล้ว return `SELECT * FROM {schema}.{table}` ผ่าน `_quote_identifier_if_needed(..., quote_rules)`; ปรับ docstring
  - AC ที่ครอบคลุม: AC-10, AC-11, AC-12, AC-13, AC-14, AC-16, AC-17
  - บันทึก developer: คง branch SQL Server / MySQL เดิมทุกตัวอักษร เพิ่มการเลือก `quote_rules` (PostgreSQL / Oracle / else fallback "PostgreSQL" + comment) แล้วสร้าง SQL ผ่าน `_quote_identifier_if_needed(..., quote_rules)` ปรับ docstring — ผลลัพธ์ SQL เหมือนเดิมทุกกรณี ทั้งชุด 1607 test ผ่าน รอ qa-tester
  - บันทึก qa-tester: เพิ่ม 22 test (6 class) ใน `tests/test_r18_profile_predicate_quote.py` ครอบคลุม AC-11/12/13/14/16 (ค่าตาม spec, grid ชื่อตัวใหญ่/อักขระพิเศษ/ขึ้นต้นตัวเลข/คำสงวน, db_type ที่ไม่รู้จัก = "PostgreSQL", escape `]` และ backtick, block driver, เทียบกับสำเนา logic เดิม) ไม่ใช้ inspect.getsource; เทียบโค้ด HEAD กับปัจจุบันนอก repo 91,238 กรณี ไม่ต่าง 0 จุด — ทั้งชุด 1629 test ผ่าน

- [x] T6: regression ทั้งชุด — Ran 1629 tests OK; `git status` ไม่มี test เดิมถูกแก้ (มีแต่ไฟล์ใหม่ `tests/test_r18_profile_predicate_quote.py`)
  - ไฟล์: ไม่มีการแก้ source (รัน test เท่านั้น)
  - ทำอะไร: รัน `python -m unittest discover -s tests -p "test_*.py"` ยืนยันว่าทุก test ผ่านโดยไม่มี test เดิมถูกแก้ รวมถึง test ใหม่ของ Round 18
  - AC ที่ครอบคลุม: AC-9, AC-17, AC-18
