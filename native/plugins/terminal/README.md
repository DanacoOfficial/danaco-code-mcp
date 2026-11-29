<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
# Plugin terminal — Terminal i zadania w tle

Polecenia bash i PowerShell na hoście sesji jako zadania w tle ze strażnicą poleceń czekających, interaktywnych i zmieniających pliki oraz nadzór nad zadaniami w tle wszystkich narzędzi: polecenie uruchamia Bash albo PowerShell, stan, wynik, zatrzymanie i ponowienie daje Work, a bieżące wyjście zdarzeniami dostarcza Monitor.

| | |
|---|---|
| **Nazwa** | `terminal` |
| **Wersja** | 1.1.0 |
| **Zakres** | program `terminal` |
| **Programy** | `terminal` |
| **Licencja** | `LICENSE` |

## Dobór narzędzia

| Zadanie | Narzędzie |
|---|---|
| polecenie bash na hoście sesji | Bash |
| cmdlety, skrypty ps1 i potoki obiektów na hoście sesji | PowerShell |
| stan, wyjście, zatrzymanie i ponowienie zadań w tle | Work |
| bieżące wyjście długiego zadania doręczane zdarzeniami | Monitor |
| odczyt, zmiana i usunięcie plików | Read, Edit, Delete |
| program katalogu programów na plikach | ProgramsRun |

## Zasady wspólne

1. Każde wywołanie działa w tle: potwierdzenie work-N wraca od razu, a wynik przychodzi zdarzeniem; żadne narzędzie nie ma parametru oczekiwania.
2. Do kontekstu trafia najwyżej 1000 znaków wyniku (parametr max_chars); pełny wynik leży w $DANACO_SESSION/native/results/work-N.txt.
3. Polecenia czekające (sleep, pętle odpytujące, śledzenie pliku) są odrzucane kodem waiting_command, a interaktywne kodem interactive_command; wynik długiego polecenia przychodzi sam.
4. Polecenia nadpisujące albo usuwające pliki są wstrzymywane alarmem albo odrzucane; pliki zmienia się narzędziami Edit, Write i Delete.

## Narzędzia

| Narzędzie | Program | Polecenia | Opis krótki |
|---|---|---|---|
| `Bash` | `terminal` | — | Wykonuje polecenie bash na hoście sesji w tle i zwraca kod wyjścia oraz skrócone wyjście; katalog, zmienne i funkcje trwają między wywołaniami. Użyj do budowania, testów, instalacji i programów bez własnego narzędzia. Odrzuca polecenia czekające, interaktywne oraz masową edycję i usuwanie plików (do tego Edit i Delete); wyjście śledzi Monitor. |
| `Monitor` | `terminal` | `subscribe`, `list`, `cancel` | Rejestruje subskrypcję wyjścia zadania w tle albo wszystkich takich zadań: nowe wiersze przychodzą zdarzeniami z limitem częstości i liczby wierszy, filtrem, wzorcem kończącym i wykryciem ciszy. Użyj zamiast śledzenia pliku i pętli odpytującej, aby zauważyć błąd albo gotowość w trakcie długiego polecenia; jednorazowy odczyt daje Work. |
| `PowerShell` | `terminal` | — | Wykonuje polecenie PowerShell w tle, w trwałym procesie hosta sesji zachowującym zmienne, funkcje, środowisko i obiekty; zwraca liczbę błędów i wyjście. Użyj do cmdletów, skryptów ps1 i potoków obiektów; zwykłe polecenia wykonuje Bash, a Windows VmWindowsExec. Odrzuca polecenia czekające, interaktywne, usuwające i masowo zmieniające pliki. |
| `Work` | `terminal` | `list`, `status`, `output`, `result`, `stop`, `rerun`, `purge`, `sessions`, `timers`, `pause`, `resume`, `limits`, `priority` | Zarządza zadaniami w tle sesji z dowolnego narzędzia: podaje wykaz i stan z postępem, nowe wyjście i zapisany wynik z innym filtrem, zatrzymuje i ponawia, a zakończone usuwa do kosza sesji. Użyj, aby sprawdzić, co działa, przerwać polecenie albo obejrzeć pełny wynik bez ponawiania; wyjście zdarzeniami daje Monitor, a plan pracy rodzina Task. |

