# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/git-test/src/danaco_git_test/areas/rules.py
# Responsibility:   Code and text rule groups as areas: length and complexity, duplicates, directories, import graph, documentation, header versions and comments.
# Dependencies:     danaco_git_test/techniques/rules.py, danaco_git_test/area.py
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Grupy reguł kodu i tekstu jako obszary (`rules-<grupa>`): długość i złożoność, powielony kod, układ katalogów, graf importów, aktualność dokumentacji, wersje nagłówków i komentarze
formalne. Grupy szybkie działają także w zakresie staged na plikach z indeksu; grupy dotyczące całego repozytorium w full i release. Konflikty scalania obsługuje obszar `conflicts`."""
from __future__ import annotations

import dataclasses
import time

from danaco_git_test.area import Area, AreaContext
from danaco_git_test.finding import FAIL, OK, AreaResult, Finding
from danaco_git_test.registry import register
from danaco_git_test.techniques import rules

OUTPUT_LIMIT = 25
SKIPPED_GROUPS = ("conflicts",)


def make(group: rules.Group) -> type[Area]:
    """Tworzy i rejestruje obszar dla grupy reguł."""

    class RuleGroup(Area):
        """Klasa RuleGroup jest obszarem jednej grupy reguł; zakresy staged i changed obejmują tylko grupy szybkie."""

        id = f"rules-{group.key}"
        title = f"reguły: {group.title}"
        scopes = ("staged", "full", "release") if group.fast else ("full", "release")
        fixable = group.fixer is not None

        def analyze(self, ctx: AreaContext) -> list[Finding]:
            """Zwraca ustalenia grupy reguł dla plików zakresu (staged) albo całego repozytorium."""
            configuration = {**ctx.config, **ctx.area_config(self.id)}
            universe = rules.candidate_files(ctx.root, ctx.all_files, configuration)
            scoped = rules.candidate_files(ctx.root, ctx.files, configuration) if ctx.limited else universe
            found = group.run(ctx.root, scoped, configuration)
            if ctx.fix and group.fixer is not None and found:
                done = group.fixer(ctx.root, found, configuration)
                found = [dataclasses.replace(item, fix_applied=True) if (item.path, item.line) in done and item.rule in rules.FIXABLE else item for item in found]
            return sorted(found, key=lambda item: (item.path, item.line, item.column, item.rule))

        def run(self, ctx: AreaContext) -> list[AreaResult]:
            """Wykonuje grupę i zwraca jeden krok z ustaleniami ograniczonymi w opisie do limitu."""
            started = time.perf_counter()
            found = [dataclasses.replace(item, area=self.id) for item in self.analyze(ctx)]
            detail = [item.render() for item in found[:OUTPUT_LIMIT]] + ([f"… oraz {len(found) - OUTPUT_LIMIT} kolejnych ustaleń"] if len(found) > OUTPUT_LIMIT else [])
            status = FAIL if any(not item.fix_applied for item in found) else OK
            return [AreaResult(self.id, self.title, status, time.perf_counter() - started, detail, found)]

    RuleGroup.__name__ = RuleGroup.__qualname__ = "Rules" + group.key.title()
    return register(RuleGroup)


for _group in rules.GROUPS:
    if _group.key not in SKIPPED_GROUPS:
        make(_group)

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
