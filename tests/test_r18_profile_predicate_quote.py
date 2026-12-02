"""Round 18: shared "belongs to Profile" predicate and explicit per-DB quote
branches.

- `_belongs_to_profile` definition and truth table (AC-1, AC-2).
- `delete_profile` counts Jobs / Script Groups through the predicate
  (AC-3, AC-6, AC-9).
- `_delete_profile_jobs_and_groups` removes exactly what the predicate selects,
  with rollback / `_checked_job_ids` / notes unchanged (AC-4, AC-5, AC-7,
  AC-8, AC-9).
- `_quote_identifier_if_needed` branches (AC-15, AC-16).
- `_tables_select_sql` branches (AC-11 to AC-14, AC-16).

Behaviour-only checks: no Tk window, no database, no file I/O, no
inspect.getsource. AC-10 and the comment part of AC-16 are verified by code
review; AC-17 (tests/test_r15_tables_select_sql.py unchanged) and AC-18 are
covered by running the full suite.
"""

import copy
import inspect
import os
import re
import sys
import threading
import typing
import unittest
from typing import Any, List, Tuple
from unittest import mock

from sqlalchemy.dialects.oracle.base import OracleDialect as _OraDialect
from sqlalchemy.dialects.postgresql.base import PGDialect as _PGDialect

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import database_connect_gui as app  # noqa: E402


def _old_condition(item: Any, profile_name: str) -> bool:
    """The inline condition used before Round 18 (reference behaviour)."""
    return isinstance(item, dict) and item.get("profile") == profile_name


# ---------------------------------------------------------------------------
# T1: _belongs_to_profile (AC-1, AC-2)
# ---------------------------------------------------------------------------

# (item, profile_name, expected) - the AC-2 table.
AC2_TABLE: List[Tuple[Any, str, bool]] = [
    ({"profile": "P1"}, "P1", True),
    ({"profile": "P2"}, "P1", False),
    ({}, "P1", False),
    ({"profile": None}, "P1", False),
    ({"profile": " P1"}, "P1", False),
    ({"profile": "p1"}, "P1", False),
    ("P1", "P1", False),
    (None, "P1", False),
    (["profile", "P1"], "P1", False),
]


class TestBelongsToProfileDefinition(unittest.TestCase):
    """AC-1: a single module-level predicate callable without building a GUI."""

    def test_exists_at_module_level(self) -> None:
        func = app._belongs_to_profile
        self.assertTrue(inspect.isfunction(func))
        self.assertEqual(func.__module__, app.__name__)
        self.assertEqual(func.__qualname__, "_belongs_to_profile")
        self.assertNotIn("_belongs_to_profile", vars(app.DatabaseConnectorGUI))

    def test_callable_without_gui(self) -> None:
        # No Tk root / GUI instance is created anywhere in this test.
        self.assertIs(app._belongs_to_profile({"profile": "X"}, "X"), True)

    def test_signature_and_type_hints(self) -> None:
        sig = inspect.signature(app._belongs_to_profile)
        self.assertEqual(list(sig.parameters), ["item", "profile_name"])
        hints = typing.get_type_hints(app._belongs_to_profile)
        self.assertIs(hints.get("item"), Any)
        self.assertIs(hints.get("profile_name"), str)
        self.assertIs(hints.get("return"), bool)


class TestBelongsToProfileTruthTable(unittest.TestCase):
    """AC-2: results match the table and the old inline condition exactly."""

    def test_ac2_table(self) -> None:
        for item, profile_name, expected in AC2_TABLE:
            with self.subTest(item=item, profile_name=profile_name):
                result = app._belongs_to_profile(item, profile_name)
                self.assertIs(result, expected)

    def test_equal_to_old_condition(self) -> None:
        for item, profile_name, _ in AC2_TABLE:
            with self.subTest(item=item):
                self.assertEqual(
                    app._belongs_to_profile(item, profile_name),
                    _old_condition(item, profile_name),
                )


# ---------------------------------------------------------------------------
# T2: delete_profile counts Jobs and Script Groups through the predicate
# (AC-1, AC-3, AC-6, AC-9). `_delete_profile_jobs_and_groups` (T3) is always
# replaced by a Mock here so this section never exercises the deletion step.
# ---------------------------------------------------------------------------


class _T2Combo:
    def __init__(self, value: str = "") -> None:
        self.value = value

    def get(self, *_args: Any) -> str:
        return self.value


class _T2Text:
    def __init__(self) -> None:
        self.inserted: List[str] = []

    def insert(self, _index: Any, value: str) -> None:
        self.inserted.append(value)

    def see(self, *_args: Any) -> None:
        return None


