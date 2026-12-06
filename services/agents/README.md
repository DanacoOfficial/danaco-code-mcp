<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
<!-- -->
<!-- Module:           services/agents/README.md -->
<!-- Responsibility:   Documents the danaco_agents package: modules, commands, state files, account variables and the table of former and new variable names. -->
<!-- Dependencies:     none -->
<!-- Author:           Danaco Official -->
<!-- Version:          1.0.0, 2026-12-06 -->
<!-- License:          see the LICENSE file or https://www.danaco-group.pl -->
# Pakiet danaco_agents: agenci w tle

Pakiet `danaco_agents` zawiera całą logikę agentów w tle: narzędzia MCP programu Agents, proces w tle agenta, widoki dla Danaco Official
i interfejs dla hooka trybów pracy. Pakiet nie ładuje kodu z katalogu `/danaco-nexus/danaco-programs/agents/danaco-mcp/`; dawne pliki
`danaco-agents-mcp.py`, `background_agents.py`, `agent_watch.py`, `agent_display.py` i `agent_registry.py` zastępują moduły tego pakietu.
Plik `danaco-agents.py` (dawny wariant serwera bez użytkowników) nie został przeniesiony.

## Moduły

| Moduł | Odpowiedzialność |
|---|---|
| `program.py` | deklaracja programu `agents` (obszar `AGENTS`), AgentStart otwarty do końca tury przy `DANACO_CODE_MCP_AGENTS_FOLLOW=1`, zasoby |
| `tools.py` | narzędzia `AgentStart`, `AgentResult`, `AgentSend`, `AgentStop`, `AgentList`: schematy, kontrola argumentów, odnośniki, wyniki strukturalne |
| `tool_texts.py` | instrukcje serwera i opisy pięciu narzędzi programu |
| `background.py` | interfejs publiczny dla narzędzi, polecenia `danaco-agents` i hooka trybów pracy |
| `launch.py` | uruchomienie agenta: rola, typ, model, wysiłek, limit tur, budżet, zakres zapisu, limity sesji |
| `workspace.py` | otoczenie agenta: role, katalogi sesji i zespołu, zakresy zapisu i ich kolizje, drzewo robocze git, budżet zespołu, profil i konto modelu sesji |
| `messages.py` | wiadomości do agenta, wznowienie zakończonego agenta, zatrzymanie, oczekiwanie na wynik |
| `events.py` | zdarzenia dla agenta głównego: koniec tury, prośba agenta, powiadomienia przy kroku i czuwanie (wybudzenie sesji) |
| `views.py` | teksty: opis agenta, wynik skrócony i pełny, wykaz `/team-agents-list`, podgląd `/team-agents-preview` |
| `runner.py` | proces w tle agenta: launcher Danaco Code CLI, skrzynka, przebieg, budżet, czas pracy, zatrzymanie |
| `policy.py` | zasady konta: konfiguracja `agents.json` z nadpisaniami, odmowy, głębokość, limit startów naraz |
| `settings.py` | odczyt zmiennych `DANACO_CODE_MCP_AGENTS_*` i zasady przekazywane procesom agentów pod nazwami hooka |
| `storage.py` | położenie i odczyt stanu agentów, moduły hooka trybów pracy, dziennik sesji |
| `processes.py` | uruchomienie i zakończenie procesu w tle, rezerwacja w pułapie łącznym 1000 agentów serwera |
| `registry.py` | rejestr agentów wszystkich sesji serwera, dane podglądu `preview.json` dla aplikacji desktop |
| `watch.py` | obserwator rejestru sesji (powiadomienia MCP o zmianie stanu) i zasoby `danaco://agent/{number}/status`, `…/result`, `danaco://agents` |
| `display.py` | układ komunikatów: cel, zadanie, wiadomość, konto modelu z limitem, liczniki |
| `cli.py` | polecenie `danaco-agents` |

## Polecenia

