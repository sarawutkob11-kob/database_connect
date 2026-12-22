# Design — database_connect_gui

> งานที่เสร็จแล้ว (Round 1–24) ถูกลบออกจากไฟล์นี้เพื่อลด token ตามคำสั่งผู้ใช้ — ดูย้อนหลังได้จาก git history (Round 1–15: `git show ef6d896:docs/<file>`, Round 16: `git show 1373c92:docs/<file>`, Round 17: `git show b790c74:docs/<file>`, Round 18: `git show 356eab5:docs/<file>`, Round 19: `git show ce76624:docs/<file>`, Round 20–21: `git show 5604d6e:docs/<file>`; Round 24: `git show 2dbef2a:docs/<file>`; Refactor handoff glue: `git show 394427a:docs/<file>`)

## ข้อจำกัดที่รู้แล้ว — การแยก/จำแนก SQL (หลัง Round 24)

เคสต่อไปนี้ยังนับเป็น 1 statement จึงไม่ถูกปฏิเสธโดย guard หลายคำสั่ง:
- Oracle block ตามด้วยคำสั่งอื่นโดยไม่มี `/` เช่น `BEGIN NULL; END; DELETE FROM t`
- PG function ที่ body เป็น `'...'` หรือ `BEGIN ATOMIC`; PG shell type `CREATE TYPE x;`
- Oracle `CREATE TYPE t AS OBJECT (...); DELETE FROM x;` (ตาม golden AC-6)
- `_is_procedural` ยังไม่ส่ง `head` → PG `CREATE TYPE ... AS ENUM` ถูกมองเป็น procedural ใน path นั้น
- (Round 25 T3) การตัดสินว่า statement เป็น block ใช้ "marker" ที่เห็นมาแล้วใน statement (`_note_body_marker`): trigger เป็น block เมื่อมี BEGIN/DECLARE/COMPOUND; FUNCTION/PROCEDURE เมื่อมี BEGIN/DECLARE หรือ AS/IS ที่ depth 0; `CREATE TYPE` ที่มี `AS`/`FROM` แต่ไม่มี OBJECT/VARRAY/VARYING/UNDER/BODY/TABLE OF ถือเป็นแบบ SQL Server (จบที่ `;`); `BEGIN ISOLATION|READ|DEFERRABLE|NOT ...` และ `DECLARE x CURSOR` ไม่ใช่ block. ยังจำกัด: PG `CREATE FUNCTION ... AS '...' LANGUAGE sql;` (body เป็น string ธรรมดา) ยังเป็น block; T-SQL trigger/procedure ที่ไม่มี BEGIN แต่มีหลายคำสั่งหลัง `AS` ถูกแยกที่ `;` แรก
- `WITH` ที่มี DML ใน CTE (`(DELETE|UPDATE|INSERT|MERGE ...)`) จัดเป็น DATA_CHANGE; `EXPLAIN (... ANALYZE ...)` จัดเป็น UNKNOWN เหมือน `EXPLAIN ANALYZE` (ไม่ใช่ READ_ONLY → ขึ้นหน้ายืนยันและไป path ที่ commit); ถ้า ANALYZE อยู่หลังวงเล็บ option แรกที่ไม่ใช่ option list (เช่นชื่อคอลัมน์) ไม่นับ
- q-quote (`q'<c>...<c>'`) ถือเป็น q-quote เฉพาะเมื่อหาตัวปิดเจอ ไม่งั้นอ่านแบบคำ + string ปกติ

## Connection string (`get_connection_string` / `_render_db_url`)

- สร้างด้วย `sqlalchemy.engine.URL.create` (user/password/host/database ถูก percent-encode).
- **Port ว่าง:** ไม่ใส่ port ใน URL (driver ใช้ default) — เดิมได้ `host:` ซึ่งพัง. Port ไม่ใช่ตัวเลข → `ValueError("Port must be a number")` ก่อนสร้าง engine (ทุก caller อยู่ใน try).
- **Password `None`:** ผ่านโดยไม่ error (URL ไม่มี password) — เดิม `quote_plus(None)` ล้ม. ช่อง PASSWORD ในฟอร์มไม่มีค่าเริ่มต้น (ว่าง); `connect_database` ยังบังคับให้กรอกครบก่อน connect.
- **Host ที่มี `:port` ปน:** Oracle/PostgreSQL/MySQL ใช้ `_host_without_port`: ตัดเฉพาะเมื่อ host มี `:` เพียงตัวเดียว (PostgreSQL/MySQL ต้องมีค่าในช่อง Port ด้วย; Oracle ตัดเสมอ). IPv6 เช่น `::1` ไม่ถูกตัด; `[ipv6]` / `[ipv6]:port` ถอดวงเล็บและ port ออกทุก db type ที่ใช้ helper นี้ ไม่ว่าช่อง Port จะมีค่าหรือไม่ (`URL.create` ใส่วงเล็บให้เอง). Port ช่องแยกมีค่าเหนือกว่า port ใน host เสมอ.

## ข้อมูลผิดรูปจากไฟล์ JSON

- Script Group ที่ใช้ได้ (`_is_usable_group`): dict, `name` เป็น str, `scripts` (ถ้ามี) เป็น list ของ dict. ที่เหลือไม่แสดง/ไม่รัน/ไม่นับตอนชนชื่อ แต่ `save_script_groups` เขียนกลับตามเดิม (`_group_for_disk`).

## Live contract — Planning Progress handoff

