# Taksonomia nazewnictwa i struktura przebudowy pakietu narzędzi MCP „Danaco”

| | |
|---|---|
| **Przedmiot** | Pełna taksonomia nazw narzędzi, programów i zmiennych oraz struktura monorepo pakietu narzędzi MCP „Danaco” dla Danaco Code CLI |
| **Status** | Projekt do zatwierdzenia przez Danaco Official (nie jest zmianą kodu ani konfiguracji) |
| **Data** | 2026-11-06 |
| **Autor** | Danaco Agent [danaco-agent-5-0] · Danaco Code CLI |
| **Zlecający** | Sesja zlecająca `6fc95fa1-8cb7-4cfa-ad5b-443d23f90686` (konto `danaco-official`) |
| **Podstawa rozpoznania** | `/danaco-nexus/danaco-programs/agents/danaco-mcp` (`servers.tsv`, `README.md`, `.importlinter`, pliki `*.py`, katalog `tests/`) — odczyt bez zmian; `/danaco-nexus/danaco-config` — odczyt bez zmian |
| **Zakres zmian w repozytoriach** | Brak. Jedynym zapisanym plikiem jest ten dokument. |

## 0. Streszczenie decyzji i odchylenia od zlecenia

### 0.1 Streszczenie

1. Jeden serwer MCP o nazwie `Danaco`; pełna nazwa narzędzia w sesji ma postać `mcp__Danaco__<Narzędzie>`.
2. Monorepo z 11 programami deweloperskimi (10 zatwierdzonych przez ustalenia i strukturę obecnych serwerów oraz 1 propozycja: `git`) i wspólnym katalogiem `core/`.
3. 84 obecne narzędzia otrzymują nowe nazwy bez utraty funkcji (stan: „zbudowane”); 8 nowych narzędzi wynika wprost z ustaleń; 6 narzędzi `Git*` jest propozycją wynikającą z kryterium nadzoru (diff każdej zmiany). Razem 98 narzędzi.
4. Nazwa narzędzia nie zależy od programu, w którym leży jego kod; zależy wyłącznie od rodziny pojęciowej (np. `SearchContent` jest w programie `files`, `SearchCode` w programie `lsp`).
5. `Bash` wykonuje na pierwszym planie wyłącznie polecenia do 3 s; dłuższe są wymuszone w tło jako proces monitorowany (sekcja „Program Danaco Shell”).
6. Zmienne środowiskowe mają trzy formy (pełna, długa-skrócona, alias) i nie zawierają prefiksu `DCC_` (sekcja „Zmienne środowiskowe”).
7. Prymitywy silnika (Agent, Workflow, AskUserQuestion, tryb planu, ToolSearch, Skill) nie są zwykłymi narzędziami MCP; zestawiono je osobno jako „do rozstrzygnięcia / droga przez silnik” (sekcja „Prymitywy silnika — do rozstrzygnięcia / droga przez silnik”).

### 0.2 Odchylenia i ograniczenia rozpoznania (stan faktyczny)

| Lp | Stwierdzenie | Skutek dla dokumentu |
|---|---|---|
| 1 | Plik `/danaco-nexus/danaco-config/danaco-users-config/danaco-official/tools.json` **nie istnieje**. Repozytorium `/danaco-nexus/danaco-config` zawiera wyłącznie katalogi `danaco-code-cli-config` i `danaco-server-config`; katalog `danaco-users-config` występuje tylko w kopiach testowych w `/danaco-nexus/danaco-cache/accounts/danaco-official/tmp/config-check-test-*` (bez pliku `tools.json`). Plik `narzedzia.json`, który wskazuje `rules/rename-map.tsv`, także nie istnieje w tym repozytorium. | Tablicy „mcp” (84 pozycje) nie odczytano. Inwentarz 84 narzędzi wyprowadzono z kodu serwerów i `README.md` (sekcja „Przeznaczenie i zakres” README: 84 narzędzia; sprawdzono sumą: 21 + 5 + 7 + 2 + 1 + 6 + 42 = 84). Przed wdrożeniem inwentarz należy porównać z faktyczną tablicą uprawnień kont. |
| 2 | Liczba narzędzi kategorii (`danaco_programs_<kategoria>`) zależy od katalogu programów; na danaco-nexus wynosi 16 (`3d`, `ai`, `audio`, `code`, `danaco`, `data`, `devops`, `diagnostics`, `documents`, `graphics`, `images`, `mobile`, `security`, `tests`, `video`, `web`). | Łączna liczba 84 (i 98 po przebudowie) dotyczy katalogu z 16 kategoriami. |
| 3 | Lista natywnych narzędzi silnika nie jest dostępna w repozytorium. Dokument opiera się na ustaleniach zlecenia i znanych nazwach narzędzi silnika. | Sekcja „Prymitywy silnika — do rozstrzygnięcia / droga przez silnik” wymaga potwierdzenia na odpowiedzi `tools/list` silnika. |
| 4 | Zmienne `CLAUDE_CODE_*` (np. `CLAUDE_CODE_SESSION_ID`, `CLAUDE_CODE_MAX_MCP_DESCRIPTION_LENGTH`, `CLAUDE_CODE_MCP_ALLOWLIST_ENV`) są narzucone przez silnik i nie podlegają konwencji z sekcji „Zmienne środowiskowe” (podobnie jak człon `mcp` małą literą w nazwie narzędzia). | Wyłączone z konwencji; wymienione w sekcji „Decyzje do podjęcia i ryzyka”. |

---

## Struktura monorepo

### Zasady architektury

1. **Jedno repozytorium (monorepo).** Katalog główny zawiera katalog `core/` oraz po jednym katalogu na program deweloperski (DEV).
2. **DEV.** Każdy program odpowiada jednemu podsystemowi i ma własny katalog, własne moduły, własne testy oraz manifest (`PROGRAM.md` z listą narzędzi i ich nazw). Programy nie importują się wzajemnie; mogą importować wyłącznie `core/` (rozszerzenie obecnych kontraktów `.importlinter`, które dziś zakazują importów między grupami narzędzi).
3. **BUILD.** Entrypoint agreguje wszystkie programy do jednego serwera MCP `Danaco`: importuje pakiet każdego programu, odczytuje jego manifest i funkcję `tool_specs()`, montuje narzędzia pod nazwami wynikającymi z reguł sekcji „Reguły nazewnictwa”. Agregacja odbywa się w kodzie; nie jest to kompilacja binarna. Opcjonalnie wynik może zostać spakowany do jednego artefaktu (np. archiwum `zipapp` z sumą SHA-256 i podpisem zgodnie z zasadami wydawania artefaktów Danaco Official).
4. **Jeden proces, jedna rejestracja.** `servers.tsv` ma jeden wiersz (`Danaco`); dziesięć obecnych rejestracji serwerów przestaje istnieć po wdrożeniu.

### Układ katalogów

```
danaco-mcp/                          korzeń monorepo
├─ core/                             wspólny rdzeń (opis w sekcji „Katalog core”)
│  └─ tests/
├─ files/  shell/  web/  tasks/  session/  agents/  programs/  vm/  cron/  lsp/  git/
│  ├─ PROGRAM.md                     manifest: program, narzędzia, nazwy dev → nazwy build
│  ├─ danaco_<program>/              pakiet: __init__.py (tool_specs), moduły narzędzi
│  └─ tests/                         testy programu (bez importów innych programów)
├─ build/
│  ├─ danaco_mcp.py                  entrypoint serwera `Danaco` (agregacja)
│  ├─ naming_check.py                kontrola unikalności i reguł nazw
│  └─ pack/                          opcjonalne pakowanie do jednego artefaktu
├─ tests-integration/                testy serwera zagregowanego (tools/list, snapshot, uprawnienia)
├─ deploy/                           wdrożenie (obecny `danaco-mcp-deploy`)
├─ servers.tsv                       jeden wiersz: Danaco
└─ README.md
```

Nazwa programu deweloperskiego (np. „Danaco Files”) odpowiada katalogowi (`files/`) i pakietowi (`danaco_files`). Myślniki dopuszczalne są wyłącznie w nazwach katalogów i programów DEV; w nazwach narzędzi BUILD nie występują.

### Tabela programów deweloperskich

Legenda statusu: **istniejący** — kod istnieje w obecnym katalogu i podlega przeniesieniu; **nowy** — do utworzenia; **propozycja** — poza ustaleniami, wynika z kryterium nadzoru.

| Lp | Program (dev) | Katalog | Zakres funkcjonalny | Moduły (obecne → docelowe) | Testy (obecne → docelowe) | Status |
|---|---|---|---|---|---|---|
| 1 | Danaco Files | `files/` | Odczyt, zapis, edycja plików i notatników; metadane; wyszukiwanie plików i treści; stan odczytów dla kontroli zmian | `files_ops`, `files_read_tools`, `files_search`, `files_write_tools`, `files_state`* (z `danaco-files-mcp.py`: lista modułów i instrukcja) | `test_files_*` (11 plików), `test_grep_protection_layers` | istniejący |
| 2 | Danaco Shell | `shell/` | Powłoka bash (`Bash`), zadania w tle (`Jobs`), monitorowanie zdarzeń (`Monitor`), PowerShell (`PowerShell`); wymuszenie tła powyżej 3 s | `shell_jobs`, treść `danaco-shell-mcp.py` (podział na moduły: `bash`, `jobs`, `monitor`, `powershell`) | `test_shell_mcp`, `test_shell_jobs`, `test_shell_jobs_runner`, `test_shell_job_policy`, `test_shell_job_view`, `test_shell_progress`; nowe: testy reguły 3 s, `Monitor`, `PowerShell` | istniejący + rozszerzenie |
| 3 | Danaco Web | `web/` | Pobieranie stron i danych (`Fetch`), wyszukiwanie w sieci (`SearchWeb`); kontrola adresów (SSRF), pamięć podręczna, konwersja do markdown | `web_http`, `web_render`, treść `danaco-web-mcp.py` | `test_web_http`, `test_web_mcp`, `test_web_render`, `test_web_tables`, `web_fixtures`; nowe: testy `SearchWeb` | istniejący + rozszerzenie |
| 4 | Danaco Tasks | `tasks/` | Zadania sesji: tworzenie, odczyt, lista (widoki list, summary, board, tree, timeline), zmiana; zależności, priorytety, postęp | `tasks_store`, `tasks_views`, część zadaniowa `danaco-tasks-mcp.py` | `test_tasks_*` (8 plików) | istniejący |
| 5 | Danaco Session | `session/` | Pulpit sesji (`Status`) i raport sesji (`Report`); źródło danych dla podglądu w oknie klienta | `status_tool`, `report_tool` (dziś w serwerze zadań) | `test_status_tool`, `test_report`, `test_report_activity_export` | istniejący (wydzielenie z Tasks) |
| 6 | Danaco Agents | `agents/` | Agenci w tle: start, wynik, wiadomość, zatrzymanie, wykaz; rejestr, limity, obserwator | `background_agents`, `agent_registry`, `agent_display`, `agent_watch`, treść `danaco-agents-mcp.py` i `danaco-agents.py` | `test_agents*` (5 plików), `test_agent_registry`, `test_agent_start_notify`, `test_agents_watch`, `test_team_agents`, `test_account_variables_agents` | istniejący |
| 7 | Danaco Programs | `programs/` | Katalog programów: wyszukiwanie (`SearchPrograms`), kategorie, opis i skill, uruchamianie; prompty i zasoby katalogu | `programs_run`, `programs_prompts`, treść `danaco-programs-mcp.py` i `danaco-programs.py` | `test_programs_*` (5 plików), `test_prompts` | istniejący |
| 8 | Danaco Vm | `vm/` | Maszyny wirtualne: katalog pul (`VmCatalog`) oraz cztery pule (windows, android, linux, design-studio) jako podmoduły z jednym wspólnym klientem `danaco-vm` | `danaco-vm-mcp.py` → `vm/danaco_vm/{client,windows,android,linux,design_studio}.py`; cztery pliki opakowujące zastępuje manifest | `test_vm_server` → testy per pula + `test_programs_vm_catalog_links` | istniejący (4 serwery → 1 program) |
| 9 | Danaco Cron | `cron/` | Harmonogram: tworzenie, wykaz i usuwanie zadań cyklicznych (`CronCreate`, `CronList`, `CronDelete`) | brak: `store`, `scheduler`, `dispatch` | brak: do utworzenia | nowy |
| 10 | Danaco Lsp | `lsp/` | Inteligencja kodu przez serwery języków (`Lsp`) oraz wyszukiwanie symboli (`SearchCode`) | brak: `client`, `servers`, `symbols` | brak: do utworzenia | nowy |
| 11 | Danaco Git | `git/` | Odczyt stanu i zmian repozytorium (`GitStatus`, `GitDiff`, `GitLog`, `GitShow`) oraz operacje zapisu pod ścisłą polityką (`GitCommit`, `GitBranch`) | brak: `repo`, `diff`, `policy` | brak: do utworzenia | propozycja |

