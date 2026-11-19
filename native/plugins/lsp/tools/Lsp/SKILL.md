---
name: lsp
description: "SZKIELET: co narzędzie robi oraz frazy wyzwalające w cudzysłowach „…”."
license: "Plik LICENSE pluginu lsp"
metadata:
  tool: Lsp
  plugin: lsp
  version: "1.1.0"
---

# Lsp

## Do czego służy

SZKIELET: dwa–cztery zdania: co narzędzie robi, na czym działa i co zwraca.

## Kiedy używać, a kiedy innego narzędzia

SZKIELET: tabela „Zadanie | Narzędzie” z wierszami dla tego narzędzia i dla narzędzi, z którymi bywa mylone.

## Polecenia i parametry

SZKIELET: sprawdź tabele z kodu, dopisz znaczenie wartości i zależności między parametrami.

Polecenie wybiera parametr `operation` (wymagany).

### `definition`

definicja symbolu pod pozycją

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `language` | `python`, `typescript`, `javascript`, `go`, `rust`, `c`, `cpp`, `java`, `csharp`, `php`, `kotlin`, `swift` | nie | Język wymuszony zamiast wykrytego po rozszerzeniu. Domyślnie wykrywany. |
| `root` | string | nie | Korzeń projektu. Domyślnie najbliższy katalog ze znacznikiem projektu. |
| `limit` | integer | nie | Najwyżej tyle pozycji w wyniku. Domyślnie 100. |
| `timeout_s` | number | nie | Limit pracy serwera języka w sekundach; po limicie wynik pochodzi z analizy lokalnej, a serwer rozgrzewa się dalej. Domyślnie 20. |
| `verbosity` | `quiet`, `normal`, `verbose` | nie | Szczegółowość: quiet (podsumowanie i liczniki), normal, verbose (pełna treść). Domyślnie normal. |
| `format` | `text`, `json` | nie | Postać wyniku: text albo json. Domyślnie text. |
| `fields` | array<string> | nie | Nazwy pól pozycji wyniku do zwrócenia (np. path, line); reszta pomijana. Domyślnie wszystkie. |
| `file` | string | nie | Plik kodu; ścieżka względna liczona od katalogu roboczego. Domyślnie brak. |
| `line` | integer | nie | Wiersz od 1. Domyślnie 1. |
| `column` | integer | nie | Kolumna od 1. Domyślnie pierwszy identyfikator wiersza. |
| `symbol` | string | nie | Nazwa symbolu albo Kontener.nazwa zamiast line i column; pozycję definicji wyznacza narzędzie (w pliku file albo w indeksie korzenia). Domyślnie brak. |

### `references`

odwołania pogrupowane według pliku z podziałem na definicję, import, użycie i test

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `language` | `python`, `typescript`, `javascript`, `go`, `rust`, `c`, `cpp`, `java`, `csharp`, `php`, `kotlin`, `swift` | nie | Język wymuszony zamiast wykrytego po rozszerzeniu. Domyślnie wykrywany. |
| `root` | string | nie | Korzeń projektu. Domyślnie najbliższy katalog ze znacznikiem projektu. |
| `limit` | integer | nie | Najwyżej tyle pozycji w wyniku. Domyślnie 100. |
| `timeout_s` | number | nie | Limit pracy serwera języka w sekundach; po limicie wynik pochodzi z analizy lokalnej, a serwer rozgrzewa się dalej. Domyślnie 20. |
| `verbosity` | `quiet`, `normal`, `verbose` | nie | Szczegółowość: quiet (podsumowanie i liczniki), normal, verbose (pełna treść). Domyślnie normal. |
| `format` | `text`, `json` | nie | Postać wyniku: text albo json. Domyślnie text. |
| `fields` | array<string> | nie | Nazwy pól pozycji wyniku do zwrócenia (np. path, line); reszta pomijana. Domyślnie wszystkie. |
| `file` | string | nie | Plik kodu; ścieżka względna liczona od katalogu roboczego. Domyślnie brak. |
| `line` | integer | nie | Wiersz od 1. Domyślnie 1. |
| `column` | integer | nie | Kolumna od 1. Domyślnie pierwszy identyfikator wiersza. |
| `symbol` | string | nie | Nazwa symbolu albo Kontener.nazwa zamiast line i column; pozycję definicji wyznacza narzędzie (w pliku file albo w indeksie korzenia). Domyślnie brak. |
| `include_declaration` | boolean | nie | Odwołania razem z deklaracją. Domyślnie true. |