ใช้ร่วมกับฝั่ง Planning Progress; แก้ข้อใดต้องแก้ทั้งสองฝั่ง. โค้ด: `handoff_protocol.py` (validate/resolve/ACK, pure), `handoff_windows.py` (named pipe server + reference client), `handoff_gui.py` (`HandoffGlueMixin`: poll/apply/ACK log บน main thread; คลาสหลักต้องมี hook `_native_dialog_open` และ `_handoff_usable_groups` — mixin ไม่มี default).

- **ชื่อ pipe:** `\\.\pipe\OFSAA_DatabaseConnector_Handoff_v1_<user SID>_<session id>` (`handoff_windows.pipe_name`).
- **Pipe:** `PIPE_TYPE_MESSAGE | PIPE_READMODE_MESSAGE`, `FILE_FLAG_FIRST_PIPE_INSTANCE`, `PIPE_REJECT_REMOTE_CLIENTS`, `nMaxInstances=1`; protected DACL `O:<SID>D:P(D;;GA;;;NU)(A;;GA;;;<SID>)`. ชื่อถูกจอง → Connector ปิด handoff (fail closed) แต่แอปทำงานต่อ.
- **Client ก่อนส่ง:** owner SID ของ pipe (`GetSecurityInfo`) = SID ตัวเอง และ `GetNamedPipeServerSessionId` = session ตัวเอง; ไม่ตรง → ไม่ส่ง. `ERROR_PIPE_BUSY` (231) → `WaitNamedPipeW` แล้วลองใหม่; `ERROR_FILE_NOT_FOUND` (2) → ไม่มี Connector ทำงาน (Planning Progress เปิด launcher จาก `connector_path` ใน `config.toml` ของตัวเอง ไม่มี/ไม่พบ → บอกผู้ใช้เปิดเอง).
- **หนึ่ง connection = หนึ่ง request + หนึ่ง ACK** (message ละหนึ่ง) แล้วปิด.
- **Request:** JSON UTF-8 ≤ 64 KiB, field ที่ต้องมี: `version` = `1`, `request_id` (`[A-Za-z0-9_-]{1,64}`), `profile_name`, `group_name`; `script_name` เป็น optional (ไม่ส่ง = เลือกแค่ Group). ค่า `profile_name`/`group_name`/`script_name` เป็น str 1–256 ตัว (ไม่ว่าง/ไม่ใช่ whitespace ล้วน, ไม่มี control char, เทียบ exact ไม่ strip). field อื่น, key ซ้ำ, NaN → `invalid`. ไม่มี SQL/credentials/connection details/flag สั่งรัน.
- **ACK:** `{"request_id": <id|null>, "status": <s>}` โดย `s` ∈ `ok` / `not_found` / `ambiguous` / `profile_mismatch` / `invalid` / `busy`. `profile_mismatch` = ไม่รู้จัก Profile นี้ใน Connector (ไม่ใช่ "ไม่ตรงกับปัจจุบัน"). `request_id: null` เมื่ออ่าน id ที่ถูกรูปแบบไม่ได้ (JSON เสีย, id ผิด, > 64 KiB) ⇒ ไม่มีการ apply เสมอ. ไม่มีผล execution ใน ACK.
- **เวลา:** server ตอบภายใน 2 วินาที (`ACK_TIMEOUT_SECONDS`); main thread เริ่ม apply ได้เมื่อเหลือ ≥ 0.25 วินาที มิฉะนั้น `busy` โดยไม่เปลี่ยนอะไร; เมื่อเริ่ม apply แล้ว รอผลจริงได้ถึง 3.5 วินาที (2 + `APPLY_GRACE_SECONDS` 1.5); ยังไม่เสร็จ → **ไม่ส่ง ACK** แล้วปิด — client ถือว่าผลไม่ทราบ (ไม่ใช่ `busy`). Client ACK timeout 5 วินาที.
- **`busy`** = ไม่มี Group/Script ถูกเลือก: Connector `_is_busy()` (มีงานรัน), มี modal grab/native dialog, `self.root` ถูกสลับเป็น dialog, queue เต็ม, หมดเวลา, handler error ที่ไม่คาด, หรือ **สลับ Profile ล้มเหลว**. กรณีสลับ Profile ล้มเหลว Connector คืนค่า field/Profile เดิม แต่ connection เดิมอาจถูกปิดไปแล้ว หรืออาจถูกปิดภายหลัง (deferred reset ที่ค้างอยู่เมื่อ restore ล้มเหลว — fail-safe ปล่อยให้ทำงาน) (Not Connected) — ผู้ใช้ต้อง Connect ใหม่เอง; client retry ได้ (ไม่มีอะไรถูกเลือก) แต่ต้องไม่ถือว่า connection เดิมยังอยู่. กรณีอื่นของ `busy` ไม่แตะ Profile/connection.
- **`not_found`** = ไม่พบ Group/Script ใน Profile ที่ขอ (ชื่อ Profile ที่รู้จักแล้ว) หรือเลือกใน Script Groups ไม่สำเร็จ (กรณีหลังนี้ Profile อาจถูกสลับไปแล้ว — log ระบุ "สลับเป็น Profile '<ชื่อ>' แล้ว" ด้วย).
- **Preselect เท่านั้น:** เปิด Script Groups, เลือก Group (+ Script ถ้าส่งมา), SQL preview แสดง, focus ที่ scripts listbox (ไม่ใช่ `▶ Run Script`), ยกหน้าต่างหลักเดิม. ไม่รัน SQL ไม่ connect.
- **สลับ Profile (Round 23):** `profile_name` ที่รู้จักและ ≠ Profile ปัจจุบัน → Connector สลับให้เหมือนผู้ใช้เลือกเอง (ปิด connection เดิม, Not Connected, ล้าง Excel/parameters) แล้ว preselect; ผู้ใช้กด Connect เอง. ไม่รู้จัก Profile → `profile_mismatch` (ไม่แตะอะไร). ก่อนสลับเก็บ snapshot field + SQL + Excel session (loaded_excel_data, parameter values, rendered SQL, sql_template, selected values); ล้มเหลว → คืน field/SQL/Excel + Profile เดิม (SQL box เป็น state disabled ก็คืนได้) (คืนไม่ได้ → เคลียร์การเลือก Profile + log เตือน).
- **D4:** identity = Profile + Group + Script name (exact); ไม่พบ → `not_found`, ชื่อซ้ำ → `ambiguous`; ไม่เดา, ไม่มี stable ID — rename ต้องแก้ mapping ฝั่ง Planning Progress.
- **Log:** request_id + status + ข้อความคงที่; ชื่อเดียวที่อาจอยู่ใน log คือ **ชื่อ Profile ที่สลับไป/คืนค่า** (`_HANDOFF_SWITCHED`, `_HANDOFF_RESTORED`, `_HANDOFF_SWITCH_FAILED*`, `_HANDOFF_NOT_FOUND_SWITCHED`); ไม่มีชื่อ Group/Script, SQL หรือ payload. Error ที่ไม่คาดใน poll/apply ลง log ผ่าน `_handoff_log` เป็นชื่อ exception เท่านั้น (ไม่ใช้ `print`). `HandoffPipeServer.stop()` บล็อกสูงสุด `STOP_TIMEOUT_SECONDS` (2 วินาที) เฉพาะกรณี worker ค้างใน I/O ปกติคืนทันที.
- **Error ที่กลืนโดยตั้งใจ:** `log_suppressed(context, exc)` (module-level) เขียนบรรทัดเดียว `⚠ <context>: <ExceptionName>` (ไม่มี `str(exc)`) ลง result pane (main thread) หรือ `logging` (thread อื่น) — ใช้กับ `engine.dispose()` และขั้น clean cell ตอน export; `except Exception: pass` ที่เหลือเป็น UI/clipboard/cleanup ที่เงียบโดยตั้งใจและมี comment.

