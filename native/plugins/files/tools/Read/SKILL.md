---
name: read
description: "SZKIELET: co narzędzie robi oraz frazy wyzwalające w cudzysłowach „…”."
license: "Plik LICENSE pluginu files"
metadata:
  tool: Read
  plugin: files
  version: "1.1.0"
---

# Read

## Do czego służy

SZKIELET: dwa–cztery zdania: co narzędzie robi, na czym działa i co zwraca.

## Kiedy używać, a kiedy innego narzędzia

SZKIELET: tabela „Zadanie | Narzędzie” z wierszami dla tego narzędzia i dla narzędzi, z którymi bywa mylone.

## Polecenia i parametry

SZKIELET: sprawdź tabele z kodu, dopisz znaczenie wartości i zależności między parametrami.

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `file_path` | string | nie | Ścieżka pliku do odczytu. Domyślnie brak (wymagany, gdy paths i targets są pominięte). |
| `offset` | integer | nie | Numer pierwszego wiersza; 0 oznacza 1. Domyślnie 1. |
| `limit` | integer | nie | Liczba wierszy do odczytu. Domyślnie 2000. |
| `ranges` | array<array> | nie | Przedziały wierszy [[od, do], ...]; najwyżej 50. Domyślnie brak. |
| `tail` | integer | nie | Liczba ostatnich wierszy pliku. Domyślnie brak. |
| `around` | object | nie | Okolice trafień {pattern: wyrażenie regularne, context: 0–100}. Domyślnie brak. |
| `symbol` | string | nie | Funkcja, klasa, metoda, typ albo zmienna do odczytu (Klasa.metoda); TypeScript, JavaScript, Python, Go, Rust, Java, C, C++ i pokrewne. Domyślnie brak. |
| `section` | string | nie | Sekcja Markdown wskazana nagłówkiem (Tytuł albo Tytuł > Podtytuł). Domyślnie brak. |
| `key` | string | nie | Klucz YAML, TOML albo JSON do odczytu z numerami wierszy (a.b[0].c). Domyślnie brak. |
| `cell` | integer albo string | nie | Komórka notebooka: indeks od 0 albo identyfikator. Domyślnie brak. |
| `json_path` | string | nie | Ścieżka w pliku JSON (a.b[0].c); wynik to wartość, nie wiersze pliku. Domyślnie brak. |
| `json_depth` | integer | nie | Głębokość podglądu JSON; 1 pokazuje klucze najwyższego poziomu. Domyślnie brak. |
| `paths` | array<string> | nie | Dodatkowe pliki do odczytu; razem z file_path najwyżej 20. Domyślnie brak. |
| `targets` | array<object> | nie | Cele odczytu [{file_path, ranges \| symbol \| section \| key \| offset, limit \| tail \| around \| cell \| json_path}]; najwyżej 20, limit znaków dzielony między cele. Domyślnie brak. |
| `pages` | string | nie | Strony PDF (3, 1-5 albo 2,5-7); najwyżej 20 stron. Domyślnie pierwsze 20 stron. |
| `pdf_mode` | `text`, `image` | nie | Tryb PDF: text albo image (strony jako obrazy PNG w katalogu sesji, najwyżej 3). Domyślnie text. |
| `syntax` | `outline`, `symbols` | nie | Wartość outline zwraca zarys pliku; symbols zwraca wyłącznie funkcje, metody, klasy i typy z numerami wierszy (bez treści). Domyślnie brak. |
| `outline_first` | boolean | nie | Zwraca zarys pliku zamiast treści, gdy wywołanie nie ma selektora. Domyślnie false. |
| `header_only` | boolean | nie | Zwraca tylko sha256, liczbę wierszy, rozmiar, czas zmiany, EOL i kodowanie. Domyślnie false. |
| `numbers` | boolean | nie | Dodaje numery wierszy i zwija serie pustych wierszy; false zwraca treść dosłowną. Domyślnie true. |
| `diff_since` | string | nie | Początek sha256 wcześniejszego odczytu albo last; wynik zawiera różnicę względem tego odczytu. Domyślnie brak. |
| `known` | object | nie | Znane sha256 plików {ścieżka: początek sha256, co najmniej 6 znaków}; plik zgodny daje wiersz = zamiast treści (odczyt wielu plików). Domyślnie brak. |
| `verbosity` | `quiet`, `normal`, `verbose` | nie | Szczegółowość wyniku: quiet, normal albo verbose. Domyślnie normal. |
| `format` | `text`, `json` | nie | Postać wyniku: text albo json. Domyślnie text. |
| `fields` | array<string> | nie | Nazwy pól wyniku w postaci json; reszta jest pomijana. Domyślnie wszystkie. |
| `unchanged_since` | string | nie | Etag poprzedniego wyniku; zgodny daje potwierdzenie bez treści. Domyślnie brak. |

## Przykłady

SZKIELET: co najmniej dwa przykłady: blok json z wejściem wywołania i blok text z wynikiem.

## Zasady działania

SZKIELET: praca w tle, doręczenie wyniku zdarzeniem, limit 1000 znaków i plik pełnego wyniku; dla narzędzia zmieniającego treść: podgląd, alarm, cofanie.

## Pułapki i typowe błędy

SZKIELET: typowe błędy z kodami (np. `invalid_argument`) i sposób naprawy.

## Narzędzia powiązane

SZKIELET: lista narzędzi z pola related pliku tool.json z jednym zdaniem o każdym.
