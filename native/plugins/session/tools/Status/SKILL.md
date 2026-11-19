---
name: status
description: "SZKIELET: co narzędzie robi oraz frazy wyzwalające w cudzysłowach „…”."
license: "Plik LICENSE pluginu session"
metadata:
  tool: Status
  plugin: session
  version: "1.1.0"
---

# Status

## Do czego służy

SZKIELET: dwa–cztery zdania: co narzędzie robi, na czym działa i co zwraca.

## Kiedy używać, a kiedy innego narzędzia

SZKIELET: tabela „Zadanie | Narzędzie” z wierszami dla tego narzędzia i dla narzędzi, z którymi bywa mylone.

## Polecenia i parametry

SZKIELET: sprawdź tabele z kodu, dopisz znaczenie wartości i zależności między parametrami.

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `sections` | array<string> | nie | Sekcje pulpitu do zwrócenia: tasks, work, timers, agents, activity, changes, budget, results, warnings; najwyżej 9. Domyślnie wszystkie. |
| `activity_lines` | integer | nie | Liczba ostatnich zdarzeń dziennika w sekcji activity; górną granicę ustawia Operator (50). Domyślnie 3. |
| `unchanged_since` | string | nie | Etag poprzedniego wyniku; zgodny daje potwierdzenie braku zmian bez treści. Domyślnie brak. |
| `verbosity` | `quiet`, `normal`, `verbose` | nie | Szczegółowość wyniku: quiet (jeden wiersz), normal albo verbose (wykazy pozycji). Domyślnie normal. |
| `format` | `text`, `json` | nie | Postać wyniku: text (zwięzły tekst) albo json (obiekt danych). Domyślnie text. |
| `fields` | array<string> | nie | Pola obiektu danych zwracane przy format=json, także ścieżki z kropką (np. work.running). Domyślnie wszystkie. |

## Przykłady

SZKIELET: co najmniej dwa przykłady: blok json z wejściem wywołania i blok text z wynikiem.

## Zasady działania

SZKIELET: praca w tle, doręczenie wyniku zdarzeniem, limit 1000 znaków i plik pełnego wyniku; dla narzędzia zmieniającego treść: podgląd, alarm, cofanie.

## Pułapki i typowe błędy

SZKIELET: typowe błędy z kodami (np. `invalid_argument`) i sposób naprawy.

## Narzędzia powiązane

SZKIELET: lista narzędzi z pola related pliku tool.json z jednym zdaniem o każdym.
