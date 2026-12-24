# Design — database_connect_gui

> งานที่เสร็จแล้ว (Round 1–26) ถูกลบออกจากไฟล์นี้เพื่อลด token ตามคำสั่งผู้ใช้ — ดูย้อนหลังได้จาก git history (Round 1–15: `git show ef6d896:docs/<file>`, Round 16: `git show 1373c92:docs/<file>`, Round 17: `git show b790c74:docs/<file>`, Round 18: `git show 356eab5:docs/<file>`, Round 19: `git show ce76624:docs/<file>`, Round 20–21: `git show 5604d6e:docs/<file>`; Round 24: `git show 2dbef2a:docs/<file>`; Refactor handoff glue: `git show 394427a:docs/<file>`; Round 26: `git show 6edc0d8:docs/<file>`)

## Round 27 — Connect ไม่ค้าง (Y3) และ Stop หยุด Tables / query PostgreSQL (Y2)

ครอบคลุม AC-52 ถึง AC-76 ใน `docs/spec.md`. ชื่อเมธอดอ้างจากโค้ด ณ commit `f9ebd2e`.

### แนวทาง
1. **เพดานเวลา PostgreSQL อยู่จนจบช่วงเชื่อมต่อ** แล้วจึงล้างก่อน query ของผู้ใช้
2. **Connect ทำงานเครือข่ายใน worker** ที่รับ snapshot อย่างเดียว ส่งผลทาง queue ให้ main thread มาอ่าน (worker ไม่เรียก Tk เลย)
3. **Stop ของ PostgreSQL ใช้ตัวประสานใน thread แยก** ในโมดูลใหม่ `pg_session.py` ที่ไม่รู้จัก Tk ปลายทางและ pid มาจาก connection ที่กำลังรันเอง
4. **Tables เช็ค Stop ก่อนทุกขั้นที่ต่อ database หรืออ่าน schema** และตัดสินผลสุดท้ายที่ main thread จุดเดียว

### ข้อเท็จจริงจาก library ที่ติดตั้ง
อ่าน source ของ Python 3.14 user site: pg8000 1.31.5, SQLAlchemy 2.1.4 (Python 3.12 มี pg8000 1.31.6, SQLAlchemy 2.1.9 ซึ่งยังไม่ได้อ่าน). ยังไม่ได้รันทดลองในขั้นออกแบบ
- `create_engine` ผูก `first_connect` (เรียก `dialect.initialize` = query แรก) ไว้กับ event "connect" ก่อนคืน engine ดังนั้น listener ที่ต่อท้าย (`insert=False`) ทำงาน**หลัง** query เหล่านั้น
- `pg8000._read` อ่านครั้งแรกนอก `try` จึงปล่อย `TimeoutError` / `OSError` ดิบ ไม่ใช่ `InterfaceError("network error")` → `is_disconnect` เป็น False → **SQLAlchemy ไม่ถอด connection ให้เองเสมอ** ต้อง invalidate เอง
- `_ConnectionRecord.invalidate(soft=True)` แค่ตั้งเวลา ไม่แตะ socket; `get_connection()` ครั้งถัดไปปิดของเดิมและต่อใหม่ ใช้ได้ทั้งก่อนและหลัง check-in
- `Connection.close()` และ `_finalize_fairy` คืน record เสมอแม้ rollback ล้ม ดังนั้น event "checkin" ยิงแน่นอน (connection เป็น `None` ถ้าถูก invalidate แล้ว)
- pid = 4 byte แรก (`"!i"`) ของ `Connection._backend_key_data` ซึ่งเป็น private; `_usock` ก็ private (pin `pg8000>=1.31,<2` แล้ว)
- `_usock.close()` จาก thread อื่น**ไม่ปิด socket จริง** เพราะ `makefile()` ยังถืออยู่ จึงต้องใช้ `shutdown`; ห้ามเรียก `Connection.close()` ข้าม thread (เขียนลง buffer เดียวกัน)
- `engine.dialect.create_connect_args(engine.url)` คืน `([], opts)` ที่มี user/password/host/port/database ของ engine นั้น; `engine.dialect.connect(**opts)` ต่อผ่าน driver โดยไม่สร้าง pool; `connect(sock=...)` ใช้ socket ที่เราเปิดเองและยังใช้ `host` เป็นชื่อสำหรับ SSL

