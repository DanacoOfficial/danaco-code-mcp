---
name: agent-wait
description: "SZKIELET: co narzędzie robi oraz frazy wyzwalające w cudzysłowach „…”."
license: "Plik LICENSE pluginu agent"
metadata:
  tool: AgentWait
  plugin: agent
  version: "1.1.0"
---

# AgentWait

## Do czego służy

SZKIELET: dwa–cztery zdania: co narzędzie robi, na czym działa i co zwraca.

## Kiedy używać, a kiedy innego narzędzia

SZKIELET: tabela „Zadanie | Narzędzie” z wierszami dla tego narzędzia i dla narzędzi, z którymi bywa mylone.

## Polecenia i parametry

SZKIELET: sprawdź tabele z kodu, dopisz znaczenie wartości i zależności między parametrami.

Polecenie wybiera parametr `action` (domyślnie `register`).

### `register`

rejestruje barierę i kończy wywołanie

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `agents` | array<integer> | nie | Numery agentów objętych barierą. Domyślnie wszyscy działający agenci sesji. |
| `mode` | `all`, `any`, `count` | nie | Warunek: all (wszyscy zakończyli), any (dowolny zakończył), count (zakończyło co najmniej count agentów). Domyślnie all. |
| `count` | integer | nie | Wymagana liczba zakończonych agentów dla mode=count. Domyślnie brak (wymagany dla count). |
| `success_only` | boolean | nie | Liczy wyłącznie agentów zakończonych powodzeniem; warunek niemożliwy do spełnienia zamyka barierę stanem unreachable. Domyślnie false. |
| `deadline_s` | number | nie | Termin w sekundach, po którym bariera zamyka się stanem expired z bieżącym stanem agentów. Domyślnie brak (limit Operatora, o ile ustawiony). |
| `label` | string | nie | Etykieta bariery widoczna w zdarzeniu i wykazie. Domyślnie brak. |

### `status`

zwraca bieżący stan bariery i agentów

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `barrier_id` | string | tak | Identyfikator bariery z wyniku rejestracji albo wykazu. Domyślnie brak (wymagany). |

### `list`

wykaz barier sesji

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `all` | boolean | nie | Obejmuje także bariery rozstrzygnięte i anulowane. Domyślnie false. |

### `cancel`

anuluje barierę bez zdarzenia

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `barrier_id` | string | tak | Identyfikator bariery z wyniku rejestracji albo wykazu. Domyślnie brak (wymagany). |

## Przykłady

SZKIELET: co najmniej dwa przykłady: blok json z wejściem wywołania i blok text z wynikiem.

## Zasady działania

SZKIELET: praca w tle, doręczenie wyniku zdarzeniem, limit 1000 znaków i plik pełnego wyniku; dla narzędzia zmieniającego treść: podgląd, alarm, cofanie.

## Pułapki i typowe błędy

SZKIELET: typowe błędy z kodami (np. `invalid_argument`) i sposób naprawy.

## Narzędzia powiązane

SZKIELET: lista narzędzi z pola related pliku tool.json z jednym zdaniem o każdym.
