<!-- Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official -->
# Program Tasks — przekazywanie zadań

| | |
|---|---|
| **Klucz programu** | `tasks` |
| **Katalog** | `native/tasks/dispatch` (eksport `tools` z `index.ts`) |
| **Licencja** | `native/tasks/dispatch/LICENSE` |
| **Rola** | przekazanie gotowych zadań sesji agentom w tle z zakresem zapisu i budżetem |
| **Obszar sesji** | `$DANACO_SESSION/native/tasks/dispatch/` (plany i rozliczenia przekazań) |
| **Opis narzędzia** | `native/tasks/dispatch/README.md` |

## Narzędzia

| Narzędzie | Nazwa MCP | Polecenia | Licencja | Status |
|---|---|---|---|---|
| `TaskDispatch` | brak odpowiednika (nowe); łączy `TaskList` (`danaco_task_list`, filtr `ready`) z `AgentStart` (`danaco_agent_start`) | `plan`, `run`, `status`, `stop` | `LICENSE` | zbudowane |

## Polecenia narzędzia `TaskDispatch`

Parametr wyboru: `action`; polecenie domyślne: `plan` (bez skutków ubocznych).

| Polecenie | Skutek | Parametry |
|---|---|---|
| `plan` | podgląd: zadania wybrane z zakresem i budżetem, zadania odroczone z powodem; zapisuje plan `dispatch-N` | parametry wyboru (tabela w `README.md`) |
| `run` | przekazuje zadania agentom; zadanie w tle trwa do końca tur agentów | parametry wyboru albo `plan_id` |
| `status` | stan przekazania albo wykaz przekazań sesji | `dispatch_id` |
| `stop` | zatrzymuje agentów przekazania i zwalnia ich zadania | `dispatch_id` (wymagany) |

## Zastosowanie wymagań wspólnych

- Zawsze w tle: wyłącznie `Executor.submit`; `run` zwraca potwierdzenie od razu, a rozliczenie doręcza rdzeń.
- Brak oczekiwania: brak parametru czekania; koniec tury agenta zgłasza subskrypcja usługi `agents`.
- Timer i postęp: notatka `dispatch-1: 2/5 zakończone, działa: #7→#3` przez `context.emit`.
- Tani wynik: pierwszy wiersz niesie stan i liczniki, po nim po jednym wierszu na zadanie.
- Dwa kroki: `plan` daje identyfikator, `run` z `plan_id` wykonuje dokładnie ten plan; zmiana zbioru gotowych zadań, zakresu albo budżetu unieważnia plan (`ERR stale_plan`).
- Zgoda `context.permission` przed uruchomieniem agentów; zapis wyłącznie w katalogu sesji.

## Ulepszenia względem MCP

MCP nie ma odpowiednika; punktem odniesienia jest ręczne łączenie `TaskList`, `AgentStart` i `TaskUpdate` dla każdego zadania.

| Ulepszenie | Korzyść | Test |
|---|---|---|
| jedno wywołanie zamiast trzech na zadanie; przypisanie i status ustawiane samoczynnie | mniej wywołań i znaków | `wykonanie planu wraca od razu, przypisuje zadania i doręcza rozliczenie` |
| rozłączność zakresów zapisu między zadaniami i względem pracujących agentów | brak kolizji zmian | `plan wybiera gotowe zadania według priorytetu i podaje powód każdego odroczenia` |
| budżet zadania, budżet łączny i limity Operatora | koszt pod kontrolą | `budżet zadania, budżet łączny i limity Operatora` |
| rozliczenie według deklaracji agenta (`WYNIK: WYKONANE` albo `NIEWYKONANE`) | status zadania zgodny z wynikiem, bez ręcznego czytania | `rozliczenie według deklaracji agenta i stanu tury` |
| fale: zadania odblokowane zamknięciem poprzednich przekazywane samoczynnie | graf zależności wykonany jednym wywołaniem | `kolejne fale przekazują zadania odblokowane zamknięciem poprzednich` |
| podgląd z identyfikatorem planu i unieważnieniem | decyzja przed wydaniem budżetu | `plan traci ważność po zmianie zadań, a plan_id wyklucza parametry wyboru` |
| zatrzymanie zwalnia zadania (status `pending`, bez przypisania) | lista zadań spójna po przerwaniu | `polecenie stop zatrzymuje agentów i zwalnia zadania` |

Pomiar szybkości względem MCP nie dotyczy tego narzędzia: MCP nie ma narzędzia do porównania.

## Usługi wymagane od integratora

| Usługa | Typ (`ports.ts`) | Korzysta |
|---|---|---|
| `tasks` | `TasksPort` | `TaskDispatch` |
| `agents` | `AgentsPort` | `TaskDispatch` |
