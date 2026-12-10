<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
<!-- -->
<!-- Module:           services/git-test/README.md -->
<!-- Responsibility:   Describes the project verification library danaco_git_test. -->
<!-- Dependencies:     none -->
<!-- Author:           Danaco Official -->
<!-- Version:          1.1.0 -->
<!-- License:          see the LICENSE file or https://www.danaco-group.pl -->

# Biblioteka weryfikacji projektu (danaco_git_test)

## Cel
Jedna biblioteka Pythona, która sprawdza projekt Danaco: ustalenia z plikiem i wierszem, wyjaśnieniem i statusem poprawki. Korzystają z niej narzędzie MCP `GitTest` (grupa narzędzi git), polecenie `danaco-git-test` i skrypt `tools/git-test/git-test.py` każdego repozytorium Danaco (skrypt nie zawiera kontroli, tylko przekazuje wywołanie temu pakietowi). Działa na każdym hoście: konfiguracja wyłącznie zmiennymi `DANACO_CODE_MCP_GIT_TEST_<NAZWA>`, programy zewnętrzne z PATH, katalogów ze zmiennej albo z serwera MCP po HTTPS.

## Wykaz
| Plik/katalog | Rola |
|---|---|
| `program.md` | formalny opis programu: narzędzia i poziomy opisu, akcje i pola, polecenie i kody wyjścia, obszary, tryb fix, raport, zmienne, testy, wdrożenie i wyjątki nagłówków korpusu |
| `danaco_git_test/area.py` | interfejs wtyczki: klasa `Area` i kontekst `AreaContext` |
| `danaco_git_test/registry.py` | rejestracja i wykrywanie obszarów (wbudowane i wtyczki zewnętrzne) |
| `danaco_git_test/providers.py` | dostawca programów: lokalny, zdalny, łańcuch, błąd braku programu |
| `danaco_git_test/settings.py` | zmienne `DANACO_CODE_MCP_GIT_TEST_*` z typem, wartością domyślną i walidacją |
| `danaco_git_test/engine.py` | wyznaczanie plików zakresu (staged, changed, full, release), uruchomienie obszarów, raport |
| `danaco_git_test/sandbox.py` | reguła `tests.leaves-no-files`: katalog tymczasowy przebiegu testów i wykrywanie pozostawionych plików |
| `danaco_git_test/status.py` | status commita `danaco/git-test` w GitHub (program `gh`) |
| `danaco_git_test/report.py`, `finding.py` | raport (tekst, JSON) i model ustalenia |
| `danaco_git_test/corpus.py`, `corpus/` | korpus wstrzykniętych błędów obszarów |
| `danaco_git_test/techniques/mutant_location.py` | miejsce przeżyłego mutanta mutmut: plik, wiersz pliku źródłowego (różnica `mutmut show` obejmuje wyciętą funkcję), kolumna, wiersze przed i po zmianie |
| `danaco_git_test/areas/` | obszary wbudowane (moduł na rodzinę kontroli); wzorzec: `conflicts.py`; `repository.py`: białe znaki, commity, martwy kod, testy powłoki, jakość testów, testy dotknięte zmianą, testy właściwości |
| `danaco_git_test/machines.py` | wariant `vm`: sesje testowe brokera maszyn dla platform projektu, raport z polem `machine` ustaleń |
| `danaco_git_test/github_runner.py`, `github_job.py`, `github_workflow.py` | wariant `github`: uruchomienia workflow na hoście, krok workflow w zadaniu GitHub, treść i instalacja workflow |
| `danaco_git_test/areas/staging.py`, `design.py`, `performance.py` | obszary `staging` (wydania w stagingu i testy dymne), `design` (tokeny, księga znaku, komponenty) i `performance` (paczki, benchmarki, lintery) |
| `danaco_git_test/design_tokens.py` | wczytywanie tokenów projektu graficznego, odwołania `var(--...)`, kontrast WCAG |
| `danaco_git_test/techniques/properties/go_fuzz.py`, `rust_fuzz.py`, `typescript_fuzz.py` | fuzzing właściwości Go, Rust i TypeScript |
| `danaco_git_test/techniques/detect_rust_race.py` | ThreadSanitizer i Miri dla Rust (obszar `race`) |
| `danaco_git_test/techniques/mypy_groups.py` | podział plików Pythona na wywołania mypy bez powtórzonej nazwy modułu (obszar `static-deep`) |
| `danaco_git_test/fix_changes.py`, `fix_verification.py` | tryb fix: zapis stanu plików przed obszarem, różnica każdej zmiany, weryfikacja poprawki i cofnięcie poprawki z regresją |
| `danaco_git_test/techniques/web/site_pages.py` | strony HTML katalogu serwowanego bez stron wykluczonych przez `.gitignore` (obszar `runtime`) |
| `danaco_git_test/techniques/performance/` | budżety paczek (`bundles.py`), regresja benchmarków (`benchmarks.py`), lintery wydajności (`lint.py`) |
| `danaco_git_test/cli.py` | polecenie `danaco-git-test` (`python3 -m danaco_git_test`, launcher `bin/danaco-git-test`) z poziomami haków |
| `plugin-interface.md` | opis interfejsu wtyczek: obszary, dostawca programów, korpus, narzędzie MCP |
| `tests/` | testy biblioteki (`python3 -B -m unittest discover -s tests -p 'test_*.py'`) |

Pełny opis interfejsu wtyczek: plik `plugin-interface.md` w tym katalogu.

## Obszar runtime-host
Obszar `runtime-host` sprawdza stan środowiska hosta z systemd i działa w zakresach `full` i `release` (tryby `check` i `fix`; obszar niczego nie zmienia na hoście). Poza hostem z systemd (brak katalogu `/run/systemd/system`) krok ma status `skipped`, a nie błąd. Reguły czytają wyłącznie istnienie ścieżek: wartości sekretów nie są czytane, a plik środowiska jest czytany tylko po kluczach, których wartość jest ścieżką bezwzględną (klucze o nazwach z `SECRET`, `PASSW`, `TOKEN`, `PRIVATE`, `CREDENTIAL`, `SALT`, `API_KEY` i `AUTH` są pomijane, o ile nie kończą się `_FILE`, `_PATH` lub `_DIR`).

