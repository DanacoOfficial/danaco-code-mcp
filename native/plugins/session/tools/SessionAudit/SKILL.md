---
name: session-audit
description: "SZKIELET: co narzędzie robi oraz frazy wyzwalające w cudzysłowach „…”."
license: "Plik LICENSE pluginu session"
metadata:
  tool: SessionAudit
  plugin: session
  version: "1.1.0"
---

# SessionAudit

## Do czego służy

SZKIELET: dwa–cztery zdania: co narzędzie robi, na czym działa i co zwraca.

## Kiedy używać, a kiedy innego narzędzia

SZKIELET: tabela „Zadanie | Narzędzie” z wierszami dla tego narzędzia i dla narzędzi, z którymi bywa mylone.

## Polecenia i parametry

SZKIELET: sprawdź tabele z kodu, dopisz znaczenie wartości i zależności między parametrami.

Polecenie wybiera parametr `action` (domyślnie `verify`).

### `verify`

kontrola łańcucha skrótów i kotwicy z liczbą odmów i anomalii

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `since` | string | nie | Początek okresu: czas ISO 8601 albo liczba minut wstecz z przyrostkiem m (np. 30m). Domyślnie początek sesji. |
| `until` | string | nie | Koniec okresu: czas ISO 8601 albo liczba minut wstecz z przyrostkiem m. Domyślnie chwila bieżąca. |
| `tool` | string | nie | Zawęża wpisy do jednego narzędzia. Domyślnie wszystkie narzędzia. |
| `work_id` | string | nie | Zawęża wpisy do jednego zadania w tle (work-N). Domyślnie wszystkie zadania. |
| `format` | `text`, `json` | nie | Postać wyniku: text (zwięzłe wiersze) albo json (dane strukturalne). Domyślnie text. |
| `anchor_hash` | string | nie | Dla verify: skrót końca dziennika przechowany poza sesją (z wyniku polecenia anchor), co najmniej 16 znaków; brak wpisu o tym skrócie daje ALARM. Domyślnie brak. |

### `extract`

wyciąg wpisów według filtru

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `since` | string | nie | Początek okresu: czas ISO 8601 albo liczba minut wstecz z przyrostkiem m (np. 30m). Domyślnie początek sesji. |
| `until` | string | nie | Koniec okresu: czas ISO 8601 albo liczba minut wstecz z przyrostkiem m. Domyślnie chwila bieżąca. |
| `tool` | string | nie | Zawęża wpisy do jednego narzędzia. Domyślnie wszystkie narzędzia. |
| `work_id` | string | nie | Zawęża wpisy do jednego zadania w tle (work-N). Domyślnie wszystkie zadania. |
| `format` | `text`, `json` | nie | Postać wyniku: text (zwięzłe wiersze) albo json (dane strukturalne). Domyślnie text. |
| `event` | array<string> | nie | Nazwy zdarzeń do wyciągu (np. accept, finish, reject, path, stop, timer). Domyślnie wszystkie zdarzenia. |
| `seq_from` | integer | nie | Najmniejszy numer wpisu. Domyślnie pierwszy wpis. |
| `seq_to` | integer | nie | Największy numer wpisu. Domyślnie ostatni wpis. |
| `order` | `newest`, `oldest` | nie | Kolejność wpisów: newest albo oldest. Domyślnie newest. |
| `limit` | integer | nie | Największa liczba wierszy wyniku. Domyślnie 20, dla extract 12. |

### `denials`

odmowy pogrupowane według narzędzia, rodzaju i kodu

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `since` | string | nie | Początek okresu: czas ISO 8601 albo liczba minut wstecz z przyrostkiem m (np. 30m). Domyślnie początek sesji. |
| `until` | string | nie | Koniec okresu: czas ISO 8601 albo liczba minut wstecz z przyrostkiem m. Domyślnie chwila bieżąca. |
| `tool` | string | nie | Zawęża wpisy do jednego narzędzia. Domyślnie wszystkie narzędzia. |
| `work_id` | string | nie | Zawęża wpisy do jednego zadania w tle (work-N). Domyślnie wszystkie zadania. |
| `format` | `text`, `json` | nie | Postać wyniku: text (zwięzłe wiersze) albo json (dane strukturalne). Domyślnie text. |
| `limit` | integer | nie | Największa liczba wierszy wyniku. Domyślnie 20, dla extract 12. |

### `anomalies`

