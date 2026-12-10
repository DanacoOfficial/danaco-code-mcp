<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
<!-- -->
<!-- Module:           deploy/README.md -->
<!-- Responsibility:   Documents the release and configuration deployment of the Danaco MCP server on a host. -->
<!-- Dependencies:     none -->
<!-- Author:           Danaco Official -->
<!-- Version:          1.0.0, 2026-12-05 -->
<!-- License:          see the LICENSE file or https://www.danaco-group.pl -->
# Wdrożenie serwera MCP Danaco

| | |
|---|---|
| **Przedmiot** | Przełączenie sesji Danaco Code CLI z serwerów `danaco-*-mcp` (także `danaco-agents-mcp`) na serwer `Danaco` (`mcp__Danaco__<Narzędzie>`) z 29 pozycjami startowymi |
| **Programy** | `deploy/releases.py` (wydania: `build`, `stage`, `promote`, `rollback`, `status`, `prune`; model wydania, blokada i dziennik w `deploy/release_model.py`) i `deploy/danaco_code_mcp_deploy.py` (konfiguracje serwera MCP) |
| **Przepis** | `deploy/release.conf` (czytany z budowanego commita) |
| **Tryby konfiguracji** | `--check` (domyślny, bez zapisu; kod 1, gdy cokolwiek wymaga zmiany), `--diff` (pełne różnice), `--apply`, `--rollback KOPIA` |
| **Wymaganie** | `--apply`: konto root w sesji uwierzytelnionej przez Danaco Official (guard konfiguracji chroni `<katalog programów>` i `<katalog konfiguracji>`) |
| **Wynik** | jedno wykonanie `--apply` przenosi agentów w tle do serwera Danaco i daje profilom pozycje startowe grup |

## Oznaczenia ścieżek

| Oznaczenie | Znaczenie | Wartość |
|---|---|---|
| `<katalog projektu>` | katalog z klonem `repository/`, drzewami roboczymi `worktrees/`, wydaniami `releases/`, środowiskami `environments/{staging,production}` i dziennikiem `logs/deployments.tsv` | katalog nadrzędny wspólnego katalogu git klonu (`git rev-parse --git-common-dir`); opcja `--project` programu `deploy/releases.py` |
| `<katalog programów>` | katalog instalacji programów Danaco hosta | `DANACO_CODE_MCP_PROGRAMS_ROOT`, domyślnie `/<host>/danaco-programs` |
| `<katalog konfiguracji>` | korzeń repozytoriów konfiguracji platformy | `DANACO_CODE_MCP_CONFIG_ROOT`, domyślnie `/<host>/danaco-config` |

`<host>` oznacza nazwę hosta przed pierwszą kropką. Ścieżki względne w tym dokumencie odnoszą się do korzenia repozytorium.

## 0. Wydania: budowa, poczekalnia, produkcja

Kod serwera trafia na serwer wyłącznie z wydania. Wydanie powstaje z zatwierdzonego commita obecnego w `origin/main`, przechodzi przez
poczekalnię (staging) i dopiero potem trafia na produkcję; konfiguracje serwera MCP używają tylko produkcji.

| Krok | Polecenie (konto root) | Wynik |
|---|---|---|
| Budowa | `python3 deploy/releases.py build [--commit REF]` | `releases/<RRRRMMDD-GGMMSS>-<commit>`: `git archive` ścieżek `parts` z `release.conf`, bez `tests` i `__pycache__`, `compileall` z kontrolą kodu wyjścia, `manifest.json` z sumami SHA-256, prawa 0555 i 0444 bez ACL; commit spoza `origin/main` jest odrzucany |
| Poczekalnia | `python3 deploy/releases.py stage <wydanie>` | kontrola stanu (zgodność plików z manifestem, serwer po stdio: `initialize`, `tools/list`, kod wyjścia 0, co najmniej `min_tools` narzędzi), potem dowiązanie `environments/staging/danaco-code-mcp` |
| Sprawdzenie | nowa sesja z serwerem wskazującym `environments/staging/danaco-code-mcp` | wywołanie narzędzi grup Files, Git, Vm i Agents |
| Produkcja | `python3 deploy/releases.py promote` (zgoda `/wydanie`) | ponowna kontrola stanu i `danaco-release-check`, potem dowiązania `environments/production/danaco-code-mcp` i `<katalog programów>/agents/danaco-code-mcp` (pole `install_link` przepisu) |
| Konfiguracje | `python3 deploy/danaco_code_mcp_deploy.py --apply`, potem `danaco-code-cli-admin render` | tylko przy zmianie nazw narzędzi albo pierwszym przejściu; kolejne wydania zmieniają wyłącznie dowiązanie produkcji |
| Wycofanie | `python3 deploy/releases.py rollback` | produkcja wraca do wydania z kolumny `poprzednie` dziennika, po kontroli stanu |

