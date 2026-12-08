# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/git-test/src/danaco_git_test/techniques/dependencies/versions.py
# Responsibility:   Parses version ranges of Python and npm specifiers into bounds and decides whether two ranges can be satisfied together.
# Dependencies:     python3 (standard library only)
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Zakresy wersji: zamiana specyfikacji Pythona (`>=1,<2`, `~=1.4`, `==1.*`) i npm (`^1.2.3`, `~1.2`, `>=1 <2`) na granice oraz sprawdzenie, czy dwa zakresy mają część wspólną.
Specyfikacje, których nie da się zinterpretować (alternatywy `||`, adresy, `workspace:`), dają zakres otwarty, więc nie powodują ustalenia."""
from __future__ import annotations

import re

Version = tuple[int, ...]
Bounds = tuple["Version | None", bool, "Version | None", bool]
OPEN: Bounds = (None, False, None, False)
CLAUSE = re.compile(r"^(~=|==|>=|<=|>|<|=|\^|~)?\s*v?([0-9][0-9A-Za-z.*+-]*|[xX*])$")


def parse_version(text: str) -> Version:
    """Funkcja zwraca składniki liczbowe wersji (do czterech) uzupełnione zerami."""
    numbers = [int(item) for item in re.findall(r"\d+", text.split("+")[0].split("-")[0])][:4]
    return tuple(numbers + [0] * (4 - len(numbers)))


def _raise(version: Version, index: int) -> Version:
    """Funkcja zwraca wersję ze zwiększonym składnikiem o numerze index i zerami po nim."""
    return tuple(version[i] + 1 if i == index else (version[i] if i < index else 0) for i in range(len(version)))


def _clause(op: str, text: str, npm: bool) -> Bounds:
    if text in ("x", "X", "*"):
        return OPEN
    parts = text.split(".")
    version = parse_version(text)
    significant = len([item for item in parts if item.isdigit()])
    if "*" in parts or any(item in ("x", "X") for item in parts):
        index = max(significant - 1, 0)
        return (version, False, _raise(version, index), True) if significant else OPEN
    if op in ("", "=", "=="):
        return (version, False, version, False)
    if op == ">=":
        return (version, False, None, False)
    if op == ">":
        return (version, True, None, False)
    if op == "<=":
        return (None, False, version, False)
    if op == "<":
        return (None, False, version, True)
    if op == "^":
        index = next((i for i, item in enumerate(version) if item), 3) if npm else 0
        return (version, False, _raise(version, min(index, 3)), True)
    if op == "~":
        return (version, False, _raise(version, 1 if significant > 1 else 0), True)
    if op == "~=":
        return (version, False, _raise(version, max(significant - 2, 0)), True)
    return OPEN


def bounds(spec: str, npm: bool) -> Bounds:
    """Funkcja zwraca granice zakresu: dolna, czy dolna ostra, górna, czy górna ostra; brak granicy to None. Zakres niezrozumiały jest otwarty."""
    text = spec.strip().strip("()")
    if not text or "||" in text or text.startswith(("workspace:", "file:", "link:", "git", "http", "npm:", "catalog:")):
        return OPEN
    clauses = re.split(r",|\s+(?=[<>=~^]|\d)", text) if npm else text.split(",")
    result: Bounds = OPEN
    for item in clauses:
        item = item.strip()
        if not item or item.startswith("!="):
            continue
        match = CLAUSE.match(item.replace(" ", ""))
        if not match:
            return OPEN
        result = _merge(result, _clause(match.group(1) or "", match.group(2), npm))
    return result


def _merge(first: Bounds, second: Bounds) -> Bounds:
    """Funkcja zwraca część wspólną dwóch zakresów (może być pusta, co wykrywa `is_empty`)."""
    lo, lo_strict = first[0], first[1]
    if second[0] is not None and (lo is None or second[0] > lo or (second[0] == lo and second[1])):
        lo, lo_strict = second[0], second[1]
    hi, hi_strict = first[2], first[3]
    if second[2] is not None and (hi is None or second[2] < hi or (second[2] == hi and second[3])):
        hi, hi_strict = second[2], second[3]
    return lo, lo_strict, hi, hi_strict


def is_empty(value: Bounds) -> bool:
    """Funkcja zwraca prawdę, gdy żadna wersja nie spełnia zakresu."""
    lo, lo_strict, hi, hi_strict = value
    if lo is None or hi is None:
        return False
    return lo > hi or (lo == hi and (lo_strict or hi_strict))


def compatible(first: str, second: str, npm: bool) -> bool:
    """Funkcja zwraca prawdę, gdy istnieje wersja spełniająca oba zakresy."""
    return not is_empty(_merge(bounds(first, npm), bounds(second, npm)))


def satisfies(version: str, spec: str, npm: bool) -> bool:
    """Funkcja zwraca prawdę, gdy wersja spełnia zakres."""
    exact = parse_version(version)
    return not is_empty(_merge(bounds(spec, npm), (exact, False, exact, False)))

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
