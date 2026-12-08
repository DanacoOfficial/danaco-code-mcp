# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/git-test/src/danaco_git_test/techniques/dependencies/otherdeps.py
# Responsibility:   Duplicated declarations and diverging versions of the same package in NuGet, Gradle, npm and Cargo manifests of one repository.
# Dependencies:     services/git-test/src/danaco_git_test/techniques/findings.py
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Zduplikowane deklaracje i rozbieżne wersje tego samego pakietu w manifestach repozytorium: NuGet (`PackageReference` w .csproj, .fsproj i Directory.Packages.props), Gradle
(`implementation "grupa:artefakt:wersja"` w build.gradle i build.gradle.kts), npm (package.json) i Cargo (Cargo.toml). Reguły: `dependencies.duplicate` (ten sam pakiet dwa razy
w jednym pliku) i `dependencies.version-skew` (różne wersje tego samego pakietu w różnych plikach repozytorium)."""
from __future__ import annotations

import json
import os
import re
import tomllib

from danaco_git_test.techniques.compat import Finding

NUGET = re.compile(r"<PackageReference\s+(?:Include|Update)=\"([^\"]+)\"[^>]*?\bVersion=\"([^\"]+)\"")
GRADLE = re.compile(r"\b(?:implementation|api|compileOnly|runtimeOnly|testImplementation|testRuntimeOnly|kapt|annotationProcessor|classpath)\s*\(?\s*[\"']([\w.\-]+:[\w.\-]+):([\w.\-+]+)[\"']")
SECTIONS = ("dependencies", "devDependencies")


def declarations(path: str, text: str) -> list[tuple[str, str, int]]:
    """Funkcja zwraca deklaracje pliku: pakiet, wersję (zakres) i wiersz, według rodzaju pliku."""
    name = os.path.basename(path)
    found: list[tuple[str, str, int]] = []
    if name.endswith((".csproj", ".fsproj", ".vbproj")) or name == "Directory.Packages.props":
        pattern = NUGET
    elif name in ("build.gradle", "build.gradle.kts"):
        pattern = GRADLE
    elif name == "package.json":
        try:
            data = json.loads(text)
        except ValueError:
            return []
        for section in SECTIONS:
            for package, spec in data.get(section, {}).items():
                if not str(spec).startswith(("workspace:", "file:", "link:", "catalog:")):
                    line = next((number for number, content in enumerate(text.splitlines(), 1) if f'"{package}"' in content), 1)
                    found.append((package, str(spec), line))
        return found
    elif name == "Cargo.toml":
        try:
            data = tomllib.loads(text)
        except tomllib.TOMLDecodeError:
            return []
        for table in ("dependencies", "dev-dependencies", "build-dependencies"):
            for package, value in data.get(table, {}).items():
                spec = value if isinstance(value, str) else (value.get("version", "") if isinstance(value, dict) else "")
                if spec:
                    line = next((number for number, content in enumerate(text.splitlines(), 1) if re.match(rf'^\s*"?{re.escape(package)}"?\s*(=|\.)', content)), 1)
                    found.append((package, spec, line))
        return found
    else:
        return []
    for number, line in enumerate(text.splitlines(), 1):
        found += [(match.group(1), match.group(2), number) for match in pattern.finditer(line)]
    return found


def analyze(files: dict[str, str], skip: set[str]) -> list[Finding]:
    """Funkcja zwraca ustalenia zduplikowanych deklaracji i rozbieżnych wersji dla plików (ścieżka do treści)."""
    found: list[Finding] = []
    firsts: dict[tuple[str, str], tuple[str, str, int]] = {}
    for path in sorted(files):
        local: dict[str, int] = {}
        kind = os.path.basename(path).rsplit(".", 1)[-1] if not path.endswith("package.json") else "json"
        for package, spec, line in declarations(path, files[path]):
            if package in skip:
                continue
            ecosystem = {"csproj": "nuget", "fsproj": "nuget", "vbproj": "nuget", "props": "nuget", "gradle": "gradle", "kts": "gradle", "json": "npm", "toml": "cargo"}.get(kind, kind)
            if package in local:
                found.append(Finding("dependencies.duplicate", path, line, 1, f"pakiet {package} jest zadeklarowany drugi raz w tym pliku (pierwsza deklaracja w wierszu {local[package]}).", "zostaw jedną deklarację z jedną wersją", "dependencies", ecosystem))
            else:
                local[package] = line
            key = (ecosystem, package)
            if key in firsts and firsts[key][1] != spec and firsts[key][0] != path:
                found.append(Finding("dependencies.version-skew", path, line, 1, f"pakiet {package} ma wersję {spec}, a w {firsts[key][0]}:{firsts[key][2]} wersję {firsts[key][1]}; repozytorium zawiera dwie wersje tego samego pakietu.", "ujednolić wersję (wspólna właściwość, katalog wersji albo workspace)", "dependencies", ecosystem))
            else:
                firsts.setdefault(key, (path, spec, line))
    return found

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
