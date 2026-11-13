# Plan operacyjny przebudowy pakietu narzędzi MCP „Danaco”

| | |
|---|---|
| **Przedmiot** | Wykonawczy plan budowy monorepo `danaco-mcp` i jednego serwera MCP `Danaco` (namespace `mcp__Danaco__<Narzędzie>`) |
| **Status** | Projekt do zatwierdzenia przez Danaco Official; dokument nie zmienia kodu ani konfiguracji |
| **Data** | 2026-11-06 |
| **Autor** | Danaco Agent [danaco-agent-5-0] · Danaco Code CLI |
| **Zlecający** | Sesja zlecająca `6fc95fa1-8cb7-4cfa-ad5b-443d23f90686` (konto `danaco-official`) |
| **Dokument nadrzędny** | `/danaco-nexus/danaco-projects/danaco-code-mcp/docs/naming-taxonomy.md` (rewizja `ec372ed`, 98 narzędzi, 11 programów) |
| **Zakres zapisu tej sesji** | Wyłącznie ten plik. Repozytoria odczytano bez zmian. |

## 0. Podstawa i stan rozpoznania

### 0.1 Źródła odczytane

| Źródło | Wynik odczytu |
|---|---|
| `/danaco-nexus/danaco-programs/agents/danaco-mcp` (`servers.tsv`, `README.md`, `.importlinter`, `tests/`, `deploy/`) | 10 serwerów (stdio), 84 narzędzia, 24 199 wierszy Pythona w płaskim układzie (41 modułów i plików serwerów), 76 plików `test_*.py` (23 134 wiersze testów), 1779 funkcji `test_*`; kryterium odbioru z README: `1930 passed, 17 skipped, 0 failed`. Rewizja źródłowa: `c6985fa7` (gałąź `feat/session-visibility` = `main` repozytorium `DanacoGroup/danaco-programs`). |
| `/danaco-nexus/danaco-projects` | **Repozytorium narzędzi już istnieje**: `/danaco-nexus/danaco-projects/danaco-mcp` (utworzone 2026-11-06 18:16 UTC): `main`, 2 rewizje (`1d54791` inicjalizacja, `ec372ed` dokument taksonomii), katalogi `core/` (sam README), `docs/`, puste `danaco-agent/` i `danaco-official/`; zdalne `origin` = `https://github.com/DanacoGroup/danaco-mcp.git` (prywatne, `main` istnieje, `isEmpty=false`). **Utworzenie repozytorium i remote nie jest do wykonania.** |
| GitHub, organizacja `DanacoGroup` (`gh repo list`, odczyt) | Repozytorium `danaco-mcp` obecne (prywatne, wypchnięte 18:16 UTC). Ochrona gałęzi `main` **niedostępna** w tym planie GitHub (HTTP 403: „Upgrade to GitHub Pro or make this repository public”). Rewizje bez podpisu (`%G?` = `N`) i bez stopki DCO. |
| `tools.json` konta `danaco-official` | W widoku tej sesji (podagent w tle) **niedostępny**: `/danaco-nexus/danaco-config/danaco-users-config` jest pustym katalogiem (ukryty widok, sekcja „Ustalenie środowiskowe: ograniczony widok podagentów”). Odczytano kopię z kontroli konfiguracji: `/danaco-nexus/danaco-cache/accounts/danaco-official/tmp/config-check-test-kgcbhsy4/danaco-config/danaco-users-config/danaco-official/tools.json` (data nieustalona). Zawiera 39 narzędzi wbudowanych i 68 pozycji `mcp` (21 programs, 5 agents, 42 maszyn wirtualnych); **nie zawiera** pozycji `danaco-files-mcp`, `danaco-shell-mcp`, `danaco-web-mcp` i `danaco-tasks-mcp`, więc jako kopia jest nieaktualna względem `servers.tsv`. Faktyczny `tools.json` istnieje w pełnym widoku (ustalenie sesji zlecającej); inwentarz należy zweryfikować tam przed wdrożeniem (ryzyko: nieaktualna kopia `tools.json`). |
| `/danaco-nexus/danaco-config` | Jedno repozytorium (`danaco-config`, origin `DanacoGroup/danaco-config`) z podkatalogami `danaco-code-cli-config`, `danaco-server-config`. **Repozytorium jest nienaruszone** (wg sesji o pełnym widoku: 2532 pliki śledzone, 0 skasowanych; `guard.py`, `code-cli-variables.json`, `tools.json` istnieją). Pustki i 1372 pozycje `git status` widoczne w tej sesji wynikają z ukrycia katalogu w widoku podagenta, a nie z uszkodzenia (sekcja „Ustalenie środowiskowe: ograniczony widok podagentów”). `danaco-mcp-programs-config` jest dowiązaniem symbolicznym do `agents/danaco-mcp`. |

### 0.2 Ustalenie środowiskowe: ograniczony widok podagentów (wiążące dla planu)

Zweryfikowane przez sesję zlecającą (pełny widok, sudo; wiadomość nr 2):

1. Podagenci w tle mają **ograniczony widok systemu plików**: katalogi `danaco-config`, `danaco-projects` i `danaco-cache` są w widoku projektu ukryte (`PROJECT_HIDDEN_ROOT_DIRECTORIES`). `/danaco-nexus/danaco-config` jawi się w nich jako niepełny, a testy zależne od konfiguracji padają fałszywie.
2. Wynik: **prace dotykające `/danaco-nexus/danaco-config`** (zmiana zmiennych, hooki, launcher, `tools.json` wszystkich kont, governance) wykonuje wyłącznie **sesja o pełnym widoku (sesja główna z sudo)**, nie podagent w tle.
3. Budowa w `/danaco-nexus/danaco-projects/danaco-mcp` przez podagentów jest możliwa pod warunkiem jawnego ustawienia `directory` oraz `write_scope` na ścieżkę zadania (jawny zakres omija ukrycie widoku).
4. Testy zależne od konfiguracji uruchamia się wyłącznie w pełnym widoku.

Skutki: (a) podział wykonawców na dwa kręgi (sekcja „Dwa kręgi wykonawców i zasady”); (b) bramka testów dwustopniowa (sekcja „Bramka testów (kolejność uruchamiania)”); (c) liczby z sekcji „Zakres zmiennych `DCC_` (stan wyjściowy)” dla `danaco-config` i `danaco-users-config` pochodzą z widoku ograniczonego i są **dolną granicą**; pełny pomiar wykonuje sesja główna w etapie przygotowania; (d) ryzyko ograniczonego widoku podagentów zredefiniowane.

### 0.3 Zakres zmiennych `DCC_` (stan wyjściowy)

Liczby z odczytu `rg` w widoku podagenta (wiersze zawierające `DCC_`; dla `danaco-config` i `danaco-users-config` — dolna granica, zob. sekcja „Ustalenie środowiskowe: ograniczony widok podagentów”):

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

Odwołania do `mcp__danaco-*` lub `danaco_(read|write|edit|glob|grep|shell|web_fetch|task_|agent_|programs_|vm_)`: `danaco-config` 47 plików / 226 wierszy (m.in. `rules/rename-map.tsv`, testy `work-mode` i `hooks`, `agent_spawn_cases.json`), `agents` 100 plików / 1563 wiersze, `danaco-services` 8 plików / 200 wierszy, `catalog` 2 pliki. Te miejsca są powierzchnią migracji nazw (ryzyko: zmiana nazw w hookach, regułach, testach i skillach).

---

## 1. Co pozostało do zbudowania

### 1.1 Stan: zrobione / pozostało

| Pozycja | Stan |
|---|---|
| Decyzje architektoniczne (monorepo, namespace, reguła nazw, 3 s dla Bash, trzy formy zmiennych) | zablokowane w zleceniu |
| Dokument taksonomii (98 narzędzi, mapa nazw, zmienne, ryzyka) | zapisany w repozytorium (`ec372ed`), **oczekuje zatwierdzenia** |
| Repozytorium `danaco-mcp` lokalnie i na GitHubie | **gotowe** (szkielet: README, `.gitignore`, `core/README.md`, `docs/`) |
| Cała reszta (rdzeń, programy, build, zmienne, wdrożenie) | **do zbudowania** (wykaz w sekcjach od „Szkielet i oprzyrządowanie repozytorium” do „Build, wdrożenie, domknięcie”) |

### 1.2 Szkielet i oprzyrządowanie repozytorium (nie zbudowane)

1. Układ katalogów wg taksonomii nazw, sekcja „Układ katalogów”: `core/`, `files/ shell/ web/ tasks/ session/ agents/ programs/ vm/ cron/ lsp/ git/`, `build/`, `tests-integration/`, `deploy/`, `docs/`, `servers.tsv`.
2. Konfiguracja narzędzi: `pyproject.toml`/`pytest.ini` (pytest 9, Python 3.13, `-p no:cacheprovider`), `.importlinter` (4 kontrakty z sekcji „Katalog `core/`” taksonomii nazw w miejsce obecnego), `lefthook.yml`, `.gitleaksignore`, `.github/workflows` (podzbiór bez zależności od nexus, sekcja „Governance (kontrole konfiguracji)”), skrypt bramki `scripts/gate`, szablon `PROGRAM.md`.
3. README w każdym katalogu zgodne ze standardem README (kontrola `danaco-directory-check`), dokumentacja w `docs/`: architektura, reguły nazw, katalog narzędzi, zmienne, eksploatacja, wdrożenie, rejestr decyzji, `ORIGIN.md` (rewizja źródłowa `c6985fa7`).
4. Import historii plików (sekcja „Gałęzie i worktree”, punkt o imporcie historii) albo jawna decyzja o jej pominięciu (decyzja o imporcie historii).