T2_JOBS: List[Any] = [
    {"name": "j1", "profile": "P"},
    {"name": "j2", "profile": "Q"},
    {"name": "j3"},                       # no profile key
    "P",                                  # str, not a dict
    None,                                 # not a dict
    ["profile", "P"],                     # list, not a dict
    {"name": "j4", "profile": "P"},
    {"name": "j5", "profile": " P"},      # leading space
    {"name": "j6", "profile": "p"},       # different case
    {"name": "j7", "profile": None},
]
T2_GROUPS: List[Any] = [
    {"name": "g1", "profile": "P", "scripts": []},
    "P",
    {"name": "g2", "profile": "Q", "scripts": []},
    {"name": "g3", "scripts": []},
    42,
    {"name": "g4", "profile": "P", "scripts": []},
    {"name": "g5", "profile": "P", "scripts": []},
    ("profile", "P"),
]


def _t2_stub(
    profile: str = "P",
    jobs: Any = None,
    groups: Any = None,
) -> Any:
    """GUI stub without Tk; no file / DB access is possible."""
    stub = app.DatabaseConnectorGUI.__new__(app.DatabaseConnectorGUI)
    stub._active_db_lock = threading.Lock()
    stub._active_db_connections = {}
    stub._running_job_ids = set()
    stub._block_if_busy = mock.Mock(return_value=False)
    stub.profile_combo = _T2Combo(profile)
    stub.saved_profiles = {
        "P": {"db_type": "Oracle", "db_host": "p-host"},
        "Q": {"db_type": "Oracle", "db_host": "q-host"},
        "EMPTY": {"db_type": "Oracle", "db_host": "e-host"},
    }
    stub.saved_jobs = copy.deepcopy(T2_JOBS if jobs is None else jobs)
    stub.script_groups = copy.deepcopy(T2_GROUPS if groups is None else groups)
    stub.results_text = _T2Text()
    stub.update_profile_list = mock.Mock()
    stub._refresh_script_groups_window = mock.Mock()
    stub.load_script_groups = mock.Mock(
        side_effect=AssertionError("must not read script_groups.json"))
    stub._script_groups_path = mock.Mock(
        side_effect=AssertionError("must not touch script_groups.json"))
    stub.save_profiles = mock.Mock(return_value=True)
    stub.save_jobs = mock.Mock(
        side_effect=AssertionError("T2 tests must not save jobs"))
    stub.save_script_groups = mock.Mock(
        side_effect=AssertionError("T2 tests must not save groups"))
    # T3 territory: never run the real deletion step from T2 tests.
    stub._delete_profile_jobs_and_groups = mock.Mock(return_value=[])
    return stub


def _named(names: Any) -> Any:
    """Predicate stand-in: True only for dicts whose "name" is in `names`."""
    def predicate(item: Any, _profile_name: str) -> bool:
        return isinstance(item, dict) and item.get("name") in names
    return predicate


def _patch_predicate(predicate: Any = None) -> Any:
    """Patch `_belongs_to_profile`: wrap the real one, or use `predicate`."""
    kwargs = (
        {"side_effect": predicate} if predicate is not None
        else {"wraps": app._belongs_to_profile}
    )
    return mock.patch("database_connect_gui._belongs_to_profile", **kwargs)