anomalie dziennika od najpoważniejszych

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `since` | string | nie | Początek okresu: czas ISO 8601 albo liczba minut wstecz z przyrostkiem m (np. 30m). Domyślnie początek sesji. |
| `until` | string | nie | Koniec okresu: czas ISO 8601 albo liczba minut wstecz z przyrostkiem m. Domyślnie chwila bieżąca. |
| `tool` | string | nie | Zawęża wpisy do jednego narzędzia. Domyślnie wszystkie narzędzia. |
| `work_id` | string | nie | Zawęża wpisy do jednego zadania w tle (work-N). Domyślnie wszystkie zadania. |
| `format` | `text`, `json` | nie | Postać wyniku: text (zwięzłe wiersze) albo json (dane strukturalne). Domyślnie text. |
| `severity` | `high`, `medium`, `low` | nie | Najniższa waga anomalii w wyniku: high, medium albo low. Domyślnie low. |
| `limit` | integer | nie | Największa liczba wierszy wyniku. Domyślnie 20, dla extract 12. |

### `stats`

liczniki zdarzeń i narzędzi oraz zadania zakończone

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `since` | string | nie | Początek okresu: czas ISO 8601 albo liczba minut wstecz z przyrostkiem m (np. 30m). Domyślnie początek sesji. |
| `until` | string | nie | Koniec okresu: czas ISO 8601 albo liczba minut wstecz z przyrostkiem m. Domyślnie chwila bieżąca. |
| `tool` | string | nie | Zawęża wpisy do jednego narzędzia. Domyślnie wszystkie narzędzia. |
| `work_id` | string | nie | Zawęża wpisy do jednego zadania w tle (work-N). Domyślnie wszystkie zadania. |
| `format` | `text`, `json` | nie | Postać wyniku: text (zwięzłe wiersze) albo json (dane strukturalne). Domyślnie text. |
| `limit` | integer | nie | Największa liczba wierszy wyniku. Domyślnie 20, dla extract 12. |

### `anchor`

zapis kotwicy końca dziennika po pozytywnej kontroli

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `since` | string | nie | Początek okresu: czas ISO 8601 albo liczba minut wstecz z przyrostkiem m (np. 30m). Domyślnie początek sesji. |
| `until` | string | nie | Koniec okresu: czas ISO 8601 albo liczba minut wstecz z przyrostkiem m. Domyślnie chwila bieżąca. |
| `tool` | string | nie | Zawęża wpisy do jednego narzędzia. Domyślnie wszystkie narzędzia. |
| `work_id` | string | nie | Zawęża wpisy do jednego zadania w tle (work-N). Domyślnie wszystkie zadania. |
| `format` | `text`, `json` | nie | Postać wyniku: text (zwięzłe wiersze) albo json (dane strukturalne). Domyślnie text. |

### `export`

zapis wyciągu do pliku JSONL w katalogu sesji

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `since` | string | nie | Początek okresu: czas ISO 8601 albo liczba minut wstecz z przyrostkiem m (np. 30m). Domyślnie początek sesji. |
| `until` | string | nie | Koniec okresu: czas ISO 8601 albo liczba minut wstecz z przyrostkiem m. Domyślnie chwila bieżąca. |
| `tool` | string | nie | Zawęża wpisy do jednego narzędzia. Domyślnie wszystkie narzędzia. |
| `work_id` | string | nie | Zawęża wpisy do jednego zadania w tle (work-N). Domyślnie wszystkie zadania. |
| `format` | `text`, `json` | nie | Postać wyniku: text (zwięzłe wiersze) albo json (dane strukturalne). Domyślnie text. |
| `event` | array<string> | nie | Nazwy zdarzeń do wyciągu (np. accept, finish, reject, path, stop, timer). Domyślnie wszystkie zdarzenia. |
| `seq_from` | integer | nie | Najmniejszy numer wpisu. Domyślnie pierwszy wpis. |
| `seq_to` | integer | nie | Największy numer wpisu. Domyślnie ostatni wpis. |

## Przykłady

SZKIELET: co najmniej dwa przykłady: blok json z wejściem wywołania i blok text z wynikiem.

## Zasady działania

SZKIELET: praca w tle, doręczenie wyniku zdarzeniem, limit 1000 znaków i plik pełnego wyniku; dla narzędzia zmieniającego treść: podgląd, alarm, cofanie.

## Pułapki i typowe błędy

SZKIELET: typowe błędy z kodami (np. `invalid_argument`) i sposób naprawy.

## Narzędzia powiązane

SZKIELET: lista narzędzi z pola related pliku tool.json z jednym zdaniem o każdym.
