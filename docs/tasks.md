# Tasks — database_connect_gui

> งานที่เสร็จแล้ว (Round 1–18) ถูกลบออกจากไฟล์นี้เพื่อลด token ตามคำสั่งผู้ใช้ — ดูย้อนหลังได้จาก git history (Round 1–15: `git show ef6d896:docs/<file>`, Round 16: `git show 1373c92:docs/<file>`, Round 17: `git show b790c74:docs/<file>`, Round 18: `git show 356eab5:docs/<file>`)

## Round 19 — `_stop_lines` helper / docstring / เปลี่ยน `TestSourceShape` (ดู `docs/design.md`)

- [x] R19-T1: เพิ่ม helper `_current_stop_lines` / `_add_stop_line` แล้วให้จุดอ่าน/เพิ่มใช้ helper
  - บันทึก developer: เพิ่ม 2 helper ก่อน `_replay_stop_lines`; `_replay_stop_lines` ใช้ `self._current_stop_lines()`; `stop_running_queries` ใช้ `self._add_stop_line(msg)` (insert → add → see); ไม่แตะจุดล้าง; รอ qa-tester
  - ไฟล์: `database_connect_gui.py`
  - ทำอะไร:
    - เพิ่ม `_current_stop_lines(self) -> List[str]` และ `_add_stop_line(self, line: str) -> None` ใน `DatabaseConnectorGUI` วางก่อน `_replay_stop_lines` ตาม signature / docstring / body ใน design (ทั้งคู่เช็ก `hasattr(self, "_stop_lines")`; ตัวอ่านไม่สร้าง attribute และคืน list เดิมไม่ copy; ตัวเพิ่มสร้าง list เมื่อยังไม่มี แล้ว append)
    - `_replay_stop_lines`: เปลี่ยน `getattr(self, "_stop_lines", None)` เป็น `self._current_stop_lines()` ส่วนที่เหลือไม่แตะ
    - `stop_running_queries`: เปลี่ยน `self.__dict__.setdefault("_stop_lines", []).append(msg)` เป็น `self._add_stop_line(msg)` คงลำดับ insert → add → see
    - **ห้ามแตะ** `__init__`, `_start_stoppable_run`, `list_tables` (ยังเป็น `self._stop_lines = []`) และห้ามเปลี่ยนข้อความ Stop
    - test ที่ต้องผ่านโดยไม่แก้: `tests/test_r16_stop_lines.py`, `tests/test_list_tables_stop.py`, `tests/test_running_banner.py`, `tests/test_r14_run_redaction.py`
  - AC ที่ครอบคลุม: R19-AC-1, R19-AC-2, R19-AC-3, R19-AC-4, R19-AC-5, R19-AC-6, R19-AC-7

- [x] R19-T2: test ของ helper ในไฟล์ใหม่ `tests/test_r19_stop_lines_helper.py`
  - ไฟล์: `tests/test_r19_stop_lines_helper.py` (ใหม่)
  - ทำอะไร: เขียน 6 test ตามตาราง "Test ใหม่ — `tests/test_r19_stop_lines_helper.py`" ใน design (`test_no_dict_setdefault_in_source`, `test_read_and_add_go_through_helpers`, `test_bare_stub_stop_creates_list`, `test_bare_stub_read_does_not_create`, `test_two_stops_append_to_existing`, `test_current_stop_lines_returns_same_list`); ประกาศ `FakeText` / `_Btn` / `STOP_NO_CANCEL` ในไฟล์เอง ห้าม import จาก `test_r16_stop_lines`; ไม่ใช้ Tk จริง; ใช้ type hints
  - ขึ้นกับ: R19-T1
  - AC ที่ครอบคลุม: R19-AC-1, R19-AC-2, R19-AC-3, R19-AC-4, R19-AC-5, R19-AC-7

