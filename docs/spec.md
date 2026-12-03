# Spec — database_connect_gui

> งานที่เสร็จแล้ว (Round 1–18) ถูกลบออกจากไฟล์นี้เพื่อลด token ตามคำสั่งผู้ใช้ — ดูย้อนหลังได้จาก git history (Round 1–15: `git show ef6d896:docs/<file>`, Round 16: `git show 1373c92:docs/<file>`, Round 17: `git show b790c74:docs/<file>`, Round 18: `git show 356eab5:docs/<file>`)

---

# Round 19 — ทำข้อเสนอแนะ 3 ข้อจาก Code Review Round 16 (refactor / doc / test cleanup)

## เป้าหมาย

ทำข้อเสนอแนะที่ค้างอยู่ใน `docs/review.md` section "ข้อเสนอแนะที่ยังไม่ได้ทำ (จาก Code Review Round 16)" ให้ครบ 3 ข้อ เพื่อให้โค้ดส่วน Stop lines อ่านง่ายและสม่ำเสมอ มีคำเตือนใน docstring กันการเรียกใช้ผิดจังหวะในอนาคต และลด test ที่ผูกกับ source code ซึ่งพังได้แม้พฤติกรรมไม่เปลี่ยน

ผู้ได้ประโยชน์: นักพัฒนาที่ดูแลโค้ดต่อ (ผู้ใช้แอปไม่เห็นความเปลี่ยนแปลง — **พฤติกรรมของแอปต้องเหมือนเดิมทุกประการ**)

## สภาพปัจจุบัน (สำรวจ ณ 2026-12-02 — เลขบรรทัดอาจเลื่อน ให้ค้นจากชื่อ)

จุดที่ใช้ `_stop_lines` ใน `database_connect_gui.py`:

| จุด | รูปแบบ |
|---|---|
| `DatabaseConnectorGUI.__init__` | `self._stop_lines: List[str] = []` (ประกาศครั้งแรก) |
| `_start_stoppable_run` | `self._stop_lines = []` (ล้างตอนเริ่มงาน) |
| `list_tables` | `self._stop_lines = []` (ล้างตอนเริ่มงาน Tables) |
| `_replay_stop_lines` | `getattr(self, "_stop_lines", None)` (อ่าน) |
| `stop_running_queries` | `self.__dict__.setdefault("_stop_lines", []).append(msg)` (เพิ่ม) |

Test ที่พึ่งพาให้ stub ที่สร้างด้วย `GUI.__new__(GUI)` (ไม่มี attribute `_stop_lines`) ทำงานได้:
- `tests/test_r16_stop_lines.py` → `HelperAndStubSafetyTests.test_bare_stub_without_new_attributes` (เรียก `_replay_stop_lines`, `_clear_results_keep_stop_lines`, `_start_job_result_report` บน stub เปล่า แล้วกด `stop_running_queries()` และคาดว่า `stub._stop_lines == [STOP_NO_CANCEL]`)
- `tests/test_list_tables_stop.py` → `make_stub()` ไม่ตั้ง `_stop_lines` แล้วเรียก `stub.stop_running_queries()`
- `tests/test_running_banner.py` → `make_stub()` ไม่ตั้ง `_stop_lines` แล้วเรียก `stub.stop_running_queries()` หลายเคส

Test ที่ตรวจ source ซึ่งเกี่ยวกับ `_stop_lines`: `tests/test_r16_stop_lines.py` → `HelperAndStubSafetyTests.test_init_wires_state_and_hook` ตรวจว่า source ของ `__init__` มีข้อความ `self._stop_lines`

`TestSourceShape` ใน `tests/test_r16_import_saved_jobs.py` มี 2 test:
- `test_dialog_and_sidebar_delegate` — ตรวจ source ว่า `show_script_groups_dialog` มี `self.import_script_groups(dialog)` และ `sidebar_import_script_groups` มี `self.import_script_groups(self.root)`
- `test_docstring_mentions_saved_job` — ตรวจว่า `parse_script_groups_import.__doc__` มีคำว่า "Saved Job"

