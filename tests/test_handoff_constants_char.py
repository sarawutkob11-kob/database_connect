"""Characterization of the 10 handoff GUI constants (T1, AC-2).

Written before the handoff glue was moved out of database_connect_gui.py, with
literals copied from commit b7da5b1. Do not edit after the refactor.

Only class attributes are read through DatabaseConnectorGUI: no Tk root, files,
database or network are touched.
"""

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import database_connect_gui as app  # noqa: E402
from handoff_protocol import HandoffStatus  # noqa: E402

S = HandoffStatus


class TestHandoffConstants(unittest.TestCase):
    maxDiff = None

    def _value(self, name: str) -> object:
        return getattr(app.DatabaseConnectorGUI, name)

    def test_poll_interval(self) -> None:
        value = self._value("HANDOFF_POLL_MS")
        self.assertIs(type(value), int)
        self.assertEqual(value, 100)

    def test_status_messages(self) -> None:
        expected = {
            S.OK: "เลือก Script ไว้ให้แล้ว — ตรวจ SQL แล้วกด ▶ Run Script เอง",
            S.NOT_FOUND: "ไม่พบ Group/Script ที่ขอใน Profile ที่ขอ — ไม่ได้เปลี่ยนการเลือก",
            S.AMBIGUOUS: "พบ Group/Script ชื่อซ้ำ ระบุไม่ได้ว่าตัวไหน — ไม่ได้เปลี่ยนการเลือก",
            S.PROFILE_MISMATCH: "Profile ของ Group ไม่มีใน Connector — ไม่ได้เปลี่ยนการเลือก",
            S.INVALID: "คำขอไม่ถูกต้อง — ไม่ได้เปลี่ยนการเลือก",
            S.BUSY: "Connector ไม่ว่าง (มีงานรันหรือหน้าต่างค้างอยู่) — คำขอถูกยกเลิก",
        }
        messages = self._value("_HANDOFF_MESSAGES")
        self.assertEqual(messages, expected)
        # HandoffStatus is a str enum, so plain string keys would compare equal.
        for key in messages:
            self.assertIs(type(key), HandoffStatus)

    def test_text_templates(self) -> None:
        expected = {
            "_HANDOFF_GROUP_OK": (
                "เลือก Group ไว้ให้แล้ว — กด Connect ถ้ายังไม่ได้เชื่อมต่อ "
                "แล้วกด ▶ Run Group หรือเลือก Script แล้วกด ▶ Run Script เอง"
            ),
            "_HANDOFF_SWITCHED": (
                " · สลับเป็น Profile '{profile}' แล้ว (Not Connected) — กด Connect เอง"
            ),
            "_HANDOFF_RESTORED": (
                "↩ คืนค่า Profile เดิม '{profile}' แล้ว (Not Connected) — กด Connect ใหม่เอง"
            ),
            "_HANDOFF_NOT_FOUND_SWITCHED": (
                "ไม่พบ Group/Script ที่ขอ — ไม่ได้เปลี่ยนการเลือก แต่สลับเป็น Profile "
                "'{profile}' แล้ว (Not Connected) — กด Connect เอง"
            ),
            "_HANDOFF_SWITCH_FAILED": (
                "สลับเป็น Profile '{profile}' ไม่สำเร็จ — คง Profile เดิมไว้ "
                "ไม่ได้เปลี่ยนการเลือก"
            ),
            "_HANDOFF_SWITCH_FAILED_CLOSED": (
                "สลับเป็น Profile '{profile}' ไม่สำเร็จ — คืนค่า Profile เดิมแล้ว "
                "แต่ connection เดิมถูกปิด (Not Connected) กด Connect ใหม่เอง "
                "ไม่ได้เปลี่ยนการเลือก"
            ),
            "_HANDOFF_SWITCH_FAILED_CLOSE_PENDING": (
                "สลับเป็น Profile '{profile}' ไม่สำเร็จ — คืนค่า Profile เดิมไม่ได้ครบ "
                "connection เดิมอาจถูกปิดภายหลัง (Not Connected) ตรวจสถานะก่อนกด Run "
                "ไม่ได้เปลี่ยนการเลือก"
            ),
            "_HANDOFF_RESTORE_FAILED": (
                "⚠ คืนค่า Profile เดิมไม่สำเร็จ ({error}) — เคลียร์การเลือก Profile แล้ว "
                "ตรวจค่าในฟอร์มก่อน Save/Connect"
            ),
        }
        for name, text in expected.items():
            with self.subTest(constant=name):
                value = self._value(name)
                self.assertIs(type(value), str)
                self.assertEqual(value, text)


if __name__ == "__main__":
    unittest.main()
