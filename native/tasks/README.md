<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
# Danaco Tasks — narzędzia natywne (`native/tasks`)

Lista zadań sesji Danaco Code CLI: `TaskCreate`, `TaskGet`, `TaskList`, `TaskUpdate`. Każde wywołanie działa w tle przez `Executor.submit`, wynik przychodzi zdarzeniem doręczenia, w kontekście zostaje najwyżej 1000 znaków (`max_chars`), a pełny wynik trafia do `$DANACO_SESSION/native/results/work-N.txt`. Żadne narzędzie nie ma parametru oczekiwania.

## Pliki w katalogu sesji

| Plik | Zawartość |
|---|---|
| `$DANACO_SESSION/native/tasks/store.json` | stan listy: rewizja, zadania (jedno w wierszu), kosz |
| `$DANACO_SESSION/native/tasks/tasks.md` | tablica dla Operatora, zapisywana po każdej zmianie oraz przy pierwszym odczycie listy po zmianie pliku stanu poza magazynem (`Undo`, inny proces sesji) |
| `$DANACO_SESSION/native/tasks/templates/<nazwa>.json` | szablony wsadu zapisane parametrem `save_template` |

## Narzędzia i parametry

### `TaskCreate`

Wynik: `#12 pending`, dla wsadu `#12-#19 (8)`; mapa `ref=#numer` tylko przy `verbosity=verbose`.

| Parametr | Znaczenie |
|---|---|
| `subject`, `description`, `activeForm`, `status`, `priority`, `tags`, `owner`, `metadata`, `due`, `estimate_min`, `parent_id`, `progress` | pola zadania jak w MCP |
| `blockedBy`, `blocks` | zależności: numery albo `ref` z wsadu |
| `done_when` | tekst albo postać sprawdzalna `{command, expect_exit}` lub `{evidence}` |
| `write_scope`, `budget`, `work_ids` | zakres zapisu i budżet wykonawcy (dane dla `TaskDispatch`), powiązane zadania w tle |
| `tasks`, `ref`, `dedupe` | wsad atomowy do 200 zadań, nazwy lokalne, ochrona przed kopią |
| `template`, `save_template` | wsad z szablonu (`change`, `bugfix` albo zapisany w sesji); zapis wsadu jako szablonu |
| `verbosity`, `format`, `max_chars` | postać wyniku |

Kontrole wejścia wykonywane przed zapisem (błąd nie zostawia utworzonych zadań): `save_template` bez wsadu `tasks` daje `ERR invalid_argument`; zadanie ze sprawdzalnym `done_when` tworzone od razu jako `completed` daje `ERR evidence_missing`, o ile Operator nie wyłączył wymogu dowodu.

### `TaskGet`

Wynik: karta bez pustych pól, na przykład `#12 ▶ high temat [tag] @agent 40% · rev 3` i kolejne wiersze tylko dla pól ustawionych.

| Parametr | Znaczenie |
|---|---|
| `taskId`, `ids` | jedno albo wiele zadań |
| `history`, `since_rev` | zakres historii (`none`, `last`, `full`) |
| `with_blockers` | status i temat zadań blokujących |
| `with_evidence` | dowody zadania i ich aktualność (usługa `verify`) |
| `with_work` | stan zadań w tle z `work_ids` i stan przypisanego agenta (usługa `agents`) |
| `fields` | wybrane pola zamiast karty: `#12 status=pending priority=high` |
| `unchanged_since` | rewizja magazynu (`r12`); bez zmian zwraca `bez zmian r12` |

### `TaskList`

Wynik domyślny: `zadań 7 · ▶1 ○4 ✓1 ✗1 · postęp 17% · r1` i zadania gotowe do podjęcia.

| Parametr | Znaczenie |
|---|---|
| `view` | `summary` (domyślny), `list`, `board`, `tree`, `timeline`, `trash` |
| `status`, `owner`, `tag`, `search`, `ready`, `overdue`, `include_done`, `changed_since` | filtry |
| `sort`, `order`, `group_by`, `limit`, `offset`, `cursor` | kolejność, grupowanie i strony widoku `list` |
| `next` | jedno zadanie do podjęcia teraz z uzasadnieniem |
| `critical_path` | najdłuższy łańcuch zależności z sumą `estimate_min` |
| `fields`, `unchanged_since`, `verbosity`, `format` | postać wyniku; `verbosity=quiet` zwraca same numery |

`group_by` działa w widoku `list`; z `view=timeline` daje `ERR invalid_argument` (jak w MCP).

### `TaskUpdate`

Wynik: `#12 in_progress→completed; odblokowane: #13 #14`; zadania o tej samej zmianie stoją w jednym wierszu.

| Polecenie (`action`) | Parametry |
|---|---|
| `update` (domyślne) | `taskId`, `ids`, `status`, `subject`, `description`, `activeForm`, `priority`, `owner`, `metadata`, `tags`, `add_tags`, `remove_tags`, `addBlockedBy`, `removeBlockedBy`, `addBlocks`, `removeBlocks`, `done_when`, `due`, `estimate_min`, `parent_id`, `progress`, `write_scope`, `budget`, `work_ids`, `comment`, `done_summary`, `expect_rev`, `updates` |
| `plan` | `taskId`, `ids` |
| `apply` | `plan_id`, `intended` |
| `restore` | `taskId`, `ids` |

