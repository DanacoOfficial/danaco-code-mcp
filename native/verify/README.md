<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
# Danaco Verify (`native/verify`)

Program weryfikacji pracy agenta w Danaco Code CLI. Katalog `/danaco-nexus/danaco-projects/danaco-code-mcp/native/verify` zawiera pięć narzędzi: `TestRun`, `TestGate`, `EvidenceRecord`, `EvidenceVerify`, `CodeAnalyze`. Żadne z nich nie ma odpowiednika w serwerze MCP; zastępują uruchamianie testów i linterów w `Bash` z ręcznym czytaniem wyjścia. Manifest: `/danaco-nexus/danaco-projects/danaco-code-mcp/native/verify/PROGRAM.md`, licencja: `/danaco-nexus/danaco-projects/danaco-code-mcp/native/verify/LICENSE`.

## 1. Zasady wspólne

| Zasada | Realizacja |
|---|---|
| Zawsze w tle | Każde wywołanie przechodzi przez `Executor.submit` i zwraca potwierdzenie `work-N`; wynik doręcza rdzeń zdarzeniem `result`. Narzędzia nie mają parametru oczekiwania. |
| Limit czasu procesu | `timeout_s` ogranicza czas procesu potomnego (nie czas oczekiwania agenta) i nie przekracza limitu Operatora. Po limicie proces jest kończony, a wynik ma status `ERROR`. |
| Polecenia w wierszu poleceń | `TestRun command`, `EvidenceRecord command` i polecenia `done_when` przechodzą `rejectWaitingCommand` (`ERR waiting_command`) oraz kontrolę poleceń zmieniających i usuwających pliki (`ERR destructive_command`). |
| Wynik | Pierwszy wiersz niesie werdykt, identyfikator rekordu, liczniki i odcisk kodu. Limit 1000 znaków i plik pełnego wyniku obsługuje rdzeń (`max_chars`). |
| Rekordy | Każde wywołanie zapisuje rekord JSON w `$DANACO_SESSION/native/verify/<rodzaj>/<id>.json`; numer rekordu jest numerem zadania w tle (`work-12` → `run-12`, `gate-12`, `an-12`, `ev-12`). |
| Zgoda | Przed uruchomieniem procesu i przed zapisem plików narzędzie pyta bramkę `context.permission`; odmowa daje `ERR permission_denied`. |
| Dziennik | Zdarzenia `test_run`, `test_gate`, `code_analyze`, `evidence_record`, `evidence_revoke` trafiają do `audit.jsonl`. |
| Pula równoległości | Wszystkie pięć narzędzi należy do puli `verify` (znacznik `pool` rdzenia), więc długi przebieg testów nie zajmuje limitu wspólnego `WORK_PARALLEL` pozostałych narzędzi. Limit puli ustawia Operator zmienną `DANACO_TOOLS_CORE_WORK_POOL_LIMIT_VERIFY` (domyślnie 16). |
| Polecenia sterujące | Odczyt zapisanych rekordów (`TestRun show`, `TestRun list`, `TestGate policy`, `TestGate show`, `EvidenceRecord list`, `CodeAnalyze show`) ma znacznik `control`: startuje od razu, poza kolejką i limitami, także gdy pula jest zajęta przebiegami testów. |
| Kod wyjścia w rekordzie zadania | `TestRun` przekazuje do rekordu zadania kod wyjścia procesu testów, `EvidenceRecord` kod polecenia dowodowego. `TestGate`, `EvidenceVerify` i `CodeAnalyze` uruchamiają kilka procesów, więc kodu nie podają (`null`); o wyniku świadczy werdykt. |

Układ obszaru sesji:

```
$DANACO_SESSION/native/verify/
├─ runs/run-N.json            przebieg testów (przypadki, liczniki, regresje, odcisk)
├─ gates/gate-N.json          werdykt bramki (pokrycie plików, podatności, przekroczenia)
├─ analyses/an-N.json         analiza kodu (ustalenia, werdykt, odcisk)
├─ evidence/ev-N.json         dowód (twierdzenie, polecenie, kod wyjścia, skrót wyjścia, odcisk, pieczęć)
├─ revocations/ev-N.json      odwołanie dowodu z przyczyną
├─ fingerprints/<id>.json     wykaz plik → skrót treści dla odcisku
└─ reports/                   raporty JUnit, JSON i pokrycia zapisane przez frameworki
```

Ustawienia Operatora (zmienne środowiska programu):