\* `files_state` jest dziś wymieniony w kontrakcie `.importlinter` jako element rdzenia. Jeżeli żaden inny program nie korzysta z niego, należy go przenieść do programu `files`; w przeciwnym razie pozostaje w `core/`.

Wyjaśnienie decyzji dotyczących podziału:

- **Vm jako jeden program, nie cztery.** Cztery obecne serwery maszyn wirtualnych używają jednego pliku (`danaco-vm-mcp.py` z argumentem puli). Wspólny klient polecenia `danaco-vm` i wspólna część narzędzi (`info`, `status`, `start`, `stop`, `exec`, `upload`, `get`) uzasadniają jeden program z czterema podmodułami i osobnymi testami per pula. Wariant z czterema programami wymagałby wynoszenia klienta `danaco-vm` do `core/` (sekcja „Decyzje do podjęcia i ryzyka”, decyzja o podziale programu Vm).
- **Session wydzielone z Tasks.** `Status` i `Report` agregują zadania, procesy i agentów; nie są narzędziami zadań. Obecny kontrakt `.importlinter` łączy je z zadaniami tylko dlatego, że dziś działają w jednym serwerze. Po wydzieleniu program `tasks` zawiera wyłącznie `Task*`.
- **Cron osobno.** Harmonogram ma własny magazyn, planistę i politykę wykonania (sekcja „Decyzje do podjęcia i ryzyka”, ryzyko zadań cyklicznych poza aktywną sesją); rodzina `Cron` nie ma wspólnej logiki z `Task*`.
- **Git jako propozycja.** Kryterium nadzoru (sekcja „Kryterium nadzoru w oknie klienta i oznaczenia podglądu”) wymaga stałego podglądu git z diffem każdej zmiany. Dedykowane narzędzia `Git*` dają ustrukturyzowane dane; alternatywą jest wykrywanie poleceń git w `Bash`, co jest mniej niezawodne.

### Katalog `core/`

| Obszar | Zawartość | Obecne moduły |
|---|---|---|
| Protokół MCP | Serwer JSON-RPC 2.0 po stdio, `ToolSpec`, schematy, walidacja argumentów, koperta wyniku, pola wspólne (`verbosity`, `fields`, `format`, `meta`, `budget_tokens`, `unchanged_since`, `cursor`, `save_to`, `note`), poziomy schematu, powiadomienia postępu, dziennik do klienta, prompty i zasoby (`danaco://…`) | `mcp_core`, `mcp_notify`, `mcp_resources` |
| Guard bezpieczeństwa | Kontrola ścieżek chronionych, maskowanie poświadczeń, dziennik bezpieczeństwa (audyt), lista dozwolonych zmiennych | `mcp_guard` |
| Środowisko | Filtrowanie środowiska procesu, **odtwarzanie `DANACO_SESSION`** (katalog sesji) i identyfikatora sesji z dozwolonych źródeł, rozpoznawanie trzech form zmiennych (sekcja „Zmienne środowiskowe”) | `mcp_environment` |
| Zasoby | Katalog wyników sesji, zapis `save_to`, pulpit `session.json`, przydział programów (`DANACO_ASSIGNMENT`) wspólny dla `programs` i `vm` | `results_output`, `session_summary`, `assignment` |
| Dziennik | Dziennik aktywności `activity.jsonl` i `activity.md`, koperta strukturalna `structured.jsonl`, zdarzenia podglądu (sekcja „Kryterium nadzoru w oknie klienta i oznaczenia podglądu”) | `activity` |
| Cache | Etag, odpowiedź „bez zmian”, pamięć podręczna LRU, migawki dla `cursor` | `cache` |
| Agregacja (nowe) | Rejestr programów, `ProgramInfo`, kontrola nazw (sekcja „Gwarancja globalnej unikalności”), słownik rodzin | nowe: `core/registry`, `core/naming` |

Testy `core/`: `test_mcp_core`, `test_mcp_core_branches`, `test_mcp_guard`, `test_mcp_guard_policy`, `test_guard_mask_independent`, `test_output_masking`, `test_cache`, `test_activity`, `test_logging_notify`, `test_progress_notifications`, `test_resources`, `test_result_links`, `test_results_output`, `test_session_summary`, `test_server`, `test_server_entry_points`, `test_server_shutdown`, `test_tool_contract`, `test_markings`, `test_clean_output`, `test_byte_identity`, `test_import_contract`, `test_builtin_tool_names`; nowe: `test_naming` (sekcja „Gwarancja globalnej unikalności”), `test_env_forms` (sekcja „Kontrola konwencji”). `test_readme_contract` przechodzi do `tests-integration/`, ponieważ porównuje opis z odpowiedzią `tools/list` całego serwera.

Kontrakty importów (zastąpienie obecnego `.importlinter`): (1) `core` nie importuje żadnego programu; (2) żaden program nie importuje innego programu; (3) `build` importuje programy i `core`; (4) programy importują wyłącznie `core`.

---

## Reguły nazewnictwa

### Przestrzeń nazw w czasie działania

Pełna nazwa narzędzia: **`mcp__Danaco__<Narzędzie>`**.

| Człon | Zapis | Źródło reguły |
|---|---|---|
| `mcp` | małymi literami | narzuca silnik; nie podlega zmianie |
| `Danaco` | wielka litera `D`; nazwa serwera MCP (klucz w `launch.json`) | ustalenie zlecenia o nazwie serwera |
| `<Narzędzie>` | PascalCase, jeden człon, bez podkreślników i myślników | ustalenie zlecenia o nazwie narzędzia w PascalCase |

Ograniczenia silnika: pełna nazwa zawiera wyłącznie znaki `[a-zA-Z0-9_-]` i ma najwyżej 64 znaki. Przedrostek `mcp__Danaco__` zajmuje 13 znaków; nazwa narzędzia może mieć do 51 znaków (najdłuższa planowana: `VmDesignStudioScreenshot`, 24 znaki).

### Reguła budowania nazwy (BUILD)

1. Program deklaruje w manifeście (`PROGRAM.md`) i w `ToolSpec` **nazwę narzędzia w programie** jako ciąg słów rozdzielonych spacją, np. `Agent Start`, `Search Content`, `Read`.
2. Build tworzy nazwę po zbudowaniu przez zapisanie każdego słowa wielką literą na początku i połączenie bez separatora: `Agent Start` → `AgentStart`.
3. Build **nie dokłada** nazwy programu ani słowa „Danaco”. Nazwa programu nie wpływa na nazwę narzędzia.
4. Pełna nazwa = `mcp__Danaco__` + nazwa po zbudowaniu.

Przykłady kluczowe:

| Program (dev) | Nazwa w programie | Nazwa po build | Pełna nazwa w sesji |
|---|---|---|---|
| Danaco Agents | `Agent Start` | `AgentStart` | `mcp__Danaco__AgentStart` |
| Danaco Files | `Read` | `Read` | `mcp__Danaco__Read` |
| Danaco Files | `Search Content` | `SearchContent` | `mcp__Danaco__SearchContent` |
| Danaco Lsp | `Search Code` | `SearchCode` | `mcp__Danaco__SearchCode` |
| Danaco Vm | `Vm Windows Start` | `VmWindowsStart` | `mcp__Danaco__VmWindowsStart` |

### Zasada rodzin pojęciowych

1. **Pierwszy człon nazwy = rodzina pojęciowa**, pozostała część = rozróżnik. Rodzina jednoznacznie wskazuje pojęcie, nie program.
2. **Zamknięty słownik rodzin** (rozszerzany wyłącznie decyzją Danaco Official):

| Rodzina | Pojęcie | Człony rozróżniające (przykłady) | Programy zawierające kod |
|---|---|---|---|
| `Search` | Wyszukiwanie; czasownik na początku | `Web`, `File`, `Content`, `Programs`, `Code` | `web`, `files`, `programs`, `lsp` |
| `Task` | Zadania sesji | `Create`, `Get`, `List`, `Update` | `tasks` |
| `Agent` | Agenci w tle | `Start`, `Result`, `Send`, `Stop`, `List` | `agents` |
| `Vm` | Maszyny wirtualne | `Catalog`, `<Pula><Operacja>` | `vm` |
| `Programs` | Katalog programów | `Catalog`, `Describe`, `Run`, `<Kategoria>` | `programs` |
| `Cron` | Harmonogram | `Create`, `List`, `Delete` | `cron` |
| `Git` (propozycja) | Repozytorium | `Status`, `Diff`, `Log`, `Show`, `Commit`, `Branch` | `git` |

3. **Nazwy „bare”** (bez rodziny) są dopuszczalne wyłącznie, gdy są globalnie unikalne i oczywiste. Zamknięta lista: `Read`, `Write`, `Edit`, `Stat`, `NotebookEdit`, `Bash`, `Jobs`, `PowerShell`, `Fetch`, `Report`, `Status`, `Monitor`, `Lsp`.
4. **Akronimy** zapisuje się jak zwykłe słowa: `Vm`, `Lsp`, `Ai`, `Ui`. Fragment zaczynający się cyfrą zachowuje małe litery (`Programs3d`).
5. **Rodzina `Search` ma czasownik z przodu** (`SearchWeb`, nie `WebSearch`); pozostałe rodziny są rzeczownikowe.
6. **Kod narzędzia leży w programie podsystemu, nazwa należy do rodziny.** Wyszukiwanie nie jest osobnym programem; wspólną rodzinę `Search*` zapewnia wyłącznie konwencja nazw:

| Narzędzie | Rodzina | Program z kodem | Uzasadnienie lokalizacji kodu |
|---|---|---|---|
| `SearchWeb` | Search | `web` | wspólny klient HTTP, zasady adresów i cache z `Fetch` |
| `SearchFile` | Search | `files` | dzisiejsze `danaco_glob`; wspólna ochrona ścieżek i stronicowanie |
| `SearchContent` | Search | `files` | dzisiejsze `danaco_grep`; wspólny silnik wyszukiwania |
| `SearchPrograms` | Search | `programs` | dzisiejsze `danaco_programs_search`; dostęp do katalogu i przydziału |
| `SearchCode` | Search | `lsp` | indeks symboli serwerów języków |

### Zakazy w nazwie narzędzia

1. Pojedyncze podkreślniki — zakaz (`danaco_read` → `Read`).
2. Myślniki — zakaz (myślniki dopuszczalne tylko w nazwach programów i katalogów DEV, np. `design-studio` w nazwie puli jako człon `DesignStudio`).
3. Słowo „Danaco” w nazwie narzędzia — zakaz (dotyczy m.in. kategorii `danaco`, sekcja „Kategorie programów: `Programs3d`/`ProgramsAi` albo jedno `ProgramsCategory`”).
4. Dwa człony PascalCase rozdzielone jakimkolwiek separatorem — zakaz (nazwa jest jednym członem).
5. Nazwa „bare” spoza listy nazw „bare” z sekcji „Zasada rodzin pojęciowych” — zakaz.
6. Zmiana nazw pól wejścia nie jest częścią tej przebudowy: parametry zachowują obecną konwencję (snake_case oraz wyjątki zgodne z narzędziami wbudowanymi: `taskId`, `blockedBy`, `activeForm`, `addBlockedBy`, `removeBlockedBy`, `addBlocks`, `removeBlocks`, `-A`, `-B`, `-C`, `-i`, `-n`).

