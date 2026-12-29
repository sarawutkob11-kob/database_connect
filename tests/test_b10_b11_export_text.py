"""B9 / B10 / B11: exported files hold the database's own values.

B10: every Excel data cell is Text (string + "@"), NULL is empty, nothing is
rounded or cut; CSV holds the same texts. B11: json, PostgreSQL arrays,
interval and MySQL TIME are written in the form the server sent. The result
grid is unchanged.

The drivers are fake, the converters are the real ones of pg8000 / PyMySQL.
Temporary folders only; no database, no real Tk.
"""

import contextlib
import csv
import datetime as dt
import decimal
import gzip
import io
import os
import sys
import threading
import types
import unittest
import zipfile
from collections import defaultdict
from unittest import mock
from xml.etree import ElementTree

TESTS_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(TESTS_DIR))
if TESTS_DIR not in sys.path:
    sys.path.append(TESTS_DIR)

from pg8000 import converters as pg  # noqa: E402
from pymysql import converters as my  # noqa: E402
from pymysql.constants import FIELD_TYPE  # noqa: E402

import test_x2_export_excel_characterization as x2  # noqa: E402  (module only: no re-run)

app = x2.app
pd = app.pd
D = decimal.Decimal
NS = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
ZONE = dt.timezone(dt.timedelta(hours=7))

# column: (value from the driver, text in the file)
PLAIN = {
    "lead0": ("007", "007"),
    "one0": ("01", "01"),
    "zero": (0, "0"),
    "dec": (D("1.50"), "1.50"),
    "digits30": (123456789012345678901234567890, "123456789012345678901234567890"),
    "dec30": (D("12345678901234567890.1234567890"), "12345678901234567890.1234567890"),
    "null": (None, ""),
    "nan": (float("nan"), "NaN"),
    "formula": ("=1+1", "=1+1"),
    "na": ("#N/A", "#N/A"),
    "nulltext": ("[NULL]", "[NULL]"),
    "micro": (dt.datetime(2026, 1, 2, 3, 4, 5, 1), "2026-01-02 03:04:05.000001"),
    "tz": (
        dt.datetime(2026, 1, 2, 3, 4, 5, 678901, tzinfo=ZONE),
        "2026-01-02 03:04:05.678901+07:00",
    ),
    "timetz": (dt.time(3, 4, 5, 678901, tzinfo=ZONE), "03:04:05.678901+07:00"),
    "escape": ("_x0041_", "_x0041_"),
}
LONG = {
    "plain": "ก" * 32_767,
    "escapes": ("_x0041_" * 4681),  # 32,767 characters, longer once escaped
}


def excel_cells(path, sheet=1):
    """{address: (type, text as Excel shows it, number format)} from the XML."""
    with zipfile.ZipFile(path) as archive:
        styles = ElementTree.fromstring(archive.read("xl/styles.xml"))
        custom = {
            n.get("numFmtId"): n.get("formatCode") for n in styles.iter(NS + "numFmt")
        }
        formats = [
            custom.get(x.get("numFmtId"), {"0": "General", "49": "@"}.get(x.get("numFmtId")))
            for x in styles.find(NS + "cellXfs")
        ]
        root = ElementTree.fromstring(archive.read(f"xl/worksheets/sheet{sheet}.xml"))
    cells = {}
    for cell in root.iter(NS + "c"):
        text = "".join(node.text or "" for node in cell.iter(NS + "t"))
        text = text.replace("_x005F_", "_")  # Excel's escape for a literal "_x"
        cells[cell.get("r")] = (cell.get("t"), text, formats[int(cell.get("s", "0"))])
    return cells


class _Case(x2._X2Case):
    def column_texts(self, rows=1):
        """{header: texts of the data rows} of the first sheet."""
        cells = excel_cells(self.export_path)
        result = {}
        for index in range(1, 200):
            letter = _letter(index)
            head = cells.get(f"{letter}1")
            if head is None:
                break
            data = [cells[f"{letter}{r}"] for r in range(2, rows + 2)]
            for kind, _text, number_format in [head] + data:
                self.assertEqual((kind, number_format), ("inlineStr", "@"), head[1])
            result[head[1]] = [text for _kind, text, _format in data]
        return result

    def csv_rows(self, frame, name="out.csv"):
        path = os.path.join(self.folder, name)
        app._write_csv_export(frame, path, threading.Event(), [])
        opener = gzip.open if name.endswith(".gz") else open
        with opener(path, "rb") as handle:
            data = handle.read()
        return list(csv.reader(io.StringIO(data.decode("utf-8-sig"), newline="")))