### 1.3 Rdzeń `core/` (nie zbudowany)

Przeniesienie bez zmiany zachowania: `mcp_core` (1676 wierszy), `mcp_guard`, `mcp_notify`, `mcp_resources`, `mcp_environment`, `cache`, `activity`, `results_output`, `session_summary`, `assignment`, (warunkowo `files_state`, wg przypisu do sekcji „Tabela programów deweloperskich” taksonomii nazw). Nowe elementy rdzenia: `registry` (rejestr programów, `ProgramInfo`, ładowanie manifestów), `naming` (sekcja „Gwarancja globalnej unikalności” taksonomii nazw), `variables` (rejestr zmiennych, trzy formy, rozstrzyganie pierwszeństwa), `preview` (kontrakt zdarzeń podglądu z sekcji „Kryterium nadzoru w oknie klienta i oznaczenia podglądu” taksonomii nazw: `emit_preview`, pliki strumienia). Testy rdzenia: 23 istniejące pliki (taksonomia nazw, sekcja „Katalog `core/`”) + `test_naming`, `test_env_forms`, `test_preview`.

### 1.4 Programy istniejące — migracja do monorepo (8 programów, 84 narzędzia)

| Program | Katalog | Narzędzia (po build) | Zmiana funkcjonalna poza nazwą |
|---|---|---|---|
| Files | `files/` | `Read`, `Write`, `Edit`, `NotebookEdit`, `Stat`, `SearchFile`, `SearchContent` (7) | zdarzenia podglądu `change` (diff z `Write`/`Edit`/`NotebookEdit`) i `search` (trafienia) |
| Shell | `shell/` | `Bash`, `Jobs` (2) | reguła 3 s (front), wymuszenie tła, `taskId` |
| Web | `web/` | `Fetch` (1) | zdarzenia `web` |
| Tasks | `tasks/` | `TaskCreate`, `TaskGet`, `TaskList`, `TaskUpdate` (4) | brak (wydzielenie `Report`/`Status`) |
| Session | `session/` | `Report`, `Status` (2) | źródło paneli planu i zadań, procesów, agentów oraz pulpitu sesji i raportu |
| Agents | `agents/` | `AgentStart`, `AgentResult`, `AgentSend`, `AgentStop`, `AgentList` (5) | brak |
| Programs | `programs/` | `SearchPrograms`, `ProgramsCatalog`, `ProgramsDescribe`, `ProgramsRun` + 16 kategorii (20) | tabela aliasów kategorii (`ProgramsOwn` dla `danaco`, `Programs3d`) |
| Vm | `vm/` | `VmCatalog` + 42 narzędzia pul (43) | 4 serwery → 1 program, wspólny klient |

### 1.5 Narzędzia i programy nowe

| Narzędzie / program | Program | Zakres | Warunek wstępny |
|---|---|---|---|
| `SearchWeb` | `web` | wyszukiwanie w sieci | decyzja o dostawcy SearchWeb (dostawca, dane wychodzące, koszty), ryzyko wysyłania danych poza infrastrukturę |
| `Monitor`, `PowerShell` | `shell` | obserwacja procesów/plików; PowerShell z modelem 3 s | decyzja o miejscu wykonania PowerShell (miejsce wykonania `pwsh`), ryzyko `pwsh` na hoście Linux |
| `CronCreate`, `CronList`, `CronDelete` | `cron` (nowy) | harmonogram, magazyn, planista | ryzyko „Cron uruchamia zadania poza sesją” |
| `Lsp`, `SearchCode` | `lsp` (nowy) | serwery języków, indeks symboli | wykaz języków i instalacja serwerów (ryzyko: brak serwerów języków dla Lsp) |
| `GitStatus`, `GitDiff`, `GitLog`, `GitShow` (faza odczytu); `GitCommit`, `GitBranch` (faza zapisu) | `git` (propozycja) | panel git i diff, polityka repozytoriów | decyzja o programie git i zakresie faz |

Razem 14 narzędzi nowych; **98 po przebudowie** (84 + 14), przy katalogu z 16 kategoriami.

### 1.6 Zastąpienie WSZYSTKICH narzędzi natywnych silnika

Podstawa: lista 39 narzędzi wbudowanych z kopii `tools.json` (sekcja „Źródła odczytane”). Klasyfikacja:

| Klasa | Narzędzia natywne | Docelowo |
|---|---|---|
| **Zastąpione zwykłym narzędziem MCP (23)** | Bash, PowerShell, Read, Edit, Write, Glob, Grep, NotebookEdit, LSP, ListAgents, Monitor, SendMessage, WebFetch, WebSearch, TaskCreate, TaskGet, TaskList, TaskUpdate, TaskOutput, TaskStop, CronCreate, CronList, CronDelete | `Bash`, `PowerShell`, `Read`, `Edit`, `Write`, `SearchFile`, `SearchContent`, `NotebookEdit`, `Lsp`, `AgentList`, `Monitor`, `AgentSend`, `Fetch`, `SearchWeb`, `TaskCreate/Get/List/Update`, `TaskOutput` → `Jobs` (`output`) i `AgentResult`, `TaskStop` → `Jobs` (`stop`) i `AgentStop`, `CronCreate/List/Delete` |
| **Droga przez silnik (11)** | Agent, Workflow, AskUserQuestion, EnterPlanMode, ExitPlanMode, Skill, SubagentHandback, ToolSearch, ListMcpResourcesTool, ReadMcpResourceTool, WaitForMcpServers | nie są zwykłym MCP; wyłączenie natywnego prymitywu konfiguracją/hookiem silnika lub pozostawienie po stronie silnika (taksonomia nazw, sekcja „Prymitywy silnika — do rozstrzygnięcia / droga przez silnik”); `Agent`/`Workflow` kierowane do `AgentStart` (typ `orkiestrator`), `Skill` — prompty MCP serwera `Danaco`, `AskUserQuestion` — elicitation MCP po weryfikacji klienta |
| **Do decyzji (5)** | EnterWorktree, ExitWorktree, ScheduleWakeup, SendUserFile, ReportFindings | propozycje: `ScheduleWakeup` → `CronCreate` w trybie jednorazowym; `ReportFindings` → `Report` (operacja `add`); worktree dla sesji głównej i `SendUserFile` wymagają nowej rodziny nazw lub drogi przez silnik (rodzina spoza słownika z sekcji „Zasada rodzin pojęciowych” taksonomii nazw — decyzja Danaco Official) |

Warunek „więcej narzędzi, nie mniej”: 98 narzędzi `Danaco` wobec 39 natywnych; wyłączenie natywnych klas A wykonuje się w `tools.json` kont (pole `builtin`) dopiero w etapie wdrożenia etapowego, po przejściu testów uprawnień.

### 1.7 Zmienne środowiskowe (zero `DCC_`)

Do zbudowania: rejestr `variables.json` z polami `group`, `subgroup`, `name`, `singleton` (źródło prawdy, generuje trzy formy: `DANACO_CODE_CLI_*`, `DANACO_*`, alias dla singletonów), moduł rozstrzygania pierwszeństwa w `core/variables`, codemod dla repozytoriów (sekcja „Metoda codemodu zmiennych”), `test_env_forms`, skan CI odrzucający `DCC_`, mapowanie 13 znaczników `[DCC_*_AGENT]` na `[DANACO_*_AGENT]` w hookach, skillach i parserach. Zmiany semantyczne z sekcji „Zmienne, których semantyka zmienia się wraz z przebudową” taksonomii nazw: wycofanie `TOOLS_SHELL_FOREGROUND`, zmiana nazwy `…GREP_BACKEND`, `…READ_TOOL`, ujednolicenie `BACKGROUND_AGENTS_*` → `BACKGROUND_AGENT_*`. Zmienne `CLAUDE_CODE_*` (narzucone przez silnik) są poza konwencją.

### 1.8 Podgląd w oknie klienta (kryterium wynikowe)

| Element | Strona serwera MCP (w zakresie planu) | Strona klienta (poza repozytoriami odczytanymi) |
|---|---|---|
| Verbose, czyste wyniki | pole `verbosity`, dwa kanały (wynik minimalny / zdarzenie podglądu) | wyświetlanie `notifications/progress` i dziennika |
| Live grep | zdarzenie `search` z `hits` z `SearchContent`/`SearchFile`/`SearchCode` | panel wyszukiwania |
| Git z diffem każdej zmiany | zdarzenie `change` z `diff_ref` z `Write`/`Edit`/`NotebookEdit`; narzędzia `Git*` | panel git i diff |
| Plan i zadania z procesami, skreślanie | `Task*` (`completed` → skreślenie), `Status`, `taskId` w `Bash`/`Jobs`/`Monitor`/`AgentStart` | panele planu i zadań oraz procesów |

Aplikacja desktop (winx64) wymaga odrębnej pracy; jej właściciel nie jest wskazany w odczytanych źródłach (zależność zewnętrzna: prace po stronie aplikacji desktop; ryzyko: brak prac po stronie aplikacji desktop). Do czasu jej wdrożenia serwer dostarcza dane (pliki strumienia, `session.json`, `tasks.md`, `activity.md`), a odbiór po stronie serwera weryfikuje symulowany konsument w testach integracyjnych.