### Gwarancja globalnej unikalności (obowiązek BUILD)

Build **musi** zapewnić unikalność nazw między wszystkimi programami. Mechanizm:

1. **Kontrola w czasie budowania i uruchamiania** (`build/naming_check.py`, ta sama logika w `core/naming` przy starcie serwera): serwer odmawia startu, gdy
   - dwa narzędzia mają tę samą nazwę po zbudowaniu (kolizja zgłasza oba programy),
   - nazwa narusza wyrażenie `^[A-Z][A-Za-z0-9]*$`, zawiera „Danaco”, przekracza 51 znaków,
   - pierwszy człon nie należy do słownika rodzin, a nazwa nie występuje na liście „bare”,
   - nazwa „bare” jest zadeklarowana przez więcej niż jeden program.
2. **Wyjątek dla narzędzi dynamicznych.** Narzędzia kategorii `Programs<Kategoria>` powstają z katalogu programów przy starcie; kontrola unikalności obejmuje je w tej samej fazie (tabela aliasów kategorii, sekcja „Kategorie programów: `Programs3d`/`ProgramsAi` albo jedno `ProgramsCategory`”).
3. **Test CI** (`core/tests/test_naming`): wczytuje manifesty wszystkich programów i sprawdza zbiór nazw bez uruchamiania serwera; drugi test porównuje odpowiedź `tools/list` zagregowanego serwera z sumą manifestów.
4. **Zakres wyłączania.** Wyłączenie programu zmienną grupy (`DANACO_CODE_CLI_TOOLS_<PROGRAM>_ENABLED=0`) usuwa jego narzędzia z montażu; nazwy pozostałych narzędzi nie zmieniają się.

### Konwencja zmiennych środowiskowych (skrót)

Trzy formy, brak `DCC_`, dozwolone wyłącznie prefiksy `DANACO_CODE_CLI_` i `DANACO_`; pełny opis i przykłady w sekcji „Zmienne środowiskowe”.

---

## Pełna mapa narzędzi

### Kryterium nadzoru w oknie klienta i oznaczenia podglądu

Podstawowe kryterium oceny każdego narzędzia: nadzór w oknie klienta (desktop, winx64) — lepszy verbose, czyste wyniki, stały podgląd na żywo wyszukiwania i git z diffem każdej zmiany, żywy podgląd planu i zadań z procesami i skreślaniem wykonanych punktów. Czystość wyniku dla agenta jest celem drugorzędnym względem czytelności nadzoru.

**Zasada dwóch kanałów.** Narzędzie zwraca modelowi wynik minimalny i czysty (kanał wyniku), a do klienta kieruje pełne zdarzenie podglądu (kanał zdarzeń): diff, trafienia, stan procesu, postęp. Szczegółowość wyniku modelu steruje istniejące pole `verbosity` (`quiet`, `normal`, `verbose`); szczegółowość podglądu nie zależy od `verbosity`.

**Kanały istniejące (podstawa).** Dziennik aktywności `activity.jsonl` i `activity.md`, pulpit `session.json`, tablica zadań `tasks.md`, zasoby `danaco://…`, powiadomienia `notifications/progress` i dziennik do klienta, `preview.json` agentów (zapis: usługa `danaco-agents-preview`, odczyt: aplikacja desktop), katalog wyników sesji.

**Kontrakt zdarzeń podglądu (propozycja, do uzgodnienia z zespołem aplikacji desktop).** Zdarzenie zawiera: `ts`, `tool` (nazwa po zbudowaniu), `family`, `kind` (`task`, `process`, `search`, `change`, `agent`, `vm`, `report`, `web`), `state` (`running`, `ok`, `error`, `stopped`), `target`, `summary`, `progress`, `diff_ref` (plik `.diff` w katalogu wyników albo zasób `danaco://diff/<id>`), `hits` (liczba trafień i pierwsze pozycje `plik:wiersz`), `task_ref` (powiązanie z zadaniem). Aplikacja desktop wymaga odrębnej pracy; wdrożenie po stronie serwera bez niej daje wyłącznie dane.

Panele w kolumnie „Podgląd” tabel programów w sekcji „Pełna mapa narzędzi”:

| Panel w oknie klienta | Narzędzia zasilające |
|---|---|
| Plan i zadania: lista na żywo, pasek postępu, skreślanie wykonanych punktów (status `completed` → przekreślenie), zależności | `Task*`, `Status` |
| Procesy: polecenia pierwszoplanowe i w tle, kod wyjścia, ostatnie wiersze, czas, powiązanie z zadaniem | `Bash`, `Jobs`, `Monitor`, `PowerShell`, `Status` |
| Stały podgląd wyszukiwania: ostatnie zestawy trafień (wzorzec, ścieżka, liczba, pierwsze `plik:wiersz`), odświeżany po każdym wywołaniu | `SearchContent`, `SearchFile`, `SearchCode` |
| Git i diff: stan repozytorium oraz diff (unified) każdej zmiany pliku | `Edit`, `Write`, `NotebookEdit`, `Git*` |
| Agenci: stan, ostatni krok, czas, koszt | `Agent*`, `Status` |
| Maszyny wirtualne: zrzut ekranu, arkusz podglądu, adres podglądu, stan sesji | `Vm*` (`Screenshot`, `Sheet`, `Preview`, `Status`) |
| Dostęp do sieci: adresy, źródła, wyniki wyszukiwania | `Fetch`, `SearchWeb` |
| Pulpit sesji i raport | `Status`, `Report` |
| Verbose: pełna koperta wyniku w oknie klienta | wszystkie narzędzia (nie powtarzano w kolumnie „Podgląd”) |

### Zasady odczytu tabel

- **Nazwa w programie** — nazwa deklarowana w manifeście; w nawiasie dotychczasowa nazwa narzędzia (dla stanu „zbudowane”).
- **Nazwa po build** — pełna nazwa w sesji `mcp__Danaco__<X>` (w tabelach podano człon `<X>`; przedrostek jest stały).
- **Status** — „zbudowane”: funkcja istnieje w obecnym kodzie i zmienia się wyłącznie nazwa (oraz zmiany wskazane w opisie); „do zbudowania”: narzędzie nowe.
- Parametry wejścia pozostają bez zmian (sekcja „Zakazy w nazwie narzędzia”, zakaz zmiany nazw pól wejścia), o ile opis nie wskazuje inaczej.

### Program Danaco Shell (`shell/`)

| Lp | Nazwa w programie | Nazwa po build | Status | Funkcja | Podgląd |
|---|---|---|---|---|---|
| 1 | Bash (`danaco_shell`) | `Bash` | zbudowane — wymaga zmiany zachowania | Wykonuje polecenie bash na hoście sesji (parametry m.in. `command`, `cwd`, `timeout_s`, `stdin`, `env`, `output`, `output_filter`, `progress_regex`, `notify`). **Wiążące ograniczenie projektowe: pierwszy plan wyłącznie do 3 s** (niżej) | Procesy |
| 2 | Jobs (`danaco_shell_job`) | `Jobs` | zbudowane | Zarządza procesami w tle: `status`, `output` (przyrostowo z `cursor`), `stop` (sygnał, zwłoka), `list`, `rerun`, `purge`, `wait_any`; oczekiwanie na wiersz (`wait_for`) lub zdarzenie (`until`) | Procesy |
| 3 | Monitor | `Monitor` | do zbudowania | Obserwuje proces w tle lub plik i zwraca zdarzenia (wiersze zgodne z wyrażeniem regularnym, zmiana stanu, postęp) bez blokowania; zasila panel procesów | Procesy |
| 4 | PowerShell | `PowerShell` | do zbudowania | Wykonuje polecenia PowerShell z tym samym modelem 3 s i tła co `Bash`; wymaga powłoki `pwsh` na hoście (ryzyko: PowerShell na hoście Linux) | Procesy |

**Wiążące ograniczenie projektowe programu Shell (ustalenie zlecenia o regule 3 s).** Front (`Bash`, `PowerShell`) wykonuje na pierwszym planie wyłącznie polecenia, które kończą się w ciągu 3 sekund. Każde polecenie trwające dłużej jest **wymuszone w tło** jako proces monitorowany; wywołanie wraca wtedy natychmiast z identyfikatorem zadania (`job-N`), dotychczasowym wyjściem i wskazaniem narzędzi `Jobs` oraz `Monitor`. Skutki wiążące dla projektu:

1. Granica 3 s jest stała dla frontu; nie podlega zwiększeniu parametrem wywołania. `timeout_s` dotyczy całkowitego czasu zadania, a nie frontu. Tryb `background=true` pozostaje (natychmiastowe wydzielenie).
2. Przejście do tła nie przerywa procesu: proces jest uruchamiany od początku we własnej grupie procesów pod nadzorem; po 3 s serwer przekazuje go pod zarządzanie zadaniami. Zakończenie wywołuje powiadomienie (istniejące `notify`: `exit`, `error`, `none`).
3. Zarządzanie procesami w tle odbywa się wyłącznie przez `Jobs`; obserwacja strumieniowa przez `Monitor`. Rezultaty procesów trafiają do panelu procesów niezależnie od kanału wyniku.
4. Katalog roboczy zapamiętany między wywołaniami (`cwd`) i zmiany środowiska są zapamiętywane wyłącznie dla poleceń zakończonych na pierwszym planie; polecenie przeniesione w tło nie zmienia stanu sesji powłoki.
5. Polecenia interaktywne (wymagające terminala) nie są obsługiwane; dane wejściowe wyłącznie przez `stdin` lub `stdin_file`.
6. Opcja wyłączająca pierwszy plan (obecna `DCC_TOOLS_SHELL_FOREGROUND=0`) staje się zbędna; jej odpowiednik w nowej konwencji zmiennych jest wycofywany (sekcja „Zmienne, których semantyka zmienia się wraz z przebudową”).
7. Konsekwencje dla agenta: łańcuchy poleceń zależnych od wyniku dłuższego kroku wymagają `Jobs` (`wait_for`, `wait_any`) lub `Monitor`. Ryzyka (reguła 3 sekund w Bash): zwiększenie liczby wywołań, wyścigi w skryptach zakładających zakończenie przed następnym krokiem; wymagana aktualizacja skilla i wskazówek w opisie narzędzia.

### Program Danaco Files (`files/`)

| Lp | Nazwa w programie | Nazwa po build | Status | Funkcja | Podgląd |
|---|---|---|---|---|---|
| 5 | Read (`danaco_read`) | `Read` | zbudowane | Czyta plik tekstowy, obraz, PDF i notatnik; zakresy (`offset`, `limit`, `ranges`, `tail`, `around`), wiele plików (`paths`), zarys (`syntax`), etag i „bez zmian”; odczyt rejestrowany dla kontroli zmian | — |
| 6 | Write (`danaco_write`) | `Write` | zbudowane | Zapis atomowy pliku (tryby `create`, `overwrite`, `append`, `prepend`), `dry_run`, `diff`, kontrola składni (`validate`), kopia (`backup`), kodowania; **zasila diff każdej zmiany** | Git i diff |
| 7 | Edit (`danaco_edit`) | `Edit` | zbudowane | Edycja przez zastąpienie (także wyrażenia regularne, zakresy wierszy, wstawianie względem kotwicy, `undo`, `expected_count`, wsad `edits`); **zasila diff każdej zmiany** | Git i diff |
| 8 | NotebookEdit (`danaco_notebook_edit`) | `NotebookEdit` | zbudowane | Odczyt i zmiana notatników `.ipynb` (komórki: `replace`, `insert`, `delete`, `move`, `copy`, `clear_outputs`, `normalize`, `export`, `ops`) | Git i diff |
| 9 | Stat (`danaco_stat`) | `Stat` | zbudowane | Metadane wielu ścieżek (rodzaj, rozmiar, czas, suma kontrolna), kontrola `known` | — |
| 10 | Search File (`danaco_glob`) | `SearchFile` | zbudowane | Wyszukuje pliki po nazwie i wzorcu (`pattern`, `path`), stronicowanie `cursor`, rozmiary | Stały podgląd wyszukiwania |
| 11 | Search Content (`danaco_grep`) | `SearchContent` | zbudowane | Wyszukuje w treści plików (wyrażenia regularne, `output_mode`, kontekst `-A`/`-B`/`-C`, `glob`, `cursor`); **zasila stały podgląd grep** (zdarzenie `search` z `hits`) | Stały podgląd wyszukiwania |

