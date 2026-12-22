*** Settings ***
Documentation     Round 26 — สิ่งที่ unittest ทดสอบไม่ได้ (กดคีย์จริง / หน้าต่างจริง)
...
...               tag round26          = ล็อกพฤติกรรมที่ต้องคงเดิม (ผ่านตั้งแต่ตอนนี้)
...               tag round26-pending  = เคสที่ล็อกพฤติกรรมใหม่ รอ task แก้ (T21/T26/T27/T30) จะ fail จนกว่าจะแก้
...                                      รันปกติ (ไม่ใส่ --include) เคสเหล่านี้ถูก SKIP อัตโนมัติ
...                                      สั่งรันด้วย:  --include round26-pending   (หรือ --include pending-T21 ฯลฯ)
...               หลัง task แก้เสร็จและเคสผ่านแล้ว ให้ลบ tag round26-pending / pending-Txx ออกจากเคสนั้น
Library           ../DBConnectorLibrary.py
Test Tags         round26
Test Setup        เปิดโปรแกรมแล้วเชื่อมต่อ
Test Teardown     ปิดโปรแกรมและคืน clipboard


*** Variables ***
${ACC_BOTH}       SELECT * FROM ACCOUNTS WHERE ACCOUNT_NO IN ('1', '2') AND ACCOUNT_NO NOT IN ('9')
${ACC_NOT_ONLY}   SELECT * FROM ACCOUNTS WHERE ACCOUNT_NO NOT IN ('9')
${ACC_IN_ONLY}    SELECT * FROM ACCOUNTS WHERE ACCOUNT_NO IN ('1')
${SKIP_TEXT}      ข้ามการผูก Excel เดิม


*** Test Cases ***
# ============================== T21: Ctrl+key ==============================
R26_T21_1 กล่องค้นหา Ctrl+C ไม่มี selection ต้องไม่ล้าง clipboard
    [Tags]    round26-pending    pending-T21
    [Setup]    เปิดโปรแกรมเฉพาะเมื่อสั่งรันเคสที่รอ task
    เปิดกล่องค้นหาในหน้าต่าง Load Excel
    ตั้ง clipboard เป็น    KEEP
    ตั้งข้อความในช่อง    search    abc
    กดคีย์ลัด Ctrl ที่ช่อง    search    C
    clipboard ต้องเป็น    KEEP
    ข้อความในช่องต้องเป็น    search    abc

R26_T21_2 กล่องค้นหา Ctrl+X ไม่มี selection ต้องไม่ล้าง clipboard
    [Tags]    round26-pending    pending-T21
    [Setup]    เปิดโปรแกรมเฉพาะเมื่อสั่งรันเคสที่รอ task
    เปิดกล่องค้นหาในหน้าต่าง Load Excel
    ตั้ง clipboard เป็น    KEEP
    ตั้งข้อความในช่อง    search    abc
    กดคีย์ลัด Ctrl ที่ช่อง    search    X
    clipboard ต้องเป็น    KEEP
    ข้อความในช่องต้องเป็น    search    abc

R26_T21_3 กล่องค้นหา Ctrl+V ตอน clipboard ว่างต้องไม่ลบข้อความที่เลือก
    [Tags]    round26-pending    pending-T21
    [Setup]    เปิดโปรแกรมเฉพาะเมื่อสั่งรันเคสที่รอ task
    เปิดกล่องค้นหาในหน้าต่าง Load Excel
    ล้าง clipboard
    ตั้งข้อความในช่อง    search    abcdef    1    3
    กดคีย์ลัด Ctrl ที่ช่อง    search    V
    ข้อความในช่องต้องเป็น    search    abcdef

R26_T21_4 กล่องค้นหา Ctrl+Alt+คีย์ ต้องไม่ถูกดักเป็น Ctrl+คีย์
    [Tags]    round26-pending    pending-T21
    [Setup]    เปิดโปรแกรมเฉพาะเมื่อสั่งรันเคสที่รอ task
    เปิดกล่องค้นหาในหน้าต่าง Load Excel
    ตั้ง clipboard เป็น    KEEP
    FOR    ${key}    IN    A    C    V    X
        ตั้งข้อความในช่อง    search    abcdef    1    3
        ${result}=    กดคีย์ลัด Ctrl ที่ช่อง    search    ${key}    alt=${True}
        Should Be Equal    ${result}    passed
        ...    msg=Ctrl+Alt+${key} ในกล่องค้นหาถูกโปรแกรมดักไว้ (ต้องปล่อยผ่าน)
    END
    clipboard ต้องเป็น    KEEP

