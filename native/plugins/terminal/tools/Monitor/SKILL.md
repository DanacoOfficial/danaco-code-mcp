---
name: monitor
description: "SZKIELET: co narzędzie robi oraz frazy wyzwalające w cudzysłowach „…”."
license: "Plik LICENSE pluginu terminal"
metadata:
  tool: Monitor
  plugin: terminal
  version: "1.1.0"
---

# Monitor

## Do czego służy

SZKIELET: dwa–cztery zdania: co narzędzie robi, na czym działa i co zwraca.

## Kiedy używać, a kiedy innego narzędzia

SZKIELET: tabela „Zadanie | Narzędzie” z wierszami dla tego narzędzia i dla narzędzi, z którymi bywa mylone.

## Polecenia i parametry

SZKIELET: sprawdź tabele z kodu, dopisz znaczenie wartości i zależności między parametrami.

Polecenie wybiera parametr `action` (domyślnie `subscribe`).

### `subscribe`

rejestracja subskrypcji wyjścia

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `format` | `text`, `json` | nie | Postać wyniku: text albo json. Domyślnie text. |
| `fields` | array<string> | nie | Nazwy pól wyniku do zwrócenia; reszta pomijana. Domyślnie wszystkie. |
| `work_id` | string | nie | Obserwowane zadanie w formacie work-N. Domyślnie wszystkie działające zadania w tle sesji. |
| `pattern` | string | nie | Wyrażenie regularne filtrujące wiersze; zdarzenia końca zadań przychodzą zawsze. Domyślnie wszystkie wiersze. |
| `pattern_stop` | string | nie | Wyrażenie regularne; pierwsze trafienie jest doręczane od razu i kończy subskrypcję. Domyślnie brak. |
| `ignore_case` | boolean | nie | Dopasowanie wzorców bez rozróżniania wielkości liter. Domyślnie false. |
| `stream` | `all`, `stdout`, `stderr` | nie | Obserwowany strumień: all, stdout albo stderr. Domyślnie all. |
| `max_lines` | integer | nie | Najwyższa liczba wierszy jednego zdarzenia (ostatnie); nadmiar zwinięty do licznika. Domyślnie 50. |
| `min_interval_s` | integer | nie | Najmniejszy odstęp między zdarzeniami z wierszami w sekundach. Domyślnie 30. |
| `on_silence_s` | integer | nie | Zdarzenie po tylu sekundach bez nowego wyjścia (wykrycie zawieszenia). Domyślnie brak. |
| `backlog` | integer | nie | Liczba ostatnich istniejących wierszy dołączonych do potwierdzenia rejestracji. Domyślnie 0. |

### `list`

wykaz aktywnych subskrypcji

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `format` | `text`, `json` | nie | Postać wyniku: text albo json. Domyślnie text. |
| `fields` | array<string> | nie | Nazwy pól wyniku do zwrócenia; reszta pomijana. Domyślnie wszystkie. |

### `cancel`

anulowanie subskrypcji

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `format` | `text`, `json` | nie | Postać wyniku: text albo json. Domyślnie text. |
| `fields` | array<string> | nie | Nazwy pól wyniku do zwrócenia; reszta pomijana. Domyślnie wszystkie. |
| `subscription_id` | string | nie | Identyfikator subskrypcji (work-N wywołania, które ją zarejestrowało). Domyślnie brak. |
| `all` | boolean | nie | Anuluje wszystkie aktywne subskrypcje. Domyślnie false. |

## Przykłady

SZKIELET: co najmniej dwa przykłady: blok json z wejściem wywołania i blok text z wynikiem.

## Zasady działania

SZKIELET: praca w tle, doręczenie wyniku zdarzeniem, limit 1000 znaków i plik pełnego wyniku; dla narzędzia zmieniającego treść: podgląd, alarm, cofanie.

## Pułapki i typowe błędy

SZKIELET: typowe błędy z kodami (np. `invalid_argument`) i sposób naprawy.

## Narzędzia powiązane

SZKIELET: lista narzędzi z pola related pliku tool.json z jednym zdaniem o każdym.