Każda operacja działa pod blokadą `.deployments.lock` katalogu projektu i dopisuje wiersz do `logs/deployments.tsv` (kolumny: `czas_utc`, `akcja`,
`element`, `etap`, `wydanie`, `commit`, `wynik`, `konto`, `poprzednie`). `prune` usuwa wydania ponad `keep`; wydania wskazywane przez staging
albo produkcję, używane przez procesy i młodsze niż `min_age_days` zostają.

## 1. Zakres zmian

| Element | Ścieżka | Zmiana |
|---|---|---|
| Instalacja | `<katalog programów>/agents/danaco-code-mcp` | dowiązanie do `<katalog projektu>/environments/production/danaco-code-mcp` (sekcja 0); `--apply` nie kopiuje kodu z drzewa roboczego |
| Wrapper | `<katalog programów>/agents/danaco-mcp/danaco-code-mcp.py` | `runpy` uruchamia `danaco-code-mcp/services/server/src/mcp_server.py` |
| Wykaz serwerów | `<katalog programów>/agents/danaco-mcp/servers.tsv` | wiersze 10 serwerów zastąpionych (z `danaco-agents-mcp`) usunięte, dopisany `Danaco	danaco-code-mcp.py` |
| Dawne pliki agentów | `<katalog programów>/agents/danaco-mcp/danaco-agents-mcp.py`, `background_agents.py` | program `agents` serwera Danaco nie czyta plików spoza wydania (logika w `services/agents`); `background_agents.py` zastępuje kopia modułu zgodności `deploy/compat/agents/background_agents.py` z wydania produkcyjnego, którą hooki importują dalej pod tą samą nazwą; `danaco-agents-mcp.py` trafia do kosza po potwierdzeniu działania wydania (krok konta root) |
| Launcher | `<katalog konfiguracji>/danaco-code-cli-config/code-cli/danaco-code-cli-launcher` | `MCP_PROGRAMS`: wpis `danaco-code-mcp.py`; widok wymiany agentów (`EXCHANGE_TOOLS`) rozpoznaje także `mcp__Danaco__Agent{Start,Send,Stop,Result}` |
| Profile | pliki `tools.json` w `danaco-users-config` i `danaco-code-cli-config/templates` | nazwy `mcp__danaco-<serwer>__danaco_*` na `mcp__Danaco__*`; narzędzia nowe (Monitor, PowerShell, SearchWeb, SearchCode, Lsp, Cron*, Git*) w profilach z odpowiednikiem; pozycje startowe `mcp__Danaco__Danaco<Grupa>` (sekcja „Pozycje startowe i zmienna DANACO_CODE_MCP_CORE_GROUPS”) |
| Poprawki konfiguracji | `CONFIG_PATCHES` | dopisanie nazw `mcp__Danaco__…` obok dawnych w hookach, regułach, walidatorze, `managed-settings.json`, `manifest.tsv` i `acl-policy.sh` (sekcja „Poprawki konfiguracji (CONFIG_PATCHES)”) |
| Hooki i reguły | `danaco-server-config`, `danaco-code-cli-config` | wykaz pozostałych odwołań do nazw zastąpionych (`--check`): opisy i teksty, do przeglądu |
| Render | `danaco-code-cli-admin render` | sekcja `mcp_servers` plików `launch.json` profili |

## 2. Odwzorowanie nazw

