<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
<!-- -->
<!-- Module:           services/programs/program.md -->
<!-- Responsibility:   Documents program.md. -->
<!-- Dependencies:     none -->
<!-- Author:           Danaco Official -->
<!-- Version:          1.0.0, 2026-12-05 -->
<!-- License:          see the LICENSE file or https://www.danaco-group.pl -->
# Program programs

Manifest programu Danaco Programs: katalog programów Danaco, wyszukiwanie, karty ze skillami, uruchamianie programów na hoście
programów i prompty skilli. Klucz programu: `programs`, pakiet `danaco_programs`, deklaracja `danaco_programs.program:program`.
Wyłączenie programu: `DANACO_CODE_MCP_PROGRAMS_ENABLED=0`.

## Narzędzia (20)

| Nazwa w programie | Nazwa narzędzia | Podgląd | Uwagi |
|---|---|---|---|
| Search Programs | `SearchPrograms` | brak zdarzeń | — |
| Programs Catalog | `ProgramsCatalog` | — | — |
| Programs Describe | `ProgramsDescribe` | — | — |
| Programs Run | `ProgramsRun` | `process`: `running` na `ok`/`error`, `target`, `job`, `exit_code`, `tail` | — |
| Programs 3d | `Programs3d` | — | — |
| Programs Ai | `ProgramsAi` | — | — |
| Programs Audio | `ProgramsAudio` | — | — |
| Programs Code | `ProgramsCode` | — | — |
| Programs Own | `ProgramsOwn` | — | człon z tabeli aliasów (taksonomia nazw, sekcja „Kategorie programów” |
| Programs Data | `ProgramsData` | — | — |
| Programs Devops | `ProgramsDevops` | — | — |
| Programs Diagnostics | `ProgramsDiagnostics` | — | — |
| Programs Documents | `ProgramsDocuments` | — | — |
| Programs Graphics | `ProgramsGraphics` | — | — |
| Programs Images | `ProgramsImages` | — | — |
| Programs Mobile | `ProgramsMobile` | — | — |
| Programs Security | `ProgramsSecurity` | — | — |
| Programs Tests | `ProgramsTests` | — | — |
| Programs Video | `ProgramsVideo` | — | — |
| Programs Web | `ProgramsWeb` | — | — |

Narzędzia kategorii powstają z katalogu przy starcie (jedno na kategorię objętą przydziałem). Człon nazwy pochodzi z tabeli
`danaco_programs/categories-names.json` (obecnie `danaco` na `Own`), a dla pozostałych kategorii jest zapisem PascalCase klucza. Nowa kategoria
katalogu dostaje narzędzie automatycznie; kolizja z narzędziem wspólnym jest pomijana, a naruszenie reguł nazw zatrzymuje start (taksonomia nazw, sekcja „Gwarancja globalnej unikalności”).

## Zasoby i prompty

| Element | Opis |
|---|---|
| `prompts/list`, `prompts/get` | jeden prompt na skill z przydziału; zdolność `prompts.listChanged` deklaruje `ProgramInfo` (tylko gdy `DANACO_CODE_MCP_PROGRAMS_PROMPTS` ≠ 0) |
| `danaco://programs/catalog` | wykaz kategorii i programów przydziału |
| `danaco://programs/skill/{nazwa}` | SKILL.md skilla z przydziału |
| `/mcp__Danaco__<nazwa skilla>` | polecenie ukośnikowe klienta dla promptu |

Zasób `danaco://programs/vms` należy do programu Vm (`VmCatalog`).

## Zmienne środowiska

| Zmienna | Znaczenie |
|---|---|
| `DANACO_CODE_MCP_ASSIGNMENT` | plik przydziału programów profilu (moduł `danaco_core.assignment`); bez niej cały katalog |
| `DANACO_CODE_MCP_NEXUS_HOST` | nazwa hosta programów; inna niż nazwa bieżącego hosta włącza tryb `remote`; bez wartości tryb `local` |
| `DANACO_CODE_MCP_PROGRAMS_MODE` | `local` (katalog programów na tym hoście) albo `remote` (rsync katalogu, wykonanie przez ssh); domyślnie według `DANACO_CODE_MCP_NEXUS_HOST` |
| `DANACO_CODE_MCP_PROGRAMS_ROOT` | katalog instalacji programów w trybie `local`; domyślnie `/<host>/danaco-programs` |
| `DANACO_CODE_MCP_CATALOG` | położenie katalogu programów; domyślnie `<katalog programów>/catalog` w trybie `local` albo kopia w `$XDG_CACHE_HOME/danaco-programs/catalog` w trybie `remote` |
| `DANACO_CODE_MCP_EXCHANGE_DIR` | katalog wymiany zadań ProgramsRun na hoście programów; domyślnie `/<host programów>/danaco-cache/system/programs-jobs` |
| `DANACO_CODE_MCP_PROGRAMS_PROMPTS`, `DANACO_CODE_MCP_PROGRAMS_PROMPTS_MAX` | prompty MCP (domyślnie włączone, najwyżej 100) |
| `DANACO_CODE_MCP_PROGRAMS_ASSIGNMENT_RELOAD` | przeładowanie przydziału po zmianie pliku, z powiadomieniami `list_changed` |
| `DANACO_CODE_MCP_PROGRAMS_RUN_PREVIEW_IMAGES` | dołączenie pierwszego obrazu wyniku ProgramsRun jako bloku `image` |
| `DANACO_CODE_MCP_CORE_PREVIEW_ENABLED` | wyłączenie kanału podglądu operatora (rdzeń) |

## Podgląd operatora

ProgramsRun woła `preview.emit("process", "ProgramsRun", …)`: `running` po przekazaniu plików na host programów, potem `ok` albo `error` z `exit_code`,
`tail` (ostatnie 10 niepustych wierszy stdout i stderr), `elapsed_s`; `target` to polecenie (do 500 znaków), `job` to identyfikator zadania
na hoście programów. Błąd przygotowania zadania daje od razu `error`. Wywołania zablokowane przydziałem i z błędnymi argumentami nie emitują zdarzeń.

## Testy

`PYTHONDONTWRITEBYTECODE=1 python3 -m pytest -q -p no:cacheprovider services/programs/tests` — serwer Danaco startuje w osobnym procesie (`services/server/src/mcp_server.py`)
na tymczasowym katalogu programów w trybie local. Pliki: `test_prompts`, `test_programs_links`, `test_programs_catalog_links`,
`test_programs_describe_links`, `test_programs_run_view` (z zdarzeniami podglądu), `test_programs_names`.

<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- Support: support@danaco-group.pl -->