| Reguła | Warunek zgłoszenia |
|---|---|
| `runtime-host.unit-exec-missing` | plik z `ExecStartPre`, `ExecStart`, `ExecStartPost`, `ExecReload`, `ExecStop` albo `ExecStopPost` (po rozwinięciu `EnvironmentFile`, `Environment` i dowiązań takich jak `current`) nie istnieje, jest katalogiem albo nie ma prawa wykonywania; przedrostek `-` dopuszcza brak pliku |
| `runtime-host.unit-workdir-missing` | `WorkingDirectory`, `RootDirectory`, `ReadWritePaths`, `ReadOnlyPaths`, `InaccessiblePaths`, `BindPaths`, `BindReadOnlyPaths`, `ConditionPathExists`, `ConditionPathIsDirectory` albo `AssertPathExists` wskazuje nieistniejącą ścieżkę; pomijane są ścieżki z przedrostkiem `-` oraz warunki z przedrostkiem `!` lub `\|` |
| `runtime-host.config-path-missing` | nieopcjonalny `EnvironmentFile` nie istnieje, wartość zachowanego klucza pliku środowiska albo ścieżka bezwzględna w pliku konfiguracji (argument polecenia lub opcja `config_files`: `Caddyfile`, `*.ini`, `*.conf`, `*.php` i inne) nie istnieje; ścieżki tworzone w czasie pracy (`.log`, `.pid`, `.sock`, `.lock`) wymagają istnienia katalogu nadrzędnego |
| `runtime-host.stale-layout-reference` | jednostka, zachowana wartość pliku środowiska albo plik konfiguracji zawiera ścieżkę starego układu projektu (domyślnie `environments/<etap>/<projekt>/data`) |

Opcje sekcji `areas.runtime-host` pliku `.github/git-test.json`: `host_root` (korzeń hosta, domyślnie `/`; ścieżka względna jest liczona od korzenia repozytorium, co pozwala sprawdzać drzewo udające host), `require_systemd` (domyślnie `true`), `unit_dirs` (domyślnie `/etc/systemd/system` i `/run/systemd/system`), `units` (wzorce nazw jednostek, domyślnie `*`), `config_files` (dodatkowe pliki konfiguracji, na przykład `config.php`) i `stale_layout` (lista wyrażeń regularnych ścieżek starego układu). Korpus obszaru to syntetyczne drzewa hosta w `danaco_git_test/corpus/runtime-host/`; testy nie czytają `/etc` prawdziwego hosta.

## Polecenie danaco-git-test

Poziom bez `--only` i `--areas` uruchamia etapy z kolumny „Etapy” (`cli.LEVEL_STAGES`, te same co w dawnym skrypcie wzorca), zawężone do obszarów
działających w zakresie poziomu; `--scope` bez poziomu uruchamia wszystkie obszary zakresu.

| Poziom (`--level`) | Zakres | Pliki zakresu | Etapy |
|---|---|---|---|
| `pre-commit` | `staged` | zmiany w indeksie | static, rules, hollow, config, standard, secrets |
| `pre-push` | `changed` | pliki zmienione od punktu rozgałęzienia z gałęzią bazową i pliki nowe | static, ecosystems, rules, deep, hollow, tests, config, standard, secrets |
| `full` | `full` | wszystkie pliki śledzone | etapy `pre-push` oraz race, quality, mutation, migrations, dependencies, names, headers, contracts, properties, property, web, design, performance |
| `release` | `release` | wszystkie pliki śledzone | etapy `full` oraz flaky, audit i staging |

Tryb wyniku (`--mode report` albo `block`, domyślnie pole `mode` pliku `.github/git-test.json`, a bez niego `block`) decyduje o kodzie wyjścia: `report` kończy się
kodem 0 mimo ustaleń, `block` kodem 1. Brak programu (krok `missing`) jest niepowodzeniem tylko w trybie `block` zakresów `full` i `release`. Opcja `--only`
przyjmuje identyfikatory obszarów, nazwy etapów dawnego skryptu wzorca (`static`, `deep`, `rules`, `tests`, `property`, `web`) i numery etapów 1–7, a
`--post-status` zgłasza status `danaco/git-test` dla HEAD (tylko `full` i `release`, czyste drzewo). Gałąź bazowa: `--base`, zmienna
`DANACO_CODE_MCP_GIT_TEST_BASE`, pole `base`, `origin/main`; limit czasu programu: zmienna `DANACO_CODE_MCP_GIT_TEST_STEP_TIMEOUT`, pole `step_timeout`, 900 s.
Kody wyjścia: 0 zaliczone albo tryb `report`, 1 niezaliczone, 2 błąd wywołania, konfiguracji albo zgłoszenia statusu.

W zakresie `staged` reguły dotyczące całej funkcji albo klasy (`structure.function-length`, `structure.complexity`, `comments.*`, `hollow.*`) zgłaszają tylko
funkcje, w których indeks dodaje albo zmienia wiersz (`git diff --cached -M -U0`). Plik nowy jest sprawdzany w całości, a plik przeniesiony bez zmian treści
nie ma zmienionych wierszy. Liczbę pominiętych ustaleń podaje opis kroku; zakresy `changed`, `full` i `release` zgłaszają wszystkie.

Launcher `bin/danaco-git-test` wyznacza katalog pakietu ze swojej ścieżki rzeczywistej, więc dowiązanie w katalogu z PATH wskazuje pakiet wydania,
do którego prowadzi. Skrypt `tools/git-test/git-test.py` repozytoriów Danaco używa pakietu z katalogu `services/git-test/src` repozytorium, a gdy go nie ma, polecenia
`danaco-git-test` z PATH; bez obu kończy się kodem 2.

Obszary uruchamiające testy i programy projektu (`tests`, `race`, `mutation`, `flaky`, `migrations`, `properties`, `quality`, `property-tests`, `changed-tests`,
`shell-tests`) działają z własnym katalogiem tymczasowym przebiegu (zmienne `TMPDIR`, `TEMP` i `TMP` programów potomnych; środowisko procesu, na przykład
serwera MCP, pozostaje bez zmian). Reguła `tests.leaves-no-files` zgłasza plik pozostawiony w tym katalogu, nowy plik nieśledzony w repozytorium i nowy wpis
w katalogu projektu. Katalogi pozostałości uruchomień (`node_modules`, `__pycache__`, `.pytest_cache`, `.hypothesis`, `.mypy_cache`, `.ruff_cache`, `mutants.out`,
`.nyc_output` oraz `fuzz/artifacts`, `fuzz/corpus` i `fuzz/coverage`), które w całości powstały w trakcie przebiegu, biblioteka usuwa po przebiegu każdego zakresu
i nie zgłasza ich jako wycieku testów projektu; wiersz opisu kroku reguły wymienia usunięte katalogi.

