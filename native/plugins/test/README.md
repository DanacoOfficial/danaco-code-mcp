<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
# Plugin test — Testy

Uruchamianie testów projektu z wynikiem strukturalnym oraz bramka jakości porównująca pokrycie, podatności zależności i analizę kodu z progami Operatora. TestRun służy do pracy nad testami i awariami, TestGate do werdyktu przed zgłoszeniem pracy.

| | |
|---|---|
| **Nazwa** | `test` |
| **Wersja** | 1.1.0 |
| **Zakres** | rodzina `Test` |
| **Programy** | `verify` |
| **Licencja** | `LICENSE` |

## Dobór narzędzia

| Zadanie | Narzędzie |
|---|---|
| uruchomienie testów po zmianie kodu i ponowienie samych nieudanych | TestRun |
| werdykt pokrycia, regresji pokrycia, podatności i analizy względem progów Operatora | TestGate |
| ocena jakości kodu bez uruchamiania testów | CodeAnalyze |
| zapis dowodu spełnienia kryterium zadania | EvidenceRecord |

## Zasady wspólne

1. Każde wywołanie działa w tle: potwierdzenie work-N wraca od razu, a wynik przychodzi zdarzeniem; żadne narzędzie nie ma parametru oczekiwania.
2. Do kontekstu trafia najwyżej 1000 znaków wyniku (parametr max_chars); pełny wynik leży w $DANACO_SESSION/native/results/work-N.txt.
3. Progi bramki ustawia Operator; parametry wywołania mogą próg wyłącznie podnieść.

## Narzędzia

| Narzędzie | Program | Polecenia | Opis krótki |
|---|---|---|---|
| `TestGate` | `verify` | `check`, `policy`, `show` | Wydaje werdykt jakości projektu: uruchamia testy z pomiarem pokrycia i audyt zależności, a wynik porównuje z progami Operatora dla pokrycia, regresji pokrycia, podatności i analizy kodu. Użyj przed zgłoszeniem pracy jako gotowej; do samej pracy nad testami i awariami służy TestRun. |
| `TestRun` | `verify` | `run`, `failed`, `show`, `list` | Uruchamia testy projektu z samoczynnym wykryciem frameworka i zwraca wynik strukturalny: werdykt, liczniki, treść awarii oraz regresje i naprawy względem wcześniejszych przebiegów sesji. Użyj po zmianie kodu zamiast testów w terminalu, także do ponowienia samych nieudanych; werdykt pokrycia i progów jakości wydaje TestGate. |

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
