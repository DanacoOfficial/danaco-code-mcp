# Plan operacyjny przebudowy pakietu narzędzi MCP „Danaco”

| | |
|---|---|
| **Przedmiot** | Wykonawczy plan budowy monorepo `danaco-mcp` i jednego serwera MCP `Danaco` (namespace `mcp__Danaco__<Narzędzie>`) |
| **Status** | Projekt do zatwierdzenia przez Danaco Official; dokument nie zmienia kodu ani konfiguracji |
| **Data** | 2026-11-06 |
| **Autor** | Danaco Agent [danaco-agent-5-0] · Danaco Code CLI |
| **Zlecający** | Sesja zlecająca `6fc95fa1-8cb7-4cfa-ad5b-443d23f90686` (konto `danaco-official`) |
| **Dokument nadrzędny** | `/danaco-nexus/danaco-projects/danaco-mcp/docs/taksonomia-nazw.md` (rewizja `ec372ed`, 98 narzędzi, 11 programów) |
| **Zakres zapisu tej sesji** | Wyłącznie ten plik. Repozytoria odczytano bez zmian. |

## 0. Podstawa i stan rozpoznania

### 0.1 Źródła odczytane

| Źródło | Wynik odczytu |
|---|---|
| `/danaco-nexus/danaco-programs/agents/danaco-mcp` (`servers.tsv`, `README.md`, `.importlinter`, `tests/`, `deploy/`) | 10 serwerów (stdio), 84 narzędzia, 24 199 wierszy Pythona w płaskim układzie (41 modułów i plików serwerów), 76 plików `test_*.py` (23 134 wiersze testów), 1779 funkcji `test_*`; kryterium odbioru z README: `1930 passed, 17 skipped, 0 failed`. Rewizja źródłowa: `c6985fa7` (gałąź `feat/session-visibility` = `main` repozytorium `DanacoGroup/danaco-programs`). |
| `/danaco-nexus/danaco-projects` | **Repozytorium narzędzi już istnieje**: `/danaco-nexus/danaco-projects/danaco-mcp` (utworzone 2026-11-06 18:16 UTC): `main`, 2 rewizje (`1d54791` inicjalizacja, `ec372ed` dokument taksonomii), katalogi `core/` (sam README), `docs/`, puste `danaco-agent/` i `danaco-official/`; zdalne `origin` = `https://github.com/DanacoGroup/danaco-mcp.git` (prywatne, `main` istnieje, `isEmpty=false`). **Utworzenie repozytorium i remote nie jest do wykonania.** |
| GitHub, organizacja `DanacoGroup` (`gh repo list`, odczyt) | Repozytorium `danaco-mcp` obecne (prywatne, wypchnięte 18:16 UTC). Ochrona gałęzi `main` **niedostępna** w tym planie GitHub (HTTP 403: „Upgrade to GitHub Pro or make this repository public”). Rewizje bez podpisu (`%G?` = `N`) i bez stopki DCO. |
| `tools.json` konta `danaco-official` | W widoku tej sesji (podagent w tle) **niedostępny**: `/danaco-nexus/danaco-config/danaco-users-config` jest pustym katalogiem (ukryty widok, 0.2). Odczytano kopię z kontroli konfiguracji: `/danaco-nexus/danaco-cache/accounts/danaco-official/tmp/config-check-test-kgcbhsy4/danaco-config/danaco-users-config/danaco-official/tools.json` (data nieustalona). Zawiera 39 narzędzi wbudowanych i 68 pozycji `mcp` (21 programs, 5 agents, 42 maszyn wirtualnych); **nie zawiera** pozycji `danaco-files-mcp`, `danaco-shell-mcp`, `danaco-web-mcp` i `danaco-tasks-mcp`, więc jako kopia jest nieaktualna względem `servers.tsv`. Faktyczny `tools.json` istnieje w pełnym widoku (ustalenie sesji zlecającej); inwentarz należy zweryfikować tam przed wdrożeniem (R1). |
| `/danaco-nexus/danaco-config` | Jedno repozytorium (`danaco-config`, origin `DanacoGroup/danaco-config`) z podkatalogami `danaco-code-cli-config`, `danaco-server-config`. **Repozytorium jest nienaruszone** (wg sesji o pełnym widoku: 2532 pliki śledzone, 0 skasowanych; `guard.py`, `code-cli-variables.json`, `tools.json` istnieją). Pustki i 1372 pozycje `git status` widoczne w tej sesji wynikają z ukrycia katalogu w widoku podagenta, a nie z uszkodzenia (0.2). `danaco-mcp-programs-config` jest dowiązaniem symbolicznym do `agents/danaco-mcp`. |

### 0.2 Ustalenie środowiskowe: ograniczony widok podagentów (wiążące dla planu)

Zweryfikowane przez sesję zlecającą (pełny widok, sudo; wiadomość nr 2):

1. Podagenci w tle mają **ograniczony widok systemu plików**: katalogi `danaco-config`, `danaco-projects` i `danaco-cache` są w widoku projektu ukryte (`PROJECT_HIDDEN_ROOT_DIRECTORIES`). `/danaco-nexus/danaco-config` jawi się w nich jako niepełny, a testy zależne od konfiguracji padają fałszywie.
2. Wynik: **prace dotykające `/danaco-nexus/danaco-config`** (zmiana zmiennych, hooki, launcher, `tools.json` wszystkich kont, governance) wykonuje wyłącznie **sesja o pełnym widoku (sesja główna z sudo)**, nie podagent w tle.
3. Budowa w `/danaco-nexus/danaco-projects/danaco-mcp` przez podagentów jest możliwa pod warunkiem jawnego ustawienia `directory` oraz `write_scope` na ścieżkę zadania (jawny zakres omija ukrycie widoku).
4. Testy zależne od konfiguracji uruchamia się wyłącznie w pełnym widoku.

Skutki: (a) podział wykonawców na dwa kręgi (2.1); (b) bramka testów dwustopniowa (3.2); (c) liczby z 0.3 dla `danaco-config` i `danaco-users-config` pochodzą z widoku ograniczonego i są **dolną granicą**; pełny pomiar wykonuje sesja główna w E0; (d) ryzyko R4 zredefiniowane.

### 0.3 Zakres zmiennych `DCC_` (stan wyjściowy)

Liczby z odczytu `rg` w widoku podagenta (wiersze zawierające `DCC_`; dla `danaco-config` i `danaco-users-config` — dolna granica, zob. 0.2):

| Obszar | Pliki | Wiersze | Uwagi |
|---|---|---|---|
| `agents/danaco-mcp` — kod | 26 | 196 | serwery i moduły |
| `agents/danaco-mcp` — testy | 64 | 599 | m.in. `test_readme_contract`, `test_account_variables_agents` |
| `agents/danaco-mcp` — `README.md` | 1 | 247 | region generowany (155 zmiennych w kontrakcie README) |
| **Razem `agents/danaco-mcp`** | **91** | **1042** | 247 różnych napisów `DCC_[A-Z0-9_]+` |
| `danaco-config/danaco-code-cli-config` | 237 | 694 | w tym `plugin/` (skille): 236 plików, 692 wiersze |
| `danaco-config/danaco-server-config` | 50 | 746 | `hooks/`: 38 plików, 717 wierszy; `tests/`: 12 plików, 29 wierszy |
| `danaco-services` | 3 | 6 | m.in. `danaco-diagnostic/app/danaco_diagnostic/config_danaco_variables.py` |
| `danaco-users-config` (kopia kontrolna) | 18 | 594 | `danaco-variables-index.md/.json` (156 + 134), `code-cli-variables.md` kont (po 131), `environment.json` |
| Kopie w `catalog/`, `danaco-system-prompt-config` | 0 | 0 | brak trafień (system-prompt-config niedostępne w sesji) |

Zbiór różnych nazw `DCC_*` w czterech repozytoriach (kod mcp, config, server-config, kopia users-config): 343; nazw `DANACO_CODE_CLI_*`: 204. Znaczniki protokołu `[DCC_*_AGENT]` (13 odmian, ok. 1230 wystąpień w `danaco-config` i `agents`): `WORK` 569, `LOCK` 386, `ACCESS` 119, `SUPERVISION` 60, `SESSION` 47, `GATE` 22, `CHAT` 12, `COMPLIANCE` 5, `REQUEST` 3 oraz cztery znaczniki `*_CONTROL` (po 2). Skala wymaga **jednego mechanicznego przebiegu (codemod) z rejestru**, a nie ręcznej edycji.

