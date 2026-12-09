<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
<!-- -->
<!-- Module:           services/git-test/program.md -->
<!-- Responsibility:   Manifest of the program git-test: tool, command, areas, configuration, variables, results, exit codes and tests. -->
<!-- Dependencies:     none -->
<!-- Author:           Danaco Official -->
<!-- Version:          1.2.2, 2026-12-09 -->
<!-- License:          see the LICENSE file or https://www.danaco-group.pl -->
# Program git-test

Klucz: `git-test` · pakiet: `danaco_git_test` (wersja 1.2.2) · tytuł: Danaco Git Test · obszar ustawień: `GIT_TEST` · status: zbudowany, wdrożony
(wydanie produkcyjne serwera `/danaco-nexus/danaco-programs/agents/danaco-code-mcp`).

| | |
|---|---|
| **Przedmiot** | Testowanie i naprawa projektów: kontrola kodu, testów, konfiguracji, dokumentacji i struktury repozytorium; ustalenia z plikiem, wierszem, poziomem ważności i oczekiwaną wartością; poprawki weryfikowane i cofane przy regresji |
| **Narzędzie MCP** | `GitTest` (pełna nazwa `mcp__Danaco__GitTest`, grupa `DanacoGit`, moduł `/danaco-nexus/danaco-projects/danaco-code-cli/danaco-code-mcp/repository/services/git/src/danaco_git/git_test_tool.py`) |
| **Polecenie** | `danaco-git-test` (PATH: `/danaco-nexus/danaco-programs/bin/danaco-git-test` → `/danaco-nexus/danaco-programs/agents/danaco-code-mcp/services/git-test/bin/danaco-git-test`; moduł `danaco_git_test.cli`) |
| **Wejście w repozytorium projektu** | `tools/git-test/git-test.py` (szablon repozytorium; haki `.githooks/pre-commit` i `.githooks/pre-push`) |
| **Konfiguracja repozytorium** | `.github/git-test.json` w katalogu głównym repozytorium projektu |
| **Opis szczegółowy** | `/danaco-nexus/danaco-projects/danaco-code-cli/danaco-code-mcp/repository/services/git-test/README.md` |

## 1. Narzędzia

| Nazwa w programie | Po build | Nazwa źródłowa | Podgląd | Status |
|---|---|---|---|---|
| Git Test | `GitTest` | `ProjectVerify` (do 2026-12-08) | przebieg (`report`: postęp jednostek, ustalenia, zdarzenia `fix-*` z różnicą) | zbudowane |

Opisy narzędzia dla agentów (trzy poziomy serwera Danaco):

| Poziom | Miejsce | Długość |
|---|---|---|
| 1, start sesji | opis pozycji `DanacoGit` w `/danaco-nexus/danaco-projects/danaco-code-cli/danaco-code-mcp/repository/packages/core/src/danaco_core/group_entries.py` | do 450 znaków |
| 2, otwarcie grupy | wpis `GitTest` w `/danaco-nexus/danaco-projects/danaco-code-cli/danaco-code-mcp/repository/packages/core/src/danaco_core/groups.py` | do 450 znaków |
| 3, schemat narzędzia | `DESCRIPTION` w `git_test_tool.py` (sekcje `# Instrukcje`, `NIE należy`, `Przykład`) | bez limitu |

## 2. Akcje i pola narzędzia GitTest

| Pole | Wartości | Wartość domyślna | Znaczenie |
|---|---|---|---|
| `action` | `run`, `status`, `results`, `stop`, `resume`, `list` | `run` | uruchomienie przebiegu albo działanie na przebiegu `run_id` |
| `path` | ścieżka bezwzględna katalogu w repozytorium git | katalog roboczy serwera | repozytorium projektu |
| `mode` | `check`, `fix` | `check` | `check` nie zmienia plików; `fix` stosuje poprawki weryfikowane (rozdział 5) |
| `scope` | `staged`, `changed`, `full`, `release` | `full` | pliki indeksu, pliki zmienione względem gałęzi bazowej, wszystkie pliki, wszystkie pliki z obszarami wydania |
| `areas` | identyfikatory obszarów; `["list"]` zwraca wykaz | wszystkie obszary zakresu | zawężenie obszarów |
| `variant` | `fast`, `vm`, `github` | `fast` | ten serwer, sesje testowe brokera maszyn, workflow GitHub |
| `background` | `true`, `false` | `false` | przebieg w tle; wynik zawiera `run_id` |
| `follow_commits` | `true`, `false` | `false` | migawka podąża za nowymi commitami |
| `run_id` | identyfikator przebiegu | najnowszy przebieg | cel akcji `status`, `results`, `stop`, `resume` |
| `offset`, `limit` | liczby całkowite | `0`, `100` | stronicowanie akcji `results` |
| `rule`, `area`, `severity` | przedrostek reguły, obszar, poziom (kilka po przecinku) | brak | zawężenie ustaleń akcji `results` |

