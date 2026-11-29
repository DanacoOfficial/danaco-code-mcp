<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
# Orkiestracja agentów: `AgentWorkflow` i `AgentWait`

Katalog `/danaco-nexus/danaco-projects/danaco-code-mcp/native/agents/orchestration` zawiera dwa narzędzia natywne programu `agents`. Oba działają wyłącznie w tle: `Executor.submit` zwraca potwierdzenie `work-N` od razu, a wynik doręcza rdzeń zdarzeniem `result`. Żadne z nich nie ma parametru oczekiwania.

## 1. `AgentWorkflow`

Uruchamia drzewo workflow złożone z agentów w tle. Zadanie `work-N` polecenia `run` trwa tyle, co drzewo; po jego zakończeniu agent wywołujący dostaje jedno zdarzenie z rozliczeniem wszystkich węzłów. W trakcie pracy rdzeń sam wysyła zdarzenie `timer` po 60 s i zdarzenia `status` z notatką postępu (`wf-1: 2/5 agentów, działa: a, b; 0.31 USD`).

### 1.1 Węzły drzewa

| Węzeł | Pola | Działanie |
|---|---|---|
| agent | `task` (wymagane), `id`, `description`, `type`, `role`, `model`, `effort`, `directory`, `max_turns`, `budget_usd`, `write_scope`, `worktree` | jeden agent w tle; pola odpowiadają parametrom `AgentStart` |
| wachlarz (`fanout`) | `children` (wymagane), `id`, `max_parallel`, `min_success` | dzieci równolegle; powodzenie, gdy udało się co najmniej `min_success` dzieci (domyślnie wszystkie) |
| potok (`pipeline`) | `steps` (wymagane), `id` | kroki po kolei; nieudany krok pomija pozostałe |
| panel sędziów (`panel`) | `judges` (wymagane, wyłącznie agenci), `id`, `quorum`, `early_stop` | sędziowie równolegle; każdy kończy odpowiedź wierszem `WERDYKT: TAK` albo `WERDYKT: NIE`; panel zatwierdza przy `quorum` głosów TAK (domyślnie większość) |

Pole `kind` (`agent`, `fanout`, `pipeline`, `panel`) jest opcjonalne: rodzaj wynika z pola `task`, `children`, `steps` albo `judges`. Napis w miejscu węzła oznacza agenta z tym zadaniem. Węzeł bez `id` dostaje identyfikator `n1`, `n2`, … w kolejności zapisu.

Wstawki w polu `task`: `{{input}}` (parametr `input`), `{{previous}}` (wynik poprzedniego kroku potoku, przekazywany także dzieciom wachlarza i sędziom panelu), `{{node:id}}` (wynik wskazanego węzła). Wynik przekazywany następnemu agentowi jest skracany do `handoff_chars` znaków ze wskazaniem pliku pełnego wyniku.

`early_stop` (domyślnie `true`) zatrzymuje sędziów, których głos nie zmieni już werdyktu, co oszczędza budżet.

### 1.2 Polecenia (parametr `action`, domyślnie `run`)

| Polecenie | Skutek | Parametry |
|---|---|---|
| `run` | uruchamia drzewo | `tree` albo `shape` z `tasks`; `defaults`, `name`, `input`, `max_parallel`, `budget_usd`, `handoff_chars` |
| `plan` | waliduje drzewo i pokazuje plan bez uruchamiania agentów | `tree` albo `shape` z `tasks`; `defaults`, `max_parallel`, `budget_usd` |
| `resume` | wznawia workflow od węzłów niezakończonych; agent nadal działający zostaje podłączony ponownie | `workflow_id` (wymagany), `rerun`, `max_parallel`, `budget_usd` |
| `status` | zapisany stan drzewa albo wynik jednego węzła | `workflow_id` (wymagany), `node` |
| `list` | wykaz workflow sesji | — |
| `stop` | zatrzymuje workflow i jego agentów | `workflow_id` (wymagany), `reason` |

