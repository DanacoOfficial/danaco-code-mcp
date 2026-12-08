#!/usr/bin/env python3
# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/git-test/src/danaco_git_test/areas/performance.py
# Responsibility:   Area performance: budgets of frontend bundles, regression of benchmarks and performance linters.
# Dependencies:     danaco_git_test/area.py, danaco_git_test/registry.py, danaco_git_test/techniques/performance/bundles.py, benchmarks.py, lint.py
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Obszar `performance` (zakresy full i release): budżet rozmiaru zbudowanych paczek frontendu (`performance.bundle-budget`), regresja benchmarków względem wartości bazowych
(`performance.benchmark-regression`, `performance.benchmark-missing`) i lintery wydajności perflint oraz prealloc (`performance.linter`). Pola sekcji `areas.performance`:
`bundle_budgets`, `baseline`, `regression_percent`, `perflint_command` i `prealloc_command`. Brak programu benchmarku daje ustalenie środowiskowe, a nie zaliczenie."""
from __future__ import annotations

from danaco_git_test.area import Area, AreaContext
from danaco_git_test.finding import Finding
from danaco_git_test.providers import ProgramMissing
from danaco_git_test.registry import register
from danaco_git_test.techniques.performance import benchmarks, bundles, lint


@register
class Performance(Area):
    """Klasa Performance sprawdza budżety paczek, regresję benchmarków i lintery wydajności."""

    id = "performance"
    title = "wydajność: paczki, benchmarki i lintery"
    scopes = ("full", "release")

    def analyze(self, ctx: AreaContext) -> list[Finding]:
        """Zwraca ustalenia obszaru; repozytorium bez zbudowanych paczek, wartości bazowych benchmarków i kodu Python lub Go niczego nie zgłasza."""
        configuration = ctx.area_config(self.id)
        found = bundles.findings(ctx.root, configuration)
        try:
            found += benchmarks.findings(ctx, configuration)
        except ProgramMissing as error:
            found.append(Finding("environment.performance-benchmark", ".", 1, 1, f"benchmarki są niesprawdzone: {error}"))
        return found + lint.findings(ctx, configuration)

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