def _letter(index):
    from openpyxl.utils import get_column_letter

    return get_column_letter(index)


class PlainValueTests(_Case):
    NAMES = list(PLAIN)
    ROW = tuple(value for value, _text in PLAIN.values())
    TEXTS = [text for _value, text in PLAIN.values()]

    def frame(self):
        return pd.DataFrame([self.ROW], columns=self.NAMES, dtype=object)

    def test_b10_excel_from_a_job(self):
        self.export_table(self.NAMES, [self.ROW])
        self.assertEqual(self.column_texts(), {n: [PLAIN[n][1]] for n in self.NAMES})

    def test_b10_excel_from_the_result_grid(self):
        self.export([{"name": "J", "query": self.SQL, "_export_dataframe": self.frame()}])
        self.assertEqual(self.engine.calls, [])
        self.assertEqual(self.column_texts(), {n: [PLAIN[n][1]] for n in self.NAMES})

    def test_b9_b10_csv(self):
        self.assertEqual(self.csv_rows(self.frame()), [self.NAMES, self.TEXTS])

    def test_b9_b10_compressed_csv(self):
        self.assertEqual(self.csv_rows(self.frame(), "out.csv.gz"), [self.NAMES, self.TEXTS])

    def test_b10_long_text_is_complete(self):
        names = list(LONG)
        self.export_table(names, [tuple(LONG.values())])
        self.assertEqual(self.column_texts(), {n: [LONG[n]] for n in names})
        frame = pd.DataFrame([tuple(LONG.values())], columns=names, dtype=object)
        csv.field_size_limit(10**6)
        self.assertEqual(self.csv_rows(frame)[1], list(LONG.values()))

    def test_b10_text_over_the_cell_limit_is_blank_with_a_warning(self):
        self.export_table(["a"], [("x" * 32_768,)])
        self.assertEqual(self.column_texts(), {"a": [""]})
        self.assert_output_has("32,767")

    def test_b10_no_rows(self):
        names = ["007", "=x", "_x0041_"]
        self.export_table(names, [])
        cells = excel_cells(self.export_path)
        for index, name in enumerate(names, 1):
            self.assertEqual(cells[f"{_letter(index)}1"], ("inlineStr", name, "@"))
        self.assertEqual(self.csv_rows(pd.DataFrame(columns=names, dtype=object)), [names])

    def test_b10_skipped_failed_and_sql_cells_are_text(self):
        self.results = {"boom": RuntimeError("007"), "t": x2.table(["a"], [("007",)])}
        self.export(
            [
                {"name": "S", "query": "DELETE FROM t"},
                {"name": "F", "query": "SELECT * FROM boom"},
                {"name": "K", "query": "SELECT * FROM t"},
            ]
        )
        for sheet in (1, 2, 3):
            for address, (kind, _text, number_format) in excel_cells(self.export_path, sheet).items():
                self.assertEqual((kind, number_format), ("inlineStr", "@"), (sheet, address))

    def test_b10_result_grid_text_is_unchanged(self):
        shown = [app.format_db_value(value) for value in self.ROW]
        self.assertEqual(shown[self.NAMES.index("null")], "[NULL]")
        self.assertEqual(shown[self.NAMES.index("nan")], "[NULL]")
        self.assertEqual(shown[self.NAMES.index("micro")], "2026-01-02 03:04:05.000")
        self.assertEqual(shown[self.NAMES.index("tz")], "2026-01-02 03:04:05.678")


# ------------------------------------------------------------ B11 drivers
class _DriverCursor:
    """Converts the server's texts with the connection's converters, as drivers do."""

    description = None

    def __init__(self, dbapi, columns, rows, error):
        self.dbapi, self.columns, self.rows, self.error = dbapi, columns, rows, error

    def execute(self, _sql):
        if self.error:
            raise self.error
        table = self.dbapi.converters()
        self.description = [(name,) + (None,) * 6 for name, _code in self.columns]
        self.result = [
            tuple(
                None if text is None else table[code](text) if code in table else text
                for (_name, code), text in zip(self.columns, row)
            )
            for row in self.rows
        ]

    def fetchall(self):
        return self.result

    def close(self):
        pass


class _Pg:
    name, driver = "postgresql", "pg8000"

    def __init__(self):
        self.pg_types = defaultdict(lambda: pg.string_in, pg.PG_TYPES)

    def converters(self):
        return self.pg_types