## พฤติกรรมที่บันทึกไว้ ไม่แก้ (Round 26)

- **AC-50 `strip_sql_terminator` กับ Oracle `CREATE FUNCTION … USING impl_t;` / trigger `… CALL p(...);`:** ปัจจุบันตัด `;` ท้ายออก (ก่อน Round 25 คงไว้) เพราะไม่มี BEGIN/DECLARE และ `AS/IS` ที่ depth 0 จึงไม่ถือเป็น PL/SQL block. ยังไม่ได้ยืนยันกับ Oracle จริงว่า driver ต้องการ `;` หรือไม่ — ตัดสินใจ (Q9) คงพฤติกรรมนี้ไว้; ถ้าผู้ใช้พบ ORA error กับคำสั่งรูปนี้ ให้เปิดงานใหม่พร้อมผลจาก Oracle จริง.
- **AC-51 `pick_in_list_choice` กับคอลัมน์ `t."Acc"`:** เทียบด้วย `strip('"')` ทั้งก้อนแล้ว `split(".")[-1]` → `t."Acc"` ได้ `"acc` ซึ่งไม่ตรงกับคอลัมน์ Excel `acc` จึงไม่เลือกให้อัตโนมัติ (ผู้ใช้เลือกเองใน combobox ได้). คงพฤติกรรมเดิม; มี characterization test ล็อกไว้ (T13).

## Round 26 — เคลียร์รายการเปิดใน review (A, B, C, E, U; D เลื่อนไป Round 27)

### แนวทาง
- ทุกข้อเป็นการแก้เฉพาะจุด ยึด `CLAUDE_CODE_FIX_PLAN.md` (ไม่เปลี่ยนผลที่ผู้ใช้เห็น) ยกเว้น B7, C3 (Alt), U1–U3 ที่ผู้ใช้อนุมัติแล้ว.
- ลำดับ: A1 → B1–B7 → A2–A6 → E1 (black) → C (snapshot → C2-SQL → C1 → C2-UI → C3 → C4 → C5) → U.
- **สลับ C1/C2 บางส่วน (เหตุผล):** กลุ่ม SQL reset ใช้ `_scan_sql`, `_sql_where_layout`, `_where_main_command`, `_is_plsql_block` ซึ่งเป็นฟังก์ชันระดับโมดูลในไฟล์หลัก. `sql_reset.py` ห้าม import `database_connect_gui` (circular และตอนรันเป็น script/exe ไฟล์หลักคือ `__main__` → import ซ้ำทั้งไฟล์ สร้าง state ซ้อน) จึงต้องแยกโมดูล SQL (`sql_classify.py`) ก่อน แล้ว `sql_reset.py` import จากโมดูลนั้น.