R26_T21_5 ช่อง Entry (db_user) Ctrl+Alt+คีย์ ต้องไม่ถูกดักเป็น Ctrl+คีย์
    [Tags]    round26-pending    pending-T21
    [Setup]    เปิดโปรแกรมเฉพาะเมื่อสั่งรันเคสที่รอ task
    ตั้ง clipboard เป็น    KEEP
    FOR    ${key}    IN    A    C    V    X
        ตั้งข้อความในช่อง    entry    abcdef    1    3
        ${result}=    กดคีย์ลัด Ctrl ที่ช่อง    entry    ${key}    alt=${True}
        Should Be Equal    ${result}    passed
        ...    msg=Ctrl+Alt+${key} ในช่อง Entry ถูกโปรแกรมดักไว้ (ต้องปล่อยผ่าน)
    END
    clipboard ต้องเป็น    KEEP

R26_T21_6 SQL Editor (Text) Ctrl+Alt+คีย์ ต้องไม่ถูกดักเป็น Ctrl+คีย์
    [Tags]    round26-pending    pending-T21
    [Setup]    เปิดโปรแกรมเฉพาะเมื่อสั่งรันเคสที่รอ task
    ตั้ง clipboard เป็น    KEEP
    FOR    ${key}    IN    A    C    V    X    Y    Z
        ตั้งข้อความในช่อง    text    abcdef    1    3
        ${result}=    กดคีย์ลัด Ctrl ที่ช่อง    text    ${key}    alt=${True}
        Should Be Equal    ${result}    passed
        ...    msg=Ctrl+Alt+${key} ใน SQL Editor ถูกโปรแกรมดักไว้ (ต้องปล่อยผ่าน)
    END
    clipboard ต้องเป็น    KEEP

R26_T21_7 Entry ปกติ Ctrl+C คัดลอกข้อความที่เลือก
    [Tags]    คีย์ลัด
    ตั้ง clipboard เป็น    KEEP
    ตั้งข้อความในช่อง    entry    hello    1    4
    ${result}=    กดคีย์ลัด Ctrl ที่ช่อง    entry    C
    Should Be Equal    ${result}    intercepted
    clipboard ต้องเป็น    ell
    ข้อความในช่องต้องเป็น    entry    hello

R26_T21_8 Entry ปกติ Ctrl+V วางทับข้อความที่เลือก และ Ctrl+A เลือกทั้งหมด
    [Tags]    คีย์ลัด
    ตั้ง clipboard เป็น    XY
    ตั้งข้อความในช่อง    entry    hello    1    4
    กดคีย์ลัด Ctrl ที่ช่อง    entry    V
    ข้อความในช่องต้องเป็น    entry    hXYo
    กดคีย์ลัด Ctrl ที่ช่อง    entry    A
    ข้อความที่เลือกในช่องต้องเป็น    entry    hXYo

R26_T21_9 SQL Editor (Text) ปกติ Ctrl+C / Ctrl+V / Ctrl+X ทำงาน
    [Tags]    คีย์ลัด
    ตั้งข้อความในช่อง    text    select 1    0    6
    กดคีย์ลัด Ctrl ที่ช่อง    text    C
    clipboard ต้องเป็น    select
    ตั้ง clipboard เป็น    ZZ
    กดคีย์ลัด Ctrl ที่ช่อง    text    V
    ข้อความในช่องต้องเป็น    text    ZZ 1
    ตั้งข้อความในช่อง    text    abcdef    1    3
    กดคีย์ลัด Ctrl ที่ช่อง    text    X
    clipboard ต้องเป็น    bc
    ข้อความในช่องต้องเป็น    text    adef

R26_T21_10 กล่องค้นหาปกติ: C/X ตอนมี selection, V ตัด whitespace, A เลือกทั้งหมด
    [Tags]    คีย์ลัด
    เปิดกล่องค้นหาในหน้าต่าง Load Excel
    ตั้งข้อความในช่อง    search    abcdef    1    3
    กดคีย์ลัด Ctrl ที่ช่อง    search    C
    clipboard ต้องเป็น    bc
    ข้อความในช่องต้องเป็น    search    abcdef
    กดคีย์ลัด Ctrl ที่ช่อง    search    X
    clipboard ต้องเป็น    bc
    ข้อความในช่องต้องเป็น    search    adef
    ตั้ง clipboard เป็น    ${SPACE}${SPACE}q7${SPACE}${SPACE}
    ตั้งข้อความในช่อง    search    adef    1    3
    กดคีย์ลัด Ctrl ที่ช่อง    search    V
    ข้อความในช่องต้องเป็น    search    aq7f
    กดคีย์ลัด Ctrl ที่ช่อง    search    A
    ข้อความที่เลือกในช่องต้องเป็น    search    aq7f

