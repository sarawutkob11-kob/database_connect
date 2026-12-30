"""B13: Oracle INTERVAL / JSON and PostgreSQL inet, composite, point,
multirange, int2vector and bytea are exported in the database's own form.

The drivers are fake; the pg8000 converters and the oracledb types are real.
The fake Oracle cursor applies the program's output type handler the way
oracledb does. Temporary folders only; no database, no real Tk.
"""

import array
import contextlib
import datetime as dt
import decimal
import json
import os
import sys
import threading
import types
import unittest

TESTS_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(TESTS_DIR))
if TESTS_DIR not in sys.path:
    sys.path.append(TESTS_DIR)

import oracledb  # noqa: E402

import test_b10_b11_export_text as b11  # noqa: E402  (module only: no re-run)

app, pg, pd = b11.app, b11.pg, b11.pd
D = decimal.Decimal

# column: (type oid, server text, grid text; None = same as the driver's value)
PG_CASES = {
    "inet_mask": (pg.INET, "10.0.0.1/8", "10.0.0.1/8"),
    "inet_host": (pg.INET, "10.0.0.1", None),
    "inet_zero": (pg.INET, "0.0.0.0/0", None),
    "inet_31": (pg.INET, "192.168.1.255/31", "192.168.1.255/31"),
    "inet6_mask": (pg.INET, "2001:db8::1/64", "2001:db8::1/64"),
    "inet6_host": (pg.INET, "::1", None),
    "inet6_mapped": (pg.INET, "::ffff:10.0.0.1", None),
    "inet_array": (pg.INET_ARRAY, "{10.0.0.1/8,NULL,10.0.0.2,2001:db8::1/64}", None),
    "inet_array_2d": (pg.INET_ARRAY, "{{10.0.0.1/8},{10.0.0.2}}", None),
    "inet_array_empty": (pg.INET_ARRAY, "{}", "[]"),
    "record": (pg.RECORD, '(1,abc,"a b",)', None),
    "record_empty": (pg.RECORD, "()", None),
    "point": (pg.POINT, "(1.5,2)", "(1.5, 2.0)"),
    "multirange": (pg.INT4MULTIRANGE, "{[1,3),[5,7)}", None),
    "multirange_empty": (pg.INT4MULTIRANGE, "{}", "[]"),
    "int2vector": (pg.INT2VECTOR, "1 2 3", "[1, 2, 3]"),
    "bytea": (pg.BYTES, "\\x00ff", "00FF"),
    "bytea_empty": (pg.BYTES, "\\x", ""),
    "bytea_array": (pg.BYTES_ARRAY, '{"\\\\x00ff",NULL}', None),
}


class PostgresqlFormTests(b11.DriverTextTests):
    # the inherited B11 tests already run in their own module
    test_b11_postgresql_json_array_interval = None
    test_b11_mysql_time = None
    test_b11_grid_text_is_the_same_as_without_the_wrappers = None
    test_b11_json_null_is_written_as_json = None
    test_b11_json_null_only_the_export_says_null = None
    test_b11_sql_null_stays_empty = None
    test_b11_converters_are_put_back = None

    def frame(self, rows=None):
        with self.pg_driver():
            return self.read(self.engine_for(b11._Pg(), PG_CASES, rows=rows))

    def test_b13_excel_and_csv_hold_the_server_text(self):
        frame = self.frame()
        expected = [text for _code, text, _grid in PG_CASES.values()]
        for name, (_code, text, _grid) in PG_CASES.items():
            with self.subTest(column=name):
                self.assertEqual(app.export_db_text(frame[name][0]), text)
        copied = frame.copy()  # what Export of the last run's result gets
        self.assertEqual(self.csv_rows(copied), [list(PG_CASES), expected])
        self.assertEqual(self.csv_rows(copied, "out.csv.gz"), [list(PG_CASES), expected])
        self.export([{"name": "J", "query": self.SQL, "_export_dataframe": copied}])
        self.assertEqual(self.column_texts(), {n: [c[1]] for n, c in PG_CASES.items()})

    def test_b13_grid_is_unchanged_except_inet_with_a_mask(self):
        frame = self.frame()
        original = b11._Pg().converters()
        for name, (code, text, grid) in PG_CASES.items():
            with self.subTest(column=name):
                shown = app.format_db_value(frame[name][0])
                if grid is not None:
                    self.assertEqual(shown, grid)
                if not (name.startswith("inet") and "/" in text):
                    self.assertEqual(shown, app.format_db_value(original[code](text)))

    def test_b13_inet_array_keeps_the_host_bits_in_the_grid(self):
        shown = app.format_db_value(self.frame()["inet_array"][0])
        self.assertIn("10.0.0.1/8", shown)
        self.assertIn("2001:db8::1/64", shown)
        self.assertIn("None", shown)

    def test_b13_sql_null_is_empty(self):
        frame = self.frame(rows=[[None] * len(PG_CASES)])
        self.assertEqual(self.csv_rows(frame)[1], [""] * len(PG_CASES))
        self.assertEqual({app.format_db_value(v) for v in frame.iloc[0]}, {"[NULL]"})

    def test_b13_converters_are_put_back(self):
        for error in (None, RuntimeError("query failed"), app.StoppedBeforeSend("stop")):
            with self.subTest(error=type(error).__name__):
                dbapi = b11._Pg()
                before = dict(dbapi.converters())
                engine = self.engine_for(dbapi, PG_CASES, error=error)
                with self.pg_driver():
                    if error is None:
                        self.read(engine)
                    else:
                        with self.assertRaises(type(error)):
                            self.read(engine)
                self.assertEqual(dict(dbapi.converters()), before)