| Zmienna | Domyślnie | Znaczenie |
|---|---|---|
| `DANACO_TOOLS_VERIFY_COVERAGE_MIN` | `80` | najniższe pokrycie wierszy w procentach wymagane przez `TestGate` (0–100) |
| `DANACO_TOOLS_VERIFY_COVERAGE_CRITICAL_MIN` | `90` | najniższe łączne pokrycie plików ścieżek krytycznych w procentach (0–100) |
| `DANACO_TOOLS_VERIFY_COVERAGE_REGRESSION_MAX` | `2` | największy dopuszczalny spadek pokrycia względem poprzedniej bramki w punktach procentowych |
| `DANACO_TOOLS_VERIFY_CRITICAL_PATHS` | brak | wzorce ścieżek krytycznych rozdzielone dwukropkami |
| `DANACO_TOOLS_VERIFY_VULNERABILITY_LEVEL` | `high` | najniższa waga podatności zależności, która daje przekroczenie w `TestGate` |
| `DANACO_TOOLS_VERIFY_GATE_STRICT` | `1` | `0` sprawia, że werdykt `INCOMPLETE` nie jest błędem wywołania |
| `DANACO_TOOLS_VERIFY_COMPLEXITY_MAX` | `15` | największa złożoność cyklomatyczna funkcji w `CodeAnalyze` (1–1000) |
| `DANACO_TOOLS_VERIFY_DUPLICATION_MIN_LINES` | `8` | najkrótszy blok liczony jako duplikat, w wierszach (3–1000) |
| `DANACO_TOOLS_VERIFY_DUPLICATION_MAX_PERCENT` | `5` | największy udział duplikatów w procentach (0–100) |
| `DANACO_TOOLS_VERIFY_ANALYZE_FAIL_ON` | `error` | najniższa waga ustalenia dająca werdykt negatywny analizy: `error` albo `warning` |
| `DANACO_TOOLS_VERIFY_TEST_TIMEOUT_S` | `1800` | limit czasu przebiegu testów w sekundach (1–86400) |
| `DANACO_TOOLS_VERIFY_COMMAND_TIMEOUT_S` | `600` | limit czasu polecenia dowodowego i kontrolnego w sekundach (1–86400) |
| `DANACO_TOOLS_VERIFY_MANIFEST_MAX_FILES` | `20000` | największa liczba plików, dla której zapisywany jest wykaz odcisku (0–1000000) |

## 2. Odcisk stanu kodu

Odcisk to 16 znaków szesnastkowych skrótu SHA-256 z wykazu `ścieżka → skrót treści`. W repozytorium git wykaz powstaje z indeksu (`git ls-files -s`) i wykazu zmian (`git status --porcelain`); pliki zmienione i nieśledzone są skracane tak jak obiekty blob git, więc utworzenie rewizji nie zmienia odcisku, a każda zmiana treści go zmienia. Poza repozytorium czytane są pliki katalogu z pominięciem `.git`, `node_modules`, `.venv`, `venv`, `__pycache__`, `dist`, `build`, `target`, `.cache`, `coverage`, `.pytest_cache`. Katalog sesji i ścieżki chronione nie wchodzą do odcisku. Wykaz jest zapisywany, dopóki liczba plików nie przekracza `DANACO_TOOLS_VERIFY_MANIFEST_MAX_FILES`; dzięki niemu `EvidenceVerify` podaje nazwy plików zmienionych od zapisu dowodu.

## 3. `TestRun`

Uruchamia testy i zwraca wynik strukturalny. Wykrywanie frameworka po plikach katalogu projektu, w kolejności: `bun` (`bunfig.toml`, `bun.lock`, skrypt `bun test`), `vitest`, `jest`, `npm` (skrypt `test`), `pytest` (`pytest.ini`, `conftest.py`, `tox.ini`, sekcja pytest w `pyproject.toml`, pliki `test_*.py`), `go` (`go.mod`), `cargo` (`Cargo.toml`). Katalog bez konfiguracji frameworka i bez skryptu `test`, w którym leżą pliki `*.test.*` albo `*.spec.*` (w katalogu projektu, `test`, `tests`, `__tests__` albo `src`), jest uruchamiany przez `bun`. Parametr `command` uruchamia własny wiersz poleceń (framework `custom`); liczniki powstają z wyjścia TAP albo wierszy `(pass)`, `(fail)`, `(skip)`.

| Polecenie | Parametr | Typ | Znaczenie | Domyślnie |
|---|---|---|---|---|
| `run` | `path` | string | katalog projektu | katalog roboczy |
| `run` | `framework` | enum | `auto`, `bun`, `vitest`, `jest`, `npm`, `pytest`, `go`, `cargo`, `custom` | `auto` |
| `run` | `targets` | string[] | pliki, katalogi albo pakiety testów; wartość zaczynająca się od myślnika jest odrzucana (`ERR invalid_argument`), bo program odczytałby ją jako opcję | cały projekt |
| `run` | `filter` | string | wzorzec nazwy testu (`-t`, `-k`, `-run`) | brak |
| `run` | `bail` | boolean | przerwanie po pierwszej awarii | `false` |
| `run` | `command` | string | własny wiersz poleceń testów | brak |
| `run`, `failed` | `timeout_s` | integer | limit czasu procesu, najwyżej limit Operatora | 1800 |
| `run` | `slowest` | integer | liczba najwolniejszych testów w wyniku | 0 |
| `failed`, `show` | `run_id` | string | przebieg `run-N` | ostatni |
| `show` | `test`, `status` | string, enum | filtr przypadków; `fail`, `pass`, `skip`, `all` | wszystkie, `fail` |
| `list` | `limit` | integer | liczba przebiegów | 10 |
| wszystkie | `failures`, `message_lines` | integer | liczba awarii z treścią; wiersze treści jednej awarii | 5, 6 |

