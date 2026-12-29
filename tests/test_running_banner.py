"""T12: yellow banner / status bar / Stop follow every kind of run (H1).

AC-20..AC-23 through the poll, AC-24 banner text, run_job progress lifecycle,
stop_running_queries guard, and the banner / status bar of the real hidden window.
The rest needs no Tk window. AC-25 is Manual/GUI.
"""

import os
import sys
import threading
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import database_connect_gui as app  # noqa: E402
import test_d1_main_window_characterization as d1  # noqa: E402  (module only: no re-run)
from _live_window import LiveWindow  # noqa: E402

GUI = app.DatabaseConnectorGUI


class FakeWidget:
    def __init__(self, text="", state="normal", alive=True):
        self.text = text
        self.state = state
        self.alive = alive
        self.config_calls = []

    def cget(self, key):
        return self.text if key == "text" else self.state

    def __getitem__(self, key):
        return self.cget(key)

    def config(self, **kw):
        self.config_calls.append(kw)
        self.state = kw.get("state", self.state)
        self.text = kw.get("text", self.text)

    configure = config

    def winfo_exists(self):
        return 1 if self.alive else 0


class FakeText:
    def __init__(self):
        self.inserted = []

    def insert(self, _i, v):
        self.inserted.append(v)

    def see(self, *_a):
        pass


def make_stub(
    *,
    job=False,
    connection=None,
    inspect_text="▦  Tables",
    batch=False,
    export_text="⇩  Export",
    execute_text="▶  Run",
    progress=None,
):
    stub = GUI.__new__(GUI)
    stub._active_db_lock = threading.Lock()
    stub._active_db_connections = {object(): connection} if connection is not None else {}
    stub._running_job_ids = {12345} if job else set()
    stub._batch_running = batch
    stub.execute_btn = FakeWidget(execute_text)
    stub.export_excel_btn = FakeWidget(export_text)
    stub.inspect_btn = FakeWidget(inspect_text)
    stub.save_job_btn = FakeWidget("Save")
    stub.results_text = FakeText()
    stub._stop_event = threading.Event()
    stub._stop_buttons = []
    stub.root = mock.Mock(name="root")
    stub._ui_progress = (
        progress if progress is not None else {"total": 0, "index": 0, "name": "", "kind": None}
    )
    return stub


BUSY_CASES = {
    "AC-20 single job": dict(
        job=True, progress={"total": 0, "index": 0, "name": "Daily Balance", "kind": "job"}
    ),
    "AC-21 connection": dict(connection=object()),
    "AC-22 inspect loading": dict(inspect_text="⏳ Loading..."),
    "batch": dict(batch=True),
    "export": dict(export_text="⏳ Exporting..."),
    "sql editor": dict(execute_text="⏳ Loading..."),
}


class StopButtonPollTests(unittest.TestCase):
    """AC-20..AC-23 through _refresh_stop_buttons."""

    def _poll(self, stub):
        with mock.patch.object(GUI, "_apply_run_lock") as lock:
            stub._refresh_stop_buttons()
        return lock

    def test_busy_enables_stop_buttons(self):
        for case, kwargs in BUSY_CASES.items():
            with self.subTest(case=case):
                stub = make_stub(**kwargs)
                b1, b2 = FakeWidget(state="disabled"), FakeWidget(state="disabled")
                stub._stop_buttons = [b1, b2]
                lock = self._poll(stub)
                self.assertEqual((b1.state, b2.state), ("normal", "normal"))
                lock.assert_called_once_with(True)
                stub.root.after.assert_called_once_with(300, stub._refresh_stop_buttons)

    def test_idle_disables_stop_buttons(self):
        stub = make_stub()
        b = FakeWidget(state="normal")
        stub._stop_buttons = [b]
        lock = self._poll(stub)
        self.assertEqual(b.state, "disabled")
        lock.assert_called_once_with(False)
        stub.root.after.assert_called_once_with(300, stub._refresh_stop_buttons)

    def test_is_busy_called_once_per_poll(self):
        stub = make_stub(job=True)
        with mock.patch.object(GUI, "_is_busy", return_value=True) as busy, mock.patch.object(
            GUI, "_apply_run_lock"
        ):
            stub._refresh_stop_buttons()
        busy.assert_called_once_with()

    def test_dead_stop_button_dropped(self):
        stub = make_stub(job=True)
        alive, dead = FakeWidget(state="disabled"), FakeWidget(alive=False)
        stub._stop_buttons = [alive, dead]
        self._poll(stub)
        self.assertEqual(stub._stop_buttons, [alive])

    def test_no_reconfigure_when_same(self):
        stub = make_stub(job=True)
        b = FakeWidget(state="normal")
        stub._stop_buttons = [b]
        self._poll(stub)
        self.assertEqual(b.config_calls, [])

    def test_busy_check_error_still_reschedules(self):
        stub = make_stub()
        with mock.patch.object(GUI, "_is_busy", side_effect=RuntimeError("x")), mock.patch.object(
            GUI, "_apply_run_lock"
        ) as lock, mock.patch("builtins.print"):
            stub._refresh_stop_buttons()
        lock.assert_not_called()
        stub.root.after.assert_called_once_with(300, stub._refresh_stop_buttons)


