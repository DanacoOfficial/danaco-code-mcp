# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/remote/src/danaco_remote/program_modules.py
# Responsibility:   Dostęp do istniejących programów Programs i Vm.
# Dependencies:     none
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Dostęp do istniejących programów Programs i Vm: przygotowanie środowiska procesu i prezentacja wyników dla użytkowników zdalnych.

Moduły `danaco_programs.server` (z `danaco_programs.programs_settings`), `danaco_vm.pools` i `danaco_vm.catalog` odczytują położenie katalogu programów ze zmiennych
środowiska podczas importu, więc funkcja `prepare_environment` musi zostać wywołana przed `load_modules`. Funkcja
`configure_presentation` zastępuje zapis nadmiarowych wyników do plików na dysku serwera ucięciem wyniku, ponieważ użytkownik
zdalny nie ma dostępu do plików serwera.
"""
from __future__ import annotations

import importlib
import os
import types
from dataclasses import dataclass

from danaco_remote.config import Settings
from danaco_core import config


@dataclass(frozen=True)
class Modules:
    """Klasa grupuje zaimportowane moduły programów, z których usługa zdalna korzysta."""

    server: types.ModuleType
    pools: types.ModuleType
    vm_catalog: types.ModuleType
    run_helpers: types.ModuleType
    zones: types.ModuleType


def prepare_environment(settings: Settings) -> None:
    """Ustawia zmienne środowiska procesu zgodnie z konfiguracją usługi, zanim moduły programów zostaną zaimportowane."""
    config.put("DANACO_CODE_MCP_PROGRAMS_MODE", "local")
    config.put("DANACO_CODE_MCP_CATALOG", str(settings.catalog_path))
    config.put("DANACO_CODE_MCP_CORE_PREVIEW_ENABLED", "0")
    if settings.assignment_file:
        config.put("DANACO_CODE_MCP_ASSIGNMENT", settings.assignment_file)
    else:
        config.remove("DANACO_CODE_MCP_ASSIGNMENT")
    if settings.vm_client_dir:
        config.put("PATH", settings.vm_client_dir + os.pathsep + config.raw("PATH", "/usr/bin:/bin"))


def load_modules() -> Modules:
    """Importuje moduły programów Programs i Vm."""
    return Modules(server=importlib.import_module("danaco_programs.server"), pools=importlib.import_module("danaco_vm.pools"),
                   vm_catalog=importlib.import_module("danaco_vm.catalog"), run_helpers=importlib.import_module("danaco_programs.run"),
                   zones=importlib.import_module("danaco_vm.zones"))


def limit_text(text: str, limit: int) -> str:
    """Ucina tekst na granicy wiersza do `limit` znaków i dopisuje informację o skróceniu."""
    if len(text) <= limit:
        return text
    cut = text[:limit]
    cut = cut[: cut.rfind("\n")] if "\n" in cut[limit // 2:] else cut
    return f"{cut}\n[… pokazano {len(cut)} z {len(text)} znaków; usługa zdalna nie udostępnia pełnej treści]"


def configure_presentation(modules: Modules, limit: int) -> None:
    """Zastępuje w modułach programów zapis nadmiarowych wyników do pliku ucięciem wyniku do `limit` znaków."""
    def cut_two(text: str, label: str) -> str:
        return limit_text(text, limit)

    def cut_three(text: str, pool: str, label: str) -> str:
        return limit_text(text, limit)

    programs_settings = importlib.import_module("danaco_programs.programs_settings")  # Moduł server odczytuje deliver i RESULT_LIMIT z tego modułu.
    setattr(programs_settings, "deliver", cut_two)
    setattr(programs_settings, "RESULT_LIMIT", limit)
    setattr(modules.vm_catalog, "deliver", cut_two)
    setattr(modules.vm_catalog, "RESULT_LIMIT", limit)
    setattr(modules.pools, "clip_result", cut_three)
    setattr(modules.pools, "RESULT_LIMIT", limit)

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
