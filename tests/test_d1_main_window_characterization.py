"""D1 characterization (AC-33, AC-34): the main window before `__init__` is split.

Real Tk with a withdrawn root (never shown, no focus, no clipboard, no database).
APP_DIR is a temporary folder with invented profiles and jobs.

What is locked, all seen from outside:
* the widget tree: class, text, state, geometry options and bound events, in
  creation order (= Tab order) and with the pack / grid order;
* public attributes: every one of them still exists with the same kind of value.
  New attributes are allowed (a split needs some), missing ones are not;
* what each button, menu entry and clickable label starts;
* the start-up result for several profile files, and the order of the start-up
  steps that need each other.

The inside of the Results Grid and Error & Debug tabs has its own builders and is
not part of D1, so only the tab frames are in the tree.
"""

import json
import os
import re
import sys
import tempfile
import time
import tkinter as tk
import unittest
from tkinter import ttk
from typing import Any, Dict, List, Optional
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import database_connect_gui as app  # noqa: E402

GUI = app.DatabaseConnectorGUI
OWN_BUILDER_TABS = ("📊 Results Grid", "🐛 Error & Debug")

PROFILES = {
    "P1": {
        "db_type": "Oracle",
        "db_user": "u1",
        "db_host": "h1",
        "db_port": "1521:1521",
        "db_name": "n1",
        "sql_query": "SELECT 1 FROM p1",
    },
    "P2": {
        "db_type": "MySQL",
        "db_user": "u2",
        "db_host": "h2",
        "db_port": "3306",
        "db_name": "n2",
        "sql_query": "SELECT 2 FROM p2",
    },
}
JOBS = [
    {"name": "job one", "query": "SELECT 1", "profile": "P1"},
    {"name": "job two", "query": "SELECT 2", "profile": "P2"},
    {"name": "job three", "query": "SELECT 3", "profile": "P2"},
]


def walk(widget) -> list:
    found = []
    for child in widget.winfo_children():
        found.append(child)
        found.extend(walk(child))
    return found


def option(widget, name: str) -> str:
    try:
        return str(widget.cget(name))
    except tk.TclError:
        return ""


def handlers(names) -> dict:
    """Class attributes that only record that they were called."""

    def make(name):
        def record(self, *_args, **_kwargs):
            self.called.append(name)

        return record

    return {name: make(name) for name in names}


class MainWindow:
    """One main window on a temporary APP_DIR."""

    def __init__(
        self,
        test: Any,
        files: Optional[Dict[str, Any]] = None,
        cls: type = GUI,
    ) -> None:
        cleanup = test.addClassCleanup if isinstance(test, type) else test.addCleanup
        skip = unittest.SkipTest
        try:
            self.root = tk.Tk()
        except tk.TclError as error:  # pragma: no cover - no display
            raise skip(f"no display: {error}")
        cleanup(self.destroy)
        self.root.withdraw()
        folder = tempfile.TemporaryDirectory()
        cleanup(folder.cleanup)
        self.folder = folder.name
        for name, content in (files or {}).items():
            with open(os.path.join(self.folder, name), "w", encoding="utf-8") as handle:
                handle.write(content if isinstance(content, str) else json.dumps(content))
        for patcher in (
            mock.patch.object(app, "APP_DIR", self.folder),
            mock.patch.object(app, "messagebox"),
        ):
            patcher.start()
            cleanup(patcher.stop)
        self.gui = cls(self.root)

    def destroy(self) -> None:
        for timer in self.root.tk.splitlist(self.root.tk.call("after", "info")):
            self.root.tk.call("after", "cancel", timer)
        self.root.destroy()

    def log(self) -> str:
        return self.gui.results_text.get("1.0", "end-1c")

    def run_for(self, seconds: float) -> None:
        until = time.monotonic() + seconds
        while time.monotonic() < until:
            self.root.update()
            time.sleep(0.01)


# ------------------------------------------------------------------ the tree
def geometry(widget) -> str:
    manager = widget.winfo_manager()
    if manager == "pack":
        info = tk.Pack.pack_info(widget)  # not the ScrolledText redirect
        keys = ("side", "fill", "expand", "anchor", "padx", "pady")
    elif manager == "grid":
        info = tk.Grid.grid_info(widget)
        keys = ("row", "column", "columnspan", "sticky", "padx", "pady")
    elif manager == "place":
        info = tk.Place.place_info(widget)
        keys = ("relx", "rely", "x", "y", "relwidth", "anchor")
    else:
        return manager or "-"
    default = {
        "side": "top",
        "fill": "none",
        "expand": "0",
        "anchor": {"pack": "center", "place": "nw"}.get(manager),
        "padx": "0",
        "pady": "0",
        "columnspan": "1",
        "relwidth": "",
    }
    parts = []
    for key in keys:
        value = info.get(key, "")
        text = " ".join(map(str, value)) if isinstance(value, tuple) else str(value)
        if text != default.get(key):
            parts.append(f"{key}={text}")
    return " ".join([manager] + parts)


def named(widget) -> str:
    """Class + text; the date in the log file name is not fixed."""
    text = re.sub(r"run_\d{4}-\d\d-\d\d", "run_DATE", option(widget, "text"))
    return f"{widget.winfo_class()} {text!r}" if text else widget.winfo_class()


def describe(widget) -> str:
    parts = [named(widget)]
    if option(widget, "state") not in ("", "normal"):
        parts.append(f"state={option(widget, 'state')}")
    if option(widget, "style"):
        parts.append(f"style={option(widget, 'style')}")
    elif widget.winfo_class() in ("Label", "Checkbutton"):
        parts.append(f"{option(widget, 'fg')}/{option(widget, 'bg')}")
    parts.append(f"[{geometry(widget)}]")
    events = sorted(widget.bind())
    if events:
        parts.append("on " + " ".join(events))
    return " ".join(parts)


def main_window_tree(window: MainWindow) -> List[str]:
    book = window.gui.results_notebook
    skip = {str(tab) for tab in book.tabs() if str(book.tab(tab, "text")) in OWN_BUILDER_TABS}

    def lines(widget, depth):
        out = []
        for child in widget.winfo_children():
            out.append("  " * depth + describe(child))
            if str(child) not in skip:
                out.extend(lines(child, depth + 1))
        return out

    return lines(window.root, 0)


