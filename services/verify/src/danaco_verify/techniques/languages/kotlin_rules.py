#!/usr/bin/env python3
# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/verify/src/danaco_verify/techniques/languages/kotlin_rules.py
# Responsibility:   Own rules of the Kotlin suite: not-null assertions and leaks of Context, Activity, Fragment and View in long-lived objects.
# Dependencies:     services/verify/src/danaco_verify/techniques/compat.py
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Własne reguły zestawu Kotlin ponad detekt, ktlint i Android Lint: `kt.not-null-assertion` (operator `!!` poza testami, który zamienia brak wartości w wyjątek) i
`kt.context-leak` (właściwość typu Context, Activity, Fragment albo View w `object`, `companion object` albo na poziomie pliku, czyli w obiekcie żyjącym dłużej niż ekran).
Reguły podają plik, wiersz, kolumnę i wyjaśnienie."""
from __future__ import annotations

import re

from danaco_verify.techniques.compat import Finding

ECOSYSTEM = "kotlin"
TECHNIQUE = "kotlin-rules"
STRING = re.compile(r"\"\"\".*?\"\"\"|\"(?:\\.|[^\"\\])*\"|'(?:\\.|[^'\\])'", re.DOTALL)
LINE_COMMENT = re.compile(r"//.*$")
BLOCK_COMMENT = re.compile(r"/\*.*?\*/", re.DOTALL)
NOT_NULL = re.compile(r"!!")
OBJECT_OPEN = re.compile(r"\bobject\b[^{]*\{")
PROPERTY = re.compile(r"^\s*(?:(?:private|internal|public|protected|lateinit|override|const)\s+)*(?:var|val)\s+(\w+)\s*:\s*(?:Context|Activity|AppCompatActivity|ComponentActivity|Fragment|View)\??\b")


def is_test_path(path: str) -> bool:
    """Funkcja zwraca prawdę dla ścieżki kodu testowego."""
    padded = "/" + path
    return "/test/" in padded or "/androidTest/" in padded or path.endswith(("Test.kt", "Tests.kt"))


def blank(match: re.Match) -> str:
    """Funkcja zastępuje fragment spacjami z zachowaniem podziałów wierszy."""
    return re.sub(r"[^\n]", " ", match.group(0))


def clean(text: str) -> list[str]:
    """Funkcja zwraca wiersze bez komentarzy i z napisami zastąpionymi spacjami, z zachowaniem numeracji wierszy."""
    text = BLOCK_COMMENT.sub(blank, text)
    text = STRING.sub(blank, text)
    return [LINE_COMMENT.sub("", line) for line in text.split("\n")]


def not_null_assertions(path: str, lines: list[str]) -> list[Finding]:
    """Funkcja zwraca operatory `!!` w kodzie produkcyjnym."""
    if is_test_path(path):
        return []
    return [Finding("kt.not-null-assertion", path, number, match.start() + 1, "operator `!!` zamienia brak wartości w `NullPointerException`: aplikacja zakończy się awarią zamiast obsłużyć brak danych.",
                    "Użyj `?.`, `?:` z wartością domyślną, `checkNotNull(x) { komunikat }` albo zawęź typ przez `if (x != null)`.", TECHNIQUE, ECOSYSTEM)
            for number, line in enumerate(lines, 1) for match in [NOT_NULL.search(line)] if match]


def context_leaks(path: str, lines: list[str]) -> list[Finding]:
    """Funkcja zwraca właściwości typu Context, Activity, Fragment albo View w obiekcie długożyjącym (`object`, `companion object`, poziom pliku)."""
    found = []
    stack: list[bool] = []
    parentheses = 0
    for number, line in enumerate(lines, 1):
        long_lived = not stack or stack[-1]
        match = PROPERTY.match(line)
        if match and parentheses == 0 and long_lived:
            found.append(Finding("kt.context-leak", path, number, match.start(1) + 1, f"właściwość `{match.group(1)}` trzyma Context, Activity, Fragment albo View w obiekcie żyjącym dłużej niż ekran: system nie zwolni ekranu i pamięć wycieka.",
                                 "Przechowuj `applicationContext`, `WeakReference` albo przekaż referencję jako parametr metody.", TECHNIQUE, ECOSYSTEM))
        opens_object = bool(OBJECT_OPEN.search(line))
        for char in line:
            if char == "(":
                parentheses += 1
            elif char == ")":
                parentheses = max(0, parentheses - 1)
            elif char == "{":
                stack.append(opens_object)
                opens_object = False
            elif char == "}" and stack:
                stack.pop()
    return found


def analyze_source(path: str, text: str) -> list[Finding]:
    """Funkcja zwraca ustalenia wszystkich reguł dla tekstu pliku Kotlin."""
    lines = clean(text)
    return sorted(not_null_assertions(path, lines) + context_leaks(path, lines), key=lambda item: (item.line, item.column, item.rule))

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
