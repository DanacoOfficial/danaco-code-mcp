# Plugin cron — Zadania terminowe

Harmonogram sesji: tworzenie, wykaz, wstrzymanie i usuwanie zadań powtarzalnych oraz jednorazowych.

| | |
|---|---|
| **Nazwa** | `cron` |
| **Wersja** | 1.1.0 |
| **Zakres** | rodzina `Cron` |
| **Programy** | `cron` |
| **Licencja** | `LICENSE` |

## Narzędzia

| Narzędzie | Program | Polecenia | Opis krótki |
|---|---|---|---|
| `CronCreate` | `cron` | `create`, `run`, `tick` | — |
| `CronDelete` | `cron` | `delete`, `pause`, `resume` | — |
| `CronList` | `cron` | — | — |

Każde narzędzie ma katalog `tools/<Narzędzie>/` z plikami `tool.json`, `schema.json` i `SKILL.md`.

## Zmienne środowiska

| Zmienna | Domyślnie | Znaczenie | Źródło |
|---|---|---|---|
| `DANACO_TOOLS_CORE_DEFERRED_MAX` | 64 | limit rekordów odroczonych sesji; nie może być niższy od liczby zadań aktywnych | `cron/README.md` |
| `DANACO_TOOLS_CORE_WORK_POOL_LIMIT_CRON` | 16 | liczba równoległych uruchomień zadań harmonogramu (pula `cron`) | `cron/README.md` |
| `DANACO_TOOLS_CRON_CONSENT_EACH_RUN` | wyłączone | `1`: prośba o zgodę Code CLI przed każdym terminowym uruchomieniem polecenia | `cron/README.md` |
| `DANACO_TOOLS_CRON_HISTORY_KEEP` | 20 | liczba uruchomień w historii zadania | `cron/README.md` |
| `DANACO_TOOLS_CRON_MAX_ACTIVE` | 50 | limit zadań aktywnych i wstrzymanych | `cron/README.md` |
| `DANACO_TOOLS_CRON_MAX_RUNTIME_S` | 86400 | górna granica `timeout_s` | `cron/README.md` |
| `DANACO_TOOLS_CRON_MIN_INTERVAL_S` | 30 | najkrótszy interwał | `cron/README.md` |
| `DANACO_TOOLS_CRON_MISFIRE_S` | 120 | próg spóźnienia terminu | `cron/README.md` |
| `DANACO_TOOLS_CRON_RETRY_S` | 60 | okres ponowienia terminu nieprzyjętego przez wykonawcę | `cron/README.md` |
| `DANACO_TOOLS_CRON_TIMEOUT_S` | 900 | domyślny limit czasu uruchomienia | `cron/README.md` |

Plik generowany poleceniem `bun core/scripts/plugins.ts`; zmiany wprowadza się w `plugin.source.json`, `tool.json` i `SKILL.md`.
