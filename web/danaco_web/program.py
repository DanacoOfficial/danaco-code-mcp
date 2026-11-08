# Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official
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
