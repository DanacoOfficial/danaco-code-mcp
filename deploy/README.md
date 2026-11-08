<!-- Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official -->
# Wdrożenie serwera MCP Danaco

| | |
|---|---|
| **Przedmiot** | Przełączenie sesji Danaco Code CLI z serwerów `danaco-*-mcp` na serwer `Danaco` (`mcp__Danaco__<Narzędzie>`) |
| **Program** | `/danaco-nexus/danaco-projects/danaco-code-mcp/deploy/danaco_code_mcp_deploy.py` |
| **Wymaganie** | `--apply`: konto root w sesji uwierzytelnionej przez Danaco Official (guard konfiguracji chroni `/danaco-nexus/danaco-programs` i `/danaco-nexus/danaco-config`) |
| **Poza zakresem** | program Agents: narzędzia `mcp__danaco-agents-mcp__danaco_agent_*` zostają na dotychczasowym serwerze (port wstrzymany, rozdział 5) |

## 1. Zakres zmian

| Element | Ścieżka | Zmiana |
|---|---|---|
| Instalacja | `/danaco-nexus/danaco-programs/agents/danaco-code-mcp` | kopia `core/`, programów i `build/` z repozytorium (bez testów); poprzednia wersja w `danaco-code-mcp.old` |
| Wrapper | `/danaco-nexus/danaco-programs/agents/danaco-mcp/danaco-code-mcp.py` | `runpy` uruchamia `danaco-code-mcp/build/danaco_mcp.py` |
| Wykaz serwerów | `/danaco-nexus/danaco-programs/agents/danaco-mcp/servers.tsv` | wiersze 9 serwerów zastąpionych usunięte, dopisany `Danaco	danaco-code-mcp.py`; `danaco-agents-mcp` bez zmian |
| Launcher | `/danaco-nexus/danaco-config/danaco-code-cli-config/code-cli/danaco-code-cli-launcher` | `MCP_PROGRAMS`: wpis `danaco-code-mcp.py` |
| Profile | 21 plików `tools.json` w `danaco-users-config` i `danaco-code-cli-config/templates` | nazwy `mcp__danaco-<serwer>__danaco_*` → `mcp__Danaco__*`; dopisane narzędzia nowe (Monitor, PowerShell, SearchWeb, SearchCode, Lsp, Cron*, Git*) w profilach z odpowiednikiem |
| Hooki i reguły | `danaco-server-config`, `danaco-code-cli-config` | wykaz odwołań do nazw zastąpionych (tryb `--check`, ok. 190 wierszy: `manifest.tsv`, `acl-policy.sh`, dopasowania hooków typu `mcp__.*danaco-programs-mcp__danaco_programs_run`, zmienne) — do dopisania nazw `mcp__Danaco__…` ręcznie, przed przełączeniem |
| Render | `danaco-code-cli-admin render` | sekcja `mcp_servers` plików `launch.json` profili |

## 2. Odwzorowanie nazw

Reguły w `danaco_code_mcp_deploy.py` (`new_name`): narzędzia stałe wg taksonomii C (np. `danaco_shell` → `Bash`, `danaco_glob` →
`SearchFile`), kategorie programów `danaco_programs_<kategoria>` → `Programs<Kategoria>` (`danaco` → `ProgramsOwn`), narzędzia pul maszyn
`mcp__danaco-vm-<pula>__<operacja>` → `Vm<Pula><Operacja>`. Każda nazwa docelowa jest sprawdzana z odpowiedzią `tools/list` serwera
z repozytorium; brak odpowiednika blokuje `--apply`.

## 3. Procedura

1. Bramka repozytorium: `/danaco-nexus/danaco-projects/danaco-code-mcp/scripts/gate.sh` → kod 0.
2. Plan: `python3 /danaco-nexus/danaco-projects/danaco-code-mcp/deploy/danaco_code_mcp_deploy.py --check --diff` → przegląd różnic
   i wykazu odwołań hooków.
