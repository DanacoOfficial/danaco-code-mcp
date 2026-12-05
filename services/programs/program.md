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

Manifest programu Danaco Programs: katalog programów Danaco (`/danaco-nexus/danaco-programs`), wyszukiwanie, karty z skillami, uruchamianie
na danaco-nexus i prompty skilli. Klucz programu: `programs`, pakiet `danaco_programs`, deklaracja `danaco_programs.program:program`.
Wyłączenie programu: `DANACO_CODE_MCP_PROGRAMS_ENABLED=0`.

## Narzędzia (20)

| Lp | Nazwa w programie | Po build | Źródłowa | Podgląd | Status |
|---|---|---|---|---|---|
| 25 | Search Programs | `SearchPrograms` | `danaco_programs_search` | brak zdarzeń (panel wyszukiwania poza zakresem portu) | zbudowane |
| 26 | Programs Catalog | `ProgramsCatalog` | `danaco_programs_catalog` | — | zbudowane |
| 27 | Programs Describe | `ProgramsDescribe` | `danaco_programs_describe` | — | zbudowane |
| 28 | Programs Run | `ProgramsRun` | `danaco_programs_run` | `process`: `running` na `ok`/`error`, `target`, `job`, `exit_code`, `tail` | zbudowane — rozszerzone o podgląd |
| 29 | Programs 3d | `Programs3d` | `danaco_programs_3d` | — | zbudowane |
| 30 | Programs Ai | `ProgramsAi` | `danaco_programs_ai` | — | zbudowane |
| 31 | Programs Audio | `ProgramsAudio` | `danaco_programs_audio` | — | zbudowane |
| 32 | Programs Code | `ProgramsCode` | `danaco_programs_code` | — | zbudowane |
| 33 | Programs Own | `ProgramsOwn` | `danaco_programs_danaco` | — | zbudowane — człon z tabeli aliasów (taksonomia nazw, sekcja „Kategorie programów”) |
| 34 | Programs Data | `ProgramsData` | `danaco_programs_data` | — | zbudowane |
| 35 | Programs Devops | `ProgramsDevops` | `danaco_programs_devops` | — | zbudowane |
| 36 | Programs Diagnostics | `ProgramsDiagnostics` | `danaco_programs_diagnostics` | — | zbudowane |
| 37 | Programs Documents | `ProgramsDocuments` | `danaco_programs_documents` | — | zbudowane |
| 38 | Programs Graphics | `ProgramsGraphics` | `danaco_programs_graphics` | — | zbudowane |
| 39 | Programs Images | `ProgramsImages` | `danaco_programs_images` | — | zbudowane |
| 40 | Programs Mobile | `ProgramsMobile` | `danaco_programs_mobile` | — | zbudowane |
| 41 | Programs Security | `ProgramsSecurity` | `danaco_programs_security` | — | zbudowane |
| 42 | Programs Tests | `ProgramsTests` | `danaco_programs_tests` | — | zbudowane |
| 43 | Programs Video | `ProgramsVideo` | `danaco_programs_video` | — | zbudowane |
| 44 | Programs Web | `ProgramsWeb` | `danaco_programs_web` | — | zbudowane |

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
| `DANACO_CODE_MCP_PROGRAMS_MODE` | `local` (danaco-nexus) albo `remote` (rsync katalogu, wykonanie przez ssh); domyślnie po nazwie hosta |
| `DANACO_CODE_MCP_CATALOG` | położenie katalogu programów (tylko próby) |
| `DANACO_CODE_MCP_EXCHANGE_DIR` | katalog wymiany zadań ProgramsRun na nexusie |
| `DANACO_CODE_MCP_PROGRAMS_PROMPTS`, `DANACO_CODE_MCP_PROGRAMS_PROMPTS_MAX` | prompty MCP (domyślnie włączone, najwyżej 100) |
| `DANACO_CODE_MCP_PROGRAMS_ASSIGNMENT_RELOAD` | przeładowanie przydziału po zmianie pliku, z powiadomieniami `list_changed` |
| `DANACO_CODE_MCP_PROGRAMS_RUN_PREVIEW_IMAGES` | dołączenie pierwszego obrazu wyniku ProgramsRun jako bloku `image` |
| `DANACO_CODE_MCP_CORE_PREVIEW_ENABLED` | wyłączenie kanału podglądu operatora (rdzeń) |

## Podgląd operatora

ProgramsRun woła `preview.emit("process", "ProgramsRun", …)`: `running` po przekazaniu plików na nexusa, potem `ok` albo `error` z `exit_code`,
`tail` (ostatnie 10 niepustych wierszy stdout i stderr), `elapsed_s`; `target` to polecenie (do 500 znaków), `job` to identyfikator zadania
nexusa. Błąd przygotowania zadania daje od razu `error`. Wywołania zablokowane przydziałem i z błędnymi argumentami nie emitują zdarzeń.

## Testy

`PYTHONDONTWRITEBYTECODE=1 python3 -m pytest -q -p no:cacheprovider programs/tests` — serwer Danaco startuje w osobnym procesie (`services/server/src/mcp_server.py`)
na tymczasowym katalogu programów w trybie local. Pliki: `test_prompts`, `test_programs_links`, `test_programs_catalog_links`,
`test_programs_describe_links`, `test_programs_run_view` (z zdarzeniami podglądu), `test_programs_names`.

<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- Support: support@danaco-group.pl -->
