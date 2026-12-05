#!/usr/bin/env python3
# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/verify/src/danaco_verify/techniques/languages/rust_rules.py
# Responsibility:   Own rules of the Rust suite: unwrap in production paths and unsafe without a justification.
# Dependencies:     services/verify/src/danaco_verify/techniques/compat.py
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Własne reguły zestawu Rust ponad clippy, oparte na analizie wierszy: `rs.unwrap-in-production` (`.unwrap()` i `.expect(` poza kodem testowym, czyli poza modułem
`#[cfg(test)]`, katalogiem `tests/` i plikami `*_test.rs`) oraz `rs.unsafe-without-safety` (`unsafe` bez komentarza `SAFETY:` albo sekcji `# Safety` w trzech wierszach
poprzedzających). Reguły podają plik, wiersz, kolumnę i wyjaśnienie."""
from __future__ import annotations

import re

from danaco_verify.techniques.compat import Finding

ECOSYSTEM = "rust"
TECHNIQUE = "rust-rules"
STRING = re.compile(r"\"(?:\\.|[^\"\\])*\"|'(?:\\.|[^'\\])'")
LINE_COMMENT = re.compile(r"//.*$")
UNWRAP = re.compile(r"\.(?:unwrap\(\)|expect\()")
UNSAFE = re.compile(r"\bunsafe\s*(?:\{|fn\b|impl\b|trait\b)")
TEST_MODULE = re.compile(r"#\[cfg\(test\)\]")
JUSTIFICATION = re.compile(r"SAFETY:|#\s*Safety", re.IGNORECASE)
LOOKBACK = 3


def is_test_path(path: str) -> bool:
    """Funkcja zwraca prawdę dla ścieżki kodu testowego Rust."""
    return "/tests/" in "/" + path or path.endswith("_test.rs") or path.startswith("tests/") or "/benches/" in "/" + path


def clean(text: str) -> list[str]:
    """Funkcja zwraca wiersze pliku bez komentarzy i z napisami zastąpionymi pustymi cudzysłowami, z zachowaniem numeracji."""
    return [LINE_COMMENT.sub("", STRING.sub('""', line)) for line in text.split("\n")]


def production_limit(lines: list[str]) -> int:
    """Funkcja zwraca numer pierwszego wiersza (od zera) kodu testowego: początek modułu `#[cfg(test)]`, a bez niego liczbę wierszy pliku."""
    for index, line in enumerate(lines):
        if TEST_MODULE.search(line):
            return index
    return len(lines)


def unwrap_in_production(path: str, lines: list[str]) -> list[Finding]:
    """Funkcja zwraca użycia `unwrap` i `expect` w kodzie produkcyjnym: panika zamiast obsługi błędu przy złych danych wejściowych."""
    if is_test_path(path):
        return []
    found = []
    for index, line in enumerate(lines[:production_limit(lines)]):
        match = UNWRAP.search(line)
        if match:
            found.append(Finding("rs.unwrap-in-production", path, index + 1, match.start() + 1, f"`{match.group(0).rstrip('(')}` w kodzie produkcyjnym wywoła panikę przy `None` albo `Err`: błąd danych wejściowych zakończy cały proces.",
                                 "Zwróć błąd operatorem `?`, obsłuż wariant w `match` albo użyj `unwrap_or_else` z jawnym zachowaniem.", TECHNIQUE, ECOSYSTEM))
    return found


def unsafe_without_safety(path: str, text: str, lines: list[str]) -> list[Finding]:
    """Funkcja zwraca użycia `unsafe` bez uzasadnienia: komentarza `SAFETY:` w wierszu albo trzech wierszach poprzedzających, albo sekcji `# Safety` dokumentacji."""
    original = text.split("\n")
    found = []
    for index, line in enumerate(lines):
        match = UNSAFE.search(line)
        if not match:
            continue
        window = original[max(0, index - LOOKBACK): index + 1]
        if any(JUSTIFICATION.search(item) for item in window):
            continue
        found.append(Finding("rs.unsafe-without-safety", path, index + 1, match.start() + 1, "blok albo deklaracja `unsafe` nie ma uzasadnienia: nie wiadomo, jaki niezmiennik gwarantuje poprawność, więc nie da się go zweryfikować w przeglądzie.",
                             "Dodaj bezpośrednio przed `unsafe` komentarz `// SAFETY:` z niezmiennikiem, a dla `unsafe fn` sekcję `# Safety` w dokumentacji.", TECHNIQUE, ECOSYSTEM))
    return found


def analyze_source(path: str, text: str) -> list[Finding]:
    """Funkcja zwraca ustalenia wszystkich reguł dla tekstu pliku Rust."""
    lines = clean(text)
    return sorted(unwrap_in_production(path, lines) + unsafe_without_safety(path, text, lines), key=lambda item: (item.line, item.column, item.rule))

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
