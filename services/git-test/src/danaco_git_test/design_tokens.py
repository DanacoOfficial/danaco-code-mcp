#!/usr/bin/env python3
# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/git-test/src/danaco_git_test/design_tokens.py
# Responsibility:   Design tokens: reading of token files, references in style sources and the WCAG contrast of color pairs.
# Dependencies:     none
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Tokeny projektu graficznego. Plik tokenów (`design/tokens/*.json`) to obiekt zagnieżdżony, w którym liść ma postać `{"value": "..."}`; nazwa tokenu to ścieżka z kropkami
(`color.text`), a zmienna CSS to `--` i ścieżka z myślnikami (`--color-text`). Moduł spłaszcza tokeny, znajduje odwołania `var(--…)`, definicje własnych właściwości i kolory
wpisane wprost oraz liczy kontrast WCAG 2.x dwóch kolorów szesnastkowych."""
from __future__ import annotations

import re
from collections.abc import Mapping

REFERENCE = re.compile(r"var\(\s*(--[\w-]+)\s*([,)])")
DEFINITION = re.compile(r"(?<![\w-])(--[\w-]+)\s*:")
COLOR_LITERAL = re.compile(r"#(?:[0-9a-fA-F]{8}|[0-9a-fA-F]{6}|[0-9a-fA-F]{3,4})\b|\b(?:rgb|rgba|hsl|hsla)\(")
NON_STYLE_LITERAL = re.compile(r"(?:(?:color|background|fill|stroke|border|shadow|outline)[\w-]*['\"]?\s*[:=(,]\s*['\"]?#(?:[0-9a-fA-F]{8}|[0-9a-fA-F]{6}|[0-9a-fA-F]{3,4})\b)|\b(?:rgb|rgba|hsl|hsla)\(")
HEX = re.compile(r"^#(?:([0-9a-fA-F])([0-9a-fA-F])([0-9a-fA-F])|([0-9a-fA-F]{2})([0-9a-fA-F]{2})([0-9a-fA-F]{2}))$")


def flatten(data: Mapping, prefix: str = "") -> dict[str, object]:
    """Funkcja spłaszcza drzewo tokenów do słownika nazwa tokenu (ścieżka z kropkami) na wartość z pliku; liść to obiekt z polem `value`."""
    tokens: dict[str, object] = {}
    for key, node in data.items():
        name = f"{prefix}.{key}" if prefix else key
        if isinstance(node, Mapping) and "value" in node:
            tokens[name] = node["value"]
        elif isinstance(node, Mapping):
            tokens.update(flatten(node, name))
    return tokens


def variable(token: str) -> str:
    """Funkcja zwraca nazwę zmiennej CSS tokenu (`color.text` daje `--color-text`)."""
    return "--" + token.replace(".", "-")


def references(text: str, unguarded: bool = False) -> set[str]:
    """Funkcja zwraca nazwy zmiennych użytych przez `var(--…)` w tekście; z `unguarded` tylko użycia bez wartości zastępczej (`var(--a)`, nie `var(--a, 1px)`)."""
    return {name for name, end in REFERENCE.findall(text) if not unguarded or end == ")"}


def definitions(text: str) -> set[str]:
    """Funkcja zwraca nazwy własnych właściwości zdefiniowanych w tekście (`--nazwa: wartość`)."""
    return set(DEFINITION.findall(text))


def color_literals(text: str, css: bool = True) -> list[tuple[int, int, str]]:
    """Funkcja zwraca kolory wpisane wprost (szesnastkowe, `rgb(`, `hsl(`) jako (wiersz, kolumna, tekst).

    Poza arkuszami stylów szesnastkowy kolor liczy się tylko przy właściwości koloru (`color`, `background`, `fill`, `stroke`, `border`, `shadow`, `outline`), bo inaczej kotwica
    `href="#add"` byłaby kolorem."""
    pattern = COLOR_LITERAL if css else NON_STYLE_LITERAL
    return [(number, match.start() + 1, match.group(0)) for number, line in enumerate(text.splitlines(), 1) for match in pattern.finditer(line)]


def rgb(value: str) -> tuple[int, int, int] | None:
    """Funkcja zwraca składowe koloru `#rgb` albo `#rrggbb`; inna postać daje None."""
    match = HEX.match(value.strip())
    if not match:
        return None
    parts = match.groups()
    return tuple(int(part * 2, 16) for part in parts[:3]) if parts[0] else tuple(int(part, 16) for part in parts[3:])  # type: ignore[return-value]


def luminance(color: tuple[int, int, int]) -> float:
    """Funkcja zwraca luminancję względną koloru według WCAG 2.x."""
    channels = [value / 255 for value in color]
    linear = [value / 12.92 if value <= 0.03928 else ((value + 0.055) / 1.055) ** 2.4 for value in channels]
    return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]


def contrast(first: tuple[int, int, int], second: tuple[int, int, int]) -> float:
    """Funkcja zwraca współczynnik kontrastu dwóch kolorów (od 1 do 21)."""
    light, dark = sorted((luminance(first), luminance(second)), reverse=True)
    return (light + 0.05) / (dark + 0.05)

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