def attributes(gui: GUI) -> Dict[str, str]:
    """name -> kind of value; for a widget also which one it is."""
    return {
        name: named(value) if isinstance(value, tk.Widget) else type(value).__name__
        for name, value in sorted(vars(gui).items())
        if not name.startswith("_csv_")  # Export CSV state: X1 is changing it
    }


def styles(gui: GUI) -> Dict[str, dict]:
    def plain(value):
        if isinstance(value, dict):
            return {str(k): plain(v) for k, v in sorted(value.items())}
        if isinstance(value, (tuple, list)):
            return " ".join(str(plain(v)) for v in value)
        return str(value)

    return {
        name: {
            "configure": plain(gui.style.configure(name) or {}),
            "map": plain(gui.style.map(name) or {}),
        }
        for name in STYLE_NAMES
    }


STYLE_NAMES = (
    "TFrame",
    "App.TFrame",
    "TLabelframe",
    "TLabelframe.Label",
    "TLabel",
    "TButton",
    "Accent.TButton",
    "TCombobox",
    "TEntry",
    "TCheckbutton",
    "TRadiobutton",
    "Treeview",
    "Treeview.Heading",
    "TNotebook",
    "TNotebook.Tab",
    "Horizontal.TProgressbar",
    "TScrollbar",
    "Fluent.TEntry",
    "Password.Fluent.TEntry",
    "Fluent.TCombobox",
    "Fluent.TNotebook",
    "Fluent.TNotebook.Tab",
    "Fluent.Treeview",
    "Fluent.Treeview.Heading",
    "Running.Horizontal.TProgressbar",
)