### 0.4 Zakres zmiany nazw narzędzi (odwołania do obecnych nazw)

Odwołania do `mcp__danaco-*` lub `danaco_(read|write|edit|glob|grep|shell|web_fetch|task_|agent_|programs_|vm_)`: `danaco-config` 47 plików / 226 wierszy (m.in. `rules/rename-map.tsv`, testy `work-mode` i `hooks`, `agent_spawn_cases.json`), `agents` 100 plików / 1563 wiersze, `danaco-services` 8 plików / 200 wierszy, `catalog` 2 pliki. Te miejsca są powierzchnią migracji nazw (R3).

---

## 1. Co pozostało do zbudowania

### 1.1 Stan: zrobione / pozostało

| Pozycja | Stan |
|---|---|
| Decyzje architektoniczne (monorepo, namespace, reguła nazw, 3 s dla Bash, trzy formy zmiennych) | zablokowane w zleceniu |
| Dokument taksonomii (98 narzędzi, mapa nazw, zmienne, ryzyka) | zapisany w repozytorium (`ec372ed`), **oczekuje zatwierdzenia** |
| Repozytorium `danaco-mcp` lokalnie i na GitHubie | **gotowe** (szkielet: README, `.gitignore`, `core/README.md`, `docs/`) |
| Cała reszta (rdzeń, programy, build, zmienne, wdrożenie) | **do zbudowania** (wykaz w 1.2–1.9) |

### 1.2 Szkielet i oprzyrządowanie repozytorium (nie zbudowane)

1. Układ katalogów wg taksonomii A.2: `core/`, `files/ shell/ web/ tasks/ session/ agents/ programs/ vm/ cron/ lsp/ git/`, `build/`, `tests-integration/`, `deploy/`, `docs/`, `servers.tsv`.
2. Konfiguracja narzędzi: `pyproject.toml`/`pytest.ini` (pytest 9, Python 3.13, `-p no:cacheprovider`), `.importlinter` (4 kontrakty z A.4 w miejsce obecnego), `lefthook.yml`, `.gitleaksignore`, `.github/workflows` (podzbiór bez zależności od nexus, 3.3), skrypt bramki `scripts/gate`, szablon `PROGRAM.md`.
3. README w każdym katalogu zgodne ze standardem README (kontrola `danaco-directory-check`), dokumentacja w `docs/`: architektura, reguły nazw, katalog narzędzi, zmienne, eksploatacja, wdrożenie, rejestr decyzji, `ORIGIN.md` (rewizja źródłowa `c6985fa7`).
4. Import historii plików (3.2) albo jawna decyzja o jej pominięciu (Q7).

### 1.3 Rdzeń `core/` (nie zbudowany)

Przeniesienie bez zmiany zachowania: `mcp_core` (1676 wierszy), `mcp_guard`, `mcp_notify`, `mcp_resources`, `mcp_environment`, `cache`, `activity`, `results_output`, `session_summary`, `assignment`, (warunkowo `files_state`, wg przypisu do A.3). Nowe elementy rdzenia: `registry` (rejestr programów, `ProgramInfo`, ładowanie manifestów), `naming` (B.5), `variables` (rejestr zmiennych, trzy formy, rozstrzyganie pierwszeństwa), `preview` (kontrakt zdarzeń podglądu C.0: `emit_preview`, pliki strumienia). Testy rdzenia: 23 istniejące pliki (taksonomia A.4) + `test_naming`, `test_env_forms`, `test_preview`.

### 1.4 Programy istniejące — migracja do monorepo (8 programów, 84 narzędzia)

| Program | Katalog | Narzędzia (po build) | Zmiana funkcjonalna poza nazwą |
|---|---|---|---|
| Files | `files/` | `Read`, `Write`, `Edit`, `NotebookEdit`, `Stat`, `SearchFile`, `SearchContent` (7) | zdarzenia podglądu `change` (diff z `Write`/`Edit`/`NotebookEdit`) i `search` (trafienia) |
| Shell | `shell/` | `Bash`, `Jobs` (2) | reguła 3 s (front), wymuszenie tła, `taskId` |
| Web | `web/` | `Fetch` (1) | zdarzenia `web` |
| Tasks | `tasks/` | `TaskCreate`, `TaskGet`, `TaskList`, `TaskUpdate` (4) | brak (wydzielenie `Report`/`Status`) |
| Session | `session/` | `Report`, `Status` (2) | źródło paneli Z/P/A/S |
| Agents | `agents/` | `AgentStart`, `AgentResult`, `AgentSend`, `AgentStop`, `AgentList` (5) | brak |
| Programs | `programs/` | `SearchPrograms`, `ProgramsCatalog`, `ProgramsDescribe`, `ProgramsRun` + 16 kategorii (20) | tabela aliasów kategorii (`ProgramsOwn` dla `danaco`, `Programs3d`) |
| Vm | `vm/` | `VmCatalog` + 42 narzędzia pul (43) | 4 serwery → 1 program, wspólny klient |

### 1.5 Narzędzia i programy nowe

| Narzędzie / program | Program | Zakres | Warunek wstępny |
|---|---|---|---|
| `SearchWeb` | `web` | wyszukiwanie w sieci | decyzja Q5 (dostawca, dane wychodzące, koszty), R11 |
| `Monitor`, `PowerShell` | `shell` | obserwacja procesów/plików; PowerShell z modelem 3 s | Q6 (miejsce wykonania `pwsh`), R10 |
| `CronCreate`, `CronList`, `CronDelete` | `cron` (nowy) | harmonogram, magazyn, planista | polityka R13 |
| `Lsp`, `SearchCode` | `lsp` (nowy) | serwery języków, indeks symboli | wykaz języków i instalacja serwerów (R12) |
| `GitStatus`, `GitDiff`, `GitLog`, `GitShow` (faza 1); `GitCommit`, `GitBranch` (faza 2) | `git` (propozycja) | podgląd D, polityka repozytoriów | Q3 |

Razem 14 narzędzi nowych; **98 po przebudowie** (84 + 14), przy katalogu z 16 kategoriami.

### 1.6 Zastąpienie WSZYSTKICH narzędzi natywnych silnika

Podstawa: lista 39 narzędzi wbudowanych z kopii `tools.json` (0.1). Klasyfikacja:

| Klasa | Narzędzia natywne | Docelowo |
|---|---|---|
| **A. Zastąpione zwykłym narzędziem MCP (23)** | Bash, PowerShell, Read, Edit, Write, Glob, Grep, NotebookEdit, LSP, ListAgents, Monitor, SendMessage, WebFetch, WebSearch, TaskCreate, TaskGet, TaskList, TaskUpdate, TaskOutput, TaskStop, CronCreate, CronList, CronDelete | `Bash`, `PowerShell`, `Read`, `Edit`, `Write`, `SearchFile`, `SearchContent`, `NotebookEdit`, `Lsp`, `AgentList`, `Monitor`, `AgentSend`, `Fetch`, `SearchWeb`, `TaskCreate/Get/List/Update`, `TaskOutput` → `Jobs` (`output`) i `AgentResult`, `TaskStop` → `Jobs` (`stop`) i `AgentStop`, `CronCreate/List/Delete` |
| **B. Droga przez silnik (11)** | Agent, Workflow, AskUserQuestion, EnterPlanMode, ExitPlanMode, Skill, SubagentHandback, ToolSearch, ListMcpResourcesTool, ReadMcpResourceTool, WaitForMcpServers | nie są zwykłym MCP; wyłączenie natywnego prymitywu konfiguracją/hookiem silnika lub pozostawienie po stronie silnika (taksonomia E.1); `Agent`/`Workflow` kierowane do `AgentStart` (typ `orkiestrator`), `Skill` — prompty MCP serwera `Danaco`, `AskUserQuestion` — elicitation MCP po weryfikacji klienta |
| **C. Do decyzji (5)** | EnterWorktree, ExitWorktree, ScheduleWakeup, SendUserFile, ReportFindings | propozycje: `ScheduleWakeup` → `CronCreate` w trybie jednorazowym; `ReportFindings` → `Report` (operacja `add`); worktree dla sesji głównej i `SendUserFile` wymagają nowej rodziny nazw lub drogi przez silnik (rodzina spoza słownika B.3 — decyzja Danaco Official) |