Wynik `run`:

```
FAIL run-12 bun: 41 ok, 2 fail, 1 skip w 3.2s | kod 1 | odcisk 5f0c1d2a9b3e4f60
REGRESJE (1) względem run-9: src/a.test.ts > grupa > liczy sumę
naprawione (1): src/b.test.ts > grupa > czyta plik
FAIL src/a.test.ts > grupa > liczy sumę (0.01s)
  AssertionError: expect(received).toBe(expected)
  Expected: 2
  Received: 1
ponowienie nieudanych: TestRun action=failed run_id=run-12
```

Status: `PASS` (kod 0, bez awarii), `FAIL` (awarie albo kod różny od 0 przy znanych przypadkach), `ERROR` (limit czasu, zatrzymanie albo kod różny od 0 bez rozpoznanych przypadków; wynik zawiera koniec wyjścia i ścieżki plików wyjścia). Regresja to przypadek nieudany, który w ostatnim wcześniejszym przebiegu tego projektu w sesji przeszedł; „naprawione” to kierunek odwrotny. Polecenie `failed` buduje wywołanie frameworka obejmujące wyłącznie nieudane przypadki (`bun`, `vitest`, `jest`: pliki i wzorzec nazw; `pytest`: identyfikatory węzłów; `go`: pakiety i `-run`; `cargo`: nazwy z `--exact`); dla `npm` i `custom` ponawiany jest cały zakres z uwagą w wyniku. Przypadki spoza wyboru, które `bun` i `vitest` zgłaszają przy ponowieniu jako pominięte, nie wchodzą do liczników. Awaria całego pakietu Go (`(pakiet)`) albo pliku jest (`(plik)`) ponawia pakiet albo plik bez wzorca nazw.

Odczyt wyników frameworków, sprawdzony na rzeczywistym wyjściu (próbki w `native/verify/tests/fixtures`):

| Framework | Wersja sprawdzona | Źródło przypadków | Szczegóły odczytu |
|---|---|---|---|
| `bun` | 1.4.2 | raport JUnit (`--reporter=junit`), a bez raportu wiersze `(pass)`, `(fail)`, `(skip)`, `(todo)` | grupa z zagnieżdżenia elementów `testsuite` (atrybut `classname` ma w tym raporcie porządek odwrócony); nazwy powtórzone dostają przyrostek `#2` |
| `vitest` | 5.0.3 | raport JUnit | plik z atrybutu `classname`, grupy z nazwy przypadku rozdzielonej znakiem `>` |
| `jest` | 30.5.2 | raport `--json` | plik, którego nie da się wczytać, jest przypadkiem `(plik)`; z treści awarii znikają ramki stosu z `node_modules` i modułów wewnętrznych, ścieżki są względne |
| `pytest` | 9.1.1 | raport JUnit (`junit_family=xunit2`) | plik i klasy z atrybutu `classname` względem katalogu projektu; `xfail` jest pominięciem, błąd fixture awarią |
| `go` | 1.26.0 | strumień `go test -json` | błąd budowania pakietu z treścią kompilatora (zdarzenia `build-output`); przypadek nadrzędny podtestów pomijany; wiersze `=== RUN` i `--- FAIL` usuwane z treści |
| `cargo` | 1.98.1 | tekst `cargo test` | pełna ścieżka modułów jako nazwa; `ignored` jest pominięciem; treść paniki z bloku `stdout` przypadku |

Czas przypadku jest dopisywany do wiersza awarii od 10 ms.

Przykłady:

```json
{ "path": "native", "targets": ["verify"], "slowest": 3 }
{ "action": "failed" }
{ "action": "show", "run_id": "run-12", "test": "liczy sumę", "message_lines": 40 }
{ "command": "make test", "timeout_s": 600 }
```

## 4. `TestGate`

Porównuje pokrycie i kontrole jakości z progami polityki Operatora i wydaje werdykt.