### ไฟล์/โมดูลใหม่ (PyInstaller)
| ไฟล์ | หน้าที่ | import โดย |
|---|---|---|
| `sql_classify.py` | `SqlRisk`, `_SQL_RISK_ORDER`, `SqlAssessment`, scanner/split/classify (`_SQL_*` regex/sets, `_mark_oracle_slash_lines`, `_oracle_q_quote_end`, `_scan_sql`, `_detect_sql_placeholders`, `_is_pg_create_type`, `_sql_statement_head`, `_note_body_marker`, `_sql_body_marks`, `_begins_transaction`, `_is_plsql_block`, `_iter_sql_statements`, `split_sql_statements`, `_explain_option_analyze`, `_classify_sql_statement`, `strip_sql_terminator`, `changes_session_state`, `assess_sql`) และ Auto WHERE layout (`_WHERE_*`, `_WhereLayout`, `_where_main_index`, `_where_tail_clause`, `_sql_where_layout`, `_where_main_command`) — stdlib เท่านั้น | `database_connect_gui.py`, `sql_reset.py` |
| `sql_reset.py` | `class SqlInListResetMixin` — ค่าคงที่ `AUTO_WHERE_PARAMETER`, `IN_COLUMN_PARAMETER`, `IN_KEY_PREFIX`, `NOT_IN_KEY_PREFIX`, `_IN_LIST_*`, `_RESET_*`, `_PLSQL_*`, `_MERGE_ON_REASON`, `_OUTER_ON_REASON`, `_ROW_COUNT_WORDS` และ static/classmethod ทั้งกลุ่ม (`_in_list_key_parts` … `_reset_sql_in_lists`, รวม `_sql_column_identifier`, `_append_where_conditions`, `_reset_parameter_value`, `_split_sql_values`, `_sql_token_display`) | `database_connect_gui.py` |
| `ui_theme.py` | เฉพาะค่าคงที่/ฟังก์ชันบริสุทธิ์: `UI`, `UI_FONT*`, `PASSWORD_ICON_*`, `_UI_HOVER`, `DIALOG_TONES`, `ui_button_style`, image helper (`_rgb`, `_png_rgba`, `_sdf_round_rect`, `_seg_dist`, `_make_image`, `_image_rows`) + `import math/struct/zlib` | `database_connect_gui.py` |
| `pyproject.toml` | `[tool.black] line-length = 100`, `extend-exclude = "(dist|superpowers-main)/"` | — (ไม่เข้า exe) |
| `.git-blame-ignore-revs` | hash ของ commit "format only" | — |

- **PyInstaller:** ไฟล์หลักต้อง `from sql_classify import (...)`, `from sql_reset import SqlInListResetMixin`, `from ui_theme import (...)` แบบ static ที่ top-level (แบบเดียวกับ `handoff_gui`) — ห้าม `importlib`/`__import__`/`try: import … except ImportError` (จะซ่อนกรณี exe ไม่มีโมดูล). โมดูลอยู่โฟลเดอร์เดียวกับ entry script → PyInstaller เจอเองไม่ต้อง `--hidden-import`. ตรวจหลัง build: เปิด exe ไม่ crash + `dist/.../DatabaseConnector/_internal` (หรือ PYZ) มีโมดูลทั้ง 3 (ดู `build/DatabaseConnector/xref-*.html` หรือ `warn-*.txt` ว่าไม่มี missing module ชื่อเหล่านี้).
- **ห้ามย้าย** (state/ชื่อที่ test patch ผ่าน `app.<name>`): `log_suppressed`, `_suppressed_log_sink`, `_discard_session_connection`, `ALLOW_MULTI_STATEMENT_SQL` (test อ่าน source ไฟล์หลัก), `_belongs_to_profile`, ฟังก์ชันที่สร้าง widget ทั้งหมด (`ui_rbutton`, `ui_pill*`, `ui_round_*`, `ui_button`, `ui_field_label`, `ui_tooltip`, `ui_dialog`, `ui_fit_text`, `RoundTheme`, `ui_round_init`, `_parent_bg`, `ROUND`, `DialogTheme`) เพราะ test หลายไฟล์ patch `app.tk`/`app.ttk`/`app.ui_*` — ถ้าย้าย ฟังก์ชันในโมดูลใหม่จะใช้ tk จริงแทน fake.
- **Re-export:** ไฟล์หลัก import ชื่อที่ย้ายแบบระบุชื่อทุกตัว (รวมชื่อขึ้นต้น `_` ที่ test ใช้ผ่าน `app._scan_sql` ฯลฯ) `# noqa: F401` — ไม่ใช้ `import *`. ชื่อที่ test patch ผ่าน `app.X` (`changes_session_state`) ต้องมีผู้เรียกอยู่ในไฟล์หลักเท่านั้น (ตรวจด้วย grep ก่อนย้าย).
- **Mixin:** `class DatabaseConnectorGUI(HandoffGlueMixin, SqlInListResetMixin)`; ทุก classmethod ยังใช้ `cls.` จึง dispatch เหมือนเดิม และ `DatabaseConnectorGUI.<ชื่อเดิม>` เรียกได้ทุกชื่อ. ต้องไม่มีชื่อชนกับ `HandoffGlueMixin` (test ตรวจ).

