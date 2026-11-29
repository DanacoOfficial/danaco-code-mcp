<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
# Danaco Terminal (`native/terminal`)

Program wykonuje polecenia bash i PowerShell jako zadania w tle. Katalog zawiera narzędzia `Bash` i `PowerShell`; narzędzia `Work` i `Monitor` leżą w `native/terminal/work`. Wynik każdego wywołania jest doręczany samoczynnie zdarzeniem `result`; narzędzia nie mają trybu pierwszoplanowego ani parametru oczekiwania.

## Narzędzia

| Narzędzie | Zadanie | Polecenia |
|---|---|---|
| `Bash` | polecenie bash w sesji terminala (katalog, zmienne, funkcje, aliasy, opcje między wywołaniami) | brak (jedna operacja) |
| `PowerShell` | polecenie `pwsh` w trwałym procesie sesji terminala (katalog, zmienne, funkcje, środowisko i obiekty żywe między wywołaniami) | brak (jedna operacja) |

## Parametry

| Parametr | Typ | Znaczenie | Domyślnie |
|---|---|---|---|
| `command` | string | polecenie do wykonania (do 100000 znaków i 120000 bajtów) | wymagany |
| `session_name` | string | nazwa sesji terminala; inna nazwa to niezależny stan | `main` |
| `restart` | boolean | czyści stan sesji przed poleceniem | `false` |
| `cwd` | string | katalog jednorazowy; stan sesji bez zmian | katalog sesji |
| `env` | object | zmienne jednorazowe z listy Operatora; stan sesji bez zmian | brak |
| `stdin` | string | treść standardowego wejścia (do 1000000 znaków) | wejście zamknięte |
| `timeout_s`, `timeout` | integer | limit czasu w sekundach albo milisekundach; stan `TIMEOUT` | limit Operatora, a bez niego `DEFAULT_TIMEOUT_S` (3600) |
| `max_mem_mb`, `max_cpu_s`, `nice` | integer | limity zasobów polecenia w granicach limitów Operatora | limity Operatora |
| `max_output_chars`, `max_chars` | integer | limit znaków wyniku w kontekście | 1000 |
| `output` | string | `auto`, `head_tail`, `head`, `tail`, `stderr`, `errors`, `summary`, `none` | `auto` |
| `tail` | boolean | równoważnik `output=tail` | `false` |
| `output_filter`, `filter_context` | string, integer | tylko wiersze pasujące do wyrażenia, z otoczeniem | brak, 0 |
| `dedupe_lines` | boolean | zwija kolejne identyczne wiersze do `wiersz (×N)` | `true` |
| `quiet_on_success` | boolean | przy powodzeniu sam wiersz stanu | `true` dla poleceń budowania i instalacji |
| `merge_stderr` | boolean | stderr razem ze stdout w kolejności zdarzeń | `false` |
| `summary_regex` | string albo lista | ostatnie trafienia wyrażeń w wierszu stanu | brak |
| `progress_regex` | string | grupa 1 daje procent postępu w zdarzeniach stanu | ustawienie Operatora |
| `intended` | lista | cele potwierdzone po alarmie strażnicy | brak |
| `changed_files` | boolean | wykaz plików repozytorium git zmienionych przez polecenie | ustawienie Operatora |
| `label`, `description` | string | etykieta zadania w notatce postępu i dzienniku | brak |
| `notify` | string | zdarzenie końcowe: `exit` (zawsze), `error` (tylko wynik inny niż powodzenie), `none` (bez zdarzenia końcowego); odrzucenie, alarm strażnicy oraz zdarzenia timera długiego zadania przychodzą zawsze | ustawienie Operatora `NOTIFY` (`exit`) |
| `timer_interval_s` | integer | okres zdarzeń stanu tego polecenia po progu długiego zadania, w granicach od `TIMER_INTERVAL_MIN_S` do `TIMER_INTERVAL_MAX_S` | okres Operatora (60) |
| `verbosity` | string | `quiet`, `normal`, `verbose` | `normal` |
| `format`, `fields` | string, lista | wynik jako dane strukturalne (`json` albo pola `klucz=wartość`) | `text`, wszystkie |
| `on_error` | string | tylko `PowerShell`: `continue` albo `stop` | `continue` |

