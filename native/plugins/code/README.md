<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
# Plugin code — Analiza i przekształcenia kodu

Analiza i przekształcenia kodu całego projektu: analiza statyczna z werdyktem i formatowaniem, profil projektu oraz zmiana nazwy symbolu wraz z odwołaniami. CodeProfile opisuje nieznany projekt, CodeAnalyze ocenia jakość kodu, CodeRename zmienia nazwę w wielu plikach naraz.

| | |
|---|---|
| **Nazwa** | `code` |
| **Wersja** | 1.1.0 |
| **Zakres** | rodzina `Code` |
| **Programy** | `lsp`, `verify` |
| **Licencja** | `LICENSE` |

## Dobór narzędzia

| Zadanie | Narzędzie |
|---|---|
| rozpoznanie nieznanego repozytorium: języki, moduły, polecenia budowania i testów | CodeProfile |
| ocena jakości projektu linterem, kontrolą typów, formatowaniem, złożonością i duplikacją | CodeAnalyze |
| zmiana nazwy symbolu wraz ze wszystkimi odwołaniami w projekcie | CodeRename |
| błędy jednego pliku po edycji, definicja i odwołania symbolu | Lsp |
| uruchomienie testów po zmianie | TestRun |

## Zasady wspólne

1. Każde wywołanie działa w tle: potwierdzenie work-N wraca od razu, a wynik przychodzi zdarzeniem; żadne narzędzie nie ma parametru oczekiwania.
2. Do kontekstu trafia najwyżej 1000 znaków wyniku (parametr max_chars); pełny wynik leży w $DANACO_SESSION/native/results/work-N.txt.
3. CodeRename i formatowanie w CodeAnalyze pokazują podgląd zmian przed zapisem, a wykonany zapis cofa Undo.

## Narzędzia

| Narzędzie | Program | Polecenia | Opis krótki |
|---|---|---|---|
| `CodeAnalyze` | `verify` | `check`, `show`, `format`, `tools` | Analizuje projekt jego linterem, kontrolą typów i formatowaniem oraz wbudowanymi kontrolami złożoności i duplikacji; zwraca werdykt i ustalenia według wagi, a pliki formatuje z podglądem i cofaniem. Użyj do oceny jakości całego projektu; błędy jednego pliku szybciej pokaże Lsp, a testy uruchamia TestRun. |
| `CodeProfile` | `lsp` | `show`, `refresh` | Zwraca profil projektu: języki, moduły, punkty wejścia, polecenia budowania, testów i kontroli z plikiem pochodzenia, pliki instrukcji oraz pliki zmieniane najczęściej. Użyj na początku pracy w nieznanym repozytorium, zanim zaczniesz szukać plików i symboli; narzędzie niczego nie uruchamia i nie ocenia jakości kodu, co robi CodeAnalyze. |
| `CodeRename` | `lsp` | `plan`, `apply` | Zmienia nazwę funkcji, klasy, metody albo zmiennej wraz ze wszystkimi odwołaniami w projekcie: najpierw podgląd zmian z wykazem pozostałych wystąpień starej nazwy, potem zapis wszystkich plików naraz z samoczynnym wycofaniem przy nowym błędzie. Użyj zamiast ręcznej zamiany tekstu w wielu plikach; sam zasięg zmiany bez zapisu pokaże Lsp. |

Każde narzędzie ma katalog `tools/<Narzędzie>/` z plikami `tool.json`, `schema.json` i `SKILL.md`.

## Zmienne środowiska