class TestDeleteProfileCountsWithPredicate(unittest.TestCase):
    """AC-1 / AC-3 / AC-6 / AC-9: counting in delete_profile goes through the
    shared predicate for both Jobs and Script Groups."""

    def _run(self, stub: Any, answer: Any = None, predicate: Any = None):
        with _patch_predicate(predicate) as spy, \
                mock.patch.object(app, "messagebox") as mb:
            mb.askyesnocancel.return_value = answer
            mb.askyesno.return_value = answer
            stub.delete_profile()
        return spy, mb

    def test_predicate_called_for_every_job_and_group(self) -> None:
        stub = _t2_stub()
        jobs_before = list(stub.saved_jobs)
        groups_before = list(stub.script_groups)
        spy, _ = self._run(stub)

        calls = spy.call_args_list
        self.assertEqual(len(calls), len(jobs_before) + len(groups_before))
        job_calls = calls[:len(jobs_before)]
        group_calls = calls[len(jobs_before):]
        for call, job in zip(job_calls, jobs_before):
            with self.subTest(job=job):
                self.assertEqual(call.args, (job, "P"))
                self.assertIs(call.args[0], job)
        for call, group in zip(group_calls, groups_before):
            with self.subTest(group=group):
                self.assertEqual(call.args, (group, "P"))
                self.assertIs(call.args[0], group)

    def test_dialog_counts_equal_predicate_true_counts(self) -> None:
        stub = _t2_stub()
        spy, mb = self._run(stub)

        mb.askyesno.assert_not_called()
        mb.askyesnocancel.assert_called_once()
        message = mb.askyesnocancel.call_args[0][1]
        # Count how many times the (wrapped, real) predicate returned True.
        job_true = sum(
            1 for c in spy.call_args_list[:len(T2_JOBS)]
            if app._belongs_to_profile(*c.args)
        )
        group_true = sum(
            1 for c in spy.call_args_list[len(T2_JOBS):]
            if app._belongs_to_profile(*c.args)
        )
        self.assertEqual(job_true, 2)
        self.assertEqual(group_true, 3)
        self.assertIn(
            f"Profile นี้มี {job_true} Job และ {group_true} Script Group",
            message,
        )

    def test_counts_follow_patched_predicate_not_inline_condition(self) -> None:
        # Predicate that disagrees with the old condition: it selects j3
        # (no profile key) and g2 (profile Q) only. If delete_profile still had
        # its own inline condition the counts would be 2 / 3, not 1 / 1.
        stub = _t2_stub()
        spy, mb = self._run(stub, predicate=_named({"j3", "g2"}))
        self.assertEqual(spy.call_count, len(T2_JOBS) + len(T2_GROUPS))
        message = mb.askyesnocancel.call_args[0][1]
        self.assertIn("Profile นี้มี 1 Job และ 1 Script Group", message)

    def test_non_dict_items_are_not_counted(self) -> None:
        jobs = ["P", None, ["profile", "P"], 7, ("profile", "P"),
                {"name": "only", "profile": "P"}]
        groups = ["P", None, {"profile": "P"}, 3.5, {"profile": "P"}]
        stub = _t2_stub(jobs=jobs, groups=groups)
        _, mb = self._run(stub)
        message = mb.askyesnocancel.call_args[0][1]
        self.assertIn("Profile นี้มี 1 Job และ 2 Script Group", message)

    # --- AC-9: dialog flow unchanged ----------------------------------------

    def test_profile_without_owned_items_uses_askyesno(self) -> None:
        stub = _t2_stub(profile="EMPTY")
        spy, mb = self._run(stub, answer=False)
        self.assertEqual(spy.call_count, len(T2_JOBS) + len(T2_GROUPS))
        mb.askyesnocancel.assert_not_called()
        mb.askyesno.assert_called_once_with(
            "Confirm Delete", "ต้องการลบ Profile 'EMPTY' หรือไม่?"
        )
        self.assertIn("EMPTY", stub.saved_profiles)
        stub.save_profiles.assert_not_called()

    def test_no_deletes_profile_only(self) -> None:
        stub = _t2_stub()
        _, mb = self._run(stub, answer=False)  # No = profile only
        mb.askyesnocancel.assert_called_once()
        self.assertNotIn("P", stub.saved_profiles)
        stub.save_profiles.assert_called_once()
        stub._delete_profile_jobs_and_groups.assert_not_called()
        self.assertEqual(stub.saved_jobs, T2_JOBS)
        self.assertEqual(stub.script_groups, T2_GROUPS)

    def test_yes_delegates_to_delete_step(self) -> None:
        stub = _t2_stub()
        self._run(stub, answer=True)
        stub._delete_profile_jobs_and_groups.assert_called_once_with("P")

    def test_dialog_text_unchanged(self) -> None:
        stub = _t2_stub()
        _, mb = self._run(stub)
        mb.askyesnocancel.assert_called_once_with(
            "Confirm Delete",
            "ต้องการลบ Profile 'P' หรือไม่?\n\n"
            "Profile นี้มี 2 Job และ 3 Script Group\n"
            "Yes = ลบ Job และ Script Group ของ Profile นี้ด้วย\n"
            "No = ลบเฉพาะ Profile\n"
            "Cancel = ยกเลิก",
        )


# ---------------------------------------------------------------------------
# T3: _delete_profile_jobs_and_groups removes Jobs and Script Groups through
# the predicate (AC-1, AC-4, AC-5, AC-7, AC-8, AC-9). Saves are Mocks.
# ---------------------------------------------------------------------------


def _t3_stub(
    jobs: Any = None,
    groups: Any = None,
    save_jobs_ok: bool = True,
    save_groups_ok: bool = True,
) -> Any:
    """Stub for the real deletion step (T3); saves return the given result."""
    stub = _t2_stub(jobs=jobs, groups=groups)
    # Use the real method again (the T2 stub replaces it with a Mock).
    del stub._delete_profile_jobs_and_groups
    stub.save_jobs = mock.Mock(return_value=save_jobs_ok)
    stub.save_script_groups = mock.Mock(return_value=save_groups_ok)
    return stub


