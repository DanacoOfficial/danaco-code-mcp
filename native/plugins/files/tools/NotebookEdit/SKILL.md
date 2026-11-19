---
name: notebook-edit
description: "SZKIELET: co narzędzie robi oraz frazy wyzwalające w cudzysłowach „…”."
license: "Plik LICENSE pluginu files"
metadata:
  tool: NotebookEdit
  plugin: files
  version: "1.1.0"
---

# NotebookEdit

## Do czego służy

SZKIELET: dwa–cztery zdania: co narzędzie robi, na czym działa i co zwraca.

## Kiedy używać, a kiedy innego narzędzia

SZKIELET: tabela „Zadanie | Narzędzie” z wierszami dla tego narzędzia i dla narzędzi, z którymi bywa mylone.

## Polecenia i parametry

SZKIELET: sprawdź tabele z kodu, dopisz znaczenie wartości i zależności między parametrami.

Polecenie wybiera parametr `action` (wymagany).

### `read`

odczyt: zarys komórek albo pełne źródło wskazanych

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `file_path` | string | tak | Ścieżka pliku .ipynb. Domyślnie brak (wymagany poza apply). |
| `verbosity` | `quiet`, `normal`, `verbose` | nie | Szczegółowość wyniku: quiet, normal albo verbose. Domyślnie normal. |
| `cell_id` | string | nie | Identyfikator komórki (litery, cyfry, _ i -; do 64 znaków). Domyślnie brak. |
| `index` | integer | nie | Numer komórki od 0; dla insert pozycja nowej komórki. Domyślnie brak. |
| `find` | string | nie | Tekst wyszukiwany w komórkach: przy read filtr komórek, przy replace tekst zamieniany w źródłach na source. Domyślnie brak. |
| `index_range` | array<integer> | nie | Zakres numerów komórek [od, do]. Domyślnie wszystkie komórki. |
| `cell_ids` | array<string> | nie | Identyfikatory komórek. Domyślnie wszystkie komórki. |
| `view` | `full`, `outline` | nie | Widok odczytu: full albo outline (zarys). Domyślnie outline; full, gdy wskazano komórki albo find. |
| `outputs` | `none`, `summary`, `text`, `full` | nie | Wyjścia w odczycie pełnym: none, summary, text albo full. Domyślnie summary. |
| `scope` | `source`, `outputs` | nie | Miejsce wyszukiwania find: source albo outputs. Domyślnie source. |
| `source_max_chars` | integer | nie | Najwyższa liczba znaków źródła komórki w odczycie; 0 oznacza brak limitu. Domyślnie 2000. |
| `unchanged_since` | string | nie | Etag poprzedniego odczytu; zgodny daje odpowiedź bez treści. Domyślnie brak. |
| `format` | `text`, `json` | nie | Postać wyniku: text albo json. Domyślnie text. |

### `replace`

zmiana źródła komórki albo zamiana tekstu find w źródłach

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `file_path` | string | tak | Ścieżka pliku .ipynb. Domyślnie brak (wymagany poza apply). |
| `verbosity` | `quiet`, `normal`, `verbose` | nie | Szczegółowość wyniku: quiet, normal albo verbose. Domyślnie normal. |
| `cell_id` | string | nie | Identyfikator komórki (litery, cyfry, _ i -; do 64 znaków). Domyślnie brak. |
| `index` | integer | nie | Numer komórki od 0; dla insert pozycja nowej komórki. Domyślnie brak. |
| `cell_type` | `code`, `markdown`, `raw` | nie | Typ komórki: code, markdown albo raw. Domyślnie code przy insert. |
| `source` | string | tak | Nowa treść komórki; w zamianie z find tekst zastępczy. Domyślnie brak. |
| `find` | string | nie | Tekst wyszukiwany w komórkach: przy read filtr komórek, przy replace tekst zamieniany w źródłach na source. Domyślnie brak. |
| `reset_outputs` | boolean | nie | Czyści wyjścia i licznik wykonania zmienianej komórki kodu; bez tego pola wyjścia zostają. Domyślnie false. |
| `whole_identifier` | boolean | nie | Zamiana z find obejmuje wyłącznie cały identyfikator. Domyślnie true. |
| `expect_sha256` | string | nie | Oczekiwany sha256 pliku (8–64 znaki szesnastkowe); niezgodny odrzuca zmianę. Domyślnie brak. |
| `intended` | array<string> | nie | Elementy spoza celu wymienione w alarmie, potwierdzone jako zamierzone (ścieżka elementu albo plik::ścieżka). Domyślnie brak. |
| `validate` | `off`, `warn`, `reject` | nie | Kontrola składni po zapisie (JSON, YAML, TOML, XML, kod): off, warn albo reject (nowy błąd wycofuje zapis). Domyślnie reject. |
| `dry_run` | boolean | nie | Zwraca różnicę bez zapisu. Domyślnie false. |