- [x] R19-T3: เพิ่มข้อจำกัดการเรียกใช้ใน docstring ของ `_clear_results_keep_stop_lines`
  - บันทึก developer: เติมย่อหน้าที่ 2 ใน docstring ตามร่างใน design ทุกคำ, body (`delete` + `_replay_stop_lines()`) ไม่เปลี่ยน; test ทั้งชุดผ่าน (1587 OK); ไม่มี unittest ของ task นี้ (R19-D-3) รอ code-reviewer ตรวจ R19-AC-8
  - ไฟล์: `database_connect_gui.py`
  - ทำอะไร: คงประโยคเดิม แล้วเติมย่อหน้าภาษาอังกฤษตาม design: เรียกได้เฉพาะตอนจบงานที่เริ่มผ่าน `_start_stoppable_run` / `list_tables`; ถ้าเรียกที่อื่นจะนำบรรทัด Stop ของงานเก่ากลับมา — **body ห้ามเปลี่ยน**; ไม่มี unittest สำหรับ docstring (R19-D-3) code-reviewer ตรวจเอง
  - AC ที่ครอบคลุม: R19-AC-8, R19-AC-9

- [x] R19-T4: ลบ `TestSourceShape` และเพิ่ม `TestDialogImportButton` ใน `tests/test_r16_import_saved_jobs.py`
  - ไฟล์: `tests/test_r16_import_saved_jobs.py`
  - ทำอะไร:
    - ลบ class `TestSourceShape` ทั้ง class และ `import inspect` (ไม่มีที่อื่นใช้)
    - เพิ่ม class `TestDialogImportButton` 1 test (`test_dialog_button_passes_dialog`) ที่ตำแหน่งเดิม ตามขั้นตอนใน design: Tk จริง + `withdraw()`, skip เมื่อ `TclError`, `APP_DIR` → tempdir, patch `messagebox`, patch `DatabaseConnectorGUI.import_script_groups` (autospec, return_value=None), เปิด `show_script_groups_dialog()`, เดิน widget **จาก dialog** หา "⇧  Import Groups" ต้องเจอ 1 ตัว, `invoke()`, assert `assert_called_once_with(gui, dialog)` และ `dialog is gui._script_groups_window`, `root.destroy()` ใน `finally`
    - ปรับ module docstring บรรทัด "No Tk, ..." ให้บอกว่า `TestDialogImportButton` ใช้ Tk จริง (skip เมื่อไม่มี display)
    - ไม่แตะ test class อื่นในไฟล์
  - AC ที่ครอบคลุม: R19-AC-10, R19-AC-11, R19-AC-12, R19-AC-13, R19-AC-14

- [x] R19-T5: รัน test ทั้งโปรเจกต์และยืนยันจำนวน test — Ran 1587 tests OK (1582 − 2 + 1 + 6 = 1587); Tk test รันจริงไม่ skip; `git diff` ไม่มีการแก้ test_r16_stop_lines / test_list_tables_stop / test_running_banner / test_r14_run_redaction
  - ไฟล์: — (ไม่แก้ไฟล์)
  - ทำอะไร: รัน `python -m unittest discover -s tests -p "test_*.py"` ต้องผ่านทั้งหมด; จำนวน test = ก่อน Round + 5 (−2 `TestSourceShape`, +1 `TestDialogImportButton`, +6 ไฟล์ R19); ยืนยันว่า `git diff` ไม่มีการแก้ `test_r16_stop_lines.py`, `test_list_tables_stop.py`, `test_running_banner.py`; รายงานว่า `TestDialogImportButton` รันจริงหรือ skip และระบุชื่อ test ของ (ก)(ข)(ค) ตาม R19-AC-14
  - ขึ้นกับ: R19-T1 ถึง R19-T4
  - AC ที่ครอบคลุม: R19-AC-14, R19-AC-15

หมายเหตุ: การลบ section "ข้อเสนอแนะที่ยังไม่ได้ทำ (จาก Code Review Round 16)" ใน `docs/review.md` และการบันทึกผลตรวจ R19-AC-8 เป็นหน้าที่ code-reviewer ตอนจบ Round (ไม่ใช่ task ของ developer)
