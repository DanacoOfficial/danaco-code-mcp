---
name: test-run
description: "SZKIELET: co narzędzie robi oraz frazy wyzwalające w cudzysłowach „…”."
license: "Plik LICENSE pluginu test"
metadata:
  tool: TestRun
  plugin: test
  version: "1.1.0"
---

# TestRun

## Do czego służy

SZKIELET: dwa–cztery zdania: co narzędzie robi, na czym działa i co zwraca.

## Kiedy używać, a kiedy innego narzędzia

SZKIELET: tabela „Zadanie | Narzędzie” z wierszami dla tego narzędzia i dla narzędzi, z którymi bywa mylone.

## Polecenia i parametry

SZKIELET: sprawdź tabele z kodu, dopisz znaczenie wartości i zależności między parametrami.

Polecenie wybiera parametr `action` (domyślnie `run`).

### `run`

uruchamia testy i zapisuje przebieg

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `failures` | integer | nie | Liczba awarii pokazanych z treścią. Domyślnie 5. |
| `message_lines` | integer | nie | Liczba wierszy treści jednej awarii. Domyślnie 6. |
| `path` | string | nie | Katalog projektu; ścieżka względna liczona od katalogu roboczego. Domyślnie katalog roboczy. |
| `framework` | `auto`, `bun`, `vitest`, `jest`, `npm`, `pytest`, `go`, `cargo`, `custom` | nie | Framework testów; auto wykrywa go po plikach projektu. Domyślnie auto. |
| `targets` | array<string> | nie | Pliki, katalogi albo pakiety testów przekazane frameworkowi. Domyślnie cały projekt. |
| `filter` | string | nie | Wzorzec nazwy testu w składni frameworka (-t, -k, -run). Domyślnie brak. |
| `bail` | boolean | nie | Przerywa przebieg po pierwszej awarii. Domyślnie false. |
| `command` | string | nie | Własny wiersz poleceń testów (framework custom); wyjście TAP albo wiersze (pass)/(fail) dają liczniki. Domyślnie brak. |
| `timeout_s` | integer | nie | Limit czasu procesu testów w sekundach, najwyżej limit Operatora; po nim proces jest kończony. Domyślnie limit Operatora (1800). |
| `slowest` | integer | nie | Liczba najwolniejszych testów w wyniku. Domyślnie 0. |

### `failed`

ponawia wyłącznie nieudane testy wskazanego przebiegu

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `failures` | integer | nie | Liczba awarii pokazanych z treścią. Domyślnie 5. |
| `message_lines` | integer | nie | Liczba wierszy treści jednej awarii. Domyślnie 6. |
| `run_id` | string | nie | Identyfikator przebiegu. Domyślnie ostatni przebieg sesji. |
| `path` | string | nie | Katalog projektu; ścieżka względna liczona od katalogu roboczego. Domyślnie katalog roboczy. |
| `timeout_s` | integer | nie | Limit czasu procesu testów w sekundach, najwyżej limit Operatora; po nim proces jest kończony. Domyślnie limit Operatora (1800). |

### `show`

pokazuje zapisany przebieg i treść wybranych przypadków

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `failures` | integer | nie | Liczba awarii pokazanych z treścią. Domyślnie 5. |
| `message_lines` | integer | nie | Liczba wierszy treści jednej awarii. Domyślnie 6. |
| `run_id` | string | nie | Identyfikator przebiegu. Domyślnie ostatni przebieg sesji. |
| `test` | string | nie | Fragment nazwy albo pliku przypadku. Domyślnie wszystkie. |
| `status` | `fail`, `pass`, `skip`, `all` | nie | Status pokazywanych przypadków. Domyślnie fail. |

### `list`

wykaz przebiegów sesji od najnowszego

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `failures` | integer | nie | Liczba awarii pokazanych z treścią. Domyślnie 5. |
| `message_lines` | integer | nie | Liczba wierszy treści jednej awarii. Domyślnie 6. |
| `limit` | integer | nie | Liczba przebiegów. Domyślnie 10. |

## Przykłady

SZKIELET: co najmniej dwa przykłady: blok json z wejściem wywołania i blok text z wynikiem.

## Zasady działania

SZKIELET: praca w tle, doręczenie wyniku zdarzeniem, limit 1000 znaków i plik pełnego wyniku; dla narzędzia zmieniającego treść: podgląd, alarm, cofanie.

## Pułapki i typowe błędy

SZKIELET: typowe błędy z kodami (np. `invalid_argument`) i sposób naprawy.

## Narzędzia powiązane

SZKIELET: lista narzędzi z pola related pliku tool.json z jednym zdaniem o każdym.