### 1.9 Build, wdrożenie, domknięcie

1. `build/danaco_mcp.py` (agregacja, leniwy import programów, izolacja wyjątków per narzędzie), `build/naming_check.py`, opcjonalnie `build/pack/` (zipapp + SHA-256 + podpis).
2. `servers.tsv` z jednym wierszem `Danaco`; przepisanie `deploy/danaco-mcp-deploy` (kontrola jednej rejestracji, usunięcie dawnych dziesięciu) i `deploy/test_deploy.sh`.
3. Zmiany w repozytorium konfiguracji (render `launch.json`, `tools.json` kont, `rename-map.tsv`, reguły hooków, testy) — w osobnej gałęzi `danaco-config`.
4. Wdrożenie etapowe: konto próbne → konto kanarkowe → `danaco-official`/`danaco-agent`; wycofanie dawnego katalogu po decyzji Danaco Official (kosz).

---

## 2. Podział na podagentów

### 2.1 Dwa kręgi wykonawców (wynik ustalenia środowiskowego: ograniczony widok podagentów) i zasady

**Krąg sesji głównej — sesja główna o pełnym widoku (z sudo; pełni rolę koordynatora).** Wykonuje wszystko, co dotyka `/danaco-nexus/danaco-config` (zmiana zmiennych, hooki, launcher/render `launch.json`, `tools.json` wszystkich kont, `rename-map.tsv`, skille w `plugin/`, governance: `danaco-config-check`, `identifiers-check`, `drift-check`), a także: pomiar bazowy, generowanie wejść zależnych od konfiguracji, **wszystkie testy zależne od konfiguracji**, scalanie, wypychanie na GitHub, wydania i wdrożenie. Podagenci w tle **nie dotykają** `danaco-config` i nie uruchamiają testów zależnych od niego.

**Krąg podagentów w tle — podagenci w tle (17), wyłącznie budowa w `/danaco-nexus/danaco-projects/danaco-mcp`.** Ukrycie `danaco-projects` w widoku podagenta jest omijane **jawnymi parametrami `AgentStart`**: `directory` = katalog worktree agenta (`/danaco-nexus/danaco-projects/danaco-mcp/.worktrees/<id>`), `write_scope` = ścieżka zakresu tego agenta w jego worktree (pełna ścieżka bezwzględna; tabela w sekcji „Wykaz wykonawców”). Bez obu parametrów agent nie widzi plików i zlecenia nie wolno uruchamiać.

Zasady wspólne:

1. **Jeden agent = jeden katalog zapisu** (`write_scope`, własny worktree). Zakresy są rozłączne; pliki korzenia należą wyłącznie do sesji głównej.
2. Agent w tle nie uruchamia kolejnych agentów (głębokość 1, README: „Limity agentów”). Wszystkich uruchamia sesja główna; limit na sesję wynika z `agents.json` (`limit_jednoczesnych`) — plan zakłada **szczyt do 8 równoległych**, nadwyżka czeka w kolejce. Worktree zakłada sesja główna przed zleceniem (nie parametr `worktree` agenta), aby ścieżka była znana i jawna.
3. Agenci **nie wypychają** do GitHub i nie scalają do `main`: commitują lokalnie na swojej gałęzi; scala i wypycha wyłącznie sesja główna (sekcja „Integracja i podłączenie remote GitHub”).
4. **Wejścia agentów leżą w ich widoku.** W etapie przygotowania sesja główna importuje źródła (kod i testy z `c6985fa7`) do repozytorium (sekcja „Gałęzie i worktree”, punkt o imporcie historii) i dostarcza w repozytorium wejścia zależne od konfiguracji: (a) migawkę stałą plików konfiguracji potrzebnych testom (`tests-fixtures/config-snapshot/`, zob. sekcja „Bramka testów (kolejność uruchamiania)”) oraz (b) wyciąg źródeł rejestru zmiennych (`docs/contracts/sources/`: `code-cli-variables.json`, indeks zmiennych, lista znaczników). Agent nie czyta niczego spoza swojego widoku.
5. Agent nie zmienia plików poza zakresem; potrzebę zmiany cudzego pliku zgłasza sesji głównej jako „żądanie zmiany kontraktu” (plik `docs/contracts/tasks/<id>.md` zapisuje sesja główna).
6. Każdy agent kończy raportem: wykonane, wynik bramki stopnia lokalnego (sekcja „Bramka testów (kolejność uruchamiania)”: `lint-imports`, `pytest` zakresu na migawce), odchylenia. Raport zapisuje w swoim katalogu (`<program>/docs/` lub `PROGRAM.md`), nie w katalogu sesji. **Zielony wynik stopnia lokalnego nie kończy zadania** — odbiera je sesja główna bramką stopnia pełnego w pełnym widoku.

### 2.2 Wykaz wykonawców (17 podagentów + sesja główna z trzema zadaniami konfiguracyjnymi)

Ścieżki względem korzenia `/danaco-nexus/danaco-projects/danaco-mcp` (w zleceniu `write_scope` podaje się pełną ścieżką do worktree agenta). Wiersze trzech prac konfiguracyjnych (hooki i reguły, skille i pluginy, usługi i konta) wykonuje sesja główna w pełnym widoku, nie podagent.

| Wykonawca | Zakres | Katalog zapisu (`write_scope`) | Wejście | Zależy od | Etap |
|---|---|---|---|---|---|
| **koordynator (sesja główna)** | Sesja główna (pełny widok, sudo): koordynator i właściciel repozytorium: korzeń, narzędzia, migawka konfiguracji i źródła rejestru zmiennych, scalanie, wypychanie, PR, wydania, wdrożenie, testy zależne od konfiguracji | `/` (pliki korzenia: `README.md`, `pyproject.toml`, `.importlinter`, `lefthook.yml`, `.github/`, `scripts/`, `CHANGELOG.md`, `servers.tsv`, `tests-fixtures/`, `docs/contracts/`) oraz repozytoria zewnętrzne (trzy wiersze prac konfiguracyjnych) | niniejszy plan | zatwierdzenie | od przygotowania do domknięcia |
| **agent rdzenia (protokół i zasoby)** | Rdzeń: protokół, powiadomienia, zasoby, cache, dziennik, podgląd, rejestr, nazwy | `core/danaco_core/{protocol,notify,resources,cache,activity,preview,registry,naming}/`, `core/tests/{...}` odpowiadające | `mcp_core`, `mcp_notify`, `mcp_resources`, `cache`, `activity` | przygotowanie | rdzeń |
| **agent rdzenia (guard i środowisko)** | Rdzeń: guard, środowisko, zmienne, wyniki, pulpit sesji, przydział | `core/danaco_core/{guard,environment,variables,results,session,assignment}/`, testy odpowiadające | `mcp_guard`, `mcp_environment`, `results_output`, `session_summary`, `assignment` | przygotowanie | rdzeń |
| **agent programu Files** | Files (7 narzędzi) | `files/` | `files_*`, `danaco-files-mcp.py`, 11 testów `test_files_*` + `test_grep_protection_layers` | agenci rdzenia (API v0) | migracja programów |
| **agent programu Shell (Bash i Jobs)** | Shell: `Bash` (3 s), `Jobs` | `shell/danaco_shell/{bash,jobs}/`, `shell/PROGRAM.md`, `shell/danaco_shell/__init__.py`, `shell/tests/{bash,jobs}/` | `shell_jobs`, `danaco-shell-mcp.py`, 6 testów shell | agenci rdzenia | migracja programów |
| **agent programu Shell (Monitor i PowerShell)** | Shell nowe: `Monitor`, `PowerShell` | `shell/danaco_shell/{monitor,powershell}/`, `shell/tests/{monitor,powershell}/` | specyfikacja z sekcji „Program Danaco Shell” taksonomii nazw; decyzja o miejscu wykonania PowerShell | agenci rdzenia; kontrakt wykrywania podpakietów z agenta programu Shell (Bash i Jobs) | programy i narzędzia nowe |
| **agent programu Web** | Web: `Fetch` + `SearchWeb` | `web/` | `web_http`, `web_render`, `danaco-web-mcp.py`, 5 plików testów; decyzja o dostawcy SearchWeb | agenci rdzenia; `SearchWeb` po decyzji o dostawcy | migracja programów / programy i narzędzia nowe |
| **agent programów Tasks i Session** | Tasks i Session | `tasks/`, `session/` | `tasks_store`, `tasks_views`, `report_tool`, `status_tool`, `danaco-tasks-mcp.py`, ~11 testów | agenci rdzenia | migracja programów |
| **agent programu Agents** | Agents | `agents/` | `background_agents` (1889 wierszy), `agent_registry`, `agent_display`, `agent_watch`, `danaco-agents*.py`, ~9 testów | agenci rdzenia | migracja programów |
| **agent programu Programs** | Programs | `programs/` | `programs_run`, `programs_prompts`, `danaco-programs-mcp.py`, `danaco-programs.py`, 6 testów | agenci rdzenia | migracja programów |
| **agent programu Vm** | Vm | `vm/` | `danaco-vm-mcp.py` + 4 pliki opakowujące, `test_vm_server`, `test_programs_vm_catalog_links` | agenci rdzenia | migracja programów |
| **agent programu Cron** | Cron (nowy) | `cron/` | taksonomia nazw, sekcja „Programy nowe: Cron, Lsp”; ryzyko: Cron uruchamia zadania poza sesją | agenci rdzenia | programy i narzędzia nowe |
| **agent programu Lsp** | Lsp (nowy) | `lsp/` | taksonomia nazw, sekcja „Programy nowe: Cron, Lsp”; ryzyko: brak serwerów języków dla Lsp | agenci rdzenia | programy i narzędzia nowe |
| **agent programu Git** | Git (propozycja) | `git/` | taksonomia nazw, sekcja „Program propozycji: Git”; ryzyko: zapis Git łamie politykę gałęzi | agenci rdzenia; decyzja o programie git i zakresie faz | programy i narzędzia nowe |
| **agent budowy i integracji** | Build i testy integracyjne | `build/`, `tests-integration/`, `deploy/` | manifesty wszystkich programów | zamknięcie etapu migracji programów (wszyscy agenci programów istniejących) i etapu programów i narzędzi nowych dla nowych | build i integracja |
| **agent codemodu zmiennych** | Codemod zmiennych w monorepo | wszystkie katalogi **po zamrożeniu pozostałych agentów** (okno wyłączne, sekcja „Okno wyłączne dla zmiennych”) | rejestr `variables.json` (agent rdzenia (guard i środowisko)) | zamknięcie etapu build i integracja | zmienne |
| **prace konfiguracyjne: hooki, reguły, launcher i `tools.json`** (sesja główna) | Repozytorium `danaco-config`: hooki, reguły, launcher/render `launch.json`, `rename-map.tsv`, testy server-config, szablony i pliki `tools.json` wszystkich kont | czyste worktree `danaco-config` założone przez sesję główną: `danaco-server-config/{hooks,rules,tests}/`, `danaco-code-cli-config/templates/` i pliki kont | sekcje „Zakres zmiennych `DCC_` (stan wyjściowy)”, „Zakres zmiany nazw narzędzi” i „Zastąpienie WSZYSTKICH narzędzi natywnych silnika” | rejestr (agent rdzenia (guard i środowisko)) i mapa nazw (zatwierdzona) | repozytoria zewnętrzne |
| **prace konfiguracyjne: skille i pluginy** (sesja główna) | Skille/pluginy: znaczniki `[DCC_*_AGENT]`, nazwy narzędzi w skillach | to samo worktree: `danaco-code-cli-config/plugin/` (≥ 236 plików), `skills-src/` | sekcja „Zakres zmiennych `DCC_` (stan wyjściowy)” | rejestr (agent rdzenia (guard i środowisko)) | repozytoria zewnętrzne |
| **prace konfiguracyjne: usługi i konta** (sesja główna) | Usługi i konta: `danaco-services` (≥ 8 plików), `environment.json` kont, wykaz zmiennych; zakres `danaco-services` bez zależności od konfiguracji można zlecić podagentowi z jawnym `directory`/`write_scope` | worktree `danaco-services` | sekcje „Źródła odczytane” i „Zakres zmiennych `DCC_` (stan wyjściowy)” | rejestr (agent rdzenia (guard i środowisko)), build i integracja | repozytoria zewnętrzne |
| **niezależny weryfikator** | Niezależny weryfikator (przegląd kodu i wyniki stopnia lokalnego; bez testów zależnych od konfiguracji — te robi sesja główna; zapisuje wyłącznie raporty) | `docs/acceptance/` | kryteria etapów | po każdym etapie | od rdzenia do domknięcia |
| **agent dokumentacji** | Dokumentacja projektu (architektura, eksploatacja, katalog narzędzi, indeks kart programów) | `docs/` poza `docs/contracts/`, `docs/acceptance/` | wyniki agentów | build i integracja | od build i integracji do domknięcia |

