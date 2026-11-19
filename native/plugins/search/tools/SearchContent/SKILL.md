---
name: search-content
description: "SZKIELET: co narzędzie robi oraz frazy wyzwalające w cudzysłowach „…”."
license: "Plik LICENSE pluginu search"
metadata:
  tool: SearchContent
  plugin: search
  version: "1.1.0"
---

# SearchContent

## Do czego służy

SZKIELET: dwa–cztery zdania: co narzędzie robi, na czym działa i co zwraca.

## Kiedy używać, a kiedy innego narzędzia

SZKIELET: tabela „Zadanie | Narzędzie” z wierszami dla tego narzędzia i dla narzędzi, z którymi bywa mylone.

## Polecenia i parametry

SZKIELET: sprawdź tabele z kodu, dopisz znaczenie wartości i zależności między parametrami.

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `pattern` | string | nie | Wyrażenie regularne ripgrep do wyszukania; najwyżej 5000 znaków. Domyślnie brak (wymagany, gdy patterns jest pominięty). |
| `patterns` | array<string> | nie | Kilka wyrażeń w jednym wywołaniu; pierwszy wiersz podaje liczniki na wzorzec. Domyślnie brak. |
| `path` | string | nie | Plik lub katalog do przeszukania. Domyślnie katalog roboczy. |
| `paths` | array<string> | nie | Dodatkowe pliki i katalogi do przeszukania; najwyżej 200. Domyślnie brak. |
| `glob` | string | nie | Filtr nazw plików w składni glob (*.py); kilka filtrów rozdziela spacja. Domyślnie brak. |
| `type` | string | nie | Typ plików ripgrep (ts, py, rust, md). Domyślnie brak. |
| `output_mode` | `content`, `files_with_matches`, `count` | nie | Wynik: files_with_matches (pliki), content (wiersze) albo count (liczby). Domyślnie files_with_matches. |
| `-A` | integer | nie | Wiersze kontekstu po trafieniu, 0–100; tylko output_mode=content. Domyślnie wartość -C (0). |
| `-B` | integer | nie | Wiersze kontekstu przed trafieniem, 0–100; tylko output_mode=content. Domyślnie wartość -C (0). |
| `-C` | integer | nie | Wiersze kontekstu przed i po trafieniu, 0–100; tylko output_mode=content. Domyślnie 0. |
| `-i` | boolean | nie | Ignoruje wielkość liter. Domyślnie false. |
| `-n` | boolean | nie | Numeruje wiersze; tylko output_mode=content. Domyślnie true. |
| `multiline` | boolean | nie | Dopuszcza dopasowanie przez granice wierszy. Domyślnie false. |
| `head_limit` | integer | nie | Najwyższa liczba wierszy wyniku na stronie; 0 oznacza brak limitu. Domyślnie 1000. |
| `offset` | integer | nie | Liczba pominiętych wierszy wyniku. Domyślnie 0. |
| `cursor` | string | nie | Wartość cursor z pierwszego wiersza poprzedniego wyniku; zwraca kolejną stronę. Domyślnie brak. |
| `fixed_strings` | boolean | nie | Traktuje pattern jako tekst dosłowny. Domyślnie false. |
| `sort` | `path`, `mtime`, `rank` | nie | Kolejność plików: path, mtime (od najnowszych) albo rank (definicje i źródła przed testami, dokumentacją i plikami generowanymi). Domyślnie kolejność ripgrep. |
| `max_columns` | integer | nie | Najwyższa liczba znaków w wierszu wyniku; dłuższy wiersz jest obcinany. Domyślnie 500. |
| `max_count_per_file` | integer | nie | Najwyższa liczba trafień w jednym pliku; 0 oznacza brak limitu. Domyślnie 0. |
| `files_without_match` | boolean | nie | Zwraca pliki bez trafień. Domyślnie false. |
| `adaptive` | boolean | nie | Wartość true zwraca liczniki i pierwsze trafienia zamiast treści, gdy trafień jest więcej niż 50; false zawsze zwraca samą treść. Domyślnie liczniki przed treścią, gdy treść przekracza limit znaków. |
| `count_by` | `file`, `dir`, `ext` | nie | Liczniki grupowane według file, dir albo ext. Domyślnie brak. |
| `dedupe_lines` | boolean | nie | Zwija identyczne wiersze z liczbą wystąpień. Domyślnie false. |
| `only_matching` | boolean | nie | Zwraca same dopasowane fragmenty; tylko output_mode=content. Domyślnie false. |
| `trim` | boolean | nie | Usuwa białe znaki z początku i końca wierszy. Domyślnie false. |
| `enclosing` | boolean | nie | Dodaje nazwę obejmującej funkcji, metody albo klasy (wiersz ▸ nazwa); języki rozpoznawane przez strukturę plików. Domyślnie false. |
| `scope` | `code`, `comments`, `strings` | nie | Ogranicza trafienia do kodu, komentarzy albo napisów. Domyślnie brak. |
| `include_hidden` | boolean | nie | Przeszukuje także pliki i katalogi ukryte (nazwa z kropką). Domyślnie false. |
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
