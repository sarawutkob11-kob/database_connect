*** Settings ***
Documentation     S2: ปิดโปรแกรม / Stop ระหว่าง Export Excel
Library           ../DBConnectorLibrary.py
Test Setup        เปิดโปรแกรมแล้วรัน Jobs ให้มีหน้าต่างผลลัพธ์
Test Teardown     ปิดโปรแกรม


*** Test Cases ***
S2 ปิดโปรแกรมตอนเขียนแถว ไฟล์เดิมอยู่และไม่เหลือ temp
    หน่วง Export Excel ไว้ตอน    เขียนแถว
    เริ่ม Export ทับไฟล์เดิม    write.xlsx
    กดปิดโปรแกรมระหว่าง Export Excel
    ไฟล์ปลายทางต้องเป็นของเดิม
    ต้องไม่เหลือไฟล์ temp ของ Export Excel

S2 ปิดโปรแกรมตอนบันทึกไฟล์ ไฟล์เดิมอยู่และไม่เหลือ temp
    หน่วง Export Excel ไว้ตอน    บันทึกไฟล์
    เริ่ม Export ทับไฟล์เดิม    save.xlsx
    กดปิดโปรแกรมระหว่าง Export Excel
    ไฟล์ปลายทางต้องเป็นของเดิม
    ต้องไม่เหลือไฟล์ temp ของ Export Excel

S2 ปิดโปรแกรมตอนไฟล์ปลายทางถูกล็อก เก็บ temp และบอก path ใน log
    หน่วง Export Excel ไว้ตอน    แทนที่ไฟล์
    เริ่ม Export ทับไฟล์เดิม    locked.xlsx
    กดปิดโปรแกรมระหว่าง Export Excel
    ไฟล์ปลายทางต้องเป็นของเดิม
    ต้องเก็บไฟล์ temp ที่สมบูรณ์ไว้ และ path อยู่ในไฟล์ log

S2 กด Stop ก่อนมีชีตสำเร็จ ไฟล์เดิมอยู่และไม่เหลือ temp
    ${sql}=    SQL ที่ใช้เวลานาน
    พิมพ์ SQL    ${sql}
    บันทึก SQL เป็น Job ชื่อ    LONG_JOB
    ติ๊กออก Job    JOB_ACCOUNTS    JOB_STATUS
    ติ๊ก Job    LONG_JOB
    หน่วง Export Excel ไว้ตอน    แทนที่ไฟล์
    เริ่ม Export ทับไฟล์เดิม    stop.xlsx
    รอ 2 วินาที
    กด Stop
    รอจนรันเสร็จ    timeout=15
    ไฟล์ปลายทางต้องเป็นของเดิม
    ต้องไม่เหลือไฟล์ temp ของ Export Excel


*** Keywords ***
เปิดโปรแกรมแล้วรัน Jobs ให้มีหน้าต่างผลลัพธ์
    เปิดโปรแกรมด้วยข้อมูลทดสอบ
    เชื่อมต่อฐานข้อมูลทดสอบ
    ติ๊ก Job    JOB_ACCOUNTS    JOB_STATUS
    กด Run All Jobs
    รอจนรันเสร็จ
    ต้องมีหน้าต่างผลลัพธ์เปิดอยู่

เริ่ม Export ทับไฟล์เดิม
    [Arguments]    ${name}
    ตั้งไฟล์ที่จะบันทึกเป็น    ${name}
    เขียนไฟล์เดิมไว้ที่ปลายทาง
    ตอบหน้าต่างยืนยันถัดไปว่า    No
    กด Export Excel
