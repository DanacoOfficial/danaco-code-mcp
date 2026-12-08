# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/git-test/src/danaco_git_test/registry.py
# Responsibility:   Registry of areas: registration, discovery of built-in and external plugin modules, selection by scope and names.
# Dependencies:     danaco_git_test/area.py, danaco_git_test/settings.py
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Rejestr obszarów: rejestracja dekoratorem, wykrywanie obszarów wbudowanych (pakiet danaco_git_test.areas) i wtyczek zewnętrznych (moduły z DANACO_CODE_MCP_GIT_TEST_PLUGINS)."""
from __future__ import annotations

import importlib
import pkgutil
from collections.abc import Iterable

from danaco_git_test.area import SCOPES, Area

_AREAS: dict[str, Area] = {}


class RegistryError(ValueError):
    """Wyjątek RegistryError oznacza błąd rejestracji albo wyboru obszarów (powtórzony identyfikator, nieznany obszar, nieznany zakres)."""


def register(cls: type[Area]) -> type[Area]:
    """Dekorator rejestrujący klasę obszaru; identyfikator musi być niepusty i unikalny, zakresy z listy SCOPES (staged, changed, full, release)."""
    area = cls()
    if not area.id or not area.title:
        raise RegistryError(f"obszar {cls.__name__} musi mieć niepuste pola id i title")
    if area.id in _AREAS and type(_AREAS[area.id]) is not cls:
        raise RegistryError(f"obszar {area.id} jest już zarejestrowany przez {type(_AREAS[area.id]).__module__}")
    unknown = [scope for scope in area.scopes if scope not in SCOPES]
    if unknown:
        raise RegistryError(f"obszar {area.id}: nieznane zakresy {unknown}; dozwolone {list(SCOPES)}")
    _AREAS[area.id] = area
    return cls


def discover(plugins: Iterable[str] = ()) -> None:
    """Importuje wszystkie moduły pakietu danaco_git_test.areas oraz moduły wtyczek zewnętrznych (rejestrują się przy imporcie)."""
    package = importlib.import_module("danaco_git_test.areas")
    for module in pkgutil.iter_modules(package.__path__):
        importlib.import_module(f"danaco_git_test.areas.{module.name}")
    for name in plugins:
        try:
            importlib.import_module(name)
        except ImportError as error:
            raise RegistryError(f"nie można zaimportować wtyczki {name} (zmienna DANACO_CODE_MCP_GIT_TEST_PLUGINS): {error}") from None


def areas() -> dict[str, Area]:
    """Zwraca zarejestrowane obszary według identyfikatora, w kolejności rejestracji."""
    return dict(_AREAS)


def select(names: Iterable[str] | None, scope: str) -> list[Area]:
    """Zwraca obszary do uruchomienia: wskazane nazwy (nieznana nazwa to RegistryError) albo wszystkie obszary zakresu; kolejność rejestracji."""
    if scope not in SCOPES:
        raise RegistryError(f"zakres {scope!r} nie istnieje; dozwolone {list(SCOPES)}")
    wanted = [name for name in (names or []) if name]
    unknown = [name for name in wanted if name not in _AREAS]
    if unknown:
        raise RegistryError(f"nieznane obszary {unknown}; dostępne {sorted(_AREAS)}")
    return [area for area in _AREAS.values() if (area.id in wanted if wanted else area.runs_in(scope))]

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