## Wynik

```
EXIT 2 0.4s 121L wiersze_błędów=1 | 12 pass, 1 fail
krok 59
krok 60
src/a.c:3: error: brak średnika
krok 61
krok 62
[pominięto 1085 zn.; pełny wynik: /…/native/work/work-7.1.stdout]
```

- Wiersz stanu: `OK`, `ERRORS n` (błędy niekończące PowerShell), `EXIT n`, `SIG nazwa`, `TIMEOUT` albo `STOP`; czas; liczba wierszy (`121L`); `stderr=nL`; `trafienia=n` filtra; `wiersze_błędów=n`; procent postępu; `cwd=…` po zmianie katalogu sesji; uwagi o stanie sesji, limitach Operatora i migawce; po znaku `|` trafienia `summary_regex`.
- Treść w trybie `auto`: przy powodzeniu koniec wyjścia, przy błędzie wiersze pasujące do wzorca błędu z otoczeniem (wyjście do 20 wierszy mieszczące się w limicie jest pokazywane w całości).
- Treść jest cięta na granicach wierszy do limitu znaków; wiersz `[pominięto N zn.; pełny wynik: …]` wskazuje pliki pełnego wyjścia w `$DANACO_SESSION/native/work/`.
- Kod wyjścia i sygnał polecenia trafiają do rekordu zadania rdzenia (`WorkRecord.exitCode`, `signal`), do zdarzenia `result` i do wiersza stanu polecenia `Work status`.
- `notify=error` i `notify=none` używają wyciszenia doręczenia rdzenia (`context.delivery`): plik wyniku `results/work-N.txt` i rekord zadania powstają zawsze, a wynik oddaje `Work result`.
- `ToolResult.data`: `state`, `exit_code`, `signal`, `timed_out`, `duration_ms`, `lines`, `stderr_lines`, `error_lines`, `errors`, `matches`, `progress`, `summary`, `session_name`, `cwd`, `state_saved`, `overtook`, `operation`, `changed_files`, `stdout_path`, `stderr_path`, `output`, `omitted`.

## Sesja terminala

Stan sesji jest migawką w `$DANACO_SESSION/native/terminal/sessions/<dialekt>-<nazwa>/`:

| Plik | Treść |
|---|---|
| `state` (bash), `state.clixml` (PowerShell) | zmienne, funkcje, aliasy, opcje, lista zmiennych usuniętych ze środowiska |
| `state.new` | migawka zapisana przez polecenie bash przed zatwierdzeniem (zamiana nazwy na `state` po zakończeniu) |
| `cwd` | katalog roboczy sesji |
| `turn` | identyfikator zadania uprawnionego do zapisu stanu |

- Każde polecenie odtwarza migawkę, wykonuje się i zapisuje stan; kod prowadzący bash nie tworzy przy tym podprocesów. Polecenie z `cwd` albo `env`, zatrzymane, przerwane limitem czasu albo kończące powłokę (`exit`, błąd przy `set -e`) nie zmienia stanu.
- Polecenia jednej sesji wykonują się po kolei. Polecenie czeka na poprzednie najwyżej `SESSION_PATIENCE_MS`; po tym czasie rusza od ostatniej migawki, a polecenie wyprzedzone nie zapisuje stanu (uwaga w obu wynikach).
- Sesja PowerShell bez własnego katalogu zaczyna w katalogu sesji bash o tej samej nazwie.
- Proces uruchomiony w poleceniu bash przez `&` należy do zadania; zadanie kończy się, gdy proces zamknie wyjście albo przekieruje je do pliku (własność `context.spawn` rdzenia).
- Ostatni wiersz pliku stderr zadania prowadzonego przez osobny proces zawiera dane sesji poprzedzone znakiem U+001E; narzędzie usuwa go z wyniku, a `Work output`, `Work status` i `Monitor` pomijają go przy odczycie pliku.
- Katalog sesji pochodzący z jej stanu przechodzi strażnicę ścieżek przed każdym poleceniem; sesja, której katalogiem stał się katalog chroniony, przyjmuje polecenia dopiero z `restart=true`.
- `sessionsService(executor.session)` z `index.ts` zwraca obiekt interfejsu `terminal` (`sessions()` z polami `name`, `pid`, `cwd`, `busy`, `work_id`), który integrator podaje w `services` wykonawcy dla polecenia `sessions` narzędzia `Work`.
- `listSessions(context.session)` z `index.ts` zwraca wykaz sesji (`dialect`, `name`, `cwd`, `turn`, `savedAt`, `busy`, `pid` trwałego procesu albo `null`) dla polecenia `sessions` narzędzia `Work`.

