---
name: cron-delete
description: "SZKIELET: co narzędzie robi oraz frazy wyzwalające w cudzysłowach „…”."
license: "Plik LICENSE pluginu cron"
metadata:
  tool: CronDelete
  plugin: cron
  version: "1.1.0"
---

# CronDelete

## Do czego służy

SZKIELET: dwa–cztery zdania: co narzędzie robi, na czym działa i co zwraca.

## Kiedy używać, a kiedy innego narzędzia

SZKIELET: tabela „Zadanie | Narzędzie” z wierszami dla tego narzędzia i dla narzędzi, z którymi bywa mylone.

## Polecenia i parametry

SZKIELET: sprawdź tabele z kodu, dopisz znaczenie wartości i zależności między parametrami.

Polecenie wybiera parametr `action` (domyślnie `delete`).

### `delete`

usuwa zadania do kosza sesji; kolejne terminy nie są uruchamiane

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `verbosity` | `quiet`, `normal`, `verbose` | nie | Szczegółowość wyniku: quiet (identyfikator i stan), normal albo verbose (z akcją i limitami). Domyślnie normal. |
| `fields` | array<string> | nie | Nazwy pól wyniku do zwrócenia w postaci pole=wartość. Domyślnie wiersz zwięzły. |
| `format` | `text`, `json` | nie | Postać wyniku: text albo json. Domyślnie text. |
| `id` | string | nie | Identyfikator zadania (cron-N). Domyślnie brak. |
| `ids` | array<string> | nie | Identyfikatory wielu zadań; usunięcie więcej niż jednego wymaga podglądu i plan_id. Domyślnie brak. |
| `all` | boolean | nie | Obejmuje wszystkie zadania sesji; usunięcie wymaga podglądu i plan_id. Domyślnie false. |
| `plan_id` | string | nie | Identyfikator planu z podglądu usunięcia wielu zadań; wykonuje plan. Domyślnie brak. |

### `pause`

wstrzymuje zadania aktywne bez usuwania; terminy z czasu wstrzymania przepadają

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `verbosity` | `quiet`, `normal`, `verbose` | nie | Szczegółowość wyniku: quiet (identyfikator i stan), normal albo verbose (z akcją i limitami). Domyślnie normal. |
| `fields` | array<string> | nie | Nazwy pól wyniku do zwrócenia w postaci pole=wartość. Domyślnie wiersz zwięzły. |
| `format` | `text`, `json` | nie | Postać wyniku: text albo json. Domyślnie text. |
| `id` | string | nie | Identyfikator zadania (cron-N). Domyślnie brak. |
| `ids` | array<string> | nie | Identyfikatory wielu zadań; usunięcie więcej niż jednego wymaga podglądu i plan_id. Domyślnie brak. |
| `all` | boolean | nie | Obejmuje wszystkie zadania sesji; usunięcie wymaga podglądu i plan_id. Domyślnie false. |

### `resume`

wznawia zadania wstrzymane; następny termin liczony od chwili wznowienia

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `verbosity` | `quiet`, `normal`, `verbose` | nie | Szczegółowość wyniku: quiet (identyfikator i stan), normal albo verbose (z akcją i limitami). Domyślnie normal. |
| `fields` | array<string> | nie | Nazwy pól wyniku do zwrócenia w postaci pole=wartość. Domyślnie wiersz zwięzły. |
| `format` | `text`, `json` | nie | Postać wyniku: text albo json. Domyślnie text. |
| `id` | string | nie | Identyfikator zadania (cron-N). Domyślnie brak. |
| `ids` | array<string> | nie | Identyfikatory wielu zadań; usunięcie więcej niż jednego wymaga podglądu i plan_id. Domyślnie brak. |
| `all` | boolean | nie | Obejmuje wszystkie zadania sesji; usunięcie wymaga podglądu i plan_id. Domyślnie false. |

## Przykłady

SZKIELET: co najmniej dwa przykłady: blok json z wejściem wywołania i blok text z wynikiem.

## Zasady działania

SZKIELET: praca w tle, doręczenie wyniku zdarzeniem, limit 1000 znaków i plik pełnego wyniku; dla narzędzia zmieniającego treść: podgląd, alarm, cofanie.

## Pułapki i typowe błędy

SZKIELET: typowe błędy z kodami (np. `invalid_argument`) i sposób naprawy.

## Narzędzia powiązane

SZKIELET: lista narzędzi z pola related pliku tool.json z jednym zdaniem o każdym.