## Dopasowanie do repozytorium

| Ekosystem | Zachowanie |
|---|---|
| Node.js (obszar `tests`) | Program testowy wynika ze skryptu `test` pliku `package.json` składnika: `vitest` (raport JSON z miejscem z ujęcia stosu), `node --test` (raport TAP przez `NODE_OPTIONS=--test-reporter=tap`, miejsce z pola `location`) albo inny skrypt (`<menedżer> run test`; kod różny od 0 daje `test.failed.script` w wierszu skryptu). Bez skryptu program wynika z zależności `vitest` albo z importów plików testów (`vitest`, `node:test`). Menedżer pakietów wynika z pliku blokady (`pnpm-lock.yaml`, `yarn.lock`, `bun.lock`, `bun.lockb`, domyślnie npm). Pole `js_test_runner` obszaru (`vitest`, `node`, `script`) ustawia program jawnie. Brak zainstalowanych zależności daje `environment.missing-dependency` z poleceniem instalacji. |
| Rust (obszar `tests`) | Testy uruchamia `cargo nextest run` (każdy test w osobnym procesie, testy równolegle, wynik JSON `libtest-json-plus`), gdy lokalny program `cargo-nextest` jest dostępny; doctesty, których nextest nie wykonuje, uruchamia osobno `cargo test --doc` (projekt bez biblioteki nie ma doctestów). Bez nextest testy i doctesty uruchamia `cargo test`. Pole `test_runner` obszaru (`auto`, `nextest`, `cargo`) ustawia program jawnie. Niezaliczony doctest daje ustalenie w wierszu bloku przykładu w dokumentacji. |
| Testy powłoki (obszar `shell-tests`) | Skrypt `tests/run-all.sh` dostaje w zmiennej `DANACO_CODE_MCP_GIT_TEST_SHELL_STEPS_FILE` ścieżkę pliku JSON Lines. Każdy wiersz opisuje krok: `{"step": "<nazwa>", "status": "ok" \| "fail" \| "skip", "seconds": <liczba>, "path": "<plik repozytorium>", "line": <wiersz>, "detail": "<opis>"}`. Każdy krok o stanie `fail`, `failed` albo `error` daje osobne ustalenie `tests.shell-failed` w pliku i wierszu kroku (plik spoza repozytorium: `tests/run-all.sh`). Skrypt bez pliku kroków albo kod różny od 0 bez niezaliczonego kroku daje jedno ustalenie z pięcioma końcowymi wierszami wyjścia. |
| Python (obszar `static-deep`) | mypy działa osobno dla każdej grupy plików bez powtórzonej nazwy modułu, więc niezależne przykłady z plikami o tej samej nazwie (dwa pliki `agent.py`) nie dają błędu wywołania „Duplicate module named”. |
| Python (obszar `flaky`) | Odcisk plików śledzonych (commit HEAD i zmiany względem HEAD) jest liczony przed i po każdym powtórzeniu; zmiana odcisku daje `environment.tree-changed` zamiast `flaky.test`. |
| Strony WWW (obszar `runtime`) | Strony wykluczone przez `.gitignore` (na przykład dokumentacja `target/doc` programu `cargo doc`) nie są trasami, chyba że sam katalog serwowany jest wynikiem budowy wykluczonym przez `.gitignore` (`dist`, `build`). |
| Audyt zależności (obszar `audit`) | osv-scanner działa z `--format json`; ustalenie na każdy podatny pakiet podaje plik manifestu lub blokady z wierszem pakietu, wersję, identyfikatory podatności, ocenę CVSS i wersję z poprawką. Kod 128 (brak manifestów) nie daje ustaleń. |

## Poziomy ważności i zestawienie ustaleń

Każde ustalenie ma pole `severity` wyznaczane z reguły (`finding.severity_of`): `blocker` blokuje wydanie (niezaliczony test `test.*`, awaria fuzzingu
`properties.fuzz-crash`, `race.*`, `secrets.*`, `conflict.*`, `audit.vulnerable-dependency`, `engine.area-crashed`, `engine.tool-failed`, błędy budowy i migracji),
`error` (błąd kodu albo kontraktu, na przykład `mypy:error`, `contracts.*`, `flaky.test`), `warning` (reguła bez przypisanego poziomu), `style` (`headers.*`,
`comments.*`, `names.*`, `docs.*`, `seo.*`, kody programów bez litery E lub F) i `environment` (`environment.*`, kontrola niewykonana). Raport JSON podaje
`blocking_total`, `by_severity`, `by_area` i `by_rule`, a podsumowanie tekstowe liczbę ustaleń blokujących wydanie. Komunikat, wartość oczekiwana i polecenie
odtworzenia są skracane do 2000 znaków (początek, koniec i liczba pominiętych znaków).

Akcja `status` narzędzia GitTest podaje katalog dziennika przebiegu (`run_directory`) i zestawienie `summary` (liczby według poziomu, obszaru, reguły oraz pary
obszar i reguła). Akcja `results` przyjmuje pola `rule` (przedrostek reguły), `area` i `severity` (poziom albo kilka po przecinku), porządkuje ustalenia od
blokujących wydanie i dołącza `summary` wszystkich ustaleń. Wyjście programu, który nie wykonał pracy (`ProviderError`), daje ustalenie `engine.tool-failed` z
komunikatem programu, więc krok `fail` zawsze ma co najmniej jedno ustalenie.

## Tryb fix: poprawki weryfikowane