# ============================== T26: IN / NOT IN ==============================
R26_T26_1 Reset dialog: acc IN กับ acc NOT IN ต้องมีป้ายต่างกัน
    [Tags]    round26-pending    pending-T26
    [Setup]    เปิดโปรแกรมเฉพาะเมื่อสั่งรันเคสที่รอ task
    ตั้งสถานะ Excel parameter แบบ IN-list    ${ACC_BOTH}
    ...    IN ACCOUNT_NO    '1', '2'
    ...    NOT IN ACCOUNT_NO    '9'
    เปิดหน้าต่าง Reset Parameter
    ป้ายคอลัมน์ใน Reset Parameter ต้องเป็น    IN ACCOUNT_NO    NOT IN ACCOUNT_NO

R26_T26_2 Edit Job: job เก่าผูก IN x แต่ template มีแค่ NOT IN ต้องข้ามการผูกและแจ้งใน Execution Logs
    [Tags]    round26-pending    pending-T26
    [Setup]    เปิดโปรแกรมเฉพาะเมื่อสั่งรันเคสที่รอ task
    เพิ่ม Job เก่าที่ผูก Excel ไว้ในหน่วยความจำ    JOB_OLD_IN    ${ACC_NOT_ONLY}    ${ACC_NOT_ONLY}
    ...    IN ACCOUNT_NO    IN_COLUMN    '1'
    เปิดหน้าต่าง Edit Job ของ    JOB_OLD_IN
    Log ต้องมีข้อความ    ${SKIP_TEXT}
    Log ต้องมีข้อความ    'IN ACCOUNT_NO'

R26_T26_3 Edit Job: job ที่ผูก IN x และ template ยังมี IN x ต้องไม่ถูกข้าม
    [Tags]    การผูก Excel
    เพิ่ม Job เก่าที่ผูก Excel ไว้ในหน่วยความจำ    JOB_OK_IN    ${ACC_IN_ONLY}    ${ACC_IN_ONLY}
    ...    IN ACCOUNT_NO    IN_COLUMN    '1'
    เปิดหน้าต่าง Edit Job ของ    JOB_OK_IN
    Log ต้องไม่มีข้อความ    ${SKIP_TEXT}

R26_T26_4 Edit Script: script เก่าผูก IN x แต่ template มีแค่ NOT IN ต้องข้ามการผูกและแจ้งใน Execution Logs
    [Tags]    round26-pending    pending-T26
    [Setup]    เปิดโปรแกรมเฉพาะเมื่อสั่งรันเคสที่รอ task
    เปิดหน้าต่าง Script Groups
    สร้างกลุ่ม    G_OLD
    เพิ่ม Script เก่าที่ผูก Excel ไว้ในกลุ่มในหน่วยความจำ    G_OLD    S_OLD_IN    ${ACC_NOT_ONLY}    ${ACC_NOT_ONLY}
    ...    IN ACCOUNT_NO    IN_COLUMN    '1'
    เปิดหน้าต่าง Edit Script ของ    G_OLD    S_OLD_IN
    Log ต้องมีข้อความ    ${SKIP_TEXT}
    Log ต้องมีข้อความ    'IN ACCOUNT_NO'

R26_T26_5 Edit Script: script ที่ผูก IN x และ template ยังมี IN x ต้องไม่ถูกข้าม
    [Tags]    การผูก Excel
    เปิดหน้าต่าง Script Groups
    สร้างกลุ่ม    G_OK
    เพิ่ม Script เก่าที่ผูก Excel ไว้ในกลุ่มในหน่วยความจำ    G_OK    S_OK_IN    ${ACC_IN_ONLY}    ${ACC_IN_ONLY}
    ...    IN ACCOUNT_NO    IN_COLUMN    '1'
    เปิดหน้าต่าง Edit Script ของ    G_OK    S_OK_IN
    Log ต้องไม่มีข้อความ    ${SKIP_TEXT}

