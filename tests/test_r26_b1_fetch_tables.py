"""R26-T2 (AC-11): fetch_tables_in_background logs schema errors via log_suppressed.

No Tk, no database: reuses the stub and fake thread from the Round 11/13 tests.
"""

import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import database_connect_gui as app  # noqa: E402
from test_r11_connection_target_snapshot import UAT_SCREEN, make_stub  # noqa: E402
from test_r13_tables_and_patterns import PG_ALL_INFO, PW, _TablesBase  # noqa: E402

ORACLE_ALL_INFO = app.ConnectionInfo(
    profile="P1",
    db_type="Oracle",
    user="app",
    host="uat-db",
    port="1521",
    database="",
)


class _Boom(RuntimeError):
    pass


def _inspector(bad_schema: str, tables: dict):
    def get_table_names(schema=None):
        if schema == bad_schema:
            raise _Boom("secret detail")
        return tables[schema]

    inspector = mock.Mock(name="inspector")
    inspector.get_table_names.side_effect = get_table_names
    inspector.get_schema_names.return_value = list(tables)
    return inspector


class FetchTablesSuppressedTests(_TablesBase):
    def _run(self, stub, inspector):
        del stub.on_list_tables_error
        thread = self.start(stub)
        with mock.patch.object(app, "log_suppressed") as log:
            self.run_worker(thread, dict(return_value=inspector))
        self.run_after_callbacks(stub)
        return log

    def _assert_logged(self, log, name):
        self.assertEqual(log.call_count, 1)
        context, exc = log.call_args.args
        self.assertIn(name, context)
        self.assertIsInstance(exc, _Boom)
        self.assertNotIn("secret detail", context)

    def test_current_db_schema_error_logged_others_kept(self):
        stub = make_stub(dict(UAT_SCREEN, db_password=PW))  # db_name "UAT"
        stub.engine = mock.MagicMock(name="engine")
        stub._run_target = app.RunTarget(stub.engine, None)
        inspector = _inspector("bad_schema", {"bad_schema": ["x"], "ok1": ["a", "b"], "ok2": ["c"]})
        log = self._run(stub, inspector)
        self._assert_logged(log, "bad_schema")
        rows = stub.on_list_tables_success.call_args.args[0]
        self.assertEqual(
            [(r["Schema"], r["Table"]) for r in rows],
            [("ok1", "a"), ("ok1", "b"), ("ok2", "c")],
        )

    def test_oracle_schema_error_logged_others_kept(self):
        stub = make_stub(dict(UAT_SCREEN, db_password="screen-pw-xx"))
        engine = mock.MagicMock(name="engine_ora")
        conn = engine.connect.return_value.__enter__.return_value
        conn.execute.return_value = [("BAD_USER",), ("GOOD_USER",)]
        stub._replace_engine(engine, ORACLE_ALL_INFO, password=PW)
        inspector = _inspector("BAD_USER", {"BAD_USER": ["x"], "GOOD_USER": ["t1"]})
        log = self._run(stub, inspector)
        self._assert_logged(log, "BAD_USER")
        rows = stub.on_list_tables_success.call_args.args[0]
        self.assertEqual([(r["Schema"], r["Table"]) for r in rows], [("GOOD_USER", "t1")])

    def test_no_bare_except_in_worker(self):
        import ast

        with open(app.__file__, encoding="utf-8") as fh:
            src = fh.read()
        tree = ast.parse(src)
        for node in ast.walk(tree):
            if isinstance(node, ast.FunctionDef) and node.name == "fetch_tables_in_background":
                bare = [
                    h for h in ast.walk(node) if isinstance(h, ast.ExceptHandler) and h.type is None
                ]
                self.assertEqual(bare, [])
                break
        else:
            self.fail("fetch_tables_in_background not found")


if __name__ == "__main__":
    unittest.main()