TREE = r"""
Frame [grid row=0 column=0 sticky=ew]
  Frame [pack side=bottom fill=x]
  Frame [pack fill=x padx=16 pady=9]
    Label 'Profile' #64748B/#FFFFFF [pack side=left padx=0 8]
    TCombobox state=readonly style=Fluent.TCombobox [pack side=left padx=0 12] on <<ComboboxSelected>>
    Frame [pack side=left padx=0 8]
      Label 'PostgreSQL · test@test.com:5432' #0F172A/#FFFFFF [pack anchor=w]
      Label 'Database / Service: test' #64748B/#FFFFFF [pack anchor=w]
    TButton '✎  Details ▾' style=secondary.sm.ffffff.R.TButton [pack side=left padx=0 12]
    Frame [pack side=left padx=0 12]
    TLabel '●  Not Connected' style=danger.ffffff.Pill.TLabel [pack side=left padx=0 10]
    TButton '🔌  Connect' style=primary.sm.ffffff.R.TButton [pack side=left]
    TButton '⋯' style=ghost_muted.sm.ffffff.R.TButton [pack side=right]
    TButton 'Export' style=ghost.sm.ffffff.R.TButton [pack side=right padx=2 0]
    TButton 'Import' style=ghost.sm.ffffff.R.TButton [pack side=right padx=2 0]
    TButton 'Save' style=ghost.sm.ffffff.R.TButton [pack side=right padx=2 0]
    TButton '＋ New' style=ghost.sm.ffffff.R.TButton [pack side=right padx=2 0]
  Label '❌ Not Connected' #e74c3c/#ffffff [-]
Menu [wm]
Frame [-]
  Frame [pack fill=x padx=16 pady=10 12]
    Frame [grid row=0 column=0 sticky=ew]
      Label 'DATABASE TYPE' #64748B/#F8FAFC [grid row=0 column=0 sticky=w pady=0 4]
      TCombobox state=readonly style=Fluent.TCombobox [grid row=1 column=0 sticky=ew] on <<ComboboxSelected>>
    Frame [grid row=0 column=1 sticky=ew padx=10 0]
      Label 'HOST' #64748B/#F8FAFC [grid row=0 column=0 sticky=w pady=0 4]
      TEntry style=Fluent.TEntry [grid row=1 column=0 sticky=ew] on <Button-3> <Control-Key>
    Frame [grid row=0 column=2 sticky=ew padx=10 0]
      Label 'PORT' #64748B/#F8FAFC [grid row=0 column=0 sticky=w pady=0 4]
      TEntry style=Fluent.TEntry [grid row=1 column=0 sticky=ew] on <Button-3> <Control-Key>
    Frame [grid row=0 column=3 sticky=ew padx=10 0]
      Label 'DATABASE / SERVICE NAME' #64748B/#F8FAFC [grid row=0 column=0 sticky=w pady=0 4]
      TEntry style=Fluent.TEntry [grid row=1 column=0 sticky=ew] on <Button-3> <Control-Key>
    Frame [grid row=0 column=4 sticky=ew padx=10 0]
      Label 'USER' #64748B/#F8FAFC [grid row=0 column=0 sticky=w pady=0 4]
      TEntry style=Fluent.TEntry [grid row=1 column=0 sticky=ew] on <Button-3> <Control-Key>
    Frame [grid row=0 column=5 sticky=ew padx=10 0]
      Label 'PASSWORD' #64748B/#F8FAFC [grid row=0 column=0 sticky=w pady=0 4]
      TEntry style=Password.Fluent.TEntry [grid row=1 column=0 sticky=ew] on <Button-3> <Control-Key>
        Label '\ue890' #64748B/#FFFFFF [place relx=1 rely=0.5 x=-6 y=0 anchor=e] on <Button-1> <Enter> <Leave>
  Frame [pack side=bottom fill=x]
Panedwindow [grid row=2 column=0 sticky=nesw]
  Frame [panedwindow]
    Frame [pack fill=x padx=8]
      Frame [pack side=left]
        Label '🕘  Saved Jobs' #2563EB/#FFFFFF [pack padx=10 pady=10 7]
        Frame [pack fill=x]
      Label '▤  Script Groups' #64748B/#FFFFFF [pack side=left padx=10 pady=10 9] on <Button-1> <Enter> <Leave>
    Frame [pack fill=x]
    Frame [pack fill=both expand=1]
      Frame [pack fill=x padx=12 pady=12 8]
        TButton '▶  Run all' style=success.sm.ffffff.R.TButton [pack side=left padx=0 6]
        TButton '⇩  Export' style=secondary.sm.ffffff.R.TButton [pack side=left]
      Frame [pack fill=x padx=12 pady=0 6]
        Checkbutton '  Select all' #0F172A/#FFFFFF [pack side=left]
        Label #2563EB/#FFFFFF [pack side=left padx=6]
        TButton '🗑  Delete' style=ghost_danger.sm.ffffff.R.TButton [-]
      Frame [pack fill=both expand=1 padx=8 4]
        Canvas [pack side=left fill=both expand=1] on <Configure> <Enter> <Leave>
          Frame [canvas] on <Configure>
            TFrame style=RcFFFFFF.E2E8F0.8.ffffff.TFrame [pack fill=x padx=0 4 pady=8 6]
              Frame [pack fill=both expand=1 padx=2 pady=2]
                Checkbutton SystemWindowText/#FFFFFF [pack side=left anchor=n padx=8 2 pady=8 0]
                Frame [pack side=right anchor=n padx=4 8 pady=8 0]
                  TButton '▶' style=soft.icon.ffffff.R.TButton [pack side=left padx=3 0]
                  TButton '✎' style=secondary.icon.ffffff.R.TButton [pack side=left padx=3 0]
                  TButton '🗑' style=danger.icon.ffffff.R.TButton [pack side=left padx=3 0]
                Frame [pack side=left fill=x expand=1 pady=6 7] on <Configure>
                  Frame [pack fill=x]
                    Label '01' #94A3B8/#FFFFFF [pack side=left padx=0 6]
                    Label 'job one' #0F172A/#FFFFFF [pack side=left fill=x expand=1] on <Button> <Destroy> <Enter> <Leave>
                  Label 'SELECT 1' #64748B/#FFFFFF [pack fill=x] on <Button> <Destroy> <Enter> <Leave>
        TScrollbar [pack side=right fill=y]
    Frame [pack side=bottom fill=x]
      Frame [pack fill=x]
      Frame [pack fill=x padx=8 pady=6]
        Label 'Preset' #64748B/#F8FAFC [pack side=left padx=4 6]
        TButton '💾  Save' style=ghost.sm.f8fafc.R.TButton [pack side=left]
        TButton '📂  Load' style=ghost.sm.f8fafc.R.TButton [pack side=left]
      Frame [pack fill=x padx=8 pady=0 6]
        TButton '⇧  Import Groups' style=ghost.sm.f8fafc.R.TButton [pack side=left]
        TButton '⇩  Export Groups' style=ghost.sm.f8fafc.R.TButton [pack side=left]
  Frame [panedwindow]
    Panedwindow [pack fill=both expand=1 padx=16 pady=14]
      TFrame style=RcFFFFFF.E2E8F0.10.f1f5f9.TFrame [panedwindow]
        Frame [pack fill=both expand=1 padx=3 pady=3]
          Frame [grid row=0 column=0 sticky=ew]
            Frame [pack side=left padx=12 pady=9]
              TButton '▶  Run' state=disabled style=primary.md.ffffff.R.TButton [pack side=left padx=0 10]
              Frame [pack side=left padx=0 10]
              TButton '📗  Load Excel' style=secondary.sm.ffffff.R.TButton [pack side=left padx=0 6]
              TButton '↩  Reset template' style=secondary.sm.ffffff.R.TButton [pack side=left padx=0 6]
              TButton '💾  Save as Job' style=secondary.sm.ffffff.R.TButton [pack side=left padx=0 6]
              TButton '▦  Tables' state=disabled style=secondary.sm.ffffff.R.TButton [pack side=left padx=0 6]
            Label 'Ctrl + Enter  เพื่อรัน' #94A3B8/#FFFFFF [pack side=right padx=14]
          Frame [grid row=1 column=0 sticky=ew]
          Frame [-]
            Label #0F172A/#EFF6FF [pack side=left pady=5]
            Label '📗' #2563EB/#EFF6FF [pack side=left padx=12 6 pady=5]
            TButton '✎  เปลี่ยนค่า' style=ghost.sm.eff6ff.R.TButton [pack side=right padx=8]
            Frame [place relx=0 rely=1 x=0 y=0 relwidth=1 anchor=sw]
          Frame [grid row=3 column=0 sticky=nesw]
            Canvas [grid row=0 column=0 sticky=ns]
            Frame [grid row=0 column=1 sticky=nesw]
              Scrollbar [pack side=right fill=y]
              Text [pack side=left fill=both expand=1] on <<Modified>> <Button-3> <Control-Key-Return> <Control-Key>
      TFrame style=RcFFFFFF.E2E8F0.10.f1f5f9.TFrame [panedwindow]
        Frame [pack fill=both expand=1 padx=3 pady=3]
          Frame [-]
            Frame [pack side=left fill=x expand=1 padx=14 10 pady=8]
              Label #0F172A/#FEF3C7 [pack fill=x]
              TProgressbar style=Running.Horizontal.TProgressbar [pack fill=x pady=4 0]
            TButton '⏹  Stop' state=disabled style=danger.sm.fef3c7.R.TButton [pack side=right padx=12]
          TNotebook style=Fluent.TNotebook [pack fill=both expand=1] on <<NotebookTabChanged>>
            Frame [notebook]
            Frame [notebook]
              Frame [grid row=0 column=0 sticky=ew padx=16 pady=10 0]
                Label 'Saved to logs\\run_DATE.log' #64748B/#FFFFFF [pack side=left]
                TButton '📂 Open Log Folder' style=secondary.sm.ffffff.R.TButton [pack side=right]
              Frame [grid row=1 column=0 sticky=nesw padx=16 pady=8 14]
                Scrollbar [pack side=right fill=y]
                Text [pack side=left fill=both expand=1] on <Button-3> <Control-Key> <Enter> <Leave>
            Frame [notebook]
          Checkbutton '  Open result windows' SystemWindowText/#FFFFFF [place relx=1 rely=0 x=-14 y=6 anchor=ne]
Menu [wm]
Frame [grid row=3 column=0 sticky=ew]
  Frame [pack fill=x]
  Frame [pack fill=x padx=16 pady=3]
    Frame [pack side=left padx=0 16]
      Label '●' #16A34A/#FFFFFF [pack side=left padx=0 4]
      Label 'Ready' #64748B/#FFFFFF [pack side=left]
    Frame [pack side=left padx=0 16]
      Label '●' #94A3B8/#FFFFFF [pack side=left padx=0 4]
      Label 'Not connected' #64748B/#FFFFFF [pack side=left]
    Frame [pack side=left padx=0 16]
      Label '●' #94A3B8/#FFFFFF [pack side=left padx=0 4]
      Label 'No Excel' #64748B/#FFFFFF [pack side=left]
    Label 'Ln 3, Col 11' #94A3B8/#FFFFFF [pack side=right]
    Label 'Log: logs/run_DATE.log' #94A3B8/#FFFFFF [pack side=right padx=0 16]
Menu [wm]
Menu [wm]
"""

