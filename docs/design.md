# Design — database_connect_gui

> งานที่เสร็จแล้ว (Round 1–18) ถูกลบออกจากไฟล์นี้เพื่อลด token ตามคำสั่งผู้ใช้ — ดูย้อนหลังได้จาก git history (Round 1–15: `git show ef6d896:docs/<file>`, Round 16: `git show 1373c92:docs/<file>`, Round 17: `git show b790c74:docs/<file>`, Round 18: `git show 356eab5:docs/<file>`)

---

# Round 19 — `_stop_lines` helper, docstring `_clear_results_keep_stop_lines`, เปลี่ยน `TestSourceShape` เป็น test เชิงพฤติกรรม

## ภาพรวมแนวทาง

refactor / doc / test cleanup ล้วน **พฤติกรรมของแอปไม่เปลี่ยน** (ข้อความ Stop, ลำดับ Logs, run log, เวลาที่ล้าง `_stop_lines` เหมือนเดิมทุกตัวอักษร)

1. **R19-1** เพิ่ม helper 2 ตัวใน `DatabaseConnectorGUI` ที่เขียนด้วยรูปแบบเดียวกัน (เช็ก `hasattr(self, "_stop_lines")` ทั้งคู่) แล้วให้จุดอ่าน (`_replay_stop_lines`) และจุดเพิ่ม (`stop_running_queries`) เรียกผ่าน helper แทน `getattr(...)` / `__dict__.setdefault(...)`
   - เลือก 2 helper (อ่าน / เพิ่ม) แทน helper เดียวที่มี flag `create=` เพราะชื่อบอกเจตนาชัด และบังคับกติกา R19-D-1 ได้ตรง ๆ: ตัวอ่าน**ไม่มีทาง**สร้าง attribute, ตัวเพิ่มเท่านั้นที่สร้าง
   - จุดล้าง (`__init__`, `_start_stoppable_run`, `list_tables`) **ไม่แตะ** คงเป็น `self._stop_lines = []` / `self._stop_lines: List[str] = []` (R19-D-1, R19-AC-6, R19-AC-7)
2. **R19-2** เพิ่มประโยคใน docstring ของ `_clear_results_keep_stop_lines` เท่านั้น body ไม่เปลี่ยน
3. **R19-3** ใน `tests/test_r16_import_saved_jobs.py` ลบ `TestSourceShape` + `import inspect` แล้วเพิ่ม class ใหม่ `TestDialogImportButton` (Tk จริง) ไว้ที่ตำแหน่งเดิมของ `TestSourceShape`
4. test ใหม่ของ R19-1 อยู่ในไฟล์ใหม่ `tests/test_r19_stop_lines_helper.py` (ไม่แก้ `test_r16_stop_lines.py`, `test_list_tables_stop.py`, `test_running_banner.py` ตาม R19-AC-15)

### เหตุผลการเลือกไฟล์ test

- **ปุ่ม Import Groups → `tests/test_r16_import_saved_jobs.py`** (แทนที่ `TestSourceShape` ในไฟล์เดิม): spec R19-3 กำหนดเป็นการ "สลับ" source-check เป็น behavior test และ R19-AC-14 ดูการครอบคลุม 3 ข้อของ `TestSourceShape` ซึ่งอีก 2 ข้ออยู่ในไฟล์นี้แล้ว — วางไว้ที่เดียวกันทำให้ตรวจครบได้จากไฟล์เดียว รูปแบบ Tk จริงคัดลอกโครงจาก `TestScriptGroupsDialogCallbackLifecycle` (`tests/test_r3_script_groups_io.py`)
  - ต้องแก้ module docstring บรรทัด "No Tk, no real app files" ให้ตรงความจริง (เช่นเติมว่า `TestDialogImportButton` ใช้ Tk จริง และ skip เมื่อไม่มี display) — เป็นการแก้ในไฟล์เดียวกับที่ R19-3 แก้อยู่แล้ว ไม่กระทบ test อื่น
