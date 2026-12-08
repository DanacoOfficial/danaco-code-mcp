#!/usr/bin/env python3
# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/git-test/src/danaco_git_test/areas/design.py
# Responsibility:   Area design: design tokens, brand book and components of the interface.
# Dependencies:     danaco_git_test/area.py, danaco_git_test/registry.py, danaco_git_test/finding.py, danaco_git_test/design_tokens.py
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Obszar `design` (zakresy full i release): tokeny projektu graficznego z plików `design/tokens/*.json` (liść `{"value": "..."}`, lista `pairs` par `[kolor, tło]`), księga znaku
`design/brand` (`README.md` i plik `logo*.svg`) oraz komponenty interfejsu (katalog `components/<nazwa>` albo `komponenty/<nazwa>` z plikiem `<nazwa>.css`). Kolory wpisane wprost
poza definicją zmiennej, odwołania do niezdefiniowanych zmiennych, tokeny nieużywane, kontrast poniżej 4,5 (WCAG AA), komponenty bez tokenów albo bez testu i niekompletna księga znaku
dają ustalenia. Standard interfejsu (przedrostki klas, brak nakładek) sprawdza program `danaco-interface-guard`, którego polecenie zmienia pole `interface_guard_command`
sekcji `areas.design`."""
from __future__ import annotations

import json
import os
import re

from danaco_git_test import design_tokens as tokens
from danaco_git_test.area import Area, AreaContext
from danaco_git_test.finding import Finding
from danaco_git_test.registry import register

TOKEN_DIRECTORY = "design/tokens/"
BRAND_DIRECTORY = "design/brand"
SOURCE_SUFFIXES = (".css", ".scss", ".html", ".js", ".jsx", ".ts", ".tsx", ".vue", ".svelte")
STYLE_SUFFIXES = (".css", ".scss")
EXCLUDED = (TOKEN_DIRECTORY, BRAND_DIRECTORY + "/", "node_modules/", "vendor/", "dist/", "build/")
COMPONENT = re.compile(r"^(.*?(?:components|komponenty))/([^/]+)/[^/]+$")
TEST_NAME = re.compile(r"(?:\.test\.|\.spec\.|_test\.|(?:^|/)test_)")
CONTRAST_MINIMUM = 4.5
GUARD_COMMAND = ["danaco-interface-guard", "file"]


def source_names(ctx: AreaContext) -> list[str]:
    """Funkcja zwraca pliki źródłowe stylów i interfejsu bez plików tokenów, księgi znaku i katalogów zależności."""
    return [name for name in ctx.all_files if name.endswith(SOURCE_SUFFIXES) and not name.startswith(EXCLUDED) and "/node_modules/" not in name]


def locate(text: str, token: str) -> int:
    """Funkcja zwraca numer wiersza pliku tokenów, w którym występuje ostatni człon nazwy tokenu (1, gdy nie znaleziono)."""
    leaf = token.rsplit(".", 1)[-1]
    for number, line in enumerate(text.splitlines(), 1):
        if f'"{leaf}"' in line:
            return number
    return 1


def read_token_file(ctx: AreaContext, name: str) -> tuple[dict[str, object], list, list[Finding]]:
    """Funkcja zwraca tokeny, pary kontrastu i ustalenia o budowie jednego pliku tokenów."""
    text = ctx.read(name)
    try:
        data = json.loads(text)
    except json.JSONDecodeError as error:
        return {}, [], [Finding("design.tokens-invalid", name, error.lineno, error.colno, f"plik tokenów nie jest poprawnym JSON: {error.msg}.", "Popraw składnię pliku tokenów.", "design")]
    if not isinstance(data, dict):
        return {}, [], [Finding("design.tokens-invalid", name, 1, 1, "plik tokenów ma w korzeniu inny typ niż obiekt.", "Zapisz tokeny jako obiekt zagnieżdżony z liśćmi `{\"value\": \"...\"}`.", "design")]
    flat = tokens.flatten({key: node for key, node in data.items() if key != "pairs"})
    found = [Finding("design.tokens-invalid", name, locate(text, token), 1, f"token {token} nie ma niepustej wartości tekstowej.", "Ustaw w liściu pole `value` z niepustym tekstem.", "design")
             for token, value in flat.items() if not isinstance(value, str) or not value.strip()]
    pairs = data.get("pairs", []) if isinstance(data.get("pairs", []), list) else []
    return flat, pairs, found


def collisions(owners: dict[str, str], names: dict[str, int]) -> list[Finding]:
    """Funkcja zwraca ustalenia o tokenach, których nazwy dają tę samą zmienną CSS (`a.b-c` i `a-b.c`)."""
    seen: dict[str, str] = {}
    found = []
    for token in owners:
        name = tokens.variable(token)
        if name in seen:
            found.append(Finding("design.tokens-invalid", owners[token], names[token], 1, f"tokeny {seen[name]} i {token} dają tę samą zmienną {name}.", "Zmień nazwę jednego z tokenów.", "design"))
        seen[name] = token
    return found


def load_tokens(ctx: AreaContext) -> tuple[dict[str, str], list[tuple[str, list]], dict[str, tuple[str, int]], list[Finding]]:
    """Funkcja wczytuje pliki tokenów i zwraca wartości, pary kontrastu, miejsce tokenu (plik, wiersz) i ustalenia o budowie plików."""
    values: dict[str, str] = {}
    pairs: list[tuple[str, list]] = []
    places: dict[str, tuple[str, int]] = {}
    found: list[Finding] = []
    for name in (item for item in ctx.all_files if item.startswith(TOKEN_DIRECTORY) and item.endswith(".json")):
        flat, file_pairs, problems = read_token_file(ctx, name)
        found += problems
        text = ctx.read(name)
        for token, value in flat.items():
            if isinstance(value, str) and value.strip():
                values[token] = value
                places[token] = (name, locate(text, token))
        pairs += [(name, pair) for pair in file_pairs]
    found += collisions({token: place[0] for token, place in places.items()}, {token: place[1] for token, place in places.items()})
    return values, pairs, places, found


def literal_findings(ctx: AreaContext, names: list[str]) -> list[Finding]:
    """Funkcja zwraca ustalenia o kolorach wpisanych wprost w źródłach (poza definicją zmiennej `--nazwa: wartość`)."""
    found = []
    for name in names:
        lines = ctx.read(name).splitlines()
        for number, column, literal in tokens.color_literals("\n".join(lines), name.endswith(STYLE_SUFFIXES)):
            if tokens.definitions(lines[number - 1]):
                continue
            found.append(Finding("design.literal-color", name, number, column, f"kolor {literal} wpisany wprost zamiast tokenu.", "Użyj zmiennej tokenu (`var(--...)`); brakujący kolor dodaj do `design/tokens`.", "design"))
    return found


def undefined_findings(ctx: AreaContext, names: list[str], known: set[str]) -> list[Finding]:
    """Funkcja zwraca ustalenia o odwołaniach `var(--nazwa)` bez wartości zastępczej do zmiennych, których nikt nie definiuje."""
    found = []
    for name in names:
        for number, line in enumerate(ctx.read(name).splitlines(), 1):
            for match in tokens.REFERENCE.finditer(line):
                if match.group(2) == ")" and match.group(1) not in known:
                    found.append(Finding("design.token-undefined", name, number, match.start() + 1, f"zmienna {match.group(1)} nie jest zdefiniowana ani jako token, ani jako właściwość własna.",
                                         "Dodaj token do `design/tokens` albo popraw nazwę zmiennej.", "design"))
    return found


def unused_findings(places: dict[str, tuple[str, int]], used: set[str]) -> list[Finding]:
    """Funkcja zwraca ustalenia o tokenach, do których zmiennej nie odwołuje się żadne źródło."""
    return [Finding("design.token-unused", place[0], place[1], 1, f"token {token} (zmienna {tokens.variable(token)}) nie jest używany w żadnym źródle.", "Użyj tokenu albo usuń go z `design/tokens`.", "design")
            for token, place in places.items() if tokens.variable(token) not in used]


def contrast_findings(values: dict[str, str], pairs: list[tuple[str, list]]) -> list[Finding]:
    """Funkcja zwraca ustalenia o parach `[kolor, tło]`, których kontrast jest niższy niż 4,5 albo które wskazują nieznany token."""
    found = []
    for name, pair in pairs:
        if not (isinstance(pair, list) and len(pair) == 2 and all(isinstance(item, str) for item in pair)):
            found.append(Finding("design.contrast", name, 1, 1, "para kontrastu nie ma postaci [kolor, tło] z nazwami tokenów.", "Zapisz parę jako dwie nazwy tokenów.", "design"))
            continue
        unknown = [item for item in pair if item not in values]
        if unknown:
            found.append(Finding("design.contrast", name, 1, 1, f"para kontrastu wskazuje nieznany token {unknown[0]}.", "Popraw nazwę tokenu w parze.", "design"))
            continue
        first, second = tokens.rgb(values[pair[0]]), tokens.rgb(values[pair[1]])
        ratio = tokens.contrast(first, second) if first and second else CONTRAST_MINIMUM
        if ratio < CONTRAST_MINIMUM:
            found.append(Finding("design.contrast", name, 1, 1, f"kontrast {pair[0]} na {pair[1]} wynosi {ratio:.2f}, a WCAG AA wymaga {CONTRAST_MINIMUM}.", "Zmień kolor tekstu albo tła tak, by kontrast wynosił co najmniej 4,5.", "design"))
    return found


def components(ctx: AreaContext) -> dict[str, list[str]]:
    """Funkcja zwraca komponenty interfejsu: katalog komponentu na jego pliki."""
    grouped: dict[str, list[str]] = {}
    for name in ctx.all_files:
        match = COMPONENT.match(name)
        if match and "/node_modules/" not in name:
            grouped.setdefault(f"{match.group(1)}/{match.group(2)}", []).append(name)
    return grouped


def component_findings(ctx: AreaContext) -> list[Finding]:
    """Funkcja zwraca ustalenia o komponentach: styl bez tokenów i brak testu."""
    found = []
    for directory, files in components(ctx).items():
        base = directory.rsplit("/", 1)[-1]
        style = f"{directory}/{base}.css"
        if style in files and "var(--" not in ctx.read(style):
            found.append(Finding("design.component-without-tokens", style, 1, 1, f"styl komponentu {base} nie używa żadnego tokenu (`var(--...)`).", "Wyrażaj kolory i odstępy zmiennymi tokenów.", "design"))
        tests = [name for name in ctx.all_files if TEST_NAME.search(name) and base in os.path.basename(name)]
        if style in files and not tests:
            found.append(Finding("design.component-without-test", style, 1, 1, f"komponent {base} nie ma testu.", f"Dodaj plik testu o nazwie zawierającej `{base}` (np. `{base}.test.js`).", "design"))
    return found


def brand_findings(ctx: AreaContext) -> list[Finding]:
    """Funkcja zwraca ustalenia o niekompletnej księdze znaku `design/brand`: brak `README.md` albo pliku `logo*.svg`."""
    files = [name for name in ctx.all_files if name.startswith(BRAND_DIRECTORY + "/")]
    if not files:
        return []
    found = []
    if f"{BRAND_DIRECTORY}/README.md" not in files:
        found.append(Finding("design.brand-incomplete", BRAND_DIRECTORY, 1, 1, "księga znaku nie ma pliku README.md z opisem znaku, stref ochronnych i zastosowań.", "Dodaj `design/brand/README.md`.", "design"))
    if not any(re.match(r"logo[^/]*\.svg$", os.path.basename(name)) for name in files):
        found.append(Finding("design.brand-incomplete", BRAND_DIRECTORY, 1, 1, "księga znaku nie ma pliku logo w formacie SVG (`logo*.svg`).", "Dodaj wektorowy plik znaku `design/brand/logo.svg`.", "design"))
    return found


def guard_findings(ctx: AreaContext, configuration: dict) -> list[Finding]:
    """Funkcja zwraca ustalenia programu `danaco-interface-guard` o plikach komponentów (kod 1 to naruszenie standardu, inny kod niezerowy to ustalenie środowiskowe)."""
    command = list(configuration.get("interface_guard_command", GUARD_COMMAND))
    found = []
    for files in components(ctx).values():
        for name in (item for item in files if item.endswith((".css", ".js"))):
            done = ctx.run_program(command[0], [*command[1:], ctx.path(name)])
            if done.code == 1:
                found.append(Finding("design.interface-standard", name, 1, 1, f"standard interfejsu: {(done.stdout + done.stderr).strip()[-300:]}", "Popraw plik według standardu interfejsu z komponentów.", "design"))
            elif done.code != 0:
                return [Finding("environment.interface-guard-failed", name, 1, 1, f"program kontroli interfejsu zakończył się kodem {done.code}: {(done.stderr or done.stdout).strip()[-200:]}",
                                "Sprawdź wywołanie albo ustaw `areas.design.interface_guard_command`.", "design")]
    return found


@register
class Design(Area):
    """Klasa Design sprawdza tokeny projektu, księgę znaku i komponenty interfejsu."""

    id = "design"
    title = "projekt graficzny: tokeny, księga znaku i komponenty"
    scopes = ("full", "release")

    def analyze(self, ctx: AreaContext) -> list[Finding]:
        """Zwraca ustalenia obszaru; repozytorium bez tokenów, księgi znaku i komponentów niczego nie zgłasza."""
        values, pairs, places, found = load_tokens(ctx)
        names = source_names(ctx)
        text = "\n".join(ctx.read(name) for name in names)
        known = {tokens.variable(token) for token in values} | tokens.definitions(text)
        found += literal_findings(ctx, names) + undefined_findings(ctx, names, known)
        found += unused_findings(places, tokens.references(text)) + contrast_findings(values, pairs)
        found += component_findings(ctx) + brand_findings(ctx)
        if components(ctx):
            found += guard_findings(ctx, ctx.area_config(self.id))
        return found

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
