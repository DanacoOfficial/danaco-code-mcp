# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/git-test/src/danaco_git_test/host_guard.py
# Responsibility:   The guard that refuses compilers, build tools and test runners on the server host outside a test machine.
# Dependencies:     danaco_git_test/settings.py, danaco_git_test/providers.py
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Blokada programów zostawiających artefakty na hoście serwera.

Na hoście, bezpośrednio w repozytorium, wolno wykonywać wyłącznie kontrole, które nie zostawiają po sobie artefaktów (czytają pliki albo zapisują
wynik wyłącznie w katalogu przebiegu, na przykład ruff z `--no-cache`, sqlfluff, oxlint, shellcheck, gitleaks, reguły tekstowe). Kompilatory,
menedżery pakietów, narzędzia budowy i programy uruchamiające testy (cargo, go, node, pytest, mypy, dotnet, mvn i pokrewne) zostawiają katalogi budowy,
pamięci podręczne i pliki tymczasowe, więc git-test uruchamia je wyłącznie w maszynie wirtualnej brokera (`--variant vm`) albo na maszynach GitHub
(`--variant github`). Miejsce wykonania ustawia zmienna `DANACO_CODE_MCP_GIT_TEST_EXECUTION_PLACE` (`machine` albo `github`), którą polecenie
wariantu vm i zadanie wariantu github dopisują do środowiska programu w maszynie. Bez niej wywołanie programu z wykazu kończy się błędem
`HostBuildRefused` z zaleceniem uruchomienia przebiegu w maszynie."""

from __future__ import annotations

import os

from danaco_git_test import settings
from danaco_git_test.providers import ProviderError

PLACES = ("machine", "github")
ARTIFACT_PROGRAMS = frozenset({
    "cargo", "rustc", "rustdoc", "cargo-mutants", "cargo-llvm-cov", "cargo-nextest", "go", "go-mutesting", "nilaway", "staticcheck",
    "node", "npm", "npx", "pnpm", "yarn", "tsc", "vitest", "playwright", "lighthouse",
    "pytest", "mypy", "mutmut", "coverage", "uv", "pip", "pip3",
    "dotnet", "msbuild", "mvn", "gradle", "javac", "java", "flutter", "dart", "xcodebuild",
    "gcc", "g++", "cc", "c++", "clang", "clang++", "make", "cmake", "ninja", "zig",
})


class HostBuildRefused(ProviderError):
    """Wyjątek HostBuildRefused: program zostawiający artefakty wywołano na hoście serwera poza maszyną; komunikat zaleca przebieg w maszynie."""


def refused(program: str) -> bool:
    """Funkcja zwraca prawdę, gdy `program` należy do wykazu programów zostawiających artefakty, a przebieg nie działa w maszynie ani na GitHub."""
    name = os.path.basename(program)
    if name.lower().endswith(".exe"):
        name = name[:-4]
    return name in ARTIFACT_PROGRAMS and settings.execution_place() not in PLACES


def check(program: str) -> None:
    """Funkcja zgłasza HostBuildRefused, gdy `refused(program)`; w przeciwnym razie nic nie robi."""
    if refused(program):
        raise HostBuildRefused(
            f"program {os.path.basename(program)} zostawia artefakty, więc nie działa na hoście serwera. Uruchom przebieg w maszynie wirtualnej: "
            "`danaco-git-test --variant vm` (domyślny wariant) albo na maszynach GitHub: `--variant github`."
        )

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