- **helper `_stop_lines` → ไฟล์ใหม่ `tests/test_r19_stop_lines_helper.py`**: spec ห้ามแก้ test เดิมใน `test_r16_stop_lines.py`; ไฟล์ใหม่ประกาศ `FakeText`, `_Btn`, `STOP_NO_CANCEL` ของตัวเอง (ขนาดเล็ก) **ห้าม** `import test_r16_stop_lines` เพราะ path ของ tests ไม่แน่นอนเมื่อรันนอก discover และจะลาก TestCase ของไฟล์นั้นมานับซ้ำได้

## ไฟล์ที่แก้ / สร้าง

| ไฟล์ | ประเภท | หน้าที่ใน Round นี้ |
|---|---|---|
| `database_connect_gui.py` | แก้ | เพิ่ม `_current_stop_lines`, `_add_stop_line`; แก้ `_replay_stop_lines`, `stop_running_queries` ให้ใช้ helper; เพิ่ม docstring `_clear_results_keep_stop_lines` |
| `tests/test_r19_stop_lines_helper.py` | ใหม่ | test R19-AC-1 ถึง R19-AC-5 |
| `tests/test_r16_import_saved_jobs.py` | แก้ | ลบ `TestSourceShape` + `import inspect`, เพิ่ม `TestDialogImportButton`, ปรับ module docstring |

ไม่มี data model / schema / ไฟล์ JSON เปลี่ยน

## Interface

### Helper ใหม่ (วางใน `DatabaseConnectorGUI` ติดกับ `_replay_stop_lines` — ก่อน `_replay_stop_lines`)

```python
def _current_stop_lines(self) -> List[str]:
    """Stop lines of the current run, or [] when there are none yet.

    Read only: never creates self._stop_lines (a bare __new__ stub stays
    without it until Stop is pressed)."""
    return self._stop_lines if hasattr(self, "_stop_lines") else []

def _add_stop_line(self, line: str) -> None:
    """Append one Stop line to the current run; creates the list on a bare
    __new__ stub (the only place that may create it besides the resets)."""
    if not hasattr(self, "_stop_lines"):
        self._stop_lines = []
    self._stop_lines.append(line)
```

ข้อกำหนด:
- `_current_stop_lines` คืน**ตัว list เดิม** (ไม่ copy) เมื่อมี attribute — `_replay_stop_lines` อ่านอย่างเดียว ไม่ consume (test เดิม `test_replay_uses_raw_insert` ตรวจว่า `_stop_lines` ไม่ถูกล้าง)
- `_add_stop_line` append ต่อท้าย list เดิม ไม่สร้างใหม่ทับ (R19-AC-5)
- ทั้งสอง helper ใช้ `hasattr(self, "_stop_lines")` รูปแบบเดียวกัน — ไม่มี `getattr(self, "_stop_lines"` และไม่มี `__dict__` ที่ไหนในไฟล์อีก

### จุดที่เปลี่ยน

`_replay_stop_lines` — เปลี่ยนแค่บรรทัดอ่าน:
```python
lines = self._current_stop_lines()
if not lines:
    return
...  # ส่วน insert เหมือนเดิม
```

`stop_running_queries` — เปลี่ยนแค่บรรทัดเพิ่ม (ลำดับเดิม: insert → เพิ่มลง list → see):
```python
self.results_text.insert(tk.END, msg)
self._add_stop_line(msg)
self.results_text.see(tk.END)
```

### docstring `_clear_results_keep_stop_lines` (R19-AC-8 — code-reviewer ตรวจ)

คงประโยคเดิม แล้วเติมย่อหน้าภาษาอังกฤษ ใจความ:

```
"""End of a Job / SQL Editor / Tables run: clear Execution Logs, then put
back this run's Stop lines first (R16-Q-2).

Call it only when a run that started through _start_stoppable_run or
list_tables ends (those reset _stop_lines). Called anywhere else, it puts
back the Stop lines of an older run."""
```

body (`delete` + `_replay_stop_lines()`) ห้ามเปลี่ยน (R19-AC-9)

