# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/git-test/tests/test_runs.py
# Responsibility:   Tests of the run log: storage and retention, live counters, stall detection and kill, status from another process, stop and resume.
# Dependencies:     services/git-test/src/danaco_git_test/runs.py, services/git-test/src/danaco_git_test/recorder.py, services/git-test/src/danaco_git_test/cli.py
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Testy dziennika przebiegu: zapis i retencja katalogów, liczniki jednostek i ustaleń na bieżąco, wykrycie zawieszenia (zdarzenie `stall`) i przerwanie
zawieszonej jednostki (`stall-kill`, ustalenie `engine.step-stalled`), odczyt stanu z drugiego procesu, zatrzymanie z raportem częściowym i wznowienie,
które wykonuje tylko jednostki niewykonane, a po zmianie wejścia wszystkie."""
import contextlib
import io
import json
import os
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.realpath(__file__))
sys.dont_write_bytecode = True
import support  # noqa: F401
from danaco_git_test import cli, follow, recorder as recorder_module, run_commands, runs, settings  # noqa: E402
from danaco_git_test.finding import FAIL, OK, AreaResult, Finding  # noqa: E402

SOURCE = os.path.join(os.path.dirname(HERE), "src")
ABSENT_PID = 4194300
# Przypadki korpusu reguły engine.step-stalled podają nazwę, próg zdarzenia stall, próg przerwania i przebieg czasu (sekunda zegara, takty procesora albo "touch").
STALL_BUGS = [
    ("no-cpu-no-events", 5, 10, [(0, 0), (11, 0)]),
    ("cpu-stops-growing", 5, 10, [(0, 1), (3, 2), (6, 3), (17, 3)]),
    ("default-thresholds", 120, 600, [(0, 0), (601, 0)]),
    ("no-child-programs", 5, 10, [(0, None), (11, None)]),
    ("stall-then-kill", 5, 10, [(0, 0), (6, 0), (12, 0)]),
]
STALL_GOODS = [
    ("cpu-grows", 5, 10, [(0, 1), (4, 2), (8, 3), (12, 4), (16, 5)]),
    ("below-kill-threshold", 5, 10, [(0, 0), (9, 0)]),
    ("event-resets-the-clock", 5, 10, [(0, 0), (8, "touch"), (17, 0)]),
]


class Clock:
    """Klasa Clock jest zegarem testu przesuwanym ręcznie."""

    def __init__(self) -> None:
        """Ustawia zegar na zero."""
        self.value = 0.0

    def __call__(self) -> float:
        """Zwraca bieżący czas zegara."""
        return self.value


def result(area, *rules):
    """Funkcja zwraca wynik obszaru z ustaleniami podanych reguł (status fail, gdy są ustalenia)."""
    findings = [Finding(rule, "src/a.py", number + 1, 1, "opis") for number, rule in enumerate(rules)]
    return AreaResult(area, area, FAIL if findings else OK, 0.1, [item.render() for item in findings], findings)


def git(root, *arguments):
    """Funkcja wykonuje git w repozytorium próbnym z ustaloną tożsamością autora."""
    subprocess.run(["git", "-C", root, "-c", "user.name=Test", "-c", "user.email=test@example.invalid", "-c", "commit.gpgsign=false", *arguments],
                   check=True, capture_output=True)


def quiet(function, *arguments, **keywords):
    """Funkcja wywołuje funkcję z przechwyconym wyjściem i zwraca parę (wynik, standardowe wyjście)."""
    out = io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
        value = function(*arguments, **keywords)
    return value, out.getvalue()


class Base(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.base = os.path.join(self.directory.name, "runs")
        patcher = mock.patch.dict(os.environ, {"DANACO_CODE_MCP_GIT_TEST_RUNS_DIR": self.base})
        patcher.start()
        self.addCleanup(patcher.stop)


class Storage(Base):
    def test_create_open_and_latest(self):
        log = runs.RunLog.create()
        log.write_state({"id": log.id, "status": "passed"})
        self.assertEqual(runs.RunLog.open("").id, log.id)
        self.assertEqual(runs.RunLog.open(log.id).state()["status"], "passed")

    def test_unknown_run_is_an_error(self):
        with self.assertRaises(runs.RunError):
            runs.RunLog.open("20260101-000000-abcd")

    def test_retention_keeps_the_newest_and_running_runs(self):
        first = runs.RunLog.create()
        first.write_state({"id": first.id, "status": "running", "pid": os.getpid(), "host": os.uname().nodename})
        time.sleep(1.01)
        second = runs.RunLog.create()
        second.write_state({"id": second.id, "status": "passed"})
        self.assertEqual(runs.prune(self.base, 0), [second.id])
        self.assertEqual(runs.list_ids(self.base), [first.id])

    def test_retention_removes_finished_runs_only(self):
        for status in ("passed", "failed", "stopped"):
            log = runs.RunLog.create()
            log.write_state({"id": log.id, "status": status})
            time.sleep(1.01)
        running = runs.RunLog.create()
        running.write_state({"id": running.id, "status": "running", "pid": os.getpid(), "host": os.uname().nodename})
        removed = runs.prune(self.base, 1)
        self.assertEqual(len(removed), 3)
        self.assertEqual(runs.list_ids(self.base), [running.id])

    def test_partial_last_line_is_skipped(self):
        log = runs.RunLog.create()
        log.event("plan", units=["a"])
        with open(log.path(runs.EVENTS), "a", encoding="utf-8") as stream:
            stream.write('{"kind": "unit-')
        self.assertEqual([item["kind"] for item in log.events()], ["plan"])


class Counters(Base):
    def make(self, **keywords):
        """Zwraca zapis przebiegu z zegarem testu i bez wątku nadzorcy."""
        self.clock = Clock()
        lines = []
        record = recorder_module.Recorder(runs.RunLog.create(), {"root": "/r", "commit": "c"}, clock=self.clock, progress=lines.append, **keywords)
        record._save(force=True)
        return record, lines

    def test_units_and_findings_are_counted_live(self):
        record, lines = self.make()
        record.plan(["a", "b"])
        record.unit_start("a")
        record.unit_end("a", [result("a", "x.one", "x.two", "x.one")])
        state = record.log.state()
        self.assertEqual((state["units"]["done"], state["units"]["total"], state["units"]["failed"]), (1, 2, 1))
        self.assertEqual(state["findings"]["by_rule"], {"x.one": 2, "x.two": 1})
        self.assertEqual(len(record.log.findings()), 3)
        self.assertEqual(state["units"]["pending"], ["b"])
        self.assertIn("jednostki 1/2, niezaliczone 1, ustalenia 3", lines[-1])

    def test_stall_event_after_threshold_without_cpu_or_events(self):
        record, _ = self.make(stall_seconds=120, kill_seconds=600, cpu=lambda: {4242: 7})
        record.plan(["a"])
        record.unit_start("a")
        record.check()
        self.clock.value = 119
        record.check()
        self.assertNotIn("stall", [item["kind"] for item in record.log.events()])
        self.clock.value = 121
        record.check()
        stalls = [item for item in record.log.events() if item["kind"] == "stall"]
        self.assertEqual((len(stalls), stalls[0]["unit"]), (1, "a"))

    def test_cpu_growth_counts_as_progress(self):
        ticks = {"value": 0}
        record, _ = self.make(stall_seconds=10, kill_seconds=600, cpu=lambda: {1: ticks["value"]})
        record.plan(["a"])
        record.unit_start("a")
        for moment in range(1, 40, 5):
            ticks["value"] += 1
            self.clock.value = moment
            record.check()
        self.assertNotIn("stall", [item["kind"] for item in record.log.events()])

    def test_stall_kill_terminates_programs_and_marks_the_unit(self):
        child = subprocess.Popen(["sleep", "30"])
        self.addCleanup(child.kill)
        record, _ = self.make(stall_seconds=5, kill_seconds=10, cpu=lambda: {child.pid: 0})
        record.plan(["a"])
        record.unit_start("a")
        record.check()
        self.clock.value = 11
        record.check()
        self.assertEqual(child.wait(timeout=5), -signal.SIGTERM)
        results = record.unit_end("a", [result("a")])
        self.assertIn("engine.step-stalled", [item.rule for entry in results for item in entry.findings])
        self.assertIn("stall-kill", [item["kind"] for item in record.log.events()])

    def test_descendants_reads_the_process_tree(self):
        child = subprocess.Popen(["sleep", "30"])
        self.addCleanup(child.kill)
        self.assertIn(child.pid, recorder_module.descendants(os.getpid()))


def stalled_rules(case, base):
    """Funkcja odtwarza przebieg czasu przypadku korpusu na zapisie z zegarem testu i zwraca reguły ustaleń jednostki po jej zakończeniu."""
    _name, stall, kill, timeline = case
    clock, ticks = Clock(), {"value": None}
    record = recorder_module.Recorder(runs.RunLog.create(base), {}, stall_seconds=stall, kill_seconds=kill, clock=clock,
                                      cpu=lambda: {} if ticks["value"] is None else {ABSENT_PID: ticks["value"]})
    record.plan(["unit"])
    record.unit_start("unit")
    for moment, value in timeline:
        clock.value = moment
        if value == "touch":
            record._touch()
            continue
        ticks["value"] = value
        record.check()
    return [item.rule for entry in record.unit_end("unit", [result("unit")]) for item in entry.findings]


class StallCorpus(Base):
    pass


for _case in STALL_BUGS:
    setattr(StallCorpus, f"test_bug_{_case[0].replace('-', '_')}", (lambda case: lambda self: self.assertIn("engine.step-stalled", stalled_rules(case, self.base)))(_case))
for _case in STALL_GOODS:
    setattr(StallCorpus, f"test_ok_{_case[0].replace('-', '_')}", (lambda case: lambda self: self.assertNotIn("engine.step-stalled", stalled_rules(case, self.base)))(_case))


class Commands(Base, support.Repository):
    def setUp(self):
        Base.setUp(self)
        support.Repository.setUp(self)
        self.write("src/app.py", "VALUE = 1\n")
        git(self.root, "commit", "-q", "-m", "chore: start")

    def run_cli(self, *argv):
        """Uruchamia polecenie z przechwyconym wyjściem i zwraca kod wyjścia; jednostki działają po kolei, bo testy zatrzymują przebieg po pierwszej z nich."""
        with settings.override({settings.PREFIX + "JOBS": "1"}):
            return quiet(cli.main, ["--path", self.root, *argv])[0]

    def test_status_from_another_process(self):
        self.assertEqual(self.run_cli("--areas", "conflicts,whitespace"), 0)
        environment = {**os.environ, "PYTHONPATH": SOURCE}
        done = subprocess.run([sys.executable, "-m", "danaco_git_test.cli", "status", "--json"], capture_output=True, text=True, env=environment, check=True)
        data = json.loads(done.stdout)
        self.assertEqual((data["status"], data["units"]), ("passed", "2/2"))

    def test_no_run_log_writes_nothing(self):
        self.assertEqual(self.run_cli("--areas", "conflicts", "--no-run-log"), 0)
        self.assertEqual(runs.list_ids(), [])

    def stop_after_first_unit(self):
        """Uruchamia przebieg dwóch jednostek z prośbą o zatrzymanie zapisaną po pierwszej i zwraca kod wyjścia oraz dziennik."""
        original = recorder_module.Recorder.unit_end

        def ending(record, unit, results):
            """Kończy jednostkę i zapisuje prośbę o zatrzymanie."""
            record.log.request_stop()
            return original(record, unit, results)

        with mock.patch.object(recorder_module.Recorder, "unit_end", ending):
            code = self.run_cli("--areas", "conflicts,whitespace")
        return code, runs.RunLog.open("")

    def test_stop_gives_partial_report_and_resume_runs_the_rest(self):
        code, log = self.stop_after_first_unit()
        self.assertEqual(code, cli.STOPPED_EXIT_CODE)
        self.assertEqual((log.state()["status"], log.state()["units"]["pending"]), ("stopped", ["whitespace"]))
        self.assertTrue(log.report()["partial"])
        self.assertEqual(quiet(run_commands.main, ["resume", log.id])[0], 0)
        plans = [item for item in log.events() if item["kind"] == "plan"]
        self.assertEqual((plans[-1]["units"], plans[-1]["carried"]), (["whitespace"], ["conflicts"]))
        self.assertEqual([entry["area"] for entry in log.report()["results"]], ["conflicts", "whitespace"])
        self.assertEqual(log.state()["status"], "passed")

    def test_resume_after_a_change_runs_every_unit(self):
        _, log = self.stop_after_first_unit()
        self.write("src/app.py", "VALUE = 2\n")
        self.assertEqual(quiet(run_commands.main, ["resume", log.id])[0], 0)
        self.assertIn("inputs-changed", [item["kind"] for item in log.events()])
        self.assertEqual([item for item in log.events() if item["kind"] == "plan"][-1]["units"], ["conflicts", "whitespace"])

    def test_resume_of_a_finished_run_is_refused(self):
        self.run_cli("--areas", "conflicts")
        self.assertEqual(quiet(run_commands.main, ["resume", runs.list_ids()[0]])[0], 2)

    def test_results_and_runs_listing(self):
        self.write("src/b.py", "<<<<<<< ours\na\n=======\nb\n>>>>>>> theirs\n")
        self.assertEqual(self.run_cli("--areas", "conflicts"), 1)
        code, output = quiet(run_commands.main, ["results", "", "--json"])
        self.assertEqual((code, {item["rule"] for item in json.loads(output)}), (0, {"conflict.marker"}))
        self.assertIn("failed", quiet(run_commands.main, ["runs"])[1])

    def test_snapshot_tests_the_commit_and_not_the_edited_tree(self):
        self.write("src/app.py", "<<<<<<< ours\na\n=======\nb\n>>>>>>> theirs\n", add=False)
        self.assertEqual(self.run_cli("--areas", "conflicts", "--snapshot"), 0)
        self.assertEqual(self.run_cli("--areas", "conflicts"), 1)
        worktrees = subprocess.run(["git", "-C", self.root, "worktree", "list"], capture_output=True, text=True, check=True).stdout
        self.assertEqual(len(worktrees.strip().splitlines()), 1)

    def test_snapshot_needs_the_run_log(self):
        self.assertEqual(self.run_cli("--areas", "conflicts", "--snapshot", "--no-run-log"), 2)

    def test_commit_during_the_run_requeues_only_done_units(self):
        original = recorder_module.Recorder.unit_end
        committed = []

        def ending(record, unit, results):
            """Kończy jednostkę, a po pierwszej zatwierdza w repozytorium plik ze znacznikami konfliktu."""
            if not committed:
                self.write("src/b.py", "<<<<<<< ours\na\n=======\nb\n>>>>>>> theirs\n")
                git(self.root, "commit", "-q", "-m", "chore: add b")
                committed.append(unit)
            return original(record, unit, results)

        with mock.patch.object(recorder_module.Recorder, "unit_end", ending):
            code = self.run_cli("--areas", "conflicts,whitespace", "--follow-commits")
        log = runs.RunLog.open("")
        commits = [item for item in log.events() if item["kind"] == "commit"]
        self.assertEqual((code, commits[0]["requeued"], commits[0]["changed"]), (1, ["conflicts"], ["src/b.py"]))
        self.assertEqual([item["unit"] for item in log.events() if item["kind"] == "unit-start"], ["conflicts", "whitespace", "conflicts"])
        self.assertEqual(log.state()["findings"]["by_rule"], {"conflict.marker": 3, "whitespace.diff-check": 3})
        self.assertEqual(log.state()["commit"], subprocess.run(["git", "-C", self.root, "rev-parse", "HEAD"], capture_output=True, text=True, check=True).stdout.strip())

    def test_affected_units_follow_the_ecosystems_of_the_area(self):
        python_area = type("Area", (), {"ecosystems": ("python",)})()
        any_area = type("Area", (), {"ecosystems": ()})()
        self.assertEqual([follow.affected(python_area, ["a.go"]), follow.affected(python_area, ["src/a.py"]), follow.affected(python_area, ["x/pyproject.toml"])],
                         [False, True, True])
        self.assertEqual([follow.affected(any_area, ["a.go"]), follow.affected(any_area, [])], [True, False])

    def test_stop_of_a_finished_run_changes_nothing(self):
        self.run_cli("--areas", "conflicts")
        log = runs.RunLog.open("")
        self.assertEqual(quiet(run_commands.main, ["stop", log.id])[0], 0)
        self.assertFalse(log.stop_requested())


if __name__ == "__main__":
    unittest.main()

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