### Program Danaco Web (`web/`)

| Lp | Nazwa w programie | Nazwa po build | Status | Funkcja | Podgląd |
|---|---|---|---|---|---|
| 12 | Fetch (`danaco_web_fetch`) | `Fetch` | zbudowane | Pobiera stronę lub dane spod adresu http/https; wynik jako markdown, tekst, nagłówki, odnośniki, metadane lub tabele; kontrola adresów (`ssrf_blocked`), cache, `find`, `json_path`, `section` | Dostęp do sieci |
| 13 | Search Web | `SearchWeb` | do zbudowania | Wyszukiwanie w sieci (zapytanie → lista wyników z tytułem, adresem i fragmentem); wymaga wskazania dostawcy wyszukiwania oraz zgodności z polityką danych (ryzyko: dane wychodzące SearchWeb); dotychczas `danaco_web_search` nie istnieje | Dostęp do sieci |

### Program Danaco Tasks (`tasks/`)

| Lp | Nazwa w programie | Nazwa po build | Status | Funkcja | Podgląd |
|---|---|---|---|---|---|
| 14 | Task Create (`danaco_task_create`) | `TaskCreate` | zbudowane | Tworzy zadanie lub wsad do 200 zadań: zależności (`blockedBy`, `blocks`), priorytet, tagi, `activeForm`, `done_when`, `due`, `progress`; wsad atomowy, wykrywanie cykli | Plan i zadania |
| 15 | Task Get (`danaco_task_get`) | `TaskGet` | zbudowane | Zwraca kartę zadania: pola, opis, blokady, historia zmian (`history`, `since_rev`) | Plan i zadania |
| 16 | Task List (`danaco_task_list`) | `TaskList` | zbudowane | Wykaz zadań z filtrami; widoki `list`, `summary`, `board`, `tree`, `timeline`; `ready`, `overdue`, `changed_since`, stronicowanie | Plan i zadania |
| 17 | Task Update (`danaco_task_update`) | `TaskUpdate` | zbudowane | Zmienia status (także `deleted`), pola, tagi, zależności, postęp; kontrola rewizji (`expect_rev`); **status `completed` zasila skreślanie punktu w panelu** | Plan i zadania |

Propozycje rozszerzeń (bez zmiany nazw): powiązanie procesu z zadaniem przez pole `taskId` w `Bash`, `Jobs`, `Monitor` i `AgentStart` (panel planu i zadań pokazuje procesy pod zadaniem).

### Program Danaco Session (`session/`)

| Lp | Nazwa w programie | Nazwa po build | Status | Funkcja | Podgląd |
|---|---|---|---|---|---|
| 18 | Report (`danaco_report`) | `Report` | zbudowane | Składa raport sesji (wykonane, problemy, decyzje, następne) z dziennika aktywności i zadań; operacje `add`, `show`, `render`, `stats`, `config`, `activity`, `export` (md, html, json) | Pulpit sesji i raport |
| 19 | Status (`danaco_status`) | `Status` | zbudowane | Pulpit sesji w jednym wywołaniu: zadania, zadania powłoki w tle, agenci, ostatnie zdarzenia, katalog wyników, ostrzeżenia; tanie odpytywanie przez `unchanged_since`; **główne źródło danych paneli planu i zadań, procesów, agentów oraz pulpitu sesji i raportu** | Plan i zadania, Procesy, Agenci, Pulpit sesji i raport |

### Program Danaco Agents (`agents/`)

| Lp | Nazwa w programie | Nazwa po build | Status | Funkcja | Podgląd |
|---|---|---|---|---|---|
| 20 | Agent Start (`danaco_agent_start`) | `AgentStart` | zbudowane | Uruchamia agenta w tle (`task`, `type`, `role`, `model`, `effort`, `directory`, `max_turns`, `budget_usd`, `write_scope`, `worktree`, `notify`); limity i polityki z konfiguracji | Agenci |
| 21 | Agent Result (`danaco_agent_result`) | `AgentResult` | zbudowane | Stan i wynik agenta (`starting`, `working`, `ready`, `finished`, `error`, `stopped`), oczekiwanie `wait_s`, `full` | Agenci |
| 22 | Agent Send (`danaco_agent_send`) | `AgentSend` | zbudowane | Przesyła wiadomość działającemu agentowi lub wznawia zakończonego | Agenci |
| 23 | Agent Stop (`danaco_agent_stop`) | `AgentStop` | zbudowane | Kończy proces agenta z zachowaniem sesji do wznowienia | Agenci |
| 24 | Agent List (`danaco_agent_list`) | `AgentList` | zbudowane | Wykaz agentów sesji: numer, stan, cel, typ, model, czas, koszt, plik wyniku; `wait_s` | Agenci |

### Program Danaco Programs (`programs/`)

| Lp | Nazwa w programie | Nazwa po build | Status | Funkcja | Podgląd |
|---|---|---|---|---|---|
| 25 | Search Programs (`danaco_programs_search`) | `SearchPrograms` | zbudowane | Wyszukuje programy i skille katalogu według zadania (`query`, `category`, `kind`, `limit`) w obrębie przydziału | Stały podgląd wyszukiwania |
| 26 | Programs Catalog (`danaco_programs_catalog`) | `ProgramsCatalog` | zbudowane | Bez `category`: wykaz kategorii; z `category`: wszystkie programy kategorii | — |
| 27 | Programs Describe (`danaco_programs_describe`) | `ProgramsDescribe` | zbudowane | Karta programu i skill (`SKILL.md`); odczyt obowiązkowy przed pierwszym uruchomieniem programu w sesji | — |
| 28 | Programs Run (`danaco_programs_run`) | `ProgramsRun` | zbudowane | Wykonuje polecenie z programami katalogu na danaco-nexus, z przesyłaniem plików wejściowych i zwrotem wyników; kontrola przydziału | Procesy |
| 29 | Programs 3d (`danaco_programs_3d`) | `Programs3d` | zbudowane | Wykaz programów kategorii `3d` (pole `query` zawęża) | — |
| 30 | Programs Ai (`danaco_programs_ai`) | `ProgramsAi` | zbudowane | Wykaz programów kategorii `ai` | — |
| 31 | Programs Audio (`danaco_programs_audio`) | `ProgramsAudio` | zbudowane | Wykaz programów kategorii `audio` | — |
| 32 | Programs Code (`danaco_programs_code`) | `ProgramsCode` | zbudowane | Wykaz programów kategorii `code` | — |
| 33 | Programs Own (`danaco_programs_danaco`) | `ProgramsOwn` | zbudowane — nazwa wymaga decyzji | Wykaz programów kategorii `danaco` (własne narzędzia Danaco i polskie interfejsy publiczne); nazwa unika słowa „Danaco” (sekcja „Kategorie programów: `Programs3d`/`ProgramsAi` albo jedno `ProgramsCategory`”) | — |
| 34 | Programs Data (`danaco_programs_data`) | `ProgramsData` | zbudowane | Wykaz programów kategorii `data` | — |
| 35 | Programs Devops (`danaco_programs_devops`) | `ProgramsDevops` | zbudowane | Wykaz programów kategorii `devops` | — |
| 36 | Programs Diagnostics (`danaco_programs_diagnostics`) | `ProgramsDiagnostics` | zbudowane | Wykaz programów kategorii `diagnostics` | — |
| 37 | Programs Documents (`danaco_programs_documents`) | `ProgramsDocuments` | zbudowane | Wykaz programów kategorii `documents` | — |
| 38 | Programs Graphics (`danaco_programs_graphics`) | `ProgramsGraphics` | zbudowane | Wykaz programów kategorii `graphics` | — |
| 39 | Programs Images (`danaco_programs_images`) | `ProgramsImages` | zbudowane | Wykaz programów kategorii `images` | — |
| 40 | Programs Mobile (`danaco_programs_mobile`) | `ProgramsMobile` | zbudowane | Wykaz programów kategorii `mobile` | — |
| 41 | Programs Security (`danaco_programs_security`) | `ProgramsSecurity` | zbudowane | Wykaz programów kategorii `security` | — |
| 42 | Programs Tests (`danaco_programs_tests`) | `ProgramsTests` | zbudowane | Wykaz programów kategorii `tests` | — |
| 43 | Programs Video (`danaco_programs_video`) | `ProgramsVideo` | zbudowane | Wykaz programów kategorii `video` | — |
| 44 | Programs Web (`danaco_programs_web`) | `ProgramsWeb` | zbudowane | Wykaz programów kategorii `web` | — |

### Program Danaco Vm (`vm/`)

Dotychczasowe narzędzia maszyn wirtualnych miały krótkie nazwy (`info`, `start`, …) rozróżniane przedrostkiem serwera `danaco-vm-<pula>`. W jednym serwerze `Danaco` nazwy muszą być unikalne, dlatego nazwa = rodzina `Vm` + pula + operacja. Operacje realizuje polecenie `danaco-vm [--zadanie ID] <pula> <operacja>`; sesja jest jednorazowa, po `Stop` dane znikają.

**Wspólne.**

| Lp | Nazwa w programie | Nazwa po build | Status | Funkcja | Podgląd |
|---|---|---|---|---|---|
| 45 | Vm Catalog (`danaco_vm_catalog`) | `VmCatalog` | zbudowane (przeniesione z serwera programów) | Wykaz pul maszyn wirtualnych z `vms.json`; odczyt skilla maszyny przed wejściem na nią jest obowiązkowy | Maszyny wirtualne |

**Pula windows (Windows 11; `exec` = PowerShell w `C:\praca`).**

| Lp | Nazwa w programie | Nazwa po build | Status | Funkcja | Podgląd |
|---|---|---|---|---|---|
| 46 | Vm Windows Info (`info`) | `VmWindowsInfo` | zbudowane | Opis puli i skill maszyny (`include_skill`) | — |
| 47 | Vm Windows Status (`status`) | `VmWindowsStatus` | zbudowane | Stan strefy: gniazda, sesje, kolejka, wzorzec, wolne miejsce | Maszyny wirtualne |
| 48 | Vm Windows Start (`start`) | `VmWindowsStart` | zbudowane | Uruchamia sesję z czystego wzorca; oczekiwanie w kolejce (`wait_s`) | Maszyny wirtualne |
| 49 | Vm Windows Stop (`stop`) | `VmWindowsStop` | zbudowane | Kończy sesję; maszyna i dane znikają | Maszyny wirtualne |
| 50 | Vm Windows Exec (`exec`) | `VmWindowsExec` | zbudowane | Polecenie PowerShell w maszynie (opcja `desktop` — okno sesji pulpitu); kod wyjścia i wyjście | Procesy |
| 51 | Vm Windows Upload (`upload`) | `VmWindowsUpload` | zbudowane | Wysyła katalog serwera do katalogu pracy maszyny | — |
| 52 | Vm Windows Get (`get`) | `VmWindowsGet` | zbudowane | Pobiera pliki z maszyny (przed `Stop`) | — |
| 53 | Vm Windows Screenshot (`screenshot`) | `VmWindowsScreenshot` | zbudowane | Zrzut ekranu 1280×800 do pliku PNG i jako obraz | Maszyny wirtualne |
| 54 | Vm Windows Input (`input`) | `VmWindowsInput` | zbudowane | Mysz i klawiatura (do 50 akcji) | Maszyny wirtualne |

**Pula android (Android 15; `exec` = powłoka urządzenia).**

