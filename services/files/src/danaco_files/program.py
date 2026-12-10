# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/files/src/danaco_files/program.py
# Responsibility:   Program Files serwera MCP Danaco.
# Dependencies:     none
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Program Files serwera MCP Danaco: narzędzia plikowe `Read`, `Write`, `Edit`, `NotebookEdit`, `Stat`, `SearchFile`, `SearchContent`.

Protokół, filtr konta, pola wspólne i render wyniku zapewnia rdzeń `danaco_core`; narzędzia pochodzą z modułów `read_tools`
i `write_tools` (każdy udostępnia `tool_specs() -> {nazwa: ToolSpec}`). Pętlę stdio prowadzi serwer zagregowany.

Zmienne: `DANACO_CODE_MCP_FILES_ENABLED` (przełącznik grupy; 0 = obszar wyłączony) i zmienne `DANACO_CODE_MCP_FILES_*`.
"""
from __future__ import annotations

from danaco_core import activity, naming, registry
from danaco_core import mcp_core as core
from danaco_core import mcp_settings
from danaco_files import read_tools, write_tools

VERSION = "1.0.0"
TOOL_MODULES = (read_tools, write_tools)
READ_TOOL_FULL_NAME = "mcp__Danaco__Read"
TOOL_NAMES = ("Read", "Write", "Edit", "NotebookEdit", "Stat", "SearchFile", "SearchContent")
INSTRUCTIONS = (
    "Narzędzia plikowe Danaco. Do odczytu plików (tekst, obrazy, PDF, notebooki) służy Read, do szukania plików po nazwie "
    "SearchFile, do szukania treści SearchContent, do metadanych wielu ścieżek Stat. Podstawowe parametry to file_path, "
    "offset, limit, pattern, path, glob i output_mode. Ścieżki chronione (sekrety, klucze) są "
    "odrzucane. Duże wyniki są stronicowane: kolejną stronę zwraca cursor albo offset z końcowego wiersza wyniku."
)
_LOADED: dict | None = None


def load_tools() -> dict:
    """Narzędzia ze wszystkich modułów programu; powtórzona nazwa jest błędem."""
    global _LOADED
    if _LOADED is not None:
        return _LOADED
    tools: dict = {}
    for module in TOOL_MODULES:
        for name, spec in module.tool_specs().items():
            if name in tools:
                raise RuntimeError(f"Narzędzie {name} zarejestrowano w dwóch modułach.")
            tools[name] = spec
    _LOADED = tools
    return tools


SERVER = core.Server("Danaco", VERSION, load_tools, INSTRUCTIONS, area="FILES")


def tools_list() -> list[dict]:
    return SERVER.tools_list()


def register_digests() -> None:
    """Szablony digestu dziennika aktywności dla nazw po zbudowaniu (rdzeń kluczuje je nazwami źródłowymi bez `danaco_`)."""
    for name in TOOL_NAMES:
        short = naming.legacy_short(name)
        if short in activity.DIGESTS:
            activity.DIGESTS.setdefault(name, activity.DIGESTS[short])
        if short in activity.UNCHANGED_DIGESTS:
            activity.UNCHANGED_DIGESTS.setdefault(name, activity.UNCHANGED_DIGESTS[short])


def program() -> registry.ProgramInfo:
    """Funkcja ustawia narzędzie odczytu w komunikatach rdzenia, rejestruje szablony digestu i zwraca opis programu Danaco Files."""
    mcp_settings.READ_TOOL = READ_TOOL_FULL_NAME
    register_digests()
    return registry.ProgramInfo(key="files", title="Danaco Files", server=SERVER)

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
