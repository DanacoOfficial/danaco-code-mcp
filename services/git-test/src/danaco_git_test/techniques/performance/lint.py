#!/usr/bin/env python3
# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/git-test/src/danaco_git_test/techniques/performance/lint.py
# Responsibility:   Performance linters: the PERF rules of ruff for Python and prealloc for Go (clippy perf of Rust runs in the deep static analysis).
# Dependencies:     ruff, prealloc (programs of the catalog), services/git-test/src/danaco_git_test/area.py, services/git-test/src/danaco_git_test/finding.py
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Lintery wydajności. Python: reguły `PERF` programu `ruff` (odpowiedniki reguł perflint: PERF101, PERF102, PERF203, PERF401, PERF402) dla plików śledzonych `.py` poza testami;
program jest w katalogu programów, więc jego brak daje ustalenie środowiskowe `environment.performance-linter`. Go: `prealloc` (propozycje prealokacji wycinków w pętlach) dla
każdego modułu; program nie należy do katalogu programów, więc kontrola Go jest uruchamiana tylko wtedy, gdy program jest dostępny lokalnie albo skonfigurowano dostawcę zdalnego.
Rust: grupa `clippy::perf` wchodzi do analizy statycznej głębokiej, więc nie jest tu powtarzana. Każde zgłoszenie daje ustalenie `performance.linter` z miejscem i treścią
komunikatu; programy zmieniają pola `ruff_command` i `prealloc_command` sekcji `areas.performance`."""
from __future__ import annotations

import os
import re

from danaco_git_test.area import AreaContext
from danaco_git_test.finding import Finding
from danaco_git_test.providers import ProgramMissing

RUFF_ROW = re.compile(r"^(?P<path>[^:\n]+\.py):(?P<line>\d+):(?P<column>\d+): (?P<code>PERF\d+) (?:\[\*\] )?(?P<message>.*)$", re.MULTILINE)
PREALLOC_ROW = re.compile(r"^(?P<path>[^:\s]+\.go):(?P<line>\d+)(?::(?P<column>\d+))?:? (?P<message>.+)$", re.MULTILINE)


def python_findings(ctx: AreaContext, configuration: dict) -> list[Finding]:
    """Funkcja uruchamia reguły PERF programu ruff i zwraca ustalenia dla plików Pythona (poza testami); brak plików daje pustą listę."""
    names = [name for name in ctx.all_files if name.endswith(".py") and "test" not in os.path.basename(name) and "/tests/" not in name]
    if not names:
        return []
    command = list(configuration.get("ruff_command", ["ruff"]))
    done = ctx.run_program(command[0], [*command[1:], "check", "--select", "PERF", "--no-fix", "--no-cache", "--force-exclude", "--output-format", "concise", *names])
    return [Finding("performance.linter", match.group("path"), int(match.group("line")), int(match.group("column")), f"ruff {match.group('code')}: {match.group('message')}",
                    "Zastosuj zalecenie lintera wydajności (usuń zbędną konwersję, zastąp pętlę wyrażeniem listowym, użyj właściwego iteratora).", "performance", "python")
            for match in RUFF_ROW.finditer(done.stdout)]


def go_findings(ctx: AreaContext, configuration: dict) -> list[Finding]:
    """Funkcja uruchamia prealloc w każdym katalogu z plikiem go.mod i zwraca ustalenia o wycinkach, które warto prealokować (bez programu zwraca pustą listę)."""
    command = list(configuration.get("prealloc_command", ["prealloc"]))
    if not (ctx.providers.locate(command[0]) or ctx.providers.remote is not None):
        return []
    found: list[Finding] = []
    for module in sorted(os.path.dirname(name) or "." for name in ctx.all_files if os.path.basename(name) == "go.mod"):
        done = ctx.run_program(command[0], [*command[1:], "./..."], cwd=os.path.join(ctx.root, module))
        prefix = "" if module == "." else module + "/"
        found += [Finding("performance.linter", prefix + match.group("path").removeprefix("./"), int(match.group("line")), int(match.group("column") or 1), f"prealloc: {match.group('message')}",
                          "Prealokuj wycinek z `make([]T, 0, n)`, gdy rozmiar jest znany przed pętlą.", "performance", "go") for match in PREALLOC_ROW.finditer(done.stdout + done.stderr)]
    return found


def findings(ctx: AreaContext, configuration: dict) -> list[Finding]:
    """Funkcja zwraca ustalenia linterów wydajności; brak programu lintera daje ustalenie środowiskowe `environment.performance-linter`, a nie pominięcie."""
    found: list[Finding] = []
    for check in (python_findings, go_findings):
        try:
            found += check(ctx, configuration)
        except ProgramMissing as error:
            found.append(Finding("environment.performance-linter", ".", 1, 1, f"linter wydajności jest niesprawdzony: {error}"))
    return found

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
