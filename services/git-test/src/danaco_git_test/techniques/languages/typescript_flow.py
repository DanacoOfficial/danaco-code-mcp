#!/usr/bin/env python3
# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/git-test/src/danaco_git_test/techniques/languages/typescript_flow.py
# Responsibility:   Own concurrency and performance rules of the TypeScript suite: updates split by await, queries and regular expressions in loops and collections growing without a bound.
# Dependencies:     services/git-test/src/danaco_git_test/techniques/languages/typescript_rules.py, services/git-test/src/danaco_git_test/techniques/languages/loop_blocks.py, services/git-test/src/danaco_git_test/techniques/compat.py
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Reguły współbieżności i wydajności zestawu TypeScript i JavaScript, oparte na analizie wierszy po usunięciu komentarzy i napisów: `ts.atomic-update-race` (odczyt
i zapis zmiennej rozdzielone `await`, na przykład `total += await load()`), `ts.query-in-loop` (zapytanie do bazy z `await` w pętli), `ts.regex-in-loop` (`new RegExp`
ze stałym wzorcem w pętli) i `ts.unbounded-growth` (kolekcja rosnąca w pętli bez końca). Reguły podają plik, wiersz, kolumnę i wyjaśnienie."""
from __future__ import annotations

import re

from danaco_git_test.techniques.compat import Finding
from danaco_git_test.techniques.languages import loop_blocks
from danaco_git_test.techniques.languages.loop_blocks import indent
from danaco_git_test.techniques.languages.typescript_rules import clean

ECOSYSTEM = "typescript"
TECHNIQUE = "typescript-flow"
LOOP_START = re.compile(r"^\s*(?:for|while)\b")
FOREVER = re.compile(r"^\s*(?:while\s*\(\s*(?:true|1)\s*\)|for\s*\(\s*;\s*;\s*\))")
AUGMENTED = re.compile(r"^\s*([\w$.]+)\s*[-+*/]=\s*.*\bawait\b")
REASSIGNED = re.compile(r"^\s*([\w$.]+)\s*=\s*\1\s*[-+*/]\s*.*\bawait\b")
FUNCTION_START = re.compile(r"\bfunction\b|=>|^\s*(?!(?:for|while|if|switch|catch)\b)(?:async\s+)?\w+\s*\([^)]*\)\s*(?::[^{]+)?\{\s*$")
QUERY = re.compile(r"\bawait\b[^;]*\.(?:query|execute|findOne|findUnique|findFirst|findById|findByPk|findMany)\(")
REGEXP_LITERAL = re.compile(r"new\s+RegExp\(\s*\"\"")
GROWTH = (re.compile(r"\b(\w+)\.(?:push|add|unshift|set)\("), re.compile(r"\b(\w+)\[[^\]]*\]\s*=[^=]"))
EXIT = re.compile(r"\b(?:break|return|throw)\b")


def declared_locally(lines: list[str], index: int, name: str) -> bool:
    """Funkcja zwraca prawdę, gdy prosta nazwa jest zadeklarowana (`let`, `var`, `const`) w tej samej funkcji przed wierszem `index`; nazwy z kropką są zawsze współdzielone."""
    if "." in name:
        return False
    declaration = re.compile(rf"\b(?:let|var|const)\s+{re.escape(name)}\b")
    for number in range(index - 1, -1, -1):
        if declaration.search(lines[number]):
            return True
        if FUNCTION_START.search(lines[number]) and indent(lines[number]) < indent(lines[index]):
            return re.search(rf"\b{re.escape(name)}\b", lines[number].split("{")[0]) is not None
    return False


def atomic_updates(path: str, lines: list[str]) -> list[Finding]:
    """Funkcja zwraca aktualizacje zmiennej współdzielonej rozdzielone `await`: wartość odczytana przed oczekiwaniem jest zapisywana po nim, więc równoległe wywołania gubią zmiany."""
    found = []
    for number, line in enumerate(lines):
        match = AUGMENTED.match(line) or REASSIGNED.match(line)
        if match and not declared_locally(lines, number, match.group(1)):
            found.append(Finding("ts.atomic-update-race", path, number + 1, indent(line) + 1, f"`{match.group(1)}` jest odczytywana, a po `await` zapisywana: równoległe wywołania funkcji nadpisują sobie wynik.",
                                 "Poczekaj na wartość do zmiennej pomocniczej i zaktualizuj współdzielony stan jednym przypisaniem po `await`, albo zserializuj wywołania.", TECHNIQUE, ECOSYSTEM))
    return found


def queries_in_loops(path: str, lines: list[str]) -> list[Finding]:
    """Funkcja zwraca zapytania do bazy z `await` w ciele pętli: każdy obrót czeka na osobną wymianę z bazą (wzorzec N+1)."""
    return [Finding("ts.query-in-loop", path, number + 1, indent(lines[number]) + 1, "zapytanie do bazy z `await` jest wykonywane w pętli: każdy obrót czeka na osobną wymianę z bazą (wzorzec N+1).",
                    "Pobierz dane jednym zapytaniem przed pętlą (`IN`, złączenie, `findMany` z listą kluczy) albo uruchom zapytania razem przez `Promise.all`.", TECHNIQUE, ECOSYSTEM)
            for number in loop_blocks.lines_in_loops(lines, LOOP_START, QUERY)]


def regexes_in_loops(path: str, lines: list[str]) -> list[Finding]:
    """Funkcja zwraca `new RegExp` ze stałym wzorcem w ciele pętli: wzorzec jest przetwarzany w każdym obrocie, choć nie zależy od obrotu."""
    return [Finding("ts.regex-in-loop", path, number + 1, indent(lines[number]) + 1, "wyrażenie regularne o stałym wzorcu jest tworzone w pętli: ten sam wzorzec jest przetwarzany w każdym obrocie.",
                    "Utwórz `RegExp` raz przed pętlą albo na poziomie modułu.", TECHNIQUE, ECOSYSTEM)
            for number in loop_blocks.lines_in_loops(lines, LOOP_START, REGEXP_LITERAL)]


def grown(line: str) -> str:
    """Funkcja zwraca nazwę kolekcji powiększanej w wierszu (`push`, `add`, `unshift`, `set` albo zapis elementu) albo pusty napis."""
    for pattern in GROWTH:
        match = pattern.search(line)
        if match:
            return match.group(1)
    return ""


def limited(name: str, body: str) -> bool:
    """Funkcja zwraca prawdę, gdy ciało pętli ogranicza kolekcję: usuwa elementy, opróżnia ją, sprawdza długość albo rozmiar, albo przypisuje ją od nowa."""
    return re.search(rf"\b{re.escape(name)}\.(?:shift|pop|splice|clear|delete|length|size)\b|\b{re.escape(name)}\s*=[^=]", body) is not None


def unbounded_growth(path: str, lines: list[str]) -> list[Finding]:
    """Funkcja zwraca kolekcje rosnące w pętli bez końca (`while (true)`, `for (;;)` bez `break`, `return` i `throw`) bez żadnego ograniczania: pamięć rośnie do wyczerpania."""
    found = []
    for start, end in loop_blocks.find(lines, LOOP_START):
        body = "\n".join(lines[start + 1:end + 1])
        if not FOREVER.match(lines[start]) or EXIT.search(body):
            continue
        for number in range(start + 1, end + 1):
            name = grown(lines[number])
            declared = any(re.search(rf"\b(?:const|let|var)\s+{re.escape(name)}\b[^=]*=\s*(?:\[\]|\{{\}}|new\s+(?:Map|Set)(?:<[^>]*>)?\(\))", line) for line in lines[:start]) if name else False
            if declared and not limited(name, body):
                found.append(Finding("ts.unbounded-growth", path, number + 1, indent(lines[number]) + 1, f"kolekcja `{name}` rośnie w pętli bez końca i nigdy się nie zmniejsza: zużycie pamięci rośnie bez końca.",
                                     "Ogranicz rozmiar (usuwanie najstarszych elementów po sprawdzeniu `length`) albo opróżniaj kolekcję po przetworzeniu.", TECHNIQUE, ECOSYSTEM))
                break
    return found


def analyze_source(path: str, text: str) -> list[Finding]:
    """Funkcja zwraca ustalenia reguł współbieżności i wydajności dla tekstu pliku TypeScript albo JavaScript, posortowane po wierszu, kolumnie i regule."""
    lines = clean(text)
    found = atomic_updates(path, lines) + queries_in_loops(path, lines) + regexes_in_loops(path, lines) + unbounded_growth(path, lines)
    return sorted(found, key=lambda item: (item.line, item.column, item.rule))

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
