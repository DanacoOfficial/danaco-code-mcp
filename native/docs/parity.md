<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
# Mapa zgodności: narzędzia MCP a narzędzia natywne Danaco Code CLI

Dokument jest listą kontrolną dla autorów programów w `/danaco-nexus/danaco-projects/danaco-code-mcp/native/`. Dla każdego programu serwera MCP podaje pełny wykaz narzędzi z parametrami, poleceniami i zachowaniami, nazwę natywną, stan portu TypeScript w `/danaco-nexus/danaco-projects/danaco-code/src/tools/<grupa>` oraz ulepszenia do wykonania. Autor odhacza pozycje swojego programu; pozycja niewykonana wymaga uzasadnienia w `PROGRAM.md` programu.

Źródła: schematy i opisy narzędzi odczytane z działającego serwera `/danaco-nexus/danaco-projects/danaco-code-mcp/build/danaco_mcp.py` (`tools/list` przy `DANACO_TOOLS_CORE_GROUPS=0`: 227 pozycji, w tym 98 narzędzi i 129 pozycji grup katalogu), kod Pythona programów, manifesty `PROGRAM.md` i pliki `README.md` repozytorium. Tabele parametrów i wykazy zachowań są przeniesione ze schematów bez zmian treści.

Oznaczenia ulepszeń: `[szybkość]` — krótszy czas doręczenia, `[znaki]` — mniej znaków w kontekście, `[funkcja]` — nowa możliwość, `[sterowanie]` — ustawienie Operatora, `[bezpieczeństwo]` — ochrona treści przy zmianie i usuwaniu.

## 1. Zasady wspólne wszystkich narzędzi

### 1.1 Model wykonania: MCP a natywny

| Obszar | MCP (stan obecny) | Natywnie (wymagane) |
|---|---|---|
| Wykonanie | pierwszy plan do 3 s, potem przejście w tło jako `job-N` (wynik `BG job-N`); `background=true` daje `JOB job-N` | każde wywołanie przez `Executor.submit`, potwierdzenie `work-N` od razu, praca w tle |
| Odbiór wyniku zadania w tle | agent wywołuje `Jobs` (`status`, `output`, `wait_any`) albo `Monitor`; pomiar `bash-background` w tabeli 1.4: 15 wywołań dodatkowych w 3 pomiarach, czyli 5 na jedno polecenie | zdarzenie `result` kanału doręczeń; zero wywołań dodatkowych |
| Oczekiwanie | `wait_s` (do 3 s) w `Jobs`, `Monitor`, `AgentResult`, `AgentList`, `Vm<Pula>Start`, `VmDesignStudioSheet`, `VmDesignStudioRender`; `wait_for`, `until`, `wait_any` w `Jobs` | brak parametru i narzędzia oczekiwania; polecenia czekające odrzuca `rejectWaitingCommand` |
| Długie zadanie | agent sam odpytuje stan | po 60 s rdzeń rejestruje timer: zdarzenie `timer`, okresowe `status` z notatką `context.emit`, końcowe `result` |
| Limit wyniku | zależny od narzędzia: `Read` 10000 znaków, `Bash` i `Jobs` 4000, `Fetch` 9500 bajtów, `AgentResult` 4000 znaków i 40 wierszy | 1000 znaków (`max_chars` w wywołaniu, górna granica Operatora 200000) |
| Pełny wynik | plik przelewu poza katalogiem sesji (`…/tmp/danaco-tools-results/`), `save_to` w dowolnym dozwolonym korzeniu | zawsze `$DANACO_SESSION/native/results/work-N.txt`, nigdy poza katalogiem sesji |
| Pierwszy wiersz wyniku | `Danaco Agent [danaco-agent-5-0] · Danaco Code CLI` w każdym wyniku (51 znaków z końcem wiersza) | treść; brak wiersza z nazwą agenta |
| Bloki dodatkowe | `resource_link` do plików i zadań (około 130 znaków każdy; `Jobs` i `Bash` w tle po 3 bloki) | brak; ścieżka w tekście tylko wtedy, gdy jest potrzebna do następnego kroku |
| Proces | osobny proces Pythona na stdio, start (`initialize` i `tools/list`) zmierzony: 614 ms | ten sam proces co Code CLI, bez serializacji JSON-RPC |
| Identyfikator zadania | `job-N`, narzędzie `Jobs`, program `shell` | `work-N`, narzędzie `Work`, program `terminal` |

### 1.2 Parametry wspólne MCP

Serwer MCP dokłada do schematów pola wspólne. Decyzja dla narzędzi natywnych:

| Pole MCP | Znaczenie w MCP | Natywnie |
|---|---|---|
| `verbosity` (`quiet`, `normal`, `verbose`) | szczegółowość wyniku | zachować w narzędziach, które je mają w MCP; `normal` mieści się w 1000 znaków |
| `format` (`text`, `json`, `markdown`, `compact`) | postać tekstu wyniku | zachować `text` i `json`; dane strukturalne zawsze w `ToolResult.data` |
| `fields` | wybór pól wyniku | zachować |
| `unchanged_since` | etag poprzedniego wyniku; zgodny daje potwierdzenie bez treści | zachować — najtańsza odpowiedź przy braku zmian |
| `cursor` | kolejna strona wyniku | zachować dla list; dalsza część wyniku uciętego jest w pliku sesji |
| `save_to` | zapis wyniku do wskazanego pliku | usunąć — pełny wynik jest zawsze w pliku sesji, a zapis poza sesją jest zabroniony |
| `budget_tokens` | budżet wyniku w tokenach | zastąpić przez `max_chars` |
| `max_output_chars`, `max_chars`, `max_bytes` | limity własne narzędzi | `max_chars` rdzenia; nazwa MCP jako `limitParameter` definicji |

### 1.3 Stan portów TypeScript w Danaco Code CLI

Porty w `/danaco-nexus/danaco-projects/danaco-code/src/tools` (repozytorium tylko do odczytu) są odniesieniem. Wszystkie używają kontraktu `/danaco-nexus/danaco-projects/danaco-code/src/tools/tool.ts`: `run` zwraca wynik wywołującemu (model synchroniczny), wynik niesie `view` (model widoku Operatora), kontekst ma `config`. Przeniesienie do `native/` wymaga w każdym porcie: zamiany `view` na czysty `text` i `data`, usunięcia własnego przycinania i przelewu (`core/overflow.ts`, `core/results-output.ts`) na rzecz rdzenia, zamiany uruchamiania procesów na `context.spawn`, usunięcia parametrów oczekiwania, zamiany nazw `job` i `shell`.

| Program MCP | Katalog portu | Pliki | Wiersze | Narzędzia w porcie | Czego brakuje względem MCP |
|---|---|---|---|---|---|
| `shell` | `shell` | 22 | 4224 | `Bash`, `Jobs`, `Monitor`, `PowerShell` | nic; model pierwszego planu i oczekiwania do usunięcia |
| `files` | `files` | 31 | 6846 | `Read`, `SearchFile`, `SearchContent`, `Stat`, `Write`, `Edit`, `NotebookEdit` | nic; warstwa bezpieczeństwa zmian do zbudowania na `native/safety` |
| `web` | `web` | 21 | 3995 | `Fetch`, `SearchWeb` | nic |
| `tasks` | `tasks` | 17 | 2843 | `TaskCreate`, `TaskGet`, `TaskList`, `TaskUpdate` | nic |
| `session` | `session` | 17 | 2704 | `Report`, `Status` | nic |
| `agents` | `agents` | 12 | 1850 | `AgentStart`, `AgentResult`, `AgentSend`, `AgentStop`, `AgentList` | nic; `wait_s` do usunięcia |
| `programs` | — | — | — | — | wszystko: 20 narzędzi; istnieje tylko klient serwera MCP w `src/programs` (347 wierszy) |
| `vm` | `vm` | 17 | 2098 | `VmCatalog` i narzędzia pul z tabeli `names.ts` | nic; `wait_s` do usunięcia |
| `cron` | `cron` | 14 | 1872 | `CronCreate`, `CronList`, `CronDelete` | nic |
| `lsp` | `lsp` | 16 | 2640 | `Lsp`, `SearchCode` | nic |
| `git` | `git` | 14 | 1870 | `GitStatus`, `GitDiff`, `GitLog`, `GitShow`, `GitBranch`, `GitCommit` | nic |
| `core` | `core` | 12 | 2311 | strażnica, maskowanie, przelew, ustawienia | zastąpione przez `native/core` |

### 1.4 Pomiar wyjściowy MCP

Pomiar z 2026-11-19 narzędziem `/danaco-nexus/danaco-projects/danaco-code-mcp/native/bench/run.ts` (scenariusze `scenarios.json`, mediana z 5 pomiarów po 1 wywołaniu rozgrzewającym; dane próbne: plik 400 wierszy, drzewo 200 plików, repozytorium z jedną rewizją). Wartości są punktem odniesienia dla wymagania „szybciej i taniej”; pomiar narzędzia natywnego wykonuje to samo polecenie po dołączeniu rejestru `native/index.ts`.

| Scenariusz | Narzędzie MCP | Zwrot sterowania (ms) | Doręczenie wyniku (ms) | Znaki w kontekście | W tym treść | Wywołania dodatkowe (łącznie) |
|---|---|---|---|---|---|---|
| `read-head` | `Read` | 2.78 | 2.78 | 2531 | 2531 | 0 |
| `read-full` | `Read` | 4.55 | 4.55 | 10115 | 9922 | 0 |
| `search-content-files` | `SearchContent` | 5.38 | 5.38 | 4329 | 4329 | 0 |
| `search-content-lines` | `SearchContent` | 6.75 | 6.75 | 2801 | 2801 | 0 |
| `search-file-glob` | `SearchFile` | 9.43 | 9.43 | 5432 | 5432 | 0 |
| `stat-path` | `Stat` | 0.90 | 0.90 | 372 | 175 | 0 |
| `bash-echo` | `Bash` | 4.74 | 4.74 | 55 | 55 | 0 |
| `bash-output` | `Bash` | 8.86 | 8.86 | 4407 | 4178 | 0 |
| `bash-background` | `Bash` | 2.28 | 259.80 | 3001 | 391 | 15 |
| `work-list` | `Jobs` | 1.22 | 1.22 | 815 | 117 | 0 |
| `git-status` | `GitStatus` | 3.77 | 3.77 | 126 | 126 | 0 |
| `git-diff` | `GitDiff` | 6.33 | 6.33 | 201 | 201 | 0 |
| `git-log` | `GitLog` | 3.55 | 3.55 | 126 | 126 | 0 |

Wnioski dla autorów:

1. Czas pojedynczego wywołania MCP wynosi pojedyncze milisekundy, więc przewaga czasu doręczenia narzędzia natywnego bierze się z braku procesu pośredniego, z pamięci podręcznej sesji i z połączenia kilku kroków w jedno wywołanie (odczyt wielu celów, wsad, wynik zadania w tle bez odpytywania), a nie z samej zamiany języka.
2. Największy zysk znaków: `Read` całego pliku (10115 znaków), `SearchFile` (5432), `Bash` z długim wyjściem (4407), `SearchContent` (4329), zadanie w tle z odpytywaniem (3001 na jedno polecenie o wyjściu długości 4 znaków). Te wyniki muszą zmieścić się w 1000 znaków bez utraty informacji potrzebnej do następnego kroku.
3. Narzut stały MCP na wywołanie: 51 znaków wiersza z nazwą agenta oraz bloki odnośników (`stat-path`: 372 znaki, z czego 175 to treść; `work-list`: 815 znaków dla wykazu 4 zakończonych zadań, z czego 117 to treść).

### 1.5 Ulepszenia obowiązujące każde narzędzie

- [ ] Wynik zaczyna się informacją rozstrzygającą (stan, liczniki, miejsce błędu, identyfikatory do następnego kroku); szczegóły po niej, aby ucięcie do 1000 znaków ich nie usuwało.
- [ ] Wspólny przedrostek ścieżek wypisany raz; ścieżki w wierszach względne wobec niego.
- [ ] Brak echa argumentów wywołania, pustych sekcji, wierszy ozdobnych i powtórzeń.
- [ ] Dane strukturalne w `ToolResult.data` (dla Code CLI i innych programów), tekst dla agenta zwięzły.
- [ ] Narzędzie długie zgłasza postęp przez `context.emit`; kończy pracę po `context.signal` i zwraca wynik częściowy.
- [ ] Wsad: operacja na wielu celach jednym wywołaniem z podziałem limitu znaków między cele.
- [ ] Pamięć podręczna w `$DANACO_SESSION/native/<program>/` unieważniana po `mtime`, rozmiarze albo skrócie; `unchanged_since` odpowiada bez pracy.
- [ ] Ustawienia Operatora pod przedrostkiem `DANACO_TOOLS_<PROGRAM>_`, opisane w `README.md` programu; brak parametru agenta, który je znosi.
- [ ] Ścieżki przez `context.guard.check`; sekrety maskowane przez rdzeń; skutek uboczny po `context.permission`.
- [ ] Scenariusz pomiaru narzędzia dopisany do `/danaco-nexus/danaco-projects/danaco-code-mcp/native/bench/scenarios.json`.

## 2. Program `terminal` (MCP `shell`)

| | |
|---|---|
| **Program MCP** | `shell` — `shell/danaco_shell/tools.py` (1409 wierszy), `jobs.py` (1230), `session.py` (302), `monitor.py` (170) |
| **Program natywny** | `native/terminal` (`Bash`, `PowerShell`) i `native/terminal/work` (`Work`, `Monitor`) |
| **Port TypeScript** | `/danaco-nexus/danaco-projects/danaco-code/src/tools/shell` — 22 pliki, 4224 wiersze, narzędzia `Bash`, `Jobs`, `Monitor`, `PowerShell` |
| **Braki portu** | model wykonania sprzed wymagań Operatora: pierwszy plan 3 s, parametry `wait_s` w `jobs.ts`, `monitor.ts`, `request.ts`, `schema.ts`, `results.ts`; nazwy `job`, `shell` w plikach, typach i parametrach |

### `Bash` → `Bash`

Wykonuje polecenie bash; katalog roboczy, zmienne, funkcje, aliasy, opcje i aktywowane środowiska przechodzą do kolejnych wywołań.

Stan portu TypeScript: `shell/bash.ts`, `session.ts`, `runner.ts`, `request.ts`, `output.ts`, `text.ts`, `waiting.ts` — komplet parametrów MCP; model pierwszego planu 3 s z przejściem w tło do usunięcia.

Parametry MCP (`*` — wymagany):

| Parametr | Typ i wartości | Znaczenie | Domyślnie |
|---|---|---|---|
| `command` * | string | Polecenie bash do wykonania. | brak (wymagany) |
| `cwd` | string | Katalog jednorazowego wykonania w podpowłoce (stan sesji bez zmian). | katalog sesji bash |
| `timeout_s` | integer | Limit całego zadania w tle w sekundach; po nim zadanie jest zatrzymywane. Pierwszy plan trwa zawsze najwyżej 3 s. | bez limitu |
| `timeout` | integer | Limit całego zadania w tle w milisekundach (równoważnik timeout_s). | bez limitu |
| `background` | boolean | Uruchamia polecenie jako job w tle ze stanem sesji i od razu zwraca jobId. | false |
| `run_in_background` | boolean | Równoważnik background. | false |
| `shell` | string | Nazwa sesji bash; inna nazwa daje niezależną powłokę. | main |
| `restart` | boolean | Uruchamia sesję bash od nowa przed poleceniem (czysty stan). | false |
| `stdin` | string | Tekst przekazany poleceniu na standardowe wejście, do 1000000 znaków. | brak |
| `env` | object | Dodatkowe zmienne środowiska {nazwa: wartość} z listy dozwolonej (DANACO_SESSION, TMPDIR); bez poświadczeń. | brak |
| `max_output_chars` | integer | Najwyższa liczba znaków wyjścia w wyniku (początek i koniec). | 4000 |
| `tail` | boolean | Zwraca tylko koniec wyjścia; równoważne output=tail, gdy output jest pominięty. | false |
| `merge_stderr` | boolean | Zapisuje stderr razem ze stdout w kolejności zdarzeń. | false |
| `description` | string | Krótki opis polecenia; służy jako label, gdy label jest pominięty. | brak |
| `output` | string: `auto`, `head_tail`, `head`, `tail`, `stderr`, `errors`, `summary`, `none` | Tryb wyjścia w wyniku: auto, head_tail, head, tail, stderr, errors, summary albo none. | auto |
| `output_filter` | string | Wyrażenie regularne; wynik zawiera tylko pasujące wiersze. | brak |
| `filter_context` | integer | Liczba wierszy kontekstu wokół trafień output_filter. | 0 |
| `dedupe_lines` | boolean | Zwija kolejne identyczne wiersze do postaci wiersz (×N). | true |
| `quiet_on_success` | boolean | Przy kodzie wyjścia 0 zwraca tylko wiersz OK bez wyjścia. | false |
| `label` | string | Etykieta job widoczna na liście i w dzienniku. | początek description |
| `max_mem_mb` | integer | Limit pamięci wirtualnej polecenia w MB; na pierwszym planie polecenie działa wtedy w podpowłoce (stan sesji bez zmian); 0 oznacza brak limitu. | 0 |
| `max_cpu_s` | integer | Limit czasu CPU polecenia w sekundach; na pierwszym planie w podpowłoce (stan sesji bez zmian); 0 oznacza brak limitu. | 0 |
| `nice` | integer | Obniżenie priorytetu polecenia (nice), 0–19; na pierwszym planie w podpowłoce (stan sesji bez zmian). | 0 |
| `progress_regex` | string | Wyrażenie regularne z grupą 1 liczbową, przykład: (\d+)%; ostatnie trafienie w wyjściu daje procent postępu w powiadomieniu postępu i w wierszu sta… | wartość DANACO_TOOLS_SHELL_PROGRESS_REGEX (pusta = wyłączone) |
| `notify` | string: `none`, `exit`, `error` | Z background=true: powiadomienie dziennika do klienta po zakończeniu zadania: exit (zawsze), error (tylko kod wyjścia różny od zera) albo none. | wartość DANACO_TOOLS_SHELL_JOBS_NOTIFY (exit) |

Parametry wspólne MCP w schemacie: `verbosity`, `fields`, `format`, `save_to`.

Zachowania MCP (z opisu narzędzia; pozycje sprzeczne z wykazem „Usunąć albo zmienić” nie obowiązują natywnie):

- Sesja bash trwa między wywołaniami: cd, export, source .venv/bin/activate, funkcje i aliasy działają w następnych poleceniach. Nazwana sesja (shell) daje niezależną powłokę; restart=true uruchamia sesję od nowa.
- cwd lub env uruchamia polecenie jednorazowo w podpowłoce (stan sesji bez zmian).
- Pierwszy plan trwa najwyżej 3 s; dłuższe polecenie działa dalej w tle jako job-N (wynik BG, dalej Jobs albo Monitor), a sesja wraca do migawki stanu.
- timeout_s (timeout w ms) to limit całego zadania w tle, domyślnie brak. sleep, wait, watch, tail -f i read -t są zakazane na pierwszym planie.
- background=true (albo run_in_background=true) od razu uruchamia polecenie w tle ze stanem sesji (zmienne, funkcje, katalog); zmiany stanu z tła nie wracają do sesji.
- Pełne wyjście leży w stdoutPath i stderrPath; kod różny od 0 zgłasza pierwszy wiersz EXIT, SIG, LOST albo TIMEOUT.
- exit, błąd przy set -e albo nieustawiona zmienna przy set -u kończą powłokę sesji; następne wywołanie dostaje nową powłokę z migawki stanu.
- progress_regex (grupa 1 liczbowa, przykład: (\d+)%) dodaje procent do powiadomień postępu; notify (exit, error, none) filtruje powiadomienie o końcu zadania w tle.
- Ograniczenia użycia z opisu MCP: NIE należy używać do programów katalogu Danaco z plikami wejściowymi i wyjściowymi; służy do tego ProgramsRun. NIE należy używać do czytania, szukania i edycji plików; służą do tego Read, SearchFile, SearchContent i Edit. NIE należy wpisywać poświadczeń w poleceniu ani w env. NIGDY nie należy uruchamiać poleceń interaktywnych, które czekają na terminal.

Usunąć albo zmienić względem MCP:

- `background`, `run_in_background` — każde wywołanie działa w tle
- reguła 3 sekund i wynik `BG job-N` — potwierdzenie `work-N` wraca od razu
- `shell` → `session_name` (zakaz członu `shell`)
- `save_to` — pełny wynik jest zawsze w pliku sesji
- `notify` — doręczenie jest samoczynne; zostaje jako filtr `exit`/`error`/`none` zdarzenia końcowego wyłącznie wtedy, gdy rdzeń udostępni wyciszenie doręczenia

Ulepszenia (lista kontrolna autora):

- [ ] [znaki] wynik zaczyna się wierszem stanu `OK 0.4s 12L` albo `EXIT 2 0.4s`, potem sam koniec wyjścia (`keep: "tail"`); pomiar MCP `seq 1 2000`: 4407 znaków w kontekście, cel natywny ≤ 1000
- [ ] [znaki] tryb `output=errors` jako domyślny przy kodzie wyjścia różnym od 0: wiersze pasujące do wzorców błędu (`error`, `Error:`, `FAILED`, `Traceback`, `panic`, `✗`) z 2 wierszami kontekstu zamiast całego wyjścia
- [ ] [znaki] `quiet_on_success` domyślnie włączone dla poleceń budowania i instalacji rozpoznanych po pierwszym słowie (`make`, `npm`, `bun install`, `cargo build`, `pip`) — sam wiersz stanu i liczba wierszy
- [ ] [funkcja] `summary_regex`: wyrażenia regularne, których ostatnie trafienia trafiają do wiersza podsumowania (np. `(\d+) pass`, `(\d+) fail`)
- [ ] [funkcja] `progress_regex` zasila `context.emit`, więc postęp jest w zdarzeniach `status` timera bez udziału agenta
- [ ] [funkcja] strażnica przed uruchomieniem: `rejectWaitingCommand` oraz wzorce masowej edycji i usuwania z `native/safety` (`sed -i`, `perl -pi`, `find -delete`, `rm -r`, `>` nadpisujące plik śledzony) ze wskazaniem `Edit`, `Delete`, `Write`
- [ ] [funkcja] odrzucenie poleceń interaktywnych (`vim`, `less`, `top`, `ssh` bez polecenia, `git rebase -i`, `python` bez skryptu) z podpowiedzią wariantu nieinteraktywnego
- [ ] [funkcja] `changed_files`: po poleceniu wykaz plików zmienionych w katalogu roboczym (porównanie `git status --porcelain` przed i po) w `data` oraz jednym wierszu wyniku
- [ ] [sterowanie] limity zasobów domyślne Operatora: `DANACO_TOOLS_TERMINAL_MAX_MEM_MB`, `_MAX_CPU_S`, `_NICE`, `_TIMEOUT_S`; parametry `max_mem_mb`, `max_cpu_s`, `nice` nie mogą ich przekroczyć
- [ ] [sterowanie] `DANACO_TOOLS_CORE_WORK_PARALLEL_BASH` ogranicza liczbę równoległych poleceń; kolejność w jednej sesji terminala zachowana (kolejka na `session_name`)
- [ ] [szybkość] trwały proces `bash` na sesję (bez uruchamiania interpretera na wywołanie), znacznik końca polecenia zamiast odpytywania pliku stanu

### `Jobs` → `Work`

Obsługuje zadania w tle z Bash i PowerShell oraz wywołania innych narzędzi przeniesione w tło po 3 s: stan, wyjście przyrostowe, zatrzymanie, ponowienie, usunięcie zakończonych i stan sesji powłok.

Stan portu TypeScript: `shell/jobs.ts`, `job.ts`, `manager.ts`, `state.ts`, `prune.ts`, `results.ts`, `views.ts` — polecenia `status`, `output`, `stop`, `list`, `rerun`, `purge`, `wait_any`, `shells`; oczekiwanie (`waiting.ts`) do usunięcia.

Parametry MCP (`*` — wymagany):

