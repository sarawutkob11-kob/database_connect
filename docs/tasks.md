# Tasks — database_connect_gui

> งานที่เสร็จแล้วถูกลบออกจากไฟล์นี้เพื่อลด token ตามคำสั่งผู้ใช้ — ดูย้อนหลังได้จาก git history (Round 1–15: `git show ef6d896:docs/<file>`, Round 16: `git show 1373c92:docs/<file>`, Round 17: `git show b790c74:docs/<file>`, Round 18: `git show 356eab5:docs/<file>`, Round 19: `git show ce76624:docs/<file>`, Round 20–21: `git show 5604d6e:docs/<file>`, Review 15–17 Dec W1–W18: `git show d35d6eb:docs/<file>`, W19–W20: `git show daf14a3:docs/<file>`)

## งานค้าง

### Refactor — แยก handoff glue (commit ฐาน `b7da5b1`, baseline `Ran 2033`, skip 0)
ดู `docs/design.md` หัวข้อ "Refactor — แยก handoff glue". T2 เริ่มได้หลังผู้ใช้ตัดสิน D1 เท่านั้น

- [x] T1: Characterization test ของ constant 10 ตัว (ก่อนย้ายโค้ด)
  - ไฟล์: `tests/test_handoff_constants_char.py` (ใหม่) — ผู้ทำ: qa-tester (เป็นไฟล์ใน `tests/`)
  - ทำอะไร: อ่านค่าด้วย `getattr(app.DatabaseConnectorGUI, name)` (ห้ามใช้ `vars()` เพื่อให้ผ่านหลังย้ายผ่าน inheritance); ค่าที่คาดเป็น literal คัดจากโค้ดบน `b7da5b1` (ไม่คำนวณจากคลาส); `HANDOFF_POLL_MS == 100`; `_HANDOFF_MESSAGES` เทียบทั้ง dict = 6 key `HandoffStatus` (OK, NOT_FOUND, AMBIGUOUS, PROFILE_MISMATCH, INVALID, BUSY); อีก 8 ตัวเทียบ string ตรงตัว (รวมช่องว่างนำหน้าของ `_HANDOFF_SWITCHED`). ห้าม import `handoff_gui`. รันบนไฟล์หลักที่ยังไม่แก้ต้องผ่าน และรันทั้งชุดได้ `Ran 2033 + N` OK. หลังจากนี้ห้ามแก้ไฟล์นี้ (test ของ AC อื่นไปไว้ T3)
  - AC ที่ครอบคลุม: AC-2

- [x] T2: สร้าง `handoff_gui.py` และย้าย glue (ทำในครั้งเดียว ห้ามแบ่ง — ย้ายครึ่งเดียวแอปพัง)
  - ไฟล์: `handoff_gui.py` (ใหม่), `database_connect_gui.py`
  - ทำอะไร: ตาม design — cut/paste banner + constant 10 + method 15 เข้า `class HandoffGlueMixin` ตามลำดับเดิม ไม่แก้เนื้อใน ยกเว้น `native_dialog_open()` → `self._native_dialog_open()` และจุด `_usable_profile_groups` ตาม D1; เพิ่ม hook ในคลาสหลัก (mixin ไม่ประกาศ hook); `class DatabaseConnectorGUI(HandoffGlueMixin)`; import ตาม design (ลบ `from handoff_protocol import ...`, คง `import handoff_windows  # noqa: F401` + comment). ก่อนส่ง: เดิน AST ทุก `Name` ใน `handoff_gui.py` ให้แน่ใจว่าทุกชื่อ import แล้วหรือเป็น builtin; รันทั้งชุด 0 failure/0 error (T1 ผ่านโดยไม่แก้). ห้ามแก้ test เดิม — ถ้าจำเป็นให้หยุดรายงาน
  - AC ที่ครอบคลุม: AC-1, AC-2, AC-3, AC-6, AC-7, AC-8, AC-9 (AC-8/AC-9 ตรวจด้วย diff ตอน review)

- [x] T3: Test โครงสร้างหลัง refactor + รันทั้งชุด
  - ไฟล์: `tests/test_handoff_gui_split.py` (ใหม่) — ผู้ทำ: qa-tester
  - ทำอะไร:
    - AC-1: ชื่อ 25 ตัวอยู่ใน `vars(HandoffGlueMixin)` ไม่อยู่ใน `vars(DatabaseConnectorGUI)`; `issubclass` จริง; ไม่มีชื่อ non-dunder ซ้ำสองคลาส; hook (`_native_dialog_open` + D1) ไม่อยู่ใน `vars(HandoffGlueMixin)`
    - AC-3: `ast.walk` ทั้งไฟล์ `handoff_gui.py` — ไม่มี `Import`/`ImportFrom` ของ `database_connect_gui` และไม่มี `ImportFrom` module `handoff_windows`
    - AC-4: โหลด `database_connect_gui.py` ด้วย `spec_from_file_location` ในชื่อไม่ซ้ำ (ไม่ลงทะเบียนเป็น `database_connect_gui`, ลบออกจาก `sys.modules` ตอน cleanup); stub จาก `DatabaseConnectorGUI` **ของสำเนา** ด้วย `__new__`, `_is_busy` → False, `root` = mock root, `_poll_root` → root เดียวกัน; ตั้ง `_native_dialog_depth` ของสำเนาเป็น 1 → `_handoff_ui_blocked()` เป็น `True` (คืนค่า 0 ใน `finally`)
    - AC-5: subprocess `sys.executable -c` import `handoff_gui` แล้วพิมพ์ว่า `database_connect_gui` อยู่ใน `sys.modules` หรือไม่ — ตั้ง `cwd` เป็น repo root; ต้อง exit 0 และได้ False
    - AC-6: `app.handoff_windows is handoff_windows`
    - AC-7: รัน `python -m unittest discover -s tests -p "test_*.py"` — 0 failure/0 error, `Ran` ≥ 2033 + test ใหม่ของ T1/T3, skip 0
  - AC ที่ครอบคลุม: AC-1, AC-3, AC-4, AC-5, AC-6, AC-7

หมายเหตุ: build exe + เปิด + ส่ง handoff หนึ่งครั้ง (Q5) หัวหน้าทำเองหลัง T3 ผ่าน ไม่ใช่ task ของ developer