### Interface ที่เพิ่ม/เปลี่ยน
```python
# database_connect_gui.py (module-level)
SEPARATOR_LINE: Final[str] = "=" * 150                       # A5
def log_note(line: str) -> None: ...                          # U1: routing เดียวกับ log_suppressed (main thread → sink, อื่น → logging) แต่ไม่ใส่ "⚠ ctx: Name"
def preserve_unreadable_file(path: str, dedupe: bool = False) -> Optional[str]: ...   # B6
def _identical_unreadable_copy(path: str) -> Optional[str]: ...                      # B6: หา <base>_unreadable_*<ext> ที่ size+sha256 เท่ากัน
def _excel_safe_lines(text: str, illegal_chars: "re.Pattern[str]") -> List[str]: ... # B7: [illegal_chars.sub("", ln) for ln in text.splitlines()]
KEY_A, KEY_C, KEY_V, KEY_X, KEY_Y, KEY_Z: Final[int] = 65, 67, 86, 88, 89, 90       # C3 (ใช้ใน _THAI_LAYOUT_CLIPBOARD_VIRTUAL ด้วย)
def _ctrl_alt_held(event: Any) -> bool: ...                   # C3: isinstance(state,int) and state & _WIN_ALT_STATE_MASK
def handle_ctrl_key(event: Any, kind: str, clipboard: Any,
                    raw_insert: Optional[Callable[[str, str], None]] = None,
                    raw_widget: Any = None) -> Optional[str]: ...  # C3: kind ∈ {"entry","text","search"}

# sql_classify.py
def _is_cte_body_open(tokens: Sequence[tuple], paren_index: int) -> bool: ...  # B4: "(" ตามหลัง AS | AS MATERIALIZED | AS NOT MATERIALIZED

# DatabaseConnectorGUI
def _context_event(self, sequence: str) -> None: ...          # B3: event_generate บน current_widget, except tk.TclError
context_cut = lambda self: self._context_event("<<Cut>>")     # (เขียนเป็น def จริง) ; context_cut_text = context_cut (alias) — เช่นเดียวกับ copy/paste
def _handle_unreadable_file(self, path: str, label: str, error: object, dedupe: bool = False) -> bool: ...  # B6
@contextlib.contextmanager
def _excel_tool_target(self, dialog: Any, query_text: Any, state: Dict[str, Any],
                       sync: Callable[[], None]) -> Iterator[None]: ...   # C4
def _init_runtime_state(self) -> None: ...                    # C5: ค่า default ที่เป็น mutable
def save_table_mappings(self) -> bool: ...                    # U2: True = เขียนสำเร็จ
def _log_line(self, line: str) -> None: ...                   # U1: main thread → _handoff_log ถ้ามี results_text ไม่งั้น log_note; worker → _log_on_main_thread
@classmethod
def _drop_unrenderable_in_bindings(cls, template: str, values: Dict[str, tuple]
                                   ) -> Tuple[Dict[str, tuple], List[str]]: ...  # U3
def _excel_state_for_editing(self, job: Mapping[str, Any]
                             ) -> Tuple[str, Dict[str, tuple], Optional[str]]: ...  # U3
```

