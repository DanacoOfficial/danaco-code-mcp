# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/agents/src/danaco_agents/program.py
# Responsibility:   Declares the Agents program of the Danaco MCP server: tools, area AGENTS, account tool filter, AgentStart followed to the end of the agent turn, resources and the session dashboard reader.
# Dependencies:     services/agents/src/danaco_agents/tools.py, services/agents/src/danaco_agents/watch.py
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Program Agents serwera MCP Danaco: narzędzia `AgentStart`, `AgentResult`, `AgentSend`, `AgentStop`, `AgentList`.

Logika agentów leży w pakiecie `danaco_agents` tego repozytorium. Obszar ustawień to `AGENTS`: przełącznik obszaru `DANACO_CODE_MCP_AGENTS_ENABLED`
włącza program, a filtr `DANACO_CODE_MCP_AGENTS_TOOLS_FILTER_ENABLED` z listą `DANACO_CODE_MCP_AGENTS_TOOLS_ALLOWED` ogranicza narzędzia
konta. `DANACO_CODE_MCP_AGENTS_FOLLOW=1` trzyma wywołanie AgentStart do końca tury agenta."""
from __future__ import annotations

import re
import sys
from collections.abc import Callable
from typing import Any

from danaco_agents import storage, tools, watch
from danaco_core import mcp_core as core
from danaco_core import mcp_notify, registry

VERSION = "2.0.0"
AREA = "AGENTS"
#: Stała określa krok czekania na koniec tury agenta (AgentResult wait_s) przy wywołaniu AgentStart otwartym do końca pracy.
FOLLOW_STEP_S = 30
RUNNING_STATES = ("starting", "working")
_WARNED: set[str] = set()


def follow_enabled() -> bool:
    """Zwraca, czy AgentStart czeka na koniec tury agenta (`DANACO_CODE_MCP_AGENTS_FOLLOW`, domyślnie nie); czekanie blokuje model."""
    return core.setting(AREA, "FOLLOW", default=False, kind="bool") is True


def followed_start(start: Callable[[dict], Any], result: Callable[[dict], Any], stop: Callable[[dict], Any]) -> Callable[[dict], Any]:
    """Zwraca obsługę AgentStart otwartą do końca tury agenta.

    Wynik uruchomienia i wynik końcowy trafiają do jednej odpowiedzi; anulowanie wywołania zatrzymuje agenta."""

    def call(arg: dict) -> Any:
        """Uruchamia agenta, a przy włączonym czekaniu odbiera jego wynik końcowy albo zatrzymuje go po anulowaniu wywołania."""
        started = start(arg)
        text = started[0] if isinstance(started, tuple) else started
        found = re.search(r"#(\d+)", str(text))
        if not follow_enabled() or found is None:
            return started
        number = int(found.group(1))
        while True:
            if mcp_notify.cancelled():
                stop({"number": number})
                return f"{text}\n\nWywołanie anulowane: agent #{number} zatrzymany."
            final = result({"number": number, "wait_s": FOLLOW_STEP_S})
            state = final[1].get("state", "") if isinstance(final, tuple) and isinstance(final[1], dict) else ""
            if state not in RUNNING_STATES:
                body = final[0] if isinstance(final, tuple) else final
                return f"{text}\n\n--- wynik agenta #{number} ---\n{body}"

    return call


def tool_definitions() -> dict:
    """Zwraca narzędzia programu z obsługą AgentStart otwartą do końca tury agenta.

    Brak czytelnego `agents.json` daje program bez narzędzi i jedno ostrzeżenie na stderr."""
    try:
        definitions = tools.tool_definitions()
    except (OSError, ValueError, KeyError) as error:
        reason = f"{error.__class__.__name__}: {error}"
        if reason not in _WARNED:
            _WARNED.add(reason)
            print(f"Danaco: program agents: konfiguracja agentów niedostępna ({reason}); narzędzia Agent* pominięte.", file=sys.stderr)
        return {}
    names = tools.TOOL_NAMES
    start = definitions[names["start"]]
    followed = followed_start(start[0], definitions[names["result"]][0], definitions[names["stop"]][0])
    definitions[names["start"]] = (followed, *start[1:])
    return definitions


SERVER = core.Server("Danaco", VERSION, tool_definitions, tools.instructions, area=AREA, gate=tools.gate, known_errors=(storage.AgentError,))


def setup() -> None:
    """Rejestruje zasoby agentów (stan, wynik, wykaz) w rejestrze zasobów rdzenia."""
    watch.register_resources(tools.list_resource_text)


def program() -> registry.ProgramInfo:
    """Zwraca deklarację programu Agents dla serwera zagregowanego Danaco."""
    return registry.ProgramInfo(key="agents", title="Danaco Agents", server=SERVER, setup=setup, readers={"agents": "danaco_agents.registry"}, area=AREA)

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