Warunek „więcej narzędzi, nie mniej”: 98 narzędzi `Danaco` wobec 39 natywnych; wyłączenie natywnych klas A wykonuje się w `tools.json` kont (pole `builtin`) dopiero w etapie wdrożenia (E8), po przejściu testów uprawnień.

### 1.7 Zmienne środowiskowe (zero `DCC_`)

Do zbudowania: rejestr `variables.json` z polami `group`, `subgroup`, `name`, `singleton` (źródło prawdy, generuje trzy formy: `DANACO_CODE_CLI_*`, `DANACO_*`, alias dla singletonów), moduł rozstrzygania pierwszeństwa w `core/variables`, codemod dla repozytoriów (3.5), `test_env_forms`, skan CI odrzucający `DCC_`, mapowanie 13 znaczników `[DCC_*_AGENT]` na `[DANACO_*_AGENT]` w hookach, skillach i parserach. Zmiany semantyczne z D.5: wycofanie `TOOLS_SHELL_FOREGROUND`, zmiana nazwy `…GREP_BACKEND`, `…READ_TOOL`, ujednolicenie `BACKGROUND_AGENTS_*` → `BACKGROUND_AGENT_*`. Zmienne `CLAUDE_CODE_*` (narzucone przez silnik) są poza konwencją.

### 1.8 Podgląd w oknie klienta (kryterium wynikowe)

| Element | Strona serwera MCP (w zakresie planu) | Strona klienta (poza repozytoriami odczytanymi) |
|---|---|---|
| Verbose, czyste wyniki | pole `verbosity`, dwa kanały (wynik minimalny / zdarzenie podglądu) | wyświetlanie `notifications/progress` i dziennika |
| Live grep | zdarzenie `search` z `hits` z `SearchContent`/`SearchFile`/`SearchCode` | panel G |
| Git z diffem każdej zmiany | zdarzenie `change` z `diff_ref` z `Write`/`Edit`/`NotebookEdit`; narzędzia `Git*` | panel D |
| Plan i zadania z procesami, skreślanie | `Task*` (`completed` → skreślenie), `Status`, `taskId` w `Bash`/`Jobs`/`Monitor`/`AgentStart` | panele Z/P |

Aplikacja desktop (winx64) wymaga odrębnej pracy; jej właściciel nie jest wskazany w odczytanych źródłach (zależność zewnętrzna W-1, R8). Do czasu jej wdrożenia serwer dostarcza dane (pliki strumienia, `session.json`, `tasks.md`, `activity.md`), a odbiór po stronie serwera weryfikuje symulowany konsument w testach integracyjnych.

### 1.9 Build, wdrożenie, domknięcie

1. `build/danaco_mcp.py` (agregacja, leniwy import programów, izolacja wyjątków per narzędzie), `build/naming_check.py`, opcjonalnie `build/pack/` (zipapp + SHA-256 + podpis).
2. `servers.tsv` z jednym wierszem `Danaco`; przepisanie `deploy/danaco-mcp-deploy` (kontrola jednej rejestracji, usunięcie dawnych dziesięciu) i `deploy/test_deploy.sh`.
3. Zmiany w repozytorium konfiguracji (render `launch.json`, `tools.json` kont, `rename-map.tsv`, reguły hooków, testy) — w osobnej gałęzi `danaco-config`.
4. Wdrożenie etapowe: konto próbne → konto kanarkowe → `danaco-official`/`danaco-agent`; wycofanie dawnego katalogu po decyzji Danaco Official (kosz).

---

## 2. Podział na podagentów

### 2.1 Dwa kręgi wykonawców (wynik ustalenia środowiskowego 0.2) i zasady

**Krąg 1 — sesja główna o pełnym widoku (S0, z sudo; pełni rolę koordynatora A0).** Wykonuje wszystko, co dotyka `/danaco-nexus/danaco-config` (zmiana zmiennych, hooki, launcher/render `launch.json`, `tools.json` wszystkich kont, `rename-map.tsv`, skille w `plugin/`, governance: `danaco-config-check`, `identifiers-check`, `drift-check`), a także: pomiar bazowy, generowanie wejść zależnych od konfiguracji, **wszystkie testy zależne od konfiguracji**, scalanie, wypychanie na GitHub, wydania i wdrożenie. Podagenci w tle **nie dotykają** `danaco-config` i nie uruchamiają testów zależnych od niego.

**Krąg 2 — podagenci w tle (17), wyłącznie budowa w `/danaco-nexus/danaco-projects/danaco-mcp`.** Ukrycie `danaco-projects` w widoku podagenta jest omijane **jawnymi parametrami `AgentStart`**: `directory` = katalog worktree agenta (`/danaco-nexus/danaco-projects/danaco-mcp/.worktrees/<id>`), `write_scope` = ścieżka zakresu tego agenta w jego worktree (pełna ścieżka bezwzględna; tabela 2.2). Bez obu parametrów agent nie widzi plików i zlecenia nie wolno uruchamiać.

Zasady wspólne:

1. **Jeden agent = jeden katalog zapisu** (`write_scope`, własny worktree). Zakresy są rozłączne; pliki korzenia należą wyłącznie do S0.
2. Agent w tle nie uruchamia kolejnych agentów (głębokość 1, README: „Limity agentów”). Wszystkich uruchamia S0; limit na sesję wynika z `agents.json` (`limit_jednoczesnych`) — plan zakłada **szczyt do 8 równoległych**, nadwyżka czeka w kolejce. Worktree zakłada S0 przed zleceniem (nie parametr `worktree` agenta), aby ścieżka była znana i jawna.
3. Agenci **nie wypychają** do GitHub i nie scalają do `main`: commitują lokalnie na swojej gałęzi; scala i wypycha wyłącznie S0 (3.4).
4. **Wejścia agentów leżą w ich widoku.** W E0 S0 importuje źródła (kod i testy z `c6985fa7`) do repozytorium (3.1.5) i dostarcza w repozytorium wejścia zależne od konfiguracji: (a) migawkę stałą plików konfiguracji potrzebnych testom (`tests-fixtures/config-snapshot/`, zob. 3.2) oraz (b) wyciąg źródeł rejestru zmiennych (`docs/kontrakty/zrodla/`: `code-cli-variables.json`, indeks zmiennych, lista znaczników). Agent nie czyta niczego spoza swojego widoku.
5. Agent nie zmienia plików poza zakresem; potrzebę zmiany cudzego pliku zgłasza S0 jako „żądanie zmiany kontraktu” (plik `docs/kontrakty/zadania/<id>.md` zapisuje S0).
6. Każdy agent kończy raportem: wykonane, wynik bramki lokalnej stopnia 1 (3.2: `lint-imports`, `pytest` zakresu na migawce), odchylenia. Raport zapisuje w swoim katalogu (`<program>/docs/` lub `PROGRAM.md`), nie w katalogu sesji. **Zielony wynik stopnia 1 nie kończy zadania** — odbiera je S0 bramką stopnia 2 w pełnym widoku.

### 2.2 Wykaz wykonawców (17 podagentów + S0 z trzema zadaniami konfiguracyjnymi)

Ścieżki względem korzenia `/danaco-nexus/danaco-projects/danaco-mcp` (w zleceniu `write_scope` podaje się pełną ścieżką do worktree agenta). Wiersze `X1`–`X3` wykonuje S0 w pełnym widoku, nie podagent.

