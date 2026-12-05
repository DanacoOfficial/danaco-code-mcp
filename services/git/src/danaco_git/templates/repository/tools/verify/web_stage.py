#!/usr/bin/env python3
# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           tools/verify/web_stage.py
# Responsibility:   Registry of the web verification modules (runtime, seo, design, frontend, optimize) executed as one stage of the verification.
# Dependencies:     tools/verify/runtime/runtime_check.py, tools/verify/findings.py
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Rejestr modułów weryfikacji aplikacji WWW. Każdy moduł leży w katalogu `tools/verify/<obszar>/` i udostępnia funkcję `run(root, config, files, fix, workdir)` zwracającą kroki.
Konfiguracja `web.modules` (lista nazw) zawęża zestaw; domyślnie działają wszystkie zainstalowane moduły. Repozytorium bez plików frontendu daje jeden krok pominięty
z opisem, a nie zaliczenie."""
from __future__ import annotations

import importlib
import os
import sys
import time

from findings import Finding, Step

HERE = os.path.dirname(os.path.realpath(__file__))
MODULES = ("frontend", "runtime", "seo", "design", "optimize")
ENTRY = {"frontend": "frontend_check", "runtime": "runtime_check", "seo": "seo_check", "design": "design_check", "optimize": "optimize_check"}
FRONTEND_SUFFIXES = (".html", ".htm", ".css", ".scss", ".tsx", ".jsx", ".vue", ".svelte", ".astro")


def has_frontend(files: list[str]) -> bool:
    """Funkcja zwraca prawdę, gdy repozytorium zawiera pliki frontendu."""
    return any(name.endswith(FRONTEND_SUFFIXES) for name in files)


def run_web(root: str, config: dict, files: list[str], fix: bool, workdir: str) -> list[Step]:
    """Funkcja wykonuje zainstalowane moduły WWW i zwraca ich kroki; brak plików frontendu daje krok pominięty."""
    if not has_frontend(files):
        return [Step("web", "aplikacja WWW", "skipped", 0.0, ["brak plików frontendu: nic do sprawdzenia"], [])]
    selected = config.get("web", {}).get("modules", list(MODULES))
    steps: list[Step] = []
    for name in MODULES:
        if name not in selected:
            continue
        directory = os.path.join(HERE, name)
        if not os.path.isdir(directory):
            continue
        if directory not in sys.path:
            sys.path.insert(0, directory)
        started = time.perf_counter()
        try:
            module = importlib.import_module(ENTRY[name])
        except ImportError as error:
            steps.append(Step("web", f"moduł {name}", "fail", time.perf_counter() - started, [f"nie można wczytać modułu {name}: {error}"],
                              [Finding(f"{name}.module-load", f"tools/verify/{name}/{ENTRY[name]}.py", 1, 0, f"moduł nie wczytuje się: {error}", "poprawny moduł", technique=name)]))
            continue
        steps += module.run(root, config, files, fix, workdir)
    return steps

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
