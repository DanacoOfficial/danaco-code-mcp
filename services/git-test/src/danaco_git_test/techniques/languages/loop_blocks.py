#!/usr/bin/env python3
# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/git-test/src/danaco_git_test/techniques/languages/loop_blocks.py
# Responsibility:   Locate loops in brace-delimited source after comments and strings are removed, shared by the TypeScript, Go and Rust flow rules.
# Dependencies:     none
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Wspólne wyszukiwanie pętli w kodzie z klamrami (TypeScript, Go, Rust) na wierszach po usunięciu komentarzy i napisów: początek pętli rozpoznaje wzorzec języka,
koniec wyznacza zgodność klamer z pominięciem klamer w nawiasach okrągłych nagłówka, a pętla bez klamer kończy się w następnym wierszu."""
from __future__ import annotations

import re


def indent(line: str) -> int:
    """Funkcja zwraca liczbę białych znaków na początku wiersza."""
    return len(line) - len(line.lstrip())


def loop_end(lines: list[str], start: int) -> int:
    """Funkcja zwraca indeks ostatniego wiersza pętli zaczynającej się w wierszu `start`: klamry w nawiasach okrągłych nagłówka są pomijane, a pętla bez klamer kończy się w następnym wierszu."""
    depth, parens, opened = 0, 0, False
    for index in range(start, len(lines)):
        for char in lines[index]:
            parens += char == "("
            parens -= char == ")"
            if parens <= 0 and char == "{":
                depth, opened = depth + 1, True
            elif parens <= 0 and char == "}":
                depth -= 1
        if opened and depth <= 0:
            return index
        if not opened and index > start:
            return index
    return len(lines) - 1


def find(lines: list[str], start_pattern: re.Pattern[str]) -> list[tuple[int, int]]:
    """Funkcja zwraca pary (wiersz nagłówka, ostatni wiersz) wszystkich pętli, których nagłówek pasuje do wzorca."""
    return [(start, loop_end(lines, start)) for start, line in enumerate(lines) if start_pattern.match(line)]


def lines_in_loops(lines: list[str], start_pattern: re.Pattern[str], match: re.Pattern[str]) -> list[int]:
    """Funkcja zwraca indeksy wierszy w ciałach pętli (bez nagłówków), w których wzorzec `match` znajduje dopasowanie; każdy wiersz najwyżej raz, rosnąco."""
    found: set[int] = set()
    for start, end in find(lines, start_pattern):
        found |= {number for number in range(start + 1, end + 1) if match.search(lines[number])}
    return sorted(found)

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
