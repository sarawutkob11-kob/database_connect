"""R26-T6 (B5): literals use the profile snapshot type, not the Details field.

The Table Data "insert" cases went away with the Smart Table Data Manager (S4).
"""

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import database_connect_gui as m  # noqa: E402


class _Var:
    def __init__(self, value):
        self.value = value

    def get(self):
        return self.value


class _FakeGui:
    """Profile snapshot says MySQL, the Details field still says PostgreSQL."""

    def __init__(self, snapshot_type="MySQL", field_type="PostgreSQL"):
        self.db_type = _Var(field_type)
        self._snapshot = snapshot_type

    def _sql_identifier_db_type(self):
        return self._snapshot


class InsertLiteralDbTypeTests(unittest.TestCase):
    def test_literal_db_type_prefers_snapshot_over_field(self):
        # lock: the helper itself already works
        self.assertEqual(m.literal_db_type(_FakeGui()), "MySQL")


if __name__ == "__main__":
    unittest.main()
