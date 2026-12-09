# Spec — database_connect_gui

> งานที่เสร็จแล้ว (Round 1–19) ถูกลบออกจากไฟล์นี้เพื่อลด token ตามคำสั่งผู้ใช้ — ดูย้อนหลังได้จาก git history (Round 1–15: `git show ef6d896:docs/<file>`, Round 16: `git show 1373c92:docs/<file>`, Round 17: `git show b790c74:docs/<file>`, Round 18: `git show 356eab5:docs/<file>`, Round 19: `git show ce76624:docs/<file>`)

(ยังไม่มี Round ที่กำลังทำ)

## Round 20 — Planning Progress handoff: เปิด Connector และ preselect Script

### เป้าหมาย

ให้ผู้ใช้เรียก Database Connector จาก Planning Progress ผ่าน supported inter-process handoff เพื่อเปิดหรือยกหน้าต่าง Connector ที่มีอยู่ขึ้นมา และเตรียมหน้าจอโดยเลือก Script Group/Script เป้าหมายไว้ให้ตรวจสอบ ผู้ใช้เป็นผู้ตัดสินใจกด Run เอง จึงไม่ให้ Planning Progress สั่งรัน Query โดยตรง

### ขอบเขต

**In scope**
- กำหนด behavior contract สำหรับ handoff จาก Planning Progress ไปยัง Connector เพื่อระบุ Script Group และ Script ที่ต้อง preselect
- รองรับกรณี Connector ปิดอยู่และต้องเปิดขึ้นมาพร้อม selection และกรณี Connector เปิดอยู่แล้วซึ่งต้องใช้หน้าต่างเดิม ยกขึ้นด้านหน้า และเปลี่ยน selection ตาม handoff ล่าสุด
- ตรวจสอบ request และจัดการกรณีข้อมูลไม่ถูกต้อง, ไม่พบ Group/Script, หรือระบุเป้าหมายได้มากกว่าหนึ่งรายการ
- แสดงผลสำเร็จหรือข้อผิดพลาดใน UI ของ Connector โดยให้หน้าต่างที่เกี่ยวข้องมองเห็นและใช้งานต่อได้
- จำกัด handoff ไว้ภายใน Windows user account เดียวกัน และกำหนดให้การออกแบบ/ทดสอบไม่เปิดเผยข้อมูลลับ
- รักษาการเปิด Connector แบบเดิมเมื่อไม่มี handoff และพฤติกรรม single-instance เดิม
- ระบุแนวทางทดสอบด้วย `unittest` โดยไม่เชื่อมต่อฐานข้อมูลจริง

**Out of scope**
- การสั่ง Run อัตโนมัติหรือการรัน Query ก่อนผู้ใช้กด Run ใน Connector
- การส่ง SQL text, credentials, connection details หรือข้อมูลลับผ่าน handoff
- การให้ Planning Progress เชื่อมต่อฐานข้อมูลหรือรัน Query เอง
- การนำเข้าผลลัพธ์กลับ Planning Progress, field mapping หรือ workflow หลังการรัน
- การกำหนด transport/protocol, รูปแบบ payload, CLI, IPC mechanism หรือ API implementation ในขั้น PM; ให้ Architect เสนอแนวทางภายหลัง

### User stories

- ในฐานะผู้ใช้ Planning Progress ฉันต้องการเปิด Connector ไปยัง Script ที่เกี่ยวข้อง เพื่อให้ตรวจสอบ Group/Script และตัดสินใจกด Run ใน Connector เอง
- ในฐานะผู้ใช้ Connector ที่เปิดหน้าต่างค้างอยู่ ฉันต้องการให้การเรียกจาก Planning Progress นำหน้าต่างเดิมขึ้นมาและเลือก Script เป้าหมาย เพื่อไม่ต้องเปิดหน้าต่างซ้ำหรือค้นหา Script ใหม่
- ในฐานะผู้ใช้ ฉันต้องการเห็นข้อผิดพลาดเมื่อ handoff ระบุเป้าหมายไม่ถูกต้องหรือกำกวม เพื่อให้แก้การเลือกได้โดยไม่รัน Script ผิดตัว

### Acceptance criteria

