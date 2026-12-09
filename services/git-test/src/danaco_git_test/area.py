# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/git-test/src/danaco_git_test/area.py
# Responsibility:   Plugin interface: the Area base class and the context passed to an area.
# Dependencies:     danaco_git_test/finding.py, danaco_git_test/providers.py, danaco_git_test/settings.py
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Interfejs wtyczki: obszar (Area) to jedna rodzina kontroli. Obszar deklaruje identyfikator, tytuł, zakresy, programy i ekosystemy, a w metodzie analyze zwraca ustalenia
z dokładnym miejscem. Kontekst (AreaContext) daje obszarowi pliki, konfigurację, tryb poprawek i dostawcę programów."""
from __future__ import annotations

import os
import subprocess
import time
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field

from danaco_git_test.finding import FAIL, MISSING, OK, AreaResult, Finding
from danaco_git_test.providers import (
    ProgramMissing,
    ProviderChain,
    ProviderError,
    RunResult,
)
from danaco_git_test.settings import Settings, area_environment, child_environment

SCOPES = ("staged", "changed", "full", "release")
#: Zakresy staged (indeks, hak pre-commit) i changed (pliki zmienione względem gałęzi bazowej, hak pre-push) obejmują tylko listę plików.
LIMITED_SCOPES = ("staged", "changed")


@dataclass
class AreaContext:
    """Klasa AreaContext opisuje jedno wywołanie obszaru: korzeń repozytorium, zakres, tryb, pliki, konfigurację, dostawcę programów i katalog roboczy."""

    root: str
    scope: str
    mode: str
    files: list[str]
    config: dict
    settings: Settings
    providers: ProviderChain
    workdir: str
    all_files: list[str] = field(default_factory=list)
    changed_files: list[str] | None = None

    @property
    def limited(self) -> bool:
        """Zwraca prawdę w zakresach staged i changed: obszar sprawdza tylko pliki `files`, a nie całe repozytorium."""
        return self.scope in LIMITED_SCOPES

    @property
    def fix(self) -> bool:
        """Zwraca prawdę w trybie fix: obszar może zapisać poprawki i oznaczyć ustalenia fix_applied=True."""
        return self.mode == "fix"

    def area_config(self, area: str) -> dict:
        """Zwraca konfigurację obszaru: sekcja areas.<id> pliku .github/git-test.json (pusty słownik, gdy jej nie ma) z nadpisaniem zmiennymi `DANACO_CODE_MCP_GIT_TEST_AREA_<ID>_<KLUCZ>`."""
        merged = dict(self.config.get("areas", {}).get(area, {}))
        merged.update(area_environment(area))
        return merged

    def path(self, relative: str) -> str:
        """Zwraca ścieżkę bezwzględną pliku repozytorium."""
        return os.path.join(self.root, relative)

    def read(self, relative: str) -> str:
        """Czyta plik repozytorium jako UTF-8 (znaki niepoprawne zastępowane) i zamyka go."""
        with open(self.path(relative), encoding="utf-8", errors="replace") as stream:
            return stream.read()

    def select(self, *suffixes: str) -> list[str]:
        """Zwraca pliki zakresu o podanych rozszerzeniach (bez argumentów wszystkie pliki zakresu)."""
        return [name for name in self.files if not suffixes or name.endswith(suffixes)]

    def run_program(self, program: str, arguments: Sequence[str], *, cwd: str | None = None, extra: Sequence[str] = (), env: Mapping[str, str] | None = None,
                    stdin: str | None = None, timeout: int | None = None, files: Mapping[str, bytes] | None = None) -> RunResult:
        """Uruchamia program zewnętrzny przez dostawcę (lokalnie albo zdalnie); brak programu to ProgramMissing z instrukcją."""
        return self.providers.run(program, arguments, cwd or self.root, extra=extra, env=env, stdin=stdin, timeout=timeout, files=files)

    def git(self, *arguments: str) -> str:
        """Zwraca wyjście polecenia git w korzeniu repozytorium (bez zmiennych GIT_*, które ustawiają hooki)."""
        environment = child_environment()
        done = subprocess.run(["git", "-C", self.root, *arguments], capture_output=True, text=True, check=False, env=environment, errors="replace")
        return done.stdout


class Area:
    """Klasa Area jest klasą bazową obszaru. Podklasa ustawia pola klasy i implementuje analyze (albo run, gdy chce zwrócić kilka kroków)."""

    id: str = ""
    title: str = ""
    scopes: tuple[str, ...] = ("full", "release")
    ecosystems: tuple[str, ...] = ()
    programs: tuple[str, ...] = ()
    fixable: bool = False
    corpus: str = ""  # Katalog korpusu leży względem pakietu danaco_git_test, a domyślnie jest to corpus/<id>.

    def runs_in(self, scope: str) -> bool:
        """Zwraca prawdę, gdy obszar działa w zakresie: zakres changed obejmuje także każdy obszar zakresu staged (szybkie kontrole na liście plików)."""
        return scope in self.scopes or (scope == "changed" and "staged" in self.scopes)

    def analyze(self, ctx: AreaContext) -> list[Finding]:
        """Zwraca ustalenia obszaru dla kontekstu; ustalenia środowiskowe (rule zaczyna się od environment.) oznaczają obszar niesprawdzony."""
        raise NotImplementedError

    def run(self, ctx: AreaContext) -> list[AreaResult]:
        """Wykonuje obszar i zwraca kroki z czasem i statusem; ProgramMissing daje status missing z instrukcją, ProviderError status fail z opisem."""
        started = time.perf_counter()
        try:
            found = [item if item.area else Finding(**{**item.__dict__, "area": self.id}) for item in self.analyze(ctx)]
        except ProgramMissing as error:
            return [AreaResult(self.id, self.title, MISSING, time.perf_counter() - started, [f"błąd: {error}"])]
        except ProviderError as error:
            finding = Finding("engine.tool-failed", ".", 1, 1, f"program kontroli obszaru {self.id} nie wykonał pracy: {error}",
                              "Sprawdź komunikat programu; obszar nie został sprawdzony, a jego wynik nie jest zaliczeniem.", self.id)
            return [AreaResult(self.id, self.title, FAIL, time.perf_counter() - started, [finding.render()], [finding])]
        real = [item for item in found if not item.environment]
        environment = [item for item in found if item.environment]
        elapsed = time.perf_counter() - started
        detail = [item.render() for item in found]
        if any(not item.fix_applied for item in real):
            return [AreaResult(self.id, self.title, FAIL, elapsed, detail, found)]
        if real:
            return [AreaResult(self.id, self.title, OK, elapsed, detail, found)]
        if environment:
            return [AreaResult(self.id, self.title, MISSING, elapsed, ["niesprawdzone: " + environment[0].message, *detail], found)]
        return [AreaResult(self.id, self.title, OK, elapsed, [], [])]

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