W trybie fix (opcja `--fix` polecenia, pole `mode` o wartości `fix` narzędzia GitTest) obszary działają po kolei (jedna jednostka naraz). Przed każdym obszarem program zapisuje stan plików
repozytorium (rozmiar i czas zmiany, treść plików różnych od indeksu i nieśledzonych), a po obszarze wyznacza każdy zmieniony, dodany i usunięty plik
(bez pozostałości uruchomień). Każda zmiana jest ogłaszana w chwili wykrycia, przed weryfikacją: zdarzenie `fix-applied` dziennika przebiegu (`events.jsonl`)
z polami `area`, `path`, `change` (`added`, `modified`, `deleted`), `stat` (liczba dodanych i usuniętych wierszy), `reason` (reguły i komunikaty ustaleń z
poprawką tego pliku) i `diff` (różnica unified, najwyżej 120 wierszy) oraz wiersze podglądu postępu z tekstem i pierwszymi 40 wierszami różnicy.

Weryfikacja poprawki obszaru:

| Krok | Kryterium zachowania | Skutek niespełnienia |
|---|---|---|
| składnia | plik `.py`, `.json` i `.toml` poprawny przed zmianą jest poprawny po zmianie | cofnięcie pliku |
| ponowna kontrola | obszar w trybie check zgłasza w zmienionym pliku dla każdej reguły najwyżej tyle ustaleń, ile było przed poprawką bez ustaleń poprawionych; przy zmianie nazwy pliku liczby są sumowane po wszystkich zmienionych plikach | cofnięcie pliku; gdy po cofnięciu części plików kontrola nadal zgłasza nowe ustalenia, cofnięcie wszystkich zmian obszaru |
| testy po poprawkach | po wszystkich obszarach obszar `tests` w trybie check nie ma niezaliczonego testu, który przechodzi na treści sprzed poprawek (porównanie z przebiegiem testów na treści sprzed poprawek) | cofnięcie wszystkich zachowanych poprawek przebiegu |

Cofnięcie przywraca treść sprzed poprawki tylko wtedy, gdy plik ma nadal treść po poprawce (zapis atomowy z zachowaniem praw pliku). Zdarzenia: `fix-verified`,
`fix-reverted`, `fix-revert-conflict`, `fix-unexplained`, `fix-tests`, `fix-tests-baseline`, `fix-tests-passed`. Ustalenia:

| Reguła | Poziom | Znaczenie |
|---|---|---|
| `fix.reverted` | warning | poprawka nie przeszła weryfikacji i została cofnięta; komunikat podaje powód i cofniętą różnicę, a ustalenia pliku nie są już oznaczone jako poprawione |
| `fix.revert-conflict` | error | poprawka nie przeszła weryfikacji, ale plik zmienił się po poprawce, więc program niczego nie zapisał |
| `fix.unexplained-change` | error | plik zmienił się w trakcie obszaru bez ustalenia z poprawką (na przykład edycja użytkownika); program tej zmiany nie cofa |

Każdy obszar ze zmianami dostaje krok `poprawki i ich weryfikacja` z wierszem na plik (rodzaj, skrót, wynik weryfikacji) i początkiem różnicy. Raport JSON ma
pole `fixes` (lista zmian z polami `area`, `path`, `change`, `stat`, `reason`, `status` o wartości `verified`, `reverted`, `conflict` albo `unexplained`,
`verification` i `diff`), a podsumowanie tekstowe liczby plików zachowanych, cofniętych, konfliktów i zmian bez poprawki. Klucz `fix.verify_tests` pliku
`.github/git-test.json` (domyślnie `true`) włącza krok testów po poprawkach.

## Kto korzysta
Agenci i hooki projektów Danaco (narzędzie MCP, polecenie), wydania na innych hostach (polecenie) i autorzy obszarów kontroli.

## Sprzątanie
Biblioteka tworzy katalog roboczy przebiegu w `DANACO_CODE_MCP_GIT_TEST_WORKDIR` i usuwa go po przebiegu; testy używają katalogów tymczasowych i nic po sobie nie zostawiają.

## Progi i ścieżki obszarów

Każdy próg i każdą ścieżkę obszaru (na przykład `max_complexity` obszaru `rules-length`, `test_timeout` obszaru `tests`, `site` obszaru `runtime`) ustawia sekcja `areas.<obszar>` pliku `.github/git-test.json`
albo zmienna `DANACO_CODE_MCP_GIT_TEST_AREA_<OBSZAR>_<KLUCZ>` (obszar wielkimi literami, myślniki jako podkreślenia, klucz wielkimi literami; na przykład
`DANACO_CODE_MCP_GIT_TEST_AREA_RULES_LENGTH_MAX_COMPLEXITY=12`). Wartość to JSON (liczba, lista, napis w cudzysłowie) albo zwykły napis; zmienna ma pierwszeństwo przed plikiem. Wartości domyślne
zapisano w kodzie obszaru, a wykaz zmiennych biblioteki wypisuje `danaco-git-test --list-areas`. Kod biblioteki nie zawiera ścieżek serwera; programy znajduje dostawca lokalny
(`DANACO_CODE_MCP_GIT_TEST_PROGRAMS_DIR`, PATH), a gdy ich nie ma, dostawca zdalny serwera MCP po HTTPS (`DANACO_CODE_MCP_GIT_TEST_REMOTE_URL`).

## Język zgodności komentarzy

Obszar `headers` sprawdza język komentarzy formalnych funkcji i klas (docstringi Pythona, komentarze `//` i `///` nad deklaracjami innych języków; reguła
`headers.comment-language`). Język zgodności repozytorium ustawia pole `comment_language` sekcji `areas.headers` pliku `.github/git-test.json` albo zmienna
`DANACO_CODE_MCP_GIT_TEST_HEADERS_COMMENT_LANGUAGE` (zmienna ma pierwszeństwo). Wartości: `auto` (domyślnie), `pl` (komentarz angielski jest ustaleniem) albo
`en` (komentarz polski jest ustaleniem). Wartość `auto` przyjmuje język przeważającej części komentarzy repozytorium (co najmniej 10 rozpoznanych komentarzy
i udział 60%); bez wyraźnej przewagi kontrola nie zgłasza ustaleń. Gdy język ustawiony jawnie jest sprzeczny z przeważającym językiem repozytorium, obszar
zgłasza jedno ustalenie `headers.comment-language` w `.github/git-test.json:1:1` z liczbami komentarzy obu języków zamiast ustalenia przy każdym komentarzu.
Inna wartość daje ustalenie `headers.config-invalid` w `.github/git-test.json:1:1` i wstrzymuje obszar. Przykład:

```json
{"areas": {"headers": {"comment_language": "en"}}}
```