Liczność: rdzeń 2, programy 11, build 1, zmienne w monorepo 1 (agent codemodu zmiennych), weryfikacja 1, dokumentacja 1 = **17 podagentów w tle**; sesja główna wykonuje dodatkowo trzy prace konfiguracyjne (prace w `danaco-config`/kontach) i jest jedynym wykonawcą testów zależnych od konfiguracji. Wariant oszczędny (10 podagentów): scalić dwóch agentów rdzenia w jednego, agenta programu Shell (Monitor i PowerShell) z agentem programu Shell (Bash i Jobs), agentów programów Cron, Lsp i Git w jednego, agenta dokumentacji z sesją główną. Obciążenie sesji głównej w etapie repozytoriów zewnętrznych (mechaniczny codemod + ręczna weryfikacja hooków) jest ścieżką krytyczną etapów od repozytoriów zewnętrznych do wdrożenia etapowego; nie przydzielać sesji głównej w tym czasie scalania wielu gałęzi agentów.
Uwaga o agencie codemodu zmiennych: codemod w monorepo (etap zmiennych) zapisuje wyłącznie w `danaco-projects`, więc może go wykonać podagent z jawnym zakresem; rejestr zmiennych, z którego korzysta, przygotowuje sesja główna (sekcja „Dwa kręgi wykonawców i zasady”, punkt o wejściach agentów).

### 2.3 Kolejność i zależności

```
Przygotowanie (koordynator, decyzje z wykazu decyzji taksonomii, od podziału programu Vm do okresu zgodności nazw)
 └─ Rdzeń (agenci rdzenia)  ── zamrożenie API rdzenia „core v0” ──┐
     ├─ Migracja programów: agenci programów Files, Shell (Bash i Jobs), Web, Tasks i Session, Agents, Programs, Vm (równolegle)        │
     ├─ Programy i narzędzia nowe: agenci programów Shell (Monitor i PowerShell), Cron, Lsp, Git (+ SearchWeb w agencie programu Web)         │
     └─ Repozytoria zewnętrzne, przygotowanie: trzy prace konfiguracyjne (gałęzie niescalane)
 Build i integracja (agent budowy i integracji) ── po migracji programów i programach nowych ── zamyka kontrakt tools/list
 Zmienne w monorepo (agent codemodu zmiennych, okno wyłączne) ── po etapie build i integracja
 Domknięcie repozytoriów zewnętrznych (trzy prace konfiguracyjne, rebase na rejestr po etapie zmiennych)
 Nadzór w kliencie (testy konsumenta, poprawki agentów: rdzenia (protokół i zasoby), Files, Shell (Bash i Jobs), Tasks i Session, każdy w swoim zakresie)
 Wdrożenie etapowe (koordynator + prace konfiguracyjne: hooki, reguły, launcher i `tools.json` oraz usługi i konta + agent budowy i integracji)
 Domknięcie (agent dokumentacji, koordynator)
```

Kolejność zgodna ze zleceniem: **rdzeń → programy → build → zmienne → wdrożenie**. Wyjątki uzasadnione: (a) sesja główna przygotowuje gałęzie repozytoriów zewnętrznych (trzy prace konfiguracyjne) równolegle do pracy podagentów, ponieważ ich zakresy nie przecinają się z monorepo (te prace wykonuje wyłącznie sesja o pełnym widoku); (b) nowe programy (Shell: Monitor i PowerShell, Cron, Lsp, Git) powstają od początku bez `DCC_`, więc nie wymagają codemodu.

### 2.4 Okno wyłączne dla zmiennych (etap zmiennych)

Codemod zmiennych dotyka plików wszystkich programów. Aby uniknąć konfliktów, w etapie zmiennych obowiązuje **zamrożenie**: wszyscy agenci programów, agenci rdzenia i agent budowy i integracji są zakończeni i scaleni do `main`; agent codemodu zmiennych pracuje sam w jednym worktree na jednej gałęzi `chore/variables-three-forms`, wykonuje skrypt z rejestru, następnie koordynator scala. Do czasu etapu zmiennych kod migrowanych programów odczytuje zmienne przez `core/variables`, które akceptuje trzy formy **oraz (tylko wewnątrz monorepo) formę historyczną `DCC_*`**; po etapie zmiennych ścieżka historyczna jest usuwana, a skan `DCC_` jest bramką blokującą (zgodnie z ustaleniem zlecenia o braku okresu zgodności zmiennych: bez okresu zgodności w wydaniu).

---

## 3. Sposób przeprowadzenia budowy

### 3.1 Gałęzie i worktree

