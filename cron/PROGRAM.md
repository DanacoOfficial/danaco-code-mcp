# Program cron

Klucz: `cron` · pakiet: `danaco_cron` · tytuł: Danaco Cron · obszar ustawień: `CRON` · status: nowy (taksonomia C.10, lp 88–90).

## Narzędzia

| Nazwa w programie | Po build | Podgląd | Status |
|---|---|---|---|
| Cron Create | `CronCreate` | Z, P (`task` przy tworzeniu; `process` przy każdym uruchomieniu) | zbudowane |
| Cron List | `CronList` | Z | zbudowane |
| Cron Delete | `CronDelete` | Z (`task` przy usunięciu) | zbudowane |

Uruchomienia zadań zgłasza wykonawca harmonogramu jako zdarzenia `process` pod nazwą pomocniczą `CronRun` (rodzina `Cron`); nie jest to narzędzie MCP.

## Zdarzenia podglądu

| Rodzaj | Kiedy | Pola |
|---|---|---|
| `task` | `CronCreate` (stan `ok`), `CronDelete` (stan `stopped`) | `target` = identyfikator, `next_run` |
| `process` | każde uruchomienie: start (`running`), koniec polecenia (`ok`/`error`), komunikat do skrzynki (`ok`) | `job`, `pid`, `log`, `exit_code`, `tail`, `elapsed_s`, `inbox` |

## Zmienne

| Zmienna | Znaczenie | Domyślnie |
|---|---|---|
| `DANACO_CODE_CLI_TOOLS_CRON_ENABLED` | włączenie programu | 1 |
| `DANACO_CODE_CLI_TOOLS_CRON_MAX_JOBS` | limit aktywnych zadań | 50 |
| `DANACO_CODE_CLI_TOOLS_CRON_TICK_S` | okres obiegu wykonawcy w sekundach | 1 |
| `DANACO_SESSION` | katalog sesji (magazyn w `cron/`, skrzynka `inbox.jsonl`); bez niej katalog wyników sesji rdzenia | — |

## Testy

`PYTHONDONTWRITEBYTECODE=1 python3 -m pytest -q -p no:cacheprovider cron/tests`
