"""D2 characterization (AC-35, AC-36): dialogs before they are split.

Only what other files do not lock yet:
* Script Groups window: texts, preview, export payload, following the profile
  (its actions and rollback: test_r7_script_groups_dialog_rollback.py);
* list_tables: every log line and row for each database type
  (Stop: test_t44_tables_stop.py, test_list_tables_stop.py).
Load Excel / Reset Parameter: test_x4_x5_value_dialogs_characterization.py and
test_d3_value_search_characterization.py. Export: test_x2_export_excel_characterization.py.

Real Tk, withdrawn root; dialogs are transparent, off screen and never activated.
Temporary files only, no database, no clipboard.
"""

import ast
import gc
import logging
import os
import sys
import time
import tkinter as tk
import unittest
import weakref
from typing import Optional
from unittest import mock

TESTS_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, TESTS_DIR)
sys.path.insert(0, os.path.dirname(TESTS_DIR))

import database_connect_gui as app  # noqa: E402
import test_d1_main_window_characterization as d1  # noqa: E402  (module only: no re-run)
import test_t44_tables_stop as t44  # noqa: E402

GUI = app.DatabaseConnectorGUI


class HiddenToplevel(tk.Toplevel):
    """Mapped but invisible, off screen and never activated."""

    grabs = 0

    def __init__(self, *args, **options):
        super().__init__(*args, **options)
        self.wm_overrideredirect(True)
        self.wm_attributes("-alpha", 0.0)
        self.wm_geometry("+20000+20000")

    def transient(self, master=None):
        """Skipped: a transient window of a withdrawn root is never mapped."""

    def geometry(self, size=None):
        size = size.split("+")[0] if size else None
        return self.wm_geometry(f"{size}+20000+20000" if size else None)

    def grab_set(self):
        self.grabs += 1  # counted only: a test must not take the input

    def focus_force(self):
        """Skipped: a test must not take the focus."""


class WindowCase(unittest.TestCase):
    maxDiff = None

    @classmethod
    def setUpClass(cls):
        cls.addClassCleanup(cls.free_tk_objects)  # registered first: runs last
        cls.window = d1.MainWindow(cls, {"db_profiles.json": d1.PROFILES})
        cls.gui, cls.root = cls.window.gui, cls.window.root
        patcher = mock.patch.object(app.tk, "Toplevel", HiddenToplevel)
        patcher.start()
        cls.addClassCleanup(patcher.stop)

    @classmethod
    def free_tk_objects(cls):
        """Collect the destroyed window here: a later test's worker thread that
        collects its Tk images / variables waits on a main loop that never runs."""
        cls.window = cls.gui = cls.root = None
        gc.collect()

    def setUp(self):
        app.messagebox.reset_mock()
        self.gui.results_text.delete("1.0", "end")
        self.addCleanup(self.close_all)

    def dialogs(self) -> list:
        return [w for w in self.root.winfo_children() if isinstance(w, HiddenToplevel)]

    def close_all(self) -> None:
        for dialog in self.dialogs():
            dialog.destroy()

    def dialog(self) -> HiddenToplevel:
        (dialog,) = self.dialogs()
        return dialog

    def button(self, text: str):
        (button,) = [
            w
            for w in d1.walk(self.dialog())
            if d1.option(w, "text") == text and hasattr(w, "invoke")
        ]
        return button

    def press(self, text: str) -> None:
        self.button(text).invoke()

    def listboxes(self) -> list:
        return [w for w in d1.walk(self.dialog()) if isinstance(w, tk.Listbox)]

    def labels(self) -> list:
        return [d1.option(w, "text") for w in d1.walk(self.dialog()) if w.winfo_class() == "Label"]

    def pick(self, box, *indexes: int) -> None:
        box.selection_clear(0, "end")
        for index in indexes:
            box.selection_set(index)
        self.send(box, "<<ListboxSelect>>")

    def send(self, widget, event: str) -> None:
        widget.winfo_id()  # a widget that is not drawn yet gets events once it has an id
        widget.event_generate(event)