- **AC-1 — เปิด Connector ที่ปิดอยู่:** Given Connector ไม่ได้กำลังทำงาน และ handoff ที่ผ่านการตรวจสอบระบุ Group/Script ได้ตรงหนึ่งรายการ, When Planning Progress ส่ง handoff, Then Connector เปิดขึ้นมา แสดงหน้าต่างหลัก และ preselect Group/Script ที่ระบุ โดยไม่เชื่อมต่อฐานข้อมูลหรือเริ่มรัน Script
- **AC-2 — ใช้หน้าต่างเดิม:** Given Connector เปิดอยู่แล้ว, When ได้รับ handoff ที่ถูกต้อง, Then Connector ไม่เปิดหน้าต่างหลักซ้ำ แต่นำหน้าต่างเดิมขึ้นด้านหน้าและ preselect Group/Script ตาม request ล่าสุด โดยไม่มีการรัน Script
- **AC-3 — ผู้ใช้เป็นผู้เริ่ม Run:** Given Connector แสดง selection ที่มาจาก handoff, When handoff เสร็จสมบูรณ์, Then สถานะเริ่มต้นยังเป็นการรอผู้ใช้ตรวจสอบ และต้องไม่มี Query execution จนกว่าผู้ใช้จะกด Run ใน Connector
- **AC-4 — Request ไม่ถูกต้อง:** Given handoff ขาดข้อมูลจำเป็นหรือมีค่าที่รูปแบบไม่ถูกต้อง, When Connector ตรวจสอบ request, Then Connector ปฏิเสธ request แสดงข้อผิดพลาดที่เข้าใจได้ใน UI และไม่เปลี่ยน selection หรือรัน Query
- **AC-5 — ไม่พบเป้าหมาย:** Given request ที่ผ่านการตรวจรูปแบบแล้วอ้างถึง Group หรือ Script ที่ไม่มีอยู่, When Connector ค้นหาเป้าหมาย, Then Connector แสดงข้อผิดพลาดใน UI, ไม่ preselect เป้าหมายอื่นแทน และไม่รัน Query
- **AC-6 — เป้าหมายกำกวม:** Given request ไม่สามารถแยก Group/Script ที่ตรงกันให้เหลือหนึ่งรายการได้ (รวมกรณี Group ชื่อซ้ำข้าม Profile หรือ Script identity ไม่เป็นเอกลักษณ์), When Connector resolve เป้าหมาย, Then Connector แจ้งว่าต้องระบุเป้าหมายให้ชัดเจน, ไม่เลือกโดยเดา และไม่รัน Query
- **AC-7 — Group/Script ผูกกับ Profile:** Given Group หรือ Script ชื่อเดียวกันอยู่ในหลาย Profile, When Connector ประมวลผล handoff, Then จะ preselect ได้ต่อเมื่อ request ระบุข้อมูลที่ทำให้ resolve เป็นเป้าหมายเดียวได้ มิฉะนั้นให้จัดการตาม AC-6 โดยไม่เปลี่ยน Profile หรือ selection ไปยังรายการที่เดาเอา
- **AC-8 — การรักษา single-instance และ backward compatibility:** Given Connector ถูกเปิดตามวิธีเดิมโดยไม่มี handoff, When ผู้ใช้เปิดโปรแกรม, Then พฤติกรรมเดิมยังคงอยู่; Given instance เดิมทำงานอยู่, When handoff ใหม่เข้ามา, Then มีเพียงหน้าต่างหลักเดิมที่ถูกนำขึ้นมาและรับ selection ใหม่
- **AC-9 — ขอบเขตความปลอดภัย:** Given handoff มาจาก Windows user account อื่น หรือ request ไม่ผ่านการตรวจสอบความถูกต้อง, When Connector รับ request, Then Connector ไม่ยอมรับเพื่อเปลี่ยน selection และไม่เริ่มการทำงานใด ๆ; การทดสอบต้องทำได้โดยไม่ใช้ credentials หรือข้อมูลจริง
- **AC-10 — Logging โดยไม่เปิดเผยข้อมูลลับ:** Given มี handoff สำเร็จหรือผิดพลาด, When Connector บันทึกเหตุการณ์, Then log ระบุผลและข้อมูลวินิจฉัยขั้นต่ำที่ไม่เป็นความลับ และต้องไม่มี SQL text, credentials หรือ connection details จาก handoff
- **AC-11 — การทดสอบโดยไม่ใช้ฐานข้อมูลจริง:** Given ชุด `unittest`, When ทดสอบ request validation, การ resolve เป้าหมาย, การเปิด/ยกหน้าต่าง, การแจ้งข้อผิดพลาด และผลข้างเคียงของ handoff, Then ทดสอบได้ด้วยการจำลองหรือ dependency ที่แยกจากฐานข้อมูล และยืนยันได้ว่า handoff ไม่เรียกการรัน Query

