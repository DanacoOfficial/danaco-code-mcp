<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
# Plugin evidence — Dowody wykonania

Dowody wykonania pracy: zapis twierdzenia z poleceniem kontrolnym wykonanym przez narzędzie oraz ocena aktualności dowodów i kryteriów ukończenia zadania względem bieżącego kodu. EvidenceRecord zapisuje i odwołuje dowody, EvidenceVerify sprawdza je po zmianach kodu.

| | |
|---|---|
| **Nazwa** | `evidence` |
| **Wersja** | 1.1.0 |
| **Zakres** | rodzina `Evidence` |
| **Programy** | `verify` |
| **Licencja** | `LICENSE` |

## Dobór narzędzia

| Zadanie | Narzędzie |
|---|---|
| zapis twierdzenia o wykonanej pracy z poleceniem kontrolnym albo zapisanym przebiegiem | EvidenceRecord |
| sprawdzenie, czy zapisane dowody odpowiadają bieżącemu kodowi i czy kryteria zadania są spełnione | EvidenceVerify |
| sam przebieg testów bez zapisu dowodu | TestRun |
| werdykt progów jakości projektu | TestGate |

## Zasady wspólne

1. Każde wywołanie działa w tle: potwierdzenie work-N wraca od razu, a wynik przychodzi zdarzeniem; żadne narzędzie nie ma parametru oczekiwania.
2. Do kontekstu trafia najwyżej 1000 znaków wyniku (parametr max_chars); pełny wynik leży w $DANACO_SESSION/native/results/work-N.txt.
3. Dowód wiąże twierdzenie z odciskiem stanu kodu; po każdej zmianie kodu aktualność sprawdza EvidenceVerify.

## Narzędzia

| Narzędzie | Program | Polecenia | Opis krótki |
|---|---|---|---|
| `EvidenceRecord` | `verify` | `record`, `list`, `revoke` | Zapisuje twierdzenie o wykonanej pracy z dowodem: samo wykonuje polecenie kontrolne i utrwala kod wyjścia, skrót wyjścia i stan kodu albo wskazuje zapisany przebieg testów, bramkę jakości lub analizę kodu. Użyj do udokumentowania spełnienia kryterium zadania; aktualność dowodów sprawdza EvidenceVerify. |
| `EvidenceVerify` | `verify` | `check`, `refresh` | Sprawdza, czy zapisane dowody nadal odpowiadają bieżącemu kodowi, wskazuje pliki zmienione od zapisu i ocenia, czy kryteria ukończenia zadania są spełnione; na żądanie ponawia polecenia dowodów nieaktualnych. Użyj przed zamknięciem zadania i po każdej zmianie kodu następującej po zapisie dowodu; nowe dowody zapisuje EvidenceRecord. |

Każde narzędzie ma katalog `tools/<Narzędzie>/` z plikami `tool.json`, `schema.json` i `SKILL.md`.

## Zmienne środowiska

| Zmienna | Domyślnie | Znaczenie | Źródło |
|---|---|---|---|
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