class _OraVar:
    def __init__(self, outconverter):
        self.outconverter = outconverter


class _OraCursor:
    """Fetches like oracledb: the handler's outconverter gets non-NULL values."""

    arraysize = 100
    outputtypehandler = None

    def __init__(self, columns, rows):
        self.columns, self.rows = columns, rows  # columns: (name, type, is_json)
        self.description = None

    def var(self, _type, size=0, arraysize=1, outconverter=None):
        return _OraVar(outconverter)

    def execute(self, _sql):
        converters = []
        for _name, code, is_json in self.columns:
            meta = types.SimpleNamespace(type_code=code, is_json=is_json, internal_size=4000)
            var = self.outputtypehandler(self, meta)
            converters.append(var.outconverter if var else None)
        self.description = [(name, code) + (None,) * 5 for name, code, _ in self.columns]
        self.result = [
            tuple(v if v is None or c is None else c(v) for c, v in zip(converters, row))
            for row in self.rows
        ]

    def fetchall(self):
        return self.result

    def close(self):
        pass


DS, YM = oracledb.DB_TYPE_INTERVAL_DS, oracledb.DB_TYPE_INTERVAL_YM
JSON_TYPE, VARCHAR = oracledb.DB_TYPE_JSON, oracledb.DB_TYPE_VARCHAR

# column: (type, is_json, value from the driver, text in the file, grid text)
ORA_CASES = {
    "ds_negative": (DS, False, dt.timedelta(hours=-23), "-00 23:00:00.000000", "-1 day, 1:00:00"),
    "ds_positive": (
        DS,
        False,
        dt.timedelta(days=123, seconds=3723, microseconds=5),
        "+123 01:02:03.000005",
        "123 days, 1:02:03.000005",
    ),
    "ds_zero": (DS, False, dt.timedelta(0), "+00 00:00:00.000000", "0:00:00"),
    "ym_negative": (
        YM,
        False,
        oracledb.IntervalYM(-1, -2),
        "-01-02",
        "IntervalYM(years=-1, months=-2)",
    ),
    "ym_months": (
        YM,
        False,
        oracledb.IntervalYM(0, -3),
        "-00-03",
        "IntervalYM(years=0, months=-3)",
    ),
    "ym_positive": (
        YM,
        False,
        oracledb.IntervalYM(123, 11),
        "+123-11",
        "IntervalYM(years=123, months=11)",
    ),
    "json_array": (
        JSON_TYPE,
        True,
        [D("1.5"), None, True, "ก", [], {}],
        '[1.5, null, true, "ก", [], {}]',
        None,
    ),
    "json_nested": (
        JSON_TYPE,
        True,
        {"a": {"b": [D("123456789012345678901234567890"), D("1E+3")]}, 'q"k': None},
        '{"a": {"b": [123456789012345678901234567890, 1000]}, "q\\"k": null}',
        None,
    ),
    "json_typed": (
        JSON_TYPE,
        True,
        {
            "at": dt.datetime(2026, 1, 2, 3, 4, 5, 600000),
            "raw": b"\x00\xff",
            "gap": dt.timedelta(days=1, seconds=3723, microseconds=500000),
            "inf": float("-inf"),
            "vec": array.array("f", [1.5]),
        },
        '{"at": "2026-01-02T03:04:05.600000", "raw": "00FF", '
        '"gap": "P1DT1H2M3.5S", "inf": "-Infinity", "vec": [1.5]}',
        None,
    ),
    "json_string": (JSON_TYPE, True, "007", '"007"', "007"),
    "json_number": (JSON_TYPE, True, D("1.5"), "1.5", "1.5"),
    "json_true": (JSON_TYPE, True, True, "true", "true"),
    "is_json": (VARCHAR, True, '{"a":  1.50}', '{"a":  1.50}', "{'a': 1.5}"),
    "is_json_null": (VARCHAR, True, "null", "null", "[NULL]"),
    "is_json_lax": (VARCHAR, True, "{a:1}", "{a:1}", "{a:1}"),
    "plain_text": (VARCHAR, False, '{"a": 1}', '{"a": 1}', '{"a": 1}'),
}


