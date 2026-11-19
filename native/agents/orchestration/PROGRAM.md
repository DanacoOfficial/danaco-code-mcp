<!-- Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official -->
# Program Agents — orkiestracja

| | |
|---|---|
| **Klucz programu** | `agents` |
| **Katalog** | `native/agents/orchestration` (eksport `tools` z `index.ts`) |
| **Licencja** | `native/agents/orchestration/LICENSE` |
| **Rola** | drzewo workflow agentów w tle oraz bariera na zbiorze agentów |
| **Obszar sesji** | `$DANACO_SESSION/native/agents/workflow/` (stan workflow), `$DANACO_SESSION/native/agents/wait/` (bariery) |
| **Opis narzędzi** | `native/agents/orchestration/README.md` |

## Narzędzia

| Narzędzie | Nazwa MCP | Polecenia | Licencja | Status |
|---|---|---|---|---|
| `AgentWorkflow` | brak odpowiednika (nowe); uzupełnia `AgentStart` (`danaco_agent_start`) | `run`, `plan`, `resume`, `status`, `list`, `stop` | `LICENSE` | zbudowane |
| `AgentWait` | brak odpowiednika (nowe); zastępuje parametr `wait_s` narzędzi `AgentResult` i `AgentList` | `register`, `status`, `list`, `cancel` | `LICENSE` | zbudowane |

## Polecenia narzędzia `AgentWorkflow`

Parametr wyboru: `action`; polecenie domyślne: `run`.

| Polecenie | Skutek | Parametry |
|---|---|---|
| `run` | uruchamia drzewo (wachlarz, potok, panel sędziów); zadanie w tle trwa do końca drzewa | `tree` albo `shape` z `tasks`, `defaults`, `name`, `input`, `max_parallel`, `budget_usd`, `handoff_chars` |
| `plan` | waliduje drzewo i pokazuje plan bez uruchamiania agentów | `tree` albo `shape` z `tasks`, `defaults`, `max_parallel`, `budget_usd` |
| `resume` | wznawia od węzłów niezakończonych, podłącza agentów nadal działających | `workflow_id` (wymagany), `rerun`, `max_parallel`, `budget_usd` |
| `status` | zapisany stan drzewa albo wynik jednego węzła | `workflow_id` (wymagany), `node` |
| `list` | wykaz workflow sesji | — |
| `stop` | zatrzymuje workflow i jego agentów | `workflow_id` (wymagany), `reason` |

## Polecenia narzędzia `AgentWait`

Parametr wyboru: `action`; polecenie domyślne: `register`.

| Polecenie | Skutek | Parametry |
|---|---|---|
| `register` | rejestruje warunek (wszyscy, dowolny, N z M, termin) i kończy wywołanie od razu | `agents`, `mode`, `count`, `success_only`, `deadline_s`, `label` |
| `status` | bieżący stan bariery i agentów; to polecenie niesie także jedyne zdarzenie po rozstrzygnięciu warunku | `barrier_id` (wymagany) |
| `list` | wykaz barier | `all` |
| `cancel` | anuluje barierę bez zdarzenia | `barrier_id` (wymagany) |

## Zastosowanie wymagań wspólnych

- Zawsze w tle: oba narzędzia działają wyłącznie przez `Executor.submit`; `AgentWait` jest narzędziem sterującym (`control`), więc pomija kolejkę.
- Brak oczekiwania: `AgentWait register` kończy się przed zakończeniem agentów; rozstrzygnięcie warunku zleca rdzeniowi jedno wywołanie `status`, którego wynik jest zdarzeniem. Żadne polecenie nie ma parametru czekania. Stan agentów pochodzi z subskrypcji usługi `agents`, bez pętli odpytującej.
- Samoczynne doręczenie i timer: wynik `AgentWorkflow run` i `resume` doręcza rdzeń po zakończeniu drzewa; postęp trafia do zdarzeń `status` przez `context.emit`.
- Tani wynik: pierwszy wiersz niesie stan i liczniki, po nim niepowodzenia; narzędzia nie ucinają wyniku i nie dopisują wskazań pliku.
- Zapis wyłącznie w katalogu sesji przez `context.session.write`.

## Ulepszenia względem MCP

MCP nie ma odpowiedników; punktem odniesienia jest ręczne prowadzenie wielu wywołań `AgentStart`, `AgentResult` z `wait_s` i `AgentList`.

| Ulepszenie | Korzyść | Test |
|---|---|---|
| jedno wywołanie zamiast serii startów i odczytów; jedno zdarzenie z rozliczeniem drzewa | mniej wywołań i znaków w kontekście | `wachlarz z listy zadań wraca od razu, a wynik doręcza rdzeń` |
| limit równoległości i budżet łączny z podziałem wolnej kwoty | koszt pod kontrolą Operatora | `limit równoległości z wywołania i limit Operatora`, `budżet łączny dzieli kwotę i pomija węzły po wyczerpaniu` |
| panel sędziów z kworum i wczesnym zatrzymaniem zbędnych sędziów | werdykt bez ręcznego liczenia głosów, mniejszy koszt | `panel sędziów zatwierdza kworum i zatrzymuje zbędnych sędziów` |
| wznowienie od węzłów niezakończonych i ponowne wykonanie wskazanych | brak powtórnej pracy po przerwaniu | `polecenie stop zatrzymuje agentów, a resume kończy pozostałe węzły`, `rerun wykonuje ponownie wskazany węzeł i dolicza koszt poprzedniego przebiegu` |
| walidacja całego drzewa z kolizją zakresów zapisu agentów równoległych | błąd przed wydaniem budżetu | `niepoprawne drzewo zwraca wszystkie naruszenia naraz` |
| bariera zamiast `wait_s`: warunek, termin, `success_only`, jedno zdarzenie | agent nie wstrzymuje pracy i nie odpytuje | `rejestracja kończy się przed zakończeniem agentów, a spełnienie daje jedno zdarzenie` |
| bariery trwałe w sesji | zdarzenie nadchodzi także po ponownym uruchomieniu procesu | `bariera zapisana w sesji jest uzbrajana ponownie przez nową usługę agentów` |

Pomiar szybkości względem MCP nie dotyczy tych narzędzi: MCP nie ma narzędzia do porównania.

## Usługi wymagane od integratora

| Usługa | Typ (`ports.ts`) | Korzysta |
|---|---|---|
| `agents` | `AgentsPort` | `AgentWorkflow`, `AgentWait` |
| `executor` | `ExecutorPort` | `AgentWait` |