class BannerTextTests(unittest.TestCase):
    """AC-24"""

    def test_single_job_with_name(self):
        stub = make_stub(
            job=True, progress={"total": 0, "index": 0, "name": "Daily Balance", "kind": "job"}
        )
        self.assertEqual(
            stub._running_banner_state(5), ("กำลังรัน Job · Daily Balance · 00:05", None)
        )

    def test_single_job_without_name(self):
        stub = make_stub(job=True, progress={"total": 0, "index": 0, "name": "", "kind": "job"})
        self.assertEqual(stub._running_banner_state(5), ("กำลังรัน Job · 00:05", None))

    def test_single_job_kind_without_running_id_falls_back(self):
        stub = make_stub(progress={"total": 0, "index": 0, "name": "X", "kind": "job"})
        self.assertEqual(stub._running_banner_state(5), ("กำลังรัน SQL · 00:05", None))

    def test_sql_editor_and_list_tables(self):
        for kwargs in (
            dict(execute_text="⏳ Loading..."),
            dict(inspect_text="⏳ Loading..."),
            dict(connection=object()),
        ):
            with self.subTest(**{k: str(v) for k, v in kwargs.items()}):
                stub = make_stub(**kwargs)
                self.assertEqual(stub._running_banner_state(65), ("กำลังรัน SQL · 01:05", None))

    def test_batch(self):
        stub = make_stub(batch=True, progress={"total": 5, "index": 2, "name": "X", "kind": "jobs"})
        self.assertEqual(stub._running_banner_state(65), ("กำลังรัน Job 2 / 5 · X · 01:05", 20.0))

    def test_batch_first_job_and_no_name(self):
        stub = make_stub(batch=True, progress={"total": 4, "index": 0, "name": "", "kind": "jobs"})
        self.assertEqual(stub._running_banner_state(0), ("กำลังรัน Job 1 / 4 · 00:00", 0.0))

    def test_batch_without_total_is_not_batch_text(self):
        stub = make_stub(batch=True, progress={"total": 0, "index": 0, "name": "", "kind": "jobs"})
        self.assertEqual(stub._running_banner_state(3), ("กำลังรัน SQL · 00:03", None))

    def test_export(self):
        stub = make_stub(export_text="⏳ Exporting...")
        self.assertEqual(stub._running_banner_state(65), ("กำลัง Export Excel · 01:05", None))

    def test_precedence(self):
        both = make_stub(
            batch=True,
            export_text="⏳ Exporting...",
            job=True,
            progress={"total": 3, "index": 1, "name": "A", "kind": "jobs"},
        )
        self.assertTrue(both._running_banner_state(1)[0].startswith("กำลังรัน Job 1 / 3"))
        exp_job = make_stub(
            export_text="⏳ Exporting...",
            job=True,
            progress={"total": 0, "index": 0, "name": "J", "kind": "job"},
        )
        self.assertEqual(exp_job._running_banner_state(1)[0], "กำลัง Export Excel · 00:01")
        job_sql = make_stub(
            job=True,
            execute_text="⏳ Loading...",
            progress={"total": 0, "index": 0, "name": "J", "kind": "job"},
        )
        self.assertEqual(job_sql._running_banner_state(1)[0], "กำลังรัน Job · J · 00:01")

    def test_clock_format(self):
        stub = make_stub()
        for seconds, clock in (
            (0, "00:00"),
            (59, "00:59"),
            (60, "01:00"),
            (65, "01:05"),
            (3599, "59:59"),
            (3600, "60:00"),
        ):
            with self.subTest(seconds=seconds):
                self.assertEqual(stub._running_banner_state(seconds)[0], f"กำลังรัน SQL · {clock}")

    def test_missing_progress_attribute(self):
        stub = make_stub(job=True)
        del stub._ui_progress
        self.assertEqual(stub._running_banner_state(5), ("กำลังรัน SQL · 00:05", None))


