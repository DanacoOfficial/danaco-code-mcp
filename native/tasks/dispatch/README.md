<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
# Przekazywanie zadań: `TaskDispatch`

Katalog `/danaco-nexus/danaco-projects/danaco-code-mcp/native/tasks/dispatch` zawiera narzędzie natywne programu `tasks`. Narzędzie przekazuje gotowe zadania sesji (status `pending`, zależności zamknięte) agentom w tle: każdemu zadaniu przydziela zakres zapisu i budżet, uruchamia agenta, ustawia przypisanie i status zadania, a po zakończeniu tur agentów rozlicza zadania. Działa wyłącznie w tle: `Executor.submit` zwraca potwierdzenie `work-N` od razu, wynik doręcza rdzeń zdarzeniem `result`. Narzędzie nie ma parametru oczekiwania.

## 1. Polecenia (parametr `action`, domyślnie `plan`)

| Polecenie | Skutek | Parametry |
|---|---|---|
| `plan` | podgląd bez skutków: zadania wybrane, zadania odroczone z powodem; zapisuje plan `dispatch-N` | parametry wyboru (sekcja 2) |
| `run` | przekazuje zadania agentom; zadanie `work-N` trwa do końca tur agentów | parametry wyboru albo `plan_id` |
| `resume` | wznawia przekazanie w stanie `interrupted`: rozlicza agentów zapisanych jako pracujący według ich bieżącego stanu i prowadzi dalsze fale; wymaga zgody jak `run` | `dispatch_id` (wymagany) |
| `status` | stan przekazania (`dispatch_id`) albo wykaz przekazań sesji | `dispatch_id` |
| `list` | wykaz przekazań sesji, po wierszu na przekazanie | — |
| `stop` | zatrzymuje agentów przekazania; ich zadania wracają do `pending` bez przypisania | `dispatch_id` (wymagany) |

Polecenia `status`, `list` i `stop` są sterujące (`control: true`): startują od razu, poza kolejką i limitami równoległości, także gdy trwa długie `run`. Polecenia `run` i `resume` należą do puli równoległości `agent` (limit `DANACO_TOOLS_CORE_WORK_POOL_LIMIT_AGENT`, domyślnie 16) i nie zajmują limitu wspólnego zadań (8).

## 2. Parametry

| Parametr | Typ | Znaczenie | Domyślnie |
|---|---|---|---|
| `tasks` | array numerów (1–200) | zadania do przekazania; niegotowe trafiają do odroczonych | wszystkie gotowe |
| `tags` | array napisów | wyłącznie zadania z co najmniej jednym z tagów | brak filtra |
| `min_priority` | `low`, `normal`, `high`, `urgent` | najniższy priorytet | `low` |
| `max_agents` | integer 1–64 | liczba zadań w jednej fali, przycinana do limitu Operatora | limit Operatora (4) |
| `budget_usd` | number ≥ 0 | budżet agenta zadania bez własnego budżetu | 0 (bez budżetu) |
| `budget_total_usd` | number ≥ 0 | budżet łączny przekazania; zadania ponad kwotę są odraczane | 0 (limit Operatora albo brak) |
| `default_scope` | array ścieżek bezwzględnych | zakres zapisu zadań bez własnego `write_scope` | brak |
| `type` | `ogolny`, `orkiestrator`, `planowanie`, `rozpoznanie`, `weryfikator`, `wykonawca` | typ agentów; `rozpoznanie`, `weryfikator`, `planowanie` nie wymagają zakresu zapisu | typ z roli albo konta |
| `role` | `researcher`, `executor`, `controller`, `debugger` | rola agentów | brak roli |
| `model`, `effort`, `directory`, `max_turns`, `worktree` | jak w `AgentStart` | ustawienia agentów | wartości roli albo konta |
| `instructions` | string (do 4000 zn.) | tekst dopisywany do zadania każdego agenta | brak |
| `on_done` | `review`, `complete` | skutek deklaracji `WYKONANE`: zadanie zostaje w toku do przeglądu albo zostaje zamknięte | `review` |
| `waves` | integer 1–10 | liczba fal; wymaga `on_done=complete` powyżej 1 | 1 |
| `plan_id` | `dispatch-N` | wykonuje dokładnie plan z polecenia `plan`; wyklucza parametry wyboru | brak |
| `dispatch_id` | `dispatch-N` | identyfikator przekazania dla `status`, `stop` i `resume` | brak |
| `max_chars` | integer ≥ 0 | limit znaków wyniku w kontekście (parametr wspólny rdzenia) | 1000 |

## 3. Wybór zadań

Kolejność: priorytet malejąco (`urgent`, `high`, `normal`, `low`), potem numer zadania rosnąco. Zadanie jest odraczane z jednym z powodów:

| Powód | Warunek |
|---|---|
| `nie istnieje`, `nie jest gotowe (status X)` | numer z `tasks` spoza listy gotowych zadań |
| `przypisane: X` | zadanie ma już przypisanie |
| `brak write_scope` | zadanie bez zakresu, brak `default_scope`, typ agenta nie jest tylko do odczytu |
| `write_scope względny: X` | ścieżka zakresu nie jest bezwzględna |
| `kolizja zakresu z zadaniem #N` albo `z agentem #N` | zakres nachodzi na zadanie wybrane wcześniej albo na pracującego agenta |
| `brak budżetu zadania przy limicie łącznym`, `budżet łączny wyczerpany` | budżet łączny ustawiony, a zadanie nie ma budżetu albo przekracza wolną kwotę |
| `limit agentów (N)` | fala jest pełna |

## 4. Zadanie agenta i rozliczenie