### ไฟล์
| ไฟล์ | หน้าที่ |
|---|---|
| `pg_session.py` (ใหม่) | ข้อมูล query ที่กำลังรัน, ส่ง `pg_cancel_backend`, ตัด socket, ตัวประสานเวลา. ห้าม import tkinter หรือ `database_connect_gui` |
| `database_connect_gui.py` | เพดานเวลา, Connect แบบ worker, busy, Stop, Tables |
| `handoff_gui.py` | ไม่แก้: ใช้ `_is_busy()` อยู่แล้ว จึงได้ `busy` ระหว่าง Connect เอง |
| `robot_tests/DBConnectorLibrary.py` | keyword Connect รอผล |

### 1) เพดานเวลา PostgreSQL (AC-60, 61, 63, 64, 76)
```python
PG_RESPONSE_TIMEOUT_S = 10   # get_connect_args("PostgreSQL") ใช้ค่านี้ด้วย

def unblock_pg_socket(engine: Any, db_type: str) -> None: ...      # เปลี่ยนเป็นต่อท้าย listener (ไม่ใช้ insert=True)
def probe_connection(engine: Any, db_type: str) -> None: ...       # SELECT 1 ของ Connect และ Test Connection
```
- `probe_connection`: `engine.connect()` → ถ้าเป็น engine ของ pg8000 ตั้ง `_usock.settimeout(PG_RESPONSE_TIMEOUT_S)` → `SELECT 1` → ออกจาก `with` (rollback ยังอยู่ใต้เพดาน) → ล้าง timeout ผ่าน reference ของ DBAPI connection ที่เก็บไว้ (`_usock` เป็น `None` = ถูกปิดแล้ว ไม่ต้องทำอะไร)
- ต้องตั้งซ้ำเพราะ event "connect" ล้างไปแล้วก่อน `SELECT 1`; ต้องล้างหลังจบ ไม่งั้น pre-ping / query แรกจะติดเพดาน
- connection ที่ pool สร้างภายหลัง: login อยู่ใต้เพดาน แล้ว event "connect" ล้างก่อนส่งให้ query (AC-61)
- helper `_is_pg8000(engine) -> bool`: `isinstance(engine, Engine) and engine.dialect.driver == "pg8000"` (กัน mock และ SQLite ของ Robot)
- คงรูป `engine = create_engine(...)` ตามด้วย `unblock_pg_socket(engine, db_type)` ทันที และมี 3 จุดเท่าเดิม (`test_t37` ตรวจด้วย AST)

### 2) Connect (AC-52 ถึง AC-59)
```python
@dataclass(frozen=True)
class ConnectRequest:
    db_type: str
    connection_string: str = field(repr=False)
    password: str = field(repr=False)
    connect_args: Dict[str, Any]          # เรียง field ตามกฎ dataclass
    info: ConnectionInfo                  # รวมชื่อ Profile ณ ตอนกด
    odbc_driver: Optional[str]            # เฉพาะ SQL Server

def _connect_worker(request: ConnectRequest, results: "queue.SimpleQueue", closing: threading.Event) -> None
    # ระดับโมดูล ไม่รับ self: create_engine + unblock_pg_socket + probe_connection
    # ส่ง engine หรือ exception ลง results หนึ่งครั้งเสมอ (จับ BaseException)

# ใน DatabaseConnectorGUI
_connecting: bool = False                 # class default; main thread อ่าน/เขียนเท่านั้น
def _poll_events(self, events: "queue.SimpleQueue", handle: Callable[[Any], bool]) -> None
def _finish_connect(self, request: ConnectRequest, outcome: Any) -> bool
def _connect_failed(self, error: BaseException, db_type: str, password: str) -> None
def _show_connection_error(self, error, db_type: Optional[str] = None)
```
ลำดับ
1. main: `_block_if_busy` → อ่านและตรวจช่องเหมือนเดิม → log "Connecting to ..." → `get_connection_string` (ไม่มีเครือข่าย; ล้มเหลวเข้า `_connect_failed` ทันที) → สร้าง `ConnectRequest`
2. main: `_connecting = True`, status "⏳ Connecting...", `_apply_run_lock(True)` ทันที (ไม่รอ poll 300 ms) → เริ่ม daemon thread → `_poll_events`
3. `_poll_events` อ่าน queue ทุก 50 ms ด้วย `self._poll_root().after` จน `handle` คืน `True`
4. สำเร็จ: `_connecting = False` → `_track_engine_connections(engine)` → `_replace_engine(engine, info, password)` → `_apply_run_lock(False)` → ข้อความและ popup ลำดับเดิม
5. ล้มเหลว: worker dispose engine ที่ล้ม → main `_connecting = False` → `_replace_engine(None)` → status/ปุ่ม/log/dialog เดิม. "ลองใหม่" เรียก `connect_database` เดิม