class TestDeleteStepUsesPredicate(unittest.TestCase):
    """AC-4 / AC-5 / AC-7 / AC-8: the set removed is exactly what the
    predicate selects."""

    def _call(self, stub: Any, predicate: Any = None, profile: str = "P"):
        with _patch_predicate(predicate) as spy:
            notes = stub._delete_profile_jobs_and_groups(profile)
        return spy, notes

    def test_patched_predicate_selects_jobs_and_groups(self) -> None:
        # Disagrees with the old condition: picks j2 (profile Q) and j3
        # (no profile) for Jobs, g2 (Q) and g3 (no profile) for groups.
        chosen = _named({"j2", "j3", "g2", "g3"})
        stub = _t3_stub()
        jobs_before = list(stub.saved_jobs)
        groups_before = list(stub.script_groups)
        spy, notes = self._call(stub, predicate=chosen)

        self.assertEqual(notes, [])
        self.assertEqual(
            stub.saved_jobs, [j for j in jobs_before if not chosen(j, "P")])
        self.assertEqual(
            stub.script_groups,
            [g for g in groups_before if not chosen(g, "P")])
        # Items of profile P (old condition) are kept: predicate said no.
        self.assertIn({"name": "j1", "profile": "P"}, stub.saved_jobs)
        self.assertIn({"name": "g1", "profile": "P", "scripts": []},
                      stub.script_groups)
        stub.save_jobs.assert_called_once_with()
        stub.save_script_groups.assert_called_once_with()
        stub._refresh_script_groups_window.assert_called_once_with(None)
        # Predicate consulted for every job and group, always with "P".
        called_items = [c.args[0] for c in spy.call_args_list]
        for item in jobs_before + groups_before:
            self.assertTrue(any(item is c for c in called_items))
        for call in spy.call_args_list:
            self.assertEqual(call.args[1], "P")

    def test_predicate_false_for_every_group_skips_save_and_refresh(
            self) -> None:
        stub = _t3_stub()
        groups_before = list(stub.script_groups)

        def no_groups(item: Any, profile_name: str) -> bool:
            if any(item is g for g in groups_before):
                return False
            return _old_condition(item, profile_name)

        _, notes = self._call(stub, predicate=no_groups)
        self.assertEqual(notes, [])
        self.assertEqual(stub.script_groups, groups_before)
        stub.save_script_groups.assert_not_called()
        stub._refresh_script_groups_window.assert_not_called()
        # Jobs are still removed through the predicate.
        stub.save_jobs.assert_called_once_with()
        self.assertNotIn({"name": "j1", "profile": "P"}, stub.saved_jobs)

    def test_real_predicate_mixed_lists(self) -> None:
        # Other profiles, missing key and non-dict items stay, order kept.
        stub = _t3_stub()
        _, notes = self._call(stub)
        self.assertEqual(notes, [])
        self.assertEqual(
            stub.saved_jobs,
            [j for j in T2_JOBS if not _old_condition(j, "P")])
        self.assertEqual(
            stub.script_groups,
            [g for g in T2_GROUPS if not _old_condition(g, "P")])
        for non_dict in ("P", None, ["profile", "P"]):
            self.assertIn(non_dict, stub.saved_jobs)
        for non_dict in ("P", 42, ("profile", "P")):
            self.assertIn(non_dict, stub.script_groups)


class TestDeleteStepRollbackAndChecked(unittest.TestCase):
    """AC-9: rollback, _checked_job_ids and notes keep their behaviour."""

    JOB_FAIL_NOTE = (
        "⚠️ ลบ Profile แล้ว แต่ลบ Job / Script Group ของ Profile นี้"
        "ไม่สำเร็จ — ยังอยู่ครบ"
    )
    GROUP_FAIL_NOTE = (
        "⚠️ ลบ Profile และ Job แล้ว แต่ลบ Script Group ไม่สำเร็จ"
        " — Script Group ยังอยู่"
    )

    def test_save_jobs_false_restores_jobs_and_skips_groups(self) -> None:
        stub = _t3_stub(save_jobs_ok=False)
        jobs_obj = stub.saved_jobs
        jobs_before = list(stub.saved_jobs)
        groups_before = list(stub.script_groups)
        stub._checked_job_ids = {id(j) for j in jobs_before}
        checked_before = set(stub._checked_job_ids)

        notes = stub._delete_profile_jobs_and_groups("P")

        self.assertEqual(notes, [self.JOB_FAIL_NOTE])
        self.assertIs(stub.saved_jobs, jobs_obj)
        self.assertEqual(len(stub.saved_jobs), len(jobs_before))
        for restored, original in zip(stub.saved_jobs, jobs_before):
            self.assertIs(restored, original)
        self.assertEqual(stub.script_groups, groups_before)
        self.assertEqual(stub._checked_job_ids, checked_before)
        stub.save_jobs.assert_called_once_with()
        stub.save_script_groups.assert_not_called()
        stub._refresh_script_groups_window.assert_not_called()

    def test_save_groups_false_restores_groups(self) -> None:
        stub = _t3_stub(save_groups_ok=False)
        groups_obj = stub.script_groups
        groups_before = list(stub.script_groups)

        notes = stub._delete_profile_jobs_and_groups("P")

        self.assertEqual(notes, [self.GROUP_FAIL_NOTE])
        self.assertIs(stub.script_groups, groups_obj)
        self.assertEqual(len(stub.script_groups), len(groups_before))
        for restored, original in zip(stub.script_groups, groups_before):
            self.assertIs(restored, original)
        # Jobs stay deleted (their save succeeded).
        self.assertEqual(
            stub.saved_jobs,
            [j for j in T2_JOBS if not _old_condition(j, "P")])
        stub.save_script_groups.assert_called_once_with()
        stub._refresh_script_groups_window.assert_not_called()

    def test_checked_ids_only_removed_jobs(self) -> None:
        stub = _t3_stub()
        jobs_before = list(stub.saved_jobs)
        all_ids = {id(j) for j in jobs_before}
        other = object()
        stub._checked_job_ids = set(all_ids) | {id(other)}
        chosen = _named({"j2", "j5"})

        with _patch_predicate(chosen):
            stub._delete_profile_jobs_and_groups("P")

        removed_ids = {id(j) for j in jobs_before if chosen(j, "P")}
        self.assertEqual(len(removed_ids), 2)
        self.assertEqual(stub._checked_job_ids,
                         (all_ids - removed_ids) | {id(other)})


