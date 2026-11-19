---
name: programs-diagnostics
description: "SZKIELET: co narzędzie robi oraz frazy wyzwalające w cudzysłowach „…”."
license: "Plik LICENSE pluginu programs"
metadata:
  tool: ProgramsDiagnostics
  plugin: programs
  version: "1.1.0"
---

# ProgramsDiagnostics

## Do czego służy

SZKIELET: dwa–cztery zdania: co narzędzie robi, na czym działa i co zwraca.

## Kiedy używać, a kiedy innego narzędzia

SZKIELET: tabela „Zadanie | Narzędzie” z wierszami dla tego narzędzia i dla narzędzi, z którymi bywa mylone.

## Polecenia i parametry

SZKIELET: sprawdź tabele z kodu, dopisz znaczenie wartości i zależności między parametrami.

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `query` | string | nie | Słowa kluczowe zawężające wykaz do programów tej kategorii. Domyślnie brak. |
| `subcategory` | string | nie | Klucz podkategorii z wykazu kategorii; zwraca jej programy. Domyślnie brak; kategoria z podziałem zwraca wtedy wykaz podkategorii. |

## Przykłady

SZKIELET: co najmniej dwa przykłady: blok json z wejściem wywołania i blok text z wynikiem.

## Zasady działania

SZKIELET: praca w tle, doręczenie wyniku zdarzeniem, limit 1000 znaków i plik pełnego wyniku; dla narzędzia zmieniającego treść: podgląd, alarm, cofanie.

## Pułapki i typowe błędy

SZKIELET: typowe błędy z kodami (np. `invalid_argument`) i sposób naprawy.

## Narzędzia powiązane

SZKIELET: lista narzędzi z pola related pliku tool.json z jednym zdaniem o każdym.