ATTRIBUTES = {
    "_active_db_connections": "dict",
    "_active_db_lock": "lock",
    "_active_profile": "str",
    "_batch_popups": "list",
    "_checked_job_ids": "set",
    "_connected_password": "NoneType",
    "_dbg_details_btn": "TButton '🔍 Full Error Details'",
    "_dialog_theme": "DialogTheme",
    "_excel_parameter_values": "dict",
    "_excel_parameterized_sql": "NoneType",
    "_excel_selected_values": "list",
    "_job_run_buttons": "list",
    "_log_buffer": "str",
    "_log_dir": "str",
    "_log_file_label": "Label 'Saved to logs\\\\run_DATE.log'",
    "_log_lock": "lock",
    "_main_mousewheel": "function",
    "_main_root": "Tk",
    "_pg_queries": "dict",
    "_profile_action_buttons": "list",
    "_profile_load_ok": "bool",
    "_profile_menu": "Menu",
    "_reset_after_id": "NoneType",
    "_results_grid_state": "dict",
    "_results_text_raw_insert": "method",
    "_rg_export_csv_btn": "TButton '📄 Export CSV'",
    "_rg_export_xlsx_btn": "TButton '📗 Export Excel'",
    "_rg_info": "Label 'No results yet — run a query (Ctrl+Enter)'",
    "_rg_next_btn": "TButton 'Next ▶'",
    "_rg_page_label": "Label 'Page 1 / 1'",
    "_rg_prev_btn": "TButton '◀ Prev'",
    "_rg_set_box": "Frame",
    "_rg_set_btn": "Button",
    "_rg_set_menu": "Menu",
    "_rg_set_var": "IntVar",
    "_rg_tree": "Treeview",
    "_run_lock_extra": "list",
    "_run_target": "NoneType",
    "_startup_log_buffer": "list",
    "_stop_buttons": "list",
    "_stop_event": "Event",
    "_stop_lines": "list",
    "_ui_progress": "dict",
    "_update_jobs_scroll_state": "function",
    "auto_sync_enabled": "BooleanVar",
    "canvas": "Tk",
    "config_file": "str",
    "connect_btn": "TButton '🔌  Connect'",
    "creds_expanded": "bool",
    "creds_toggle_btn": "TButton '✎  Details ▾'",
    "current_widget": "NoneType",
    "db_host": "TEntry",
    "db_name": "TEntry",
    "db_password": "TEntry",
    "db_port": "TEntry",
    "db_type": "TCombobox",
    "db_user": "TEntry",
    "debug_mode": "BooleanVar",
    "delete_btn": "TButton '⋯'",
    "delete_selected_btn": "TButton '🗑  Delete'",
    "engine": "NoneType",
    "execute_btn": "TButton '▶  Run'",
    "export_excel_btn": "TButton '⇩  Export'",
    "inspect_btn": "TButton '▦  Tables'",
    "job_results": "dict",
    "jobs_canvas": "Canvas",
    "jobs_container": "Frame",
    "jobs_file": "str",
    "jobs_list_frame": "Frame",
    "jobs_scrollbar": "TScrollbar",
    "last_error_details": "NoneType",
    "last_table_data_mtime": "NoneType",
    "load_excel_btn": "TButton '📗  Load Excel'",
    "loaded_excel_data": "NoneType",
    "loaded_table_data": "NoneType",
    "open_result_popups": "BooleanVar",
    "password_visible": "bool",
    "profile_combo": "TCombobox",
    "query_templates": "dict",
    "reset_sql_template_btn": "TButton '↩  Reset template'",
    "results_notebook": "TNotebook",
    "results_text": "Text",
    "root": "Tk",
    "run_all_btn": "TButton '▶  Run all'",
    "run_selected_job": "function",
    "save_job_btn": "TButton '💾  Save as Job'",
    "saved_jobs": "list",
    "saved_profiles": "dict",
    "saved_table_mappings": "dict",
    "select_all_jobs_var": "BooleanVar",
    "selected_jobs_label": "Label",
    "sql_context": "Text",
    "sql_template": "NoneType",
    "status_label": "Label '❌ Not Connected'",
    "stop_btn": "TButton '⏹  Stop'",
    "style": "Style",
    "sync_interval_seconds": "int",
    "sync_timer_id": "NoneType",
    "table_data_file": "str",
    "toggle_password_btn": "Label '\\ue890'",
    "update_job_status": "function",
}