### Trwały proces sesji PowerShell

Polecenia sesji PowerShell wykonuje jeden proces usługowy rdzenia (`context.processes`, nazwa `terminal-pwsh-<sesja>-<work-N>`): `pwsh -NoLogo -NoProfile -NonInteractive -Command <kod prowadzący>`. Start procesu (około 150 ms) następuje raz na sesję; kolejne polecenie kosztuje kilka milisekund.

| Element | Działanie |
|---|---|
| wejście poleceń | żądanie JSON w jednym wierszu (polecenie w base64) zapisywane metodą `write` uchwytu procesu; proces czyta je z deskryptora 3, a standardowe wejście poleceń jest zamknięte (`/dev/null`), więc program czytający wejście nie przejmuje kolejnych żądań |
| koniec polecenia | wiersz znacznika (`U+001E`, słowo `danaco`, jednorazowy znacznik żądania, kod wyjścia, liczba błędów, katalog) na obu strumieniach; odbiorca `line` uchwytu kończy zadanie po obu znacznikach |
| wyjście | wiersze bez znaczników trafiają do `$DANACO_SESSION/native/work/work-N.0.stdout` i `.stderr` (czytane przez `Work output` i `Monitor`); procesy `context.spawn` tego samego zadania mają numery od 1 |
| stan sesji | zmienne, funkcje, środowisko, katalog i obiekty żywe pozostają w procesie; po znaczniku końca proces zapisuje migawkę `state.clixml` (zapis do pliku tymczasowego i zamiana nazwy), więc stan przeżywa koniec procesu i wznowienie sesji Code CLI |
| polecenie jednorazowe (`cwd`, `env`) | osobna przestrzeń wykonania w tym samym procesie: dostaje kopię zmiennych i funkcji sesji, własny katalog i zmienne z `env`; po poleceniu przestrzeń jest usuwana, a środowisko procesu wraca do stanu sprzed polecenia. Zmienne, funkcje, katalog i środowisko sesji pozostają bez zmian |
| `restart` | kończy proces, czyści migawkę i uruchamia nowy proces |
| `exit`, limit czasu, zatrzymanie zadania | proces sesji się kończy (kod wyjścia z procesu, `TIMEOUT` albo `STOP`); następne polecenie dostaje nowy proces ze stanem z ostatniej migawki |
| bezczynność | po `POWERSHELL_IDLE_S` bez polecenia proces jest kończony; stan zostaje w migawce |
| zamknięcie sesji | `executor.shutdown()` rdzenia kończy procesy usługowe |

Osobny proces z migawki stanu (dotychczasowa droga) obsługuje polecenie ze `stdin`, z `max_mem_mb`, `max_cpu_s` albo `nice`, polecenie jednorazowe zawierające słowo `exit` (kod wyjścia procesu), polecenie wyprzedzające długie polecenie tej samej sesji oraz każde polecenie przy `POWERSHELL_PERSISTENT=0`, przy wyczerpanym limicie procesów usługowych rdzenia (`SERVICE_MAX`) i przy błędzie startu procesu. Gdy osobny proces zapisze stan sesji, proces trwały jest kończony, a następny odtwarza stan z migawki. Zmienna środowiska usunięta w sesji pozostaje usunięta po odtworzeniu migawki (lista `Removed`). Brak programu `pwsh` daje `ERR unavailable` ze wskazaniem `VmWindowsExec`.

