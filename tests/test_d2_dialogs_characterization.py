"""D2 characterization (AC-35, AC-36): dialogs before they are split.

Only what other files do not lock yet:
* Smart Table Data Manager (`load_table_data_dialog`): no window test existed;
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
import inspect
import json
import logging
import os
import sys
import textwrap
import tkinter as tk
import unittest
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
        cls.window = d1.MainWindow(cls, {"db_profiles.json": d1.PROFILES})
        cls.gui, cls.root = cls.window.gui, cls.window.root
        patcher = mock.patch.object(app.tk, "Toplevel", HiddenToplevel)
        patcher.start()
        cls.addClassCleanup(patcher.stop)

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

    def set_sql(self, sql: str, cursor: str = "end") -> None:
        self.gui.sql_context.delete("1.0", "end")
        self.gui.sql_context.insert("1.0", sql)
        self.gui.sql_context.mark_set("insert", cursor)

    def sql(self) -> str:
        return self.gui.sql_context.get("1.0", "end-1c")


# -------------------------------------------------- Smart Table Data Manager
TABLES = {
    "SCH.T_ONE": {
        "columns": 3,
        "column_data": {
            "Acc No": ["A1", "O'B", None],
            "AMT": [1234.0],
            "NOTE": ["a\\1", "b"],
        },
    },
    "T_TWO": {"columns": 1, "column_data": {"ID": [7, 8.5]}},
}
DATA = {"phase": "UAT", "timestamp": "2026-01-02 03:04:05", "tables": TABLES}
RAW, VARIABLE = "📝 Raw Data (direct insert)", "🔤 Variable (for templates)"
INSERT = "📝 Insert & Save Mapping"


class TableDataManagerTests(WindowCase):
    """AC-35: SQL text, variables, mapping file and messages of the window."""

    def setUp(self):
        super().setUp()
        self.gui.saved_table_mappings = {}
        self.gui.sync_interval_seconds = 300
        self.gui.last_table_data_mtime = None
        self.addCleanup(self.stop_sync)
        self.addCleanup(self.remove, "table_mappings.json")
        self.addCleanup(self.remove, "mail_table_data.json")

    def stop_sync(self) -> None:
        self.gui.auto_sync_enabled.set(False)
        if self.gui.sync_timer_id:
            self.root.after_cancel(self.gui.sync_timer_id)
        self.gui.sync_timer_id = None

    def path(self, name: str) -> str:
        return os.path.join(self.window.folder, name)

    def remove(self, name: str) -> None:
        if os.path.exists(self.path(name)):
            os.remove(self.path(name))

    def write(self, content: str) -> None:
        with open(self.path("mail_table_data.json"), "w", encoding="utf-8") as handle:
            handle.write(content)

    def open(self, sql: str = "", cursor: str = "end") -> None:
        self.set_sql(sql, cursor)
        self.write(json.dumps(DATA))
        self.gui.load_table_data_dialog()
        app.messagebox.showerror.assert_not_called()

    def preview(self) -> str:
        (text,) = [w for w in d1.walk(self.dialog()) if isinstance(w, tk.Text)]
        self.assertEqual(str(text["state"]), "disabled")
        return text.get("1.0", "end-1c")

    def mapping_file(self) -> object:
        try:
            with open(self.path("table_mappings.json"), encoding="utf-8") as handle:
                return json.load(handle)
        except FileNotFoundError:
            return None

    def insert(self, table: int, columns: tuple, mode: str = RAW) -> str:
        """Pick, insert, and give back the message. The window closes."""
        tables, column_box = self.listboxes()
        self.pick(tables, table)
        self.pick(column_box, *columns)
        self.press(mode)
        self.press(INSERT)
        self.assertEqual(self.dialogs(), [])
        app.messagebox.showinfo.assert_called_once()
        title, message = app.messagebox.showinfo.call_args.args
        self.assertEqual(title, "Success")
        return message

    # ---- opening
    def test_ac35_no_file_no_tables_or_broken_file_opens_nothing(self):
        for content, box, title in (
            (None, app.messagebox.showinfo, "No Table Data"),
            ('{"tables": {}}', app.messagebox.showinfo, "No Tables"),
            ("{broken", app.messagebox.showerror, "Load Error"),
        ):
            with self.subTest(content=content):
                app.messagebox.reset_mock()
                if content is not None:
                    self.write(content)
                self.gui.load_table_data_dialog()
                box.assert_called_once()
                self.assertEqual(box.call_args.args[0], title)
                self.assertEqual(self.dialogs(), [])

    def test_ac35_first_table_is_shown(self):
        self.open()
        dialog = self.dialog()
        self.assertEqual(dialog.title(), "📊 Smart Table Data Manager")
        self.assertEqual(dialog.grabs, 1)
        self.assertIn(
            "📋 Phase: UAT | 🕒 Exported: 2026-01-02 03:04:05 | 📊 Tables: 2", self.labels()
        )
        self.assertIn("🔴 Auto-sync OFF", self.labels())
        tables, columns = self.listboxes()
        self.assertEqual(tables.get(0, "end"), ("📊 SCH.T_ONE (3 cols)", "📊 T_TWO (1 cols)"))
        self.assertEqual(tables.curselection(), (0,))
        self.assertEqual(
            columns.get(0, "end"),
            ("📋 Acc No (3 vals)", "📋 AMT (1 vals)", "📋 NOTE (2 vals)"),
        )
        self.assertEqual(columns.curselection(), ())
        self.assertEqual(
            self.preview(),
            "Table: SCH.T_ONE\n" + "=" * 50 + "\n\nColumns (3):\n\n"
            "  • Acc No\n  • AMT\n  • NOTE\n\n💡 Select columns to preview",
        )

    def test_ac35_preview_of_picked_columns(self):
        self.open()
        columns = self.listboxes()[1]
        self.pick(columns, 0, 1)
        line = f"\n{'─' * 50}\n\n"
        expected = (
            f"📊 SCH.T_ONE\nSelected: 2 column(s)\n{'=' * 50}\n\n"
            f"📌 Acc No  (3 values)\n   1. A1\n   2. O'B\n   3. None\n{line}"
            f"📌 AMT  (1 values)\n   1. 1234.0\n{line}"
        )
        self.assertEqual(self.preview(), expected)
        self.press("✅ All")
        self.assertEqual(columns.curselection(), (0, 1, 2))
        self.assertIn("Selected: 3 column(s)", self.preview())
        self.press("❌ Clear")
        self.assertEqual(columns.curselection(), ())
        self.assertIn("Select columns to preview", self.preview())

    def test_ac35_changing_the_table_changes_the_columns(self):
        self.open()
        tables, columns = self.listboxes()
        self.pick(columns, 0)
        self.pick(tables, 1)
        self.assertEqual(columns.get(0, "end"), ("📋 ID (2 vals)",))
        self.assertEqual(columns.curselection(), ())
        self.assertTrue(self.preview().startswith("Table: T_TWO\n"))

    def test_ac35_saved_mapping_is_marked_and_picked(self):
        self.gui.saved_table_mappings = {"SCH.T_ONE": ["NOTE", "gone", "Acc No"]}
        self.open()
        tables, columns = self.listboxes()
        self.assertEqual(tables.get(0, "end"), ("📌 SCH.T_ONE (3 cols)", "📊 T_TWO (1 cols)"))
        self.assertEqual(
            columns.get(0, "end"),
            ("📌 Acc No (3 vals)", "📋 AMT (1 vals)", "📌 NOTE (2 vals)"),
        )
        self.assertEqual(columns.curselection(), (0, 2))
        self.assertIn("Selected: 2 column(s)", self.preview())

    # ---- inserting
    def test_ac35_raw_values_in_the_sql(self):
        cases = (
            # column after WHERE without a condition
            ("SELECT * FROM t WHERE amt", (1,), "SELECT * FROM t WHERE amt = 1234"),
            # an existing condition is replaced, only the first one
            (
                "SELECT * FROM t WHERE AMT in (1, 2) OR amt = 3",
                (1,),
                "SELECT * FROM t WHERE amt = 1234 OR amt = 3",
            ),
            ("WHERE accno = 'x' AND b = 1", (0,), "WHERE accno in ('A1', 'O''B', NULL) AND b = 1"),
            # not in the SQL: written at the cursor
            ("SELECT 1 WHERE ", (2,), "SELECT 1 WHERE note in ('a\\1', 'b') "),
        )
        for before, columns, after in cases:
            with self.subTest(sql=before):
                app.messagebox.reset_mock()
                self.open(before)
                self.insert(0, columns)
                self.assertEqual(self.sql(), after)

    def test_ac35_raw_message_and_mapping_file(self):
        self.open("WHERE ID")
        message = self.insert(1, (0,))
        self.assertEqual(self.sql(), "WHERE ID in (7, 8.5)")
        self.assertEqual(
            message,
            "✅ Inserted 1 column(s)!\n📌 Mapping saved for future use\n\n"
            "Updated: id in (7, 8.5)",
        )
        self.assertEqual(self.gui.saved_table_mappings, {"T_TWO": ["ID"]})
        self.assertEqual(self.mapping_file(), {"T_TWO": ["ID"]})

    def test_ac35_variables(self):
        self.open("SELECT * FROM t WHERE x IN ()", "1.28")
        message = self.insert(0, (1,), VARIABLE)
        name = app.table_variable_name("SCH.T_ONE", "AMT")
        self.assertEqual(self.sql(), f"SELECT * FROM t WHERE x IN ({name} )")
        self.assertIn(f"\nVariable: {name}", message)
        self.assertNotIn("Auto-sync", message)
        # the variable is one that Run can fill from the loaded data
        result = self.gui.auto_replace_table_variables()
        self.assertTrue(result.ok)
        self.assertEqual(result.sql, "SELECT * FROM t WHERE x IN (1234 )")

    def test_ac35_several_columns_at_the_cursor(self):
        """Quirk kept: each one is written at the first cursor place, so the last comes first."""
        self.open("AB", "1.1")
        message = self.insert(0, (0, 1), VARIABLE)
        one, two = (app.table_variable_name("SCH.T_ONE", c) for c in ("Acc No", "AMT"))
        self.assertEqual(self.sql(), f"A{two} {one} B")
        self.assertIn(f"Variable: {one}\nVariable: {two}", message)
        app.messagebox.reset_mock()
        self.open("AB", "1.1")
        self.insert(0, (1, 2))
        self.assertEqual(self.sql(), "Anote in ('a\\1', 'b') amt = 1234 B")

    def test_ac35_nothing_picked_warns_and_stays_open(self):
        self.open("SELECT 1")
        self.press(INSERT)
        app.messagebox.showwarning.assert_called_once_with(
            "No Selection", "Please select table and column(s)", parent=self.dialog()
        )
        self.assertEqual(self.sql(), "SELECT 1")
        self.assertIsNone(self.mapping_file())

    def test_ac35_cancel_changes_nothing(self):
        self.open("SELECT 1")
        self.pick(self.listboxes()[1], 0)
        self.press("✖ Cancel")
        self.assertEqual(self.dialogs(), [])
        self.assertEqual(self.sql(), "SELECT 1")
        self.assertEqual(self.gui.saved_table_mappings, {})
        self.assertIsNone(self.mapping_file())
        self.assertEqual(app.messagebox.mock_calls, [])

    # ---- quick actions, auto-sync, mouse wheel
    def test_ac35_quick_actions(self):
        self.open()
        for text, handler, args in (
            ("💾 Save as Template", "save_query_template_dialog", ()),
            ("📋 Load Template", "load_query_template_dialog", (TABLES,)),
            ("🎯 Smart Map All", "smart_map_all_tables", (TABLES,)),
        ):
            with self.subTest(button=text), mock.patch.object(self.gui, handler) as called:
                self.press(text)
                called.assert_called_once_with(*args)

    def test_ac35_reload_opens_a_second_window_with_the_new_file(self):
        """Quirk kept: the first window stays open behind the new one."""
        self.open()
        self.write(json.dumps({**DATA, "phase": "PROD"}))
        self.press("🔄 Reload Latest Data")
        self.assertEqual(len(self.dialogs()), 2)
        texts = [d1.option(w, "text") for w in d1.walk(self.dialogs()[-1])]
        self.assertTrue(any("Phase: PROD" in text for text in texts))

    def test_ac35_auto_sync(self):
        self.open()
        check = "Enable auto-sync when file changes"
        self.press("🔄 Enable Auto-Sync")
        self.assertTrue(self.gui.auto_sync_enabled.get())
        self.assertIn("🟢 Auto-sync ON", self.labels())
        first = self.gui.sync_timer_id
        self.assertIsNotNone(first)
        self.assertEqual(self.window.log(), "🔄 Auto-sync enabled\n   Checking every 300s\n\n")
        (entry,) = [w for w in d1.walk(self.dialog()) if w.winfo_class() == "Entry"]
        for typed, seconds in (("60", 60), ("abc", 60)):
            entry.delete(0, "end")
            entry.insert(0, typed)
            self.press("✓")
            self.assertEqual(self.gui.sync_interval_seconds, seconds)
        self.assertNotEqual(self.gui.sync_timer_id, first)
        self.assertNotIn(first, self.root.tk.splitlist(self.root.tk.call("after", "info")))
        self.press(check)  # it was ticked by the button: this unticks it
        self.assertFalse(self.gui.auto_sync_enabled.get())
        self.assertIn("🔴 Auto-sync OFF", self.labels())
        self.assertIsNone(self.gui.sync_timer_id)
        self.assertTrue(self.window.log().endswith("⏸️ Auto-sync disabled\n\n"))

    def test_ac35_variable_message_while_auto_sync_is_on(self):
        self.open()
        self.press("🔄 Enable Auto-Sync")
        message = self.insert(1, (0,), VARIABLE)
        self.assertTrue(message.endswith("variables use the latest data on every Run"), message)

    def test_ac35_mouse_wheel_is_given_back(self):
        self.root.bind_all("<MouseWheel>", lambda _e: None)
        self.open()
        self.assertEqual(self.root.bind_all("<MouseWheel>"), "")
        self.press("✖ Cancel")
        self.assertNotEqual(self.root.bind_all("<MouseWheel>"), "")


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

    @unittest.expectedFailure  # รอ D2: remove this line when D2 is tested
    def test_ac36_at_most_8_levels_of_indent(self):
        """Level = indent of a statement below `def list_tables` (nested functions count)."""
        tree = ast.parse(textwrap.dedent(inspect.getsource(GUI.list_tables)))
        deepest = max(n.col_offset // 4 for n in ast.walk(tree) if isinstance(n, ast.stmt))
        self.assertLessEqual(deepest, 8)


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
