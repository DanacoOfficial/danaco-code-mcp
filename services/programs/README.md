<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
<!-- -->
<!-- Module:           services/programs/README.md -->
<!-- Responsibility:   Documents the Danaco Programs program: catalog, search, program cards, program runs and MCP prompts. -->
<!-- Dependencies:     none -->
<!-- Author:           Danaco Official -->
<!-- Version:          1.1.0 -->
<!-- License:          see the LICENSE file or https://www.danaco-group.pl -->
# Program Programs

Program `programs` serwera MCP Danaco udostępnia katalog programów Danaco: wyszukiwanie, kartę programu ze skillem, uruchamianie
programów na hoście programów i prompty MCP ze skillami. Manifest narzędzi: `program.md`.

## Host programów

| Tryb | Warunek | Katalog programów | Wykonanie `ProgramsRun` |
|---|---|---|---|
| `local` | brak `DANACO_CODE_MCP_NEXUS_HOST` albo nazwa hosta równa tej wartości | `DANACO_CODE_MCP_PROGRAMS_ROOT`, domyślnie `/<host>/danaco-programs` | lokalnie; pliki wejściowe jako dowiązania |
| `remote` | `DANACO_CODE_MCP_NEXUS_HOST` wskazuje inny host | `/<host programów>/danaco-programs` na hoście programów; lokalna kopia katalogu w `$XDG_CACHE_HOME/danaco-programs/catalog` | na hoście programów przez ssh; pliki wejściowe i wyniki przez rsync |

Zmienna `DANACO_CODE_MCP_PROGRAMS_MODE` (`local` albo `remote`) ustala tryb jawnie. Katalog wymiany zadań leży w
`/<host programów>/danaco-cache/system/programs-jobs` albo w katalogu ze zmiennej `DANACO_CODE_MCP_EXCHANGE_DIR`.

## Układ

| Plik | Zawartość |
|---|---|
| `src/danaco_programs/program.py` | `program() -> ProgramInfo`: serwer programu, `setup`, metody `prompts/list` i `prompts/get`, zdolność `prompts` |
| `src/danaco_programs/server.py` | narzędzie `ProgramsRun`, definicje narzędzi, instrukcje, zasoby, `ProgramsServer` (prompty, przeładowanie przydziału) |
| `src/danaco_programs/programs_settings.py` | host programów, tryb pracy, katalogi, limity wyników, przydział programów, wynik w limicie znaków |
| `src/danaco_programs/programs_texts.py` | instrukcje programu, opisy narzędzi, pola wejścia i schemat wyniku `ProgramsRun` |
| `src/danaco_programs/programs_index.py` | indeks katalogu: synchronizacja kopii katalogu z hosta programów, rejestr, aliasy, skille, wyszukiwanie |
| `src/danaco_programs/programs_catalog_tools.py` | narzędzia `SearchPrograms`, `ProgramsDescribe`, `ProgramsCatalog` i narzędzia kategorii `Programs<Kategoria>` |
| `src/danaco_programs/programs_jobs.py` | zadania `ProgramsRun`: katalog zadania na hoście programów, przesłanie plików, wykonanie, pobranie wyników, raport |
| `src/danaco_programs/prompts.py` | prompty MCP i zasoby `danaco://programs/catalog`, `danaco://programs/skill/{nazwa}` |
| `src/danaco_programs/run.py` | ucięcie i zapis wyjścia, konto na hoście programów, odnośniki do wyników, wiersze `tail` podglądu |
| `src/danaco_programs/categories-names.json` | tabela członów nazw narzędzi kategorii (taksonomia nazw, sekcja „Kategorie programów”): `danaco` na `Own` |
| `src/danaco_programs/legacy_names.py` | literały interfejsu zgodne z klientami MCP (argument promptu `zadanie`, zmienna szablonu `nazwa`) |
| `tests/` | testy programu (serwer Danaco w osobnym procesie, katalog próbny w trybie `local`) |

## Działanie

- Przydział programów profilu (`DANACO_CODE_MCP_ASSIGNMENT`) obsługuje rdzeń (`danaco_core.assignment`); katalog, wyszukiwanie i ProgramsRun widzą
  wyłącznie programy z przydziału. Przy `DANACO_CODE_MCP_PROGRAMS_ASSIGNMENT_RELOAD=1` zmiana pliku przydziału odświeża narzędzia kategorii,
  prompty i zasoby oraz wysyła `notifications/tools/list_changed`, `notifications/prompts/list_changed` i `notifications/resources/list_changed`.
- Tryb `remote`: kopia katalogu jest odświeżana w wątku tła (start w `setup`, potem co 10 minut). Porażka synchronizacji wstrzymuje kolejną
  próbę na 3 minuty i jest pokazywana jako ostrzeżenie w wynikach, więc niedostępny host programów nie blokuje serwera. Zmiana kategorii
  katalogu wysyła te same trzy powiadomienia `list_changed` co zmiana przydziału.
- Przydział maszyn (sekcja `vms` pliku przydziału) ogranicza prompty skilli maszyn tak samo jak narzędzia programu Vm.
- Odczyt skilla programu (`ProgramsDescribe`) jest wymagany przez hooki konta przed pierwszym użyciem programu w ProgramsRun i w `Bash`.
- ProgramsRun przekazuje pliki wejściowe na host programów, wykonuje polecenie w `$OUTPUT_DIR`, pobiera wyniki do `results_dir` i zasila
  panel procesów podglądu operatora (`running`, potem `ok` albo `error`; pola `job`, `exit_code`, `tail`).
- Dołączenie obrazu wyniku (`DANACO_CODE_MCP_PROGRAMS_RUN_PREVIEW_IMAGES=1`) obejmuje obrazy PNG, JPEG, GIF i WebP mieszczące się w limicie
  `DANACO_CODE_MCP_FILES_READ_IMAGE_MAX_BYTES`; skalowanie większych obrazów należy do programu Files.

## Uruchomienie i testy

Polecenia wykonuje się w korzeniu repozytorium:

```bash
printf '%s\n' '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{}}' '{"jsonrpc":"2.0","id":2,"method":"tools/list"}' | python3 services/server/src/mcp_server.py
PYTHONDONTWRITEBYTECODE=1 python3 -m pytest -q -p no:cacheprovider services/programs/tests
python3 services/server/src/check_tool_names.py --list
```

<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- Support: support@danaco-group.pl -->