### รายละเอียดต่อข้อ
- **A1** ลบเมธอด `show_table_data_selection_dialog` ทั้งก้อน (~8004–8428 รวม `update_preview` ซ้อนในนั้น). ผลข้างเคียง: inline `{TABLE_…}` 2 ใน 3 จุดหายไปพร้อมกัน เหลือจุดเดียวใน `insert_and_save_mapping` (~7149) ให้ A2. Test: `test_all_callers_pass_db_type` ไม่ต้องข้าม dead code อีก, assert ชื่อพบ 0 ครั้ง, ลบบรรทัด `and False`.
- **B1** `fetch_tables_in_background` (worker): `except:` 2 จุด (Oracle schema ~10350, current-db schema ~10480) → `except Exception as e: log_suppressed(f"Cannot list tables of schema {schema}", e)` (Oracle: `{database}`). ชื่อ schema ไม่ใช่ความลับ; ไม่ใส่ `str(e)`. off-main-thread → `logging` (ไม่ลง Execution Logs — ตามสัญญา log_suppressed).
- **B2** `update_sync_interval` → `except (ValueError, tk.TclError): pass  # ค่าไม่ใช่ตัวเลข: คงค่าเดิม`; `on_query_error`/`on_list_tables_error` destroy dialog → `except (tk.TclError, AttributeError): pass` + comment (ห้าม log: ปิดซ้ำเป็นเรื่องปกติ); `on_tree_double_click` → `except (IndexError, tk.TclError): return` สำหรับการอ่าน selection และ `callback(values)` ห่อด้วย `except Exception as e: log_suppressed("Table double-click action failed", e)`.
- **B3** 3 คู่ `context_cut/copy/paste(_text)` → `_context_event`; `context_select_all(_text)` คงแยก (ทำต่างกัน) เปลี่ยนเป็น `except tk.TclError`. หมายเหตุ: exception อื่น (เช่น AttributeError) จะไม่ถูกกลืนอีก — ไปที่ Tk `report_callback_exception` ไม่ทำให้แอปปิด.
- **B4** ใน `_classify_sql_statement` สาขา `WITH`: เพิ่มเงื่อนไข `_is_cte_body_open(tokens, at - 1)`; ไล่ย้อนจาก `(` ข้าม `MATERIALIZED` และ `NOT` แล้วต้องเจอ `AS`. ไม่เปลี่ยนการหา main command.
- **B5** `insert_db_type = literal_db_type(self)` (~7156).
- **B6** `dedupe=True` ใช้เฉพาะ script_groups (ทั้งทาง JSON เสีย ~5193 และ entry เสีย ~5202); jobs/profiles คงเดิม. อ่านต้นฉบับไม่ได้ → copy ตามเดิม. ชื่อไฟล์คง `_unreadable_<ts>`.
- **B7** 2 จุดใน export (`append_sql_annotation` ~11683, SQL ใต้ข้อมูล ~11800) ใช้ `_excel_safe_lines`. ผล: `\x0b \x0c \x1c \x1d \x1e` แยกบรรทัด (เหมือนก่อน R25) แล้วไม่มีอักขระควบคุมเหลือ. ส่วนอื่นของ export ไม่แตะ.
- **A2** `variable_name = table_variable_name(selected_table, col_name)`.
- **A3** E402: ย้าย `import math/struct/zlib` (~1885) ขึ้นบน (หรือไป `ui_theme.py` ใน C2-UI); `import time`/`import re as _re` ในฟังก์ชัน → ใช้ `time`/`re` ระดับโมดูล (ระวังชื่อ alias เช่น `time_module` ให้คงชื่อในฟังก์ชันหรือแทนทั้งหมด); F541/F841 ตามรายการ. import ในฟังก์ชันอื่น (openpyxl, shutil, logging) **ไม่อยู่ในขอบเขต**. เครื่องมือตรวจ: ถ้าไม่มี pyflakes ให้ test เป็น AST (`tests/test_r26_lint.py`): F541 = `JoinedStr` ที่ไม่มี `FormattedValue`; E402 = `Import*` ระดับโมดูลหลัง statement แรกที่ไม่ใช่ import/docstring/`if frozen` (ยกเว้นบรรทัดที่มี `# noqa: E402`); F841 = ตรวจชื่อ `preset_path`, `val`, `fg` ที่ระบุ.
- **A4** ลบ space ท้าย `"SELECT name "`/`"FROM sys.databases "` (~10310) — SQL เท่าเดิมหลัง normalize whitespace.
- **A5** `SEPARATOR_LINE` แทน `"=" * 150`/`'='*150` ใน f-string ทั้ง 21 จุด (ผลเท่าเดิมทุกไบต์). สี/ฟอนต์: แทนด้วย `UI[...]` เฉพาะ literal ที่ค่าเท่ากับ `UI[key]` ตัวอักษรต่อตัวอักษร (ตัวพิมพ์ต่างก็ไม่แทน) — ไม่บังคับจำนวน.
- **A6** comment ที่ `except Exception: pass` ท้าย `_discard_session_connection`: notify/sink ล้มต้องไม่ทำให้ผลของ statement หาย.
- **E1** ก่อนรัน: `python -m black --version` — ไม่มี → **หยุดและให้หัวหน้าถามผู้ใช้ก่อน `pip install black`**. รัน `black --check` ดูรายการไฟล์, รัน black, เทียบ `ast.dump(ast.parse(src))` ก่อน/หลังทุกไฟล์ `.py` ที่ format (สคริปต์อยู่ใน scratchpad ไม่เข้า repo), รัน unittest. ถ้า test ที่ค้น source เป็นข้อความ (`inspect.getsource`/อ่านไฟล์ + `assertIn`/`assertRegex`) พังเพราะรูปแบบเปลี่ยน → แก้ test ให้ไม่ขึ้นกับรูปแบบ **ใน commit แยกก่อน** commit format. commit (ต้องได้อนุมัติผู้ใช้): (1) pyproject + test fix ถ้ามี, (2) "format only", (3) `.git-blame-ignore-revs` ใส่ hash ของ (2).
- **C0** snapshot ก่อนย้าย: `tests/test_r26_module_surface.py` เก็บรายชื่อ `dir(database_connect_gui)` (ไม่รวม dunder) และ `dir(DatabaseConnectorGUI)` เป็น list ใน test (generate จากโค้ดปัจจุบัน) แล้ว assert ว่าชื่อเดิมยังอยู่ครบ (superset ได้ เพราะชื่อโมดูลใหม่จะเพิ่ม).
- **C3** ขั้นแรก (C3a) ยก closure `_entry_ctrl_key`/`_text_ctrl_key`/`search_ctrl_key` ออกเป็นฟังก์ชันระดับโมดูลแบบ 1:1 (รับ `clipboard` = `self.root`/`dialog` และ `raw_insert`/`raw_widget` สำหรับ Execution Logs) แล้วเขียน test พฤติกรรมด้วย Tk จริง + fake event (รูปแบบเดียวกับ `test_thai_layout_clipboard.py`, skip ถ้าไม่มี display). ขั้นสอง (C3b) รวมเป็น `handle_ctrl_key` ตามตาราง:

  | kind | A | C/X | V | Z/Y |
  |---|---|---|---|---|
  | entry | `select_range` + `icursor(END)` | `selection_get` → clipboard (X ลบ sel) | ลบ sel + insert | None |
  | text | `tag_add(SEL)` ไม่ย้าย cursor | `get(SEL_FIRST,SEL_LAST)` (X ลบ) | ลบ sel; ถ้า widget คือ `raw_widget` ใช้ `raw_insert` ไม่งั้น insert | undo/redo |
  | search | `select_range` + `icursor(END)` | `selection_get` (X ลบ) | ลบ sel + insert `.strip()` | None |

  keycode อื่นคืน `None`; สำเร็จหรือ TclError คืน `"break"`; ถ้า `_ctrl_alt_held(event)` คืน `None` ทันที (ใหม่ — Q8). จุด bind เดิม 4 จุด (Entry 5 ช่อง, `sql_context`, `results_text`, search entry) ใช้ `functools.partial`/lambda เรียก `handle_ctrl_key`.