STYLES = {
    "Accent.TButton": {
        "configure": {
            "background": "#2563EB",
            "bordercolor": "#2563EB",
            "darkcolor": "#2563EB",
            "focuscolor": "#2563EB",
            "font": "{Segoe UI Semibold} 10",
            "foreground": "#FFFFFF",
            "lightcolor": "#2563EB",
            "padding": "12 4",
        },
        "map": {
            "background": "disabled #BFDBFE active #1D4ED8",
            "bordercolor": "active #1D4ED8",
            "darkcolor": "active #1D4ED8",
            "foreground": "disabled #EFF6FF",
            "lightcolor": "active #1D4ED8",
        },
    },
    "App.TFrame": {"configure": {"background": "#F8FAFC"}, "map": {}},
    "Fluent.TCombobox": {
        "configure": {
            "arrowcolor": "#64748B",
            "background": "#FFFFFF",
            "bordercolor": "#CBD5E1",
            "darkcolor": "#CBD5E1",
            "fieldbackground": "#FFFFFF",
            "foreground": "#0F172A",
            "lightcolor": "#CBD5E1",
            "padding": "8 5 4 5",
            "selectbackground": "#FFFFFF",
            "selectforeground": "#0F172A",
        },
        "map": {
            "bordercolor": "focus #2563EB",
            "darkcolor": "focus #2563EB",
            "fieldbackground": "readonly #FFFFFF",
            "lightcolor": "focus #2563EB",
            "selectbackground": "readonly #FFFFFF",
            "selectforeground": "readonly #0F172A",
        },
    },
    "Fluent.TEntry": {
        "configure": {
            "bordercolor": "#CBD5E1",
            "darkcolor": "#CBD5E1",
            "fieldbackground": "#FFFFFF",
            "foreground": "#0F172A",
            "lightcolor": "#CBD5E1",
            "padding": "8 5",
            "selectbackground": "#BFDBFE",
            "selectforeground": "#0F172A",
        },
        "map": {
            "bordercolor": "focus #2563EB",
            "darkcolor": "focus #2563EB",
            "lightcolor": "focus #2563EB",
        },
    },
    "Fluent.TNotebook": {
        "configure": {"background": "#FFFFFF", "borderwidth": "0", "tabmargins": "16 8 16 0"},
        "map": {},
    },
    "Fluent.TNotebook.Tab": {
        "configure": {
            "background": "#FFFFFF",
            "bordercolor": "#E2E8F0",
            "font": "{Segoe UI} 10",
            "foreground": "#64748B",
            "lightcolor": "#F8FAFC",
            "padding": "14 8",
        },
        "map": {
            "background": "selected #FFFFFF",
            "expand": "selected 0 0 0 0",
            "foreground": "selected #2563EB active #0F172A",
            "lightcolor": "selected #FFFFFF",
        },
    },
    "Fluent.Treeview": {
        "configure": {
            "background": "#FFFFFF",
            "bordercolor": "#E2E8F0",
            "borderwidth": "0",
            "fieldbackground": "#FFFFFF",
            "font": "{Segoe UI} 9",
            "foreground": "#0F172A",
            "rowheight": "24",
        },
        "map": {"background": "selected #DBEAFE", "foreground": "selected #0F172A"},
    },
    "Fluent.Treeview.Heading": {
        "configure": {
            "background": "#F8FAFC",
            "bordercolor": "#E2E8F0",
            "font": "{Segoe UI Semibold} 9",
            "foreground": "#64748B",
            "padding": "6 4",
            "relief": "flat",
        },
        "map": {"background": "active #F1F5F9"},
    },
    "Horizontal.TProgressbar": {
        "configure": {
            "background": "#2563EB",
            "bordercolor": "#F1F5F9",
            "darkcolor": "#2563EB",
            "lightcolor": "#2563EB",
            "troughcolor": "#F1F5F9",
        },
        "map": {},
    },
    "Password.Fluent.TEntry": {"configure": {"padding": "8 5 34 5"}, "map": {}},
    "Running.Horizontal.TProgressbar": {
        "configure": {
            "background": "#D97706",
            "bordercolor": "#FEF3C7",
            "darkcolor": "#D97706",
            "lightcolor": "#D97706",
            "troughcolor": "#FFFFFF",
        },
        "map": {},
    },
    "TButton": {
        "configure": {
            "anchor": "center",
            "background": "#F1F5F9",
            "bordercolor": "#F1F5F9",
            "darkcolor": "#F1F5F9",
            "focuscolor": "#F1F5F9",
            "font": "{Segoe UI} 10",
            "foreground": "#0F172A",
            "lightcolor": "#F1F5F9",
            "padding": "10 4",
            "relief": "flat",
            "width": "-11",
        },
        "map": {
            "background": "disabled #F8FAFC active #E2E8F0",
            "bordercolor": "active #E2E8F0",
            "darkcolor": "active #E2E8F0",
            "foreground": "disabled #94A3B8",
            "lightcolor": "active #E2E8F0",
        },
    },
    "TCheckbutton": {
        "configure": {
            "background": "#FFFFFF",
            "font": "{Segoe UI} 10",
            "foreground": "#0F172A",
            "indicatorbackground": "#ffffff",
            "indicatormargin": "1 1 4 1",
            "padding": "2",
        },
        "map": {
            "background": "active #FFFFFF",
            "indicatorbackground": "pressed #dcdad5 !disabled alternate #5895bc "
            "disabled alternate #a0a0a0 disabled #dcdad5",
        },
    },
    "TCombobox": {
        "configure": {
            "arrowcolor": "#64748B",
            "background": "#FFFFFF",
            "bordercolor": "#CBD5E1",
            "darkcolor": "#CBD5E1",
            "fieldbackground": "#FFFFFF",
            "foreground": "#0F172A",
            "insertwidth": "1",
            "lightcolor": "#CBD5E1",
            "padding": "8 5 4 5",
            "selectbackground": "#BFDBFE",
            "selectforeground": "#0F172A",
        },
        "map": {
            "arrowcolor": "disabled #999999",
            "background": "active #eeebe7 pressed #eeebe7",
            "bordercolor": "focus #2563EB",
            "fieldbackground": "readonly #FFFFFF",
            "foreground": "readonly focus #ffffff",
            "selectbackground": "readonly #FFFFFF",
            "selectforeground": "readonly #0F172A",
        },
    },
    "TEntry": {
        "configure": {
            "bordercolor": "#CBD5E1",
            "darkcolor": "#CBD5E1",
            "fieldbackground": "#FFFFFF",
            "foreground": "#0F172A",
            "insertwidth": "1",
            "lightcolor": "#CBD5E1",
            "padding": "6 4",
            "selectbackground": "#BFDBFE",
            "selectforeground": "#0F172A",
        },
        "map": {
            "background": "readonly #dcdad5",
            "bordercolor": "focus #2563EB",
            "lightcolor": "focus #2563EB",
        },
    },
    "TFrame": {"configure": {"background": "#FFFFFF"}, "map": {}},
    "TLabel": {
        "configure": {"background": "#FFFFFF", "font": "{Segoe UI} 10", "foreground": "#0F172A"},
        "map": {},
    },
    "TLabelframe": {
        "configure": {
            "background": "#FFFFFF",
            "bordercolor": "#E2E8F0",
            "borderwidth": "2",
            "darkcolor": "#FFFFFF",
            "labelmargins": "0 0 0 4",
            "labeloutside": "true",
            "lightcolor": "#FFFFFF",
            "relief": "solid",
        },
        "map": {},
    },
    "TLabelframe.Label": {
        "configure": {
            "background": "#FFFFFF",
            "font": "{Segoe UI Semibold} 10",
            "foreground": "#1E293B",
        },
        "map": {},
    },
    "TNotebook": {"configure": {"background": "#FFFFFF", "borderwidth": "0"}, "map": {}},
    "TNotebook.Tab": {
        "configure": {
            "background": "#F8FAFC",
            "font": "{Segoe UI} 10",
            "foreground": "#64748B",
            "padding": "12 5",
        },
        "map": {
            "background": "selected #FFFFFF",
            "foreground": "selected #2563EB",
            "lightcolor": "selected #eeebe7 #cfcdc8",
            "padding": "selected 6 4 6 2",
        },
    },
    "TRadiobutton": {
        "configure": {
            "background": "#FFFFFF",
            "font": "{Segoe UI} 10",
            "foreground": "#0F172A",
            "indicatorbackground": "#ffffff",
            "indicatormargin": "1 1 4 1",
            "padding": "2",
        },
        "map": {
            "background": "active #FFFFFF",
            "indicatorbackground": "pressed #dcdad5 !disabled alternate #5895bc "
            "disabled alternate #a0a0a0 disabled #dcdad5",
        },
    },
    "TScrollbar": {
        "configure": {
            "arrowcolor": "#64748B",
            "background": "#F1F5F9",
            "bordercolor": "#FFFFFF",
            "darkcolor": "#F1F5F9",
            "lightcolor": "#F1F5F9",
            "troughcolor": "#FFFFFF",
        },
        "map": {"background": "active #CBD5E1"},
    },
    "Treeview": {
        "configure": {
            "background": "#FFFFFF",
            "bordercolor": "#E2E8F0",
            "borderwidth": "0",
            "fieldbackground": "#FFFFFF",
            "font": "{Segoe UI} 9",
            "foreground": "#0F172A",
            "rowheight": "24",
        },
        "map": {
            "background": "selected #DBEAFE",
            "bordercolor": "focus #4a6984",
            "foreground": "selected #0F172A",
        },
    },
    "Treeview.Heading": {
        "configure": {
            "background": "#F8FAFC",
            "bordercolor": "#E2E8F0",
            "font": "{Segoe UI Semibold} 9",
            "foreground": "#64748B",
            "padding": "6 4",
            "relief": "flat",
        },
        "map": {"background": "active #F1F5F9"},
    },
}