| Id | Zakres | Katalog zapisu (`write_scope`) | Wejście | Zależy od | Etap |
|---|---|---|---|---|---|
| **A0 = S0** | Sesja główna (pełny widok, sudo): koordynator i właściciel repozytorium: korzeń, narzędzia, migawka konfiguracji i źródła rejestru zmiennych, scalanie, wypychanie, PR, wydania, wdrożenie, testy zależne od konfiguracji | `/` (pliki korzenia: `README.md`, `pyproject.toml`, `.importlinter`, `lefthook.yml`, `.github/`, `scripts/`, `CHANGELOG.md`, `servers.tsv`, `tests-fixtures/`, `docs/kontrakty/`) oraz repozytoria zewnętrzne (wiersze X1–X3) | niniejszy plan | zatwierdzenie | E0–E9 |
| **K1** | Rdzeń: protokół, powiadomienia, zasoby, cache, dziennik, podgląd, rejestr, nazwy | `core/danaco_core/{protocol,notify,resources,cache,activity,preview,registry,naming}/`, `core/tests/{...}` odpowiadające | `mcp_core`, `mcp_notify`, `mcp_resources`, `cache`, `activity` | E0 | E1 |
| **K2** | Rdzeń: guard, środowisko, zmienne, wyniki, pulpit sesji, przydział | `core/danaco_core/{guard,environment,variables,results,session,assignment}/`, testy odpowiadające | `mcp_guard`, `mcp_environment`, `results_output`, `session_summary`, `assignment` | E0 | E1 |
| **P1** | Files (7 narzędzi) | `files/` | `files_*`, `danaco-files-mcp.py`, 11 testów `test_files_*` + `test_grep_protection_layers` | K1, K2 (API v0) | E2 |
| **P2** | Shell: `Bash` (3 s), `Jobs` | `shell/danaco_shell/{bash,jobs}/`, `shell/PROGRAM.md`, `shell/danaco_shell/__init__.py`, `shell/tests/{bash,jobs}/` | `shell_jobs`, `danaco-shell-mcp.py`, 6 testów shell | K1, K2 | E2 |
| **P3** | Shell nowe: `Monitor`, `PowerShell` | `shell/danaco_shell/{monitor,powershell}/`, `shell/tests/{monitor,powershell}/` | specyfikacja C.2; Q6 | K1, K2; kontrakt wykrywania podpakietów z P2 | E3 |
| **P4** | Web: `Fetch` + `SearchWeb` | `web/` | `web_http`, `web_render`, `danaco-web-mcp.py`, 5 plików testów; Q5 | K1, K2; `SearchWeb` po Q5 | E2/E3 |
| **P5** | Tasks i Session | `tasks/`, `session/` | `tasks_store`, `tasks_views`, `report_tool`, `status_tool`, `danaco-tasks-mcp.py`, ~11 testów | K1, K2 | E2 |
| **P6** | Agents | `agents/` | `background_agents` (1889 wierszy), `agent_registry`, `agent_display`, `agent_watch`, `danaco-agents*.py`, ~9 testów | K1, K2 | E2 |
| **P7** | Programs | `programs/` | `programs_run`, `programs_prompts`, `danaco-programs-mcp.py`, `danaco-programs.py`, 6 testów | K1, K2 | E2 |
| **P8** | Vm | `vm/` | `danaco-vm-mcp.py` + 4 pliki opakowujące, `test_vm_server`, `test_programs_vm_catalog_links` | K1, K2 | E2 |
| **P9** | Cron (nowy) | `cron/` | taksonomia C.10, R13 | K1, K2 | E3 |
| **P10** | Lsp (nowy) | `lsp/` | taksonomia C.10, R12 | K1, K2 | E3 |
| **P11** | Git (propozycja) | `git/` | taksonomia C.11, R15 | K1, K2; Q3 | E3 |
| **B1** | Build i testy integracyjne | `build/`, `tests-integration/`, `deploy/` | manifesty wszystkich programów | zamknięcie E2 (wszystkie P1–P8), E3 dla nowych | E4 |
| **V1** | Codemod zmiennych w monorepo | wszystkie katalogi **po zamrożeniu pozostałych agentów** (okno wyłączne, 2.4) | rejestr `variables.json` (K2) | zamknięcie E4 | E5 |
| **X1** (S0) | Repozytorium `danaco-config`: hooki, reguły, launcher/render `launch.json`, `rename-map.tsv`, testy server-config, szablony i pliki `tools.json` wszystkich kont | czyste worktree `danaco-config` założone przez S0: `danaco-server-config/{hooks,rules,tests}/`, `danaco-code-cli-config/templates/` i pliki kont | 0.3, 0.4, 1.6 | rejestr (K2) i mapa nazw (zatwierdzona) | E6 |
| **X2** (S0) | Skille/pluginy: znaczniki `[DCC_*_AGENT]`, nazwy narzędzi w skillach | to samo worktree: `danaco-code-cli-config/plugin/` (≥ 236 plików), `skills-src/` | 0.3 | rejestr (K2) | E6 |
| **X3** (S0) | Usługi i konta: `danaco-services` (≥ 8 plików), `environment.json` kont, wykaz zmiennych; zakres `danaco-services` bez zależności od konfiguracji można zlecić podagentowi z jawnym `directory`/`write_scope` | worktree `danaco-services` | 0.1, 0.3 | rejestr (K2), E4 | E6 |
| **Q1** | Niezależny weryfikator (przegląd kodu i wyniki stopnia 1; bez testów zależnych od konfiguracji — te robi S0; zapisuje wyłącznie raporty) | `docs/odbior/` | kryteria etapów | po każdym etapie | E1–E9 |
| **D1** | Dokumentacja projektu (architektura, eksploatacja, katalog narzędzi, indeks kart programów) | `docs/` poza `docs/kontrakty/`, `docs/odbior/` | wyniki agentów | E4 | E4–E9 |

Liczność: rdzeń 2, programy 11, build 1, zmienne w monorepo 1 (V1), weryfikacja 1, dokumentacja 1 = **17 podagentów w tle**; S0 wykonuje dodatkowo X1–X3 (prace w `danaco-config`/kontach) i jest jedynym wykonawcą testów zależnych od konfiguracji. Wariant oszczędny (10 podagentów): scalić K1+K2, P3 do P2, P9+P10+P11 w jednego, D1 do S0. Obciążenie S0 w E6 (mechaniczny codemod + ręczna weryfikacja hooków) jest ścieżką krytyczną etapów E6–E8; nie przydzielać S0 w tym czasie scalania wielu gałęzi agentów.
Uwaga o `V1`: codemod w monorepo (E5) zapisuje wyłącznie w `danaco-projects`, więc może go wykonać podagent z jawnym zakresem; rejestr zmiennych, z którego korzysta, przygotowuje S0 (2.1.4).

### 2.3 Kolejność i zależności

```
E0 przygotowanie (A0, decyzje Q1–Q8)
 └─ E1 rdzeń (K1, K2)  ── zamrożenie API rdzenia „core v0” ──┐
     ├─ E2 migracja: P1 P2 P4 P5 P6 P7 P8 (równolegle)        │
     ├─ E3 nowe:     P3 P9 P10 P11 (+ SearchWeb w P4)         │
     └─ E6 przygotowanie repozytoriów zewnętrznych: X1 X2 X3 (gałęzie niescalane)
 E4 build (B1) ── po E2 i E3 ── zamyka kontrakt tools/list
 E5 zmienne w monorepo (V1, okno wyłączne) ── po E4
 E6 domknięcie repozytoriów zewnętrznych (X1–X3 rebase na rejestr po E5)
 E7 nadzór/podgląd (testy konsumenta, K1+P1+P2+P5 poprawki w zakresach)
 E8 wdrożenie etapowe (A0 + X1/X3 + B1)
 E9 domknięcie (D1, A0)
```

Kolejność zgodna ze zleceniem: **rdzeń → programy → build → zmienne → wdrożenie**. Wyjątki uzasadnione: (a) S0 przygotowuje gałęzie repozytoriów zewnętrznych (X1–X3) równolegle do pracy podagentów, ponieważ ich zakresy nie przecinają się z monorepo (te prace wykonuje wyłącznie sesja o pełnym widoku); (b) nowe programy (P3, P9–P11) powstają od początku bez `DCC_`, więc nie wymagają codemodu.

### 2.4 Okno wyłączne dla zmiennych (E5)

Codemod zmiennych dotyka plików wszystkich programów. Aby uniknąć konfliktów, w E5 obowiązuje **zamrożenie**: P1–P11, K1, K2, B1 są zakończeni i scaleni do `main`; V1 pracuje sam w jednym worktree na jednej gałęzi `chore/variables-three-forms`, wykonuje skrypt z rejestru, następnie A0 scala. Do czasu E5 kod migrowanych programów odczytuje zmienne przez `core/variables`, które akceptuje trzy formy **oraz (tylko wewnątrz monorepo) formę historyczną `DCC_*`**; po E5 ścieżka historyczna jest usuwana, a skan `DCC_` jest bramką blokującą (zgodnie z ustaleniem 6: bez okresu zgodności w wydaniu).

---