# ------------------------------------------------------------- Script Groups
def script_groups() -> list:
    return [
        {
            "name": "Alpha",
            "profile": "P1",
            "scripts": [
                {"name": "a1", "query": "SELECT 'a1'"},
                {"name": "a2", "query": "SELECT 'a2'", "note": "kept"},
            ],
        },
        {"name": "Empty", "profile": "P1", "scripts": []},
        {"name": "Other", "profile": "P2", "scripts": [{"name": "o1", "query": "SELECT 'o1'"}]},
    ]


class ScriptGroupsWindowTests(WindowCase):
    """AC-35"""

    def setUp(self):
        super().setUp()
        self.addCleanup(self.gui.profile_combo.set, "P1")
        self.gui.profile_combo.set("P1")
        self.gui.script_groups = script_groups()
        self.gui.show_script_groups_dialog()
        self.groups, self.scripts = self.listboxes()

    def preview(self) -> str:
        (text,) = [w for w in d1.walk(self.dialog()) if isinstance(w, tk.Text)]
        return text.get("1.0", "end-1c")

    def test_ac35_texts_and_preview(self):
        self.assertIn("เก็บ Script เป็นชุด แยกจาก Saved Jobs · Profile: P1", self.labels())
        self.assertEqual(self.groups.get(0, "end"), ("Alpha  (2)", "Empty  (0)"))
        self.assertEqual(self.groups.curselection(), (0,))
        self.assertEqual(self.scripts.get(0, "end"), ("1. a1", "2. a2"))
        self.assertEqual(self.scripts.curselection(), (0,))
        self.assertIn("Alpha   ·   2 scripts · รันตามลำดับ", self.labels())
        self.assertEqual(self.preview(), "SELECT 'a1'")
        self.pick(self.scripts, 1)
        self.assertEqual(self.preview(), "SELECT 'a2'")
        self.pick(self.groups, 1)
        self.assertEqual(self.scripts.size(), 0)
        self.assertEqual(
            self.preview(), "This group has no scripts yet — add one with the buttons below."
        )

    def test_ac35_export_group_payload(self):
        self.pick(self.scripts, 1)
        with mock.patch.object(self.gui, "export_jobs_to_excel") as export:
            self.press("⇩  Export Group to Excel")
        export.assert_called_once_with(
            jobs_override=[
                {"name": "a1", "query": "SELECT 'a1'", "profile": "P1"},
                {"name": "a2", "query": "SELECT 'a2'", "note": "kept", "profile": "P1"},
            ],
            file_prefix="Alpha",
        )

    def test_ac35_follows_the_profile_of_the_main_window(self):
        self.gui.profile_combo.set("P2")
        self.send(self.dialog(), "<FocusIn>")
        self.assertEqual(self.groups.get(0, "end"), ("Other  (1)",))
        self.assertEqual(self.preview(), "SELECT 'o1'")
        self.gui.profile_combo.set("")
        self.send(self.dialog(), "<FocusIn>")
        self.assertIn("เก็บ Script เป็นชุด แยกจาก Saved Jobs · Profile: -", self.labels())
        self.assertEqual(self.preview(), "No group yet — click '+ New Group' to create one.")

    def test_ac35_opened_twice_is_one_window(self):
        first = self.dialog()
        self.gui.show_script_groups_dialog()
        self.assertEqual(self.dialogs(), [first])
        self.assertEqual(first.grabs, 0)  # not modal: the main window stays usable


# --------------------------------------------------------------- list_tables
CLEARED = "<log cleared>"


def tables_run(db_type: str, one_database: bool, fail_at: Optional[int] = None) -> str:
    """Steps, rows and the whole log (also the lines before it is cleared at the end)."""

    def cleared(self) -> None:
        self.results_text.insert(tk.END, CLEARED + "\n")

    with mock.patch.object(GUI, "_clear_results_keep_stop_lines", cleared):
        run = t44._Run(db_type, one_database, fail_at=fail_at)
    rows = [" | ".join(row.values()) for popup in run.popup for row in popup]
    return "\n".join(["-- steps", *run.calls, "-- rows", *rows, "-- log", run.log.strip("\n")])


