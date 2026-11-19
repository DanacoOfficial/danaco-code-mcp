<!-- Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official -->
# Danaco Terminal (`native/terminal`)

Program wykonuje polecenia bash i PowerShell jako zadania w tle. Katalog zawiera narzędzia `Bash` i `PowerShell`; narzędzia `Work` i `Monitor` leżą w `native/terminal/work`. Wynik każdego wywołania jest doręczany samoczynnie zdarzeniem `result`; narzędzia nie mają trybu pierwszoplanowego ani parametru oczekiwania.

## Narzędzia

| Narzędzie | Zadanie | Polecenia |
|---|---|---|
| `Bash` | polecenie bash w sesji terminala (katalog, zmienne, funkcje, aliasy, opcje między wywołaniami) | brak (jedna operacja) |
| `PowerShell` | polecenie `pwsh` w sesji terminala (katalog, zmienne, funkcje, środowisko między wywołaniami) | brak (jedna operacja) |

## Parametry

| Parametr | Typ | Znaczenie | Domyślnie |
|---|---|---|---|
| `command` | string | polecenie do wykonania (do 100000 znaków i 120000 bajtów) | wymagany |
| `session_name` | string | nazwa sesji terminala; inna nazwa to niezależny stan | `main` |
| `restart` | boolean | czyści stan sesji przed poleceniem | `false` |
| `cwd` | string | katalog jednorazowy; stan sesji bez zmian | katalog sesji |
| `env` | object | zmienne jednorazowe z listy Operatora; stan sesji bez zmian | brak |
| `stdin` | string | treść standardowego wejścia (do 1000000 znaków) | wejście zamknięte |
| `timeout_s`, `timeout` | integer | limit czasu w sekundach albo milisekundach; stan `TIMEOUT` | limit Operatora albo brak |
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
- Sesja PowerShell bez własnego katalogu zaczyna w katalogu sesji bash o tej samej nazwie. Zmienne PowerShell są zapisywane przez `Export-Clixml`, więc obiekty żywe (uchwyty, połączenia) wracają jako dane.
- Proces uruchomiony przez `&` należy do zadania; zadanie kończy się, gdy proces zamknie wyjście albo przekieruje je do pliku.
- Ostatni wiersz pliku stderr zadania zawiera dane sesji poprzedzone znakiem U+001E; narzędzie usuwa go z wyniku.
- `sessionsService(executor.session)` z `index.ts` zwraca obiekt interfejsu `terminal` (`sessions()` z polami `name`, `pid`, `cwd`, `busy`, `work_id`), który integrator podaje w `services` wykonawcy dla polecenia `sessions` narzędzia `Work`.
- `listSessions(context.session)` z `index.ts` zwraca wykaz sesji (`dialect`, `name`, `cwd`, `turn`, `savedAt`) dla polecenia `sessions` narzędzia `Work`.

## Strażnica

| Grupa | Przykłady | Odpowiedź |
|---|---|---|
| polecenia czekające | `sleep`, `wait`, `watch`, `tail -f`, `read -t`, `Start-Sleep`, `Wait-Process`, pętle `until` i pętle odpytujące, `journalctl -f`, `docker logs -f`, `time.sleep` w kodzie wbudowanym | `ERR waiting_command` |
| polecenia interaktywne | edytory, `less`, `top` bez `-b`, `ssh` bez polecenia, `git rebase -i`, interpretery bez skryptu i bez `stdin`, `psql` bez `-c`, `docker exec -it`, `Read-Host`, `Get-Credential` | `ERR interactive_command` z wariantem nieinteraktywnym |
| masowa edycja i usuwanie | `sed -i`, `perl -pi`, `find -delete`, `find -exec rm`, `xargs rm`, `rm`, `rsync --delete`, `Remove-Item`, potok `-replace` z `Set-Content` | `ERR destructive_command` ze wskazaniem `Edit` albo `Delete` |
| nadpisanie i porzucenie zmian | `>` na istniejący plik, `tee`, `truncate`, `dd of=`, `Set-Content`, `Move-Item -Force`, `git reset --hard`, `git checkout --` | alarm `!!! ALARM`, polecenie nieuruchomione; kontynuacja z `intended` wymieniającym cele albo identyfikator wzorca |