Usunięcie: `plan` (albo `status=deleted`) zwraca identyfikator planu. Gdy inne zadania tracą zależność albo zadanie nadrzędne, wynik zaczyna się od `!!! ALARM`, a `apply` wymaga `intended` z ich numerami. Plan traci ważność po zmianie zadań, których dotyczy. `apply` pyta o zgodę Code CLI, zapisuje stan przez transakcję warstwy bezpieczeństwa (migawka, dziennik, operacja `op-N`) i przenosi zadania do kosza. Przywraca je `action=restore` (pojedyncze zadania z powiązaniami) albo `Undo op-N` (cały stan sprzed usunięcia; przy późniejszych zmianach listy `Undo` zgłasza konflikt). Po `Undo` tablica `tasks.md` wraca do stanu listy przy pierwszym odczycie listy przez dowolne narzędzie albo usługę `tasks`. Polecenie `apply` odrzuca plan innego narzędzia błędem `plan_mismatch`, zanim użyje jego danych.

## Dane wyniku dla panelu Operatora

Wynik każdej wykonanej zmiany (`TaskCreate`, `TaskUpdate` z poleceniami `update`, `apply`, `restore`) niesie w polu `data` zdarzenia `result` obiekt `event`: `{ kind: "task", action: "create" | "update" | "delete" | "restore", ids, rev, board_path }`. Pole `data` nie trafia do kontekstu agenta, więc zdarzenie nie kosztuje znaków; `board_path` wskazuje tablicę `tasks.md` i jest pomijane, gdy Operator wyłączył tablicę. Zmiana bez różnic nie niesie zdarzenia. Jest to odpowiednik zdarzeń podglądu `task` serwera MCP.

## Ulepszenia względem MCP

| Obszar | MCP | Natywnie |
|---|---|---|
| Znaki | `OK 12 r3`, wiersze z tabulatorami i parami `klucz=wartość` | `#12 pending`, wiersz bez pól pustych, liczniki bez zer |
| Liczba wywołań | przegląd, wybór zadania i karta to osobne wywołania | `TaskList` bez parametrów daje liczniki i zadania gotowe; `next=true` wskazuje zadanie z uzasadnieniem |
| Zmiany zbiorcze | `ids` stosuje jedną zmianę | `updates`: różne zmiany wielu zadań jako jedna transakcja |
| Usuwanie | natychmiastowe i nieodwracalne | dwa kroki, alarm o zadaniach spoza celu, kosz sesji, `restore` i `Undo`, wykaz pozostawionych wzmianek |
| Kryterium ukończenia | tekst | postać sprawdzalna; zamknięcie wymaga aktualnego dowodu (`DANACO_TOOLS_TASKS_REQUIRE_EVIDENCE=0` wyłącza) |
| Planowanie | brak | `critical_path`, `template`, `write_scope`, `budget`, `work_ids` |
| Odczyt | odczyt i analiza pliku stanu przy każdym wywołaniu | kopia stanu w pamięci procesu sprawdzana jednym `stat`; blokada pliku tylko przy zapisie; `unchanged_since` odpowiada z rewizji bez renderowania |
| Tablica | licznik i sekcje | dodatkowo zadania gotowe do podjęcia, kryterium ukończenia i kosz |

## Ustawienia Operatora

| Zmienna `DANACO_TOOLS_TASKS_*` | Znaczenie | Domyślnie |
|---|---|---|
| `MAX` | najwyższa liczba zadań | 500 |
| `HISTORY_KEEP` | liczba wpisów historii zadania | 50 |
| `LIST_DONE_DAYS` | po ilu dniach zadania zamknięte znikają z widoków | 7 |
| `AUTO_UNBLOCK` | wiersz „odblokowane” w potwierdzeniu | włączone |
| `BOARD_SYNC` | zapis tablicy `tasks.md` | włączone |
| `DEDUPE` | domyślna wartość `dedupe` | wyłączone |
| `PROGRESS_BAR` | pasek postępu zamiast liczby | wyłączone |
| `REQUIRE_EVIDENCE` | wymóg dowodu przy zamknięciu zadania ze sprawdzalnym `done_when` | włączone |
| `READY_LIMIT` | liczba zadań gotowych w podsumowaniu | 10 |
| `TRASH_KEEP` | liczba zadań w koszu | 200 |
| `LOCK_WAIT_MS` | najdłuższy czas prób przejęcia blokady pliku stanu przy zapisie, gdy trzyma ją inny żywy proces sesji; potem `ERR busy` | 250 |

Blokada pliku stanu obowiązuje wyłącznie na czas zapisu (pojedyncze milisekundy) i zawiera numer procesu ze znacznikiem jego startu z `/proc`. Blokada po procesie nieistniejącym albo po procesie o tym samym numerze i innym znaczniku startu jest przejmowana od razu. Odczyt nie używa blokady.

## Testy

`cd native && bun test tasks` (katalog sesji w `$TMPDIR`), pokrycie: `bun test tasks --coverage`.
