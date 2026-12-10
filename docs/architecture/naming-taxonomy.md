<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
<!-- -->
<!-- Module:           docs/architecture/naming-taxonomy.md -->
<!-- Responsibility:   Defines the naming rules of tools, programs and environment variables of the Danaco MCP server. -->
<!-- Dependencies:     none -->
<!-- Author:           Danaco Official -->
<!-- Version:          2.0.0 -->
<!-- License:          see the LICENSE file or https://www.danaco-group.pl -->
# Nazewnictwo narzędzi, programów i zmiennych serwera MCP Danaco

| | |
|---|---|
| **Przedmiot** | Reguły nazw narzędzi MCP, programów, katalogów i zmiennych środowiskowych repozytorium `danaco-code-mcp` |
| **Wdrożenie reguł** | moduł `packages/core/src/danaco_core/naming.py`, kontrola `services/server/src/check_tool_names.py`, rejestr zmiennych `packages/core/src/danaco_core/config.py` |
| **Status** | obowiązujący |

## 1. Przestrzeń nazw

Serwer MCP ma nazwę `Danaco`. Pełna nazwa narzędzia w sesji Danaco Code CLI ma postać `mcp__Danaco__<Narzędzie>`.

| Człon | Zapis | Pochodzenie |
|---|---|---|
| `mcp` | małe litery | przedrostek narzędzi MCP klienta |
| `Danaco` | stała `naming.SERVER_NAME`; klucz serwera w konfiguracji klienta | serwer |
| `<Narzędzie>` | PascalCase, jeden człon bez separatorów | program |

Pełna nazwa zawiera wyłącznie znaki `[A-Za-z0-9_-]` i ma najwyżej 64 znaki. Przedrostek `mcp__Danaco__` zajmuje 13 znaków, więc nazwa
narzędzia ma najwyżej 51 znaków (`naming.MAX_LENGTH`).

## 2. Reguły nazewnictwa

### 2.1 Budowa nazwy

1. Program deklaruje nazwę narzędzia w programie jako słowa rozdzielone spacją, na przykład `Agent Start`, `Search Content`, `Read`.
2. Funkcja `naming.build_name` zapisuje każde słowo wielką literą na początku i łączy słowa bez separatora: `Agent Start` daje
   `AgentStart`. Słowo zaczynające się cyfrą zachowuje małe litery: `Programs 3d` daje `Programs3d`.
3. Nazwa narzędzia nie zawiera nazwy programu ani słowa „Danaco”. Program, w którym leży kod, nie wpływa na nazwę narzędzia.
4. Akronimy zapisuje się jak zwykłe słowa: `Vm`, `Lsp`, `Ai`, `Ui`.

| Program | Nazwa w programie | Nazwa narzędzia | Pełna nazwa w sesji |
|---|---|---|---|
| Danaco Agents | `Agent Start` | `AgentStart` | `mcp__Danaco__AgentStart` |
| Danaco Files | `Search Content` | `SearchContent` | `mcp__Danaco__SearchContent` |
| Danaco Lsp | `Search Code` | `SearchCode` | `mcp__Danaco__SearchCode` |
| Danaco Vm | `Vm Windows Start` | `VmWindowsStart` | `mcp__Danaco__VmWindowsStart` |

### 2.2 Zasada rodzin pojęciowych

1. Pierwszy człon nazwy wskazuje rodzinę pojęciową, a pozostała część rozróżnia narzędzia rodziny. Rodzina oznacza pojęcie, nie program.
2. Słownik rodzin jest zamknięty (`naming.FAMILIES`); nową rodzinę dopisuje się w module `naming` razem z testem.

| Rodzina | Pojęcie | Przykłady | Programy z kodem |
|---|---|---|---|
| `Search` | wyszukiwanie; czasownik na początku nazwy | `SearchWeb`, `SearchFile`, `SearchContent`, `SearchPrograms`, `SearchCode` | `web`, `files`, `programs`, `lsp` |
| `Task` | zadania sesji | `TaskCreate`, `TaskGet`, `TaskList`, `TaskUpdate` | `tasks` |
| `Agent` | agenci w tle | `AgentStart`, `AgentResult`, `AgentSend`, `AgentStop`, `AgentList` | `agents` |
| `Vm` | maszyny wirtualne | `VmCatalog`, `Vm<Pula><Operacja>` | `vm` |
| `Programs` | katalog programów | `ProgramsCatalog`, `ProgramsDescribe`, `ProgramsRun`, `Programs<Kategoria>` | `programs` |
| `Cron` | harmonogram zadań | `CronCreate`, `CronList`, `CronDelete` | `cron` |
| `Git` | repozytorium git | `GitStatus`, `GitDiff`, `GitLog`, `GitShow`, `GitBranch`, `GitCommit`, `GitRepository`, `GitTest` | `git` |

3. Nazwy pojedyncze, bez rodziny, wymienia zamknięta lista `naming.BARE`: `Read`, `Write`, `Edit`, `Stat`, `NotebookEdit`, `Bash`,
   `Jobs`, `PowerShell`, `Fetch`, `Report`, `Status`, `Monitor`, `Lsp`, `Nurt`.
