<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
# Program `cron` — harmonogram sesji

Natywne odpowiedniki narzędzi MCP `CronCreate`, `CronList`, `CronDelete`. Zadanie ma harmonogram (wyrażenie cron z pięcioma polami w czasie lokalnym serwera, interwał albo jednorazowy termin) i dokładnie jedną akcję: `command` (polecenie bash) albo `message` (przypomnienie). Zadanie nie uruchamia agentów AI.

## Narzędzia i polecenia

| Narzędzie | Polecenia (`action`) | Wynik |
|---|---|---|
| `CronCreate` | `create` (domyślne), `run`, `tick` | `cron-3 every 10m następne 14:40` |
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
| `intended` | string[] | wzorce zmiany albo usuwania plików z alarmu uznane za zamierzone; zapisywane w definicji | brak |
| `timeout_s` | integer | limit czasu jednego uruchomienia | 900 |
| `cwd` | string | katalog roboczy polecenia (strażnica ścieżek) | katalog sesji roboczej |
| `max_runs` | integer | liczba uruchomień terminowych do stanu `completed` | bez limitu |
| `expires` | string | wygaśnięcie (czas względny albo data ISO 8601), stan `expired` | brak |
| `name` | string | nazwa w wykazie | brak |
| `deliver` | `always`, `error`, `change`, `none` | które uruchomienia terminowe są doręczane do kontekstu | `always` |
| `run_max_chars` | integer | limit znaków wyniku każdego uruchomienia terminowego w kontekście | limit wspólny (1000) |
| `overlap` | `skip`, `queue` | termin w czasie trwania poprzedniego uruchomienia | `skip` |
| `run_now` | boolean | dodatkowe uruchomienie ręczne zaraz po utworzeniu | false |
| `id` | string | zadanie poleceń `run` i `tick` | brak (wymagany dla `run` i `tick`) |

### `CronList`

| Parametr | Typ | Znaczenie | Domyślnie |
|---|---|---|---|
| `state` | `all`, `active`, `paused`, `completed`, `expired` | filtr stanu | `all` |
| `id` | string | szczegóły zadania: akcja, limity, ostatni termin nieprzyjęty przez wykonawcę, ostatnie 5 uruchomień (czas, wyzwalacz, wynik, czas trwania, `work-N`, plik wyjścia) | brak |

### `CronDelete`

| Parametr | Typ | Znaczenie | Domyślnie |
|---|---|---|---|
| `id` | string | jedno zadanie; usunięcie natychmiastowe | brak |
| `ids` | string[] | wiele zadań; usunięcie więcej niż jednego zwraca podgląd z `plan_id` | brak |
| `all` | boolean | wszystkie zadania; usunięcie zawsze przez podgląd | false |
| `plan_id` | string | wykonanie planu z podglądu (jednorazowy, nieważny po zmianie definicji) | brak |

Parametry wspólne: `verbosity` (`quiet`, `normal`, `verbose`), `fields` (pola w postaci `pole=wartość`), `format` (`text`, `json`), `max_chars`.

## Terminy na zegarze rdzenia

Program nie prowadzi własnego odliczania ani procesu. Każde zadanie aktywne ma w rdzeniu rekord zadania odroczonego o nazwie zadania (`context.deferred.set({ name: "cron-3", delayMs, everyMs, tool: "CronCreate", input: { action: "tick", id: "cron-3" }, delivery })`), trwały w `$DANACO_SESSION/native/deferred/cron-3.json`.

1. O terminie rdzeń zgłasza wywołanie `CronCreate` z `action=tick`. Jest to zwykłe zadanie `work-N` w puli równoległości `cron`, więc długie zadania innych narzędzi nie opóźniają terminów.
2. Polecenie `tick` rozstrzyga termin: uruchamia zadanie, gdy termin nadszedł, a w pozostałych przypadkach kończy się bez zdarzenia (`silent`) z przyczyną w pliku wyniku: `cron-3 pominięte: termin jeszcze nie nadszedł`, `termin spóźniony ponad 120 s`, `poprzednie uruchomienie trwa (work-N)`, `stan paused`.
3. Przed wykonaniem `tick` zapisuje następny termin i ustawia rekord ponownie, dlatego terminy nie dryfują o czas reakcji zegara.
4. Pole `everyMs` rekordu to okres ponowienia (`DANACO_TOOLS_CRON_RETRY_S`, 60 s): gdy wykonawca nie przyjmie wywołania terminu (pełna kolejka), rdzeń zgłosi je ponownie i zadanie wykona się, o ile spóźnienie mieści się w `DANACO_TOOLS_CRON_MISFIRE_S`. Odmowę pokazuje `CronList id` w wierszu `ostatni termin nieprzyjęty`.
5. Po wznowieniu sesji rekordy przejmuje rdzeń; integrator niczego nie wywołuje. Zadanie aktywne bez rekordu (definicja przywrócona przez `Undo`, rekord anulowany) dostaje go przy najbliższym wywołaniu dowolnego narzędzia `Cron*` albo terminie innego zadania.
6. Wstrzymanie, usunięcie, zakończenie i wygaśnięcie zadania anuluje jego rekord. `run_now` zleca uruchomienie ręczne rekordem jednorazowym `cron-3.run` (`delayMs: 0`).

