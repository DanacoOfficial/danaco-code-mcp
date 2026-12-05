# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/web/src/danaco_web/program.py
# Responsibility:   Program Web serwera Danaco.
# Dependencies:     none
# Author:           Danaco Official
# Version:          1.0.0, 2026-12-05
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Program Web serwera Danaco: narzędzia `Fetch` i `SearchWeb` (kontrakt programu v1)."""
from __future__ import annotations

from danaco_core import mcp_core as core
from danaco_core import registry
from danaco_web import fetch, search

VERSION = fetch.VERSION


def tool_definitions() -> dict:
    """Narzędzia programu pod nazwami po zbudowaniu; SearchWeb znika przy `…_TOOLS_WEB_SEARCH_ENABLED=0`."""
    tools = fetch.tool_definitions()
    if search.enabled():
        tools[search.SEARCH] = search.tool_spec()
    return tools


def instructions() -> str:
    return ("Program Web: Fetch pobiera strony i dane spod adresów http/https z ochroną przed SSRF (adresy prywatne, lokalne i "
            "metadane chmury są zablokowane) i zwraca treść w postaci markdown, tekstu, nagłówków, odnośników lub metadanych; "
            "SearchWeb wyszukuje w sieci i zwraca tytuły, adresy i fragmenty wyników.")


SERVER = core.Server("web", VERSION, tool_definitions, instructions, area=fetch.AREA)


def program() -> registry.ProgramInfo:
    return registry.ProgramInfo(key="web", title="Danaco Web", server=SERVER)

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