ข้อกำหนด
- ต้องตั้ง `_connecting = False` **ก่อน** popup/dialog เพราะเป็น modal ที่ค้าง main thread
- `_track_engine_connections` ย้ายไปหลัง probe สำเร็จ ไม่งั้น connection ของ probe นับเป็น query ที่รันอยู่ (ขัด AC-58)
- `_show_connection_error` รับ `db_type` จาก request เพราะช่องอาจถูกแก้ระหว่างรอ; บรรทัด ODBC ใช้ `request.odbc_driver`
- **ปิดโปรแกรม:** `on_closing` ถามยืนยันเฉพาะ `self._is_busy() and not self._connecting`; ตั้ง `closing` ก่อน `destroy()`. poll ตายไปกับ root ผลที่มาทีหลังจึงค้างใน queue โดยไม่มีใครแตะ widget; worker ที่สำเร็จหลัง `closing` ให้ dispose engine; thread เป็น daemon

### 3) สถานะ busy
| สถานะ | `_is_busy()` | ปุ่ม Stop | banner | ปิดโปรแกรม |
|---|---|---|---|---|
| กำลัง Connect (`_connecting`) | True | ปิด | ไม่แสดง | ไม่ถาม |
| กำลังรัน | True | เปิด | แสดง | ถาม (เดิม) |
| กำลังยกเลิก (`_cancelling`) | True | เปิด แต่กดซ้ำไม่มีผล | แสดง | ถาม (เดิม) |

- `_is_busy()` = เงื่อนไขเดิม `or self._connecting or self._cancelling` ทุกทางเข้า (Run, Ctrl+Enter, Tables, Export, Job, Group, Profile, handoff) ผ่านจุดนี้อยู่แล้ว
- ปุ่ม Stop และ banner ใช้ `busy and not self._connecting` เพราะเริ่ม Connect ได้เฉพาะตอนว่าง จึงไม่มีงานอื่นซ้อน ห้ามเรียก `_is_busy()` เพิ่มใน `_refresh_stop_buttons` (มี test นับครั้ง)
- `_connecting` / `_cancelling` เป็น class attribute ค่าเริ่ม `False` เพื่อให้ stub ที่สร้างด้วย `__new__` ใช้ได้

### 4) Stop ของ PostgreSQL (AC-69 ถึง AC-75)
```python
# pg_session.py
CANCEL_REPLY_TIMEOUT_S = 10.0
QUERY_END_TIMEOUT_S = 10.0
SEVER_WAIT_S = 2.0
CONFIRM_GRACE_S = 1.0

@dataclass(eq=False)
class PgQuery:                     # สร้างใหม่ทุก checkout
    record: Any                    # pool record
    dbapi_connection: Any
    engine: Engine                 # ที่มาของปลายทางและรหัสผ่าน
    lock: threading.Lock
    finished: threading.Event      # ตั้งเมื่อ check-in
    severed: bool = False

class CancelOutcome(Enum):
    CANCELLED; ALREADY_ENDED; CANCEL_FAILED; NOT_FINISHED

@dataclass(frozen=True)
class CancelResult:
    query: PgQuery
    outcome: CancelOutcome
    reason: str = ""               # ข้อความดิบ ผู้รับต้อง redact ก่อนแสดง

def backend_pid(dbapi_connection: Any) -> Optional[int]
def mark_finished(query: PgQuery) -> None
def send_cancel(query: PgQuery, may_send: Callable[[], bool]) -> None    # raise เมื่อไม่ได้ true
def sever(query: PgQuery) -> bool                                       # False = query จบไปก่อนแล้ว
def stop_query(query: PgQuery) -> CancelResult
def stop_queries(queries: Sequence[PgQuery], events: "queue.SimpleQueue") -> None
    # target ของ thread ประสาน: หนึ่ง thread ต่อ query; ส่ง CancelResult ทีละตัว แล้วส่ง None ปิดท้ายใน finally
```

**รู้ query และปลายทาง:** `_track_engine_connections` คง `_active_db_connections` เดิม (test หลายไฟล์ใช้) และเพิ่ม `_pg_queries: Dict[record, PgQuery]` เฉพาะ `_is_pg8000(engine)` ใต้ `_active_db_lock` เดียวกัน; check-in เอาออกแล้วเรียก `mark_finished`