## Doręczanie wyników

| `deliver` | Polecenie (`command`) | Przypomnienie (`message`) | Mechanizm rdzenia |
|---|---|---|---|
| `always` | każde uruchomienie terminowe | każde | tryb `all` |
| `error` | tylko uruchomienie nieudane (`EXIT`, `TIMEOUT`, `STOP`, `odrzucone`) | każde | tryb `error` rekordu odroczonego |
| `change` | tylko gdy stan, kod wyjścia albo wyjście różni się od poprzedniego | każde | `silent: true` w wyniku niezmienionym |
| `none` | żadne, także zdarzenia `timer` i `status` | żadne (pozostaje wpis `inbox.jsonl`) | tryb `none` rekordu odroczonego |

Wyciszenie nie tworzy drogi oczekiwania: wywołanie terminu wraca natychmiast, a pełny wynik każdego uruchomienia, także wyciszonego, leży w `$DANACO_SESSION/native/results/work-N.txt`; stan pokazuje `CronList` (`ostatnie`, licznik, historia z identyfikatorem `work-N`). Uruchomienie ręczne (`run`, `run_now`) jest doręczane zawsze.

## Zachowanie

- Wynik polecenia: wiersz stanu `cron-3 #12 OK 0.4 s` (`EXIT 2`, `TIMEOUT`, `STOP`, `odrzucone`), po nim wyjście. Przypomnienie: `cron-3: treść`.
- Termin spóźniony o ponad 120 s nie jest nadrabiany (licznik `pominięte`); zadanie jednorazowe spóźnione przechodzi w stan `expired`.
- Uruchomienie ręczne nie zużywa `max_runs`; w czasie trwania innego uruchomienia zadania zwraca `ERR busy`.
- Polecenie zmieniające albo usuwające pliki (wzorce `native/safety`) zwraca alarm i nie tworzy zadania do chwili wymienienia wzorców w `intended`.
- Strażnica sprawdza polecenie ponownie przed każdym uruchomieniem (definicja leży w katalogu sesji i mogła zostać zmieniona po zgodzie): polecenie czekające albo wzorzec spoza `intended` daje uruchomienie `odrzucone` z przyczyną, bez wykonania.
- Zgodę Code CLI program pobiera przy `CronCreate` z `confirm_command=true`. Z `DANACO_TOOLS_CRON_CONSENT_EACH_RUN=1` prosi o nią także przed każdym terminowym uruchomieniem polecenia; odmowa daje uruchomienie `odrzucone`.
- Zadanie, którego terminu rdzeń nie przyjął (limit `DANACO_TOOLS_CORE_DEFERRED_MAX`), nie powstaje; `CronCreate` zwraca błąd rdzenia.
- Definicja usuniętego zadania leży w koszu sesji; `Undo` ją przywraca.

## Ustawienia Operatora

| Zmienna | Znaczenie | Domyślnie |
|---|---|---|
| `DANACO_TOOLS_CRON_MAX_ACTIVE` | limit zadań aktywnych i wstrzymanych | 50 |
| `DANACO_TOOLS_CRON_MIN_INTERVAL_S` | najkrótszy interwał | 30 |
| `DANACO_TOOLS_CRON_MAX_RUNTIME_S` | górna granica `timeout_s` | 86400 |
| `DANACO_TOOLS_CRON_TIMEOUT_S` | domyślny limit czasu uruchomienia | 900 |
| `DANACO_TOOLS_CRON_MISFIRE_S` | próg spóźnienia terminu | 120 |
| `DANACO_TOOLS_CRON_HISTORY_KEEP` | liczba uruchomień w historii zadania | 20 |
| `DANACO_TOOLS_CRON_RETRY_S` | okres ponowienia terminu nieprzyjętego przez wykonawcę | 60 |
| `DANACO_TOOLS_CRON_CONSENT_EACH_RUN` | `1`: prośba o zgodę Code CLI przed każdym terminowym uruchomieniem polecenia | wyłączone |
| `DANACO_TOOLS_CORE_WORK_POOL_LIMIT_CRON` | liczba równoległych uruchomień zadań harmonogramu (pula `cron`) | 16 |
| `DANACO_TOOLS_CORE_DEFERRED_MAX` | limit rekordów odroczonych sesji; nie może być niższy od liczby zadań aktywnych | 64 |