| Kontrola (`checks`) | Przekroczenie | Źródło danych |
|---|---|---|
| `tests` | nieudane testy albo błąd przebiegu | przebieg uruchomiony przez bramkę; przy `coverage_file` ostatni przebieg `TestRun` o bieżącym odcisku |
| `coverage` | pokrycie wierszy poniżej 80% | raport LCOV, Cobertura XML albo profil Go |
| `critical` | łączne pokrycie plików pasujących do wzorców krytycznych poniżej 90% | wzorce z `DANACO_TOOLS_VERIFY_CRITICAL_PATHS` i parametru `critical` |
| `regression` | spadek pokrycia ponad 2 punkty procentowe | najwyższe pokrycie wcześniejszych bramek projektu w sesji albo `baseline_file` |
| `vulnerabilities` | podatność zależności o wadze co najmniej `high` albo nieznanej | `bun audit`, `pnpm audit`, `npm audit`, `pip-audit`, `govulncheck`, `cargo audit` dobrane po plikach blokad |
| `analysis` | werdykt `FAIL` pełnej analizy `CodeAnalyze` o bieżącym odcisku | rekord `an-N` |

Werdykt: `PASS` (wszystkie kontrole wykonane, bez przekroczeń), `FAIL` (co najmniej jedno przekroczenie), `INCOMPLETE` (brak przekroczeń, lecz kontrola nie została wykonana: pominięta parametrem `checks`, brak programu audytu, brak raportu pokrycia, brak analizy dla bieżącego kodu). `INCOMPLETE` jest błędem wywołania, o ile Operator nie ustawi `DANACO_TOOLS_VERIFY_GATE_STRICT=0`. Parametry `min_coverage` i `min_critical` mogą próg wyłącznie podnieść; wartość niższa od polityki daje `ERR policy_violation`.

| Parametr `check` | Typ | Znaczenie | Domyślnie |
|---|---|---|---|
| `path`, `framework`, `targets`, `timeout_s` | jak w `TestRun` | przebieg testów z pomiarem pokrycia | — |
| `coverage_file` | string | gotowy raport pokrycia zamiast przebiegu testów | brak |
| `baseline_file` | string | raport punktu odniesienia dla regresji | wcześniejsze bramki sesji |
| `critical` | string[] | dodatkowe wzorce glob ścieżek krytycznych | brak |
| `min_coverage`, `min_critical` | number | progi nie niższe niż w polityce | 80, 90 |
| `checks` | enum[] | kontrole do wykonania | wszystkie |
| `weakest` | integer | liczba plików o najniższym pokryciu w wyniku | 5 |

Pomiar pokrycia uruchamiają: `bun test --coverage --coverage-reporter=lcov`, `vitest run --coverage`, `jest --coverage`, `pytest --cov=. --cov-report=lcov:<plik>` (wymaga `pytest-cov`), `go test -coverprofile=<plik>`, `cargo llvm-cov --lcov`. Dla `npm` i `custom` raport podaje się parametrem `coverage_file`. Pomiar sprawdzono na rzeczywistych przebiegach `bun` 1.4.2, `jest` 30.5.2, `vitest` 5.0.3, `pytest` 9.1.1 z `pytest-cov`, `go` 1.26.0 i `cargo-llvm-cov` 0.9.1. Plik danych `coverage.py` trafia do katalogu sesji (zmienna `COVERAGE_FILE`), a ścieżki importu z profilu Go są sprowadzane do ścieżek względem katalogu projektu na podstawie `go.mod`.

Przebieg testów wykonany przez samą bramkę jest podstawą kontroli `tests` także wtedy, gdy testy zmieniły pliki projektu (na przykład `cargo` zapisał `Cargo.lock`); wynik zawiera wtedy uwagę z odciskiem sprzed i po przebiegu. Przebieg wcześniejszy (przy `coverage_file`) musi mieć odcisk bieżącego kodu.

```
FAIL gate-14: przekroczeń 2 | testy 41 ok, 0 fail | pokrycie 76.3% (próg 80) | krytyczne 91.0% (próg 90) | regresja −3.1 pkt (limit 2) | podatności 0 (≥high), wszystkich 1 | analiza PASS | odcisk 5f0c1d2a9b3e4f60
PRZEKROCZENIE: pokrycie ogólne 76.3% < 80%
PRZEKROCZENIE: regresja pokrycia 3.1 pkt > 2 pkt (79.4% → 76.3%, gate-9)
najsłabsze pliki: src/io.ts 12.0% (3/25); src/cli.ts 40.0% (8/20)
```

Przykłady:

```json
{ "critical": ["src/core/**", "src/pay.ts"] }
{ "coverage_file": "coverage/lcov.info", "baseline_file": "/abs/main-lcov.info", "checks": ["coverage", "regression"] }
{ "action": "policy" }
```

## 5. `EvidenceRecord`