Granice izolacji polecenia jednorazowego: zmienne sesji trafiają do osobnej przestrzeni wykonania przez odwołanie, więc zmiana wnętrza obiektu (dodanie elementu do listy, wywołanie metody zmieniającej stan) jest widoczna w sesji; przypisanie nowej wartości zmiennej, definicja funkcji, zmiana katalogu i środowiska nie są. Załadowane biblioteki .NET i stan statyczny typów są wspólne dla całego procesu. Dwa procesy Code CLI tej samej sesji prowadzą osobne procesy `pwsh`; migawkę zapisuje ten, którego polecenie ostatnie przejęło sesję (plik `turn`).

Sesja bash pozostaje na migawce stanu: polecenie `echo` trwa około 2 ms wobec 5,4 ms w MCP, a trwały proces bash kończyłby się przy `exit`, `exec` i błędzie pod `set -e`.

## Strażnica

| Grupa | Przykłady | Odpowiedź |
|---|---|---|
| polecenia czekające | `sleep`, `wait`, `watch`, `tail -f`, `read -t`, `Start-Sleep`, `Wait-Process`, pętle `until` i pętle odpytujące, `journalctl -f`, `docker logs -f`, `time.sleep` w kodzie wbudowanym | `ERR waiting_command` |
| polecenia interaktywne | edytory, `less`, `top` bez `-b`, `ssh` bez polecenia, `git rebase -i`, interpretery bez skryptu i bez `stdin`, `psql` bez `-c`, `docker exec -it`, `Read-Host`, `Get-Credential` | `ERR interactive_command` z wariantem nieinteraktywnym |
| ścieżka chroniona | `cat .env`, `cp ~/.ssh/id_rsa x`, `tar --directory=.ssh`, `ls /etc/danaco/secrets/*`, `open('/etc/shadow')` w kodzie wbudowanym, `$env:HOME/.ssh/id_rsa` | `ERR protected_path` |
| masowa edycja i usuwanie | `sed -i`, `perl -pi`, `find -delete`, `find -exec rm`, `xargs rm`, `rm`, `rsync --delete`, `Remove-Item`, potok `-replace` z `Set-Content`; w PowerShell także te same programy zewnętrzne (`sed -i`, `perl -pi`, `find -delete`, `unlink`, `shred`, `git rm`, `rsync --delete`) | `ERR destructive_command` ze wskazaniem `Edit` albo `Delete` |
| nadpisanie i porzucenie zmian | `>` na istniejący plik, `tee`, `truncate`, `dd of=`, `cp` na istniejący plik, `Set-Content`, `Tee-Object`, `Move-Item -Force`, `git reset --hard`, `git checkout --` | alarm `!!! ALARM`, polecenie nieuruchomione; kontynuacja z `intended` wymieniającym cele albo identyfikator wzorca |

