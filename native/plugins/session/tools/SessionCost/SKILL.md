---
name: session-cost
description: "SZKIELET: co narzędzie robi oraz frazy wyzwalające w cudzysłowach „…”."
license: "Plik LICENSE pluginu session"
metadata:
  tool: SessionCost
  plugin: session
  version: "1.1.0"
---

# SessionCost

## Do czego służy

SZKIELET: dwa–cztery zdania: co narzędzie robi, na czym działa i co zwraca.

## Kiedy używać, a kiedy innego narzędzia

SZKIELET: tabela „Zadanie | Narzędzie” z wierszami dla tego narzędzia i dla narzędzi, z którymi bywa mylone.

## Polecenia i parametry

SZKIELET: sprawdź tabele z kodu, dopisz znaczenie wartości i zależności między parametrami.

Polecenie wybiera parametr `action` (domyślnie `summary`).

### `summary`

koszt, tokeny, budżet i najdroższe pozycje w kilku wierszach

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `since` | string | nie | Początek okresu: czas ISO 8601 albo liczba minut wstecz z przyrostkiem m (np. 30m). Domyślnie początek sesji. |
| `until` | string | nie | Koniec okresu: czas ISO 8601 albo liczba minut wstecz z przyrostkiem m. Domyślnie chwila bieżąca. |
| `model` | string | nie | Zawęża zużycie do jednego modelu. Domyślnie wszystkie modele. |
| `agent` | string | nie | Zawęża zużycie do jednego agenta (main albo identyfikator agenta w tle). Domyślnie wszyscy agenci. |
| `tool` | string | nie | Zawęża pomiary do jednego narzędzia. Domyślnie wszystkie narzędzia. |
| `format` | `text`, `json` | nie | Postać wyniku: text (zwięzłe wiersze) albo json (dane strukturalne). Domyślnie text. |

### `breakdown`

pełny podział według wybranego wymiaru

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `since` | string | nie | Początek okresu: czas ISO 8601 albo liczba minut wstecz z przyrostkiem m (np. 30m). Domyślnie początek sesji. |
| `until` | string | nie | Koniec okresu: czas ISO 8601 albo liczba minut wstecz z przyrostkiem m. Domyślnie chwila bieżąca. |
| `model` | string | nie | Zawęża zużycie do jednego modelu. Domyślnie wszystkie modele. |
| `agent` | string | nie | Zawęża zużycie do jednego agenta (main albo identyfikator agenta w tle). Domyślnie wszyscy agenci. |
| `tool` | string | nie | Zawęża pomiary do jednego narzędzia. Domyślnie wszystkie narzędzia. |
| `format` | `text`, `json` | nie | Postać wyniku: text (zwięzłe wiersze) albo json (dane strukturalne). Domyślnie text. |
| `by` | `model`, `agent`, `tool`, `command` | nie | Wymiar podziału: model, agent, tool albo command (narzędzie z poleceniem). Domyślnie model. |
| `sort` | `cost`, `tokens`, `calls` | nie | Kolejność malejąca: cost, tokens albo calls. Domyślnie cost. |
| `top` | integer | nie | Największa liczba wierszy. Domyślnie 8. |

### `budget`

limity Operatora ze stanem, wydatkiem i prognozą wyczerpania; filtry nie mają zastosowania

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `since` | string | nie | Początek okresu: czas ISO 8601 albo liczba minut wstecz z przyrostkiem m (np. 30m). Domyślnie początek sesji. |
| `until` | string | nie | Koniec okresu: czas ISO 8601 albo liczba minut wstecz z przyrostkiem m. Domyślnie chwila bieżąca. |
| `model` | string | nie | Zawęża zużycie do jednego modelu. Domyślnie wszystkie modele. |
| `agent` | string | nie | Zawęża zużycie do jednego agenta (main albo identyfikator agenta w tle). Domyślnie wszyscy agenci. |
| `tool` | string | nie | Zawęża pomiary do jednego narzędzia. Domyślnie wszystkie narzędzia. |
| `format` | `text`, `json` | nie | Postać wyniku: text (zwięzłe wiersze) albo json (dane strukturalne). Domyślnie text. |

### `timeline`

koszt w przedziałach czasu ze wskazaniem szczytu

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `since` | string | nie | Początek okresu: czas ISO 8601 albo liczba minut wstecz z przyrostkiem m (np. 30m). Domyślnie początek sesji. |
| `until` | string | nie | Koniec okresu: czas ISO 8601 albo liczba minut wstecz z przyrostkiem m. Domyślnie chwila bieżąca. |
| `model` | string | nie | Zawęża zużycie do jednego modelu. Domyślnie wszystkie modele. |
| `agent` | string | nie | Zawęża zużycie do jednego agenta (main albo identyfikator agenta w tle). Domyślnie wszyscy agenci. |
| `tool` | string | nie | Zawęża pomiary do jednego narzędzia. Domyślnie wszystkie narzędzia. |
| `format` | `text`, `json` | nie | Postać wyniku: text (zwięzłe wiersze) albo json (dane strukturalne). Domyślnie text. |
| `bucket_min` | integer | nie | Długość przedziału w minutach. Domyślnie 10. |

### `export`

zapis pełnego zestawienia do pliku w katalogu sesji

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `since` | string | nie | Początek okresu: czas ISO 8601 albo liczba minut wstecz z przyrostkiem m (np. 30m). Domyślnie początek sesji. |
| `until` | string | nie | Koniec okresu: czas ISO 8601 albo liczba minut wstecz z przyrostkiem m. Domyślnie chwila bieżąca. |
| `model` | string | nie | Zawęża zużycie do jednego modelu. Domyślnie wszystkie modele. |
| `agent` | string | nie | Zawęża zużycie do jednego agenta (main albo identyfikator agenta w tle). Domyślnie wszyscy agenci. |
| `tool` | string | nie | Zawęża pomiary do jednego narzędzia. Domyślnie wszystkie narzędzia. |
| `format` | `text`, `json` | nie | Postać wyniku: text (zwięzłe wiersze) albo json (dane strukturalne). Domyślnie text. |
| `file_format` | `json`, `csv` | nie | Format pliku zestawienia: json albo csv. Domyślnie json. |

## Przykłady

SZKIELET: co najmniej dwa przykłady: blok json z wejściem wywołania i blok text z wynikiem.

## Zasady działania

SZKIELET: praca w tle, doręczenie wyniku zdarzeniem, limit 1000 znaków i plik pełnego wyniku; dla narzędzia zmieniającego treść: podgląd, alarm, cofanie.

## Pułapki i typowe błędy

SZKIELET: typowe błędy z kodami (np. `invalid_argument`) i sposób naprawy.

## Narzędzia powiązane

SZKIELET: lista narzędzi z pola related pliku tool.json z jednym zdaniem o każdym.