### `hover`

sygnatura i pierwsze zdanie dokumentacji

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `language` | `python`, `typescript`, `javascript`, `go`, `rust`, `c`, `cpp`, `java`, `csharp`, `php`, `kotlin`, `swift` | nie | Język wymuszony zamiast wykrytego po rozszerzeniu. Domyślnie wykrywany. |
| `root` | string | nie | Korzeń projektu. Domyślnie najbliższy katalog ze znacznikiem projektu. |
| `limit` | integer | nie | Najwyżej tyle pozycji w wyniku. Domyślnie 100. |
| `timeout_s` | number | nie | Limit pracy serwera języka w sekundach; po limicie wynik pochodzi z analizy lokalnej, a serwer rozgrzewa się dalej. Domyślnie 20. |
| `verbosity` | `quiet`, `normal`, `verbose` | nie | Szczegółowość: quiet (podsumowanie i liczniki), normal, verbose (pełna treść). Domyślnie normal. |
| `format` | `text`, `json` | nie | Postać wyniku: text albo json. Domyślnie text. |
| `fields` | array<string> | nie | Nazwy pól pozycji wyniku do zwrócenia (np. path, line); reszta pomijana. Domyślnie wszystkie. |
| `file` | string | nie | Plik kodu; ścieżka względna liczona od katalogu roboczego. Domyślnie brak. |
| `line` | integer | nie | Wiersz od 1. Domyślnie 1. |
| `column` | integer | nie | Kolumna od 1. Domyślnie pierwszy identyfikator wiersza. |
| `symbol` | string | nie | Nazwa symbolu albo Kontener.nazwa zamiast line i column; pozycję definicji wyznacza narzędzie (w pliku file albo w indeksie korzenia). Domyślnie brak. |

### `document_symbols`

symbole pliku

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `language` | `python`, `typescript`, `javascript`, `go`, `rust`, `c`, `cpp`, `java`, `csharp`, `php`, `kotlin`, `swift` | nie | Język wymuszony zamiast wykrytego po rozszerzeniu. Domyślnie wykrywany. |
| `root` | string | nie | Korzeń projektu. Domyślnie najbliższy katalog ze znacznikiem projektu. |
| `limit` | integer | nie | Najwyżej tyle pozycji w wyniku. Domyślnie 100. |
| `timeout_s` | number | nie | Limit pracy serwera języka w sekundach; po limicie wynik pochodzi z analizy lokalnej, a serwer rozgrzewa się dalej. Domyślnie 20. |
| `verbosity` | `quiet`, `normal`, `verbose` | nie | Szczegółowość: quiet (podsumowanie i liczniki), normal, verbose (pełna treść). Domyślnie normal. |
| `format` | `text`, `json` | nie | Postać wyniku: text albo json. Domyślnie text. |
| `fields` | array<string> | nie | Nazwy pól pozycji wyniku do zwrócenia (np. path, line); reszta pomijana. Domyślnie wszystkie. |
| `file` | string | tak | Plik kodu; ścieżka względna liczona od katalogu roboczego. Domyślnie brak. |

### `workspace_symbols`

symbole projektu po fragmencie nazwy

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `language` | `python`, `typescript`, `javascript`, `go`, `rust`, `c`, `cpp`, `java`, `csharp`, `php`, `kotlin`, `swift` | nie | Język wymuszony zamiast wykrytego po rozszerzeniu. Domyślnie wykrywany. |
| `root` | string | nie | Korzeń projektu. Domyślnie najbliższy katalog ze znacznikiem projektu. |
| `limit` | integer | nie | Najwyżej tyle pozycji w wyniku. Domyślnie 100. |
| `timeout_s` | number | nie | Limit pracy serwera języka w sekundach; po limicie wynik pochodzi z analizy lokalnej, a serwer rozgrzewa się dalej. Domyślnie 20. |
| `verbosity` | `quiet`, `normal`, `verbose` | nie | Szczegółowość: quiet (podsumowanie i liczniki), normal, verbose (pełna treść). Domyślnie normal. |
| `format` | `text`, `json` | nie | Postać wyniku: text albo json. Domyślnie text. |
| `fields` | array<string> | nie | Nazwy pól pozycji wyniku do zwrócenia (np. path, line); reszta pomijana. Domyślnie wszystkie. |
| `file` | string | nie | Plik kodu; ścieżka względna liczona od katalogu roboczego. Domyślnie brak. |
| `query` | string | tak | Fragment nazwy symbolu. Domyślnie brak (wymagany). |