class TestDeleteProfileEndToEndCounts(unittest.TestCase):
    """AC-5 / AC-8: dialog numbers equal what is actually deleted (Yes)."""

    def _run_yes(self, stub: Any, predicate: Any = None) -> Any:
        with _patch_predicate(predicate), \
                mock.patch.object(app, "messagebox") as mb:
            mb.askyesnocancel.return_value = True
            stub.delete_profile()
        return mb

    def _shown_and_deleted(self, stub: Any, mb: Any, jobs_before: list,
                           groups_before: list) -> Tuple[int, int]:
        message = mb.askyesnocancel.call_args[0][1]
        match = re.search(
            r"Profile นี้มี (\d+) Job และ (\d+) Script Group", message)
        self.assertIsNotNone(match)
        shown_jobs, shown_groups = int(match.group(1)), int(match.group(2))
        self.assertEqual(shown_jobs, len(jobs_before) - len(stub.saved_jobs))
        self.assertEqual(
            shown_groups, len(groups_before) - len(stub.script_groups))
        return shown_jobs, shown_groups

    def test_real_predicate_counts_match_deleted(self) -> None:
        stub = _t3_stub()
        jobs_before = list(stub.saved_jobs)
        groups_before = list(stub.script_groups)
        mb = self._run_yes(stub)
        shown = self._shown_and_deleted(stub, mb, jobs_before, groups_before)
        self.assertEqual(shown, (2, 3))
        self.assertNotIn("P", stub.saved_profiles)
        mb.showinfo.assert_called_once_with(
            "Success", "ลบ Profile 'P' เรียบร้อย")
        mb.showwarning.assert_not_called()
        self.assertEqual(
            stub.saved_jobs,
            [j for j in T2_JOBS if not _old_condition(j, "P")])
        self.assertEqual(
            stub.script_groups,
            [g for g in T2_GROUPS if not _old_condition(g, "P")])
        stub._refresh_script_groups_window.assert_called_once_with(None)

    def test_patched_predicate_counts_match_deleted(self) -> None:
        stub = _t3_stub()
        jobs_before = list(stub.saved_jobs)
        groups_before = list(stub.script_groups)
        mb = self._run_yes(stub, predicate=_named({"j3", "j5", "j6", "g2"}))
        shown = self._shown_and_deleted(stub, mb, jobs_before, groups_before)
        self.assertEqual(shown, (3, 1))

    def test_jobs_only_profile_skips_group_save(self) -> None:
        stub = _t3_stub(groups=[{"profile": "Q"}, "P"])
        jobs_before = list(stub.saved_jobs)
        groups_before = list(stub.script_groups)
        mb = self._run_yes(stub)
        shown = self._shown_and_deleted(stub, mb, jobs_before, groups_before)
        self.assertEqual(shown, (2, 0))
        stub.save_script_groups.assert_not_called()
        stub._refresh_script_groups_window.assert_not_called()

    def test_save_jobs_fail_shows_warning_and_keeps_everything(self) -> None:
        stub = _t3_stub(save_jobs_ok=False)
        mb = self._run_yes(stub)
        note = TestDeleteStepRollbackAndChecked.JOB_FAIL_NOTE
        self.assertEqual(stub.saved_jobs, T2_JOBS)
        self.assertEqual(stub.script_groups, T2_GROUPS)
        mb.showwarning.assert_called_once_with("Delete Profile", note)
        mb.showinfo.assert_not_called()
        self.assertIn(note + "\n", stub.results_text.inserted)


