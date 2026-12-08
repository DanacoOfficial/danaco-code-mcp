#!/usr/bin/env python3
# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/git-test/src/danaco_git_test/techniques/rules.py
# Responsibility:   Execution of the code and text rules of the repository as verification steps with findings and times.
# Dependencies:     services/git-test/src/danaco_git_test/techniques/rules_code.py, services/git-test/src/danaco_git_test/techniques/rules_graph.py, services/git-test/src/danaco_git_test/techniques/rules_text.py, services/git-test/src/danaco_git_test/techniques/findings.py
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Wykonanie reguł kodu i tekstu jako kroków weryfikacji. Każda grupa reguł to jeden krok z ustaleniami i czasem. Grupy szybkie (długość i złożoność, konflikty, wersje
nagłówków, komentarze) działają także w pre-commit na zmienionych plikach; grupy dotyczące całego repozytorium (powielenia, katalogi, graf importów, dokumentacja)
działają w pozostałych poziomach. Pliki wygenerowane, zewnętrzne i objęte wzorcami `rules.ignore` są pomijane."""
from __future__ import annotations

import dataclasses
import fnmatch
import os
import time
from collections.abc import Callable
from dataclasses import dataclass

from danaco_git_test.techniques import rules_code
from danaco_git_test.techniques import rules_graph
from danaco_git_test.techniques import rules_text
from danaco_git_test.techniques.compat import TOOLING_PREFIXES, Finding, Step, read_text

OUTPUT_LIMIT = 25
FIXABLE = ("headers.version-source",)
EXCLUDED = ("vendor/", "dist/", "build/", "third_party/", "node_modules/", ".venv/", "target/")


@dataclass(frozen=True)
class Group:
    """Klasa Group opisuje grupę reguł: nazwę kroku, funkcję wykonującą i informację, czy grupa działa na zmienionych plikach w pre-commit."""

    key: str
    title: str
    run: Callable[[str, list[str], dict], list[Finding]]
    fast: bool
    fixer: Callable[[str, list[Finding], dict], set[tuple[str, int]]] | None = None


GROUPS = (
    Group("length", "długość i złożoność kodu", rules_code.length_findings, True),
    Group("conflicts", "konflikty scalania", lambda root, files, config: rules_text.conflict_findings(root, files), True),
    Group("versions", "wersje nagłówków", rules_text.version_findings, True, rules_text.fix_header_versions),
    Group("comments", "komentarze formalne", rules_text.comment_findings, True),
    Group("duplicates", "powielony kod", rules_code.duplicate_findings, False),
    Group("directories", "układ katalogów", lambda root, files, config: rules_code.directory_findings(files, config), False),
    Group("graph", "graf importów i zależności", rules_graph.graph_findings, False),
    Group("documentation", "aktualność dokumentacji", rules_text.documentation_findings, False),
)


def is_generated(root: str, name: str) -> bool:
    """Rozpoznaje plik wygenerowany po znaczniku w pierwszych wierszach."""
    head = "\n".join(read_text(os.path.join(root, name)).splitlines()[:12])
    return "@generated" in head or "DO NOT EDIT" in head


def candidate_files(root: str, files: list[str], config: dict) -> list[str]:
    """Zwraca pliki objęte regułami: bez narzędzi, korpusu błędów, katalogów zewnętrznych, wygenerowanych i objętych rules.ignore."""
    ignore = config.get("rules", {}).get("ignore", [])
    selected = []
    for name in files:
        if name.startswith(TOOLING_PREFIXES + EXCLUDED) or "/corpus/" in name or any(f"/{prefix}" in f"/{name}" for prefix in EXCLUDED):
            continue
        if any(fnmatch.fnmatch(name, pattern) for pattern in ignore) or not os.path.isfile(os.path.join(root, name)):
            continue
        selected.append(name)
    return [name for name in selected if not name.endswith((".py", ".ts", ".tsx", ".js", ".go", ".rs")) or not is_generated(root, name)]


def run_rules(root: str, config: dict, files: list[str], changed: list[str] | None, only: str | None = None, fix: bool = False) -> list[Step]:
    """Wykonuje grupy reguł i zwraca kroki; changed różne od None ogranicza zakres do zmienionych plików i grup szybkich."""
    scope = candidate_files(root, files if changed is None else changed, config)
    universe = candidate_files(root, files, config)
    steps = []
    for group in GROUPS:
        if (only is not None and group.key != only) or (changed is not None and not group.fast):
            continue
        started = time.perf_counter()
        found = group.run(root, scope if changed is not None else universe, config)
        if fix and group.fixer is not None and found:
            done = group.fixer(root, found, config)
            found = [dataclasses.replace(item, fix_applied=True) if (item.path, item.line) in done and item.rule in FIXABLE else item for item in found]
        found = sorted(found, key=lambda item: (item.path, item.line, item.column, item.rule))
        detail = [item.render() for item in found[:OUTPUT_LIMIT]]
        if len(found) > OUTPUT_LIMIT:
            detail.append(f"… oraz {len(found) - OUTPUT_LIMIT} kolejnych ustaleń")
        steps.append(Step("rules", f"reguły: {group.title}", "fail" if any(not item.fix_applied for item in found) else "ok", time.perf_counter() - started, detail, found))
    return steps

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