**ส่งคำสั่งยกเลิก:** opts จาก `create_connect_args(query.engine.url)`; เปิด TCP ไปที่ `query.dbapi_connection._usock.getpeername()[:2]` แล้วส่งเป็น `sock=` (host เดิมอาจ resolve ไปเครื่องอื่นซึ่ง pid เดียวกันเป็นของคนอื่น); `autocommit = True`; `SELECT pg_cancel_backend(<int pid>)`. ไม่มี pid, ได้ `false`, error หรือเกินเวลา = ล้มเหลว. ใช้ `BackendKeyData` ไม่ใช่ `SELECT pg_backend_pid()` เพราะไม่เพิ่ม query และเมื่ออยู่หลัง transaction pooler pid ที่ถามไว้อาจกลายเป็นของ client อื่น

**ลำดับเวลาใน `stop_query`**
1. รันคำขอยกเลิกใน daemon thread ของตัวเอง รอคำตอบรวม 10 s (timeout ของ pg8000 เป็นต่อการอ่านหนึ่งครั้ง จึงใช้คุมเวลารวมไม่ได้). ก่อนส่ง SQL ต้องผ่าน `may_send()`; เมื่อหมดเวลาหรือ query จบแล้ว ผู้ประสานปิดสิทธิ์ส่งภายใต้ lock คำขอที่ช้าจึงไม่ถูกส่งตามหลัง
2. ได้ `true` → รอ `finished` อีกไม่เกิน 10 s → จบ = `CANCELLED`, ไม่จบ = `sever` → `NOT_FINISHED`
3. ล้มเหลว/หมดเวลา → `sever` ทันที → `CANCEL_FAILED`
4. query จบก่อนได้คำตอบ: ยังไม่ได้ส่ง SQL → `ALREADY_ENDED`; ส่งแล้ว → รอคำตอบอีกไม่เกิน 1 s (กรณีปกติ query จบก่อนคำตอบไม่กี่ ms) ถ้ายังไม่รู้ผลให้ soft-invalidate record แล้วคืน `ALREADY_ENDED`
5. หลัง `sever` รอ `finished` ไม่เกิน 2 s แล้วคืนผล

**`sever`** ทำใน `query.lock`: ถ้า `finished` แล้วคืน `False`; ไม่งั้น `severed = True` → `record.invalidate(soft=True)` → `socket.socket.shutdown(_usock, SHUT_RDWR)` (เรียกเมธอดของคลาสแม่เพื่อไม่ให้ `SSLSocket` ล้าง state ขณะอีก thread อ่าน). `mark_finished` ใช้ lock เดียวกัน จึงไม่ตัด connection ที่คืน pool แล้ว
- **ต้องพิสูจน์บน Windows ใน T42** ว่า `shutdown` ปลุก `recv` ที่ค้างได้ ถ้าไม่ได้ ให้ปิด handle จริงด้วย `socket.close(_usock.detach())` ต่อท้าย

**กัน Stop เก่าโดนงานใหม่ (AC-72):** `_stop_event.set()` ก่อนเก็บรายการ query; งานใหม่ถูกกันด้วย `_cancelling` จนได้ `None`; record ที่ไม่รู้ผลคำสั่งยกเลิกถูก soft-invalidate งานใหม่จึงได้ backend pid ใหม่เสมอ

**`stop_running_queries`**
- `if self._connecting or self._cancelling or not self._is_busy(): return`
- connection ที่ไม่อยู่ใน `_pg_queries` ใช้ loop และข้อความเดิมทุกตัวอักษร (AC-74)
- มี `PgQuery` อย่างน้อยหนึ่ง: ขึ้นข้อความทันที, `_cancelling = True`, เริ่ม thread `stop_queries`, แล้ว `_poll_events`; ไม่ขึ้นข้อความ "driver cannot cancel"
- ทุกบรรทัดเขียนที่ main thread และผ่าน `_add_stop_line` เพื่อไม่หายตอน Logs ถูกล้าง