- Cele w katalogach roboczych (`$TMPDIR`, `/tmp`, `/var/tmp` albo `SCRATCH_PATHS`) nie podlegają strażnicy plików; zwolnienie nie obejmuje katalogu sesji (`$DANACO_SESSION`), katalogu bieżącego ani ich katalogów nadrzędnych, także gdy leżą w katalogu roboczym. Zapis i usuwanie we wnętrzu repozytorium git (`.git`) odrzuca strażnica ścieżek, a parametr `cwd` przechodzi kontrolę ścieżek chronionych. Nazwa programu jest rozpoznawana także z katalogiem (`/bin/rm`), w cudzysłowie i z ukośnikiem wstecznym. Przekierowanie tworzące nowy plik i dopisanie (`>>`) są dozwolone.
- Cel, którego nie da się rozstrzygnąć (zmienna spoza środowiska, wzorzec nazw), jest traktowany jak plik istniejący.
- Pętla PowerShell o treści pustej jest odrzucana jako pętla zajęta; pętla skończona, której treścią jest napis (`foreach ($i in 1..3) { "wiersz $i" }`), wykonuje się. Pętle bez końca i odpytujące są odrzucane niezależnie od treści.
- Błąd PowerShell, którego położenie wskazuje kod prowadzący polecenie (błąd składni, `Write-Error` na poziomie polecenia), trafia do wyjścia jako nazwa i komunikat (`Syntax error: …`, `Write-Error: …`), bez wiersza kodu prowadzącego i nazw jego zmiennych.
- Polecenie potwierdzone przez `intended` jest obserwowane (`changes.observe` z `native/safety`): stan plików sprzed polecenia trafia do migawki, a wiersz stanu podaje `migawka op-N`, którą cofa `Undo`.
- Każdy rozstrzygnięty cel przechodzi przez strażnicę ścieżek rdzenia (`ERR protected_path`).
- Każda ścieżka wymieniona w poleceniu przechodzi strażnicę ścieżek chronionych przed uruchomieniem: słowa członów polecenia (także cel przekierowania, wartość opcji `--opcja=ścieżka` i przypisania `NAZWA=ścieżka`) oraz każdy fragment z ukośnikiem w całej treści (kod wbudowany, podstawienie polecenia). Zmienna o nieznanej wartości jest traktowana jak jeden człon ścieżki, wzorzec nazw ucina ścieżkę do katalogu, adresy URL są pomijane. Kontrola działa na tekście polecenia: ścieżki złożonej w trakcie wykonania (sklejenie napisów, wynik innego polecenia, zmiana katalogu wewnątrz polecenia) nie wykrywa.
- `reviewCommand(polecenie, dialekt, zakres?)` z `index.ts` oddaje innym programom powód odrzucenia polecenia czekającego albo interaktywnego; z zakresem `{ cwd, env, paths: context.guard }` także polecenia wymieniającego ścieżkę chronioną.
- Analizator poleceń warstwy `native/safety` jest wpięty w dwóch miejscach pliku `guard.ts`: `inspectEffects` (skutki dla plików; przekazuje `env` i informację o `stdin`) oraz lista `WAITING_CHECKS` (kontrole poleceń czekających, do której dołącza się kontrolę składniową jednym wpisem). Skutek nieznany tej wersji programu jest wstrzymywany alarmem z potwierdzeniem w `intended`.

- Ścieżka względna jest oceniana względem katalogu wywołania i każdego katalogu, do którego polecenie przechodzi (`cd`, `pushd`, `Set-Location`): `cd sub && echo x > ../plik` daje alarm dla istniejącego pliku, a `cd "$DANACO_SESSION" && cd native && cd prompt-query` kończy się `ERR protected_path`.
- Wzorzec nazw jest oceniany bez rozwijania na dysku: wzorzec, który może wskazać korzeń chroniony albo nazwę chronioną (`prompt-q*/queue.json`, `.e*`), kończy się `ERR protected_path`.
- Katalog sesji i jego podkatalog zawierający obszar chroniony (stan Operatora, wyniki wywołań z rolą Operatora, magazyn warstwy safety) nie może być argumentem ani katalogiem bieżącym programu, który czyta treść plików albo przeszukuje katalog w głąb (`find`, `grep -r`, `tar`, `cp -r`, `ln -s`); dozwolone pozostają `cd`, `ls`, `stat`, `test`, `mkdir`. Dowiązanie utworzone w tym samym poleceniu jest rozwijane do celu.
- Polecenie, które wymienia katalog sesji i nazwę obszaru chronionego w jego wnętrzu, jest odrzucane także wtedy, gdy ścieżka powstaje z części w kodzie wbudowanym (`os.path.join(…, 'prompt'+'-query')`).
- Pliki nadpisywane albo usuwane inną drogą niż przekierowanie (`cp`, `mv`, `install`, `ln -sf`, `sort -o`, `patch`, `git apply plik`, `rsync` na plik, `Copy-Item`) wyznacza `planOverwrites` warstwy safety. Nadpisanie istniejącego pliku (`cp źródło cel`, gdy `cel` istnieje) wstrzymuje polecenie alarmem `!!! ALARM` tak samo jak przekierowanie `>`: kontynuacja wymaga `intended` z celem (`["cel"]`), a po potwierdzeniu stan sprzed polecenia trafia do migawki (`migawka op-N`, cofnięcie przez `Undo`). Kopiowanie pod nową nazwę wykonuje się od razu, a plik znikający bez nadpisania (źródło `mv`) trafia do migawki bez alarmu. Ponad próg `OVERWRITE_THRESHOLD` polecenie wymaga `intended: ["overwrite-many"]`, a cel nieustalony statycznie `intended: ["overwrite-undetermined"]`.
- Porzucenie zmian gita obejmuje `git checkout <rewizja> <ścieżka>`, `git checkout <plik>`, `git checkout-index -f|-a`, `git read-tree -u|--reset`, `git apply -R` i `git apply` z łatą ze strumienia. Po potwierdzeniu `intended: ["git-discard"]` migawka obejmuje zmienione i nieśledzone pliki drzewa roboczego (`git status --porcelain`), więc `Undo` przywraca niezatwierdzoną pracę.

