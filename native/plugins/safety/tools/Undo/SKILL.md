---
name: undo
description: "SZKIELET: co narzędzie robi oraz frazy wyzwalające w cudzysłowach „…”."
license: "Plik LICENSE pluginu safety"
metadata:
  tool: Undo
  plugin: safety
  version: "1.1.0"
---

# Undo

## Do czego służy

SZKIELET: dwa–cztery zdania: co narzędzie robi, na czym działa i co zwraca.

## Kiedy używać, a kiedy innego narzędzia

SZKIELET: tabela „Zadanie | Narzędzie” z wierszami dla tego narzędzia i dla narzędzi, z którymi bywa mylone.

## Polecenia i parametry

SZKIELET: sprawdź tabele z kodu, dopisz znaczenie wartości i zależności między parametrami.

Polecenie wybiera parametr `action` (domyślnie `last`).

### `last`

cofa ostatnią operację sesji (operacje cofające są pomijane)

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `force` | boolean | nie | Cofa mimo konfliktu z późniejszą zmianą pliku; bieżąca treść trafia do migawki i daje się przywrócić. Domyślnie false. |
| `dry_run` | boolean | nie | Zwraca podgląd z identyfikatorem planu bez zmiany plików. Domyślnie false. |
| `plan_id` | string | nie | Identyfikator planu z podglądu; wykonuje cofnięcie opisane planem. Domyślnie brak. |

### `operation`

cofa operację o podanym identyfikatorze, także operację cofającą (ponowienie)

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `force` | boolean | nie | Cofa mimo konfliktu z późniejszą zmianą pliku; bieżąca treść trafia do migawki i daje się przywrócić. Domyślnie false. |
| `dry_run` | boolean | nie | Zwraca podgląd z identyfikatorem planu bez zmiany plików. Domyślnie false. |
| `plan_id` | string | nie | Identyfikator planu z podglądu; wykonuje cofnięcie opisane planem. Domyślnie brak. |
| `operation_id` | string | tak | Identyfikator operacji z wykazu (op-N). Domyślnie brak (wymagany). |

### `file`

cofa wszystkie zmiany jednego pliku od wskazanego momentu

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `force` | boolean | nie | Cofa mimo konfliktu z późniejszą zmianą pliku; bieżąca treść trafia do migawki i daje się przywrócić. Domyślnie false. |
| `dry_run` | boolean | nie | Zwraca podgląd z identyfikatorem planu bez zmiany plików. Domyślnie false. |
| `plan_id` | string | nie | Identyfikator planu z podglądu; wykonuje cofnięcie opisane planem. Domyślnie brak. |
| `file_path` | string | tak | Ścieżka pliku. Domyślnie brak. |
| `since` | string | nie | Początek zakresu: identyfikator operacji (op-N) albo czas ISO 8601. Domyślnie początek sesji. |

### `list`

wykaz operacji od najnowszej

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `file_path` | string | nie | Ścieżka pliku. Domyślnie brak. |
| `limit` | integer | nie | Najwyższa liczba operacji w wykazie. Domyślnie 20. |
| `deleted` | boolean | nie | Zawęża wykaz do operacji z usunięciami (zawartość kosza sesji). Domyślnie false. |

### `show`

szczegóły operacji z różnicą treści

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `operation_id` | string | tak | Identyfikator operacji z wykazu (op-N). Domyślnie brak (wymagany). |

## Przykłady

SZKIELET: co najmniej dwa przykłady: blok json z wejściem wywołania i blok text z wynikiem.

## Zasady działania

SZKIELET: praca w tle, doręczenie wyniku zdarzeniem, limit 1000 znaków i plik pełnego wyniku; dla narzędzia zmieniającego treść: podgląd, alarm, cofanie.

## Pułapki i typowe błędy

SZKIELET: typowe błędy z kodami (np. `invalid_argument`) i sposób naprawy.

## Narzędzia powiązane

SZKIELET: lista narzędzi z pola related pliku tool.json z jednym zdaniem o każdym.
