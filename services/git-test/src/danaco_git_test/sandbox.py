# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/git-test/src/danaco_git_test/sandbox.py
# Responsibility:   Rule tests.leaves-no-files: own temporary directory of the test run and the check that tests leave no files behind.
# Dependencies:     danaco_git_test/finding.py, danaco_git_test/settings.py
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Reguła `tests.leaves-no-files`: obszary uruchamiające testy dostają własny katalog tymczasowy przebiegu (TMPDIR, TEMP i TMP programów potomnych),
a po przebiegu nie może zostać w nim, w repozytorium ani w katalogu projektu (katalog nadrzędny repozytorium o nazwie `repository`) żaden nowy plik ani katalog.

Katalog przebiegu trafia wyłącznie do środowiska programów potomnych (`settings.run_temporary_directory`), więc środowisko procesu, na przykład serwera MCP,
pozostaje bez zmian."""
from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
import time
from collections.abc import Iterator
from contextlib import contextmanager

from danaco_git_test.finding import FAIL, OK, AreaResult, Finding
from danaco_git_test.settings import child_environment, run_temporary_directory

RULE = "tests.leaves-no-files"
#: Obszary, które uruchamiają testy albo programy projektu i dlatego działają w katalogu przebiegu.
SANDBOX_AREAS = frozenset({"tests", "race", "mutation", "flaky", "migrations", "properties", "quality", "property-tests", "changed-tests", "shell-tests"})
PROJECT_DEPTH = 2
LISTED_LIMIT = 25


def untracked_files(root: str) -> set[str]:
    """Zwraca pliki nieśledzone i niezignorowane repozytorium."""
    done = subprocess.run(["git", "-C", root, "status", "--porcelain=v1", "-z", "--untracked-files=all"], capture_output=True, text=True, check=False,
                          env=child_environment(), errors="replace")
    return {name[3:] for name in done.stdout.split("\0") if name.startswith("?? ")}


def project_entries(root: str) -> set[str]:
    """Zwraca wpisy katalogu projektu poza katalogiem `repository` (do trzech poziomów); pusty zbiór, gdy repozytorium nie leży w układzie projektu."""
    if os.path.basename(root) != "repository":
        return set()
    project = os.path.dirname(root)
    found: set[str] = set()
    for directory, names, files in os.walk(project):
        depth = os.path.relpath(directory, project).count(os.sep)
        names[:] = [name for name in names if not (directory == project and name == "repository") and name not in (".git", "node_modules")]
        if depth >= PROJECT_DEPTH:
            names[:] = []
        found.update(os.path.relpath(os.path.join(directory, name), project) + "/" for name in names)
        found.update(os.path.relpath(os.path.join(directory, name), project) for name in files)
    return found


class RunSandbox:
    """Klasa RunSandbox zapisuje stan przed testami, kieruje katalog tymczasowy programów potomnych do katalogu przebiegu i porównuje stan po testach."""

    def __init__(self, root: str, parent: str | None = None, ignored: tuple[str, ...] = ()) -> None:
        """Zakłada katalog przebiegu w `parent` (albo w katalogu tymczasowym systemu) i zapisuje pliki nieśledzone projektu przed testami."""
        self.root = root
        self.directory = tempfile.mkdtemp(prefix="verify-tests-", dir=parent or None)
        self.ignored = tuple(os.path.realpath(path) for path in (self.directory, *ignored))
        self.untracked = untracked_files(root)
        self.project = self.project_entries()
        self.started = time.perf_counter()

    def project_entries(self) -> set[str]:
        """Zwraca wpisy katalogu projektu bez katalogu przebiegu i katalogów roboczych weryfikacji (gdy leżą w katalogu projektu, ich treść nie jest wynikiem testów projektu)."""
        project = os.path.dirname(self.root)
        skipped = tuple(os.path.relpath(path, project) + "/" for path in self.ignored if path.startswith(project + os.sep))
        return {entry for entry in project_entries(self.root) if not (entry + ("" if entry.endswith("/") else "/")).startswith(skipped)}

    def leaks(self) -> list[Finding]:
        """Zwraca ustalenia reguły dla wpisów pozostawionych w katalogu przebiegu, w repozytorium i w katalogu projektu."""
        found = []
        for directory, names, files in os.walk(self.directory):
            for name in sorted(names) + sorted(files):
                place = os.path.relpath(os.path.join(directory, name), self.directory) + ("/" if name in names else "")
                found.append(Finding(RULE, place, 0, 0, f"{place}: pozostało w katalogu tymczasowym przebiegu testów (TMPDIR)",
                                     "Test sprząta po sobie przez TemporaryDirectory albo addCleanup.", "tests"))
        for path in sorted(untracked_files(self.root) - self.untracked):
            found.append(Finding(RULE, path, 0, 0, f"{path}: nowy plik nieśledzony w repozytorium po przebiegu testów",
                                 "Test nie zapisuje w repozytorium, a plik tymczasowy kieruje do TMPDIR.", "tests"))
        for path in sorted(self.project_entries() - self.project):
            found.append(Finding(RULE, path, 0, 0, f"{path}: nowy wpis w katalogu projektu po przebiegu testów",
                                 "Wyniki testów nie leżą w katalogu projektu.", "tests"))
        return found

    def finish(self) -> AreaResult:
        """Porównuje stan po testach ze stanem przed, usuwa katalog przebiegu i zwraca krok reguły."""
        try:
            found = self.leaks()
        finally:
            shutil.rmtree(self.directory, ignore_errors=True)
        detail = [item.render() for item in found[:LISTED_LIMIT]]
        return AreaResult("tests", RULE, FAIL if found else OK, time.perf_counter() - self.started, detail, found)


@contextmanager
def guarded(root: str, area_ids: list[str], parent: str | None, results: list[AreaResult], ignored: tuple[str, ...] = ()) -> Iterator[None]:
    """Menedżer kontekstu obejmuje przebieg obszarów; gdy któryś z nich uruchamia testy, po bloku dopisuje do `results` krok reguły tests.leaves-no-files.

    Katalogi `ignored` (katalog roboczy przebiegu weryfikacji) są pomijane przy porównaniu wpisów katalogu projektu."""
    if not SANDBOX_AREAS.intersection(area_ids):
        yield
        return
    sandbox = RunSandbox(root, parent, ignored)
    with run_temporary_directory(sandbox.directory):
        try:
            yield
        finally:
            results.append(sandbox.finish())

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