ข้อความ (N = จำนวน)
```
ทันที        : \n⏹ Stop requested — cancelling N running query(ies); remaining jobs are skipped.\n
CANCELLED    : \n⏹ Stop requested — cancelled N running query(ies); remaining jobs are skipped.\n   (รวมครั้งเดียวตอนจบ)
ALREADY_ENDED: ⏹ Stop — query จบก่อนที่คำสั่งยกเลิกมีผล\n
CANCEL_FAILED: ⏹ Stop — ยกเลิก query ไม่สำเร็จ (<เหตุผลที่ redact แล้ว>) จึงตัด connection ของ query นี้\n
NOT_FINISHED : ⏹ Stop — ส่งคำสั่งยกเลิกแล้ว แต่ query ไม่จบภายใน 10 s จึงตัด connection ของ query นี้\n
หลังตัดทุกครั้ง : ⚠ ไม่ทราบว่า INSERT/UPDATE (หรือคำสั่งแก้ข้อมูลอื่น) สำเร็จบน server หรือไม่ — ตรวจสอบก่อนรันซ้ำ\n
```
เหตุผล redact ด้วย `redact_secrets(reason, query.engine.url.password)`. ถ้า `sever` คืน `False` ให้ใช้ `ALREADY_ENDED` (ไม่ได้ตัดอะไร จึงไม่เตือน)

### 5) Tables (AC-65 ถึง AC-68, AC-73)
- `list_tables` สร้าง `stop_event = self._stop_event = threading.Event()` ใหม่ต่อการรัน (ล้าง Stop เก่า และ stub ที่ไม่มี attribute นี้ใช้ได้). ไม่เรียก `_start_stoppable_run` เพราะจะเพิ่มบรรทัด RUN ใน run log
- worker เช็ค `stop_event.is_set()` : หลังได้รายชื่อ database, ต้น loop database, หลัง `create_engine` ก่อน `inspect`, หลัง `inspect` ก่อน `get_schema_names`, ต้น loop schema (ทั้งโหมด database เดียวและ Oracle)
- `except` ทุกชั้นใน worker: ถ้า Stop แล้ว ไม่เรียก `log_error` / `log_suppressed` และออกจาก loop
- `temp_engine` ที่ `_is_pg8000` ผูก `_track_engine_connections(temp_engine)` หลัง `unblock_pg_socket`; ชนิดอื่นไม่ผูก (พฤติกรรมเดิม)
- main thread เลือกผลจุดเดียว: `stop_event` ถูกตั้ง → `on_list_tables_stopped(count, loading_dialog)`; ไม่งั้นเรียก `on_list_tables_success` / `on_list_tables_error` ด้วย argument เดิม. ครอบคลุมกรณีกด Stop หลัง worker จบแต่ก่อน callback
- `on_list_tables_stopped(self, count: int, loading_dialog: Any) -> None`: ปิด Loading, คืนปุ่ม, log `⏹ Tables หยุดแล้ว — ผลไม่ครบ: พบ {count} table ก่อนหยุด\n` ไม่ล้าง Logs ไม่มี popup
- ไม่ลด indent ของ `list_tables` ในรอบนี้ (D2)

### ความเสี่ยง
- **`shutdown` บน Windows / SSL** ยังไม่ได้พิสูจน์ (T42 ต้องพิสูจน์ก่อน T43). fake server ทดสอบได้แค่ TCP ธรรมดา; SSL จริงตรวจใน AC-75 ได้เฉพาะทางยกเลิกปกติ
- **private attribute** `_usock`, `_backend_key_data`: ถ้าหาย Stop จะเข้าทาง `CANCEL_FAILED` และตัดไม่ได้ ต้องมี test ที่ใช้ pg8000 จริงกับ fake server
- **test เดิมที่เรียก `connect_database` แล้ว assert ทันที** ต้องปรับประมาณ 9 ไฟล์ (รายชื่อใน T41)
- **ช่วงต่อ connection ใหม่** (ก่อน checkout) Stop ยกเลิกไม่ได้ แต่มีเพดาน 10 s ต่อการรอ; query ที่ checkout หลังกด Stop พอดี กด Stop ซ้ำได้
- ข้อความ busy เดิมบอกให้กด Stop แม้ระหว่าง Connect ที่ Stop กดไม่ได้ และ Stop ตอน PostgreSQL ไม่มี query รันอยู่ยังใช้ข้อความเดิมว่า driver ยกเลิกไม่ได้ (spec ไม่ได้กำหนดทั้งสองกรณี)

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
- **Execution Logs ตอนเปิดโปรแกรม (Round 26 T35):** `_log_line` ที่เรียกก่อนสร้าง `results_text` เก็บลง `_startup_log_buffer` (ยังส่ง `logging`) แล้ว `_flush_startup_logs()` เขียนลง Execution Logs ตามลำดับครั้งเดียวหลัง `_install_run_log_hook()`.
