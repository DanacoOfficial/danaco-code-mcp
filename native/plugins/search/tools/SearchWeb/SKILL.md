---
name: search-web
description: "SZKIELET: co narzędzie robi oraz frazy wyzwalające w cudzysłowach „…”."
license: "Plik LICENSE pluginu search"
metadata:
  tool: SearchWeb
  plugin: search
  version: "1.1.0"
---

# SearchWeb

## Do czego służy

SZKIELET: dwa–cztery zdania: co narzędzie robi, na czym działa i co zwraca.

## Kiedy używać, a kiedy innego narzędzia

SZKIELET: tabela „Zadanie | Narzędzie” z wierszami dla tego narzędzia i dla narzędzi, z którymi bywa mylone.

## Polecenia i parametry

SZKIELET: sprawdź tabele z kodu, dopisz znaczenie wartości i zależności między parametrami.

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `query` | string | nie | Zapytanie wyszukiwarki (do 500 znaków). Domyślnie brak (wymagane, gdy queries jest pominięte). |
| `queries` | array<string> | nie | Kilka zapytań w jednym wywołaniu (razem z query najwyżej 5); wyniki scalone bez powtórzonych adresów. Domyślnie brak. |
| `limit` | integer | nie | Największa liczba wyników (1–10). Domyślnie 8. |
| `site` | string | nie | Domena, do której zawęża się wyszukiwanie (example.org). Domyślnie cała sieć. |
| `exclude_sites` | array<string> | nie | Domeny pomijane w wynikach. Domyślnie brak. |
| `since` | `day`, `week`, `month`, `year` | nie | Największy wiek wyników: day, week, month albo year. Domyślnie bez ograniczenia. |
| `lang` | string | nie | Język wyników jako kod (pl, en, en-US). Domyślnie ustawienie dostawcy. |
| `fetch_top` | integer | nie | Liczba pierwszych wyników, których treść jest pobierana i wstawiana pod tytułem (akapity najtrafniejsze dla zapytania). Domyślnie 0. |
| `cache` | `use`, `bypass` | nie | Pamięć podręczna wyników w sesji: use albo bypass (nowe wyszukiwanie). Domyślnie use. |
| `unchanged_since` | string | nie | Etag poprzedniego wyniku; zgodny daje wynik bez treści. Domyślnie brak. |
| `cursor` | string | nie | Wartość cursor z ostatniego wiersza poprzedniego wyniku; zwraca kolejne wyniki tych samych zapytań (z pamięci podręcznej sesji). Domyślnie brak. |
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
