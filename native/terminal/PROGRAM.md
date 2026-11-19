<!-- Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official -->
# Program Terminal

| | |
|---|---|
| **Klucz programu** | `terminal` |
| **Nazwa** | Danaco Terminal |
| **Katalog** | `native/terminal` (eksport `tools` z `index.ts`) |
| **Licencja** | `native/terminal/LICENSE` |
| **Program MCP** | `shell` (`shell/danaco_shell/tools.py`, `session.py`) |
| **Rola** | wykonanie poleceń bash i PowerShell w tle z trwałą sesją terminala, strażnicą poleceń i wynikiem ograniczonym do istotnych wierszy |
| **Obszar sesji** | `$DANACO_SESSION/native/terminal/sessions/<dialekt>-<nazwa>/` (migawka stanu, katalog roboczy, identyfikator zadania uprawnionego do zapisu) |
| **Zależności** | `native/core` (wykonanie w tle, proces, doręczenie), `native/safety` (wzorce poleceń, obserwacja plików, alarm) |
| **Podkatalogi programu** | `native/terminal/work` — narzędzia `Work` i `Monitor` z manifestem szczegółowym i plikiem licencji |

## Narzędzia

| Narzędzie | Nazwa MCP | Polecenia | Licencja | Status |
|---|---|---|---|---|
| `Bash` | `Bash` (`danaco_shell`) | — | `LICENSE` | zbudowane |
| `PowerShell` | `PowerShell` | — | `LICENSE` | zbudowane |
| `Work` | `Jobs` | `list`, `status`, `output`, `result`, `stop`, `rerun`, `purge`, `sessions`, `timers`, `pause`, `resume`, `limits`, `priority` | `work/LICENSE` | zbudowane |
| `Monitor` | `Monitor` | `subscribe`, `list`, `cancel` | `work/LICENSE` | zbudowane |

Tabela obejmuje cały program. Polecenia i parametry narzędzi `Work` i `Monitor` opisuje manifest szczegółowy `work/PROGRAM.md`.

## Interfejsy między programami

Łączy je `native/index.ts` (adaptery w `native/services.ts`).

| Interfejs | Kierunek | Zakres |
|---|---|---|
| `terminal` | udostępniany (`sessionsService`, `reviewCommand`) | wykaz sesji terminala dla `Work sessions`; strażnica poleceń czekających i interaktywnych dla `ProgramsRun` |
| `work` | udostępniany (`createWorkHost` z `work/index.ts`) | zapis wejść wywołań dla `Work rerun`, sterowanie kolejką i limitami, centrala subskrypcji `Monitor` |

Oba narzędzia mają jedną operację, więc nie mają parametru `action`.

## Nazwa MCP → nazwa natywna

| Element MCP | Element natywny | Powód |
|---|---|---|
| program `shell` | program `terminal` | zarządzenie Operatora |
| parametr `shell` (`Bash`) | `session_name` (także w `PowerShell`) | zakaz członu w nazwie parametru |
| `background`, `run_in_background` | usunięte | każde wywołanie działa w tle |
| reguła 3 sekund, wynik `BG job-N` | potwierdzenie `work-N` od razu, wynik zdarzeniem `result` | wymagania 1–3 Operatora |
| `save_to` | usunięty | pełne wyjście jest zawsze w katalogu sesji |
| `notify` | usunięty | doręczenie jest samoczynne; rdzeń nie udostępnia wyciszenia zdarzenia końcowego |
| `max_output_chars` | zachowany jako `limitParameter`; działa także `max_chars` | zgodność z MCP |
| `format` | `text`, `json` | dane strukturalne są w `ToolResult.data` |

Pozostałe parametry MCP (`command`, `cwd`, `timeout_s`, `timeout`, `restart`, `stdin`, `env`, `tail`, `merge_stderr`, `description`, `label`, `output`, `output_filter`, `filter_context`, `dedupe_lines`, `quiet_on_success`, `max_mem_mb`, `max_cpu_s`, `nice`, `progress_regex`, `verbosity`, `fields`) zachowują nazwę, typ i znaczenie.