- **C4** `_excel_tool_target` ทำตามลำดับเดิมทุกบรรทัด: backup (`sql_context`, `root`, `sql_template`, `dict(_excel_parameter_values)`, `_excel_parameterized_sql`) → สลับ + `sync()` + ตั้ง state จาก `state` → `yield` → (เฉพาะเมื่อไม่ raise) เขียนกลับ `state` → `finally` คืนค่า + `dialog.grab_set()/focus_force()` ถ้า `winfo_exists()`. แทน `load_excel_for_edit`, `reset_parameter_for_edit`, `run_excel_tool`. การสลับ `self.root` ยังจำเป็น (handoff ใช้ตรวจ busy).
- **C5** หา attribute ที่ถูกตั้งนอก `__init__` ด้วย AST (assign `self.X` ในเมธอดอื่น และไม่มีใน `__init__`). แบ่ง: (ก) default immutable (`None`/`False`/`0`/`""`/tuple) → class attribute ใน block "runtime state defaults" ของ `DatabaseConnectorGUI` (ทำให้ stub ที่สร้างด้วย `__new__` ใน test มีค่าเดียวกันด้วย จึงลบ `getattr(self, "X", <default เดิม>)` ได้อย่างปลอดภัย); (ข) mutable → `_init_runtime_state()` เรียกบรรทัดแรกของ `__init__` และคง `getattr` เดิมไว้ (stub ไม่ผ่าน `__init__`); (ค) attribute ที่ "ยังไม่มี" มีความหมาย (โค้ด/test ใช้ `hasattr` แยกกรณี เช่น `_connected_password`) → ไม่แตะ และระบุชื่อ+เหตุผลในคอมเมนต์ของ block. default ต้องเท่ากับ fallback เดิมทุกจุด (ถ้า fallback ไม่ตรงกันในหลายจุด → ไม่แตะตัวนั้น).
- **U1** แบ่ง (a) main thread/โมดูล: `print(...)` → `self._log_line(...)` หรือ `log_note(...)` (ฟังก์ชันระดับโมดูล: `preserve_unreadable_file`, `protect_password`, `unprotect_password`). ข้อความเดิมคงตัวอักษร; ข้อความที่มี `str(e)` จากการเชื่อมต่อต้องผ่าน `redact_secrets` เท่าที่เดิมทำ. debug print ที่ gated ด้วย `debug_mode` บน main thread (`[Excel Parameter Debug]` 4 จุด) → `_log_line` ยัง gated ด้วย `debug_mode`. (b) worker: ลบ debug print ใน `_execute_query_background` (ตาม spec); `fetch_tables_in_background`, run log, stop/cancel, busy check, run lock refresh → `self._log_on_main_thread(line)` (มีอยู่แล้ว ใช้ `root.after`) — ห้ามแตะ widget/`tk.Variable` ใน worker; `traceback.format_exc()` ใน `log_error` → `logging` (ไม่ลง Execution Logs). ข้อความที่เกิดก่อนมี `results_text` (โหลด profile/jobs ใน `__init__`) → `log_note` → `logging` (มองไม่เห็นใน exe เท่ากับ print เดิม). `handoff_gui._handoff_log` fallback `print` ไม่อยู่ในขอบเขต (D4/Round 27). Test: AST ไม่มี `print(` ใน `database_connect_gui.py`, `sql_classify.py`, `sql_reset.py`, `ui_theme.py` ยกเว้นที่ระบุใน allowlist (ถ้ามี `__main__`/CLI).
- **U2** `save_table_mappings` คืน `False` เมื่อ unreadable-block หรือเขียนล้ม, `True` เมื่อสำเร็จ; `insert_and_save_mapping` ใส่ `"📌 Mapping saved for future use\n"` เฉพาะ `True`.
- **U3** `column_label`: key ของ `IN_COLUMN_PARAMETER` แสดง `IN <col>` / `NOT IN <col>` (ใช้ `_in_list_key_parts`). `_drop_unrenderable_in_bindings`: สำหรับแต่ละ key ที่ parameter = `IN_COLUMN_PARAMETER` ลอง `_replace_column_in_list(template, col, "", negated)` — ValueError → ตัดออก. `_excel_state_for_editing(job)` = `_excel_state_from_job` + กรอง + log ต่อ key `"⚠ ข้ามการผูก Excel เดิม '<key>': SQL template ไม่มี <col> [NOT ]IN (...) แล้ว"` ผ่าน `_log_line`; ถ้ากรองแล้วว่าง คืน `(query, {}, None)` เหมือน job ไม่มี state. ใช้แทน `_excel_state_from_job` ใน `_apply_job_excel_state`, Edit Job (~5013), Edit Script (~5504). `_excel_state_from_job` (static) คงเดิม.
- **U4** ลบ `insert_mode_var.trace_add(... update_preview())` และ `insert_mode = insert_mode_var.get()` ใน `update_preview` (ของ `show_enhanced_...`/dialog ที่ ~7025). `insert_mode` ใน `insert_and_save_mapping` คงไว้.
- **U5** ลบ `reset_single_parameter`; test ที่เรียกเมธอดนี้ (test_r2_auto_where 1, test_r2_reset_parameter 1, test_r2_reset_parameter_qa ~9) เปลี่ยนไปเรียกเส้นทางจริงของ Reset dialog: `_reset_parameter_value(template, parameter, [])` แล้ว `_render_sql_template(values)` (helper ใน test) โดยคง expected เดิม; test "catches error" แทนด้วยการตรวจว่า Apply ของ Reset dialog จับ `ValueError` (มี AST test เดิมใน test_r2_auto_where แล้ว — ให้อ้างถึง).