| Lp | Nazwa w programie | Nazwa po build | Status | Funkcja | Podgląd |
|---|---|---|---|---|---|
| 55 | Vm Android Info (`info`) | `VmAndroidInfo` | zbudowane | Opis puli i skill | — |
| 56 | Vm Android Status (`status`) | `VmAndroidStatus` | zbudowane | Stan strefy | Maszyny wirtualne |
| 57 | Vm Android Start (`start`) | `VmAndroidStart` | zbudowane | Start sesji; profil `phone` lub `tablet` | Maszyny wirtualne |
| 58 | Vm Android Stop (`stop`) | `VmAndroidStop` | zbudowane | Koniec sesji | Maszyny wirtualne |
| 59 | Vm Android Exec (`exec`) | `VmAndroidExec` | zbudowane | Polecenie w powłoce urządzenia (root) | Procesy |
| 60 | Vm Android Upload (`upload`) | `VmAndroidUpload` | zbudowane | Wysyłanie plików (w tym APK, AAB) | — |
| 61 | Vm Android Get (`get`) | `VmAndroidGet` | zbudowane | Pobieranie plików | — |
| 62 | Vm Android Screenshot (`screenshot`) | `VmAndroidScreenshot` | zbudowane | Zrzut ekranu | Maszyny wirtualne |
| 63 | Vm Android Input (`input`) | `VmAndroidInput` | zbudowane | Dotyk, przesunięcie, tekst ASCII, klawisze | Maszyny wirtualne |
| 64 | Vm Android Install (`install`) | `VmAndroidInstall` | zbudowane | Instalacja APK lub AAB | — |
| 65 | Vm Android Run (`run`) | `VmAndroidRun` | zbudowane | Uruchomienie zainstalowanej aplikacji | Maszyny wirtualne |
| 66 | Vm Android Ui (`ui`) | `VmAndroidUi` | zbudowane | Drzewo elementów interfejsu ze współrzędnymi | Maszyny wirtualne |
| 67 | Vm Android Logcat (`logcat`) | `VmAndroidLogcat` | zbudowane | Dziennik logcat i bufor awarii | Procesy |

**Pula linux (Debian 13, bez grafiki; `exec` = bash w `/home/danaco/praca`).**

| Lp | Nazwa w programie | Nazwa po build | Status | Funkcja | Podgląd |
|---|---|---|---|---|---|
| 68 | Vm Linux Info (`info`) | `VmLinuxInfo` | zbudowane | Opis puli i skill | — |
| 69 | Vm Linux Status (`status`) | `VmLinuxStatus` | zbudowane | Stan strefy | Maszyny wirtualne |
| 70 | Vm Linux Start (`start`) | `VmLinuxStart` | zbudowane | Start sesji | Maszyny wirtualne |
| 71 | Vm Linux Stop (`stop`) | `VmLinuxStop` | zbudowane | Koniec sesji | Maszyny wirtualne |
| 72 | Vm Linux Exec (`exec`) | `VmLinuxExec` | zbudowane | Polecenie bash w maszynie | Procesy |
| 73 | Vm Linux Upload (`upload`) | `VmLinuxUpload` | zbudowane | Wysyłanie plików | — |
| 74 | Vm Linux Get (`get`) | `VmLinuxGet` | zbudowane | Pobieranie plików | — |

**Pula design-studio (sandbox projektowy; `exec` = bash w `/praca`).**

| Lp | Nazwa w programie | Nazwa po build | Status | Funkcja | Podgląd |
|---|---|---|---|---|---|
| 75 | Vm Design Studio Info (`info`) | `VmDesignStudioInfo` | zbudowane | Opis puli i skill | — |
| 76 | Vm Design Studio Status (`status`) | `VmDesignStudioStatus` | zbudowane | Stan strefy | Maszyny wirtualne |
| 77 | Vm Design Studio Start (`start`) | `VmDesignStudioStart` | zbudowane | Start sandboxa; wymaga profilu (`graphics`, `web`, `3d`, `animation`, `video`) i katalogu projektu | Maszyny wirtualne |
| 78 | Vm Design Studio Stop (`stop`) | `VmDesignStudioStop` | zbudowane | Koniec sesji | Maszyny wirtualne |
| 79 | Vm Design Studio Exec (`exec`) | `VmDesignStudioExec` | zbudowane | Polecenie bash w sandboxie | Procesy |
| 80 | Vm Design Studio Upload (`upload`) | `VmDesignStudioUpload` | zbudowane | Wysyłanie plików | — |
| 81 | Vm Design Studio Get (`get`) | `VmDesignStudioGet` | zbudowane | Pobieranie plików (wymaga obejrzenia arkusza) | — |
| 82 | Vm Design Studio Screenshot (`screenshot`) | `VmDesignStudioScreenshot` | zbudowane | Zrzut ekranu | Maszyny wirtualne |
| 83 | Vm Design Studio Input (`input`) | `VmDesignStudioInput` | zbudowane | Mysz i klawiatura | Maszyny wirtualne |
| 84 | Vm Design Studio Sheet (`sheet`) | `VmDesignStudioSheet` | zbudowane | Arkusz podglądu profilu (PNG lub stan JSON) | Maszyny wirtualne |
| 85 | Vm Design Studio Render (`render`) | `VmDesignStudioRender` | zbudowane | Render finalny poza gniazdem: zlecenie, lista, anulowanie, odbiór | Maszyny wirtualne |
| 86 | Vm Design Studio Preview (`preview`) | `VmDesignStudioPreview` | zbudowane | Tunel SSH i adres noVNC podglądu | Maszyny wirtualne |
| 87 | Vm Design Studio Profile (`profile`) | `VmDesignStudioProfile` | zbudowane | Zmiana narzędzia głównego sandboxa w obrębie rodzaju | Maszyny wirtualne |

### Programy nowe: Cron, Lsp

| Lp | Program (katalog) | Nazwa w programie | Nazwa po build | Status | Funkcja | Podgląd |
|---|---|---|---|---|---|---|
| 88 | Danaco Cron (`cron/`) | Cron Create | `CronCreate` | do zbudowania | Tworzy zadanie cykliczne: harmonogram (wyrażenie cron albo interwał), akcja (komunikat do sesji, `AgentStart`, zadanie `Bash`), limit uruchomień, trwałość w magazynie sesji lub konta | Plan i zadania, Procesy |
| 89 | Danaco Cron (`cron/`) | Cron List | `CronList` | do zbudowania | Wykaz zadań cyklicznych: identyfikator, harmonogram, następne i ostatnie uruchomienie, stan | Plan i zadania |
| 90 | Danaco Cron (`cron/`) | Cron Delete | `CronDelete` | do zbudowania | Usuwa zadanie cykliczne po identyfikatorze | Plan i zadania |
| 91 | Danaco Lsp (`lsp/`) | Lsp | `Lsp` | do zbudowania | Operacje serwerów języków: definicja, referencje, hover, symbole dokumentu i obszaru, implementacje, diagnostyka; wybór serwera po rozszerzeniu pliku | Stały podgląd wyszukiwania |
| 92 | Danaco Lsp (`lsp/`) | Search Code | `SearchCode` | do zbudowania | Wyszukiwanie symboli i użyć w kodzie na podstawie indeksu serwerów języków (nazwa, rodzaj, ścieżka); zasila panel wyszukiwania | Stały podgląd wyszukiwania |

### Program propozycji: Git

| Lp | Program (katalog) | Nazwa w programie | Nazwa po build | Status | Funkcja | Podgląd |
|---|---|---|---|---|---|---|
| 93 | Danaco Git (`git/`) | Git Status | `GitStatus` | do zbudowania (propozycja) | Stan repozytorium: gałąź, zmiany indeksowane i nieindeksowane, pliki nieśledzone | Git i diff |
| 94 | Danaco Git (`git/`) | Git Diff | `GitDiff` | do zbudowania (propozycja) | Diff (unified, stat) zmian: roboczych, indeksowanych, między rewizjami; zasila panel diff | Git i diff |
| 95 | Danaco Git (`git/`) | Git Log | `GitLog` | do zbudowania (propozycja) | Historia rewizji z filtrami (ścieżka, autor, zakres) | Git i diff |
| 96 | Danaco Git (`git/`) | Git Show | `GitShow` | do zbudowania (propozycja) | Zawartość rewizji (metadane i diff) | Git i diff |
| 97 | Danaco Git (`git/`) | Git Commit | `GitCommit` | do zbudowania (propozycja, faza zapisu) | Tworzy rewizję zgodnie z konwencją wiadomości i stopką autorstwa; odmawia operacji zakazanych polityką repozytoriów | Git i diff |
| 98 | Danaco Git (`git/`) | Git Branch | `GitBranch` | do zbudowania (propozycja, faza zapisu) | Wykaz, utworzenie i przełączenie gałęzi; bez usuwania gałęzi z niescalonymi zmianami | Git i diff |

(Numeracja Lp jest ciągła: 98 pozycji. Kolejność tabel w sekcjach od „Program Danaco Shell” do „Program propozycji: Git” jest tematyczna; numery 1–4 odpowiadają programowi `shell`, 5–11 — `files`, itd.)

### Podsumowanie liczbowe

| Program (dev) | Zbudowane | Do zbudowania | Razem |
|---|---|---|---|
| shell | 2 (`Bash`, `Jobs`) | 2 (`Monitor`, `PowerShell`) | 4 |
| files | 7 | 0 | 7 |
| web | 1 | 1 (`SearchWeb`) | 2 |
| tasks | 4 | 0 | 4 |
| session | 2 | 0 | 2 |
| agents | 5 | 0 | 5 |
| programs | 20 (4 stałe + 16 kategorii) | 0 | 20 |
| vm | 43 (`VmCatalog` + 42 narzędzia pul) | 0 | 43 |
| cron | 0 | 3 | 3 |
| lsp | 0 | 2 (`Lsp`, `SearchCode`) | 2 |
| git | 0 | 6 | 6 |
| **Razem** | **84** | **14** (8 z ustaleń + 6 propozycji `Git*`) | **98** |

Weryfikacja zgodności z obecnym stanem: serwer `danaco-programs-mcp` (21: 5 stałych + 16 kategorii) → 20 w `programs` + `VmCatalog` w `vm`; `danaco-agents-mcp` 5; `danaco-files-mcp` 7; `danaco-shell-mcp` 2; `danaco-web-mcp` 1; `danaco-tasks-mcp` 6 (4 zadania → `tasks`, 2 → `session`); serwery maszyn: 9 + 13 + 7 + 13 = 42. Suma 21 + 5 + 7 + 2 + 1 + 6 + 42 = 84.

### Zestawienie zastąpienia narzędzi natywnych silnika

Ustalenie zlecenia o zastąpieniu wszystkich narzędzi natywnych: wszystkie narzędzia natywne silnika mają zostać zastąpione narzędziami Danaco (liczba narzędzi rośnie). Zestawienie dotyczy narzędzi, które da się zastąpić zwykłym narzędziem MCP; lista natywnych narzędzi wymaga potwierdzenia na odpowiedzi `tools/list` silnika (sekcja „Odchylenia i ograniczenia rozpoznania”, odchylenie o braku listy natywnych narzędzi silnika).

| Narzędzie natywne silnika (nazwa robocza) | Zastąpienie w pakiecie `Danaco` | Uwagi |
|---|---|---|
| Bash | `Bash` | zachowanie wg sekcji „Program Danaco Shell” |
| BashOutput, KillShell (zarządzanie procesami w tle) | `Jobs` | |
| Read, Write, Edit, NotebookEdit | `Read`, `Write`, `Edit`, `NotebookEdit` | nazwy bez zmian; zmienia się przestrzeń nazw |
| Glob | `SearchFile` | |
| Grep | `SearchContent` | |
| WebFetch | `Fetch` | |
| WebSearch | `SearchWeb` | nowe |
| TodoWrite, TaskCreate, TaskGet, TaskList, TaskUpdate | `TaskCreate`, `TaskGet`, `TaskList`, `TaskUpdate` | |
| SendMessage | `AgentSend` | |
| CronCreate, CronList, CronDelete | `CronCreate`, `CronList`, `CronDelete` | nowe |
| Monitor | `Monitor` | nowe |
| LSP | `Lsp` | nowe |
| PowerShell | `PowerShell` | nowe |
| ListMcpResources, ReadMcpResource | do rozstrzygnięcia | zasoby `danaco://` są serwowane przez rdzeń; odczyt zasobów pozostaje po stronie silnika (sekcja „Prymitywy silnika — do rozstrzygnięcia / droga przez silnik”) |