# ---------------------------------------------------------------------------
# T4: _quote_identifier_if_needed branches (AC-15, AC-16)
# ---------------------------------------------------------------------------

_T4_NAMES: List[Any] = [
    "employees", "EMP", "orders", "Orders", "ORDERS", 2024, "order", "select",
    "My Table", "a-b", 'a"b', "order_items", "", "_x", "x1", "1x", "user",
    "my schema", "ชื่อ", "Emp$1", "a.b",
]
_T4_FALLBACK_TYPES = [
    "MySQL", "Microsoft SQL Server", "", "SQLite", "Unknown DB", "oracle",
    "postgresql", "mysql", " PostgreSQL", "Oracle ",
]
# sys.modules entries that block every DB driver import (AC-16).
_BLOCKED_DRIVERS = {
    "oracledb": None, "cx_Oracle": None, "psycopg2": None,
    "psycopg": None, "pymysql": None, "MySQLdb": None, "pyodbc": None,
    "pymssql": None,
}


def _pg(name: Any) -> str:
    return _PGDialect().identifier_preparer.quote(str(name))


def _ora(name: Any) -> str:
    return _OraDialect().identifier_preparer.quote(str(name))


class TestQuoteIdentifierSpecTable(unittest.TestCase):
    """AC-15: exact values from the spec."""

    def test_spec_values(self) -> None:
        cases = [
            (("employees", "Oracle"), "employees"),
            (("EMP", "Oracle"), '"EMP"'),
            (("orders", "PostgreSQL"), "orders"),
            (("Orders", "PostgreSQL"), '"Orders"'),
            ((2024, "PostgreSQL"), '"2024"'),
            (("order", "Whatever"), '"order"'),
            (("order", "MySQL"), '"order"'),
            (("orders", "Microsoft SQL Server"), "orders"),
        ]
        for args, expected in cases:
            with self.subTest(args=args):
                self.assertEqual(app._quote_identifier_if_needed(*args), expected)


class TestQuoteIdentifierBranches(unittest.TestCase):
    """AC-15: each branch matches its SQLAlchemy dialect for many names."""

    def test_postgresql_matches_pgdialect(self) -> None:
        for name in _T4_NAMES:
            with self.subTest(name=name):
                self.assertEqual(
                    app._quote_identifier_if_needed(name, "PostgreSQL"), _pg(name)
                )

    def test_oracle_matches_oracledialect(self) -> None:
        for name in _T4_NAMES:
            with self.subTest(name=name):
                self.assertEqual(
                    app._quote_identifier_if_needed(name, "Oracle"), _ora(name)
                )

    def test_fallback_types_match_postgresql(self) -> None:
        for db in _T4_FALLBACK_TYPES:
            for name in _T4_NAMES:
                with self.subTest(db=db, name=name):
                    self.assertEqual(
                        app._quote_identifier_if_needed(name, db),
                        app._quote_identifier_if_needed(name, "PostgreSQL"),
                    )

    def test_fallback_never_backtick_or_bracket(self) -> None:
        for db in ["MySQL", "Microsoft SQL Server", "", "SQLite", "Unknown DB"]:
            for name in ["order", "Orders", "My Table", "select", 2024, "t]x", "a`b"]:
                with self.subTest(db=db, name=name):
                    out = app._quote_identifier_if_needed(name, db)
                    self.assertFalse(out.startswith("`"), out)
                    self.assertFalse(out.startswith("["), out)
                    self.assertTrue(out.startswith('"') and out.endswith('"'), out)

    def test_oracle_and_postgresql_branches_differ_somewhere(self) -> None:
        candidates = ["uid", "level", "rowid", "number", "size", "file", "mode",
                      "comment", "session", "access", "_x", "x$", "x#"]
        diffs = [n for n in candidates if _ora(n) != _pg(n)]
        self.assertTrue(diffs, "need names where the dialects differ")
        for n in diffs:
            with self.subTest(n=n):
                self.assertEqual(app._quote_identifier_if_needed(n, "Oracle"), _ora(n))
                self.assertEqual(app._quote_identifier_if_needed(n, "PostgreSQL"), _pg(n))
                self.assertNotEqual(
                    app._quote_identifier_if_needed(n, "Oracle"),
                    app._quote_identifier_if_needed(n, "PostgreSQL"),
                )