### ข้อจำกัด / สมมติฐาน

- การเลือก Group/Script เป็นการเตรียม UI เท่านั้น ไม่ได้ยืนยันว่า Query เชื่อมต่อหรือรันสำเร็จ
- Group แยกตาม DB Profile; การ resolve เป้าหมายต้องไม่เลือก Profile หรือ Script โดยการเดา
- Connector มีพฤติกรรม single-instance ตามเอกสารปัจจุบัน ซึ่งต้องคงไว้เมื่อเพิ่ม handoff
- Handoff ใช้ได้เฉพาะภายใน Windows user account เดียวกัน; วิธีบังคับใช้และการตรวจสอบให้ Architect ออกแบบหลังได้รับคำตอบเรื่อง security acceptance
- ต้องไม่ส่งหรือบันทึก SQL text, credentials หรือข้อมูลการเชื่อมต่อผ่าน handoff/log; การทดสอบใช้ข้อมูลจำลองและไม่ต่อ live DB
- Protocol และ transport ยังไม่ถูกเลือกใน spec นี้

### คำถามที่ยังไม่มีคำตอบ

1. Planning Progress จะระบุ Profile ด้วย identity ใด และใครเป็นเจ้าของ/รับผิดชอบ mapping Profile ระหว่างสองแอป?
2. Planning Progress จะ map ความสามารถ/รายการงานไปยัง Script Group และ Script อย่างไร; ชื่อเพียงพอหรือจำเป็นต้องมี stable key/identity ที่ไม่เปลี่ยนเมื่อ rename หรือไม่?
3. ผู้ใช้ต้องการให้เรียก Connector ผ่าน entry point/path ใด (เช่นตำแหน่ง executable หรือ launcher ที่ติดตั้งไว้)? การเลือกวิธีเรียกจริงและ protocol เป็นงานของ Architect หลังได้คำตอบ ไม่กำหนดไว้ใน spec นี้
4. ผู้มีอำนาจของทั้งสองแอปยอมรับ security boundary แบบ Windows user account เดียวกันหรือไม่ และมีข้อกำหนดเพิ่มเติมในการยืนยันผู้ส่ง/ป้องกัน request ปลอมหรือไม่?
5. Planning Progress ต้องได้รับ success/error state กลับจาก Connector หรือเพียงเปิด Connector แล้วให้ผู้ใช้ดูสถานะใน Connector? ถ้าต้องส่งกลับ ต้องการสถานะระดับใด?

## Round 21 — ยืนยันการรัน Script เดียวหลัง handoff (2026-12-09)

### เป้าหมาย

ยืนยันพฤติกรรมหลัง Round 20 handoff: เมื่อ Connector preselect Script หนึ่งรายการแล้ว ผู้ใช้ตรวจ SQL และกด action สำหรับรัน Script นั้นด้วยตนเอง โดยต้องไม่รันอัตโนมัติจาก handoff และไม่ใช้ Run Group ซึ่งจะรันทุก Script ใน Group

### ขอบเขต

**In scope**
- ระบุ contract การรันเฉพาะ Script ที่เลือกอยู่หนึ่งรายการ หลังผู้ใช้ตรวจ SQL และยืนยันด้วยการกด action อย่างชัดเจน
- กำหนดเงื่อนไข Profile/connection, busy state, การยืนยันความปลอดภัยสำหรับ non-SELECT, การยกเลิก และการจัดการข้อผิดพลาด
- กำหนดการแยกการรันราย Script ออกจาก Run Group และหลักฐานจาก code/tests ที่พิสูจน์เส้นทางราย Script
- รักษาข้อกำหนดด้าน logging และ security ของ handoff โดยไม่ส่ง SQL หรือ credentials ผ่าน IPC