Agent dostaje zadanie samowystarczalne: temat, opis, kryterium ukończenia (`done_when`), zakres zapisu, budżet, `instructions` oraz wymóg zakończenia odpowiedzi wierszem `WYNIK: WYKONANE` albo `WYNIK: NIEWYKONANE`. Przy starcie zadanie dostaje status `in_progress` i przypisanie równe numerowi agenta.

| Koniec tury agenta | Stan pozycji | Zmiana zadania |
|---|---|---|
| `WYNIK: WYKONANE`, `on_done=complete` | `completed` | status `completed` |
| `WYNIK: WYKONANE`, `on_done=review` | `review` | notatka; status `in_progress` |
| brak deklaracji | `review` | notatka `brak deklaracji wyniku` |
| `WYNIK: NIEWYKONANE`, błąd, zatrzymanie albo utrata agenta | `blocked` | status `blocked` z notatką |
| odmowa startu agenta | `failed` | bez zmian (zadanie pozostaje gotowe) |
| zatrzymanie przekazania | `released` | status `pending`, przypisanie usunięte |
| `WYNIK: WYKONANE`, `on_done=complete`, lista zadań odrzuca zamknięcie (zadanie ze sprawdzalnym `done_when` wymaga dowodu) | `review` z powodem `zamknięcie odrzucone: …` | notatka; status `in_progress`; zamknięcie przez `TaskUpdate` po zapisaniu dowodu |

Błąd usługi `tasks` przy zmianie zadania (zadanie usunięte w trakcie, magazyn zajęty) nie przerywa przekazania: powód trafia do wiersza pozycji (`lista zadań: …` albo `przypisanie nieudane: …`), a pozostałe zadania są rozliczane.

Fale: przy `waves` powyżej 1 po zakończeniu fali narzędzie wyznacza plan ponownie i przekazuje zadania odblokowane zamknięciem poprzednich, do wyczerpania zadań albo limitu fal.

## 5. Wynik

```
dispatch-1 failed: 3 przekazane (2 completed, 1 blocked), 1 odroczone, 0.71 USD, 2 fale
#12 → #4 completed 0.30 USD — pierwszy wiersz wyniku agenta
#13 → #5 blocked — agent: error; pierwszy wiersz wyniku agenta
#15 → #6 completed 0.41 USD — pierwszy wiersz wyniku agenta
odroczone: #14 kolizja zakresu z zadaniem #12
```

Stan przekazania: `planned`, `running`, `done` (każda pozycja `completed` albo `review`), `failed`, `stopped`, a w `status` i `list` także `interrupted` (przekazanie zapisane jako działające, którego nie prowadzi ten proces ani inny żywy proces sesji zapisany w polu `pid` stanu). Przekazanie `interrupted` wznawia `resume`, a zamyka `stop`. Równoległe wywołania `run` dostają różne identyfikatory, a ten sam `plan_id` wykonuje się raz (drugie wywołanie dostaje `ERR stale_plan`). Dane strukturalne (`data`): `dispatch_id`, `state`, `spent_usd`, `state_path`, `agents`. Stan trwały: `$DANACO_SESSION/native/tasks/dispatch/dispatch-N.json`.

## 6. Przykłady

```json
{ "tags": ["api"], "type": "wykonawca", "budget_usd": 0.5, "budget_total_usd": 2 }
```

```json
{ "action": "run", "plan_id": "dispatch-1" }
```

```json
{ "action": "run", "on_done": "complete", "waves": 3, "max_agents": 2, "instructions": "Bez zmian w publicznym API. Uruchom testy modułu przed deklaracją wyniku." }
```

## 7. Sterowanie Operatora

| Zmienna | Znaczenie | Domyślnie |
|---|---|---|
| `DANACO_TOOLS_TASKS_DISPATCH_MAX_AGENTS` | górna granica `max_agents`; 0 oznacza brak limitu | 4 |
| `DANACO_TOOLS_TASKS_DISPATCH_BUDGET_USD_MAX` | górna granica budżetu jednego zadania i budżet domyślny | 0 (brak) |
| `DANACO_TOOLS_TASKS_DISPATCH_BUDGET_TOTAL_USD` | górna granica budżetu łącznego i budżet łączny domyślny | 0 (brak) |
| `DANACO_TOOLS_TASKS_DISPATCH_MAX_WAVES` | górna granica `waves` | 5 |

Agent nie ma parametru, który znosi te limity.

## 8. Usługi wymagane od integratora

Typy interfejsów: `/danaco-nexus/danaco-projects/danaco-code-mcp/native/tasks/dispatch/ports.ts` (eksportowane także z `index.ts`).

| Usługa (`context.service`) | Typ | Zakres |
|---|---|---|
| `tasks` | `TasksPort` | `ready()` (zadania `pending` bez otwartych blokad, z polami `id`, `subject`, `description`, `status`, `priority`, `tags`, `owner`, `done_when`, `write_scope`, `budget_usd`), `get(numer)`, `update({ taskId, status, owner, note })` (kształt wspólny z interfejsem `tasks` programu `agents`) |
| `agents` | `AgentsPort` | `start(żądanie)` (bez czekania na koniec tury; żądanie niesie pole `tasks` z numerem zadania), `get(numer)`, `list()` (z `write_scope` pracujących agentów), `stop(numer, powód)`, `subscribe(słuchacz)` |

## 9. Testy

```bash
cd /danaco-nexus/danaco-projects/danaco-code-mcp/native
. /etc/profile.d/51-danaco-cache.sh
bun test tasks/dispatch --coverage
```

Testy używają zaślepek usług `tasks` i `agents` (`tests/stubs.ts` w tym katalogu) i nie uruchamiają agentów.