## 3. Sposób przeprowadzenia budowy

### 3.1 Gałęzie i worktree

1. Model: trunk-based (`main` jedyna długowieczna); gałęzie krótkie `feat/<id>-<opis>`, `chore/...`, `fix/...`; GitFlow tylko na wyraźną zgodę (polityka repozytoriów 21.4).
2. Każdy agent pracuje w **własnym worktree** (`git worktree add`), nigdy w katalogu głównym i nigdy w drzewie innej sesji: `/danaco-nexus/danaco-projects/danaco-mcp/.worktrees/<id>` (wpis `.worktrees/` dodaje do `.gitignore` A0). Przełączanie gałęzi w katalogu głównym jest zabronione, gdy pracują inne sesje.
3. Repozytoria zewnętrzne (`danaco-config`, `danaco-services`): prace wykonuje **S0 w pełnym widoku** (nie podagenci, zob. 0.2 i 2.1), w osobnych worktree założonych z `origin` na gałęziach `chore/...`, nie w katalogu roboczym wspólnym z innymi sesjami. `DANACO_CONFIG_ROOT` dla testów wskazuje checkout o znanej rewizji. Zakaz `git add -A`/`git commit -a` w drzewie `danaco-config`: bieżące drzewo może zawierać zmiany innych sesji (7 zmodyfikowanych plików widocznych w `git status`), a w widoku podagenta wygląda na niepełne.
4. Tożsamość i atrybucja: `GIT_AUTHOR_*`/`GIT_COMMITTER_*` lub `git -c`; `git config --global` jest zamknięte. Wiadomości: Conventional Commits 1.0.0 (`<typ>(<zakres>): <opis>`), stopka `Refs:` oraz `Co-Authored-By: Danaco Agent in Danaco Code CLI [danaco-agent-5-0] <support@danaco-group.pl>`; `Signed-off-by` (DCO 1.1). Podpisy commitów: wymagane polityką, a obecne rewizje ich nie mają — decyzja Q9 (3.6).
5. Import historii (Q7, rekomendacja: wykonać, jak w poprzedniej migracji „with history”): `git filter-repo --subdirectory-filter agents/danaco-mcp` na klonie roboczym `danaco-programs` w `$TMPDIR`, przeniesienie plików do docelowych katalogów **jednym commitem `git mv` na gałęzi importu**, scalenie do `main` z `--allow-unrelated-histories`. Dzięki temu `git log --follow` działa po przeniesieniu. Stan źródłowy zapisuje `docs/ORIGIN.md` (rewizja `c6985fa7`). Alternatywa: bez importu, z odsyłaczem do `git log` w `danaco-programs`.

### 3.2 Bramka testów (kolejność uruchamiania)

Środowisko: `export PYTHONDONTWRITEBYTECODE=1 DANACO_CONFIG_ROOT=<korzeń konfiguracji>`; Python 3.13, pytest 9, `-p no:cacheprovider`. Testy czytają hooki, guardy i wykaz zmiennych z repozytorium konfiguracji (README katalogu: `DANACO_CONFIG_ROOT`, domyślnie `/danaco-nexus/danaco-config`).

**Bramka dwustopniowa (skutek ustalenia 0.2).** W widoku podagenta `danaco-config` jest ukryty, więc testy zależne od konfiguracji padają fałszywie. Dlatego:

| Stopień | Kto i gdzie | Konfiguracja | Znaczenie wyniku |
|---|---|---|---|
| **Stopień 1 — lokalny** | podagent w swoim worktree (jawne `directory` i `write_scope`) | `DANACO_CONFIG_ROOT=<worktree>/tests-fixtures/config-snapshot` — stała migawka plików potrzebnych testom (guardy, `code-cli-variables.json`, reguły hooków), zapisana w repozytorium przez S0 z konkretnej rewizji `danaco-config` (zapisana w `tests-fixtures/config-snapshot/REWIZJA`) | wskazówka dla agenta; **nie odbiera zadania**. Testy oznaczone `requires_config`, których migawka nie obsługuje, są uruchamiane w stopniu 2 (znacznik, nie pominięcie — nie zwiększa licznika pominiętych) |
| **Stopień 2 — pełny** | S0 w pełnym widoku, na wyniku scalenia | `DANACO_CONFIG_ROOT=/danaco-nexus/danaco-config` (albo checkout znanej rewizji) | **jedyny wiążący wynik**: komplet testów (w tym zależnych od konfiguracji), governance 3.3, bramki G0–G7 |

Migawkę odświeża S0 po każdej zmianie źródeł w `danaco-config`; test `core/tests/test_snapshot_fresh` (uruchamiany w stopniu 2) porównuje migawkę z konfiguracją i zgłasza rozjazd (R22). Migawka zawiera wyłącznie pliki bez sekretów; zakres zatwierdza Danaco Official (Q14).

| Poziom | Polecenie / kontrola | Kryterium |
|---|---|---|
| G0 — kontrakty importów | `lint-imports` z nowym `.importlinter` | 4 kontrakty zielone: `core` nie importuje programów; programy nie importują się wzajemnie; programy importują tylko `core`; `build` importuje wszystko |
| G1 — testy programu | `pytest -q -p no:cacheprovider <program>/tests core/tests` | zero porażek; pokrycie ≥ 80% (≥ 90% dla komponentów krytycznych: guard, środowisko, uprawnienia, granica IPC), regresja pokrycia ≤ 2 p.p.; mutacje (`mutmut`) ≥ 70% dla komponentów krytycznych |
| G2 — księga testów | skrypt `scripts/test-ledger`: mapuje identyfikatory testów z `c6985fa7` na nowe lokalizacje | **żaden test nie ginie bez wpisu**; suma po migracji ≥ `1930 passed` + nowe; liczba pominiętych nie rośnie ponad 17 |
| G3 — nazwy | `build/naming_check.py` i `core/tests/test_naming` | 98 nazw, brak kolizji, wyrażenie `^[A-Z][A-Za-z0-9]*$`, ≤ 51 znaków, zamknięty słownik rodzin |
| G4 — kontrakt serwera | `tests-integration` (`tools/list` poziomów basic/standard/full, snapshot, bajtowa tożsamość schematów z dokładnością do nazw, README ↔ kod) | zgodność z snapshotem `tools_list_snapshot` przepisanym na serwer zagregowany |
| G5 — zmienne | `test_env_forms`, skan `DCC_` (po E5) | zero trafień w kodzie, testach, dokumentach, konfiguracji i hookach; aliasy tylko dla singletonów |
| G6 — governance | zob. 3.3 | zielone |
| G7 — jakość i bezpieczeństwo | `danaco-quality-check`, `gitleaks`, analiza zależności, SAST | zero `error`/high/critical; złożoność cyklomatyczna funkcji ≤ 15; duplikacja ≤ 5% |

Zasada: podagent zgłasza gotowość po zielonym G0–G3 stopnia 1 dla swojego zakresu; zadanie jest odebrane dopiero po zielonym stopniu 2, który S0 uruchamia w pełnym widoku przed każdym scaleniem pełne G0–G7 na wyniku scalenia (nie na gałęzi agenta).

### 3.3 Governance (kontrole konfiguracji)

Wszystkie kontrole poniżej wykonuje **S0 w pełnym widoku** (wymagają `danaco-config`); podagenci ich nie uruchamiają.

| Kontrola | Wywołanie (potwierdzić na karcie programu przed pierwszym użyciem) | Kiedy |
|---|---|---|
| `danaco-config-check` | `danaco-config-check run --mode fast` (po zmianach w repozytorium konfiguracji także `--mode full`; `regen … --check`) | po każdej zmianie w `danaco-config` (X1–X3), przed scaleniem i przed wdrożeniem |
| `identifiers-check` | `danaco-config/danaco-server-config/tests/identifiers-check.py` — reguły `polish-member`, `polish-word`, `interface-name-polish` (identyfikatory i nazwy interfejsów bez członów polskich) | na całym monorepo przed scaleniem; dotyczy nazw plików, modułów, podpoleceń, kluczy JSON. Sposób wskazania zakresu ustala A0 w E0 (zakres nie został potwierdzony w odczycie). |
| `drift-check` | `danaco-config-drift-check`; testy: `cd danaco-server-config && python3 -I -m pytest tests/drift-check -q` | przed i po wdrożeniu (E8) oraz po zmianach lokalizacji konfiguracji |
| Standard README | `/usr/local/sbin/danaco-directory-check --scope <katalog>` | każdy katalog repozytorium ma README z wykazem; wynik: `spoza wykazu 0`, `wpisy bez pliku 0`, `opisy niepełne 0` |
| Pozostałe dostępne programy | `danaco-quality-check`, `danaco-release-check`, `danaco-write-check`, `lefthook`, `gitleaks`, `lint-imports`, `mutmut`, `coverage`, `git-filter-repo` | wg tabeli 3.2 i E9 |