---

## Zmienne środowiskowe

### Konwencja

Trzy formy tej samej zmiennej; żadna nie zawiera `DCC_`. Dozwolone są wyłącznie prefiksy `DANACO_CODE_CLI_` i `DANACO_`.

| Forma | Zapis | Zastosowanie |
|---|---|---|
| Pełna | `DANACO_CODE_CLI_<GRUPA>_<PODGRUPA>_<NAZWA>` | wyłącznie głowy grup (przełącznik grupy, np. `DANACO_CODE_CLI_TOOLS_SHELL_ENABLED`); decyzja Danaco Official z 11.11.2026 |
| Skrócona | `DANACO_<GRUPA>_<PODGRUPA>_<NAZWA>` | zmienne należące do grupy (bez członu `CODE_CLI`), np. `DANACO_TOOLS_SHELL_FOLLOW`; decyzja Danaco Official z 11.11.2026 |
| Alias | `DANACO_<NAZWA>` | wyłącznie singletony (zmienne o nazwie unikalnej w całym zbiorze) |

Zasady:

1. **Źródło prawdy.** Jeden rejestr zmiennych (`variables.json`, obecnie wskazany w `README.md` jako `/danaco-nexus/danaco-config/danaco-code-cli-config/variables/code-cli-variables.json`) zawiera dla każdej zmiennej pola `group`, `subgroup`, `name`, `singleton`; trzy formy są generowane mechanicznie. `GRUPA`, `PODGRUPA` i `NAZWA` składają się z członów `[A-Z0-9]` rozdzielonych `_`.
2. **Grupy.** Dla narzędzi: `TOOLS` z podgrupami `CORE`, `FILES`, `SHELL`, `WEB`, `TASKS`, `SESSION`, `PROGRAMS`, `VM`, `CRON`, `LSP`, `GIT`. Dla agentów w tle: `BACKGROUND_AGENT` (liczba pojedyncza, ujednolicenie z obecnym rozdwojeniem `BACKGROUND_AGENT_*` i `BACKGROUND_AGENTS_*`) oraz `MAIN_AGENT`. Dla środowiska uruchomieniowego: `RUNTIME` (podgrupy `CORE`, `PROGRAMS`, `AGENTS`). Dla znaczników protokołu: `PROTOCOL` (podgrupa `HOOK`).
3. **Alias tylko dla singletonów.** Alias `DANACO_<NAZWA>` jest dozwolony, gdy `NAZWA` jest unikalna w całym rejestrze. Kontrola unikalności aliasów jest częścią testu `test_env_forms`.
4. **Pierwszeństwo przy jednoczesnym ustawieniu kilku form** (wartości różne): pełna, następnie długa-skrócona, następnie alias; konflikt wartości zapisuje ostrzeżenie w dzienniku bezpieczeństwa (bez wartości), zgodnie z obecnym mechanizmem.
5. **Hierarchia ustawień** pozostaje bez zmian co do zasady: pole wywołania → zmienna podgrupy narzędzia (`…_TOOLS_<PROGRAM>_…`) → zmienna `…_TOOLS_CORE_…` → wartość domyślna z kodu.
6. **Głowy grup.** `DANACO_CODE_CLI_TOOLS_<PODGRUPA>_ENABLED` (domyślnie `1`; `0` wyłącza program w montażu). Dla nowych programów: `…_TOOLS_SESSION_ENABLED`, `…_TOOLS_PROGRAMS_ENABLED`, `…_TOOLS_VM_ENABLED`, `…_TOOLS_CRON_ENABLED`, `…_TOOLS_LSP_ENABLED`, `…_TOOLS_GIT_ENABLED`, `…_TOOLS_AGENTS_ENABLED`.
7. **Znaczniki protokołu** `[DCC_*_AGENT]` podlegają tej samej konwencji (sekcja „Znaczniki protokołu `[DCC_*_AGENT]`”).
8. **Zmienne wrażliwe.** Reguła blokowania zmiennych niosących poświadczenia (`TOKEN`, `SECRET`, `PASSWORD`, `API_KEY`, `AUTH`) nie zmienia się; dopasowanie członów dotyczy wszystkich trzech form.

### Tabela przykładów mapowania `DCC_*` → trzy formy

Nazwy zmiennych pochodzą z rozpoznania kodu (`mcp_core`, `cache`, `mcp_guard`, `danaco-shell-mcp`, `web_http`, `tasks_store`, `background_agents`, `danaco-agents-mcp`). „—” oznacza brak aliasu (zmienna nie jest singletonem).

| Obecna zmienna | Grupa / podgrupa / nazwa | Forma pełna | Forma długa-skrócona | Alias |
|---|---|---|---|---|
| `DCC_TOOLS_CORE_RESULT_MAX_CHARS` | TOOLS / CORE / RESULT_MAX_CHARS | `DANACO_CODE_CLI_TOOLS_CORE_RESULT_MAX_CHARS` | `DANACO_TOOLS_CORE_RESULT_MAX_CHARS` | — |
| `DCC_TOOLS_CORE_STRUCTURED_OUTPUT` | TOOLS / CORE / STRUCTURED_OUTPUT | `DANACO_CODE_CLI_TOOLS_CORE_STRUCTURED_OUTPUT` | `DANACO_TOOLS_CORE_STRUCTURED_OUTPUT` | `DANACO_STRUCTURED_OUTPUT` |
| `DCC_TOOLS_CORE_SCHEMA_LEVEL` | TOOLS / CORE / SCHEMA_LEVEL | `DANACO_CODE_CLI_TOOLS_CORE_SCHEMA_LEVEL` | `DANACO_TOOLS_CORE_SCHEMA_LEVEL` | `DANACO_SCHEMA_LEVEL` |
| `DCC_TOOLS_CORE_CACHE_DIR` | TOOLS / CORE / CACHE_DIR | `DANACO_CODE_CLI_TOOLS_CORE_CACHE_DIR` | `DANACO_TOOLS_CORE_CACHE_DIR` | `DANACO_CACHE_DIR` |
| `DCC_TOOLS_CORE_RESULTS_DIR` | TOOLS / CORE / RESULTS_DIR | `DANACO_CODE_CLI_TOOLS_CORE_RESULTS_DIR` | `DANACO_TOOLS_CORE_RESULTS_DIR` | `DANACO_RESULTS_DIR` |
| `DCC_TOOLS_CORE_GUARDS_DIR` | TOOLS / CORE / GUARDS_DIR | `DANACO_CODE_CLI_TOOLS_CORE_GUARDS_DIR` | `DANACO_TOOLS_CORE_GUARDS_DIR` | `DANACO_GUARDS_DIR` |
| `DCC_TOOLS_CORE_ACTIVITY_LEVEL` | TOOLS / CORE / ACTIVITY_LEVEL | `DANACO_CODE_CLI_TOOLS_CORE_ACTIVITY_LEVEL` | `DANACO_TOOLS_CORE_ACTIVITY_LEVEL` | `DANACO_ACTIVITY_LEVEL` |
| `DCC_TOOLS_CORE_PROGRESS_INTERVAL_MS` | TOOLS / CORE / PROGRESS_INTERVAL_MS | `DANACO_CODE_CLI_TOOLS_CORE_PROGRESS_INTERVAL_MS` | `DANACO_TOOLS_CORE_PROGRESS_INTERVAL_MS` | — |
| `DANACO_CODE_CLI_TOOLS_FILES_ENABLED` (już pełna) | TOOLS / FILES / ENABLED | `DANACO_CODE_CLI_TOOLS_FILES_ENABLED` | `DANACO_TOOLS_FILES_ENABLED` | — |
| `DCC_TOOLS_FILES_PATHS_PROTECTED` | TOOLS / FILES / PATHS_PROTECTED | `DANACO_CODE_CLI_TOOLS_FILES_PATHS_PROTECTED` | `DANACO_TOOLS_FILES_PATHS_PROTECTED` | `DANACO_PATHS_PROTECTED` |
| `DCC_TOOLS_FILES_GREP_BACKEND` | TOOLS / FILES / GREP_BACKEND | `DANACO_CODE_CLI_TOOLS_FILES_GREP_BACKEND` (nazwa do zmiany na `SEARCH_CONTENT_BACKEND` po zmianie narzędzia) | `DANACO_TOOLS_FILES_GREP_BACKEND` | — |
| `DCC_TOOLS_SHELL_JOBS_NOTIFY` | TOOLS / SHELL / JOBS_NOTIFY | `DANACO_CODE_CLI_TOOLS_SHELL_JOBS_NOTIFY` | `DANACO_TOOLS_SHELL_JOBS_NOTIFY` | — |
| `DCC_TOOLS_SHELL_PROGRESS_REGEX` | TOOLS / SHELL / PROGRESS_REGEX | `DANACO_CODE_CLI_TOOLS_SHELL_PROGRESS_REGEX` | `DANACO_TOOLS_SHELL_PROGRESS_REGEX` | — |
| `DCC_TOOLS_WEB_FETCH_USER_AGENT` | TOOLS / WEB / FETCH_USER_AGENT | `DANACO_CODE_CLI_TOOLS_WEB_FETCH_USER_AGENT` | `DANACO_TOOLS_WEB_FETCH_USER_AGENT` | — |
| `DCC_TOOLS_WEB_HOSTS_DENIED` | TOOLS / WEB / HOSTS_DENIED | `DANACO_CODE_CLI_TOOLS_WEB_HOSTS_DENIED` | `DANACO_TOOLS_WEB_HOSTS_DENIED` | — |
| `DCC_TOOLS_TASKS_DIR` | TOOLS / TASKS / DIR | `DANACO_CODE_CLI_TOOLS_TASKS_DIR` | `DANACO_TOOLS_TASKS_DIR` | — |
| `DCC_BACKGROUND_AGENT_BUDGET_MAX_USD` | BACKGROUND_AGENT / BUDGET / MAX_USD | `DANACO_CODE_CLI_BACKGROUND_AGENT_BUDGET_MAX_USD` | `DANACO_BACKGROUND_AGENT_BUDGET_MAX_USD` | — |
| `DCC_BACKGROUND_AGENT_TURNS_MAX` | BACKGROUND_AGENT / TURNS / MAX | `DANACO_CODE_CLI_BACKGROUND_AGENT_TURNS_MAX` | `DANACO_BACKGROUND_AGENT_TURNS_MAX` | — |
| `DCC_BACKGROUND_AGENTS_RUNNING_LIMIT` | BACKGROUND_AGENT / RUNNING / LIMIT (ujednolicenie liczby pojedynczej) | `DANACO_CODE_CLI_BACKGROUND_AGENT_RUNNING_LIMIT` | `DANACO_BACKGROUND_AGENT_RUNNING_LIMIT` | — |
| `DCC_BACKGROUND_AGENTS_NOTIFY` | BACKGROUND_AGENT / NOTIFY (bez podgrupy) | `DANACO_CODE_CLI_BACKGROUND_AGENT_NOTIFY` | `DANACO_BACKGROUND_AGENT_NOTIFY` | — |
| `DCC_MAIN_AGENT_BACKGROUND_TOOLS_ALLOWED` | MAIN_AGENT / BACKGROUND_TOOLS / ALLOWED | `DANACO_CODE_CLI_MAIN_AGENT_BACKGROUND_TOOLS_ALLOWED` | `DANACO_MAIN_AGENT_BACKGROUND_TOOLS_ALLOWED` | — |
| `DCC_WORKFLOW_ORCHESTRATOR_TOOLS` | WORKFLOW / ORCHESTRATOR / TOOLS | `DANACO_CODE_CLI_WORKFLOW_ORCHESTRATOR_TOOLS` | `DANACO_WORKFLOW_ORCHESTRATOR_TOOLS` | — |
| `DANACO_SESSION` (katalog sesji) | RUNTIME / CORE / SESSION | `DANACO_CODE_CLI_RUNTIME_CORE_SESSION` | `DANACO_RUNTIME_CORE_SESSION` | `DANACO_SESSION` |
| `DANACO_CODE_CLI_SESSION_ID` (UUID sesji) | RUNTIME / CORE / SESSION_ID | `DANACO_CODE_CLI_RUNTIME_CORE_SESSION_ID` | `DANACO_RUNTIME_CORE_SESSION_ID` | `DANACO_SESSION_ID` |
| `DANACO_ACCOUNT` | RUNTIME / CORE / ACCOUNT | `DANACO_CODE_CLI_RUNTIME_CORE_ACCOUNT` | `DANACO_RUNTIME_CORE_ACCOUNT` | `DANACO_ACCOUNT` |
| `DANACO_CONFIG_ROOT` | RUNTIME / CORE / CONFIG_ROOT | `DANACO_CODE_CLI_RUNTIME_CORE_CONFIG_ROOT` | `DANACO_RUNTIME_CORE_CONFIG_ROOT` | `DANACO_CONFIG_ROOT` |
| `DANACO_ASSIGNMENT` | RUNTIME / PROGRAMS / ASSIGNMENT | `DANACO_CODE_CLI_RUNTIME_PROGRAMS_ASSIGNMENT` | `DANACO_RUNTIME_PROGRAMS_ASSIGNMENT` | `DANACO_ASSIGNMENT` |
| `DANACO_CATALOG` | RUNTIME / PROGRAMS / CATALOG | `DANACO_CODE_CLI_RUNTIME_PROGRAMS_CATALOG` | `DANACO_RUNTIME_PROGRAMS_CATALOG` | `DANACO_CATALOG` |
| `DANACO_PROGRAMS_MODE` | RUNTIME / PROGRAMS / MODE | `DANACO_CODE_CLI_RUNTIME_PROGRAMS_MODE` | `DANACO_RUNTIME_PROGRAMS_MODE` | `DANACO_PROGRAMS_MODE` |
| `DANACO_WRITE_SCOPE` | RUNTIME / AGENTS / WRITE_SCOPE | `DANACO_CODE_CLI_RUNTIME_AGENTS_WRITE_SCOPE` | `DANACO_RUNTIME_AGENTS_WRITE_SCOPE` | `DANACO_WRITE_SCOPE` |
| `DANACO_SUBAGENT_CHANNEL_KEY` | RUNTIME / AGENTS / SUBAGENT_CHANNEL_KEY | `DANACO_CODE_CLI_RUNTIME_AGENTS_SUBAGENT_CHANNEL_KEY` | `DANACO_RUNTIME_AGENTS_SUBAGENT_CHANNEL_KEY` | `DANACO_SUBAGENT_CHANNEL_KEY` |