Każde narzędzie ma katalog `tools/<Narzędzie>/` z plikami `tool.json`, `schema.json` i `SKILL.md`.

## Zmienne środowiska

| Zmienna | Domyślnie | Znaczenie | Źródło |
|---|---|---|---|
| `DANACO_TOOLS_TERMINAL_BASH_PROGRAM` | bash | programy interpretera | `terminal/README.md` |
| `DANACO_TOOLS_TERMINAL_CHANGED_FILES` | wyłączone | domyślna wartość `changed_files` | `terminal/README.md` |
| `DANACO_TOOLS_TERMINAL_DEFAULT_TIMEOUT_S` | 3600 | limit czasu polecenia bez parametru `timeout_s`; `0` wyłącza limit domyślny | `terminal/README.md` |
| `DANACO_TOOLS_TERMINAL_DESTRUCTIVE` | reject | `reject` (odrzucenie masowej edycji i usuwania) albo `alarm` (alarm z potwierdzeniem i migawką) | `terminal/README.md` |
| `DANACO_TOOLS_TERMINAL_ENV_ALLOWED` | DANACO_SESSION,TMPDIR | nazwy dozwolone w parametrze `env`; wartości trafiają do procesu polecenia, a strażnica wyznacza katalogi robocze i katalog sesji wyłącznie ze środowiska sesji | `terminal/README.md` |
| `DANACO_TOOLS_TERMINAL_ERROR_CONTEXT` | 2 | liczba wierszy otoczenia wiersza błędu | `terminal/README.md` |
| `DANACO_TOOLS_TERMINAL_ISOLATION` | auto | izolacja procesu polecenia od katalogów stanu Operatora: `auto` (włączona, gdy samosprawdzenie rdzenia ją potwierdziło), `on` (wymagana; bez niej polecenie kończy się `ERR isolation_unavailable`), `off` (wyłączona) | `terminal/README.md` |
| `DANACO_TOOLS_TERMINAL_MAX_CPU_S` | 0 (brak) | limity zasobów każdego polecenia; parametr agenta może je tylko zmniejszyć | `terminal/README.md` |
| `DANACO_TOOLS_TERMINAL_MAX_MEM_MB` | 0 (brak) | limity zasobów każdego polecenia; parametr agenta może je tylko zmniejszyć | `terminal/README.md` |
| `DANACO_TOOLS_TERMINAL_MONITOR_INTERVAL_MIN_S` | 1 | najmniejszy dopuszczalny `min_interval_s` | `terminal/work/README.md` |
| `DANACO_TOOLS_TERMINAL_MONITOR_INTERVAL_S` | 30 | domyślny odstęp zdarzeń z wierszami | `terminal/work/README.md` |
| `DANACO_TOOLS_TERMINAL_MONITOR_LINES` | 50 | domyślna i najwyższa liczba wierszy zdarzenia | `terminal/work/README.md` |
| `DANACO_TOOLS_TERMINAL_MONITOR_LINES_MAX` | 500 | domyślna i najwyższa liczba wierszy zdarzenia | `terminal/work/README.md` |
| `DANACO_TOOLS_TERMINAL_MONITOR_MAX` | 8 | limit aktywnych subskrypcji | `terminal/work/README.md` |
| `DANACO_TOOLS_TERMINAL_MONITOR_POLL_MS` | 500 | okres odczytu plików wyjścia przez centralę subskrypcji | `terminal/work/README.md` |
| `DANACO_TOOLS_TERMINAL_MONITOR_READ_BYTES` | 262144 | najwyższa liczba bajtów pliku czytana w jednym odczycie | `terminal/work/README.md` |
| `DANACO_TOOLS_TERMINAL_NICE` | 0 | najmniejsze obniżenie priorytetu | `terminal/README.md` |
| `DANACO_TOOLS_TERMINAL_NOTIFY` | exit | domyślna wartość parametru `notify`: `exit`, `error` albo `none` | `terminal/README.md` |
| `DANACO_TOOLS_TERMINAL_POWERSHELL_IDLE_S` | 900 | sekundy bez polecenia, po których trwały proces `pwsh` jest kończony; `0` wyłącza | `terminal/README.md` |
| `DANACO_TOOLS_TERMINAL_POWERSHELL_PERSISTENT` | włączone | trwały proces `pwsh` na sesję; `0` oznacza osobny proces na polecenie ze stanem z migawki | `terminal/README.md` |
| `DANACO_TOOLS_TERMINAL_POWERSHELL_PROGRAM` | pwsh | programy interpretera | `terminal/README.md` |
| `DANACO_TOOLS_TERMINAL_PROGRESS_REGEX` | puste | domyślne wyrażenie postępu | `terminal/README.md` |
| `DANACO_TOOLS_TERMINAL_QUIET_COMMANDS` | make, npm install, npm ci, bun install, cargo build, pip install i podobne | początki poleceń z cichym powodzeniem | `terminal/README.md` |
| `DANACO_TOOLS_TERMINAL_SCRATCH_PATHS` | $TMPDIR:/tmp:/var/tmp | katalogi zwolnione ze strażnicy plików, rozdzielone dwukropkiem | `terminal/README.md` |
| `DANACO_TOOLS_TERMINAL_SESSION_PATIENCE_MS` | 3000 | najdłuższe oczekiwanie polecenia na poprzednie w tej samej sesji | `terminal/README.md` |
| `DANACO_TOOLS_TERMINAL_TIMEOUT_S` | 0 (brak) | limit czasu każdego polecenia; parametr agenta może go tylko skrócić | `terminal/README.md` |
| `DANACO_TOOLS_TERMINAL_TIMER_INTERVAL_MAX_S` | 600 | największy okres zdarzeń stanu ustawiany parametrem `timer_interval_s`; wartość większą narzędzie obniża i odnotowuje w wierszu stanu | `terminal/README.md` |
| `DANACO_TOOLS_TERMINAL_TIMER_INTERVAL_MIN_S` | 10 | najmniejszy okres zdarzeń stanu ustawiany parametrem `timer_interval_s` | `terminal/README.md` |
| `DANACO_TOOLS_TERMINAL_WORK_FILTER_MAX` | 200 | najwyższa liczba trafień `output_filter` | `terminal/work/README.md` |
| `DANACO_TOOLS_TERMINAL_WORK_INPUTS_MAX` | 500 | liczba wejść trzymanych w pamięci | `terminal/work/README.md` |
| `DANACO_TOOLS_TERMINAL_WORK_KEEP_INPUT` | włączone | zapis wejścia wywołań na dysku sesji | `terminal/work/README.md` |
| `DANACO_TOOLS_TERMINAL_WORK_LIST_FINISHED_MAX` | 5 | najwyższa liczba ostatnio zakończonych zadań w wykazie domyślnym; nadwyżka trafia do licznika | `terminal/work/README.md` |
| `DANACO_TOOLS_TERMINAL_WORK_LIST_FOLD_S` | 600 | wiek zakończonego zadania, po którym wykaz zwija je do licznika | `terminal/work/README.md` |
| `DANACO_TOOLS_TERMINAL_WORK_LIST_MAX` | 30 | najwyższa liczba wierszy wykazu | `terminal/work/README.md` |
| `DANACO_TOOLS_TERMINAL_WORK_OPERATOR_CONTROL` | ask | wywołania bez roli Operatora: `ask` — sterowanie za zgodą kontroli uprawnień; `off` — odrzucane | `terminal/work/README.md` |
| `DANACO_TOOLS_TERMINAL_WORK_PROGRESS_REGEX` | brak | domyślne wyrażenie postępu | `terminal/work/README.md` |
| `DANACO_TOOLS_TERMINAL_WORK_READ_MAX_BYTES` | 1048576 | najwyższa liczba bajtów strumienia czytana w jednym wywołaniu | `terminal/work/README.md` |
| `DANACO_TOOLS_TERMINAL_WORK_STALL_S` | 300 | sekundy bez wyjścia do stanu `STALL` | `terminal/work/README.md` |
| `DANACO_TOOLS_TERMINAL_WORK_SUMMARY_LINES` | 5 | liczba wierszy trybu `summary` i końca wyjścia w `status` | `terminal/work/README.md` |

Plik generowany poleceniem `bun core/scripts/plugins.ts`; zmiany wprowadza się w `plugin.source.json`, `tool.json` i `SKILL.md`.