| Zmienna | Domyślnie | Znaczenie | Źródło |
|---|---|---|---|
| `DANACO_TOOLS_LSP_DIAGNOSTICS_QUIET_MS` | 1500 | cisza serwera bez prac w toku (ms, co najmniej 50), po której obowiązuje ostatnia publikacja diagnostyki dokumentu; skraca czas kontroli po zapisie `Edit`, `Write` i `NotebookEdit` dla szybkich serwerów języka | `lsp/README.md` |
| `DANACO_TOOLS_LSP_FILE_BYTES_MAX` | 1048576 | limit rozmiaru pliku | `lsp/README.md` |
| `DANACO_TOOLS_LSP_IDLE_S` | 600 | wygaszenie serwera po bezczynności | `lsp/README.md` |
| `DANACO_TOOLS_LSP_INDEX_MAX_FILES` | 20000 | limit plików indeksu | `lsp/README.md` |
| `DANACO_TOOLS_LSP_MAX_SERVERS` | 4 | limit serwerów w puli | `lsp/README.md` |
| `DANACO_TOOLS_LSP_PROFILE_HOTSPOT_DAYS` | 90 | domyślny okres historii zmian | `lsp/code/README.md` |
| `DANACO_TOOLS_LSP_PROFILE_MAX_FILES` | 50000 | najwyższa liczba plików wykazu | `lsp/code/README.md` |
| `DANACO_TOOLS_LSP_PROFILE_TTL_S` | 600 | czas ważności pamięci podręcznej w sekundach | `lsp/code/README.md` |
| `DANACO_TOOLS_LSP_RENAME_MAX_FILES` | 500 | najwyższa liczba plików jednej zmiany | `lsp/code/README.md` |
| `DANACO_TOOLS_LSP_RENAME_TEXT` | włączona | `0` wyłącza analizę tekstową (pozostaje wyłącznie serwer języka) | `lsp/code/README.md` |
| `DANACO_TOOLS_LSP_RENAME_TIMEOUT_S` | 20 | domyślny limit pracy serwera języka | `lsp/code/README.md` |
| `DANACO_TOOLS_LSP_RETRY_S` | 300 | czas bez ponownych prób po nieudanym uruchomieniu serwera | `lsp/README.md` |
| `DANACO_TOOLS_LSP_SERVERS` | all | `off` albo lista dozwolonych serwerów lub języków | `lsp/README.md` |
| `DANACO_TOOLS_LSP_TIMEOUT_MAX_S` | 120 | górna granica `timeout_s` | `lsp/README.md` |
| `DANACO_TOOLS_LSP_TIMEOUT_S` | 20 | domyślny limit pracy serwera | `lsp/README.md` |
| `DANACO_TOOLS_VERIFY_ANALYZE_FAIL_ON` | error | najniższa waga ustalenia dająca werdykt negatywny analizy: `error` albo `warning` | `verify/README.md` |
| `DANACO_TOOLS_VERIFY_COMMAND_TIMEOUT_S` | 600 | limit czasu polecenia dowodowego i kontrolnego w sekundach (1–86400) | `verify/README.md` |
| `DANACO_TOOLS_VERIFY_COMPLEXITY_MAX` | 15 | największa złożoność cyklomatyczna funkcji w `CodeAnalyze` (1–1000) | `verify/README.md` |
| `DANACO_TOOLS_VERIFY_COVERAGE_CRITICAL_MIN` | 90 | najniższe łączne pokrycie plików ścieżek krytycznych w procentach (0–100) | `verify/README.md` |
| `DANACO_TOOLS_VERIFY_COVERAGE_MIN` | 80 | najniższe pokrycie wierszy w procentach wymagane przez `TestGate` (0–100) | `verify/README.md` |
| `DANACO_TOOLS_VERIFY_COVERAGE_REGRESSION_MAX` | 2 | największy dopuszczalny spadek pokrycia względem poprzedniej bramki w punktach procentowych | `verify/README.md` |
| `DANACO_TOOLS_VERIFY_CRITICAL_PATHS` | brak | wzorce ścieżek krytycznych rozdzielone dwukropkami | `verify/README.md` |
| `DANACO_TOOLS_VERIFY_DUPLICATION_MAX_PERCENT` | 5 | największy udział duplikatów w procentach (0–100) | `verify/README.md` |
| `DANACO_TOOLS_VERIFY_DUPLICATION_MIN_LINES` | 8 | najkrótszy blok liczony jako duplikat, w wierszach (3–1000) | `verify/README.md` |
| `DANACO_TOOLS_VERIFY_GATE_STRICT` | 1 | `0` sprawia, że werdykt `INCOMPLETE` nie jest błędem wywołania | `verify/README.md` |
| `DANACO_TOOLS_VERIFY_MANIFEST_MAX_FILES` | 20000 | największa liczba plików, dla której zapisywany jest wykaz odcisku (0–1000000) | `verify/README.md` |
| `DANACO_TOOLS_VERIFY_TEST_TIMEOUT_S` | 1800 | limit czasu przebiegu testów w sekundach (1–86400) | `verify/README.md` |
| `DANACO_TOOLS_VERIFY_VULNERABILITY_LEVEL` | high | najniższa waga podatności zależności, która daje przekroczenie w `TestGate` | `verify/README.md` |

Plik generowany poleceniem `bun core/scripts/plugins.ts`; zmiany wprowadza się w `plugin.source.json`, `tool.json` i `SKILL.md`.
