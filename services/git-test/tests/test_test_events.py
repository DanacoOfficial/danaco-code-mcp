# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/git-test/tests/test_test_events.py
# Responsibility:   Tests of live single-test results: the tests.jsonl counter, the go and cargo line readers, line streaming, the pytest plugin and the vitest reporter.
# Dependencies:     services/git-test/src/danaco_git_test/test_events.py, services/git-test/src/danaco_git_test/plugins, services/git-test/src/danaco_git_test/recorder.py
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Testy wyniku każdego testu na żywo: licznik pliku `tests.jsonl` (rekordy planned, result, summary, wiersze niepełne i uszkodzone), czytniki wierszy
`go test -json` i `cargo test`, przekazywanie wierszy programu w chwili wypisania, plugin pytest (także z pytest-xdist), reporter vitest, stan `tests`
zapisu przebiegu i przebieg obszaru `tests` z dziennikiem."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest

HERE = os.path.dirname(os.path.realpath(__file__))
sys.dont_write_bytecode = True
import support  # noqa: F401
from danaco_git_test import cli, recorder as recorder_module, runs, settings, test_events  # noqa: E402
from danaco_git_test.providers import ProviderError  # noqa: E402
from danaco_git_test.techniques import compat  # noqa: E402
from test_runs import git, quiet  # noqa: E402

PYTEST_PROJECT = {
    "tests/test_sample.py": "import pytest\n\n\ndef test_one():\n    assert 1 + 1 == 2\n\n\ndef test_two():\n    assert 2 * 2 == 5\n\n\n"
                            "@pytest.mark.skip(reason='pominięty')\ndef test_three():\n    assert True\n\n\ndef test_four():\n    assert 'a' in 'abc'\n",
}
NEXTEST_LINES = [
    '{"type":"suite","event":"started","test_count":3,"nextest":{"crate":"nx","test_binary":"nx","kind":"lib"}}',
    '{"type":"test","event":"started","name":"nx::nx$tests::ok"}',
    '{"type":"test","event":"ok","name":"nx::nx$tests::ok","exec_time":0.001}',
    '{"type":"test","event":"failed","name":"nx::nx$tests::bad","exec_time":0.001,"stdout":"panicked"}',
    '{"type":"test","event":"ignored","name":"nx::nx$tests::slow"}',
    'niepoprawny wiersz',
    '{"type":"suite","event":"failed","passed":1,"failed":1,"ignored":1}',
]
GO_LINES = [
    '{"Action":"run","Package":"example/a","Test":"TestOne"}',
    '{"Action":"pass","Package":"example/a","Test":"TestOne","Elapsed":0}',
    '{"Action":"fail","Package":"example/a","Test":"TestTwo","Elapsed":0}',
    '{"Action":"pass","Package":"example/a","Test":"TestTwo/sub","Elapsed":0}',
    '{"Action":"skip","Package":"example/a","Test":"TestThree","Elapsed":0}',
    '{"Action":"output","Package":"example/a","Output":"ok"}',
    "nie JSON",
]
CARGO_LINES = [
    "running 3 tests", "...", "test result: FAILED. 2 passed; 1 failed; 0 ignored; 0 measured; 0 filtered out; finished in 0.00s",
    "running 1 test", ".", "test result: ok. 0 passed; 0 failed; 1 ignored; 0 measured; 0 filtered out; finished in 0.00s",
]


def records(path):
    """Funkcja zwraca rekordy pliku zdarzeń testów."""
    with open(path, encoding="utf-8") as stream:
        return [json.loads(line) for line in stream]


class Tally(unittest.TestCase):
    """Klasa Tally sprawdza licznik pliku zdarzeń testów."""

    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.path = os.path.join(self.directory.name, "tests.jsonl")

    def append(self, text):
        with open(self.path, "a", encoding="utf-8") as stream:
            stream.write(text)

    def test_counts_planned_results_and_summaries(self):
        tally = test_events.TestTally(self.path)
        self.assertEqual(tally.poll(), [])
        self.append('{"kind":"planned","source":"a","count":4}\n{"kind":"planned","source":"a","count":3}\n{"kind":"planned","source":"b","count":2}\n'
                    '{"kind":"result","source":"a","test":"t1","outcome":"passed"}\n{"kind":"result","source":"a","test":"t2","outcome":"failed"}\n'
                    '{"kind":"summary","source":"b","passed":1,"failed":0,"skipped":1}\n')
        failures = tally.poll()
        self.assertEqual([item["test"] for item in failures], ["t2"])
        self.assertEqual(tally.snapshot(), {"planned": 6, "done": 4, "passed": 2, "failed": 1, "skipped": 1, "failed_names": ["t2"]})

    def test_incomplete_and_broken_lines(self):
        tally = test_events.TestTally(self.path)
        self.append('{"kind":"result","source":"a","test":"t1","outcome":"passed"}\nnie JSON\n[1]\n{"kind":"result","source":"a","test":"t2",')
        tally.poll()
        self.assertEqual(tally.snapshot()["done"], 1)
        self.append('"outcome":"failed"}\n')
        self.assertEqual([item["test"] for item in tally.poll()], ["t2"])
        self.assertEqual(tally.snapshot()["done"], 2)

    def test_skip_existing_and_unknown_outcome(self):
        self.append('{"kind":"result","source":"a","test":"old","outcome":"passed"}\n')
        tally = test_events.TestTally(self.path, skip_existing=True)
        self.append('{"kind":"result","source":"a","test":"new","outcome":"xfail"}\n{"kind":"result","source":"a","test":"new","outcome":"skipped"}\n')
        tally.poll()
        self.assertEqual(tally.snapshot()["done"], 1)
        self.assertEqual(tally.snapshot()["skipped"], 1)

    def test_failed_names_keep_the_last(self):
        tally = test_events.TestTally(self.path)
        self.append("".join(json.dumps({"kind": "result", "source": "a", "test": f"t{index}", "outcome": "failed"}) + "\n" for index in range(30)))
        tally.poll()
        self.assertEqual(tally.snapshot()["failed_names"], [f"t{index}" for index in range(10, 30)])