FILES = {"db_profiles.json": PROFILES, "saved_jobs.json": JOBS}


class WidgetsTests(unittest.TestCase):
    """AC-33"""

    maxDiff = None

    @classmethod
    def setUpClass(cls):
        cls.window = MainWindow(cls, FILES)
        cls.tree = main_window_tree(cls.window)

    def test_ac33_widget_tree(self):
        self.assertEqual(self.tree, TREE.strip("\n").split("\n"))

    def test_ac33_attributes(self):
        now = attributes(self.window.gui)
        self.assertEqual({name: now.get(name, "(missing)") for name in ATTRIBUTES}, ATTRIBUTES)

    def test_ac33_ttk_styles(self):
        now = styles(self.window.gui)
        for name, expected in STYLES.items():
            with self.subTest(style=name):
                self.assertEqual(now[name], expected)

    def test_ac33_window_and_tabs(self):
        gui, root = self.window.gui, self.window.root
        self.assertEqual(root.title(), "Database Connector")
        self.assertEqual(tuple(root.minsize()), (1100, 680))
        book = gui.results_notebook
        self.assertEqual(
            [book.tab(tab, "text") for tab in book.tabs()],
            ["📊 Results Grid", "📋 Execution Logs", "🐛 Error & Debug"],
        )
        self.assertEqual(book.tab(book.select(), "text"), "📋 Execution Logs")
        self.assertEqual(gui.db_password.cget("show"), "*")
        self.assertEqual(
            gui.db_type.cget("values"), ("PostgreSQL", "MySQL", "Microsoft SQL Server", "Oracle")
        )


COMMANDS = {
    "🔌  Connect": "connect_database",
    "Export": "export_profiles_dialog",
    "Import": "import_profiles_dialog",
    "Save": "save_profile_dialog",
    "＋ New": "new_profile_dialog",
    "▶  Run all": "run_selected_job",
    "⇩  Export": "export_jobs_to_excel",
    "🗑  Delete": "delete_selected_jobs",
    "  Select all": "toggle_select_all_jobs",
    "💾  Save": "save_preset_dialog",
    "📂  Load": "load_preset_dialog",
    "⇧  Import Groups": "sidebar_import_script_groups",
    "⇩  Export Groups": "sidebar_export_script_groups",
    "▶  Run": "execute_query",
    "📗  Load Excel": "load_excel_template_dialog",
    "↩  Reset template": "show_reset_parameter_dialog",
    "💾  Save as Job": "save_job_dialog",
    "▦  Tables": "list_tables",
    "✎  เปลี่ยนค่า": "load_excel_template_dialog",
    "⏹  Stop": "stop_running_queries",
    "📂 Open Log Folder": "open_log_folder",
}
MENU = {
    "Delete profile": "delete_profile",
    "Config file location": "show_config_file_location",
}
OTHER_HANDLERS = (
    "on_closing",
    "on_db_type_change",
    "on_profile_selected",
    "show_script_groups_dialog",
    "toggle_password_visibility",
)