class TestQuoteIdentifierNoDriver(unittest.TestCase):
    """AC-16: works with DB drivers blocked."""

    def test_quote_without_drivers(self) -> None:
        with mock.patch.dict(sys.modules, _BLOCKED_DRIVERS):
            self.assertEqual(app._quote_identifier_if_needed("EMP", "Oracle"), '"EMP"')
            self.assertEqual(app._quote_identifier_if_needed("employees", "Oracle"), "employees")
            self.assertEqual(app._quote_identifier_if_needed("Orders", "PostgreSQL"), '"Orders"')
            self.assertEqual(app._quote_identifier_if_needed("order", "SQLite"), '"order"')
            self.assertEqual(app._quote_identifier_if_needed("order", ""), '"order"')
            self.assertEqual(app._quote_identifier_if_needed("order", "MySQL"), '"order"')
            self.assertEqual(
                app._quote_identifier_if_needed("orders", "Microsoft SQL Server"), "orders"
            )


# ---------------------------------------------------------------------------
# T5: _tables_select_sql branches (AC-11 to AC-14, AC-16)
# ---------------------------------------------------------------------------

_T5_AC11_ROWS: List[Tuple[Any, Any, Any]] = [
    ("mydb", "public", "orders"),
    ("d", "Sales", "Order Items"),
    ("d", "public", 'a"b'),
    ("d", "public", "order"),
    ("d", "public", 2024),
    ("d", "my schema", "t"),
    ("d", "public", "Orders"),
    ("d", "public", "a-b"),
    ("d", "public", "order_items"),
]
_T5_UNKNOWN_TYPES = [
    "SQLite", "", "oracle", "mysql", "Unknown DB", "Oracle ", "ORACLE",
    "postgresql", " PostgreSQL", "MySQL ", "microsoft sql server",
    "Microsoft SQL Server ",
]
# upper case, special chars, leading digit, reserved words, edge values
_T5_NAMES: List[Any] = [
    "employees", "EMPLOYEES", "Orders", "MixedCase", "HR", "My Table", "a-b",
    'a"b', "a.b", "Emp$1", "x#", "ชื่อ", "Ñame", "1x", "2024", 2024, "order",
    "select", "table", "user", "from", "uid", "level", "rowid", "number",
    "_x", "order_items", "", "   ", None, "t]x", "a`b",
]


class TestTablesSelectSqlPostgreSQL(unittest.TestCase):
    """AC-11: PostgreSQL output is unchanged."""

    def test_ac11_exact_values(self) -> None:
        expected = [
            "SELECT * FROM public.orders",
            'SELECT * FROM "Sales"."Order Items"',
            'SELECT * FROM public."a""b"',
            'SELECT * FROM public."order"',
            'SELECT * FROM public."2024"',
            'SELECT * FROM "my schema".t',
            'SELECT * FROM public."Orders"',
            'SELECT * FROM public."a-b"',
            "SELECT * FROM public.order_items",
        ]
        for row, exp in zip(_T5_AC11_ROWS, expected):
            with self.subTest(row=row):
                self.assertEqual(app._tables_select_sql("PostgreSQL", *row), exp)

    def test_matches_pgdialect_grid(self) -> None:
        for s in _T5_NAMES:
            for t in _T5_NAMES:
                with self.subTest(s=s, t=t):
                    self.assertEqual(
                        app._tables_select_sql("PostgreSQL", "d", s, t),
                        f"SELECT * FROM {_pg(s)}.{_pg(t)}",
                    )


class TestTablesSelectSqlOracle(unittest.TestCase):
    """AC-12: Oracle output is unchanged."""

    def test_ac12_exact_values(self) -> None:
        cases = [
            (("ORCLPDB", "hr", "employees"), "SELECT * FROM hr.employees"),
            (("P", "HR", "EMPLOYEES"), 'SELECT * FROM "HR"."EMPLOYEES"'),
            (("X", "hr", "My Table"), 'SELECT * FROM hr."My Table"'),
            (("P", "hr", "select"), 'SELECT * FROM hr."select"'),
        ]
        for args, exp in cases:
            with self.subTest(args=args):
                self.assertEqual(app._tables_select_sql("Oracle", *args), exp)

    def test_matches_oracledialect_grid(self) -> None:
        for s in _T5_NAMES:
            for t in _T5_NAMES:
                with self.subTest(s=s, t=t):
                    self.assertEqual(
                        app._tables_select_sql("Oracle", "P", s, t),
                        f"SELECT * FROM {_ora(s)}.{_ora(t)}",
                    )

    def test_oracle_uses_oracle_rules_not_pg(self) -> None:
        diffs = [n for n in _T5_NAMES if _ora(n) != _pg(n)]
        self.assertTrue(diffs, "need names where the dialects differ")
        for n in diffs:
            with self.subTest(n=n):
                self.assertEqual(
                    app._tables_select_sql("Oracle", "P", "hr", n),
                    f"SELECT * FROM hr.{_ora(n)}",
                )
                self.assertNotEqual(
                    app._tables_select_sql("Oracle", "P", "hr", n),
                    app._tables_select_sql("PostgreSQL", "P", "hr", n),
                )