class Readers(unittest.TestCase):
    """Klasa Readers sprawdza czytniki wierszy go i cargo oraz opcje pytest i vitest."""

    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.path = os.path.join(self.directory.name, "tests.jsonl")

    def test_outside_a_run_nothing_is_added(self):
        environment = {"PYTHONPATH": "/x"}
        self.assertIsNone(test_events.go_reader("go:."))
        self.assertIsNone(test_events.cargo_reader("cargo:."))
        self.assertEqual(test_events.pytest_environment(environment), [])
        self.assertEqual(environment, {"PYTHONPATH": "/x"})
        self.assertEqual(test_events.vitest_options(), [])
        self.assertNotIn(settings.TEST_EVENTS_VARIABLE, settings.child_environment())

    def test_go_reader_counts_top_level_tests(self):
        with settings.collect_test_events(self.path):
            reader = test_events.go_reader("go:.")
            for line in GO_LINES:
                reader(line + "\n")
        self.assertEqual([(item["test"], item["outcome"]) for item in records(self.path)],
                         [("example/a.TestOne", "passed"), ("example/a.TestTwo", "failed"), ("example/a.TestThree", "skipped")])

    def test_cargo_reader_counts_binaries(self):
        with settings.collect_test_events(self.path):
            reader = test_events.cargo_reader("cargo:.")
            for line in CARGO_LINES:
                reader(line + "\n")
        tally = test_events.TestTally(self.path)
        tally.poll()
        self.assertEqual(tally.snapshot(), {"planned": 4, "done": 4, "passed": 2, "failed": 1, "skipped": 1, "failed_names": []})

    def test_nextest_reader_counts_tests_of_each_binary(self):
        self.assertIsNone(test_events.nextest_reader("nextest:."))
        with settings.collect_test_events(self.path):
            reader = test_events.nextest_reader("nextest:.")
            for line in NEXTEST_LINES:
                reader(line + "\n")
        self.assertEqual([(item["kind"], item.get("count"), item.get("outcome")) for item in records(self.path)],
                         [("planned", 3, None), ("result", None, "passed"), ("result", None, "failed"), ("result", None, "skipped")])
        tally = test_events.TestTally(self.path)
        tally.poll()
        self.assertEqual({key: tally.snapshot()[key] for key in ("planned", "passed", "failed", "skipped")}, {"planned": 3, "passed": 1, "failed": 1, "skipped": 1})

    def test_options_inside_a_run(self):
        environment = {}
        with settings.collect_test_events(self.path), settings.override({"PYTHONPATH": "/project/src"}):
            self.assertEqual(test_events.pytest_environment(environment), ["-p", test_events.PYTEST_PLUGIN])
            self.assertEqual(test_events.vitest_options(), [f"--reporter={test_events.VITEST_REPORTER}"])
            self.assertEqual(settings.child_environment()[settings.TEST_EVENTS_VARIABLE], self.path)
        self.assertEqual(environment["PYTHONPATH"], test_events.PLUGIN_DIRECTORY + os.pathsep + "/project/src")


class Streaming(unittest.TestCase):
    """Klasa Streaming sprawdza, że wiersze programu trafiają do czytnika w chwili wypisania."""

    def test_lines_arrive_before_the_program_ends(self):
        seen = []
        script = "import sys, time\nfor index in range(3):\n    print(index, flush=True)\n    time.sleep(0.2)\nprint('błąd', file=sys.stderr)\n"
        started = time.monotonic()
        code, output, errors = compat.run_tool([sys.executable, "-c", script], HERE, 30, on_line=lambda line: seen.append((line.strip(), time.monotonic() - started)))
        self.assertEqual((code, output, errors.strip()), (0, "0\n1\n2\n", "błąd"))
        self.assertEqual([text for text, _moment in seen], ["0", "1", "2"])
        self.assertLess(seen[0][1], seen[2][1] - 0.3)

    def test_timeout_is_an_error(self):
        with self.assertRaises(ProviderError):
            compat.run_tool([sys.executable, "-c", "import time; print('a', flush=True); time.sleep(30)"], HERE, 1, on_line=lambda line: None)