class _My:
    name, driver = "mysql", "pymysql"

    def __init__(self):
        self.decoders = {k: v for k, v in my.conversions.items() if type(k) is int}

    def converters(self):
        return self.decoders


PG_CASES = {
    # column: (type oid, server text, grid text)
    "json": (pg.JSON, '{"a":  1.50, "b": null, "ก": "007"}', None),
    "jsonb": (pg.JSONB, "[1, 2]", "[1, 2]"),
    "json_string": (pg.JSONB, '"007"', "007"),
    "json_number": (pg.JSONB, "1.50", "1.5"),
    "json_big": (pg.JSONB, "123456789012345678901234567890", None),
    "json_true": (pg.JSONB, "true", "true"),
    "int_array": (pg.INTEGER_ARRAY, "{1,NULL,3}", "[1, None, 3]"),
    "text_array": (pg.TEXT_ARRAY, '{007,"a,b",""}', "['007', 'a,b', '']"),
    "num_array": (pg.NUMERIC_ARRAY, "{1.50,0}", None),
    "interval": (pg.INTERVAL, "1 year 2 mons -3 days +04:05:06.7", None),
    "negative": (pg.INTERVAL, "-25:00:00", "-2 days, 23:00:00"),
    "days": (pg.INTERVAL, "3 days", "3 days, 0:00:00"),
}
MY_CASES = {
    "plus": (FIELD_TYPE.TIME, "838:59:59", "34 days, 22:59:59"),
    "minus": (FIELD_TYPE.TIME, "-01:00:00", "-1 day, 23:00:00"),
    "micro": (FIELD_TYPE.TIME, "00:00:00.000001", None),
    "plain": (FIELD_TYPE.TIME, "01:02:03", "1:02:03"),
}


class DriverTextTests(_Case):
    def engine_for(self, dbapi, cases, rows=None, error=None):
        columns = [(name, code) for name, (code, _text, _grid) in cases.items()]
        if rows is None:
            rows = [[text for _code, text, _grid in cases.values()]]
        engine = types.SimpleNamespace(
            dialect=types.SimpleNamespace(name=dbapi.name, driver=dbapi.driver)
        )
        engine.raw_connection = lambda: types.SimpleNamespace(
            driver_connection=dbapi,
            cursor=lambda: _DriverCursor(dbapi, columns, rows, error),
            close=lambda: None,
        )
        return engine

    @contextlib.contextmanager
    def pg_driver(self):
        with mock.patch.object(app, "_is_pg8000", lambda engine: engine.dialect.driver == "pg8000"):
            yield

    def read(self, engine):
        gui = app.DatabaseConnectorGUI.__new__(app.DatabaseConnectorGUI)
        gui._hold_when_stopped = lambda _connection: contextlib.nullcontext()
        return gui.read_sql_dataframe("SELECT 1", engine=engine)

    def check(self, dbapi, cases):
        with self.pg_driver():
            frame = self.read(self.engine_for(dbapi, cases))
        expected = [text for _code, text, _grid in cases.values()]
        for name, (_code, text, grid) in cases.items():
            with self.subTest(column=name):
                value = frame[name][0]
                self.assertEqual(app.export_db_text(value), text)
                if grid is not None:  # what the grid showed before B11
                    self.assertEqual(app.format_db_value(value), grid)
        self.assertEqual(self.csv_rows(frame)[1], expected)
        self.export([{"name": "J", "query": self.SQL, "_export_dataframe": frame}])
        self.assertEqual(self.column_texts(), {n: [c[1]] for n, c in cases.items()})

    def test_b11_postgresql_json_array_interval(self):
        self.check(_Pg(), PG_CASES)

    def test_b11_mysql_time(self):
        self.check(_My(), MY_CASES)

    def test_b11_grid_text_is_the_same_as_without_the_wrappers(self):
        for dbapi, cases in ((_Pg(), PG_CASES), (_My(), MY_CASES)):
            with self.pg_driver():
                frame = self.read(self.engine_for(dbapi, cases))
            for name, (code, text, _grid) in cases.items():
                with self.subTest(column=name):
                    before = app.format_db_value(dbapi.converters()[code](text))
                    self.assertEqual(app.format_db_value(frame[name][0]), before)

    def test_b11_json_null_is_written_as_json(self):
        """A jsonb value `null` is data, not SQL NULL: the file must say "null"."""
        cases = {"doc": (pg.JSONB, "null", None)}
        with self.pg_driver():
            frame = self.read(self.engine_for(_Pg(), cases))
        self.assertEqual(app.export_db_text(frame["doc"][0]), "null")

    def test_b11_json_null_only_the_export_says_null(self):
        """Grid, popup, copy and sort use format_db_value: still [NULL]."""
        cases = {"doc": (pg.JSONB, "null", None)}
        with self.pg_driver():
            frame = self.read(self.engine_for(_Pg(), cases, rows=[["null"], [None]]))
        value, sql_null = frame["doc"]
        self.assertIsNone(sql_null)
        self.assertEqual(app.format_db_value(value), "[NULL]")
        self.assertEqual(str(value), str(None))
        copied = frame.copy()  # what Export of the last run's result gets
        self.assertEqual(self.csv_rows(copied)[1:], [["null"], [""]])
        self.export([{"name": "J", "query": self.SQL, "_export_dataframe": copied}])
        self.assertEqual(self.column_texts(rows=2), {"doc": ["null", ""]})

    def test_b11_sql_null_stays_empty(self):
        with self.pg_driver():
            frame = self.read(self.engine_for(_Pg(), PG_CASES, rows=[[None] * len(PG_CASES)]))
        self.assertEqual(self.csv_rows(frame)[1], [""] * len(PG_CASES))

    def test_b11_converters_are_put_back(self):
        for dbapi, cases in ((_Pg(), PG_CASES), (_My(), MY_CASES)):
            for error in (None, RuntimeError("query failed"), app.StoppedBeforeSend("stop")):
                with self.subTest(driver=dbapi.driver, error=type(error).__name__):
                    before = dict(dbapi.converters())
                    engine = self.engine_for(dbapi, cases, error=error)
                    with self.pg_driver():
                        if error is None:
                            self.read(engine)
                        else:
                            with self.assertRaises(type(error)):
                                self.read(engine)
                    self.assertEqual(dict(dbapi.converters()), before)


