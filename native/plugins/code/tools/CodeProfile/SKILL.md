---
name: code-profile
description: "SZKIELET: co narzędzie robi oraz frazy wyzwalające w cudzysłowach „…”."
license: "Plik LICENSE pluginu code"
metadata:
  tool: CodeProfile
  plugin: code
  version: "1.1.0"
---

# CodeProfile

## Do czego służy

SZKIELET: dwa–cztery zdania: co narzędzie robi, na czym działa i co zwraca.

## Kiedy używać, a kiedy innego narzędzia

SZKIELET: tabela „Zadanie | Narzędzie” z wierszami dla tego narzędzia i dla narzędzi, z którymi bywa mylone.

## Polecenia i parametry

SZKIELET: sprawdź tabele z kodu, dopisz znaczenie wartości i zależności między parametrami.

Polecenie wybiera parametr `action` (domyślnie `show`).

### `show`

profil z pamięci podręcznej sesji, a gdy jej brak albo jest nieaktualna — odczyt bieżący

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `root` | string | nie | Korzeń projektu. Domyślnie najbliższy katalog ze znacznikiem projektu nad katalogiem roboczym. |
| `sections` | array<string> | nie | Sekcje wyniku: languages, modules, entry_points, commands, instructions, hotspots. Domyślnie wszystkie. |
| `limit` | integer | nie | Najwyższa liczba pozycji w każdej sekcji. Domyślnie 6. |
| `days` | integer | nie | Okres historii zmian dla ognisk zmian w dniach. Domyślnie 90. |

### `refresh`

odczytuje profil od nowa z pominięciem pamięci podręcznej

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `root` | string | nie | Korzeń projektu. Domyślnie najbliższy katalog ze znacznikiem projektu nad katalogiem roboczym. |
| `sections` | array<string> | nie | Sekcje wyniku: languages, modules, entry_points, commands, instructions, hotspots. Domyślnie wszystkie. |
| `limit` | integer | nie | Najwyższa liczba pozycji w każdej sekcji. Domyślnie 6. |
| `days` | integer | nie | Okres historii zmian dla ognisk zmian w dniach. Domyślnie 90. |

## Przykłady

SZKIELET: co najmniej dwa przykłady: blok json z wejściem wywołania i blok text z wynikiem.

## Zasady działania

SZKIELET: praca w tle, doręczenie wyniku zdarzeniem, limit 1000 znaków i plik pełnego wyniku; dla narzędzia zmieniającego treść: podgląd, alarm, cofanie.

## Pułapki i typowe błędy

SZKIELET: typowe błędy z kodami (np. `invalid_argument`) i sposób naprawy.

## Narzędzia powiązane

SZKIELET: lista narzędzi z pola related pliku tool.json z jednym zdaniem o każdym.
