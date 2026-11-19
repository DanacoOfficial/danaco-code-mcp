---
name: edit
description: "SZKIELET: co narzędzie robi oraz frazy wyzwalające w cudzysłowach „…”."
license: "Plik LICENSE pluginu files"
metadata:
  tool: Edit
  plugin: files
  version: "1.1.0"
---

# Edit

## Do czego służy

SZKIELET: dwa–cztery zdania: co narzędzie robi, na czym działa i co zwraca.

## Kiedy używać, a kiedy innego narzędzia

SZKIELET: tabela „Zadanie | Narzędzie” z wierszami dla tego narzędzia i dla narzędzi, z którymi bywa mylone.

## Polecenia i parametry

SZKIELET: sprawdź tabele z kodu, dopisz znaczenie wartości i zależności między parametrami.

Polecenie wybiera parametr `action` (domyślnie `edit`).

### `edit`

zmiana jednego pliku

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `verbosity` | `quiet`, `normal`, `verbose` | nie | Szczegółowość wyniku: quiet, normal albo verbose. Domyślnie normal. |
| `file_path` | string | nie | Ścieżka pliku do edycji. Domyślnie brak (wymagany w edit). |
| `old_string` | string | nie | Fragment do zastąpienia; pusty napis w nieistniejącym pliku tworzy plik. Dopasowanie pomija różnice wcięć, białych znaków i końców wierszy. Domyślnie brak. |
| `new_string` | string | nie | Tekst zastępczy; pusty napis usuwa fragment. Domyślnie brak. |
| `replace_all` | boolean | nie | Zastępuje wszystkie dopasowania old_string; wyklucza occurrence. Domyślnie false. |
| `occurrence` | integer | nie | Numer dopasowania do zastąpienia; wyklucza replace_all. Domyślnie brak. |
| `regex` | boolean | nie | Traktuje old_string jako wyrażenie regularne, a new_string może zawierać grupy ($1); wyklucza whitespace. Domyślnie false. |
| `expected_count` | integer | nie | Wymagana liczba dopasowań; inna liczba odrzuca zmianę. Domyślnie brak. |
| `line_range` | array<integer> | nie | Zakres wierszy [od, do] zastępowany przez new_string. Domyślnie brak. |
| `insert_after` | string | nie | Wiersz kotwicy, po którym wstawiany jest new_string. Domyślnie brak. |
| `insert_before` | string | nie | Wiersz kotwicy, przed którym wstawiany jest new_string. Domyślnie brak. |
| `at_line` | integer | nie | Numer wiersza: pozycja wstawienia albo zawężenie kotwicy. Domyślnie brak. |
| `in_lines` | array<integer> | nie | Zakres wierszy [od, do], w którym szukany jest old_string. Domyślnie cały plik albo granice target. |
| `whitespace` | `exact`, `trailing`, `indent`, `normalize` | nie | Tolerancja białych znaków: exact, trailing, indent albo normalize; styl pliku jest zachowany. Domyślnie normalize. |
| `on_missing` | `error`, `skip` | nie | Zachowanie przy braku dopasowania: error albo skip. Domyślnie error. |
| `target` | object | nie | Cel strukturalny zmiany: {symbol}, {key}, {section} albo {cell}; granice wyznacza narzędzie, a zmiana poza nimi wstrzymuje zapis alarmem. Domyślnie brak. |
| `scope` | `code`, `comments`, `strings`, `all` | nie | Strefy składni objęte zamianą: code, comments, strings albo all. Domyślnie code przy replace_all identyfikatora w pliku kodu, w pozostałych przypadkach all. |
| `whole_identifier` | boolean | nie | Dopasowuje wyłącznie cały identyfikator, bez części dłuższej nazwy. Domyślnie true przy replace_all identyfikatora, w pozostałych przypadkach false. |
| `edits` | array<object> | nie | Zmiany wykonywane transakcyjnie (wszystkie albo żadna); wyklucza pola pojedynczej zmiany. W poleceniu plan pozycja może wskazać własny file_path. Domyślnie brak. |
| `intended` | array<string> | nie | Elementy spoza celu wymienione w alarmie, potwierdzone jako zamierzone (ścieżka elementu albo plik::ścieżka). Domyślnie brak. |
| `validate` | `off`, `warn`, `reject` | nie | Kontrola składni po zapisie (JSON, YAML, TOML, XML, kod): off, warn albo reject (nowy błąd wycofuje zapis). Domyślnie reject. |
| `dry_run` | boolean | nie | Zwraca różnicę bez zapisu. Domyślnie false. |
| `expect_sha256` | string | nie | Oczekiwany sha256 pliku (8–64 znaki szesnastkowe); niezgodny odrzuca zmianę. Domyślnie brak. |
| `diff` | `none`, `stat`, `unified` | nie | Różnica w wyniku: none, stat albo unified. Domyślnie stat (unified przy dry_run=true). |
| `context_lines` | integer | nie | Liczba wierszy kontekstu różnicy unified, 0–50. Domyślnie 0 (3 przy dry_run=true). |
| `undo` | string | nie | Identyfikator operacji z wyniku (op-N) albo last; przywraca poprzednią treść tak jak narzędzie Undo. Domyślnie brak. |

### `plan`

