---
name: agent-debug
description: "SZKIELET: co narzędzie robi oraz frazy wyzwalające w cudzysłowach „…”."
license: "Plik LICENSE pluginu agent"
metadata:
  tool: AgentDebug
  plugin: agent
  version: "1.1.0"
---

# AgentDebug

## Do czego służy

SZKIELET: dwa–cztery zdania: co narzędzie robi, na czym działa i co zwraca.

## Kiedy używać, a kiedy innego narzędzia

SZKIELET: tabela „Zadanie | Narzędzie” z wierszami dla tego narzędzia i dla narzędzi, z którymi bywa mylone.

## Polecenia i parametry

SZKIELET: sprawdź tabele z kodu, dopisz znaczenie wartości i zależności między parametrami.

Polecenie wybiera parametr `action` (wymagany).

### `start`

uruchamia agenta debugowania w repozytorium, z limitem albo bez limitu

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `repository` | string | tak | Katalog główny przypisanego repozytorium git. Domyślnie brak (wymagany). |
| `goal` | string | tak | Cel debugowania albo opis błędu. Domyślnie brak (wymagany). |
| `scope` | array<string> | nie | Wzorce glob ścieżek względnych zawężające zakres plików. Domyślnie wszystkie pliki tekstowe śledzone przez git. |
| `time_limit_s` | integer | nie | Limit czasu pracy w sekundach; 0 oznacza pracę bez limitu. Domyślnie 0. |
| `token_limit` | integer | nie | Limit tokenów modelu; 0 oznacza pracę bez limitu. Domyślnie 0. |
| `model` | string | nie | Nazwa modelu przekazywana usłudze modelu. Domyślnie model domyślny usługi. |

### `status`

stan przebiegu: pokrycie, pliki i wiersze odczytane i pozostałe, edycje, czas, tokeny

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `run_id` | string | nie | Identyfikator przebiegu (run-N). Domyślnie najnowszy przebieg sesji. |

### `coverage`

wykaz nieodczytanych plików i zakresów wierszy

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `run_id` | string | nie | Identyfikator przebiegu (run-N). Domyślnie najnowszy przebieg sesji. |

### `findings`

ustalenia agenta: miejsce, opis, dowód, wykonana edycja

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `run_id` | string | nie | Identyfikator przebiegu (run-N). Domyślnie najnowszy przebieg sesji. |

### `stop`

zatrzymuje przebieg; prawo ma uruchamiający i Operator

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `run_id` | string | tak | Identyfikator przebiegu (run-N). Domyślnie najnowszy przebieg sesji. |
| `reason` | string | nie | Powód zatrzymania zapisywany w dzienniku. Domyślnie znacznik zatrzymującego. |

### `list`

wykaz przebiegów sesji

Bez parametrów.

## Przykłady

SZKIELET: co najmniej dwa przykłady: blok json z wejściem wywołania i blok text z wynikiem.

## Zasady działania

SZKIELET: praca w tle, doręczenie wyniku zdarzeniem, limit 1000 znaków i plik pełnego wyniku; dla narzędzia zmieniającego treść: podgląd, alarm, cofanie.

## Pułapki i typowe błędy

SZKIELET: typowe błędy z kodami (np. `invalid_argument`) i sposób naprawy.

## Narzędzia powiązane

SZKIELET: lista narzędzi z pola related pliku tool.json z jednym zdaniem o każdym.
