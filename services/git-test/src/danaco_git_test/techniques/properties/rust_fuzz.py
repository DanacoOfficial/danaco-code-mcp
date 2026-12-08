#!/usr/bin/env python3
# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/git-test/src/danaco_git_test/techniques/properties/rust_fuzz.py
# Responsibility:   Rust fuzzing: runs the cargo-fuzz targets of the repository with a time limit and reports crashes with the saved reproducing input.
# Dependencies:     cargo, cargo-fuzz (programs of the catalog), services/git-test/src/danaco_git_test/techniques/detect_rust.py, services/git-test/src/danaco_git_test/techniques/compat.py
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Fuzzing Rust dla obszaru `properties`: cele `cargo fuzz` z katalogu `fuzz/fuzz_targets/<cel>.rs` projektu Cargo. Każdy cel działa `fuzz_seconds` sekund (domyślnie 5)
na łańcuchu narzędzi `fuzz_toolchain` (domyślnie `nightly`, którego wymaga cargo-fuzz). Awaria (kod 77) daje ustalenie `properties.fuzz-crash` z miejscem paniki i ścieżką
pliku z wejściem odtwarzającym, który zapisuje cargo-fuzz w `fuzz/artifacts/<cel>/`. Testy właściwości proptest są zwykłymi testami i wykonuje je obszar `tests`."""
from __future__ import annotations

import os
import re

from danaco_git_test.techniques import detect_rust
from danaco_git_test.techniques.compat import Finding, ToolFailure, need, relative, run_tool

ECOSYSTEM = "rust"
TARGET_FILE = re.compile(r"^(?P<project>.*?)/?fuzz/fuzz_targets/(?P<name>[^/]+)\.rs$")
ARTIFACT = re.compile(r"Failing input:\s+(?P<path>\S+)")
CRASH_CODE = 77
DEFAULT_SECONDS = 5


def fuzz_targets(names: list[str]) -> list[tuple[str, str]]:
    """Funkcja zwraca cele cargo-fuzz jako pary (katalog projektu, nazwa celu); katalog projektu to katalog z podkatalogiem `fuzz`."""
    found = []
    for name in sorted(names):
        match = TARGET_FILE.match(name)
        if match:
            found.append((match.group("project") or ".", match.group("name")))
    return found


def crash_finding(root: str, project: str, target: str, output: str) -> Finding:
    """Funkcja zwraca ustalenie o awarii celu: miejsce paniki, komunikat i wejście odtwarzające zapisane przez cargo-fuzz."""
    panic = detect_rust.PANIC.search(output)
    artifact = ARTIFACT.search(output)
    fallback = f"{project}/fuzz/fuzz_targets/{target}.rs".lstrip("./")
    if panic:
        candidates = [relative(root, os.path.normpath(os.path.join(root, project, *parts, panic.group("path")))) for parts in ((), ("fuzz",))]
        path = next((item for item in candidates if os.path.isfile(os.path.join(root, item))), candidates[0])
        line, column, reason = int(panic.group("line")), int(panic.group("column")), panic.group("message")
    else:
        path, line, column, reason = fallback, 1, 1, "proces fuzzujący zakończył się awarią"
    where = f" Wejście zapisane w {artifact.group('path')}." if artifact else ""
    reproduction = f"cargo +nightly fuzz run {target} {artifact.group('path')}" if artifact else ""
    return Finding("properties.fuzz-crash", path, line, column, f"fuzzing celu {target} znalazł awarię: {reason}.{where}",
                   "Obsłuż taki przypadek (zwróć błąd zamiast paniki) albo ogranicz wejście celu.", "properties", ECOSYSTEM, reproduction=reproduction)


def analyze(root: str, names: list[str], config: dict, workdir: str) -> list[Finding]:
    """Funkcja uruchamia cele cargo-fuzz z limitem czasu i zwraca ustalenia o awariach; brak celów daje pustą listę, a brak cargo-fuzz ProgramMissing."""
    items = fuzz_targets(names)
    if not items:
        return []
    need("cargo-fuzz")
    toolchain = str(config.get("fuzz_toolchain", "nightly"))
    seconds = int(config.get("fuzz_seconds", DEFAULT_SECONDS))
    found: list[Finding] = []
    for project, target in items:
        arguments = [need("cargo"), f"+{toolchain}", "fuzz", "run", target, "--", f"-max_total_time={seconds}"]
        code, output, errors = run_tool(arguments, os.path.join(root, project), int(config.get("fuzz_timeout", 900)), detect_rust.cargo_environment(workdir))
        if code == CRASH_CODE:
            found.append(crash_finding(root, project, target, errors + "\n" + output))
        elif code != 0:
            raise ToolFailure(f"cargo fuzz run {target} zakończył się kodem {code}: {(errors or output).strip()[-200:]}")
    return found

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
