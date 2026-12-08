#!/usr/bin/env python3
# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/git-test/src/danaco_git_test/techniques/performance/benchmarks.py
# Responsibility:   Regression of benchmarks (pytest-benchmark, go test -bench, criterion) against a stored baseline.
# Dependencies:     pytest, go, cargo (programs of the catalog), services/git-test/src/danaco_git_test/area.py, services/git-test/src/danaco_git_test/finding.py
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Regresja benchmarków. Wartości bazowe leżą w pliku `baseline` (sekcja `areas.performance`, domyślnie `benchmarks/baseline.json`) jako obiekt `{"<ekosystem>:<nazwa>": <ns>}`,
gdzie ekosystem to `python`, `go` albo `rust`, a wartość to średni czas jednej operacji w nanosekundach. Benchmarki uruchamiają się tylko dla ekosystemów z wpisami w pliku:
pytest-benchmark (`pytest --benchmark-only --benchmark-json`, średnia `stats.mean`), `go test -run ^$ -bench .` (kolumna `ns/op`, bez przyrostka `-N` liczby procesorów) i criterion
(`cargo bench -- --noplot`, środkowa wartość z wiersza `time: [dolna środek górna]`). Wynik wolniejszy od bazowego o więcej niż `regression_percent` (domyślnie 10) daje ustalenie
`performance.benchmark-regression` z miejscem wpisu w pliku wartości bazowych; wpis bez wyniku benchmarku daje `performance.benchmark-missing`, bo usunięty benchmark nie może
zostać zaliczony."""
from __future__ import annotations

import json
import os
import re

from danaco_git_test.area import AreaContext
from danaco_git_test.finding import Finding

BASELINE = "benchmarks/baseline.json"
DEFAULT_PERCENT = 10.0
GO_LINE = re.compile(r"^(?P<name>Benchmark\S+?)(?:-\d+)?\s+\d+\s+(?P<ns>[\d.]+) ns/op", re.MULTILINE)
CRITERION = re.compile(r"^(?P<name>\S.*?)\s+time:\s+\[[\d.]+ \S+ (?P<value>[\d.]+) (?P<unit>ns|µs|us|ms|s) [\d.]+ \S+\]", re.MULTILINE)
UNITS = {"ns": 1.0, "µs": 1e3, "us": 1e3, "ms": 1e6, "s": 1e9}


def read_baseline(ctx: AreaContext, path: str) -> dict[str, float]:
    """Funkcja zwraca wartości bazowe z pliku (pusty słownik, gdy pliku nie ma albo nie jest obiektem JSON z liczbami)."""
    if not os.path.isfile(ctx.path(path)):
        return {}
    try:
        data = json.loads(ctx.read(path))
    except json.JSONDecodeError:
        return {}
    return {name: float(value) for name, value in data.items() if isinstance(value, (int, float))} if isinstance(data, dict) else {}


def python_results(ctx: AreaContext) -> dict[str, float]:
    """Funkcja uruchamia pytest-benchmark i zwraca średnie czasy w nanosekundach (nazwa testu na wynik)."""
    report = os.path.join(ctx.workdir, "benchmark.json")
    ctx.run_program("pytest", ["--benchmark-only", f"--benchmark-json={report}", "-q", "-p", "no:cacheprovider"])
    if not os.path.isfile(report):
        return {}
    with open(report, encoding="utf-8") as stream:
        return {f"python:{item['name']}": float(item["stats"]["mean"]) * 1e9 for item in json.load(stream).get("benchmarks", [])}


def go_results(ctx: AreaContext) -> dict[str, float]:
    """Funkcja uruchamia `go test -bench` i zwraca czasy jednej operacji w nanosekundach."""
    done = ctx.run_program("go", ["test", "-run", "^$", "-bench", ".", "-benchtime", "200ms", "./..."])
    return {f"go:{match.group('name')}": float(match.group("ns")) for match in GO_LINE.finditer(done.stdout)}


def rust_results(ctx: AreaContext) -> dict[str, float]:
    """Funkcja uruchamia benchmarki criterion i zwraca środkowe czasy w nanosekundach."""
    done = ctx.run_program("cargo", ["bench", "--", "--noplot"])
    return {f"rust:{match.group('name')}": float(match.group("value")) * UNITS[match.group("unit")] for match in CRITERION.finditer(done.stdout)}


def line_of(text: str, name: str) -> int:
    """Funkcja zwraca numer wiersza pliku wartości bazowych z wpisem o podanej nazwie (1, gdy go nie znaleziono)."""
    for number, line in enumerate(text.splitlines(), 1):
        if f'"{name}"' in line:
            return number
    return 1


def findings(ctx: AreaContext, configuration: dict) -> list[Finding]:
    """Funkcja zwraca ustalenia o regresji i brakujących benchmarkach względem wartości bazowych; repozytorium bez pliku wartości bazowych nie daje ustaleń."""
    path = str(configuration.get("baseline", BASELINE))
    baseline = read_baseline(ctx, path)
    if not baseline:
        return []
    percent = float(configuration.get("regression_percent", DEFAULT_PERCENT))
    current: dict[str, float] = {}
    for ecosystem, run in (("python", python_results), ("go", go_results), ("rust", rust_results)):
        if any(name.startswith(ecosystem + ":") for name in baseline):
            current.update(run(ctx))
    text = ctx.read(path)
    found = []
    for name, expected in sorted(baseline.items()):
        if name not in current:
            found.append(Finding("performance.benchmark-missing", path, line_of(text, name), 1, f"benchmark {name} ma wartość bazową, ale nie dał wyniku (usunięty, przemianowany albo niezbudowany).",
                                 "Przywróć benchmark albo usuń jego wpis z pliku wartości bazowych.", "performance"))
        elif expected > 0 and current[name] > expected * (1 + percent / 100):
            found.append(Finding("performance.benchmark-regression", path, line_of(text, name), 1,
                                 f"benchmark {name}: {current[name]:.0f} ns zamiast {expected:.0f} ns (+{(current[name] / expected - 1) * 100:.1f}%, dopuszczalne +{percent:g}%).",
                                 "Usuń przyczynę spowolnienia albo świadomie zaktualizuj wartość bazową.", "performance"))
    return found

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