## 3. Polecenie danaco-git-test

| Opcja | Znaczenie |
|---|---|
| `--path`, `--root PATH` | katalog w repozytorium |
| `--level pre-commit\|pre-push\|full\|release` | poziom haka: zakres `staged`, `changed`, `full`, `release` |
| `--scope`, `--mode check\|fix\|report\|block`, `--fix`, `--check` | zakres i tryb; `report` zawsze kończy się kodem 0, `block` kodem 1 przy niepowodzeniu |
| `--areas`, `--only` | obszary albo etapy (`static`, `deep`, `rules`, `tests`, `property`, `web`) |
| `--base` | gałąź bazowa porównań (domyślnie `origin/main`) |
| `--format text\|json`, `--json` | format raportu |
| `--progress` | wiersz postępu i zdarzenia poprawek na stderr |
| `--no-run-log`, `--run-id`, `--snapshot`, `--follow-commits` | dziennik przebiegu i migawka commita |
| `--variant fast\|vm\|github` | miejsce wykonania |
| `--post-status`, `--target-url` | status commita `danaco/git-test` w GitHub |
| `--list-areas` | wykaz obszarów, etapów i zmiennych bez uruchamiania |
| `--version` | wersja pakietu |

Polecenia przebiegów: `danaco-git-test runs|status|watch|results|stop|resume` (`runs` odpowiada akcji `list` narzędzia, `watch` pokazuje postęp na bieżąco).

Kody wyjścia: `0` przebieg zaliczony albo tryb `report`; `1` przebieg niezaliczony; `2` błąd wywołania, konfiguracji albo dziennika przebiegu.

## 4. Obszary

| Obszar | Zakresy | Kontrola |
|---|---|---|
| `conflicts` | staged, full, release | znaczniki konfliktów scalania |
| `config` | staged, full, release | konfigurowalność (wartości stałe zamiast zmiennych) |
| `standard` | staged, full, release | standard projektu |
| `secrets` | staged, full, release | sekrety w plikach |
| `whitespace` | staged, full, release | białe znaki i końce wierszy |
| `commits` | changed, full, release | Conventional Commits i DCO |
| `dead-code` | staged, full, release | martwy kod |
| `shell-tests` | changed, full, release | testy repozytorium `tests/run-all.sh` |
| `quality` | full, release | pokrycie i mutacje testów |
| `changed-tests` | changed | testy dotknięte zmianą |
| `property-tests` | full, release | testy właściwości i kontraktowe |
| `rules-length`, `rules-versions`, `rules-comments`, `rules-duplicates`, `rules-directories`, `rules-graph`, `rules-documentation` | staged albo full, release | długość i złożoność, wersje nagłówków, komentarze formalne, powielony kod, układ katalogów, graf importów, aktualność dokumentacji |
| `runtime-host` | full, release | stan środowiska hosta |
| `static-deep` | staged, full, release | analiza głęboka (ruff, mypy, staticcheck, clippy, tsc) |
| `tests` | full, release | testy projektu (pytest, `node --test`, vitest, go test, cargo test) |
| `race`, `hollow`, `mutation`, `flaky`, `migrations` | full, release (`flaky`: release) | współbieżność, testy-wydmuszki, mutacje, testy niestabilne, migracje |
| `dependencies`, `audit` | full, release (`audit`: release) | zależności i audyt podatności (osv-scanner) |
| `names`, `headers` | staged, full, release | nazwy i nagłówki plików |
| `contracts`, `properties` | full, release | kontrakty i fuzzing (Go, Rust, TypeScript) |
| `ecosystems` | staged, full, release | wykrywanie ekosystemów i reguły języków |
| `runtime`, `seo` | full, release | runtime w przeglądarce i SEO |
| `design`, `performance` | full, release | tokeny i komponenty; paczki, benchmarki, lintery |
| `staging` | release | wydania w stagingu i testy dymne (pomijany bez programu `deploy/releases.py`) |

