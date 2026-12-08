# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/git-test/src/danaco_git_test/techniques/dependencies/checks.py
# Responsibility:   Entry point of the dependency check: reads manifests, lock files and sources and returns the findings of every ecosystem.
# Dependencies:     services/git-test/src/danaco_git_test/techniques/dependencies/pydeps.py, jsdeps.py, godeps.py, rustdeps.py, otherdeps.py, settings.py, services/git-test/src/danaco_git_test/techniques/findings.py
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Kontrola zależności repozytorium: brakujące i nieużywane zależności, zduplikowane deklaracje, rozbieżne wersje, niezgodne zakresy, blokada niezgodna z manifestem i importy
z pakietów niezadeklarowanych dla ekosystemów Python (uv, pip, poetry), JavaScript i TypeScript (npm, pnpm, bun), Rust (cargo), Go, NuGet i Gradle. Cykle między modułami wykrywa grupa
reguł `graph` kontroli reguł (reguła `import-cycle`), więc nie są liczone drugi raz."""
from __future__ import annotations

import os

from danaco_git_test.techniques.compat import Finding, read_text

from . import godeps, jsdeps, otherdeps, pydeps, rustdeps, settings

MANIFEST_NAMES = ("pyproject.toml", "package.json", "go.mod", "go.sum", "Cargo.toml", "Cargo.lock", "uv.lock", "poetry.lock", "package-lock.json", "pnpm-lock.yaml", "build.gradle", "build.gradle.kts", "Directory.Packages.props")
SOURCE_SUFFIXES = (".py", ".go", ".rs") + jsdeps.SOURCE
CONFIG_MARKERS = (".config.", "tsconfig")


def wanted(path: str) -> bool:
    """Funkcja zwraca prawdę, gdy plik jest manifestem, blokadą, źródłem albo konfiguracją czytaną przez kontrolę."""
    name = os.path.basename(path)
    return (name in MANIFEST_NAMES or name.startswith("requirements") and name.endswith(".txt") or name.endswith((".csproj", ".fsproj", ".vbproj"))
            or path.endswith(SOURCE_SUFFIXES) or any(marker in name for marker in CONFIG_MARKERS))


def collect(root: str, names: list[str], config: dict) -> dict[str, str]:
    """Funkcja czyta pliki kontroli (ścieżka względem korzenia do treści); pliki większe niż limit z ustawień i katalogi zewnętrzne są pomijane."""
    limit = settings.max_file_bytes(config)
    result: dict[str, str] = {}
    for name in names:
        if not wanted(name) or any(part in ("node_modules", "vendor", "target", "dist", ".venv") for part in name.split("/")) or "/corpus/" in name:
            continue
        full = os.path.join(root, name)
        if os.path.isfile(full) and os.path.getsize(full) <= limit:
            result[name] = read_text(full)
    return result


def analyze_files(files: dict[str, str], config: dict) -> list[Finding]:
    """Funkcja zwraca ustalenia kontroli zależności dla plików (ścieżka do treści) w kolejności ścieżek i wierszy."""
    skip = settings.ignored(config)
    found: list[Finding] = []
    for module in (pydeps, jsdeps, godeps, rustdeps, otherdeps):
        found += module.analyze(files, skip)
    return sorted(found, key=lambda item: (item.path, item.line, item.column, item.rule))


def analyze(root: str, names: list[str], config: dict, workdir: str) -> list[Finding]:
    """Funkcja czyta repozytorium i zwraca ustalenia kontroli zależności; nie zapisuje żadnego pliku."""
    return analyze_files(collect(root, names, config), config)

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
