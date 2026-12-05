# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           packages/core/src/danaco_core/assignment.py
# Responsibility:   Przydział programów profilu.
# Dependencies:     none
# Author:           Danaco Official
# Version:          1.0.0, 2026-12-05
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Przydział programów profilu: które programy katalogu widzi i może uruchomić serwer MCP danaco-programs-mcp.

Plik przydziału (JSON) składa `danaco-code-cli` z sekcji `programs` pliku `tools.json` profilu i podaje serwerowi
w zmiennej DANACO_CODE_MCP_ASSIGNMENT (ścieżka do pliku):

    {"categories": ["devops", "security"], "programs": ["ffmpeg9"], "all": false}

- `categories`  nazwy całych kategorii katalogu (wielkość liter i znaki diakrytyczne bez znaczenia);
- `programs`    nazwy pojedynczych poleceń katalogu, dodawane do kategorii;
- `all`         true: cały katalog, listy są pomijane.

Brak zmiennej albo pusta wartość oznacza cały katalog (sesje, które nie mają przydziału, działają bez ograniczenia).
Zmienna ustawiona na plik nieczytelny albo niepoprawny daje katalog pusty z opisem błędu: przydział, którego nie da się
odczytać, nie może otwierać dostępu.
"""
from __future__ import annotations

import json
import os
import re
import unicodedata
from dataclasses import dataclass, field
from . import config

ENV_VARIABLES = ("DANACO_CODE_MCP_ASSIGNMENT",)
# Wzorzec obejmuje znaki rozdzielające słowa polecenia powłoki: odstępy, operatory, nawiasy, przekierowania, cudzysłowy, podstawienia.
SEPARATORS = re.compile(r"[\s;&|()<>`'\"$]+")


def fold(text: str) -> str:
    """Małe litery bez polskich znaków - „dźwięk” pasuje do „dzwiek”."""
    text = text.lower().replace("ł", "l")
    return "".join(c for c in unicodedata.normalize("NFKD", text) if not unicodedata.combining(c))


def category_key(name: str) -> str:
    """Zwraca klucz porównania kategorii: formę bez znaków diakrytycznych, zapisaną małymi literami."""
    return fold(str(name))


@dataclass(frozen=True)
class Assignment:
    all: bool = True
    categories: frozenset[str] = field(default_factory=frozenset)
    programs: frozenset[str] = field(default_factory=frozenset)
    error: str = ""

    @property
    def restricts(self) -> bool:
        return not self.all

    def allows(self, name: str, category: str) -> bool:
        return self.all or name in self.programs or category_key(category) in self.categories

    def outside_assignment(self, command: str, catalog: dict[str, str], aliases: dict[str, str] | None = None) -> list[str]:
        """Programy katalogu (nazwa na kategoria) użyte w poleceniu powłoki, których przydział nie obejmuje.

        Słowo polecenia liczy się jako program po odcięciu ścieżki (`/…/bin/ffmpeg9` to `ffmpeg9`). Wrapper z `aliases`
        (nazwa wrappera na pozycja główna) podlega przydziałowi swojej pozycji głównej. To dodatkowa kontrola komunikatu,
        nie granica bezpieczeństwa: granicę stanowi ścieżka poleceń profilu.
        """
        if self.all:
            return []
        aliases = aliases or {}
        words = {w.rsplit("/", 1)[-1] for w in SEPARATORS.split(command) if w}
        main = {w: aliases.get(w, w) for w in words}
        return sorted(w for w, m in main.items() if m in catalog and not self.allows(m, catalog[m]))


def load(path: str | None) -> Assignment:
    """Przydział z pliku o podanej ścieżce; brak ścieżki daje cały katalog."""
    if not path:
        return Assignment()
    try:
        with open(path, encoding="utf-8") as file:
            data = json.load(file)
    except (OSError, ValueError) as error:
        return _closed(f"nie da się odczytać pliku przydziału {path}: {error}")
    if not isinstance(data, dict):
        return _closed(f"plik przydziału {path} nie jest obiektem JSON")
    everything = data.get("all", False)
    if not isinstance(everything, bool):
        return _closed(f"plik przydziału {path}: pole `all` musi być prawdą albo fałszem")
    lists: dict[str, list[str]] = {}
    for key in ("categories", "programs"):
        value = data.get(key, [])
        if not isinstance(value, list) or not all(isinstance(e, str) for e in value):
            return _closed(f"plik przydziału {path}: pole `{key}` musi być listą nazw")
        lists[key] = value
    return Assignment(all=everything,
                      categories=frozenset(category_key(c) for c in lists["categories"]),
                      programs=frozenset(lists["programs"]))


def from_environment() -> Assignment:
    for variable in ENV_VARIABLES:
        if config.raw(variable):
            return load(config.raw(variable))
    return Assignment()


def _closed(error: str) -> Assignment:
    return Assignment(all=False, error=error)


def signature() -> tuple[int, int] | None:
    """Zwraca stan pliku przydziału (czas modyfikacji w ns, rozmiar); None bez zmiennej albo przy pliku nieczytelnym."""
    for variable in ENV_VARIABLES:
        if config.raw(variable):
            try:
                info = os.stat(config.raw(variable))
            except OSError:
                return None
            return info.st_mtime_ns, info.st_size
    return None


def changed_since(stat: tuple[int, int] | None) -> bool:
    return signature() != stat

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