Uwagi do tabeli:

- Aliasy w wierszach „TOOLS / CORE” są **propozycją** wyłącznie dla nazw, które po przeglądzie rejestru okażą się unikalne; test `test_env_forms` odrzuca alias, który występuje więcej niż raz.
- Zmienne `DANACO_SESSION`, `DANACO_ACCOUNT`, `DANACO_CONFIG_ROOT`, `DANACO_ASSIGNMENT`, `DANACO_CATALOG`, `DANACO_PROGRAMS_MODE`, `DANACO_WRITE_SCOPE` są już dziś w postaci aliasu (prefiks `DANACO_`); przebudowa dodaje im formę pełną i długą-skróconą bez usuwania aliasu.
- `DANACO_CODE_CLI_SESSION_ID` jest dziś w postaci pełnej bez grupy `RUNTIME`; wyrównanie do układu grupa/podgrupa/nazwa wymaga zmiany zapisu u odbiorców (programy odczytujące identyfikator sesji, w tym `danaco-session-title` i `danaco-session-takeover`).

### Znaczniki protokołu `[DCC_*_AGENT]`

Znaczniki wstrzykiwane przez hooki do kontekstu agenta (zaobserwowane: `[DCC_SESSION_AGENT]`, `[DCC_ACCESS_AGENT]`, `[DCC_GATE_AGENT]`, `[DCC_WORK_AGENT]`) mają tę samą trzyformową konwencję: grupa `PROTOCOL`, podgrupa `HOOK`, nazwa `<ZNACZNIK>_AGENT`. Znacznik jest singletonem, więc alias jest dozwolony.

| Obecny znacznik | Forma pełna | Forma długa-skrócona | Alias |
|---|---|---|---|
| `[DCC_SESSION_AGENT]` | `[DANACO_CODE_CLI_PROTOCOL_HOOK_SESSION_AGENT]` | `[DANACO_PROTOCOL_HOOK_SESSION_AGENT]` | `[DANACO_SESSION_AGENT]` |
| `[DCC_ACCESS_AGENT]` | `[DANACO_CODE_CLI_PROTOCOL_HOOK_ACCESS_AGENT]` | `[DANACO_PROTOCOL_HOOK_ACCESS_AGENT]` | `[DANACO_ACCESS_AGENT]` |
| `[DCC_GATE_AGENT]` | `[DANACO_CODE_CLI_PROTOCOL_HOOK_GATE_AGENT]` | `[DANACO_PROTOCOL_HOOK_GATE_AGENT]` | `[DANACO_GATE_AGENT]` |
| `[DCC_WORK_AGENT]` | `[DANACO_CODE_CLI_PROTOCOL_HOOK_WORK_AGENT]` | `[DANACO_PROTOCOL_HOOK_WORK_AGENT]` | `[DANACO_WORK_AGENT]` |

Zalecenie: hooki emitują formę **alias** (najkrótszą, czytelną w oknie klienta); parsery agentów i skille rozpoznają wszystkie trzy formy. Wcześniejsza forma `[DCC_…]` zostaje usunięta bez okresu zgodności (sekcja „Decyzje do podjęcia i ryzyka”, ryzyko braku okresu zgodności zmiennych). Znaczniki nie są zmiennymi środowiskowymi; reguła dotyczy wyłącznie zapisu.

### Kontrola konwencji

1. `core/tests/test_env_forms`: każda zmienna rejestru ma trzy formy zgodne z wyrażeniem `^DANACO_(CODE_CLI_)?[A-Z0-9]+(_[A-Z0-9]+)+$`; brak `DCC_`; aliasy unikalne i wyłącznie dla singletonów.
2. Skan repozytorium (CI) odrzuca ciąg `DCC_` w kodzie, testach, dokumentach i konfiguracji.
3. `mcp_environment` przepuszcza wszystkie trzy formy zmiennych sterujących programów.

### Zmienne, których semantyka zmienia się wraz z przebudową

| Obecna zmienna | Zmiana |
|---|---|
| `DCC_TOOLS_SHELL_FOREGROUND` | Wycofana; reguła 3 s jest stała (sekcja „Program Danaco Shell”). Nowa zmienna progu (jeżeli Danaco Official dopuści konfigurowalność w górę) wymaga odrębnej decyzji — domyślnie brak. |
| `DCC_TOOLS_FILES_GREP_BACKEND` | Nazwa nawiązuje do dawnej nazwy narzędzia; po zmianie narzędzia na `SearchContent` zalecana nazwa `…_FILES_SEARCH_CONTENT_BACKEND`. |
| `DCC_TOOLS_CORE_READ_TOOL` | Odwołuje się do nazwy narzędzia odczytu (`danaco_read`); po zmianie wskazuje `Read`. |
| zmienne z liczbą mnogą `BACKGROUND_AGENTS_*` | Ujednolicone do `BACKGROUND_AGENT_*` (sekcja „Konwencja”, punkt o grupach) z kontrolą kolizji nazw. |

---

## Otwarte kwestie i rekomendacje

### Prymitywy silnika — „do rozstrzygnięcia / droga przez silnik”

Poniższe elementy **nie są zwykłymi narzędziami MCP**. Wynikają ze stanu wewnętrznego silnika (pętla agenta, interfejs użytkownika, tryb uprawnień, ładowanie schematów, wstrzykiwanie instrukcji). Zwykły serwer MCP, który jedynie odpowiada na `tools/call`, nie może ich zastąpić w pełnym zakresie. Ich zastąpienie wymaga drogi przez silnik (rozszerzenie lub konfiguracja silnika, hooki, mechanizmy protokołu MCP po stronie klienta). Nie wliczono ich do 98 narzędzi.

| Prymityw silnika | Dlaczego nie jest zwykłym MCP | Stan w pakiecie obecnym | Możliwa droga | Rekomendacja |
|---|---|---|---|---|
| Agent (podagent silnika) | Uruchamia podproces w pętli silnika ze wspólnym kontekstem i uprawnieniami | `AgentStart`/`AgentResult`/… uruchamiają agentów w tle przez bramę API; w `danaco-server-config` istnieją testy polityki (`test_agent_spawn_ban.py`), co wskazuje na istniejący hook sterujący natywnym uruchamianiem | wyłączenie natywnego Agent w konfiguracji silnika i kierowanie pracy do `AgentStart` | Wyłączyć natywny prymityw hookiem/konfiguracją; przeglądnąć testy polityki; decyzja Danaco Official |
| Workflow | Orkiestracja wieloetapowa w pętli silnika | w `background_agents` istnieją zmienne `WORKFLOW_ORCHESTRATOR_*`; orkiestrator działa jako typ agenta | typ agenta `orkiestrator` w `AgentStart` | Utrzymać jako typ agenta; nie tworzyć osobnego narzędzia |
| AskUserQuestion | Wymaga okna dialogowego klienta i wstrzymania tury | brak | wywołanie typu „elicitation” protokołu MCP (jeżeli klient je obsługuje) albo droga przez silnik | Zweryfikować obsługę w kliencie desktop; do czasu potwierdzenia pozostawić prymityw natywny |
| Tryb planu (wejście/wyjście) | Zmienia tryb uprawnień sesji i zatwierdzenie planu przez użytkownika | częściowo: plan jako `Task*` | zmiana trybu wyłącznie przez silnik; plan widoczny w panelu planu i zadań | Pozostawić po stronie silnika; panel planu i zadań pokazuje plan z `Task*` (kryterium nadzoru) |
| ToolSearch | Ładuje odroczone schematy narzędzi do kontekstu modelu | częściowo: trzy etapy ujawniania katalogu programów i prompty (`prompts/list`) | mechanizm silnika; w serwerze zagregowanym kluczowe jest ograniczenie opisów (ryzyko limitu opisów serwera) | Rozstrzygnąć razem z ryzykiem limitu opisów serwera; nie jest zastępowalne przez MCP |
| Skill | Wstrzykuje instrukcje do kontekstu | `prompts/list` i `prompts/get` serwera `Danaco` udostępniają skille programów jako prompty (polecenia ukośnikowe) | prompty MCP już działają dla katalogu programów | Utrzymać prompty MCP; natywny Skill pozostaje po stronie silnika |

Dodatkowo do rozstrzygnięcia: `ListMcpResources`/`ReadMcpResource` (odczyt zasobów `danaco://…` realizuje silnik) oraz `EnterWorktree`/`ExitWorktree` (częściowo pokryte parametrem `worktree` w `AgentStart`; brak odpowiednika dla sesji głównej).

### Kategorie programów: `Programs3d`/`ProgramsAi` albo jedno `ProgramsCategory`