## Parametry nowe

| Parametr | Narzędzia | Znaczenie |
|---|---|---|
| `session_name` | `Bash`, `PowerShell` | niezależna sesja terminala; w MCP `PowerShell` nie miał sesji |
| `summary_regex` | oba | ostatnie trafienia wyrażeń trafiają do wiersza stanu |
| `intended` | oba | potwierdzenie celów wymienionych w alarmie strażnicy |
| `changed_files` | oba | wykaz plików repozytorium git zmienionych przez polecenie |
| `on_error` | `PowerShell` | wartość `$ErrorActionPreference` (`continue`, `stop`) |

## Zastosowanie wymagań Operatora

| Wymaganie | Realizacja |
|---|---|
| Zawsze w tle | jedyna droga wykonania to `Executor.submit`; proces uruchamia wyłącznie `context.spawn` |
| Brak oczekiwania | brak parametrów oczekiwania; `rejectWaitingCommand` rdzenia oraz wzorce własne (pętle odpytujące, śledzenie dzienników, wstrzymanie w kodzie wbudowanym) dają `ERR waiting_command` |
| Doręczenie | wynik w zdarzeniu `result`; kolejne polecenie sesji nie czeka na długie poprzednie dłużej niż próg Operatora |
| Timer | postęp przez `context.emit`: procent z `progress_regex` albo ostatni wiersz wyjścia |
| Tani wynik | wiersz stanu, całe wiersze w granicach limitu, wiersz `[pominięto N zn.; pełny wynik: /ścieżka]` wskazujący plik wyjścia w katalogu sesji |
| Zmiana i usuwanie treści | masowa edycja i usuwanie: `ERR destructive_command` ze wskazaniem `Edit` albo `Delete`; nadpisanie istniejącego pliku i porzucenie zmian git: alarm, kontynuacja przez `intended`, migawka przez `changes.observe`, cofnięcie przez `Undo` |
| Nagłówek, licencja | kontrola `bun core/scripts/check.ts all` |

## Pozycje mapy zgodności niewykonane

| Pozycja | Uzasadnienie |
|---|---|
| trwały proces `bash` i `pwsh` na sesję | wymaganie W1.4 dopuszcza proces potomny wyłącznie przez `context.spawn`, który prowadzi proces do zakończenia w ramach jednego zadania. Sesję realizuje migawka stanu odtwarzana na początku polecenia; zmierzony czas doręczenia wyniku `echo bench` to 1,94 ms (sekcja „Pomiar”). Trwały proces wymaga w rdzeniu interfejsu procesu żyjącego dłużej niż zadanie |
| `notify` jako filtr zdarzenia końcowego | rdzeń nie udostępnia wyciszenia doręczenia |

## Pomiar

Pomiar z 19.11.2026 poleceniem `bun bench/run.ts --only bash-echo,bash-output,bash-background --native-module terminal/index.ts` (czas doręczenia wyniku, znaki w kontekście łącznie z potwierdzeniem):

| Scenariusz | MCP | Natywnie | Przyspieszenie | Oszczędność znaków |
|---|---|---|---|---|
| `bash-echo` (`echo bench`) | 5,38 ms, 55 zn. | 1,94 ms, 22 zn. | 2,8 | 2,5 |
| `bash-output` (`seq 1 2000`) | 9,18 ms, 4407 zn. | 3,08 ms, 1005 zn. | 3,0 | 4,4 |
| `bash-background` (pętla 150000 kroków) | 261,05 ms, 3001 zn., 15 wywołań odpytujących w 3 pomiarach | 198,22 ms, 22 zn., bez wywołań dodatkowych | 1,3 | 136 |

Przyspieszenie scenariusza `bash-background` ogranicza czas wykonania samego polecenia. Scenariusza pomiaru dla `PowerShell` plik `native/bench/scenarios.json` nie zawiera.

## Testy

`cd native && bun test terminal/tests` — `bash.test.ts`, `powershell.test.ts`, `guard.test.ts`, `units.test.ts`. Testy `powershell.test.ts` wymagają programu `pwsh`.