# ============================== T27: Mapping saved ==============================
R26_T27_1 save mapping ถูกปฏิเสธ (table_mappings อ่านไม่ได้) ข้อความสำเร็จต้องไม่มี Mapping saved
    [Tags]    round26-pending    pending-T27
    [Setup]    เปิดโปรแกรมเฉพาะเมื่อสั่งรันเคสที่รอ task
    ทำให้ไฟล์ table_mappings อ่านไม่ได้แล้วโหลดใหม่
    กด Insert & Save Mapping ใน Table Data    TBL    COL    variable    x
    ข้อความ Success ล่าสุดต้องมี    ✅ Inserted 1 column(s)!    {TABLE_TBL_COL}
    ข้อความ Success ล่าสุดต้องไม่มี    Mapping saved
    ไฟล์ table_mappings ต้องมีเนื้อหาเป็น    {broken

R26_T27_2 save mapping สำเร็จ ข้อความต้องมี Mapping saved และเขียนไฟล์
    [Tags]    mapping
    กด Insert & Save Mapping ใน Table Data    TBL    COL    variable    x
    ข้อความ Success ล่าสุดต้องมี    ✅ Inserted 1 column(s)!    📌 Mapping saved for future use
    ไฟล์ table_mappings ต้องมีคอลัมน์ของตาราง    TBL    COL

# ============================== T30: backslash in Table Data ==============================
R26_T30_1 Table Data แทนเงื่อนไขเดิมด้วยค่าที่มี backslash-1 ต้องได้ค่าตรงตัว
    [Tags]    round26-pending    pending-T30
    [Setup]    เปิดโปรแกรมเฉพาะเมื่อสั่งรันเคสที่รอ task
    ${value}=    Evaluate    r"\\1"
    ${expected}=    Evaluate    r"SELECT * FROM T WHERE col = '\\1'"
    พิมพ์ SQL    SELECT * FROM T WHERE col = 'old'
    กด Insert & Save Mapping ใน Table Data    TBL    COL    raw    ${value}
    SQL ในช่อง Editor ต้องเป็น    ${expected}

R26_T30_2 Table Data แทนเงื่อนไขเดิมด้วยค่าที่มี backslash เช่น path ต้องไม่ error และได้ค่าตรงตัว
    [Tags]    round26-pending    pending-T30
    [Setup]    เปิดโปรแกรมเฉพาะเมื่อสั่งรันเคสที่รอ task
    ${value}=    Evaluate    r"C:\\dir"
    ${expected}=    Evaluate    r"SELECT * FROM T WHERE col = 'C:\\dir'"
    พิมพ์ SQL    SELECT * FROM T WHERE col = 'old'
    กด Insert & Save Mapping ใน Table Data    TBL    COL    raw    ${value}
    SQL ในช่อง Editor ต้องเป็น    ${expected}

R26_T30_3 Table Data ต่อท้ายชื่อคอลัมน์เปล่าด้วยค่าที่มี backslash-1 ต้องได้ค่าตรงตัว (แบบ bare column)
    [Tags]    round26-pending    pending-T30
    [Setup]    เปิดโปรแกรมเฉพาะเมื่อสั่งรันเคสที่รอ task
    ${value}=    Evaluate    r"a\\1"
    ${expected}=    Evaluate    r"SELECT * FROM T WHERE col = 'a\\1'"
    พิมพ์ SQL    SELECT * FROM T WHERE col
    กด Insert & Save Mapping ใน Table Data    TBL    COL    raw    ${value}
    SQL ในช่อง Editor ต้องเป็น    ${expected}

R26_T30_4 Table Data ค่าปกติ (ไม่มี backslash) ผลต้องเท่าเดิม ทั้งแทนเงื่อนไขเดิมและต่อท้ายคอลัมน์เปล่า
    [Tags]    mapping
    พิมพ์ SQL    SELECT * FROM T WHERE col = 'old'
    กด Insert & Save Mapping ใน Table Data    TBL    COL    raw    abc    de
    SQL ในช่อง Editor ต้องเป็น    SELECT * FROM T WHERE col in ('abc', 'de')
    พิมพ์ SQL    SELECT * FROM T WHERE col
    กด Insert & Save Mapping ใน Table Data    TBL    COL    raw    abc
    SQL ในช่อง Editor ต้องเป็น    SELECT * FROM T WHERE col = 'abc'


*** Keywords ***
เปิดโปรแกรมแล้วเชื่อมต่อ
    เปิดโปรแกรมด้วยข้อมูลทดสอบ
    เชื่อมต่อฐานข้อมูลทดสอบ
    จำ clipboard เดิมของเครื่อง

เปิดโปรแกรมเฉพาะเมื่อสั่งรันเคสที่รอ task
    [Documentation]    เคส round26-pending ถูกข้ามถ้าไม่ได้สั่ง --include round26-pending (หรือ pending-Txx)
    ${wanted}=    Evaluate
    ...    any(t.lower() == 'round26-pending' or t.lower().startswith('pending-') for t in $OPTIONS['include'])
    Skip If    not ${wanted}
    ...    เคสที่รอ task Round 26 — สั่งรันด้วย --include round26-pending
    เปิดโปรแกรมแล้วเชื่อมต่อ

ปิดโปรแกรมและคืน clipboard
    Run Keyword And Ignore Error    คืน clipboard เดิมของเครื่อง
    ปิดโปรแกรม