4. Rodzina `Search` ma czasownik na początku (`SearchWeb`, a nie `WebSearch`); pozostałe rodziny są rzeczownikowe.

### 2.3 Zakazy w nazwie narzędzia

1. Nazwa nie zawiera podkreślników ani myślników; pasuje do wyrażenia `^[A-Z][A-Za-z0-9]*$`.
2. Nazwa nie zawiera słowa „Danaco” w żadnej wielkości liter.
3. Nazwa spoza listy `naming.BARE` zaczyna się członem ze słownika rodzin.
4. Nazwy pól wejścia narzędzi nie podlegają regułom nazw narzędzi. Pola mają zapis snake_case; wyjątki zgodne z narzędziami klienta to
   `taskId`, `blockedBy`, `activeForm`, `addBlockedBy`, `removeBlockedBy`, `addBlocks`, `removeBlocks`, `-A`, `-B`, `-C`, `-i`, `-n`.

### 2.4 Gwarancja globalnej unikalności

1. Funkcja `naming.check` sprawdza zbiór nazw wszystkich programów: reguły pojedynczej nazwy (sekcja 2.3) i kolizje, czyli tę samą
   nazwę w dwóch programach. Kolizja zgłasza oba programy.
2. Serwer wykonuje kontrolę przy starcie i przy każdym `tools/list` (`registry.AggregateServer`). Naruszenie zatrzymuje start serwera
   z kodem wyjścia 2.
3. Polecenie `python3 services/server/src/check_tool_names.py` wykonuje tę samą kontrolę bez pętli stdio (kod 0 albo 1) i jest etapem
   bramki `tools/gate.sh`.
4. Narzędzia `Programs<Kategoria>` powstają przy starcie z katalogu programów hosta i podlegają tej samej kontroli.
5. Wyłączenie programu zmienną `DANACO_CODE_MCP_<OBSZAR>_ENABLED=0` usuwa jego narzędzia; nazwy pozostałych narzędzi się nie zmieniają.

## 3. Kryterium nadzoru w oknie klienta

Narzędzie zwraca modelowi wynik zwięzły, a pełne zdarzenie kieruje do kanału podglądu operatora (moduł `danaco_core.preview`).
Szczegółowość wyniku modelu ustala pole `verbosity` (`quiet`, `normal`, `verbose`); szczegółowość podglądu od niego nie zależy.

| Rodzaj zdarzenia (`preview.KINDS`) | Panel | Narzędzia |
|---|---|---|
| `task` | plan i zadania | `Task*`, `CronCreate`, `CronDelete` |
| `process` | procesy: polecenia pierwszego planu i w tle, kod wyjścia, ostatnie wiersze | `Bash`, `PowerShell`, `Jobs`, `Monitor`, `ProgramsRun`, uruchomienia zadań `Cron` |
| `search` | wyszukiwanie: wzorzec, ścieżka, liczba trafień, pierwsze pozycje `plik:wiersz` | `SearchContent`, `SearchFile`, `SearchCode`, `Lsp` |
| `change` | zmiany plików z diffem | `Write`, `Edit`, `NotebookEdit` |
| `git` | stan repozytorium i diff | `Git*` |
| `agent` | agenci w tle: stan, ostatni krok, koszt | brak; rodzaj należy do słownika `preview.KINDS`, a stan agentów pokazuje narzędzie `Status` |
| `vm` | maszyny wirtualne: zrzut ekranu, stan sesji | `Vm*` |
| `web` | adresy i wyniki wyszukiwania w sieci | `Fetch`, `SearchWeb` |
| `report` | pulpit i raport sesji | `Report`, `Status` |

Stany zdarzenia: `running`, `ok`, `error`, `stopped` (`preview.STATES`). Zdarzenia leżą w katalogu `preview` katalogu `$DANACO_SESSION`;
widok Markdown udostępnia zasób `danaco://session/preview`.

## 4. Pełna mapa narzędzi

Wykaz narzędzi każdego programu zawiera sekcja „Programy” pliku `README.md`, generowana z rejestru programów poleceniem
`python3 tools/generate-files.py`. Manifest `services/<program>/program.md` opisuje narzędzia programu, pola wejścia i zdarzenia podglądu.
Poniższe sekcje opisują reguły nazw i zachowania wspólne dla programu.

### 4.1 Program Danaco Shell

Narzędzia `Bash`, `Jobs`, `Monitor`, `PowerShell` i `Nurt`. Reguła trzech sekund: polecenie `Bash` albo `PowerShell` działa na
pierwszym planie najwyżej 3 s (stała `FOREGROUND_S`, bez zmiennej i bez pola wywołania). Dłuższe polecenie nie jest przerywane: staje się
zadaniem w tle `job-N`, a wywołanie wraca z identyfikatorem zadania i dotychczasowym wyjściem. Zadaniem w tle zarządza `Jobs`, a jego
wyjście obserwuje `Monitor`; pole `wait_s` obu narzędzi wynosi najwyżej 3 s. Pole `timeout_s` ogranicza cały czas zadania w tle.

### 4.2 Program Danaco Session

