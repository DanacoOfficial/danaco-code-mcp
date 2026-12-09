# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/git-test/src/danaco_git_test/techniques/mutant_location.py
# Responsibility:   Location of a surviving mutmut mutant: file, line of the source file, column and the lines before and after the change.
# Dependencies:     python3 (standard library only)
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Miejsce przeżyłego mutanta: różnica z `mutmut show` obejmuje wyciętą funkcję, więc jej wiersz jest przeliczany na wiersz pliku źródłowego."""
from __future__ import annotations

import re

HUNK = re.compile(r"^@{2} -(?P<old>\d+)(?:,\d+)? \+(?P<new>\d+)(?:,\d+)? @{2}")


def mutant_location(diff: str) -> tuple[str, int, int, str, str]:
    """Funkcja wyznacza z różnicy mutanta plik, wiersz różnicy i kolumnę zmiany oraz wiersze przed i po zmianie."""
    path, old_line, removed, added = "", 0, "", ""
    current = 0
    for row in diff.splitlines():
        if row.startswith("--- "):
            path = row[4:].strip()
        match = HUNK.match(row)
        if match:
            current = int(match.group("old"))
            continue
        if not current:
            continue
        if row.startswith("-") and not row.startswith("---") and not removed:
            old_line, removed = current, row[1:]
            current += 1
        elif row.startswith("+") and not row.startswith("+++") and removed and not added:
            added = row[1:]
        elif row.startswith(" "):
            current += 1
    column = next((index for index, (a, b) in enumerate(zip(removed, added)) if a != b), 0) + 1
    return path, old_line, column, removed.strip(), added.strip()


def file_line(source: str, diff: str, line: int) -> int:
    """Funkcja przelicza wiersz różnicy, liczony od początku wyciętej funkcji, na wiersz pliku źródłowego; bez dopasowania zwraca wiersz różnicy."""
    block, start = [], 0
    for row in diff.splitlines():
        match = HUNK.match(row)
        if match:
            start = int(match.group("old"))
        elif start and (row.startswith(" ") or (row.startswith("-") and not row.startswith("---"))):
            block.append(row[1:])
    try:
        with open(source, encoding="utf-8") as stream:
            lines = stream.read().splitlines()
    except (OSError, UnicodeDecodeError):
        return line
    for index in range(len(lines) - len(block) + 1):
        if block and lines[index:index + len(block)] == block:
            return index + 1 + line - start
    return line

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