Operator widzi terminy w `executor.deferred()` i anuluje pojedynczy termin przez `executor.cancelDeferred("cron-3")`.

## Połączenia dla integratora

Program nie wymaga żadnego połączenia: nie pobiera interfejsów przez `context.service`, a terminy prowadzi rdzeń.

## Ulepszenia względem MCP

| Obszar | MCP | Natywnie |
|---|---|---|
| Wynik uruchomienia | plik do ręcznego odczytu | zdarzenie `result` z wierszem stanu i wyjściem; zakres `deliver`, limit `run_max_chars` |
| Przypomnienie | wpis `inbox.jsonl` | treść w kontekście agenta oraz wpis `inbox.jsonl` |
| Termin jednorazowy | `max_runs=1` z wyrażeniem cron | `at` |
| Odliczanie | wątek odpytujący co `TICK_S` | zadania odroczone rdzenia, przejmowane po wznowieniu sesji |
| Strażnica polecenia | hooki tylko przy tworzeniu | odrzucenie poleceń czekających i alarm wzorców zmiany plików przy tworzeniu i przed każdym uruchomieniem, zgoda Code CLI |
| Nakładanie terminów | pominięcie | `overlap` = `skip` albo `queue` |
| Wstrzymanie | usunięcie i ponowne utworzenie | `pause`, `resume` |
| Usunięcie | trwałe | kosz sesji, `Undo`, plan dwukrokowy dla wielu zadań |
| Liczba wywołań | utworzenie, odczyt pliku, wykaz | `run_now`, `run`, historia w `CronList id` |
| Wykaz | tabela pól | jeden wiersz na zadanie |

## Pomiar

Czas od `submit` do zdarzenia `result` w jednym procesie przed i po przeniesieniu terminów na zadania odroczone rdzenia (300 wywołań na rundę, 10. percentyl, najlepsza z 5 rund przeplatanych):

| Wywołanie | Przed, 0 zadań | Po, 0 zadań | Przed, 15 zadań | Po, 15 zadań |
|---|---|---|---|---|
| `CronList` | 0,189 ms | 0,172 ms | 0,362 ms | 0,330 ms |
| `CronCreate` | 0,315 ms | 0,303 ms | 0,507 ms | 0,497 ms |
| `CronDelete` | 0,420 ms | 0,406 ms | 0,531 ms | 0,479 ms |

Pomiar `native/bench` względem MCP (15 powtórzeń, mediana z 5 przebiegów po zmianie; przed zmianą jeden przebieg):

| Scenariusz | MCP | Natywnie przed | Natywnie po | Przyspieszenie po | Znaki MCP / natywnie |
|---|---|---|---|---|---|
| `cron-list` | 0,70 ms | 0,24 ms | 0,29 ms | 2,04× | 73 / 16 |
| `cron-create` | 1,16 ms | 0,55 ms | 0,65 ms | 1,88× | 156 / 49 |
| `cron-delete` | 1,06 ms | 0,66 ms | 0,63 ms | 1,80× | 66 / 46 |
| `cron-list-filled` | 1,88 ms | 0,51 ms | 0,52 ms | 3,62× | 1768 / 995 |

Różnice między przebiegami `native/bench` (do 0,3 ms) przekraczają różnicę między stanem przed i po. Sterowanie wraca po 0,13–0,16 ms, gdy wywołanie MCP wstrzymuje model przez cały czas wykonania. `CronCreate` i `CronDelete` pozostają poniżej dwukrotnego przyspieszenia, bo poza definicją i stanem zapisują rekord odroczony rdzenia i wpisy dziennika audytu, a usunięcie także migawkę kosza sesji; MCP tych zapisów nie prowadzi.

## Testy

`cd native && bun test cron` (zegar ręczny `ManualClock`, katalog sesji w `$TMPDIR`).
