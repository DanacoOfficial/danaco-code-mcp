#!/usr/bin/env python3
# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/git-test/tests/test_performance_area.py
# Responsibility:   Corpus of the performance area: bundle budgets, benchmark regression and performance linters.
# Dependencies:     services/git-test/src/danaco_git_test/areas/performance.py, services/git-test/tests/support.py
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Korpus obszaru `performance`. Paczki to pliki o losowej, nieściśliwej treści (rozmiar w KB po gzip jest równy rozmiarowi pliku). Programy `go`, `cargo`, `pytest`, `pylint` i
`prealloc` zastępują skrypty, które wypisują zapisany wynik; przypadek benchmarku to krotka (wartości bazowe, wynik `go`, wynik `cargo`, raport pytest-benchmark albo None)."""
import json
import os
import random
import subprocess
import unittest

import support
from danaco_git_test.area import AreaContext
from danaco_git_test.areas.performance import Performance
from danaco_git_test.providers import LocalProvider, ProviderChain

GO = "BenchmarkParse-8   1000   {} ns/op\nPASS\n"
CRITERION = "parse/small          time:   [{0} {1} {2}]\n"
PYTHON_REPORT = {"benchmarks": [{"name": "test_parse", "stats": {"mean": 3e-06}}]}
BUNDLE_BUGS = (({"dist/app.js": 400}, {}), ({"build/static/main.js": 350}, {}), ({"dist/style.css": 150}, {}), ({"dist/app.js": 20}, {"bundle_budgets": [{"glob": "dist/**/*.js", "max_kb": 10}]}),
               ({"dist/a.js": 10, "dist/b.js": 320}, {}))
BUNDLE_OKS = (({"dist/app.js": 250}, {}), ({"dist/style.css": 90}, {}), ({"src/app.js": 900}, {}))
REGRESSION_BUGS = (({"go:BenchmarkParse": 1000}, GO.format(1300), "", None), ({"go:BenchmarkParse": 1000}, GO.format(1101), "", None),
                   ({"rust:parse/small": 450}, "", CRITERION.format("500.00 ns", "520.00 ns", "540.00 ns"), None),
                   ({"rust:parse/small": 1000}, "", CRITERION.format("1.4000 µs", "1.5000 µs", "1.6000 µs"), None), ({"python:test_parse": 2000}, "", "", PYTHON_REPORT))
REGRESSION_OKS = (({"go:BenchmarkParse": 1000}, GO.format(1050), "", None), ({"go:BenchmarkParse": 1000}, GO.format(900), "", None),
                  ({"rust:parse/small": 450}, "", CRITERION.format("440.00 ns", "452.00 ns", "460.00 ns"), None))
MISSING_BUGS = (({"go:BenchmarkGone": 1000}, GO.format(1000), "", None), ({"rust:gone": 450}, "", CRITERION.format("1.0 ns", "1.0 ns", "1.0 ns"), None),
                ({"python:test_gone": 2000}, "", "", PYTHON_REPORT), ({"go:BenchmarkParse": 1000}, "", "", None), ({"go:BenchmarkParse": 1000, "go:BenchmarkOld": 5}, GO.format(1000), "", None))
MISSING_OKS = (({"go:BenchmarkParse": 1000}, GO.format(1000), "", None), ({"python:test_parse": 3000}, "", "", PYTHON_REPORT), ({}, GO.format(1000), "", None))
LINT_BUGS = (({"a.py": "x = 1\n"}, "a.py:3:5: PERF401 Use a list comprehension to create a transformed list\n", ""),
             ({"a.py": "x = 1\n"}, "a.py:10:9: PERF203 `try`-`except` within a loop incurs performance overhead\n", ""),
             ({"go.mod": "module x\n", "a.go": "package x\n"}, "", "a.go:12 Consider preallocating `out`\n"),
             ({"go.mod": "module x\n", "a.go": "package x\n"}, "", "./pkg/b.go:7:2: Consider preallocating `x`\n"),
             ({"a.py": "x = 1\n", "go.mod": "module x\n"}, "a.py:1:1: PERF101 [*] Do not cast an iterable to `list` before iterating over it\n", "c.go:3 Consider preallocating `y`\n"))
LINT_OKS = (({"a.py": "x = 1\n"}, "", ""), ({"go.mod": "module x\n", "a.go": "package x\n"}, "", ""), ({"README.md": "x\n"}, "a.py:3:4: PERF401 x\n", "a.go:1 x\n"))
TOOL_PYTEST = ('#!/usr/bin/env python3\nimport os, shutil, sys\nsource = os.path.join(os.path.dirname(os.path.abspath(__file__)), "bench.json")\n'
               'targets = [a.split("=", 1)[1] for a in sys.argv if a.startswith("--benchmark-json=")]\nif targets and os.path.exists(source):\n    shutil.copy(source, targets[0])\n')


class PerformanceCorpus(support.Repository):
    """Klasa PerformanceCorpus uruchamia obszar performance na repozytorium z programami zastępczymi."""

    def analyze(self, files: dict, config: dict | None = None, tools: dict | None = None, report: dict | None = None) -> list:
        """Metoda zapisuje pliki i programy zastępcze (nazwa programu na wynik) i zwraca ustalenia obszaru."""
        bin_directory = os.path.join(self.directory.name, "bin")
        for name, output in (tools or {}).items():
            support.write_tool(bin_directory, name, output, 0)
        if report is not None:
            os.makedirs(bin_directory, exist_ok=True)
            with open(os.path.join(bin_directory, "bench.json"), "w", encoding="utf-8") as stream:
                json.dump(report, stream)
            with open(os.path.join(bin_directory, "pytest"), "w", encoding="utf-8") as stream:
                stream.write(TOOL_PYTEST)
            os.chmod(os.path.join(bin_directory, "pytest"), 0o755)
        for name, content in files.items():
            path = self.write(name, content) if isinstance(content, str) else self.binary(name, content)
            self.assertTrue(os.path.exists(path))
        names = subprocess.run(["git", "-C", self.root, "ls-files"], capture_output=True, text=True, check=True).stdout.split()
        context = AreaContext(self.root, "full", "check", names, {"areas": {"performance": config or {}}}, self.settings, ProviderChain(LocalProvider([bin_directory])), self.directory.name, all_files=names)
        return Performance().analyze(context)

    def binary(self, name: str, kilobytes: int) -> str:
        """Metoda zapisuje plik o nieściśliwej treści wskazanego rozmiaru (poza indeksem git, jak plik zbudowany) i zwraca jego ścieżkę."""
        path = os.path.join(self.root, name)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as stream:
            stream.write(random.Random(7).randbytes(kilobytes * 1024))
        return path

    def baseline(self, values: dict) -> dict:
        """Metoda zwraca pliki repozytorium z plikiem wartości bazowych benchmarków."""
        return {"benchmarks/baseline.json": json.dumps(values, indent=2) + "\n"}

    def benchmark_findings(self, case: tuple, rule: str) -> list:
        """Metoda uruchamia przypadek benchmarku i zwraca ustalenia jednej reguły."""
        values, go, cargo, report = case
        found = self.analyze(self.baseline(values), tools={"go": go, "cargo": cargo}, report=report)
        return [item for item in found if item.rule == rule]

    def check_rule(self, rule: str, cases: tuple, bug: bool) -> None:
        """Metoda sprawdza, że każdy przypadek reguły daje (bug) albo nie daje (poprawny) ustalenia reguły z miejscem i zaleceniem."""
        for case in cases:
            found = [item for item in self.run_case(rule, case) if item.rule == rule]
            if bug:
                self.assertTrue(found and all(item.path and item.line >= 1 and item.expected for item in found), (rule, case))
            else:
                self.assertEqual([], found, (rule, case))
            self.setUp()

    def run_case(self, rule: str, case: tuple) -> list:
        """Metoda uruchamia przypadek tabeli odpowiedni dla reguły."""
        if rule == "performance.bundle-budget":
            return self.analyze(case[0], case[1])
        if rule == "performance.linter":
            files, python, go = case
            return self.analyze(files, tools={"ruff": python, "prealloc": go})
        return self.benchmark_findings(case, rule)

    def test_oversized_bundles_are_reported(self) -> None:
        self.check_rule("performance.bundle-budget", BUNDLE_BUGS, True)

    def test_bundles_within_the_budget_are_not_reported(self) -> None:
        self.check_rule("performance.bundle-budget", BUNDLE_OKS, False)

    def test_slower_benchmarks_are_reported(self) -> None:
        self.check_rule("performance.benchmark-regression", REGRESSION_BUGS, True)

    def test_benchmarks_within_the_tolerance_are_not_reported(self) -> None:
        self.check_rule("performance.benchmark-regression", REGRESSION_OKS, False)

    def test_baseline_entries_without_a_result_are_reported(self) -> None:
        self.check_rule("performance.benchmark-missing", MISSING_BUGS, True)

    def test_baseline_entries_with_a_result_are_not_reported_as_missing(self) -> None:
        self.check_rule("performance.benchmark-missing", MISSING_OKS, False)

    def test_linter_findings_are_reported_with_the_place(self) -> None:
        self.check_rule("performance.linter", LINT_BUGS, True)

    def test_clean_linter_output_is_not_reported(self) -> None:
        self.check_rule("performance.linter", LINT_OKS, False)

    def test_regression_message_gives_both_values_and_the_percentage(self) -> None:
        found = self.benchmark_findings(REGRESSION_BUGS[0], "performance.benchmark-regression")
        self.assertIn("1300 ns zamiast 1000 ns (+30.0%", found[0].message)
        self.assertEqual(("benchmarks/baseline.json", 2), (found[0].path, found[0].line))

    def test_regression_tolerance_is_configurable(self) -> None:
        files = self.baseline({"go:BenchmarkParse": 1000})
        found = self.analyze(files, {"regression_percent": 50}, {"go": GO.format(1300), "cargo": ""})
        self.assertEqual([], [item for item in found if item.rule == "performance.benchmark-regression"])

    def test_repository_without_a_baseline_runs_no_benchmark(self) -> None:
        self.assertEqual([], self.analyze({"README.md": "x\n"}, tools={"go": GO.format(99999), "cargo": ""}))

    def test_go_linter_is_optional_and_the_fix_marker_is_stripped(self) -> None:
        self.assertEqual([], self.analyze({"go.mod": "module x\n", "a.go": "package x\n"}))
        found = self.analyze({"a.py": "x = 1\n"}, tools={"ruff": LINT_BUGS[4][1], "prealloc": ""})
        self.assertEqual(["Do not cast an iterable to `list` before iterating over it"], [item.message.split(": ", 1)[1] for item in found])

    def test_missing_python_linter_is_environmental_not_a_pass(self) -> None:
        found = self.analyze({"a.py": "x = 1\n"}, config={"ruff_command": ["danaco-no-such-linter"]})
        self.assertEqual(["environment.performance-linter"], [item.rule for item in found])


if __name__ == "__main__":
    unittest.main()

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
