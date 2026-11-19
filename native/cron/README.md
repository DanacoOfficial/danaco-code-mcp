<!-- Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official -->
# Program `cron` — harmonogram sesji

Natywne odpowiedniki narzędzi MCP `CronCreate`, `CronList`, `CronDelete`. Zadanie ma harmonogram (wyrażenie cron z pięcioma polami w czasie lokalnym serwera, interwał albo jednorazowy termin) i dokładnie jedną akcję: `command` (polecenie bash) albo `message` (przypomnienie). Zadanie nie uruchamia agentów AI.

## Narzędzia i polecenia

| Narzędzie | Polecenia (`action`) | Wynik |
|---|---|---|
| `CronCreate` | `create` (domyślne), `run` | `cron-3 every 10m następne 14:40` |
| `CronList` | — | `cron-3 active every 10m następne 14:40 ostatnie 0 (12×)` |
| `CronDelete` | `delete` (domyślne), `pause`, `resume` | `usunięto cron-3 (op-7, przywraca Undo)` |

### `CronCreate`

| Parametr | Typ | Znaczenie | Domyślnie |
|---|---|---|---|
| `schedule` | string | wyrażenie cron (minuta godzina dzień miesiąc dzień_tygodnia; listy, zakresy, kroki, nazwy `jan`–`dec`, `sun`–`sat`) albo interwał (`every 10m`, `30s`, `2h`, `1d`); wyklucza `at` | brak |
| `at` | string | jednorazowy termin: czas względny (`10m`, `2h`) albo data ISO 8601; wyklucza `schedule` | brak |
| `command` | string | polecenie bash; wyklucza `message` | brak |
| `message` | string | przypomnienie doręczane do kontekstu i dopisywane do `inbox.jsonl`; wyklucza `command` | brak |
| `confirm_command` | boolean | jawna zgoda na polecenie cykliczne (wymagana z `command`) | false |
| `intended` | string[] | wzorce zmiany albo usuwania plików z alarmu uznane za zamierzone | brak |
| `timeout_s` | integer | limit czasu jednego uruchomienia | 900 |
| `cwd` | string | katalog roboczy polecenia (strażnica ścieżek) | katalog sesji roboczej |
| `max_runs` | integer | liczba uruchomień terminowych do stanu `completed` | bez limitu |
| `expires` | string | wygaśnięcie (czas względny albo data ISO 8601), stan `expired` | brak |
| `name` | string | nazwa w wykazie | brak |
| `deliver` | `always`, `error`, `change`, `none` | kiedy wyjście polecenia trafia do kontekstu | `always` |
| `overlap` | `skip`, `queue` | termin w czasie trwania poprzedniego uruchomienia | `skip` |
| `run_now` | boolean | uruchomienie od razu po utworzeniu | false |
| `id` | string | zadanie polecenia `run` | brak (wymagany dla `run`) |

### `CronList`

| Parametr | Typ | Znaczenie | Domyślnie |
|---|---|---|---|
| `state` | `all`, `active`, `paused`, `completed`, `expired` | filtr stanu | `all` |
| `id` | string | szczegóły zadania: akcja, limity, ostatnie 5 uruchomień (czas, wyzwalacz, wynik, czas trwania, `work-N`, plik wyjścia) | brak |

### `CronDelete`

| Parametr | Typ | Znaczenie | Domyślnie |
|---|---|---|---|
| `id` | string | jedno zadanie; usunięcie natychmiastowe | brak |
| `ids` | string[] | wiele zadań; usunięcie więcej niż jednego zwraca podgląd z `plan_id` | brak |
| `all` | boolean | wszystkie zadania; usunięcie zawsze przez podgląd | false |
| `plan_id` | string | wykonanie planu z podglądu (jednorazowy, nieważny po zmianie definicji) | brak |

Parametry wspólne: `verbosity` (`quiet`, `normal`, `verbose`), `fields` (pola w postaci `pole=wartość`), `format` (`text`, `json`), `max_chars`.

## Zachowanie

