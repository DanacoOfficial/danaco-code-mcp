#!/usr/bin/env python3
# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/git-test/src/danaco_git_test/techniques/performance/bundles.py
# Responsibility:   Budget of the size of built frontend bundles measured after gzip compression.
# Dependencies:     python3 (standard library only), services/git-test/src/danaco_git_test/finding.py
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Budżet rozmiaru paczek frontendu. Pliki zbudowane (wynik kroku budowy, zwykle w `dist/` albo `build/`) dobiera wzorzec glob względem korzenia repozytorium; rozmiar to długość
pliku po kompresji gzip na poziomie 9, bo tyle bajtów przesyła serwer. Budżety to lista `bundle_budgets` sekcji `areas.performance` (pola `glob` i `max_kb`); domyślnie 300 KB dla
`dist/**/*.js` i `build/**/*.js` oraz 100 KB dla `dist/**/*.css` i `build/**/*.css`. Repozytorium bez zbudowanych plików nie daje ustaleń. Reguła: `performance.bundle-budget`."""
from __future__ import annotations

import glob
import gzip
import os

from danaco_git_test.finding import Finding

DEFAULT_BUDGETS = ({"glob": "dist/**/*.js", "max_kb": 300}, {"glob": "build/**/*.js", "max_kb": 300}, {"glob": "dist/**/*.css", "max_kb": 100}, {"glob": "build/**/*.css", "max_kb": 100})


def gzip_size(path: str) -> int:
    """Funkcja zwraca rozmiar pliku w bajtach po kompresji gzip na poziomie 9."""
    with open(path, "rb") as stream:
        return len(gzip.compress(stream.read(), 9, mtime=0))


def findings(root: str, configuration: dict) -> list[Finding]:
    """Funkcja zwraca ustalenia o paczkach przekraczających budżet, jedno na plik (plik pasujący do kilku wzorców podlega najostrzejszemu budżetowi)."""
    limits: dict[str, float] = {}
    for budget in configuration.get("bundle_budgets", DEFAULT_BUDGETS):
        for path in glob.glob(os.path.join(root, budget["glob"]), recursive=True):
            if os.path.isfile(path) and "node_modules" not in path:
                relative = os.path.relpath(path, root)
                limits[relative] = min(limits.get(relative, float("inf")), float(budget["max_kb"]))
    found = []
    for relative, limit in sorted(limits.items()):
        size = gzip_size(os.path.join(root, relative))
        if size > limit * 1024:
            found.append(Finding("performance.bundle-budget", relative, 1, 1, f"paczka ma {size / 1024:.1f} KB po kompresji gzip, a budżet wynosi {limit:g} KB.",
                                 "Podziel paczkę (import dynamiczny), usuń nieużywane zależności albo uzasadnij i podnieś budżet w `areas.performance.bundle_budgets`.", "performance"))
    return found

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