Ograniczenie: GitHub Actions na hostowanych runnerach nie zobaczy `/danaco-nexus`; w `.github/workflows` działa wyłącznie podzbiór niezależny od nexusa (G0, G3, testy jednostkowe z kopią fixture konfiguracji, skan `DCC_`, gitleaks). **Bramką rozstrzygającą jest lokalne G0–G7 na danaco-nexus**; jej wynik A0 zapisuje w opisie PR.

### 3.4 Integracja i podłączenie remote GitHub

1. Remote `origin` już wskazuje `https://github.com/DanacoGroup/danaco-mcp.git`; dla zgodności z resztą (`git@github.com:DanacoGroup/…`) A0 może ustawić SSH po sprawdzeniu klucza wdrożeniowego (decyzja Q10, bez wpływu na plan). Push HTTPS: `git -c credential.helper='!gh auth git-credential' push`, `GIT_TERMINAL_PROMPT=0`.
2. Przepływ: agent → commit w swoim worktree → A0 pobiera gałąź z lokalnego worktree (`git fetch <ścieżka> <gałąź>`), uruchamia bramkę, wypycha gałąź na GitHub, otwiera PR (`gh pr create`, opis kończy się: „Generated in Danaco Code CLI by Danaco Agent [danaco-agent-5-0]”), scala **squash** po zielonej bramce i przeglądzie.
3. Przegląd: polityka wymaga 2 recenzentów (3 dla komponentów krytycznych: guard/uprawnienia, środowisko, granica IPC) i zakazuje samodzielnego scalania. **GitHub w tym planie nie wymusza ochrony gałęzi (HTTP 403).** Kompensata: (a) `lefthook` pre-push odrzuca push do `main` poza skryptem A0, (b) A0 nie scala własnych zmian bez wpisu przeglądu Q1 (`docs/odbior/`), (c) decyzja Q9: przejście na plan z ochroną gałęzi albo formalna akceptacja kompensaty.
4. Wydania: SemVer 2.0.0; pierwsze wydanie `1.0.0` po E8; tag podpisany, artefakt z SHA-256 i podpisem klucza wydawniczego; `CHANGELOG.md` generuje `danaco-changelog` (nie edytować ręcznie).

### 3.5 Metoda codemodu zmiennych

1. Rejestr `variables.json` (K2) tworzony z: kodu (`os.environ`, `setting()`), README (155 zmiennych), `danaco-variables-index.json` (134 wpisy), kopii kont (131 w `code-cli-variables.md`). Test uzgadnia zbiory (każda zmienna kodu jest w rejestrze i odwrotnie).
2. Skrypt `scripts/variables-codemod` (A0 zatwierdza, V1 uruchamia) zamienia `DCC_<X>` na formę pełną/długą wg rejestru, znaczniki `[DCC_*_AGENT]` na `[DANACO_*_AGENT]` (alias), w trybie `--check` wypisuje listę bez zapisu. Operacja jest powtarzalna i odwracalna (jedna rewizja).
3. Repozytoria zewnętrzne dostają ten sam skrypt z tym samym rejestrem (X1–X3); jedno wydanie łączne (R14).
4. Weryfikacja: skan `DCC_` = 0 w czterech repozytoriach; testy hooków (`test_hooks`, `test_account_variables*`) zielone; ręczna kontrola dwóch znaczników w żywej sesji próbnej.

### 3.6 Wdrożenie (E8)

1. Artefakt: wydanie budowane do katalogu wydań **poza drzewem roboczym** (proponowana ścieżka do zatwierdzenia: `/danaco-nexus/danaco-programs/agents/danaco-mcp-runtime/releases/<semver>` z dowiązaniem `current`), nie uruchamianie serwera z drzewa deweloperskiego. Rollback = przełączenie `current` i/lub przywrócenie dziesięciu wierszy `servers.tsv`.
2. Kolejność: (1) `deploy/danaco-mcp-deploy --check --account-config <konto próbne>`; (2) konto próbne z `launch.json` zawierającym jedynie serwer `Danaco`; (3) konto kanarkowe (`danaco-agent`) przez 24 h; (4) `danaco-official`. `launch.json` powstaje przez render profilu w repozytorium konfiguracji (nie zapisywać ręcznie).
3. Przełączenie dotyczy nowych sesji; sesje trwające zachowują stare serwery do zakończenia (komunikat dla Danaco Official o oknie przejściowym).
4. Po wdrożeniu: `drift-check`, `danaco-config-check run --mode deploy` (jeżeli tryb dostępny na hoście), próba funkcjonalna: po jednym narzędziu z każdej rodziny, bramka „opis programu przed uruchomieniem” (hook) na nowych nazwach.

### 3.7 Decyzje wymagane od Danaco Official (blokujące wg etapów)

| Id | Decyzja | Rekomendacja | Blokuje |
|---|---|---|---|
| Q1–Q4, Q8 | wg taksonomii E.3 | jak w taksonomii | E0 |
| Q5 | dostawca, zakres danych i koszty `SearchWeb` | wskazać przed E3 | P4 (`SearchWeb`) |
| Q6 | miejsce wykonania `PowerShell` | rozstrzygnąć przed E3 | P3 |
| Q7 | import historii | wykonać (3.1.5) | E0 |
| Q9 | ochrona `main` bez GitHub Pro; podpisy commitów | plan z ochroną lub formalna kompensata; skonfigurować podpisy | E2 (pierwsze scalenia) |
| Q10 | układ katalogu projektu: dziś repozytorium jest korzeniem `danaco-mcp/` z katalogami kont, a pozostałe projekty mają `repository/` i `environments/`; wpis do wykazu `danaco-projects/README.md` | pozostawić; dopisać wiersz w README `danaco-projects` | E0 |
| Q11 | klasa C z 1.6 (worktree sesji głównej, `SendUserFile`, `ScheduleWakeup`, `ReportFindings`) i nowa rodzina nazw | decyzja przed E7 | E7 |
| Q12 | właściciel i termin prac po stronie aplikacji desktop (W-1) | wskazać | E7 (odbiór panelu) |
| Q13 | próg jakości dla kodu przeniesionego (3.8, R7) | „brak regresji względem stanu wyjściowego” + rejestr długu | E1 |
| Q14 | zakres i zgoda na migawkę plików konfiguracji w repozytorium (`tests-fixtures/config-snapshot/`, repozytorium prywatne, bez sekretów); alternatywa: testy `requires_config` wyłącznie w stopniu 2 | migawka bez sekretów, zatwierdzona lista plików | E0 |

### 3.8 Pomiar bazowy (E0)

Przed pierwszą zmianą A0 zleca jednorazowy pomiar na rewizji `c6985fa7` (w czystym checkoucie): pełny przebieg testów (oczekiwane `1930 passed, 17 skipped`), `tools/list` wszystkich dziesięciu serwerów (złoty wzorzec nazw i schematów), pokrycie, złożoność cyklomatyczna (największe pliki: `files_write_tools.py` 2482 wiersze, `background_agents.py` 1889, `mcp_core.py` 1676), duplikacja, liczba zmiennych. Wyniki trafiają do `docs/odbior/E0-baza.md` i są odniesieniem dla bramek (zob. R7).

---

## 4. Ryzyka i koordynacja

### 4.1 Równoległe sesje (flota) nadpisujące to samo drzewo

Obserwacje z odczytu: (a) `danaco-programs` na gałęzi `feat/session-visibility` ma 16 niezatwierdzonych zmian w `catalog/` innej sesji; (b) `danaco-config` ma w pełnym widoku niezatwierdzone zmiany innych sesji (w widoku podagenta drzewo wygląda na niepełne — 0.2); (c) w ciągu jednej godziny powstało i zmieniało się repozytorium `danaco-mcp` (18:16–18:17 UTC) — zapis przez dwie sesje jest realny; (d) obecny katalog `agents/danaco-mcp` jest wspólny dla sesji i dowiązany jako `danaco-mcp-programs-config`.