| Polecenie | Działanie | Kody wyjścia |
|---|---|---|
| `services/agents/bin/danaco-agents runner <katalog agenta>` | proces w tle agenta; uruchamia go program Agents przez `python3 -I` | 0 koniec tury albo zatrzymanie, 1 błąd agenta, 2 brak `agent.json` |
| `services/agents/bin/danaco-agents list <sesja>` | wykaz agentów sesji | 0 wykonano, 2 błędne wywołanie |
| `services/agents/bin/danaco-agents preview <sesja> <nr>` | ostatnie kroki przebiegu agenta | 0, 1 nieznany agent, 2 |
| `services/agents/bin/danaco-agents send <sesja> <nr> <treść>` | wiadomość Danaco Official do agenta (wznawia zakończonego) | 0, 1 odmowa, 2 |
| `services/agents/bin/danaco-agents stop <sesja> <nr>` | zatrzymanie agenta (SIGTERM po 15 s łaski) | 0, 1, 2 |
| `services/agents/bin/danaco-agents result <sesja> <nr>` | stan i wynik agenta | 0, 1, 2 |
| `services/agents/bin/danaco-agents-registry preview` | dane podglądu agentów wszystkich sesji na stdout (JSON) | 0 |
| `services/agents/bin/danaco-agents-registry publish [sekundy] [--once]` | cykliczny zapis `preview.json` (usługa systemowa podglądu, domyślnie co 2 s) | 0, 1 błąd zapisu, 2 |

Moduł zgodności `deploy/compat/agents/background_agents.py` kopiuje się do `/danaco-nexus/danaco-programs/agents/danaco-mcp/background_agents.py`.
Hook trybów pracy importuje go z tego katalogu; moduł dołącza pakiety wydania produkcyjnego `/danaco-nexus/danaco-programs/agents/danaco-code-mcp`
i przyjmuje dawne nazwy funkcji (`zatrzymaj`, `zglos`, `message`) oraz argumentów (`katalog_roboczy`, `czekaj_s`, `zyje`, `z_zadaniem`,
`wiadomosc`, `wiadomosc_od`). Wywołany jako program przekazuje dawne podpolecenia `lista`, `podglad`, `napisz`, `zatrzymaj`, `wynik`
i `runner` do `danaco-agents`.

## Pliki stanu

Stan agentów konta leży w `/danaco-nexus/danaco-cache/accounts/<konto>/agenci-w-tle/<sesja>/<nr>/` (prawa 0700). Nazwy plików i pola
`agent.json` są wspólne z hookiem trybów pracy i zostają bez zmian.

| Plik | Zawartość | Pisarz |
|---|---|---|
| `agent.json` | stan (`uruchamianie`, `pracuje`, `gotowy`, `zakonczony`, `blad`, `zatrzymany`), model, profil, zadanie, wynik, koszt, zakres zapisu | program Agents przy starcie, potem wyłącznie proces w tle |
| `przebieg.jsonl` | strumień stream-json procesu Danaco Code CLI i wiadomości ze skrzynki | proces w tle |
| `skrzynka/NNNN.json` | wiadomości do agenta; odebrane mają przyrostek `.odebrane` | program Agents, hook |
| `prosby/NNNN.json` | prośby agenta do agenta głównego; dostarczone mają przyrostek `.dostarczone` | proces agenta (hook) |
| `zatrzymaj`, `powiadomiono` | znacznik zatrzymania i znacznik dostarczenia końca tury | program Agents, hook |
| `wynik.txt` | pełny wynik agenta (prawa 0600) | program Agents |
| `runner.log`, `stderr.log` | wyjście procesu w tle i stderr Danaco Code CLI | proces w tle |

Rejestr agentów wszystkich sesji leży w `/danaco-nexus/danaco-cache/system/background-agents/` (wpis `<konto>.<sesja>.<nr>.json`, plik `preview.json`).

## Zmienne konta

Zmienne ustawia plik konta sesji; serwer MCP dziedziczy je ze środowiska sesji. Głowa grupy (`…_ENABLED`) równa `1` włącza grupę, a członkowie
grupy działają tylko przy włączonej głowie. Wartość spoza przyjmowanych oznacza wartość domyślną. Kod czyta wyłącznie nowe nazwy; okresu
przejściowego nie ma. Rejestr zmiennych z rodzajem i wartością domyślną: `packages/core/src/danaco_core/config.py` i `.env.example`.