### `diagnostics`

diagnostyka jednego albo wielu plików, posortowana według wagi

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `language` | `python`, `typescript`, `javascript`, `go`, `rust`, `c`, `cpp`, `java`, `csharp`, `php`, `kotlin`, `swift` | nie | Język wymuszony zamiast wykrytego po rozszerzeniu. Domyślnie wykrywany. |
| `root` | string | nie | Korzeń projektu. Domyślnie najbliższy katalog ze znacznikiem projektu. |
| `limit` | integer | nie | Najwyżej tyle pozycji w wyniku. Domyślnie 100. |
| `timeout_s` | number | nie | Limit pracy serwera języka w sekundach; po limicie wynik pochodzi z analizy lokalnej, a serwer rozgrzewa się dalej. Domyślnie 20. |
| `verbosity` | `quiet`, `normal`, `verbose` | nie | Szczegółowość: quiet (podsumowanie i liczniki), normal, verbose (pełna treść). Domyślnie normal. |
| `format` | `text`, `json` | nie | Postać wyniku: text albo json. Domyślnie text. |
| `fields` | array<string> | nie | Nazwy pól pozycji wyniku do zwrócenia (np. path, line); reszta pomijana. Domyślnie wszystkie. |
| `file` | string | nie | Plik kodu; ścieżka względna liczona od katalogu roboczego. Domyślnie brak. |
| `files` | array<string> | nie | Dodatkowe pliki do sprawdzenia jednym wywołaniem. Domyślnie brak. |
| `changed` | boolean | nie | Dołącza pliki zmienione w sesji według dziennika operacji. Domyślnie false. |
| `severity` | `error`, `warning`, `info`, `hint` | nie | Najniższa waga w wyniku: error, warning, info albo hint. Domyślnie hint (wszystkie). |

### `rename`

podgląd zmiany nazwy symbolu z kontrolą kompletności; niczego nie zapisuje (zapis wykonuje CodeRename)

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `language` | `python`, `typescript`, `javascript`, `go`, `rust`, `c`, `cpp`, `java`, `csharp`, `php`, `kotlin`, `swift` | nie | Język wymuszony zamiast wykrytego po rozszerzeniu. Domyślnie wykrywany. |
| `root` | string | nie | Korzeń projektu. Domyślnie najbliższy katalog ze znacznikiem projektu. |
| `limit` | integer | nie | Najwyżej tyle pozycji w wyniku. Domyślnie 100. |
| `timeout_s` | number | nie | Limit pracy serwera języka w sekundach; po limicie wynik pochodzi z analizy lokalnej, a serwer rozgrzewa się dalej. Domyślnie 20. |
| `verbosity` | `quiet`, `normal`, `verbose` | nie | Szczegółowość: quiet (podsumowanie i liczniki), normal, verbose (pełna treść). Domyślnie normal. |
| `format` | `text`, `json` | nie | Postać wyniku: text albo json. Domyślnie text. |
| `fields` | array<string> | nie | Nazwy pól pozycji wyniku do zwrócenia (np. path, line); reszta pomijana. Domyślnie wszystkie. |
| `file` | string | nie | Plik kodu; ścieżka względna liczona od katalogu roboczego. Domyślnie brak. |
| `line` | integer | nie | Wiersz od 1. Domyślnie 1. |
| `column` | integer | nie | Kolumna od 1. Domyślnie pierwszy identyfikator wiersza. |
| `symbol` | string | nie | Nazwa symbolu albo Kontener.nazwa zamiast line i column; pozycję definicji wyznacza narzędzie (w pliku file albo w indeksie korzenia). Domyślnie brak. |
| `new_name` | string | tak | Nowa nazwa symbolu. Domyślnie brak (wymagany). |

### `implementations`