**Rekomendacja: jeden właściciel repozytorium (A0) oraz twardy podział katalogów** (oba środki jednocześnie):

1. **Jeden właściciel zapisu do `main` i do GitHub**: A0. Inne sesje i agenci nie mają prawa zapisu do `main` ani do katalogu głównego repozytorium; pracują w worktree (3.1).
2. **Blokada budowy**: plik `.budowa-wlasciciel` w korzeniu (identyfikator sesji A0, czas), sprawdzany przez `lefthook` pre-commit; commit w katalogu głównym przez inną sesję jest odrzucany. Dopisanie pliku to zadanie A0 w E0.
3. **Rozłączność zakresów**: tabela 2.2; `write_scope` w `AgentStart` egzekwuje granicę; A0 weryfikuje po każdym zadaniu `git diff --name-only <baza>..<gałąź>` względem zakresu (skrypt `scripts/scope-check`) — plik poza zakresem = odrzucenie gałęzi.
4. **Zakaz pracy w drzewie `agents/danaco-mcp`** w czasie budowy (źródło odniesienia tylko do odczytu; jedyne zmiany tam to ewentualne poprawki błędów produkcyjnych, każda z odnotowaniem w `docs/rejestr-rozbieznosci.md` i ręcznym przeniesieniem). Dzięki temu punkt wyjścia `c6985fa7` jest stały.
5. **Okno wyłączne E5** (2.4) — jedyny moment, w którym zakresy nakładają się; wymaga zamrożenia pozostałych agentów.
6. **Repozytoria zewnętrzne** tylko przez czyste klony/worktree; scalanie do `danaco-config` i `danaco-services` wyłącznie przez A0 po zielonych kontrolach 3.3.
7. **Dziennik zajętości**: `docs/kontrakty/zajetosc.md` (zapisuje A0): agent → worktree → zakres → stan. Kolizja wykryta przez `scope-check` blokuje scalanie.

### 4.2 Rejestr ryzyk

| Id | Ryzyko | Skutek | Ograniczenie |
|---|---|---|---|
| R1 | Kopia `tools.json` odczytana przez podagenta jest nieaktualna (brak 4 serwerów), a plik rzeczywisty jest widoczny tylko w pełnym widoku | błędny inwentarz uprawnień | S0 porównuje inwentarz z `tools.json` wszystkich kont w E0; do tego czasu kopia jest orientacyjna |
| R2 | Jeden proces = wspólna domena awarii 98 narzędzi | awaria programu zatrzymuje wszystkie | wyjątki izolowane per narzędzie, leniwy import, test odporności; opcja podprocesów dla `vm` i `agents` |
| R3 | Zmiana nazw w hookach, regułach, testach, skillach (47 plików konfiguracji, 100 plików agents, 8 plików usług) | zablokowane lub niechronione wywołania | jedno wydanie obejmujące kod, hooki i uprawnienia; `rename-map.tsv`; test pokrycia nazw |
| R4 | **Ograniczony widok podagentów**: `danaco-config`, `danaco-projects`, `danaco-cache` ukryte (`PROJECT_HIDDEN_ROOT_DIRECTORIES`); `danaco-config` wygląda w nim na niepełny, testy zależne od konfiguracji padają fałszywie, a zlecenie bez jawnego `directory`/`write_scope` kończy się pracą na niewidocznych plikach lub ich uszkodzeniem. Konfiguracja jest nienaruszona (2532 pliki śledzone, 0 skasowanych) | fałszywe porażki, błędne wnioski o uszkodzeniu, niezamierzone zmiany | (a) wszystkie prace w `danaco-config` i na kontach wykonuje wyłącznie S0 w pełnym widoku; (b) zlecenia podagentów zawsze z `directory` i `write_scope` (2.1); (c) bramka dwustopniowa z migawką konfiguracji (3.2); (d) w raportach agentów porażka w teście z `requires_config` nie jest traktowana jako wada kodu do czasu stopnia 2; (e) liczby z odczytu 0.3 powtórzone przez S0 w pełnym widoku w E0 |
| R5 | Silnik może nie obsługiwać wzorców prefiksowych uprawnień (`mcp__Danaco__Vm*`) | brak selektywnych uprawnień | próba w E0 na koncie próbnym; w razie braku — głowy grup `…_ENABLED` i przydział |
| R6 | Limit opisów serwera (`CLAUDE_CODE_MAX_MCP_DESCRIPTION_LENGTH`, 40000 wg README) przy 98 narzędziach w jednym serwerze | przycięcie opisów | skrócenie opisów (≤ 400 znaków), skille/prompty; awaryjnie `ProgramsCategory` (E.2 wariant B); test budżetu w G4 |
| R7 | Kod przeniesiony może nie spełniać progów polityki (złożoność ≤ 15, duplikacja ≤ 5%, pokrycie 80/90%, mutacje 70%) | blokada scalania całości | pomiar bazowy (3.8), próg „brak regresji”, rejestr długu zatwierdzony (Q13); refaktoryzacja poza zakresem migracji |
| R8 | Brak prac po stronie aplikacji desktop (podgląd) | kryterium nadzoru nieosiągnięte mimo gotowego serwera | Q12; testy konsumenta symulowanego; wdrożenie panelami Z, P, D, G |
| R9 | Reguła 3 s: więcej wywołań, wyścigi sekwencji | błędy w skryptach agentów | `Jobs` (`wait_for`, `wait_any`), `Monitor`, aktualizacja skillów; testy łańcuchowe |
| R10 | `pwsh` na hoście Linux; klient Windows | brak środowiska | Q6; alternatywa `VmWindowsExec` |
| R11 | `SearchWeb` wysyła dane poza infrastrukturę | wyciek, koszty | polityka danych, filtr zapytań, maskowanie, audyt |
| R12 | Brak serwerów języków dla `Lsp` | niepełne pokrycie | wykaz języków w manifeście, degradacja do `SearchContent` |
| R13 | `Cron` uruchamia zadania poza sesją | niekontrolowane koszty | wiązanie z kontem/sesją, limity, audyt, brak `AgentStart` bez budżetu |
| R14 | Brak okresu zgodności zmiennych | niezgodność odbiorców w trakcie wdrożenia | jedno wydanie łączne, okno wyłączne E5, skan CI, plan wycofania |
| R15 | `Git*` zapis łamie politykę gałęzi | naruszenie polityki | faza 2 po zatwierdzeniu, `git/policy` |
| R16 | Przepisanie testów kontraktowych | utrata gwarancji | księga testów G2, zachowanie porównań bajtowych |
| R17 | Brak ochrony `main` na GitHubie (HTTP 403), commity bez podpisu | obejście polityki | kompensata 3.4.3, decyzja Q9 |
| R18 | Limit agentów: 1000 w serwerze, `limit_jednoczesnych` na sesję; głębokość 1 | opóźnienia | do 8 równoległych, kolejka A0 |
| R19 | Uruchamianie produkcji z drzewa deweloperskiego | niekontrolowana zmiana w działaniu | wydania w osobnym katalogu z `current` (3.6.1) |
| R20 | Sesja S0 przerwana w trakcie | utrata stanu koordynacji | stan w `docs/kontrakty/zajetosc.md` i w zadaniach sesji (`Task*`), wznowienie przez `danaco-session-takeover` |
| R21 | S0 jest jedynym wykonawcą prac konfiguracyjnych, testów stopnia 2 i scalania (wąskie gardło) | wydłużenie E6–E8, kolejka odbiorów | odbiory partiami; mechaniczny codemod; wydzielenie do podagenta zakresów niezależnych od konfiguracji (`danaco-services`, V1); harmonogram E6 planuje obciążenie S0 |
| R22 | Migawka konfiguracji w repozytorium rozjeżdża się z `danaco-config` | zielony stopień 1, czerwony stopień 2; stare reguły w testach | `REWIZJA` w migawce, test `test_snapshot_fresh` w stopniu 2, odświeżenie przez S0 po każdej zmianie źródeł; migawka bez sekretów (Q14) |

---

## 5. Harmonogram etapów i kryteria odbioru

