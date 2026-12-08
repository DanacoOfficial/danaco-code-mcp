#!/usr/bin/env python3
# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/git-test/src/danaco_git_test/techniques/languages/go_flow.py
# Responsibility:   Own concurrency and performance rules of the Go suite: WaitGroup counters raised inside goroutines, locks never released, queries, regular expressions and string joins in loops.
# Dependencies:     services/git-test/src/danaco_git_test/techniques/languages/go_rules.py, services/git-test/src/danaco_git_test/techniques/languages/loop_blocks.py, services/git-test/src/danaco_git_test/techniques/compat.py
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Reguły współbieżności i wydajności zestawu Go, oparte na analizie wierszy po usunięciu komentarzy i napisów: `go.waitgroup-add-in-goroutine` (licznik `WaitGroup`
zwiększany wewnątrz goroutyny), `go.lock-without-unlock` (blokada założona w funkcji bez zwolnienia), `go.query-in-loop` (zapytanie odczytujące w pętli),
`go.regexp-in-loop` (kompilacja stałego wyrażenia w pętli) i `go.string-concat-in-loop` (napis składany operatorem `+=` w pętli). Reguły podają plik, wiersz, kolumnę i wyjaśnienie."""
from __future__ import annotations

import re

from danaco_git_test.techniques.compat import Finding
from danaco_git_test.techniques.languages import loop_blocks
from danaco_git_test.techniques.languages.go_rules import GO_STATEMENT, block_of, clean
from danaco_git_test.techniques.languages.loop_blocks import indent

ECOSYSTEM = "go"
TECHNIQUE = "go-flow"
LOOP_START = re.compile(r"^\s*for\b")
GROUP_ADD = re.compile(r"(?i)\b[\w.]*(?:wg|waitgroup)\w*\.Add\(")
FUNCTION_START = re.compile(r"^func\b")
FUNCTION_END = re.compile(r"^\}")
LOCK = re.compile(r"\b([\w.]+)\.(R?)Lock\(\)")
QUERY = re.compile(r"(?<![\w])(?:\w+\.)*(?:db|tx|conn|database)\.(?:Query|QueryRow|QueryContext|QueryRowContext|Get|Select)\(")
REGEXP = re.compile(r"\bregexp\.(?:MustCompile|Compile)\(\s*\"\"")
TEXT_DECLARATION = re.compile(r"\bvar\s+(\w+)\s+string\b|\b(\w+)\s*:=\s*\"\"")
APPEND_TEXT = re.compile(r"^\s*(\w+)\s*\+=")


def group_adds(path: str, lines: list[str]) -> list[Finding]:
    """Funkcja zwraca zwiększenia licznika `WaitGroup` wewnątrz goroutyny: `Wait` może zakończyć się przed uruchomieniem goroutyny, więc wynik pracy jest gubiony."""
    found: dict[int, Finding] = {}
    for index, line in enumerate(lines):
        if not GO_STATEMENT.match(line):
            continue
        for offset, item in enumerate(block_of(lines, index)):
            if GROUP_ADD.search(item) and index + offset not in found:
                found[index + offset] = Finding("go.waitgroup-add-in-goroutine", path, index + offset + 1, indent(item) + 1, "licznik `WaitGroup` jest zwiększany wewnątrz goroutyny: `Wait` może wrócić, zanim goroutyna się uruchomi.",
                                                "Wywołaj `Add` przed instrukcją `go`, w goroutynie wywołuj tylko `Done`.", TECHNIQUE, ECOSYSTEM)
    return list(found.values())


def functions(lines: list[str]) -> list[tuple[int, int]]:
    """Funkcja zwraca pary (wiersz `func`, wiersz zamykającej klamry w pierwszej kolumnie) funkcji pliku sformatowanego przez gofmt."""
    result, start = [], None
    for index, line in enumerate(lines):
        if start is None and FUNCTION_START.match(line):
            start = index
        if start is not None and (FUNCTION_END.match(line) or (index == start and line.rstrip().endswith("}"))):
            result.append((start, index))
            start = None
    return result


def unreleased_locks(path: str, lines: list[str]) -> list[Finding]:
    """Funkcja zwraca blokady (`Lock`, `RLock`) założone w funkcji, w której ta sama zmienna nigdy nie wywołuje `Unlock` ani `RUnlock`: blokada zostaje na zawsze."""
    found = []
    for start, end in functions(lines):
        text = "\n".join(lines[start:end + 1])
        for number in range(start, end + 1):
            match = LOCK.search(lines[number])
            if match and f"{match.group(1)}.{match.group(2)}Unlock()" not in text:
                found.append(Finding("go.lock-without-unlock", path, number + 1, indent(lines[number]) + 1, f"`{match.group(1)}.{match.group(2)}Lock()` nie ma w tej funkcji zwolnienia: blokada zostaje założona i kolejne wywołania czekają bez końca.",
                                     "Dodaj `defer ...Unlock()` zaraz po założeniu blokady.", TECHNIQUE, ECOSYSTEM))
    return found


def queries_in_loops(path: str, lines: list[str]) -> list[Finding]:
    """Funkcja zwraca zapytania odczytujące bazę w ciele pętli `for`: każdy obrót to osobna wymiana z bazą (wzorzec N+1)."""
    return [Finding("go.query-in-loop", path, number + 1, indent(lines[number]) + 1, "zapytanie odczytujące jest wykonywane w pętli: każdy obrót to osobna wymiana z bazą (wzorzec N+1).",
                    "Pobierz dane jednym zapytaniem przed pętlą (`IN`, złączenie) i przetwarzaj wiersze w pętli.", TECHNIQUE, ECOSYSTEM)
            for number in loop_blocks.lines_in_loops(lines, LOOP_START, QUERY)]


def regexps_in_loops(path: str, lines: list[str]) -> list[Finding]:
    """Funkcja zwraca kompilacje stałego wyrażenia regularnego w ciele pętli: wzorzec jest przetwarzany w każdym obrocie, choć nie zależy od obrotu."""
    return [Finding("go.regexp-in-loop", path, number + 1, indent(lines[number]) + 1, "wyrażenie regularne o stałym wzorcu jest kompilowane w pętli: ten sam wzorzec jest przetwarzany w każdym obrocie.",
                    "Skompiluj wyrażenie raz, w zmiennej pakietu albo przed pętlą.", TECHNIQUE, ECOSYSTEM)
            for number in loop_blocks.lines_in_loops(lines, LOOP_START, REGEXP)]


def text_names(lines: list[str]) -> set[str]:
    """Funkcja zwraca nazwy zmiennych napisowych zadeklarowanych w pliku (`var s string` albo `s := \"\"`)."""
    return {name for line in lines for match in [TEXT_DECLARATION.search(line)] if match for name in match.groups() if name}


def string_concats(path: str, lines: list[str]) -> list[Finding]:
    """Funkcja zwraca składanie napisu operatorem `+=` w ciele pętli: każdy obrót kopiuje cały dotychczasowy napis, więc koszt rośnie kwadratowo."""
    names = text_names(lines)
    return [Finding("go.string-concat-in-loop", path, number + 1, indent(lines[number]) + 1, "napis jest składany operatorem `+=` w pętli: każdy obrót kopiuje cały dotychczasowy napis.",
                    "Użyj `strings.Builder` albo zbierz części i połącz je przez `strings.Join`.", TECHNIQUE, ECOSYSTEM)
            for number in loop_blocks.lines_in_loops(lines, LOOP_START, APPEND_TEXT) if APPEND_TEXT.match(lines[number]).group(1) in names]


def analyze_source(path: str, text: str) -> list[Finding]:
    """Funkcja zwraca ustalenia reguł współbieżności i wydajności dla tekstu pliku Go, posortowane po wierszu, kolumnie i regule."""
    lines = clean(text)
    found = group_adds(path, lines) + unreleased_locks(path, lines) + queries_in_loops(path, lines) + regexps_in_loops(path, lines) + string_concats(path, lines)
    return sorted(found, key=lambda item: (item.line, item.column, item.rule))

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
