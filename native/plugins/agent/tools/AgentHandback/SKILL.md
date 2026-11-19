---
name: agent-handback
description: "SZKIELET: co narzędzie robi oraz frazy wyzwalające w cudzysłowach „…”."
license: "Plik LICENSE pluginu agent"
metadata:
  tool: AgentHandback
  plugin: agent
  version: "1.1.0"
---

# AgentHandback

## Do czego służy

SZKIELET: dwa–cztery zdania: co narzędzie robi, na czym działa i co zwraca.

## Kiedy używać, a kiedy innego narzędzia

SZKIELET: tabela „Zadanie | Narzędzie” z wierszami dla tego narzędzia i dla narzędzi, z którymi bywa mylone.

## Polecenia i parametry

SZKIELET: sprawdź tabele z kodu, dopisz znaczenie wartości i zależności między parametrami.

Polecenie wybiera parametr `action` (domyślnie `submit`).

### `submit`

agent w tle zwraca wynik

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `number` | integer | nie | Numer agenta w tle. Domyślnie numer bieżącego agenta ze zmiennej DANACO_TOOLS_AGENTS_NUMBER. |
| `result` | object | tak | Wynik agenta jako obiekt JSON zgodny z zarejestrowanym schematem. Domyślnie brak (wymagany). |
| `status` | `done`, `partial`, `failed` | nie | Stan pracy agenta: done (komplet), partial (część) albo failed (niepowodzenie). Domyślnie done. |
| `summary` | string | nie | Jednozdaniowe podsumowanie do wykazu. Domyślnie puste. |
| `artifacts` | array<string> | nie | Ścieżki plików będących częścią wyniku. Domyślnie brak. |
| `replace` | boolean | nie | Zastępuje wynik już przyjęty. Domyślnie false. |

### `expect`

zlecający rejestruje schemat wyniku

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `number` | integer | nie | Numer agenta w tle. Domyślnie numer bieżącego agenta ze zmiennej DANACO_TOOLS_AGENTS_NUMBER. |
| `schema` | object | tak | Schemat JSON wyniku (type object, properties, required). Domyślnie brak (wymagany). |

### `read`

odczyt przyjętego wyniku albo jednego pola

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `number` | integer | nie | Numer agenta w tle. Domyślnie numer bieżącego agenta ze zmiennej DANACO_TOOLS_AGENTS_NUMBER. |
| `field` | string | nie | Ścieżka pola wyniku, np. files[0].path; zwracana jest tylko jego wartość. Domyślnie cały wynik. |

### `schema`

schemat wymagany od agenta

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `number` | integer | nie | Numer agenta w tle. Domyślnie numer bieżącego agenta ze zmiennej DANACO_TOOLS_AGENTS_NUMBER. |

### `list`

wykaz zwrotów sesji

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `number` | integer | nie | Numer agenta w tle. Domyślnie numer bieżącego agenta ze zmiennej DANACO_TOOLS_AGENTS_NUMBER. |

## Przykłady

SZKIELET: co najmniej dwa przykłady: blok json z wejściem wywołania i blok text z wynikiem.

## Zasady działania

SZKIELET: praca w tle, doręczenie wyniku zdarzeniem, limit 1000 znaków i plik pełnego wyniku; dla narzędzia zmieniającego treść: podgląd, alarm, cofanie.

## Pułapki i typowe błędy

SZKIELET: typowe błędy z kodami (np. `invalid_argument`) i sposób naprawy.

## Narzędzia powiązane

SZKIELET: lista narzędzi z pola related pliku tool.json z jednym zdaniem o każdym.
