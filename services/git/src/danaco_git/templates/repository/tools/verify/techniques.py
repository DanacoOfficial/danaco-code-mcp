#!/usr/bin/env python3
# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           tools/verify/techniques.py
# Responsibility:   Execution of the deep detection techniques for every ecosystem of the repository as steps of the verification with findings.
# Dependencies:     tools/verify/detect.py, tools/verify/findings.py
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Wykonanie technik głębokiego wykrywania błędów jako kroków weryfikacji: dla każdego ekosystemu repozytorium jeden krok z ustaleniami. Brak programu i ustalenia
środowiskowe dają status `missing` (niesprawdzone, nigdy zaliczone), technika spoza ekosystemu status `unsupported`, a awaria programu status `fail`."""
from __future__ import annotations

import time

import detect
from findings import Finding, Step, ToolFailure, ToolMissing

STAGE_TECHNIQUES = {"deep": "static-deep", "tests": "tests", "race": "race", "hollow": "hollow", "mutation": "mutation", "flaky": "flaky", "migrations": "migrations", "dependencies": "dependencies", "names": "names", "headers": "headers", "contracts": "contracts", "properties": "properties"}
STAGE_NAMES = {"deep": "analiza głęboka", "tests": "testy", "race": "współbieżność", "hollow": "testy-wydmuszki", "mutation": "mutacje", "flaky": "testy niestabilne", "migrations": "migracje", "dependencies": "zależności", "names": "nazwy według słownika", "headers": "nagłówki i komentarze", "contracts": "kontrakty", "properties": "testy właściwości"}
OUTPUT_LIMIT = 25


def _step(stage: str, ecosystem: str, status: str, started: float, findings: list[Finding], extra: list[str] | None = None) -> Step:
    detail = [item.render() for item in findings[:OUTPUT_LIMIT]] + (extra or [])
    if len(findings) > OUTPUT_LIMIT:
        detail.append(f"… oraz {len(findings) - OUTPUT_LIMIT} kolejnych ustaleń")
    return Step(stage, f"{STAGE_NAMES[stage]} {ecosystem}", status, time.perf_counter() - started, detail, findings)


def run_stage(root: str, config: dict, stage: str, files: list[str] | None, workdir: str, include_unsupported: bool = False) -> list[Step]:
    """Funkcja wykonuje etap techniki dla każdego ekosystemu i zwraca kroki; files=None oznacza cały zakres repozytorium."""
    technique = STAGE_TECHNIQUES[stage]
    steps: list[Step] = []
    for ecosystem in ("repository",) if technique in ("dependencies", "names", "headers", "contracts", "properties") else detect.detect_ecosystems(root, files):
        started = time.perf_counter()
        try:
            found = detect.analyze(technique, ecosystem, root, files, config, workdir)
        except ToolMissing as error:
            steps.append(_step(stage, ecosystem, "missing", started, [], [f"niesprawdzone: brak programu {error.name} na PATH"]))
            continue
        except detect.NotSupported as error:
            if include_unsupported:
                steps.append(_step(stage, ecosystem, "unsupported", started, [], [str(error)]))
            continue
        except ToolFailure as error:
            steps.append(_step(stage, ecosystem, "fail", started, [], [f"program kontroli nie wykonał pracy: {error}"]))
            continue
        environment = [item for item in found if item.rule.startswith("environment.")]
        real = [item for item in found if not item.rule.startswith("environment.")]
        if any(not item.fix_applied for item in real):
            steps.append(_step(stage, ecosystem, "fail", started, real + environment))
        elif real:
            steps.append(_step(stage, ecosystem, "ok", started, real))
        elif environment:
            steps.append(_step(stage, ecosystem, "missing", started, environment, ["niesprawdzone: " + environment[0].message]))
        else:
            steps.append(_step(stage, ecosystem, "ok", started, []))
    return steps


def summarize_findings(steps: list[Step]) -> tuple[int, dict[str, int]]:
    """Funkcja zlicza ustalenia wszystkich kroków do poprawy ręcznej: łączną liczbę i liczby według reguł (bez ustaleń środowiskowych i poprawionych automatycznie)."""
    counts: dict[str, int] = {}
    for step in steps:
        for item in step.findings:
            if not item.rule.startswith("environment.") and not item.fix_applied:
                counts[item.rule] = counts.get(item.rule, 0) + 1
    return sum(counts.values()), dict(sorted(counts.items(), key=lambda pair: (-pair[1], pair[0])))


def count_fixed(steps: list[Step]) -> int:
    """Funkcja zlicza ustalenia poprawione automatycznie (opcja --fix)."""
    return sum(1 for step in steps for item in step.findings if item.fix_applied)

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