### `insert`

nowa komórka po cell_id albo na pozycji index

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `file_path` | string | tak | Ścieżka pliku .ipynb. Domyślnie brak (wymagany poza apply). |
| `verbosity` | `quiet`, `normal`, `verbose` | nie | Szczegółowość wyniku: quiet, normal albo verbose. Domyślnie normal. |
| `cell_id` | string | nie | Identyfikator komórki (litery, cyfry, _ i -; do 64 znaków). Domyślnie brak. |
| `index` | integer | nie | Numer komórki od 0; dla insert pozycja nowej komórki. Domyślnie brak. |
| `cell_type` | `code`, `markdown`, `raw` | nie | Typ komórki: code, markdown albo raw. Domyślnie code przy insert. |
| `source` | string | nie | Nowa treść komórki; w zamianie z find tekst zastępczy. Domyślnie brak. |
| `expect_sha256` | string | nie | Oczekiwany sha256 pliku (8–64 znaki szesnastkowe); niezgodny odrzuca zmianę. Domyślnie brak. |
| `intended` | array<string> | nie | Elementy spoza celu wymienione w alarmie, potwierdzone jako zamierzone (ścieżka elementu albo plik::ścieżka). Domyślnie brak. |
| `validate` | `off`, `warn`, `reject` | nie | Kontrola składni po zapisie (JSON, YAML, TOML, XML, kod): off, warn albo reject (nowy błąd wycofuje zapis). Domyślnie reject. |
| `dry_run` | boolean | nie | Zwraca różnicę bez zapisu. Domyślnie false. |

### `delete`

usunięcie komórek, zwraca plan_id

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `file_path` | string | tak | Ścieżka pliku .ipynb. Domyślnie brak (wymagany poza apply). |
| `verbosity` | `quiet`, `normal`, `verbose` | nie | Szczegółowość wyniku: quiet, normal albo verbose. Domyślnie normal. |
| `cell_id` | string | nie | Identyfikator komórki (litery, cyfry, _ i -; do 64 znaków). Domyślnie brak. |
| `index` | integer | nie | Numer komórki od 0; dla insert pozycja nowej komórki. Domyślnie brak. |
| `cell_ids` | array<string> | nie | Identyfikatory komórek. Domyślnie wszystkie komórki. |
| `index_range` | array<integer> | nie | Zakres numerów komórek [od, do]. Domyślnie wszystkie komórki. |
| `expect_sha256` | string | nie | Oczekiwany sha256 pliku (8–64 znaki szesnastkowe); niezgodny odrzuca zmianę. Domyślnie brak. |
| `intended` | array<string> | nie | Elementy spoza celu wymienione w alarmie, potwierdzone jako zamierzone (ścieżka elementu albo plik::ścieżka). Domyślnie brak. |

### `move`

przeniesienie komórki na new_index

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `file_path` | string | tak | Ścieżka pliku .ipynb. Domyślnie brak (wymagany poza apply). |
| `verbosity` | `quiet`, `normal`, `verbose` | nie | Szczegółowość wyniku: quiet, normal albo verbose. Domyślnie normal. |
| `cell_id` | string | nie | Identyfikator komórki (litery, cyfry, _ i -; do 64 znaków). Domyślnie brak. |
| `index` | integer | nie | Numer komórki od 0; dla insert pozycja nowej komórki. Domyślnie brak. |
| `new_index` | integer | tak | Docelowa pozycja komórki dla move i copy. Domyślnie brak (copy wstawia po oryginale). |
| `expect_sha256` | string | nie | Oczekiwany sha256 pliku (8–64 znaki szesnastkowe); niezgodny odrzuca zmianę. Domyślnie brak. |
| `intended` | array<string> | nie | Elementy spoza celu wymienione w alarmie, potwierdzone jako zamierzone (ścieżka elementu albo plik::ścieżka). Domyślnie brak. |
| `validate` | `off`, `warn`, `reject` | nie | Kontrola składni po zapisie (JSON, YAML, TOML, XML, kod): off, warn albo reject (nowy błąd wycofuje zapis). Domyślnie reject. |
| `dry_run` | boolean | nie | Zwraca różnicę bez zapisu. Domyślnie false. |

### `copy`