- Termin uruchamia jedno odliczanie zegara rdzenia (`context.clock`) ustawione na najbliższy termin sesji; osobny proces harmonogramu nie istnieje.
- Uruchomienie terminowe harmonogram zleca wykonawcy rdzenia (`CronCreate` z `action=run`), więc jest zadaniem `work-N`: wynik doręcza zdarzenie `result`, pełne wyjście leży w katalogu sesji, a długie uruchomienie dostaje timer rdzenia.
- Wynik polecenia: wiersz stanu `cron-3 #12 OK 0.4 s` (`EXIT 2`, `TIMEOUT`, `STOP`), po nim wyjście według `deliver`. Przypomnienie: `cron-3: treść`.
- Termin spóźniony o ponad 120 s nie jest nadrabiany (licznik `pominięte`); zadanie jednorazowe spóźnione przechodzi w stan `expired`.
- Uruchomienie ręczne (`run`, `run_now`) nie zużywa `max_runs` i zawsze pokazuje wyjście.
- Polecenie zmieniające albo usuwające pliki (wzorce `native/safety`) zwraca alarm i nie tworzy zadania do chwili wymienienia wzorców w `intended`.
- Definicja usuniętego zadania leży w koszu sesji; `Undo` ją przywraca, a harmonogram podejmuje zadanie przy najbliższym wywołaniu narzędzia `Cron*` albo najbliższym terminie.

## Ustawienia Operatora

| Zmienna | Znaczenie | Domyślnie |
|---|---|---|
| `DANACO_TOOLS_CRON_MAX_ACTIVE` | limit zadań aktywnych i wstrzymanych | 50 |
| `DANACO_TOOLS_CRON_MIN_INTERVAL_S` | najkrótszy interwał | 30 |
| `DANACO_TOOLS_CRON_MAX_RUNTIME_S` | górna granica `timeout_s` | 86400 |
| `DANACO_TOOLS_CRON_TIMEOUT_S` | domyślny limit czasu uruchomienia | 900 |
| `DANACO_TOOLS_CRON_MISFIRE_S` | próg spóźnienia terminu | 120 |
| `DANACO_TOOLS_CRON_HISTORY_KEEP` | liczba uruchomień w historii zadania | 20 |

## Połączenia dla integratora

- Interfejs `executor` w `services` wykonawcy: `{ submit: (nazwa, wejście) => executor.submit(nazwa, wejście) }` (typ `CronHost`).
- `startCron({ sessionDir, clock, env, host, work })` po starcie Code CLI wznawia zadania zapisane w katalogu sesji; `stopCron()` przy zamknięciu zatrzymuje odliczanie.

## Ulepszenia względem MCP

| Obszar | MCP | Natywnie |
|---|---|---|
| Wynik uruchomienia | plik do ręcznego odczytu | zdarzenie `result` z wierszem stanu i wyjściem; filtr `deliver` |
| Przypomnienie | wpis `inbox.jsonl` | treść w kontekście agenta oraz wpis `inbox.jsonl` |
| Termin jednorazowy | `max_runs=1` z wyrażeniem cron | `at` |
| Odliczanie | wątek odpytujący co `TICK_S` | jedno odliczanie zegara rdzenia na najbliższy termin |
| Strażnica polecenia | hooki tylko przy tworzeniu | odrzucenie poleceń czekających, alarm wzorców zmiany plików, zgoda Code CLI |
| Nakładanie terminów | pominięcie | `overlap` = `skip` albo `queue` |
| Wstrzymanie | usunięcie i ponowne utworzenie | `pause`, `resume` |
| Usunięcie | trwałe | kosz sesji, `Undo`, plan dwukrokowy dla wielu zadań |
| Liczba wywołań | utworzenie, odczyt pliku, wykaz | `run_now`, `run`, historia w `CronList id` |
| Wykaz | tabela pól | jeden wiersz na zadanie |

## Testy

`cd native && bun test cron` (zegar ręczny `ManualClock`, katalog sesji w `$TMPDIR`).