implementacje interfejsu albo typy pochodne

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `language` | `python`, `typescript`, `javascript`, `go`, `rust`, `c`, `cpp`, `java`, `csharp`, `php`, `kotlin`, `swift` | nie | Język wymuszony zamiast wykrytego po rozszerzeniu. Domyślnie wykrywany. |
| `root` | string | nie | Korzeń projektu. Domyślnie najbliższy katalog ze znacznikiem projektu. |
| `limit` | integer | nie | Najwyżej tyle pozycji w wyniku. Domyślnie 100. |
| `timeout_s` | number | nie | Limit pracy serwera języka w sekundach; po limicie wynik pochodzi z analizy lokalnej, a serwer rozgrzewa się dalej. Domyślnie 20. |
| `verbosity` | `quiet`, `normal`, `verbose` | nie | Szczegółowość: quiet (podsumowanie i liczniki), normal, verbose (pełna treść). Domyślnie normal. |
| `format` | `text`, `json` | nie | Postać wyniku: text albo json. Domyślnie text. |
| `fields` | array<string> | nie | Nazwy pól pozycji wyniku do zwrócenia (np. path, line); reszta pomijana. Domyślnie wszystkie. |
| `file` | string | nie | Plik kodu; ścieżka względna liczona od katalogu roboczego. Domyślnie brak. |
| `line` | integer | nie | Wiersz od 1. Domyślnie 1. |
| `column` | integer | nie | Kolumna od 1. Domyślnie pierwszy identyfikator wiersza. |
| `symbol` | string | nie | Nazwa symbolu albo Kontener.nazwa zamiast line i column; pozycję definicji wyznacza narzędzie (w pliku file albo w indeksie korzenia). Domyślnie brak. |

### `type_definition`

definicja typu symbolu (wymaga serwera języka)

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `language` | `python`, `typescript`, `javascript`, `go`, `rust`, `c`, `cpp`, `java`, `csharp`, `php`, `kotlin`, `swift` | nie | Język wymuszony zamiast wykrytego po rozszerzeniu. Domyślnie wykrywany. |
| `root` | string | nie | Korzeń projektu. Domyślnie najbliższy katalog ze znacznikiem projektu. |
| `limit` | integer | nie | Najwyżej tyle pozycji w wyniku. Domyślnie 100. |
| `timeout_s` | number | nie | Limit pracy serwera języka w sekundach; po limicie wynik pochodzi z analizy lokalnej, a serwer rozgrzewa się dalej. Domyślnie 20. |
| `verbosity` | `quiet`, `normal`, `verbose` | nie | Szczegółowość: quiet (podsumowanie i liczniki), normal, verbose (pełna treść). Domyślnie normal. |
| `format` | `text`, `json` | nie | Postać wyniku: text albo json. Domyślnie text. |
| `fields` | array<string> | nie | Nazwy pól pozycji wyniku do zwrócenia (np. path, line); reszta pomijana. Domyślnie wszystkie. |
| `file` | string | nie | Plik kodu; ścieżka względna liczona od katalogu roboczego. Domyślnie brak. |
| `line` | integer | nie | Wiersz od 1. Domyślnie 1. |
| `column` | integer | nie | Kolumna od 1. Domyślnie pierwszy identyfikator wiersza. |
| `symbol` | string | nie | Nazwa symbolu albo Kontener.nazwa zamiast line i column; pozycję definicji wyznacza narzędzie (w pliku file albo w indeksie korzenia). Domyślnie brak. |

### `call_hierarchy`

wołający i wołani funkcji

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `language` | `python`, `typescript`, `javascript`, `go`, `rust`, `c`, `cpp`, `java`, `csharp`, `php`, `kotlin`, `swift` | nie | Język wymuszony zamiast wykrytego po rozszerzeniu. Domyślnie wykrywany. |
| `root` | string | nie | Korzeń projektu. Domyślnie najbliższy katalog ze znacznikiem projektu. |
| `limit` | integer | nie | Najwyżej tyle pozycji w wyniku. Domyślnie 100. |
| `timeout_s` | number | nie | Limit pracy serwera języka w sekundach; po limicie wynik pochodzi z analizy lokalnej, a serwer rozgrzewa się dalej. Domyślnie 20. |
| `verbosity` | `quiet`, `normal`, `verbose` | nie | Szczegółowość: quiet (podsumowanie i liczniki), normal, verbose (pełna treść). Domyślnie normal. |
| `format` | `text`, `json` | nie | Postać wyniku: text albo json. Domyślnie text. |
| `fields` | array<string> | nie | Nazwy pól pozycji wyniku do zwrócenia (np. path, line); reszta pomijana. Domyślnie wszystkie. |
| `file` | string | nie | Plik kodu; ścieżka względna liczona od katalogu roboczego. Domyślnie brak. |
| `line` | integer | nie | Wiersz od 1. Domyślnie 1. |
| `column` | integer | nie | Kolumna od 1. Domyślnie pierwszy identyfikator wiersza. |
| `symbol` | string | nie | Nazwa symbolu albo Kontener.nazwa zamiast line i column; pozycję definicji wyznacza narzędzie (w pliku file albo w indeksie korzenia). Domyślnie brak. |
| `direction` | `incoming`, `outgoing`, `both` | nie | Kierunek: incoming (wołający), outgoing (wołani) albo both. Domyślnie both. |