Zapisuje twierdzenie o pracy z dowodem. Polecenie dowodowe wykonuje samo narzędzie, więc kod wyjścia i skrót wyjścia nie pochodzą od agenta. Rekord zawiera: twierdzenie, polecenie, katalog, oczekiwany i rzeczywisty kod wyjścia, skrót SHA-256 wyjścia (stdout i stderr), ścieżkę pliku wyjścia w katalogu sesji, odcisk kodu w zakresie `paths`, zadanie, nazwę i pieczęć (SHA-256 treści rekordu). Dowód jest potwierdzony, gdy kod wyjścia równa się `expect_exit`, polecenie nie przekroczyło limitu czasu i wyjście pasuje do `expect_output`; dowód niepotwierdzony jest zapisywany i zwracany jako błąd z końcem wyjścia.

| Polecenie | Parametr | Typ | Znaczenie | Domyślnie |
|---|---|---|---|---|
| `record` | `claim` | string | twierdzenie (3–300 znaków) | wymagany |
| `record` | `command` | string | wiersz poleceń bash wykonywany jako dowód | wymagany, gdy brak `reference` |
| `record` | `reference` | string | rekord jako dowód: `run-N`, `gate-N`, `an-N` (potwierdzony przy wyniku `PASS`) | brak |
| `record` | `expect_exit` | integer | oczekiwany kod wyjścia | 0 |
| `record` | `expect_output` | string | wyrażenie regularne wymagane w wyjściu | brak |
| `record` | `taskId` | string | zadanie, którego dowód dotyczy | brak |
| `record` | `name` | string | nazwa dla `done_when {evidence}`; nowszy dowód nazwy zastępuje starszy | identyfikator |
| `record` | `path`, `paths` | string, string[] | katalog projektu; zakres odcisku | katalog roboczy, cały projekt |
| `record` | `timeout_s` | integer | limit czasu polecenia, najwyżej limit Operatora | 600 |
| `list` | `taskId`, `name`, `limit` | — | filtr i liczba dowodów | wszystkie, 20 |
| `revoke` | `evidence_id`, `reason` | string | odwołanie dowodu z przyczyną | wymagane |

```
ev-21 POTWIERDZONY [testy] „testy modułu verify przechodzą” | kod 0 (oczekiwany 0) | wynik 9c1f0a77b2d4 | odcisk 5f0c1d2a9b3e4f60 | zadanie 7
```

Przykłady:

```json
{ "claim": "testy modułu verify przechodzą", "command": "bun test verify", "path": "native", "taskId": "7", "name": "testy" }
{ "claim": "bramka jakości zaliczona", "reference": "gate-14", "taskId": "7" }
{ "claim": "migracja nie zostawia starej nazwy", "command": "grep -rn stara_nazwa src", "expect_exit": 1, "paths": ["src"] }
```

## 6. `EvidenceVerify`

Ocenia dowody względem bieżącego kodu i kryteria `done_when`.

| Status dowodu | Znaczenie |
|---|---|
| `AKTUALNY` | potwierdzony, odcisk kodu w zakresie dowodu bez zmian |
| `NIEAKTUALNY` | kod zmieniony od zapisu; wynik wymienia zmienione pliki i polecenie odświeżenia |
| `NIEPOTWIERDZONY` | polecenie nie dało oczekiwanego wyniku |
| `ODWOŁANY` | odwołany poleceniem `revoke` |
| `NARUSZONY` | treść rekordu nie zgadza się z pieczęcią |

Kryteria `done_when` (obiekt, tablica albo tekst JSON): `{ "command": "...", "expect_exit": 0 }` jest spełnione przez aktualny dowód tego polecenia, a przy jego braku polecenie jest wykonywane i zapisywane jako nowy dowód (`execute: false` wyłącza wykonanie); `{ "evidence": "nazwa" }` jest spełnione przez aktualny dowód o tej nazwie albo identyfikatorze. Kryterium opisowe jest niesprawdzalne maszynowo. Werdykt: `SPEŁNIONE` (wszystkie kryteria spełnione), `NIESPEŁNIONE` (kryterium sprawdzalne niespełnione), `NIEPEŁNE` (brak kryteriów albo kryteria opisowe). Kryteria zadania czyta usługa `tasks`; gdy nie jest podłączona, kryteria podaje parametr `done_when`, a wynik zawiera notę.

| Polecenie | Parametr | Typ | Znaczenie | Domyślnie |
|---|---|---|---|---|
| wszystkie | `taskId`, `evidence_id`, `name` | string | wybór dowodów | wszystkie (najnowszy każdej nazwy) |
| `check` | `done_when` | object, array, string | kryteria do oceny | `done_when` zadania `taskId` |
| `check` | `execute` | boolean | wykonanie polecenia kryterium bez aktualnego dowodu | `true` |
| `check` | `path` | string | katalog wykonania poleceń kryteriów | katalog roboczy |
| `refresh` | `timeout_s` | integer | limit czasu ponawianych poleceń | 600 |