Reguły w `danaco_code_mcp_deploy.py` (`new_name`): narzędzia stałe według taksonomii nazw, sekcja „Pełna mapa narzędzi” (na przykład `danaco_shell` na `Bash`, `danaco_glob` na
`SearchFile`), kategorie programów `danaco_programs_<kategoria>` na `Programs<Kategoria>` (`danaco` na `ProgramsOwn`), narzędzia pul maszyn
`mcp__danaco-vm-<pula>__<operacja>` na `Vm<Pula><Operacja>`, narzędzia agentów `mcp__danaco-agents-mcp__danaco_agent_<akcja>` na
`mcp__Danaco__Agent<Akcja>` (`start`, `result`, `send`, `stop`, `list`; inne nazwy tego serwera zostają bez zmian). Każda nazwa docelowa
jest sprawdzana z odpowiedzią `tools/list` serwera z repozytorium uruchomionego ze zmienną `DANACO_CODE_MCP_CORE_GROUPS=0`; brak odpowiednika
blokuje `--apply` (kod 2).

## 3. Pozycje startowe i zmienna DANACO_CODE_MCP_CORE_GROUPS

Na starcie sesji serwer Danaco zwraca w `tools/list` 29 pozycji: 9 grup narzędzi, 16 kategorii programów `Programs<Kategoria>` i 4 maszyny.
Wywołanie pozycji grupy otwiera grupę: serwer wysyła `notifications/tools/list_changed` i od tej chwili `tools/list` zawiera narzędzia
grupy; wywołanie kategorii programów odblokowuje `ProgramsCatalog`, `SearchPrograms`, `ProgramsDescribe` i `ProgramsRun`.

| Pozycja | Członkowie |
|---|---|
| `DanacoShell` | Nurt, Bash, PowerShell, Jobs, Monitor (Nurt tylko przy obecnym programie nurt) |
| `DanacoFiles` | Read, Write, Edit, SearchFile, SearchContent, Stat, NotebookEdit |
| `DanacoGit` | GitStatus, GitDiff, GitLog, GitShow, GitBranch, GitCommit, GitRepository |
| `DanacoLsp` | Lsp, SearchCode |
| `DanacoWeb` | Fetch, SearchWeb |
| `DanacoTasks` | TaskCreate, TaskGet, TaskList, TaskUpdate |
| `DanacoSession` | Report, Status |
| `DanacoCron` | CronCreate, CronList, CronDelete |
| `DanacoAgents` | AgentStart, AgentResult, AgentSend, AgentStop, AgentList |
| `DanacoVmWindows`, `DanacoVmAndroid`, `DanacoVmLinux`, `DanacoVmDesignStudio` | narzędzia `Vm<Pula>*` oraz VmCatalog |

`rewrite_tools_file()` po odwzorowaniu nazw dopisuje `mcp__Danaco__<Pozycja>` dla każdej grupy (stała `GROUP_ENTRIES`), z której profil ma
co najmniej jednego członka, o ile serwer wystawia pozycję. Profil z samym `VmCatalog` dostaje cztery pozycje maszyn. Kategorie
`Programs<Kategoria>` są w profilach od wcześniejszego wdrożenia.

`DANACO_CODE_MCP_CORE_GROUPS=0` (oraz klient `initialize` o `clientInfo.name` równym `render`) daje pełną, płaską listę wszystkich narzędzi razem
z pozycjami grup; program wdrożenia używa tej listy do kontroli nazw. Wartość domyślna (grupy włączone) obowiązuje w sesjach.

## 4. Poprawki konfiguracji (CONFIG_PATCHES)

Każda poprawka: plik, fragment dotychczasowy, fragment nowy (opcjonalnie wymagana liczba wystąpień). Poprawki są powtarzalne i nieniszczące:
dawne nazwy zostają rozpoznawane (sesje uruchomione przed przełączeniem), nowe są dopisywane obok. Fragment już zmieniony, także przez
kolejną poprawkę w łańcuchu, jest pomijany. Brak fragmentu trafia do wykazu blokującego `--apply`, chyba że plik przebudowano w repozytorium
konfiguracji i zawiera już wszystkie nazwy dopisywane przez poprawkę.