### 1.3 Parametry

| Parametr | Typ | Znaczenie | Domyślnie |
|---|---|---|---|
| `tree` | object | drzewo węzłów (sekcja 1.1) | brak (wymagany, gdy `shape` jest pominięty) |
| `shape` | `fanout`, `pipeline`, `panel` | kształt drzewa składanego z listy `tasks` | brak |
| `tasks` | array napisów (1–64) | zadania agentów dla `shape` | brak |
| `defaults` | object | pola agenta stosowane do każdego węzła agenta, który ich nie podaje (bez `task`) | brak |
| `name` | string (do 80 zn.) | nazwa do wykazu | brak |
| `input` | string | tekst wejściowy dla `{{input}}` | pusty |
| `max_parallel` | integer 1–64 | liczba agentów pracujących jednocześnie, przycinana do limitu Operatora | limit Operatora (4) |
| `budget_usd` | number ≥ 0 | budżet łączny; agent bez własnego budżetu dostaje równą część wolnej kwoty | 0 (limit Operatora albo brak limitu) |
| `handoff_chars` | integer 200–20000 | liczba znaków wyniku węzła przekazywana następnemu agentowi | 2000 |
| `workflow_id` | `wf-N` | identyfikator workflow | brak (wymagany) |
| `rerun` | array napisów | węzły zakończone do ponownego wykonania wraz z poddrzewem | brak |
| `node` | string | węzeł, którego wynik zwraca `status` | brak |
| `reason` | string (do 200 zn.) | powód zatrzymania do dziennika audytu | zatrzymanie workflow |
| `max_chars` | integer ≥ 0 | limit znaków wyniku w kontekście (parametr wspólny rdzenia) | 1000 |

### 1.4 Wynik

```
wf-1 failed: 3/5 agentów, 0.84/2.00 USD, 3 min 2 s
nieudane: review (WERDYKT: NIE (1/3, kworum 2))
pominięte: 1
n1 pipeline failed — krok review: WERDYKT: NIE (1/3, kworum 2)
  plan agent done #1 0.10 USD
  review panel failed — WERDYKT: NIE (1/3, kworum 2)
    j1 agent done #2 0.20 USD — TAK
  ...
wynik:
<wynik korzenia>
```

Pierwszy wiersz: identyfikator, stan (`done`, `failed`, `stopped`, `budget`, a w `status` także `running` i `interrupted`), liczba agentów zakończonych powodzeniem, koszt i czas. Dane strukturalne (`data`): `workflow_id`, `state`, `spent_usd`, `state_path`, `agents`. Stan trwały: `$DANACO_SESSION/native/agents/workflow/wf-N.json`, zapisywany po każdej zmianie stanu węzła.

### 1.5 Budżet, wznowienie, zatrzymanie

- Budżet: przed startem agenta narzędzie wylicza wolną kwotę (budżet łączny minus koszty zakończonych agentów i rezerwy pracujących). Agent z własnym `budget_usd` dostaje najwyżej wolną kwotę; agent bez własnego budżetu dostaje wolną kwotę podzieloną przez liczbę agentów jeszcze nieuruchomionych. Po wyczerpaniu kolejne węzły mają stan `skipped`, a workflow stan `budget`.
- Wznowienie: `resume` zostawia węzły `done`, pozostałe wykonuje ponownie; koszt poprzednich przebiegów węzłów powtarzanych pozostaje w sumie. Workflow ze stanem `budget` wymaga większego `budget_usd`. Przebieg zapisany jako `running`, którego proces już nie prowadzi, ma w `status` stan `interrupted`.
- Zatrzymanie: polecenie `stop` albo zatrzymanie zadania `work-N` narzędziem `Work` zatrzymuje pracujących agentów i kończy przebieg stanem `stopped`.
- Kolejka i limity: polecenia `status`, `list`, `plan` i `stop` są sterujące (`control` na poleceniu) i startują od razu, także gdy limit równoległości jest zajęty; `run` i `resume` należą do puli `agent` rdzenia (limit `DANACO_TOOLS_CORE_WORK_POOL_LIMIT_AGENT`, domyślnie 16) i nie zajmują limitu wspólnego `WORK_PARALLEL`.
- Walidacja zwraca wszystkie naruszenia naraz (`ERR invalid_tree`), w tym kolizję `write_scope` agentów pracujących równolegle.

