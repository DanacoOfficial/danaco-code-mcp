<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
# Plugin task — Zadania sesji

Lista zadań sesji jako plan pracy widoczny dla Operatora: zadania z priorytetem, zależnościami, kryterium ukończenia, zakresem zapisu i budżetem, w jednym pliku stanu katalogu sesji z tablicą i koszem. Zadania tworzy TaskCreate, przegląd i wybór następnego daje TaskList, kartę z historią TaskGet, zmianę, usunięcie w dwóch krokach i przywrócenie TaskUpdate, a przekazanie gotowych zadań agentom w tle TaskDispatch.

| | |
|---|---|
| **Nazwa** | `task` |
| **Wersja** | 1.1.0 |
| **Zakres** | rodzina `Task` |
| **Programy** | `tasks` |
| **Licencja** | `LICENSE` |

## Dobór narzędzia

| Zadanie | Narzędzie |
|---|---|
| rozpisanie planu: nowe zadanie albo wsad zadań z zależnościami | TaskCreate |
| przegląd listy i wybór następnego zadania | TaskList |
| karta wskazanego zadania z historią i dowodami | TaskGet |
| zmiana statusu, pól i zależności, usunięcie i przywrócenie zadania | TaskUpdate |
| przekazanie gotowych zadań agentom w tle | TaskDispatch |
| procesy działające w tle | Work |
| czynność o wyznaczonej porze | CronCreate |

## Zasady wspólne

1. Każde wywołanie działa w tle: potwierdzenie work-N wraca od razu, a wynik przychodzi zdarzeniem; żadne narzędzie nie ma parametru oczekiwania.
2. Do kontekstu trafia najwyżej 1000 znaków wyniku (parametr max_chars); pełny wynik leży w $DANACO_SESSION/native/results/work-N.txt.
3. Lista zadań jest planem widocznym dla Operatora; status zmienia się przy rozpoczęciu i zakończeniu każdego etapu.
4. Usunięcie zadań przebiega w dwóch krokach z alarmem o zadaniach tracących zależność; usunięte zadania leżą w koszu sesji.

## Narzędzia

| Narzędzie | Program | Polecenia | Opis krótki |
|---|---|---|---|
| `TaskCreate` | `tasks` | — | Tworzy zadanie albo atomowy wsad zadań na liście sesji, z priorytetem, tagami, terminem, zależnościami, kryterium ukończenia, zakresem zapisu i budżetem wykonawcy; zwraca numery zadań. Użyj na początku pracy wieloetapowej, aby rozpisać plan widoczny dla Operatora; zadania zmienia TaskUpdate, a czynności o wyznaczonej porze zleca CronCreate. |
| `TaskDispatch` | `tasks` | `plan`, `run`, `resume`, `status`, `list`, `stop` | Przekazuje gotowe zadania listy sesji agentom w tle: sprawdza zakres zapisu i budżet każdego zadania, odracza kolidujące, uruchamia po jednym agencie na zadanie i po turach rozlicza statusy; najpierw pokazuje plan bez skutków. Użyj, gdy lista ma kilka niezależnych zadań do równoległego wykonania; jednego agenta uruchamia AgentStart. |
| `TaskGet` | `tasks` | — | Zwraca kartę jednego albo wielu zadań listy sesji: status, przypisanie, postęp, zależności, kryterium ukończenia, podsumowanie i historię zmian, a na żądanie także dowody i stan powiązanych zadań w tle. Użyj, gdy potrzebne są szczegóły wskazanego zadania albo jego rewizja przed zmianą. Do przeglądu wielu zadań i wyboru następnego służy TaskList. |
| `TaskList` | `tasks` | — | Zwraca przegląd listy zadań sesji: liczniki statusów, postęp i zadania gotowe do podjęcia, a w innych widokach wykaz z filtrami, tablicę, drzewo, oś terminów, kosz, zadanie do podjęcia teraz albo ścieżkę krytyczną. Użyj na początku tury i po zamknięciu etapu, aby ustalić dalszą pracę; kartę zadania podaje TaskGet, a procesy w tle pokazuje Work. |
| `TaskUpdate` | `tasks` | `update`, `plan`, `apply`, `restore` | Zmienia zadania listy sesji: status, pola, tagi, zależności, postęp i przypisanie, także wiele zmian w jednej transakcji; zwraca przejście statusu i zadania odblokowane. Usuwa zadania w dwóch krokach z alarmem o utracie zależności i koszem sesji oraz przywraca je z kosza. Użyj na początku i końcu etapu planu; nowe zadania tworzy TaskCreate. |

Każde narzędzie ma katalog `tools/<Narzędzie>/` z plikami `tool.json`, `schema.json` i `SKILL.md`.

## Zmienne środowiska

| Zmienna | Domyślnie | Znaczenie | Źródło |
|---|---|---|---|
| `DANACO_TOOLS_TASKS_AUTO_UNBLOCK` | włączone | wiersz „odblokowane” w potwierdzeniu | `tasks/README.md` |
| `DANACO_TOOLS_TASKS_BOARD_SYNC` | włączone | zapis tablicy `tasks.md` | `tasks/README.md` |
| `DANACO_TOOLS_TASKS_DEDUPE` | wyłączone | domyślna wartość `dedupe` | `tasks/README.md` |
| `DANACO_TOOLS_TASKS_DISPATCH_BUDGET_TOTAL_USD` | 0 (brak) | górna granica budżetu łącznego i budżet łączny domyślny | `tasks/dispatch/README.md` |
| `DANACO_TOOLS_TASKS_DISPATCH_BUDGET_USD_MAX` | 0 (brak) | górna granica budżetu jednego zadania i budżet domyślny | `tasks/dispatch/README.md` |
| `DANACO_TOOLS_TASKS_DISPATCH_MAX_AGENTS` | 4 | górna granica `max_agents`; 0 oznacza brak limitu | `tasks/dispatch/README.md` |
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