podgląd zamiany masowej albo zmiany wielu plików, zwraca plan_id; każdy zmieniany plik wymaga wcześniejszego odczytu albo zgodnej sumy

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `verbosity` | `quiet`, `normal`, `verbose` | nie | Szczegółowość wyniku: quiet, normal albo verbose. Domyślnie normal. |
| `file_path` | string | nie | Ścieżka pliku do edycji. Domyślnie brak (wymagany w edit). |
| `old_string` | string | nie | Fragment do zastąpienia; pusty napis w nieistniejącym pliku tworzy plik. Dopasowanie pomija różnice wcięć, białych znaków i końców wierszy. Domyślnie brak. |
| `new_string` | string | nie | Tekst zastępczy; pusty napis usuwa fragment. Domyślnie brak. |
| `replace_all` | boolean | nie | Zastępuje wszystkie dopasowania old_string; wyklucza occurrence. Domyślnie false. |
| `occurrence` | integer | nie | Numer dopasowania do zastąpienia; wyklucza replace_all. Domyślnie brak. |
| `regex` | boolean | nie | Traktuje old_string jako wyrażenie regularne, a new_string może zawierać grupy ($1); wyklucza whitespace. Domyślnie false. |
| `expected_count` | integer | nie | Wymagana liczba dopasowań; inna liczba odrzuca zmianę. Domyślnie brak. |
| `line_range` | array<integer> | nie | Zakres wierszy [od, do] zastępowany przez new_string. Domyślnie brak. |
| `insert_after` | string | nie | Wiersz kotwicy, po którym wstawiany jest new_string. Domyślnie brak. |
| `insert_before` | string | nie | Wiersz kotwicy, przed którym wstawiany jest new_string. Domyślnie brak. |
| `at_line` | integer | nie | Numer wiersza: pozycja wstawienia albo zawężenie kotwicy. Domyślnie brak. |
| `in_lines` | array<integer> | nie | Zakres wierszy [od, do], w którym szukany jest old_string. Domyślnie cały plik albo granice target. |
| `whitespace` | `exact`, `trailing`, `indent`, `normalize` | nie | Tolerancja białych znaków: exact, trailing, indent albo normalize; styl pliku jest zachowany. Domyślnie normalize. |
| `on_missing` | `error`, `skip` | nie | Zachowanie przy braku dopasowania: error albo skip. Domyślnie error. |
| `target` | object | nie | Cel strukturalny zmiany: {symbol}, {key}, {section} albo {cell}; granice wyznacza narzędzie, a zmiana poza nimi wstrzymuje zapis alarmem. Domyślnie brak. |
| `scope` | `code`, `comments`, `strings`, `all` | nie | Strefy składni objęte zamianą: code, comments, strings albo all. Domyślnie code przy replace_all identyfikatora w pliku kodu, w pozostałych przypadkach all. |
| `whole_identifier` | boolean | nie | Dopasowuje wyłącznie cały identyfikator, bez części dłuższej nazwy. Domyślnie true przy replace_all identyfikatora, w pozostałych przypadkach false. |
| `edits` | array<object> | nie | Zmiany wykonywane transakcyjnie (wszystkie albo żadna); wyklucza pola pojedynczej zmiany. W poleceniu plan pozycja może wskazać własny file_path. Domyślnie brak. |
| `intended` | array<string> | nie | Elementy spoza celu wymienione w alarmie, potwierdzone jako zamierzone (ścieżka elementu albo plik::ścieżka). Domyślnie brak. |
| `validate` | `off`, `warn`, `reject` | nie | Kontrola składni po zapisie (JSON, YAML, TOML, XML, kod): off, warn albo reject (nowy błąd wycofuje zapis). Domyślnie reject. |
| `files` | array<string> | nie | Pliki objęte zmianą. Domyślnie brak. |
| `glob` | string | nie | Wzorzec nazw plików objętych zmianą (na przykład src/**/*.ts), względem path. Domyślnie brak. |
| `path` | string | nie | Katalog, względem którego rozwijany jest glob. Domyślnie katalog roboczy. |
| `expect_sha256` | string | nie | Oczekiwany sha256 pliku (8–64 znaki szesnastkowe); niezgodny odrzuca zmianę. Domyślnie brak. |
| `known` | object | nie | Sumy kontrolne zmienianych plików {ścieżka: początek sha256, 8–64 znaki}; zgodna suma zastępuje odczyt pliku narzędziem Read. Domyślnie brak. |

### `apply`

wykonanie planu z podglądu jedną transakcją

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `verbosity` | `quiet`, `normal`, `verbose` | nie | Szczegółowość wyniku: quiet, normal albo verbose. Domyślnie normal. |
| `plan_id` | string | tak | Identyfikator planu z podglądu (plan-N). Domyślnie brak (wymagany). |

## Przykłady

SZKIELET: co najmniej dwa przykłady: blok json z wejściem wywołania i blok text z wynikiem.

## Zasady działania

SZKIELET: praca w tle, doręczenie wyniku zdarzeniem, limit 1000 znaków i plik pełnego wyniku; dla narzędzia zmieniającego treść: podgląd, alarm, cofanie.

## Pułapki i typowe błędy

SZKIELET: typowe błędy z kodami (np. `invalid_argument`) i sposób naprawy.

## Narzędzia powiązane

SZKIELET: lista narzędzi z pola related pliku tool.json z jednym zdaniem o każdym.
