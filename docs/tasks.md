# Tasks — database_connect_gui

> งานที่เสร็จแล้วถูกลบออกจากไฟล์นี้เพื่อลด token ตามคำสั่งผู้ใช้ — ดูย้อนหลังได้จาก git history (Round 1–15: `git show ef6d896:docs/<file>`, Round 16: `git show 1373c92:docs/<file>`, Round 17: `git show b790c74:docs/<file>`, Round 18: `git show 356eab5:docs/<file>`, Round 19: `git show ce76624:docs/<file>`, Round 20–21: `git show 5604d6e:docs/<file>`, Review 15–17 Dec W1–W18: `git show d35d6eb:docs/<file>`, W19–W20: `git show daf14a3:docs/<file>`, W21 + Refactor handoff glue: `git show 394427a:docs/<file>`, Round 24: `git show 2dbef2a:docs/<file>`, Round 25: `git show 45f5e94:docs/<file>`)

## Round 26 — ดู `docs/spec.md` (Round 26) และ `docs/design.md` (Round 26)

กติกาทุก task: test ใหม่ชื่อ `tests/test_r26_<task>.py`; ใช้ `tempfile.TemporaryDirectory()`/stub ไม่แตะไฟล์ข้อมูลจริง; จบ task ต้องรัน `python -m unittest discover -s tests -p "test_*.py"` ผ่านทั้งชุด และ `python -c "import database_connect_gui"` ไม่ error. กลุ่ม D (AC-33..AC-39) เลื่อนไป Round 27.

### กลุ่ม A1 — dead code
- [x] T1: ลบ `show_table_data_selection_dialog` (A1)
  - ไฟล์: `database_connect_gui.py`, `tests/test_r25_t5_qa_extra.py`
  - ทำอะไร: ลบเมธอดทั้งก้อน; ใน `test_all_callers_pass_db_type` เอา logic ข้าม dead code ออก, assert ชื่อ (คำเต็ม `\bshow_table_data_selection_dialog\b`) พบ 0 ครั้ง, ลบเงื่อนไข `... and False` (บรรทัด ~150)
  - Test: test เดิมที่แก้ + ค้น source ไม่พบชื่อ (ไม่นับ `show_enhanced_...`)
  - AC: AC-1, AC-2 · opus: ไม่

### กลุ่ม B — bug / warning
- [x] T2: `fetch_tables_in_background` bare except → `log_suppressed` (B1)
  - ไฟล์: `database_connect_gui.py`, `tests/test_r26_b1_fetch_tables.py`
  - ทำอะไร: 2 จุด (Oracle ~10350, current-db ~10480) ตาม design; ไม่แตะส่วนอื่นของ worker
  - Test: stub inspector ที่ `get_table_names` raise เฉพาะ schema หนึ่ง → `log_suppressed` ถูกเรียก (patch `app.log_suppressed`) ด้วย context ที่มีชื่อ schema/db, ตารางของ schema อื่นอยู่ใน `on_list_tables_success` ครบ (ใช้รูปแบบ `_Thread` ของ test_r13_tables_and_patterns)
  - AC: AC-11 · opus: ไม่ (แก้ใน worker แต่ `log_suppressed` thread-safe อยู่แล้ว ไม่แตะ Tk)
- [x] T3: bare except ที่เหลือนอก context menu (B2)
  - ไฟล์: `database_connect_gui.py`, `tests/test_r26_b2_excepts.py`
  - ทำอะไร: `update_sync_interval`, destroy dialog ใน `on_query_error`/`on_list_tables_error`, `on_tree_double_click` ตาม design
  - Test: interval `"abc"` → `sync_interval_seconds` ไม่เปลี่ยน ไม่ raise; `"60"` → 60 และ schedule ถูกเรียกเมื่อ auto-sync on; destroy ที่ raise TclError ไม่ crash; double-click ไม่มี selection ไม่ raise; callback raise → `log_suppressed` ถูกเรียก
  - AC: AC-13 · opus: ไม่
- [x] T4: รวม `context_cut/copy/paste(_text)` + `except tk.TclError` (B3)
  - ไฟล์: `database_connect_gui.py`, `tests/test_r26_b3_context_menu.py`
  - ทำอะไร: `_context_event` + alias ชื่อเดิม 6 ชื่อ; `context_select_all(_text)` เปลี่ยนเป็น `except tk.TclError`
  - Test: Tk จริง (skip ถ้าไม่มี display) Entry/Text มี/ไม่มี selection, clipboard ว่าง → ผลเท่าก่อนแก้ ไม่มี exception หลุด; `current_widget=None` ไม่ทำอะไร; AST scan: ไม่มี bare `except:` ใน `database_connect_gui.py` และ `handoff_*.py`
  - AC: AC-12, AC-14 · opus: ไม่
- [x] T5: writable-CTE scan เฉพาะ `(` หลัง `AS [NOT] MATERIALIZED` (B4)
  - ไฟล์: `database_connect_gui.py` (`_classify_sql_statement`, `_is_cte_body_open` ใหม่), `tests/test_r26_b4_cte.py`
  - Test: MySQL `WITH x AS (SELECT 1) SELECT INSERT(c,1,2,'z') FROM t WHERE c IN (INSERT('a',1,1,'b'))` → READ_ONLY; PG `WITH d AS (DELETE FROM t RETURNING *) SELECT * FROM d` → DATA_CHANGE; `AS MATERIALIZED (UPDATE ...)`, `AS NOT MATERIALIZED (INSERT ...)`, CTE ซ้อน `WITH a AS (WITH b AS (DELETE ...) SELECT 1) SELECT 1` → DATA_CHANGE; test_r25_t3 ผ่านไม่แก้
  - AC: AC-15, AC-16 · opus: ไม่
