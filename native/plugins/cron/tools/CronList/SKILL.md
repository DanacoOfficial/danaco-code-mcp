---
name: cron-list
description: "SZKIELET: co narzędzie robi oraz frazy wyzwalające w cudzysłowach „…”."
license: "Plik LICENSE pluginu cron"
metadata:
  tool: CronList
  plugin: cron
  version: "1.1.0"
---

# CronList

## Do czego służy

SZKIELET: dwa–cztery zdania: co narzędzie robi, na czym działa i co zwraca.

## Kiedy używać, a kiedy innego narzędzia

SZKIELET: tabela „Zadanie | Narzędzie” z wierszami dla tego narzędzia i dla narzędzi, z którymi bywa mylone.

## Polecenia i parametry

SZKIELET: sprawdź tabele z kodu, dopisz znaczenie wartości i zależności między parametrami.

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `state` | `all`, `active`, `paused`, `completed`, `expired` | nie | Filtr stanu: all, active, paused, completed, expired. Domyślnie all. |
| `id` | string | nie | Identyfikator zadania (cron-N), którego szczegóły i historia mają zostać zwrócone. Domyślnie brak (wykaz wszystkich). |
| `verbosity` | `quiet`, `normal`, `verbose` | nie | Szczegółowość wyniku: quiet (identyfikator i stan), normal albo verbose (z akcją i limitami). Domyślnie normal. |
| `fields` | array<string> | nie | Nazwy pól wyniku do zwrócenia w postaci pole=wartość. Domyślnie wiersz zwięzły. |
| `format` | `text`, `json` | nie | Postać wyniku: text albo json. Domyślnie text. |

## Przykłady

SZKIELET: co najmniej dwa przykłady: blok json z wejściem wywołania i blok text z wynikiem.

## Zasady działania

SZKIELET: praca w tle, doręczenie wyniku zdarzeniem, limit 1000 znaków i plik pełnego wyniku; dla narzędzia zmieniającego treść: podgląd, alarm, cofanie.

## Pułapki i typowe błędy

SZKIELET: typowe błędy z kodami (np. `invalid_argument`) i sposób naprawy.

## Narzędzia powiązane

SZKIELET: lista narzędzi z pola related pliku tool.json z jednym zdaniem o każdym.
