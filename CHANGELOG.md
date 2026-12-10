<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
<!-- -->
<!-- Module:           CHANGELOG.md -->
<!-- Responsibility:   Records notable changes of Danaco Code MCP. -->
<!-- Dependencies:     none -->
<!-- Author:           Danaco Official -->
<!-- Version:          0.1.0, 2026-12-05 -->
<!-- License:          see the LICENSE file or https://www.danaco-group.pl -->

# Historia zmian

Format według [Keep a Changelog 1.1.0](https://keepachangelog.com/en/1.1.0/), wersjonowanie według
[Semantic Versioning 2.0.0](https://semver.org/spec/v2.0.0.html). Wpisy w sekcjach `Added`, `Changed`,
`Deprecated`, `Removed`, `Fixed`, `Security`; wydanie otrzymuje sekcję `## [wersja] - RRRR-MM-DD`.

## [Unreleased]

### Changed

- Program `danaco-git-test` i narzędzie GitTest mają dwa warianty: `vm` (domyślny) i `github`; wariant `fast` został usunięty.

### Added

- Polecenie `danaco-git-test warm` (moduł `machine_warm.py`): budowa ciepłej pamięci projektu w strefach platform wariantu `vm` przez broker maszyn.
- Blokada budów na hoście programu `danaco-git-test` (moduł `host_guard.py`): programy zostawiające artefakty (`cargo`, `go`, `npm`, `pytest`,
  kompilatory i podobne) nie uruchamiają się poza maszyną wirtualną i maszyną GitHub; błąd zaleca `--variant vm` albo `--variant github`.
  Miejsce wykonania wskazuje zmienna `DANACO_CODE_MCP_GIT_TEST_EXECUTION_PLACE` (`machine` albo `github`), którą ustawiają przebiegi zdalne.
- Klient Code CLI ze zmienną `CLAUDE_CODE_MCP_AUTO_BACKGROUND_MS` większą od zera sam przenosi wywołanie w tło i dostarcza modelowi
  pełny wynik powiadomieniem; serwer nie odpowiada mu wtedy komunikatem „BG job-N” (funkcja `mcp_core.host_background_s`, wyjątek:
  jawne `DANACO_CODE_MCP_CORE_DETACH_AFTER_S`). Narzędzie `Nurt` uruchamia przy takim kliencie proces nurt serve z `NURT_RUN_WAIT`
  równym `DANACO_CODE_MCP_SHELL_NURT_HOST_WAIT_S` (domyślnie 600 s), więc wynik niesie wyjście programu i jeden numer zadania klienta.
- Zmienna `DANACO_CODE_MCP_SHELL_BASH`: narzędzie `Bash` jest domyślnie ukryte, a powłoką agentów jest `Nurt`; wartość 1 wystawia
  `Bash` ponownie. `PowerShell` zostaje bez zmian.
- Generator plików pochodnych `tools/generate-files.py`: plik `.env.example` z rejestru `config.VARIABLES` i sekcja „Programy” pliku
  `README.md` z rejestru programów serwera (narzędzia stałe i narzędzia zależne od hosta). Opcja `--check` sprawdza zgodność bez zapisu;
  kontrolę wykonują `tools/gate.sh` i hak `pre-commit`.
- Funkcje `mcp_environment.platform_directory` i `mcp_environment.programs_root` oraz zmienna `DANACO_CODE_MCP_PROGRAMS_ROOT` (katalog
  instalacji programów, domyślnie `/<host>/danaco-programs`); ścieżki platformy wynikają z nazwy hosta, a repozytorium ma
  `host_independent: true` w `.github/project-standard.json`.
- Plik `services/server/README.md` z opisem punktu wejścia serwera i kontroli nazw narzędzi.
- Wyjątki standardu `host.paths` dla testów i korpusu, które zawierają ścieżki serwera jako dane (`.github/standard-exceptions.tsv`).
- Dziennik przebiegu programu `danaco-git-test` (`DANACO_CODE_MCP_GIT_TEST_RUNS_DIR`, domyślnie `$XDG_STATE_HOME/danaco-git-test/runs`): zdarzenia,
  stan na bieżąco (jednostki wykonane z wszystkich, niezaliczone, ustalenia według reguły, bieżący krok), ustalenia w chwili wykrycia i raport.
  Polecenia `runs`, `status`, `watch`, `results`, `stop` i `resume`, opcje `--progress`, `--no-run-log` i `--run-id`; kod wyjścia 3 dla przebiegu
  zatrzymanego. Nadzorca zawieszenia (`STALL_SECONDS` 120, `STALL_KILL_SECONDS` 600) i reguła `engine.step-stalled`. Wznowienie wykonuje tylko
  jednostki niewykonane, gdy commit i zmiany się nie zmieniły.
- Opcje `--snapshot` (przebieg na migawce commita w drzewie roboczym dziennika) i `--follow-commits` (nowy commit w trakcie przebiegu przestawia
  migawkę, a wykonane obszary ze zmienionymi plikami wracają do kolejki bez zaczynania od nowa) programu `danaco-git-test`.
- Wynik każdego testu na bieżąco w pliku `tests.jsonl` przebiegu: plugin pytest (także z pytest-xdist), reporter vitest 3+, wiersze
  `go test -json` i podsumowania `cargo test`; pole `tests` stanu (zaplanowane, wykonane, zaliczone, niezaliczone, pominięte), zdarzenie
  `test-result` dla testu niezaliczonego i licznik testów w wierszu postępu.
- Narzędzie GitTest: pola `action` (`run`, `status`, `results`, `stop`, `resume`, `list`), `variant` (`fast`; `vm` i `github` w tle),
  `run_id`, `background`, `follow_commits`, `offset` i `limit`; wiersz postępu trafia do panelu podglądu.
- Trwała pamięć podręczna kompilacji programu `danaco-git-test` wspólna dla drzew roboczych repozytorium (`<projekt>/build/git-test`, zmienne
  `CACHE_DIR` i `CACHE_MAX_GB`, domyślnie 40 GB z usuwaniem najdawniej używanych podkatalogów): `CARGO_TARGET_DIR`, `GOCACHE`, `GOMODCACHE`
  i przyrostowy mypy. Równoległe obszary (`JOBS`, domyślnie liczba rdzeni; tryb fix po kolei) z własnym katalogiem roboczym każdego obszaru.
  Budżety czasu poziomów (pre-commit 30 s, pre-push 180 s, full 900 s, release 2700 s; zmienne `BUDGET_<POZIOM>_SECONDS`) z informacyjnym
  ustaleniem `engine.budget-exceeded` i pięcioma najwolniejszymi krokami (bez kroku `tests.leaves-no-files`, który mierzy cały blok testów).
  Pomiar 2026-12-08, danaco-code-mcp, poziom pre-push: `JOBS=1` 280,8 s, `JOBS=32` 290,8 s, raport identyczny (209 ustaleń); 278–290 s
  zajmuje jeden krok `shell-tests` (`tests/run-all.sh`, pełny zestaw testów repozytorium), więc równoległość obszarów nie skraca tego poziomu.
- Wariant `vm` programu `danaco-git-test` (`--variant vm`, narzędzie GitTest `variant=vm`, moduł `machines.py`): przebieg w sesjach testowych
  brokera maszyn (gniazdo `DANACO_CODE_MCP_GIT_TEST_BROKER_SOCKET`) dla platform z pola `platforms` pliku `.github/git-test.json` (`linux`,
  `windows-x64`, `windows-arm64`, `android`), maszyny naraz jako jednostki dziennika, archiwum drzewa commita z kodem pakietu, `koniec` sesji
  zawsze, pole `machine` ustaleń i krok `missing` z ustaleniem `environment.machine-unavailable` liczony jako niepowodzenie w każdym zakresie.
- Wariant `github` programu `danaco-git-test` (`--variant github`, narzędzie GitTest `variant=github`, moduły `github_runner.py`, `github_job.py`,
  `github_workflow.py`): jedno uruchomienie workflow `git-test.yml` (tylko `workflow_dispatch`) na platformę (`ubuntu-latest`, `ubuntu-24.04-arm`,
  `windows-latest`, `windows-11-arm`, Android na `ubuntu-latest`), postęp z przebiegu sprawdzenia `danaco/git-test (<maszyna>)` co 10 s,
  adnotacje ustaleń, raport z artefaktu, saldo minut Actions, zatrzymanie anulujące uruchomienia i wznowienie powtarzające maszyny niewykonane
  (zdarzenie `unit-interrupted`). Workflow zapisuje polecenie `danaco-git-test github install`, bo wzorzec repozytorium nie zawiera workflow.
- Pula maszyn `windows-arm` (Windows 11 ARM64 w emulacji aarch64) w programie `vm`: narzędzia `VmWindowsArm<Operacja>` (Info, Status, Start,
  Stop, Exec, Upload, Get, Screenshot, Input), pozycja grupy `DanacoVmWindowsArm`, skill `maszyna-windows-arm` i pula w `KNOWN_POOLS` usługi
  zdalnej. Grupa puli dobiera narzędzia po przedrostku i jednym słowie operacji, więc `DanacoVmWindows` nie obejmuje narzędzi `VmWindowsArm*`.
- Reguły Pythona w `danaco-git-test` (moduły `python_concurrency`, `python_performance`, zestaw `python_suite`): współbieżność (`python.blocking-in-async`,
  `python.missing-await`, `python.shared-state-unlocked`) i wydajność (`python.query-in-loop`, `python.regex-in-loop`, `python.string-concat-in-loop`,
  `python.unbounded-growth`), każda z korpusem pięciu błędnych i trzech poprawnych przykładów w `python-flow.json`.
- Reguły współbieżności i wydajności dla TypeScript i JavaScript (`ts.atomic-update-race`, `ts.query-in-loop`, `ts.regex-in-loop`, `ts.unbounded-growth`),
  Go (`go.waitgroup-add-in-goroutine`, `go.lock-without-unlock`, `go.query-in-loop`, `go.regexp-in-loop`, `go.string-concat-in-loop`) i Rust (`rust.static-mut`,
  `rust.guard-across-await`, `rust.query-in-loop`, `rust.regex-in-loop`, `rust.format-concat-in-loop`) z korpusem w `typescript-flow.json`, `go-flow.json`
  i `rust-flow.json`; wspólne wyszukiwanie pętli w module `loop_blocks`, łańcuch analizatorów `chain` w `suites.py`.
- Obszar `staging` programu `danaco-git-test` (poziom `release`, etap 7): stan elementów z sekcji `[element:<nazwa>]` pliku `deploy/release.conf`
  (`python3 deploy/releases.py status`), zgodność commita wydania z `HEAD` i testy dymne (`tests/smoke/run.sh` albo pytest); reguły w korpusie
  `test_staging_area.py`.
- Obszar `design` programu `danaco-git-test` (zakresy `full` i `release`, etap 4 hooka; moduły `areas/design.py` i `design_tokens.py`): tokeny z `design/tokens/*.json`
  (`design.literal-color`, `design.token-undefined`, `design.token-unused`, `design.tokens-invalid`, kontrast WCAG AA 4,5 dla par `pairs` w `design.contrast`), komponenty
  (`design.component-without-tokens`, `design.component-without-test`), księga znaku `design/brand` (`design.brand-incomplete`) i standard interfejsu przez program
  `danaco-interface-guard` (`design.interface-standard`; polecenie zmienia `areas.design.interface_guard_command`); korpus pięciu błędnych i trzech poprawnych przykładów na regułę.
- Fuzzing właściwości w obszarze `properties` programu `danaco-git-test` (reguła `properties.fuzz-crash`, zamiast ustaleń środowiskowych o braku harnessu): Go (`go_fuzz`: własne cele
  `Fuzz*` i cele generowane dla eksportowanych funkcji o parametrach prostych przez `go test -overlay`, bez zapisu w drzewie; wejście powodujące awarię zapisuje `go test`
  w `testdata/fuzz`), Rust (`rust_fuzz`: cele `cargo fuzz` z `fuzz/fuzz_targets`, limit czasu `fuzz_seconds`) i TypeScript (`typescript_fuzz`: generowany test fast-check eksportowanych
  funkcji czystych, plik tymczasowy usuwany po przebiegu, kontrprzykład z ziarnem i ścieżką odtwarzającą); sprawdzone na prawdziwym Go.
- Współbieżność Rust w obszarze `race` (`detect_rust_race`): testy pod ThreadSanitizer (`-Zsanitizer=thread -Zbuild-std`, `race.data-race` z miejscem pierwszego ujęcia w repozytorium)
  i Miri dla projektów z `unsafe` (`race.undefined-behavior`; brak komponentu miri to `environment.miri-missing`); sprawdzone na prawdziwym ThreadSanitizer.
- Obszar `performance` programu `danaco-git-test` (zakresy `full` i `release`, etap 4 hooka; pakiet `techniques/performance`): budżet paczek frontendu po gzip
  (`performance.bundle-budget`, domyślnie 300 KB dla js i 100 KB dla css), regresja benchmarków powyżej `regression_percent` (domyślnie 10) względem `benchmarks/baseline.json`
  (`performance.benchmark-regression`, `performance.benchmark-missing`; pytest-benchmark, `go test -bench`, criterion) i lintery ruff PERF oraz prealloc (`performance.linter`).

- Przełącznik języka zgodności komentarzy formalnych obszaru `headers` programu `danaco-git-test`: pole `comment_language` sekcji `areas.headers`
  pliku `.github/git-test.json` albo zmienna `DANACO_CODE_MCP_GIT_TEST_HEADERS_COMMENT_LANGUAGE`, wartości `pl` (domyślnie) i `en`; inna wartość daje
  ustalenie `headers.config-invalid`.
- Zakres `staged` programu `danaco-git-test` (hak pre-commit) zawęża reguły funkcji (`structure.function-length`, `structure.complexity`, `comments.*`,
  `hollow.*`) do funkcji ze zmienionymi wierszami w indeksie; przeniesienie pliku bez zmian treści nie ujawnia dawnego długu. Pole `end_line` ustalenia
  podaje ostatni wiersz funkcji. Obszar `conflicts` pomija korpus błędów, zależności i wyniki budowy.
- Dokumenty repozytorium według standardu projektów Danaco (profil `usluga`): `CONTRIBUTING.md`, `SECURITY.md`, `CODE_OF_CONDUCT.md`, `NOTICE`,
  zasady pracy w `docs/conventions/`, szablony zgłoszeń i pull requestów.
- Kontrola standardu projektu (`tools/standard`, wersja 1.1.1), weryfikacja lokalna (`tools/verify`), haki `pre-commit` i `pre-push` oraz test układu repozytorium.
- Wtyczka `tests/support/isolated_environment.py`: stan domyślny serwera w testach leży w prywatnym katalogu testu.
- Ochrona przed zapisami rozmów: wzorce w `.gitignore`, kontrola `tools/ci/check-no-transcripts.sh` w haku `pre-commit` i test `tests/repository/test-no-transcripts.sh`.
- Hak `pre-push` skanuje gitleaksem nową gałąź od `origin/main` (nie całą historię) i uruchamia pełną kontrolę standardu; testy programów uruchamia `tools/gate.sh` przed zgłoszeniem zmiany do scalenia.
- Kopia dowiązania instalacji w kopii wdrożenia: `--rollback` przywraca także wydanie, na które wskazywało dowiązanie.
- Program Agents: cała logika agentów w tle w pakiecie `services/agents/src/danaco_agents` (uruchomienie, wiadomości, zatrzymanie, zdarzenia
  dla agenta głównego, proces w tle, rejestr, obserwator, widoki), polecenia `services/agents/bin/danaco-agents` i `danaco-agents-registry`
  oraz moduł zgodności hooka `deploy/compat/agents/background_agents.py`. Testy cyklu życia agenta, procesu w tle, widoków i ustawień.
- Pakiet `danaco_verify` 1.1.0 przejmuje kontrole dawnego skryptu wzorca: obszary `whitespace`, `commits`, `dead-code`, `shell-tests`, `quality`,
  `changed-tests` i `property-tests` (`areas/repository.py`), reguła `tests.leaves-no-files` z katalogiem tymczasowym przebiegu testów (`sandbox.py`),
  zakres `changed` (pliki zmienione względem gałęzi bazowej), status commita `danaco/verification` (`status.py`).
- Polecenie `danaco-project-verify`: poziomy haków `--level` (`pre-commit`, `pre-push`, `full`, `release`; poziom bez `--only` uruchamia etapy poziomu
  dawnego skryptu wzorca, na przykład `pre-commit`: static, rules, hollow, config, standard, secrets), tryb wyniku `report` i `block` (pole `mode`
  pliku `.github/verify.json`), `--only` z nazwami i numerami etapów dawnego skryptu, `--base`, `--mutation-scope`, `--fix`, `--check`, `--json`,
  `--post-status`, `--target-url`, `--version`; narzędzie MCP `ProjectVerify` przyjmuje zakres `changed`.
- Wydania serwerowe według standardu projektu: `deploy/release.conf`, `deploy/releases.py` (`build` z commita `origin/main` przez `git archive`,
  `compileall` z kontrolą kodu wyjścia, `manifest.json` z sumami SHA-256 i prawa tylko do odczytu; `stage` i `promote` z kontrolą stanu serwera
  po stdio; `rollback`, `status`, `prune`), kroki `deploy/steps/build-danaco-code-mcp` i `deploy/steps/activate-danaco-code-mcp`, blokada
  `.deployments.lock` i dziennik `logs/deployments.tsv`. Dowiązanie instalacji wskazuje `environments/production/danaco-code-mcp`.
- Testy `tests/integration/test_deploy_releases.py`: budowa z `origin/main`, odmowa dla commita niewypchniętego, kontrola stanu, staging,
  produkcja, wycofanie, wykrycie zmienionego pliku wydania, blokada i przechowywanie wydań.
- Pola konfiguracji usługi zdalnej `socket_timeout_s` (domyślnie 120 s bezczynności gniazda) i `max_workers` (domyślnie 32 równoczesne żądania).
- Polecenie `danaco-git-repository` (launcher `services/git/bin/danaco-git-repository`, moduł `danaco_git.repository_cli`): zakłada projekt
  tym samym przebiegiem co narzędzie `GitRepository`, z tymi samymi kontrolami parametrów i postacią wyniku; opcje odpowiadają polom narzędzia,
  `--arguments` i `--catalog` czytają JSON, `--json` zwraca wynik jako JSON; kody wyjścia 0, 1 (błąd przebiegu) i 2 (błąd parametrów).
  Testy w `services/git/tests/test_repository_cli.py`.
- Tryb fix programu `danaco-git-test` 1.2.0 z weryfikacją poprawek (`fix_verification.py`): każda zmiana pliku trafia do podglądu jako zdarzenie
  `fix-applied` z różnicą i powodem, po poprawkach obszar jest sprawdzany ponownie, a składnia i testy porównywane z bazową kontrolą; poprawka
  z regresją jest cofana (`fix.reverted`), zmiana bez ustalenia zgłaszana (`fix.unexplained-change`), a niemożliwe cofnięcie zgłasza
  `fix.revert-conflict`. Pole `fixes` raportu, klucz `fix.verify_tests` pliku `.github/git-test.json`. Testy w `services/git-test/tests/test_fix_verification.py`.
- Formalny opis programu `services/git-test/program.md` (narzędzia, akcje i pola, polecenie i kody wyjścia, obszary, tryb fix, raport,
  zmienne, testy i wdrożenie, wyjątki nagłówków korpusu). Opisy grupy DanacoGit i narzędzia GitTest (poziom startu sesji, wykaz grupy, pełny
  opis narzędzia i instrukcje grupy) mówią o trybie fix z weryfikacją poprawek.
- Nagłówki i stopki plików korpusu `services/git-test/src/danaco_git_test/corpus` w formatach z komentarzem (z przesunięciem jawnych numerów
  wierszy w `case.json`) i pliku `tests/rule_corpus_pending.tsv`.

### Changed

- Opis narzędzia `Nurt` nie zawiera akapitu `CALL PARAMETERS` (parametry opisuje schemat wejścia), a instrukcje serwera są krótsze:
  opis ma 8809 znaków zamiast 9328, a definicja z parametrami 12270 zamiast 12791.
- **Zmiana niezgodna:** tryb `remote` programów `programs` i `vm` wymaga zmiennej `DANACO_CODE_MCP_NEXUS_HOST` z nazwą hosta programów;
  bez niej serwer działa w trybie `local`. Wcześniejsza wartość domyślna nazwy hosta programów została usunięta z kodu.
- Program `shell` szuka programu nurt w `DANACO_CODE_MCP_SHELL_NURT_PATH`, w katalogach `PATH` i w katalogu programów, a programu pwsh
  w `DANACO_CODE_MCP_SHELL_POWERSHELL_PATH`, w `PATH` i w `<katalog programów>/bin`. Program `files` szuka programów pomocniczych
  w `<katalog programów>/bin`, `/usr/local/bin` i `/usr/bin`. Pole `install_link` przepisu wydań przyjmuje symbol `{programs_root}`,
  a katalog projektu wyznacza wspólny katalog git klonu.
- Rejestr zmiennych `config.VARIABLES` podaje rzeczywiste wartości domyślne kodu, wartości dopuszczalne i opisy działania;
  `DANACO_CODE_MCP_SHELL_JOBS_NOTIFY` ma rodzaj `str` (`none`, `error`, `exit`), a `DANACO_CODE_MCP_SHELL_JOB_PROGRESS` rodzaj `str`.
  Opisy zmiennych obszaru `AGENTS` wymieniają przełącznik grupy i nazwę zmiennej w procesie agenta.
- Dokumentacja: `docs/architecture/naming-taxonomy.md` opisuje obowiązujące reguły nazw narzędzi, programów i zmiennych;
  `packages/core/README.md` opisuje core v1; manifesty programów, README i dokumenty wdrożenia nie zawierają ścieżek serwera.
- Test publicznego API rdzenia ma nazwę `packages/core/tests/test_public_api.py`.
- Korpus obszaru `runtime-host` biblioteki `danaco_git_test` używa neutralnych nazw katalogów i jednostek hosta zamiast nazw serwera produkcyjnego.
- `LICENSE` i `NOTICE` opisują warunki dla repozytorium publicznie widocznego; licencja pozostaje własnościowa.
- Moduł `danaco_vm/pools.py` (792 wiersze) podzielony na `pool_table.py` (pule, operacje, nazwy narzędzi), `arguments.py` (odczyt pól),
  `actions.py` (akcje ekranu), `definitions.py` (schematy, opisy, instrukcje; `base_definitions` złożona z funkcji operacji sesji, ekranu,
  Androida i studia) i `preview_events.py` (zdarzenia podglądu); nazwy dotychczas używane z `pools` pozostają dostępne.
- Program testów nazywa się spójnie `git-test`: narzędzie MCP `GitTest`, polecenie `danaco-git-test`, pakiet `danaco_git_test` w `services/git-test`,
  zmienne `DANACO_CODE_MCP_GIT_TEST_*`, konfiguracja `.github/git-test.json`, skrypt `tools/git-test/git-test.py`, status commita `danaco/git-test`.
  Narzędzie zakładania projektów nazywa się `GitRepository` (polecenie `danaco-git-repository`). Dawne nazwy nie mają okresu przejściowego.
- Program Agents nie ładuje już serwera `danaco-agents-mcp.py` z katalogu programów serwera; zmienne konta agentów mają nazwy
  `DANACO_CODE_MCP_AGENTS_<PARAMETR>` (91 zmiennych w rejestrze i w `.env.example`, tabela nazw dawnych i nowych w `services/agents/README.md`),
  bez okresu przejściowego. Filtr narzędzi agenta głównego korzysta z przełączników obszaru `DANACO_CODE_MCP_AGENTS_TOOLS_FILTER_ENABLED`
  i `DANACO_CODE_MCP_AGENTS_TOOLS_ALLOWED`. Sekcja `agents` pulpitu sesji czyta `danaco_agents.registry`.
- Narzędzia `Write`, `Edit` i `NotebookEdit` zapisują dokładnie podaną treść: nie wstawiają nagłówka producenta, nie zastępują dawnego
  oznaczenia agenta ani pary `Copyright` + `SPDX-License-Identifier: Apache-2.0` z projektu Danaco Nurt. Nagłówek obsługuje program kontroli
  repozytorium: brak zgłasza kontrola standardu projektu (`headers.required`), a wstawia na żądanie `tools/standard/add-headers.py --write`
  albo `tools/danaco-header --apply`.
- Polecenie `tools/danaco-header` korzysta z samodzielnego modułu `tools/header/producer_header.py` (biblioteka standardowa) zamiast kodu
  programu Files; testy polecenia leżą w `tests/header/` i wchodzą do `tools/gate.sh`.
- Standard projektu 1.3.0 (`tools/standard` w repozytorium i we wzorcu `services/git`): wykaz `polish-members.txt` jest oznaczony jako wykaz zakazanych członów, a docstring `git_environment` nie używa zakazanego określenia. Wartości profili (`aplikacja`, `usluga`, `wieloskladnikowy`, `biblioteka`, `konfiguracja`, `archiwum`) są nazwami ustalonymi przez Danaco Official jako dane i zostają bez zmian; ostrzeżenie `interface-name-polish` jest rozwiązane znacznikiem `nazwy-ok`.
- Zmienne środowiska serwera mają jedną nazwę `DANACO_CODE_MCP_<OBSZAR>_<PARAMETR>` (dawniej `DANACO_TOOLS_*`, `DANACO_CODE_CLI_*`, `DANACO_MAIN_AGENT_*`, `DANACO_REMOTE_*`, `DCC_*` i nazwy pojedyncze); dawne przedrostki i aliasy nie są rozpoznawane. Zmiana wymaga zmian na serwerze: patrz opis PR.
- Moduł `danaco_core.config` jest jedynym czytelnikiem środowiska procesu i trzyma rejestr zmiennych (rodzaj, wartość domyślna, wartości dopuszczalne, opis) wraz z walidacją; `.env.example` jest generowany z rejestru.
- Układ repozytorium: programy w `services/<program>/` (kod w `src/danaco_<program>/`, testy w `tests/`), rdzeń w `packages/core/`,
  punkt wejścia serwera w `services/server/src/mcp_server.py`, dokumentacja w `docs/architecture/` i `docs/runbooks/`,
  pliki usługi zdalnej w `deploy/remote/`, bramka w `tools/gate.sh`. Wydanie instalowane na hoście ma układ repozytorium;
  wrapper `danaco-code-mcp.py` wskazuje nowy punkt wejścia.
- Manifest każdego programu ma nazwę `program.md` (dawniej `PROGRAM.md`); ścieżki starego położenia katalogu projektu zastąpione ścieżkami z `repository/`.
- Testy: `test_log_refs_rendered` i test odczytu wskazówki narzędzia nie zależą od konfiguracji środowiska uruchamiającego; test gniazda UNIX używa krótkiej ścieżki.
- Test klienta Code CLI (`services/remote/tests/test_code_cli_client.py`) nie jest pomijany: domyślna ścieżka wskazuje pakiet `packages/engine`
  repozytorium Danaco Code CLI leżącego obok katalogu projektu (zmienna `DANACO_CODE_MCP_CODE_CLI_ENGINE`).
- Nazwa spółki w `LICENSE`, `NOTICE`, `README.md` i we wzorcu repozytorium ma jedną postać: „Danaco Holding Group Sp. z o.o.”.
- Kontrola zmian wyłącznie lokalna: `docs/conventions/commits.md` wymienia miejsca kontroli (haki `pre-commit` i `pre-push`, `tools/gate.sh`,
  `tools/verify/verify.py`, zestawy reguł GitHub), a `CONTRIBUTING.md` i `docs/conventions/branches-and-releases.md` opisują scalanie przez
  kolejkę scalania GitHub bez wymaganych statusów commitów. Po stronie GitHub nie wykonuje się żaden test ani analiza (GitHub Actions wyłączone
  w ustawieniach repozytorium, brak workflow).
- `GitRepositoryCreate` zakłada repozytorium bez kontroli po stronie GitHub: zestaw reguł „Kolejka scalania” (organizacja) ma kolejkę scalania
  merge commit bez wymaganych statusów commitów oraz zakaz usunięcia i force-push `main`; repozytorium konta osobistego, w którym kolejka scalania
  nie istnieje, dostaje zestaw „Ochrona gałęzi domyślnej” z zakazem usunięcia i force-push. GitHub Actions jest wyłączany przy zakładaniu,
  a weryfikacja ustawień sprawdza rodzaje reguł zestawu i wyłączenie Actions. Szablon (`CONTRIBUTING.md`, `README.md`,
  `docs/conventions/branches-and-releases.md`, `docs/conventions/commits.md`, `tools/verify/README.md`) opisuje kontrolę wyłącznie lokalną:
  pull request trafia do kolejki, gdy `tools/verify/verify.py --level full` kończy się kodem 0; status `danaco/verification` jest informacyjny.
- `GitRepositoryCreate` ustawia bezpieczeństwo jak bieżące ustawienia organizacji DanacoOfficial, zamiast wyłączać Dependabot i funkcje płatne:
  repozytorium organizacji dostaje konfigurację bezpieczeństwa domyślną dla swojej widoczności („Danaco — repozytoria publiczne” albo
  „Danaco — repozytoria prywatne”), a konto osobiste i organizacja bez takiej konfiguracji dostają te same funkcje przez API repozytorium.
  Standard (`SECURITY_POLICY` w nowym module `repository_security`): alerty i aktualizacje zabezpieczeń Dependabot włączone, w repozytorium publicznym także skanowanie sekretów
  z push protection i prywatne zgłaszanie podatności, CodeQL wyłączony. Różnice stanu faktycznego od standardu trafiają do `skipped`.
  Zestaw „Kolejka scalania” w organizacji zawiera zakaz usunięcia i force-push tylko wtedy, gdy nie daje go zestaw organizacji ani przedsiębiorstwa
  (w DanacoOfficial daje go zestaw przedsiębiorstwa „Ochrona main (przedsiębiorstwo)”); weryfikacja ustawień uwzględnia reguły dziedziczone.
  `SECURITY.md` repozytorium i wzorca opisuje te ustawienia.
- Nazwy w grupie DanacoGit, bez okresu przejściowego (dawne nazwy nie są rozpoznawane): narzędzie MCP `ProjectVerify` ma nazwę `GitTest`,
  narzędzie `GitRepositoryCreate` ma nazwę `GitRepository`, polecenie `danaco-project-verify` ma nazwę `danaco-git-test` (launcher
  `services/verify/bin/danaco-git-test`, wywołanie w `tools/verify/verify.py` repozytorium i wzorca), moduł `danaco_git.repository_create`
  ma nazwę `danaco_git.repository`. Słownik rodzin nazw w `danaco_core/naming.py` nie zawiera już rodziny `Project`. Grupa `DanacoGit`
  w `deploy/danaco_code_mcp_deploy.py` wymienia `GitTest`.

### Removed

- Zmienne `DANACO_CODE_MCP_CORE_SHELL` i `DANACO_CODE_MCP_CORE_TASKS`, których żaden moduł nie czytał.
- Katalogi `build/` i `scripts/` (pliki przeniesione do `services/server/src/` i `tools/`).
- Kopiowanie kodu serwera z drzewa roboczego repozytorium przy `danaco_code_mcp_deploy.py --apply` oraz katalog wydań
  `danaco-code-mcp-releases` w katalogu programów.
- Kopie biblioteki weryfikacji: 58 plików `tools/verify` wzorca repozytorium i jego testy `test-suite/verify`, `tools/verify/configurability.py` tego
  repozytorium oraz zdublowany test języków `services/git/tests/test_verify_languages.py` z korpusem `verify_corpus` (korpus pakietu jest nadzbiorem).
  `tools/verify/verify.py` w repozytorium i we wzorcu przekazuje wywołanie pakietowi `danaco_verify` (katalog `services/verify/src` repozytorium albo
  polecenie `danaco-project-verify` na PATH).
- Zmienne `DANACO_CODE_MCP_VERIFY_PROVIDER`, `DANACO_CODE_MCP_VERIFY_PROVIDER_URL` i `DANACO_CODE_MCP_VERIFY_PROGRAMS_PATH`: zestawy językowe używają
  `DANACO_CODE_MCP_VERIFY_PROGRAMS_DIR` i `DANACO_CODE_MCP_VERIFY_REMOTE_URL` jak pozostałe obszary.
- Wiersz `#!/usr/bin/env python3` w 8 modułach zestawów językowych pakietu `danaco_verify` (`csharp_rules`, `go_rules`, `kotlin_rules`, `provider`,
  `rust_rules`, `shell_rules`, `sql_rules`, `typescript_rules`), które nie są skryptami (brak bloku `__main__`, brak prawa wykonania); po usunięciu kopii
  wzorca kontrola standardu zgłaszała je jako skrypty bez odwołań. Usunięcie katalogu `tools/verify/migrations` wzorca (moduły obszaru weryfikacji,
  nie migracje bazy danych) ma wyjątek reguły `migrations.applied-changed` w `.github/standard-exceptions.tsv`.

### Fixed

- `danaco-git-test` 1.2.1: raport podaje także poprawki cofnięte w kroku testów.
- `danaco-git-test` 1.2.2: reguła `config.exceptions` wskazuje wiersz błędnego wpisu `.github/git-test-exceptions.tsv`, a nie zawsze wiersz 1;
  `mutation.survived` podaje wiersz pliku, a nie wiersz liczony od początku funkcji z `mutmut show` (w pliku z nagłówkiem wskazywała złe miejsce);
  `comments.function-missing` i `comments.sentence` nie traktują nagłówka pliku jako komentarza funkcji stojącej tuż pod nim.
- Dostawca zdalny `danaco-git-test` mówił do `ProgramsRun` nieistniejącym kontraktem (pola `program`, `args`, pliki w base64, wynik `exit_code`), więc serwer odrzucał
  każde wywołanie. Teraz wysyła pole `command` i `timeout_s`; pliki wejściowe niesie polecenie, pliki wynikowe wracają w stdout, kod wyjścia czyta z `exitCode`, a brak programu,
  polecenie zablokowane przez przydział, wynik obcięty i polecenie dłuższe niż 20000 znaków są zgłaszane jawnie. Zgodność sprawdza test na prawdziwym serwerze Programs
  (`test_programs_remote_provider.py`). Nazwa klienta MCP w uzgadnianiu to `danaco-git-test`.

- Wariant `vm`: katalog `.danaco-git-test/` z kodem pakietu trafia do `.git/info/exclude` repozytorium w maszynie, więc nie jest sprawdzany
  jako kod projektu.
- Budowa wydania (`deploy/releases.py build`) przechodzi: `deploy/release.conf` pomija katalogi `corpus` (przypadki testowe weryfikacji z celowo
  błędnym kodem, na których `compileall` kończył się błędem). Test `tests/integration/test_release_recipe_compiles.py` kompiluje każdy plik
  Pythona, który przepis umieszcza w wydaniu.
- Filtr środowiska serwera MCP przepuszcza zmienne platformy potrzebne programowi Agents (`DANACO_SUBAGENT`, `DANACO_SUBAGENT_DEPTH`,
  `DANACO_MODEL_ACCOUNT`, `DANACO_WORK_STATE`, `CLAUDE_PLUGIN_DATA`, `DANACO_ACCOUNTS_CONFIG`); dotąd filtr usuwał też wszystkie zmienne konta
  agentów `DANACO_CODE_CLI_*`, więc uruchamianie agentów było wyłączone niezależnie od pliku konta.
- Powiadomienia i wybudzenia agenta głównego odsyłają do narzędzi `AgentResult` i `AgentSend` zamiast dawnych nazw `danaco_agent_*`.
- Uruchamiacz `services/verify/bin/danaco-project-verify` dodaje do ścieżki modułów katalog `src` pakietu (wcześniej kończył się błędem `ModuleNotFoundError`).
- Zakres `staged` podczas scalania (istnieje `MERGE_HEAD`) obejmuje tylko pliki, których treść w indeksie różni się od obu rodziców (rozstrzygnięcia
  konfliktów, pliki zmienione po obu stronach). Wcześniej hak `pre-commit` przy zatwierdzaniu scalenia `main` do gałęzi sprawdzał wszystkie zmiany
  wniesione z `main` i zatrzymywał scalenie na ustaleniach w kodzie spoza gałęzi.
- Zestawy językowe weryfikacji uruchamiają programy przez łańcuch dostawców przebiegu (lokalny, a gdy programu lokalnie nie ma, zdalny serwer MCP),
  a nie przez własnego dostawcę, którego tryb zdalny kończył się błędem.
- Usługa zdalna nie zapełnia dysku wynikami ponad `max_results_bytes`: `ProgramsRun` mierzy pliki katalogu `out` w maszynie przed pobraniem i przy
  przekroczeniu limitu ich nie pobiera, a pobieranie (`ProgramsRun`, `Vm<Pula>Get`) jest przerywane w trakcie, gdy katalog docelowy przekroczy limit
  (`run_vm` z warunkiem `abort` i kodem `ABORTED`); pobrane części są usuwane.
- Usługa zdalna odrzuca kodem 400 niepoprawny rozmiar fragmentu treści `Transfer-Encoding: chunked` (na przykład `-1`, który blokował wątek) i treść
  przerwaną w trakcie fragmentu.
- `tools/gate.sh` ocenia każdy etap po kodzie wyjścia programu (pytest, kontrola nazw), a nie po tekście ostatniego wiersza raportu; test
  `tests/integration/test_gate_exit_codes.py` sprawdza etap z kodem 3 i raportem „1 passed”.
- Test `tests/integration/test_environment_access.py` przechodzi na `main`: korpus przypadków weryfikacji (`corpus/`) nie jest parsowany jako kod serwera,
  a 23 zmienne `DANACO_CODE_MCP_VERIFY_*` są opisane w wykazie biblioteki weryfikacji (`danaco_verify.settings.DESCRIPTION`, także w `--list-areas`).
- Biblioteka weryfikacji czyta środowisko wyłącznie w `danaco_verify/settings.py` (`read`, `child_environment`, `override`); rejestr serwera uznaje
  przedrostek `DANACO_CODE_MCP_VERIFY_` za należący do biblioteki, tak jak `DANACO_CODE_MCP_REMOTE_`.
- Testy programu Shell (`ShellCase.tearDown`) ponawiają usuwanie katalogu tymczasowego przez najwyżej 5 s: wątek kończącego się zadania w tle
  dopisywał plik wyniku w trakcie usuwania i bramka losowo kończyła się błędem `Directory not empty`.
- `ShellCase.tearDown` czeka najwyżej 5 s na wątki `_await_runner` zadań w tle uruchomionych w teście: wpis dziennika aktywności zapisany
  po oznaczeniu zadania jako zakończonego trafiał do dziennika następnego testu (te same numery `job-1`, `job-2`) i bramka losowo nie zaliczała
  `test_finish_of_background_job_is_written_to_the_activity_journal`.

### Security

- Historia commitów przeszła skan gitleaks (361 commitów). Wszystkie 28 trafień to syntetyczne wartości testowe; bloki kluczy prywatnych
  nie wczytują się w `openssl` ani `ssh-keygen`. Odciski trafień wymienia `.gitleaksignore` razem z uzasadnieniem.
- Opisy narzędzi `Lsp`, `SearchCode`, `GitTest` i `GitRepository` podają przykładowe ścieżki neutralne zamiast ścieżek serwera.
- Narzędzia `VmGet`, `VmUpload`, `VmRender`, `VmSheet` i `VmScreenshot` przekazują klientowi maszyny ścieżkę rozwiązaną przez kontrolę polityki
  (`mcp_guard.check_path`), a nie ścieżkę wejściową; dowiązanie symboliczne i `..` nie prowadzą już do innego katalogu niż sprawdzony.
- Obraz bazowy usługi zdalnej (`deploy/remote/Containerfile`) jest przypięty skrótem SHA-256 indeksu obrazu.

<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- Support: support@danaco-group.pl -->