1. Model: trunk-based (`main` jedyna długowieczna); gałęzie krótkie `feat/<id>-<opis>`, `chore/...`, `fix/...`; GitFlow tylko na wyraźną zgodę (polityka repozytoriów, model gałęzi).
2. Każdy agent pracuje w **własnym worktree** (`git worktree add`), nigdy w katalogu głównym i nigdy w drzewie innej sesji: `/danaco-nexus/danaco-projects/danaco-mcp/.worktrees/<id>` (wpis `.worktrees/` dodaje do `.gitignore` koordynator). Przełączanie gałęzi w katalogu głównym jest zabronione, gdy pracują inne sesje.
3. Repozytoria zewnętrzne (`danaco-config`, `danaco-services`): prace wykonuje **sesja główna w pełnym widoku** (nie podagenci, zob. sekcje „Ustalenie środowiskowe: ograniczony widok podagentów” i „Dwa kręgi wykonawców i zasady”), w osobnych worktree założonych z `origin` na gałęziach `chore/...`, nie w katalogu roboczym wspólnym z innymi sesjami. `DANACO_CONFIG_ROOT` dla testów wskazuje checkout o znanej rewizji. Zakaz `git add -A`/`git commit -a` w drzewie `danaco-config`: bieżące drzewo może zawierać zmiany innych sesji (7 zmodyfikowanych plików widocznych w `git status`), a w widoku podagenta wygląda na niepełne.
4. Tożsamość i atrybucja: `GIT_AUTHOR_*`/`GIT_COMMITTER_*` lub `git -c`; `git config --global` jest zamknięte. Wiadomości: Conventional Commits 1.0.0 (`<typ>(<zakres>): <opis>`), stopka `Refs:` oraz `Co-Authored-By: Danaco Agent in Danaco Code CLI [danaco-agent-5-0] <support@danaco-group.pl>`; `Signed-off-by` (DCO 1.1). Podpisy commitów: wymagane polityką, a obecne rewizje ich nie mają — decyzja o ochronie gałęzi main i podpisach rewizji (sekcja „Decyzje wymagane od Danaco Official”).
5. Import historii (decyzja o imporcie historii, rekomendacja: wykonać, jak w poprzedniej migracji „with history”): `git filter-repo --subdirectory-filter agents/danaco-mcp` na klonie roboczym `danaco-programs` w `$TMPDIR`, przeniesienie plików do docelowych katalogów **jednym commitem `git mv` na gałęzi importu**, scalenie do `main` z `--allow-unrelated-histories`. Dzięki temu `git log --follow` działa po przeniesieniu. Stan źródłowy zapisuje `docs/ORIGIN.md` (rewizja `c6985fa7`). Alternatywa: bez importu, z odsyłaczem do `git log` w `danaco-programs`.

### 3.2 Bramka testów (kolejność uruchamiania)

Środowisko: `export PYTHONDONTWRITEBYTECODE=1 DANACO_CONFIG_ROOT=<korzeń konfiguracji>`; Python 3.13, pytest 9, `-p no:cacheprovider`. Testy czytają hooki, guardy i wykaz zmiennych z repozytorium konfiguracji (README katalogu: `DANACO_CONFIG_ROOT`, domyślnie `/danaco-nexus/danaco-config`).

**Bramka dwustopniowa (skutek ustalenia środowiskowego: ograniczony widok podagentów).** W widoku podagenta `danaco-config` jest ukryty, więc testy zależne od konfiguracji padają fałszywie. Dlatego:

| Stopień | Kto i gdzie | Konfiguracja | Znaczenie wyniku |
|---|---|---|---|
| **Stopień lokalny** | podagent w swoim worktree (jawne `directory` i `write_scope`) | `DANACO_CONFIG_ROOT=<worktree>/tests-fixtures/config-snapshot` — stała migawka plików potrzebnych testom (guardy, `code-cli-variables.json`, reguły hooków), zapisana w repozytorium przez sesję główną z konkretnej rewizji `danaco-config` (zapisana w `tests-fixtures/config-snapshot/REVISION`) | wskazówka dla agenta; **nie odbiera zadania**. Testy oznaczone `requires_config`, których migawka nie obsługuje, są uruchamiane w stopniu pełnym (znacznik, nie pominięcie — nie zwiększa licznika pominiętych) |
| **Stopień pełny** | sesja główna w pełnym widoku, na wyniku scalenia | `DANACO_CONFIG_ROOT=/danaco-nexus/danaco-config` (albo checkout znanej rewizji) | **jedyny wiążący wynik**: komplet testów (w tym zależnych od konfiguracji), governance (sekcja „Governance (kontrole konfiguracji)”), wszystkie bramki (od kontraktów importów do jakości i bezpieczeństwa) |

Migawkę odświeża sesja główna po każdej zmianie źródeł w `danaco-config`; test `core/tests/test_snapshot_fresh` (uruchamiany w stopniu pełnym) porównuje migawkę z konfiguracją i zgłasza rozjazd (ryzyko: rozjazd migawki konfiguracji). Migawka zawiera wyłącznie pliki bez sekretów; zakres zatwierdza Danaco Official (decyzja o zakresie migawki plików konfiguracji).

| Poziom | Polecenie / kontrola | Kryterium |
|---|---|---|
| Kontrakty importów | `lint-imports` z nowym `.importlinter` | 4 kontrakty zielone: `core` nie importuje programów; programy nie importują się wzajemnie; programy importują tylko `core`; `build` importuje wszystko |
| Testy programu | `pytest -q -p no:cacheprovider <program>/tests core/tests` | zero porażek; pokrycie ≥ 80% (≥ 90% dla komponentów krytycznych: guard, środowisko, uprawnienia, granica IPC), regresja pokrycia ≤ 2 p.p.; mutacje (`mutmut`) ≥ 70% dla komponentów krytycznych |
| Księga testów | skrypt `scripts/test-ledger`: mapuje identyfikatory testów z `c6985fa7` na nowe lokalizacje | **żaden test nie ginie bez wpisu**; suma po migracji ≥ `1930 passed` + nowe; liczba pominiętych nie rośnie ponad 17 |
| Nazwy | `build/naming_check.py` i `core/tests/test_naming` | 98 nazw, brak kolizji, wyrażenie `^[A-Z][A-Za-z0-9]*$`, ≤ 51 znaków, zamknięty słownik rodzin |
| Kontrakt serwera | `tests-integration` (`tools/list` poziomów basic/standard/full, snapshot, bajtowa tożsamość schematów z dokładnością do nazw, README ↔ kod) | zgodność z snapshotem `tools_list_snapshot` przepisanym na serwer zagregowany |
| Zmienne | `test_env_forms`, skan `DCC_` (po etapie zmiennych) | zero trafień w kodzie, testach, dokumentach, konfiguracji i hookach; aliasy tylko dla singletonów |
| Governance | zob. sekcja „Governance (kontrole konfiguracji)” | zielone |
| Jakość i bezpieczeństwo | `danaco-quality-check`, `gitleaks`, analiza zależności, SAST | zero `error`/high/critical; złożoność cyklomatyczna funkcji ≤ 15; duplikacja ≤ 5% |

Zasada: podagent zgłasza gotowość po zielonych bramkach kontraktów importów, testów programu, księgi testów i nazw na stopniu lokalnym dla swojego zakresu; zadanie jest odebrane dopiero po zielonym stopniu pełnym, który sesja główna uruchamia w pełnym widoku przed każdym scaleniem — wszystkie bramki (od kontraktów importów do jakości i bezpieczeństwa) na wyniku scalenia (nie na gałęzi agenta).

### 3.3 Governance (kontrole konfiguracji)

Wszystkie kontrole poniżej wykonuje **sesja główna w pełnym widoku** (wymagają `danaco-config`); podagenci ich nie uruchamiają.

| Kontrola | Wywołanie (potwierdzić na karcie programu przed pierwszym użyciem) | Kiedy |
|---|---|---|
| `danaco-config-check` | `danaco-config-check run --mode fast` (po zmianach w repozytorium konfiguracji także `--mode full`; `regen … --check`) | po każdej zmianie w `danaco-config` (trzy prace konfiguracyjne), przed scaleniem i przed wdrożeniem |
| `identifiers-check` | `danaco-config/danaco-server-config/tests/identifiers-check.py` — reguły `polish-member`, `polish-word`, `interface-name-polish` (identyfikatory i nazwy interfejsów bez członów polskich) | na całym monorepo przed scaleniem; dotyczy nazw plików, modułów, podpoleceń, kluczy JSON. Sposób wskazania zakresu ustala koordynator w etapie przygotowania (zakres nie został potwierdzony w odczycie). |
| `drift-check` | `danaco-config-drift-check`; testy: `cd danaco-server-config && python3 -I -m pytest tests/drift-check -q` | przed i po wdrożeniu etapowym oraz po zmianach lokalizacji konfiguracji |
| Standard README | `/usr/local/sbin/danaco-directory-check --scope <katalog>` | każdy katalog repozytorium ma README z wykazem; wynik: `spoza wykazu 0`, `wpisy bez pliku 0`, `opisy niepełne 0` |
| Pozostałe dostępne programy | `danaco-quality-check`, `danaco-release-check`, `danaco-write-check`, `lefthook`, `gitleaks`, `lint-imports`, `mutmut`, `coverage`, `git-filter-repo` | wg tabeli bramek (sekcja „Bramka testów (kolejność uruchamiania)”) i etapu domknięcia |

Ograniczenie: GitHub Actions na hostowanych runnerach nie zobaczy `/danaco-nexus`; w `.github/workflows` działa wyłącznie podzbiór niezależny od nexusa (bramki kontraktów importów i nazw, testy jednostkowe z kopią fixture konfiguracji, skan `DCC_`, gitleaks). **Bramką rozstrzygającą jest lokalny przebieg wszystkich bramek na danaco-nexus**; jej wynik koordynator zapisuje w opisie PR.

### 3.4 Integracja i podłączenie remote GitHub