**Out of scope**
- การสั่งรันอัตโนมัติจาก handoff หรือจาก Planning Progress
- การใช้ Run Group เพื่อทำให้ดูเหมือนรัน Script ที่เลือกเพียงรายการเดียว
- การกำหนดหรือคาดเดา implementation route สำหรับรันราย Script ก่อนมีการตรวจสอบหรือออกแบบ
- การเปลี่ยนแปลง safety confirmation ปัจจุบันสำหรับ non-SELECT ให้ลดระดับหรือข้ามได้

### User stories

- ในฐานะผู้ใช้ Connector ฉันต้องการตรวจ SQL ที่ถูก preselect แล้วกด action เพื่อรันเฉพาะ Script นั้น เพื่อป้องกันการรัน Script อื่นใน Group โดยไม่ตั้งใจ
- ในฐานะผู้ใช้ ฉันต้องการให้ Connector ตรวจสอบ Profile/connection และแสดงสถานะระหว่างรัน เพื่อไม่ให้ส่งงานไปยังฐานข้อมูลหรือ Profile ที่ไม่ตรงกับที่เลือก

### Acceptance criteria

- **AC-12 — รัน Script เดียวโดยผู้ใช้สั่ง:** Given handoff preselect Script หนึ่งรายการใน Connector, When ผู้ใช้ตรวจ SQL และกด action สำหรับรัน Script อย่างชัดเจน, Then Connector ขอรันเฉพาะ Script ที่เลือกอยู่รายการนั้น
- **AC-13 — ห้ามรันจาก handoff:** Given Connector ได้รับ handoff ที่ถูกต้อง, When handoff preselect Script เสร็จ, Then ไม่มีการเริ่ม execution หรือเปิด execution queue จนกว่าผู้ใช้จะกด action รันด้วยตนเอง
- **AC-14 — ไม่รัน Script อื่นใน Group:** Given Script ที่เลือกอยู่เป็นสมาชิกของ Group ที่มี Script อื่น, When ผู้ใช้สั่งรัน Script ที่เลือก, Then Script อื่นใน Group ต้องไม่ถูกส่งไปรัน และการเรียก Run Group ที่สร้าง `group_jobs(group)` แล้วส่งเข้า `run_selected_job(jobs_override=group_jobs(group))` ต้องไม่ถูกใช้เป็นเส้นทางของ action นี้
- **AC-15 — Profile และ connection prerequisite:** Given Script ที่เลือกผูกกับ Profile หนึ่ง, When ผู้ใช้สั่งรัน, Then Connector ต้องตรวจ prerequisite ของ Profile/connection ตามพฤติกรรมปัจจุบัน และต้องไม่สลับ Profile หรือ connection ไปยังค่าอื่นโดยเงียบ หาก prerequisite ไม่ผ่านให้ไม่เริ่มรันและแจ้งผู้ใช้
- **AC-16 — Busy state:** Given มี execution ทำงานอยู่, When ผู้ใช้กด action รันซ้ำหรือเปลี่ยน selection ที่จะมีผลต่อ execution ปัจจุบัน, Then UI ต้องแสดง busy state และป้องกันการเริ่ม execution ซ้ำหรือเปลี่ยนเป้าหมายของงานที่กำลังทำอยู่
- **AC-17 — การยืนยัน non-SELECT:** Given SQL ของ Script ต้องผ่าน safety confirmation ปัจจุบันสำหรับ non-SELECT, When ผู้ใช้กด action รัน, Then Connector ต้องแสดงและบังคับ confirmation เดิมก่อน execution; หากผู้ใช้ไม่ยืนยันต้องไม่มีการรัน
- **AC-18 — ยกเลิกและข้อผิดพลาด:** Given ผู้ใช้ยกเลิกก่อนเริ่ม execution หรือเกิดข้อผิดพลาดระหว่างตรวจ prerequisite/รัน, When Connector จัดการผลลัพธ์, Then ต้องไม่เริ่มงานที่ถูกยกเลิกหรือเริ่มซ้ำโดยไม่ตั้งใจ แสดงสถานะที่เข้าใจได้ และคืน UI จาก busy state เมื่อจบ
- **AC-19 — Logging ที่ไม่เปิดเผยข้อมูลลับ:** Given มีการเริ่ม รันสำเร็จ ยกเลิก หรือผิดพลาด, When Connector บันทึกเหตุการณ์, Then log เก็บเฉพาะข้อมูลวินิจฉัยที่จำเป็นและไม่บันทึก SQL text, credentials หรือ connection secrets
- **AC-20 — IPC ไม่มี SQL หรือ credentials:** Given Planning Progress ส่ง handoff เพื่อ preselect Script, When Connector รับ request, Then IPC มีเฉพาะข้อมูลอ้างอิงที่จำเป็นต่อการ resolve selection และไม่มี SQL text, credentials หรือ connection details; การรันเกิดใน Connector หลังผู้ใช้กด action เท่านั้น
- **AC-21 — พิสูจน์เส้นทาง execution ราย Script:** Given จะรับรอง implementation, When ตรวจ code และรัน unittest ที่ไม่ต่อฐานข้อมูลจริง, Then ต้องระบุและทดสอบเส้นทางที่ส่ง Script ที่เลือกเพียงรายการเดียวไป execution ได้ และยืนยันว่าไม่เรียกเส้นทาง Run Group หรือส่ง Script อื่นใน Group ไป execution; หากยังพิสูจน์เส้นทางราย Script ไม่ได้ ให้ถือว่ายังติด blocker ไม่ใช่ถือว่ารองรับแล้ว