class ListTablesTests(unittest.TestCase):
    """AC-35 / AC-36"""

    maxDiff = None

    def test_ac35_steps_rows_and_log(self):
        for (db_type, one_database), expected in TABLES_RUNS.items():
            with self.subTest(db=db_type, one=one_database):
                self.assertEqual(tables_run(db_type, one_database), expected.strip("\n"))

    def test_ac35_a_failing_step_does_not_stop_the_others(self):
        """One schema / database that cannot be read: the rest is still listed."""
        logging.disable(logging.CRITICAL)
        self.addCleanup(logging.disable, logging.NOTSET)
        for db_type, one_database, fail_at, step, rows in (
            ("PostgreSQL", True, 3, "get_table_names public", ["db | sys", "db | s2"]),
            ("PostgreSQL", False, 2, "create_engine cs/d1", ["d2 | public", "d2 | sys", "d2 | s2"]),
            (
                "PostgreSQL",
                False,
                5,
                "get_table_names public",
                ["d1 | sys", "d1 | s2", "d2 | public", "d2 | sys", "d2 | s2"],
            ),
            (
                "Microsoft SQL Server",
                False,
                5,
                "cs/d1 tables by SQL",
                ["d1 | s2", "d2 | public", "d2 | s2"],
            ),
            ("Oracle", False, 3, "get_table_names d1", ["d2 | d2"]),
        ):
            with self.subTest(db=db_type, one=one_database, step=step):
                lines = tables_run(db_type, one_database, fail_at).split("\n")
                steps = lines[1 : lines.index("-- rows")]
                self.assertEqual(steps[fail_at - 1], step)
                got = lines[lines.index("-- rows") + 1 : lines.index("-- log")]
                self.assertEqual(got, [f"{row} | {name}" for row in rows for name in "ab"])


# --------------------------------------------------------------- D2 split
D2_DIALOGS = (
    "load_excel_template_dialog",
    "export_jobs_to_excel",
    "show_script_groups_dialog",
    "show_reset_parameter_dialog",
    "list_tables",
    "_tables_connection",
)
D2_CLASSES = (
    "_ScriptGroupsWindow",
    "_ResetParameterWindow",
    "_LoadExcelWindow",
    "_ExcelExportRun",
    "_ExportJob",
    "_TablesReader",
)
D2_HELPERS = (
    "_groups_listbox",
    "_groups_button",
    "_export_file_name",
    "_value_dialog_window",
    "_value_dialog_footer",
    "_column_listbox",
    "_selected_listbox",
    "_sql_preview_box",
)


class SplitShapeTests(unittest.TestCase):
    """AC-36"""

    def test_ac36_at_most_8_levels_of_indent(self):
        """Level = indent of a statement below its own `def` (nested functions count)."""
        with open(app.__file__, encoding="utf-8") as handle:
            tree = ast.parse(handle.read())
        top = {n.name: n for n in tree.body if isinstance(n, (ast.FunctionDef, ast.ClassDef))}
        gui = {
            n.name: n for n in top["DatabaseConnectorGUI"].body if isinstance(n, ast.FunctionDef)
        }
        functions = {name: gui[name] for name in D2_DIALOGS}
        functions.update({name: top[name] for name in D2_HELPERS})
        for name in D2_CLASSES:
            for node in top[name].body:
                if isinstance(node, ast.FunctionDef):
                    functions[f"{name}.{node.name}"] = node
        for name, function in functions.items():
            with self.subTest(function=name):
                deepest = max(
                    (n.col_offset - function.col_offset) // 4
                    for n in ast.walk(function)
                    if isinstance(n, ast.stmt)
                )
                self.assertLessEqual(deepest, 8)