kopia komórki po oryginale albo na new_index

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `file_path` | string | tak | Ścieżka pliku .ipynb. Domyślnie brak (wymagany poza apply). |
| `verbosity` | `quiet`, `normal`, `verbose` | nie | Szczegółowość wyniku: quiet, normal albo verbose. Domyślnie normal. |
| `cell_id` | string | nie | Identyfikator komórki (litery, cyfry, _ i -; do 64 znaków). Domyślnie brak. |
| `index` | integer | nie | Numer komórki od 0; dla insert pozycja nowej komórki. Domyślnie brak. |
| `new_index` | integer | nie | Docelowa pozycja komórki dla move i copy. Domyślnie brak (copy wstawia po oryginale). |
| `expect_sha256` | string | nie | Oczekiwany sha256 pliku (8–64 znaki szesnastkowe); niezgodny odrzuca zmianę. Domyślnie brak. |
| `intended` | array<string> | nie | Elementy spoza celu wymienione w alarmie, potwierdzone jako zamierzone (ścieżka elementu albo plik::ścieżka). Domyślnie brak. |
| `validate` | `off`, `warn`, `reject` | nie | Kontrola składni po zapisie (JSON, YAML, TOML, XML, kod): off, warn albo reject (nowy błąd wycofuje zapis). Domyślnie reject. |
| `dry_run` | boolean | nie | Zwraca różnicę bez zapisu. Domyślnie false. |

### `clear_outputs`

czyszczenie wyjść komórki; bez wskazania komórki wszystkich, wtedy zwraca plan_id

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `file_path` | string | tak | Ścieżka pliku .ipynb. Domyślnie brak (wymagany poza apply). |
| `verbosity` | `quiet`, `normal`, `verbose` | nie | Szczegółowość wyniku: quiet, normal albo verbose. Domyślnie normal. |
| `cell_id` | string | nie | Identyfikator komórki (litery, cyfry, _ i -; do 64 znaków). Domyślnie brak. |
| `index` | integer | nie | Numer komórki od 0; dla insert pozycja nowej komórki. Domyślnie brak. |
| `expect_sha256` | string | nie | Oczekiwany sha256 pliku (8–64 znaki szesnastkowe); niezgodny odrzuca zmianę. Domyślnie brak. |
| `intended` | array<string> | nie | Elementy spoza celu wymienione w alarmie, potwierdzone jako zamierzone (ścieżka elementu albo plik::ścieżka). Domyślnie brak. |
| `validate` | `off`, `warn`, `reject` | nie | Kontrola składni po zapisie (JSON, YAML, TOML, XML, kod): off, warn albo reject (nowy błąd wycofuje zapis). Domyślnie reject. |
| `dry_run` | boolean | nie | Zwraca różnicę bez zapisu. Domyślnie false. |

### `normalize`

nadanie brakujących identyfikatorów i pól nbformat 4

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `file_path` | string | tak | Ścieżka pliku .ipynb. Domyślnie brak (wymagany poza apply). |
| `verbosity` | `quiet`, `normal`, `verbose` | nie | Szczegółowość wyniku: quiet, normal albo verbose. Domyślnie normal. |
| `expect_sha256` | string | nie | Oczekiwany sha256 pliku (8–64 znaki szesnastkowe); niezgodny odrzuca zmianę. Domyślnie brak. |
| `intended` | array<string> | nie | Elementy spoza celu wymienione w alarmie, potwierdzone jako zamierzone (ścieżka elementu albo plik::ścieżka). Domyślnie brak. |
| `validate` | `off`, `warn`, `reject` | nie | Kontrola składni po zapisie (JSON, YAML, TOML, XML, kod): off, warn albo reject (nowy błąd wycofuje zapis). Domyślnie reject. |
| `dry_run` | boolean | nie | Zwraca różnicę bez zapisu. Domyślnie false. |

### `export`

eksport do skryptu py albo md w katalogu sesji

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `file_path` | string | tak | Ścieżka pliku .ipynb. Domyślnie brak (wymagany poza apply). |
| `verbosity` | `quiet`, `normal`, `verbose` | nie | Szczegółowość wyniku: quiet, normal albo verbose. Domyślnie normal. |
| `export_format` | `py`, `md` | nie | Format eksportu: py albo md. Domyślnie py. |

### `ops`

lista operacji w jednym zapisie, zwraca plan_id

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `file_path` | string | tak | Ścieżka pliku .ipynb. Domyślnie brak (wymagany poza apply). |
| `verbosity` | `quiet`, `normal`, `verbose` | nie | Szczegółowość wyniku: quiet, normal albo verbose. Domyślnie normal. |
| `ops` | array<object> | tak | Operacje wykonywane kolejno w jednym zapisie, gdy action=ops. Domyślnie brak (wymagany). |
| `expect_sha256` | string | nie | Oczekiwany sha256 pliku (8–64 znaki szesnastkowe); niezgodny odrzuca zmianę. Domyślnie brak. |
| `intended` | array<string> | nie | Elementy spoza celu wymienione w alarmie, potwierdzone jako zamierzone (ścieżka elementu albo plik::ścieżka). Domyślnie brak. |
| `validate` | `off`, `warn`, `reject` | nie | Kontrola składni po zapisie (JSON, YAML, TOML, XML, kod): off, warn albo reject (nowy błąd wycofuje zapis). Domyślnie reject. |

### `apply`

wykonanie planu z podglądu

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `file_path` | string | nie | Ścieżka pliku .ipynb. Domyślnie brak (wymagany poza apply). |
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