| Plik | Poprawka agentów i pozycji startowych |
|---|---|
| `hooks/work-mode/scripts/rules.py` | `TOOLS_SUBAGENTS` (zakaz uruchamiania agentów przez podagenta): `mcp__Danaco__AgentStart`, `mcp__Danaco__AgentSend`; końcówki `AgentStart`, `AgentSend` w rozpoznaniu zlecenia agenta; `AgentResult` w warunku czekania |
| `hooks/work-mode/scripts/event_handler.py` | `MCP_TEXT_FOR_AGENT`: `AgentStart`, `AgentSend` |
| `hooks/work-mode/scripts/wait_limits.py` | limit `wait_s` także dla `AgentResult` |
| `hooks/work-mode/scripts/account_variables.py` | `TOOLS_AGENTS_IN_BACKGROUND`: nazwy `Agent*` |
| `code-cli/danaco-code-cli-launcher` | `EXCHANGE_TOOLS` z `mcp__Danaco__Agent…`, akcja zamieniana na małe litery |
| `managed/<host>/managed-settings.json` | `rewakeSummary` wskazuje `mcp__Danaco__AgentResult` |
| `hooks/gate/programs_hook.py` | `MCP_WITHOUT_REMINDER` pomija pozycje grup `mcp__Danaco__Danaco\w+` |

Bez poprawki (same opisy albo dane programu agentów): `exec_table.py`, `team.py`, `chat_silence.py`, `subagent_channel.py`,
`command-catalog.json`, `wait-limits.json`, opisy `account.json` profili podagentów (zakaz uruchamiania agentów egzekwuje `rules.py`),
`code-cli-variables.json` (opisy i wartości filtra czytane przez program agentów), `danaco-code-cli-variables.json`, `build_variables.py`,
`gateway_config.py`, `gateway_usage.py`, `manifest.tsv` i `acl-policy.sh` (plik `danaco-agents-mcp.py` zostaje), `MCP_RETIRED_NAMES`
w `event_handler.py`. Teksty `hooks/messages.json` z nazwami `danaco_agent_*` wymagają przebudowy katalogu
`hooks/catalog/messages-notice.json` (`build_notice_catalog.py`) i nie są zmieniane przez ten program.

## 5. Procedura

Polecenia wykonuje się w korzeniu klonu `<katalog projektu>/repository`.

1. Bramka repozytorium: `tools/gate.sh` daje kod 0.
2. Plan: `python3 deploy/danaco_code_mcp_deploy.py --check --diff` daje brak wiersza
   „Nazwy bez odpowiednika”, przegląd różnic i wykazu odwołań hooków.
3. `sudo python3 deploy/danaco_code_mcp_deploy.py --apply` (sesja uwierzytelniona): kopia
   plików w `<katalog programów>/agents/danaco-code-mcp-backups/<data>-<rewizja>`, nowe wydanie, zapis plików z zachowaniem konta i grupy pliku, trybu i ACL.
4. `sudo danaco-code-cli-admin render`, potem kontrola: `danaco-mcp-deploy --check` (serwery z `servers.tsv` w `launch.json`;
   `danaco-agents-mcp` nie występuje).
5. Nowa sesja: w wykazie narzędzi 29 pozycji startowych; wywołanie `mcp__Danaco__DanacoShell` dodaje Bash, PowerShell, Jobs i Monitor;
   `mcp__Danaco__DanacoAgents` dodaje `AgentStart` i pozostałe narzędzia agentów; `Bash` z trwałą sesją (`cd /tmp`, potem `pwd`).

## 6. Wycofanie

`sudo python3 deploy/danaco_code_mcp_deploy.py --rollback <data>-<rewizja>` przywraca pliki
z kopii (konto, grupa i prawa z tar, ACL z getfacl; pliki nowe są usuwane), potem `danaco-code-cli-admin render`. Kopia zawiera także cel dowiązania instalacji sprzed `--apply` (plik `install-link.txt`): wycofanie przestawia dowiązanie `danaco-code-mcp` na cel zapisany w tym pliku, a wrapper i `servers.tsv` wracają z tar. Okno między przestawieniem dowiązania a zapisem wrappera trwa ułamek sekundy: sesja uruchomiona dokładnie w tym czasie nie znajdzie punktu wejścia i kończy start błędem; ponowny start sesji wystarcza.

<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- Support: support@danaco-group.pl -->