- [x] T6: Table Data insert ใช้ `literal_db_type(self)` (B5)
  - ✅ test ล่วงหน้า (สายข้าง): `tests/test_r26_b5_literal_db_type.py` 3 ผ่าน + 5 expectedFailure (ลบ decorator หลังแก้) — exec closure `insert_and_save_mapping` (จุดเดียวกับ T30)
  - ไฟล์: `database_connect_gui.py` (~7156), `tests/test_r26_b5_literal_db_type.py`
  - Test: stub ที่ `db_type.get()` = "PostgreSQL" แต่ `_sql_identifier_db_type()` = "MySQL" → ค่าที่มี `\` ถูก escape แบบ MySQL (ดึง `insert_and_save_mapping` ด้วยวิธี AST/exec แบบ test_r25_t5_qa_extra หรือ test ว่า source ของ `insert_and_save_mapping` ไม่มี `self.db_type.get()` และเรียก `literal_db_type(self)`)
  - AC: AC-17 · opus: ไม่
- [x] T7: `script_groups_unreadable_*` ไม่สร้างซ้ำ (B6)
  - ✅ test ล่วงหน้า (สายข้าง): `tests/test_r26_b6_unreadable_dedupe.py` 14 ผ่าน + 4 expectedFailure; ต้องใช้ `_dt.datetime.now()` ตั้งชื่อต่อ; กันซ้ำด้วย hash (ไม่ใช่ size); jobs/profiles และ `preserve_unreadable_file` default ยังสร้างสำเนาทุกครั้ง
  - ไฟล์: `database_connect_gui.py` (`preserve_unreadable_file`, `_identical_unreadable_copy`, `_handle_unreadable_file`, `load_script_groups`), `tests/test_r26_b6_unreadable_dedupe.py`
  - Test: temp dir + patch `APP_DIR`/`_script_groups_path`; JSON เสีย → load 3 ครั้ง (patch เวลาให้ต่างกัน) → สำเนา 1 ไฟล์, ต้นฉบับ bytes เท่าเดิม; entry เสีย (malformed group) → เช่นกัน; เนื้อหาต่างกัน → สำเนาใหม่; jobs/profiles ยังสร้างสำเนาทุกครั้งตามเดิม; copy ล้ม → save ยังถูก block ตามเดิม
  - AC: AC-18, AC-19 · opus: ไม่
- [x] T8: Export แยกบรรทัดก่อนล้างอักขระควบคุม (B7) [USER-VISIBLE อนุมัติแล้ว Q7]
  - ✅ test ล่วงหน้า (สายข้าง): `tests/test_r26_b7_export_lines.py` 3 ผ่าน + 9 expectedFailure; สมมติ helper `app._excel_safe_lines(text, illegal_chars) -> list[str]` (แก้ชื่อที่ helper `safe_lines()` ใน test จุดเดียวถ้าต่าง)
  - ไฟล์: `database_connect_gui.py` (`_excel_safe_lines` + 2 จุดใน `export_jobs_to_excel`), `tests/test_r26_b7_export_lines.py`
  - Test: unit `_excel_safe_lines("a\x0bb")`/`"a\x0cb"` → `["a","b"]`; `"a\x01b"` → `["ab"]`; export จริงด้วย stub (แบบ test_r25_t7_export_log) SQL ที่มี `\x0b` → 2 แถวใต้ข้อมูล ไม่มีอักขระควบคุม; test_r25_t7_* ผ่าน (ถ้ามี test ที่ล็อกพฤติกรรม R25 แบบรวมบรรทัด ให้แก้ตาม Q7 และระบุในรายงาน)
  - AC: AC-20 · opus: ไม่ (โค้ดใน worker ของ export แต่เป็นการแปลงข้อความล้วน)

### กลุ่ม A2–A6 — cleanup
- [x] T9: ใช้ `table_variable_name()` (A2)
  - ไฟล์: `database_connect_gui.py` (~7149), `tests/test_r26_a2_table_var.py`
  - Test: golden — ชื่อ `"my table"`, `"sch.tbl-1"`, `"MiXeD"`, คอลัมน์มี space/`-` → `table_variable_name` เท่าสูตร inline เดิม; regex บน source: ไม่มี `{{TABLE_` ใน f-string นอก `table_variable_name`
  - AC: AC-3, AC-4 · opus: ไม่
- [x] T10: import/f-string/ตัวแปรไม่ใช้ (A3)
  - ✅ test ล่วงหน้า (สายข้าง): `tests/test_r26_lint.py` 9 test (expectedFailure "T10: remove expectedFailure after fix"); ตอนนี้ละเมิด: E402 3, import ในฟังก์ชัน 10, F541 11 (ตรวจด้วย tokenize), ตัวแปรไม่ใช้ 3 (`fg`, `preset_path`, `val`); `E402_ALLOWLIST` ว่าง เพิ่มได้พร้อมเหตุผล
  - ไฟล์: `database_connect_gui.py`, `tests/test_r26_lint.py`
  - Test: AST checker F541/E402/F841 (รายการที่ระบุ) ตาม design; `import database_connect_gui` ไม่ error
  - AC: AC-5, AC-6 · opus: ไม่
- [x] T11: trailing whitespace ใน SQL Server literal (A4)
  - ✅ test ล่วงหน้า (สายข้าง): `tests/test_r26_t11_t12_t24_prewritten.py` (T11: 1 ผ่าน + 1 expectedFailure)
  - ไฟล์: `database_connect_gui.py` (~10310), เพิ่ม test ใน `tests/test_r26_lint.py`
  - Test: ไม่มี literal string ใน source ที่มีบรรทัดลงท้ายด้วย space ภายในข้อความ SQL นั้น (ตรวจ `sys.databases`); `" ".join(sql.split())` เท่าค่าเดิม (hardcode)
  - AC: AC-7 · opus: ไม่
- [x] T12: `SEPARATOR_LINE` + สี/ฟอนต์ที่เท่ากับ `UI[...]` (A5)
  - ✅ test ล่วงหน้า (สายข้าง): `tests/test_r26_t11_t12_t24_prewritten.py` (T12: 3 ผ่าน + 2 expectedFailure); จำนวนจุดเส้นคั่นปัจจุบัน = 14 (ไม่ใช่ 21 — ส่วนหนึ่งหายไปกับ dead code ที่ T1 ลบ) ต้องคงที่หลังแก้
  - ไฟล์: `database_connect_gui.py`, `tests/test_r26_a5_separator.py`
  - Test: `SEPARATOR_LINE == "=" * 150`; regex source ไม่มี `"=" * 150` / `'='*150` / `"="*150`; test เดิมที่ตรวจข้อความ log ผ่าน
  - AC: AC-8, AC-9 · opus: ไม่
- [x] T13: comment ใน `_discard_session_connection` (A6) + ล็อกพฤติกรรม AC-50/51
  - ✅ test ล็อก AC-50/51 (สายข้าง): `tests/test_r26_a6_notes.py` 6 test ผ่าน; design.md มีบันทึกครบแล้ว → สายหลักเหลือ: comment ที่ `except Exception:` ตัวสุดท้ายใน `_discard_session_connection` + test ตรวจ comment นั้น
  - ไฟล์: `database_connect_gui.py`, `tests/test_r26_a6_notes.py`
  - ทำอะไร: comment ตาม design; ยืนยันว่า `docs/design.md` มีหัวข้อ AC-50/AC-51 (architect เขียนแล้ว)
  - Test: AST/ข้อความ — `except Exception:` สุดท้ายใน `_discard_session_connection` มี comment บรรทัดเดียวกันหรือบรรทัดถัดไป; `pick_in_list_choice({'t."Acc" IN (...)': ('t."Acc"', False)}, "x", "acc") == "x"` (พฤติกรรมเดิม)
  - AC: AC-10, AC-50, AC-51 · opus: ไม่

### กลุ่ม E — formatter (หลัง A/B ก่อน C)
- [x] T14: เตรียม black
  - ไฟล์: `pyproject.toml` (ใหม่), test ที่ match source แบบขึ้นกับรูปแบบ (ถ้ามี)
  - ทำอะไร: `python -m black --version` — **ถ้าไม่มี black: หยุด สถานะ `[!]` ให้หัวหน้าถามผู้ใช้ก่อนติดตั้ง**; สร้าง pyproject ตาม design; รัน black ใน **สำเนาโฟลเดอร์ใน scratchpad** แล้วรัน unittest ที่สำเนา หา test ที่พังเพราะรูปแบบ → แก้ test ใน repo ให้ไม่ขึ้นกับรูปแบบ (ไม่ลด coverage)
  - Test: unittest ทั้งชุดผ่านใน repo (ยังไม่ format) และในสำเนาที่ format แล้ว
  - AC: AC-41 (เตรียม) · opus: ไม่
  - หัวหน้า: ขออนุมัติผู้ใช้ commit "pyproject + test fixes" ก่อนไป T15
- [x] T15: รัน black (commit "format only") + `.git-blame-ignore-revs` — format-only commit + .git-blame-ignore-revs รออนุมัติ
  - ไฟล์: `*.py` ทุกไฟล์ใน repo ยกเว้น `dist/`, `superpowers-main/`; `.git-blame-ignore-revs` (ใหม่)
  - ทำอะไร: รัน black; สคริปต์ (scratchpad) เทียบ `ast.dump` ก่อน/หลังทุกไฟล์ต้องเท่ากัน; unittest; หัวหน้าขออนุมัติ commit "format only" (ไม่มีอย่างอื่นปน) แล้ว commit `.git-blame-ignore-revs` ที่มี hash นั้นแยก
  - Test: AST เท่ากัน 100%, unittest ผ่าน, `git show --stat` ของ commit format มีแต่ไฟล์ .py (ตรวจมือ)
  - AC: AC-40, AC-41, AC-42 · opus: ไม่

### กลุ่ม C — แยกโมดูล / refactor (ลำดับตาม dependency ดูเหตุผลใน design)
- [x] T16: snapshot ชื่อ public ก่อนย้าย (C0)
  - ไฟล์: `tests/test_r26_module_surface.py`
  - ทำอะไร: generate รายชื่อจากโค้ดปัจจุบัน (หลัง T15) hardcode ลง test: ชื่อระดับโมดูลของ `database_connect_gui` (ไม่รวม dunder) และ `dir(DatabaseConnectorGUI)`; assert ว่าชื่อเดิมยังอยู่ครบ (superset ได้)
  - AC: AC-22, AC-23 (baseline) · opus: ไม่
- [x] T17: แยก `sql_classify.py` (C2 ส่วน SQL)
  - ไฟล์: `sql_classify.py` (ใหม่), `database_connect_gui.py`, `tests/test_r26_c2_sql_module.py`
  - ทำอะไร: ย้ายตามรายการใน design (ย้ายแบบตัด-วาง ไม่แก้ตรรกะ); ไฟล์หลัก re-export ระบุชื่อ; คง `ALLOW_MULTI_STATEMENT_SQL`, `_discard_session_connection`, `log_suppressed` ในไฟล์หลัก; ตรวจ grep ว่าชื่อที่ test patch (`changes_session_state`) ถูกเรียกจากไฟล์หลักเท่านั้น
  - Test: T16 ผ่าน; `sql_classify` import ได้โดยไม่ import `database_connect_gui`/tkinter (ตรวจ `sys.modules` ใน subprocess); `app.assess_sql is sql_classify.assess_sql`; `tests/test_r24_golden.py` ผ่านไม่แก้
  - AC: AC-23, AC-24 · opus: ไม่
  - หมายเหตุจากแผนล่วงหน้า (refactorer, อ่านอย่างเดียว; แผนเต็ม `C:\Users\sarawut.s\AppData\Local\Temp\claude\s\401249158201\scratchpad\t17_t19_map.md` + `moving.json`): ย้ายเพิ่ม `_SQL_CTE_WRITE_COMMANDS`, `_is_cte_body_open`; re-export `_SQL_BEGIN_TXN_WORDS` (test_r25_review_qa_extra ใช้ `app.`); ห้ามให้ `sql_classify` เรียก `changes_session_state` เอง; โมดูลใหม่ต้องผ่าน `test_r26_lint`/`test_r26_u1_logs` (import บนสุด, ไม่มี print, รูปแบบ black 100); เทียบ `ast.dump` ของโค้ดที่ย้ายก่อน/หลัง
- [x] T18: แยก `sql_reset.py` เป็น `SqlInListResetMixin` (C1, รวม C5 ส่วน "ย้ายกลุ่ม reset ออกจากกลาง class")
  - ไฟล์: `sql_reset.py` (ใหม่), `database_connect_gui.py`, `tests/test_r26_c1_sql_reset.py`
  - ทำอะไร: ย้ายค่าคงที่ + static/classmethod ทั้งกลุ่มตาม design; `DatabaseConnectorGUI(HandoffGlueMixin, SqlInListResetMixin)`; `sql_reset` import จาก `sql_classify` เท่านั้น
  - Test: `test_r2_reset_*`, `test_r25_*`, test_r15_reset_template_sync ผ่านไม่แก้; T16 ผ่าน; ไม่มีชื่อซ้ำระหว่าง `HandoffGlueMixin` กับ mixin ใหม่; `sql_reset` ไม่ import `database_connect_gui`
  - AC: AC-21, AC-22 · opus: ไม่
  - หมายเหตุจากแผนล่วงหน้า: สร้างรายการย้ายจาก AST ห้ามตัดตามช่วงบรรทัด — คง `_sql_identifier_db_type`, `_render_sql_template`, `reset_single_parameter`, `reset_all_parameters` ในไฟล์หลัก; ก้อน `_PLSQL_*` ย้ายเป็นก้อนเดียว; `sql_reset` ต้อง import `_WHERE_SET_OPERATORS`
- [x] T19: แยก `ui_theme.py` (C2 ส่วน UI)
  - ไฟล์: `ui_theme.py` (ใหม่), `database_connect_gui.py`, เพิ่ม test ใน `tests/test_r26_c2_sql_module.py` (หรือไฟล์ใหม่ `test_r26_c2_ui_theme.py`)
  - ทำอะไร: ย้ายเฉพาะค่าคงที่/ฟังก์ชันบริสุทธิ์ตามรายการ design; ฟังก์ชันสร้าง widget คงในไฟล์หลัก
  - Test: `app.UI is ui_theme.UI`; T16 ผ่าน; test ที่ patch `app.tk`/`app.ttk`/`app.ui_*` ผ่านไม่แก้
  - AC: AC-23, AC-25 (หัวหน้า build exe ตรวจว่ามี `sql_classify`/`sql_reset`/`ui_theme` และเปิดได้) · opus: ไม่
  - หมายเหตุจากแผนล่วงหน้า: `_make_image` ไม่ใช่ฟังก์ชันบริสุทธิ์ (ใช้ `tk.PhotoImage`) → คงในไฟล์หลัก ย้ายแค่ `_rgb`, `_png_rgba`, `_sdf_round_rect`, `_seg_dist`, `_image_rows`; ปรับ `test_r26_t11_t12_t24_prewritten::test_ui_colour_dict_present_with_hex_values` ให้หา `UI` ใน `ui_theme.py` (ยังเช็ค hex เท่าเดิม); `PASSWORD_ICON_*` เป็น private-use glyph ต้องคง codepoint (เพิ่ม test เทียบ `ord()`); import โมดูลใหม่แบบ static ที่ top-level แล้วตรวจ `warn-*.txt` หลัง build
- [x] T20: ยก Ctrl+key handler เป็นฟังก์ชันระดับโมดูล 1:1 + characterization test (C3a)
  - ไฟล์: `database_connect_gui.py`, `tests/test_r26_c3_ctrl_keys.py`
  - ทำอะไร: ยก `_entry_ctrl_key`/`_text_ctrl_key`/`search_ctrl_key` ออกจาก closure โดยไม่เปลี่ยนตรรกะ (รับ clipboard owner / raw insert เป็น parameter); bind เดิมเรียกฟังก์ชันใหม่
  - Test: Tk จริง + fake event (keycode, keysym EN/ไทย, state=0) × entry/text/search × A/C/V/X/Z/Y ตามตารางใน design รวม: search paste ตัด whitespace, Entry Ctrl+A cursor ท้าย, Text Ctrl+A cursor ไม่ย้าย, Execution Logs Ctrl+V ใช้ raw insert; `test_thai_layout_clipboard.py` ผ่านไม่แก้
  - AC: AC-26 (ส่วนพฤติกรรมเดิม), AC-27 · opus: ไม่
  - ✅ characterization test เขียนล่วงหน้าแล้ว (สายข้าง): `tests/test_r26_ctrl_key_characterization.py` 44 test (2 `expectedFailure` = Ctrl+Alt สำหรับ T21) — ใช้เป็น test หลักของ T20 ได้ ไม่ต้องสร้าง `test_r26_c3_ctrl_keys.py` ซ้ำ
  - QUIRK ที่ล็อกไว้ (คงพฤติกรรมใน T20): `search_ctrl_key` Ctrl+C/X ไม่มี selection ล้าง clipboard; Ctrl+V clipboard ว่างลบ selection ทิ้ง — ผู้ใช้อนุมัติ (2026-12-22) ให้แก้ใน T21
  - หมายเหตุจากแผนล่วงหน้า (`C:\Users\sarawut.s\AppData\Local\Temp\claude\s\401249158201\scratchpad\t20_t22_map.md`): handler อ่าน `self.root`/`self._results_text_raw_insert`/`self.results_text` ตอนเกิด event (late binding) → bind ด้วย `lambda e: ...getattr(self, ...)` ห้ามใช้ `functools.partial` จับค่าตอน bind (test `test_execution_logs_paste_calls_the_raw_insert_attribute` จะพัง); `search_ctrl_key` ใช้ `dialog` เป็น clipboard owner; คงชื่อ `_thai_layout_ctrl_key` (test นับจำนวนครั้ง); Ctrl+C ของ tree ใน `_build_results_grid_tab` อยู่นอก design — ไม่แตะ
- [x] T21: รวมเป็น `handle_ctrl_key` + เช็ค Alt/AltGr + ค่าคงที่ keycode (C3b) [USER-VISIBLE เล็กน้อย อนุมัติแล้ว Q8]
  - ✅ QA (2026-12-23): unittest เต็ม 2765 OK (skipped=5, xfail=44); Robot เต็มชุด 53: 46 pass, 0 fail, 7 skip (T21_1..10 ผ่าน); diff/late binding/raw insert/exception scope ตรวจแล้ว; black ผ่าน. หมายเหตุ: Robot ห้ามรันซ้อนกัน 2 ชุด clipboard ของ Windows จะแย่งกันจน fail แบบสุ่ม
  - ไฟล์: `database_connect_gui.py`, `tests/test_r26_c3_ctrl_keys.py`
  - Test: test ของ T20 ผ่านไม่แก้ (ยกเว้นเพิ่ม); เพิ่ม: state มี `0x20000` → คืน `None` และไม่แตะ widget/clipboard ทุก kind; ไม่เหลือเลข 65/67/86/88/89/90 แบบ literal ใน handler (AST)
  - แก้ QUIRK กล่องค้นหา (ผู้ใช้อนุมัติ 2026-12-22): ให้ทำเหมือน Entry — Ctrl+C/X ไม่มี selection ไม่แตะ clipboard (อ่าน selection ก่อน clear); Ctrl+V clipboard ว่างไม่ลบ selection (get ก่อน delete); paste ยังตัด whitespace; ปรับ test "QUIRK" ใน `tests/test_r26_ctrl_key_characterization.py` ให้ล็อกพฤติกรรมใหม่
  - AC: AC-26, AC-27 · opus: ไม่
  - หมายเหตุจากแผนล่วงหน้า: entry/text กลืน `Exception` ต่อ key แต่ search จับแค่ `tk.TclError` → คงแยกตาม kind; AST test ต้องสแกนเฉพาะ `handle_ctrl_key`/`_thai_layout_ctrl_key` ไม่ใช่ทั้งไฟล์ (กัน Ctrl+C ของ tree); ทำ 4 ขั้น: `KEY_*`+`_ctrl_alt_held` → รวม handler คง quirk → เช็ค Alt → แก้ quirk ของ search; Robot R26_T21_* ต้องผ่านแล้วลบ tag pending
- [x] T22: context manager `_excel_tool_target` (C4)
  - ✅ characterization test (สายข้าง 2026-12-22): `tests/test_r26_c4_excel_tool_target_characterization.py` 16 test (Load Excel / Reset SQL Template × Edit Job / Edit Group Script) ล็อก: state ระหว่าง tool, sync ก่อนรัน, เขียนกลับเมื่อสำเร็จ, cancel, raise (main restore + ไม่เขียนทับ dialog), dialog ถูก destroy ระหว่าง tool. ข้อสังเกต: `_excel_parameter_values` ส่งเป็น dict เดียวกับของ dialog (ไม่ copy) — ถ้า tool แก้ in-place แล้ว raise ค่าจะรั่ว; ควร copy ก่อนส่งให้ tool ตาม design C4. ถ้าการสลับ state ชุดที่ 3 ใน review ไม่อยู่ใน 2 dialog นี้ ให้เพิ่ม test ของจุดนั้น
  - ไฟล์: `database_connect_gui.py`, `tests/test_r26_c4_excel_tool_target.py`
  - ทำอะไร: แทน 3 ชุด (`load_excel_for_edit`, `reset_parameter_for_edit`, `run_excel_tool`) ตามลำดับใน design
  - Test: stub GUI + fake dialog; tool ที่ raise → state ทั้ง 5 กลับค่าเดิม, `state` ไม่ถูกเขียนกลับ, `grab_set` ถูกเรียกเมื่อ `winfo_exists()`; tool สำเร็จ → ระหว่างรัน `self.root is dialog`/`self.sql_context is query_text`/state ตามที่ตั้ง, หลังออก state คืน และ `state` ได้ค่าจาก tool; test เดิมของ Edit Job/Edit Script dialog ผ่าน
  - AC: AC-28, AC-29, AC-30 · **opus: ใช้** (nested event loop `wait=True`, `self.root` ที่ handoff ใช้ตรวจ busy)
  - QA: ผ่าน — 1:1 กับโค้ดเดิม 3 จุด, unittest 2777 OK (skip 4, xfail 44), black ผ่าน, Robot T26_3/5 ผ่าน (T21_4/5/6 Robot ล้มจาก Ctrl+Alt บน layout อังกฤษ ไม่เกี่ยวกับ T22)
  - หมายเหตุจากแผนล่วงหน้า: 3 site เหมือนกันทุกบรรทัด (`load_excel_for_edit`, `reset_parameter_for_edit`, `run_excel_tool`); write-back อยู่หลัง `yield` ใน `try`, restore ใน `finally`; `sync()` หลังสลับ root/context ก่อนตั้ง state; `self.root` ต้องสลับจริง (handoff ใช้ตรวจ busy); คงชื่อ closure `sync_edit_parameter_state`, `reset_parameter_for_edit`, `sync_parameter_state`, `run_excel_tool` และห้ามเพิ่ม free variable (test compile_nested ใน test_r15_*); `_excel_tool_target` เป็นเมธอดของคลาส; ทำหลัง T21 ก่อน T26; ผู้ใช้ตัดสิน (2026-12-22): T22 ย้ายแบบ 1:1 ตาม design C4 ไม่ copy `values`; การ copy `values` ก่อนส่ง tool แยกเป็น T31
- [x] T23: attribute นอก `__init__` → default ตั้งแต่สร้าง (C5)
  - ✅ test ล่วงหน้า (สายข้าง): `tests/test_r26_t23_attr_defaults.py` (8 ผ่าน + 5 expectedFailure, ยืนยันล้มที่ assertion) ใช้ไฟล์นี้แทน `test_r26_c5_runtime_state.py`
  - ⚠ AST พบ 40 ตัว (design บอก 39) ล็อกใน `FOUND_OUTSIDE_INIT`; กลุ่ม (ค) ใน test = `{script_groups, _log_lock, _rg_tree}` (`GROUP_C`) ถ้าเพิ่มต้องแก้ test; `EXPECTED_DEFAULTS` 19 ตัวต้องเป็น literal ล้วน; immutable = class attr, list = `_init_runtime_state`; test บังคับ `self._init_runtime_state()` เป็นคำสั่งแรกของ `__init__` (ตอนนี้คำสั่งแรกคือ `_install_native_dialog_guard()`) — widget (`_rg_*`, `_dbg_details_btn` ฯลฯ) ถ้าไม่อยากใส่ default ให้เพิ่ม allowlist ใน test พร้อมเหตุผล; ไม่มี test ตรวจการลบ getattr/hasattr กลุ่ม (ก)
  - ไฟล์: `database_connect_gui.py`, `tests/test_r26_c5_runtime_state.py`
  - ทำอะไร: ตาม design (ก)/(ข)/(ค); ลบ `getattr/hasattr` เฉพาะกลุ่ม (ก)
  - Test: AST หา `self.X =` นอก `__init__` → ทุกชื่ออยู่ใน (ก) class attr, (ข) `_init_runtime_state`, หรือ allowlist (ค) พร้อมเหตุผล; ค่า default เท่ากับ fallback เดิม (hardcode ตาราง); `__init__` เรียก `_init_runtime_state()` ก่อนสร้าง widget (AST); unittest ทั้งชุดผ่าน
  - AC: AC-31, AC-32 · **opus: ใช้** (state ที่ worker/handoff อ่าน, ลำดับ init)
  - QA (2026-12-23): ผ่าน unittest 2790 (OK, skipped=2, expected failures=39), Robot 53/46 ผ่าน/0 fail/7 skip (รันแรกมี T21_4-6 ล้มแบบสุ่มจาก layout แป้นพิมพ์/clipboard ขึ้นกับสภาพเครื่อง รันซ้ำผ่าน), black ผ่าน; แก้ test CtrlAlt ใน test_r26_ctrl_key_characterization.py ให้ใช้ keysym ไม่ใช่ตัวอักษรละติน

### กลุ่ม U — เปลี่ยนสิ่งที่ผู้ใช้เห็น (อนุมัติแล้ว Q1–Q3, Q10)
- [x] T24: ลบ trace `insert_mode` ใน `update_preview` (U4) — QA ผ่าน: diff เหลือแค่ลบ trace+insert_mode ที่ไม่ใช้, suite 2790 OK, black ผ่าน
  - ✅ test ล่วงหน้า (สายข้าง): `tests/test_r26_t11_t12_t24_prewritten.py` (T24: 4 ผ่าน + 2 expectedFailure)
  - ไฟล์: `database_connect_gui.py` (~7025, ~7111), `tests/test_r26_u4_preview.py`
  - Test: AST ของ `update_preview` ไม่อ้าง `insert_mode`/`insert_mode_var`; ไม่มี `insert_mode_var.trace_add` ใน dialog; `insert_and_save_mapping` ยังใช้ `insert_mode_var.get()`
  - AC: AC-48 · opus: ไม่
- [x] T25: ลบ `reset_single_parameter` + ย้าย test ไปเส้นทางจริง (U5)
  - QA 2026-12-23: ลบเมธอดแล้ว ไม่มีผู้เรียกเหลือ, unittest ทั้งชุด Ran 2790 OK (skipped=5, expected failures=37)
  - ✅ สายข้างย้าย test แล้ว (2026-12-22): ทุก test ที่เคยเรียก `reset_single_parameter` ไปทดสอบผ่าน `reset_selected` ของ Reset dialog จริง (`test_r2_reset_parameter_qa.py`, `test_r2_reset_parameter.py` helper `_dialog_reset_column`, `test_r2_auto_where.py`) 125 test ผ่าน; grep ใน tests/ = 0 → T25 เหลือแค่ลบเมธอด + ตรวจ
  - ไฟล์: `database_connect_gui.py`, `tests/test_r2_auto_where.py`, `tests/test_r2_reset_parameter.py`, `tests/test_r2_reset_parameter_qa.py`
  - Test: expected เดิมทุกตัวคงไว้ แต่เรียกผ่าน helper ใน test (`_reset_parameter_value` + `_render_sql_template`); ค้น source/test ไม่พบ `reset_single_parameter`
  - AC: AC-49 · opus: ไม่
- [x] T26: label IN/NOT IN ต่างกัน + ข้ามการผูก Excel เก่าที่ render ไม่ได้ (U3)
  - ⚠ (review ล่วงหน้า 🟡) `tests/test_r2_reset_parameter.py` `_dialog_reset_column` (~665, ใช้ใน `test_r2_auto_where.py` ด้วย) exec ฟังก์ชันย่อยของ `show_reset_parameter_dialog` ด้วยรายการตัวแปรที่เขียนตายตัว — ถ้าเพิ่มตัวแปร/ชื่อใหม่ (เช่น `LABEL_IN`, `_drop_unrenderable_in_bindings`) ต้องเพิ่มในรายการนี้ด้วย ไม่งั้น ~125 test ล้มด้วย NameError (ใช้กับ T21 ด้วยถ้าแตะฟังก์ชันเหล่านี้)
  - ✅ test ล่วงหน้า (สายข้าง): `tests/test_r26_u3_in_labels.py` 4 ผ่าน + 7 expectedFailure; สมมติ (ปรับที่ค่าคงที่ต้นไฟล์ได้): label `IN {col}`/`NOT IN {col}`, ข้อความเตือนมี "ข้ามการผูก Excel เดิม" + `'IN acc'` 1 บรรทัดต่อ key, `_drop_unrenderable_in_bindings(template, values) -> (kept, skipped_keys)`, `_excel_state_for_editing`; ยังไม่ยืนยันว่า expectedFailure ล้มที่ assertion (ไม่ใช่ setup) — developer ต้องเช็กตอนลบ decorator
  - ไฟล์: `database_connect_gui.py` (`column_label` ใน `show_reset_parameter_dialog`, `_drop_unrenderable_in_bindings`, `_excel_state_for_editing`, 3 จุดเรียก), `tests/test_r26_u3_in_labels.py`
  - Test: template มีทั้ง `acc IN` และ `acc NOT IN` → label `IN acc` ≠ `NOT IN acc` (ดึง `column_label` ด้วย AST/exec หรือแยกเป็นฟังก์ชันที่ test ได้); job เก่า `{"IN acc": ...}` + template มีแต่ `acc NOT IN (...)` → โหลดไม่ raise, binding ถูกตัด, `_log_line` ได้ข้อความเตือน 1 บรรทัด, editor ได้ query เดิม; binding ที่ render ได้ไม่ถูกตัด; test_r25_t5_qa_extra ผ่าน
  - AC: AC-45, AC-46 · opus: ไม่
  - หมายเหตุ Robot (07_round26.robot): R26_T26_1/2/4 pending (Edit Job + Edit Script), R26_T26_3/5 ต้องคงผ่าน; บรรทัดเตือน "ข้ามการผูก Excel เดิม" ต้องเขียนลง Execution Logs ตอน**เปิด** dialog (ตอนเรียก `_excel_state_for_editing`) ไม่ใช่ตอน Save และห้าม raise; หลังผ่านให้ลบ tag `round26-pending`/`pending-T26`
  - QA: ผ่าน — unittest 2790 OK (skip 5, xfail 29), test_r26_u3_in_labels 16 ผ่าน (เพิ่ม 4: stale NOT IN, ไม่มี results_text, เขียนลง results_text, _apply_job_excel_state); หมายเหตุ: `_apply_job_excel_state` ไม่มีผู้เรียกในโค้ดแอป (เรียกจาก test_r2_reset_parameter_qa เท่านั้น)
- [x] T27: `save_table_mappings` คืน bool + ซ่อน "📌 Mapping saved" เมื่อไม่สำเร็จ (U2)
  - ✅ test ล่วงหน้า (สายข้าง): `tests/test_r26_u2_mapping_saved.py` 5 ผ่าน + 6 expectedFailure (`save_table_mappings` คืน bool; save ล้มไม่มี "Mapping saved" แต่ยังมี "✅ Inserted")
  - ไฟล์: `database_connect_gui.py`, `tests/test_r26_u2_mapping_saved.py`
  - Test: unreadable-block → False ไม่เขียนไฟล์; `write_json_atomic` raise → False; สำเร็จ (temp dir) → True; `insert_and_save_mapping` (stub widgets) ข้อความ success มี/ไม่มี "📌 Mapping saved" ตามผล
  - AC: AC-44 · opus: ไม่
  - ✅ QA: unittest ทั้งชุด 2794 OK (skipped=5, expected failures=24); test_r26_u2 10 ผ่าน; ข้อความสำเร็จเดิมไม่เปลี่ยน
- [x] T28: `print` บน main thread/ระดับโมดูล → Execution Logs (U1a)
  - QA T28: ผ่าน — unittest 2800 tests OK (skipped=5, expected failures=15 ทั้งหมด T29/T30/T31); diff review ไม่พบรหัสผ่าน/full path/SQL ใน logs, ทุกจุด `_log_line` เป็น main thread
  - ✅ test ล่วงหน้าความปลอดภัย (สายข้าง): `tests/test_r26_u1_redaction.py` (45: 27 ผ่าน, 16 xfail `# T28:`/`# T29:`, 2 skip = ช่องโหว่ที่รู้แล้ว) — สมมติฐาน: มี `log_note(line)` ระดับโมดูล ใช้ `_suppressed_log_sink`, fallback → logging เมื่อ sink raise TclError, จาก worker ไม่เรียก sink; ข้อความ error ไฟล์ log มีแค่ basename
  - 🟠 พบ: `on_query_error_enhanced` (~7908) print `Error in error handler: {e}` ไม่ผ่าน `redact_secrets` + `traceback.print_exc()` → URL/รหัสผ่านออก console ดิบ ต้องแก้ใน T28 (redact + traceback → logging)
  - ⚠ test เดิมที่จะแดงหลัง T28/T29 ต้องแก้ตาม design U1: `test_r13_tables_and_patterns.py::WorkerLogErrorTests` (`assert_logged`), `test_r14_run_redaction.py` (`test_ac2_debug_prints_masked`, `test_ac3_*`, `StopCancelErrorTests`), `_print` ใน `test_r11`/`_TablesBase`
  - ไฟล์: `database_connect_gui.py` (`log_note`, `_log_line` + จุด print บน main thread), test ที่ assert ว่า "ต้อง print" (เช่น `tests/test_r7_console_print.py`, `tests/test_r8_load_jobs_writeback.py`), `tests/test_r26_u1_logs.py`
  - Test: save profile/mapping/app setting ถูกปฏิเสธ → ข้อความเดิมอยู่ใน `results_text` (stub) และไม่มีอะไรออก stdout; ไม่มี `results_text` → ไป `logging` ไม่ raise; debug-mode Excel lines ออกเฉพาะเมื่อ `debug_mode` เปิด; ไม่มีรหัสผ่านในข้อความ (เทียบ test redaction เดิม)
  - AC: AC-43 (ส่วน main thread) · opus: ไม่
  - แผนล่วงหน้า (refactorer, อ่านอย่างเดียว): `C:\Users\sarawut.s\AppData\Local\Temp\claude\s\401249158201\scratchpad\t28_t29_map.md` — 63 call (print 62 + `traceback.print_exc` 1; ไฟล์หลัก 62, `handoff_gui` 1); T28 34 จุด, T29 29 จุด
  - หัวหน้าตัดสิน (เรื่องเทคนิค): จุดที่รันบน main แต่อยู่ใน T29 (stop/cancel, busy check, run lock refresh) ใช้ `_log_line`; poll ทุก 300 ms และ auto-sync timer ลง logging อย่างเดียว (กันท่วม Execution Logs); `log_note` ใช้ระดับ WARNING; `_write_run_log`/`_init_run_log` ลง logging อย่างเดียว (กัน deadlock `_log_lock`); worker เรียก `_log_on_main_thread` ตรงๆ และใช้ `credentials[1]` ห้าม `.get()`; ตรวจว่า `preserve_unreadable_file` ถูกเรียกจาก worker ไหม
  - ผู้ใช้ตัดสิน (2026-12-23): (ก) ข้อความที่ย้ายไป Execution Logs/run log แสดงแค่ basename ไม่ใช่ path เต็ม (ข) ยอมให้บรรทัด `[Excel Parameter Debug]` (เฉพาะ debug_mode, ไม่มีค่าข้อมูล) ลง Execution Logs และ run log
- [x] T29: `print` ใน worker thread → Execution Logs / ลบ debug print + AST no-print (U1b)
  - QA T29: ผ่าน — unittest 2800 OK (skipped=5, expected failures=7 เหลือ T30/T31) + test เพิ่ม `tests/test_r26_t29_worker_tables.py` 3 ตัวผ่าน; design U1 ให้ลบ debug block จริง, Tables progress -> `_log_on_main_thread` ตรง design; worker ไม่แตะ widget, รหัสผ่านจาก `credentials[1]`, traceback -> logging
  - ✅ test ล่วงหน้า: `tests/test_r26_u1_redaction.py` (`QueryDebugBlockTests` 4 xfail, `ListTablesRedactionTests` 2 xfail) — test เรียก `_execute_query_background(sql, dialog, engine=, debug_mode=, password=)` ตาม signature ปัจจุบัน; ข้อความ "ERROR getting database list" ต้องคงไว้
  - ✅ test ล่วงหน้า (สายข้าง): `tests/test_r26_u1_logs.py` มีเฉพาะ AST no-print (expectedFailure "T29: ...") ตอนนี้ 62 จุด (main 61, `handoff_gui.py` 1); test worker/`root.after`/redaction ยังต้องเขียนเพิ่มใน T28/T29 ในไฟล์เดียวกัน
  - ไฟล์: `database_connect_gui.py` (`_execute_query_background`, `fetch_tables_in_background`, run log, stop/cancel, busy check, run lock refresh), test capture print ที่เกี่ยว (test_r11/13/14/15, test_run_engine*, test_run_lock, test_running_banner, test_bugfix_h1/m3, test_review_suggestions_w), `tests/test_r26_u1_logs.py`
  - ทำอะไร: ระบุ thread ของแต่ละจุดก่อนแก้; worker ใช้ `_log_on_main_thread` เท่านั้น ห้ามแตะ widget/`tk.Variable`; traceback → `logging`; คง `redact_secrets` ทุกจุด
  - Test: worker ส่งบรรทัดผ่าน `root.after(0, _handoff_log, line)` (ตรวจ stub `root.after`) ไม่เรียก widget ตรงจาก worker; debug mode ไม่มี print และไม่มีบรรทัด DEBUG ใหม่; AST: ไม่มี `print(` ใน `database_connect_gui.py`, `sql_classify.py`, `sql_reset.py`, `ui_theme.py` (allowlist ว่างหรือระบุชื่อ); test redaction เดิมผ่าน (ตรวจข้อความใน log แทน stdout)
  - AC: AC-43 · **opus: ใช้** (worker thread → main loop)

### นอก spec เดิม — ผู้ใช้อนุมัติเพิ่ม 2026-12-22
- [x] T30: `insert_and_save_mapping` ใช้ค่าเป็น regex replacement ตรงๆ (`pattern.sub(new_expr, ...)`, `rf"\1 = {value}"`)
  - ปัญหา: ค่าที่มี `\` (MySQL escape `\\`), `\1`, `\g<...>` ถูกตีความเป็น backreference → SQL ผิด หรือ `re.error`
  - ทำอะไร: ใช้ฟังก์ชันเป็น replacement (`lambda m: ...`) หรือ escape ค่า; ผลลัพธ์สำหรับค่าที่ไม่มี `\` ต้องเท่าเดิมทุกตัวอักษร
  - Test (เขียนให้ fail ก่อนแก้): ค่า `a\\b`, `\1`, `\g<0>`, ค่าปกติ (ผลเดิม) ทั้ง MySQL / Oracle / PostgreSQL / SQL Server
  - ✅ debugger เขียน test แล้ว: `tests/test_r26_t30_mapping_regex.py` (9 test, 5 เป็น `expectedFailure` "T30: remove expectedFailure after fix") — หลังแก้ต้องลบ `expectedFailure` ทั้ง 5 จุด
  - สาเหตุราก: closure `insert_and_save_mapping` ใน `show_enhanced_table_data_selection_dialog`: `pattern_with_cond.sub(new_expr, ...)` และ `pattern_bare.sub(rf"\1 = {value}" / rf"\1 in (...)", ...)`
  - วิธีแก้: `pattern_with_cond.sub(lambda m: new_expr, current_sql, count=1)` และ `pattern_bare.sub(lambda m: m.group(1) + suffix, current_sql, count=1)` (`suffix` = `f" = {...}"` / `f" in (...)"`); จุด `re.sub` อื่นในไฟล์ตรวจแล้วปลอดภัย
  - opus: ไม่
  - QA T30: ผ่าน — unittest 2803 OK (skipped=5, expected failures=2 เหลือ T31) + เพิ่ม 4 test (`MappingAllShapesLiteral`) ครบ 3 รูปแบบ x 4 DB x ค่า `a\b`/`\1`/`\g<0>`/`C:\dir`/UNC; diff ถูกต้อง (group(1), count=1, flags เดิม); `re.subn` ~12546 ใช้ lambda ปลอดภัย

- [x] T31: copy `values` ก่อนส่งให้ Excel tool (แยกจาก T22 ตามที่ผู้ใช้ตัดสิน)
  - ไฟล์: `database_connect_gui.py` (`_excel_tool_target`), test ใหม่
  - ทำอะไร: ส่ง `dict(values)` ให้ tool แทน dict ของ dialog เพื่อไม่ให้ค่าที่ tool แก้ครึ่งทางแล้ว raise รั่วเข้า state ของ dialog; กรณีสำเร็จผลเท่าเดิม
  - Test: tool แก้ in-place แล้ว raise → state ของ dialog ไม่เปลี่ยน; กรณีปกติ write-back เท่าเดิม
  - ทำหลัง T22 · opus: ไม่
  - ✅ test ล่วงหน้า: `tests/test_r26_t31_values_copy.py` (8 test: ผ่าน 6, xfail 2 ล้มที่ assertion จริง) ขับผ่านปุ่มจริงของ Edit Job/Edit Group Script; import helper จาก `test_r26_c4_excel_tool_target_characterization` (ถ้า T22 เปลี่ยนชื่อ helper ต้องแก้ import); write-back ตอนสำเร็จต้องเท่าเดิม; หลังแก้ถอด `@unittest.expectedFailure`
  - QA T31: ผ่าน — unittest 2810 OK (skipped=5, expected failures=0); `dict(state["values"])` ถูกต้อง write-back เดิม; แก้ test_r26_c4 บรรทัด 98 เป็น assertEqual+assertIsNot และเพิ่ม 3 test (in-place แล้ว raise, in-place update สำเร็จ, key อื่นของ state ไม่เปลี่ยน)

- [x] T32: `_file_error_text` ต้องไม่ปล่อย path เต็ม (ผล security-auditor 🟡1; ผู้ใช้อนุมัติ 2026-12-23 "ทำ")
  - developer: เพิ่ม `_PATH_IN_TEXT_RE` + `_strip_paths` ใช้กับ branch ที่ไม่มี filename; test ใหม่ tests/test_r26_t32_file_error_path.py (รอ qa-tester)
  - ปัญหา: OSError ที่ไม่มี `filename`/`strerror` หรือ error ชนิดอื่นที่ข้อความมี path ตกไป `redact_secrets(str(e))` แล้ว path เต็มหลุดลง Execution Logs/run log
  - แก้: ใน branch นั้นแทนข้อความที่หน้าตาเป็น path (Windows `X:\...`, UNC `\\server\...`, POSIX `/...`) ด้วย basename; ไม่เปลี่ยนผลของ OSError ปกติที่มี filename
  - test: OSError("C:\\Users\\bob\\OneDrive\\x.json broke") → ไม่มี "C:\\Users"; UNC; ValueError ที่มี path; ข้อความไม่มี path → เท่าเดิม
  - developer (รอบแก้): ตัดบรรทัด `reason = ...` เป็นหลายบรรทัด (≤95) ไม่เปลี่ยน logic รอ qa-tester ซ้ำ
  - QA T32: ไม่ผ่าน (คง [~]) — พฤติกรรมถูกต้อง (เพิ่ม 8 test ใน test_r26_t32 รวม 18 ผ่านหมด) แต่บรรทัด 177 ของ database_connect_gui.py (`reason = error.strerror or _strip_paths(...) or type(error).__name__`) ยาว 99 > 95 ทำให้ test_r13 `test_ac9_redact_lines_short_and_module_import` และ test_r14 `test_redact_lines_at_most_95` fail; ต้องตัดบรรทัดให้ ≤95
  - QA T32 รอบ 2: ผ่าน — unittest 2828 OK (skipped=5); `import database_connect_gui` ไม่ error; ตัดบรรทัดแล้ว logic เท่าเดิม test_r13/test_r14 ผ่าน; ข้อสังเกตเล็กน้อย (path ลงท้าย `\`, `~/`, relative path) ผู้ใช้ตัดสินปล่อยไว้ 2026-12-23
- [x] T33: run log ของ Tables เก็บแค่ชนิด + รหัส error (ผล security-auditor 🟡2; ผู้ใช้อนุมัติ 2026-12-23 "ทำ")
  - `fetch_tables_in_background` → `log_error`: บรรทัดที่ไป `_log_on_main_thread` (Execution Logs + run log) ใช้ `_error_log_summary(e, credentials[1])` แบบเดียวกับ Run Script (~10465) แทนข้อความเต็ม; ข้อความเต็มที่ redact แล้ว + traceback ไป `logging` อย่างเดียว
  - บรรทัด progress (ชื่อ database/schema, จำนวน) คงเดิม
  - ปรับ test ของ T29 (test_r26_t29_worker_tables, test_r11, test_r13) ให้ตรวจ summary ใน results_text และข้อความเต็มใน logging โดยไม่ลดการตรวจ no-leak
  - developer: log_error(prefix, exc) ใช้ _error_log_summary; ปรับ test r11/r13/t29 + เพิ่ม test_r26_t33_tables_error_summary.py (รอ qa-tester)
  - QA T33: ผ่าน — unittest 2833 OK (skipped=5), import ไม่ error; เพิ่ม 2 test (ORA code + path + รหัสผ่านพิเศษ, sqlstate) ใน test_r26_t33 รวม 5 ผ่าน; ไม่มี Robot case ที่ assert ข้อความ error ของ Tables

### จาก review Round 26 — ผู้ใช้อนุมัติ 2026-12-24 "ทำเลย" (🟡1, 🟡2 ใน docs/review.md)
- [x] T34: `_PATH_IN_TEXT_RE` รับ path รูป repr (ตัวคั่น `\\` คู่) เช่น `shutil.SameFileError`, `shutil.Error`, `KeyError(path)`
  - ไฟล์: `database_connect_gui.py` (`_PATH_IN_TEXT_RE`/`_strip_paths`), `tests/test_r26_t32_file_error_path.py`
  - test: repr ของ path Windows/UNC (`'C:\\\\Users\\\\bob\\\\x.json'`) → เหลือ basename; test T32 เดิมผ่านเท่าเดิม; ข้อความไม่มี path ไม่เปลี่ยน
  - developer: ตัวคั่น `\\+` แทน `\` เดี่ยว (drive + UNC), split basename ด้วย `[\\/]+`; เพิ่ม 4 test ใน test_r26_t32 (รอ qa-tester)
  - QA T34: ผ่าน — unittest 2841 OK (skipped=5), import ไม่ error; เพิ่ม 4 test ขอบ (KeyError tuple 2 path, shutil.Error list, `\\d+`/`a\\nb` ไม่ถูกตัด, path ตามด้วย `'`/`,`) ใน test_r26_t32 รวม 26 ผ่าน
- [x] T35: ข้อความที่เกิดตอนเปิดโปรแกรมก่อนสร้าง `results_text` (`load_profiles`, `load_jobs`, `load_table_mappings` ~3007–3045) ต้องขึ้น Execution Logs [USER-VISIBLE อนุมัติแล้ว]
  - แนวทาง: `_log_line` ตอนที่ยังไม่มี `results_text` → เก็บลง buffer (ยังส่ง logging เหมือนเดิม) แล้ว flush ลง Execution Logs ตามลำดับทันทีหลังสร้าง `results_text`; main thread เท่านั้น
  - test: ข้อความ "Cannot write migrated jobs back" ที่เกิดตอน init ปรากฏใน results_text หลังสร้างเสร็จ ลำดับคงเดิม ไม่ซ้ำ; ไม่มีข้อความ → ไม่มีอะไรเพิ่ม; no-leak เท่าเดิม
  - developer: `_log_line` เก็บลง `_startup_log_buffer` ถ้ายังไม่มี `results_text`; `_flush_startup_logs()` เรียกหลัง `_install_run_log_hook()` ใน `__init__`; test `tests/test_r26_t35_startup_logs.py` (รอ qa-tester)
  - developer รอบ 1 แก้: `_flush_startup_logs` ไม่ assign attribute แล้ว (copy list จาก `__dict__` + `.clear()` ในที่เดิม) รอ qa-tester
  - QA T35 (รอบก่อน): [!] unittest 2848 test, fail 1: test_r26_t23_attr_defaults::test_scan_finds_only_known_names_plus_new_ones_never_fewer_than_group_c (พบ `_startup_log_buffer` ถูก assign นอก __init__/_init_runtime_state ที่ `_flush_startup_logs` บรรทัด `self._startup_log_buffer = []`). อื่นๆ ผ่าน 7 test T35 ผ่าน
  - QA T35 รอบ 2: ผ่าน unittest 2848 test OK (skipped=5), import ok; _flush_startup_logs ไม่ assign buffer ใหม่ (copy + clear, FIFO, flush ซ้ำไม่เพิ่ม), ไม่แก้ allowlist T23

### Checklist AC → Task
AC-1,2 T1 · AC-3,4 T9 · AC-5,6 T10 · AC-7 T11 · AC-8,9 T12 · AC-10 T13 · AC-11 T2 · AC-12 T4 · AC-13 T3 · AC-14 T4 · AC-15,16 T5 · AC-17 T6 · AC-18,19 T7 · AC-20 T8 · AC-21 T18 · AC-22 T16,T18 · AC-23 T16,T17,T19 · AC-24 T17 · AC-25 T19 (+build) · AC-26 T20,T21 · AC-27 T20,T21 · AC-28–30 T22 · AC-31,32 T23 · AC-33–39 Round 27 · AC-40–42 T14,T15 · AC-43 T28,T29 · AC-44 T27 · AC-45,46 T26 · AC-47 ไม่ใช้ (Q1) · AC-48 T24 · AC-49 T25 · AC-50,51 T13 (+design.md)
