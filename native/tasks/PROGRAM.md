# Program Tasks

| | |
|---|---|
| **Klucz programu** | `tasks` |
| **Katalog** | `native/tasks` (eksport `tools` z `index.ts`) |
| **Licencja** | `native/tasks/LICENSE` |
| **Rola** | lista zadań sesji z zależnościami, priorytetami, kryterium ukończenia i tablicą dla Operatora |
| **Obszar sesji** | `$DANACO_SESSION/native/tasks/` (`store.json`, `tasks.md`, `templates/`) |
| **Podkatalog innego autora** | `native/tasks/dispatch` (`TaskDispatch`) — własny manifest i licencja |

## Narzędzia

| Narzędzie | Nazwa MCP | Polecenia | Licencja | Status |
|---|---|---|---|---|
| `TaskCreate` | `TaskCreate` (`danaco_task_create`) | — | `LICENSE` | zbudowane |
| `TaskGet` | `TaskGet` (`danaco_task_get`) | — | `LICENSE` | zbudowane |
| `TaskList` | `TaskList` (`danaco_task_list`) | — | `LICENSE` | zbudowane |
| `TaskUpdate` | `TaskUpdate` (`danaco_task_update`) | `update`, `plan`, `apply`, `restore` | `LICENSE` | zbudowane |

## Polecenia narzędzia `TaskUpdate`

Parametr wyboru: `action`; polecenie domyślne: `update` (wywołanie bez `action` działa jak w MCP).

| Polecenie | Skutek | Parametry |
|---|---|---|
| `update` | zmiana pól, statusu i zależności jednego zadania, wielu zadań tak samo (`ids`) albo różnych zmian wielu zadań w jednej transakcji (`updates`); `status=deleted` zwraca plan usunięcia jak `plan` | `taskId`, `ids`, pola zadania, `updates`, `comment`, `done_summary`, `expect_rev` |
| `plan` | podgląd usunięcia: identyfikator planu, zadania tracące zależność albo zadanie nadrzędne, zadania ze wzmianką o usuwanym numerze; niczego nie zmienia | `taskId`, `ids` |
| `apply` | wykonanie planu: przeniesienie zadań do kosza sesji jako operacja `op-N` warstwy bezpieczeństwa | `plan_id` (wymagany), `intended` |
| `restore` | przywrócenie zadań z kosza razem ze zdjętymi powiązaniami | `taskId`, `ids` |

## Nazwy MCP a nazwy natywne

Nazwy czterech narzędzi i ich parametrów są zgodne z MCP. Różnice:

| MCP | Natywnie | Powód |
|---|---|---|
| `save_to` (`TaskList`) | usunięty | pełny wynik zapisuje rdzeń w `$DANACO_SESSION/native/results/work-N.txt` |
| `unchanged_since` z etag tekstu | `unchanged_since` z rewizją magazynu (`r12`) | odpowiedź bez renderowania |
| `cursor` nieprzezroczysty | `cursor` z wiersza „dalej” (`o20`) | krótszy zapis |
| widok domyślny `list` (`TaskList`) | widok domyślny `summary` | tańszy wynik; `view=list` daje widok MCP |
| `status=deleted` usuwa od razu | `status=deleted` zwraca plan; usuwa `action=apply` | usunięcie dwukrokowe z koszem sesji |
| kopia zadań w katalogu poza sesją (`NATIVE_SYNC`) | brak | zapis wyłącznie w katalogu sesji |
| tablica w katalogu wyników i `$DANACO_SESSION/tasks.md` | `$DANACO_SESSION/native/tasks/tasks.md` | zapis wyłącznie w `$DANACO_SESSION/native/` |

## Usługi

| Usługa | Kierunek | Interfejs | Brak usługi |
|---|---|---|---|
| `tasks` | udostępniana (`createTasksService` z `api.ts`) | `get`, `list`, `ready`, `rev`, `update` (status, przypisanie, postęp, komentarz, podsumowanie) | — |
| `verify` | używana | `evidence(taskId)` → `{ id, claim, passed, fresh, command? }[]` | zamknięcie zadania przechodzi z notą, `with_evidence` zwraca notę |
| `agents` | używana | `describe(przypisanie)` → `{ id, state, note? }` albo `null` | `with_work` zwraca notę |