class CommandTests(unittest.TestCase):
    """AC-33: the same button still starts the same thing."""

    @classmethod
    def setUpClass(cls):
        names = {*COMMANDS.values(), *MENU.values(), *OTHER_HANDLERS}
        recording = type("RecordingGUI", (GUI,), {"called": [], **handlers(names)})
        cls.window = MainWindow(cls, {}, recording)
        cls.gui, cls.root = cls.window.gui, cls.window.root

    def setUp(self):
        self.gui.called.clear()

    def find(self, text: str):
        (widget,) = [
            w
            for w in walk(self.root)
            if option(w, "text") == text and w.winfo_class() in ("TButton", "Checkbutton")
        ]
        return widget

    def test_ac33_buttons(self):
        for text, handler in COMMANDS.items():
            with self.subTest(button=text):
                self.gui.called.clear()
                button = self.find(text)
                button.config(state="normal")
                button.invoke()
                self.assertEqual(self.gui.called, [handler])

    def test_ac33_profile_menu(self):
        menu = self.gui._profile_menu
        entries = [
            menu.entrycget(i, "label") if menu.type(i) == "command" else menu.type(i)
            for i in range(menu.index("end") + 1)
        ]
        # entry 0 is locked by index while something runs
        self.assertEqual(entries, ["Delete profile", "separator", "Config file location"])
        for label, handler in MENU.items():
            with self.subTest(entry=label):
                self.gui.called.clear()
                menu.invoke(entries.index(label))
                self.assertEqual(self.gui.called, [handler])

    def test_ac33_bound_events(self):
        (groups,) = [w for w in walk(self.root) if option(w, "text") == "▤  Script Groups"]
        for widget, event, handler in (
            (groups, "<Button-1>", "show_script_groups_dialog"),
            (self.gui.toggle_password_btn, "<Button-1>", "toggle_password_visibility"),
            (self.gui.profile_combo, "<<ComboboxSelected>>", "on_profile_selected"),
            (self.gui.db_type, "<<ComboboxSelected>>", "on_db_type_change"),
        ):
            with self.subTest(handler=handler):
                self.gui.called.clear()
                widget.winfo_id()  # a hidden window gets events once it has an id
                widget.event_generate(event)
                self.assertEqual(self.gui.called, [handler])

    def test_ac33_window_close(self):
        self.root.tk.call(self.root.protocol("WM_DELETE_WINDOW"))
        self.assertEqual(self.gui.called, ["on_closing"])

    def test_ac33_details_drawer(self):
        button = self.gui.creds_toggle_btn
        for text, shown in (("✎  Details ▴", True), ("✎  Details ▾", False)):
            button.invoke()
            drawer = [w for w in self.root.grid_slaves(row=1, column=0)]
            self.assertEqual(bool(drawer), shown)
            self.assertEqual(self.gui.creds_expanded, shown)
            self.assertEqual(button.cget("text"), text)
            if shown:
                self.assertIn(self.gui.db_host, walk(drawer[0]))


class LiveUiTests(unittest.TestCase):
    """AC-33: the polls that __init__ starts keep the badge / bars up to date."""

    def setUp(self):
        self.window = MainWindow(self, FILES)
        self.gui, self.root = self.window.gui, self.window.root

    def texts(self) -> List[str]:
        return [option(w, "text") for w in walk(self.root)]

    def wait_for(self, check, seconds: float = 5.0) -> bool:
        until = time.monotonic() + seconds
        while not check() and time.monotonic() < until:
            self.root.update()
            time.sleep(0.01)
        return check()

    def test_ac33_connection_badge_and_status_bar(self):
        self.gui.status_label.config(text="✅ Connected (Oracle)")
        self.assertTrue(self.wait_for(lambda: "●  Connected · Oracle" in self.texts()))
        self.assertTrue(self.wait_for(lambda: "Connected (Oracle)" in self.texts()))
        self.gui.status_label.config(text="❌ Not Connected")
        self.assertTrue(self.wait_for(lambda: "●  Not Connected" in self.texts()))
        self.assertTrue(self.wait_for(lambda: "Not connected" in self.texts()))

    def test_ac33_target_summary_follows_the_fields(self):
        self.assertTrue(self.wait_for(lambda: "Oracle · u1@h1:1521" in self.texts()))
        self.gui.db_host.insert("end", "x")
        self.assertTrue(self.wait_for(lambda: "Oracle · u1@h1x:1521" in self.texts()))

    def test_ac33_excel_strip(self):
        strip = [w for w in walk(self.root) if option(w, "text") == "✎  เปลี่ยนค่า"][0].master
        self.assertEqual(strip.winfo_manager(), "")
        self.gui._excel_parameter_values = {"ACC": ("{ACC}", "'a', 'b'")}
        self.assertTrue(self.wait_for(strip.winfo_manager))
        self.assertIn("Excel parameter:  {ACC} ← 2 ค่า", self.texts())
        self.assertIn("Excel: 1 parameter", self.texts())

    def test_ac33_running_banner_and_stop_button(self):
        banner = self.gui.stop_btn.master
        self.assertEqual(banner.winfo_manager(), "")
        with mock.patch.object(GUI, "_is_busy", return_value=True):
            self.assertTrue(self.wait_for(banner.winfo_manager))
            self.assertTrue(self.wait_for(lambda: str(self.gui.stop_btn["state"]) == "normal"))
            self.assertIn("Running…", self.texts())
            shown = banner.master.pack_slaves()  # the banner is above the tabs
            self.assertLess(shown.index(banner), shown.index(self.gui.results_notebook))
        self.assertTrue(self.wait_for(lambda: str(self.gui.stop_btn["state"]) == "disabled"))
        self.assertTrue(self.wait_for(lambda: "Ready" in self.texts()))

    def test_ac33_start_text_is_not_an_undo_step(self):
        self.window.run_for(0.4)
        before = self.gui.sql_context.get("1.0", "end-1c")
        with self.assertRaises(tk.TclError):  # nothing to undo
            self.gui.sql_context.edit_undo()
        self.assertEqual(self.gui.sql_context.get("1.0", "end-1c"), before)

    def test_ac33_result_windows_choice_is_saved(self):
        self.assertTrue(self.gui.open_result_popups.get())
        self.gui.open_result_popups.set(False)
        self.assertIs(self.gui._load_app_settings()["open_result_popups"], False)