Narzędzia `Report` (raport sesji z dziennika aktywności i zadań) i `Status` (pulpit sesji: zadania, zadania w tle, agenci, ostatnie
zdarzenia). Obie nazwy należą do listy `naming.BARE`.

### 4.3 Kategorie programów

Program `programs` tworzy przy starcie jedno narzędzie `Programs<Kategoria>` na każdą kategorię katalogu programów hosta. Człon
`<Kategoria>` powstaje z klucza kategorii zapisem PascalCase. Tabela aliasów `services/programs/src/danaco_programs/categories-names.json`
podaje człon dla klucza, który naruszałby reguły nazw: kategoria `danaco` ma człon `Own` (`ProgramsOwn`), bo nazwa narzędzia nie może
zawierać słowa „Danaco”. Kategoria `3d` daje `Programs3d` (sekcja 2.1, punkt 2).

### 4.4 Programy Danaco Cron i Danaco Lsp

Program `cron` udostępnia `CronCreate`, `CronList` i `CronDelete`. Uruchomienia zadań harmonogramu zgłasza zdarzeniami `process` pod
nazwą pomocniczą `CronRun`, która nie jest narzędziem MCP. Program `lsp` udostępnia `Lsp` (operacje serwerów języków: `definition`,
`references`, `hover`, `document_symbols`, `workspace_symbols`, `diagnostics`) i `SearchCode` (wyszukiwanie symboli i użyć w kodzie).

### 4.5 Program Danaco Git

Program `git` udostępnia `GitStatus`, `GitDiff`, `GitLog`, `GitShow`, `GitBranch`, `GitCommit`, `GitRepository` i `GitTest`. Zapisy
w repozytorium (`GitCommit`, `GitBranch`) podlegają polityce modułu `danaco_git.policy`, opisanej w `services/git/program.md`.

## 5. Programy, pakiety i katalogi

| Element | Reguła | Przykład |
|---|---|---|
| Klucz programu | małe litery, nazwa katalogu w `services/` | `files`, `git-test` |
| Pakiet Pythona | `danaco_<klucz>`, myślnik zastąpiony podkreślnikiem | `danaco_files`, `danaco_git_test` |
| Tytuł programu | `Danaco <Klucz>` | Danaco Files |
| Grupa narzędzi startowych | `Danaco<Grupa>` | `DanacoShell`, `DanacoVmWindowsArm` |
| Pliki i katalogi | nazwy angielskie, małe litery, myślniki w nazwach katalogów i dokumentów | `program-contract-v1.md` |

Myślniki są dopuszczalne w nazwach katalogów i kluczy, nie w nazwach narzędzi. Nazwa puli maszyn `design-studio` daje człon
`DesignStudio`.

## 6. Zmienne środowiskowe

1. Zmienna serwera ma postać `DANACO_CODE_MCP_<OBSZAR>_<PARAMETR>`. Obszary: `CORE`, `SHELL`, `FILES`, `WEB`, `TASKS`, `SESSION`,
   `AGENTS`, `PROGRAMS`, `VM`, `CRON`, `LSP`, `GIT`, `REMOTE` (`config.AREAS`).
2. Każdy obszar ma przełączniki `<OBSZAR>_ENABLED`, `<OBSZAR>_TOOLS_FILTER_ENABLED` i `<OBSZAR>_TOOLS_ALLOWED`
   (`config.AREA_SWITCHES`).
3. Zmienne biblioteki weryfikacji mają postać `DANACO_CODE_MCP_GIT_TEST_<NAZWA>` i własny wykaz w module
   `danaco_git_test.settings`. Ustawienia usługi zdalnej mają postać `DANACO_CODE_MCP_REMOTE_<POLE>`.
4. Rejestr `config.VARIABLES` podaje dla każdej zmiennej rodzaj (`str`, `int`, `float`, `bool`, `list`), wartość domyślną, wartości
   dopuszczalne, wartość najmniejszą i opis. Plik `.env.example` jest generowany z rejestru poleceniem `python3 tools/generate-files.py`.
5. Środowisko procesu czyta i zapisuje wyłącznie moduł `danaco_core.config`; test `tests/integration/test_environment_access.py`
   odrzuca inny dostęp do `os.environ`.
6. Kolejność odczytu ustawienia: pole wywołania narzędzia, zmienna obszaru, zmienna obszaru `CORE`, wartość domyślna z kodu
   (`mcp_core.setting`).
7. Dawne przedrostki (`DANACO_TOOLS_`, `DANACO_CODE_CLI_TOOLS_`, `DANACO_CODE_CLI_MAIN_AGENT_`, `DANACO_MAIN_AGENT_`,
   `DANACO_CODE_CLI_BACKGROUND_AGENTS_`, `DCC_`) nie są rozpoznawane; test integracyjny odrzuca je w kodzie serwera.
8. Zmienne platformy, które ustawia launcher Danaco Code CLI albo system (`DANACO_SESSION`, `CLAUDE_*`, `HOME`, `PATH`, `TMPDIR` i inne
   ze słownika `config.EXTERNAL`), zachowują swoje nazwy.

<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- Support: support@danaco-group.pl -->