```
zadanie 7: NIESPEŁNIONE 1/2 | dowody: aktualne 1, nieaktualne 1, niepotwierdzone 0
OK polecenie „bun test verify” → kod 0: ev-21 AKTUALNY
BRAK dowód „przeglad”: ev-19 NIEAKTUALNY
ev-19 [przeglad] NIEAKTUALNY „przegląd wykonany” | zmieniono plików 2: verify/a.ts, verify/b.ts | odśwież: EvidenceVerify action=refresh evidence_id=ev-19
```

## 7. `CodeAnalyze`

Uruchamia narzędzia projektu i kontrole wbudowane, łączy ustalenia bez powtórzeń, sortuje je według wagi (błąd, ostrzeżenie, informacja), rodzaju kontroli, pliku i wiersza oraz wydaje werdykt bramki.

| Kontrola | Narzędzie i warunek użycia | Waga ustaleń |
|---|---|---|
| `lint` | `biome` (`biome.json`), `eslint` (plik konfiguracji), `ruff` (pliki `.py`), `go vet` (`go.mod`), `clippy` (`Cargo.toml`) | według narzędzia |
| `types` | `tsc` (`tsconfig.json`), `mypy` (konfiguracja mypy) | błąd |
| `format` | `prettier` (konfiguracja), `biome`, `ruff format`, `gofmt`, `rustfmt` | ostrzeżenie |
| `complexity` | wbudowana: złożoność cyklomatyczna każdej funkcji osobno (sekcja 7.2) | błąd ponad próg 15 |
| `duplication` | wbudowana: powtórzone bloki co najmniej 8 wierszy kodu; pliki testów pomijane, o ile nie podano `include_tests` | ostrzeżenie za blok, błąd przy udziale ponad 5% |

Werdykt `FAIL` dają błędy, a przy `fail_on: "warning"` (albo polityce `ANALYZE_FAIL_ON=warning`) także ostrzeżenia. `complexity_max` może próg wyłącznie obniżyć. `paths` i `changed_only` zawężają zakres; analiza częściowa jest oznaczona w wyniku i nie zastępuje analizy pełnej w `TestGate`. Narzędzia projektu działają równolegle; brak programu albo konfiguracji jest odnotowany w wierszu `uwaga`. Odczyt wyjścia sprawdzono na rzeczywistych przebiegach: `tsc`, `eslint` 10.12.0, `biome` 2.5.15 (lint i format), `prettier` 3.9.9, `ruff` 0.16.7 (lint i format), `mypy` 2.3.1, `go vet` i `gofmt` 1.26.0, `clippy` i `rustfmt` 1.98.1; polecenie `format` sprawdzono z `gofmt`, `rustfmt`, `biome` i `ruff`.

| Polecenie | Parametr | Typ | Znaczenie | Domyślnie |
|---|---|---|---|---|
| wszystkie | `path` | string | katalog projektu | katalog roboczy |
| `check`, `format`, `tools` | `paths`, `changed_only` | string[], boolean | zakres: wskazane ścieżki; pliki zmienione względem rewizji git | cały projekt |
| `check` | `checks` | enum[] | `lint`, `types`, `format`, `complexity`, `duplication` | wszystkie |
| `check` | `include_tests`, `complexity_max`, `fail_on` | — | sterowanie kontrolami i werdyktem | `false`, 15, `error` |
| `check`, `show` | `min_severity`, `max_findings` | enum, integer | filtr i liczba ustaleń w wyniku | `warning`, 15 |
| `show` | `analysis_id`, `check`, `file`, `offset` | — | odczyt zapisanej analizy | ostatnia |
| `format` | `plan_id`, `sample_lines` | string, integer | wykonanie planu; długość próbki różnic | podgląd, 12 |

```
FAIL an-30: błędy 2, ostrzeżenia 4, informacje 0 | pliki 58 | typy tsc 1, format prettier 3, złożoność max 19 (próg 15, funkcji 310), duplikacja 1.2% (próg 5) | 2.4s | odcisk 5f0c1d2a9b3e4f60
E src/a.ts:10:5 [tsc TS2322] Type 'string' is not assignable to type 'number'.
E src/b.ts:40 [builtin complexity] Klasa.metoda: złożoność cyklomatyczna 19 > 15
W src/c.ts [prettier] plik wymaga formatowania
```

### 7.1 Polecenie `format` (zmiana plików)

1. Podgląd (bez `plan_id`): narzędzie formatujące wskazuje pliki do zmiany, nowa treść powstaje w pamięci przez standardowe wejście narzędzia, a wynik podaje identyfikator planu, wykaz plików z liczbą wierszy dodanych i usuniętych oraz próbkę różnic. Żaden plik nie jest zapisywany.
2. Wykonanie (`plan_id`): plan jest jednorazowy i traci ważność po zmianie któregokolwiek pliku (`ERR plan_stale`) albo po czasie ważności. Przed zapisem nowa treść przechodzi kontrolę składni; nowy błąd odrzuca całą operację bez zapisu (`ERR format_rejected`). Zapis obejmuje wyłącznie pliki planu, jest poprzedzony migawką i rejestrowany jako operacja `op-N`, którą cofa `Undo`. Błąd zapisu wycofuje pliki już zmienione.

