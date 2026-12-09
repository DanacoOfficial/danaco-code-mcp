#!/usr/bin/env python3
# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/git-test/src/danaco_git_test/areas/staging.py
# Responsibility:   Area staging: elements of deploy/release.conf are staged, the staged commit is the tested one and the smoke tests pass.
# Dependencies:     danaco_git_test/area.py, danaco_git_test/registry.py, danaco_git_test/finding.py
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Obszar `staging` (zakres release): każdy element z `deploy/release.conf` (sekcje `[element:<nazwa>]`) jest wskazany w stagingu (`deploy/releases.py status`), commit
wydania w stagingu (końcówka nazwy wydania `<data>-<godzina>-<commit>`) jest początkiem skrótu testowanego commita HEAD, a testy dymne z `tests/smoke/` (skrypt `run.sh`
albo pytest) przechodzą. Polecenie stanu zależy od serwera wydań: gdy nie działa, obszar zgłasza `environment.staging-unavailable`, a nie zaliczenie. Pola `status_command`
i `smoke_command` sekcji `areas.staging` zmieniają polecenia."""
from __future__ import annotations

import os
import re

from danaco_git_test.area import Area, AreaContext
from danaco_git_test.finding import SKIPPED, AreaResult, Finding
from danaco_git_test.registry import register

CONFIG = "deploy/release.conf"
ELEMENT = re.compile(r"^\[element:([^\]]+)\]\s*$")
STATUS_ROW = re.compile(r"^(\S+):\s+staging=(\S+)\s+production=(\S+)\s*$")
STATUS_COMMAND = ["python3", "deploy/releases.py", "status"]
SMOKE_DIRECTORY = "tests/smoke"


def elements(text: str) -> dict[str, int]:
    """Funkcja zwraca elementy pliku `release.conf` (nazwa na numer wiersza sekcji)."""
    return {match.group(1): number for number, line in enumerate(text.splitlines(), 1) for match in [ELEMENT.match(line)] if match}


def staged(output: str) -> dict[str, str]:
    """Funkcja zwraca wydania wskazane w stagingu z wyjścia polecenia stanu (element na nazwę wydania; `-` oznacza brak wydania)."""
    return {match.group(1): match.group(2) for line in output.splitlines() for match in [STATUS_ROW.match(line)] if match}


def release_commit(name: str) -> str:
    """Funkcja zwraca commit z nazwy wydania `<data>-<godzina>-<commit>` (pusty napis dla nazwy bez commita)."""
    parts = name.split("-")
    return parts[-1] if len(parts) >= 3 else ""


def element_findings(declared: dict[str, int], rows: dict[str, str], head: str) -> list[Finding]:
    """Funkcja zwraca ustalenia o elementach: brak wydania w stagingu i commit wydania inny niż testowany."""
    found = []
    for name, line in declared.items():
        release = rows.get(name, "-")
        if release in ("-", ""):
            found.append(Finding("staging.not-staged", CONFIG, line, 1, f"element {name} nie ma wydania w stagingu: wydanie nie przeszło przez etap pośredni przed produkcją.",
                                 "Zbuduj wydanie z testowanego commita i wskaż je w stagingu (`deploy/releases.py build`, potem `stage`).", "staging"))
        elif not head.startswith(release_commit(release)) or not release_commit(release):
            found.append(Finding("staging.commit-mismatch", CONFIG, line, 1, f"element {name} jest w stagingu na wydaniu {release}, a testowany commit to {head[:12]}: sprawdzono inny kod, niż jest wdrożony.",
                                 "Zbuduj i wskaż w stagingu wydanie z testowanego commita albo przetestuj commit ze stagingu.", "staging"))
    return found


def smoke_command(ctx: AreaContext, configuration: dict) -> list[str] | None:
    """Funkcja zwraca polecenie testów dymnych: z konfiguracji, `bash tests/smoke/run.sh` albo pytest katalogu; None, gdy repozytorium nie ma testów dymnych."""
    if configuration.get("smoke_command"):
        return list(configuration["smoke_command"])
    if os.path.isfile(ctx.path(f"{SMOKE_DIRECTORY}/run.sh")):
        return ["bash", f"{SMOKE_DIRECTORY}/run.sh"]
    if any(name.startswith(SMOKE_DIRECTORY + "/") for name in ctx.all_files):
        return ["python3", "-m", "pytest", "-q", "-p", "no:cacheprovider", SMOKE_DIRECTORY]
    return None


@register
class Staging(Area):
    """Klasa Staging sprawdza elementy stagingu, zgodność ich commita z testowanym i testy dymne."""

    id = "staging"
    title = "staging: elementy, commit i testy dymne"
    scopes = ("release",)
    programs = ("python3",)

    def skip_reason(self, ctx: AreaContext) -> str:
        """Zwraca powód pominięcia obszaru, gdy repozytorium nie ma układu wydań ze stagingiem, albo pusty napis, gdy obszar ma co sprawdzić.

        Powodem jest brak pliku `deploy/release.conf`, brak sekcji `[element:<nazwa>]` albo brak skryptu stanu `deploy/releases.py` przy domyślnym poleceniu stanu."""
        if not os.path.isfile(ctx.path(CONFIG)):
            return f"repozytorium nie ma pliku {CONFIG}, więc nie ma wydań w stagingu do sprawdzenia"
        if not elements(ctx.read(CONFIG)):
            return f"plik {CONFIG} nie ma sekcji [element:<nazwa>], więc nie opisuje elementów wydania w stagingu"
        configuration = ctx.area_config(self.id)
        if not configuration.get("status_command") and not os.path.isfile(ctx.path(STATUS_COMMAND[1])):
            return (f"repozytorium nie ma skryptu stanu wydań {STATUS_COMMAND[1]}; ustaw polecenie stanu w polu areas.staging.status_command, "
                    "gdy wydania prowadzi inny program")
        return ""

    def run(self, ctx: AreaContext) -> list[AreaResult]:
        """Wykonuje obszar; repozytorium bez układu wydań ze stagingiem daje krok `skipped` z powodem zamiast ustalenia."""
        reason = self.skip_reason(ctx)
        if reason:
            return [AreaResult(self.id, self.title, SKIPPED, 0.0, [f"pominięto: {reason}"], [])]
        return super().run(ctx)

    def analyze(self, ctx: AreaContext) -> list[Finding]:
        """Zwraca ustalenia obszaru; repozytorium bez `deploy/release.conf` nie ma stagingu, więc obszar niczego nie zgłasza."""
        if not os.path.isfile(ctx.path(CONFIG)):
            return []
        configuration = ctx.area_config(self.id)
        declared = elements(ctx.read(CONFIG))
        done = ctx.run_program(*self.split(configuration.get("status_command", STATUS_COMMAND)))
        if done.code != 0:
            return [Finding("environment.staging-unavailable", CONFIG, 1, 1, f"polecenie stanu stagingu zakończyło się kodem {done.code}: {(done.stderr or done.stdout).strip()[-200:]}",
                            "Uruchom obszar na serwerze wydań albo ustaw `areas.staging.status_command`.", "staging")]
        found = element_findings(declared, staged(done.stdout), ctx.git("rev-parse", "HEAD").strip())
        command = smoke_command(ctx, configuration)
        if command is None:
            return found
        smoke = ctx.run_program(*self.split(command))
        if smoke.code != 0:
            found.append(Finding("staging.smoke-failed", SMOKE_DIRECTORY, 1, 1, f"testy dymne zakończyły się kodem {smoke.code}: {(smoke.stdout + smoke.stderr).strip()[-200:]}",
                                 "Popraw testy dymne albo wydanie w stagingu i powtórz kontrolę.", "staging"))
        return found

    @staticmethod
    def split(command: list[str]) -> tuple[str, list[str]]:
        """Metoda rozdziela polecenie na program i argumenty."""
        return command[0], list(command[1:])

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