## Dziennik przebiegu, postęp, zatrzymanie i wznowienie

Każdy przebieg polecenia i narzędzia GitTest (bez opcji `--no-run-log`) ma katalog `<RUNS_DIR>/<id>/`, gdzie `RUNS_DIR` to zmienna
`DANACO_CODE_MCP_GIT_TEST_RUNS_DIR`, a bez niej `$XDG_STATE_HOME/danaco-git-test/runs`. Identyfikator ma postać `RRRRMMDD-GGMMSSmmm-xxxx` (czas UTC z milisekundami), więc kolejność nazw jest kolejnością startu.

| Plik | Zawartość |
|---|---|
| `events.jsonl` | zdarzenia w kolejności: `plan`, `unit-start`, `test-result` (niezaliczony test), `unit-end`, `heartbeat`, `stall`, `stall-kill`, `commit`, `stop`, `resume`, `inputs-changed`, `run-end` |
| `state.json` | stan bieżący: jednostki wykonane z wszystkich, niezaliczone, niewykonane, testy (`tests`), ustalenia według reguły, bieżący krok, czas bez postępu, PID |
| `tests.jsonl` | wynik każdego testu w chwili jego zakończenia i liczba testów po zebraniu (rekordy `planned`, `result`, `summary`) |
| `findings.jsonl` | ustalenia w chwili zakończenia jednostki, z polem `unit` |
| `report.json` | raport końcowy; po zatrzymaniu raport częściowy z polem `partial: true` |

Jednostką pracy jest obszar. Nadzorca co 5 s porównuje czas od ostatniego zdarzenia z przyrostem czasu procesora programów potomnych
przebiegu: po `DANACO_CODE_MCP_GIT_TEST_STALL_SECONDS` (domyślnie 120) bez obu zapisuje `stall`, a po `DANACO_CODE_MCP_GIT_TEST_STALL_KILL_SECONDS`
(domyślnie 600) wysyła SIGTERM programom jednostki i dodaje ustalenie `engine.step-stalled`. Zachowywanych jest `DANACO_CODE_MCP_GIT_TEST_RUNS_KEEP`
(domyślnie 20) najnowszych dzienników; trwające przebiegi nie są usuwane.

Wynik każdego testu trafia do `tests.jsonl` na bieżąco; ścieżkę pliku programy dostają w zmiennej `DANACO_CODE_MCP_GIT_TEST_TEST_EVENTS_FILE`.
Nadzorca czyta przyrost pliku, a pole `tests` stanu podaje testy zaplanowane (`planned`), wykonane (`done`), zaliczone, niezaliczone, pominięte
i 20 ostatnich niezaliczonych (`failed_names`). Nowy wynik testu odnawia aktywność jednostki dla nadzorcy zawieszenia.

| Ekosystem | Źródło wyniku | Liczba testów przed wykonaniem |
|---|---|---|
| Python | plugin pytest `plugins/danaco_git_test_pytest.py` (`-p danaco_git_test_pytest`, katalog pluginu na początku `PYTHONPATH`); z pytest-xdist wyniki zapisuje proces nadrzędny | po zebraniu testów |
| TypeScript i JavaScript | reporter `plugins/vitest_events.mjs` (vitest 3 lub nowszy; starszy vitest nie podaje wyników na bieżąco) | po zebraniu modułu testu |
| Go | wiersze `go test -json` czytane w chwili wypisania (testy najwyższego poziomu, bez podtestów) | brak |
| Rust | wiersze `running N tests` i `test result:` programu `cargo test --quiet` (wynik na program testowy, nie na test) | po starcie programu testowego |

| Polecenie | Działanie |
|---|---|
| `danaco-git-test … --progress` | wiersz postępu na stderr po każdej zmianie stanu |
| `danaco-git-test runs` | przebiegi od najnowszego |
| `danaco-git-test status [ID]` | stan przebiegu (domyślnie najnowszego) z bieżącym krokiem i ostatnimi ustaleniami |
| `danaco-git-test watch [ID] [--interval 2]` | wiersz postępu do końca przebiegu |
| `danaco-git-test results ID [--partial]` | ustalenia z raportu albo zapisane do tej pory |
| `danaco-git-test stop ID` | zatrzymanie po bieżącej jednostce; przebieg kończy się kodem 3 i raportem częściowym |
| `danaco-git-test resume ID` | wznowienie: tylko jednostki niewykonane, gdy commit i zmiany są te same, inaczej wszystkie (zdarzenie `inputs-changed`) |

Opcja `--snapshot` testuje migawkę commita HEAD w drzewie roboczym `tree` dziennika (`git worktree add --detach`), więc edycja plików
w trakcie przebiegu nie zmienia wyniku. Opcja `--follow-commits` (zawiera `--snapshot`) po każdej jednostce sprawdza HEAD: nowy commit przestawia
migawkę, zdarzenie `commit` podaje zmienione pliki, a wykonane obszary, których wejście obejmuje te pliki (obszar bez ekosystemów: każdy plik;
obszar z ekosystemami: pliki ich rozszerzeń i manifesty), wracają do kolejki bez zaczynania przebiegu od nowa. Raport i pole `commit` stanu
dotyczą najnowszego commita. Migawka znika po przebiegu; obie opcje wymagają dziennika.

Każde polecenie sterowania przyjmuje `--json`. Narzędzie GitTest ma te same akcje (`action`: `run`, `status`, `results`, `stop`, `resume`, `list`),
pole `run_id`, przebieg w tle (`background`), stronicowanie ustaleń (`offset`, `limit`) i pole `variant` (`vm` domyślnie albo `github`; oba zawsze w tle).

## Szybkość: pamięć podręczna, równoległość i budżety czasu

**Trwała pamięć podręczna kompilacji** jest wspólna dla drzew roboczych repozytorium, migawek przebiegów i kolejnych przebiegów (moduł `cache.py`).

| Położenie (pierwsze pasujące) | Warunek |
|---|---|
| `$DANACO_CODE_MCP_GIT_TEST_CACHE_DIR/<repozytorium>-<skrót>` | zmienna ustawiona |
| `<projekt>/build/git-test` | katalog główny repozytorium leży w projekcie z zapisywalnym katalogiem `build/` |
| `$XDG_CACHE_HOME/danaco-git-test/<repozytorium>-<skrót>` | pozostałe repozytoria (bez `XDG_CACHE_HOME`: `~/.cache`) |