### ความเสี่ยง / ผลกระทบ
- **E1 (black)**: diff ใหญ่ทั้งไฟล์; test ที่ match source เป็นข้อความอาจพัง; ต้องได้อนุมัติ commit กลางรอบ 2–3 ครั้ง; OneDrive อาจล็อกไฟล์ระหว่างเขียน.
- **C2-UI/C2-SQL**: ชื่อที่ test patch ผ่าน `app.X` ถ้าผู้เรียกย้ายไปโมดูลใหม่ patch จะไม่มีผล → test ผ่านผิด/พัง; จึงจำกัดสิ่งที่ย้ายตามรายการข้างบน.
- **C1 mixin**: `inspect.getsource(GUI)` ใน test (test_r2_auto_where, test_r15_profile_save_load) ไม่เห็นเมธอดที่ย้าย — ที่ค้นอยู่เป็นเมธอด instance ที่ไม่ย้าย แต่ต้องรันยืนยัน.
- **C3**: Alt/AltGr ไม่ถูก intercept อีก (ตั้งใจ); แป้นไทยปกติไม่ใช้ AltGr.
- **C4/C5**: แตะ nested event loop (`wait=True`) และ state ที่ handoff/worker อ่าน — ใช้ opus.
- **U1**: test ที่ capture `print`/`sys.stdout` 17 ไฟล์ (เช่น test_r7_console_print, test_r8_load_jobs_writeback, test_r11/13/14/15 redaction) — ส่วนใหญ่ตรวจว่า "ไม่รั่ว" จะยังผ่าน แต่ที่ assert ว่า "ต้อง print" ต้องย้ายไปตรวจ Execution Logs; Execution Logs ถูกเขียนลง run log ด้วย → ต้องคง `redact_secrets` ทุกจุดเดิม (แนะนำ `security-auditor` หลัง U1).
- **พบนอก spec (ไม่แก้รอบนี้)**: `insert_and_save_mapping` ใช้ `pattern.sub(new_expr, ...)`/`rf"\1 = {value}"` เป็น regex replacement โดยตรง ค่าที่มี `\` (MySQL ที่ escape เป็น `\\`) หรือ `\1`/`\g<…>` จะถูกตีความ — แจ้งหัวหน้าแล้ว.

## Round 26 — ข้อกำหนดความปลอดภัยสำหรับ T28/T29 (U1) จาก security-auditor (baseline 2026-12-22)

- ทุกอย่างที่ insert เข้า `results_text` ถูกเขียนลง `logs/run_YYYY-MM-DD.log` (เก็บ 90 วัน, อยู่ใน OneDrive) และ `_write_run_log` ไม่ redact → ต้อง redact ที่จุดเรียกก่อน insert
1. ทุกบรรทัดใหม่ที่มี `str(e)`, traceback, URL/DSN หรือข้อความจาก driver ต้องผ่าน `redact_secrets(text, password)` ส่ง password ที่มีใน scope (`_connected_password_for(engine)` บน main thread, `credentials[1]` ใน `fetch_tables_in_background`); ไม่มี password ก็ยังเรียกแบบ pattern-only
2. ลบ debug block ใน `_execute_query_background` (`Query: {sql_query}`, engine, row counts) — ห้ามย้าย SQL ลง run log; Excel debug (~12437/12668/14195/14827) ลบ หรือคงไว้ใต้ `debug_mode` โดยมีแค่จำนวน/ชื่อ ห้ามมีค่า
3. Traceback (`traceback.print_exc()` ใน `on_query_error_enhanced`, `format_exc()` ใน `log_error`) → `logging` เท่านั้น (redact ก่อน) ห้ามลง `results_text`
4. Worker (`fetch_tables_in_background` progress + `log_error`, `execute_in_background`; ตรวจ auto-sync ว่ารันใน thread หรือไม่) ใช้ `_log_on_main_thread` เท่านั้น
5. จุด init/module-level (`protect_password`, `unprotect_password`, `load_profiles`, `_init_run_log`, ก่อนมี `results_text`) → `logging`; helper (`log_note`) fallback เป็น `logging` เมื่อ `AttributeError`/`TclError` และไม่ raise; fallback `print(line)` ใน `handoff_gui._handoff_log` เปลี่ยนเป็น `logging`
6. `_write_run_log` / `_init_run_log` ห้าม log เข้า `results_text` (วนซ้ำ) → `logging`
7. Error ของไฟล์: log ชื่อไฟล์ (`os.path.basename`) + ข้อความที่ redact แล้ว ไม่ใช่ path เต็ม (เว้นแต่ test เดิมบังคับ)
8. ห้าม log password, connection URL, `engine.url`; `engine.dialect.name` อย่างเดียวได้
9. Test: redaction ต่อจุดที่ย้าย ด้วย fake password มี `@ : / # %` ตรวจ `results_text` (stub), run log (tempfile) และ `logging`; และ password < 4 ตัวใน URL (`://u:ab@h`)
10. AST no-print: รวม `handoff_gui.py` (และ `handoff_*.py`) ในรายการไฟล์ allowlist ว่าง
- ช่องโหว่ที่รู้ของ `redact_secrets` (ไม่แก้ใน Round 26): password < 4 ตัวไม่ถูก mask แบบ verbatim; รูปแบบ Oracle `user/pw@host` ไม่มี pattern (แอปใช้ URL ของ SQLAlchemy จึงเสี่ยงต่ำ)