```
PODGLĄD plan-4: do sformatowania plików 2 (prettier 1, ruff 1), +2 −4
src/a.ts +1 −2
tools/c.py +1 −2
próbka różnic:
--- src/a.ts
+++ src/a.ts
@@ -1,2 +1 @@
-export const  a = {x:1,
- y:2}
+export const a = { x: 1, y: 2 };
wykonanie: CodeAnalyze action=format plan_id=plan-4
```

```
op-9 sformatowano plików 2 (prettier 1, ruff 1), +2 −4 | cofnięcie: Undo action=operation operation_id=op-9
```

### 7.2 Złożoność cyklomatyczna

Złożoność funkcji to 1 plus liczba punktów decyzji w jej własnym kodzie; komentarze, napisy i literały wyrażeń regularnych są pomijane.

| Język | Punkty decyzji | Granice funkcji | Narzędzie wzorcowe |
|---|---|---|---|
| JavaScript, TypeScript | `if`, `for`, `while`, `case`, `catch`, operator warunkowy `?:`, `&&`, `\|\|`, `??` oraz przypisania logiczne `&&=`, `\|\|=`, `??=` | własny rozbiór (`native/verify/scriptscan.ts`): deklaracje, wyrażenia funkcyjne, funkcje strzałkowe, metody klas i literałów obiektów, akcesory; funkcja zagnieżdżona jest liczona osobno i nie podnosi złożoności funkcji nadrzędnej | reguła `complexity` ESLint 10.12.0 |
| Python | `if`, `elif`, `for`, `while`, `except`, `and`, `or`, gałąź `case` inna niż `case _`; wyrażenia składane liczą `for` i `if` | wcięcia (`native/verify/complexity.ts`); funkcja zagnieżdżona osobno, wyrażenie `lambda` z funkcją nadrzędną | radon 6.0.1 |
| Go | `if`, `for`, `case`, `&&`, `\|\|` | analiza struktury `native/safety`; literał funkcyjny liczy się do funkcji nadrzędnej (jak w gocyclo) | lizard 1.24.0 |
| Rust | `if`, `while`, `for`, ramię `match` inne niż `_`, `&&`, `\|\|` (pusta lista parametrów domknięcia `\|\|` nie jest operatorem); operator `?` nie jest punktem decyzji | analiza struktury `native/safety` | lizard 1.24.0 |
| Java, C, C++, C#, PHP | `if`, `elseif`, `for`, `foreach`, `while`, `case`, `catch`, `?:`, `&&`, `\|\|`, `??` | analiza struktury `native/safety` | lizard 1.24.0 |

Nazwa funkcji w ustaleniu niesie klasę (`Klasa.metoda`) i funkcję nadrzędną (`funkcja > (anonimowa)`); wiersz wskazuje początek funkcji.

Zgodność z narzędziami wzorcowymi (próbki w `native/verify/tests/fixtures/complexity`, test `native/verify/tests/complexity.test.ts`):

- Wszystkie wartości próbek są równe wartościom narzędzi wzorcowych, poza odstępstwami wymienionymi niżej.
- Kod `native/` przepisany na JavaScript (8518 funkcji w 408 plikach): 8305 funkcji ma wartość równą wartości ESLint, 213 niższą, żadna wyższą; ESLint nie zgłasza żadnej funkcji, której kontrola nie znalazła, i odwrotnie. Wszystkie 213 różnic to wartości domyślne parametrów i wzorców rozkładu.
- Odstępstwa zamierzone (definicja klasyczna): łańcuch opcjonalny `?.` oraz wartości domyślne nie są punktami decyzji (ESLint od wersji 9 liczy jedne i drugie); w Pythonie `assert`, `lambda` i gałąź `else` pętli nie są punktami decyzji (radon je liczy); lizard liczy literał funkcyjny Go osobno, a zapis `\|\|` domknięcia Rust jako operator.
- Ograniczenia: w językach innych niż JavaScript, TypeScript i Python granice funkcji wyznacza analiza struktury `native/safety`, a domknięcia liczą się do funkcji nadrzędnej; typ funkcyjny w adnotacji może zostać policzony jako funkcja o złożoności 1 (zawyża liczbę funkcji w wierszu zbiorczym, nie zmienia ustaleń).

## 8. Usługi

Program importuje wyłącznie `native/core` i `native/safety`. Usługi `lsp` i `git` nie są używane: kontrola typów całego projektu wymaga kompilatora (`tsc`, `mypy`), a nie diagnostyki pojedynczego pliku, natomiast odcisk kodu potrzebuje skrótów obiektów z indeksu (`git ls-files -s`), których usługa `git` nie udostępnia.

