---
name: agent-workflow
description: "SZKIELET: co narzędzie robi oraz frazy wyzwalające w cudzysłowach „…”."
license: "Plik LICENSE pluginu agent"
metadata:
  tool: AgentWorkflow
  plugin: agent
  version: "1.1.0"
---

# AgentWorkflow

## Do czego służy

SZKIELET: dwa–cztery zdania: co narzędzie robi, na czym działa i co zwraca.

## Kiedy używać, a kiedy innego narzędzia

SZKIELET: tabela „Zadanie | Narzędzie” z wierszami dla tego narzędzia i dla narzędzi, z którymi bywa mylone.

## Polecenia i parametry

SZKIELET: sprawdź tabele z kodu, dopisz znaczenie wartości i zależności między parametrami.

Polecenie wybiera parametr `action` (domyślnie `run`).

### `run`

uruchamia drzewo workflow

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `tree` | object | nie | Drzewo workflow. Węzły: agent {task, id, description, type, role, model, effort, directory, max_turns, budget_usd, write_scope, worktree}, wachlarz {children, max_parallel, min_success}, potok {steps}, panel sędziów {judges, quorum, early_stop}; napis w miejscu węzła oznacza agenta z tym zadaniem. W task działają wstawki {{input}}, {{previous}} i {{node:id}}. Domyślnie brak (wymagany, gdy shape jest pominięty). |
| `shape` | `fanout`, `pipeline`, `panel` | nie | Kształt drzewa składanego z listy tasks: wachlarz, potok albo panel sędziów. Domyślnie brak. |
| `tasks` | array<string> | nie | Zadania agentów dla parametru shape, po jednym na agenta. Domyślnie brak. |
| `defaults` | object | nie | Pola agenta stosowane do każdego węzła agenta, który ich nie podaje (bez task). Domyślnie brak. |
| `max_parallel` | integer | nie | Najwyższa liczba agentów workflow pracujących jednocześnie, przycinana do limitu Operatora. Domyślnie limit Operatora (4). |
| `budget_usd` | number | nie | Budżet łączny workflow w USD; agent bez własnego budżetu dostaje równą część wolnej kwoty, a po wyczerpaniu dalsze węzły są pomijane. Domyślnie 0 (limit Operatora albo brak limitu). |
| `name` | string | nie | Nazwa workflow do wykazu. Domyślnie brak. |
| `input` | string | nie | Tekst wejściowy dostępny w zadaniach jako {{input}} i jako {{previous}} pierwszego kroku. Domyślnie pusty. |
| `handoff_chars` | integer | nie | Najwyższa liczba znaków wyniku węzła przekazywana następnemu agentowi. Domyślnie 2000. |

### `plan`

waliduje drzewo i pokazuje plan bez uruchamiania agentów

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `tree` | object | nie | Drzewo workflow. Węzły: agent {task, id, description, type, role, model, effort, directory, max_turns, budget_usd, write_scope, worktree}, wachlarz {children, max_parallel, min_success}, potok {steps}, panel sędziów {judges, quorum, early_stop}; napis w miejscu węzła oznacza agenta z tym zadaniem. W task działają wstawki {{input}}, {{previous}} i {{node:id}}. Domyślnie brak (wymagany, gdy shape jest pominięty). |
| `shape` | `fanout`, `pipeline`, `panel` | nie | Kształt drzewa składanego z listy tasks: wachlarz, potok albo panel sędziów. Domyślnie brak. |
| `tasks` | array<string> | nie | Zadania agentów dla parametru shape, po jednym na agenta. Domyślnie brak. |
| `defaults` | object | nie | Pola agenta stosowane do każdego węzła agenta, który ich nie podaje (bez task). Domyślnie brak. |
| `max_parallel` | integer | nie | Najwyższa liczba agentów workflow pracujących jednocześnie, przycinana do limitu Operatora. Domyślnie limit Operatora (4). |
| `budget_usd` | number | nie | Budżet łączny workflow w USD; agent bez własnego budżetu dostaje równą część wolnej kwoty, a po wyczerpaniu dalsze węzły są pomijane. Domyślnie 0 (limit Operatora albo brak limitu). |

### `resume`

wznawia workflow od węzłów niezakończonych

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `workflow_id` | string | tak | Identyfikator workflow z wyniku uruchomienia albo wykazu. Domyślnie brak (wymagany). |
| `rerun` | array<string> | nie | Identyfikatory węzłów zakończonych do ponownego wykonania wraz z poddrzewem. Domyślnie brak. |
| `max_parallel` | integer | nie | Najwyższa liczba agentów workflow pracujących jednocześnie, przycinana do limitu Operatora. Domyślnie limit Operatora (4). |
| `budget_usd` | number | nie | Budżet łączny workflow w USD; agent bez własnego budżetu dostaje równą część wolnej kwoty, a po wyczerpaniu dalsze węzły są pomijane. Domyślnie 0 (limit Operatora albo brak limitu). |

### `status`

zwraca zapisany stan workflow albo wynik jednego węzła

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `workflow_id` | string | tak | Identyfikator workflow z wyniku uruchomienia albo wykazu. Domyślnie brak (wymagany). |
| `node` | string | nie | Identyfikator węzła, którego wynik ma zostać zwrócony. Domyślnie brak (stan całego drzewa). |

### `list`

wykaz workflow sesji

Bez parametrów.

### `stop`

zatrzymuje workflow i jego agentów

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `workflow_id` | string | tak | Identyfikator workflow z wyniku uruchomienia albo wykazu. Domyślnie brak (wymagany). |
| `reason` | string | nie | Powód zatrzymania zapisywany w dzienniku. Domyślnie zatrzymanie workflow. |

## Przykłady

SZKIELET: co najmniej dwa przykłady: blok json z wejściem wywołania i blok text z wynikiem.

## Zasady działania

SZKIELET: praca w tle, doręczenie wyniku zdarzeniem, limit 1000 znaków i plik pełnego wyniku; dla narzędzia zmieniającego treść: podgląd, alarm, cofanie.

## Pułapki i typowe błędy

SZKIELET: typowe błędy z kodami (np. `invalid_argument`) i sposób naprawy.

## Narzędzia powiązane

SZKIELET: lista narzędzi z pola related pliku tool.json z jednym zdaniem o każdym.
