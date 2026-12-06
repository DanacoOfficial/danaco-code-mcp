<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
<!-- -->
<!-- Module:           services/verify/README.md -->
<!-- Responsibility:   Describes the verification engine of the repository. -->
<!-- Dependencies:     none -->
<!-- Author:           Danaco Official -->
<!-- Version:          1.1.0 -->
<!-- License:          see the LICENSE file or https://www.danaco-group.pl -->

# Silnik weryfikacji projektu (danaco_verify)

## Cel
Jedna biblioteka Pythona, która sprawdza projekt Danaco: ustalenia z plikiem i wierszem, wyjaśnieniem i statusem poprawki. Korzystają z niej narzędzie MCP `ProjectVerify` (grupa narzędzi git), polecenie `danaco-project-verify` i skrypt `tools/verify/verify.py` każdego repozytorium Danaco (skrypt nie zawiera kontroli, tylko przekazuje wywołanie temu pakietowi). Działa na każdym hoście: konfiguracja wyłącznie zmiennymi `DANACO_CODE_MCP_VERIFY_<NAZWA>`, programy zewnętrzne z PATH, katalogów ze zmiennej albo z serwera MCP po HTTPS.

## Wykaz
| Plik/katalog | Rola |
|---|---|
| `danaco_verify/area.py` | interfejs wtyczki: klasa `Area` i kontekst `AreaContext` |
| `danaco_verify/registry.py` | rejestracja i wykrywanie obszarów (wbudowane i wtyczki zewnętrzne) |
| `danaco_verify/providers.py` | dostawca programów: lokalny, zdalny, łańcuch, błąd braku programu |
| `danaco_verify/settings.py` | zmienne `DANACO_CODE_MCP_VERIFY_*` z typem, wartością domyślną i walidacją |
| `danaco_verify/engine.py` | wyznaczanie plików zakresu (staged, changed, full, release), uruchomienie obszarów, raport |
| `danaco_verify/sandbox.py` | reguła `tests.leaves-no-files`: katalog tymczasowy przebiegu testów i wykrywanie pozostawionych plików |
| `danaco_verify/status.py` | status commita `danaco/verification` w GitHub (program `gh`) |
| `danaco_verify/report.py`, `finding.py` | raport (tekst, JSON) i model ustalenia |
| `danaco_verify/corpus.py`, `corpus/` | korpus wstrzykniętych błędów obszarów |
| `danaco_verify/areas/` | obszary wbudowane (moduł na rodzinę kontroli); wzorzec: `conflicts.py`; `repository.py`: białe znaki, commity, martwy kod, testy powłoki, jakość testów, testy dotknięte zmianą, testy właściwości |
| `danaco_verify/cli.py` | polecenie `danaco-project-verify` (`python3 -m danaco_verify`, uruchamiacz `bin/danaco-project-verify`) z poziomami haków |
| `plugin-interface.md` | opis interfejsu wtyczek: obszary, dostawca programów, korpus, narzędzie MCP |
| `tests/` | testy silnika (`python3 -B -m unittest discover -s tests -p 'test_*.py'`) |

Pełny opis interfejsu wtyczek: plik `plugin-interface.md` w tym katalogu.

## Obszar runtime-host
Obszar `runtime-host` sprawdza stan środowiska hosta z systemd i działa w zakresach `full` i `release` (tryby `check` i `fix`; obszar niczego nie zmienia na hoście). Poza hostem z systemd (brak katalogu `/run/systemd/system`) krok ma status `skipped`, a nie błąd. Reguły czytają wyłącznie istnienie ścieżek: wartości sekretów nie są czytane, a plik środowiska jest czytany tylko po kluczach, których wartość jest ścieżką bezwzględną (klucze o nazwach z `SECRET`, `PASSW`, `TOKEN`, `PRIVATE`, `CREDENTIAL`, `SALT`, `API_KEY` i `AUTH` są pomijane, o ile nie kończą się `_FILE`, `_PATH` lub `_DIR`).

| Reguła | Warunek zgłoszenia |
|---|---|
| `runtime-host.unit-exec-missing` | plik z `ExecStartPre`, `ExecStart`, `ExecStartPost`, `ExecReload`, `ExecStop` albo `ExecStopPost` (po rozwinięciu `EnvironmentFile`, `Environment` i dowiązań takich jak `current`) nie istnieje, jest katalogiem albo nie ma prawa wykonywania; przedrostek `-` dopuszcza brak pliku |
| `runtime-host.unit-workdir-missing` | `WorkingDirectory`, `RootDirectory`, `ReadWritePaths`, `ReadOnlyPaths`, `InaccessiblePaths`, `BindPaths`, `BindReadOnlyPaths`, `ConditionPathExists`, `ConditionPathIsDirectory` albo `AssertPathExists` wskazuje nieistniejącą ścieżkę; pomijane są ścieżki z przedrostkiem `-` oraz warunki z przedrostkiem `!` lub `\|` |
| `runtime-host.config-path-missing` | nieopcjonalny `EnvironmentFile` nie istnieje, wartość zachowanego klucza pliku środowiska albo ścieżka bezwzględna w pliku konfiguracji (argument polecenia lub opcja `config_files`: `Caddyfile`, `*.ini`, `*.conf`, `*.php` i inne) nie istnieje; ścieżki tworzone w czasie pracy (`.log`, `.pid`, `.sock`, `.lock`) wymagają istnienia katalogu nadrzędnego |
| `runtime-host.stale-layout-reference` | jednostka, zachowana wartość pliku środowiska albo plik konfiguracji zawiera ścieżkę starego układu projektu (domyślnie `environments/<etap>/<projekt>/data`) |

