# Tasks — database_connect_gui

> งานที่เสร็จแล้ว (Round 1–21) ถูกลบออกจากไฟล์นี้เพื่อลด token ตามคำสั่งผู้ใช้ — ดูย้อนหลังได้จาก git history (Round 1–15: `git show ef6d896:docs/<file>`, Round 16: `git show 1373c92:docs/<file>`, Round 17: `git show b790c74:docs/<file>`, Round 18: `git show 356eab5:docs/<file>`, Round 19: `git show ce76624:docs/<file>`, Round 20–21: `git show 5604d6e:docs/<file>`)

## งานค้าง

- [x] W1 (review 15 Dec 🟡 #1) design.md "Live contract" ให้ตรงโค้ด Round 23
- [x] W2 (🟡 #2) ACK `busy` หลังสลับ Profile ล้มเหลว: log/contract ระบุว่า connection เดิมอาจถูกปิด
- [x] W3+W4 (🟡 #3, #4) snapshot field ก่อนสลับ, คืนค่าเมื่อล้มเหลว, ไม่ตั้ง `_active_profile` ผิดเมื่อคืนไม่ได้ + log เตือน
  - [x] tests เดิม 4 ข้อ (ปรับตามพฤติกรรม snapshot แล้ว)  — เดิม: (`test_handoff_group`: test_switch_failure_restores_combo_without_messagebox; `test_handoff_group_qa` T105: attribute_missing, restore_load_also_fails, restore_log_has_no_credentials) ยึดพฤติกรรมเก่า (restore ด้วย `load_profile_data(previous)`) — ต้องให้ qa-tester ปรับ
- [x] W5 (🟡 #5) `get_connection_string` ใช้ sqlalchemy `URL.create` (encode user/host/database)
- [x] W6 deferred reset `after(500)` ค้างหลังสลับ Profile ล้มเหลว: cancel เมื่อ restore สำเร็จ (tests: tests/test_handoff_restore_w.py `test_qa_w6_*`)
- [x] W8 (review 🟡 รอบสอง) restore หลังสลับ Profile ล้มเหลวต้องคืน Excel session ด้วย (snapshot/restore ใน `_handoff_form_snapshot`/`_handoff_restore_form`) + คืน SQL เมื่อ sql_context เป็น disabled (tests: tests/test_handoff_restore_w.py `test_qa_w8_*`)

(ยังไม่มี Round ที่กำลังทำ)
