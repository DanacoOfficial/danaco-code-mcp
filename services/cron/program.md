<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
<!-- -->
<!-- Module:           services/cron/program.md -->
<!-- Responsibility:   Documents program.md. -->
<!-- Dependencies:     none -->
<!-- Author:           Danaco Official -->
<!-- Version:          1.0.0, 2026-12-05 -->
<!-- License:          see the LICENSE file or https://www.danaco-group.pl -->
# Program cron

Klucz: `cron` · pakiet: `danaco_cron` · tytuł: Danaco Cron · obszar ustawień: `CRON` · status: nowy (taksonomia nazw, sekcja „Programy nowe: Cron, Lsp”, narzędzia Cron Create, Cron List i Cron Delete).

## Narzędzia

| Nazwa w programie | Po build | Podgląd | Status |
|---|---|---|---|
| Cron Create | `CronCreate` | plan i zadania, procesy (`task` przy tworzeniu; `process` przy każdym uruchomieniu) | zbudowane |
| Cron List | `CronList` | plan i zadania | zbudowane |
| Cron Delete | `CronDelete` | plan i zadania (`task` przy usunięciu) | zbudowane |

Uruchomienia zadań zgłasza wykonawca harmonogramu jako zdarzenia `process` pod nazwą pomocniczą `CronRun` (rodzina `Cron`); nie jest to narzędzie MCP.

## Bezpieczeństwo poleceń

- `command` wymaga `confirm_command=true`: polecenie crona nie przechodzi przez hooki PreToolUse w chwili wykonania (hooki oceniają je raz, przy CronCreate), a zadanie działa także po zmianie stanu blokad sesji. Przy każdym uruchomieniu `cwd` jest sprawdzany ponownie, a w audycie zapisywany jest skrót polecenia.
- Limit czasu uruchomienia (`timeout_s`): po przekroczeniu grupa procesów dostaje SIGTERM, po 3 s SIGKILL.
- Blokada nakładania: `flock` na pliku `cron/<id>.run.lock` trzymany do końca polecenia; termin, którego poprzednie uruchomienie trwa (także w innym procesie tej samej sesji), jest pomijany bez zużycia `max_runs`.
- CronDelete i koniec procesu serwera (`atexit`) kończą grupy procesów poleceń. Po zabiciu serwera sygnałem SIGKILL procesy nie są kończone.
- Terminy spóźnione o ponad 120 s (na przykład po przerwie serwera) są pomijane, nie nadrabiane. Uszkodzony `jobs.json` jest odkładany jako `jobs.json.corrupt-<czas>`, a wywołanie kończy się błędem. Pliki logów i magazynu mają prawa 0600.

## Zdarzenia podglądu

| Rodzaj | Kiedy | Pola |
|---|---|---|
| `task` | `CronCreate` (stan `ok`), `CronDelete` (stan `stopped`) | `target` = identyfikator, `next_run` |
| `process` | każde uruchomienie: start (`running`), koniec polecenia (`ok`/`error`), komunikat do skrzynki (`ok`) | `job`, `pid`, `log`, `exit_code`, `tail`, `elapsed_s`, `inbox` |

## Zmienne

| Zmienna | Znaczenie | Domyślnie |
|---|---|---|
| `DANACO_CODE_MCP_CRON_ENABLED` | włączenie programu | 1 |
| `DANACO_CODE_MCP_CRON_MAX_JOBS` | limit aktywnych zadań | 50 |
| `DANACO_CODE_MCP_CRON_TICK_S` | okres obiegu wykonawcy w sekundach | 1 |
| `DANACO_CODE_MCP_CRON_TIMEOUT_S` | domyślny limit czasu jednego uruchomienia polecenia (sekundy, do 86400); pole `timeout_s` zadania ma pierwszeństwo | 900 |
| `DANACO_SESSION` | katalog sesji (magazyn w `cron/`, skrzynka `inbox.jsonl`); bez niej katalog wyników sesji rdzenia | — |

## Testy

`PYTHONDONTWRITEBYTECODE=1 python3 -m pytest -q -p no:cacheprovider cron/tests`

<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- Support: support@danaco-group.pl -->