### `code_actions`

akcje kodu serwera języka dla zakresu wierszy (wykaz bez wykonania)

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `language` | `python`, `typescript`, `javascript`, `go`, `rust`, `c`, `cpp`, `java`, `csharp`, `php`, `kotlin`, `swift` | nie | Język wymuszony zamiast wykrytego po rozszerzeniu. Domyślnie wykrywany. |
| `root` | string | nie | Korzeń projektu. Domyślnie najbliższy katalog ze znacznikiem projektu. |
| `limit` | integer | nie | Najwyżej tyle pozycji w wyniku. Domyślnie 100. |
| `timeout_s` | number | nie | Limit pracy serwera języka w sekundach; po limicie wynik pochodzi z analizy lokalnej, a serwer rozgrzewa się dalej. Domyślnie 20. |
| `verbosity` | `quiet`, `normal`, `verbose` | nie | Szczegółowość: quiet (podsumowanie i liczniki), normal, verbose (pełna treść). Domyślnie normal. |
| `format` | `text`, `json` | nie | Postać wyniku: text albo json. Domyślnie text. |
| `fields` | array<string> | nie | Nazwy pól pozycji wyniku do zwrócenia (np. path, line); reszta pomijana. Domyślnie wszystkie. |
| `file` | string | nie | Plik kodu; ścieżka względna liczona od katalogu roboczego. Domyślnie brak. |
| `line` | integer | nie | Wiersz od 1. Domyślnie 1. |
| `column` | integer | nie | Kolumna od 1. Domyślnie pierwszy identyfikator wiersza. |
| `symbol` | string | nie | Nazwa symbolu albo Kontener.nazwa zamiast line i column; pozycję definicji wyznacza narzędzie (w pliku file albo w indeksie korzenia). Domyślnie brak. |
| `end_line` | integer | nie | Ostatni wiersz zakresu. Domyślnie wiersz z line. |

### `servers`

stan puli serwerów języka i serwery dostępne na hoście

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `language` | `python`, `typescript`, `javascript`, `go`, `rust`, `c`, `cpp`, `java`, `csharp`, `php`, `kotlin`, `swift` | nie | Język wymuszony zamiast wykrytego po rozszerzeniu. Domyślnie wykrywany. |
| `root` | string | nie | Korzeń projektu. Domyślnie najbliższy katalog ze znacznikiem projektu. |
| `limit` | integer | nie | Najwyżej tyle pozycji w wyniku. Domyślnie 100. |
| `timeout_s` | number | nie | Limit pracy serwera języka w sekundach; po limicie wynik pochodzi z analizy lokalnej, a serwer rozgrzewa się dalej. Domyślnie 20. |
| `verbosity` | `quiet`, `normal`, `verbose` | nie | Szczegółowość: quiet (podsumowanie i liczniki), normal, verbose (pełna treść). Domyślnie normal. |
| `format` | `text`, `json` | nie | Postać wyniku: text albo json. Domyślnie text. |
| `fields` | array<string> | nie | Nazwy pól pozycji wyniku do zwrócenia (np. path, line); reszta pomijana. Domyślnie wszystkie. |

## Przykłady

SZKIELET: co najmniej dwa przykłady: blok json z wejściem wywołania i blok text z wynikiem.

## Zasady działania

SZKIELET: praca w tle, doręczenie wyniku zdarzeniem, limit 1000 znaków i plik pełnego wyniku; dla narzędzia zmieniającego treść: podgląd, alarm, cofanie.

## Pułapki i typowe błędy

SZKIELET: typowe błędy z kodami (np. `invalid_argument`) i sposób naprawy.

## Narzędzia powiązane

SZKIELET: lista narzędzi z pola related pliku tool.json z jednym zdaniem o każdym.