การครอบคลุมของ test อื่นที่มีอยู่แล้ว (ผล PM ตรวจ):
- **Sidebar → `import_script_groups(self.root)`**: ครอบเชิงพฤติกรรมแล้ว — `tests/test_r16_import_saved_jobs.py` เคส `*_sidebar` เรียก `sidebar_import_script_groups()` ผ่าน flow จริงและ assert ว่า `parent` ของ `showerror` / `askopenfilename` คือ `self.stub.root`; และ `tests/test_r3_script_groups_io.py` (ราวบรรทัด 1209–1218) patch `import_script_groups` แล้วเรียก sidebar
- **ข้อความ Saved Job ถูกปฏิเสธ**: ครอบเชิงพฤติกรรมแล้ว — `TestParseRejectsSavedJobs` และ `TestImportRejectsSavedJobs` ตรวจข้อความ error เต็ม (`JOB_MSG_TAIL` มี "looks like a Saved Job") — ส่วนคำใน docstring ไม่ใช่พฤติกรรม
- **Dialog → `import_script_groups(dialog)`**: **ไม่มี test เชิงพฤติกรรม** — เคส `*_window` ใน R16 เรียก `import_script_groups(self.window)` ตรง ๆ ไม่ได้ผ่านปุ่มใน dialog; ที่มีอยู่คือ `tests/test_r3_script_groups_io.py` → `TestDialogImportDelegates.test_import_closure_delegates` / `test_import_button_wired` ซึ่ง**ตรวจจาก source เช่นกัน** จึงต้องเพิ่ม test เชิงพฤติกรรม (ดู R19-D-2)

## การตัดสินใจของผู้ใช้ (ปิดคำถามแล้ว)

- **R19-D-1 (เดิม R19-Q-1)** helper ครอบ**เฉพาะจุดอ่าน** (`_replay_stop_lines`) และ**จุดเพิ่ม** (`stop_running_queries`) เท่านั้น — จุดล้างตอนเริ่มงาน (`_start_stoppable_run`, `list_tables`) และ `__init__` คงเป็น `self._stop_lines = []` แบบเดิม; การอ่านต้อง**ไม่สร้าง** attribute `_stop_lines` บน stub เปล่า จะสร้างก็ต่อเมื่อกด Stop เท่านั้น (เหมือนเดิม)
- **R19-D-2 (เดิม R19-Q-2)** เลือก (b): ลบ `TestSourceShape` แล้วเพิ่ม test เชิงพฤติกรรม 1 ตัว ที่เปิด `show_script_groups_dialog()` ด้วย Tk จริง กดปุ่ม "⇧  Import Groups" ใน dialog และตรวจว่า `import_script_groups` ถูกเรียกด้วย dialog นั้น; ถ้าไม่มี display ให้ `skipTest`
- **R19-D-3 (เดิม R19-Q-3)** เลือก (b): ไม่เขียน unittest สำหรับ docstring ของ R19-2 — code-reviewer อ่านตรวจเองและบันทึกผลใน `docs/review.md`

## ขอบเขต (In scope)

1. **R19-1** ทำ helper เล็ก ๆ สำหรับจุดอ่านและจุดเพิ่ม `_stop_lines` ใน `database_connect_gui.py` ให้เป็นรูปแบบเดียวกัน (ตาม R19-D-1) โดย stub ที่สร้างด้วย `__new__` ต้องยังทำงานได้เหมือนเดิม
2. **R19-2** เพิ่มข้อความใน docstring ของ `_clear_results_keep_stop_lines` ว่าเรียกได้เฉพาะตอนจบงานที่เริ่มผ่าน `_start_stoppable_run` / `list_tables` (ถ้าเรียกที่อื่นจะนำบรรทัด Stop ของงานเก่ากลับมา)
3. **R19-3** ลบ class `TestSourceShape` ออกจาก `tests/test_r16_import_saved_jobs.py` (และ `import inspect` ถ้าไม่มีที่อื่นใช้แล้ว) และเพิ่ม test เชิงพฤติกรรมของปุ่ม Import ใน dialog 1 ตัว (ตาม R19-D-2)
4. ลบ section "ข้อเสนอแนะที่ยังไม่ได้ทำ (จาก Code Review Round 16)" ออกจาก `docs/review.md` เมื่อทำครบ (หน้าที่ code-reviewer ตอนจบ Round)

## นอกขอบเขต (Out of scope)

- เปลี่ยนข้อความ Stop, ลำดับการแสดงผล, เวลาที่ล้าง `_stop_lines` หรือพฤติกรรมใด ๆ ที่ผู้ใช้เห็น
- ข้อสังเกตจาก Round 18 (`.get("profile") == ...` จุดอื่น) และข้อเสนอแนะจาก Code Review Round 17 (docstring `format_sql_value`) ใน `docs/review.md`
- ลบหรือแก้ source-check test อื่นนอกจาก `TestSourceShape` (เช่น `TestDialogImportDelegates` ใน test_r3, `test_init_wires_state_and_hook` ใน test_r16_stop_lines)
- แก้ test อื่นที่มีอยู่ (นอกจากลบ `TestSourceShape` และเพิ่ม test ตาม R19-D-2)
- ให้ helper ครอบจุดล้าง `_stop_lines` ตอนเริ่มงาน หรือ `__init__` (R19-D-1)
- unittest ที่ตรวจ docstring ของ `_clear_results_keep_stop_lines` (R19-D-3)