class OracleFormTests(b11._Case):
    def frame(self, rows=None):
        columns = [(name, case[0], case[1]) for name, case in ORA_CASES.items()]
        if rows is None:
            rows = [tuple(case[2] for case in ORA_CASES.values())]
        cursor = _OraCursor(columns, rows)
        engine = types.SimpleNamespace(
            dialect=types.SimpleNamespace(name="oracle", driver="oracledb")
        )
        engine.raw_connection = lambda: types.SimpleNamespace(
            cursor=lambda: cursor, close=lambda: None
        )
        gui = app.DatabaseConnectorGUI.__new__(app.DatabaseConnectorGUI)
        gui._hold_when_stopped = lambda _connection: contextlib.nullcontext()
        return gui.read_sql_dataframe("SELECT 1 FROM dual", engine=engine)

    def test_b13_excel_and_csv_hold_the_oracle_form(self):
        frame = self.frame()
        expected = [case[3] for case in ORA_CASES.values()]
        for name, case in ORA_CASES.items():
            with self.subTest(column=name):
                self.assertEqual(app.export_db_text(frame[name][0]), case[3])
        copied = frame.copy()
        self.assertEqual(self.csv_rows(copied), [list(ORA_CASES), expected])
        self.export([{"name": "J", "query": self.SQL, "_export_dataframe": copied}])
        self.assertEqual(self.column_texts(), {n: [c[3]] for n, c in ORA_CASES.items()})

    def test_b13_native_json_text_is_valid_json(self):
        frame = self.frame()
        for name, case in ORA_CASES.items():
            if case[0] is JSON_TYPE:
                with self.subTest(column=name):
                    json.loads(app.export_db_text(frame[name][0]))

    def test_b13_grid_is_unchanged(self):
        frame = self.frame()
        for name, case in ORA_CASES.items():
            with self.subTest(column=name):
                raw, grid = case[2], case[4]
                if case[1] and case[0] is VARCHAR and name != "is_json_lax":
                    raw = json.loads(raw)  # what oracledb itself would give
                shown = app.format_db_value(frame[name][0])
                self.assertEqual(shown, app.format_db_value(raw))
                if grid is not None:
                    self.assertEqual(shown, grid)

    def test_b13_native_json_keys_empties_and_vectors(self):
        cases = [
            ({}, "{}"),
            ([], "[]"),
            ([[], {}, [{}]], "[[], {}, [{}]]"),
            ({"": {}, "ไทย": []}, '{"": {}, "ไทย": []}'),
            ({'a"b\\c\nd': "ค่า"}, '{"a\\"b\\\\c\\nd": "ค่า"}'),
            ({"v": array.array("d", [1.5, -2.0])}, '{"v": [1.5, -2.0]}'),
            ([array.array("b", [-1, 1]), array.array("B", [255])], "[[-1, 1], [255]]"),
            ({"v": array.array("f")}, '{"v": []}'),
        ]
        for value, text in cases:
            with self.subTest(text=text):
                self.assertEqual(app._oracle_json_text(value), text)

    def test_b13_deeply_nested_native_json_in_a_worker_thread(self):
        objects, arrays = D("1.5"), D("1.5")
        for _ in range(500):
            objects = {"a": objects}
        for _ in range(1000):
            arrays = [arrays]
        cases = {
            "objects": (objects, '{"a": ' * 500 + "1.5" + "}" * 500),
            "arrays": (arrays, "[" * 1000 + "1.5" + "]" * 1000),
        }
        cursor_columns = [(name, JSON_TYPE, True) for name in cases]
        row = tuple(value for value, _text in cases.values())
        outcome = {}

        def work():
            try:
                cursor = _OraCursor(cursor_columns, [row])
                cursor.outputtypehandler = app._oracle_output_type_handler
                cursor.execute("")
                rows = app._keep_oracle_json_text(cursor.description, cursor.fetchall())
                outcome["texts"] = [app.export_db_text(value) for value in rows[0]]
            except BaseException as error:  # reported by the test thread
                outcome["error"] = error

        thread = threading.Thread(target=work)
        thread.start()
        thread.join()
        self.assertIsNone(outcome.get("error"))
        self.assertEqual(outcome["texts"], [text for _value, text in cases.values()])

    def test_b13_sql_null_is_empty(self):
        frame = self.frame(rows=[(None,) * len(ORA_CASES)])
        self.assertEqual(self.csv_rows(frame)[1], [""] * len(ORA_CASES))
        self.export([{"name": "J", "query": self.SQL, "_export_dataframe": frame.copy()}])
        self.assertEqual(self.column_texts(), {n: [""] for n in ORA_CASES})


def load_tests(loader, _tests, _pattern):
    """Only this file's classes: the imported base cases run in their own modules."""
    suite = unittest.TestSuite()
    for case in (PostgresqlFormTests, OracleFormTests):
        suite.addTests(loader.loadTestsFromTestCase(case))
    return suite


if __name__ == "__main__":
    unittest.main()