Opcje sekcji `areas.runtime-host` pliku `.github/verify.json`: `host_root` (korzeń hosta, domyślnie `/`; ścieżka względna jest liczona od korzenia repozytorium, co pozwala sprawdzać drzewo udające host), `require_systemd` (domyślnie `true`), `unit_dirs` (domyślnie `/etc/systemd/system` i `/run/systemd/system`), `units` (wzorce nazw jednostek, domyślnie `*`), `config_files` (dodatkowe pliki konfiguracji, na przykład `config.php`) i `stale_layout` (lista wyrażeń regularnych ścieżek starego układu). Korpus obszaru to syntetyczne drzewa hosta w `danaco_verify/corpus/runtime-host/`; testy nie czytają `/etc` prawdziwego hosta.

## Polecenie danaco-project-verify

Poziom bez `--only` i `--areas` uruchamia etapy z kolumny „Etapy” (`cli.LEVEL_STAGES`, te same co w dawnym skrypcie wzorca), zawężone do obszarów
działających w zakresie poziomu; `--scope` bez poziomu uruchamia wszystkie obszary zakresu.

| Poziom (`--level`) | Zakres | Pliki zakresu | Etapy |
|---|---|---|---|
| `pre-commit` | `staged` | zmiany w indeksie | static, rules, hollow, config, standard, secrets |
| `pre-push` | `changed` | pliki zmienione od punktu rozgałęzienia z gałęzią bazową i pliki nowe | static, ecosystems, rules, deep, hollow, tests, config, standard, secrets |
| `full` | `full` | wszystkie pliki śledzone | etapy `pre-push` oraz race, quality, mutation, migrations, dependencies, names, headers, contracts, properties, property, web |
| `release` | `release` | wszystkie pliki śledzone | etapy `full` oraz flaky i audit |

Tryb wyniku (`--mode report` albo `block`, domyślnie pole `mode` pliku `.github/verify.json`, a bez niego `block`) decyduje o kodzie wyjścia: `report` kończy się
kodem 0 mimo ustaleń, `block` kodem 1. Brak programu (krok `missing`) jest niepowodzeniem tylko w trybie `block` zakresów `full` i `release`. Opcja `--only`
przyjmuje identyfikatory obszarów, nazwy etapów dawnego skryptu wzorca (`static`, `deep`, `rules`, `tests`, `property`, `web`) i numery etapów 1–7, a
`--post-status` zgłasza status `danaco/verification` dla HEAD (tylko `full` i `release`, czyste drzewo). Gałąź bazowa: `--base`, zmienna
`DANACO_CODE_MCP_VERIFY_BASE`, pole `base`, `origin/main`; limit czasu programu: zmienna `DANACO_CODE_MCP_VERIFY_STEP_TIMEOUT`, pole `step_timeout`, 900 s.
Kody wyjścia: 0 zaliczone albo tryb `report`, 1 niezaliczone, 2 błąd wywołania, konfiguracji albo zgłoszenia statusu.

Uruchamiacz `bin/danaco-project-verify` wyznacza katalog pakietu ze swojej ścieżki rzeczywistej, więc dowiązanie w katalogu z PATH wskazuje pakiet wydania,
do którego prowadzi. Skrypt `tools/verify/verify.py` repozytoriów Danaco używa pakietu z katalogu `services/verify/src` repozytorium, a gdy go nie ma, polecenia
`danaco-project-verify` z PATH; bez obu kończy się kodem 2.

Obszary uruchamiające testy i programy projektu (`tests`, `race`, `mutation`, `flaky`, `migrations`, `properties`, `quality`, `property-tests`, `changed-tests`,
`shell-tests`) działają z własnym katalogiem tymczasowym przebiegu (zmienne `TMPDIR`, `TEMP` i `TMP` programów potomnych; środowisko procesu, na przykład
serwera MCP, pozostaje bez zmian). Reguła `tests.leaves-no-files` zgłasza plik pozostawiony w tym katalogu, nowy plik nieśledzony w repozytorium i nowy wpis
w katalogu projektu.

## Kto korzysta
Agenci i hooki projektów Danaco (narzędzie MCP, polecenie), wydania na innych hostach (polecenie) i autorzy obszarów kontroli.

## Sprzątanie
Silnik tworzy katalog roboczy przebiegu w `DANACO_CODE_MCP_VERIFY_WORKDIR` i usuwa go po przebiegu; testy używają katalogów tymczasowych i nic po sobie nie zostawiają.

## Progi i ścieżki obszarów

Każdy próg i każdą ścieżkę obszaru (na przykład `max_complexity` obszaru `rules-length`, `test_timeout` obszaru `tests`, `site` obszaru `runtime`) ustawia sekcja `areas.<obszar>` pliku `.github/verify.json`
albo zmienna `DANACO_CODE_MCP_VERIFY_AREA_<OBSZAR>_<KLUCZ>` (obszar wielkimi literami, myślniki jako podkreślenia, klucz wielkimi literami; na przykład
`DANACO_CODE_MCP_VERIFY_AREA_RULES_LENGTH_MAX_COMPLEXITY=12`). Wartość to JSON (liczba, lista, napis w cudzysłowie) albo zwykły napis; zmienna ma pierwszeństwo przed plikiem. Wartości domyślne
zapisano w kodzie obszaru, a wykaz zmiennych silnika wypisuje `danaco-project-verify --list-areas`. Kod silnika nie zawiera ścieżek serwera; programy znajduje dostawca lokalny
(`DANACO_CODE_MCP_VERIFY_PROGRAMS_DIR`, PATH), a gdy ich nie ma, dostawca zdalny serwera MCP po HTTPS (`DANACO_CODE_MCP_VERIFY_REMOTE_URL`).

<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- Support: support@danaco-group.pl -->
