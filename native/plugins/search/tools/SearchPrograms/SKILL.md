---
name: search-programs
description: "SZKIELET: co narzędzie robi oraz frazy wyzwalające w cudzysłowach „…”."
license: "Plik LICENSE pluginu search"
metadata:
  tool: SearchPrograms
  plugin: search
  version: "1.1.0"
---

# SearchPrograms

## Do czego służy

SZKIELET: dwa–cztery zdania: co narzędzie robi, na czym działa i co zwraca.

## Kiedy używać, a kiedy innego narzędzia

SZKIELET: tabela „Zadanie | Narzędzie” z wierszami dla tego narzędzia i dla narzędzi, z którymi bywa mylone.

## Polecenia i parametry

SZKIELET: sprawdź tabele z kodu, dopisz znaczenie wartości i zależności między parametrami.

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `query` | string | nie | Słowa kluczowe zadania, tematu albo nazwy po polsku lub angielsku. Domyślnie brak (wymagany, gdy brak queries). |
| `queries` | array<string> | nie | Kilka zapytań wykonywanych jednym wywołaniem; wynik każdego w osobnej grupie. Domyślnie brak. |
| `category` | string | nie | Kategoria katalogu, do której zawęża się wynik. Domyślnie wszystkie kategorie przydziału profilu. |
| `kind` | `all`, `programs`, `skills` | nie | Rodzaj wyników: all (programy i skille), programs albo skills. Domyślnie all. |
| `limit` | integer | nie | Najwyższa liczba pozycji wyniku jednego zapytania. Domyślnie 15. |

## Przykłady

SZKIELET: co najmniej dwa przykłady: blok json z wejściem wywołania i blok text z wynikiem.

## Zasady działania

SZKIELET: praca w tle, doręczenie wyniku zdarzeniem, limit 1000 znaków i plik pełnego wyniku; dla narzędzia zmieniającego treść: podgląd, alarm, cofanie.

## Pułapki i typowe błędy

SZKIELET: typowe błędy z kodami (np. `invalid_argument`) i sposób naprawy.

## Narzędzia powiązane

SZKIELET: lista narzędzi z pola related pliku tool.json z jednym zdaniem o każdym.