### ข้อจำกัด / สมมติฐาน

- พฤติกรรมที่ผู้ใช้ยืนยันคือ “รัน Script เดียว”: handoff เลือก Script ให้ ผู้ใช้ตรวจ SQL แล้วกด action เอง; handoff ไม่มีสิทธิ์เริ่มรัน
- จากผลตรวจโค้ดที่รายงานใน requirement พบ Run Group ใน bottom toolbar ของ Script Groups ซึ่งสร้าง `group_jobs(group)` แล้วเรียก `run_selected_job(jobs_override=group_jobs(group))`; พบ preview ของ Script selection แต่ยังไม่พบ Run action ราย Script
- ดังนั้นยังไม่มีหลักฐานว่า code ปัจจุบันรองรับการรัน Script เดี่ยว และห้ามอนุมานหรือระบุ implementation route ขึ้นเอง ประเด็นนี้เป็น blocker สำหรับ architecture/implementation จนกว่าจะตรวจสอบหรือออกแบบเส้นทาง execution ราย Script และพิสูจน์ได้ตาม AC-21
- การยืนยันพฤติกรรมใน Round นี้ไม่ใช่การอนุมัติ architecture หรือ implementation; สถานะการอนุมัติของพฤติกรรมนี้แยกจาก Round 20 และยังต้องผ่าน approval gate ก่อนเริ่มงานตาม workflow
- การทดสอบต้องใช้ unittest และไม่เชื่อมต่อฐานข้อมูลจริงหรือใช้ credentials จริง

### คำถามที่ยังไม่มีคำตอบ

1. จะออกแบบหรือยืนยันเส้นทาง execution ราย Script ที่แยกจาก Run Group อย่างไร โดยไม่สมมติ API หรือ implementation route ล่วงหน้า?
2. เมื่อ execution เริ่มแล้ว ผู้ใช้สามารถยกเลิกได้หรือไม่ และหากยกเลิกได้ ขอบเขตการยกเลิกที่ Connector/driver รองรับคืออะไร?
3. Profile/connection prerequisite ที่ต้องผ่านก่อนรันมีนิยามและแหล่งสถานะใดใน Connector ปัจจุบัน?
4. ต้องขอ approval แยกสำหรับ design/implementation หลังพิสูจน์เส้นทางราย Script ได้หรือไม่? พฤติกรรมที่ยืนยันใน Round นี้ยังไม่ใช่การอนุมัติงานดังกล่าว