Skrót to 12 znaków SHA-256 ścieżki wspólnego katalogu git, więc drzewa robocze jednego repozytorium mają jeden katalog. Podkatalogi narzędzi:
`cargo-target` (`CARGO_TARGET_DIR`), `gocache` (`GOCACHE`), `gomod` (`GOMODCACHE`) i `mypy` (`MYPY_CACHE_DIR`, mypy działa przyrostowo).

Projekt Cargo, który ustawia katalog budowy (`build.target-dir` w `.cargo/config.toml` katalogu projektu albo katalogu nadrzędnego, potem
`$CARGO_HOME/config.toml`), buduje w tym katalogu, a nie w `cargo-target` pamięci; ścieżka względna odnosi się do katalogu nadrzędnego względem
katalogu z plikiem konfiguracji. Katalog projektu należy do projektu i nie podlega przycinaniu pamięci.

Limit rozmiaru pamięci w GB (pierwsze ustawione): zmienna `DANACO_CODE_MCP_GIT_TEST_CACHE_MAX_GB`, pole `cache_max_gb` pliku `.github/git-test.json`,
wartość 40. Po przebiegu, który użył pamięci, najdawniej używane jednostki są usuwane, dopóki łączny rozmiar przekracza limit. Jednostką jest
podkatalog narzędzia, a w katalogach budowy Cargo (`cargo-target`, `cargo-tsan`) sesja kompilacji przyrostowej (`<profil>/incremental/<crate>`)
albo jednostka kompilacji (wpisy `.fingerprint`, `deps` i `build` o wspólnym skrócie metadanych), więc usunięcie wymusza przebudowę tylko
tej jednostki. Chwilę użycia wyznacza najpóźniejszy z czasów odczytu i zmiany plików jednostki (czas katalogów zmienia samo wyliczanie zawartości); jednostki użyte w bieżącym przebiegu zostają. Katalog pamięci
jest pomijany przez regułę `tests.leaves-no-files`.

**Równoległość.** Najwyżej `DANACO_CODE_MCP_GIT_TEST_JOBS` obszarów (domyślnie liczba rdzeni) działa naraz (moduł `scheduler.py`); tryb `fix`
wykonuje jeden obszar naraz. Każdy obszar ma własny podkatalog katalogu roboczego przebiegu, wyniki raportu mają kolejność planu niezależnie
od kolejności zakończenia, a pole `current` stanu przebiegu wymienia wszystkie trwające jednostki (`units`). Zatrzymanie wstrzymuje uruchamianie
nowych jednostek, a trwające jednostki kończą się normalnie. Wewnątrz obszarów równoległość zapewniają programy: `pytest -n auto`, `go test`
(pakiety równolegle), `cargo test` (wątki testów) i wątki vitest.

**Wybór testów według zmian.** Poziom pre-push (zakres `changed`) uruchamia obszar `changed-tests`: program `danaco-quality-check --base`
wykonuje tylko testy dotknięte zmianą (Python, JavaScript i TypeScript, Go, Rust) z pamięcią wyników zależną od skrótów plików. W zakresie `full`
mutacje obejmują tylko pliki zmienione względem gałęzi bazowej.

**Budżety czasu** (moduł `budget.py`, ciepła pamięć podręczna):

| Poziom | Budżet | Zmienna |
|---|---|---|
| `pre-commit` | 30 s | `DANACO_CODE_MCP_GIT_TEST_BUDGET_PRE_COMMIT_SECONDS` |
| `pre-push` | 180 s | `DANACO_CODE_MCP_GIT_TEST_BUDGET_PRE_PUSH_SECONDS` |
| `full` | 900 s | `DANACO_CODE_MCP_GIT_TEST_BUDGET_FULL_SECONDS` |
| `release` | 2700 s | `DANACO_CODE_MCP_GIT_TEST_BUDGET_RELEASE_SECONDS` |

Przebieg bez poziomu korzysta z budżetu poziomu swojego zakresu, a wartość 0 wyłącza budżet. Przekroczenie dopisuje krok `engine` o statusie `ok`
z ustaleniem `engine.budget-exceeded` (czas przebiegu i pięć najwolniejszych kroków) oraz ostrzeżenie na stderr; ustalenie nie zmienia wyniku
ani kodu wyjścia.

## Wariant vm: maszyny wirtualne brokera

Polecenie `danaco-git-test warm [--path P] [--commit C]` buduje ciepłą pamięć projektu (zależności i kompilacja ze skryptu przepisu pakietu testowego)
w strefie każdej platformy z pola `platforms`; kod wyjścia 1 oznacza, że co najmniej jedna strefa zawiodła, a pozostałe zostały zbudowane. Budowa wymaga
pustej strefy brokera (bez sesji). Kolejne przebiegi `--variant vm` startują z warstwy projektu zapisanej przez broker.

Opcja `--variant vm` (narzędzie GitTest: `variant=vm`) wykonuje przebieg w sesjach testowych brokera maszyn (moduł `machines.py`), osobno dla
każdej platformy z pola `platforms` pliku `.github/git-test.json` (domyślnie `["linux"]`). Maszyny działają naraz, a każda jest jednostką
dziennika przebiegu (postęp, `status`, `stop`, `resume`).

| Platforma (`platforms`) | Strefa brokera |
|---|---|
| `linux` | `linux` |
| `windows-x64` | `windows` |
| `windows-arm64` | `windows-arm` |
| `android` | `android` |

Przebieg jednej maszyny przez gniazdo `DANACO_CODE_MCP_GIT_TEST_BROKER_SOCKET` (domyślnie `/run/danaco-vm-broker/api.sock`):

1. `start` z polem `test` (`{"project": <nazwa projektu>}`): sesja z dyskiem pakietu testowego strefy i ciepłą pamięcią projektu;
   nazwą projektu jest katalog nad `repository`, a poza tym układem nazwa katalogu repozytorium;
2. `przeslij`: archiwum tar.gz drzewa commita `HEAD` (bez zmian niezatwierdzonych) z kodem pakietu `danaco_git_test` w katalogu
   `.danaco-git-test/engine`;
