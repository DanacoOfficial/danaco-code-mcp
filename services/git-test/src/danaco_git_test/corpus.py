# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/git-test/src/danaco_git_test/corpus.py
# Responsibility:   Corpus harness: every injected defect must be found at the marked place and the fixed variant must be clean; generic for all areas.
# Dependencies:     danaco_git_test/engine.py
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Korpus wstrzykniętych błędów dla dowolnego obszaru. Układ: corpus/<obszar>/<przypadek>/{case.json, bug/, fixed/}. Plik case.json ma pola `expect` (lista obiektów rule i path,
opcjonalnie line), `config` (sekcja areas.<id> konfiguracji repozytorium), `scope` (domyślnie full) i `requires` (programy). Wariant bug musi dać ustalenie reguły w pliku i w wierszu
ze znacznikiem BUG (albo w wierszu `line`), wariant fixed nie może dać żadnego ustalenia. Brak programu daje pominięcie z napisem „niesprawdzone”, nigdy zaliczenie."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import tempfile

from danaco_git_test import engine, sandbox
from danaco_git_test.providers import ProgramMissing
from danaco_git_test.settings import Settings, override

MARKER = "BUG"
CORPUS_ROOT = os.path.join(os.path.dirname(os.path.realpath(__file__)), "corpus")


class CaseSkipped(Exception):
    """Wyjątek CaseSkipped: przypadek jest niesprawdzony (brak programu albo zależności środowiska); nie jest zaliczeniem."""


def case_directories(root: str = CORPUS_ROOT) -> list[str]:
    """Zwraca katalogi przypadków (z plikiem case.json) w stałej kolejności."""
    return sorted(directory for directory, _, names in os.walk(root) if "case.json" in names)


def marker_line(path: str) -> int:
    """Zwraca numer pierwszego wiersza pliku ze znacznikiem błędu."""
    with open(path, encoding="utf-8") as stream:
        for number, line in enumerate(stream, 1):
            if MARKER in line:
                return number
    raise AssertionError(f"brak znacznika {MARKER} w {path}")


def run_variant(case: str, variant: str, spec: dict, area: str) -> list:
    """Kopiuje wariant do tymczasowego repozytorium git, uruchamia obszar biblioteką i zwraca wszystkie ustalenia; katalog przebiegu jest usuwany."""
    with tempfile.TemporaryDirectory(prefix="corpus-run-") as scratch:
        root = os.path.join(scratch, "repository")
        shutil.copytree(os.path.join(case, variant), root)
        config = {"areas": {area: spec.get("config", {})}}
        os.makedirs(os.path.join(root, ".github"), exist_ok=True)
        with open(os.path.join(root, ".github", "git-test.json"), "w", encoding="utf-8") as stream:
            json.dump(config, stream)
        for command in (["init", "-q"], ["add", "-A"]):
            subprocess.run(["git", "-C", root, *command], check=True, capture_output=True)
        os.makedirs(os.path.join(scratch, "work"))
        base = Settings.from_environment()
        settings = Settings(**{**base.__dict__, "workdir": os.path.join(scratch, "work")})
        temporary = os.path.join(scratch, "tmp")
        os.makedirs(temporary)
        try:
            with override({name: temporary for name in ("TMPDIR", "TEMP", "TMP")}):
                report = engine.run(root, scope=spec.get("scope", "full"), areas=[area], settings=settings)
        except ProgramMissing as error:
            raise CaseSkipped(f"niesprawdzone: {error}") from None
        # Reguła tests.leaves-no-files należy do przebiegu, nie do obszaru przypadku; repozytorium przypadku nie ma .gitignore, a programy testów zostawiają w nim
        # pliki takie jak Cargo.lock, więc korpus porównuje wyłącznie ustalenia obszaru, a regułę sprawdza test_sandbox.py.
        findings = [item for result in report.results for item in result.findings if item.rule != sandbox.RULE]
        missing = [result for result in report.results if result.status == "missing"]
        if missing:
            raise CaseSkipped("niesprawdzone: " + (missing[0].detail[0] if missing[0].detail else "brak programu"))
        return findings


def check_case(case: str) -> None:
    """Sprawdza przypadek: ustalenie w miejscu znacznika w wariancie bug i brak ustaleń w wariancie fixed; błąd to AssertionError, pominięcie to CaseSkipped."""
    with open(os.path.join(case, "case.json"), encoding="utf-8") as stream:
        spec = json.load(stream)
    area = spec.get("area") or os.path.basename(os.path.dirname(case))
    bug = run_variant(case, "bug", spec, area)
    fixed = run_variant(case, "fixed", spec, area)
    for expected in spec["expect"]:
        line = expected.get("line") or marker_line(os.path.join(case, "bug", expected["path"]))
        matches = [item for item in bug if item.rule.startswith(expected["rule"]) and item.path == expected["path"] and item.line == line]
        if not matches:
            listing = "\n".join("  " + item.render() for item in bug) or "  (brak ustaleń)"
            raise AssertionError(f"wariant bug: brak ustalenia {expected['rule']} w {expected['path']}:{line}; ustalenia:\n{listing}")
    if fixed:
        raise AssertionError("wariant fixed ma ustalenia:\n" + "\n".join("  " + item.render() for item in fixed))

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
