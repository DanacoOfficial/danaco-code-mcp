---
name: task-get
description: "SZKIELET: co narzędzie robi oraz frazy wyzwalające w cudzysłowach „…”."
license: "Plik LICENSE pluginu task"
metadata:
  tool: TaskGet
  plugin: task
  version: "1.1.0"
---

# TaskGet

## Do czego służy

SZKIELET: dwa–cztery zdania: co narzędzie robi, na czym działa i co zwraca.

## Kiedy używać, a kiedy innego narzędzia

SZKIELET: tabela „Zadanie | Narzędzie” z wierszami dla tego narzędzia i dla narzędzi, z którymi bywa mylone.

## Polecenia i parametry

SZKIELET: sprawdź tabele z kodu, dopisz znaczenie wartości i zależności między parametrami.

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `taskId` | string albo integer | nie | Numer zadania (do 9 cyfr). Domyślnie brak (wymagany, gdy ids jest pominięty). |
| `ids` | array<string,integer> | nie | Dodatkowe numery zadań w tym samym wywołaniu. Domyślnie brak. |
| `history` | `none`, `last`, `full` | nie | Zakres historii: none, last (ostatni wpis) albo full. Domyślnie last. |
| `since_rev` | integer | nie | Zwraca wpisy historii nowsze niż podana rewizja zadania; 0 wyłącza filtr. Domyślnie 0. |
| `with_blockers` | boolean | nie | Dopisuje status i temat zadań blokujących. Domyślnie false. |
| `with_evidence` | boolean | nie | Dopisuje dowody powiązane z zadaniem i ich aktualność (usługa verify). Domyślnie false. |
| `with_work` | boolean | nie | Dopisuje stan zadań w tle z work_ids oraz stan przypisanego agenta (usługa agents). Domyślnie false. |
| `fields` | array<string> | nie | Nazwy pól do zwrócenia zamiast karty (na przykład status, priority, blockedBy). Domyślnie wszystkie. |
| `unchanged_since` | string | nie | Rewizja magazynu z poprzedniego wyniku (r12); bez zmian zadań zwraca samo potwierdzenie. Domyślnie brak. |
| `verbosity` | `quiet`, `normal`, `verbose` | nie | Szczegółowość wyniku: quiet, normal albo verbose. Domyślnie normal. |
| `format` | `text`, `compact`, `json`, `markdown` | nie | Postać wyniku: text (zwarta; compact to ta sama postać), json albo markdown. Domyślnie text. |

## Przykłady

SZKIELET: co najmniej dwa przykłady: blok json z wejściem wywołania i blok text z wynikiem.

## Zasady działania

SZKIELET: praca w tle, doręczenie wyniku zdarzeniem, limit 1000 znaków i plik pełnego wyniku; dla narzędzia zmieniającego treść: podgląd, alarm, cofanie.

## Pułapki i typowe błędy

SZKIELET: typowe błędy z kodami (np. `invalid_argument`) i sposób naprawy.

## Narzędzia powiązane

SZKIELET: lista narzędzi z pola related pliku tool.json z jednym zdaniem o każdym.