class TestTablesSelectSqlMySQLAndSqlServer(unittest.TestCase):
    """AC-13: MySQL / SQL Server output is unchanged."""

    def test_ac13_exact_values(self) -> None:
        cases = [
            (("MySQL", "appdb", "sales", "orders"), "SELECT * FROM `sales`.`orders`"),
            (("Microsoft SQL Server", "db1", "dbo", "Orders"),
             "SELECT * FROM [db1].[dbo].[Orders]"),
            (("Microsoft SQL Server", "db", "dbo", "t]x"),
             "SELECT * FROM [db].[dbo].[t]]x]"),
            (("MySQL", "", "", ""), "SELECT * FROM ``.``"),
        ]
        for args, exp in cases:
            with self.subTest(args=args):
                self.assertEqual(app._tables_select_sql(*args), exp)

    def test_mysql_sqlserver_do_not_call_quote_helper(self) -> None:
        with mock.patch.object(
            app, "_quote_identifier_if_needed",
            wraps=app._quote_identifier_if_needed,
        ) as spy:
            app._tables_select_sql("MySQL", "a", "order", "Orders")
            app._tables_select_sql("Microsoft SQL Server", "a", "order", "Orders")
        spy.assert_not_called()


class TestTablesSelectSqlUnknownFallback(unittest.TestCase):
    """AC-14: unknown db_type -> same SQL as "PostgreSQL", no exception."""

    def test_ac14_spec_example(self) -> None:
        self.assertEqual(
            app._tables_select_sql("SQLite", "d", "public", "order"),
            'SELECT * FROM public."order"',
        )

    def test_ac11_rows_equal_postgresql(self) -> None:
        for db in _T5_UNKNOWN_TYPES:
            for row in _T5_AC11_ROWS:
                with self.subTest(db=db, row=row):
                    self.assertEqual(
                        app._tables_select_sql(db, *row),
                        app._tables_select_sql("PostgreSQL", *row),
                    )

    def test_wide_grid_equal_postgresql(self) -> None:
        for db in _T5_UNKNOWN_TYPES:
            for s in _T5_NAMES:
                for t in _T5_NAMES:
                    with self.subTest(db=db, s=s, t=t):
                        self.assertEqual(
                            app._tables_select_sql(db, "d", s, t),
                            app._tables_select_sql("PostgreSQL", "d", s, t),
                        )

    def test_lookalike_types_not_matched(self) -> None:
        # "oracle" / "Oracle " -> PostgreSQL rules (not Oracle);
        # "mysql" / "MySQL " -> double quotes (not backtick);
        # "microsoft sql server" -> no brackets.
        diffs = [n for n in _T5_NAMES if _ora(n) != _pg(n)]
        self.assertTrue(diffs)
        for db in ["oracle", "Oracle ", "ORACLE"]:
            for n in diffs:
                with self.subTest(db=db, n=n):
                    self.assertEqual(
                        app._tables_select_sql(db, "P", "hr", n),
                        f"SELECT * FROM hr.{_pg(n)}",
                    )
        for db in ["mysql", "MySQL ", "microsoft sql server", "Microsoft SQL Server "]:
            with self.subTest(db=db):
                out = app._tables_select_sql(db, "db", "Sales", "order")
                self.assertEqual(out, 'SELECT * FROM "Sales"."order"')
                self.assertNotIn("`", out)
                self.assertNotIn("[", out)


class TestTablesSelectSqlNoDriver(unittest.TestCase):
    """AC-16: _tables_select_sql works with DB drivers blocked."""

    def test_all_types_without_drivers(self) -> None:
        with mock.patch.dict(sys.modules, _BLOCKED_DRIVERS):
            self.assertEqual(
                app._tables_select_sql("Oracle", "P", "hr", "employees"),
                "SELECT * FROM hr.employees",
            )
            self.assertEqual(
                app._tables_select_sql("Oracle", "P", "HR", "EMPLOYEES"),
                'SELECT * FROM "HR"."EMPLOYEES"',
            )
            self.assertEqual(
                app._tables_select_sql("PostgreSQL", "d", "Sales", "Order Items"),
                'SELECT * FROM "Sales"."Order Items"',
            )
            for db in ["SQLite", "", "Unknown DB"]:
                with self.subTest(db=db):
                    self.assertEqual(
                        app._tables_select_sql(db, "d", "public", 2024),
                        'SELECT * FROM public."2024"',
                    )
            self.assertEqual(
                app._tables_select_sql("MySQL", "a", "sales", "orders"),
                "SELECT * FROM `sales`.`orders`",
            )
            self.assertEqual(
                app._tables_select_sql("Microsoft SQL Server", "db", "dbo", "t]x"),
                "SELECT * FROM [db].[dbo].[t]]x]",
            )


if __name__ == "__main__":
    unittest.main()