### Test ใหม่ — `tests/test_r19_stop_lines_helper.py`

stub = `GUI.__new__(GUI)` + `results_text = FakeText()` (FakeText เก็บข้อความจริง, `insert`/`delete("1.0", END)`/`see`) ไม่ติดตั้ง run-log hook

| test | AC | ตรวจ |
|---|---|---|
| `test_no_dict_setdefault_in_source` | R19-AC-1 | `inspect.getsource(app)` ไม่มี `__dict__.setdefault("_stop_lines"` |
| `test_read_and_add_go_through_helpers` | R19-AC-2 | source `_replay_stop_lines` มี `self._current_stop_lines()`; source `stop_running_queries` มี `self._add_stop_line(msg)`; ทั้งสองไม่มี `getattr(self, "_stop_lines"` และ `__dict__`; source `_start_stoppable_run` และ `list_tables` ยังมี `self._stop_lines = []` |
| `test_bare_stub_stop_creates_list` | R19-AC-3 | stub เปล่า + attribute ที่ Stop ต้องใช้ (ชุดเดียวกับ `test_bare_stub_without_new_attributes`: `_active_db_lock`, `_active_db_connections={}`, `_stop_event`, `_running_job_ids={1}`, `execute_btn`, `export_excel_btn`, `inspect_btn`) → `stop_running_queries()` ไม่ raise, `_stop_lines == [STOP_NO_CANCEL]`, Logs == `STOP_NO_CANCEL` |
| `test_bare_stub_read_does_not_create` | R19-AC-4 | stub เปล่า Logs="old" → `_replay_stop_lines()`, `_clear_results_keep_stop_lines()` ไม่ raise, Logs == "", `insert` ไม่ถูกเรียก, `hasattr(stub, "_stop_lines") is False`; `_current_stop_lines() == []` และยังไม่มี attribute |
| `test_two_stops_append_to_existing` | R19-AC-5 | stub (attribute ชุดเดียวกับข้างบน) + `_stop_lines = [A]`, เก็บ ref → กด Stop 2 ครั้ง → `_stop_lines == [A, STOP_NO_CANCEL, STOP_NO_CANCEL]` และ `stub._stop_lines is ref` |
| `test_current_stop_lines_returns_same_list` | R19-AC-2 (helper) | มี `_stop_lines = [A]` → `_current_stop_lines() is stub._stop_lines` |

`STOP_NO_CANCEL` ต้องเป็นข้อความเดียวกับใน `test_r16_stop_lines.py` ตัวอักษรต่อตัวอักษร

R19-AC-6 / R19-AC-7 ครอบโดย test เดิม (`test_init_wires_state_and_hook`, `test_stop_lines_reset_when_sql_starts`, `test_c_list_tables_event_still_set`, `test_a_next_job`) ที่ต้องผ่านโดยไม่แก้ + ข้อสุดท้ายของ `test_read_and_add_go_through_helpers`

### Test ใหม่ — `TestDialogImportButton` ใน `tests/test_r16_import_saved_jobs.py`

```python
class TestDialogImportButton(unittest.TestCase):
    """The Import Groups button inside the Script Groups dialog calls
    import_script_groups with that dialog as parent (replaces TestSourceShape)."""

    def test_dialog_button_passes_dialog(self) -> None: ...
```

ขั้นตอน (ตาม R19-AC-12 / R19-AC-13):
1. `try: root = app.tk.Tk()` / `except app.tk.TclError as e: self.skipTest(...)`
2. `try:` `root.withdraw()`; `with tempfile.TemporaryDirectory() as tmp, mock.patch.object(app, "APP_DIR", tmp), mock.patch.object(app, "messagebox"), mock.patch.object(app.DatabaseConnectorGUI, "import_script_groups", autospec=True, return_value=None) as imp:`
3. `gui = app.DatabaseConnectorGUI(root)`; `root.update_idletasks()`; `gui.show_script_groups_dialog()`; `dialog = gui._script_groups_window`
4. เดิน widget tree **เริ่มจาก `dialog`** (ไม่ใช่ root) หา widget ที่ `cget("text") == "⇧  Import Groups"` → ต้องเจอ **1 ตัวพอดี** (การเริ่มจาก dialog รับประกันว่าไม่ใช่ปุ่ม sidebar)
5. `imp.assert_not_called()` → `button.invoke()` → `imp.assert_called_once_with(gui, dialog)` และ `self.assertIs(imp.call_args.args[1], gui._script_groups_window)`
6. `finally:` `root.destroy()` (กลืน `app.tk.TclError`)