### 1.6 Przykłady

```json
{ "shape": "fanout", "tasks": ["Przejrzyj moduł /srv/app/a.", "Przejrzyj moduł /srv/app/b."], "defaults": { "type": "rozpoznanie" }, "budget_usd": 1 }
```

```json
{ "tree": { "steps": [
    { "id": "plan", "task": "Zaplanuj zmianę: {{input}}", "type": "planowanie" },
    { "children": [
        { "id": "api", "task": "Wykonaj część API planu:\n{{previous}}", "write_scope": ["/srv/app/api"] },
        { "id": "ui", "task": "Wykonaj część UI planu:\n{{previous}}", "write_scope": ["/srv/app/ui"] } ] },
    { "id": "review", "quorum": 2, "judges": ["Oceń zgodność z planem {{node:plan}}:\n{{previous}}", "Oceń testy:\n{{previous}}", "Oceń bezpieczeństwo:\n{{previous}}"] } ] },
  "input": "eksport raportów do CSV", "max_parallel": 3, "budget_usd": 4 }
```

```json
{ "action": "resume", "workflow_id": "wf-1", "rerun": ["ui"], "budget_usd": 6 }
```

## 2. `AgentWait`

Rejestruje barierę na zbiorze agentów w tle i kończy wywołanie od razu. Po rozstrzygnięciu warunku rdzeń doręcza dokładnie jedno zdarzenie `notice` z tematem `barrier`: `id`, `tool` i `command` wskazują wywołanie, które barierę zarejestrowało (`work-N AgentWait register [barrier]`), `text` niesie stan bariery i agentów, a `data` pola `barrier_id`, `state`, `agents`. Zdarzenie nie tworzy dodatkowego zadania i nie wymaga usługi `executor`. Narzędzie nie czeka i nie odpytuje: stan agentów dostaje z subskrypcji usługi `agents`, a termin odlicza `context.clock`.

### 2.1 Polecenia (parametr `action`, domyślnie `register`)

| Polecenie | Skutek | Parametry |
|---|---|---|
| `register` | rejestruje barierę i kończy wywołanie | `agents`, `mode`, `count`, `success_only`, `deadline_s`, `label` |
| `status` | bieżący stan bariery i agentów | `barrier_id` (wymagany) |
| `list` | wykaz barier czynnych albo wszystkich | `all` |
| `cancel` | anuluje barierę; zdarzenie nie nadejdzie | `barrier_id` (wymagany) |

### 2.2 Parametry

| Parametr | Typ | Znaczenie | Domyślnie |
|---|---|---|---|
| `agents` | array liczb (1–64) | numery agentów objętych barierą | wszyscy działający agenci sesji |
| `mode` | `all`, `any`, `count` | wszyscy zakończyli, dowolny zakończył, zakończyło co najmniej `count` | `all` |
| `count` | integer 1–64 | wymagana liczba agentów dla `mode=count` (N z M) | brak (wymagany dla `count`) |
| `success_only` | boolean | liczy wyłącznie agentów zakończonych powodzeniem | `false` |
| `deadline_s` | number 1–86400 | termin, po którym bariera zamyka się stanem `expired` | brak (limit Operatora, o ile ustawiony) |
| `label` | string (do 80 zn.) | etykieta w zdarzeniu i wykazie | brak |
| `barrier_id` | `wait-N` | identyfikator bariery | brak (wymagany) |
| `all` | boolean | wykaz obejmuje bariery rozstrzygnięte i anulowane | `false` |

### 2.3 Stany i wynik