Pełny wykaz z opisami zwraca `danaco-git-test --list-areas`.

## 5. Tryb fix: poprawki weryfikowane

| Krok | Działanie |
|---|---|
| zapis stanu | przed obszarem: rozmiar i czas zmiany każdego pliku, treść plików różnych od indeksu i nieśledzonych |
| ogłoszenie | po obszarze każda zmiana pliku trafia od razu do podglądu i dziennika: zdarzenie `fix-applied` z polami `area`, `path`, `change`, `stat`, `reason`, `diff` |
| składnia | plik `.py`, `.json` i `.toml` poprawny przed zmianą musi być poprawny po zmianie |
| ponowna kontrola | obszar w trybie `check` nie może zgłosić w zmienionym pliku więcej ustaleń reguły niż przed poprawką (bez ustaleń poprawionych) |
| testy | po wszystkich obszarach obszar `tests` nie może mieć niezaliczonego testu, który przechodzi na treści sprzed poprawek; klucz `fix.verify_tests` (domyślnie `true`) |
| cofnięcie | plik wraca do treści sprzed poprawki tylko wtedy, gdy ma nadal treść po poprawce (zapis atomowy, prawa pliku zachowane) |

Reguły: `fix.reverted` (warning), `fix.revert-conflict` (error), `fix.unexplained-change` (error). Raport ma pole `fixes` ze stanem każdej
zmiany (`verified`, `reverted`, `conflict`, `unexplained`).

## 6. Ustalenia i raport

- Pola ustalenia: `rule`, `path`, `line`, `column`, `message`, `expected`, `area`, `ecosystem`, `fix_applied`, `reproduction`, `stack`,
  `end_line`, `machine`, `severity`.
- Poziomy ważności: `blocker` (blokuje wydanie), `error`, `warning`, `style`, `environment` (kontrola niewykonana).
- Raport JSON: `version`, `root`, `scope`, `mode`, `seconds`, `passed`, `findings_total`, `fixed_total`, `by_rule`, `blocking_total`,
  `by_severity`, `by_area`, `fixes`, `results`.
- Dziennik przebiegu: katalog `DANACO_CODE_MCP_GIT_TEST_RUNS_DIR/<run_id>` z plikami `events.jsonl`, `findings.jsonl`, `state.json`,
  `report.json` i `tests.jsonl`.

## 7. Zmienne

Wszystkie zmienne mają przedrostek `DANACO_CODE_MCP_GIT_TEST_`:

| Zmienna | Znaczenie | Wartość domyślna |
|---|---|---|
| `PROGRAMS_DIR` | katalogi programów zewnętrznych przeszukiwane przed PATH | brak |
| `REMOTE_URL`, `REMOTE_TOKEN_FILE`, `REMOTE_TOOL`, `REMOTE_TIMEOUT` | zdalne źródło programów | brak, brak, `ProgramsRun`, `900` |
| `STEP_TIMEOUT` | limit czasu programu lokalnego w sekundach | `900` |
| `PLUGINS` | moduły z dodatkowymi obszarami | brak |
| `WORKDIR` | katalog nadrzędny katalogów roboczych | katalog tymczasowy systemu |
| `BASE` | gałąź bazowa porównań | `origin/main` |
| `RUNS_DIR`, `RUNS_KEEP` | dzienniki przebiegów i ich liczba | `$XDG_STATE_HOME/danaco-git-test/runs`, `20` |
| `STALL_SECONDS`, `STALL_KILL_SECONDS` | zawieszenie: zdarzenie `stall` i przerwanie jednostki | `120`, `600` |
| `JOBS` | obszary wykonywane naraz (tryb fix: 1) | liczba rdzeni |
| `CACHE_DIR`, `CACHE_MAX_GB` | trwała pamięć podręczna kompilacji | `<projekt>/build/git-test` albo `$XDG_CACHE_HOME/danaco-git-test/<repozytorium>`, `40` |
| `BUDGET_<POZIOM>_SECONDS` | budżet czasu poziomu haka | `PRE_COMMIT` 30, `PRE_PUSH` 180, `FULL` 900, `RELEASE` 2700 |
| `AREA_<OBSZAR>_<KLUCZ>` | nadpisanie progu obszaru | wartości z `.github/git-test.json` |
| `BROKER_SOCKET` | gniazdo brokera maszyn wariantu `vm` | `/run/danaco-vm-broker/api.sock` |
| `GITHUB_CODE_REF` | tag pakietu dla workflow wariantu `github` | najnowsze wydanie |
| `NODE_MODULES`, `BROWSERS_PATH`, `AXE_PATH` | Playwright i axe obszaru `runtime` | wyniki `npm root -g` i `playwright install --dry-run` |

Pełny wykaz z opisami: `danaco-git-test --list-areas`.

## 8. Testy i wdrożenie

- Testy programu: `PYTHONDONTWRITEBYTECODE=1 python3 -B -m pytest -q -p no:cacheprovider services/git-test/tests` (z katalogu repozytorium);
  testy narzędzia: `services/git/tests/test_git_test_tool.py`.
- Korpus błędów: `src/danaco_git_test/corpus/<obszar>/<przypadek>/{case.json, bug/, fixed/}`; kontrola pokrycia reguł przykładami:
  `tests/test_rule_corpus.py`.
- Wdrożenie: wydanie serwera `danaco-code-mcp` (`deploy/releases.py build`, `stage`, `promote`); polecenie w PATH wskazuje wydanie
  produkcyjne, więc nie wymaga osobnego kroku.

## 9. Nagłówki i stopki plików korpusu

Pliki korpusu w formatach z komentarzem mają nagłówek i stopkę Danaco (`#` w Pythonie, TOML, YAML, INI, jednostkach systemd, plikach `.env`,
`.conf`, `.tsv`, `Caddyfile` i skryptach z wierszem `#!`; `//` w TypeScript, JavaScript, Go, Rust, `go.mod` i PHP po `<?php`; `--` w SQL;
`<!-- -->` w Markdown i HTML po `<!DOCTYPE>`). Jawne numery wierszy w `case.json` są przesunięte o 10 wierszy nagłówka. Bez nagłówka
zostają wyłącznie pliki wymienione niżej.

| Pliki | Powód |
|---|---|
| `case.json`, pliki JSON wariantów i `tests/language_corpus/**/*.json` | JSON nie ma składni komentarza |
| `*.png`, `*.db`, `*.rej`, `*.orig`, `*.BASE.1234`, `*.LOCAL.1234`, `*.REMOTE.1234` | pliki binarne albo pozostałości scalania, których treść jest przedmiotem przypadku |
| `*.txt` i pliki bez rozszerzenia drzew `runtime-host` (`readme.txt`, `x`, `pg-version`, `license`, `enabled`) | dane hosta bez składni komentarza; przypadek sprawdza istnienie ścieżki |
| puste pliki (na przykład `pkg/__init__.py`) | pusty plik jest przedmiotem przypadku |
| `rules-length/file-length*` (5 przypadków) | limit `rules.max_file_lines` przypadku wynosi 5 wierszy, więc nagłówek zmieniłby wariant `fixed` w błędny |
| `static-deep/sql-drop-column`, `sql-index-without-concurrently`, `sql-required-column-without-default` (pliki `migrations/*.sql`) | pliki leżą w katalogu `migrations` i istnieją w `origin/main`, więc każda zmiana treści jest wadą `migrations.applied-changed` kontroli standardu |
| `rules-versions/version-source*` (5 przypadków) | przedmiotem przypadku jest wersja w nagłówku pliku; drugi nagłówek zmieniłby badane miejsce |

<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- Support: support@danaco-group.pl -->