Czasy są szacunkami roboczymi (dni robocze, praca równoległa) do skorygowania po pomiarze bazowym E0; ścieżka krytyczna: E0 → E1 → E2 → E4 → E5 → E8 → E9 ≈ 14 dni.

| Etap | Okno | Agenci | Zakres | Kryteria odbioru |
|---|---|---|---|---|
| **E0 Przygotowanie** | D1 | S0 (A0), Q1 | decyzje Q1–Q10, Q13, Q14; szkielet i oprzyrządowanie (1.2); pomiar bazowy (3.8) i **powtórzony w pełnym widoku pomiar `DCC_` oraz inwentarz `tools.json` kont**; import historii (źródła w widoku agentów); migawka konfiguracji i źródła rejestru zmiennych; worktree agentów; `.worktrees/`, blokada budowy, `scripts/` | zatwierdzona taksonomia; `lint-imports` zielony na szkielecie; `E0-baza.md` z `1930 passed, 17 skipped` na `c6985fa7`; złoty `tools/list` 10 serwerów zapisany; `danaco-directory-check` zielony; test uprawnień prefiksowych (R5) wykonany |
| **E1 Rdzeń** | D2–D3 | K1, K2, Q1 | `core/` bez zmiany zachowania + `registry`, `naming`, `variables`, `preview` | 23 testy rdzenia przeniesione (księga G2 bez strat) i zielone; pokrycie krytycznych ≥ 90%; **zamrożony kontrakt „core v0”** (`ToolSpec`, `tool_specs()`, `PROGRAM.md`, `emit_preview`); G0 zielone |
| **E2 Migracja programów** | D3–D6 | P1, P2, P4, P5, P6, P7, P8, Q1 | 8 programów, 84 narzędzia pod nowymi nazwami, bez zmiany funkcji (poza regułą 3 s w P2 i zdarzeniami podglądu w P1/P2/P4/P5) | każdy program: testy własne zielone, importy tylko z `core`, `PROGRAM.md` z nazwami dev → build, README programu w standardzie; księga G2: wszystkie testy źródłowe odwzorowane |
| **E3 Programy i narzędzia nowe** | D3–D7 | P3, P9, P10, P11, P4 (`SearchWeb`) | `Monitor`, `PowerShell`, `Cron*`, `Lsp`, `SearchCode`, `Git*` (faza 1), `SearchWeb` | 14 narzędzi z testami (pokrycie ≥ 80%), brak `DCC_` w nowym kodzie, `SearchWeb`/`PowerShell` tylko po Q5/Q6, polityki R11–R15 zaimplementowane i przetestowane |
| **E4 Build i integracja** | D7–D8 | B1, D1, Q1 | `build/danaco_mcp.py`, `naming_check`, `tests-integration`, `servers.tsv` (1 wiersz), `deploy/`, pakowanie | `tools/list` serwera `Danaco` = dokładnie 98 nazw z tabel taksonomii C.2–C.11; G0–G4 zielone; budżet opisów (R6) mieści się; start serwera odmawia przy sztucznej kolizji nazw (test); `test_deploy.sh` zielony na koncie próbnym |
| **E5 Zmienne** | D9–D10 | V1 (okno wyłączne), K2 | codemod w monorepo, usunięcie ścieżki historycznej `DCC_` | skan `DCC_` = 0 w monorepo; `test_env_forms` zielone; pełne G0–G7 zielone; liczba testów ≥ stan sprzed E5 |
| **E6 Repozytoria zewnętrzne** | D4–D11 (równolegle z E2–E5 po stronie S0, domknięcie po E5) | **S0** (X1, X2, X3; w pełnym widoku), opcjonalnie podagent dla `danaco-services`, Q1 | hooki, reguły, `rename-map.tsv`, szablony i pliki `tools.json`/`environment.json`, 236 plików skilli, usługi | skan `DCC_` = 0 w `danaco-config` i `danaco-services` (w tym znaczniki `[DCC_*_AGENT]`); `danaco-config-check run --mode full` i `drift-check` zielone; testy `work-mode` i `hooks` zielone na nowych nazwach; gałęzie gotowe do scalenia, niescalone |
| **E7 Nadzór w kliencie** | D10–D12 | K1, P1, P2, P5, P11 (w swoich zakresach), Q1 | zdarzenia `change`/`search`/`process`, `Git*`, `taskId`, symulowany konsument | konsument testowy odtwarza: diff każdej zmiany `Write`/`Edit`/`NotebookEdit`, zestawy trafień `SearchContent`, procesy z kodami wyjścia, listę zadań ze skreśleniem po `completed`; pokaz na koncie próbnym (po stronie klienta: wg Q12) |
| **E8 Wdrożenie etapowe** | D12–D13 | S0 (X1, X3), B1 (artefakt) | scalenie repozytoriów zewnętrznych, wydanie `1.0.0`, konto próbne → kanarkowe → `danaco-official` | `danaco-mcp-deploy --check` kod 0; 24 h kanarka bez błędów w dzienniku bezpieczeństwa; po jednym wywołaniu z każdej rodziny; `drift-check` zielony; wycofanie przećwiczone (przełączenie `current`) |
| **E9 Domknięcie** | D14 | A0, D1, Q1 | dokumentacja, `CHANGELOG`, tag, sprzątanie worktree, wpis w `danaco-projects/README.md`, wniosek o kosz dla dawnego `agents/danaco-mcp` | raport odbioru `docs/odbior/E9.md`; `danaco-directory-check` zielony; wszystkie pliki pomocnicze usunięte (zasada czystości); stary katalog przekazany do decyzji Danaco Official (usuwa wyłącznie Danaco Official) |

Liczba etapów: **10 (E0–E9)**. Kamienie milowe do raportu dla Danaco Official: koniec E0 (zatwierdzenie decyzji), koniec E4 (serwer `Danaco` z 98 narzędziami), koniec E8 (produkcja), E9 (zamknięcie).

---

## 6. Zasady szczegółowe dla zadań agentów (wzorzec zlecenia)

Każde zlecenie `AgentStart` zawiera: identyfikator (tabela 2.2), **jawne `directory` (worktree agenta) i `write_scope` (pełna ścieżka zakresu w tym worktree) — bez nich zlecenia nie wolno uruchomić (0.2)**, polecenia bramki stopnia 1 z `DANACO_CONFIG_ROOT` na migawkę, wykaz plików źródłowych do przeniesienia (nazwy z 2.2), kryterium odbioru z tabeli E-etapu, polecenia bramki G0–G3, zakaz: zmian poza zakresem, dotykania `/danaco-nexus/danaco-config` i kont, `git push`, uznawania porażki testu `requires_config` za wadę kodu, przełączania gałęzi w katalogu głównym, tworzenia plików pomocniczych poza `$TMPDIR` agenta; wymóg: zachowania parametrów wejścia bez zmian (taksonomia B.4.6), użycia wyłącznie trzech form zmiennych w nowym kodzie, README w każdym nowym katalogu, wpisu do księgi testów dla każdego przeniesionego testu, Conventional Commits ze stopką `Refs:`.

## 7. Załącznik — miejsca przecięcia, których nie wolno pominąć

1. `core/` ↔ `.importlinter`: obecna lista `root_packages` (23 moduły) i cztery kontrakty zakazu importów nie przenoszą się 1:1; `files_state` rozstrzyga K1 (przypis A.3).
2. Testy czytają zasoby spoza repozytorium (hooki, guardy, `code-cli-variables.json`) — zawsze z `DANACO_CONFIG_ROOT`.
3. `test_readme_contract` (README ↔ `tools/list` ↔ zmienne) przechodzi do `tests-integration/` i musi obsłużyć 98 narzędzi oraz trzy formy zmiennych; generator regionów (`--write`) zostaje.
4. Hooki trybów pracy (`work-mode`, `agents.json`, `agent_spawn_cases.json`) i bramka „opis programu przed uruchomieniem” zależą od nazw narzędzi (`mcp__danaco-programs-mcp__…`); zmiana nazw bez równoczesnej zmiany hooków blokuje sesje (R3).
5. Usługi: `danaco-diagnostic` (`config_danaco_variables.py` i jego test), `danaco-agents-preview` (zapis `preview.json`) — zależne od zmiennych i formatu zdarzeń.

---

*Koniec dokumentu. Plan nie zmienia kodu ani konfiguracji; jedynym zapisanym plikiem tej sesji jest ten dokument.*
