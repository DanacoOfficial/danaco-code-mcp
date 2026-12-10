# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/git-test/tests/test_speed.py
# Responsibility:   Tests of speed: the persistent build cache (location, tool directories, pruning) and parallel units (limit, order, stop, requeue, run log).
# Dependencies:     services/git-test/src/danaco_git_test/cache.py, services/git-test/src/danaco_git_test/scheduler.py, services/git-test/src/danaco_git_test/engine.py
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Testy szybkości: położenie trwałej pamięci podręcznej (zmienna, katalog `build/` projektu, XDG, wspólna dla drzew roboczych), katalogi narzędzi
w bloku `using` i poza nim, przycinanie najdawniej używanych podkatalogów (także plików tylko do odczytu), równoległe jednostki (limit, kolejność
wyników, zatrzymanie, ponowienie po commicie), zapis przebiegu kilku jednostek naraz i liczba jednostek w trybie fix."""
import os
import stat
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.realpath(__file__))
sys.dont_write_bytecode = True
import support  # noqa: F401
from danaco_git_test import budget, cache, cli, engine, recorder as recorder_module, runs, scheduler, settings  # noqa: E402
from danaco_git_test.finding import OK, AreaResult  # noqa: E402
from danaco_git_test.report import Report  # noqa: E402
from danaco_git_test.techniques import detect_go, detect_rust  # noqa: E402
from test_runs import git  # noqa: E402


# Przypadki korpusu reguły engine.budget-exceeded podają nazwę, poziom, zakres, czas przebiegu w sekundach i nadpisania zmiennych budżetu.
BUDGET_BUGS = [
    ("pre-commit-over", "pre-commit", "staged", 31, {}),
    ("pre-push-over", "pre-push", "changed", 181, {}),
    ("full-over", "full", "full", 901, {}),
    ("release-over", "release", "release", 2701, {}),
    ("scope-without-level", "", "full", 1000, {}),
    ("lowered-budget", "full", "full", 61, {"BUDGET_FULL_SECONDS": "60"}),
]
BUDGET_GOODS = [
    ("pre-commit-under", "pre-commit", "staged", 29, {}),
    ("exactly-at-budget", "pre-push", "changed", 180, {}),
    ("disabled", "full", "full", 99999, {"BUDGET_FULL_SECONDS": "0"}),
    ("raised-budget", "release", "release", 3000, {"BUDGET_RELEASE_SECONDS": "3600"}),
]


def budget_rules(case):
    """Funkcja zwraca reguły kroku budżetu dla przypadku korpusu (pusta lista, gdy budżet nie został przekroczony)."""
    _name, level, scope, seconds, overrides = case
    steps = [AreaResult("tests", "testy python", OK, seconds * 0.7, [], []), AreaResult("conflicts", "konflikty", OK, seconds * 0.1, [], [])]
    with settings.override({settings.PREFIX + name: value for name, value in overrides.items()}):
        step = budget.check(level, Report("/r", scope, "check", steps, float(seconds)))
    return [] if step is None else [item.rule for item in step.findings]


class BudgetCorpus(unittest.TestCase):
    """Klasa BudgetCorpus sprawdza korpus reguły engine.budget-exceeded i krok budżetu w raporcie polecenia."""

    def test_step_is_informative_and_lists_slowest_steps(self):
        report = Report("/r", "staged", "check", [AreaResult("tests", "testy python", OK, 40.0, [], []), AreaResult("tests", "tests.leaves-no-files", OK, 45.0, [], [])], 45.0)
        with mock.patch("sys.stderr"):
            cli.add_budget_step("pre-commit", report)
        self.assertTrue(report.succeeded(True))
        self.assertEqual(report.results[-1].area, "engine")
        self.assertIn("tests: testy python 40 s", report.results[-1].findings[0].message)
        self.assertNotIn("tests.leaves-no-files", report.results[-1].findings[0].message)


for _case in BUDGET_BUGS:
    setattr(BudgetCorpus, f"test_bug_{_case[0].replace('-', '_')}", (lambda case: lambda self: self.assertEqual(budget_rules(case), ["engine.budget-exceeded"]))(_case))
for _case in BUDGET_GOODS:
    setattr(BudgetCorpus, f"test_ok_{_case[0].replace('-', '_')}", (lambda case: lambda self: self.assertEqual(budget_rules(case), []))(_case))


class Area:
    """Klasa Area jest obszarem próbnym harmonogramu z czasem trwania i rozszerzeniami plików wejścia."""

    def __init__(self, identifier, seconds=0.0, extensions=()):
        """Tworzy obszar `identifier` trwający `seconds` sekund."""
        self.id, self.seconds, self.extensions = identifier, seconds, extensions
        self.ecosystems = ()


def sleeper(log):
    """Funkcja zwraca wykonawcę obszaru, który czeka czas obszaru i zapisuje chwile startu i końca w `log`."""
    def run_one(area):
        log.append(("start", area.id, time.monotonic()))
        time.sleep(area.seconds)
        log.append(("end", area.id, time.monotonic()))
        return [AreaResult(area.id, area.id, OK, area.seconds, [], [])]
    return run_one


class Location(unittest.TestCase):
    """Klasa Location sprawdza położenie pamięci podręcznej repozytorium."""

    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.project = os.path.realpath(self.directory.name)
        self.root = os.path.join(self.project, "repository")
        os.makedirs(self.root)
        subprocess.run(["git", "-C", self.root, "init", "-q"], check=True)
        git(self.root, "commit", "-q", "--allow-empty", "-m", "start")

    def test_configured_directory_has_a_key_per_repository(self):
        with settings.override({settings.PREFIX + "CACHE_DIR": "/cache"}):
            first = cache.cache_root(self.root)
        self.assertTrue(first.startswith("/cache/repository-"))
        self.assertEqual(len(os.path.basename(first)), len("repository-") + 12)

    def test_project_build_directory_and_worktrees_share_it(self):
        os.makedirs(os.path.join(self.project, "build"))
        worktree = os.path.join(self.project, "worktrees", "branch")
        git(self.root, "worktree", "add", "-q", "-b", "branch", worktree)
        with settings.override({settings.PREFIX + "CACHE_DIR": ""}):
            self.assertEqual(cache.cache_root(self.root), os.path.join(self.project, "build", "git-test"))
            self.assertEqual(cache.cache_root(worktree), os.path.join(self.project, "build", "git-test"))

    def test_without_build_directory_the_user_cache_is_used(self):
        with settings.override({settings.PREFIX + "CACHE_DIR": "", "XDG_CACHE_HOME": "/xdg"}):
            self.assertTrue(cache.cache_root(self.root).startswith("/xdg/danaco-git-test/repository-"))


class Directories(unittest.TestCase):
    """Klasa Directories sprawdza katalogi narzędzi i przycinanie pamięci."""

    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(cache.remove_tree, self.directory.name)
        self.base = os.path.join(self.directory.name, "cache")

    def test_outside_using_the_fallback_is_returned(self):
        self.assertEqual(cache.path("cargo-target", "/run/cargo-target"), "/run/cargo-target")
        self.assertEqual(detect_rust.cargo_environment("/run")["CARGO_TARGET_DIR"], "/run/cargo-target")
        self.assertEqual(detect_go.go_environment("/run")["GOCACHE"], "/run/gocache")

    def test_tool_directories_inside_using(self):
        root = tempfile.mkdtemp(dir=self.directory.name)
        subprocess.run(["git", "-C", root, "init", "-q"], check=True)
        with settings.override({settings.PREFIX + "CACHE_DIR": self.base}), cache.using(root) as base:
            target = detect_rust.cargo_environment("/run")["CARGO_TARGET_DIR"]
            go = detect_go.go_environment("/run")
        self.assertEqual(target, os.path.join(base, "cargo-target"))
        self.assertEqual((go["GOCACHE"], go["GOMODCACHE"]), (os.path.join(base, "gocache"), os.path.join(base, "gomod")))
        self.assertTrue(os.path.isdir(target))

    def make(self, name, size, moment):
        path = os.path.join(self.base, name)
        os.makedirs(os.path.join(path, "sub"), exist_ok=True)
        with open(os.path.join(path, "sub", "data"), "wb") as stream:
            stream.write(b"x" * size)
        os.utime(path, (moment, moment))
        return path

    def test_prune_removes_least_recently_used(self):
        self.make("old", 400, 1000)
        self.make("middle", 400, 2000)
        self.make("new", 400, 3000)
        self.assertEqual(cache.prune(self.base, 900), ["old"])
        self.assertEqual(sorted(os.listdir(self.base)), ["middle", "new"])
        self.assertEqual(cache.prune(self.base, 900), [])
        self.assertEqual(cache.prune(os.path.join(self.base, "absent"), 1), [])

    def test_prune_removes_read_only_trees(self):
        path = self.make("gomod", 100, 1000)
        self.make("gocache", 100, 2000)
        os.chmod(os.path.join(path, "sub", "data"), stat.S_IRUSR)
        os.chmod(os.path.join(path, "sub"), stat.S_IRUSR | stat.S_IXUSR)
        self.assertEqual(cache.prune(self.base, 150), ["gomod"])
        self.assertFalse(os.path.exists(path))

    def cargo_unit(self, profile, crate, unit_hash, size, moment):
        """Tworzy jednostkę kompilacji Cargo (wpisy .fingerprint, deps i build o wspólnym skrócie) o podanym rozmiarze i chwili użycia."""
        paths = [os.path.join(profile, ".fingerprint", f"{crate}-{unit_hash}"), os.path.join(profile, "build", f"{crate}-{unit_hash}")]
        for path in paths:
            os.makedirs(path, exist_ok=True)
            with open(os.path.join(path, "data"), "wb") as stream:
                stream.write(b"x" * (size // 4))
        os.makedirs(os.path.join(profile, "deps"), exist_ok=True)
        for suffix in (".rlib", ".rmeta"):
            with open(os.path.join(profile, "deps", f"lib{crate}-{unit_hash}{suffix}"), "wb") as stream:
                stream.write(b"x" * (size // 4))
        for path in [*paths, *(os.path.join(path, "data") for path in paths), *(os.path.join(profile, "deps", f"lib{crate}-{unit_hash}{suffix}") for suffix in (".rlib", ".rmeta"))]:
            os.utime(path, (moment, moment))

    def test_cargo_build_directory_is_pruned_unit_by_unit(self):
        target = os.path.join(self.base, "cargo-target")
        debug = os.path.join(target, "debug")
        self.cargo_unit(debug, "old", "a" * 16, 400, 1000)
        self.cargo_unit(debug, "new", "b" * 16, 400, 3000)
        self.cargo_unit(os.path.join(target, "x86_64-unknown-linux-musl", "release"), "cross", "c" * 16, 400, 2000)
        session = os.path.join(debug, "incremental", "old-1x2y3z")
        os.makedirs(session)
        with open(os.path.join(session, "query-cache.bin"), "wb") as stream:
            stream.write(b"x" * 400)
        os.utime(os.path.join(session, "query-cache.bin"), (500, 500))
        self.make("gocache", 400, 2500)
        names = {unit.name for unit in cache.cache_units(self.base)}
        self.assertEqual(names, {"gocache", "cargo-target/debug/incremental/old-1x2y3z", f"cargo-target/debug/{'a' * 16}", f"cargo-target/debug/{'b' * 16}",
                                 f"cargo-target/x86_64-unknown-linux-musl/release/{'c' * 16}"})
        removed = cache.prune(self.base, 900)
        self.assertEqual(removed, ["cargo-target/debug/incremental/old-1x2y3z", f"cargo-target/debug/{'a' * 16}", f"cargo-target/x86_64-unknown-linux-musl/release/{'c' * 16}"])
        self.assertTrue(os.path.isdir(os.path.join(debug, ".fingerprint", f"new-{'b' * 16}")))
        self.assertFalse(os.path.exists(os.path.join(debug, "deps", f"libold-{'a' * 16}.rlib")))
        self.assertFalse(os.path.exists(os.path.join(debug, "build", f"old-{'a' * 16}")))
        self.assertTrue(os.path.isdir(os.path.join(self.base, "gocache")))

    def test_units_used_in_the_current_run_are_kept(self):
        debug = os.path.join(self.base, "cargo-target", "debug")
        self.cargo_unit(debug, "old", "a" * 16, 400, 1000)
        self.cargo_unit(debug, "used", "b" * 16, 400, 5000)
        self.assertEqual(cache.prune(self.base, 1, keep_after=4000), [f"cargo-target/debug/{'a' * 16}"])
        self.assertTrue(os.path.isdir(os.path.join(debug, ".fingerprint", f"used-{'b' * 16}")))

    def test_limit_comes_from_the_variable_then_from_the_project(self):
        with settings.override({settings.PREFIX + "CACHE_MAX_GB": ""}):
            self.assertEqual(cache.limit_bytes(150), 150 * cache.GIGABYTE)
            for invalid in (None, "150", True, 0, 200000):
                self.assertEqual(cache.limit_bytes(invalid), cache.DEFAULT_MAX_GB * cache.GIGABYTE)
        with settings.override({settings.PREFIX + "CACHE_MAX_GB": "7"}):
            self.assertEqual(cache.limit_bytes(150), 7 * cache.GIGABYTE)


class CargoTargetDirectory(unittest.TestCase):
    """Klasa CargoTargetDirectory sprawdza katalog budowy ustawiony przez konfigurację Cargo projektu (build.target-dir)."""

    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.project = os.path.join(self.directory.name, "workspace", "project")
        os.makedirs(os.path.join(self.project, "crates", "core"))
        self.home = os.path.join(self.directory.name, "cargo-home")
        os.makedirs(self.home)
        override = settings.override({"CARGO_HOME": self.home})
        override.__enter__()
        self.addCleanup(override.__exit__, None, None, None)

    def configure(self, directory, text, name="config.toml"):
        os.makedirs(os.path.join(directory, ".cargo"), exist_ok=True)
        with open(os.path.join(directory, ".cargo", name), "w", encoding="utf-8") as stream:
            stream.write(text)

    def test_without_configuration_the_cache_directory_is_used(self):
        self.assertEqual(detect_rust.project_target_directory(self.project), "")
        self.assertEqual(detect_rust.cargo_environment("/run", self.project)["CARGO_TARGET_DIR"], "/run/cargo-target")

    def test_relative_directory_of_a_parent_configuration(self):
        self.configure(os.path.dirname(self.project), "[build]\ntarget-dir = \"shared-target\"\n")
        expected = os.path.join(os.path.dirname(self.project), "shared-target")
        self.assertEqual(detect_rust.project_target_directory(os.path.join(self.project, "crates", "core")), expected)
        self.assertEqual(detect_rust.cargo_environment("/run", self.project)["CARGO_TARGET_DIR"], expected)

    def test_nearest_configuration_wins_and_absolute_paths_stay(self):
        self.configure(os.path.dirname(self.project), "[build]\ntarget-dir = \"shared-target\"\n")
        self.configure(self.project, "[build]\ntarget-dir = \"/opt/cargo/nurt\"\n")
        self.assertEqual(detect_rust.project_target_directory(self.project), "/opt/cargo/nurt")

    def test_file_without_extension_is_read_first(self):
        self.configure(self.project, "[build]\ntarget-dir = \"from-toml\"\n")
        self.configure(self.project, "[build]\njobs = 4\n", name="config")
        self.assertEqual(detect_rust.project_target_directory(self.project), "")

    def test_configuration_of_cargo_home(self):
        with open(os.path.join(self.home, "config.toml"), "w", encoding="utf-8") as stream:
            stream.write("[build]\ntarget-dir = \"global-target\"\n")
        self.assertEqual(detect_rust.project_target_directory(self.project), os.path.join(self.directory.name, "global-target"))

    def test_invalid_configuration_is_ignored(self):
        self.configure(self.project, "[build\ntarget-dir = 1\n")
        self.assertEqual(detect_rust.project_target_directory(self.project), "")
        self.configure(self.project, "[build]\ntarget-dir = 1\n")
        self.assertEqual(detect_rust.project_target_directory(self.project), "")


class Parallel(unittest.TestCase):
    """Klasa Parallel sprawdza harmonogram jednostek: limit, kolejność wyników, zatrzymanie i ponowienie po commicie."""

    def test_units_overlap_up_to_the_limit(self):
        log, results = [], []
        areas = [Area(name, 0.3) for name in ("a", "b", "c", "d")]
        started = time.monotonic()
        scheduler.Scheduler(sleeper(log), results, None, None, 2).run(areas)
        self.assertLess(time.monotonic() - started, 1.0)
        running, peak = 0, 0
        for kind, _name, _moment in sorted(log, key=lambda item: (item[2], item[0] == "start")):
            running += 1 if kind == "start" else -1
            peak = max(peak, running)
        self.assertEqual(peak, 2)
        self.assertEqual([result.area for result in results], ["a", "b", "c", "d"])

    def test_results_follow_the_plan_order(self):
        results = []
        scheduler.Scheduler(sleeper([]), results, None, None, 3).run([Area("slow", 0.3), Area("fast", 0.0), Area("middle", 0.1)])
        self.assertEqual([result.area for result in results], ["slow", "fast", "middle"])

    def test_one_job_runs_in_sequence(self):
        log = []
        scheduler.Scheduler(sleeper(log), [], None, None, 1).run([Area("a", 0.05), Area("b", 0.05)])
        self.assertEqual([(kind, name) for kind, name, _moment in log], [("start", "a"), ("end", "a"), ("start", "b"), ("end", "b")])

    def test_context_variables_reach_the_threads(self):
        seen = []

        def run_one(area):
            seen.append(settings.test_events_file())
            return []
        with settings.collect_test_events("/run/tests.jsonl"):
            scheduler.Scheduler(run_one, [], None, None, 2).run([Area("a"), Area("b")])
        self.assertEqual(seen, ["/run/tests.jsonl", "/run/tests.jsonl"])

    def test_stop_lets_running_units_finish(self):
        log, results = [], []
        record = recorder_module.Recorder(runs.RunLog.create(), {}, cpu=lambda: {})
        record.plan(["a", "b", "c"])
        original = record.unit_start

        def start_and_stop(unit):
            original(unit)
            if unit == "b":
                record.log.request_stop()
        record.unit_start = start_and_stop
        scheduler.Scheduler(sleeper(log), results, record, None, 2).run([Area("a", 0.1), Area("b", 0.1), Area("c", 0.1)])
        self.assertEqual([result.area for result in results], ["a", "b"])
        self.assertEqual(record.state["units"]["pending"], ["c"])

    def test_commit_requeues_affected_done_units(self):
        results, changes = [], [["src/a.py"], None, None, None]
        areas = [Area("python", 0.0, (".py",)), Area("go", 0.0, (".go",))]
        areas[0].ecosystems = areas[1].ecosystems = ("x",)
        log = []
        with mock.patch.object(scheduler.follow, "affected", lambda area, changed: any(name.endswith(area.extensions) for name in changed)):
            scheduler.Scheduler(sleeper(log), results, None, lambda: changes.pop(0) if changes else None, 1).run(areas)
        self.assertEqual([name for kind, name, _moment in log if kind == "start"], ["python", "go", "python"])
        self.assertEqual([result.area for result in results], ["python", "go"])


class RunLogOfParallelUnits(unittest.TestCase):
    """Klasa RunLogOfParallelUnits sprawdza zapis przebiegu kilku jednostek naraz."""

    def test_current_lists_running_units_and_kill_marks_all(self):
        clock = {"value": 0.0}
        record = recorder_module.Recorder(runs.RunLog.create(), {}, stall_seconds=5, kill_seconds=10, cpu=lambda: {}, clock=lambda: clock["value"])
        record.plan(["a", "b"])
        record.unit_start("a")
        record.unit_start("b")
        self.assertEqual(record.state["current"]["units"], ["a", "b"])
        clock["value"] = 11.0
        record.check()
        first = record.unit_end("a", [])
        self.assertEqual(record.state["current"]["units"], ["b"])
        second = record.unit_end("b", [])
        self.assertEqual([item.findings[0].rule for item in first + second], ["engine.step-stalled", "engine.step-stalled"])
        self.assertEqual(record.state["current"], {})
        self.assertEqual([item["kind"] for item in record.log.events()].count("stall-kill"), 1)


class Jobs(support.Repository):
    """Klasa Jobs sprawdza liczbę jednostek naraz i katalogi robocze obszarów."""

    def test_fix_mode_runs_one_unit(self):
        self.assertEqual(engine.jobs_for("fix", 8), 1)
        self.assertEqual(engine.jobs_for("check", 3), 3)
        with settings.override({settings.PREFIX + "JOBS": "5"}):
            self.assertEqual(engine.jobs_for("check", None), 5)

    def test_parallel_run_gives_the_sequential_report(self):
        self.write("src/a.py", "x = 1 \n")
        self.write("src/b.py", "<<<<<<< ours\na\n=======\nb\n>>>>>>> theirs\n")
        git(self.root, "commit", "-q", "-m", "start")
        reports = [engine.run(self.root, scope="full", areas=["conflicts", "whitespace", "config"], settings=self.settings, jobs=jobs) for jobs in (1, 3)]
        self.assertEqual(*[[(result.area, result.status, [item.rule for item in result.findings]) for result in report.results] for report in reports])

    def test_each_area_has_its_own_workdir(self):
        seen = {}

        class Probe:
            scopes = ("full",)

            def __init__(self, identifier):
                self.id, self.title = identifier, identifier

            def run(self, context):
                seen[self.id] = context.workdir
                return []
        with mock.patch.object(engine.registry, "select", lambda areas, scope: [Probe("one"), Probe("two")]):
            engine.run(self.root, scope="full", settings=self.settings, jobs=2)
        self.assertEqual({name: os.path.basename(path) for name, path in seen.items()}, {"one": "one", "two": "two"})
        self.assertNotEqual(seen["one"], seen["two"])


if __name__ == "__main__":
    unittest.main()

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