ไม่มี `inspect` / `__doc__` ในไฟล์นี้อีก (R19-AC-10, R19-AC-11)

### การครอบคลุมเรื่องเดิมของ `TestSourceShape` (R19-AC-14)

| เรื่องเดิม | test เชิงพฤติกรรมที่ครอบ |
|---|---|
| (ก) sidebar ส่ง `self.root` | `TestImportRejectsSavedJobs.test_*_sidebar` (assert `parent is self.stub.root`), `TestImportValidStillWorks.test_export_then_import_round_trip_sidebar` |
| (ข) "Saved Job" | `TestParseRejectsSavedJobs.*`, `TestImportRejectsSavedJobs.*` (`JOB_MSG_TAIL`) |
| (ค) dialog เรียก `import_script_groups(dialog)` | `TestDialogImportButton.test_dialog_button_passes_dialog` |

## จำนวน test (R19-AC-15)

จำนวนหลัง Round = ของเดิม − 2 (`TestSourceShape`) + 1 (`TestDialogImportButton`) + 6 (`test_r19_stop_lines_helper.py`) = ของเดิม **+ 5** — qa-tester บันทึกจำนวนก่อน/หลังในรายงาน

## ความเสี่ยง / ผลกระทบ

| ความเสี่ยง | ผลกระทบ / การกัน |
|---|---|
| ตัวอ่านเผลอสร้าง attribute (เช่นใช้ `setdefault`) | ทำ `test_bare_stub_without_new_attributes` เดิม (ตรวจ `hasattr` ก่อน) ยังผ่าน แต่ผิด R19-D-1 — กันด้วย R19-AC-4 |
| `_current_stop_lines` คืน copy แทน list เดิม | ไม่กระทบพฤติกรรม replay แต่ผิดข้อกำหนด — กันด้วย `test_current_stop_lines_returns_same_list` |
| สลับลำดับ insert / append / see ใน `stop_running_queries` | ข้อความ Logs / run log ไม่เปลี่ยน แต่ห้ามสลับ (refactor ล้วน) — test เดิม `test_stop_message_text_unchanged`, `test_ac7_run_log_once_per_press` จับได้ |
| stub อื่นที่เรียก `GUI.stop_running_queries(stub)` (`test_r14_run_redaction.py`, `test_list_tables_stop.py`, `test_running_banner.py`) ไม่มี `_stop_lines` | `_add_stop_line` สร้างให้เหมือน `setdefault` เดิม — ต้องผ่านโดยไม่แก้ |
| Tk test ในเครื่องที่ไม่มี display | skip ตาม R19-AC-13 ไม่ fail; ถ้า skip จะไม่มีหลักฐาน (ค) — qa-tester ต้องรายงานว่ารันจริงหรือ skip |
| `show_script_groups_dialog` เขียน `script_groups.json` ระหว่างเปิด | `APP_DIR` ชี้ tempdir จึงไม่แตะไฟล์จริง; `import_script_groups` ถูก patch จึงไม่เปิด file dialog |
| `TestSidebarRowBuild` (test_r3) นับปุ่ม "⇧  Import Groups" ได้ 1 ตัวเพราะ dialog ไม่เปิด | test ใหม่สร้าง root ของตัวเองแยก ไม่กระทบ |
| AC-8 ไม่มี unittest (R19-D-3) | code-reviewer ต้องอ่านและบันทึกใน `docs/review.md` |