| Usługa | Kierunek | Interfejs | Zachowanie bez usługi |
|---|---|---|---|
| `tasks` | używana przez `EvidenceVerify` | `TasksApi.get(taskId)` zwraca `{ id, subject?, status?, done_when? }` albo `undefined` (typ w `native/verify/evidencetools.ts`) | kryteria podaje parametr `done_when`; wynik zawiera notę |
| `verify` | udostępniana (`verifyService`) | `taskEvidence(context, taskId)`, `doneWhen(context, taskId, doneWhen, dir?)` (bez wykonywania poleceń), `evidence(context, { taskId?, limit? })`, `lastTestRun(context, dir?)`, `lastGate(context, dir?)`, `lastAnalysis(context, dir?)`; integrator podłącza ją w `native/services.ts` | — |

## 9. Testy

```bash
cd /danaco-nexus/danaco-projects/danaco-code-mcp/native
bun test verify
bun test verify --coverage
bun run typecheck
bun core/scripts/check.ts all
```

Testy używają katalogu sesji i katalogów projektów w `$TMPDIR` i usuwają je po sobie. Testy integracyjne uruchamiają programy `bun`, `git`, `tsc`, `prettier` i `ruff` z `PATH`; programy audytu zależności są zastępowane skryptami tworzonymi w `$TMPDIR`. Każdy wykonawca testów (`makeBench` w `tests/helpers.ts`) przekazuje programom własny `TMPDIR` (`$TMPDIR/danaco-verify-tmp-*`) usuwany przy zamknięciu: `prettier` (kontrola formatu `CodeAnalyze` i `TestGate`) wywołuje `module.enableCompileCache()` Node i zakłada w katalogu tymczasowym `node-compile-cache`, który inaczej zostawał w `$TMPDIR` po `bun test verify`.

| Plik testów | Zakres |
|---|---|
| `tests/realoutput.test.ts` | parsery na utrwalonym wyjściu rzeczywistych programów z `tests/fixtures`: raporty `bun`, `vitest`, `jest`, `pytest`, `go test -json`, `cargo test`, raporty pokrycia (LCOV z `bun` i `pytest-cov`, Cobertura z `coverage.py`, profil Go), audyty `cargo audit` i `govulncheck` |
| `tests/complexity.test.ts` | złożoność cyklomatyczna na próbkach wzorcowych z `tests/fixtures/complexity` (wartości z ESLint, radon i lizard) oraz granice funkcji |
| `tests/core.test.ts` | pula `verify`, polecenia sterujące, kod wyjścia w rekordzie zadania, przebieg własny bramki |
| `tests/testrun.test.ts`, `tests/testgate.test.ts`, `tests/evidence.test.ts`, `tests/analyze.test.ts` | narzędzia od wywołania do zdarzenia wyniku |
| `tests/frameworks.test.ts`, `tests/units.test.ts` | wykrywanie frameworków, budowa wierszy poleceń, parsery i funkcje pomocnicze |

Pliki próbek mają rozszerzenia `.txt`, `.xml`, `.json`, `.jsonl` i `.lcov`; ścieżki bezwzględne i nazwa serwera zostały w nich zastąpione wartościami neutralnymi.

## 10. Zgodność z MCP i pomiar

Żadne z pięciu narzędzi nie ma odpowiednika w serwerze MCP, więc nie istnieje wykaz parametrów MCP do odwzorowania ani wynik MCP do porównania. Odpowiednikiem w pracy z MCP jest polecenie w `Bash` i ręczne czytanie wyjścia; pomiar porównuje więc wynik narzędzia z surowym wyjściem tego samego polecenia (próbki z trzema nieudanymi testami, serwer danaco-nexus, najlepszy z 3–5 przebiegów):

| Scenariusz | Surowe wyjście polecenia | Wynik narzędzia przed poprawkami | Wynik narzędzia po poprawkach |
|---|---|---|---|
| `TestRun` jest (3 awarie i plik bez możliwości wczytania) | 1737 znaków | 1138 znaków (ponad limit 1000), 217 ms | 869 znaków, 191 ms |
| `TestRun` bun (3 awarie) | 1604 znaki | 564 znaki, 5 ms | 540 znaków, 4 ms |
| `TestRun` go (3 awarie, w tym błąd budowania) | 5384 znaki (`go test -json`) | 565 znaków bez treści błędu kompilatora, 93 ms | 596 znaków z treścią błędu kompilatora, 78 ms |
| `CodeAnalyze checks=[complexity]` na katalogu `native` gałęzi integracyjnej | — | 785 znaków, 273 ms | 599 znaków, 156 ms |
| sama kontrola złożoności na 408 plikach `native` (bez odcisku kodu) | — | 252,2 ms, 3835 funkcji | 131,4 ms, 8645 funkcji |
