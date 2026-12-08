#!/usr/bin/env python3
# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/git-test/src/danaco_git_test/techniques/rules_code.py
# Responsibility:   Code splitting rules: file and function length, cyclomatic complexity, duplicated code, directory depth and pass-through directories.
# Dependencies:     services/git-test/src/danaco_git_test/techniques/findings.py, services/git-test/src/danaco_git_test/techniques/rules_source.py
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Reguły podziału kodu: długość pliku i funkcji, złożoność cyklomatyczna, powielony kod (okna znormalizowanych wierszy), głębokość katalogów oraz katalogi przejściowe
(katalog, którego jedynym wpisem jest katalog) i katalogi z jednym plikiem. Limity ustawia sekcja `rules` pliku `.github/git-test.json`: `max_file_lines` (400),
`max_function_lines` (60), `max_complexity` (15), `duplicate_window` (12 wierszy), `max_duplicate_ratio` (0,05), `max_depth` (6), `single_file_allow` (wzorce katalogów)."""
from __future__ import annotations

import fnmatch
import hashlib
import os
import re

from danaco_git_test.techniques.compat import Finding, read_text
from danaco_git_test.techniques.rules_source import language_of, units_of

DEFAULTS = {"max_file_lines": 400, "max_function_lines": 60, "max_complexity": 15, "duplicate_window": 12, "max_duplicate_ratio": 0.05, "max_depth": 6}
SINGLE_FILE_ALLOW = (".*", "*/.*", "tests/*", "*/tests/*", "test-suite/*", "*/test-suite/*", "contracts/*", "*/migrations", "*/fixtures/*", "*/assets", "*/__tests__")
TEST_PATTERNS = ("tests/*", "*/tests/*", "test-suite/*", "*/test-suite/*", "*_test.go", "*.test.ts", "*.test.tsx", "*.spec.ts", "test_*.py", "*/test_*.py", "*/conftest.py", "*/__tests__/*")
TEMPLATE_TOOLS = "/templates/repository/tools/"
INSIGNIFICANT = re.compile(r"^[\s{}()\[\];,]*$")
IMPORT_LINE = re.compile(r"^\s*(?:import\b|from\s+\S+\s+import\b|use\s|package\s|#include|export\s+\*|export\s+\{[^}]*\}\s+from)")


def limit(config: dict, name: str) -> float:
    """Zwraca limit reguły z sekcji rules konfiguracji albo wartość domyślną."""
    return config.get("rules", {}).get(name, DEFAULTS[name])


def is_test(path: str) -> bool:
    """Rozpoznaje plik testowy po ścieżce."""
    return any(fnmatch.fnmatch(path, pattern) for pattern in TEST_PATTERNS)


def source_files(files: list[str]) -> list[str]:
    """Zwraca pliki kodu obsługiwanych języków, bez kopii skryptów narzędziowych dostarczanych we wzorcu repozytorium (kopia skryptu z `tools/` ma te same wyjątki co oryginał)."""
    return [name for name in files if language_of(name) is not None and not name.endswith((".d.ts", ".min.js")) and TEMPLATE_TOOLS not in name]


def length_findings(root: str, files: list[str], config: dict) -> list[Finding]:
    """Zwraca ustalenia długości plików i funkcji oraz złożoności cyklomatycznej (pierwszy wiersz przekroczenia albo nagłówek funkcji)."""
    found = []
    for name in source_files(files):
        text = read_text(os.path.join(root, name))
        language = language_of(name) or ""
        total = text.count("\n") + (0 if text.endswith("\n") or not text else 1)
        if total > limit(config, "max_file_lines") and not is_test(name):
            found.append(Finding("structure.file-length", name, int(limit(config, "max_file_lines")) + 1, 1, f"plik ma {total} wierszy, limit {limit(config, 'max_file_lines'):.0f}",
                                 "Podziel plik na moduły o jednej odpowiedzialności; limit ustawia rules.max_file_lines.", "rules", language))
        for unit in units_of(name, text):
            if unit.lines > limit(config, "max_function_lines"):
                found.append(Finding("structure.function-length", name, unit.line, unit.column, f"funkcja {unit.name} ma {unit.lines} wierszy, limit {limit(config, 'max_function_lines'):.0f}",
                                     "Wydziel z funkcji kroki o jednej odpowiedzialności; limit ustawia rules.max_function_lines.", "rules", language,
                                     end_line=unit.line + unit.lines - 1))
            if unit.complexity > limit(config, "max_complexity"):
                found.append(Finding("structure.complexity", name, unit.line, unit.column, f"funkcja {unit.name} ma złożoność cyklomatyczną {unit.complexity}, limit {limit(config, 'max_complexity'):.0f}",
                                     "Rozbij rozgałęzienia na mniejsze funkcje albo tablicę przypadków; limit ustawia rules.max_complexity.", "rules", language,
                                     end_line=unit.line + unit.lines - 1))
    return found


def significant_lines(text: str) -> list[tuple[int, str]]:
    """Zwraca wiersze istotne dla wykrywania powieleń: numer i tekst bez wcięcia, bez pustych, samych nawiasów, komentarzy i importów."""
    lines = []
    for number, raw in enumerate(text.splitlines(), 1):
        stripped = raw.strip()
        if not stripped or INSIGNIFICANT.match(stripped) or stripped.startswith(("#", "//", "*", "/*", "--")) or IMPORT_LINE.match(stripped):
            continue
        lines.append((number, re.sub(r"\s+", " ", stripped)))
    return lines


def duplicate_findings(root: str, files: list[str], config: dict) -> list[Finding]:
    """Zwraca powielenia: drugie i dalsze wystąpienie okna identycznych wierszy (z miejscem pierwszego) oraz przekroczenie udziału powielonego kodu w repozytorium."""
    window = int(limit(config, "duplicate_window"))
    seen: dict[str, tuple[str, int, list[tuple[int, str]]]] = {}
    covered: dict[str, set[int]] = {}
    significant_total = 0
    found = []
    for name in source_files(files):
        if is_test(name):
            continue
        lines = significant_lines(read_text(os.path.join(root, name)))
        significant_total += len(lines)
        index = 0
        while index + window <= len(lines):
            key = hashlib.sha1("\n".join(text for _, text in lines[index:index + window]).encode()).hexdigest()
            first = seen.get(key)
            if first is None:
                seen[key] = (name, index, lines)
                index += 1
                continue
            end = index + window
            while end < len(lines) and first[1] + (end - index) < len(first[2]) and lines[end][1] == first[2][first[1] + (end - index)][1] and not (first[0] == name and first[1] + (end - index) >= index):
                end += 1
            numbers = {number for number, _ in lines[index:end]}
            if not numbers & covered.setdefault(name, set()):
                found.append(Finding("structure.duplicate-code", name, lines[index][0], 1, f"{end - index} wierszy powiela kod z {first[0]}:{first[2][first[1]][0]}",
                                     "Wydziel wspólny kod do jednej funkcji albo modułu; okno ustawia rules.duplicate_window.", "rules", language_of(name) or ""))
            covered[name] |= numbers
            index = end
    duplicated = sum(len(numbers) for numbers in covered.values())
    if significant_total and duplicated / significant_total > limit(config, "max_duplicate_ratio"):
        found.append(Finding("structure.duplicate-ratio", ".", 1, 1, f"powielony kod stanowi {100 * duplicated / significant_total:.1f}% wierszy, limit {100 * limit(config, 'max_duplicate_ratio'):.0f}%",
                             "Zmniejsz powielenia wskazane regułą structure.duplicate-code.", "rules", ""))
    return found


def directory_findings(files: list[str], config: dict) -> list[Finding]:
    """Zwraca ustalenia głębokości, katalogów przejściowych (jedyny wpis to katalog) i katalogów z jednym plikiem."""
    children: dict[str, set[str]] = {}
    contents: dict[str, list[str]] = {}
    for name in files:
        parts = name.split("/")
        for depth in range(len(parts) - 1):
            parent = "/".join(parts[:depth]) or "."
            children.setdefault(parent, set()).add("/".join(parts[:depth + 1]))
        contents.setdefault(os.path.dirname(name) or ".", []).append(name)
    allow = tuple(config.get("rules", {}).get("single_file_allow", SINGLE_FILE_ALLOW))
    max_depth = int(limit(config, "max_depth"))
    found = []
    for directory in sorted(set(children) | set(contents)):
        if directory == ".":
            continue
        depth = directory.count("/") + 1
        subdirectories = children.get(directory, set())
        own = contents.get(directory, [])
        if depth == max_depth + 1:
            found.append(Finding("structure.depth", directory, 1, 1, f"katalog leży na głębokości {depth}, limit {max_depth}", "Spłaszcz układ katalogów; limit ustawia rules.max_depth.", "rules", ""))
        if depth == 1 or any(fnmatch.fnmatch(directory, pattern) for pattern in allow):
            continue
        if len(subdirectories) == 1 and not own:
            found.append(Finding("structure.pass-through-directory", directory, 1, 1, f"katalog {directory} zawiera wyłącznie katalog {sorted(subdirectories)[0]}",
                                 "Usuń katalog przejściowy: przenieś jego jedyną zawartość o poziom wyżej.", "rules", ""))
        elif len(own) == 1 and not subdirectories:
            found.append(Finding("structure.single-file-directory", directory, 1, 1, f"katalog {directory} zawiera jeden plik ({os.path.basename(own[0])})",
                                 "Przenieś plik do katalogu nadrzędnego albo dodaj pliki o tej samej odpowiedzialności; wyjątki: rules.single_file_allow.", "rules", ""))
    return found

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