class _ThreadCapture:
    def __init__(self):
        self.targets = []

    def __call__(self, target=None, daemon=None, **_kw):
        self.targets.append(target)
        return mock.Mock()


class RunJobProgressTests(unittest.TestCase):
    def _stub(self):
        stub = make_stub()
        stub.engine = mock.Mock(name="engine")
        stub.saved_jobs = []
        stub.profile_combo = mock.Mock(get=mock.Mock(return_value="P1"))
        stub.after_calls = []
        stub.root.after.side_effect = lambda _ms, fn: stub.after_calls.append(fn)
        stub._prepare_run_sql = mock.Mock(side_effect=lambda jobs: [j["query"] for j in jobs])
        stub._confirm_data_change = mock.Mock(return_value=True)
        stub._start_stoppable_run = mock.Mock()
        for name in (
            "_start_job_result_report",
            "_finish_job_result_report",
            "_clear_results_grid",
            "_show_results_grid_sets",
            "update_job_status",
        ):
            setattr(stub, name, mock.Mock(name=name))
        return stub

    def _start(self, stub, job):
        threads = _ThreadCapture()
        with mock.patch.object(app.threading, "Thread", side_effect=threads):
            stub.run_job(job)
        self.assertEqual(len(threads.targets), 1)
        return threads.targets[0]

    def _finish(self, stub, worker):
        worker()
        calls, stub.after_calls = stub.after_calls, []
        for fn in calls:
            fn()

    def test_progress_set_on_start(self):
        stub = self._stub()
        job = {"name": "Daily Balance", "query": "SELECT 1", "profile": "P1"}
        self._start(stub, job)
        self.assertEqual(
            stub._ui_progress, {"total": 0, "index": 0, "name": "Daily Balance", "kind": "job"}
        )
        self.assertIn(id(job), stub._running_job_ids)
        self.assertEqual(
            stub._running_banner_state(5), ("กำลังรัน Job · Daily Balance · 00:05", None)
        )
        self.assertTrue(stub._is_busy())

    def test_progress_cleared_after_success_error_stop(self):
        import pandas as pd

        outcomes = {
            "success": dict(return_value=pd.DataFrame({"a": [1]})),
            "error": dict(side_effect=RuntimeError("ORA-00942: table or view does not exist")),
            "stop": dict(side_effect=RuntimeError("ORA-01013: user requested cancel")),
        }
        for name, behaviour in outcomes.items():
            with self.subTest(outcome=name):
                stub = self._stub()
                stub.read_sql_dataframe = mock.Mock(**behaviour)
                job = {"name": "J", "query": "SELECT 1", "profile": "P1"}
                worker = self._start(stub, job)
                self._finish(stub, worker)
                self.assertEqual(stub._running_job_ids, set())
                self.assertIsNone(stub._ui_progress["kind"])
                self.assertEqual(stub._ui_progress["name"], "")
                self.assertFalse(stub._is_busy())
                expected = "success" if name == "success" else "error"
                self.assertEqual(stub.update_job_status.call_args_list[-1].args[2], expected)

    def test_batch_progress_not_reset_by_finish(self):
        stub = self._stub()
        stub.read_sql_dataframe = mock.Mock(side_effect=RuntimeError("x"))
        job = {"name": "J", "query": "SELECT 1", "profile": "P1"}
        worker = self._start(stub, job)
        batch_progress = {"total": 3, "index": 2, "name": "B", "kind": "jobs"}
        stub._ui_progress = batch_progress
        self._finish(stub, worker)
        self.assertIs(stub._ui_progress, batch_progress)
        self.assertEqual(stub._ui_progress["kind"], "jobs")

    def test_not_reset_while_another_job_id_remains(self):
        stub = self._stub()
        stub.read_sql_dataframe = mock.Mock(return_value=mock.MagicMock())
        job = {"name": "J", "query": "SELECT 1", "profile": "P1"}
        worker = self._start(stub, job)
        other_id = object()
        stub._running_job_ids.add(id(other_id))  # another single job still running
        self._finish(stub, worker)
        self.assertEqual(stub._running_job_ids, {id(other_id)})
        self.assertEqual(stub._ui_progress["kind"], "job")
        self.assertEqual(stub.execute_btn.state, "disabled")  # buttons stay off too