Stany bariery: `waiting`, `met` (warunek spełniony), `expired` (termin), `unreachable` (przy `success_only` warunek nie może się już spełnić; stan jest w tekście i w `data.state` zdarzenia, a polecenie `status` zwraca wtedy `isError`), `cancelled`.

```
wait-1 met (2 z 3): 2/3 zakończonych, po 4 min 2 s, przegląd
#4 done 0.21 USD — pierwszy wiersz wyniku agenta
#5 error — pierwszy wiersz wyniku agenta
#6 running
```

Warunek rozstrzygnięty już przy rejestracji jest zwracany w wyniku rejestracji i nie daje drugiego zdarzenia. Stan trwały: `$DANACO_SESSION/native/agents/wait/wait-N.json`; bariery czynne zapisane w sesji są uzbrajane ponownie przy pierwszym wywołaniu narzędzia po ponownym uruchomieniu procesu (zdarzenie niesie wtedy identyfikator tego wywołania). Bariery uzbrojone są prowadzone osobno dla każdego katalogu sesji, więc kilka sesji w jednym procesie nie dzieli zdarzeń, a każda bariera jest uzbrojona dokładnie raz niezależnie od tego, czy usługa `agents` powstaje dla każdego wywołania. `disarmSession(katalogSesji)` z `barrier.ts` zwalnia subskrypcje i terminy barier sesji bez zmiany zapisu.

### 2.4 Przykłady

```json
{ "agents": [4, 5, 6], "mode": "count", "count": 2, "deadline_s": 900, "label": "przegląd" }
```

```json
{ "mode": "any", "success_only": true }
```

## 3. Sterowanie Operatora

| Zmienna | Znaczenie | Domyślnie |
|---|---|---|
| `DANACO_TOOLS_AGENTS_WORKFLOW_MAX_PARALLEL` | górna granica `max_parallel` | 4 |
| `DANACO_TOOLS_AGENTS_WORKFLOW_MAX_AGENTS` | najwyższa liczba agentów w drzewie | 32 |
| `DANACO_TOOLS_AGENTS_WORKFLOW_MAX_DEPTH` | najwyższa głębokość drzewa | 8 |
| `DANACO_TOOLS_AGENTS_WORKFLOW_BUDGET_USD` | górna granica budżetu łącznego i budżet domyślny | 0 (brak) |
| `DANACO_TOOLS_AGENTS_WAIT_MAX_ACTIVE` | najwyższa liczba czynnych barier | 32 |
| `DANACO_TOOLS_AGENTS_WAIT_DEADLINE_MAX_S` | górna granica terminu i termin domyślny | 0 (brak) |

Agent nie ma parametru, który znosi te limity. Przed uruchomieniem agentów `AgentWorkflow` pobiera zgodę `context.permission`.

## 4. Usługi wymagane od integratora

Typy interfejsów: `/danaco-nexus/danaco-projects/danaco-code-mcp/native/agents/orchestration/ports.ts` (eksportowane także z `index.ts`).

| Usługa (`context.service`) | Typ | Zakres | Korzysta |
|---|---|---|---|
| `agents` | `AgentsPort` | `start(żądanie)` (zwraca stan po uruchomieniu, bez czekania na koniec tury), `get(numer)`, `list()`, `stop(numer, powód)`, `subscribe(słuchacz)` (każda zmiana stanu agenta; zwraca funkcję wypisującą) | `AgentWorkflow`, `AgentWait` |

Stan agenta (`AgentSnapshot`): `number`, `state` (`running`, `done`, `error`, `stopped`, `lost`), `description`, `cost_usd`, `turns`, `result`, `result_path`, `write_scope`.

## 5. Testy

```bash
cd /danaco-nexus/danaco-projects/danaco-code-mcp/native
. /etc/profile.d/51-danaco-cache.sh
bun test agents/orchestration --coverage
```

Testy używają zaślepki usługi `agents` (`tests/stubs.ts` w tym katalogu) i nie uruchamiają agentów.