| Kryterium | Wariant osobnych narzędzi: osobne narzędzie na kategorię (`Programs3d`, `ProgramsAi`, …, 16 narzędzi) | Wariant jednego narzędzia: jedno `ProgramsCategory` z parametrem `category` |
|---|---|---|
| Liczba narzędzi | rośnie (zgodnie z ustaleniem zlecenia o zastąpieniu wszystkich narzędzi natywnych: więcej narzędzi, nie mniej) | maleje o 15 |
| Odkrywalność (pierwszy etap ujawniania katalogu: opis kategorii widoczny jako opis narzędzia) | wysoka: opis każdej kategorii jest w `tools/list` | niższa: kategorie w jednym opisie lub w instrukcji serwera |
| Limit opisów serwera (ryzyko limitu opisów serwera) | zużywa budżet (16 opisów do 160 znaków pierwszego zdania) | oszczędza budżet |
| Zgodność z obecnym zachowaniem | pełna | zmiana kontraktu |
| Dynamika katalogu | narzędzia generowane przy starcie; kontrola unikalności nazw (sekcja „Gwarancja globalnej unikalności”) | brak generowania; walidacja wartości `category` |
| Uprawnienia | możliwość selektywnego zezwolenia kategorii na poziomie nazwy | jedno uprawnienie; przydział (`DANACO_ASSIGNMENT`) i tak filtruje kategorie |

**Rekomendacja:** wariant osobnych narzędzi, z generowaniem przy starcie i **tabelą aliasów kategorii** (`categories-names.json`, część programu `programs`) mapującą klucz kategorii na człon nazwy. Tabela jest konieczna, ponieważ:

1. kategoria `danaco` dałaby `ProgramsDanaco`, co narusza zakaz powtarzania słowa „Danaco” w narzędziu — proponowany człon: `Own` (`ProgramsOwn`; alternatywy do decyzji: `Internal`, `Native`);
2. kategoria `3d` zaczyna się cyfrą — zapis `Programs3d` (sekcja „Zasada rodzin pojęciowych”, zasada zapisu akronimów);
3. nowe kategorie katalogu bez wpisu w tabeli otrzymują człon automatycznie przez zapis PascalCase klucza; kolizja lub naruszenie reguł powoduje odmowę startu (sekcja „Gwarancja globalnej unikalności”).

Wariant jednego narzędzia pozostaje rozwiązaniem awaryjnym, jeśli łączny budżet opisów (ryzyko limitu opisów serwera) okaże się niewystarczający — wówczas `ProgramsCategory` zastępuje 16 narzędzi, a lista kategorii trafia do instrukcji serwera.

### Decyzje do podjęcia i ryzyka

**Decyzje do podjęcia przez Danaco Official**

| Nazwa decyzji | Decyzja | Rekomendacja |
|---|---|---|
| Podział programu Vm | Vm jako jeden program czy cztery | jeden program z czterema podmodułami (sekcja „Tabela programów deweloperskich”) |
| Wydzielenie programu session | Wydzielenie `session/` z `tasks/` | wydzielić |
| Program git i zakres faz | Program `git/` i zakres faz (`GitCommit`, `GitBranch` w fazie zapisu) | przyjąć; w fazie odczytu — narzędzia odczytu |
| Człon nazwy kategorii danaco | Człon nazwy kategorii `danaco` (sekcja „Kategorie programów: `Programs3d`/`ProgramsAi` albo jedno `ProgramsCategory`”) | `Own` |
| Dostawca i polityka SearchWeb | Dostawca i polityka `SearchWeb` | wskazać dostawcę, zakres danych wychodzących i koszty przed implementacją |
| Miejsce wykonania PowerShell | Miejsce wykonania `PowerShell` (host serwera, maszyna `windows`, klient desktop) | rozstrzygnąć przed implementacją (ryzyko: PowerShell na hoście Linux) |
| Miejsce repozytorium monorepo | Miejsce repozytorium monorepo (obecny katalog `agents/danaco-mcp` w repozytorium programów czy odrębne repozytorium) | odrębny korzeń zachowujący historię; do uzgodnienia |
| Okres zgodności nazw | Okres zgodności nazw (`danaco-*` równolegle z `Danaco`) | brak okresu zgodności dla zmiennych (ustalenie zlecenia o braku okresu zgodności zmiennych); dla narzędzi — jednorazowe przełączenie z regułami przemianowania |

**Ryzyka**

| Nazwa ryzyka | Ryzyko | Skutek | Ograniczenie |
|---|---|---|---|
| Brak pliku tools.json | Brak `tools.json` (sekcja „Odchylenia i ograniczenia rozpoznania”) | niepewny inwentarz uprawnień | porównać inwentarz z tablicą uprawnień kont przed wdrożeniem |
| Wspólna domena awarii jednego procesu | Jeden proces dla wszystkich programów (wspólna domena awarii) | awaria jednego programu zatrzymuje wszystkie narzędzia | izolacja wyjątków per narzędzie, leniwy import programów, test odporności; opcja: uruchamianie programów ciężkich (`vm`, `agents`) w podprocesach za tym samym interfejsem |
| Zmiana nazw w hookach i regułach | Zmiana nazw w hookach i regułach (`rules.py`, `rename-map.tsv`, testy w `danaco-server-config`, skille, polityka uprawnień, bramka „opis programu przed uruchomieniem”) | zablokowane lub niechronione wywołania | wpis do `rename-map.tsv`, aktualizacja reguł i testów w jednym wydaniu; test pokrycia nazw |
| Utrata specyfikatorów ścieżek w uprawnieniach | Utrata specyfikatorów ścieżek w uprawnieniach silnika dla narzędzi natywnych (np. zasady dla `Read(ścieżka)`) | słabsza ochrona ścieżek | ochrona przez `mcp_guard` (ścieżki chronione, maskowanie) jako jedyna warstwa; test warstw ochrony |
| Prefiksowe wzorce uprawnień | Prefiksowe wzorce uprawnień (np. `mcp__Danaco__Vm*`) mogą nie być obsługiwane przez silnik | brak selektywnych uprawnień per rodzina | zweryfikować składnię; w razie braku — selektywność przez głowy grup `…_ENABLED` i przydział |
| Limit długości pełnej nazwy | Limit 64 znaków pełnej nazwy | odrzucenie narzędzia | kontrola długości w sekcji „Gwarancja globalnej unikalności” (najdłuższa planowana: 37 znaków pełnej nazwy) |
| Limit opisów serwera | Limit opisów serwera `CLAUDE_CODE_MAX_MCP_DESCRIPTION_LENGTH` (obecnie 40000 znaków wg `README.md`) przy 98 narzędziach i jednym serwerze: obecny limit dotyczy pojedynczego serwera, a opisy mogą mieć do 2000 znaków | przycięcie opisów lub odrzucenie | zweryfikować, czy limit dotyczy instrukcji, czy sumy opisów; skrócić opisy (cel ≤ 400 znaków na narzędzie), przenieść wskazówki do skilli i promptów; ewentualnie wariant jednego narzędzia z sekcji „Kategorie programów: `Programs3d`/`ProgramsAi` albo jedno `ProgramsCategory`” |
| Zmiany w aplikacji desktop | Podgląd w oknie klienta wymaga zmian w aplikacji desktop (kontrakt zdarzeń z sekcji „Kryterium nadzoru w oknie klienta i oznaczenia podglądu”) | funkcja niedostępna mimo gotowych narzędzi | uzgodnić kontrakt; wdrożyć etapami (panele: plan i zadania, procesy, git i diff, wyszukiwanie) |
| Reguła 3 sekund w Bash | Reguła 3 s w `Bash`: więcej wywołań, wyścigi w skryptach zakładających kolejność | dłuższa praca agentów, błędy sekwencji | `Jobs` (`wait_for`, `wait_any`), `Monitor`, aktualizacja skilla i opisu; testy scenariuszy łańcuchowych |
| PowerShell na hoście Linux | `PowerShell` na hoście Linux wymaga `pwsh`; klient desktop jest Windows (winx64) | brak środowiska wykonania | rozstrzygnąć decyzję o miejscu wykonania PowerShell; alternatywa: `VmWindowsExec` |
| Dane wychodzące SearchWeb | `SearchWeb` wysyła zapytania poza infrastrukturę Danaco | wyciek danych, koszty | polityka danych, filtr zapytań, maskowanie poświadczeń, dziennik audytu |
| Brak serwerów języków dla Lsp | `Lsp` wymaga serwerów języków (instalacja i aktualizacje na danaco-nexus) | niepełne pokrycie języków | wykaz obsługiwanych języków w manifeście; degradacja do `SearchContent` |
| Zadania cykliczne poza aktywną sesją | `Cron`: wykonanie zaplanowanych zadań poza aktywną sesją, uprawnienia i koszty | niekontrolowane uruchomienia | zadania wiązane z kontem i sesją, limity liczby i częstotliwości, rejestr audytu, brak automatycznego `AgentStart` bez budżetu |
| Brak okresu zgodności zmiennych | Brak okresu zgodności dla zmiennych (zero `DCC_`) i znaczników | niezgodność między odbiorcami podczas wdrożenia | jedno wydanie obejmujące kod, hooki, konfigurację i dokumentację; skan CI; rejestr przemianowania |
| Operacje zapisu Git a polityka gałęzi | `Git*`: operacje zapisu w repozytoriach objętych polityką gałęzi chronionych i sygnowania | złamanie polityki | `GitCommit` i `GitBranch` wyłącznie z kontrolą polityki (`git/policy`), odmowa operacji zakazanych, faza zapisu po zatwierdzeniu |
| Przepisanie testów kontraktowych | Przepisanie testów kontraktowych (`test_readme_contract`, `tools_list_snapshot`, `test_byte_identity`, `test_builtin_tool_names`) | utrata gwarancji niezmienności | przepisać wokół serwera zagregowanego; zachować porównanie bajtowe dla nazw po zbudowaniu |
| Zmienne CLAUDE_CODE_ poza konwencją | Zmienne `CLAUDE_CODE_*` poza konwencją | niejednolity zbiór zmiennych | wyodrębnić w rejestrze jako „narzucone przez silnik”; nie mapować |

### Zalecana kolejność wdrożenia

1. **Przygotowanie.** Wydzielenie `core/` bez zmiany zachowania; manifesty programów; `build/naming_check.py`; rejestr zmiennych z trzema formami.
2. **Agregacja bez nowych funkcji.** Serwer `Danaco` z 84 narzędziami pod nowymi nazwami; migracja hooków, reguł i uprawnień; wyłączenie dziesięciu dawnych rejestracji.
3. **Shell.** Reguła 3 s w `Bash`, `Jobs`, `Monitor`; powiązanie procesów z zadaniami (`taskId`).
4. **Nadzór.** Kontrakt zdarzeń podglądu (sekcja „Kryterium nadzoru w oknie klienta i oznaczenia podglądu”), zdarzenia `change` z diffem z `Write`/`Edit`/`NotebookEdit`, zdarzenia `search` z `SearchContent`/`SearchFile`; `GitStatus`, `GitDiff`, `GitLog`, `GitShow`.
5. **Nowe narzędzia.** `SearchWeb`, `Lsp`, `SearchCode`, `CronCreate`/`CronList`/`CronDelete`, `PowerShell`.
6. **Faza zapisu w Git i prymitywy silnika.** `GitCommit`, `GitBranch`; rozstrzygnięcia z sekcji „Prymitywy silnika — do rozstrzygnięcia / droga przez silnik”.

### Kryteria odbioru dokumentu po zatwierdzeniu

1. Test `test_naming` przechodzi dla manifestów wszystkich 11 programów (98 nazw, brak kolizji).
2. `tools/list` serwera `Danaco` zawiera dokładnie nazwy z tabel programów w sekcji „Pełna mapa narzędzi” (przy katalogu z 16 kategoriami).
3. Skan CI nie znajduje ciągu `DCC_` ani pojedynczych podkreślników w nazwach narzędzi.
4. Panele planu i zadań, procesów, wyszukiwania oraz git i diff w oknie klienta pokazują dane z narzędzi wskazanych w kolumnie „Podgląd”.

---

*Koniec dokumentu. Dokument nie zmienia kodu ani konfiguracji; zapisano go jako jedyny plik w katalogu `/danaco-nexus/danaco-cache/accounts/danaco-official/mcp-przebudowa`.*
