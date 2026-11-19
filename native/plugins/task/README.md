# Plugin task — Zadania sesji

Lista zadań sesji: tworzenie, odczyt, wykaz, zmiana i rozdział zadań.

| | |
|---|---|
| **Nazwa** | `task` |
| **Wersja** | 1.1.0 |
| **Zakres** | rodzina `Task` |
| **Programy** | `tasks` |
| **Licencja** | `LICENSE` |

## Narzędzia

| Narzędzie | Program | Polecenia | Opis krótki |
|---|---|---|---|
| `TaskCreate` | `tasks` | — | — |
| `TaskDispatch` | `tasks` | `plan`, `run`, `resume`, `status`, `list`, `stop` | — |
| `TaskGet` | `tasks` | — | — |
| `TaskList` | `tasks` | — | — |
| `TaskUpdate` | `tasks` | `update`, `plan`, `apply`, `restore` | — |

Każde narzędzie ma katalog `tools/<Narzędzie>/` z plikami `tool.json`, `schema.json` i `SKILL.md`.

## Zmienne środowiska

| Zmienna | Domyślnie | Znaczenie | Źródło |
|---|---|---|---|
| `DANACO_TOOLS_TASKS_AUTO_UNBLOCK` | włączone | wiersz „odblokowane” w potwierdzeniu | `tasks/README.md` |
| `DANACO_TOOLS_TASKS_BOARD_SYNC` | włączone | zapis tablicy `tasks.md` | `tasks/README.md` |
| `DANACO_TOOLS_TASKS_DEDUPE` | wyłączone | domyślna wartość `dedupe` | `tasks/README.md` |
| `DANACO_TOOLS_TASKS_DISPATCH_BUDGET_TOTAL_USD` | 0 (brak) | górna granica budżetu łącznego i budżet łączny domyślny | `tasks/dispatch/README.md` |
| `DANACO_TOOLS_TASKS_DISPATCH_BUDGET_USD_MAX` | 0 (brak) | górna granica budżetu jednego zadania i budżet domyślny | `tasks/dispatch/README.md` |
| `DANACO_TOOLS_TASKS_DISPATCH_MAX_AGENTS` | 4 | górna granica `max_agents` | `tasks/dispatch/README.md` |
| `DANACO_TOOLS_TASKS_DISPATCH_MAX_WAVES` | 5 | górna granica `waves` | `tasks/dispatch/README.md` |
| `DANACO_TOOLS_TASKS_HISTORY_KEEP` | 50 | liczba wpisów historii zadania | `tasks/README.md` |
| `DANACO_TOOLS_TASKS_LIST_DONE_DAYS` | 7 | po ilu dniach zadania zamknięte znikają z widoków | `tasks/README.md` |
| `DANACO_TOOLS_TASKS_LOCK_WAIT_MS` | 250 | najdłuższy czas prób przejęcia blokady pliku stanu przy zapisie, gdy trzyma ją inny żywy proces sesji; potem `ERR busy` | `tasks/README.md` |
| `DANACO_TOOLS_TASKS_MAX` | 500 | najwyższa liczba zadań | `tasks/README.md` |
| `DANACO_TOOLS_TASKS_PROGRESS_BAR` | wyłączone | pasek postępu zamiast liczby | `tasks/README.md` |
| `DANACO_TOOLS_TASKS_READY_LIMIT` | 10 | liczba zadań gotowych w podsumowaniu | `tasks/README.md` |
| `DANACO_TOOLS_TASKS_REQUIRE_EVIDENCE` | włączone | wymóg dowodu przy zamknięciu zadania ze sprawdzalnym `done_when` | `tasks/README.md` |
| `DANACO_TOOLS_TASKS_TRASH_KEEP` | 200 | liczba zadań w koszu | `tasks/README.md` |

Plik generowany poleceniem `bun core/scripts/plugins.ts`; zmiany wprowadza się w `plugin.source.json`, `tool.json` i `SKILL.md`.