# ------------------------------------------------------ B10 log warning
WARNING = "cell(s) had characters that Excel cannot store"


class AlteredCellWarningTests(_Case):
    def warnings(self):
        return [line for line in self.output.splitlines() if WARNING in line]

    def test_b10_one_warning_per_export_with_the_number_of_cells(self):
        self.results = {
            # 1 header + 3 data cells (two bad characters in one cell count once)
            "first_t": x2.table(
                ["HDRMARK\x01", "ok"],
                [("VALMARK\x02\x03", "fine"), ("VALMARK\ufffe", "VALMARK\ud800")],
            ),
            "second_t": x2.table(["b"], [("VALMARK\x0b",), ("VALMARK\uffff",), (None,)]),  # 2
            "empty_t": x2.table(["EMPTYMARK\x1f", "c"], []),  # 1 header, no rows
        }
        jobs = [{"name": n, "query": f"SELECT * FROM {n}"} for n in self.results]
        for attempt in (1, 2):  # the count starts again for every export
            with self.subTest(export=attempt):
                self.export(jobs)
                lines = self.warnings()
                self.assertEqual(len(lines), 1, lines)
                self.assertIn(" 7 cell(s)", lines[0])
                for mark in ("VALMARK", "HDRMARK", "EMPTYMARK"):
                    self.assertNotIn(mark, self.output)

    def test_b10_no_warning_when_nothing_is_removed(self):
        values = ["a\tb\nc\r\nd", "\x7f\x85", "ไทย 😀", "_x0041_", "=1+1", "�", "", None]
        self.export_table(["h\t1"], [(value,) for value in values])
        self.assertEqual(self.warnings(), [])
        self.export_table(["a", "b"], [])
        self.assertEqual(self.warnings(), [])

    def test_b10_no_warning_for_a_sheet_that_failed(self):
        self.results = {"t": x2.table(["a"], [("x\x01",), (x2._Unprintable(),)])}
        self.export([{"name": "J", "query": "SELECT * FROM t"}])
        self.assertEqual(self.warnings(), [])

    def test_b10_no_warning_when_stopped_before_any_job(self):
        self.stop_event.set()
        self.results = {"t": x2.table(["a"], [("x\x01",)])}
        self.run_export([{"name": "J", "query": "SELECT * FROM t"}])
        self.assertEqual(self.warnings(), [])


if __name__ == "__main__":
    unittest.main()