1. Remote `origin` już wskazuje `https://github.com/DanacoGroup/danaco-mcp.git`; dla zgodności z resztą (`git@github.com:DanacoGroup/…`) koordynator może ustawić SSH po sprawdzeniu klucza wdrożeniowego (decyzja o układzie katalogu projektu, bez wpływu na plan). Push HTTPS: `git -c credential.helper='!gh auth git-credential' push`, `GIT_TERMINAL_PROMPT=0`.
2. Przepływ: agent → commit w swoim worktree → koordynator pobiera gałąź z lokalnego worktree (`git fetch <ścieżka> <gałąź>`), uruchamia bramkę, wypycha gałąź na GitHub, otwiera PR (`gh pr create`, opis kończy się: „Generated in Danaco Code CLI by Danaco Agent [danaco-agent-5-0]”), scala **squash** po zielonej bramce i przeglądzie.
3. Przegląd: polityka wymaga 2 recenzentów (3 dla komponentów krytycznych: guard/uprawnienia, środowisko, granica IPC) i zakazuje samodzielnego scalania. **GitHub w tym planie nie wymusza ochrony gałęzi (HTTP 403).** Kompensata: (a) `lefthook` pre-push odrzuca push do `main` poza skryptem koordynatora, (b) koordynator nie scala własnych zmian bez wpisu przeglądu niezależnego weryfikatora (`docs/acceptance/`), (c) decyzja o ochronie gałęzi main i podpisach rewizji: przejście na plan z ochroną gałęzi albo formalna akceptacja kompensaty.
4. Wydania: SemVer 2.0.0; pierwsze wydanie `1.0.0` po etapie wdrożenia etapowego; tag podpisany, artefakt z SHA-256 i podpisem klucza wydawniczego; `CHANGELOG.md` generuje `danaco-changelog` (nie edytować ręcznie).

### 3.5 Metoda codemodu zmiennych

1. Rejestr `variables.json` (agent rdzenia (guard i środowisko)) tworzony z: kodu (`os.environ`, `setting()`), README (155 zmiennych), `danaco-variables-index.json` (134 wpisy), kopii kont (131 w `code-cli-variables.md`). Test uzgadnia zbiory (każda zmienna kodu jest w rejestrze i odwrotnie).
2. Skrypt `scripts/variables-codemod` (koordynator zatwierdza, agent codemodu zmiennych uruchamia) zamienia `DCC_<X>` na formę pełną/długą wg rejestru, znaczniki `[DCC_*_AGENT]` na `[DANACO_*_AGENT]` (alias), w trybie `--check` wypisuje listę bez zapisu. Operacja jest powtarzalna i odwracalna (jedna rewizja).
3. Repozytoria zewnętrzne dostają ten sam skrypt z tym samym rejestrem (trzy prace konfiguracyjne); jedno wydanie łączne (ryzyko: brak okresu zgodności zmiennych).
4. Weryfikacja: skan `DCC_` = 0 w czterech repozytoriach; testy hooków (`test_hooks`, `test_account_variables*`) zielone; ręczna kontrola dwóch znaczników w żywej sesji próbnej.

### 3.6 Wdrożenie (etap wdrożenia etapowego)

1. Artefakt: wydanie budowane do katalogu wydań **poza drzewem roboczym** (proponowana ścieżka do zatwierdzenia: `/danaco-nexus/danaco-programs/agents/danaco-mcp-runtime/releases/<semver>` z dowiązaniem `current`), nie uruchamianie serwera z drzewa deweloperskiego. Rollback = przełączenie `current` i/lub przywrócenie dziesięciu wierszy `servers.tsv`.
2. Kolejność: (1) `deploy/danaco-mcp-deploy --check --account-config <konto próbne>`; (2) konto próbne z `launch.json` zawierającym jedynie serwer `Danaco`; (3) konto kanarkowe (`danaco-agent`) przez 24 h; (4) `danaco-official`. `launch.json` powstaje przez render profilu w repozytorium konfiguracji (nie zapisywać ręcznie).
3. Przełączenie dotyczy nowych sesji; sesje trwające zachowują stare serwery do zakończenia (komunikat dla Danaco Official o oknie przejściowym).
4. Po wdrożeniu: `drift-check`, `danaco-config-check run --mode deploy` (jeżeli tryb dostępny na hoście), próba funkcjonalna: po jednym narzędziu z każdej rodziny, bramka „opis programu przed uruchomieniem” (hook) na nowych nazwach.

### 3.7 Decyzje wymagane od Danaco Official (blokujące wg etapów)

| Nazwa decyzji | Decyzja | Rekomendacja | Blokuje |
|---|---|---|---|
| Decyzje z taksonomii (podział programu Vm, wydzielenie programu session, program git i zakres faz, człon nazwy kategorii danaco, okres zgodności nazw) | wg taksonomii nazw, sekcja „Decyzje do podjęcia i ryzyka” | jak w taksonomii | przygotowanie |
| Dostawca SearchWeb | dostawca, zakres danych i koszty `SearchWeb` | wskazać przed etapem programów i narzędzi nowych | agent programu Web (`SearchWeb`) |
| Miejsce wykonania PowerShell | miejsce wykonania `PowerShell` | rozstrzygnąć przed etapem programów i narzędzi nowych | agent programu Shell (Monitor i PowerShell) |
| Import historii | import historii | wykonać (sekcja „Gałęzie i worktree”, punkt o imporcie historii) | przygotowanie |
| Ochrona gałęzi main i podpisy rewizji | ochrona `main` bez GitHub Pro; podpisy commitów | plan z ochroną lub formalna kompensata; skonfigurować podpisy | migracja programów (pierwsze scalenia) |
| Układ katalogu projektu | układ katalogu projektu: dziś repozytorium jest korzeniem `danaco-mcp/` z katalogami kont, a pozostałe projekty mają `repository/` i `environments/`; wpis do wykazu `danaco-projects/README.md` | pozostawić; dopisać wiersz w README `danaco-projects` | przygotowanie |
| Narzędzia natywne do decyzji | grupa narzędzi „Do decyzji” z sekcji „Zastąpienie WSZYSTKICH narzędzi natywnych silnika” (worktree sesji głównej, `SendUserFile`, `ScheduleWakeup`, `ReportFindings`) i nowa rodzina nazw | decyzja przed etapem nadzoru w kliencie | nadzór w kliencie |
| Właściciel prac w aplikacji desktop | właściciel i termin prac po stronie aplikacji desktop (zależność zewnętrzna: aplikacja desktop) | wskazać | nadzór w kliencie (odbiór panelu) |
| Próg jakości kodu przeniesionego | próg jakości dla kodu przeniesionego (sekcja „Pomiar bazowy”, ryzyko: kod przeniesiony poniżej progów polityki) | „brak regresji względem stanu wyjściowego” + rejestr długu | rdzeń |
| Zakres migawki plików konfiguracji | zakres i zgoda na migawkę plików konfiguracji w repozytorium (`tests-fixtures/config-snapshot/`, repozytorium prywatne, bez sekretów); alternatywa: testy `requires_config` wyłącznie w stopniu pełnym | migawka bez sekretów, zatwierdzona lista plików | przygotowanie |

### 3.8 Pomiar bazowy (etap przygotowania)

Przed pierwszą zmianą koordynator zleca jednorazowy pomiar na rewizji `c6985fa7` (w czystym checkoucie): pełny przebieg testów (oczekiwane `1930 passed, 17 skipped`), `tools/list` wszystkich dziesięciu serwerów (złoty wzorzec nazw i schematów), pokrycie, złożoność cyklomatyczna (największe pliki: `files_write_tools.py` 2482 wiersze, `background_agents.py` 1889, `mcp_core.py` 1676), duplikacja, liczba zmiennych. Wyniki trafiają do `docs/acceptance/preparation-baseline.md` i są odniesieniem dla bramek (zob. ryzyko: kod przeniesiony poniżej progów polityki).

---

## 4. Ryzyka i koordynacja

### 4.1 Równoległe sesje (flota) nadpisujące to samo drzewo

Obserwacje z odczytu: (a) `danaco-programs` na gałęzi `feat/session-visibility` ma 16 niezatwierdzonych zmian w `catalog/` innej sesji; (b) `danaco-config` ma w pełnym widoku niezatwierdzone zmiany innych sesji (w widoku podagenta drzewo wygląda na niepełne — sekcja „Ustalenie środowiskowe: ograniczony widok podagentów”); (c) w ciągu jednej godziny powstało i zmieniało się repozytorium `danaco-mcp` (18:16–18:17 UTC) — zapis przez dwie sesje jest realny; (d) obecny katalog `agents/danaco-mcp` jest wspólny dla sesji i dowiązany jako `danaco-mcp-programs-config`.

**Rekomendacja: jeden właściciel repozytorium (koordynator) oraz twardy podział katalogów** (oba środki jednocześnie):

1. **Jeden właściciel zapisu do `main` i do GitHub**: koordynator. Inne sesje i agenci nie mają prawa zapisu do `main` ani do katalogu głównego repozytorium; pracują w worktree (sekcja „Gałęzie i worktree”).
2. **Blokada budowy**: plik `.build-owner` w korzeniu (identyfikator sesji koordynatora, czas), sprawdzany przez `lefthook` pre-commit; commit w katalogu głównym przez inną sesję jest odrzucany. Dopisanie pliku to zadanie koordynatora w etapie przygotowania.
3. **Rozłączność zakresów**: tabela w sekcji „Wykaz wykonawców”; `write_scope` w `AgentStart` egzekwuje granicę; koordynator weryfikuje po każdym zadaniu `git diff --name-only <baza>..<gałąź>` względem zakresu (skrypt `scripts/scope-check`) — plik poza zakresem = odrzucenie gałęzi.
4. **Zakaz pracy w drzewie `agents/danaco-mcp`** w czasie budowy (źródło odniesienia tylko do odczytu; jedyne zmiany tam to ewentualne poprawki błędów produkcyjnych, każda z odnotowaniem w `docs/discrepancy-register.md` i ręcznym przeniesieniem). Dzięki temu punkt wyjścia `c6985fa7` jest stały.
5. **Okno wyłączne etapu zmiennych** (sekcja „Okno wyłączne dla zmiennych”) — jedyny moment, w którym zakresy nakładają się; wymaga zamrożenia pozostałych agentów.
6. **Repozytoria zewnętrzne** tylko przez czyste klony/worktree; scalanie do `danaco-config` i `danaco-services` wyłącznie przez koordynatora po zielonych kontrolach z sekcji „Governance (kontrole konfiguracji)”.
7. **Dziennik zajętości**: `docs/contracts/occupancy.md` (zapisuje koordynator): agent → worktree → zakres → stan. Kolizja wykryta przez `scope-check` blokuje scalanie.