### Przestrzeń robocza sesji

Interfejs `workspace` (`context.service`, dostarcza rejestr zbiorczy z narzędzia `SessionWorkspace`) jest opcjonalny; bez niego terminal działa bez zmian.

| Element | Działanie |
|---|---|
| środowisko polecenia | zmienne `DANACO_WORKSPACE_<ALIAS>` (korzeń każdego aliasu) i `DANACO_WORKSPACE_PRIMARY` (korzeń główny) z `workspace.environment()` |
| parametr `cwd` | adres `alias:ścieżka` rozwiązuje `workspace.resolve`; adres wychodzący poza korzeń daje `ERR workspace_outside` |
| strażnica nadpisań | każdy cel wyznaczony przez `planOverwrites` przechodzi `workspace.check("write", cel)`: korzeń tylko do odczytu daje `ERR workspace_read_only`, ścieżka poza zakresem zapisu `ERR workspace_scope`, poza korzeniami `ERR workspace_outside` |
| korzeń tylko do odczytu | polecenie, które dotyczy korzenia w trybie `read` (katalog bieżący albo katalog z `cd` w korzeniu, ścieżka korzenia w tekście polecenia albo wejścia standardowego, zmienna `DANACO_WORKSPACE_<ALIAS>`, słowo polecenia rozwiązane do ścieżki w korzeniu), może składać się wyłącznie z poleceń odczytu (`ls`, `cat`, `grep`, `find` bez `-delete` i `-exec`, `git` z podpoleceniem odczytu, `xargs` z poleceniem odczytu) oraz poleceń zapisu o celach sprawdzanych przez strażnicę nadpisań (`cp`, `sed`, `tee`, `dd`, `install`, `truncate`, `rm`); każdy inny program (`touch`, `mkdir`, `ln`, `chmod`, `mv`, `git commit`, interpreter) daje `ERR workspace_read_only` przed uruchomieniem (`readonly.ts`). Kontrola jest statyczna: zapisu do korzenia przez ścieżkę obliczaną w trakcie działania programu, który korzenia nie wymienia, nie wykrywa |
| pliki istniejące nadpisywane poleceniem | `context.guard.check("write", plik)`: strażnica rdzenia stosuje te same reguły przestrzeni roboczej |

Strażnica ocenia cele wyznaczalne statycznie; proces polecenia nie jest zamknięty w korzeniach przestrzeni roboczej.

## Ustawienia Operatora (`DANACO_TOOLS_TERMINAL_<NAZWA>`)

