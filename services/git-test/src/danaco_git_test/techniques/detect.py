#!/usr/bin/env python3
# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/git-test/src/danaco_git_test/techniques/detect.py
# Responsibility:   Detection of ecosystems of a repository and dispatch of the techniques of deep defect detection to the ecosystem modules.
# Dependencies:     services/git-test/src/danaco_git_test/techniques/detect_python.py, detect_js.py, detect_go.py, detect_rust.py, detect_rust_race.py, detect_sql.py, findings.py
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Dyspozytor technik wykrywania błędów: rozpoznaje ekosystemy repozytorium po plikach i wywołuje technikę (analiza statyczna głęboka, testy, testy-wydmuszki,
współbieżność, testy niestabilne, mutacje) w module ekosystemu. Technika, której ekosystem nie obsługuje, zgłasza NotSupported i jest w wyniku niesprawdzona."""
from __future__ import annotations

import os
import subprocess
from collections.abc import Callable

from danaco_git_test.techniques import detect_go
from danaco_git_test.techniques import detect_js
from danaco_git_test.techniques import detect_python
from danaco_git_test.techniques import detect_rust
from danaco_git_test.techniques import detect_rust_race
from danaco_git_test.techniques import detect_sql
from danaco_git_test.techniques import rules
from danaco_git_test.techniques.contracts import checks as contract_checks
from danaco_git_test.techniques.dependencies import checks as dependency_checks
from danaco_git_test.techniques.migrations import checks as migration_checks
from danaco_git_test.techniques.headers import checks as header_checks
from danaco_git_test.techniques.names import checks as name_checks
from danaco_git_test.techniques.properties import checks as property_checks
from danaco_git_test.techniques.compat import TOOLING_PREFIXES, Finding

TECHNIQUES = ("static-deep", "tests", "hollow", "race", "flaky", "mutation", "rules", "migrations", "dependencies", "names", "headers", "contracts", "properties")
ECOSYSTEMS = ("python", "typescript", "go", "rust", "sql")
EXTENSIONS = {"python": (".py",), "typescript": (".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs", ".mts", ".cts"), "go": (".go",), "rust": (".rs",), "sql": (".sql",)}
DEFAULT_FLAKY_REPEATS = 3


class NotSupported(Exception):
    """Wyjątek NotSupported oznacza technikę, której nie ma dla ekosystemu: wynik jest niesprawdzony, a nie zaliczony."""


def tracked(root: str) -> list[str]:
    """Funkcja zwraca pliki śledzone przez git i nowe nieignorowane, bez korpusu błędów weryfikacji."""
    done = subprocess.run(["git", "-C", root, "ls-files", "-z", "--cached", "--others", "--exclude-standard"], capture_output=True, text=True, check=False)
    return [name for name in done.stdout.split("\0") if name and "/corpus/" not in name and "node_modules/" not in name and not name.startswith(TOOLING_PREFIXES)]


def detect_ecosystems(root: str, files: list[str] | None = None) -> list[str]:
    """Funkcja zwraca ekosystemy obecne w repozytorium (albo w podanych plikach) w stałej kolejności."""
    names = files if files is not None else tracked(root)
    return [ecosystem for ecosystem in ECOSYSTEMS if any(name.endswith(EXTENSIONS[ecosystem]) for name in names)]


def _javascript_projects(root: str) -> list[str]:
    """Funkcja zwraca katalogi z package.json, pod którymi leżą pliki testów."""
    names = tracked(root)
    tests = [name for name in names if detect_js.is_test_path(name) and name.endswith(EXTENSIONS["typescript"])]
    directories = sorted({os.path.dirname(name) or "." for name in names if os.path.basename(name) == "package.json"})
    return [item for item in directories if any(test.startswith("" if item == "." else item + "/") for test in tests)]


def _javascript_tests(root: str, files: list[str] | None, config: dict, workdir: str) -> list[Finding]:
    found: list[Finding] = []
    for directory in _javascript_projects(root):
        found += detect_js.failed_tests(root, directory, config, workdir)
    return found


def _flaky(root: str, files: list[str] | None, config: dict, workdir: str) -> list[Finding]:
    return detect_python.flaky_tests(root, config, workdir, int(config.get("flaky_repeats", DEFAULT_FLAKY_REPEATS)))


def _rules(root: str, files: list[str] | None, config: dict, workdir: str) -> list[Finding]:
    """Funkcja wykonuje grupę reguł kodu i tekstu wskazaną w config["group"] (bez wskazania wszystkie grupy) na plikach repozytorium."""
    steps = rules.run_rules(root, config, tracked(root) if files is None else files, None, config.get("group"))
    return [item for step in steps for item in step.findings]


HANDLERS: dict[str, dict[str, Callable[..., list[Finding]]]] = {
    "static-deep": {"python": detect_python.static_deep, "typescript": detect_js.static_deep, "go": detect_go.static_deep, "rust": detect_rust.static_deep, "sql": detect_sql.static_deep},
    "tests": {"python": lambda r, f, c, w: detect_python.failed_tests(r, c, w), "typescript": _javascript_tests, "go": lambda r, f, c, w: detect_go.go_test(r, c, w, False),
              "rust": lambda r, f, c, w: detect_rust.failed_tests(r, c, w)},
    "hollow": {"python": lambda r, f, c, w: detect_python.hollow_tests(r, f), "typescript": lambda r, f, c, w: detect_js.hollow_tests(r, f),
               "go": lambda r, f, c, w: detect_go.hollow_tests(r, f), "rust": lambda r, f, c, w: detect_rust.hollow_tests(r, f)},
    "race": {"go": lambda r, f, c, w: detect_go.go_test(r, c, w, True), "rust": lambda r, f, c, w: detect_rust_race.race_tests(r, c, w)},
    "flaky": {"python": _flaky},
    "rules": {"repository": _rules},
    "dependencies": {"repository": lambda r, f, c, w: dependency_checks.analyze(r, tracked(r) if f is None else f, c, w)},
    "properties": {"repository": lambda r, f, c, w: property_checks.analyze(r, tracked(r) if f is None else f, c, w)},
    "contracts": {"repository": lambda r, f, c, w: contract_checks.analyze(r, tracked(r), c, w)},
    "headers": {"repository": lambda r, f, c, w: header_checks.analyze(r, tracked(r) if f is None else f, c, w)},
    "names": {"repository": lambda r, f, c, w: name_checks.analyze(r, tracked(r) if f is None else f, c, w)},
    "migrations": {"sql": lambda r, f, c, w: migration_checks.analyze(r, tracked(r), c, w)},
    "mutation": {"python": detect_python.surviving_mutants, "typescript": detect_js.surviving_mutants, "go": detect_go.surviving_mutants, "rust": detect_rust.surviving_mutants},
}


def analyze(technique: str, ecosystem: str, root: str, files: list[str] | None, config: dict, workdir: str) -> list[Finding]:
    """Funkcja wykonuje technikę dla ekosystemu i zwraca ustalenia; brak techniki dla ekosystemu to NotSupported, brak programu to ToolMissing."""
    handler = HANDLERS.get(technique, {}).get(ecosystem)
    if handler is None:
        raise NotSupported(f"technika {technique} nie jest obsługiwana dla ekosystemu {ecosystem}")
    return handler(root, files, config, workdir)

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
