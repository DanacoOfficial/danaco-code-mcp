<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
<!-- -->
<!-- Module:           services/agents/program.md -->
<!-- Responsibility:   Documents the Agents program of the Danaco MCP server: key, package, area, tools and operation. -->
<!-- Dependencies:     none -->
<!-- Author:           Danaco Official -->
<!-- Version:          2.0.0, 2026-12-06 -->
<!-- License:          see the LICENSE file or https://www.danaco-group.pl -->
# Program Agents

| | |
|---|---|
| **Klucz programu** | `agents` |
| **Pakiet** | `services/agents/src/danaco_agents` (punkt wejścia: `danaco_agents.program.program()`) |
| **Źródło** | pakiet `danaco_agents` tego repozytorium; program nie ładuje kodu spoza repozytorium |
| **Obszar ustawień** | `AGENTS` |
| **Zmienna wyłączająca** | `DANACO_CODE_MCP_AGENTS_ENABLED=0` |
| **Grupa startowa** | `DanacoAgents` |

## Narzędzia

| Nazwa w programie | Pełna nazwa | Dawna nazwa | Rodzaj |
|---|---|---|---|
| Agent Start | `mcp__Danaco__AgentStart` | `mcp__danaco-agents-mcp__danaco_agent_start` | zmiana |
| Agent Result | `mcp__Danaco__AgentResult` | `mcp__danaco-agents-mcp__danaco_agent_result` | odczyt, wynik strukturalny |
| Agent Send | `mcp__Danaco__AgentSend` | `mcp__danaco-agents-mcp__danaco_agent_send` | zmiana |
| Agent Stop | `mcp__Danaco__AgentStop` | `mcp__danaco-agents-mcp__danaco_agent_stop` | zmiana |
| Agent List | `mcp__Danaco__AgentList` | `mcp__danaco-agents-mcp__danaco_agent_list` | odczyt |

## Działanie

- Definicje narzędzi (obsługa, tytuł, opis, schemat wejścia, adnotacje, schemat wyniku) daje `danaco_agents.tools.tool_definitions()`;
  schemat AgentStart wymienia typy i modele z `agents.json` repozytorium konfiguracji (`/danaco-nexus/danaco-config/danaco-server-config/hooks/work-mode/agents.json`).
  Brak czytelnego `agents.json` daje program bez narzędzi i jedno ostrzeżenie na stderr; serwer Danaco startuje dalej.
- Filtr narzędzi konta: `DANACO_CODE_MCP_AGENTS_TOOLS_FILTER_ENABLED=1` z listą `DANACO_CODE_MCP_AGENTS_TOOLS_ALLOWED` (nazwy `Agent*`).
  Lista `tools/list` zostaje pełna; odmowa zapada przy wywołaniu.
- `DANACO_CODE_MCP_AGENTS_FOLLOW=1`: AgentStart czeka na koniec tury agenta krokami po 30 s i zwraca wynik końcowy; anulowanie wywołania
  zatrzymuje agenta. Domyślnie AgentStart wraca od razu z numerem agenta.
- `setup()`: zasoby `danaco://agent/{number}/status`, `danaco://agent/{number}/result`, `danaco://agents` w `danaco_core.mcp_resources`.
  Obserwator rejestru (`danaco_agents.watch`) startuje przy AgentStart i AgentSend i wysyła powiadomienia o zmianie stanu agenta.
- Sekcja `agents` pulpitu sesji czyta `danaco_agents.registry.read_state`.
- Logika agentów, polecenia, pliki stanu i pełna tabela zmiennych konta: `services/agents/README.md`.

## Testy

`cd /danaco-nexus/danaco-projects/danaco-code-cli/danaco-code-mcp/repository && PYTHONPATH=tests/support python3 -m pytest -q -p no:cacheprovider -p isolated_environment services/agents/tests`

<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- Support: support@danaco-group.pl -->
