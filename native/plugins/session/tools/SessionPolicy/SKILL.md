---
name: session-policy
description: "SZKIELET: co narzędzie robi oraz frazy wyzwalające w cudzysłowach „…”."
license: "Plik LICENSE pluginu session"
metadata:
  tool: SessionPolicy
  plugin: session
  version: "1.1.0"
---

# SessionPolicy

## Do czego służy

SZKIELET: dwa–cztery zdania: co narzędzie robi, na czym działa i co zwraca.

## Kiedy używać, a kiedy innego narzędzia

SZKIELET: tabela „Zadanie | Narzędzie” z wierszami dla tego narzędzia i dla narzędzi, z którymi bywa mylone.

## Polecenia i parametry

SZKIELET: sprawdź tabele z kodu, dopisz znaczenie wartości i zależności między parametrami.

Polecenie wybiera parametr `action` (domyślnie `check`).

### `check`

ocena jednego planowanego wywołania

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `write_scope` | array<string> | nie | Katalogi dozwolone do zapisu przyjęte w ocenie; pusta lista oznacza brak ograniczenia. Domyślnie zakres bieżącego agenta ze środowiska. |
| `cwd` | string | nie | Katalog, względem którego rozwiązywane są ścieżki względne. Domyślnie katalog roboczy sesji. |
| `format` | `text`, `json` | nie | Postać wyniku: text (zwięzłe wiersze) albo json (dane strukturalne). Domyślnie text. |
| `tool` | string | tak | Nazwa narzędzia planowanego wywołania. Domyślnie brak (wymagany). |
| `input` | object | nie | Parametry planowanego wywołania w postaci, w jakiej zostałyby przekazane narzędziu. Domyślnie pusty obiekt. |
| `verbose` | boolean | nie | Pokazuje także warstwy z werdyktem allow. Domyślnie false. |

### `batch`

ocena wielu planowanych wywołań, jeden wiersz na wywołanie

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `write_scope` | array<string> | nie | Katalogi dozwolone do zapisu przyjęte w ocenie; pusta lista oznacza brak ograniczenia. Domyślnie zakres bieżącego agenta ze środowiska. |
| `cwd` | string | nie | Katalog, względem którego rozwiązywane są ścieżki względne. Domyślnie katalog roboczy sesji. |
| `format` | `text`, `json` | nie | Postać wyniku: text (zwięzłe wiersze) albo json (dane strukturalne). Domyślnie text. |
| `calls` | array<object> | tak | Planowane wywołania: obiekty z polami tool i input. Domyślnie brak (wymagany). |

### `paths`

ocena samych ścieżek dla odczytu albo zapisu

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `write_scope` | array<string> | nie | Katalogi dozwolone do zapisu przyjęte w ocenie; pusta lista oznacza brak ograniczenia. Domyślnie zakres bieżącego agenta ze środowiska. |
| `cwd` | string | nie | Katalog, względem którego rozwiązywane są ścieżki względne. Domyślnie katalog roboczy sesji. |
| `format` | `text`, `json` | nie | Postać wyniku: text (zwięzłe wiersze) albo json (dane strukturalne). Domyślnie text. |
| `paths` | array<string> | tak | Ścieżki do oceny. Domyślnie brak (wymagany). |
| `op` | `read`, `write` | nie | Rodzaj operacji: read albo write. Domyślnie write. |

### `rules`

obowiązujące reguły, zakres zapisu i podłączone usługi podglądu

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `write_scope` | array<string> | nie | Katalogi dozwolone do zapisu przyjęte w ocenie; pusta lista oznacza brak ograniczenia. Domyślnie zakres bieżącego agenta ze środowiska. |
| `cwd` | string | nie | Katalog, względem którego rozwiązywane są ścieżki względne. Domyślnie katalog roboczy sesji. |
| `format` | `text`, `json` | nie | Postać wyniku: text (zwięzłe wiersze) albo json (dane strukturalne). Domyślnie text. |

## Przykłady

SZKIELET: co najmniej dwa przykłady: blok json z wejściem wywołania i blok text z wynikiem.

## Zasady działania

SZKIELET: praca w tle, doręczenie wyniku zdarzeniem, limit 1000 znaków i plik pełnego wyniku; dla narzędzia zmieniającego treść: podgląd, alarm, cofanie.

## Pułapki i typowe błędy

SZKIELET: typowe błędy z kodami (np. `invalid_argument`) i sposób naprawy.

## Narzędzia powiązane

SZKIELET: lista narzędzi z pola related pliku tool.json z jednym zdaniem o każdym.
