---
name: fetch
description: "SZKIELET: co narzędzie robi oraz frazy wyzwalające w cudzysłowach „…”."
license: "Plik LICENSE pluginu web"
metadata:
  tool: Fetch
  plugin: web
  version: "1.1.0"
---

# Fetch

## Do czego służy

SZKIELET: dwa–cztery zdania: co narzędzie robi, na czym działa i co zwraca.

## Kiedy używać, a kiedy innego narzędzia

SZKIELET: tabela „Zadanie | Narzędzie” z wierszami dla tego narzędzia i dla narzędzi, z którymi bywa mylone.

## Polecenia i parametry

SZKIELET: sprawdź tabele z kodu, dopisz znaczenie wartości i zależności między parametrami.

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `url` | string | nie | Adres http lub https do pobrania; adres bez schematu dostaje https://. Domyślnie brak (wymagany, gdy urls jest pominięte). |
| `urls` | array<string> | nie | Adresy pobierane równolegle w jednym wyniku (razem z url najwyżej 10); limit znaków dzieli się między adresy. Domyślnie brak. |
| `query` | string | nie | Zapytanie tekstowe; wynik zawiera tylko najtrafniejsze akapity strony z nagłówkami ich sekcji. Domyślnie brak. |
| `query_limit` | integer | nie | Liczba akapitów wybieranych przez query. Domyślnie 5. |
| `method` | `GET`, `HEAD` | nie | Metoda: GET albo HEAD (HEAD wymaga result_format headers lub meta). Domyślnie GET. |
| `result_format` | `markdown`, `text`, `raw`, `headers`, `links`, `headings`, `meta`, `tables` | nie | Postać wyniku: markdown, text, raw, headers, links, headings, meta albo tables. Domyślnie markdown (headers dla HEAD). |
| `table` | integer | nie | Numer tabeli (od 1) przy result_format=tables. Domyślnie wszystkie. |
| `main_only` | boolean | nie | Zwraca tylko treść główną: bez nawigacji, stopek, banerów zgody, bloków powiązanych i skryptów. Domyślnie true. |
| `links` | `inline`, `list`, `none` | nie | Odnośniki: inline (w tekście; przy query jako przypisy numerowane), list (przypisy) albo none (usunięte). Domyślnie inline. |
| `images` | `drop`, `alt` | nie | Obrazy: drop (pominięte) albo alt (tekst alternatywny). Domyślnie alt. |
| `section` | string | nie | Tekst nagłówka sekcji do zwrócenia; reszta strony jest pomijana. Domyślnie cała strona. |
| `find` | string | nie | Wyrażenie regularne (do 300 znaków); wynik zawiera tylko pasujące akapity z kontekstem. Domyślnie brak. |
| `find_context` | integer | nie | Liczba akapitów kontekstu wokół trafienia find. Domyślnie 1. |
| `json_path` | string | nie | Wycinek treści JSON (items[0].name albo data[*].id). Domyślnie cała treść. |
| `outline_first` | boolean | nie | true zawsze zwraca zarys strony, false zawsze treść. Domyślnie zarys tylko wtedy, gdy treść przekracza limit znaków. |
| `offset` | integer | nie | Początek fragmentu wyniku w znakach; dalszy ciąg treści uciętej limitem. Domyślnie 0. |
| `timeout_s` | number | nie | Limit czasu pobrania jednego adresu w sekundach. Domyślnie 30. |
| `follow_redirects` | boolean | nie | Podąża za przekierowaniami z ponowną kontrolą hosta. Domyślnie true. |
| `cache` | `use`, `revalidate`, `bypass`, `only` | nie | Pamięć podręczna sesji: use, revalidate (zawsze warunkowe GET), bypass albo only (bez sieci; bez wpisu błąd not_found). Domyślnie use. |
| `retries` | integer | nie | Liczba ponowień po błędzie sieci, 429 i 5xx. Domyślnie 1. |
| `links_filter` | string | nie | Wyrażenie regularne zawężające odnośniki przy result_format=links. Domyślnie brak. |
| `same_host` | boolean | nie | Przy result_format=links zwraca tylko odnośniki do tego samego hosta. Domyślnie false. |
| `charset` | string | nie | Wymuszone kodowanie znaków treści (iso-8859-2). Domyślnie wykrywane. |
| `headers` | object | nie | Dodatkowe nagłówki żądania {nazwa: wartość} z listy dozwolonej. Domyślnie brak. |
| `unchanged_since` | string | nie | Etag poprzedniego wyniku; zgodny daje wynik bez treści. Domyślnie brak. |
| `verbosity` | `quiet`, `normal`, `verbose` | nie | Szczegółowość wyniku: quiet (sama treść, bez wiersza etag), normal albo verbose (z wierszem danych odpowiedzi). Domyślnie normal. |
| `format` | `text`, `json` | nie | Postać wyniku: text albo json (dane strukturalne z polem text). Domyślnie text. |
| `fields` | array<string> | nie | Nazwy pól wyniku w postaci json; reszta jest pomijana. Domyślnie wszystkie. |

## Przykłady

SZKIELET: co najmniej dwa przykłady: blok json z wejściem wywołania i blok text z wynikiem.

## Zasady działania

SZKIELET: praca w tle, doręczenie wyniku zdarzeniem, limit 1000 znaków i plik pełnego wyniku; dla narzędzia zmieniającego treść: podgląd, alarm, cofanie.

## Pułapki i typowe błędy

SZKIELET: typowe błędy z kodami (np. `invalid_argument`) i sposób naprawy.

## Narzędzia powiązane

SZKIELET: lista narzędzi z pola related pliku tool.json z jednym zdaniem o każdym.