3. Dopisanie nazw `mcp__Danaco__…` w dopasowaniach hooków, `manifest.tsv` (dowiązanie `danaco-code-mcp.py` do katalogu
   `/danaco-nexus/danaco-services/danaco-code-cli/bin`) i `acl-policy.sh` (prawa odczytu dla `@agents`).
4. `sudo python3 /danaco-nexus/danaco-projects/danaco-code-mcp/deploy/danaco_code_mcp_deploy.py --apply` (sesja uwierzytelniona).
5. `sudo danaco-code-cli-admin render`, potem kontrola: `danaco-mcp-deploy --check` (serwery z `servers.tsv` w `launch.json`).
6. Nowa sesja: narzędzia `mcp__Danaco__*` w wykazie, `Bash` z trwałą sesją (`cd /tmp`, potem `pwd` w kolejnym wywołaniu).
7. Natywne narzędzie `Bash` silnika: usunięcie z listy `builtin` w `tools.json` profili po potwierdzeniu kroku 6 (decyzja Danaco Official).

### 3.1 Pliki konfiguracji z odwołaniami do nazw zastąpionych (stan 2026-11-08, `--check`)

| Wiersze | Plik |
|---|---|
| 123 | `/danaco-nexus/danaco-config/danaco-code-cli-config/variables/code-cli-variables.json` |
| 7 + 5 | `/danaco-nexus/danaco-config/danaco-server-config/deploy/manifest.tsv`, `.../deploy/config-read-acl/acl-policy.sh` |
| 6 | `/danaco-nexus/danaco-config/danaco-server-config/hooks/work-mode/scripts/event_handler.py` |
| 5 | `/danaco-nexus/danaco-config/danaco-server-config/hooks/gate/required_studio.py` |
| 4 | `.../hooks/messages.json`, `.../hooks/gate/required_review.py`, `.../hooks/catalog/messages-v2.json`, `.../code-cli/config-validator/validate_config.py` |
| 3 | `.../hooks/work-mode/scripts/rules.py`, `.../hooks/hooks-registry.json` |
| 2 | `.../rules/rename-map.tsv`, `.../hooks/work-mode/command-catalog.json`, `.../hooks/quality/post_write.py`, `.../hooks/gate/programs_hook.py`, `.../hooks/catalog/messages-notice.json`, `.../guards/computer_access_guard.py`, `.../managed/danaco-nexus/managed-settings.json`, `.../code-cli/minimal_session.py` |
| 1 | `.../vm/broker/vm_broker/studio_programs.py`, `.../systemd/nexus/notify/production-units.tsv`, `.../hooks/work-mode/scripts/exec_table.py`, `.../hooks/work-mode/scripts/account_variables.py` |

Hooki dopasowujące narzędzie powłoki (`danaco_shell`), uruchamianie programów (`danaco_programs_run`, wymóg odczytu skilla) i sandbox
studia działają na nazwach źródłowych; bez dopisania `mcp__Danaco__Bash`, `mcp__Danaco__ProgramsRun` i `mcp__Danaco__Vm*` te kontrole
nie obejmą nowych narzędzi. Dopisanie jest warunkiem kroku 4.

## 4. Wycofanie

`servers.tsv` i pliki `tools.json` z kopii git repozytoriów `danaco-programs` i `danaco-config` (`git checkout -- <plik>`), usunięcie
wiersza `danaco-code-mcp.py` z `MCP_PROGRAMS`, `danaco-code-cli-admin render`; katalog `danaco-code-mcp.old` przywraca poprzednią instalację.

## 5. Program Agents

Port programu Agents jest wstrzymany: hook `DANACO_MODE_NOTICE` odrzuca zapis kodu, który odczytuje stan trybów `/agent-…` sesji
zlecającej i przekazuje je podagentowi (`subagent_locks`, `ordering_state_dir` w `background_agents.py`). Przeniesienie tej części wymaga
decyzji i działania Danaco Official; do tego czasu narzędzia agentów działają na serwerze `danaco-agents-mcp`.
