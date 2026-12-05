#!/usr/bin/env python3
# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/verify/src/danaco_verify/techniques/languages/csharp_rules.py
# Responsibility:   Own rules of the C# suite: async void outside event handlers and IDisposable objects created without using.
# Dependencies:     services/verify/src/danaco_verify/techniques/compat.py
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Własne reguły zestawu C# ponad analizatory Roslyn: `cs.async-void` (metoda `async void`, która nie jest obsługą zdarzenia, więc jej wyjątek kończy proces i nie można
na nią zaczekać) oraz `cs.undisposed` (obiekt `IDisposable` utworzony i przypisany do zmiennej lokalnej bez `using` i bez `Dispose`/`Close` w pliku). Reguły podają plik,
wiersz, kolumnę i wyjaśnienie."""
from __future__ import annotations

import re

from danaco_verify.techniques.compat import Finding

ECOSYSTEM = "csharp"
TECHNIQUE = "csharp-rules"
STRING = re.compile(r"@\"(?:\"\"|[^\"])*\"|\"(?:\\.|[^\"\\])*\"|'(?:\\.|[^'\\])+'")
LINE_COMMENT = re.compile(r"//.*$")
BLOCK_COMMENT = re.compile(r"/\*.*?\*/", re.DOTALL)
ASYNC_VOID = re.compile(r"\basync\s+void\s+(\w+)\s*\(([^)]*)\)")
DISPOSABLES = "FileStream|StreamReader|StreamWriter|BinaryReader|BinaryWriter|MemoryStream|SqlConnection|SqlCommand|HttpClient|TcpClient|Process|SemaphoreSlim|CancellationTokenSource|Timer|WebClient"
CREATION = re.compile(r"^\s*(?!using\b|return\b|private\b|public\b|protected\b|internal\b|static\b|readonly\b|this\.|_)(?:var|[\w<>\[\]?.]+)\s+(\w+)\s*=\s*new\s+(?:" + DISPOSABLES + r")\s*[(<]")


def blank(match: re.Match) -> str:
    """Funkcja zastępuje fragment spacjami z zachowaniem podziałów wierszy."""
    return re.sub(r"[^\n]", " ", match.group(0))


def clean(text: str) -> list[str]:
    """Funkcja zwraca wiersze bez komentarzy i z napisami zastąpionymi spacjami, z zachowaniem numeracji wierszy."""
    return [LINE_COMMENT.sub("", line) for line in STRING.sub(blank, BLOCK_COMMENT.sub(blank, text)).split("\n")]


def async_void(path: str, lines: list[str]) -> list[Finding]:
    """Funkcja zwraca metody `async void` z wyjątkiem obsług zdarzeń (parametry `sender` albo `EventArgs`)."""
    found = []
    for number, line in enumerate(lines, 1):
        match = ASYNC_VOID.search(line)
        if match and "EventArgs" not in match.group(2) and "sender" not in match.group(2):
            found.append(Finding("cs.async-void", path, number, match.start() + 1, f"metoda `{match.group(1)}` jest `async void`: wyjątek z niej nie trafi do wywołującego, tylko zakończy proces, a zakończenia nie da się awaitować.",
                                 "Zmień zwracany typ na `Task` (albo `ValueTask`) i czekaj na wynik przez `await`.", TECHNIQUE, ECOSYSTEM))
    return found


def undisposed(path: str, lines: list[str]) -> list[Finding]:
    """Funkcja zwraca obiekty jednorazowe przypisane do zmiennych lokalnych bez `using` i bez `Dispose` albo `Close` na tej zmiennej w pliku."""
    text = "\n".join(lines)
    found = []
    for number, line in enumerate(lines, 1):
        match = CREATION.match(line)
        if not match:
            continue
        name = re.escape(match.group(1))
        if re.search(rf"\b{name}\s*\??\.\s*(?:Dispose|DisposeAsync|Close)\s*\(|using\s*\(\s*{name}\b|using\s+var\s+{name}\b", text):
            continue
        found.append(Finding("cs.undisposed", path, number, match.start(1) + 1, f"obiekt `{match.group(1)}` implementuje `IDisposable`, ale nie jest zwalniany: uchwyt pliku, połączenia albo gniazda zostaje otwarty do zakończenia procesu.",
                             "Utwórz obiekt w `using var` albo `using (...)`, albo wywołaj `Dispose()` w bloku `finally`.", TECHNIQUE, ECOSYSTEM))
    return found


def analyze_source(path: str, text: str) -> list[Finding]:
    """Funkcja zwraca ustalenia wszystkich reguł dla tekstu pliku C#."""
    lines = clean(text)
    return sorted(async_void(path, lines) + undisposed(path, lines), key=lambda item: (item.line, item.column, item.rule))

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