3. `polecenie`: w katalogu `~/praca` konta `danaco` maszyny repozytorium git z przesłanego drzewa, środowisko `/opt/danaco-test/env.sh` pakietu
   testowego i `python3 -m danaco_git_test.cli --scope <zakres> --mode report --no-run-log --json`; raport JSON wraca za znacznikiem
   `@@danaco-git-test-report@@`;
4. `koniec` zawsze, także po błędzie polecenia; broker usuwa warstwy sesji, więc kolejny przebieg startuje z tego samego pakietu.

Kroki raportu mają nazwę poprzedzoną platformą (`linux: znaczniki konfliktu`), a ustalenia pole `machine`. Brak gniazda, odmowa strefy
(na przykład brak pakietu testowego) albo wyjście bez raportu dają krok `missing` z ustaleniem `environment.machine-unavailable`; wariant vm
liczy `missing` jako niepowodzenie w trybie `block` niezależnie od zakresu, więc obszar jest zaliczony tylko wtedy, gdy przeszedł na każdej
maszynie planu. Wariant vm działa w zakresach `full` i `release` (maszyna dostaje drzewo bez historii i gałęzi bazowej) i nie przyjmuje
opcji `--fix`, `--snapshot` ani `--follow-commits` (kod wyjścia 2). Narzędzie GitTest zwraca błąd `unavailable`, gdy gniazdo brokera nie istnieje.
Katalog `.danaco-git-test/` trafia do `.git/info/exclude` repozytorium w maszynie, więc kod pakietu nie jest częścią sprawdzanej migawki.

## Wariant github: maszyny GitHub

Opcja `--variant github` (narzędzie GitTest: `variant=github`, zawsze w tle) wykonuje przebieg w uruchomieniach workflow
`.github/workflows/git-test.yml` (moduł `github_runner.py`, program `gh` z uwierzytelnieniem konta). Każda platforma z pola `platforms` jest
jednostką dziennika i osobnym uruchomieniem; uruchomienia działają naraz.

| Platforma (`platforms`) | Maszyna GitHub (`runs-on`) |
|---|---|
| `linux` | `ubuntu-latest` |
| `linux-arm64` | `ubuntu-24.04-arm` (tylko wariant github) |
| `windows-x64` | `windows-latest` |
| `windows-arm64` | `windows-11-arm` |
| `android` | `ubuntu-latest` z Android SDK maszyny (`ANDROID_HOME`) |

**Instalacja workflow.** Wzorzec repozytorium Danaco nie zawiera workflow (testy działają na serwerze Danaco), więc plik zapisuje wyłącznie
polecenie `danaco-git-test github install [--path P] [--force]` (moduł `github_workflow.py`; inna treść istniejącego pliku bez `--force` daje
kod 2). Dalsze kroki: commit i wypchnięcie pliku, włączenie GitHub Actions w repozytorium oraz sekret repozytorium albo organizacji
`DANACO_GIT_TEST_TOKEN` z dostępem do odczytu `DanacoOfficial/danaco-code-mcp`.

**Workflow** ma wyłącznie wyzwalacz `workflow_dispatch` (żadnego uruchomienia przy push ani pull request), uprawnienia `contents: read`
i `checks: write` oraz wejścia przekazywane do kroku przez zmienne środowiska:

| Wejście | Znaczenie |
|---|---|
| `commit` | testowany commit (HEAD hosta) |
| `scope` | `full` albo `release` |
| `machine` | platforma z tabeli powyżej |
| `run_id` | identyfikator przebiegu hosta; nazwa uruchomienia to `git-test <run_id> <machine>` |
| `areas` | obszary po przecinku (puste: wszystkie obszary zakresu) |
| `code_ref` | tag `DanacoOfficial/danaco-code-mcp` z pakietem: zmienna `DANACO_CODE_MCP_GIT_TEST_GITHUB_CODE_REF`, domyślnie najnowsze wydanie |

Pamięć podręczna kompilacji leży w `.danaco-git-test/cache` (`actions/cache` z kluczem z plików blokad). Krok `python -m danaco_git_test.github_job`
(moduł `github_job.py`) zakłada przebieg sprawdzenia `danaco/git-test (<maszyna>)` i co 10 s aktualizuje go wierszem postępu (tytuł
i streszczenie) oraz JSON-em stanu (pole `text`: jednostki, testy, ustalenia); na końcu ustawia wynik `success` albo `failure` z adnotacjami
ustaleń (po 50 w żądaniu), a raport JSON zapisuje jako artefakt `git-test-<maszyna>` (7 dni).

**Przebieg na hoście.** Warunki: plik workflow w commicie HEAD, włączone GitHub Actions, commit wypchnięty i znany tag pakietu; niespełniony
warunek daje krok `missing` każdej maszyny planu z ustaleniem `environment.machine-unavailable`, bez uruchomień workflow. Przed startem
wypisywane jest saldo minut Actions organizacji, gdy API je podaje. Co 10 s stan uruchomienia (`gh run view`) i stan z przebiegu sprawdzenia
trafiają do dziennika jako zdarzenie `machine-progress`. Zatrzymanie (`stop`) anuluje uruchomienia w toku (`gh run cancel`), a ich maszyny
zostają niewykonane (zdarzenie `unit-interrupted`), więc `resume` uruchamia je ponownie; maszyny zakończone są przenoszone. Raport maszyny
pochodzi z artefaktu; brak artefaktu albo raport bez kroków daje krok `missing`. Zasady wyniku i opcji są takie jak w wariancie vm.

## Obszary staging, design i performance oraz fuzzing i współbieżność Rust

Wszystkie progi i ścieżki ustawia sekcja `areas.<obszar>` pliku `.github/git-test.json` (zasady w sekcji „Progi i ścieżki obszarów”). Repozytorium bez plików danego
obszaru nie daje ustaleń; brak programu daje krok `missing` (`environment.*`), a nie zaliczenie.

**`staging`** (zakres `release`, etap 7). Warunek: plik `deploy/release.conf` z sekcjami `[element:<nazwa>]`. Stan stagingu wypisuje `python3 deploy/releases.py status`
(wiersze `<element>: staging=<wydanie> production=<wydanie>`; `-` oznacza brak). Reguły: `staging.not-staged` (element bez wydania w stagingu), `staging.commit-mismatch`
(commit z końcówki nazwy wydania `<data>-<godzina>-<commit>` nie jest początkiem skrótu HEAD) i `staging.smoke-failed` (testy dymne `tests/smoke/run.sh` albo pytest
katalogu `tests/smoke` kończą się kodem niezerowym). Pola: `status_command`, `smoke_command`. Niedziałające polecenie stanu to `environment.staging-unavailable`.
Repozytorium bez pliku `deploy/release.conf`, bez sekcji `[element:<nazwa>]` albo bez skryptu `deploy/releases.py` (przy braku pola `status_command`) daje krok
`skipped` z powodem zamiast ustalenia.