- Cele w katalogach roboczych (`$TMPDIR`, `/tmp`, `/var/tmp` albo `SCRATCH_PATHS`) nie podlegają strażnicy plików; zwolnienie nie obejmuje katalogu sesji (`$DANACO_SESSION`), katalogu bieżącego ani ich katalogów nadrzędnych, także gdy leżą w katalogu roboczym. Zapis i usuwanie we wnętrzu repozytorium git (`.git`) odrzuca strażnica ścieżek, a parametr `cwd` przechodzi kontrolę ścieżek chronionych. Nazwa programu jest rozpoznawana także z katalogiem (`/bin/rm`), w cudzysłowie i z ukośnikiem wstecznym. Przekierowanie tworzące nowy plik i dopisanie (`>>`) są dozwolone.
- Cel, którego nie da się rozstrzygnąć (zmienna spoza środowiska, wzorzec nazw), jest traktowany jak plik istniejący.
- Polecenie potwierdzone przez `intended` jest obserwowane (`changes.observe` z `native/safety`): stan plików sprzed polecenia trafia do migawki, a wiersz stanu podaje `migawka op-N`, którą cofa `Undo`.
- Każdy rozstrzygnięty cel przechodzi przez strażnicę ścieżek rdzenia (`ERR protected_path`).

## Ustawienia Operatora (`DANACO_TOOLS_TERMINAL_<NAZWA>`)

| Zmienna | Znaczenie | Domyślnie |
|---|---|---|
| `MAX_MEM_MB`, `MAX_CPU_S` | limity zasobów każdego polecenia; parametr agenta może je tylko zmniejszyć | 0 (brak) |
| `NICE` | najmniejsze obniżenie priorytetu | 0 |
| `TIMEOUT_S` | limit czasu każdego polecenia; parametr agenta może go tylko skrócić | 0 (brak) |
| `ENV_ALLOWED` | nazwy dozwolone w parametrze `env` | `DANACO_SESSION,TMPDIR` |
| `PROGRESS_REGEX` | domyślne wyrażenie postępu | puste |
| `QUIET_COMMANDS` | początki poleceń z cichym powodzeniem | `make`, `npm install`, `npm ci`, `bun install`, `cargo build`, `pip install` i podobne |
| `ERROR_CONTEXT` | liczba wierszy otoczenia wiersza błędu | 2 |
| `DESTRUCTIVE` | `reject` (odrzucenie masowej edycji i usuwania) albo `alarm` (alarm z potwierdzeniem i migawką) | `reject` |
| `SCRATCH_PATHS` | katalogi zwolnione ze strażnicy plików, rozdzielone dwukropkiem | `$TMPDIR:/tmp:/var/tmp` |
| `SESSION_PATIENCE_MS` | najdłuższe oczekiwanie polecenia na poprzednie w tej samej sesji | 3000 |
| `CHANGED_FILES` | domyślna wartość `changed_files` | wyłączone |
| `BASH_PROGRAM`, `POWERSHELL_PROGRAM` | programy interpretera | `bash`, `pwsh` |

Liczbę równoległych poleceń ustawia rdzeń: `DANACO_TOOLS_CORE_WORK_PARALLEL_BASH`, `DANACO_TOOLS_CORE_WORK_PARALLEL_POWERSHELL`.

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
| PowerShell | proces bez stanu, bez sesji | sesja ze zmiennymi, funkcjami, środowiskiem i katalogiem; licznik błędów niekończących; `on_error` |
| polecenia interaktywne | zakaz wyłącznie w opisie narzędzia | odrzucenie przed uruchomieniem z wariantem nieinteraktywnym |
| edycja i usuwanie w poleceniu | bez kontroli | odrzucenie, alarm z potwierdzeniem, migawka cofana przez `Undo` |
| pliki zmienione przez polecenie | brak | `changed_files` |
