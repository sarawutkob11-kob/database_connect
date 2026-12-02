# Design — database_connect_gui

> งานที่เสร็จแล้ว (Round 1–17) ถูกลบออกจากไฟล์นี้เพื่อลด token ตามคำสั่งผู้ใช้ — ดูย้อนหลังได้จาก git history (Round 1–15: `git show ef6d896:docs/<file>`, Round 16: `git show 1373c92:docs/<file>`, Round 17: `git show b790c74:docs/<file>`)

## Round 18 — Refactor predicate "ของ Profile" และ branch quote ของแต่ละ DB

### ภาพรวมแนวทาง

refactor ล้วน ในไฟล์เดียว `database_connect_gui.py` ไม่เปลี่ยนผลลัพธ์ภายนอกใด ๆ

1. **predicate ระดับ module `_belongs_to_profile`** — เลือกเป็นฟังก์ชันระดับ module (ไม่ใช่ `@staticmethod`) เพราะ
   - เรียกได้โดยไม่ต้องสร้าง GUI (AC-1)
   - test patch ได้ตรง ๆ ด้วย `mock.patch("database_connect_gui._belongs_to_profile", wraps=app._belongs_to_profile)` / `side_effect=...` (AC-3, AC-4, AC-6, AC-7) — ทุกจุดที่เรียกต้องอ้างผ่านชื่อ global ตอน runtime (ห้าม bind เป็น default argument, ห้าม alias เก็บไว้ใน local/attribute ตอน import)
   - เข้ากับรูปแบบเดิมของไฟล์ที่ helper ล้วน (`_quote_identifier_if_needed`, `_tables_select_sql`, `_target_summary_text`) เป็นฟังก์ชันระดับ module อยู่แล้ว
2. **branch quote แยกชัดต่อ DB** — เพิ่ม branch `PostgreSQL` แยกออกจาก fallback ทั้งใน `_quote_identifier_if_needed` และ `_tables_select_sql` โดย fallback (db_type ที่ไม่รู้จัก) มี comment ระบุว่าตั้งใจใช้กฎ PostgreSQL (D-1) ไม่ raise ไม่ log ไม่เพิ่ม branch backtick / bracket ใน `_quote_identifier_if_needed` (D-2)

### ไฟล์ที่แก้

| ไฟล์ | หน้าที่ / สิ่งที่เปลี่ยน |
| --- | --- |
| `database_connect_gui.py` | เพิ่ม `_belongs_to_profile`; ให้ `DatabaseGUI.delete_profile` และ `DatabaseGUI._delete_profile_jobs_and_groups` ใช้ predicate นี้ทั้ง 4 จุด; เขียน branch ใน `_quote_identifier_if_needed` และ `_tables_select_sql` ใหม่ให้ชัด; ปรับ docstring |
| `tests/test_r18_*.py` | test ใหม่ของ Round 18 (qa-tester เป็นผู้เขียน) — ห้ามแก้ test เดิม |

ไม่มีไฟล์ใหม่ใน source ไม่มี data model / schema / รูปแบบไฟล์ save เปลี่ยน

### Interface

#### 1. `_belongs_to_profile` (ใหม่, ระดับ module)

วางไว้ใกล้ helper ระดับ module อื่น (เช่น ก่อน `_quote_identifier_if_needed` ราวบรรทัด 536)

```python
def _belongs_to_profile(item: Any, profile_name: str) -> bool:
    """True when `item` is a dict whose "profile" equals `profile_name` exactly
    (no strip / case folding). Shared by the Job and Script Group filters of
    delete_profile and _delete_profile_jobs_and_groups."""
    return isinstance(item, dict) and item.get("profile") == profile_name
```

- ต้องคืนค่า `bool` จริงทุกกรณีในตาราง AC-2 (non-dict → `False` จาก `isinstance`, dict → ผลของ `==`)
- เงื่อนไขต้องเท่ากับของเดิมทุกตัวอักษร (ห้าม strip / lower — นอกขอบเขต)

#### 2. `DatabaseGUI.delete_profile` (แก้)

แทนเงื่อนไขในการนับ 2 จุด (บรรทัด ~11956–11963):

```python
profile_jobs = [
    job for job in getattr(self, "saved_jobs", [])
    if _belongs_to_profile(job, profile_name)
]
profile_groups = [
    group for group in self._ensure_script_groups_loaded()
    if _belongs_to_profile(group, profile_name)
]
```

ส่วนอื่น (dialog, rollback ของ `save_profiles`, notes, messagebox) ไม่แตะ

#### 3. `DatabaseGUI._delete_profile_jobs_and_groups` (แก้)

แทนเงื่อนไข 2 จุด (บรรทัด ~12010–12013 และ ~12030–12033):

```python
removed_jobs = [job for job in jobs if _belongs_to_profile(job, profile_name)]
...
groups[:] = [
    group for group in groups
    if not _belongs_to_profile(group, profile_name)
]
```

