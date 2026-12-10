# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/programs/src/danaco_programs/programs_settings.py
# Responsibility:   Ustawienia programu Programs: host programów, tryb pracy, katalogi, limity wyników, przydział programów i wynik w limicie znaków.
# Dependencies:     packages/core/src/danaco_core/assignment.py, packages/core/src/danaco_core/mcp_core.py
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Ustawienia programu Programs odczytywane przy imporcie modułu oraz stan wspólny modułów programu.

Przydział programów (`ASSIGNMENT`, `ASSIGNMENT_STAT`) zmienia się przy przeładowaniu, więc moduły programu czytają go jako atrybut tego
modułu. Funkcję `deliver` i stałą `RESULT_LIMIT` podmienia usługa zdalna (`danaco_remote.program_modules`), więc narzędzia wołają
`programs_settings.deliver`."""
from __future__ import annotations

import os
import pathlib
import socket
import threading

from danaco_core import assignment, config, mcp_environment
from danaco_core import mcp_core as core

#: Host programów Danaco; pusta wartość oznacza, że programy działają na tym hoście (tryb `local`).
NEXUS = config.raw("DANACO_CODE_MCP_NEXUS_HOST") or ""
MODE = (config.raw("DANACO_CODE_MCP_PROGRAMS_MODE") or "").lower() or ("remote" if NEXUS and socket.gethostname() != NEXUS else "local")
LOCAL = MODE == "local"
#: Katalog programów i katalog wymiany zadań leżą na hoście programów: w trybie `remote` ścieżki dotyczą hosta `NEXUS`.
PROGRAMS_HOST_ROOT = mcp_environment.programs_root() if LOCAL else mcp_environment.platform_directory("danaco-programs", host=NEXUS)
NEXUS_CATALOG = os.path.join(PROGRAMS_HOST_ROOT, "catalog")
_catalog_override = config.raw("DANACO_CODE_MCP_CATALOG")
if LOCAL:
    CATALOG = pathlib.Path(_catalog_override or NEXUS_CATALOG)
else:
    _default_cache = pathlib.Path.home() / ".cache"
    CATALOG = pathlib.Path(_catalog_override or
                           pathlib.Path(config.raw("XDG_CACHE_HOME", _default_cache)) / "danaco-programs" / "catalog")
REGISTRY_DIR, SKILLS_DIR = "registry", "skills"
VMS_FILE, CATEGORIES_FILE, ALIASES_FILE = "vms.json", "categories.json", "aliases.json"
CATEGORY_NAMES_FILE = pathlib.Path(__file__).resolve().with_name("categories-names.json")
EXCHANGE = config.raw("DANACO_CODE_MCP_EXCHANGE_DIR") or mcp_environment.platform_directory(
    "danaco-cache", "system", "programs-jobs", host=None if LOCAL else NEXUS)
#: Teksty narzędzi podają nazwę hosta programów: w trybie `local` jest to ten host, w trybie `remote` host `NEXUS`.
PROGRAMS_HOST = mcp_environment.server_name() if LOCAL else NEXUS
GROUP_LIMIT = 500  # Stała ogranicza liczbę znaków opisu kategorii w ProgramsCatalog bez category.
CATEGORY_TEXT_LIMIT = 160  # Stała ogranicza liczbę znaków opisu narzędzia kategorii (pierwsze zdanie opisu kategorii) na poziomie 1.
LIST_LIMIT = 500  # Stała ogranicza liczbę znaków opisu programu w wykazie kategorii i w SearchPrograms (decyzja Danaco Official).
DESCRIBE_LIMIT = 0  # Stała steruje opisem pełnym programu w ProgramsDescribe na poziomie 3: 0 oznacza brak limitu (decyzja Danaco Official).
CATEGORY_QUERY_LIMIT = 30  # Stała ogranicza liczbę pozycji wyniku narzędzia kategorii z polem `query`.
RESULT_LIMIT = 10000  # Stała ogranicza liczbę znaków wyniku narzędzia (MAX_MCP_OUTPUT_TOKENS=4000); reszta trafia do pliku.
SKILL_MARGIN = 700  # Stała rezerwuje znaki na nagłówek skilla, wskazanie pliku i wykaz materiałów dodatkowych.
MAX_RESULT_FILES = 20  # Stała ogranicza liczbę plików wyszczególnionych w odpowiedzi ProgramsRun.
PREVIEW_TARGET_CHARS = 500  # Stała ogranicza liczbę znaków polecenia w zdarzeniu podglądu.
SSH = ["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=15", "-o", "ServerAliveInterval=30"]
VERSION = "4.1.0"
ASSIGNMENT = assignment.from_environment()
ASSIGNMENT_STAT = assignment.signature()
INDEX_LOCK = threading.RLock()
OVERFLOW_DIRECTORY = "danaco-programs-results"
READ_HINT = "`Read`"


def command_env(**extra: str) -> dict[str, str]:
    """Funkcja zwraca środowisko podprocesów z listy dozwolonej, bez zmiennych niosących poświadczenia."""
    return mcp_environment.command_environment(**extra)


def catalog_path(name: str) -> pathlib.Path:
    """Funkcja zwraca ścieżkę pliku `name` w kopii katalogu programów."""
    return CATALOG / name


def clip(text: str, limit: int) -> str:
    """Zwraca tekst w jednym wierszu, najwyżej `limit` znaków (ucięcie na granicy słowa, z wielokropkiem)."""
    flat = " ".join(str(text or "").split())
    if len(flat) <= limit:
        return flat
    cut = flat[: max(limit - 1, 1)]
    return cut[: cut.rfind(" ")].rstrip(" ,;:—-") + "…" if " " in cut[limit // 2:] else cut + "…"


def overflow_dir() -> pathlib.Path:
    """Funkcja zwraca katalog plików z pełną treścią wyników dłuższych niż `RESULT_LIMIT`."""
    return core.overflow_dir(OVERFLOW_DIRECTORY)


def store_overflow(label: str, text: str) -> str:
    """Funkcja zapisuje pełną treść wyniku w pliku (0600) i zwraca jego ścieżkę; pusty napis oznacza nieudany zapis."""
    return core.store_overflow(label, text, OVERFLOW_DIRECTORY)


def deliver(text: str, label: str) -> str:
    """Funkcja zwraca wynik narzędzia w granicach RESULT_LIMIT; dłuższy wynik trafia w całości do pliku, a odpowiedź podaje jego ścieżkę."""
    return core.deliver(text, label, RESULT_LIMIT, OVERFLOW_DIRECTORY)


TOOL_NAMES = {"search": "SearchPrograms", "catalog": "ProgramsCatalog", "describe": "ProgramsDescribe",
              "run": "ProgramsRun", "vm_catalog": "VmCatalog"}


def tool_ref(key: str) -> str:
    """Funkcja zwraca nazwę narzędzia do opisów i komunikatów z jednej tabeli TOOL_NAMES."""
    return f"`{TOOL_NAMES[key]}`"


ArgumentError = core.ArgumentError

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
