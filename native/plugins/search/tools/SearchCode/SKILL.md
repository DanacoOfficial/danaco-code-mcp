---
name: search-code
description: "SZKIELET: co narzędzie robi oraz frazy wyzwalające w cudzysłowach „…”."
license: "Plik LICENSE pluginu search"
metadata:
  tool: SearchCode
  plugin: search
  version: "1.1.0"
---

# SearchCode

## Do czego służy

SZKIELET: dwa–cztery zdania: co narzędzie robi, na czym działa i co zwraca.

## Kiedy używać, a kiedy innego narzędzia

SZKIELET: tabela „Zadanie | Narzędzie” z wierszami dla tego narzędzia i dla narzędzi, z którymi bywa mylone.

## Polecenia i parametry

SZKIELET: sprawdź tabele z kodu, dopisz znaczenie wartości i zależności między parametrami.

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `query` | string | nie | Nazwa lub fragment nazwy symbolu. Domyślnie brak (wymagany, gdy brak queries). |
| `queries` | array<string> | nie | Kilka nazw wyszukiwanych jednym wywołaniem. Domyślnie brak. |
| `path` | string | nie | Katalog lub plik do przeszukania. Domyślnie katalog roboczy. |
| `kind` | string | nie | Rodzaj symbolu: class, function, method, variable, constant, interface, type, enum, module, struct, field. Domyślnie wszystkie. |
| `match` | `substring`, `prefix`, `exact`, `regex`, `fuzzy` | nie | Dopasowanie nazwy; fuzzy rozbija camelCase i snake_case na słowa. Domyślnie substring. |
| `glob` | string | nie | Wzorzec plików, np. *.py albo **/*.ts. Domyślnie wszystkie pliki źródłowe. |
| `language` | `python`, `typescript`, `javascript`, `go`, `rust`, `c`, `cpp`, `java`, `csharp`, `php`, `kotlin`, `swift` | nie | Język; z dostępnym serwerem języka zapytanie trafia najpierw do niego. Domyślnie wszystkie. |
| `limit` | integer | nie | Najwyżej tyle symboli w wyniku. Domyślnie 50. |
| `with_signature` | boolean | nie | Dodaje sygnaturę definicji pod każdym symbolem. Domyślnie false. |
| `with_references` | boolean | nie | Dodaje liczbę odwołań do symbolu w kodzie (dla najwyżej 20 nazw). Domyślnie false. |
| `exported_only` | boolean | nie | Wyłącznie symbole publiczne (export, pub, nazwa bez podkreślnika, wielka litera w Go). Domyślnie false. |
| `exclude_tests` | boolean | nie | Pomija pliki testów. Domyślnie false. |
| `verbosity` | `quiet`, `normal`, `verbose` | nie | Szczegółowość: quiet (nazwa i miejsce), normal, verbose. Domyślnie normal. |
| `format` | `text`, `json` | nie | Postać wyniku: text albo json. Domyślnie text. |
| `fields` | array<string> | nie | Nazwy pól symbolu do zwrócenia (np. name, path, line); reszta pomijana. Domyślnie wszystkie. |

## Przykłady

SZKIELET: co najmniej dwa przykłady: blok json z wejściem wywołania i blok text z wynikiem.

## Zasady działania

SZKIELET: praca w tle, doręczenie wyniku zdarzeniem, limit 1000 znaków i plik pełnego wyniku; dla narzędzia zmieniającego treść: podgląd, alarm, cofanie.

## Pułapki i typowe błędy

SZKIELET: typowe błędy z kodami (np. `invalid_argument`) i sposób naprawy.

## Narzędzia powiązane

SZKIELET: lista narzędzi z pola related pliku tool.json z jednym zdaniem o każdym.
