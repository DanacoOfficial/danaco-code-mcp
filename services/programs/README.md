<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
<!-- -->
<!-- Module:           services/programs/README.md -->
<!-- Responsibility:   Documents README.md. -->
<!-- Dependencies:     none -->
<!-- Author:           Danaco Official -->
<!-- Version:          1.0.0, 2026-12-05 -->
<!-- License:          see the LICENSE file or https://www.danaco-group.pl -->
# Program Programs

Program `programs` serwera MCP Danaco udostępnia katalog programów Danaco z `/danaco-nexus/danaco-programs`: wyszukiwanie, kartę programu
ze skillem, uruchamianie programów na danaco-nexus oraz prompty MCP ze skillami. Zastępuje serwer `danaco-programs-mcp` (bez narzędzia
maszyn wirtualnych, które przeszło do programu Vm). Manifest narzędzi: `program.md`.

## Układ

| Plik | Zawartość |
|---|---|
| `danaco_programs/program.py` | `program() -> ProgramInfo`: serwer programu, `setup`, metody `prompts/list` i `prompts/get`, zdolność `prompts` |
| `danaco_programs/server.py` | indeks katalogu, narzędzia wspólne i narzędzia kategorii, `ProgramsServer` (prompty, przeładowanie przydziału) |
| `danaco_programs/prompts.py` | prompty MCP i zasoby `danaco://programs/catalog`, `danaco://programs/skill/{nazwa}` |
| `danaco_programs/run.py` | ucięcie i zapis wyjścia, konto na nexusie, odnośniki do wyników, wiersze `tail` podglądu |
| `danaco_programs/categories-names.json` | tabela członów nazw narzędzi kategorii (taksonomia nazw, sekcja „Kategorie programów”): `danaco` na `Own` |
| `danaco_programs/legacy_names.py` | literały interfejsu zgodne z klientami MCP (argument promptu `zadanie`, zmienna szablonu `nazwa`) |
| `tests/` | testy programu (serwer Danaco w osobnym procesie, katalog próbny w trybie local) |

## Działanie

- Przydział programów profilu (`DANACO_CODE_MCP_ASSIGNMENT`) obsługuje rdzeń (`danaco_core.assignment`); katalog, wyszukiwanie i ProgramsRun widzą
  wyłącznie programy z przydziału. Przy `DANACO_CODE_MCP_PROGRAMS_ASSIGNMENT_RELOAD=1` zmiana pliku przydziału odświeża narzędzia kategorii,
  prompty i zasoby oraz wysyła `notifications/tools/list_changed`, `notifications/prompts/list_changed` i `notifications/resources/list_changed`.
- Tryb remote: kopia katalogu jest odświeżana w wątku tła (start w `setup`, potem co 10 minut); porażka synchronizacji wstrzymuje
  kolejną próbę na 3 minuty i jest pokazywana jako ostrzeżenie w wynikach, więc brak nexusa nie blokuje serwera. Zmiana kategorii
  katalogu wysyła te same trzy powiadomienia `list_changed` co zmiana przydziału.
- Przydział maszyn (sekcja `vms` pliku przydziału) ogranicza prompty skilli maszyn tak samo jak narzędzia programu Vm.
- Odczyt skilla programu (`ProgramsDescribe`) jest wymagany przez hooki konta przed pierwszym użyciem programu w ProgramsRun i w `Bash`.
- ProgramsRun przekazuje pliki wejściowe na nexusa (w trybie local dowiązania), wykonuje polecenie w `$OUTPUT_DIR`, pobiera wyniki do
  `results_dir` i zasila panel procesów podglądu operatora (`running` na `ok`/`error`, `job`, `exit_code`, `tail`).
- Dołączenie obrazu wyniku (`DANACO_CODE_MCP_PROGRAMS_RUN_PREVIEW_IMAGES=1`) obejmuje obrazy PNG, JPEG, GIF i WebP mieszczące się w limicie
  `DANACO_CODE_MCP_FILES_READ_IMAGE_MAX_BYTES`; skalowanie większych obrazów należy do programu Files.

## Uruchomienie i testy

```
printf '%s\n' '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{}}' '{"jsonrpc":"2.0","id":2,"method":"tools/list"}' | python3 services/server/src/mcp_server.py
PYTHONDONTWRITEBYTECODE=1 python3 -m pytest -q -p no:cacheprovider programs/tests
python3 services/server/src/check_tool_names.py --list
```

<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- Support: support@danaco-group.pl -->