### 4.2 Rejestr ryzyk

| Nazwa ryzyka | Ryzyko | Skutek | Ograniczenie |
|---|---|---|---|
| Nieaktualna kopia tools.json | Kopia `tools.json` odczytana przez podagenta jest nieaktualna (brak 4 serwerów), a plik rzeczywisty jest widoczny tylko w pełnym widoku | błędny inwentarz uprawnień | sesja główna porównuje inwentarz z `tools.json` wszystkich kont w etapie przygotowania; do tego czasu kopia jest orientacyjna |
| Wspólna domena awarii 98 narzędzi | Jeden proces = wspólna domena awarii 98 narzędzi | awaria programu zatrzymuje wszystkie | wyjątki izolowane per narzędzie, leniwy import, test odporności; opcja podprocesów dla `vm` i `agents` |
| Zmiana nazw w hookach, regułach, testach i skillach | Zmiana nazw w hookach, regułach, testach, skillach (47 plików konfiguracji, 100 plików agents, 8 plików usług) | zablokowane lub niechronione wywołania | jedno wydanie obejmujące kod, hooki i uprawnienia; `rename-map.tsv`; test pokrycia nazw |
| Ograniczony widok podagentów | **Ograniczony widok podagentów**: `danaco-config`, `danaco-projects`, `danaco-cache` ukryte (`PROJECT_HIDDEN_ROOT_DIRECTORIES`); `danaco-config` wygląda w nim na niepełny, testy zależne od konfiguracji padają fałszywie, a zlecenie bez jawnego `directory`/`write_scope` kończy się pracą na niewidocznych plikach lub ich uszkodzeniem. Konfiguracja jest nienaruszona (2532 pliki śledzone, 0 skasowanych) | fałszywe porażki, błędne wnioski o uszkodzeniu, niezamierzone zmiany | (a) wszystkie prace w `danaco-config` i na kontach wykonuje wyłącznie sesja główna w pełnym widoku; (b) zlecenia podagentów zawsze z `directory` i `write_scope` (sekcja „Dwa kręgi wykonawców i zasady”); (c) bramka dwustopniowa z migawką konfiguracji (sekcja „Bramka testów (kolejność uruchamiania)”); (d) w raportach agentów porażka w teście z `requires_config` nie jest traktowana jako wada kodu do czasu stopnia pełnego; (e) liczby z odczytu (sekcja „Zakres zmiennych `DCC_` (stan wyjściowy)”) powtórzone przez sesję główną w pełnym widoku w etapie przygotowania |
| Wzorce prefiksowe uprawnień | Silnik może nie obsługiwać wzorców prefiksowych uprawnień (`mcp__Danaco__Vm*`) | brak selektywnych uprawnień | próba w etapie przygotowania na koncie próbnym; w razie braku — głowy grup `…_ENABLED` i przydział |
| Limit opisów serwera | Limit opisów serwera (`CLAUDE_CODE_MAX_MCP_DESCRIPTION_LENGTH`, 40000 wg README) przy 98 narzędziach w jednym serwerze | przycięcie opisów | skrócenie opisów (≤ 400 znaków), skille/prompty; awaryjnie `ProgramsCategory` (taksonomia nazw, sekcja „Kategorie programów…”, wariant jednego narzędzia); test budżetu w bramce kontraktu serwera |
| Kod przeniesiony poniżej progów polityki | Kod przeniesiony może nie spełniać progów polityki (złożoność ≤ 15, duplikacja ≤ 5%, pokrycie 80/90%, mutacje 70%) | blokada scalania całości | pomiar bazowy (sekcja „Pomiar bazowy”), próg „brak regresji”, rejestr długu zatwierdzony (decyzja o progu jakości kodu przeniesionego); refaktoryzacja poza zakresem migracji |
| Brak prac po stronie aplikacji desktop | Brak prac po stronie aplikacji desktop (podgląd) | kryterium nadzoru nieosiągnięte mimo gotowego serwera | decyzja o właścicielu prac w aplikacji desktop; testy konsumenta symulowanego; wdrożenie panelami planu i zadań, procesów, git i diff oraz wyszukiwania |
| Reguła 3 sekund | Reguła 3 s: więcej wywołań, wyścigi sekwencji | błędy w skryptach agentów | `Jobs` (`wait_for`, `wait_any`), `Monitor`, aktualizacja skillów; testy łańcuchowe |
| pwsh na hoście Linux | `pwsh` na hoście Linux; klient Windows | brak środowiska | decyzja o miejscu wykonania PowerShell; alternatywa `VmWindowsExec` |
| SearchWeb wysyła dane poza infrastrukturę | `SearchWeb` wysyła dane poza infrastrukturę | wyciek, koszty | polityka danych, filtr zapytań, maskowanie, audyt |
| Brak serwerów języków dla Lsp | Brak serwerów języków dla `Lsp` | niepełne pokrycie | wykaz języków w manifeście, degradacja do `SearchContent` |
| Cron uruchamia zadania poza sesją | `Cron` uruchamia zadania poza sesją | niekontrolowane koszty | wiązanie z kontem/sesją, limity, audyt, brak `AgentStart` bez budżetu |
| Brak okresu zgodności zmiennych | Brak okresu zgodności zmiennych | niezgodność odbiorców w trakcie wdrożenia | jedno wydanie łączne, okno wyłączne etapu zmiennych, skan CI, plan wycofania |
| Zapis Git łamie politykę gałęzi | `Git*` zapis łamie politykę gałęzi | naruszenie polityki | faza zapisu po zatwierdzeniu, `git/policy` |
| Przepisanie testów kontraktowych | Przepisanie testów kontraktowych | utrata gwarancji | księga testów (bramka księgi testów), zachowanie porównań bajtowych |
| Brak ochrony main na GitHubie | Brak ochrony `main` na GitHubie (HTTP 403), commity bez podpisu | obejście polityki | kompensata (sekcja „Integracja i podłączenie remote GitHub”, punkt o przeglądzie), decyzja o ochronie gałęzi main i podpisach rewizji |
| Limit agentów | Limit agentów: 1000 w serwerze, `limit_jednoczesnych` na sesję; głębokość 1 | opóźnienia | do 8 równoległych, kolejka koordynatora |
| Uruchamianie produkcji z drzewa deweloperskiego | Uruchamianie produkcji z drzewa deweloperskiego | niekontrolowana zmiana w działaniu | wydania w osobnym katalogu z `current` (sekcja „Wdrożenie”, punkt o artefakcie) |
| Przerwana sesja główna | Sesja główna przerwana w trakcie | utrata stanu koordynacji | stan w `docs/contracts/occupancy.md` i w zadaniach sesji (`Task*`), wznowienie przez `danaco-session-takeover` |
| Sesja główna jako wąskie gardło | Sesja główna jest jedynym wykonawcą prac konfiguracyjnych, testów stopnia pełnego i scalania (wąskie gardło) | wydłużenie etapów od repozytoriów zewnętrznych do wdrożenia etapowego, kolejka odbiorów | odbiory partiami; mechaniczny codemod; wydzielenie do podagenta zakresów niezależnych od konfiguracji (`danaco-services`, agent codemodu zmiennych); harmonogram etapu repozytoriów zewnętrznych planuje obciążenie sesji głównej |
| Rozjazd migawki konfiguracji | Migawka konfiguracji w repozytorium rozjeżdża się z `danaco-config` | zielony stopień lokalny, czerwony stopień pełny; stare reguły w testach | `REVISION` w migawce, test `test_snapshot_fresh` w stopniu pełnym, odświeżenie przez sesję główną po każdej zmianie źródeł; migawka bez sekretów (decyzja o zakresie migawki plików konfiguracji) |

---

## 5. Harmonogram etapów i kryteria odbioru

Czasy są szacunkami roboczymi (dni robocze, praca równoległa) do skorygowania po pomiarze bazowym z etapu przygotowania; ścieżka krytyczna: przygotowanie → rdzeń → migracja programów → build i integracja → zmienne → wdrożenie etapowe → domknięcie ≈ 14 dni.

