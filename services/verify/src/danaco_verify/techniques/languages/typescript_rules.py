#!/usr/bin/env python3
# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/verify/src/danaco_verify/techniques/languages/typescript_rules.py
# Responsibility:   Own rules of the TypeScript and JavaScript suite: floating promises and any in the module boundaries.
# Dependencies:     services/verify/src/danaco_verify/techniques/compat.py
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Własne reguły zestawu TypeScript i JavaScript ponad lintery, oparte na analizie wierszy po usunięciu komentarzy i napisów: `ts.floating-promise` (wywołanie funkcji
asynchronicznej, `fetch` albo łańcucha `.then` w instrukcji bez `await`, `return`, `void` i `.catch`) oraz `ts.exported-any` (typ `any` w sygnaturze eksportowanej funkcji,
stałej, klasy albo interfejsu, czyli w granicy modułu). Reguły podają plik, wiersz, kolumnę i wyjaśnienie."""
from __future__ import annotations

import re

from danaco_verify.techniques.compat import Finding

ECOSYSTEM = "typescript"
TECHNIQUE = "typescript-rules"
ASYNC_DECLARATIONS = (re.compile(r"\basync\s+function\s*\*?\s*(\w+)"), re.compile(r"\b(?:const|let|var)\s+(\w+)\s*(?::[^=]+)?=\s*async\b"), re.compile(r"^\s*(?:public\s+|private\s+|protected\s+|static\s+)*async\s+(\w+)\s*\("))
STRING = re.compile(r"\"(?:\\.|[^\"\\])*\"|'(?:\\.|[^'\\])*'|`(?:\\.|[^`\\])*`")
LINE_COMMENT = re.compile(r"//.*$")
BLOCK_COMMENT = re.compile(r"/\*.*?\*/", re.DOTALL)
EXPORT = re.compile(r"^\s*export\s+(?!type\s+\{|\*|\{)(?:default\s+)?(?:declare\s+)?(?:abstract\s+)?(?:async\s+)?(function|const|let|var|class|interface|type)\b")
ANY = re.compile(r"(?::|\bas|<|,|\|)\s*any\b(?!\w)|\bany\s*(?:\[\]|>|,|\)|\||=)")
FLOATING_FETCH = re.compile(r"^\s*(?:[\w.]+\.)?fetch\(")
FLOATING_THEN = re.compile(r"^\s*[\w.$()\[\]]+\.then\(")
STATEMENT_START = re.compile(r"^\s*(?:await|return|void|throw|yield)\b")


def clean(text: str) -> list[str]:
    """Funkcja zwraca wiersze pliku bez komentarzy i z napisami zastąpionymi pustymi cudzysłowami, z zachowaniem numeracji wierszy."""
    text = BLOCK_COMMENT.sub(lambda match: re.sub(r"[^\n]", " ", match.group(0)), text)
    return [LINE_COMMENT.sub("", STRING.sub('""', line)) for line in text.split("\n")]


def async_names(lines: list[str]) -> set[str]:
    """Funkcja zwraca nazwy funkcji i metod asynchronicznych zadeklarowanych w pliku."""
    return {match.group(1) for line in lines for pattern in ASYNC_DECLARATIONS for match in [pattern.search(line)] if match}


def has_rejection_handler(line: str) -> bool:
    """Funkcja zwraca prawdę, gdy pierwsze wywołanie `.then(` w wierszu ma drugi argument (obsługę odrzucenia) na poziomie głównym nawiasów."""
    start = line.find(".then(")
    depth = 0
    for char in line[start + len(".then"):]:
        depth += char in "([{"
        depth -= char in ")]}"
        if char == "," and depth == 1:
            return True
        if depth == 0:
            break
    return False


def floating_promises(path: str, lines: list[str]) -> list[Finding]:
    """Funkcja zwraca instrukcje tworzące obietnicę, której nikt nie czeka ani nie obsługuje."""
    names = async_names(lines)
    call = re.compile(r"^\s*(?:this\.|self\.)?(" + "|".join(sorted(map(re.escape, names))) + r")\s*\(.*\)\s*;?\s*$") if names else None
    found = []
    for number, line in enumerate(lines, 1):
        if not line.strip() or STATEMENT_START.match(line) or ".catch(" in line or "await " in line:
            continue
        declaration = any(pattern.search(line) for pattern in ASYNC_DECLARATIONS)
        if declaration:
            continue
        kind = ""
        if call is not None and call.match(line):
            kind = "wywołanie funkcji asynchronicznej"
        elif FLOATING_FETCH.match(line):
            kind = "wywołanie `fetch`"
        elif FLOATING_THEN.match(line) and not has_rejection_handler(line):
            kind = "łańcuch `.then` bez `.catch`"
        if kind:
            found.append(Finding("ts.floating-promise", path, number, len(line) - len(line.lstrip()) + 1, f"{kind} tworzy obietnicę, której wynik i błąd są porzucone: odrzucenie obietnicy pozostanie niezauważone.",
                                 "Dodaj `await`, zwróć obietnicę, dołącz `.catch(...)` albo jawnie oznacz `void` z obsługą błędu.", TECHNIQUE, ECOSYSTEM))
    return found


def exported_any(path: str, lines: list[str]) -> list[Finding]:
    """Funkcja zwraca eksportowane deklaracje z typem `any`: granica modułu traci kontrolę typów u wszystkich wywołujących."""
    found = []
    for number, line in enumerate(lines, 1):
        if EXPORT.match(line) and ANY.search(line):
            found.append(Finding("ts.exported-any", path, number, ANY.search(line).start() + 1, "eksportowana deklaracja używa typu `any`: wywołujący tracą kontrolę typów na granicy modułu.",
                                 "Użyj konkretnego typu, typu ogólnego albo `unknown` ze zawężeniem.", TECHNIQUE, ECOSYSTEM))
    return found


def analyze_source(path: str, text: str) -> list[Finding]:
    """Funkcja zwraca ustalenia wszystkich reguł dla tekstu pliku TypeScript albo JavaScript; pliki deklaracji `.d.ts` i testy są analizowane tak samo."""
    lines = clean(text)
    found = floating_promises(path, lines) + exported_any(path, lines)
    return sorted(found, key=lambda item: (item.line, item.column, item.rule))

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
