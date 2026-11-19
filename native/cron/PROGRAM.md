<!-- Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official -->
# Program Cron

| | |
|---|---|
| **Klucz programu** | `cron` |
| **Katalog** | `native/cron` (eksport `tools` z `index.ts`) |
| **Licencja** | `native/cron/LICENSE` |
| **Rola** | harmonogram sesji: zadania powtarzalne (wyrażenie cron, interwał) i jednorazowe (termin), z akcją `command` albo `message` |
| **Obszar sesji** | `$DANACO_SESSION/native/cron/` (`tasks/cron-N.json`, `state/cron-N.json`, `counter`, `inbox.jsonl`) |
| **Interfejs wymagany** | `executor` (`CronHost`: `submit(nazwa, wejście)`), pobierany przez `context.service` |
| **Opis** | `native/cron/README.md` |

## Narzędzia

| Narzędzie | Nazwa MCP | Polecenia | Licencja | Status |
|---|---|---|---|---|
| `CronCreate` | `CronCreate` | `create`, `run` | `LICENSE` | zbudowane |
| `CronList` | `CronList` | — | `LICENSE` | zbudowane |
| `CronDelete` | `CronDelete` | `delete`, `pause`, `resume` | `LICENSE` | zbudowane |

## Polecenia

Parametr wyboru: `action`. Parametry wspólne wszystkich narzędzi: `verbosity`, `fields`, `format`, `max_chars`.

| Narzędzie | Polecenie | Skutek | Parametry |
|---|---|---|---|
| `CronCreate` | `create` (domyślne) | tworzy zadanie; wynik: `cron-3 every 10m następne 14:40` | `schedule` albo `at`, `command` albo `message`, `confirm_command`, `intended`, `timeout_s`, `cwd`, `max_runs`, `expires`, `name`, `deliver`, `overlap`, `run_now` |
| `CronCreate` | `run` | uruchamia istniejące zadanie od razu, poza terminami i limitem `max_runs` | `id` (wymagany) |
| `CronList` | — | wykaz zadań albo szczegóły jednego z ostatnimi 5 uruchomieniami | `state`, `id` |
| `CronDelete` | `delete` (domyślne) | usuwa do kosza sesji; wiele zadań dwukrokowo | `id` albo `ids` albo `all`, `plan_id` |
| `CronDelete` | `pause` | wstrzymuje zadania aktywne | `id` albo `ids` albo `all` |
| `CronDelete` | `resume` | wznawia zadania wstrzymane | `id` albo `ids` albo `all` |

## Zastosowanie wymagań wspólnych

| Wymaganie | Realizacja |
|---|---|
| Zawsze w tle | każde wywołanie i każde uruchomienie terminowe jest zadaniem `work-N` wykonawcy rdzenia |
| Brak oczekiwania | brak parametru czekającego; `command` przechodzi `rejectWaitingCommand` |
| Samoczynne doręczenie | uruchomienie terminowe harmonogram zleca przez `executor.submit`, więc jego wynik jest zdarzeniem `result` |
| Timer długich zadań | uruchomienie jest zadaniem rdzenia, więc po progu dostaje zdarzenia `timer` i `status` bez udziału programu |
| Tani wynik | wiersz na zadanie; wyjście polecenia ucinane przez rdzeń z zachowaniem wiersza stanu i końca (`keep: "both"`) |
| Zmiany i usunięcia | alarm przed utworzeniem polecenia zmieniającego pliki (`intended`), usunięcie do kosza sesji transakcją `safety`, plan dwukrokowy dla wielu zadań, `Undo` |
| Nagłówek, licencja | każdy plik `.ts` zaczyna się nagłówkiem; `LICENSE` wymienia trzy narzędzia |