| Etap | Okno | Agenci | Zakres | Kryteria odbioru |
|---|---|---|---|---|
| **Przygotowanie** | dzień roboczy 1 | sesja główna (koordynator), niezależny weryfikator | wszystkie decyzje z wykazu decyzji z wyjątkiem narzędzi natywnych do decyzji i właściciela prac w aplikacji desktop; szkielet i oprzyrządowanie (sekcja „Szkielet i oprzyrządowanie repozytorium”); pomiar bazowy (sekcja „Pomiar bazowy”) i **powtórzony w pełnym widoku pomiar `DCC_` oraz inwentarz `tools.json` kont**; import historii (źródła w widoku agentów); migawka konfiguracji i źródła rejestru zmiennych; worktree agentów; `.worktrees/`, blokada budowy, `scripts/` | zatwierdzona taksonomia; `lint-imports` zielony na szkielecie; `preparation-baseline.md` z `1930 passed, 17 skipped` na `c6985fa7`; złoty `tools/list` 10 serwerów zapisany; `danaco-directory-check` zielony; test uprawnień prefiksowych (ryzyko: wzorce prefiksowe uprawnień) wykonany |
| **Rdzeń** | dni robocze 2–3 | agenci rdzenia, niezależny weryfikator | `core/` bez zmiany zachowania + `registry`, `naming`, `variables`, `preview` | 23 testy rdzenia przeniesione (księga testów bez strat) i zielone; pokrycie krytycznych ≥ 90%; **zamrożony kontrakt „core v0”** (`ToolSpec`, `tool_specs()`, `PROGRAM.md`, `emit_preview`); bramka kontraktów importów zielona |
| **Migracja programów** | dni robocze 3–6 | agenci programów Files, Shell (Bash i Jobs), Web, Tasks i Session, Agents, Programs, Vm, niezależny weryfikator | 8 programów, 84 narzędzia pod nowymi nazwami, bez zmiany funkcji (poza regułą 3 s w programie Shell i zdarzeniami podglądu w programach Files, Shell, Web, Tasks i Session) | każdy program: testy własne zielone, importy tylko z `core`, `PROGRAM.md` z nazwami dev → build, README programu w standardzie; księga testów: wszystkie testy źródłowe odwzorowane |
| **Programy i narzędzia nowe** | dni robocze 3–7 | agenci programów Shell (Monitor i PowerShell), Cron, Lsp, Git, Web (`SearchWeb`) | `Monitor`, `PowerShell`, `Cron*`, `Lsp`, `SearchCode`, `Git*` (faza odczytu), `SearchWeb` | 14 narzędzi z testami (pokrycie ≥ 80%), brak `DCC_` w nowym kodzie, `SearchWeb`/`PowerShell` tylko po decyzjach o dostawcy SearchWeb i miejscu wykonania PowerShell, polityki ryzyk od wysyłania danych przez SearchWeb do zapisu Git zaimplementowane i przetestowane |
| **Build i integracja** | dni robocze 7–8 | agent budowy i integracji, agent dokumentacji, niezależny weryfikator | `build/danaco_mcp.py`, `naming_check`, `tests-integration`, `servers.tsv` (1 wiersz), `deploy/`, pakowanie | `tools/list` serwera `Danaco` = dokładnie 98 nazw z tabel programów w sekcji „Pełna mapa narzędzi” taksonomii nazw; bramki od kontraktów importów do kontraktu serwera zielone; budżet opisów (ryzyko: limit opisów serwera) mieści się; start serwera odmawia przy sztucznej kolizji nazw (test); `test_deploy.sh` zielony na koncie próbnym |
| **Zmienne** | dni robocze 9–10 | agent codemodu zmiennych (okno wyłączne), agent rdzenia (guard i środowisko) | codemod w monorepo, usunięcie ścieżki historycznej `DCC_` | skan `DCC_` = 0 w monorepo; `test_env_forms` zielone; wszystkie bramki zielone; liczba testów ≥ stan sprzed etapu zmiennych |
| **Repozytoria zewnętrzne** | dni robocze 4–11 (równolegle z etapami od migracji programów do zmiennych po stronie sesji głównej, domknięcie po etapie zmiennych) | **sesja główna** (trzy prace konfiguracyjne; w pełnym widoku), opcjonalnie podagent dla `danaco-services`, niezależny weryfikator | hooki, reguły, `rename-map.tsv`, szablony i pliki `tools.json`/`environment.json`, 236 plików skilli, usługi | skan `DCC_` = 0 w `danaco-config` i `danaco-services` (w tym znaczniki `[DCC_*_AGENT]`); `danaco-config-check run --mode full` i `drift-check` zielone; testy `work-mode` i `hooks` zielone na nowych nazwach; gałęzie gotowe do scalenia, niescalone |
| **Nadzór w kliencie** | dni robocze 10–12 | agenci: rdzenia (protokół i zasoby), Files, Shell (Bash i Jobs), Tasks i Session, Git (w swoich zakresach), niezależny weryfikator | zdarzenia `change`/`search`/`process`, `Git*`, `taskId`, symulowany konsument | konsument testowy odtwarza: diff każdej zmiany `Write`/`Edit`/`NotebookEdit`, zestawy trafień `SearchContent`, procesy z kodami wyjścia, listę zadań ze skreśleniem po `completed`; pokaz na koncie próbnym (po stronie klienta: wg decyzji o właścicielu prac w aplikacji desktop) |
| **Wdrożenie etapowe** | dni robocze 12–13 | sesja główna (prace konfiguracyjne: hooki, reguły, launcher i `tools.json` oraz usługi i konta), agent budowy i integracji (artefakt) | scalenie repozytoriów zewnętrznych, wydanie `1.0.0`, konto próbne → kanarkowe → `danaco-official` | `danaco-mcp-deploy --check` kod 0; 24 h kanarka bez błędów w dzienniku bezpieczeństwa; po jednym wywołaniu z każdej rodziny; `drift-check` zielony; wycofanie przećwiczone (przełączenie `current`) |
| **Domknięcie** | dzień roboczy 14 | koordynator, agent dokumentacji, niezależny weryfikator | dokumentacja, `CHANGELOG`, tag, sprzątanie worktree, wpis w `danaco-projects/README.md`, wniosek o kosz dla dawnego `agents/danaco-mcp` | raport odbioru `docs/acceptance/closure.md`; `danaco-directory-check` zielony; wszystkie pliki pomocnicze usunięte (zasada czystości); stary katalog przekazany do decyzji Danaco Official (usuwa wyłącznie Danaco Official) |

Liczba etapów: **10 (od przygotowania do domknięcia)**. Kamienie milowe do raportu dla Danaco Official: koniec etapu przygotowania (zatwierdzenie decyzji), koniec etapu build i integracja (serwer `Danaco` z 98 narzędziami), koniec etapu wdrożenia etapowego (produkcja), etap domknięcia (zamknięcie).

---

## 6. Zasady szczegółowe dla zadań agentów (wzorzec zlecenia)

Każde zlecenie `AgentStart` zawiera: identyfikator (tabela w sekcji „Wykaz wykonawców”), **jawne `directory` (worktree agenta) i `write_scope` (pełna ścieżka zakresu w tym worktree) — bez nich zlecenia nie wolno uruchomić (sekcja „Ustalenie środowiskowe: ograniczony widok podagentów”)**, polecenia bramki stopnia lokalnego z `DANACO_CONFIG_ROOT` na migawkę, wykaz plików źródłowych do przeniesienia (nazwy z sekcji „Wykaz wykonawców”), kryterium odbioru z tabeli harmonogramu etapów, polecenia bramek kontraktów importów, testów programu, księgi testów i nazw, zakaz: zmian poza zakresem, dotykania `/danaco-nexus/danaco-config` i kont, `git push`, uznawania porażki testu `requires_config` za wadę kodu, przełączania gałęzi w katalogu głównym, tworzenia plików pomocniczych poza `$TMPDIR` agenta; wymóg: zachowania parametrów wejścia bez zmian (taksonomia nazw, sekcja „Zakazy w nazwie narzędzia”, zakaz zmiany nazw pól wejścia), użycia wyłącznie trzech form zmiennych w nowym kodzie, README w każdym nowym katalogu, wpisu do księgi testów dla każdego przeniesionego testu, Conventional Commits ze stopką `Refs:`.

## 7. Załącznik — miejsca przecięcia, których nie wolno pominąć

1. `core/` ↔ `.importlinter`: obecna lista `root_packages` (23 moduły) i cztery kontrakty zakazu importów nie przenoszą się 1:1; `files_state` rozstrzyga agent rdzenia (protokół i zasoby) (przypis do sekcji „Tabela programów deweloperskich” taksonomii nazw).
2. Testy czytają zasoby spoza repozytorium (hooki, guardy, `code-cli-variables.json`) — zawsze z `DANACO_CONFIG_ROOT`.
3. `test_readme_contract` (README ↔ `tools/list` ↔ zmienne) przechodzi do `tests-integration/` i musi obsłużyć 98 narzędzi oraz trzy formy zmiennych; generator regionów (`--write`) zostaje.
4. Hooki trybów pracy (`work-mode`, `agents.json`, `agent_spawn_cases.json`) i bramka „opis programu przed uruchomieniem” zależą od nazw narzędzi (`mcp__danaco-programs-mcp__…`); zmiana nazw bez równoczesnej zmiany hooków blokuje sesje (ryzyko: zmiana nazw w hookach, regułach, testach i skillach).
5. Usługi: `danaco-diagnostic` (`config_danaco_variables.py` i jego test), `danaco-agents-preview` (zapis `preview.json`) — zależne od zmiennych i formatu zdarzeń.

---

*Koniec dokumentu. Plan nie zmienia kodu ani konfiguracji; jedynym zapisanym plikiem tej sesji jest ten dokument.*