**`design`** (zakresy `full` i `release`, etap 4). Tokeny leżą w `design/tokens/*.json`: obiekt zagnieżdżony, liść to `{"value": "#111111"}`, nazwa tokenu to ścieżka z kropkami
(`color.text`), a zmienna CSS to `--` i ścieżka z myślnikami (`--color-text`); lista `pairs` zawiera pary `[kolor, tło]` do kontroli kontrastu.

| Reguła | Warunek zgłoszenia |
|---|---|
| `design.literal-color` | kolor wpisany wprost (szesnastkowy, `rgb(`, `hsl(`) w źródle poza definicją zmiennej `--nazwa: wartość`; poza CSS tylko przy właściwości koloru |
| `design.token-undefined` | `var(--x)` bez wartości zastępczej, a `--x` nie jest ani tokenem, ani własną właściwością zdefiniowaną w źródłach |
| `design.token-unused` | zmienna tokenu nie występuje w żadnym źródle |
| `design.tokens-invalid` | plik tokenów nie jest JSON, nie jest obiektem, liść nie ma niepustej wartości tekstowej albo dwa tokeny dają tę samą zmienną |
| `design.contrast` | kontrast pary z `pairs` jest niższy niż 4,5 (WCAG AA), para ma zły kształt albo wskazuje nieznany token; kolory inne niż `#rgb` i `#rrggbb` są pomijane |
| `design.component-without-tokens` | `<katalog>/<nazwa>/<nazwa>.css` w katalogu `components` albo `komponenty` nie używa `var(--` |
| `design.component-without-test` | brak pliku testu (`*.test.*`, `*.spec.*`, `*_test.*`, `test_*`) o nazwie zawierającej nazwę komponentu |
| `design.brand-incomplete` | `design/brand` nie ma `README.md` albo pliku `logo*.svg` |
| `design.interface-standard` | program `danaco-interface-guard file <plik>` kończy się kodem 1 dla pliku `.css` lub `.js` komponentu (kod inny niż 0 i 1 to `environment.interface-guard-failed`) |

Pole `interface_guard_command` zmienia polecenie programu kontroli interfejsu.

**`performance`** (zakresy `full` i `release`, etap 4).

| Reguła | Warunek zgłoszenia i pola |
|---|---|
| `performance.bundle-budget` | plik zbudowany dobrany wzorcem glob ma po gzip (poziom 9) więcej KB niż budżet; pole `bundle_budgets` (lista `{glob, max_kb}`), domyślnie 300 KB dla `dist/**/*.js` i `build/**/*.js` oraz 100 KB dla `*.css` |
| `performance.benchmark-regression` | wynik benchmarku wolniejszy od wartości bazowej o więcej niż `regression_percent` (domyślnie 10); wartości bazowe w pliku `baseline` (domyślnie `benchmarks/baseline.json`, obiekt `{"go:BenchmarkParse": 1200}` w ns; ekosystemy `python`, `go`, `rust`) |
| `performance.benchmark-missing` | wpis wartości bazowych bez wyniku benchmarku |
| `performance.linter` | reguła `PERF` programu `ruff` (pole `ruff_command`) dla Pythona albo prealloc dla Go (pole `prealloc_command`; program nie należy do katalogu, więc kontrola Go działa tylko przy jego dostępności lokalnej lub dostawcy zdalnym) |

Benchmarki uruchamiają się tylko dla ekosystemów z wpisami w pliku wartości bazowych: pytest-benchmark, `go test -bench` i criterion (`cargo bench`). Lint wydajności Rust to grupa
`clippy::perf` analizy statycznej głębokiej.

**Fuzzing właściwości** (obszar `properties`, reguła `properties.fuzz-crash`). Go: funkcje `Fuzz*` z plików `_test.go` oraz cele generowane dla eksportowanych funkcji o parametrach
prostych (`string`, `[]byte`, `bool`, liczby), uruchamiane przez `go test -overlay` bez zapisu w drzewie; wejście powodujące awarię zapisuje `go test` w `testdata/fuzz/<cel>/`.
Rust: cele `cargo fuzz run` z `fuzz/fuzz_targets` na łańcuchu `fuzz_toolchain` (domyślnie `nightly`); korpus roboczy i pliki awarii leżą w katalogu roboczym
przebiegu (`-artifact_prefix`), korpus projektu `fuzz/corpus/<cel>` jest tylko czytany, a awarię rozpoznaje kod 77, plik `crash-*` albo komunikat libFuzzera mimo
kodu 1 programu cargo-fuzz; ustalenie podaje cel, wejście z pliku awarii (tekst albo bajty szesnastkowo) i polecenie odtworzenia. TypeScript: dla pakietu z zależnością `fast-check` generowany tymczasowo plik
`zz-git-test-fuzz.test.ts` z właściwością na eksportowaną funkcję czystą (bez `throw` i wejścia-wyjścia w ciele). Pola: `fuzz_seconds` (domyślnie 5, Go i Rust), `fuzz_targets`
(domyślnie 20, Go), `fuzz_runs` (domyślnie 100, TypeScript), `fuzz_timeout`. Testy właściwości proptest są zwykłymi testami obszaru `tests`.

**Współbieżność Rust** (obszar `race`). ThreadSanitizer: `cargo +nightly test -Zbuild-std --target <host>` z `RUSTFLAGS=-Zsanitizer=thread` (wymaga komponentu `rust-src`),
reguła `race.data-race` z miejscem pierwszego ujęcia stosu w repozytorium. Miri: `cargo +nightly miri test` tylko dla projektów z `unsafe`, reguła `race.undefined-behavior`;
brak komponentu miri to `environment.miri-missing`. Pola: `thread_sanitizer` i `miri` (domyślnie włączone), `race_toolchain`, `race_timeout`.

<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- Support: support@danaco-group.pl -->
