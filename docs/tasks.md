# Tasks — database_connect_gui

> งานที่เสร็จแล้วถูกลบออกจากไฟล์นี้เพื่อลด token ตามคำสั่งผู้ใช้ — ดูย้อนหลังได้จาก git history (Round 1–15: `git show ef6d896:docs/<file>`, Round 16: `git show 1373c92:docs/<file>`, Round 17: `git show b790c74:docs/<file>`, Round 18: `git show 356eab5:docs/<file>`, Round 19: `git show ce76624:docs/<file>`, Round 20–21: `git show 5604d6e:docs/<file>`, Review 15–17 Dec W1–W18: `git show d35d6eb:docs/<file>`, W19–W20: `git show daf14a3:docs/<file>`, W21 + Refactor handoff glue: `git show 394427a:docs/<file>`, Round 24: `git show 2dbef2a:docs/<file>`, Round 25: `git show 45f5e94:docs/<file>`, Round 26: `git show 6edc0d8:docs/<file>`)

## งานเปิด

### หลัง Round 26 — ผู้ใช้อนุมัติ 2026-12-24 "ทำเลย"
- [x] T36: test ที่ใช้ clipboard จริงของ Windows ให้ใช้ clipboard จำลอง (แก้เฉพาะ `tests/`, ไม่แตะ source, ไม่ต้อง build exe)
  - สาเหตุ: clipboard ใช้ร่วมทั้งเครื่อง → ล้มสุ่มด้วยค่า '' เมื่อมี process อื่นเขียน clipboard (ชุด test ขนาน/Robot/ผู้ใช้ copy); รันเดี่ยวผ่าน
  - ไฟล์: test_r15_treeview_duplicate_columns, test_thai_layout_clipboard, test_r14_run_redaction, test_r25_t7_export_log, test_r25_t7_qa_extra, test_r26_b3_context_menu, test_r26_c3_ctrl_keys, test_r26_ctrl_key_characterization
  - ทำอะไร: patch `clipboard_get`/`clipboard_append`/`clipboard_clear` (และ `selection_get(selection='CLIPBOARD')` ถ้ามี) ของ root/widget ด้วย fake ที่เก็บค่าใน memory; assertion เดิมต้องคงความเข้มเท่าเดิม; ถ้า test ใดตั้งใจตรวจ clipboard จริง/คีย์จริง (layout ไทย) ให้คงไว้และรายงาน
  - Test: รันทั้งชุดผ่าน + รัน 8 ไฟล์นี้ขณะมีสคริปต์อีก process เขียน clipboard ทุก 5 ms แล้วต้องผ่าน
  - QA T36: เพิ่ม tests/_fake_clipboard.py (fake ระดับ Tcl: clipboard, selection get CLIPBOARD, ::tk::GetSelection ใน memory ครอบคลุม <<Paste>> ของ Tk ด้วย) แล้วเรียก install(root) ใน 6 ไฟล์; test_r14 ใช้ mock อยู่แล้ว, test_r25_t7_qa_extra สืบทอด setUp จาก export_log. 8 ไฟล์ผ่าน 169 test (skipped 3 = layout); ทั้งชุด Ran 2848 OK (skipped=5). ข้อ hammer: root.update() หลัง focus_force บนหน้าต่างที่ map ค้าง/ช้าสุ่มเมื่อมี process เขียน clipboard ถี่ — เกิดกับ test เดิมด้วย (ตรวจกับ HEAD) ไม่เกี่ยวค่า clipboard แก้ใน tests ไม่ได้
- Round 27: กลุ่ม D (D1–D4, AC-33..AC-39) ดู `docs/spec.md`; 🟢 6 ข้อใน `docs/review.md`
- `robot_tests/`: ยังไม่มี Robot case ของ T35 (saved_jobs.json แบบเก่าที่เขียนกลับไม่ได้ → ข้อความขึ้น Execution Logs ครั้งเดียว)
