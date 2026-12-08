# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/git-test/src/danaco_git_test/areas/techniques.py
# Responsibility:   Areas of deep defect detection per technique: deep static analysis, tests, races, hollow tests, mutations and flaky tests for every ecosystem of the repository.
# Dependencies:     danaco_git_test/techniques/detect.py, danaco_git_test/area.py
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Obszary głębokiego wykrywania błędów: analiza statyczna głęboka, testy z ustaleniem miejsca, wyścigi danych, testy-wydmuszki, mutacje i testy niestabilne. Każdy obszar
uruchamia technikę dla każdego ekosystemu repozytorium (Python, TypeScript i JavaScript, Go, Rust, SQL) i zwraca jeden krok na ekosystem; technika spoza ekosystemu jest
`unsupported` (niewidoczna, nigdy zaliczona)."""
from __future__ import annotations

import dataclasses
import time

from danaco_git_test.area import Area, AreaContext
from danaco_git_test.finding import FAIL, MISSING, OK, UNSUPPORTED, AreaResult
from danaco_git_test.providers import ProgramMissing, ProviderError
from danaco_git_test.registry import register
from danaco_git_test.techniques import detect
from danaco_git_test.techniques.compat import use_chain

OUTPUT_LIMIT = 25


class TechniqueArea(Area):
    """Klasa TechniqueArea jest klasą bazową obszaru techniki i zwraca jeden krok na ekosystem repozytorium."""

    technique = ""
    repository_level = False
    scopes = ("full", "release")

    def files_for(self, ctx: AreaContext) -> list[str] | None:
        """Zwraca zakres plików techniki: listę plików w zakresach staged i changed, cały zakres w pozostałych."""
        return ctx.files if ctx.limited else None

    def ecosystems_for(self, ctx: AreaContext, files: list[str] | None) -> list[str]:
        """Zwraca ekosystemy do sprawdzenia: wykryte w repozytorium albo jedyny pseudoekosystem `repository` dla obszarów całego repozytorium."""
        return ["repository"] if self.repository_level else detect.detect_ecosystems(ctx.root, files)

    def configuration(self, ctx: AreaContext) -> dict:
        """Zwraca konfigurację techniki: plik .github/git-test.json, sekcja obszaru i tryb poprawek."""
        return {**ctx.config, **ctx.area_config(self.id), "fix": ctx.fix}

    def run(self, ctx: AreaContext) -> list[AreaResult]:
        """Wykonuje technikę dla każdego ekosystemu i zwraca kroki ze statusami ok, fail, missing (brak programu albo zależności) i unsupported."""
        files = self.files_for(ctx)
        if files is not None and not files:
            return []
        configuration = self.configuration(ctx)
        results: list[AreaResult] = []
        with use_chain(ctx.providers):
            for ecosystem in self.ecosystems_for(ctx, files):
                started = time.perf_counter()
                name = f"{self.title} {ecosystem}"
                try:
                    found = detect.analyze(self.technique, ecosystem, ctx.root, files, configuration, ctx.workdir)
                except ProgramMissing as error:
                    results.append(AreaResult(self.id, name, MISSING, time.perf_counter() - started, [f"błąd: {error}"]))
                    continue
                except detect.NotSupported as error:
                    if ctx.config.get("show_unsupported"):
                        results.append(AreaResult(self.id, name, UNSUPPORTED, time.perf_counter() - started, [str(error)]))
                    continue
                except ProviderError as error:
                    results.append(AreaResult(self.id, name, FAIL, time.perf_counter() - started, [f"program kontroli nie wykonał pracy: {error}"]))
                    continue
                found = [item if item.area else dataclasses.replace(item, area=self.id) for item in found]
                results.append(self.result(name, ecosystem, found, time.perf_counter() - started))
        return results

    def result(self, name: str, ecosystem: str, found: list, seconds: float) -> AreaResult:
        """Składa krok z ustaleń: środowiskowe dają missing (niesprawdzone), niepoprawione dają fail, poprawione ok."""
        real = [item for item in found if not item.environment]
        environment = [item for item in found if item.environment]
        detail = [item.render() for item in real[:OUTPUT_LIMIT]] + ([f"… oraz {len(real) - OUTPUT_LIMIT} kolejnych ustaleń"] if len(real) > OUTPUT_LIMIT else [])
        if any(not item.fix_applied for item in real):
            return AreaResult(self.id, name, FAIL, seconds, detail + [item.render() for item in environment], real + environment)
        if real:
            return AreaResult(self.id, name, OK, seconds, detail, real)
        if environment:
            return AreaResult(self.id, name, MISSING, seconds, ["niesprawdzone: " + environment[0].message], environment)
        return AreaResult(self.id, name, OK, seconds, [], [])


@register
class StaticDeep(TechniqueArea):
    """Klasa StaticDeep wykonuje analizę statyczną głęboką (ruff i mypy, tsc i oxlint, go vet i staticcheck, clippy, squawk i sqlfluff)."""

    id, title, technique = "static-deep", "analiza głęboka", "static-deep"
    scopes = ("staged", "full", "release")
    programs = ("ruff", "mypy", "tsc", "oxlint", "go", "staticcheck", "cargo", "squawk", "sqlfluff")
    fixable = True


@register
class FailedTests(TechniqueArea):
    """Klasa FailedTests uruchamia testy projektu i podaje miejsce niezaliczonej asercji albo wyjątku w kodzie źródłowym."""

    id, title, technique = "tests", "testy", "tests"
    programs = ("pytest", "vitest", "go", "cargo")


@register
class Races(TechniqueArea):
    """Klasa Races wykrywa wyścigi danych (Go z detektorem wyścigów, Rust pod ThreadSanitizer) i niezdefiniowane zachowanie kodu `unsafe` Rust (Miri)."""

    id, title, technique = "race", "współbieżność", "race"
    programs = ("go", "cargo", "rustc")


@register
class HollowTests(TechniqueArea):
    """Klasa HollowTests wykrywa testy bez asercji, tautologie i testy wyłącznie ze snapshotem."""

    id, title, technique = "hollow", "testy-wydmuszki", "hollow"
    scopes = ("staged", "full", "release")


@register
class Mutations(TechniqueArea):
    """Klasa Mutations wykrywa przeżywające mutanty (testy nie wykrywają zmiany kodu); w zakresie full pliki zmienione względem bazy, w release całe repozytorium."""

    id, title, technique = "mutation", "mutacje", "mutation"
    programs = ("mutmut", "go-mutesting", "cargo-mutants", "vitest")

    def files_for(self, ctx: AreaContext) -> list[str] | None:
        """Zwraca zmienione pliki względem bazy (full), cały zakres (release albo mutation_scope=all w konfiguracji obszaru)."""
        if ctx.scope == "release" or ctx.area_config(self.id).get("mutation_scope") == "all":
            return None
        names = ctx.git("diff", "--name-only", "--diff-filter=ACMR", f"{ctx.settings.base}...HEAD").split()
        return [name for name in names if name]


@register
class Migrations(TechniqueArea):
    """Klasa Migrations sprawdza migracje SQL statycznie (kierunek down, operacje destrukcyjne, sumy kontrolne) i na tymczasowym klastrze PostgreSQL (zastosowanie, powrót, ponowne zastosowanie)."""

    id, title, technique = "migrations", "migracje", "migrations"
    programs = ("initdb", "pg_ctl", "psql")
    fixable = True


@register
class FlakyTests(TechniqueArea):
    """Klasa FlakyTests wykrywa testy niestabilne (powtarzane uruchomienia dają różne wyniki)."""

    id, title, technique = "flaky", "testy niestabilne", "flaky"
    scopes = ("release",)
    programs = ("pytest",)
@register
class Dependencies(TechniqueArea):
    """Klasa Dependencies sprawdza zależności Python, npm, Go, Rust i pozostałych ekosystemów: przypięcie wersji, plik blokady, zgodność z manifestem i wykaz zależności."""

    id, title, technique = "dependencies", "zależności", "dependencies"
    repository_level = True


@register
class Names(TechniqueArea):
    """Klasa Names sprawdza nazwy plików i katalogów względem słownika członów, wykazu zakazanych określeń i głębokości układu."""

    id, title, technique = "names", "nazwy", "names"
    repository_level = True
    scopes = ("staged", "full", "release")


@register
class Headers(TechniqueArea):
    """Klasa Headers sprawdza nagłówki plików: pola Responsibility i Dependencies (konkretny opis zamiast ogólnika) oraz wersję z jednego źródła."""

    id, title, technique = "headers", "nagłówki", "headers"
    repository_level = True
    scopes = ("staged", "full", "release")


@register
class Contracts(TechniqueArea):
    """Klasa Contracts porównuje kontrakty OpenAPI i JSON Schema z implementacją: trasy, pola, wymagane parametry i typy odpowiedzi."""

    id, title, technique = "contracts", "kontrakty", "contracts"
    repository_level = True


@register
class Properties(TechniqueArea):
    """Klasa Properties sprawdza własności funkcji czystych i parserów z danymi losowymi (Hypothesis), z odtworzeniem najmniejszego przykładu."""

    id, title, technique = "properties", "własności", "properties"
    repository_level = True
    programs = ("hypothesis",)


# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