class StopRunningQueriesTests(unittest.TestCase):
    def test_busy_only_from_single_job(self):
        stub = make_stub(job=True)
        stub.stop_running_queries()
        self.assertTrue(stub._stop_event.is_set())
        self.assertEqual(len(stub.results_text.inserted), 1)
        self.assertIn("Stop requested", stub.results_text.inserted[0])

    def test_busy_only_from_inspect_loading(self):
        stub = make_stub(inspect_text="⏳ Loading...")
        stub.stop_running_queries()
        self.assertTrue(stub._stop_event.is_set())
        self.assertIn("Stop requested", stub.results_text.inserted[0])

    def test_connection_with_cancel(self):
        conn = mock.Mock()
        stub = make_stub(connection=conn)
        stub.stop_running_queries()
        conn.cancel.assert_called_once_with()
        self.assertIn("cancelled 1", stub.results_text.inserted[0])

    def test_idle_does_nothing(self):
        stub = make_stub()
        self.assertIsNone(stub.stop_running_queries())
        self.assertFalse(stub._stop_event.is_set())
        self.assertEqual(stub.results_text.inserted, [])


class RefreshLiveUiTests(unittest.TestCase):
    """The banner and status bar of the real window, driven by its own polls."""

    def setUp(self):
        # on screen (but never seen): the banner is hidden only when it is mapped
        self.live = LiveWindow(self, mapped=True)
        self.gui = self.live.gui
        self.banner = self.gui.stop_btn.master
        (self.progress,) = [
            w for w in d1.walk(self.banner) if w.winfo_class() == "TProgressbar"
        ]

    def busy(
        self,
        job=False,
        connection=None,
        inspect_text=None,
        batch=False,
        export_text=None,
        execute_text=None,
        progress=None,
    ):
        gui = self.gui
        gui._running_job_ids = {12345} if job else set()
        gui._active_db_connections = {object(): connection} if connection is not None else {}
        gui._batch_running = batch
        for button, text in (
            (gui.inspect_btn, inspect_text),
            (gui.export_excel_btn, export_text),
            (gui.execute_btn, execute_text),
        ):
            if text is not None:
                button.config(text=text)
        if progress is not None:
            gui._ui_progress = progress
        self.live.tick()

    def shown(self) -> bool:
        return self.banner.winfo_manager() == "pack"

    def test_busy_single_job_shows_banner_and_running(self):
        self.assertFalse(self.shown())
        self.busy(job=True, progress={"total": 0, "index": 0, "name": "Daily Balance", "kind": "job"})
        self.assertTrue(self.shown())
        self.assertTrue(
            any(
                t.startswith("กำลังรัน Job · Daily Balance · ")
                for t in self.live.texts(self.banner)
            )
        )
        self.assertEqual(str(self.progress.cget("mode")), "indeterminate")
        self.assertIn("Running…", self.live.texts())

    def test_busy_from_each_source_shows_banner(self):
        buttons = (self.gui.inspect_btn, self.gui.export_excel_btn, self.gui.execute_btn)
        idle = [button.cget("text") for button in buttons]
        for case, kwargs in BUSY_CASES.items():
            with self.subTest(case=case):
                self.busy(**kwargs)
                self.assertTrue(self.shown())
                self.assertIn("Running…", self.live.texts())
                for button, text in zip(buttons, idle):
                    button.config(text=text)
                self.busy()
                self.assertFalse(self.shown())

    def test_batch_sets_determinate_value(self):
        self.busy(batch=True, progress={"total": 5, "index": 2, "name": "X", "kind": "jobs"})
        self.assertEqual(str(self.progress.cget("mode")), "determinate")
        self.assertEqual(float(str(self.progress.cget("value"))), 20.0)

    def test_idle_hides_banner_and_ready(self):
        with mock.patch("time.time", return_value=1000.0):
            self.busy(job=True)
        with mock.patch("time.time", return_value=1065.0):
            self.live.tick()
        later = self.gui._running_banner_state(65)[0]
        self.assertIn(later, self.live.texts(self.banner))
        self.busy()
        self.assertFalse(self.shown())
        self.assertIn("Ready", self.live.texts())
        with mock.patch("time.time", return_value=2000.0):
            self.busy(job=True)  # a new run counts from zero
        self.assertIn(self.gui._running_banner_state(0)[0], self.live.texts(self.banner))

    def test_uses_is_busy(self):
        with mock.patch.object(GUI, "_is_busy", return_value=True) as busy:
            self.live.tick()
        busy.assert_called()
        self.assertTrue(self.shown())


if __name__ == "__main__":
    unittest.main()