## User stories

- ในฐานะนักพัฒนา ฉันต้องการให้ทุกจุดที่แตะ `_stop_lines` เขียนแบบเดียวกัน เพื่ออ่านโค้ดแล้วเข้าใจทันทีว่าทำไม stub ที่ไม่มี attribute นี้ยังทำงานได้
- ในฐานะนักพัฒนา ฉันต้องการให้ docstring ของ `_clear_results_keep_stop_lines` บอกข้อจำกัดการเรียกใช้ เพื่อไม่เผลอเรียกนอกจังหวะจบงานแล้วได้บรรทัด Stop ของงานเก่า
- ในฐานะนักพัฒนา ฉันต้องการให้ test ไม่พังเพียงเพราะ refactor หรือแก้คำใน docstring เพื่อให้ผล test สะท้อนพฤติกรรมจริง

## Acceptance criteria

### R19-1 — `_stop_lines` รูปแบบเดียวกัน

- **R19-AC-1** Given source ของ `database_connect_gui.py` When ค้นข้อความ `__dict__.setdefault("_stop_lines"` Then ไม่พบ
- **R19-AC-2** Given method `_replay_stop_lines` (จุดอ่าน) และ `stop_running_queries` (จุดเพิ่ม) When ตรวจ source Then ทั้งสองเข้าถึงรายการ Stop lines ผ่าน helper เดียวกันหรือชุด helper รูปแบบเดียวกัน (ไม่มีจุดหนึ่งใช้ `getattr` และอีกจุดใช้ `__dict__.setdefault`) ส่วน `__init__`, `_start_stoppable_run`, `list_tables` ยังเป็น `self._stop_lines = []` แบบเดิม (R19-D-1) — architect ระบุชื่อ helper ใน `docs/design.md` และ test ตรวจตามนั้น
- **R19-AC-3** Given stub `GUI.__new__(GUI)` ที่ไม่มี attribute `_stop_lines` (ตั้งเฉพาะ attribute ที่ `stop_running_queries` ต้องใช้ เหมือนใน `test_bare_stub_without_new_attributes`) When เรียก `stub.stop_running_queries()` โดยไม่มี connection ที่ cancel ได้ Then ไม่เกิด exception และ `stub._stop_lines == [STOP_NO_CANCEL]` และข้อความใน Logs เท่ากับ `STOP_NO_CANCEL`
- **R19-AC-4** Given stub `__new__` ที่ไม่มี `_stop_lines` When เรียก `_replay_stop_lines()` และ `_clear_results_keep_stop_lines()` Then ไม่เกิด exception, ไม่มีอะไรถูกเขียนลง Logs และ `hasattr(stub, "_stop_lines")` ยังเป็น `False` (การอ่านไม่สร้าง attribute — สร้างเฉพาะตอนกด Stop ตาม R19-D-1)
- **R19-AC-5** Given stub ที่มี `_stop_lines = [A]` When กด Stop สองครั้ง (ไม่มี connection ที่ cancel ได้) Then `_stop_lines == [A, STOP_NO_CANCEL, STOP_NO_CANCEL]` (append ต่อท้ายรายการเดิม ไม่สร้างใหม่ทับ)
- **R19-AC-6** Given `DatabaseConnectorGUI.__init__` When ตรวจ source Then ยังมีข้อความ `self._stop_lines` (เพื่อให้ `test_init_wires_state_and_hook` เดิมผ่านโดยไม่ต้องแก้)
- **R19-AC-7** Given `_start_stoppable_run` และ `list_tables` เริ่มงาน When งานเริ่ม Then `_stop_lines` เป็น list ว่างเหมือนเดิม (test เดิม `test_stop_lines_reset_when_sql_starts` และเคส list_tables ใน `test_r16_stop_lines.py` ผ่านโดยไม่แก้)

### R19-2 — docstring `_clear_results_keep_stop_lines`

- **R19-AC-8** *(ตรวจโดย code-reviewer อ่านเอง ไม่มี unittest — R19-D-3)* Given docstring ของ `DatabaseConnectorGUI._clear_results_keep_stop_lines` When code-reviewer อ่าน Then มีข้อความ (ภาษาอังกฤษ สอดคล้องกับ docstring เดิม) ระบุว่าเรียกได้เฉพาะตอนจบงานที่เริ่มผ่าน `_start_stoppable_run` / `list_tables` และบอกผลถ้าเรียกที่อื่น (นำบรรทัด Stop ของงานเก่ากลับมา) — code-reviewer บันทึกผลตรวจข้อนี้ใน `docs/review.md`
- **R19-AC-9** Given `_clear_results_keep_stop_lines` หลังแก้ When รัน test เดิม `test_replay_uses_raw_insert` และ `test_bare_stub_without_new_attributes` Then ผ่านโดยไม่แก้ (body ไม่เปลี่ยน มีแค่ docstring ที่เปลี่ยน)

