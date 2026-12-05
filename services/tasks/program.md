<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
<!-- -->
<!-- Module:           services/tasks/program.md -->
<!-- Responsibility:   Documents program.md. -->
<!-- Dependencies:     none -->
<!-- Author:           Danaco Official -->
<!-- Version:          1.0.0, 2026-12-05 -->
<!-- License:          see the LICENSE file or https://www.danaco-group.pl -->
# Program Tasks (`tasks`)

Manifest programu Danaco Tasks serwera Danaco. Kontrakt programu: `/danaco-nexus/danaco-projects/danaco-code-cli/danaco-code-mcp/repository/docs/architecture/program-contract-v1.md`;
nazwy narzędzi: `/danaco-nexus/danaco-projects/danaco-code-cli/danaco-code-mcp/repository/docs/architecture/naming-taxonomy.md` (sekcje „Reguły nazewnictwa” i „Program Danaco Tasks”).

## Narzędzia

| Nazwa w programie | Po build | Źródłowa | Podgląd | Status |
|---|---|---|---|---|
| Task Create | `TaskCreate` | `danaco_task_create` | `task` — zdarzenie dla każdego utworzonego zadania | zbudowane |
| Task Get | `TaskGet` | `danaco_task_get` | — | zbudowane |
| Task List | `TaskList` | `danaco_task_list` | — | zbudowane |
| Task Update | `TaskUpdate` | `danaco_task_update` | `task` — zdarzenie dla każdego zmienionego, anulowanego albo usuniętego zadania | zbudowane |

Port bez zmiany funkcji; zmieniono nazwy narzędzi i odwołania tekstowe w opisach, podpowiedziach oraz komunikatach (`TaskList`, `TaskGet`, `TaskUpdate`).

## Rozszerzenia dla operatora

### Podgląd (`danaco_core.preview`, rodzaj `task`)

`TaskCreate` i `TaskUpdate` wołają `preview.emit("task", <Narzędzie>, state, target, summary, task_ref, progress)` po każdej zapisanej zmianie.

| Pole | Wartość |
|---|---|
| `tool` | `TaskCreate` albo `TaskUpdate` |
| `target` | `#<numer zadania>` |
| `summary` | `<temat> · <status>` (usunięte zadanie: `<temat> · deleted`) |
| `task_ref` | numer zadania |
| `progress` | pole `progress` zadania (0–100), pominięte, gdy zadanie go nie ma |
| `state` | `ok` dla statusu `completed` (panel przekreśla punkt); `stopped` dla `cancelled` i `deleted`; `running` dla pozostałych |

Zdarzeń nie wysyłają: zadanie wskazane jako duplikat (`dedupe`), wywołanie `TaskUpdate` bez zmiany pól oraz wywołanie zakończone błędem. Błąd zapisu
podglądu nie przerywa narzędzia.

### Tablica `tasks.md`

- Zadania o statusie `completed` mają temat przekreślony: `- [x] **<numer>** ~~<temat>~~ — …`. Zadania anulowane mają znacznik `[-]` bez przekreślenia.
- Tablica jest zapisywana atomowo w katalogu wyników sesji oraz — gdy zmienna `DANACO_SESSION` wskazuje istniejący katalog — w `$DANACO_SESSION/tasks.md`.
  Nieudany zapis któregokolwiek pliku daje ostrzeżenie w wyniku narzędzia i nie cofa zmiany zadania. Oba zapisy podlegają przełącznikowi `DANACO_TOOLS_TASKS_BOARD_SYNC`.

## Deklaracja programu (`ProgramInfo`)

| Pole | Wartość |
|---|---|
| `key` | `tasks` |
| `readers` | `{"tasks": "danaco_tasks.store"}` — funkcja `read_state` moduł `store` czyta pulpit sesji (`danaco_core.session_summary`) |
| `setup` | `register_resources` — zasoby `danaco://task/{id}` i `danaco://tasks` |
| obszar | `TASKS` (głowa `DANACO_CODE_CLI_TOOLS_TASKS_ENABLED`) |

Program nie importuje innych programów. Program Session czyta stan zadań z plików magazynu (`<katalog zadań>/<sesja>.json`), bez importu tego pakietu.

## Moduły

| Moduł | Źródło |
|---|---|
| `store.py` | `tasks_store.py` (magazyn, walidacja, mirror Code CLI, `read_state`) |
| `views.py` | `tasks_views.py` (filtry, widoki, karta zadania, tablica) |
| `tools.py` | część zadaniowa `danaco-tasks-mcp.py` (narzędzia, zasoby, podgląd, tablica) |
| `program.py` | nowy (`ProgramInfo`) |

## Zmienne

Bez zmian względem źródła (`DCC_TOOLS_TASKS_*`, `DANACO_CODE_CLI_TOOLS_TASKS_ENABLED`); przemianowanie zmiennych należy do etapu zmiennych. Dodatkowo
program odczytuje `DANACO_SESSION` (katalog kopii tablicy i katalog stanu zadań, gdy `DANACO_TOOLS_TASKS_DIR` jest pusta) oraz
`DANACO_TOOLS_CORE_PREVIEW_ENABLED` (przełącznik podglądu rdzenia).

## Testy

Katalog `tests`: `test_tasks_store.py`, `test_tasks_store_gaps.py`, `test_tasks_mcp.py`, `test_tasks_resources.py`, `test_tasks_get_progress.py`,
`test_tasks_progress.py`, `test_tasks_update_progress.py`, `test_tasks_timeline.py` (przeniesione ze źródła) oraz pomoc `stdio_support.py`
(serwer Danaco po stdio w izolowanym środowisku). Nowe przypadki w `test_tasks_mcp.py`: przekreślenie zadań ukończonych, kopia tablicy
w `$DANACO_SESSION`, zdarzenia podglądu.

Uruchomienie z katalogu repozytorium: `PYTHONDONTWRITEBYTECODE=1 python3 -m pytest -q -p no:cacheprovider tasks/tests`.

<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- Support: support@danaco-group.pl -->