| Parametr | Typ i wartości | Znaczenie | Domyślnie |
|---|---|---|---|
| `action` * | string: `status`, `output`, `stop`, `list`, `rerun`, `purge`, `wait_any`, `shells` | Operacja: status, output, stop, list, rerun, purge albo shells (sesje bash). Wartość wait_any czeka do wait_s na zakończenie dowolnego zadania w tl… | brak (wymagany) |
| `job_id` | string | Identyfikator job w formacie job-N. | ostatni job w tle; stop i rerun wymagają wartości |
| `since` | integer | Bajt, od którego czytać oba strumienie wyjścia; przy czytaniu przyrostowym służy cursor. | 0 |
| `wait_s` | integer | Sekundy oczekiwania na zdarzenie, najwyżej 3 (reguła 3 sekund). | 0; z wait_for lub until 3 |
| `max_output_chars` | integer | Najwyższa liczba znaków wyjścia w wyniku. | 4000 |
| `wait_for` | string | Wyrażenie regularne; czeka na wiersz od cursor lub since i zwraca pasujące wiersze. | brak |
| `until` | string: `exit`, `output`, `any` | Zdarzenie kończące oczekiwanie: exit, output albo any. | exit przy status, any przy output |
| `output` | string: `auto`, `head_tail`, `head`, `tail`, `stderr`, `errors`, `summary`, `none` | Tryb wyjścia w wyniku: auto, head_tail, head, tail, stderr, errors, summary albo none. | auto |
| `output_filter` | string | Wyrażenie regularne; wynik zawiera tylko pasujące wiersze. | brak |
| `filter_context` | integer | Liczba wierszy kontekstu wokół trafień output_filter. | 0 |
| `dedupe_lines` | boolean | Zwija kolejne identyczne wiersze do postaci wiersz (×N). | true |
| `signal` | string: `TERM`, `INT`, `HUP`, `KILL` | Sygnał dla action=stop: TERM, INT, HUP albo KILL. | TERM |
| `grace_s` | number | Sekundy zwłoki przed wysłaniem KILL przy action=stop. | 5 |
| `progress_regex` | string | Dla status i output: wyrażenie regularne z grupą 1 liczbową, przykład: (\d+)%; ostatnie trafienie w wyjściu zadania daje procent na końcu wiersza s… | wartość zapisana przy starcie zadania albo DANACO_TOOLS_SHELL_PROGRESS_REGEX (bez dopis… |

Parametry wspólne MCP w schemacie: `verbosity`, `fields`, `format`, `cursor`, `save_to`.

Zachowania MCP (z opisu narzędzia; pozycje sprzeczne z wykazem „Usunąć albo zmienić” nie obowiązują natywnie):

- Bez job_id status i output dotyczą ostatniego job w tle; stop i rerun wymagają job_id.
- output zwraca nowe wyjście od cursor (pole next_cursor danych strukturalnych) albo od bajtu since.
- wait_s czeka najwyżej 3 s na koniec job lub nowe wyjście (reguła 3 sekund); dłuższe oczekiwanie wymaga kolejnego wywołania.
- stop wysyła signal do grupy procesów, a po grace_s sekundach KILL; rerun uruchamia to samo polecenie jako nowy job.
- Zadanie wywołania narzędzia („BG job-N” z innego narzędzia) zwraca wynik w output; stop anuluje wywołanie, a rerun jest niedostępny.
- Stan to wiersz: RUN, DONE, FAIL, STOP albo STALL (brak wyjścia dłużej niż 300 s), job_id, kod wyjścia i wiek w sekundach.
- Zakończone job są usuwane po DANACO_TOOLS_SHELL_JOBS_KEEP_DAYS dobach (domyślnie 2).
- wait_any czeka do wait_s na zakończenie dowolnego job w tle i zwraca jego stan jak status; po upływie czasu zwraca OK 0 i wiersz „w toku”.
- progress_regex (grupa 1 liczbowa, przykład: (\d+)%) dopisuje do wiersza stanu procent postępu.
- shells zwraca sesje bash: nazwa, PID, katalog, zajętość i bieżące zadanie.
- Wyniki niosą odnośniki danaco://job/<id>/stdout, stderr i status oraz danaco://jobs.
- Obserwację na żywo wielu zadań naraz z filtrem wierszy daje Monitor.
- Ograniczenia użycia z opisu MCP: NIE należy używać do uruchamiania nowych poleceń; służy do tego Bash. NIE należy odpytywać job w pętli bez wait_s. NIE należy stosować rerun do poleceń nieidempotentnych (wdrożenie, zapis do bazy, wysyłka) bez potwierdzenia.

Usunąć albo zmienić względem MCP:

- polecenie `wait_any` oraz parametry `wait_s`, `wait_for`, `until` — zakaz blokującego oczekiwania
- `job_id` → `work_id`, identyfikator `work-N`
- polecenie `shells` → `sessions`
- `since` (bajt) zastępuje `cursor`; zostaje jedno z nich (`cursor`)

Ulepszenia (lista kontrolna autora):

- [ ] [funkcja] działa na rejestrze zadań rdzenia (`context.work`), więc obejmuje wywołania wszystkich narzędzi, nie tylko terminala
- [ ] [funkcja] polecenie `result`: ponowne doręczenie wyniku zadania z innym `max_chars`, `output`, `output_filter` bez ponownego uruchamiania (czyta `resultPath` i pliki `.stdout`/`.stderr`)
- [ ] [funkcja] polecenie `timers`: wykaz zarejestrowanych timerów długich zadań z czasem następnego zdarzenia; `timer_interval_s` zmienia okres dla jednego zadania w granicach Operatora
- [ ] [funkcja] `stop` z `all=true` oraz filtrem `tool` — zatrzymanie wszystkich zadań albo zadań jednego narzędzia jednym wywołaniem
- [ ] [znaki] `list` w jednym wierszu na zadanie: `work-12 RUN Bash 42s etykieta`; zakończone starsze niż 10 minut zwinięte do licznika; pomiar MCP wykazu 4 zakończonych zadań: 815 znaków, z czego 117 to treść; cel natywny ≤ 120
- [ ] [znaki] `status` bez odnośników zasobów; ścieżki plików wyjścia tylko przy `verbosity=verbose`
- [ ] [sterowanie] polecenia Operatora `pause` i `resume` (wstrzymanie startu zadań z kolejki) oraz `limits` (odczyt bieżących limitów równoległości i priorytetów); zmiana limitów wyłącznie z uprawnieniem Operatora przez `executor.configure`
- [ ] [szybkość] narzędzie sterujące (`control: true`): pomija kolejkę i limit równoległości

### `Monitor` → `Monitor`

Obserwuje na żywo wyjście zadań w tle (jedno zadanie albo wszystkie działające) i zwraca nowe wiersze oraz zdarzenia końca zadań.

Stan portu TypeScript: `shell/monitor.ts`, `notifier.ts` — obserwacja z kursorem i `wait_s`; model odpytywania do zastąpienia subskrypcją.

Parametry MCP (`*` — wymagany):

| Parametr | Typ i wartości | Znaczenie | Domyślnie |
|---|---|---|---|
| `job_id` | string | Zadanie w formacie job-N. | wszystkie działające zadania w tle sesji |
| `pattern` | string | Wyrażenie regularne filtrujące wiersze. | wszystkie wiersze |
| `wait_s` | integer | Najdłuższe oczekiwanie w sekundach, najwyżej 3 (reguła 3 sekund); 0 zwraca stan bieżący bez czekania. | 0 |
| `until` | string: `match`, `exit`, `timeout` | Warunek powrotu: match, exit albo timeout. | match |
| `max_lines` | integer | Najwyższa liczba zwracanych wierszy (ostatnie). | 50 |

Parametry wspólne MCP w schemacie: `verbosity`, `fields`, `format`, `cursor`, `save_to`.

Zachowania MCP (z opisu narzędzia; pozycje sprzeczne z wykazem „Usunąć albo zmienić” nie obowiązują natywnie):

- Bez job_id obserwuje wszystkie działające zadania w tle sesji; wiersze mają przedrostek job-N (job-N! oznacza stderr).
- pattern zawęża wynik do pasujących wierszy (wyrażenie regularne Pythona); zdarzenia końca (DONE, FAIL, STOP) przychodzą zawsze.
- until: match (domyślnie) wraca po pierwszych nowych wierszach lub zdarzeniu, exit czeka na koniec wszystkich obserwowanych zadań, timeout czeka pełne wait_s.
- wait_s wynosi najwyżej 3 s (reguła 3 sekund); dłuższa obserwacja wymaga kolejnych wywołań z cursor.
- cursor z wyniku (pole next_cursor) przy kolejnym wywołaniu zwraca tylko nowe wiersze i nowe zdarzenia.
- Podczas oczekiwania ostatni wiersz trafia do powiadomień postępu klienta.
- Ograniczenia użycia z opisu MCP: NIE należy używać do uruchamiania poleceń; służy do tego Bash. NIE należy używać do zatrzymania zadania; służy do tego Jobs action=stop.

Usunąć albo zmienić względem MCP:

- `wait_s`, `until` — obserwacja nie blokuje; wywołanie rejestruje subskrypcję i kończy się od razu
- `job_id` → `work_id`
- `cursor` — zbędny, zdarzenia niosą tylko nowe wiersze

Ulepszenia (lista kontrolna autora):

- [ ] [funkcja] polecenia `subscribe`, `list`, `cancel`: subskrypcja wyjścia jednego zadania albo wszystkich, z `pattern`; nowe wiersze przychodzą zdarzeniami `status`, koniec zadania zdarzeniem `result` subskrypcji
- [ ] [znaki] ograniczenie częstości i rozmiaru: najwyżej jedno zdarzenie na `min_interval_s` (domyślnie 30) i `max_lines` wierszy na zdarzenie; nadmiar zwinięty do `(+N wierszy)`
- [ ] [funkcja] `pattern_stop`: wyrażenie, po którego trafieniu subskrypcja sama się kończy (np. `listening on`), z doręczeniem wiersza trafienia
- [ ] [funkcja] `on_silence_s`: zdarzenie, gdy zadanie nie pisze nic przez zadany czas (wykrycie zawieszenia) — odliczanie przez `context.clock`
- [ ] [sterowanie] limit liczby aktywnych subskrypcji `DANACO_TOOLS_TERMINAL_MONITOR_MAX` (domyślnie 8); subskrypcja wygasa z końcem zadania

### `PowerShell` → `PowerShell`

Wykonuje polecenie PowerShell (pwsh) na hoście sesji z tym samym modelem pierwszego planu i tła co Bash.

Stan portu TypeScript: `shell/powershell.ts` — parametry jak `Bash` bez sesji nazwanej.

Parametry MCP (`*` — wymagany):

| Parametr | Typ i wartości | Znaczenie | Domyślnie |
|---|---|---|---|
| `command` * | string | Polecenie PowerShell do wykonania. | brak (wymagany) |
| `cwd` | string | Katalog roboczy polecenia. | bieżący katalog sesji bash |
| `timeout_s` | integer | Limit całego zadania w tle w sekundach; po nim zadanie jest zatrzymywane. Pierwszy plan trwa zawsze najwyżej 3 s. | bez limitu |
| `timeout` | integer | Limit całego zadania w tle w milisekundach (równoważnik timeout_s). | bez limitu |
| `background` | boolean | Uruchamia polecenie jako job w tle ze stanem sesji i od razu zwraca jobId. | false |
| `run_in_background` | boolean | Równoważnik background. | false |
| `stdin` | string | Tekst przekazany poleceniu na standardowe wejście, do 1000000 znaków. | brak |
| `env` | object | Dodatkowe zmienne środowiska {nazwa: wartość} z listy dozwolonej (DANACO_SESSION, TMPDIR); bez poświadczeń. | brak |
| `max_output_chars` | integer | Najwyższa liczba znaków wyjścia w wyniku (początek i koniec). | 4000 |
| `tail` | boolean | Zwraca tylko koniec wyjścia; równoważne output=tail, gdy output jest pominięty. | false |
| `merge_stderr` | boolean | Zapisuje stderr razem ze stdout w kolejności zdarzeń. | false |
| `description` | string | Krótki opis polecenia; służy jako label, gdy label jest pominięty. | brak |
| `output` | string: `auto`, `head_tail`, `head`, `tail`, `stderr`, `errors`, `summary`, `none` | Tryb wyjścia w wyniku: auto, head_tail, head, tail, stderr, errors, summary albo none. | auto |
| `output_filter` | string | Wyrażenie regularne; wynik zawiera tylko pasujące wiersze. | brak |
| `filter_context` | integer | Liczba wierszy kontekstu wokół trafień output_filter. | 0 |
| `dedupe_lines` | boolean | Zwija kolejne identyczne wiersze do postaci wiersz (×N). | true |
| `quiet_on_success` | boolean | Przy kodzie wyjścia 0 zwraca tylko wiersz OK bez wyjścia. | false |
| `label` | string | Etykieta job widoczna na liście i w dzienniku. | początek description |
| `max_mem_mb` | integer | Limit pamięci wirtualnej polecenia w MB; na pierwszym planie polecenie działa wtedy w podpowłoce (stan sesji bez zmian); 0 oznacza brak limitu. | 0 |
| `max_cpu_s` | integer | Limit czasu CPU polecenia w sekundach; na pierwszym planie w podpowłoce (stan sesji bez zmian); 0 oznacza brak limitu. | 0 |
| `nice` | integer | Obniżenie priorytetu polecenia (nice), 0–19; na pierwszym planie w podpowłoce (stan sesji bez zmian). | 0 |
| `progress_regex` | string | Wyrażenie regularne z grupą 1 liczbową, przykład: (\d+)%; ostatnie trafienie w wyjściu daje procent postępu w powiadomieniu postępu i w wierszu sta… | wartość DANACO_TOOLS_SHELL_PROGRESS_REGEX (pusta = wyłączone) |
| `notify` | string: `none`, `exit`, `error` | Z background=true: powiadomienie dziennika do klienta po zakończeniu zadania: exit (zawsze), error (tylko kod wyjścia różny od zera) albo none. | wartość DANACO_TOOLS_SHELL_JOBS_NOTIFY (exit) |

Parametry wspólne MCP w schemacie: `verbosity`, `fields`, `format`, `save_to`.

Zachowania MCP (z opisu narzędzia; pozycje sprzeczne z wykazem „Usunąć albo zmienić” nie obowiązują natywnie):

- Każde wywołanie to osobny proces pwsh -NoProfile -NonInteractive; stan nie przechodzi między wywołaniami.
- Pierwszy plan trwa najwyżej 3 s; dłuższe polecenie działa dalej w tle jako job-N (Jobs, Monitor). timeout_s jest limitem całego zadania w tle.
- Polecenia czekające (Start-Sleep, sleep, wait) są zakazane na pierwszym planie; uruchamia się je z background=true.
- Katalog roboczy: cwd albo bieżący katalog sesji bash.
- Ograniczenia użycia z opisu MCP: NIE należy używać do poleceń w maszynie Windows; służy do tego VmWindowsExec. NIE należy używać do poleceń bash; służy do tego Bash.

Usunąć albo zmienić względem MCP:

- `background`, `run_in_background`, reguła 3 sekund — jak w `Bash`
- `save_to`, `notify` — jak w `Bash`

Ulepszenia (lista kontrolna autora):

- [ ] [funkcja] ta sama strażnica co `Bash` ze wzorcami PowerShell: `Start-Sleep`, `Wait-Process`, `Wait-Event`, pętle `while` z odpytywaniem, `Remove-Item -Recurse`, `Set-Content` na wielu plikach, `Clear-Content`
- [ ] [znaki] wyjście czyszczone z sekwencji ANSI, znaku BOM i komunikatów postępu (`$ProgressPreference='SilentlyContinue'` ustawiane przez narzędzie)
- [ ] [funkcja] błąd niekończący (`Write-Error`) podnosi `isError` i trafia do wiersza stanu z liczbą błędów; `$ErrorActionPreference` ustawiane parametrem `on_error` (`stop`, `continue`)
- [ ] [szybkość] trwały proces `pwsh -NoProfile -NonInteractive` na sesję (start `pwsh` trwa setki milisekund na wywołanie)
- [ ] [funkcja] `session_name` jak w `Bash` — zmienne i katalog między wywołaniami

## 3. Program `files`

| | |
|---|---|
| **Program MCP** | `files` — `files/danaco_files/read_tools.py` (1354 wiersze), `write_tools.py` (2534), `search.py` (782), `ops.py` (727), `state.py` (185) |
| **Program natywny** | `native/files` (`Read`, `SearchFile`, `SearchContent`, `Stat`), `native/files/write` (`Write`, `Edit`, `NotebookEdit`), `native/files/delete` (`Delete`, nowe) |
| **Port TypeScript** | `/danaco-nexus/danaco-projects/danaco-code/src/tools/files` — 31 plików, 6846 wierszy, komplet 7 narzędzi |
| **Braki portu** | brak adresowania strukturalnego poza Pythonem, brak alarmu wpływu, planów dwukrokowych, weryfikacji z wycofaniem, kontroli kompletności i kosza; `write-undo.ts` cofa wyłącznie pojedynczą edycję |

### `Read` → `Read`

Czyta plik tekstowy, obraz, PDF albo notebook i zwraca treść z numerami wierszy; odczyt jest zapisywany w stanie sesji.

Stan portu TypeScript: `files/read.ts`, `read-select.ts`, `read-media.ts`, `paging.ts`, `outline.ts`, `json-ops.ts`, `state.ts` — komplet selektorów MCP.

Parametry MCP (`*` — wymagany):

| Parametr | Typ i wartości | Znaczenie | Domyślnie |
|---|---|---|---|
| `file_path` | string | Ścieżka bezwzględna pliku do odczytu. | brak (wymagany, gdy paths jest pominięty) |
| `offset` | integer | Numer pierwszego wiersza; 0 oznacza 1. | 1 |
| `limit` | integer | Liczba wierszy do odczytu. | 2000 |
| `pages` | string | Strony PDF (3, 1-5 albo 2,5-7); najwyżej 20 stron. | pierwsze 20 stron |
| `ranges` | array | Przedziały wierszy [[od, do], ...]; najwyżej 50. | brak |
| `tail` | integer | Liczba ostatnich wierszy pliku. | brak |
| `around` | object | Okolice trafień {pattern: wyrażenie regularne, context: 0–100, domyślnie 3}. | brak |
| `paths` | array | Dodatkowe pliki do odczytu; razem z file_path najwyżej 20. | brak |
| `syntax` | string: `outline`, `symbols` | Wartość outline zwraca zarys pliku; symbols zwraca wyłącznie listę funkcji i klas Pythona z numerami wierszy (bez treści). | brak |
| `symbol` | string | Funkcja lub klasa Pythona do odczytu (Klasa.metoda). | brak |
| `header_only` | boolean | Zwraca tylko rozmiar, sha256, EOL, kodowanie i liczbę wierszy. | false |
| `numbers` | boolean | Dodaje numery wierszy. | true |
| `max_chars` | integer | Najwyższa liczba znaków wyniku. | 10000 |
| `outline_first` | boolean | Zwraca zarys pliku, gdy wywołanie nie ma selektora, offset ani limit. | false |
| `json_path` | string | Ścieżka w pliku JSON (a.b[0].c). | brak |
| `json_depth` | integer | Głębokość podglądu JSON; 1 pokazuje klucze najwyższego poziomu. | brak |
| `diff_since` | string | Początek sha256 poprzedniego odczytu albo last; wynik zawiera diff względem tego odczytu. | brak |
| `known` | object | Znane sha256 plików {ścieżka: początek sha256, co najmniej 6 znaków}; plik zgodny daje wiersz = zamiast treści (odczyt wielu plików). | brak |
| `pdf_mode` | string: `text`, `image` | Tryb PDF: text albo image (strony jako obrazy, najwyżej 3). | text |

Parametry wspólne MCP w schemacie: `verbosity`, `fields`, `format`, `unchanged_since`, `save_to`.

Zachowania MCP (z opisu narzędzia; pozycje sprzeczne z wykazem „Usunąć albo zmienić” nie obowiązują natywnie):

- Zakres treści wybiera jeden selektor: offset z limit, ranges, tail, around, symbol albo json_path.
- Bez selektora wynik ma najwyżej 2000 wierszy i max_chars znaków; dalszą część zwraca offset równy next_offset.
- Pierwszy wiersz wyniku (@ etag=…) zawiera etag; unchanged_since o wartości etag zwraca wynik bez treści, gdy plik nie zmienił się.
- Ścieżki chronione są odrzucane bez ujawnienia zawartości.
- syntax=symbols zwraca tylko listę funkcji i klas Pythona z numerami wierszy, bez treści.
- Ograniczenia użycia z opisu MCP: NIE należy czytać plików binarnych ani katalogów; do listy plików służy SearchFile, do treści wielu plików SearchContent.

Usunąć albo zmienić względem MCP:

- `save_to` — pełny wynik w pliku sesji
- `max_chars` MCP (domyślnie 10000) pokrywa się ze wspólnym `max_chars` (domyślnie 1000)

Ulepszenia (lista kontrolna autora):

- [ ] [znaki] przy pliku dłuższym niż limit i braku selektora wynik to zarys (symbole z numerami wierszy, sekcje Markdown, klucze najwyższego poziomu) i pierwszy fragment, nie ucięta treść; pomiar MCP pliku 400 wierszy: 10115 znaków, cel natywny ≤ 1000 z zarysem
- [ ] [funkcja] `symbol` dla TypeScript, JavaScript, Go, Rust, Java, C i C++ (w MCP tylko Python): granice z warstwy `native/safety` albo usługi `lsp`
- [ ] [funkcja] `section` (nagłówek Markdown), `key` (ścieżka klucza YAML i TOML jak `json_path`), `cell` (komórka notebooka) — odczyt strukturalny celu przed `Edit`
- [ ] [funkcja] `targets`: tablica `{file_path, ranges|symbol|section|key}` — wiele plików i zakresów jednym wywołaniem z podziałem limitu znaków proporcjonalnie do liczby celów
- [ ] [znaki] numery wierszy w postaci `12│` bez wyrównania spacjami; `numbers=false` dla plików danych; zwijanie serii pustych wierszy
- [ ] [funkcja] wynik podaje `sha256` (12 znaków) i zakres wierszy w jednym wierszu końcowym — dane dla `expect_sha256` w `Edit` bez osobnego `Stat`
- [ ] [szybkość] pamięć podręczna treści i zarysu w sesji po `mtime` i rozmiarze; `known` i `unchanged_since` odpowiadają bez czytania pliku
- [ ] [sterowanie] `DANACO_TOOLS_FILES_READ_MAX_BYTES` — górna granica rozmiaru pliku czytanego w całości; większy wymaga selektora

### `SearchFile` → `SearchFile`

Wyszukuje pliki i katalogi po wzorcu glob i zwraca ścieżki posortowane od najnowszych.

Stan portu TypeScript: `files/searchfile.ts`, `glob.ts`, `glob-views.ts` — komplet.

Parametry MCP (`*` — wymagany):

| Parametr | Typ i wartości | Znaczenie | Domyślnie |
|---|---|---|---|
| `pattern` * | string | Wzorzec glob: *, ** (podkatalogi), ?, [abc], {a,b}. | brak (wymagany) |
| `path` | string | Katalog startowy wyszukiwania. | katalog roboczy |
| `sort` | string: `mtime`, `name`, `size` | Klucz sortowania: mtime, name albo size. | mtime |
| `order` | string: `asc`, `desc` | Kierunek sortowania: asc albo desc. | desc dla mtime i size, asc dla name |
| `limit` | integer | Najwyższa liczba wpisów na stronie. | 1000 |
| `offset` | integer | Liczba pominiętych wpisów. | 0 |
| `type` | string: `f`, `d`, `l` | Typ wpisu: f (plik), d (katalog) albo l (dowiązanie). | f |
| `max_depth` | integer | Największa głębokość podkatalogów; 0 oznacza brak limitu. | 0 |
| `newer_than` | string | Tylko wpisy nowsze niż: data ISO, czas względny (2h, 7d) albo ścieżka pliku wzorcowego. | brak |
| `older_than` | string | Tylko wpisy starsze niż: data ISO, czas względny (2h, 7d) albo ścieżka pliku wzorcowego. | brak |
| `include_hidden` | boolean | Uwzględnia wpisy ukryte (nazwa z kropką). | false |
| `respect_gitignore` | boolean | Pomija pliki z .gitignore (tylko type f). | false |
| `exclude` | array | Wzorce wykluczeń w składni gitignore; najwyżej 50. | brak |
| `count_only` | boolean | Zwraca samą liczbę wpisów. | false |
| `group_by` | string: `dir`, `ext`, `none` | Liczniki zamiast listy: dir albo ext; none zwraca listę. | brak |
| `group_depth` | integer | Głębokość grupowania katalogów. | 1 |
| `columns` | array | Kolumny po ścieżce: size, mtime, mode, type, lines. | same ścieżki |
| `path_style` | string: `absolute`, `relative`, `factored` | Ścieżki: absolute, relative albo factored (wspólny prefiks raz). | absolute |
| `view` | string: `list`, `tree`, `sizes` | Widok: list, tree (drzewo z licznikami) albo sizes (drzewo katalogów z sumą rozmiarów i liczbą plików do głębokości group_depth, od największych). | list |
| `exclude_preset` | array | Zestawy wykluczeń: vcs, deps, build, cache albo none. | vcs |

Parametry wspólne MCP w schemacie: `verbosity`, `fields`, `format`, `unchanged_since`, `cursor`, `save_to`.

Zachowania MCP (z opisu narzędzia; pozycje sprzeczne z wykazem „Usunąć albo zmienić” nie obowiązują natywnie):

- Wpisy ukryte (nazwa z kropką) wymagają include_hidden=true albo kropki we wzorcu; wzorzec bezwzględny jest dozwolony.
- Wynik ponad limit jest stronicowany; kolejną stronę zwraca cursor z wiersza końcowego wyniku.
- Ścieżki chronione są pomijane; liczba pominiętych to hidden_by_policy.
- view=sizes zwraca wiersz na katalog (rozmiar, liczba plików, ścieżka; od największych) i wiersz razem; group_depth ogranicza głębokość, type=d jest odrzucane.
- Ograniczenia użycia z opisu MCP: NIE należy używać do szukania treści plików; służy do tego SearchContent.

Usunąć albo zmienić względem MCP:

- `save_to`

Ulepszenia (lista kontrolna autora):

- [ ] [znaki] wspólny przedrostek katalogu wypisany raz w pierwszym wierszu, ścieżki względne w pozostałych; pomiar MCP 50 wpisów: 5432 znaki, cel natywny ≤ 1000
- [ ] [znaki] przy wyniku ponad limit domyślnie widok grupowany (`group_by=dir` z licznikami) i wskazanie pliku z pełną listą
- [ ] [funkcja] `rank`: sortowanie według trafności nazwy względem `query` (dopasowanie rozmyte nazwy pliku) obok `mtime`, `name`, `size`
- [ ] [funkcja] `patterns`: wiele wzorców w jednym wywołaniu z wynikiem pogrupowanym według wzorca
- [ ] [szybkość] przejście drzewa przez `Bun.Glob` albo `rg --files` z wykluczeniami strażnicy (`exclusionGlobs`), bez procesu Pythona; `respect_gitignore` domyślnie włączone w repozytorium git
- [ ] [sterowanie] `DANACO_TOOLS_FILES_SEARCH_MAX_ENTRIES` — limit przeglądanych wpisów z komunikatem o przerwaniu

### `SearchContent` → `SearchContent`

Przeszukuje treść plików wyrażeniem regularnym (ripgrep) i zwraca pliki, liczby albo dopasowane wiersze.

Stan portu TypeScript: `files/searchcontent.ts`, `grep.ts`, `paging.ts` — komplet (ripgrep).

Parametry MCP (`*` — wymagany):

| Parametr | Typ i wartości | Znaczenie | Domyślnie |
|---|---|---|---|
| `pattern` * | string | Wyrażenie regularne ripgrep do wyszukania; najwyżej 5000 znaków. | brak (wymagany) |
| `path` | string | Plik lub katalog do przeszukania. | katalog roboczy |
| `glob` | string | Filtr nazw plików w składni glob (*.py). | brak |
| `type` | string | Typ plików ripgrep (rg --type-list). | brak |
| `output_mode` | string: `content`, `files_with_matches`, `count` | Wynik: files_with_matches (pliki), content (wiersze) albo count (liczby). | files_with_matches |
| `-A` | integer | Wiersze kontekstu po trafieniu, 0–100; tylko output_mode=content. | wartość -C (0) |
| `-B` | integer | Wiersze kontekstu przed trafieniem, 0–100; tylko output_mode=content. | wartość -C (0) |
| `-C` | integer | Wiersze kontekstu przed i po trafieniu, 0–100; tylko output_mode=content. | 0 |
| `-i` | boolean | Ignoruje wielkość liter. | false |
| `-n` | boolean | Numeruje wiersze; tylko output_mode=content. | true |
| `multiline` | boolean | Dopuszcza dopasowanie przez granice wierszy. | false |
| `head_limit` | integer | Najwyższa liczba wierszy wyniku na stronie; 0 oznacza brak limitu. | 1000 |
| `offset` | integer | Liczba pominiętych wierszy wyniku. | 0 |
| `fixed_strings` | boolean | Traktuje pattern jako tekst dosłowny. | false |
| `sort` | string: `path`, `mtime` | Kolejność plików: path albo mtime. | kolejność ripgrep |
| `max_columns` | integer | Najwyższa liczba znaków w wierszu wyniku; dłuższy wiersz jest obcinany. | 500 |
| `max_count_per_file` | integer | Najwyższa liczba trafień w jednym pliku; 0 oznacza brak limitu. | 0 |
| `files_without_match` | boolean | Zwraca pliki bez trafień. | false |
| `adaptive` | boolean | Zwraca liczniki zamiast treści, gdy trafień jest więcej niż 50. | false |
| `count_by` | string: `file`, `dir`, `ext` | Liczniki grupowane według file, dir albo ext. | brak |
| `dedupe_lines` | boolean | Zwija identyczne wiersze z liczbą wystąpień. | false |
| `only_matching` | boolean | Zwraca same dopasowane fragmenty; tylko output_mode=content. | false |
| `trim` | boolean | Usuwa białe znaki z początku i końca wierszy. | false |
| `enclosing` | boolean | Dodaje nazwę obejmującej funkcji lub klasy Pythona. | false |
| `paths` | array | Dodatkowe pliki do przeszukania; najwyżej 200. | brak |

Parametry wspólne MCP w schemacie: `verbosity`, `fields`, `format`, `unchanged_since`, `cursor`, `save_to`.

Zachowania MCP (z opisu narzędzia; pozycje sprzeczne z wykazem „Usunąć albo zmienić” nie obowiązują natywnie):

- Kontekst trafień (-A, -B, -C) działa z output_mode=content; paths dodaje kolejne pliki do path.
- Wynik ponad head_limit jest stronicowany; kolejną stronę zwraca cursor z wiersza końcowego wyniku.
- Ścieżki chronione są pomijane; liczba pominiętych to hidden_by_policy.
- Ograniczenia użycia z opisu MCP: NIE należy używać do listy plików po nazwie; służy do tego SearchFile.

Usunąć albo zmienić względem MCP:

- `save_to`

Ulepszenia (lista kontrolna autora):

- [ ] [znaki] grupowanie trafień według pliku: ścieżka raz, pod nią `wiersz: treść`; pomiar MCP 40 plików z trafieniem: 4329 znaków bezwzględnych ścieżek, cel natywny ≤ 1000 dzięki wspólnemu przedrostkowi
- [ ] [znaki] `adaptive` domyślnie: mało trafień → treść z kontekstem, dużo → liczniki na plik i katalog z 3 pierwszymi trafieniami
- [ ] [funkcja] `enclosing` dla wszystkich języków z `native/safety` (w MCP tylko Python): nazwa funkcji albo klasy obejmującej trafienie
- [ ] [funkcja] `scope`: `code`, `comments`, `strings` — wyszukiwanie świadome składni (wspólny rozbiór z zamianą masową)
- [ ] [funkcja] `rank`: definicje przed użyciami, pliki źródłowe przed testami i dokumentacją, pliki generowane na końcu
- [ ] [funkcja] `patterns`: kilka wzorców jednym wywołaniem (`rg -e A -e B`) z licznikami na wzorzec
- [ ] [szybkość] jedno uruchomienie `rg --json` przez `context.spawn` ze strumieniowym odczytem i przerwaniem po osiągnięciu limitu; wykluczenia ścieżek chronionych jako `--glob`
- [ ] [sterowanie] `DANACO_TOOLS_FILES_SEARCH_TIMEOUT_S` i limit rozmiaru przeszukiwanego pliku

### `Stat` → `Stat`

Zwraca metadane wielu ścieżek bez czytania treści: istnienie, typ, rozmiar, czas zmiany, sha256.

Stan portu TypeScript: `files/stat.ts` — komplet.

Parametry MCP (`*` — wymagany):

| Parametr | Typ i wartości | Znaczenie | Domyślnie |
|---|---|---|---|
| `paths` * | array | Ścieżki do sprawdzenia; najwyżej 200. | brak (wymagany) |
| `columns` | array | Kolumny: exists, type, size, mtime, mode, account, symlink, sha256, lines, encoding, eol, protected. | type, size, mtime |
| `hash` | boolean | Dodaje sha256 plików. | false |
| `known` | object | Znane sha256 {ścieżka: początek sha256}; plik zgodny ma w wierszu =. | brak |

Parametry wspólne MCP w schemacie: `verbosity`, `fields`, `format`, `unchanged_since`.

Zachowania MCP (z opisu narzędzia; pozycje sprzeczne z wykazem „Usunąć albo zmienić” nie obowiązują natywnie):

- Ścieżka nieistniejąca ma w wierszu missing; ścieżka chroniona ma protected i żadnych metadanych.
- Wiersz wyniku: ścieżka, tabulator, wartości kolumn rozdzielone tabulatorem.
- Ograniczenia użycia z opisu MCP: NIE należy używać do odczytu treści; służy do tego Read.

Ulepszenia (lista kontrolna autora):

- [ ] [znaki] bez bloków odnośników zasobów: pomiar MCP jednej ścieżki to 372 znaki, z czego 175 to treść (w tym 51 znaków wiersza z nazwą agenta); cel natywny ≤ 130
- [ ] [funkcja] `paths` przyjmuje wzorce glob (do 200 wyników) — metadane wielu plików bez `SearchFile`
- [ ] [funkcja] kolumna `git` (stan pliku: czysty, zmieniony, nieśledzony, ignorowany) i `symbols` (liczba symboli) dla szybkiej oceny przed odczytem
- [ ] [funkcja] wiersz podsumowania: liczba ścieżek, suma rozmiarów, liczba brakujących i chronionych
- [ ] [szybkość] `stat` równoległy przez `Promise.all`, skrót `sha256` strumieniowo tylko dla żądanych kolumn

### `Write` → `Write`

Zapisuje plik atomowo: tworzy, nadpisuje albo dopisuje treść na końcu lub na początku; wynik zawiera sha256, rozmiar i liczbę zmienionych wierszy.

Stan portu TypeScript: `files/write.ts`, `write-io.ts`, `write-doc.ts`, `write-undo.ts`, `diff.ts` — komplet.

Parametry MCP (`*` — wymagany):

| Parametr | Typ i wartości | Znaczenie | Domyślnie |
|---|---|---|---|
| `file_path` * | string | Ścieżka pliku do zapisu. | brak (wymagany) |
| `content` | string | Treść do zapisania; wyklucza content_from. | brak |
| `mode` | string: `create`, `overwrite`, `append`, `prepend` | Tryb zapisu: create, overwrite, append albo prepend. | overwrite |
| `expect_sha256` | string | Oczekiwany sha256 pliku (8–64 znaki szesnastkowe); niezgodny odrzuca zapis. | brak |
| `mkdir_parents` | boolean | Tworzy brakujące katalogi nadrzędne. | false |
| `mode_octal` | string | Prawa pliku w zapisie ósemkowym (0644). | prawa istniejącego pliku; nowy plik 0666 bez bitów umask |
| `eol` | string: `keep`, `lf`, `crlf` | Końce wierszy treści: keep, lf albo crlf. | keep (CRLF tylko, gdy istniejący plik używa CRLF) |
| `skip_if_identical` | boolean | Pomija zapis, gdy treść jest identyczna z plikiem. | true |
| `content_from` | string | Ścieżka pliku z treścią do zapisania; wyklucza content. | brak |
| `diff` | string: `none`, `stat`, `unified` | Diff w wyniku: none, stat albo unified. | stat (unified przy dry_run=true) |
| `validate` | string: `off`, `warn`, `reject` | Kontrola składni json, toml, xml i py: off, warn albo reject. | warn |
| `dry_run` | boolean | Zwraca diff, walidację i rozmiar bez zapisu. | false |

Parametry wspólne MCP w schemacie: `verbosity`.

Zachowania MCP (z opisu narzędzia; pozycje sprzeczne z wykazem „Usunąć albo zmienić” nie obowiązują natywnie):

- Treść pochodzi z dokładnie jednego z pól content i content_from.
- Nadpisanie istniejącego pliku wymaga odczytu pliku w sesji przed zapisem albo zgodnego expect_sha256; plik zmieniony po odczycie jest odrzucany.
- mode=create kończy się błędem exists, gdy plik istnieje.
- Ograniczenia użycia z opisu MCP: NIE należy używać do zmiany fragmentu istniejącego pliku; służy do tego Edit. NIE należy zapisywać sekretów ani plików w ścieżkach chronionych.

Ulepszenia (lista kontrolna autora):

- [ ] [bezpieczeństwo] nadpisanie istniejącego pliku przechodzi analizę wpływu `native/safety`: wykaz symboli, kluczy i sekcji, które znikają względem poprzedniej treści; elementy usuwane niewymienione w `intended` wstrzymują zapis alarmem
- [ ] [bezpieczeństwo] `validate` domyślnie `reject` dla JSON, YAML, TOML i kodu z dostępnym parserem; błąd po zapisie → samoczynne wycofanie z plikiem, wierszem i komunikatem
- [ ] [bezpieczeństwo] migawka poprzedniej treści i wpis dziennika operacji; wynik podaje identyfikator operacji dla `Undo`
- [ ] [funkcja] `files`: wsad wielu plików jako jedna transakcja (wszystko albo nic)
- [ ] [bezpieczeństwo] wsad `files` zmieniający istniejące pliki zwraca podgląd z planem (W7.5), wykonanie `action=apply` z `plan_id`; plan traci ważność po zmianie któregokolwiek pliku; same nowe pliki zapisuje jeden krok; `action=plan` daje plan także dla samych nowych plików
- [ ] [funkcja] `target`: zapis strukturalny — zastąpienie wartości klucza JSON, YAML, TOML albo sekcji Markdown bez podawania całego pliku
- [ ] [znaki] wynik jednowierszowy: `OK ścieżka +12 -3 sha=ab12cd34ef56 op=op-7`; różnica tylko przy `diff=unified`
- [ ] [funkcja] zachowanie stylu pliku: BOM, końce wierszy, końcowy znak nowego wiersza, prawa pliku
- [ ] [sterowanie] `DANACO_TOOLS_FILES_WRITE_SCOPE` — korzenie zapisu; zapis poza nimi wymaga zgody `context.permission`

### `Edit` → `Edit`

Edytuje plik: zamienia fragment, zastępuje zakres wierszy albo wstawia tekst; zapis atomowy; wynik zawiera sha256, liczbę zamian i identyfikator undo.

Stan portu TypeScript: `files/edit.ts`, `edit-plan.ts`, `edit-diagnose.ts`, `diff.ts`, `write-undo.ts`, `ops.ts` — komplet, w tym `edits` transakcyjne i `undo`.

Parametry MCP (`*` — wymagany):

| Parametr | Typ i wartości | Znaczenie | Domyślnie |
|---|---|---|---|
| `file_path` * | string | Ścieżka pliku do edycji. | brak (wymagany) |
| `old_string` | string | Fragment do zastąpienia; pusty napis w nieistniejącym pliku tworzy plik. | brak |
| `new_string` | string | Tekst zastępczy; pusty napis usuwa fragment. | brak |
| `replace_all` | boolean | Zastępuje wszystkie dopasowania old_string; wyklucza occurrence. | false |
| `dry_run` | boolean | Zwraca diff bez zapisu. | false |
| `expect_sha256` | string | Oczekiwany sha256 pliku (8–64 znaki szesnastkowe); niezgodny odrzuca zmianę. | brak |
| `occurrence` | integer | Numer dopasowania do zastąpienia; wyklucza replace_all. | brak |
| `regex` | boolean | Traktuje old_string jako wyrażenie regularne, a new_string może zawierać grupy; wyklucza whitespace. | false |
| `expected_count` | integer | Wymagana liczba dopasowań; inna liczba odrzuca zmianę. | brak |
| `diff` | string: `none`, `stat`, `unified` | Diff w wyniku: none, stat albo unified. | stat (unified przy dry_run=true) |
| `context_lines` | integer | Liczba wierszy kontekstu wokół zmiany w wyniku, 0–50. | 0 |
| `line_range` | array | Zakres wierszy [od, do] zastępowany przez new_string. | brak |
| `insert_after` | string | Wiersz kotwicy, po którym wstawiany jest new_string. | brak |
| `insert_before` | string | Wiersz kotwicy, przed którym wstawiany jest new_string. | brak |
| `at_line` | integer | Numer wiersza: pozycja wstawienia albo zawężenie kotwicy. | brak |
| `in_lines` | array | Zakres wierszy [od, do], w którym szukany jest old_string. | cały plik |
| `whitespace` | string: `exact`, `trailing`, `indent`, `normalize` | Tolerancja białych znaków: exact, trailing, indent albo normalize. | exact |
| `undo` | string | Identyfikator undo z wyniku edycji; przywraca poprzednią treść. | brak |
| `on_missing` | string: `error`, `skip` | Zachowanie przy braku dopasowania: error albo skip. | error |
| `validate` | string: `off`, `warn`, `reject` | Kontrola składni json, toml, xml i py: off, warn albo reject. | warn |
| `edits` | array | Zmiany wykonywane transakcyjnie (wszystkie albo żadna); wyklucza pola pojedynczej zmiany. | brak |

Parametry wspólne MCP w schemacie: `verbosity`, `save_to`.

Zachowania MCP (z opisu narzędzia; pozycje sprzeczne z wykazem „Usunąć albo zmienić” nie obowiązują natywnie):

- Sposób zmiany to dokładnie jedno z: old_string z new_string, line_range, insert_after albo insert_before (z at_line), edits, undo.
- old_string musi pasować jednoznacznie; przy wielu dopasowaniach działają replace_all, occurrence, in_lines i expected_count.
- edits wykonuje serię zmian transakcyjnie: wszystko albo nic; błąd wskazuje niepasującą zmianę.
- Edycja wymaga odczytu pliku w sesji przed zmianą albo zgodnego expect_sha256; brak dopasowania zwraca błąd z najbliższym fragmentem pliku.
- Ograniczenia użycia z opisu MCP: NIE należy używać do zapisu całego pliku; służy do tego Write. NIE należy edytować plików w ścieżkach chronionych ani powtarzać odrzuconej zmiany bez poprawki.

Usunąć albo zmienić względem MCP:

- `undo` jako parametr `Edit` — cofanie przejmuje narzędzie `Undo` (parametr zostaje jako zgodność i wywołuje tę samą warstwę)
- `save_to`

Ulepszenia (lista kontrolna autora):

- [ ] [bezpieczeństwo] adresowanie strukturalne: `target` = `{symbol}`, `{key}`, `{section}`, `{cell}`; granice wyznacza `native/safety`; `old_string` szukany wyłącznie w granicach celu
- [ ] [bezpieczeństwo] dopasowanie odporne domyślnie (`whitespace=normalize` z zachowaniem wcięcia i końców wierszy pliku); odmowa wyłącznie przy niejednoznaczności, z wykazem kandydatów (wiersz, 60 znaków kontekstu, obejmujący symbol)
- [ ] [bezpieczeństwo] alarm przed zapisem także dla pojedynczej zmiany: gdy różnica dotyka wierszy poza elementem wskazanym w `target` albo poza symbolem obejmującym `old_string`, wynik zaczyna się blokiem `ALARM` z wykazem elementów, zapis wstrzymany; kontynuacja z `intended: [...]`
- [ ] [bezpieczeństwo] zamiana świadoma składni: `scope` (`code`, `comments`, `strings`, `all`) i `whole_identifier` (domyślnie true przy `replace_all`)
- [ ] [funkcja] polecenia `plan` i `apply` dla zamiany masowej i zmiany wieloplikowej (`files`, `glob`): podgląd z `plan_id`, listą plików, liczbą zmian i próbką różnic; plan nieważny po zmianie plików
- [ ] [bezpieczeństwo] weryfikacja po zapisie: składnia oraz diagnostyka przed i po (usługa `lsp`, gdy podłączona); nowy błąd → wycofanie z przyczyną i miejscem
- [ ] [bezpieczeństwo] kontrola kompletności po zmianie identyfikatora: wykaz pozostałych wystąpień starej nazwy w kodzie, importach, konfiguracji, dokumentacji i testach
- [ ] [znaki] wynik: `OK ścieżka:120-134 +3 -2 sha=… op=op-8` oraz najwyżej 6 wierszy różnicy; pełna różnica w pliku sesji
- [ ] [szybkość] jedno czytanie pliku na wywołanie, rozbiór składni z pamięci podręcznej sesji po skrócie treści

### `NotebookEdit` → `NotebookEdit`

Odczytuje i zmienia notebook Jupyter (nbformat 4): komórki, wyjścia, eksport; zapis atomowy.

Stan portu TypeScript: `files/notebook.ts`, `notebook-model.ts` — polecenia `read`, `replace`, `insert`, `delete`, `move`, `clear_outputs`, `normalize`, `export`, `copy`, `ops`.

Parametry MCP (`*` — wymagany):

| Parametr | Typ i wartości | Znaczenie | Domyślnie |
|---|---|---|---|
| `file_path` * | string | Ścieżka pliku .ipynb. | brak (wymagany) |
| `action` * | string: `read`, `replace`, `insert`, `delete`, `move`, `clear_outputs`, `normalize`, `export`, `copy`, `ops` | Operacja: read, replace, insert, delete, move, copy, clear_outputs, normalize, export albo ops. | brak (wymagany) |
| `cell_id` | string | Identyfikator komórki (litery, cyfry, _ i -; do 64 znaków). | brak |
| `index` | integer | Numer komórki od 0; dla insert pozycja nowej komórki. | brak |
| `new_index` | integer | Docelowa pozycja komórki dla move i copy. | brak (copy wstawia po oryginale) |
| `cell_type` | string: `code`, `markdown`, `raw` | Typ komórki: code, markdown albo raw. | code przy insert |
| `source` | string | Nowa treść komórki. | brak |
| `view` | string: `full`, `outline` | Widok odczytu: full albo outline (zarys). | full |
| `index_range` | array | Zakres numerów komórek [od, do] w odczycie. | wszystkie komórki |
| `cell_ids` | array | Identyfikatory komórek do odczytu. | wszystkie komórki |
| `outputs` | string: `none`, `summary`, `text`, `full` | Wyjścia w odczycie: none, summary, text albo full. | summary |
| `find` | string | Tekst wyszukiwany w źródłach komórek przy odczycie; zwraca tylko komórki zawierające tekst. | brak |
| `source_max_chars` | integer | Najwyższa liczba znaków źródła komórki w odczycie; 0 oznacza brak limitu. | 2000 |
| `ops` | array | Operacje wykonywane w jednym zapisie, gdy action=ops. | brak |
| `expect_sha256` | string | Oczekiwany sha256 pliku (8–64 znaki szesnastkowe); niezgodny odrzuca zmianę. | brak |
| `export_format` | string: `py`, `md` | Format eksportu: py albo md. | py |

Parametry wspólne MCP w schemacie: `verbosity`, `format`, `unchanged_since`, `save_to`.

Zachowania MCP (z opisu narzędzia; pozycje sprzeczne z wykazem „Usunąć albo zmienić” nie obowiązują natywnie):

- Komórkę wskazuje cell_id albo index (numeracja od 0); insert wstawia po komórce cell_id albo na pozycji index.
- action=read zwraca źródła i podsumowanie wyjść (obraz jako znacznik rozmiaru); action=ops wykonuje listę operacji w jednym zapisie.
- Zmiana wymaga odczytu pliku .ipynb w sesji (action=read) przed zmianą albo zgodnego expect_sha256.
- Komórki bez poprawnego albo z powtórzonym id (nbformat_minor od 5) dostają nowe id przy zapisie i przy normalize.
- Ograniczenia użycia z opisu MCP: NIE należy używać do uruchamiania komórek ani do plików innych niż .ipynb; służą do tego Bash oraz Read, Write i Edit. NIE należy zmieniać notebook w ścieżce chronionej.

Ulepszenia (lista kontrolna autora):

- [ ] [bezpieczeństwo] `delete`, `clear_outputs` wielu komórek i `ops` w dwóch krokach (`plan`, `apply`) z wykazem komórek i liczbą wierszy źródła
- [ ] [bezpieczeństwo] alarm, gdy `replace` zmienia komórkę inną niż wskazana `cell_id` (rozbieżność `index` i `cell_id`) albo usuwa wyjścia niewymienione w wywołaniu
- [ ] [bezpieczeństwo] weryfikacja po zapisie: poprawność nbformat 4, unikalność identyfikatorów komórek, składnia Pythona komórek kodu; błąd → wycofanie
- [ ] [funkcja] `find` z `scope` (`source`, `outputs`) i zamianą w źródłach komórek świadomą składni
- [ ] [znaki] `read` domyślnie `view=outline`: indeks, typ, identyfikator, pierwszy wiersz, liczba wierszy, znacznik wyjścia; pełne źródło tylko wskazanych komórek
- [ ] [funkcja] migawka i `Undo` jak w `Edit`; zachowanie wcięcia JSON i kolejności kluczy pliku, aby różnica w git obejmowała wyłącznie zmienione komórki

## 4. Program `web`

| | |
|---|---|
| **Program MCP** | `web` — `web/danaco_web/render.py` (1107 wierszy), `http.py` (825), `fetch.py` (361), `search.py` (240) |
| **Program natywny** | `native/web` (`Fetch`, `SearchWeb`) |
| **Port TypeScript** | `/danaco-nexus/danaco-projects/danaco-code/src/tools/web` — 21 plików, 3995 wierszy, oba narzędzia; `batch.ts` zawiera pobieranie wielu adresów |
| **Braki portu** | brak wyboru fragmentu zapytaniem; testy portu wymagają przeglądu pod kątem pracy bez sieci |

### `Fetch` → `Fetch`

Pobiera stronę lub dane spod adresu http/https i zwraca treść jako markdown, tekst, nagłówki HTTP, odnośniki albo metadane.

Stan portu TypeScript: `web/fetch.ts`, `single.ts`, `batch.ts`, `http.ts`, `transport.ts`, `url.ts`, `html.ts`, `content.ts`, `render.ts`, `renderer.ts`, `tables.ts`, `select.ts`, `cache.ts`, `mask.ts` — komplet; `batch.ts` zawiera pobieranie wielu adresów (poza schematem MCP).

Parametry MCP (`*` — wymagany):

| Parametr | Typ i wartości | Znaczenie | Domyślnie |
|---|---|---|---|
| `url` * | string | Adres http lub https do pobrania. | brak (wymagany) |
| `method` | string: `GET`, `HEAD` | Metoda: GET albo HEAD (HEAD wymaga result_format headers lub meta; domyślnie headers). | GET |
| `result_format` | string: `markdown`, `text`, `raw`, `headers`, `links`, `headings`, `meta`, `tables` | Wynik: markdown/text/raw/headers/links/headings/meta/tables. | markdown |
| `table` | integer | Numer tabeli (od 1) przy result_format=tables. | wszystkie |
| `main_only` | boolean | Zwraca tylko treść główną, bez nawigacji, stopek i skryptów. | true |
| `links` | string: `inline`, `list`, `none` | Odnośniki: inline (w tekście), list (przypisy) albo none (usunięte). | inline |
| `images` | string: `drop`, `alt` | Obrazy: drop (pominięte) albo alt (tekst alternatywny). | alt |
| `section` | string | Tekst nagłówka sekcji do zwrócenia; reszta strony jest pomijana. | cała strona |
| `find` | string | Wyrażenie regularne (do 300 znaków); wynik zawiera tylko pasujące akapity z kontekstem. | brak |
| `find_context` | integer | Liczba akapitów kontekstu wokół trafienia find. | 1 |
| `json_path` | string | Wycinek treści JSON (items[0].name albo data[*].id). | cała treść |
| `outline_first` | boolean | Zwraca zarys z nagłówkami zamiast treści strony. | false |
| `max_bytes` | integer | Największy fragment wyniku w bajtach UTF-8; dalszą część zwraca wywołanie z offset. | 9500 |
| `offset` | integer | Początek fragmentu wyniku w bajtach UTF-8. | 0 |
| `timeout_s` | number | Timeout pobrania w sekundach. | 30 |
| `follow_redirects` | boolean | Podąża za przekierowaniami z ponowną kontrolą hosta. | true |
| `cache` | string: `use`, `revalidate`, `bypass`, `only` | Pamięć podręczna: use, revalidate (zawsze warunkowe GET), bypass albo only (bez sieci; bez wpisu błąd not_found). | use |
| `retries` | integer | Liczba retry po błędzie sieci, 429 i 5xx. | 1 |
| `links_filter` | string | Wyrażenie regularne zawężające odnośniki przy result_format=links. | brak |
| `same_host` | boolean | Przy result_format=links zwraca tylko odnośniki do tego samego hosta. | false |
| `headers` | object | Dodatkowe nagłówki żądania {nazwa: wartość} z listy dozwolonej. | brak |

Parametry wspólne MCP w schemacie: `verbosity`, `fields`, `format`, `unchanged_since`, `save_to`.

Zachowania MCP (z opisu narzędzia; pozycje sprzeczne z wykazem „Usunąć albo zmienić” nie obowiązują natywnie):

- Wynik to sama treść strony, bez streszczenia modelem; długą stronę czytają offset z max_bytes.
- Informację bez treści zwracają result_format=headers, result_format=meta i method=HEAD.
- result_format=tables zwraca tabele HTML jako tabele markdown z numerem i nagłówkiem sekcji; table wybiera jedną z nich.
- Adresy prywatne, lokalne i metadane chmury są zablokowane; host jest sprawdzany ponownie po każdym przekierowaniu.
- Powtórne pobranie tego samego adresu korzysta z pamięci podręcznej (ETag, If-Modified-Since); cache=bypass wymusza pobranie.
- Pierwszy wiersz wyniku (@ etag=…) zawiera etag; unchanged_since o wartości etag zwraca wynik bez treści, gdy strona nie zmieniła się.
- Pliki binarne (obrazy, PDF, archiwa) nie są pobierane; dla nich działają tylko result_format=headers i meta.
- headers przyjmuje tylko Accept, Accept-Language, Cache-Control, If-None-Match, If-Modified-Since, Range, Referer i User-Agent.
- Ograniczenia użycia z opisu MCP: NIE należy używać do plików lokalnych; służy do tego Read. NIE należy obchodzić blokady adresów ani przesyłać haseł i tokenów w headers.

Usunąć albo zmienić względem MCP:

- `save_to`
- `max_bytes` i `offset` w bajtach — stronicowanie przejmuje `max_chars` i plik pełnego wyniku; `offset` zostaje dla zgodności

Ulepszenia (lista kontrolna autora):

- [ ] [znaki] `query`: zapytanie tekstowe wybierające najtrafniejsze akapity strony (ranking BM25 po akapitach) zamiast całej treści — typowy wynik mieści się w 1000 znaków
- [ ] [znaki] `outline_first` domyślnie włączone, gdy treść przekracza limit: spis nagłówków z rozmiarami sekcji i pierwszy akapit; dalszy odczyt przez `section`
- [ ] [funkcja] `urls`: do 10 adresów jednym wywołaniem, pobieranych równolegle, z podziałem limitu znaków i wspólnym `query`
- [ ] [znaki] `main_only` z usuwaniem banerów zgody, nawigacji okruszkowej, bloków „powiązane artykuły” i powtórzonych odnośników; odnośniki jako przypisy numerowane tylko dla trafionych akapitów
- [ ] [szybkość] pamięć podręczna sesji w `$DANACO_SESSION/native/web/` z rewalidacją warunkową (`ETag`, `Last-Modified`); ponowny odczyt innej sekcji tej samej strony bez sieci
- [ ] [funkcja] blokada adresów prywatnych i lokalnych sprawdzana po każdym przekierowaniu i po rozwiązaniu nazwy (ochrona przed zmianą adresu między kontrolą a połączeniem)
- [ ] [sterowanie] `DANACO_TOOLS_WEB_ALLOWED_HOSTS`, `_BLOCKED_HOSTS`, `_MAX_RESPONSE_BYTES`, `_TIMEOUT_S`; postęp wsadu przez `context.emit`

### `SearchWeb` → `SearchWeb`

Wyszukuje w sieci i zwraca listę wyników: tytuł, adres i fragment.

Stan portu TypeScript: `web/search.ts` — komplet (HTML DuckDuckGo przez klienta `Fetch`).

Parametry MCP (`*` — wymagany):

| Parametr | Typ i wartości | Znaczenie | Domyślnie |
|---|---|---|---|
| `query` * | string | Zapytanie wyszukiwarki (do 500 znaków). | brak (wymagane) |
| `limit` | integer | Największa liczba wyników (1–10). | 8 |
| `site` | string | Domena, do której zawęża się wyszukiwanie (example.org). | cała sieć |
| `lang` | string | Język wyników jako kod (pl, en, en-US). | ustawienie dostawcy |

Parametry wspólne MCP w schemacie: `verbosity`, `fields`, `format`, `unchanged_since`, `cursor`, `save_to`.

Zachowania MCP (z opisu narzędzia; pozycje sprzeczne z wykazem „Usunąć albo zmienić” nie obowiązują natywnie):

- Wyszukiwarką jest HTML DuckDuckGo bez klucza API; żądanie przechodzi przez klient HTTP i zabezpieczenia adresów (SSRF) narzędzia Fetch.
- Do dostawcy trafia wyłącznie zapytanie (z operatorem site:, gdy podano site) oraz, gdy podano lang, region i język.
- Treść znalezionej strony pobiera Fetch z adresem wyniku; SearchWeb zwraca tylko tytuły, adresy i fragmenty.
- limit ogranicza liczbę wyników (1–10; dostawca zwraca jedną stronę); site zawęża wyszukiwanie do domeny.
- Ograniczenia użycia z opisu MCP: NIE należy używać do pobierania znanego adresu; służy do tego Fetch. NIE należy umieszczać w zapytaniu haseł, tokenów ani danych poufnych.

Usunąć albo zmienić względem MCP:

- `save_to`

Ulepszenia (lista kontrolna autora):

- [ ] [znaki] wynik w 2 wierszach na pozycję: `N. tytuł — host/ścieżka` i fragment do 160 znaków; parametry śledzące w adresach usuwane
- [ ] [funkcja] `queries`: do 5 zapytań jednym wywołaniem ze scaleniem i usunięciem powtórzonych adresów
- [ ] [funkcja] `fetch_top`: pobranie treści N pierwszych wyników (przez wspólnego klienta, z `query` do wyboru akapitów) w tym samym wywołaniu
- [ ] [funkcja] `exclude_sites` i `since` (ograniczenie daty, gdy dostawca je obsługuje)
- [ ] [szybkość] pamięć podręczna wyników w sesji (klucz: zapytanie, `site`, `lang`) z terminem ważności `DANACO_TOOLS_WEB_SEARCH_CACHE_TTL_S`

## 5. Program `tasks`

| | |
|---|---|
| **Program MCP** | `tasks` — `tasks/danaco_tasks/store.py` (891 wierszy), `tools.py` (681), `views.py` (517) |
| **Program natywny** | `native/tasks` (`TaskCreate`, `TaskGet`, `TaskList`, `TaskUpdate`), `native/tasks/dispatch` (`TaskDispatch`, nowe) |
| **Port TypeScript** | `/danaco-nexus/danaco-projects/danaco-code/src/tools/tasks` — 17 plików, 2843 wiersze, komplet 4 narzędzi z tablicą `tasks.md` (`mirror.ts`) |
| **Braki portu** | brak sprawdzalnego `done_when`, zakresu zapisu i budżetu na zadaniu |

### `TaskCreate` → `TaskCreate`

Tworzy zadanie albo wsad zadań na liście sesji z zależnościami, priorytetem, tagami i przypisaniem; zwraca numer zadania albo listę numerów.

Stan portu TypeScript: `tasks/create.ts`, `store.ts`, `validation.ts`, `graph.ts`, `mirror.ts` — komplet, w tym wsad `tasks` i `dedupe`.

Parametry MCP (`*` — wymagany):

| Parametr | Typ i wartości | Znaczenie | Domyślnie |
|---|---|---|---|
| `subject` | string | Temat zadania w trybie pojedynczym. | brak (wymagany, gdy tasks jest pominięty) |
| `description` | string | Opis zadania: zakres i kryterium wykonania. | brak |
| `activeForm` | string | Forma czynna tematu do paska postępu (Piszę testy). | brak |
| `status` | string: `pending`, `in_progress`, `completed`, `blocked`, `cancelled` | Status początkowy zadania. | pending |
| `priority` | string: `low`, `normal`, `high`, `urgent` | Priorytet: low, normal, high albo urgent. | normal |
| `tags` | array | Tagi zadania (najwyżej 20; litery, cyfry, . : / # + @ -). | brak |
| `blockedBy` | array | Numery zadań blokujących (to zadanie czeka na ich zamknięcie). | brak |
| `blocks` | array | Numery zadań czekających na zamknięcie tego zadania. | brak |
| `owner` | string | Przypisanie zadania: numer agenta albo nazwa adresata; pusty napis usuwa przypisanie. | brak |
| `metadata` | object | Dane dodatkowe (obiekt JSON) do 8192 znaków; w zmianie null usuwa klucz. | brak |
| `ref` | string | Lokalna nazwa zadania we wsadzie (litera, potem litery, cyfry, _ . -). | brak |
| `tasks` | array | Wsad do 200 zadań z polami jak w trybie pojedynczym. | brak |
| `dedupe` | boolean | Zwraca istniejące otwarte zadanie o tym samym temacie zamiast kopii. | false |
| `done_when` | string | Kryterium ukończenia widoczne w karcie zadania. | brak |
| `due` | string | Termin RRRR-MM-DD albo RRRR-MM-DDTGG:MM. | brak |
| `estimate_min` | integer | Szacunek pracy w minutach. | brak |
| `parent_id` | string | Numer zadania nadrzędnego (widok tree). | brak |
| `progress` | integer | Postęp zadania w procentach (0–100); 100 nie zmienia statusu. Widoczny w tablicy tasks.md i w widokach list, board, tree jako pasek. | brak |

Parametry wspólne MCP w schemacie: `verbosity`, `format`.

Zachowania MCP (z opisu narzędzia; pozycje sprzeczne z wykazem „Usunąć albo zmienić” nie obowiązują natywnie):

- Jedno zadanie: subject (z opcjonalnym description). Wsad: tasks; blockedBy, blocks i parent_id elementu wskazują ref z wsadu albo numer istniejącego zadania.
- Wsad jest atomowy: błąd w jednym zadaniu nie tworzy żadnego; zależność tworząca cykl jest odrzucana.
- Ograniczenia użycia z opisu MCP: NIE należy używać do zmiany istniejącego zadania; służy do tego TaskUpdate. NIE należy tworzyć zadań dla czynności wykonywanych jednym wywołaniem ani umieszczać w metadata treści poufnych.

Ulepszenia (lista kontrolna autora):

- [ ] [znaki] potwierdzenie jednowierszowe `#12 pending` albo dla wsadu `#12-#19 (8)` z mapą `ref → numer` tylko przy `verbosity=verbose`
- [ ] [funkcja] `done_when` w postaci sprawdzalnej: `{command, expect_exit}` albo `{evidence}`; `EvidenceVerify` ocenia je maszynowo
- [ ] [funkcja] `write_scope` i `budget` na zadaniu — dane dla `TaskDispatch`
- [ ] [funkcja] `template`: wsad z szablonu zapisanego w sesji (np. „zmiana + testy + przegląd”) z zależnościami
- [ ] [szybkość] magazyn w pamięci procesu z zapisem atomowym do `$DANACO_SESSION/native/tasks/`; blokada pliku tylko przy zapisie

### `TaskGet` → `TaskGet`

Zwraca kartę zadania: pola, opis, zadania blokujące i wpisy historii zmian.

Stan portu TypeScript: `tasks/get.ts`, `render.ts` — komplet.

Parametry MCP (`*` — wymagany):

| Parametr | Typ i wartości | Znaczenie | Domyślnie |
|---|---|---|---|
| `taskId` * | string | Numer zadania (do 9 cyfr). | brak (wymagany) |
| `ids` | array | Dodatkowe numery zadań w tym samym wywołaniu. | brak |
| `history` | string: `none`, `last`, `full` | Zakres historii: none, last (ostatni wpis) albo full. | last |
| `since_rev` | integer | Zwraca wpisy historii nowsze niż podana rewizja zadania; 0 wyłącza filtr. | 0 |
| `with_blockers` | boolean | Dopisuje status i temat zadań blokujących. | false |

Parametry wspólne MCP w schemacie: `verbosity`, `fields`, `format`, `unchanged_since`.

Zachowania MCP (z opisu narzędzia; pozycje sprzeczne z wykazem „Usunąć albo zmienić” nie obowiązują natywnie):

- ids dodaje kolejne zadania w tym samym wywołaniu; history i since_rev wybierają wpisy historii.
- unchanged_since o wartości etag poprzedniego wyniku zwraca samo potwierdzenie braku zmian.
- Ograniczenia użycia z opisu MCP: NIE należy odczytywać wszystkich zadań pojedynczo; do przeglądu służy TaskList.

Ulepszenia (lista kontrolna autora):

- [ ] [znaki] karta bez pustych pól; historia domyślnie `last`, pełna w pliku sesji
- [ ] [funkcja] `with_evidence`: dowody z `EvidenceRecord` powiązane z zadaniem i ich aktualność (usługa `verify`)
- [ ] [funkcja] `with_work`: zadania w tle i agenci przypisani do zadania (`context.work`, usługa `agents`)

### `TaskList` → `TaskList`

Wypisuje zadania sesji z filtrami oraz widokami list, summary, board i tree; zwraca wiersze zadań albo liczniki.

Stan portu TypeScript: `tasks/list.ts`, `filters.ts`, `board.ts`, `view-model.ts`, `cursors.ts` — widoki `list`, `summary`, `board`, `tree`, `timeline`.

Parametry MCP (`*` — wymagany):

| Parametr | Typ i wartości | Znaczenie | Domyślnie |
|---|---|---|---|
| `status` | string: `pending`, `in_progress`, `completed`, `blocked`, `cancelled`, `open`, `all` | Filtr statusu: wartość statusu, open (pending, in_progress, blocked) albo all. | all |
| `owner` | string | Filtr po przypisaniu zadania: numer agenta albo nazwa adresata. | brak |
| `tag` | string | Filtr tagu: dokładna nazwa tagu. | brak |
| `view` | string: `list`, `summary`, `board`, `tree`, `timeline` | Widok: list, summary, board, tree albo timeline (zadania według terminu due: po terminie, dziś, ten tydzień, później, bez terminu, z sumą estimate_… | list |
| `ready` | boolean | Zwraca tylko zadania pending bez otwartych zadań blokujących. | false |
| `include_done` | boolean | Pokazuje także zadania zamknięte ponad 7 dni temu. | false |
| `sort` | string: `priority`, `updated`, `created`, `id` | Sortowanie: priority, updated, created albo id. | id |
| `order` | string: `asc`, `desc` | Kierunek sortowania: asc albo desc. | asc |
| `group_by` | string: `status`, `owner`, `tag`, `priority` | Grupowanie widoku list: status, przypisanie, tag albo priority. | brak |
| `search` | string | Tekst szukany w temacie, opisie i tagach (bez wielkości liter). | brak |
| `overdue` | boolean | Zwraca tylko otwarte zadania po terminie due. | false |
| `changed_since` | integer | Zwraca zadania zmienione po rewizji magazynu (pole rev wyniku). | brak |
| `limit` | integer | Rozmiar strony widoku list, 0–10000; 0 oznacza brak podziału. | 0 |
| `offset` | integer | Liczba pominiętych zadań widoku list. | 0 |

Parametry wspólne MCP w schemacie: `verbosity`, `fields`, `format`, `unchanged_since`, `cursor`, `save_to`.

Zachowania MCP (z opisu narzędzia; pozycje sprzeczne z wykazem „Usunąć albo zmienić” nie obowiązują natywnie):

- Zadania zamknięte (completed, cancelled) starsze niż DANACO_TOOLS_TASKS_LIST_DONE_DAYS dni (domyślnie 7) są ukryte; include_done=true albo jawny status pokazuje je.
- Wiersz: numer, status, priorytet, temat, potem pary klucz=wartość: przypisanie, wait (zadania blokujące), due i tags. Pusty wynik to 0.
- Kolejną stronę widoku list wskazuje offset albo cursor (pole next_cursor danych strukturalnych).
- Widok timeline grupuje zadania według terminu due (po terminie, dziś, ten tydzień, później, bez terminu) z sumą estimate_min na grupę; nie łączy się z group_by.
- Ograniczenia użycia z opisu MCP: NIE należy wywoływać po każdej zmianie; wynik TaskCreate i TaskUpdate zawiera potwierdzenie. NIE należy używać do odczytu karty zadania; służy do tego TaskGet.

Usunąć albo zmienić względem MCP:

- `save_to`

Ulepszenia (lista kontrolna autora):

- [ ] [znaki] domyślnie widok `summary` z licznikami i wykazem zadań gotowych (`ready`) do limitu; wiersz zadania `#12 ▶ high temat [tag]` bez pól pustych
- [ ] [funkcja] `next=true`: jedno zadanie do podjęcia teraz (priorytet, termin, odblokowanie największej liczby zadań) z uzasadnieniem w jednym wierszu
- [ ] [funkcja] `critical_path=true`: najdłuższy łańcuch zależności z sumą `estimate_min`
- [ ] [szybkość] `changed_since` i `unchanged_since` odpowiadają z rewizji magazynu bez renderowania

### `TaskUpdate` → `TaskUpdate`

Zmienia status, pola i zależności jednego lub wielu zadań albo usuwa zadanie; zwraca potwierdzenie ze zmienionymi polami.

Stan portu TypeScript: `tasks/update.ts`, `mutations.ts`, `graph.ts` — komplet, w tym `ids` i `expect_rev`.

Parametry MCP (`*` — wymagany):

| Parametr | Typ i wartości | Znaczenie | Domyślnie |
|---|---|---|---|
| `taskId` * | string | Numer zmienianego zadania (do 9 cyfr). | brak (wymagany) |
| `ids` | array | Dodatkowe numery zadań zmienianych tak samo. | brak |
| `status` | string: `pending`, `in_progress`, `completed`, `blocked`, `cancelled`, `deleted` | Nowy status; deleted usuwa zadanie. | bez zmiany |
| `subject` | string | Nowy temat (jedno zadanie). | bez zmiany |
| `description` | string | Nowy opis (jedno zadanie). | bez zmiany |
| `activeForm` | string | Nowa forma czynna tematu. | bez zmiany |
| `priority` | string: `low`, `normal`, `high`, `urgent` | Priorytet: low, normal, high albo urgent. | bez zmiany |
| `owner` | string | Nowe przypisanie zadania; pusty napis usuwa przypisanie. | bez zmiany |
| `metadata` | object | Dane dodatkowe (obiekt JSON) do 8192 znaków; null usuwa klucz. | bez zmiany |
| `tags` | array | Nowa pełna lista tagów. | bez zmiany |
| `add_tags` | array | Tagi do dopisania. | brak |
| `remove_tags` | array | Tagi do usunięcia. | brak |
| `addBlockedBy` | array | Numery zadań blokujących do dodania. | brak |
| `removeBlockedBy` | array | Numery zadań blokujących do usunięcia. | brak |
| `addBlocks` | array | Numery zadań czekających na to zadanie, do dodania. | brak |
| `removeBlocks` | array | Numery zadań czekających na to zadanie, do usunięcia. | brak |
| `comment` | string | Komentarz do historii zadania. | brak |
| `done_summary` | string | Podsumowanie ukończenia do 300 znaków. | brak |
| `expect_rev` | integer | Oczekiwana rewizja zadania (jedno zadanie); inna rewizja odrzuca zmianę. | brak |
| `parent_id` | string | Numer zadania nadrzędnego (widok tree). | bez zmiany |
| `progress` | integer | Nowy postęp zadania w procentach, 0–100; 100 nie zmienia statusu, a status completed nie zmienia postępu. | bez zmiany |

Parametry wspólne MCP w schemacie: `verbosity`, `format`.

Zachowania MCP (z opisu narzędzia; pozycje sprzeczne z wykazem „Usunąć albo zmienić” nie obowiązują natywnie):

- ids dodaje kolejne zadania zmieniane tak samo (bez subject, description i expect_rev); status=deleted usuwa zadanie i zdejmuje je z zależności.
- Zależności: addBlockedBy, removeBlockedBy, addBlocks, removeBlocks; cykl jest odrzucany. Zadania odblokowane przez zmianę zwraca wiersz unblocked.
- done_summary przy completed trafia do tablicy i raportu.
- Ograniczenia użycia z opisu MCP: NIE należy używać do tworzenia zadań; służy do tego TaskCreate. NIE należy zamykać zadania bez wykonania jego kryterium ani zmieniać zadań innych agentów.

Ulepszenia (lista kontrolna autora):

- [ ] [bezpieczeństwo] `status=deleted` w dwóch krokach (`plan`, `apply`) z wykazem zadań, które tracą zależność; usunięte zadania trafiają do kosza sesji i wracają przez `Undo`
- [ ] [funkcja] `updates`: wsad różnych zmian wielu zadań jako jedna transakcja (w MCP `ids` stosuje tę samą zmianę)
- [ ] [funkcja] `status=completed` z `done_when` sprawdzalnym wymaga aktualnego dowodu; brak → odmowa z nazwą brakującego dowodu (wyłączane przez Operatora `DANACO_TOOLS_TASKS_REQUIRE_EVIDENCE=0`)
- [ ] [znaki] potwierdzenie `#12 in_progress→completed; odblokowane: #13 #14`

## 6. Program `session`

| | |
|---|---|
| **Program MCP** | `session` — `session/danaco_session/report.py` (480 wierszy), `status.py` (409), `tools.py` (364) |
| **Program natywny** | `native/session` (`Report`, `Status`), `native/session/operator` (`SessionCost`, `SessionAudit`, `SessionPolicy`, nowe) |
| **Port TypeScript** | `/danaco-nexus/danaco-projects/danaco-code/src/tools/session` — 17 plików, 2704 wiersze, oba narzędzia |
| **Braki portu** | sekcja zadań w tle czyta stan programu `shell`; natywnie źródłem jest rejestr rdzenia (`context.work`) |

### `Report` → `Report`

Składa raport sesji (wykonane, problemy, decyzje, następne) z dziennika aktywności, zadań i wpisów ręcznych bez udziału modelu.

Stan portu TypeScript: `session/report.ts`, `report-actions.ts`, `report-build.ts`, `report-activity.ts`, `report-stats.ts`, `report-export.ts` — polecenia `add`, `show`, `render`, `stats`, `config`, `activity`, `export`.

Parametry MCP (`*` — wymagany):

| Parametr | Typ i wartości | Znaczenie | Domyślnie |
|---|---|---|---|
| `action` * | string: `add`, `show`, `render`, `stats`, `config`, `activity`, `export` | Operacja raportu: add, show, render, stats, config, activity (zdarzenia dziennika) albo export (zapis raportu do pliku w reports/ i odnośnik). | brak (wymagany) |
| `title` | string | Tytuł raportu zapisywany przy add. | bez zmiany |
| `summary` | string | Streszczenie raportu zapisywane przy add. | bez zmiany |
| `items` | array | Wpisy dla add {kind: done, problem, decision albo next; text; ref opcjonalny}. | brak |
| `scope` | string: `session`, `today`, `all` | Zakres danych: session, today albo all. | session |
| `since` | string | Dolna granica czasu UTC w formacie RRRR-MM-DD albo RRRR-MM-DDTGG:MM:SSZ. | bez granicy |
| `statuses` | array | Dla activity: stany dziennika do pokazania (ok, unchanged, error, denied, limit, running, exited, stopped); najwyżej 8. | wszystkie |
| `tools` | array | Dla activity: nazwy narzędzi (np. Read, Bash); najwyżej 30. | wszystkie |
| `limit` | integer | Dla activity: liczba ostatnich zdarzeń, 1–500. | 50 |
| `export_format` | string: `md`, `html`, `json` | Dla export: postać pliku raportu (md, html albo json). | wartość DANACO_TOOLS_CORE_REPORT_EXPORT_FORMAT (md) |

Parametry wspólne MCP w schemacie: `verbosity`, `fields`, `format`, `unchanged_since`, `cursor`, `save_to`.

Zachowania MCP (z opisu narzędzia; pozycje sprzeczne z wykazem „Usunąć albo zmienić” nie obowiązują natywnie):

- add dopisuje items, title i summary; show zwraca wpisy ręczne; config zwraca zmienne DANACO_TOOLS_*; render zwraca raport i przy scope=session zapisuje plik report.md w katalogu wyników sesji (oraz w katalogu sesji $DANACO_SESSION).
- stats zwraca liczniki zdarzeń: errors (błędy narzędzi i limity), denied (odmowy), exited (polecenia z kodem wyjścia różnym od 0), stopped (zatrzymane), unchanged (wyniki bez zmian).
- activity wypisuje zdarzenia dziennika aktywności (filtry statuses, tools, limit; starsze zdarzenia przez cursor); export zapisuje raport do reports/report.<md|html|json> (export_format) i zwraca odnośnik.
- Zadania pochodzą z katalogu DANACO_TOOLS_TASKS_DIR; przy domyślnym katalogu raport obejmuje zadania bieżącej sesji, a zdarzenia wszystkich sesji z zakresu.
- Ograniczenia użycia z opisu MCP: NIE należy przepisywać raportu ręcznie do wyniku ani wpisywać do niego treści poufnych. NIE należy używać do zarządzania zadaniami; służy do tego TaskUpdate.

Usunąć albo zmienić względem MCP:

- `save_to` — raport zapisuje polecenie `export` w katalogu sesji

Ulepszenia (lista kontrolna autora):

- [ ] [znaki] `render` zwraca streszczenie (liczniki sekcji i 5 ostatnich pozycji) oraz ścieżkę pliku raportu; pełna treść wyłącznie w pliku
- [ ] [funkcja] sekcja „dowody”: wpisy `EvidenceRecord` i wyniki `TestRun`, `TestGate` (usługa `verify`) powiązane z pozycjami „wykonane”
- [ ] [funkcja] sekcja „zmiany”: operacje z dziennika `native/safety` (pliki, liczba wierszy) i rewizje git sesji (usługa `git`)
- [ ] [funkcja] `stats` z pomiarów rdzenia (`metrics.jsonl`): czas i znaki na narzędzie, liczba wyników uciętych
- [ ] [sterowanie] `export_format` domyślny i katalog eksportu ustawiane przez Operatora; eksport poza katalog sesji wymaga zgody `context.permission`

### `Status` → `Status`

Zwraca pulpit sesji: otwarte zadania, zadania powłoki w tle, agenci, ostatnie zdarzenia dziennika, katalog wyników i ostrzeżenia.

Stan portu TypeScript: `session/status.ts`, `status-render.ts`, `summary.ts`, `snapshots.ts` — sekcje `tasks`, `jobs`, `agents`, `activity`, `results`, `warnings`.

Parametry MCP (`*` — wymagany):

| Parametr | Typ i wartości | Znaczenie | Domyślnie |
|---|---|---|---|
| `sections` | array: `tasks`, `jobs`, `agents`, `activity`, `results`, `warnings` | Sekcje pulpitu do zwrócenia: tasks, jobs, agents, activity, results, warnings; najwyżej 6. | wszystkie |
| `activity_lines` | integer | Liczba ostatnich wierszy dziennika aktywności w sekcji activity. | 10 |

Parametry wspólne MCP w schemacie: `verbosity`, `fields`, `format`, `unchanged_since`.

Zachowania MCP (z opisu narzędzia; pozycje sprzeczne z wykazem „Usunąć albo zmienić” nie obowiązują natywnie):

- Należy używać przed podsumowaniem dla użytkownika, po dłuższej pracy i po powrocie do sesji.
- unchanged_since z etagiem poprzedniego wyniku (verbosity verbose albo meta) zwraca samo potwierdzenie braku zmian, dopóki stan sesji się nie zmienił; to tanie odpytywanie. Własne wywołania pulpitu nie zmieniają etagu.
- sections zawęża pulpit do wybranych sekcji, a activity_lines ustawia liczbę ostatnich wierszy dziennika.
- Wynik jest tym samym obiektem co plik session.json; format json zwraca go w całości.
- Ograniczenia użycia z opisu MCP: NIE należy używać do odczytu treści zadania; służy do tego TaskGet. NIE należy używać do odczytu wyjścia zadania w tle; służy do tego Jobs. NIGDY nie należy odpytywać pulpitu w pętli bez unchanged_since ani oczekiwać w nim treści zadań agentów.

Usunąć albo zmienić względem MCP:

- wartość `jobs` parametru `sections` → `work`

Ulepszenia (lista kontrolna autora):

- [ ] [znaki] pulpit w ≤ 1000 znaków: jeden wiersz liczników na sekcję i najwyżej 3 pozycje wymagające uwagi (błędy, zadania zablokowane, agenci czekający na decyzję)
- [ ] [funkcja] sekcja `work` z rejestru rdzenia: działające, w kolejce, z aktywnym timerem; sekcja `timers`
- [ ] [funkcja] sekcja `changes`: pliki zmienione w sesji i operacje możliwe do cofnięcia (`native/safety`)
- [ ] [funkcja] sekcja `budget`: koszt i pozostały budżet (usługa `SessionCost`)
- [ ] [szybkość] `unchanged_since` z etagiem liczonym z rewizji magazynów, bez renderowania sekcji

## 7. Program `agents`

| | |
|---|---|
| **Program MCP** | `agents` — `agents/danaco_agents/program.py` (253 wiersze) i moduły narzędzi |
| **Program natywny** | `native/agents` (`AgentStart`, `AgentResult`, `AgentSend`, `AgentStop`, `AgentList`), `native/agents/orchestration` (`AgentWorkflow`, `AgentWait`), `native/agents/review` (`AgentHandback`, `AgentReview`, `AgentMerge`) |
| **Port TypeScript** | `/danaco-nexus/danaco-projects/danaco-code/src/tools/agents` — 12 plików, 1850 wierszy, komplet 5 narzędzi |
| **Braki portu** | `wait_s` w `result.ts` i `list.ts`; zakończenie agenta sygnalizowane zdarzeniem systemowym `[danaco-agent] #N`, po którym agent sam wywołuje `AgentResult` |

### `AgentStart` → `AgentStart`

Uruchamia agenta w tle jako osobny proces Danaco Code CLI na koncie tej sesji; agent nie widzi rozmowy; zwraca numer agenta.

Stan portu TypeScript: `agents/start.ts`, `runner.ts`, `store.ts`, `config.ts`, `describe.ts` — komplet.

Parametry MCP (`*` — wymagany):

| Parametr | Typ i wartości | Znaczenie | Domyślnie |
|---|---|---|---|
| `task` * | string | Pełne zadanie: cel, zakres, zakazy, ścieżki bezwzględne i oczekiwany wynik. | brak (wymagany) |
| `description` | string | Krótki opis celu do wykazu agentów. | początek task |
| `type` | string: `ogolny`, `orkiestrator`, `planowanie`, `rozpoznanie`, `weryfikator`, `wykonawca` | Typ agenta i jego uprawnienia. | typ z roli, bez roli typ domyślny konta |
| `notify` | string: `none`, `finish`, `error` | Powiadomienie dziennika do klienta po zmianie stanu agenta: finish (zakończenie, błąd, zatrzymanie), error (tylko błąd) albo none. | wartość DANACO_CODE_CLI_BACKGROUND_AGENTS_NOTIFY (finish) |
| `role` | string: `researcher`, `executor`, `controller`, `debugger` | Rola ustawiająca wartości domyślne pozostałych pól. | brak roli |
| `model` | string | Model agenta: nazwa krótka albo pełny identyfikator z listy konta (sonnet-5-5, opus-5-5, opus-4-8). | model roli, konta albo typu |
| `effort` | string: `low`, `medium`, `high`, `xhigh`, `max` | Wysiłek modelu: low, medium, high, xhigh albo max. | wartość z roli albo konta |
| `directory` | string | Katalog roboczy agenta jako ścieżka bezwzględna. | katalog roboczy tej sesji |
| `max_turns` | integer | Limit tur agenta. | 0 (wartość z roli, bez roli brak limitu) |
| `budget_usd` | number | Budżet w USD łącznie ze wznowieniami; po przekroczeniu agent zostaje zatrzymany. | 0 (wartość z roli) |
| `write_scope` | array | Jedyne katalogi zapisu agenta, rozłączne z zakresami pracujących agentów. | zakres z roli albo konta |
| `worktree` | boolean | Przydziela agentowi własny git worktree na osobnej gałęzi. | wartość z roli (executor i debugger: true) |

Parametry wspólne MCP w schemacie: brak.

Zachowania MCP (z opisu narzędzia; pozycje sprzeczne z wykazem „Usunąć albo zmienić” nie obowiązują natywnie):

- task musi być samowystarczalne: cel, zakres, zakazy, ścieżki bezwzględne i oczekiwany wynik.
- Narzędzie obsługuje pracę niezależną, równoległą albo długą, której wynik nie jest potrzebny w bieżącym kroku.
- Wynik zawiera numer agenta, typ, model, katalog roboczy i zakres zapisu. Po zakończeniu tury przychodzi zdarzenie systemowe „[danaco-agent] #N”; wynik zwraca `AgentResult`.
- Typy: ogolny (odczyt, zmiany, powłoka), rozpoznanie (odczyt bez zmian), wykonawca (wydzielona część zadania do końca), weryfikator (sprawdzenie wyniku bez zmian), orkiestrator (prowadzi we własnej sesji podagentów i przepływy pracy); pozostała wartość enum tworzy plan bez zmian plików.
- `role` ustawia wartości domyślne roli; `write_scope` to jedyne katalogi zapisu agenta, rozłączne z zakresami pracujących agentów; `worktree` daje osobne drzewo git na osobnej gałęzi.
- Ograniczenia użycia z opisu MCP: NIE należy używać do krótkiego odczytu ani jednego polecenia; służą do tego `Read` i `Bash`. NIE należy używać do pracy wymagającej kontekstu rozmowy. Agent w tle nie uruchamia kolejnych agentów; na serwerze pracuje łącznie najwyżej 1000 agentów w tle.

Usunąć albo zmienić względem MCP:

- `notify` — zakończenie tury agenta jest doręczane zawsze zdarzeniem `result` zadania `work-N`

Ulepszenia (lista kontrolna autora):

- [ ] [funkcja] zakończenie tury agenta doręczane samoczynnie jako wynik wywołania `AgentStart` (zadanie `work-N` trwa do końca tury); `AgentResult` potrzebny tylko do ponownego odczytu
- [ ] [funkcja] `result_schema`: schemat JSON wyniku wymagany od agenta (sprzężenie z `AgentHandback`); wynik niezgodny wraca jako błąd z wykazem naruszeń
- [ ] [funkcja] `tasks`: numery zadań przekazanych agentowi (przypisanie i status ustawiane automatycznie, usługa `tasks`)
- [ ] [bezpieczeństwo] kontrola nakładania się `write_scope` z działającymi agentami przed startem; kolizja → odmowa z numerem agenta
- [ ] [znaki] potwierdzenie `#3 wykonawca model worktree=/ścieżka`; postęp (liczba tur, ostatnie narzędzie, koszt) przez `context.emit` do zdarzeń `status`
- [ ] [sterowanie] `DANACO_TOOLS_AGENTS_MAX_PARALLEL`, `_BUDGET_USD_TOTAL`, `_MAX_TURNS`; przekroczenie budżetu zatrzymuje agenta i doręcza wynik częściowy

### `AgentResult` → `AgentResult`

Zwraca stan i wynik agenta w tle tej sesji; wynik jest skrócony do 40 wierszy i 4000 znaków, pełny leży w pliku.

Stan portu TypeScript: `agents/result.ts`, `views.ts` — komplet z `wait_s`.

Parametry MCP (`*` — wymagany):

| Parametr | Typ i wartości | Znaczenie | Domyślnie |
|---|---|---|---|
| `number` * | integer | Numer agenta w tej sesji z wyniku uruchomienia albo wykazu. | brak (wymagany) |
| `wait_s` | integer | Najdłuższy czas oczekiwania na koniec bieżącej tury agenta (s), najwyżej 3. | 0 |
| `full` | boolean | Zwraca wynik do granicy wyniku narzędzia zamiast skróconego. | false |

Parametry wspólne MCP w schemacie: brak.

Zachowania MCP (z opisu narzędzia; pozycje sprzeczne z wykazem „Usunąć albo zmienić” nie obowiązują natywnie):

- Należy użyć po zdarzeniu „[danaco-agent] #N” albo przed decyzją zależną od wyniku agenta.
- `wait_s` czeka do końca bieżącej tury agenta, najwyżej 3 s (większa wartość jest skracana do 3 s).
- `full` równe true zwraca wynik do granicy wyniku narzędzia; całość leży w pliku z pola `resultPath`.
- Ograniczenia użycia z opisu MCP: NIE należy odpytywać cyklicznie; zdarzenie o końcu tury przychodzi samo. NIE należy używać do wykazu agentów; służy do tego `AgentList`.

Usunąć albo zmienić względem MCP:

- `wait_s` — zakaz blokującego oczekiwania

Ulepszenia (lista kontrolna autora):

- [ ] [znaki] wynik strukturalny: stan, podsumowanie agenta (≤ 600 znaków), pliki zmienione, testy, pytania do koordynatora; pełny tekst w pliku sesji (MCP: 40 wierszy i 4000 znaków)
- [ ] [funkcja] `section`: `summary`, `changes`, `questions`, `log` — odczyt wybranej części wyniku
- [ ] [funkcja] `diff=true`: zestawienie zmian agenta w jego worktree (`git diff --stat`, usługa `git`)

### `AgentSend` → `AgentSend`

Przesyła wiadomość agentowi w tle tej sesji: działający dostaje ją przy najbliższym kroku, zakończony zostaje wznowiony.

Stan portu TypeScript: `agents/send.ts` — komplet (wznowienie zakończonego agenta).

Parametry MCP (`*` — wymagany):

| Parametr | Typ i wartości | Znaczenie | Domyślnie |
|---|---|---|---|
| `number` * | integer | Numer agenta w tej sesji z wyniku uruchomienia albo wykazu. | brak (wymagany) |
| `text` * | string | Treść wiadomości dla agenta. | brak (wymagany) |

Parametry wspólne MCP w schemacie: brak.

Zachowania MCP (z opisu narzędzia; pozycje sprzeczne z wykazem „Usunąć albo zmienić” nie obowiązują natywnie):

- Należy użyć do decyzji, o którą agent prosi, korekty zadania albo kolejnego etapu tej samej pracy.
- Wznowienie zakończonego agenta działa w tej samej sesji Code CLI (`--resume`) i zachowuje jego kontekst.
- Wynik zawiera stan agenta i informację, czy wiadomość czeka na krok, czy wznowiła agenta.
- Ograniczenia użycia z opisu MCP: NIE należy używać do nowej, niezależnej pracy; służy do tego `AgentStart`.

Ulepszenia (lista kontrolna autora):

- [ ] [funkcja] odpowiedź agenta na wiadomość doręczana samoczynnie jako wynik wywołania
- [ ] [funkcja] `numbers`: ta sama wiadomość do wielu agentów jednym wywołaniem
- [ ] [funkcja] `interrupt=true`: przerwanie bieżącego kroku agenta przed doręczeniem korekty

### `AgentStop` → `AgentStop`

Zatrzymuje agenta w tle tej sesji: kończy proces agenta i zachowuje sesję do wznowienia.

Stan portu TypeScript: `agents/stop.ts` — komplet.

Parametry MCP (`*` — wymagany):

| Parametr | Typ i wartości | Znaczenie | Domyślnie |
|---|---|---|---|
| `number` * | integer | Numer agenta w tej sesji z wyniku uruchomienia albo wykazu. | brak (wymagany) |

Parametry wspólne MCP w schemacie: brak.

Zachowania MCP (z opisu narzędzia; pozycje sprzeczne z wykazem „Usunąć albo zmienić” nie obowiązują natywnie):

- Należy użyć, gdy praca agenta jest zbędna, wykracza poza zadanie albo przekracza budżet.
- Zatrzymanego agenta wznawia `AgentSend`; ponowne zatrzymanie zwraca ten sam stan.
- Ograniczenia użycia z opisu MCP: NIE należy zatrzymywać agenta, aby odczytać wynik; służy do tego `AgentResult`.

Ulepszenia (lista kontrolna autora):

- [ ] [funkcja] `numbers` albo `all=true` — zatrzymanie wielu agentów jednym wywołaniem
- [ ] [funkcja] wynik podaje stan worktree zatrzymanego agenta: pliki zmienione i niezapisane w rewizji, aby praca nie zginęła
- [ ] [bezpieczeństwo] zatrzymanie agenta z niezapisanymi zmianami tworzy punkt kontrolny (`GitCheckpoint`, usługa `git`)

### `AgentList` → `AgentList`

Zwraca wykaz agentów w tle uruchomionych przez tę sesję: numer, stan, cel, typ, model, czas, koszt i plik wyniku.

Stan portu TypeScript: `agents/list.ts`, `views.ts` — komplet z `wait_s`.

Parametry MCP (`*` — wymagany):

| Parametr | Typ i wartości | Znaczenie | Domyślnie |
|---|---|---|---|
| `state` | string: `all`, `working`, `finished`, `failed`, `stopped`, `error`, `starting`, `ready` | Filtr stanu agentów: all, working, finished, failed (obejmuje stan error) albo stopped. | all |
| `wait_s` | integer | Najdłuższy czas oczekiwania na zmianę stanu dowolnego agenta tej sesji (s), najwyżej 3; wykaz wraca po zmianie albo po upływie czasu, a 0 zwraca go… | 0 |

Parametry wspólne MCP w schemacie: brak.

Zachowania MCP (z opisu narzędzia; pozycje sprzeczne z wykazem „Usunąć albo zmienić” nie obowiązują natywnie):

- Należy użyć po wznowieniu sesji, przed uruchomieniem kolejnego agenta (zakresy zapisu) albo gdy numer agenta jest nieznany.
- `state` filtruje wykaz: all, working, finished (gotowy albo zakończony), failed albo stopped.
- Ograniczenia użycia z opisu MCP: NIE należy używać do wyniku jednego agenta; służy do tego `AgentResult`.

Usunąć albo zmienić względem MCP:

- `wait_s` — zakaz blokującego oczekiwania

Ulepszenia (lista kontrolna autora):

- [ ] [znaki] wiersz na agenta `#3 working wykonawca 4m 0.42$ cel`; zakończeni bez zmian od ostatniego wykazu zwinięci do licznika
- [ ] [funkcja] kolumna `write_scope` i ostrzeżenie o nakładaniu zakresów
- [ ] [funkcja] suma kosztu i budżet pozostały w wierszu końcowym

## 8. Program `programs`

| | |
|---|---|
| **Program MCP** | `programs` — `programs/danaco_programs/server.py` (1210 wierszy), `prompts.py` (240) |
| **Program natywny** | `native/programs` (`SearchPrograms`, `ProgramsCatalog`, `ProgramsDescribe`, `ProgramsRun` i 16 narzędzi kategorii) |
| **Port TypeScript** | brak portu narzędzi; katalog `/danaco-nexus/danaco-projects/danaco-code/src/programs` (347 wierszy) zawiera klienta serwera MCP, nie narzędzia |
| **Braki portu** | całość do zbudowania na podstawie kodu Pythona; same programy katalogu nie są przedmiotem prac |

### `SearchPrograms` → `SearchPrograms`

Wyszukuje programy i skille katalogu Danaco według zadania, tematu albo nazwy; obejmuje wyłącznie programy z przydziału profilu.

Stan portu TypeScript: brak portu TypeScript narzędzia; w `/danaco-nexus/danaco-projects/danaco-code/src/programs` jest wyłącznie klient serwera MCP (`stdio-client.ts`, `connectors.ts`, `keys.ts`); specyfikacją jest `programs/danaco_programs/server.py`.

Parametry MCP (`*` — wymagany):

| Parametr | Typ i wartości | Znaczenie | Domyślnie |
|---|---|---|---|
| `query` * | string | Słowa kluczowe zadania, tematu albo nazwy po polsku lub angielsku. | brak (wymagany) |
| `category` | string: `3d`, `ai`, `audio`, `code`, `danaco`, `data`, `devops`, `diagnostics`, `documents`, `graphics`, `images`, `mobile`, `security`, `tests`, `video`, `web` | Kategoria katalogu, do której zawęża się wynik. | wszystkie kategorie przydziału profilu |
| `kind` | string: `all`, `programs`, `skills` | Rodzaj wyników: all (programy i skille), programs albo skills. | all |
| `limit` | integer | Najwyższa liczba pozycji wyniku. | 15 |

Parametry wspólne MCP w schemacie: brak.

Zachowania MCP (z opisu narzędzia; pozycje sprzeczne z wykazem „Usunąć albo zmienić” nie obowiązują natywnie):

- query zawiera zadanie, temat albo nazwę po polsku lub angielsku: „usuń tło ze zdjęcia”, „kodowanie av1”, „audyt wcag”.
- Wynik to lista do `limit` pozycji od najlepiej dopasowanej: nazwa, kategoria, oznaczenie „[skill opcjonalny]” i jedno zdanie przeznaczenia.
- `category` zawęża wyszukiwanie do jednej kategorii, `kind` do programów albo skilli.
- Przed użyciem znalezionego programu należy odczytać jego kartę narzędziem `ProgramsDescribe`.
- Ograniczenia użycia z opisu MCP: NIE należy używać, gdy nazwa programu jest znana; służy do tego `ProgramsDescribe`. Przegląd całej kategorii zwraca `ProgramsCatalog` z `category`.

Ulepszenia (lista kontrolna autora):

- [ ] [znaki] pozycja w jednym wierszu: `nazwa [kategoria] — przeznaczenie (≤ 90 znaków)`; znacznik `[karta]`, gdy odczyt karty jest wymagany
- [ ] [funkcja] ranking łączący nazwę, opis, pola „Kiedy używać” i „Kiedy nie używać” karty; program z pola „Kiedy nie używać” pasującego do zapytania jest obniżany i wskazuje zamiennik
- [ ] [funkcja] `queries`: kilka zapytań jednym wywołaniem
- [ ] [szybkość] indeks katalogu w pamięci procesu, odświeżany po zmianie `mtime` rejestru; MCP czyta rejestr przy wywołaniu

### `ProgramsCatalog` → `ProgramsCatalog`

Przegląda katalog programów Danaco: bez `category` zwraca wykaz kategorii, z `category` wszystkie programy tej kategorii.

Stan portu TypeScript: brak portu TypeScript narzędzia; w `/danaco-nexus/danaco-projects/danaco-code/src/programs` jest wyłącznie klient serwera MCP (`stdio-client.ts`, `connectors.ts`, `keys.ts`); specyfikacją jest `programs/danaco_programs/server.py`.

Parametry MCP (`*` — wymagany):

| Parametr | Typ i wartości | Znaczenie | Domyślnie |
|---|---|---|---|
| `category` | string: `3d`, `ai`, `audio`, `code`, `danaco`, `data`, `devops`, `diagnostics`, `documents`, `graphics`, `images`, `mobile`, `security`, `tests`, `video`, `web` | Kategoria do otwarcia; bez niej wynikiem jest wykaz kategorii. | brak |

Parametry wspólne MCP w schemacie: brak.

Zachowania MCP (z opisu narzędzia; pozycje sprzeczne z wykazem „Usunąć albo zmienić” nie obowiązują natywnie):

- Wykaz kategorii zawiera nazwę, liczbę programów i opis każdej kategorii z przydziału profilu.
- Wykaz programów kategorii zawiera nazwę programu, oznaczenie „[skill opcjonalny]” i jedno zdanie przeznaczenia.
- Należy użyć przed wyborem programu w nieznanej dziedzinie oraz przed uznaniem, że programu brak.
- Wykaz dłuższy niż granica wyniku trafia do pliku, a wynik zawiera jego ścieżkę.
- Ograniczenia użycia z opisu MCP: NIE należy używać do wyszukiwania programu według zadania; służy do tego `SearchPrograms`.

Ulepszenia (lista kontrolna autora):

- [ ] [znaki] wykaz kategorii w jednym wierszu na kategorię z liczbą programów; wykaz programów kategorii stronicowany limitem znaków z plikiem pełnej listy
- [ ] [funkcja] `subcategory` jak w narzędziach kategorii

### `ProgramsDescribe` → `ProgramsDescribe`

Zwraca kartę programu katalogu Danaco i jego skill: ścieżkę, wersję, opis szczegółowy oraz SKILL.md z przykładami i pułapkami.

Stan portu TypeScript: brak portu TypeScript narzędzia; w `/danaco-nexus/danaco-projects/danaco-code/src/programs` jest wyłącznie klient serwera MCP (`stdio-client.ts`, `connectors.ts`, `keys.ts`); specyfikacją jest `programs/danaco_programs/server.py`.

Parametry MCP (`*` — wymagany):

| Parametr | Typ i wartości | Znaczenie | Domyślnie |
|---|---|---|---|
| `name` * | string | Dokładna nazwa programu, wrappera albo skilla z wyniku wyszukiwania lub katalogu. | brak (wymagany) |
| `include_skill` | boolean | Dołącza treść SKILL.md; wartość false wystarcza dla skilla wspólnego odczytanego w tej sesji. | true |

Parametry wspólne MCP w schemacie: brak.

Zachowania MCP (z opisu narzędzia; pozycje sprzeczne z wykazem „Usunąć albo zmienić” nie obowiązują natywnie):

- Odczyt karty ze skillem jest obowiązkowy przed pierwszym użyciem programu w sesji, w `Bash` i w `ProgramsRun`; bez niego hook blokuje polecenie.
- Programy oznaczone „[skill opcjonalny]” nie wymagają karty.
- Skill wspólny kilku programów wystarczy odczytać raz; dla kolejnych programów z tym skillem `include_skill` wynosi false.
- Nazwa wrappera jest rozwijana do programu docelowego, co wynik zaznacza.
- Nazwa samego skilla, także skilla maszyny, zwraca ten skill.
- Treść dłuższa niż granica wyniku trafia do pliku, a wynik zawiera ścieżkę do odczytu narzędziem `Read`.
- Ograniczenia użycia z opisu MCP: NIE należy używać do szukania programu; służy do tego `SearchPrograms`.

Ulepszenia (lista kontrolna autora):

- [ ] [znaki] karta skrócona domyślnie: ścieżka, wersja, wywołanie przykładowe, pułapki (≤ 1000 znaków); skill w pliku sesji ze spisem sekcji i parametrem `section` do odczytu jednej
- [ ] [funkcja] `names`: karty kilku programów jednym wywołaniem
- [ ] [funkcja] odczyt karty zapisywany w stanie sesji (`$DANACO_SESSION/native/programs/`), z którego korzysta strażnica `Bash` i `ProgramsRun`; `unchanged_since` zwraca potwierdzenie bez treści
- [ ] [funkcja] `query`: wybór fragmentów skilla pasujących do zadania

### `ProgramsRun` → `ProgramsRun`

Wykonuje polecenie bash z programami katalogu Danaco na danaco-nexus; z danaco-kvm-gra2 przesyła pliki wejściowe na danaco-nexus i zwraca wyniki.

Stan portu TypeScript: brak portu TypeScript narzędzia; w `/danaco-nexus/danaco-projects/danaco-code/src/programs` jest wyłącznie klient serwera MCP (`stdio-client.ts`, `connectors.ts`, `keys.ts`); specyfikacją jest `programs/danaco_programs/server.py`.

Parametry MCP (`*` — wymagany):

| Parametr | Typ i wartości | Znaczenie | Domyślnie |
|---|---|---|---|
| `command` * | string | Polecenie bash wykonywane w $OUTPUT_DIR; pliki wejściowe leżą w $INPUT_DIR. | brak (wymagany) |
| `files` | array | Pliki lub katalogi wysyłane do $INPUT_DIR. | brak plików |
| `results_dir` | string | Katalog, do którego wraca zawartość $OUTPUT_DIR. | nexus-results/<nazwa job> w katalogu roboczym |
| `timeout_s` | integer | Timeout polecenia w sekundach. | 3600 |
| `keep_job` | boolean | Zostawia katalog job na danaco-nexus po pobraniu wyników. | false |

Parametry wspólne MCP w schemacie: brak.

Zachowania MCP (z opisu narzędzia; pozycje sprzeczne z wykazem „Usunąć albo zmienić” nie obowiązują natywnie):

- Pliki z `files` trafiają do $INPUT_DIR, polecenie wykonuje się w $OUTPUT_DIR, a zawartość $OUTPUT_DIR wraca do `results_dir`.
- Narzędzie obsługuje programy katalogu, także obliczenia długie i ciężkie: render, kodowanie, OCR, modele; wywołanie dłuższe niż 3 s działa dalej w tle jako zadanie job-N, a wynik zwraca Jobs.
- Przed użyciem każdego programu z polecenia należy odczytać jego kartę narzędziem `ProgramsDescribe`.
- Wynik zawiera kod wyjścia, czas, stdout i stderr skrócone do granicy wyniku oraz wykaz pobranych plików; pełne wyjście leży w plikach output-stdout.txt i output-stderr.txt w `results_dir`.
- Polecenie z programem spoza przydziału profilu, brak pliku z `files` albo ścieżka chroniona w `files` lub `results_dir` kończy wywołanie komunikatem błędu bez uruchomienia polecenia.
- Ograniczenia użycia z opisu MCP: NIE należy używać do zwykłych poleceń systemu sesji (ls, git, edycja plików); służy do tego `Bash`. NIE należy wysyłać programów spoza przydziału profilu; narzędzie je odrzuca.

Usunąć albo zmienić względem MCP:

- `keep_job` → `keep_work`
- przejście w tło po 3 s i odbiór przez `Jobs` — wynik doręczany samoczynnie

Ulepszenia (lista kontrolna autora):

- [ ] [funkcja] wynik doręczany po zakończeniu z wykazem plików wynikowych (nazwa, rozmiar) i kodem wyjścia; postęp z `progress_regex` przez `context.emit`
- [ ] [znaki] stdout i stderr jak w `Bash` (wiersz stanu, koniec wyjścia, tryb `errors`)
- [ ] [funkcja] `expect_files`: wzorce plików, które muszą powstać w `results_dir`; brak → `isError` z wykazem
- [ ] [bezpieczeństwo] `results_dir` z istniejącymi plikami: nadpisanie wymaga `replace=true`, poprzednie pliki trafiają do kosza sesji
- [ ] [sterowanie] kolejka zadań ciężkich `DANACO_TOOLS_PROGRAMS_RUN_PARALLEL` (domyślnie 1) i limity zasobów jak w `Bash`

### `Programs<Kategoria>` → `Programs<Kategoria>`

Modelowanie, render i fotogrametria 3D oraz modele dla stron i druku.

Jeden blok dla 16 narzędzi kategorii o identycznym schemacie: `Programs3d`, `ProgramsAi`, `ProgramsAudio`, `ProgramsCode`, `ProgramsOwn`, `ProgramsData`, `ProgramsDevops`, `ProgramsDiagnostics`, `ProgramsDocuments`, `ProgramsGraphics`, `ProgramsImages`, `ProgramsMobile`, `ProgramsSecurity`, `ProgramsTests`, `ProgramsVideo`, `ProgramsWeb`. Opis i parametry poniżej pochodzą z `Programs3d`.

Stan portu TypeScript: brak portu TypeScript narzędzia; w `/danaco-nexus/danaco-projects/danaco-code/src/programs` jest wyłącznie klient serwera MCP (`stdio-client.ts`, `connectors.ts`, `keys.ts`); specyfikacją jest `programs/danaco_programs/server.py`.

Parametry MCP (`*` — wymagany):

| Parametr | Typ i wartości | Znaczenie | Domyślnie |
|---|---|---|---|
| `query` | string | Słowa kluczowe zawężające wykaz do programów tej kategorii. | brak; wtedy narzędzie zwraca wszystkie programy kategorii |
| `subcategory` | string | Podkategoria (klucz albo nazwa Danaco<Kategoria><Podkategoria>); zwraca jej programy. | brak; kategoria z podziałem zwraca wtedy wykaz podkategorii |

Parametry wspólne MCP w schemacie: brak.

Zachowania MCP (z opisu narzędzia; pozycje sprzeczne z wykazem „Usunąć albo zmienić” nie obowiązują natywnie):

- Bez pola `query` zwraca wszystkie programy kategorii z oznaczeniem „[skill opcjonalny]” i jednym zdaniem przeznaczenia; pole `query` zawęża wykaz do programów pasujących do słów kluczowych.
- Przed użyciem programu należy odczytać jego kartę narzędziem `ProgramsDescribe`.
- Ograniczenia użycia z opisu MCP: NIE należy używać do szukania w całym katalogu; służy do tego `SearchPrograms`.

Ulepszenia (lista kontrolna autora):

- [ ] [znaki] wynik jak `SearchPrograms`; bez `query` wykaz podkategorii z licznikami zamiast wszystkich programów
- [ ] [funkcja] narzędzia kategorii generowane z rejestru katalogu przy rejestracji; tabela aliasów (`danaco` → `ProgramsOwn`) w jednym miejscu

## 9. Program `vm`

| | |
|---|---|
| **Program MCP** | `vm` — `vm/danaco_vm/pools.py` (715 wierszy), `catalog.py` (343) |
| **Program natywny** | `native/vm` — `VmCatalog` i 42 narzędzia `Vm<Pula><Operacja>`; schematy i wspólny przebieg w `factory.ts`, żądania niezależne od formy w `requests.ts`, backendy form w `local/` i `cloud/` |
| **Formy pracy** | `local` (kontener-maszyna na hoście Code CLI, stosy `linux`, `windows`, `android`, `design-studio`) i `cloud` (cztery chmury maszyn Danaco protokołem `vm_broker`), wybór polem `form` w każdym narzędziu poza `VmCatalog` |
| **Dokumentacja** | skill każdego z 43 narzędzi z sekcją „Formy pracy” (`native/plugins/vm/tools/<Narzędzie>/SKILL.md`) i dokumentacja ośmiu trybów `native/vm/guides/<środowisko>-<forma>.md`, zapisywana w pliku sesji przez `Vm<Pula>Info` |
| **Braki portu** | brak: `wait_s` i `job` usunięte, testy na backendach zastępczych obu form i na programach oraz serwerach zastępczych |

Każde narzędzie puli ma w MCP parametr `job` (sesja maszyny; domyślnie 8 pierwszych znaków identyfikatora sesji Code CLI), natywnie `vm_session`. Natywnie każde narzędzie poza `VmCatalog` ma dodatkowo parametr `form` (`local` albo `cloud`; bez pola forma sesji z rejestru `$DANACO_SESSION/native/vm/sessions.json`, potem `DANACO_TOOLS_VM_FORM_DEFAULT`). Narzędzia puli `DesignStudio` mają dodatkowo parametr `profile` (`graphics`, `web`, `3d`, `animation`, `video`). Bloki operacji wspólnych pochodzą z puli `Linux` i dotyczą wszystkich pul: `Linux`, `Windows`, `Android`, `DesignStudio`. Odczyt skilla maszyny (`Vm<Pula>Info`) jest obowiązkowy przed `Start` i `Exec`. Forma niedostępna na hoście daje wynik błędu z kodem 69, powodami i stanem drugiej formy, bez wykonania operacji.

### `VmCatalog` → `VmCatalog`

Zwraca wykaz maszyn wirtualnych Danaco albo, z `pool`, szczegóły jednej puli wraz ze skillem maszyny.

Stan natywny: `vm/catalog.ts` (wykaz, katalog wzorców formy lokalnej, stan obu form, zajętość z `pools` każdej dostępnej formy) — komplet.

Parametry MCP (`*` — wymagany):

| Parametr | Typ i wartości | Znaczenie | Domyślnie |
|---|---|---|---|
| `pool` | string: `windows`, `android`, `linux`, `design-studio-graphics`, `design-studio-3d`, `design-studio-video`, `design-studio` | Pula maszyn albo wspólna nazwa pul do opisu szczegółowego. | brak (wykaz wszystkich maszyn) |
| `include_skill` | boolean | Dołącza skill maszyny; działa tylko z pool. | true |

Parametry wspólne MCP w schemacie: brak.

Zachowania MCP (z opisu narzędzia; pozycje sprzeczne z wykazem „Usunąć albo zmienić” nie obowiązują natywnie):

- Bez `pool`: zasady wspólne (czysty wzorzec, zniknięcie po stop, kolejka priorytetów) i jeden wiersz na pulę: system, gniazda, skill.
- Z `pool`: dostęp, zasoby, uprawnienia, limity ról, programy we wzorcu i braki oraz skill maszyny.
- Odczyt skilla maszyny jest obowiązkowy przed startem i każdą operacją poza status (hook konta egzekwuje to dla polecenia danaco-vm w `Bash`, nie dla narzędzi Vm).
- Należy użyć przed pracą na Windows, Androidzie, Linuksie z rootem albo w sandboksie design-studio.
- Ograniczenia użycia z opisu MCP: NIE należy używać do operacji na maszynie; służą do tego narzędzia `Vm<Pula><Operacja>` (np. `VmLinuxExec`) albo polecenie danaco-vm <pula> <operacja> w `Bash`.

Ulepszenia (lista kontrolna autora):

- [ ] [znaki] jeden wiersz na pulę: system, gniazda wolne/zajęte, długość kolejki, znacznik odczytu skilla; skill w pliku sesji z parametrem `section`
- [ ] [funkcja] `pools`: szczegóły kilku pul jednym wywołaniem

### `Vm<Pula>Info` → `Vm<Pula>Info`

Zwraca opis maszyny wirtualnej tej puli i jej skill; odczyt skilla jest obowiązkowy przed `VmLinuxStart` i `VmLinuxExec`.

Stan natywny: `vm/operations.ts` (`toolInfo`), `vm/catalog.ts`, `vm/guides.ts`, `vm/forms.ts`; wykonanie w backendzie formy wywołania (`vm/local/`, `vm/cloud/`) — komplet w obu formach.

Parametry MCP (`*` — wymagany):

| Parametr | Typ i wartości | Znaczenie | Domyślnie |
|---|---|---|---|
| `include_skill` | boolean | Czy dołączyć treść SKILL.md. | true |

Parametry wspólne MCP w schemacie: brak.

Zachowania MCP (z opisu narzędzia; pozycje sprzeczne z wykazem „Usunąć albo zmienić” nie obowiązują natywnie):

- Zwraca opis puli linux i skill maszyny (maszyna-linux). Odczyt skilla jest obowiązkowy przed VmLinuxStart i VmLinuxExec w sesji.
- Ograniczenia użycia z opisu MCP: NIE należy używać do operacji na maszynie; służą do tego pozostałe narzędzia tej puli.

Ulepszenia (lista kontrolna autora):

- [ ] [znaki] opis puli skrócony do zasobów, limitów i ścieżek; skill w pliku sesji, odczyt zapisywany w stanie sesji dla strażnicy `Start` i `Exec`
- [ ] [funkcja] dokumentacja środowiska dla formy z pola `form` (bez pola: obu form) w `$DANACO_SESSION/native/vm/guides/<środowisko>[-<forma>].md`; `section` zwraca rozdział tej dokumentacji, gdy skill maszyny nie ma sekcji; wiersze `formy pracy` i `forma wywołania`

### `Vm<Pula>Status` → `Vm<Pula>Status`

Pokazuje stan strefy maszyn: gniazda, sesje, kolejkę, wzorzec i wolne miejsce, bez uruchamiania maszyny.

Stan natywny: `vm/operations.ts`; wykonanie w backendzie formy wywołania (`vm/local/`, `vm/cloud/`) — komplet w obu formach.

Parametry MCP (`*` — wymagany):

| Parametr | Typ i wartości | Znaczenie | Domyślnie |
|---|---|---|---|
| `job` | string | Identyfikator zadania (--zadanie): osobna sesja. | 8 pierwszych znaków CLAUDE_CODE_SESSION_ID; dla kilku sandboxów studia użyj <sesja8>-<n… |

Parametry wspólne MCP w schemacie: brak.

Zachowania MCP (z opisu narzędzia; pozycje sprzeczne z wykazem „Usunąć albo zmienić” nie obowiązują natywnie):

- Stan strefy: gniazda, sesje, kolejka, wzorzec, wolne miejsce (danaco-vm stan). Nie uruchamia maszyny.
- Ograniczenia użycia z opisu MCP: NIE należy używać do uruchomienia sesji; służy do tego `VmLinuxStart`.

Usunąć albo zmienić względem MCP:

- `job` → `vm_session`

Ulepszenia (lista kontrolna autora):

- [ ] [znaki] wynik w 3 wierszach: gniazda, kolejka, sesja własna (stan, czas, wolne miejsce)
- [ ] [funkcja] `unchanged_since` z etagiem stanu puli

### `Vm<Pula>Start` → `Vm<Pula>Start`

Uruchamia sesję maszyny z czystego wzorca; przy zajętych gniazdach czeka w kolejce.

Stan natywny: `vm/operations.ts`, `vm/idle.ts`, `vm/forms.ts` (rejestr sesji); wykonanie w backendzie formy wywołania (`vm/local/`, `vm/cloud/`) — komplet w obu formach.

Parametry MCP (`*` — wymagany):

| Parametr | Typ i wartości | Znaczenie | Domyślnie |
|---|---|---|---|
| `job` | string | Identyfikator zadania (--zadanie): osobna sesja. | 8 pierwszych znaków CLAUDE_CODE_SESSION_ID; dla kilku sandboxów studia użyj <sesja8>-<n… |
| `wait_s` | integer | Najdłuższe czekanie w kolejce w sekundach (--czekaj). | — |

Parametry wspólne MCP w schemacie: brak.

Zachowania MCP (z opisu narzędzia; pozycje sprzeczne z wykazem „Usunąć albo zmienić” nie obowiązują natywnie):

- Sesja z czystego wzorca (danaco-vm start); czeka w kolejce, gdy gniazda zajęte. Zajmuje gniazdo do stop.
- Przed pierwszym użyciem w sesji należy odczytać skill maszyny narzędziem `VmLinuxInfo` (include_skill=true).
- Ograniczenia użycia z opisu MCP: NIE należy używać, gdy sesja już działa; jej stan pokazuje `VmLinuxStatus`.

Usunąć albo zmienić względem MCP:

- `wait_s` — start działa w tle, gotowość maszyny jest doręczana zdarzeniem `result`
- `job` → `vm_session`

Ulepszenia (lista kontrolna autora):

- [ ] [funkcja] pozycja w kolejce i etap startu (klonowanie wzorca, rozruch, gotowość) przez `context.emit` do zdarzeń `status`
- [ ] [funkcja] `upload_dir`: wysłanie katalogu od razu po starcie (jedno wywołanie zamiast `Start` i `Upload`)
- [ ] [funkcja] `ttl_min`: samoczynne zatrzymanie po bezczynności z pobraniem wskazanych ścieżek (`get_on_stop`) — maszyna nie zajmuje gniazda po zapomnianej sesji
- [ ] [sterowanie] `DANACO_TOOLS_VM_MAX_SESSIONS` i `_MAX_TTL_MIN` Operatora

### `Vm<Pula>Stop` → `Vm<Pula>Stop`

Kończy sesję: maszyna i wszystkie jej dane znikają bezpowrotnie.

Stan natywny: `vm/operations.ts`, `vm/idle.ts`; wykonanie w backendzie formy wywołania (`vm/local/`, `vm/cloud/`) — komplet w obu formach.

Parametry MCP (`*` — wymagany):

| Parametr | Typ i wartości | Znaczenie | Domyślnie |
|---|---|---|---|
| `job` | string | Identyfikator zadania (--zadanie): osobna sesja. | 8 pierwszych znaków CLAUDE_CODE_SESSION_ID; dla kilku sandboxów studia użyj <sesja8>-<n… |

Parametry wspólne MCP w schemacie: brak.

Zachowania MCP (z opisu narzędzia; pozycje sprzeczne z wykazem „Usunąć albo zmienić” nie obowiązują natywnie):

- Kończy sesję: maszyna i wszystkie jej dane znikają. Najpierw pobierz wyniki (VmLinuxGet).

Usunąć albo zmienić względem MCP:

- `job` → `vm_session`

Ulepszenia (lista kontrolna autora):

- [ ] [bezpieczeństwo] dwa kroki: `plan` wypisuje pliki katalogu pracy maszyny niepobrane od ostatniego `Get` (maszyna i dane znikają), `apply` zatrzymuje; `get_paths` i `target_dir` pobierają je przed zatrzymaniem
- [ ] [znaki] potwierdzenie jednowierszowe z czasem pracy sesji

### `Vm<Pula>Exec` → `Vm<Pula>Exec`

Wykonuje polecenie w maszynie i zwraca kod wyjścia oraz wyjście polecenia.

Stan natywny: `vm/exec.ts`; wykonanie w backendzie formy wywołania (`vm/local/`, `vm/cloud/`) — komplet w obu formach.

Parametry MCP (`*` — wymagany):

| Parametr | Typ i wartości | Znaczenie | Domyślnie |
|---|---|---|---|
| `job` | string | Identyfikator zadania (--zadanie): osobna sesja. | 8 pierwszych znaków CLAUDE_CODE_SESSION_ID; dla kilku sandboxów studia użyj <sesja8>-<n… |
| `command` * | string | Polecenie: bash w /home/danaco/praca. | — |
| `timeout_s` | integer | Limit czasu polecenia w maszynie w sekundach (--czas). | — |

Parametry wspólne MCP w schemacie: brak.

Zachowania MCP (z opisu narzędzia; pozycje sprzeczne z wykazem „Usunąć albo zmienić” nie obowiązują natywnie):

- Wykonuje polecenie w maszynie: bash w /home/danaco/praca. Zwraca kod wyjścia i wyjście.
- Przed pierwszym użyciem w sesji należy odczytać skill maszyny narzędziem `VmLinuxInfo` (include_skill=true).
- Ograniczenia użycia z opisu MCP: NIE należy używać do wysyłania plików; służy do tego `VmLinuxUpload`.

Usunąć albo zmienić względem MCP:

- `job` → `vm_session`

Ulepszenia (lista kontrolna autora):

- [ ] [funkcja] strażnica wiersza poleceń jak w `Bash` (`rejectWaitingCommand`); wynik doręczany po zakończeniu polecenia w maszynie
- [ ] [znaki] kształt wyniku jak w `Bash`: wiersz stanu, koniec wyjścia, `output`, `output_filter`, `quiet_on_success`
- [ ] [funkcja] `stdin`, `cwd` (względem katalogu pracy), `env` oraz `progress_regex`
- [ ] [funkcja] `commands`: lista poleceń wykonywanych kolejno z przerwaniem po pierwszym błędzie i wynikiem na polecenie
- [ ] [funkcja] wyjście pominięte przez `output`, `output_filter` albo `quiet_on_success` w całości w pliku `$DANACO_SESSION/native/vm/output/work-N-<k>.txt` ze ścieżką w wyniku (wymaganie W5.3, jak `stdout_path` w `Bash`)

### `Vm<Pula>Upload` → `Vm<Pula>Upload`

Wysyła zawartość katalogu serwera do katalogu pracy maszyny.

Stan natywny: `vm/transfer.ts`, `vm/files.ts`, `vm/archive.ts`; wykonanie w backendzie formy wywołania (`vm/local/`, `vm/cloud/`) — komplet w obu formach.

Parametry MCP (`*` — wymagany):

| Parametr | Typ i wartości | Znaczenie | Domyślnie |
|---|---|---|---|
| `job` | string | Identyfikator zadania (--zadanie): osobna sesja. | 8 pierwszych znaków CLAUDE_CODE_SESSION_ID; dla kilku sandboxów studia użyj <sesja8>-<n… |
| `source_dir` * | string | Katalog na serwerze do wysłania. | — |
| `replace` | boolean | Kopia lustrzana (--zastap). | — |

Parametry wspólne MCP w schemacie: brak.

Zachowania MCP (z opisu narzędzia; pozycje sprzeczne z wykazem „Usunąć albo zmienić” nie obowiązują natywnie):

- Wysyła zawartość katalogu serwera do katalogu pracy maszyny (danaco-vm przeslij; bez dowiązań). Para z VmLinuxGet.
- Ograniczenia użycia z opisu MCP: NIE należy używać do pobierania wyników; służy do tego `VmLinuxGet`.

Usunąć albo zmienić względem MCP:

- `job` → `vm_session`

Ulepszenia (lista kontrolna autora):

- [ ] [funkcja] `include` i `exclude` (wzorce glob) oraz pomijanie plików z `.gitignore`; ścieżki chronione odrzucane strażnicą
- [ ] [znaki] wynik: liczba plików, rozmiar, czas; wykaz plików w pliku sesji
- [ ] [szybkość] przesył przyrostowy: tylko pliki o zmienionym skrócie względem poprzedniego wysłania w tej sesji maszyny

### `Vm<Pula>Get` → `Vm<Pula>Get`

Pobiera pliki z katalogu pracy maszyny do katalogu na serwerze; wykonywane przed `VmLinuxStop`.

Stan natywny: `vm/transfer.ts`, `vm/files.ts`, `vm/archive.ts`; wykonanie w backendzie formy wywołania (`vm/local/`, `vm/cloud/`) — komplet w obu formach.

Parametry MCP (`*` — wymagany):

| Parametr | Typ i wartości | Znaczenie | Domyślnie |
|---|---|---|---|
| `job` | string | Identyfikator zadania (--zadanie): osobna sesja. | 8 pierwszych znaków CLAUDE_CODE_SESSION_ID; dla kilku sandboxów studia użyj <sesja8>-<n… |
| `paths` * | array | Ścieżki względne wobec katalogu pracy maszyny (gwiazdka dozwolona w nazwie). | — |
| `target_dir` * | string | Katalog docelowy na serwerze (--do). | — |

Parametry wspólne MCP w schemacie: brak.

Zachowania MCP (z opisu narzędzia; pozycje sprzeczne z wykazem „Usunąć albo zmienić” nie obowiązują natywnie):

- Pobiera pliki z katalogu pracy maszyny (ścieżki względne) do katalogu docelowego (danaco-vm pobierz). Wykonaj przed VmLinuxStop.
- Ograniczenia użycia z opisu MCP: NIE należy używać po `VmLinuxStop`; dane maszyny już nie istnieją.

Usunąć albo zmienić względem MCP:

- `job` → `vm_session`

Ulepszenia (lista kontrolna autora):

- [ ] [bezpieczeństwo] `target_dir` z istniejącymi plikami: nadpisanie wymaga `replace=true`; nadpisywane pliki trafiają do kosza sesji
- [ ] [funkcja] `paths` przyjmuje wzorce glob; wynik podaje pliki z rozmiarem i skrótem
- [ ] [funkcja] `newer_only`: tylko pliki zmienione od poprzedniego pobrania

### `Vm<Pula>Screenshot` → `Vm<Pula>Screenshot`

Zapisuje zrzut ekranu maszyny do pliku PNG i zwraca go jako obraz.

Dotyczy pul `Windows`, `Android`, `DesignStudio`; opis i parametry z puli `Windows`.

Stan natywny: `vm/screen.ts`, `vm/png.ts`; forma lokalna: klient VNC `vm/local/vnc.ts` (`windows`, `design-studio`) i `screencap` (`android`), forma chmury: operacja `ekran` — komplet.

Parametry MCP (`*` — wymagany):

| Parametr | Typ i wartości | Znaczenie | Domyślnie |
|---|---|---|---|
| `job` | string | Identyfikator zadania (--zadanie): osobna sesja. | 8 pierwszych znaków CLAUDE_CODE_SESSION_ID; dla kilku sandboxów studia użyj <sesja8>-<n… |
| `path` | string | Plik PNG do zapisu. | w $TMPDIR |

Parametry wspólne MCP w schemacie: brak.

Zachowania MCP (z opisu narzędzia; pozycje sprzeczne z wykazem „Usunąć albo zmienić” nie obowiązują natywnie):

- Zrzut ekranu maszyny (danaco-vm ekran) zapisany do pliku PNG i zwrócony jako obraz.
- Ograniczenia użycia z opisu MCP: NIE należy używać do sterowania maszyną; służy do tego `VmWindowsInput`.

Usunąć albo zmienić względem MCP:

- `job` → `vm_session`

Ulepszenia (lista kontrolna autora):

- [ ] [znaki] obraz zapisany w `$DANACO_SESSION/native/vm/`; w wyniku ścieżka, wymiary i skrót; obraz dołączany do kontekstu tylko przy `attach=true`
- [ ] [funkcja] `region` (x, y, szerokość, wysokość) i `scale` — mniejszy obraz dla modelu
- [ ] [funkcja] `diff_since`: procent zmienionych pikseli i prostokąt zmian względem poprzedniego zrzutu (ocena, czy ekran się zmienił, bez oglądania obrazu)
- [ ] [funkcja] `intended`: istniejący plik pod `path` daje alarm bez zapisu, a potwierdzone nadpisanie idzie transakcją z migawką cofaną przez `Undo` (wymagania W7.7, W7.13)

### `Vm<Pula>Input` → `Vm<Pula>Input`

Wysyła na ekran maszyny ruchy myszy, klawisze albo dotyk (lista do 50 akcji).

Dotyczy pul `Windows`, `Android`, `DesignStudio`; opis i parametry z puli `Windows`.

Stan natywny: `vm/screen.ts`, `vm/png.ts`; forma lokalna: klient VNC `vm/local/vnc.ts` (`windows`, `design-studio`) i adb (`android`), forma chmury: operacja `sterowanie` — komplet.

Parametry MCP (`*` — wymagany):

| Parametr | Typ i wartości | Znaczenie | Domyślnie |
|---|---|---|---|
| `job` | string | Identyfikator zadania (--zadanie): osobna sesja. | 8 pierwszych znaków CLAUDE_CODE_SESSION_ID; dla kilku sandboxów studia użyj <sesja8>-<n… |
| `actions` * | array | Akcje: {action: move, x, y} \| {action: click, button: 1\|3} \| {action: type, text} \| {action: paste, text} \| {action: key, key} \| {action: pause, se… | — |

Parametry wspólne MCP w schemacie: brak.

Zachowania MCP (z opisu narzędzia; pozycje sprzeczne z wykazem „Usunąć albo zmienić” nie obowiązują natywnie):

- Wejście na ekran maszyny. Akcje: {action: move, x, y} | {action: click, button: 1|3} | {action: type, text} | {action: paste, text} | {action: key, key} | {action: pause, seconds}.
- Ograniczenia użycia z opisu MCP: NIE należy używać do poleceń powłoki; służy do tego `VmWindowsExec`.

Usunąć albo zmienić względem MCP:

- `job` → `vm_session`
- akcja `pause` z czasem w sekundach — odrzucana jako oczekiwanie powyżej progu Operatora (`DANACO_TOOLS_VM_INPUT_PAUSE_MAX_S`, domyślnie 1)

Ulepszenia (lista kontrolna autora):

- [ ] [funkcja] `screenshot_after=true`: zrzut po serii akcji w tym samym wywołaniu (jedno wywołanie zamiast dwóch)
- [ ] [funkcja] akcje `drag`, `scroll`, `key_combo`; kontrola współrzędnych względem rozdzielczości ekranu przed wysłaniem
- [ ] [znaki] potwierdzenie `50/50 akcji` bez echa listy

### `VmAndroidInstall` → `VmAndroidInstall`

Instaluje plik APK albo AAB wysłany wcześniej narzędziem `VmAndroidUpload`.

Stan natywny: `vm/android.ts`; wykonanie w backendzie formy wywołania (`vm/local/`, `vm/cloud/`) — komplet w obu formach.

Parametry MCP (`*` — wymagany):

| Parametr | Typ i wartości | Znaczenie | Domyślnie |
|---|---|---|---|
| `job` | string | Identyfikator zadania (--zadanie): osobna sesja. | 8 pierwszych znaków CLAUDE_CODE_SESSION_ID; dla kilku sandboxów studia użyj <sesja8>-<n… |
| `file` * | string | Nazwa pliku .apk lub .aab z katalogu wysłanego przez VmAndroidUpload. | — |

Parametry wspólne MCP w schemacie: brak.

Zachowania MCP (z opisu narzędzia; pozycje sprzeczne z wykazem „Usunąć albo zmienić” nie obowiązują natywnie):

- Instaluje plik APK albo AAB z katalogu wysłanego przez VmAndroidUpload (danaco-vm instaluj).
- Ograniczenia użycia z opisu MCP: NIE należy używać do uruchomienia aplikacji; służy do tego `VmAndroidRun`.

Usunąć albo zmienić względem MCP:

- `job` → `vm_session`

Ulepszenia (lista kontrolna autora):

- [ ] [funkcja] wynik podaje nazwę pakietu, wersję i aktywność startową odczytane z pliku — dane dla `VmAndroidRun`
- [ ] [funkcja] `run=true`: instalacja i uruchomienie jednym wywołaniem

### `VmAndroidRun` → `VmAndroidRun`

Uruchamia zainstalowaną aplikację na urządzeniu.

Stan natywny: `vm/android.ts`; wykonanie w backendzie formy wywołania (`vm/local/`, `vm/cloud/`) — komplet w obu formach.

Parametry MCP (`*` — wymagany):

| Parametr | Typ i wartości | Znaczenie | Domyślnie |
|---|---|---|---|
| `job` | string | Identyfikator zadania (--zadanie): osobna sesja. | 8 pierwszych znaków CLAUDE_CODE_SESSION_ID; dla kilku sandboxów studia użyj <sesja8>-<n… |
| `package` * | string | Nazwa pakietu. | — |
| `activity` | string | Aktywność; domyślnie startowa. | — |

Parametry wspólne MCP w schemacie: brak.

Zachowania MCP (z opisu narzędzia; pozycje sprzeczne z wykazem „Usunąć albo zmienić” nie obowiązują natywnie):

- Uruchamia aplikację (danaco-vm uruchom).
- Ograniczenia użycia z opisu MCP: NIE należy używać do instalacji pliku; służy do tego `VmAndroidInstall`.

Usunąć albo zmienić względem MCP:

- `job` → `vm_session`

Ulepszenia (lista kontrolna autora):

- [ ] [funkcja] wynik potwierdza start (aktywność na pierwszym planie) albo podaje ostatnie wiersze bufora awarii pakietu
- [ ] [funkcja] `logcat_lines`: dołączenie N wierszy dziennika pakietu po starcie

### `VmAndroidUi` → `VmAndroidUi`

Zwraca elementy interfejsu urządzenia ze współrzędnymi środka dla narzędzia `VmAndroidInput`.

Stan natywny: `vm/android.ts`; wykonanie w backendzie formy wywołania (`vm/local/`, `vm/cloud/`) — komplet w obu formach.

Parametry MCP (`*` — wymagany):

| Parametr | Typ i wartości | Znaczenie | Domyślnie |
|---|---|---|---|
| `job` | string | Identyfikator zadania (--zadanie): osobna sesja. | 8 pierwszych znaków CLAUDE_CODE_SESSION_ID; dla kilku sandboxów studia użyj <sesja8>-<n… |

Parametry wspólne MCP w schemacie: brak.

Zachowania MCP (z opisu narzędzia; pozycje sprzeczne z wykazem „Usunąć albo zmienić” nie obowiązują natywnie):

- Elementy interfejsu ze współrzędnymi środka do VmAndroidInput (danaco-vm ui).
- Ograniczenia użycia z opisu MCP: NIE należy używać do odczytu dziennika; służy do tego `VmAndroidLogcat`.

Usunąć albo zmienić względem MCP:

- `job` → `vm_session`

Ulepszenia (lista kontrolna autora):

- [ ] [znaki] tylko elementy klikalne i z tekstem: `tekst|id-zasobu x,y`; pełne drzewo w pliku sesji
- [ ] [funkcja] `find`: wyrażenie zawężające elementy po tekście albo identyfikatorze

### `VmAndroidLogcat` → `VmAndroidLogcat`

Zwraca dziennik logcat i bufor awarii urządzenia, opcjonalnie dla jednego pakietu.

Stan natywny: `vm/android.ts`; wykonanie w backendzie formy wywołania (`vm/local/`, `vm/cloud/`) — komplet w obu formach.

Parametry MCP (`*` — wymagany):

| Parametr | Typ i wartości | Znaczenie | Domyślnie |
|---|---|---|---|
| `job` | string | Identyfikator zadania (--zadanie): osobna sesja. | 8 pierwszych znaków CLAUDE_CODE_SESSION_ID; dla kilku sandboxów studia użyj <sesja8>-<n… |
| `package` | string | Zawęża do pakietu. | — |
| `lines` | integer | Liczba linii (--linie). | — |
| `filter` | string | Znaczniki logcat, np. 'flutter:V *:S' (--filtr). | — |

Parametry wspólne MCP w schemacie: brak.

Zachowania MCP (z opisu narzędzia; pozycje sprzeczne z wykazem „Usunąć albo zmienić” nie obowiązują natywnie):

- Dziennik i bufor awarii (danaco-vm logcat).
- Ograniczenia użycia z opisu MCP: NIE należy używać do odczytu elementów interfejsu; służy do tego `VmAndroidUi`.

Usunąć albo zmienić względem MCP:

- `job` → `vm_session`

Ulepszenia (lista kontrolna autora):

- [ ] [znaki] domyślnie poziom `W` i wyższy oraz bufor awarii; powtórzone wiersze zwinięte; ślad stosu skrócony do ramek pakietu aplikacji
- [ ] [funkcja] `since_start=true`: wiersze od ostatniego `VmAndroidRun`

### `VmDesignStudioSheet` → `VmDesignStudioSheet`

Zwraca bieżący arkusz podglądu profilu sandboxa jako plik PNG albo sam stan w JSON.

Stan natywny: `vm/studio.ts`, bez `wait_s`; wykonanie w backendzie formy wywołania (`vm/local/`, `vm/cloud/`) — komplet w obu formach.

Parametry MCP (`*` — wymagany):

| Parametr | Typ i wartości | Znaczenie | Domyślnie |
|---|---|---|---|
| `job` | string | Identyfikator zadania (--zadanie): osobna sesja. | 8 pierwszych znaków CLAUDE_CODE_SESSION_ID; dla kilku sandboxów studia użyj <sesja8>-<n… |
| `target` | string | Katalog albo plik PNG (--do). | — |
| `state` | boolean | Tylko JSON, bez pliku (--stan). | — |
| `file` | string | Ścieżka względna wobec /praca: arkusz tego pliku (--plik). | — |
| `wait_s` | integer | Czekanie na budowę arkusza (--czekaj). | — |
| `profile` | string: `graphics`, `web`, `3d`, `animation`, `video` | Profil sandboxa: graphics, web, 3d, animation, video. Wymagany przy start; przy kilku otwartych sandboxach wskazuje właściwy. | — |

Parametry wspólne MCP w schemacie: brak.

Zachowania MCP (z opisu narzędzia; pozycje sprzeczne z wykazem „Usunąć albo zmienić” nie obowiązują natywnie):

- Bieżący arkusz podglądu profilu (danaco-vm arkusz): target zapisuje PNG studio-arkusz-<id>.png do katalogu albo pliku i zwraca JSON (arkusz_id, ocena, plik); state=true zwraca sam JSON. Obejrzenie arkusza jest wymagane przed VmDesignStudioGet.
- Ograniczenia użycia z opisu MCP: NIE należy używać do pobierania wyników; służy do tego `VmDesignStudioGet`, które wymaga obejrzenia arkusza.

Usunąć albo zmienić względem MCP:

- `wait_s` — arkusz gotowy jest doręczany zdarzeniem
- `job` → `vm_session`

Ulepszenia (lista kontrolna autora):

- [ ] [znaki] `state=true` domyślnie: identyfikator arkusza, ocena, ścieżka pliku; obraz dołączany przy `attach=true`
- [ ] [funkcja] `diff_since` jak w zrzucie ekranu

### `VmDesignStudioRender` → `VmDesignStudioRender`

Zleca render finalny poza gniazdem albo wypisuje, anuluje i odbiera zlecone rendery.

Stan natywny: `vm/studio.ts`, bez `wait_s`; wykonanie w backendzie formy wywołania (`vm/local/`, `vm/cloud/`) — komplet w obu formach.

Parametry MCP (`*` — wymagany):

| Parametr | Typ i wartości | Znaczenie | Domyślnie |
|---|---|---|---|
| `job` | string | Identyfikator zadania (--zadanie): osobna sesja. | 8 pierwszych znaków CLAUDE_CODE_SESSION_ID; dla kilku sandboxów studia użyj <sesja8>-<n… |
| `path` | string | Plik albo katalog w /praca do renderu. | — |
| `list` | boolean | Lista renderów konta (--lista). | — |
| `all` | boolean | Z list: także starsze (--wszystkie). | — |
| `wait_s` | integer | Z list: czekanie na koniec (--czekaj). | — |
| `cancel_id` | string | Identyfikator renderu do anulowania. | — |
| `fetch_id` | string | Identyfikator renderu do odbioru (z target_dir). | — |
| `target_dir` | string | Katalog docelowy odbioru (--do). | — |
| `samples` | integer | Próbki (--probki). | — |
| `resolution` | string | Rozdzielczość WxH. | — |
| `frames` | string | Zakres klatek A-B. | — |
| `quality` | string: `draft`, `looks`, `delivery` | Jakość HyperFrames (--jakosc). | — |
| `fps` | integer | Liczba klatek na sekundę. | brak (wartość projektu) |
| `crf` | integer | Współczynnik jakości CRF od 0 do 63 (mniejszy daje lepszą jakość). | brak (wartość projektu) |
| `profile` | string: `graphics`, `web`, `3d`, `animation`, `video` | Profil sandboxa: graphics, web, 3d, animation, video. Wymagany przy start; przy kilku otwartych sandboxach wskazuje właściwy. | — |

Parametry wspólne MCP w schemacie: `format`.

Zachowania MCP (z opisu narzędzia; pozycje sprzeczne z wykazem „Usunąć albo zmienić” nie obowiązują natywnie):

- Render finalny poza gniazdem (danaco-vm renderuj): zlecenie (path), list, cancel_id albo fetch_id z target_dir; dokładnie jeden tryb. Opcje .blend: samples, resolution WxH, frames A-B, format png|exr, fps, crf; HyperFrames: quality draft|looks|delivery, format mp4|webm|mov, fps; .kdenlive: crf.
- Ograniczenia użycia z opisu MCP: NIE należy używać do podglądu roboczego; służy do tego `VmDesignStudioPreview`.

Usunąć albo zmienić względem MCP:

- `wait_s` — zakończenie renderu jest doręczane zdarzeniem `result` wraz z pobraniem do `target_dir`
- `job` → `vm_session`
- przełączniki `list`, `cancel_id`, `fetch_id` → polecenia `action`: `submit`, `list`, `cancel`, `fetch`

Ulepszenia (lista kontrolna autora):

- [ ] [funkcja] postęp renderu (klatka, procent) przez `context.emit`; timer długiego zadania rdzenia informuje o stanie bez udziału agenta
- [ ] [funkcja] `estimate=true`: szacunek czasu z klatki próbnej przed zleceniem pełnego renderu
- [ ] [sterowanie] limit równoległych renderów i czasu renderu ustawiany przez Operatora

### `VmDesignStudioPreview` → `VmDesignStudioPreview`

Zwraca tunel SSH i adres noVNC podglądu sandboxa.

Stan natywny: `vm/studio.ts` (`toolPreview`); wykonanie w backendzie formy wywołania (`vm/local/`, `vm/cloud/`) — komplet w obu formach.

Parametry MCP (`*` — wymagany):

| Parametr | Typ i wartości | Znaczenie | Domyślnie |
|---|---|---|---|
| `job` | string | Identyfikator zadania (--zadanie): osobna sesja. | 8 pierwszych znaków CLAUDE_CODE_SESSION_ID; dla kilku sandboxów studia użyj <sesja8>-<n… |
| `profile` | string: `graphics`, `web`, `3d`, `animation`, `video` | Profil sandboxa: graphics, web, 3d, animation, video. Wymagany przy start; przy kilku otwartych sandboxach wskazuje właściwy. | — |

Parametry wspólne MCP w schemacie: brak.

Zachowania MCP (z opisu narzędzia; pozycje sprzeczne z wykazem „Usunąć albo zmienić” nie obowiązują natywnie):

- Tunel SSH i adres noVNC podglądu (danaco-vm podglad).
- Ograniczenia użycia z opisu MCP: NIE należy używać do renderu finalnego; służy do tego `VmDesignStudioRender`.

Usunąć albo zmienić względem MCP:

- `job` → `vm_session`

Ulepszenia (lista kontrolna autora):

- [ ] [znaki] wynik w 2 wierszach: polecenie tunelu i adres; bez opisu

### `VmDesignStudioProfile` → `VmDesignStudioProfile`

Zmienia narzędzie główne sandboxa w obrębie jego rodzaju; pliki w /praca zostają.

Stan natywny: `vm/studio.ts` (`toolProfile`); wykonanie w backendzie formy wywołania (`vm/local/`, `vm/cloud/`) — komplet w obu formach.

Parametry MCP (`*` — wymagany):

| Parametr | Typ i wartości | Znaczenie | Domyślnie |
|---|---|---|---|
| `job` | string | Identyfikator zadania (--zadanie): osobna sesja. | 8 pierwszych znaków CLAUDE_CODE_SESSION_ID; dla kilku sandboxów studia użyj <sesja8>-<n… |
| `new_profile` * | string: `graphics`, `web`, `3d`, `animation`, `video` | Profil sandboxa: graphics, web, 3d, animation, video. Wymagany przy start; przy kilku otwartych sandboxach wskazuje właściwy. | — |
| `profile` | string: `graphics`, `web`, `3d`, `animation`, `video` | Profil sandboxa: graphics, web, 3d, animation, video. Wymagany przy start; przy kilku otwartych sandboxach wskazuje właściwy. | — |

Parametry wspólne MCP w schemacie: brak.

Zachowania MCP (z opisu narzędzia; pozycje sprzeczne z wykazem „Usunąć albo zmienić” nie obowiązują natywnie):

- Zmienia narzędzie główne w obrębie rodzaju sandboxa; pliki w /praca zostają (danaco-vm zmien-profil).
- Ograniczenia użycia z opisu MCP: NIE należy używać do zmiany projektu; wymaga to nowego `VmDesignStudioStart`.

Usunąć albo zmienić względem MCP:

- `job` → `vm_session`

Ulepszenia (lista kontrolna autora):

- [ ] [funkcja] wynik potwierdza gotowość nowego narzędzia głównego (zdarzenie po przełączeniu), nie samo przyjęcie zlecenia

## 10. Program `cron`

| | |
|---|---|
| **Program MCP** | `cron` — `cron/danaco_cron/actions.py` (206 wierszy), `tools.py` (151) i moduły harmonogramu |
| **Program natywny** | `native/cron` (`CronCreate`, `CronList`, `CronDelete`) |
| **Port TypeScript** | `/danaco-nexus/danaco-projects/danaco-code/src/tools/cron` — 14 plików, 1872 wiersze, komplet 3 narzędzi (`tools.ts`, `service.ts`, `scheduler.ts`) |
| **Braki portu** | wynik polecenia zapisywany do pliku bez doręczenia; własne odliczanie zamiast timerów rdzenia |

### `CronCreate` → `CronCreate`

Tworzy zadanie cykliczne: harmonogram (wyrażenie cron albo interwał) i akcja wykonywana w tle przez serwer.

Stan portu TypeScript: `cron/tools.ts`, `service.ts`, `scheduler.ts`, `schedule.ts`, `store.ts`, `actions.ts`, `locks.ts`, `sink.ts` — komplet.

Parametry MCP (`*` — wymagany):

| Parametr | Typ i wartości | Znaczenie | Domyślnie |
|---|---|---|---|
| `schedule` * | string | Wyrażenie cron z pięcioma polami albo interwał (every 10m, 30s, 2h, 1d). | brak (wymagane) |
| `command` | string | Polecenie bash uruchamiane w tle; wyklucza message. | brak |
| `message` | string | Komunikat dopisywany do inbox.jsonl sesji; wyklucza command. | brak |
| `confirm_command` | boolean | Jawna zgoda na polecenie bash wykonywane cyklicznie bez hooków w chwili wykonania (wymagana z command). | false |
| `timeout_s` | integer | Limit czasu jednego uruchomienia polecenia w sekundach. | 900 |
| `cwd` | string | Katalog roboczy polecenia (sprawdzany polityką ścieżek). | katalog serwera |
| `max_runs` | integer | Liczba uruchomień, po której zadanie się kończy. | bez limitu |
| `expires` | string | Wygaśnięcie: czas względny (2h, 1d) albo data ISO 8601. | bez wygaśnięcia |
| `name` | string | Krótka nazwa zadania w wykazie. | brak |

Parametry wspólne MCP w schemacie: `verbosity`, `fields`, `format`.

Zachowania MCP (z opisu narzędzia; pozycje sprzeczne z wykazem „Usunąć albo zmienić” nie obowiązują natywnie):

- schedule przyjmuje wyrażenie cron z pięcioma polami (minuta godzina dzień miesiąc dzień_tygodnia, czas lokalny serwera) albo interwał: „every 10m”, „every 2h”, „30s”, „1d”; najkrótszy interwał to 30 s.
- Akcja to dokładnie jedno z pól: command (polecenie bash w odłączonym procesie, wyjście w pliku w katalogu cron/output sesji) albo message (komunikat dopisywany do pliku inbox.jsonl w katalogu sesji).
- Zadanie nie uruchamia agentów AI. Wynik polecenia odczytuje się narzędziem Read z pliku wskazanego w podglądzie, a stan procesu pokazuje podgląd operatora.
- max_runs kończy zadanie po zadanej liczbie uruchomień (stan completed); expires (czas względny, np. 2h, albo data ISO 8601) kończy je w zadanym terminie (stan expired).
- Polecenie (command) wymaga jawnej zgody: confirm_command=true. Polecenie crona NIE przechodzi przez hooki PreToolUse w chwili wykonania (były stosowane tylko przy CronCreate), a wykonuje się cyklicznie także po zmianie stanu blokad sesji.
- Polecenie ma limit czasu (timeout_s, domyślnie 900 s; zmienna DANACO_TOOLS_CRON_TIMEOUT_S); po jego przekroczeniu grupa procesów jest kończona. Gdy poprzednie uruchomienie zadania jeszcze trwa, nowy termin jest pomijany.
- Procesy poleceń kończą się razem z serwerem Danaco i po CronDelete (cała grupa procesów).
- Zadania są trwałe (magazyn JSON sesji) i wykonywane tylko, gdy serwer Danaco działa; ominięte terminy (spóźnione o ponad 2 minuty) nie są nadrabiane. Czasy next_run i last_run są lokalnym czasem serwera, bez przesunięcia strefy. Limit aktywnych zadań wynosi 50.
- Ograniczenia użycia z opisu MCP: NIE należy używać do jednorazowego polecenia ani do jego obserwacji; służą do tego Bash i Jobs. Listę zadań zwraca CronList, usuwa CronDelete.

Ulepszenia (lista kontrolna autora):

- [ ] [funkcja] wynik każdego uruchomienia `command` doręczany zdarzeniem (wiersz stanu i koniec wyjścia) zamiast pliku do ręcznego odczytu; `deliver` = `always`, `error`, `change` (tylko gdy wyjście różni się od poprzedniego), `none`
- [ ] [funkcja] `message` doręczany jako zdarzenie do kontekstu agenta (przypomnienie), nie tylko wpis `inbox.jsonl`
- [ ] [funkcja] `at`: jednorazowe uruchomienie o wskazanym czasie (data ISO albo czas względny) bez `max_runs=1`
- [ ] [funkcja] odliczanie przez `context.clock` rdzenia — testy z `ManualClock` bez czekania; brak osobnego procesu harmonogramu
- [ ] [bezpieczeństwo] `command` przechodzi strażnicę terminala (`rejectWaitingCommand`, wzorce masowej edycji i usuwania); `confirm_command` zostaje
- [ ] [znaki] potwierdzenie `cron-3 every 10m następne 14:40`
- [ ] [sterowanie] `DANACO_TOOLS_CRON_MAX_ACTIVE`, `_MIN_INTERVAL_S`, `_MAX_RUNTIME_S`; pominięcie uruchomienia, gdy poprzednie jeszcze trwa (`overlap` = `skip`, `queue`)

### `CronList` → `CronList`

Zwraca wykaz zadań cyklicznych sesji: identyfikator, harmonogram, akcję, następne i ostatnie uruchomienie, licznik i stan.

Stan portu TypeScript: `cron/tools.ts` — komplet.

Parametry MCP (`*` — wymagany):

| Parametr | Typ i wartości | Znaczenie | Domyślnie |
|---|---|---|---|
| `state` | string: `all`, `active`, `completed`, `expired` | Filtr stanu: all, active, completed, expired. | all |

Parametry wspólne MCP w schemacie: `verbosity`, `fields`, `format`.

Zachowania MCP (z opisu narzędzia; pozycje sprzeczne z wykazem „Usunąć albo zmienić” nie obowiązują natywnie):

- state zawęża wykaz do zadań aktywnych (active), zakończonych limitem uruchomień (completed) albo wygasłych (expired); domyślnie all.
- Pole last_exit zawiera kod wyjścia ostatniego uruchomionego polecenia, o ile proces już się zakończył.
- Ograniczenia użycia z opisu MCP: NIE należy używać do tworzenia ani usuwania zadań; służą do tego CronCreate i CronDelete.

Ulepszenia (lista kontrolna autora):

- [ ] [znaki] wiersz na zadanie: `cron-3 active every 10m następne 14:40 ostatnie 0 (12×)`
- [ ] [funkcja] `id`: szczegóły jednego zadania z ostatnimi 5 uruchomieniami (czas, kod wyjścia, ścieżka wyjścia)

### `CronDelete` → `CronDelete`

Usuwa zadanie cykliczne po identyfikatorze; kolejne terminy nie są uruchamiane, a działający proces zadania jest kończony (cała grupa procesów).

Stan portu TypeScript: `cron/tools.ts` — komplet.

Parametry MCP (`*` — wymagany):

| Parametr | Typ i wartości | Znaczenie | Domyślnie |
|---|---|---|---|
| `id` * | string | Identyfikator zadania (cron-N). | brak (wymagane) |

Parametry wspólne MCP w schemacie: `verbosity`, `fields`, `format`.

Zachowania MCP (z opisu narzędzia; pozycje sprzeczne z wykazem „Usunąć albo zmienić” nie obowiązują natywnie):

- id pochodzi z wyniku CronCreate albo z CronList (np. cron-3).
- Proces uruchomiony wcześniej dostaje SIGTERM, a po 3 s SIGKILL.
- Ograniczenia użycia z opisu MCP: NIE należy używać do wstrzymania zadania na pewien czas; służy do tego ponowne utworzenie przez CronCreate z expires.

Ulepszenia (lista kontrolna autora):

- [ ] [bezpieczeństwo] dwa kroki przy `ids` wielu zadań albo `all=true`; usunięta definicja trafia do kosza sesji i wraca przez `Undo`
- [ ] [funkcja] polecenia `pause` i `resume` w parametrze `action` (wstrzymanie bez usuwania); `delete` pozostaje domyślne

## 11. Program `lsp`

| | |
|---|---|
| **Program MCP** | `lsp` — `lsp/danaco_lsp/client.py` (338 wierszy), `operations.py` (280), `symbols.py` (258), `tools.py` (204) |
| **Program natywny** | `native/lsp` (`Lsp`, `SearchCode`), `native/lsp/code` (`CodeRename`, `CodeProfile`, nowe) |
| **Port TypeScript** | `/danaco-nexus/danaco-projects/danaco-code/src/tools/lsp` — 16 plików, 2640 wierszy, oba narzędzia z pulą serwerów (`pool.ts`) i indeksem symboli |
| **Braki portu** | brak operacji `rename` i interfejsu dla innych programów (`native/lsp/api.ts`) |

### `Lsp` → `Lsp`

Wykonuje operację serwera języka (LSP) na pliku kodu: definicja, referencje, hover, symbole dokumentu i obszaru roboczego, diagnostyka.

Stan portu TypeScript: `lsp/lsp-tool.ts`, `operation.ts`, `client.ts`, `pool.ts`, `protocol.ts`, `servers.ts`, `normalize.ts`, `render.ts`, `files.ts` — operacje `definition`, `references`, `hover`, `document_symbols`, `workspace_symbols`, `diagnostics`.

Parametry MCP (`*` — wymagany):

| Parametr | Typ i wartości | Znaczenie | Domyślnie |
|---|---|---|---|
| `operation` * | string: `definition`, `references`, `hover`, `document_symbols`, `workspace_symbols`, `diagnostics` | Operacja serwera języka. | brak (wymagane) |
| `file` | string | Plik kodu (wymagany poza workspace_symbols). | brak |
| `line` | integer | Wiersz od 1 (definition, references, hover). | 1 |
| `column` | integer | Kolumna od 1 (definition, references, hover). | 1 |
| `query` | string | Fragment nazwy symbolu (workspace_symbols). | brak |
| `language` | string: `python`, `typescript`, `javascript`, `go`, `rust`, `c`, `cpp` | Język wymuszony zamiast wykrytego po rozszerzeniu. | wykrywany |
| `root` | string | Korzeń projektu. | najbliższy katalog ze znacznikiem projektu |
| `include_declaration` | boolean | Referencje razem z deklaracją. | true |
| `limit` | integer | Najwyżej tyle pozycji w wyniku. | 100 |
| `timeout_s` | number | Czas oczekiwania na serwer w sekundach. | 20 |

Parametry wspólne MCP w schemacie: `verbosity`, `fields`, `format`, `save_to`.

Zachowania MCP (z opisu narzędzia; pozycje sprzeczne z wykazem „Usunąć albo zmienić” nie obowiązują natywnie):

- operation: definition, references i hover wymagają file, line i column (numeracja od 1); document_symbols i diagnostics wymagają file; workspace_symbols wymaga query (file lub root wskazuje projekt).
- Serwer jest wybierany po rozszerzeniu pliku spośród dostępnych na hoście: Python (pyright-langserver, pylsp), TypeScript i JavaScript (typescript-language-server), Go (gopls), Rust (rust-analyzer), C i C++ (clangd). Procesy są współdzielone i wygaszane po bezczynności.
- Bez serwera języka wynik pochodzi z analizy lokalnej (pole analysis: ast, ctags, regex, index, text): symbole dokumentu i obszaru, definicja po nazwie, referencje jako wystąpienia słowa, składnia Pythona; diagnostyka innych języków jest niedostępna.
- Wynik zawiera listę pozycji (path, line, column, text) lub symboli (name, kind, container); limit ogranicza liczbę pozycji, timeout_s czas oczekiwania na serwer.
- Ograniczenia użycia z opisu MCP: NIE należy używać do wyszukiwania symbolu po nazwie w całym repozytorium; służy do tego SearchCode. NIE należy używać do szukania tekstu; służy do tego SearchContent.

Usunąć albo zmienić względem MCP:

- `timeout_s` jako czas czekania agenta — zostaje jako limit pracy serwera języka; po limicie wynik z analizy lokalnej

Ulepszenia (lista kontrolna autora):

- [ ] [funkcja] operacje `rename` (podgląd zmian dla `CodeRename`), `implementations`, `type_definition`, `call_hierarchy` (wołający i wołani), `code_actions`
- [ ] [funkcja] adresowanie po nazwie: `symbol` zamiast `line` i `column` (narzędzie znajduje pozycję definicji samo)
- [ ] [funkcja] `diagnostics` dla wielu plików i `changed=true` (pliki zmienione w sesji); wynik posortowany według wagi, bez powtórzeń
- [ ] [znaki] `references` grupowane według pliku z licznikami i podziałem definicja / import / użycie / test; `hover` skrócony do sygnatury i pierwszego zdania dokumentacji
- [ ] [szybkość] pula serwerów utrzymywana między wywołaniami z rozgrzaniem po pierwszym użyciu języka; indeksowanie długie zgłasza postęp przez `context.emit`
- [ ] [funkcja] interfejs `native/lsp/api.ts` dla innych programów: odwołania do symbolu, zmiana nazwy, diagnostyka pliku (weryfikacja po zapisie w `Edit`)
- [ ] [sterowanie] `DANACO_TOOLS_LSP_SERVERS` (dozwolone serwery), `_IDLE_S`, `_MAX_SERVERS`

### `SearchCode` → `SearchCode`

Wyszukuje definicje symboli (klasy, funkcje, metody, stałe, typy) w repozytorium po nazwie i zwraca plik, wiersz, rodzaj i kontener.

Stan portu TypeScript: `lsp/search-tool.ts`, `symbols-index.ts`, `symbols-python.ts`, `symbols-regex.ts` — komplet.

Parametry MCP (`*` — wymagany):

| Parametr | Typ i wartości | Znaczenie | Domyślnie |
|---|---|---|---|
| `query` * | string | Nazwa lub fragment nazwy symbolu. | brak (wymagane) |
| `path` | string | Katalog lub plik do przeszukania. | katalog roboczy serwera |
| `kind` | string | Rodzaj symbolu: class, function, method, variable, constant, interface, type, enum, module, struct, field. | wszystkie |
| `match` | string: `substring`, `prefix`, `exact`, `regex` | Dopasowanie nazwy: substring, prefix, exact albo regex. | substring |
| `glob` | string | Wzorzec plików, np. *.py. | wszystkie pliki źródłowe |
| `language` | string | Język (python, typescript, javascript, go, rust, c, cpp); z serwerem języka zapytanie trafia do niego. | wszystkie |
| `limit` | integer | Najwyżej tyle symboli w wyniku. | 50 |

Parametry wspólne MCP w schemacie: `verbosity`, `fields`, `format`, `save_to`.

Zachowania MCP (z opisu narzędzia; pozycje sprzeczne z wykazem „Usunąć albo zmienić” nie obowiązują natywnie):

- query dopasowuje nazwę symbolu: match=substring (domyślnie, bez rozróżniania wielkości liter), prefix, exact albo regex; wyniki są uporządkowane od dokładnych trafień.
- path wskazuje katalog lub plik (domyślnie katalog roboczy serwera); kind zawęża rodzaj (class, function, method, variable, constant, interface, type, enum, module, struct, field); glob i language zawężają pliki.
- Indeks powstaje lokalnie: ast dla Pythona, ctags (gdy dostępny) albo wyrażenia regularne dla pozostałych języków. Przy podanym language i dostępnym serwerze języka zapytanie trafia najpierw do serwera (workspace/symbol); pole analysis podaje źródło wyniku.
- Katalogi .git, node_modules, __pycache__, venv oraz ścieżki chronione są pomijane; wynik trafia też do podglądu wyszukiwań operatora.
- Ograniczenia użycia z opisu MCP: NIE należy używać do wyszukiwania tekstu w treści plików; służy do tego SearchContent. NIE należy używać do definicji w miejscu użycia ani do referencji; służy do tego Lsp.

Ulepszenia (lista kontrolna autora):

- [ ] [szybkość] indeks symboli w pamięci podręcznej sesji (`$DANACO_SESSION/native/lsp/`), odświeżany przyrostowo po `mtime` plików
- [ ] [znaki] wiersz `rodzaj nazwa plik:wiersz [kontener]` ze wspólnym przedrostkiem katalogu wypisanym raz
- [ ] [funkcja] `with_signature=true`: sygnatura definicji; `with_references=true`: liczba odwołań
- [ ] [funkcja] `queries`: kilka nazw jednym wywołaniem; dopasowanie rozmyte z rozbiciem camelCase i snake_case
- [ ] [funkcja] `exported_only` i `exclude_tests`

## 12. Program `git`

| | |
|---|---|
| **Program MCP** | `git` — `git/danaco_git/tools.py` (297 wierszy), `repo.py` (183) |
| **Program natywny** | `native/git` (`GitStatus`, `GitDiff`, `GitLog`, `GitShow`, `GitBranch`, `GitCommit` oraz nowe `GitCheckpoint`, `GitStage`, `GitReview`) |
| **Port TypeScript** | `/danaco-nexus/danaco-projects/danaco-code/src/tools/git` — 14 plików, 1870 wierszy, komplet 6 narzędzi z polityką gałęzi chronionych (`policy.ts`) |
| **Braki portu** | brak indeksu selektywnego, punktów kontrolnych i samokontroli różnic |

### `GitStatus` → `GitStatus`

Zwraca stan repozytorium git: gałąź, śledzenie zdalne (przód i tył), zmiany indeksowane, nieindeksowane, pliki nieśledzone i konflikty.

Stan portu TypeScript: `git/read-tools.ts`, `status.ts`, `history.ts`, `output.ts`, `repo.ts`, `arguments.ts`, `policy.ts` — komplet.

Parametry MCP (`*` — wymagany):

| Parametr | Typ i wartości | Znaczenie | Domyślnie |
|---|---|---|---|
| `repo` | string | Katalog w repozytorium git (także podkatalog). | katalog roboczy serwera |
| `untracked` | string: `normal`, `all`, `no` | Pliki nieśledzone: normal, all (rozwija katalogi) albo no. | normal |
| `limit` | integer | Najwyżej tyle plików na grupę w tekście wyniku. | 200 |

Parametry wspólne MCP w schemacie: `verbosity`, `fields`, `format`, `save_to`.

Zachowania MCP (z opisu narzędzia; pozycje sprzeczne z wykazem „Usunąć albo zmienić” nie obowiązują natywnie):

- Wynik zawiera liczbę zmian i listy plików z rodzajem zmiany (modified, added, deleted, renamed…); untracked=no pomija pliki nieśledzone, untracked=all rozwija katalogi.
- Stan trafia też do podglądu operatora (panel git) ze stanem gałęzi i liczbą zmian.
- Treść zmian pokazuje GitDiff, historię GitLog.
- Ograniczenia użycia z opisu MCP: NIE należy używać do odczytu zawartości plików; służy do tego Read. NIE należy używać do poleceń zapisu git; służą do tego GitCommit i GitBranch.

Ulepszenia (lista kontrolna autora):

- [ ] [znaki] wynik: `gałąź ↑2 ↓0 | indeks 3 | robocze 5 | nieśledzone 12 | konflikty 0`, potem pliki pogrupowane według katalogu do limitu; pomiar MCP małego repozytorium: 126 znaków
- [ ] [funkcja] `stat=true`: liczba dodanych i usuniętych wierszy na plik (`--numstat`)
- [ ] [funkcja] wykrycie operacji w toku (rebase, merge, cherry-pick, bisect) i gałęzi chronionej w pierwszym wierszu
- [ ] [funkcja] `repos`: stan kilku repozytoriów i worktree jednym wywołaniem
- [ ] [szybkość] jedno wywołanie `git status --porcelain=v2 --branch -z` przez `context.spawn`

### `GitDiff` → `GitDiff`

Zwraca diff w postaci unified (albo zestawienie stat) zmian roboczych, indeksowanych lub między rewizjami.

Stan portu TypeScript: `git/read-tools.ts`, `status.ts`, `history.ts`, `output.ts`, `repo.ts`, `arguments.ts`, `policy.ts` — komplet.

Parametry MCP (`*` — wymagany):

| Parametr | Typ i wartości | Znaczenie | Domyślnie |
|---|---|---|---|
| `repo` | string | Katalog w repozytorium git (także podkatalog). | katalog roboczy serwera |
| `paths` | array | Ścieżki zawężające wynik (względem repozytorium albo bezwzględne). | całe repozytorium |
| `staged` | boolean | Diff indeksu (zmiany zaindeksowane). | false |
| `base` | string | Rewizja wyjściowa. | brak |
| `target` | string | Rewizja docelowa (wymaga base). | brak |
| `stat` | boolean | Tylko zestawienie zmian zamiast pełnego diffu. | false |
| `context` | integer | Liczba wierszy kontekstu. | 3 |

Parametry wspólne MCP w schemacie: `verbosity`, `fields`, `format`, `save_to`.

Zachowania MCP (z opisu narzędzia; pozycje sprzeczne z wykazem „Usunąć albo zmienić” nie obowiązują natywnie):

- Bez pól dodatkowych: zmiany robocze względem indeksu. staged=true: indeks względem HEAD. base: rewizja wyjściowa (z target: różnica base→target, bez target: base względem stanu roboczego albo indeksu przy staged).
- Pliki nieśledzone nie wchodzą do diffu; wykazuje je GitStatus. Pliki chronione polityką ścieżek są pomijane (hidden_by_policy), a base i target muszą wskazywać rewizje, nie pliki (bez postaci rewizja:ścieżka).
- stat=true zwraca samo zestawienie liczby zmienionych wierszy; context ustawia liczbę wierszy kontekstu (domyślnie 3).
- Pełny diff jest zapisywany jako plik .diff dla podglądu operatora (diff_ref); długi wynik jest ucinany, a pełna treść trafia do pliku wskazanego w wyniku.
- Ograniczenia użycia z opisu MCP: NIE należy używać do historii rewizji; służy do tego GitLog. NIE należy używać do zawartości pojedynczej rewizji; służy do tego GitShow.

Ulepszenia (lista kontrolna autora):

- [ ] [znaki] domyślnie zestawienie `stat` i fragmenty do limitu, z plikami generowanymi, blokad zależności i binarnymi zwiniętymi do wiersza; pełna różnica w pliku sesji
- [ ] [funkcja] `function_context=true`: fragmenty z nazwą funkcji obejmującej; `symbol`: różnica jednej funkcji (`git log -L` i granice z `native/safety`)
- [ ] [funkcja] `word_diff=true` dla dokumentów i wierszy długich
- [ ] [funkcja] `ignore_whitespace=true` i `ignore_moved=true` (przeniesione bloki oznaczone, nie wypisane dwa razy)
- [ ] [bezpieczeństwo] pliki chronione polityką pominięte z licznikiem, sekrety w różnicy maskowane

### `GitLog` → `GitLog`

Zwraca historię rewizji z filtrami: zakres, ścieżki, autor, daty i fragment komunikatu.

Stan portu TypeScript: `git/read-tools.ts`, `status.ts`, `history.ts`, `output.ts`, `repo.ts`, `arguments.ts`, `policy.ts` — komplet.

Parametry MCP (`*` — wymagany):

| Parametr | Typ i wartości | Znaczenie | Domyślnie |
|---|---|---|---|
| `repo` | string | Katalog w repozytorium git (także podkatalog). | katalog roboczy serwera |
| `paths` | array | Ścieżki zawężające wynik (względem repozytorium albo bezwzględne). | całe repozytorium |
| `range` | string | Rewizja lub zakres (a..b). | HEAD |
| `author` | string | Filtr autora (wyrażenie regularne). | brak |
| `since` | string | Rewizje od daty. | brak |
| `until` | string | Rewizje do daty. | brak |
| `grep` | string | Filtr komunikatu (wyrażenie regularne). | brak |
| `max_count` | integer | Liczba rewizji. | 30 |
| `skip` | integer | Liczba pomijanych rewizji (strona). | 0 |

Parametry wspólne MCP w schemacie: `verbosity`, `fields`, `format`, `save_to`.

Zachowania MCP (z opisu narzędzia; pozycje sprzeczne z wykazem „Usunąć albo zmienić” nie obowiązują natywnie):

- Każda pozycja ma hash, skrót, autora, adres e-mail, datę ISO 8601, temat i odwołania (gałęzie, znaczniki).
- range przyjmuje rewizję lub zakres (np. main..feat/e3); max_count (domyślnie 30, najwyżej 500) i skip stronicują wynik; next_skip wskazuje kolejną stronę.
- since i until przyjmują daty w postaci przyjmowanej przez git (2026-11-01, „2 weeks ago”).
- Ograniczenia użycia z opisu MCP: NIE należy używać do treści zmian; służą do tego GitShow i GitDiff.

Ulepszenia (lista kontrolna autora):

- [ ] [znaki] wiersz `skrót data temat (autor)`; adres e-mail i pełny skrót tylko przy `verbosity=verbose`
- [ ] [funkcja] `stat=true` (pliki i liczby wierszy na rewizję), `pickaxe` (`-S`), `regex` (`-G`), `follow=true` dla jednego pliku
- [ ] [funkcja] `group_by`: `type` (typ Conventional Commits), `author`, `day` — liczniki zamiast listy

### `GitShow` → `GitShow`

Zwraca zawartość rewizji: metadane (hash, autor, data, temat, treść komunikatu) i diff zmian.

Stan portu TypeScript: `git/read-tools.ts`, `status.ts`, `history.ts`, `output.ts`, `repo.ts`, `arguments.ts`, `policy.ts` — komplet.

Parametry MCP (`*` — wymagany):

| Parametr | Typ i wartości | Znaczenie | Domyślnie |
|---|---|---|---|
| `repo` | string | Katalog w repozytorium git (także podkatalog). | katalog roboczy serwera |
| `paths` | array | Ścieżki zawężające wynik (względem repozytorium albo bezwzględne). | całe repozytorium |
| `rev` | string | Rewizja do pokazania. | HEAD |
| `stat` | boolean | Tylko zestawienie zmian zamiast pełnego diffu. | false |
| `context` | integer | Liczba wierszy kontekstu. | 3 |

Parametry wspólne MCP w schemacie: `verbosity`, `fields`, `format`, `save_to`.

Zachowania MCP (z opisu narzędzia; pozycje sprzeczne z wykazem „Usunąć albo zmienić” nie obowiązują natywnie):

- rev domyślnie wskazuje HEAD i musi wskazywać rewizję (nie plik ani drzewo); paths zawęża diff do wybranych plików; stat=true pomija pełny diff i zwraca zestawienie. Pliki chronione polityką ścieżek są pomijane (hidden_by_policy).
- Pełny diff trafia do podglądu operatora jako plik .diff (diff_ref); długi wynik jest ucinany z odnośnikiem do pliku z pełną treścią.
- Ograniczenia użycia z opisu MCP: NIE należy używać do wykazu wielu rewizji; służy do tego GitLog. NIE należy używać do zmian niezatwierdzonych; służy do tego GitDiff.

Ulepszenia (lista kontrolna autora):

- [ ] [znaki] metadane w 2 wierszach, zestawienie `stat`, fragmenty do limitu jak w `GitDiff`
- [ ] [funkcja] `file`: treść pliku w rewizji (`rev:ścieżka`) z selektorami zakresu jak w `Read`
- [ ] [funkcja] `revs`: kilka rewizji jednym wywołaniem

### `GitBranch` → `GitBranch`

Wykazuje, tworzy i przełącza gałęzie repozytorium git; nie usuwa gałęzi.

Stan portu TypeScript: `git/write-tools.ts`, `writes.ts`, `policy.ts` — polecenia `list`, `create`, `switch`.

Parametry MCP (`*` — wymagany):

| Parametr | Typ i wartości | Znaczenie | Domyślnie |
|---|---|---|---|
| `repo` | string | Katalog w repozytorium git (także podkatalog). | katalog roboczy serwera |
| `action` | string: `list`, `create`, `switch` | Operacja: list, create albo switch. | list |
| `name` | string | Nazwa gałęzi (create, switch). | brak |
| `start_point` | string | Rewizja początkowa nowej gałęzi. | HEAD |
| `switch` | boolean | Przy create: przełącza na nową gałąź. | false |

Parametry wspólne MCP w schemacie: `verbosity`, `format`.

Zachowania MCP (z opisu narzędzia; pozycje sprzeczne z wykazem „Usunąć albo zmienić” nie obowiązują natywnie):

- action=list (domyślnie) zwraca gałęzie lokalne z gałęzią bieżącą, rewizją, śledzeniem zdalnym i tematem ostatniej rewizji.
- action=create tworzy gałąź name z rewizji start_point (domyślnie HEAD); switch=true przełącza na nią od razu.
- action=switch przełącza na istniejącą gałąź lokalną; zmiany robocze kolidujące z celem blokuje git.
- Nazwa gałęzi jest sprawdzana regułami git; usuwanie, push i wymuszenia nie są dostępne.
- Ograniczenia użycia z opisu MCP: NIE należy używać do rewizji zmian; służy do tego GitCommit. NIE należy używać do stanu plików; służy do tego GitStatus.

Ulepszenia (lista kontrolna autora):

- [ ] [bezpieczeństwo] `switch` przy niezapisanych zmianach: alarm z wykazem plików i propozycją `GitCheckpoint`; kontynuacja wymaga `intended`
- [ ] [funkcja] polecenia `delete` (dwa kroki, tylko gałęzie scalone albo z jawnym potwierdzeniem; gałęzie chronione odrzucane), `rename`, `worktree_add`, `worktree_list`
- [ ] [bezpieczeństwo] `worktree_remove` w dwóch krokach: drzewo z niezatwierdzonymi zmianami wymaga `intended` ze ścieżką drzewa (alarm), a zmiany trafiają przed usunięciem do punktu kontrolnego, pliki ignorowane i z poświadczeniami do kosza sesji (operacja `op-N`, cofnięcie `Undo`); drzewo główne, zablokowane i zawierające katalog roboczy narzędzi są odrzucane; gałąź zostaje
- [ ] [znaki] `list`: gałąź bieżąca, śledzenie, wiek ostatniej rewizji; gałęzie scalone zwinięte do licznika
- [ ] [sterowanie] wykaz gałęzi chronionych `DANACO_TOOLS_GIT_PROTECTED_BRANCHES`

### `GitCommit` → `GitCommit`

Tworzy rewizję z jawnej listy plików albo ze wszystkich zmian, z komunikatem zgodnym z Conventional Commits i stopką autorstwa Danaco Agent.

Stan portu TypeScript: `git/write-tools.ts`, `writes.ts`, `policy.ts` — komplet (Conventional Commits, stopka autorstwa, gałęzie chronione, pominięcie plików z poświadczeniami).

Parametry MCP (`*` — wymagany):

| Parametr | Typ i wartości | Znaczenie | Domyślnie |
|---|---|---|---|
| `repo` | string | Katalog w repozytorium git (także podkatalog). | katalog roboczy serwera |
| `message` * | string | Komunikat rewizji (Conventional Commits). | brak (wymagane) |
| `files` | array | Jawna lista plików rewizji; wyklucza all. | brak |
| `all` | boolean | Rewizja wszystkich zmian (także nieśledzonych); wyklucza files. | false |

Parametry wspólne MCP w schemacie: `verbosity`, `format`.

Zachowania MCP (z opisu narzędzia; pozycje sprzeczne z wykazem „Usunąć albo zmienić” nie obowiązują natywnie):

- Wymagane jest dokładnie jedno z pól: files (lista plików; rewizja obejmuje tylko je) albo all=true (wszystkie zmiany, także nieśledzone).
- message musi mieć nagłówek typ(zakres): opis (typy: feat, fix, docs, style, refactor, perf, test, build, ci, chore, revert); stopka „Co-Authored-By: Danaco Agent …” jest dopisywana, gdy jej brak.
- Polityka repozytoriów odmawia rewizji na gałęziach chronionych (main, master, release/*), plików z poświadczeniami (.env, *.pem, klucze prywatne) i ścieżek chronionych.
- Katalogi z files są rozwijane, a każdy plik rewizji przechodzi tę samą kontrolę; błąd przywraca indeks. Rewizja jest odrzucana przy odłączonym HEAD, w trakcie rebase, cherry-pick i revert oraz przy niescalonych konfliktach.
- Haki repozytorium są wykonywane (bez --no-verify); przekroczenie limitu czasu kończy cały proces z hakami. Push, force i przepisywanie historii nie są dostępne.
- Zmiany rewizji trafiają do podglądu operatora jako diff (diff_ref).
- Ograniczenia użycia z opisu MCP: NIE należy używać do wysyłania zmian do repozytorium zdalnego; push wykonuje wyłącznie operator. NIE należy używać do tworzenia gałęzi; służy do tego GitBranch.

Ulepszenia (lista kontrolna autora):

- [ ] [bezpieczeństwo] `all=true` w dwóch krokach: `plan` z wykazem plików (w tym nieśledzonych) i ostrzeżeniami `GitReview`, `apply` z `plan_id`
- [ ] [bezpieczeństwo] przed rewizją samokontrola `GitReview` (sekrety, zakres zapisu, format komunikatu); werdykt blokady zatrzymuje rewizję z plikiem i wierszem
- [ ] [funkcja] `signoff` domyślnie włączone (`git commit -s`); stopka `Co-Authored-By` dopisywana, gdy jej brak
- [ ] [funkcja] `amend=true` wyłącznie dla rewizji niewypchniętej i utworzonej w tej sesji
- [ ] [funkcja] `staged=true`: rewizja dokładnie z indeksu przygotowanego przez `GitStage` (bez `git add` i bez `--only`), samokontrola różnicy indeksu względem HEAD; przy scaleniu w toku (MERGE_HEAD, bez niescalonych wpisów) dwa kroki z planem wiązanym z HEAD, MERGE_HEAD i drzewem indeksu
- [ ] [znaki] potwierdzenie `skrót typ(zakres): temat | 3 pliki +40 -12`

## 13. Nowe narzędzia a narzędzia MCP

Dwadzieścia nowych narzędzi nie ma odpowiednika MCP; ich wykaz z programami zawiera `/danaco-nexus/danaco-projects/danaco-code-mcp/native/docs/naming.md`. Tabela wskazuje, które zachowania MCP przejmują albo uzupełniają, aby autorzy programów zgodnych z MCP nie dublowali funkcji.

| Nowe narzędzie | Program | Związek z narzędziami MCP |
|---|---|---|
| `Undo` (poza wykazem 20) | `safety` | przejmuje parametr `undo` narzędzia `Edit`; obejmuje także `Write`, `NotebookEdit`, `Delete`, zamianę masową i `CodeRename` |
| `Delete` | `files` | zastępuje `rm` w `Bash` (MCP nie ma narzędzia usuwania); kosz sesji zamiast kosza serwera |
| `CodeRename` | `lsp` | używa operacji `rename` serwera języka z `Lsp`; zapis przez warstwę `Edit` wieloplikowego |
| `CodeProfile` | `lsp` | korzysta z indeksu `SearchCode` i z `SearchFile`; wynik w pamięci podręcznej sesji |
| `CodeAnalyze` | `verify` | zastępuje ręczne uruchamianie linterów w `Bash`; diagnostyka typów z `Lsp` |
| `TestRun`, `TestGate` | `verify` | zastępują uruchamianie testów w `Bash` z ręcznym czytaniem wyjścia |
| `EvidenceRecord`, `EvidenceVerify` | `verify` | uzupełniają `done_when` z `TaskCreate` i sekcję „wykonane” w `Report` |
| `GitCheckpoint`, `GitStage`, `GitReview` | `git` | uzupełniają `GitCommit` (indeks selektywny, punkt kontrolny z przywróceniem (rollback), samokontrola przed rewizją) |
| `AgentWait` | `agents` | zastępuje `wait_s` w `AgentResult` i `AgentList` rejestracją warunku z jednym zdarzeniem |
| `AgentWorkflow` | `agents` | uzupełnia `AgentStart` o drzewo wielu agentów pod limitem równoległości i budżetu |
| `AgentHandback` | `agents` | zastępuje skracany tekst `AgentResult` wynikiem w schemacie |
| `AgentReview`, `AgentMerge` | `agents` | uzupełniają `AgentStart` z `worktree` o weryfikację i przeniesienie zmian |
| `TaskDispatch` | `tasks` | łączy `TaskList` (`ready`) z `AgentStart` (`write_scope`, `budget_usd`) |
| `SessionCost` | `session` | rozszerza koszt z `AgentList` na całą sesję; dane z `metrics.jsonl` rdzenia |
| `SessionAudit` | `session` | rozszerza polecenie `stats` i `activity` narzędzia `Report` o kontrolę łańcucha skrótów `audit.jsonl` |
| `SessionPolicy` | `session` | nowa funkcja; przewiduje decyzję `context.permission` i strażnicy bez wykonania |

## 14. Zależności między programami

Programy nie importują się wzajemnie. Zależności wymienione w ulepszeniach realizuje `context.service<Typ>(nazwa)`; typ interfejsu deklaruje program korzystający, implementację podłącza integrator w `native/index.ts`, test używa zaślepki. Zestawienie potrzeb wynikających z tego dokumentu (nazwy usług są propozycją; wiążące są nazwy z `README.md` programu udostępniającego):

| Usługa | Program udostępniający | Zakres interfejsu | Programy korzystające |
|---|---|---|---|
| `lsp` | `lsp` (`native/lsp/api.ts`) | odwołania do symbolu, zmiana nazwy, diagnostyka pliku | `files` (weryfikacja po zapisie, `enclosing`, `symbol`), `verify`, `git` |
| `git` | `git` | stan repozytorium, zestawienie zmian, punkt kontrolny | `agents` (`AgentStop`, `AgentMerge`, `AgentResult`), `session`, `verify`, `terminal` (`changed_files`) |
| `tasks` | `tasks` | odczyt zadania, zmiana statusu i przypisania | `agents`, `verify` (`EvidenceVerify`), `session` |
| `agents` | `agents` | start agenta, stan, koszt | `tasks` (`TaskDispatch`), `session` |
| `verify` | `verify` | dowody zadania i ich aktualność, ostatni wynik testów | `tasks`, `session` |
| `terminal` | `terminal` | strażnica wiersza poleceń (polecenia czekające, masowa edycja, polecenia interaktywne) | `cron`, `vm`, `programs` |
| `programs` | `programs` | stan odczytu kart programów w sesji | `terminal` |

Brak podłączonej usługi nie może zatrzymać narzędzia zgodnego z MCP: funkcja zależna od usługi jest pomijana z jednowierszową notą w wyniku, a zachowanie podstawowe działa.
