# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/git-test/src/danaco_git_test/budget.py
# Responsibility:   Time budgets of the hook levels: limits from settings, the engine.budget-exceeded finding with the slowest steps as an informative step.
# Dependencies:     danaco_git_test/settings.py, danaco_git_test/finding.py, danaco_git_test/report.py
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Budżety czasu poziomów haka w wariancie fast z ciepłą pamięcią podręczną: pre-commit 30 s, pre-push 180 s, full 900 s, release 2700 s.
Zmienna `DANACO_CODE_MCP_GIT_TEST_BUDGET_<POZIOM>_SECONDS` (poziom wielkimi literami, myślnik jako podkreślenie) zmienia próg, a wartość 0 wyłącza budżet.

Przebieg dłuższy niż budżet dostaje krok `engine` o statusie ok z ustaleniem `engine.budget-exceeded`, które podaje czas przebiegu i pięć
najwolniejszych kroków. Ustalenie jest informacyjne: nie zmienia wyniku przebiegu ani kodu wyjścia, a trafia do raportu, dziennika i liczników reguł."""
from __future__ import annotations

from danaco_git_test import sandbox, settings
from danaco_git_test.finding import OK, AreaResult, Finding
from danaco_git_test.report import Report

BUDGETS = {"pre-commit": 30, "pre-push": 180, "full": 900, "release": 2700}
LEVEL_OF_SCOPE = {"staged": "pre-commit", "changed": "pre-push", "full": "full", "release": "release"}
SLOWEST = 5
VARIABLE_PREFIX = "DANACO_CODE_MCP_GIT_TEST_BUDGET_"


def variable(level: str) -> str:
    """Funkcja zwraca pełną nazwę zmiennej budżetu poziomu `level` (na przykład DANACO_CODE_MCP_GIT_TEST_BUDGET_PRE_PUSH_SECONDS)."""
    return f"{VARIABLE_PREFIX}{level.upper().replace('-', '_')}_SECONDS"


def limit(level: str) -> int:
    """Funkcja zwraca budżet poziomu w sekundach ze zmiennej albo z tablicy BUDGETS; 0 oznacza brak budżetu."""
    if level not in BUDGETS:
        return 0
    return settings.integer(variable(level)[len(settings.PREFIX):], BUDGETS[level], 0, 86400 * 7)


def check(level: str, report: Report) -> AreaResult | None:
    """Funkcja zwraca krok informacyjny z ustaleniem `engine.budget-exceeded`, gdy przebieg poziomu `level` (bez poziomu: poziom zakresu) przekroczył budżet."""
    level = level or LEVEL_OF_SCOPE.get(report.scope, "")
    seconds = limit(level)
    if not seconds or report.seconds <= seconds:
        return None
    steps_only = [result for result in report.results if result.name != sandbox.RULE]  # Krok reguły sandboksa mierzy cały blok obszarów testowych, a nie jeden krok.
    slowest = sorted(steps_only, key=lambda result: result.seconds, reverse=True)[:SLOWEST]
    steps = ", ".join(f"{result.area}: {result.name} {result.seconds:.0f} s" for result in slowest)
    finding = Finding("engine.budget-exceeded", ".", 1, 1, f"poziom {level} trwał {report.seconds:.0f} s, budżet {seconds} s; najwolniejsze kroki: {steps}",
                      f"przyspiesz najwolniejsze kroki (pamięć podręczna, równoległość, wybór testów według zmian) albo zmień budżet zmienną {variable(level)}", "engine")
    return AreaResult("engine", "budżet czasu", OK, 0.0, [finding.render()], [finding])

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