| Zmienna | Znaczenie | Domyślnie |
|---|---|---|
| `MAX_MEM_MB`, `MAX_CPU_S` | limity zasobów każdego polecenia; parametr agenta może je tylko zmniejszyć | 0 (brak) |
| `NICE` | najmniejsze obniżenie priorytetu | 0 |
| `TIMEOUT_S` | limit czasu każdego polecenia; parametr agenta może go tylko skrócić | 0 (brak) |
| `ENV_ALLOWED` | nazwy dozwolone w parametrze `env`; wartości trafiają do procesu polecenia, a strażnica wyznacza katalogi robocze i katalog sesji wyłącznie ze środowiska sesji | `DANACO_SESSION,TMPDIR` |
| `PROGRESS_REGEX` | domyślne wyrażenie postępu | puste |
| `QUIET_COMMANDS` | początki poleceń z cichym powodzeniem | `make`, `npm install`, `npm ci`, `bun install`, `cargo build`, `pip install` i podobne |
| `ERROR_CONTEXT` | liczba wierszy otoczenia wiersza błędu | 2 |
| `DESTRUCTIVE` | `reject` (odrzucenie masowej edycji i usuwania) albo `alarm` (alarm z potwierdzeniem i migawką) | `reject` |
| `SCRATCH_PATHS` | katalogi zwolnione ze strażnicy plików, rozdzielone dwukropkiem | `$TMPDIR:/tmp:/var/tmp` |
| `SESSION_PATIENCE_MS` | najdłuższe oczekiwanie polecenia na poprzednie w tej samej sesji | 3000 |
| `CHANGED_FILES` | domyślna wartość `changed_files` | wyłączone |
| `BASH_PROGRAM`, `POWERSHELL_PROGRAM` | programy interpretera | `bash`, `pwsh` |
| `POWERSHELL_PERSISTENT` | trwały proces `pwsh` na sesję; `0` oznacza osobny proces na polecenie ze stanem z migawki | włączone |
| `POWERSHELL_IDLE_S` | sekundy bez polecenia, po których trwały proces `pwsh` jest kończony; `0` wyłącza | 900 |
| `NOTIFY` | domyślna wartość parametru `notify`: `exit`, `error` albo `none` | `exit` |
| `TIMER_INTERVAL_MIN_S` | najmniejszy okres zdarzeń stanu ustawiany parametrem `timer_interval_s` | 10 |
| `TIMER_INTERVAL_MAX_S` | największy okres zdarzeń stanu ustawiany parametrem `timer_interval_s`; wartość większą narzędzie obniża i odnotowuje w wierszu stanu | 600 |
| `DEFAULT_TIMEOUT_S` | limit czasu polecenia bez parametru `timeout_s`; `0` wyłącza limit domyślny | 3600 |
| `ISOLATION` | izolacja procesu polecenia od katalogów stanu Operatora: `auto` (włączona, gdy samosprawdzenie rdzenia ją potwierdziło), `on` (wymagana; bez niej polecenie kończy się `ERR isolation_unavailable`), `off` (wyłączona) | `auto` |

### Izolacja od stanu Operatora

Polecenia `Bash` i `PowerShell` (także trwały proces sesji `pwsh`) działają w osobnej przestrzeni nazw montowań rdzenia (`SpawnRequest.isolate`, `native/core/isolation.ts`): katalogi stanu Operatora w `$DANACO_SESSION/native` — `prompt-query`, `sub-assist`, `seal`, `operator-results`, `safety`, `session/workspace`, `session/checkpoint`, `session/rewind` — są dla procesu polecenia pustym systemem plików w pamięci. Polecenie nie odczyta ich ani nie zmieni, także gdy ścieżka nie występuje w nim dosłownie (ścieżka zakodowana, złożona w skrypcie, przekazana przez zmienną). Reszta systemu plików, katalog stanu sesji terminala, PID, sygnały i kod wyjścia polecenia pozostają bez zmian.