class ScriptGroupsLifecycleTests(WindowCase):
    """AC-35: close, open again; nothing of a closed window stays behind."""

    def setUp(self):
        super().setUp()
        self.gui.profile_combo.set("P1")
        self.gui.script_groups = script_groups()

    def test_ac35_close_clears_the_callbacks_and_frees_the_window(self):
        for _ in range(2):
            self.gui.show_script_groups_dialog()
            refresh, select = self.gui._script_groups_refresh, self.gui._script_groups_select
            self.assertTrue(select("Alpha", 1))
            _groups, scripts = self.listboxes()
            self.assertEqual(scripts.curselection(), (1,))
            refresh("Empty")
            self.assertEqual(scripts.size(), 0)
            owner = weakref.ref(refresh.__self__)
            del refresh, select
            self.dialog().destroy()
            self.assertIsNone(self.gui._script_groups_refresh)
            self.assertIsNone(self.gui._script_groups_select)
            self.gui._apply_run_lock(False)  # the poll: drops the destroyed buttons
            gc.collect()
            self.assertIsNone(owner())

    def test_ac35_old_window_destroyed_late_keeps_the_new_callbacks(self):
        self.gui.show_script_groups_dialog()
        old = self.dialog()
        self.gui._script_groups_window = None  # lets a second one open
        self.gui.show_script_groups_dialog()
        refresh, select = self.gui._script_groups_refresh, self.gui._script_groups_select
        old.destroy()
        self.assertIs(self.gui._script_groups_refresh, refresh)
        self.assertIs(self.gui._script_groups_select, select)


class ExcelBytes(bytes):
    """A file content the garbage collector can see."""


class LoadExcelMemoryTests(WindowCase):
    """AC-35: a closed Load Excel window keeps no copy of the Excel file."""

    def test_ac35_closed_window_frees_the_excel_file(self):
        book = os.path.join(self.window.folder, "book.xlsx")
        app.pd.DataFrame({"acc": ["a1"]}).to_excel(book, index=False)
        read = self.gui._read_file_bytes_shared
        self.gui.sql_context.delete("1.0", "end")
        self.gui.sql_context.insert("1.0", "SELECT 1 FROM t WHERE acc IN ('q')")
        with mock.patch.object(app.filedialog, "askopenfilename", return_value=book):
            with mock.patch.object(
                self.gui, "_read_file_bytes_shared", lambda path: ExcelBytes(read(path))
            ):
                for _ in range(3):
                    self.gui.load_excel_template_dialog()
                    self.root.update()
                    self.dialog().destroy()
                    self.root.update()
        gc.collect()
        self.assertEqual(sum(type(o) is ExcelBytes for o in gc.get_objects()), 0)


class ValueDialogCloseTests(WindowCase):
    """AC-35: closing drops the window's own data, not what Confirm handed over."""

    SQL = "SELECT 1 FROM t WHERE acc IN ('q')"

    def setUp(self):
        super().setUp()
        self.errors = []
        self.root.report_callback_exception = lambda *error: self.errors.append(error[1])
        self.addCleanup(self.gui.reset_all_parameters)
        self.gui.reset_all_parameters()
        self.gui.loaded_excel_data = None
        self.gui.sql_context.delete("1.0", "end")
        self.gui.sql_context.insert("1.0", self.SQL)
        self.book = os.path.join(self.window.folder, "close.xlsx")
        app.pd.DataFrame({"acc": ["a1", "a2"]}).to_excel(self.book, index=False)

    def sql(self) -> str:
        return self.gui.sql_context.get("1.0", "end-1c").rstrip("\n")

    def load_excel(self) -> None:
        with mock.patch.object(app.filedialog, "askopenfilename", return_value=self.book):
            self.gui.load_excel_template_dialog()
        self.root.update()

    def type_in_the_searches_and_close(self) -> None:
        """Closes while the debounce timers of the search boxes are still waiting."""
        for entry in [w for w in d1.walk(self.dialog()) if w.winfo_class() == "TEntry"]:
            entry.insert(0, "a")
        self.dialog().destroy()
        until = time.monotonic() + 0.4  # past the 150 ms delay
        while time.monotonic() < until:
            self.root.update()
            time.sleep(0.01)

    def test_ac35_confirm_keeps_the_loaded_data_after_close(self):
        self.load_excel()
        self.press("☑  Select All")
        self.press("✓  Confirm · ใส่ค่าใน SQL")
        self.root.update()
        self.assertEqual(self.dialogs(), [])
        self.assertEqual(list(self.gui.loaded_excel_data["acc"]), ["a1", "a2"])
        self.assertEqual(self.sql(), "SELECT 1 FROM t WHERE acc IN ('a1', 'a2')")
        self.gui.show_reset_parameter_dialog()
        self.root.update()
        self.press("☑  Select All")
        self.press("↩  Confirm · Reset ค่าที่เลือก")
        self.root.update()
        self.assertEqual(self.dialogs(), [])
        self.assertEqual(self.sql(), self.SQL)
        self.assertEqual(self.errors, [])

    def test_ac35_close_with_a_search_waiting(self):
        self.load_excel()
        self.type_in_the_searches_and_close()
        self.gui.show_reset_parameter_dialog()  # values from the IN (...) list
        self.root.update()
        self.type_in_the_searches_and_close()
        self.assertEqual(self.sql(), self.SQL)
        self.assertEqual(self.errors, [])

    def test_ac35_closed_reset_window_keeps_no_values(self):
        for ticked in (False, True):
            with self.subTest(ticked=ticked):
                made = []
                real = app._ResetParameterWindow

                def keep(*args, **kwargs):
                    made.append(real(*args, **kwargs))
                    return made[-1]

                with mock.patch.object(app, "_ResetParameterWindow", keep):
                    self.gui.show_reset_parameter_dialog()
                (window,) = made
                self.assertTrue(window.column_tokens)
                if ticked:
                    self.press("☑  Select All")
                self.press("ยกเลิก")
                self.assertEqual(
                    (window.source_sql, window.detected, window.column_tokens),
                    (None, [], {}),
                )
                self.assertEqual(window.column_selected, {})