Program Agents korzysta z przełączników obszaru `DANACO_CODE_MCP_AGENTS_ENABLED`, `DANACO_CODE_MCP_AGENTS_TOOLS_FILTER_ENABLED`
i `DANACO_CODE_MCP_AGENTS_TOOLS_ALLOWED` (rdzeń `danaco_core`). Lista dozwolonych narzędzi zawiera nazwy `AgentStart`, `AgentResult`,
`AgentSend`, `AgentStop`, `AgentList`; dawne nazwy `danaco_agent_*` nie są już rozpoznawane.

Zasady wykonywane przez hook w procesie agenta w tle i w procesie orkiestratora konto ustawia pod nazwami `DANACO_CODE_MCP_AGENTS_BACKGROUND_*`
i `DANACO_CODE_MCP_AGENTS_ORCHESTRATOR_*`; program Agents zapisuje je w `agent.json` (`zmienne_konta`) i przekazuje procesowi agenta pod nazwami,
które czyta hook (kolumna „Nazwa w procesie agenta”).

### Tabela nazw dawnych i nowych

| Nazwa dawna (plik konta) | Nazwa nowa (plik konta) | Nazwa w procesie agenta |
|---|---|---|
| `DANACO_CODE_CLI_MAIN_AGENT_BACKGROUND_TOOLS_FILTER_ENABLED` | `DANACO_CODE_MCP_AGENTS_TOOLS_FILTER_ENABLED` | — |
| `DANACO_MAIN_AGENT_BACKGROUND_TOOLS_ALLOWED` | `DANACO_CODE_MCP_AGENTS_TOOLS_ALLOWED` | — |
| `DANACO_CODE_CLI_BACKGROUND_AGENTS_LAUNCH_ENABLED` | `DANACO_CODE_MCP_AGENTS_LAUNCH_ENABLED` | — |
| `DANACO_CODE_CLI_BACKGROUND_AGENTS_RUNNING_LIMIT` | `DANACO_CODE_MCP_AGENTS_RUNNING_LIMIT` | — |
| `DANACO_CODE_CLI_BACKGROUND_AGENTS_START_BURST_LIMIT` | `DANACO_CODE_MCP_AGENTS_START_BURST_LIMIT` | — |
| `DANACO_CODE_CLI_BACKGROUND_AGENTS_START_BURST_WINDOW_SECONDS` | `DANACO_CODE_MCP_AGENTS_START_BURST_WINDOW_SECONDS` | — |
| `DANACO_CODE_CLI_BACKGROUND_AGENTS_ALLOWED_MODELS` | `DANACO_CODE_MCP_AGENTS_ALLOWED_MODELS` | — |
| `DANACO_CODE_CLI_BACKGROUND_AGENTS_DEFAULT_MODEL` | `DANACO_CODE_MCP_AGENTS_DEFAULT_MODEL` | — |
| `DANACO_CODE_CLI_BACKGROUND_AGENTS_NOTIFY` | `DANACO_CODE_MCP_AGENTS_NOTIFY` | — |
| `DANACO_CODE_CLI_BACKGROUND_AGENTS_COST_LIMIT_ENABLED` | `DANACO_CODE_MCP_AGENTS_SESSION_COST_LIMIT_ENABLED` | — |
| `DANACO_CODE_CLI_BACKGROUND_AGENTS_SESSION_COST_MAX_USD` | `DANACO_CODE_MCP_AGENTS_SESSION_COST_MAX_USD` | — |
| `DANACO_CODE_CLI_BACKGROUND_AGENTS_TOTAL_LIMIT_ENABLED` | `DANACO_CODE_MCP_AGENTS_SESSION_TOTAL_LIMIT_ENABLED` | — |
| `DANACO_CODE_CLI_BACKGROUND_AGENTS_SESSION_TOTAL_MAX` | `DANACO_CODE_MCP_AGENTS_SESSION_TOTAL_MAX` | — |
| `DANACO_CODE_CLI_BACKGROUND_AGENTS_TEAM_BUDGET_ENABLED` | `DANACO_CODE_MCP_AGENTS_TEAM_BUDGET_ENABLED` | — |
| `DANACO_CODE_CLI_BACKGROUND_AGENTS_TEAM_BUDGET_USD` | `DANACO_CODE_MCP_AGENTS_TEAM_BUDGET_USD` | — |
| `DANACO_CODE_CLI_WORKFLOW_ORCHESTRATOR_MODE` | `DANACO_CODE_MCP_AGENTS_ORCHESTRATION_ENABLED` | — |
| `DANACO_CODE_CLI_WORKFLOW_ORCHESTRATOR_HELPERS_LIMIT` | `DANACO_CODE_MCP_AGENTS_ORCHESTRATOR_HELPERS_LIMIT` | — |
| `DANACO_CODE_CLI_WORKFLOW_HELPERS_MODEL_FORCE_ENABLED` | `DANACO_CODE_MCP_AGENTS_ORCHESTRATOR_HELPERS_MODEL_FORCE_ENABLED` | — |
| `DANACO_CODE_CLI_WORKFLOW_HELPERS_MODEL` | `DANACO_CODE_MCP_AGENTS_ORCHESTRATOR_HELPERS_MODEL` | — |
| `DANACO_CODE_CLI_WORKFLOW_ORCHESTRATOR_WORKFLOWS_ENABLED` | `DANACO_CODE_MCP_AGENTS_ORCHESTRATOR_WORKFLOWS_ENABLED` | — |
| `DANACO_CODE_CLI_BACKGROUND_AGENT_TYPES_FILTER_ENABLED` | `DANACO_CODE_MCP_AGENTS_TYPES_FILTER_ENABLED` | — |
| `DANACO_CODE_CLI_BACKGROUND_AGENT_TYPES_ALLOWED` | `DANACO_CODE_MCP_AGENTS_TYPES_ALLOWED` | — |
| `DANACO_CODE_CLI_BACKGROUND_AGENT_DEFAULT_TYPE` | `DANACO_CODE_MCP_AGENTS_DEFAULT_TYPE` | — |
| `DANACO_CODE_CLI_BACKGROUND_AGENT_ROLES_FILTER_ENABLED` | `DANACO_CODE_MCP_AGENTS_ROLES_FILTER_ENABLED` | — |
| `DANACO_CODE_CLI_BACKGROUND_AGENT_ROLES_ALLOWED` | `DANACO_CODE_MCP_AGENTS_ROLES_ALLOWED` | — |
| `DANACO_CODE_CLI_BACKGROUND_AGENT_ROLE_REQUIRED` | `DANACO_CODE_MCP_AGENTS_ROLE_REQUIRED` | — |
| `DANACO_CODE_CLI_BACKGROUND_AGENT_EFFORT_LIMIT_ENABLED` | `DANACO_CODE_MCP_AGENTS_EFFORT_LIMIT_ENABLED` | — |
| `DANACO_CODE_CLI_BACKGROUND_AGENT_EFFORT_MAX` | `DANACO_CODE_MCP_AGENTS_EFFORT_MAX` | — |
| `DANACO_CODE_CLI_BACKGROUND_AGENT_EFFORT_DEFAULT` | `DANACO_CODE_MCP_AGENTS_EFFORT_DEFAULT` | — |
| `DANACO_CODE_CLI_BACKGROUND_AGENT_TURNS_LIMIT_ENABLED` | `DANACO_CODE_MCP_AGENTS_TURNS_LIMIT_ENABLED` | — |
| `DANACO_CODE_CLI_BACKGROUND_AGENT_TURNS_MAX` | `DANACO_CODE_MCP_AGENTS_TURNS_MAX` | — |
| `DANACO_CODE_CLI_BACKGROUND_AGENT_TURNS_DEFAULT` | `DANACO_CODE_MCP_AGENTS_TURNS_DEFAULT` | — |
| `DANACO_CODE_CLI_BACKGROUND_AGENT_BUDGET_LIMIT_ENABLED` | `DANACO_CODE_MCP_AGENTS_BUDGET_LIMIT_ENABLED` | — |
| `DANACO_CODE_CLI_BACKGROUND_AGENT_BUDGET_MAX_USD` | `DANACO_CODE_MCP_AGENTS_BUDGET_MAX_USD` | — |
| `DANACO_CODE_CLI_BACKGROUND_AGENT_BUDGET_DEFAULT_USD` | `DANACO_CODE_MCP_AGENTS_BUDGET_DEFAULT_USD` | — |
| `DANACO_CODE_CLI_BACKGROUND_AGENT_BUDGET_REQUIRED` | `DANACO_CODE_MCP_AGENTS_BUDGET_REQUIRED` | — |
| `DANACO_CODE_CLI_BACKGROUND_AGENT_TYPE_LIMITS_ENABLED` | `DANACO_CODE_MCP_AGENTS_TYPE_LIMITS_ENABLED` | — |
| `DANACO_CODE_CLI_BACKGROUND_AGENT_GENERAL_RUNNING_MAX` | `DANACO_CODE_MCP_AGENTS_GENERAL_RUNNING_MAX` | — |
| `DANACO_CODE_CLI_BACKGROUND_AGENT_RESEARCH_RUNNING_MAX` | `DANACO_CODE_MCP_AGENTS_RESEARCH_RUNNING_MAX` | — |
| `DANACO_CODE_CLI_BACKGROUND_AGENT_EXECUTOR_RUNNING_MAX` | `DANACO_CODE_MCP_AGENTS_EXECUTOR_RUNNING_MAX` | — |
| `DANACO_CODE_CLI_BACKGROUND_AGENT_PLANNING_RUNNING_MAX` | `DANACO_CODE_MCP_AGENTS_PLANNING_RUNNING_MAX` | — |
| `DANACO_CODE_CLI_BACKGROUND_AGENT_VERIFIER_RUNNING_MAX` | `DANACO_CODE_MCP_AGENTS_VERIFIER_RUNNING_MAX` | — |
| `DANACO_CODE_CLI_BACKGROUND_AGENT_ORCHESTRATOR_RUNNING_MAX` | `DANACO_CODE_MCP_AGENTS_ORCHESTRATOR_RUNNING_MAX` | — |
| `DANACO_CODE_CLI_BACKGROUND_AGENT_TASK_SIZE_LIMIT_ENABLED` | `DANACO_CODE_MCP_AGENTS_TASK_SIZE_LIMIT_ENABLED` | — |
| `DANACO_CODE_CLI_BACKGROUND_AGENT_TASK_MIN_CHARS` | `DANACO_CODE_MCP_AGENTS_TASK_MIN_CHARS` | — |
| `DANACO_CODE_CLI_BACKGROUND_AGENT_TASK_MAX_CHARS` | `DANACO_CODE_MCP_AGENTS_TASK_MAX_CHARS` | — |
| `DANACO_CODE_CLI_BACKGROUND_AGENT_DESCRIPTION_REQUIRED` | `DANACO_CODE_MCP_AGENTS_DESCRIPTION_REQUIRED` | — |
| `DANACO_CODE_CLI_BACKGROUND_AGENT_WRITE_SCOPE_REQUIRED_ENABLED` | `DANACO_CODE_MCP_AGENTS_WRITE_SCOPE_REQUIRED_ENABLED` | — |
| `DANACO_CODE_CLI_BACKGROUND_AGENT_WRITE_SCOPE_EXEMPT_TYPES` | `DANACO_CODE_MCP_AGENTS_WRITE_SCOPE_EXEMPT_TYPES` | — |
| `DANACO_CODE_CLI_BACKGROUND_AGENT_WRITE_SCOPE_MAX_PATHS` | `DANACO_CODE_MCP_AGENTS_WRITE_SCOPE_MAX_PATHS` | — |
| `DANACO_CODE_CLI_BACKGROUND_AGENT_WORKTREE_POLICY_ENABLED` | `DANACO_CODE_MCP_AGENTS_WORKTREE_POLICY_ENABLED` | — |
| `DANACO_CODE_CLI_BACKGROUND_AGENT_WORKTREE_FORBIDDEN` | `DANACO_CODE_MCP_AGENTS_WORKTREE_FORBIDDEN` | — |
| `DANACO_CODE_CLI_BACKGROUND_AGENT_WORKTREE_FORCED_TYPES` | `DANACO_CODE_MCP_AGENTS_WORKTREE_FORCED_TYPES` | — |
| `DANACO_CODE_CLI_BACKGROUND_AGENT_WORKDIR_CONFINE_ENABLED` | `DANACO_CODE_MCP_AGENTS_WORKDIR_CONFINE_ENABLED` | — |
| `DANACO_CODE_CLI_BACKGROUND_AGENT_RUNTIME_LIMIT_ENABLED` | `DANACO_CODE_MCP_AGENTS_RUNTIME_LIMIT_ENABLED` | — |
| `DANACO_CODE_CLI_BACKGROUND_AGENT_RUNTIME_SECONDS` | `DANACO_CODE_MCP_AGENTS_RUNTIME_SECONDS` | — |
| `DANACO_CODE_CLI_BACKGROUND_AGENT_IDLE_CLOSE_SECONDS` | `DANACO_CODE_MCP_AGENTS_IDLE_CLOSE_SECONDS` | — |
| `DANACO_CODE_CLI_BACKGROUND_AGENT_RESUME_LIMIT_ENABLED` | `DANACO_CODE_MCP_AGENTS_RESUME_LIMIT_ENABLED` | — |
| `DANACO_CODE_CLI_BACKGROUND_AGENT_RESUME_MAX` | `DANACO_CODE_MCP_AGENTS_RESUME_MAX` | — |
| `DANACO_CODE_CLI_BACKGROUND_AGENT_MESSAGES_MAX` | `DANACO_CODE_MCP_AGENTS_MESSAGES_MAX` | — |
| `DANACO_CODE_CLI_BACKGROUND_AGENT_MODEL_ACCOUNTS_FILTER_ENABLED` | `DANACO_CODE_MCP_AGENTS_MODEL_ACCOUNTS_FILTER_ENABLED` | — |
| `DANACO_CODE_CLI_BACKGROUND_AGENT_MODEL_ACCOUNTS_ALLOWED` | `DANACO_CODE_MCP_AGENTS_MODEL_ACCOUNTS_ALLOWED` | — |
| `DANACO_CODE_CLI_BACKGROUND_AGENT_SESSION_ACCOUNT_SHARED` | `DANACO_CODE_MCP_AGENTS_SESSION_ACCOUNT_SHARED` | — |
| `DANACO_CODE_CLI_BACKGROUND_AGENT_CONSENT_REQUIRED_ENABLED` | `DANACO_CODE_MCP_AGENTS_CONSENT_REQUIRED_ENABLED` | — |
| `DANACO_CODE_CLI_BACKGROUND_AGENT_CONSENT_TYPES` | `DANACO_CODE_MCP_AGENTS_CONSENT_TYPES` | — |
| `DANACO_CODE_CLI_BACKGROUND_AGENT_NOTIFICATIONS_ENABLED` | `DANACO_CODE_MCP_AGENTS_NOTIFICATIONS_ENABLED` | — |
| `DANACO_CODE_CLI_BACKGROUND_AGENT_NOTIFICATION_MAX_CHARS` | `DANACO_CODE_MCP_AGENTS_NOTIFICATION_MAX_CHARS` | — |
| `DANACO_CODE_CLI_BACKGROUND_AGENT_WAKEUP_ENABLED` | `DANACO_CODE_MCP_AGENTS_WAKEUP_ENABLED` | — |
| `DANACO_CODE_CLI_BACKGROUND_AGENT_WAKEUP_INTERVAL_SECONDS` | `DANACO_CODE_MCP_AGENTS_WAKEUP_INTERVAL_SECONDS` | — |
| `DANACO_CODE_CLI_BACKGROUND_AGENT_RESULT_SIZE_LIMIT_ENABLED` | `DANACO_CODE_MCP_AGENTS_RESULT_SIZE_LIMIT_ENABLED` | — |
| `DANACO_CODE_CLI_BACKGROUND_AGENT_RESULT_MAX_LINES` | `DANACO_CODE_MCP_AGENTS_RESULT_MAX_LINES` | — |
| `DANACO_CODE_CLI_BACKGROUND_AGENT_RESULT_MAX_CHARS` | `DANACO_CODE_MCP_AGENTS_RESULT_MAX_CHARS` | — |
| `DANACO_CODE_CLI_BACKGROUND_AGENT_RESULT_FULL_ALLOWED` | `DANACO_CODE_MCP_AGENTS_RESULT_FULL_ALLOWED` | — |
| `DANACO_CODE_CLI_BACKGROUND_AGENT_PREVIEW_DETAIL_ENABLED` | `DANACO_CODE_MCP_AGENTS_PREVIEW_DETAIL_ENABLED` | — |
| `DANACO_CODE_CLI_BACKGROUND_AGENT_PREVIEW_STEPS` | `DANACO_CODE_MCP_AGENTS_PREVIEW_STEPS` | — |
| `DANACO_CODE_CLI_BACKGROUND_AGENT_PREVIEW_STEP_CHARS` | `DANACO_CODE_MCP_AGENTS_PREVIEW_STEP_CHARS` | — |
| `DANACO_CODE_CLI_BACKGROUND_AGENT_TOOLS_DENY_ENABLED` | `DANACO_CODE_MCP_AGENTS_BACKGROUND_TOOLS_DENY_ENABLED` | `DANACO_CODE_CLI_BACKGROUND_AGENT_TOOLS_DENY_ENABLED` |
| `DANACO_BACKGROUND_AGENT_TOOLS_DENIED` | `DANACO_CODE_MCP_AGENTS_BACKGROUND_TOOLS_DENIED` | `DANACO_BACKGROUND_AGENT_TOOLS_DENIED` |
| `DANACO_CODE_CLI_BACKGROUND_AGENT_MCP_SERVERS_DENY_ENABLED` | `DANACO_CODE_MCP_AGENTS_BACKGROUND_MCP_SERVERS_DENY_ENABLED` | `DANACO_CODE_CLI_BACKGROUND_AGENT_MCP_SERVERS_DENY_ENABLED` |
| `DANACO_BACKGROUND_AGENT_MCP_SERVERS_DENIED` | `DANACO_CODE_MCP_AGENTS_BACKGROUND_MCP_SERVERS_DENIED` | `DANACO_BACKGROUND_AGENT_MCP_SERVERS_DENIED` |
| `DANACO_CODE_CLI_BACKGROUND_AGENT_SHELL_PROGRAMS_DENY_ENABLED` | `DANACO_CODE_MCP_AGENTS_BACKGROUND_SHELL_PROGRAMS_DENY_ENABLED` | `DANACO_CODE_CLI_BACKGROUND_AGENT_SHELL_PROGRAMS_DENY_ENABLED` |
| `DANACO_BACKGROUND_AGENT_SHELL_PROGRAMS_DENIED` | `DANACO_CODE_MCP_AGENTS_BACKGROUND_SHELL_PROGRAMS_DENIED` | `DANACO_BACKGROUND_AGENT_SHELL_PROGRAMS_DENIED` |
| `DANACO_CODE_CLI_BACKGROUND_AGENT_LOCKS_FORCE_ENABLED` | `DANACO_CODE_MCP_AGENTS_BACKGROUND_LOCKS_FORCE_ENABLED` | `DANACO_CODE_CLI_BACKGROUND_AGENT_LOCKS_FORCE_ENABLED` |
| `DANACO_BACKGROUND_AGENT_LOCKS_FORCED` | `DANACO_CODE_MCP_AGENTS_BACKGROUND_LOCKS_FORCED` | `DANACO_BACKGROUND_AGENT_LOCKS_FORCED` |
| `DANACO_CODE_CLI_BACKGROUND_AGENT_FILE_TYPES_PROTECT_ENABLED` | `DANACO_CODE_MCP_AGENTS_BACKGROUND_FILE_TYPES_PROTECT_ENABLED` | `DANACO_CODE_CLI_BACKGROUND_AGENT_FILE_TYPES_PROTECT_ENABLED` |
| `DANACO_BACKGROUND_AGENT_FILE_TYPES_PROTECTED` | `DANACO_CODE_MCP_AGENTS_BACKGROUND_FILE_TYPES_PROTECTED` | `DANACO_BACKGROUND_AGENT_FILE_TYPES_PROTECTED` |
| `DANACO_CODE_CLI_BACKGROUND_AGENT_REQUESTS_ENABLED` | `DANACO_CODE_MCP_AGENTS_BACKGROUND_REQUESTS_ENABLED` | `DANACO_CODE_CLI_BACKGROUND_AGENT_REQUESTS_ENABLED` |
| `DANACO_BACKGROUND_AGENT_REQUESTS_MAX` | `DANACO_CODE_MCP_AGENTS_BACKGROUND_REQUESTS_MAX` | `DANACO_BACKGROUND_AGENT_REQUESTS_MAX` |
| `DANACO_CODE_CLI_WORKFLOW_HELPERS_TOOLS_DENY_ENABLED` | `DANACO_CODE_MCP_AGENTS_ORCHESTRATOR_HELPERS_TOOLS_DENY_ENABLED` | `DANACO_CODE_CLI_WORKFLOW_HELPERS_TOOLS_DENY_ENABLED` |
| `DANACO_WORKFLOW_HELPERS_TOOLS_DENIED` | `DANACO_CODE_MCP_AGENTS_ORCHESTRATOR_HELPERS_TOOLS_DENIED` | `DANACO_WORKFLOW_HELPERS_TOOLS_DENIED` |
| `DANACO_WORKFLOW_HELPERS_SHELL_PROGRAMS_DENIED` | `DANACO_CODE_MCP_AGENTS_ORCHESTRATOR_HELPERS_SHELL_PROGRAMS_DENIED` | `DANACO_WORKFLOW_HELPERS_SHELL_PROGRAMS_DENIED` |
| `DANACO_CODE_CLI_WORKFLOW_ORCHESTRATOR_MESSAGES_ENABLED` | `DANACO_CODE_MCP_AGENTS_ORCHESTRATOR_MESSAGES_ENABLED` | `DANACO_CODE_CLI_WORKFLOW_ORCHESTRATOR_MESSAGES_ENABLED` |
| `DANACO_CODE_CLI_WORKFLOW_ORCHESTRATOR_TOOLS` | `DANACO_CODE_MCP_AGENTS_ORCHESTRATOR_TOOLS` | `DANACO_CODE_CLI_WORKFLOW_ORCHESTRATOR_TOOLS` |

Środowisko serwera MCP przepuszcza zmienne platformy potrzebne programowi Agents: `DANACO_SUBAGENT`, `DANACO_SUBAGENT_DEPTH`,
`DANACO_MODEL_ACCOUNT`, `DANACO_WORK_STATE`, `CLAUDE_PLUGIN_DATA`, `DANACO_ACCOUNTS_CONFIG` (`packages/core/src/danaco_core/mcp_environment.py`).

## Testy

`cd /danaco-nexus/danaco-projects/danaco-code-cli/danaco-code-mcp/repository && PYTHONPATH=tests/support python3 -m pytest -q -p no:cacheprovider -p isolated_environment services/agents/tests`

Testy zastępują proces w tle krótkotrwałym procesem Pythona, a moduły hooka trybów pracy modułami zastępczymi (`services/agents/tests/agents_support.py`);
Danaco Code CLI ani brama API nie są uruchamiane.

<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- Support: support@danaco-group.pl -->
