<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
<!-- -->
<!-- Module:           services/agents/program.md -->
<!-- Responsibility:   Documents program.md. -->
<!-- Dependencies:     none -->
<!-- Author:           Danaco Official -->
<!-- Version:          1.0.0, 2026-12-05 -->
<!-- License:          see the LICENSE file or https://www.danaco-group.pl -->
# Program Agents

| | |
|---|---|
| **Klucz programu** | `agents` |
| **Pakiet** | `agents/danaco_agents` (punkt wejścia: `danaco_agents.program.program()`) |
| **Źródło** | serwer `/danaco-nexus/danaco-programs/agents/danaco-mcp/danaco-agents-mcp.py`, ładowany z pliku jako moduł `danaco_agents_legacy` (kod logiki nie jest kopiowany) |
| **Zmienna wyłączająca** | `DANACO_CODE_CLI_TOOLS_AGENTS_ENABLED=0` |
| **Grupa startowa** | `DanacoAgents` |

## Narzędzia

| Nazwa w programie | Po build | Źródłowa (pełna nazwa dawna) | Status |
|---|---|---|---|
| Agent Start | `AgentStart` (`mcp__Danaco__AgentStart`) | `danaco_agent_start` (`mcp__danaco-agents-mcp__danaco_agent_start`) | zbudowane |
| Agent Result | `AgentResult` (`mcp__Danaco__AgentResult`) | `danaco_agent_result` (`mcp__danaco-agents-mcp__danaco_agent_result`) | zbudowane |
| Agent Send | `AgentSend` (`mcp__Danaco__AgentSend`) | `danaco_agent_send` (`mcp__danaco-agents-mcp__danaco_agent_send`) | zbudowane |
| Agent Stop | `AgentStop` (`mcp__Danaco__AgentStop`) | `danaco_agent_stop` (`mcp__danaco-agents-mcp__danaco_agent_stop`) | zbudowane |
| Agent List | `AgentList` (`mcp__Danaco__AgentList`) | `danaco_agent_list` (`mcp__danaco-agents-mcp__danaco_agent_list`) | zbudowane |

## Działanie

- Import legacy: `importlib.util.spec_from_file_location`; wpisy `sys.path` dodane przy imporcie (katalog legacy, skrypty hooków
  work-mode) trafiają na koniec listy, aby płaskie moduły legacy (`mcp_core`, `cache`, `activity`…) niczego nie przesłaniały.
- Nazwy: słownik `TOOL_NAMES` legacy jest zmieniany w miejscu na nazwy po build; definicje (krotki: obsługa, tytuł, opis, schemat wejścia,
  adnotacje, schemat wyniku) pochodzą z `tool_definitions()` legacy, schematy wejścia są identyczne. W opisach `danaco_read` -> `Read`,
  `danaco_shell` -> `Bash`.
- Obsługa: każde wywołanie przenosi odnośniki narzędzia z rdzenia legacy do `danaco_core.mcp_core.add_call_link`, zamienia dawne nazwy
  w tekście wyniku, w danych strukturalnych i w komunikatach błędów, zamienia `ArgumentError` legacy na `ArgumentError` rdzenia
  i przekazuje kontekst postępu rdzenia do `mcp_notify.ticker` legacy (`wait_s` w `AgentResult` i `AgentList`).
- Kontrola agenta głównego: `DANACO_CODE_CLI_MAIN_AGENT_BACKGROUND_TOOLS_FILTER_ENABLED=1` i `DANACO_MAIN_AGENT_BACKGROUND_TOOLS_ALLOWED`
  z nazwami dawnymi albo nowymi (także mieszanymi); narzędzie jest dozwolone, gdy jego nazwa nowa albo dawna jest na liście. Lista
  z wartością spoza obu zbiorów nazw albo z powtórzeniem = wszystkie narzędzia dozwolone (jak w legacy).
- `setup()`: dziennik legacy (`notifications/message` o zmianie stanu agenta) wychodzi zapisem rdzenia z nowymi nazwami; zasoby
  `danaco://agent/{number}/status`, `danaco://agent/{number}/result`, `danaco://agents` w `danaco_core.mcp_resources`;
  `notify_updated` obserwatora legacy trafia do subskrypcji rdzenia.
- Brak pliku legacy albo błąd importu: ostrzeżenie na stderr, program bez narzędzi i bez instrukcji; serwer Danaco startuje dalej.

## Testy

`cd /danaco-nexus/danaco-projects/danaco-code-cli/danaco-code-mcp/repository && python3 -m pytest -q -p no:cacheprovider agents/tests`

<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- Support: support@danaco-group.pl -->