TABLES_RUNS = {
    ("PostgreSQL", True): """
-- steps
inspect
get_schema_names
get_table_names public
get_table_names sys
get_table_names s2
-- rows
db | public | a
db | public | b
db | sys | a
db | sys | b
db | s2 | a
db | s2 | b
-- log
Fetching database schema information...

<log cleared>
✅ Found 6 tables across 3 schemas in 1 database(s)

Opening results in new window...
💡 Tip: Double-click on a table to insert it into SQL Query
""",
    ("PostgreSQL", False): """
-- steps
list databases
create_engine cs/d1
inspect
get_schema_names
get_table_names public
get_table_names sys
get_table_names s2
create_engine cs/d2
inspect
get_schema_names
get_table_names public
get_table_names sys
get_table_names s2
-- rows
d1 | public | a
d1 | public | b
d1 | sys | a
d1 | sys | b
d1 | s2 | a
d1 | s2 | b
d2 | public | a
d2 | public | b
d2 | sys | a
d2 | sys | b
d2 | s2 | a
d2 | s2 | b
-- log
Fetching database schema information...


──────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────
📁 Processing database: d1
   🔌 Connecting to d1...
   ✅ Connected! Found 3 schemas: ['public', 'sys', 's2']
      ✅ Schema 'public': 2 tables
      ✅ Schema 'sys': 2 tables
      ✅ Schema 's2': 2 tables
   📊 Completed d1: 3 schemas, 6 tables total

──────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────
📁 Processing database: d2
   🔌 Connecting to d2...
   ✅ Connected! Found 3 schemas: ['public', 'sys', 's2']
      ✅ Schema 'public': 2 tables
      ✅ Schema 'sys': 2 tables
      ✅ Schema 's2': 2 tables
   📊 Completed d2: 3 schemas, 6 tables total
<log cleared>
✅ Found 12 tables across 3 schemas in 2 database(s)

Opening results in new window...
💡 Tip: Double-click on a table to insert it into SQL Query
""",
    ("MySQL", True): """
-- steps
inspect
get_schema_names
get_table_names public
get_table_names s2
-- rows
db | public | a
db | public | b
db | s2 | a
db | s2 | b
-- log
Fetching database schema information...

<log cleared>
✅ Found 4 tables across 2 schemas in 1 database(s)

Opening results in new window...
💡 Tip: Double-click on a table to insert it into SQL Query
""",
    ("MySQL", False): """
-- steps
list databases
create_engine cs/d1
inspect
get_schema_names
get_table_names public
get_table_names s2
create_engine cs/d2
inspect
get_schema_names
get_table_names public
get_table_names s2
-- rows
d1 | public | a
d1 | public | b
d1 | s2 | a
d1 | s2 | b
d2 | public | a
d2 | public | b
d2 | s2 | a
d2 | s2 | b
-- log
Fetching database schema information...


──────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────
📁 Processing database: d1
   🔌 Connecting to d1...
   ✅ Connected! Found 3 schemas: ['public', 'sys', 's2']
      ✅ Schema 'public': 2 tables
      ⏭️  Skipping system schema: sys
      ✅ Schema 's2': 2 tables
   📊 Completed d1: 2 schemas, 4 tables total

──────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────
📁 Processing database: d2
   🔌 Connecting to d2...
   ✅ Connected! Found 3 schemas: ['public', 'sys', 's2']
      ✅ Schema 'public': 2 tables
      ⏭️  Skipping system schema: sys
      ✅ Schema 's2': 2 tables
   📊 Completed d2: 2 schemas, 4 tables total
<log cleared>
✅ Found 8 tables across 2 schemas in 2 database(s)

Opening results in new window...
💡 Tip: Double-click on a table to insert it into SQL Query
""",
    ("Microsoft SQL Server", True): """
-- steps
inspect
get_schema_names
get_table_names public
get_table_names s2
-- rows
db | public | a
db | public | b
db | s2 | a
db | s2 | b
-- log
Fetching database schema information...

<log cleared>
✅ Found 4 tables across 2 schemas in 1 database(s)

Opening results in new window...
💡 Tip: Double-click on a table to insert it into SQL Query
""",
    ("Microsoft SQL Server", False): """
-- steps
list databases
create_engine cs/d1
inspect
get_schema_names
cs/d1 tables by SQL
cs/d1 tables by SQL
create_engine cs/d2
inspect
get_schema_names
cs/d2 tables by SQL
cs/d2 tables by SQL
-- rows
d1 | public | a
d1 | public | b
d1 | s2 | a
d1 | s2 | b
d2 | public | a
d2 | public | b
d2 | s2 | a
d2 | s2 | b
-- log
Fetching database schema information...


======================================================================================================================================================
SQL Server - Found 2 databases:
  - d1
  - d2
======================================================================================================================================================


──────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────
📁 Processing database: d1
   🔌 Connecting to d1...
   ✅ Connected! Found 3 schemas: ['public', 'sys', 's2']
      ✅ Schema 'public': 2 tables
      ⏭️  Skipping system schema: sys
      ✅ Schema 's2': 2 tables
   📊 Completed d1: 2 schemas, 4 tables total

──────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────
📁 Processing database: d2
   🔌 Connecting to d2...
   ✅ Connected! Found 3 schemas: ['public', 'sys', 's2']
      ✅ Schema 'public': 2 tables
      ⏭️  Skipping system schema: sys
      ✅ Schema 's2': 2 tables
   📊 Completed d2: 2 schemas, 4 tables total
<log cleared>
✅ Found 8 tables across 2 schemas in 2 database(s)

Opening results in new window...
💡 Tip: Double-click on a table to insert it into SQL Query
""",
    ("Oracle", True): """
-- steps
inspect
get_schema_names
get_table_names public
get_table_names s2
-- rows
db | public | a
db | public | b
db | s2 | a
db | s2 | b
-- log
Fetching database schema information...

<log cleared>
✅ Found 4 tables across 2 schemas in 1 database(s)

Opening results in new window...
💡 Tip: Double-click on a table to insert it into SQL Query
""",
    ("Oracle", False): """
-- steps
list databases
inspect
get_table_names d1
inspect
get_table_names d2
-- rows
d1 | d1 | a
d1 | d1 | b
d2 | d2 | a
d2 | d2 | b
-- log
Fetching database schema information...


──────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────
📁 Processing database: d1

──────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────
📁 Processing database: d2
<log cleared>
✅ Found 4 tables across 2 schemas in 2 database(s)

Opening results in new window...
💡 Tip: Double-click on a table to insert it into SQL Query
""",
}


if __name__ == "__main__":
    unittest.main()
