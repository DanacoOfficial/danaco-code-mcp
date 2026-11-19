---
name: test-gate
description: "SZKIELET: co narzędzie robi oraz frazy wyzwalające w cudzysłowach „…”."
license: "Plik LICENSE pluginu test"
metadata:
  tool: TestGate
  plugin: test
  version: "1.1.0"
---

# TestGate

## Do czego służy

SZKIELET: dwa–cztery zdania: co narzędzie robi, na czym działa i co zwraca.

## Kiedy używać, a kiedy innego narzędzia

SZKIELET: tabela „Zadanie | Narzędzie” z wierszami dla tego narzędzia i dla narzędzi, z którymi bywa mylone.

## Polecenia i parametry

SZKIELET: sprawdź tabele z kodu, dopisz znaczenie wartości i zależności między parametrami.

Polecenie wybiera parametr `action` (domyślnie `check`).

### `check`

uruchamia testy z pokryciem i audyt zależności, potem wydaje werdykt

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `weakest` | integer | nie | Liczba plików o najniższym pokryciu w wyniku. Domyślnie 5 (show: 10). |
| `path` | string | nie | Katalog projektu; ścieżka względna liczona od katalogu roboczego. Domyślnie katalog roboczy. |
| `framework` | `auto`, `bun`, `vitest`, `jest`, `npm`, `pytest`, `go`, `cargo`, `custom` | nie | Framework testów; auto wykrywa go po plikach projektu. Domyślnie auto. |
| `targets` | array<string> | nie | Pliki, katalogi albo pakiety testów. Domyślnie cały projekt. |
| `coverage_file` | string | nie | Gotowy raport pokrycia (LCOV, Cobertura XML, profil Go) zamiast przebiegu testów. Domyślnie brak (testy są uruchamiane). |
| `baseline_file` | string | nie | Raport pokrycia punktu odniesienia dla kontroli regresji. Domyślnie najwyższe pokrycie wcześniejszych bramek sesji. |
| `critical` | array<string> | nie | Wzorce glob ścieżek krytycznych dodane do ścieżek polityki Operatora. Domyślnie brak. |
| `min_coverage` | number | nie | Próg pokrycia ogólnego w procentach, nie niższy niż w polityce. Domyślnie próg polityki (80). |
| `min_critical` | number | nie | Próg pokrycia ścieżek krytycznych w procentach, nie niższy niż w polityce. Domyślnie próg polityki (90). |
| `checks` | array<string> | nie | Kontrole do wykonania; pominięte są wykazane jako niesprawdzone. Domyślnie wszystkie. |
| `timeout_s` | integer | nie | Limit czasu procesu testów w sekundach, najwyżej limit Operatora. Domyślnie limit Operatora (1800). |

### `policy`

pokazuje obowiązujące progi polityki Operatora

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `weakest` | integer | nie | Liczba plików o najniższym pokryciu w wyniku. Domyślnie 5 (show: 10). |

### `show`

pokazuje zapisany werdykt z pełnym wykazem podatności

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `weakest` | integer | nie | Liczba plików o najniższym pokryciu w wyniku. Domyślnie 5 (show: 10). |
| `gate_id` | string | nie | Identyfikator bramki. Domyślnie ostatnia bramka sesji. |

## Przykłady

SZKIELET: co najmniej dwa przykłady: blok json z wejściem wywołania i blok text z wynikiem.

## Zasady działania

SZKIELET: praca w tle, doręczenie wyniku zdarzeniem, limit 1000 znaków i plik pełnego wyniku; dla narzędzia zmieniającego treść: podgląd, alarm, cofanie.

## Pułapki i typowe błędy

SZKIELET: typowe błędy z kodami (np. `invalid_argument`) i sposób naprawy.

## Narzędzia powiązane

SZKIELET: lista narzędzi z pola related pliku tool.json z jednym zdaniem o każdym.
