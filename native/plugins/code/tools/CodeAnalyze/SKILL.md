---
name: code-analyze
description: "SZKIELET: co narzędzie robi oraz frazy wyzwalające w cudzysłowach „…”."
license: "Plik LICENSE pluginu code"
metadata:
  tool: CodeAnalyze
  plugin: code
  version: "1.1.0"
---

# CodeAnalyze

## Do czego służy

SZKIELET: dwa–cztery zdania: co narzędzie robi, na czym działa i co zwraca.

## Kiedy używać, a kiedy innego narzędzia

SZKIELET: tabela „Zadanie | Narzędzie” z wierszami dla tego narzędzia i dla narzędzi, z którymi bywa mylone.

## Polecenia i parametry

SZKIELET: sprawdź tabele z kodu, dopisz znaczenie wartości i zależności między parametrami.

Polecenie wybiera parametr `action` (domyślnie `check`).

### `check`

uruchamia kontrole i zapisuje analizę z werdyktem

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `path` | string | nie | Katalog projektu; ścieżka względna liczona od katalogu roboczego. Domyślnie katalog roboczy. |
| `paths` | array<string> | nie | Pliki i katalogi objęte operacją, względem katalogu projektu. Domyślnie cały projekt. |
| `changed_only` | boolean | nie | Ogranicza zakres do plików zmienionych i nowych względem ostatniej rewizji git. Domyślnie false. |
| `checks` | array<string> | nie | Kontrole do wykonania. Domyślnie wszystkie. |
| `include_tests` | boolean | nie | Obejmuje pliki testów kontrolą duplikacji. Domyślnie false. |
| `complexity_max` | integer | nie | Próg złożoności cyklomatycznej funkcji, nie wyższy niż w polityce Operatora. Domyślnie próg polityki (15). |
| `fail_on` | `error`, `warning` | nie | Najniższa waga ustalenia dająca werdykt FAIL; polityka Operatora może wymusić warning. Domyślnie error. |
| `min_severity` | `error`, `warning`, `info` | nie | Najniższa waga pokazywanych ustaleń. Domyślnie warning. |
| `max_findings` | integer | nie | Liczba ustaleń w wyniku; pełny wykaz zostaje w rekordzie analizy. Domyślnie 15. |

### `show`

pokazuje ustalenia zapisanej analizy z filtrem i przesunięciem

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `path` | string | nie | Katalog projektu; ścieżka względna liczona od katalogu roboczego. Domyślnie katalog roboczy. |
| `analysis_id` | string | nie | Identyfikator analizy. Domyślnie ostatnia analiza sesji. |
| `check` | `lint`, `types`, `format`, `complexity`, `duplication` | nie | Rodzaj kontroli pokazywanych ustaleń. Domyślnie wszystkie. |
| `file` | string | nie | Fragment ścieżki pliku ustaleń. Domyślnie wszystkie pliki. |
| `offset` | integer | nie | Liczba pominiętych ustaleń od początku wykazu. Domyślnie 0. |
| `min_severity` | `error`, `warning`, `info` | nie | Najniższa waga pokazywanych ustaleń. Domyślnie warning. |
| `max_findings` | integer | nie | Liczba ustaleń w wyniku; pełny wykaz zostaje w rekordzie analizy. Domyślnie 15. |

### `format`

formatuje pliki narzędziem projektu: bez plan_id podgląd, z plan_id wykonanie

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `path` | string | nie | Katalog projektu; ścieżka względna liczona od katalogu roboczego. Domyślnie katalog roboczy. |
| `paths` | array<string> | nie | Pliki i katalogi objęte operacją, względem katalogu projektu. Domyślnie cały projekt. |
| `changed_only` | boolean | nie | Ogranicza zakres do plików zmienionych i nowych względem ostatniej rewizji git. Domyślnie false. |
| `plan_id` | string | nie | Identyfikator planu z podglądu; plan traci ważność po zmianie plików. Domyślnie brak (podgląd). |
| `sample_lines` | integer | nie | Liczba wierszy próbki różnic w podglądzie. Domyślnie 12. |

### `tools`

wykaz narzędzi analizy wykrytych w projekcie, bez uruchamiania

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `path` | string | nie | Katalog projektu; ścieżka względna liczona od katalogu roboczego. Domyślnie katalog roboczy. |
| `paths` | array<string> | nie | Pliki i katalogi objęte operacją, względem katalogu projektu. Domyślnie cały projekt. |
| `changed_only` | boolean | nie | Ogranicza zakres do plików zmienionych i nowych względem ostatniej rewizji git. Domyślnie false. |

## Przykłady

SZKIELET: co najmniej dwa przykłady: blok json z wejściem wywołania i blok text z wynikiem.

## Zasady działania

SZKIELET: praca w tle, doręczenie wyniku zdarzeniem, limit 1000 znaków i plik pełnego wyniku; dla narzędzia zmieniającego treść: podgląd, alarm, cofanie.

## Pułapki i typowe błędy

SZKIELET: typowe błędy z kodami (np. `invalid_argument`) i sposób naprawy.

## Narzędzia powiązane

SZKIELET: lista narzędzi z pola related pliku tool.json z jednym zdaniem o każdym.
