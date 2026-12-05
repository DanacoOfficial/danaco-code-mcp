#!/usr/bin/env python3
# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/verify/src/danaco_verify/techniques/languages/go_rules.py
# Responsibility:   Own rules of the Go suite: goroutine leaks and ignored errors above vet and staticcheck.
# Dependencies:     services/verify/src/danaco_verify/techniques/compat.py
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Własne reguły zestawu Go ponad `go vet` i staticcheck, oparte na analizie wierszy po usunięciu komentarzy i napisów: `go.goroutine-leak` (goroutyna uruchomiona
w pętli nieskończonej albo odbierająca z kanału bez `context`, `select` z `ctx.Done()`, `WaitGroup` i zamknięcia kanału) oraz `go.ignored-error` (wynik błędu przypisany do `_`).
Reguły podają plik, wiersz, kolumnę i wyjaśnienie."""
from __future__ import annotations

import re

from danaco_verify.techniques.compat import Finding

ECOSYSTEM = "go"
TECHNIQUE = "go-rules"
STRING = re.compile(r"\"(?:\\.|[^\"\\])*\"|`[^`]*`|'(?:\\.|[^'\\])+'")
LINE_COMMENT = re.compile(r"//.*$")
GO_STATEMENT = re.compile(r"^\s*go\s+func\s*\(")
IGNORED_ERROR = re.compile(r"^\s*(?:\w+\s*,\s*)?_\s*(?::=|=)\s*[\w.]+\(.*\)\s*$")
RECEIVE = re.compile(r"(?:^\s*|[:=(]\s*|\bcase\s+)<-\s*\w+")
INFINITE_LOOP = re.compile(r"\bfor\s*\{")
RANGE_LOOP = re.compile(r"\bfor\s+(?:\w+\s*:=\s*)?range\s+\w+\s*\{")
SAFE_IGNORE = re.compile(r"\b(?:strings|bytes)\.|\bfmt\.(?:Sprint|Sprintf|Sprintln)\b|\bhash\b|\.Write(?:String)?\(|\.Close\(\)")
GUARDS = ("ctx.Done()", "context.", "wg.Done()", "defer wg.", "close(", "done <-", "<-done", "<-ctx", "<-quit", "<-stop", "errgroup")


def clean(text: str) -> list[str]:
    """Funkcja zwraca wiersze pliku bez komentarzy i z napisami zastąpionymi pustymi cudzysłowami, z zachowaniem numeracji."""
    return [LINE_COMMENT.sub("", STRING.sub('""', line)) for line in text.split("\n")]


def block_of(lines: list[str], start: int) -> list[str]:
    """Funkcja zwraca wiersze bloku funkcji anonimowej zaczynającej się w wierszu start (indeks od zera) do pasującego nawiasu klamrowego."""
    depth = 0
    seen = False
    body = []
    for line in lines[start:]:
        body.append(line)
        depth += line.count("{") - line.count("}")
        seen = seen or "{" in line
        if seen and depth <= 0:
            break
    return body


def goroutine_leaks(path: str, lines: list[str]) -> list[Finding]:  # noqa: C901
    """Funkcja zwraca goroutyny bez warunku zakończenia: pętla `for` bez warunku albo odbiór z kanału w goroutynie, która nie ma żadnego strażnika zakończenia."""
    found = []
    whole = "\n".join(lines)
    for index, line in enumerate(lines):
        if not GO_STATEMENT.match(line):
            continue
        body = block_of(lines, index)
        text = "\n".join(body)
        waits = INFINITE_LOOP.search(text) or any(RECEIVE.search(item) for item in body) or (RANGE_LOOP.search(text) and "close(" not in whole)
        if waits and not any(guard in text for guard in GUARDS):
            found.append(Finding("go.goroutine-leak", path, index + 1, len(line) - len(line.lstrip()) + 1, "goroutyna czeka w pętli albo na kanale bez `context`, `WaitGroup` i zamknięcia kanału: po zakończeniu pracy wywołującego zostaje uruchomiona na zawsze.",
                                 "Przekaż `context.Context` i zakończ pętlę w `select` z `ctx.Done()`, albo zamknij kanał i zaczekaj `WaitGroup`.", TECHNIQUE, ECOSYSTEM))
    return found


def ignored_errors(path: str, lines: list[str]) -> list[Finding]:
    """Funkcja zwraca przypisania wyniku wywołania do `_` w miejscu, gdzie wywoływana funkcja zwraca błąd; bezpieczne wywołania (strings, bytes, fmt.Sprint, Write, Close) są pomijane."""
    found = []
    for number, line in enumerate(lines, 1):
        if IGNORED_ERROR.match(line) and not SAFE_IGNORE.search(line):
            found.append(Finding("go.ignored-error", path, number, len(line) - len(line.lstrip()) + 1, "wynik wywołania, w tym błąd, jest przypisany do `_`: niepowodzenie zostanie pominięte bez śladu.",
                                 "Sprawdź `err` i zwróć go, zarejestruj albo opatrz komentarzem uzasadniającym pominięcie.", TECHNIQUE, ECOSYSTEM))
    return found


def analyze_source(path: str, text: str) -> list[Finding]:
    """Funkcja zwraca ustalenia wszystkich reguł dla tekstu pliku Go."""
    lines = clean(text)
    return sorted(goroutine_leaks(path, lines) + ignored_errors(path, lines), key=lambda item: (item.line, item.column, item.rule))

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
