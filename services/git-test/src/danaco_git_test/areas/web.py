# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/git-test/src/danaco_git_test/areas/web.py
# Responsibility:   Areas of the ecosystem detection with own language rules, the runtime check in a headless browser and the SEO check, each returning the steps of its module as area results.
# Dependencies:     services/git-test/src/danaco_git_test/techniques/languages/ecosystems.py, services/git-test/src/danaco_git_test/techniques/web/runtime_check.py, services/git-test/src/danaco_git_test/techniques/web/seo_check.py
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Obszary etapów 4 i 5: `ecosystems` (wykrywanie ekosystemów z jawnym błędem braku programu i reguły własne języków Python, TypeScript, Go, Rust, Shell, SQL, C# i Kotlin),
`runtime` (kontrola aplikacji w bezgłowym Chromium: konsola, wyjątki, żądania, obrazy, czcionki, etykiety formularzy, WCAG i zrzuty) oraz `seo` (kontrola SEO z poprawkami i Lighthouse).
Każdy obszar wywołuje moduł techniki i zamienia jego kroki na wyniki obszaru; brak przeglądarki albo programu jest niepowodzeniem z instrukcją, nigdy pominięciem."""
from __future__ import annotations

from danaco_git_test.area import Area, AreaContext
from danaco_git_test.finding import AreaResult
from danaco_git_test.registry import register
from danaco_git_test.techniques.compat import use_chain
from danaco_git_test.techniques.languages import ecosystems
from danaco_git_test.techniques.web import runtime_check, seo_check


class StepArea(Area):
    """Klasa StepArea jest bazą obszaru, którego moduł zwraca kroki; kroki stają się wynikami obszaru z jego identyfikatorem."""

    scopes = ("full", "release")

    def execute(self, ctx: AreaContext, configuration: dict) -> list:
        """Wykonuje moduł obszaru i zwraca jego kroki."""
        raise NotImplementedError

    def run(self, ctx: AreaContext) -> list[AreaResult]:
        """Zwraca kroki modułu jako wyniki obszaru."""
        configuration = {**ctx.config, **ctx.area_config(self.id), "fix": ctx.fix}
        with use_chain(ctx.providers):
            steps = self.execute(ctx, configuration)
        return [AreaResult(self.id, step.name, step.status, step.seconds, list(step.detail), list(step.findings)) for step in steps]


@register
class Ecosystems(StepArea):
    """Klasa Ecosystems wykrywa ekosystemy repozytorium i uruchamia reguły własne języków."""

    id, title = "ecosystems", "ekosystemy i reguły języków"
    scopes = ("staged", "full", "release")
    ecosystems = ("python", "typescript", "go", "rust", "shell", "sql", "csharp", "kotlin")
    programs = ("ruff", "tsc", "go", "cargo", "shellcheck", "sqlfluff", "dotnet", "ktlint")

    def execute(self, ctx: AreaContext, configuration: dict) -> list:
        """Wykonuje wykrywanie ekosystemów dla plików zakresu (staged) albo całego repozytorium."""
        return ecosystems.run(ctx.root, configuration, ctx.files if ctx.limited else None)


@register
class Runtime(StepArea):
    """Klasa Runtime sprawdza aplikację w bezgłowym Chromium."""

    id, title = "runtime", "runtime w przeglądarce"
    ecosystems = ("typescript", "javascript")
    programs = ("node", "playwright", "chromium")

    def execute(self, ctx: AreaContext, configuration: dict) -> list:
        """Wykonuje kontrolę runtime dla plików repozytorium."""
        return runtime_check.run(ctx.root, configuration, ctx.files, ctx.fix, ctx.workdir)


@register
class Seo(StepArea):
    """Klasa Seo sprawdza strony HTML pod kątem SEO i wykonuje bezpieczne poprawki w trybie fix."""

    id, title = "seo", "SEO"
    fixable = True
    programs = ("lighthouse",)

    def execute(self, ctx: AreaContext, configuration: dict) -> list:
        """Wykonuje kontrolę SEO dla plików repozytorium."""
        return seo_check.run(ctx.root, configuration, ctx.files, ctx.fix, ctx.workdir)


# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