class Plugins(support.Repository):
    """Klasa Plugins sprawdza, że plugin pytest i reporter vitest zapisują liczbę testów i wynik każdego testu."""

    def setUp(self):
        super().setUp()
        self.path = os.path.join(self.directory.name, "tests.jsonl")
        for name, text in PYTEST_PROJECT.items():
            self.write(name, text)

    def run_pytest(self, *extra):
        environment = {**os.environ, settings.TEST_EVENTS_VARIABLE: self.path, "PYTHONDONTWRITEBYTECODE": "1"}
        environment["PYTHONPATH"] = test_events.PLUGIN_DIRECTORY
        subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "-p", test_events.PYTEST_PLUGIN, *extra, "tests"],
                       cwd=self.root, env=environment, capture_output=True, check=False)
        tally = test_events.TestTally(self.path)
        tally.poll()
        return tally.snapshot()

    def test_pytest_plugin(self):
        snapshot = self.run_pytest()
        self.assertEqual((snapshot["planned"], snapshot["passed"], snapshot["failed"], snapshot["skipped"]), (4, 2, 1, 1))
        self.assertEqual(snapshot["failed_names"], ["tests/test_sample.py::test_two"])

    @unittest.skipUnless(subprocess.run([sys.executable, "-c", "import xdist"], capture_output=True).returncode == 0, "brak pytest-xdist")
    def test_pytest_plugin_with_xdist(self):
        snapshot = self.run_pytest("-n", "2")
        self.assertEqual((snapshot["planned"], snapshot["done"], snapshot["failed"]), (4, 4, 1))

    @unittest.skipUnless(shutil.which("vitest"), "brak programu vitest")
    def test_vitest_reporter(self):
        self.write("package.json", '{"name": "probe", "type": "module"}\n')
        self.write("src/sum.test.js", "import { expect, it } from 'vitest';\n\nit('adds', () => { expect(1 + 1).toBe(2); });\nit('fails', () => { expect(1).toBe(2); });\n"
                                      "it.skip('skipped', () => {});\n")
        environment = {**os.environ, settings.TEST_EVENTS_VARIABLE: self.path}
        subprocess.run(["vitest", "run", f"--reporter={test_events.VITEST_REPORTER}", "--root", self.root], cwd=self.root, env=environment, capture_output=True,
                       check=False, timeout=180)
        tally = test_events.TestTally(self.path)
        tally.poll()
        snapshot = tally.snapshot()
        self.assertEqual((snapshot["planned"], snapshot["passed"], snapshot["failed"], snapshot["skipped"]), (3, 1, 1, 1))
        self.assertEqual(snapshot["failed_names"], ["fails"])


class RunState(support.Repository):
    """Klasa RunState sprawdza stan `tests` zapisu przebiegu i przebieg obszaru `tests` z dziennikiem."""

    def test_recorder_reads_results_live(self):
        log = runs.RunLog.create()
        lines = []
        record = recorder_module.Recorder(log, {"root": "/r", "commit": "c"}, progress=lines.append, cpu=lambda: {})
        record.plan(["tests"])
        record.unit_start("tests")
        test_events.write(log.path("tests.jsonl"), {"kind": "planned", "source": "a", "count": 2})
        test_events.write(log.path("tests.jsonl"), {"kind": "result", "source": "a", "test": "t1", "outcome": "failed"})
        record.check()
        self.assertEqual(record.state["tests"]["failed_names"], ["t1"])
        self.assertEqual([(item["unit"], item["test"]) for item in log.events() if item["kind"] == "test-result"], [("tests", "t1")])
        self.assertIn("testy 1/2 (niezaliczone 1)", recorder_module.progress_line(record.state))

    def test_progress_line_without_tests(self):
        self.assertNotIn("testy", recorder_module.progress_line({"id": "x", "units": {"done": 1, "total": 2}, "tests": {"planned": 0, "done": 0}}))

    def test_tests_area_reports_every_test(self):
        for name, text in PYTEST_PROJECT.items():
            self.write(name, text)
        git(self.root, "commit", "-q", "-m", "start")
        code = quiet(cli.main, ["--path", self.root, "--scope", "full", "--areas", "tests"])[0]
        self.assertEqual(code, 1)
        log = next(item for item in map(runs.RunLog.open, runs.list_ids()) if item.state().get("root") == self.root)
        tests = log.state()["tests"]
        self.assertEqual((tests["planned"], tests["passed"], tests["failed"], tests["skipped"]), (4, 2, 1, 1))
        self.assertEqual([item["test"] for item in log.events() if item["kind"] == "test-result"], ["tests/test_sample.py::test_two"])


if __name__ == "__main__":
    unittest.main()

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