### R19-3 — ลบ `TestSourceShape` และเพิ่ม test ปุ่ม Import ใน dialog

- **R19-AC-10** Given `tests/test_r16_import_saved_jobs.py` When ค้น `class TestSourceShape` Then ไม่พบ และไม่มี test ใดในไฟล์นี้ใช้ `inspect.getsource` หรืออ่าน `__doc__`
- **R19-AC-11** Given ไฟล์หลังลบ When ตรวจ import Then ไม่มี `import inspect` ค้างโดยไม่ใช้ (PEP 8 / ไม่มี unused import)
- **R19-AC-12** Given Tk เปิดได้ และ `APP_DIR` ชี้ไป tempdir, `messagebox` ถูก patch, `DatabaseConnectorGUI.import_script_groups` ถูก patch (autospec) When สร้าง `DatabaseConnectorGUI(root)` เรียก `show_script_groups_dialog()` แล้ว `invoke()` ปุ่มข้อความ "⇧  Import Groups" ที่อยู่**ใน dialog** (ไม่ใช่ปุ่มของ sidebar) Then `import_script_groups` ถูกเรียก 1 ครั้งด้วย `(gui, dialog)` โดย `dialog is gui._script_groups_window`; และ root ถูก destroy เสมอ (ใน `finally`)
- **R19-AC-13** Given Tk เปิดไม่ได้ (`tk.TclError` ตอนสร้าง root เช่นไม่มี display) When รัน test ของ R19-AC-12 Then test ถูก `skipTest` ไม่ fail
- **R19-AC-14** Given หลังลบและเพิ่ม test When ตรวจการครอบคลุม Then มี test เชิงพฤติกรรมครอบเรื่องเดิมของ `TestSourceShape` ครบ: (ก) sidebar ส่ง `self.root` เป็น parent — เคส `*_sidebar` ใน `TestImportRejectsSavedJobs` (ข) ข้อความ error มี "Saved Job" — `TestParseRejectsSavedJobs` / `TestImportRejectsSavedJobs` (ค) dialog เรียก `import_script_groups(dialog)` — test ใหม่ของ R19-AC-12; qa-tester ระบุชื่อ test ของแต่ละข้อในรายงาน

### รวม

- **R19-AC-15** Given ทั้งโปรเจกต์ When รัน `python -m unittest discover -s tests -p "test_*.py"` Then ผ่านทั้งหมด (จำนวน test = ของเดิม − 2 จาก `TestSourceShape` + 1 จาก R19-AC-12 + test ใหม่ของ R19-1) และไม่ต้องแก้ test เดิมใน `test_r16_stop_lines.py`, `test_list_tables_stop.py`, `test_running_banner.py`

## ข้อจำกัด / สมมติฐาน

- เป็น refactor / doc / test cleanup ล้วน: ข้อความ Stop, ลำดับ Logs, run log และเวลาที่ล้าง `_stop_lines` ต้องเหมือนเดิม
- stub ที่สร้างด้วย `__new__` ใน test เดิม (3 ไฟล์ข้างบน) ต้องทำงานได้โดยไม่แก้ test
- `__init__` ยังต้องประกาศ `self._stop_lines` ตรง ๆ (มี source-check test พึ่งพาอยู่ และนอกขอบเขตที่จะแก้)
- Python 3.x, PEP 8, type hints สำหรับ helper ใหม่; test ใช้ unittest
- จุดล้างรายการ (`_start_stoppable_run`, `list_tables`) และ `__init__` คงเป็นการ assign ตรง ๆ แบบเดิม (R19-D-1)
- test ของ R19-AC-12 ใช้ Tk จริงแบบเดียวกับ `TestScriptGroupsDialogCallbackLifecycle` ใน `tests/test_r3_script_groups_io.py` (สร้าง root, `withdraw()`, skip เมื่อ `TclError`, destroy ใน `finally`); ไฟล์ที่วาง test ให้ architect กำหนด

## คำถามที่ยังไม่มีคำตอบ

(ไม่มี — R19-Q-1 ถึง R19-Q-3 ผู้ใช้ตัดสินแล้ว ดู R19-D-1 ถึง R19-D-3)
