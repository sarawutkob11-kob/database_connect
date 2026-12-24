*** Settings ***
Documentation     T35 — ข้อความที่เกิดระหว่างเปิดโปรแกรมต้องขึ้นในแท็บ Execution Logs
Library           ../DBConnectorLibrary.py
Test Tags         round26


*** Test Cases ***
R26_T35_1 saved_jobs.json แบบเก่าที่เขียนกลับไม่ได้ ข้อความขึ้น Execution Logs ครั้งเดียว
    [Setup]    เปิดโปรแกรมด้วย saved_jobs แบบเก่าที่เขียนกลับไม่ได้
    จำนวนบรรทัดใน Log ที่มีข้อความต้องเป็น    Cannot write migrated jobs back to saved_jobs.json    1
    จำนวนบรรทัดใน Log ที่มีข้อความต้องเป็น    Error loading jobs    0
    Job ต้องถูกโหลดครบและไฟล์เดิมไม่ถูกแก้
    [Teardown]    ปิดหลังคืนสิทธิ์ไฟล์


*** Keywords ***
ปิดหลังคืนสิทธิ์ไฟล์
    คืนสิทธิ์เขียน saved_jobs
    ปิดโปรแกรม
