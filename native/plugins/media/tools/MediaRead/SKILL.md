---
name: media-read
description: "SZKIELET: co narzędzie robi oraz frazy wyzwalające w cudzysłowach „…”."
license: "Plik LICENSE pluginu media"
metadata:
  tool: MediaRead
  plugin: media
  version: "1.1.0"
---

# MediaRead

## Do czego służy

SZKIELET: dwa–cztery zdania: co narzędzie robi, na czym działa i co zwraca.

## Kiedy używać, a kiedy innego narzędzia

SZKIELET: tabela „Zadanie | Narzędzie” z wierszami dla tego narzędzia i dla narzędzi, z którymi bywa mylone.

## Polecenia i parametry

SZKIELET: sprawdź tabele z kodu, dopisz znaczenie wartości i zależności między parametrami.

Polecenie wybiera parametr `action` (wymagany).

### `ocr`

tekst z obrazu, skanu albo stron PDF z pewnością i położeniem wierszy

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `file_path` | string | tak | Ścieżka pliku do odczytu. Domyślnie brak (wymagany). |
| `cache` | boolean | nie | Zwraca wynik zapisany wcześniej dla tej samej treści pliku i tych samych parametrów. Domyślnie true. |
| `languages` | array<string> | nie | Języki rozpoznawania w kodach trzyliterowych, np. pol, eng. Domyślnie pol i eng. |
| `layout` | `auto`, `block`, `column`, `line`, `word`, `sparse` | nie | Układ treści: strona z podziałem samoczynnym, jeden blok, jedna kolumna, jeden wiersz, jedno słowo albo tekst rozproszony. Domyślnie auto. |
| `pages` | string | nie | Strony PDF numerowane od 1, np. 1-3,5. Domyślnie wszystkie strony do limitu Operatora. |
| `dpi` | integer | nie | Rozdzielczość rasteryzacji stron PDF. Domyślnie 200. |
| `min_confidence` | number | nie | Najniższa pewność wiersza w procentach; wiersze poniżej progu są pomijane. Domyślnie 0. |
| `text_layer` | `auto`, `never` | nie | Użycie warstwy tekstowej PDF zamiast rozpoznawania: auto albo never. Domyślnie auto. |

### `image`

opis obrazu: format, wymiary, metadane, tekst oraz opis od modelu sesji

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `file_path` | string | tak | Ścieżka pliku do odczytu. Domyślnie brak (wymagany). |
| `cache` | boolean | nie | Zwraca wynik zapisany wcześniej dla tej samej treści pliku i tych samych parametrów. Domyślnie true. |
| `ocr` | boolean | nie | Rozpoznaje tekst widoczny na obrazie albo na klatkach. Domyślnie true. |
| `describe` | boolean | nie | Przekazuje obraz modelowi sesji i dołącza jego opis. Domyślnie true. |
| `question` | string | nie | Pytanie do modelu sesji o zawartość obrazu. Domyślnie prośba o zwięzły opis. |

### `audio`

transkrypcja nagrania z sygnaturami czasu i rozpoznaniem języka

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `file_path` | string | tak | Ścieżka pliku do odczytu. Domyślnie brak (wymagany). |
| `cache` | boolean | nie | Zwraca wynik zapisany wcześniej dla tej samej treści pliku i tych samych parametrów. Domyślnie true. |
| `start_s` | number | nie | Początek zakresu w sekundach. Domyślnie 0. |
| `end_s` | number | nie | Koniec zakresu w sekundach; 0 oznacza koniec pliku. Domyślnie 0. |
| `timestamps` | `segment`, `none` | nie | Sygnatury czasu w wyniku: segment (początek każdego odcinka) albo none (sam tekst). Domyślnie segment. |

### `video`

metadane wideo, klatki kluczowe w zadanym odstępie, tekst z klatek i transkrypcja ścieżki dźwiękowej

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `file_path` | string | tak | Ścieżka pliku do odczytu. Domyślnie brak (wymagany). |
| `cache` | boolean | nie | Zwraca wynik zapisany wcześniej dla tej samej treści pliku i tych samych parametrów. Domyślnie true. |
| `start_s` | number | nie | Początek zakresu w sekundach. Domyślnie 0. |
| `end_s` | number | nie | Koniec zakresu w sekundach; 0 oznacza koniec pliku. Domyślnie 0. |
| `ocr` | boolean | nie | Rozpoznaje tekst widoczny na obrazie albo na klatkach. Domyślnie true. |
| `interval_s` | number | nie | Najmniejszy odstęp między klatkami kluczowymi w sekundach. Domyślnie 10. |
| `max_frames` | integer | nie | Najwyższa liczba zapisanych klatek, w granicach limitu Operatora. Domyślnie 12. |
| `transcribe` | boolean | nie | Transkrybuje ścieżkę dźwiękową. Domyślnie true. |

### `info`

typ pliku rozpoznany po treści i jego parametry

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `file_path` | string | tak | Ścieżka pliku do odczytu. Domyślnie brak (wymagany). |
| `cache` | boolean | nie | Zwraca wynik zapisany wcześniej dla tej samej treści pliku i tych samych parametrów. Domyślnie true. |

## Przykłady

SZKIELET: co najmniej dwa przykłady: blok json z wejściem wywołania i blok text z wynikiem.

## Zasady działania

SZKIELET: praca w tle, doręczenie wyniku zdarzeniem, limit 1000 znaków i plik pełnego wyniku; dla narzędzia zmieniającego treść: podgląd, alarm, cofanie.

## Pułapki i typowe błędy

SZKIELET: typowe błędy z kodami (np. `invalid_argument`) i sposób naprawy.

## Narzędzia powiązane

SZKIELET: lista narzędzi z pola related pliku tool.json z jednym zdaniem o każdym.