- กลไก `removed_ids` (ใช้ `id(job)`), rollback, `_checked_job_ids`, การเช็ค `len(groups) == len(groups_before)` เพื่อข้าม `save_script_groups`, `_refresh_script_groups_window(None)` และข้อความ notes คงเดิม
- เรียก predicate กับ Script Group แต่ละตัวครั้งเดียว (ตามเดิม) — ทำให้ AC-7 ที่ patch predicate ให้คืน `True` เฉพาะตัวที่เลือกได้ผลตรง
- ปรับ docstring ให้ระบุว่า Job / Script Group "ของ Profile" ตัดสินด้วย `_belongs_to_profile`

#### 4. `_quote_identifier_if_needed` (แก้ branch)

```python
def _quote_identifier_if_needed(name: Any, db_type: str) -> str:
    """Quote `name` with "..." only when the dialect requires it (upper case,
    special chars, leading digit, reserved word) - SQLAlchemy
    identifier_preparer.quote. Oracle uses OracleDialect, PostgreSQL uses
    PGDialect; any other db_type (unknown, or MySQL / SQL Server called
    directly) falls back to PostgreSQL rules on purpose."""
    if db_type == "Oracle":
        from sqlalchemy.dialects.oracle.base import OracleDialect as dialect_cls
    elif db_type == "PostgreSQL":
        from sqlalchemy.dialects.postgresql.base import PGDialect as dialect_cls
    else:
        # Fallback: unknown db_type (and MySQL / SQL Server when called directly)
        # intentionally use PostgreSQL quoting rules - keeps previous behaviour.
        from sqlalchemy.dialects.postgresql.base import PGDialect as dialect_cls
    return dialect_cls().identifier_preparer.quote(str(name))
```

- ยังใช้ base dialect (`...oracle.base`, `...postgresql.base`) ไม่ต้องมี driver (AC-16)

#### 5. `_tables_select_sql` (แก้ branch)

```python
def _tables_select_sql(db_type: str, database: Any, schema: Any, table: Any) -> str:
    """SELECT * for a row (Database, Schema, Table) of the Tables window.
    SQL Server: [db].[schema].[table]; MySQL: `schema`.`table`;
    PostgreSQL / Oracle: schema.table quoted only when needed; any other
    db_type falls back to PostgreSQL rules on purpose."""
    if db_type == "Microsoft SQL Server":
        ...  # เดิม ไม่แตะ
    if db_type == "MySQL":
        ...  # เดิม ไม่แตะ
    if db_type == "PostgreSQL":
        quote_rules = "PostgreSQL"
    elif db_type == "Oracle":
        quote_rules = "Oracle"
    else:
        # Fallback: unknown db_type intentionally uses PostgreSQL quoting rules.
        quote_rules = "PostgreSQL"
    return (
        f"SELECT * FROM {_quote_identifier_if_needed(schema, quote_rules)}"
        f".{_quote_identifier_if_needed(table, quote_rules)}"
    )
```

- branch SQL Server / MySQL คงโค้ดเดิมทุกตัวอักษร (AC-13)
- fallback ส่ง `"PostgreSQL"` ให้ `_quote_identifier_if_needed` ซึ่งได้ผลเท่ากับส่ง db_type ที่ไม่รู้จักไปตรง ๆ แบบเดิม (ทั้งสองทางลงเอยที่ PGDialect) → AC-14 ผลเท่า `"PostgreSQL"` ทุกกรณี รวม `"oracle"` / `"mysql"` ตัวพิมพ์เล็ก

### Data model / schema

ไม่เปลี่ยน

### ความเสี่ยงและผลกระทบ

| ความเสี่ยง | การรับมือ |
| --- | --- |
| test ของ AC-3/4/6/7 patch predicate ไม่ติด ถ้าโค้ดอ้างผ่าน alias / default arg | เรียก `_belongs_to_profile(...)` ตรง ๆ ผ่านชื่อ global ในทุกจุด |
| เผลอเปลี่ยนเงื่อนไข (เช่นใส่ `.strip()`) ทำให้พฤติกรรมเปลี่ยน | predicate ต้องเป็น `isinstance(item, dict) and item.get("profile") == profile_name` ตามเดิม; AC-2 ครอบ |
| ใส่ branch backtick / bracket ใน `_quote_identifier_if_needed` เกิน spec | ห้าม (D-2); AC-15 ตรวจ |
| ลำดับ branch ใน `_tables_select_sql` ทำให้ SQL Server / MySQL ไปตก branch อื่น | branch SQL Server / MySQL ยังอยู่บนสุดและ `return` ทันทีเหมือนเดิม |
| test เดิมที่อ้างโครงสร้างภายใน (stub ของ `delete_profile`) | stub เรียกเมธอดบน instance เหมือนเดิม predicate เป็น module-level จึงไม่ต้องมี attribute ใหม่บน stub; AC-9 / AC-17 / AC-18 ตรวจ |

หมายเหตุ (นอกขอบเขต — ไม่แก้ใน Round นี้): ในไฟล์ยังมีจุดอื่นที่กรองด้วย `.get("profile") == ...` โดยไม่เช็ค `isinstance` (ราวบรรทัด 1198, 4818, 5204, 5537, 5763, 10168) spec จำกัดแค่ 4 จุดใน `delete_profile` / `_delete_profile_jobs_and_groups` จึงไม่แตะ