| Stan | Zachowanie | Informacja |
|---|---|---|
| izolacja dostępna, `ISOLATION=auto` albo `on` | polecenie w izolacji | `verbosity=verbose`: wiersz `izolacja stanu Operatora: tak` |
| izolacja niedostępna, `ISOLATION=auto` | polecenie bez izolacji; integralność stanu Operatora zapewnia pieczęć rdzenia, poufności treści kolejki nic nie zapewnia | pulpit `Status`, sekcja `warnings`: „izolacja terminala niedostępna (przyczyna)…” |
| izolacja niedostępna, `ISOLATION=on` | `ERR isolation_unavailable` z przyczyną | jak wyżej |
| `ISOLATION=off` | polecenie bez izolacji | pulpit `Status`: „izolacja terminala wyłączona ustawieniem Operatora…” |

Samosprawdzenie wykonuje rdzeń raz na proces Code CLI, przy starcie (`createNative`). W izolacji nie działają programy z bitem setuid (`sudo`, `su`); polecenie, które ich wymaga, wykonuje się przy `ISOLATION=off`. Konta i grupy inne niż własne są w izolacji widoczne jako `nobody` i `nogroup`; prawa dostępu działają bez zmian.

Liczbę równoległych poleceń ustawia rdzeń: `DANACO_TOOLS_CORE_WORK_PARALLEL_BASH`, `DANACO_TOOLS_CORE_WORK_PARALLEL_POWERSHELL`. Liczbę trwałych procesów sesji ogranicza limit procesów usługowych rdzenia `DANACO_TOOLS_CORE_SERVICE_MAX` (16); Operator widzi je przez `executor.services()` i kończy przez `executor.stopService(nazwa)`.

## Ulepszenia względem MCP

| Obszar | MCP | Natywnie |
|---|---|---|
| odbiór wyniku długiego polecenia | odpytywanie stanu zadania | zdarzenie `result`, zero wywołań dodatkowych |
| wynik `seq 1 2000` | 4407 znaków w kontekście | do 1000 znaków: wiersz stanu, koniec wyjścia, wskazanie pliku |
| błąd polecenia | tryb `errors` wyłącznie na żądanie | przy kodzie wyjścia różnym od 0 domyślnie wiersze błędów z otoczeniem i licznik |
| polecenia budowania i instalacji | pełne wyjście | sam wiersz stanu przy powodzeniu |
| podsumowanie | brak | `summary_regex` w wierszu stanu |
| postęp | powiadomienie przy `progress_regex` | notatka zadania: procent albo ostatni wiersz wyjścia, bez udziału agenta |
| długie polecenie w sesji | po 3 s przechodzi w tło, a jego zmiany stanu nie wracają do sesji | następne polecenie rusza po progu Operatora; długie polecenie, którego nikt nie wyprzedził, zapisuje stan |
| limity zasobów | wyłączają zapis stanu sesji | nie wpływają na stan sesji; górne granice Operatora |
| PowerShell | nowy proces `pwsh` na polecenie (około 160 ms), bez stanu i bez sesji | trwały proces sesji: polecenie w kilka milisekund, zmienne, funkcje, środowisko, katalog i obiekty żywe między wywołaniami; polecenie jednorazowe w osobnej przestrzeni wykonania; licznik błędów niekończących; `on_error` |
| zdarzenie końcowe | `notify` filtruje powiadomienie zadania w tle | `notify` na wyciszeniu doręczenia rdzenia; domyślna wartość Operatora; odrzucenie i alarm przychodzą zawsze |
| kod wyjścia | w wierszu stanu zadania | w wierszu stanu, w rekordzie zadania rdzenia, w zdarzeniu `result` i w `Work status` |
| ścieżki chronione | bez kontroli w treści polecenia | `cwd`, katalog sesji i każda ścieżka wymieniona w poleceniu przechodzą strażnicę ścieżek |
| okres zdarzeń stanu | wspólny | `timer_interval_s` dla jednego polecenia w granicach Operatora |
| polecenia interaktywne | zakaz wyłącznie w opisie narzędzia | odrzucenie przed uruchomieniem z wariantem nieinteraktywnym |
| edycja i usuwanie w poleceniu | bez kontroli | odrzucenie, alarm z potwierdzeniem, migawka cofana przez `Undo` |
| pliki zmienione przez polecenie | brak | `changed_files` |