STARTUP_STEPS = (
    "load_profiles",
    "load_jobs",
    "load_table_mappings",
    "update_profile_list",
    "update_jobs_list",
    "_init_run_log",
    "_flush_startup_logs",
    "auto_load_last_profile",
    "setup_context_menus",
    "start_handoff_listener",
    "connect_database",
)
# earlier step -> later step that needs its result
NEEDS = (
    ("load_profiles", "load_jobs"),
    ("load_profiles", "update_profile_list"),
    ("load_jobs", "update_jobs_list"),
    ("update_profile_list", "update_jobs_list"),  # jobs of the shown profile
    ("load_profiles", "_flush_startup_logs"),
    ("load_jobs", "_flush_startup_logs"),
    ("load_table_mappings", "_flush_startup_logs"),
    ("_init_run_log", "_flush_startup_logs"),
    ("_flush_startup_logs", "auto_load_last_profile"),
    ("update_jobs_list", "auto_load_last_profile"),
)


class StartupTests(unittest.TestCase):
    """AC-34"""

    def start(self, files: dict) -> GUI:
        self.window = MainWindow(self, files)
        return self.window.gui

    def shown(self, gui: GUI) -> dict:
        fields = {
            name: getattr(gui, name).get()
            for name in ("profile_combo", "db_type", "db_user", "db_host", "db_port", "db_name")
        }
        fields["sql"] = gui.sql_context.get("1.0", "end-1c")
        fields["active"] = gui._active_profile
        fields["jobs"] = [
            option(w, "text")
            for w in walk(gui.jobs_container)
            if option(w, "text").startswith("job ")
        ]
        return fields

    P1 = {
        "profile_combo": "P1",
        "db_type": "Oracle",
        "db_user": "u1",
        "db_host": "h1",
        "db_port": "1521",  # "1521:1521" is cleaned
        "db_name": "n1",
        "sql": "SELECT 1 FROM p1",
        "active": "P1",
        "jobs": ["job one"],
    }
    P2 = {
        "profile_combo": "P2",
        "db_type": "MySQL",
        "db_user": "u2",
        "db_host": "h2",
        "db_port": "3306",
        "db_name": "n2",
        "sql": "SELECT 2 FROM p2",
        "active": "P2",
        "jobs": ["job two", "job three"],
    }
    NO_PROFILE = {
        "profile_combo": "",
        "db_type": "PostgreSQL",
        "db_user": "test",
        "db_host": "test.com",
        "db_port": "5432",
        "db_name": "test",
        "sql": GUI.DEFAULT_SQL_QUERY,
        "active": None,
    }

    def test_ac34_order_of_the_steps(self):
        calls = []

        def step(name):
            original = getattr(GUI, name)

            def run(self, *args, **kwargs):
                calls.append(name)
                return original(self, *args, **kwargs)

            return run

        recording = type("RecordingGUI", (GUI,), {name: step(name) for name in STARTUP_STEPS})
        MainWindow(self, FILES, recording)
        for before, after in NEEDS:
            with self.subTest(first=before, then=after):
                self.assertLess(calls.index(before), calls.index(after))
        for name in ("load_profiles", "load_jobs", "load_table_mappings", "_init_run_log"):
            self.assertEqual(calls.count(name), 1, name)
        # the window alone neither listens nor connects: main() starts the listener after it
        self.assertNotIn("start_handoff_listener", calls)
        self.assertNotIn("connect_database", calls)

    def test_ac34_last_used_profile(self):
        gui = self.start({**FILES, "db_profiles.json": {**PROFILES, "last_used_profile": "P2"}})
        self.assertEqual(self.shown(gui), self.P2)
        self.assertEqual(
            self.window.log(), "📂 Loaded profile: P2\n\n✅ Auto-loaded last profile: P2\n\n"
        )
        self.assertIsNone(gui.engine)
        self.assertEqual(gui.status_label.cget("text"), "❌ Not Connected")

    def test_ac34_first_profile_when_there_is_no_last_one(self):
        for last in ({}, {"last_used_profile": "gone"}):
            with self.subTest(last=last):
                gui = self.start({**FILES, "db_profiles.json": {**PROFILES, **last}})
                self.assertEqual(self.shown(gui), self.P1)
                self.assertEqual(self.window.log(), "📂 Loaded profile: P1\n\n")

    def test_ac34_no_files(self):
        gui = self.start({})
        self.assertEqual(self.shown(gui), {**self.NO_PROFILE, "jobs": []})
        self.assertEqual(self.window.log(), "")
        app.messagebox.showerror.assert_not_called()
        self.assertEqual(sorted(os.listdir(self.window.folder)), ["logs"])

    def test_ac34_unreadable_files_are_reported_in_the_log_pane(self):
        """Read before the log pane exists: the lines must still arrive in it."""
        gui = self.start(
            {
                "db_profiles.json": "{broken",
                "saved_jobs.json": "{broken",
                "table_mappings.json": "{broken",
            }
        )
        log = self.window.log()
        places = [
            log.find(text)
            for text in ("Error loading profiles", "Error loading jobs", "table_mappings.json")
        ]
        self.assertNotIn(-1, places, log)
        self.assertEqual(places, sorted(places), log)
        shown = self.shown(gui)
        shown.pop("jobs")
        self.assertEqual(shown, self.NO_PROFILE)
        self.assertEqual((gui.saved_profiles, gui.saved_jobs), ({}, []))
        with open(os.path.join(self.window.folder, "db_profiles.json"), encoding="utf-8") as file:
            self.assertEqual(file.read(), "{broken")


if __name__ == "__main__":
    unittest.main()
