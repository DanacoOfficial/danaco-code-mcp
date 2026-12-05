<!-- Copyright (c) @@YEAR@@ Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
<!-- -->
<!-- Module:           tools/verify/README.md -->
<!-- Responsibility:   Describes the local full verification: levels, stages, configuration, exceptions and the commit status. -->
<!-- Dependencies:     none -->
<!-- Author:           Danaco Official -->
<!-- Version:          @@VERSION@@, @@DATE@@ -->
<!-- License:          see the LICENSE file or https://www.danaco-group.pl -->

# Pełna weryfikacja lokalna

Weryfikacja zastępuje kontrole w GitHub Actions: jedno polecenie uruchamia etapy 1–7 lokalnie, a wynik poziomu `full` jest zgłaszany
jako status commita `danaco/verification` (API statusów GitHub). Programy pochodzą z katalogu programów serwera i są wywoływane po
nazwie z `PATH` (zmienna `DANACO_PROGRAMS_BIN` dodaje katalog na początek wyszukiwania). Pliki `verify.py` i `configurability.py` są
identyczne w każdym repozytorium Danaco i nie są zmieniane lokalnie; zmiana idzie do wzorca w szablonie repozytorium.

## Wywołanie

```text
python3 -I tools/verify/verify.py --level pre-commit   # kilka sekund: zmienione pliki, standard, gitleaks na indeksie
python3 -I tools/verify/verify.py --level pre-push     # do 60 s: testy dotknięte zmianą
python3 -I tools/verify/verify.py --level full         # przed scaleniem: etapy 1–6
python3 -I tools/verify/verify.py --level release      # pełna weryfikacja z audytem zależności (etap 7)
python3 -I tools/verify/verify.py --level full --post-status   # zgłasza status danaco/verification dla bieżącego commita
python3 -I tools/verify/verify.py --level full --only 5        # tylko wybrane etapy (nazwy albo numery)
```

Kody wyjścia: 0 zaliczone albo tryb `report`, 1 niepowodzenie w trybie `block`, 2 błąd wywołania albo konfiguracji. Opcja `--json` daje wynik
maszynowy. Status commita wymaga czystego drzewa roboczego i poziomu `full` albo `release` bez opcji `--only`.

## Etapy

| Etap | Treść | Programy |
|---|---|---|
| 1 | poprawność statyczna: martwy kod Pythona, cykle importów, białe znaki, shellcheck, commity oraz analiza głęboka (technika `deep`, niżej) | vulture, ruff, shellcheck |
| 2 | wszystkie testy jednostkowe i integracyjne z ustaleniem miejsca błędu (technika `tests`), współbieżność (`race`), `tests/run-all.sh` | pytest-xdist, vitest, go test, cargo test |
| 3 | jakość testów: pokrycie zmienionych linii, testy-wydmuszki (`hollow`), mutacje (`mutation`), testy niestabilne (`flaky`) | danaco-quality-check, mutmut, go-mutesting, cargo-mutants, własny mutator TypeScript |
| 4 | testy z losowymi danymi (Hypothesis, znacznik `property`), kontraktowe (katalog `contracts/`), Schemathesis wobec OpenAPI | pytest, schemathesis |
| 5 | konfigurowalność (`configurability.py`) | brak (biblioteka standardowa) |
| 6 | standard projektu (`tools/standard`) i gitleaks | gitleaks |
| 7 | audyt zależności z lokalnej bazy (tylko poziom `release`) | osv-scanner |

Poziomy: `pre-commit` obejmuje etap 1 (zmienione pliki), `hollow` zmienionych plików testów, 5 i 6; `pre-push` dodaje `deep` zmienionych plików i etap 2 w wersji dotkniętej zmianą;
`full` obejmuje etapy 1–6 z technikami `deep`, `tests`, `race`, `hollow` i `mutation` (mutacje plików zmienionych względem bazy; `--mutation-scope all` obejmuje całe repozytorium);
`release` dodaje `flaky` (testy niestabilne) i etap 7. Brak wymaganego programu to wynik `brak` (niesprawdzone): w trybie `block` poziomów `full` i `release` jest
niepowodzeniem, w pozostałych przypadkach ostrzeżeniem. Technika bez obsługi dla ekosystemu ma status `unsupported` i nigdy nie jest zaliczeniem.

## Techniki głębokiego wykrywania błędów

Ekosystemy (Python, TypeScript i JavaScript, Go, Rust, SQL) są rozpoznawane po plikach repozytorium. Każde ustalenie ma regułę, ścieżkę względem korzenia, wiersz,
kolumnę, wyjaśnienie, oczekiwaną wartość, a dla błędów dynamicznych polecenie odtworzenia i stos (pola `rule`, `path`, `line`, `column`, `message`, `expected`,
`fix_applied`, `reproduction`, `stack` w wyniku `--json`).

| Technika | Co wykrywa | Programy |
|---|---|---|
| `deep` | typy ścisłe i null (mypy strict, tsc strict z `noUncheckedIndexedAccess`), wzorce błędów (ruff z regułami bugbear, oxlint, go vet, staticcheck, clippy pedantic z `unwrap`, indeksowaniem i `unsafe`), możliwe dereferencje nil (nilaway), migracje PostgreSQL (squawk, sqlfluff) | ruff, mypy, tsc, oxlint, go, staticcheck, nilaway, cargo clippy, squawk, sqlfluff |
| `tests` | niezaliczone testy z miejscem: ostatnie ujęcie stosu w repozytorium albo wiersz asercji | pytest, vitest, go test, cargo test |
| `race` | wyścigi danych Go z miejscem odczytu i zapisu | go test -race |
| `hollow` | testy bez asercji, z asercją tautologiczną, z samą migawką, z pustym ciałem | analiza składni, wyrażenia regularne |
| `mutation` | przeżyłe mutanty z miejscem zmiany i treścią mutacji | mutmut, własny mutator TypeScript z `vitest related`, go-mutesting, cargo-mutants |
| `flaky` | testy o zmiennym wyniku w powtórzeniach (Python, `flaky_repeats`, domyślnie 3) | pytest |

Zależności składnika muszą być zainstalowane: moduły i typy, których tsc nie rozwiąże, dają wynik `brak` (niesprawdzone), a nie zaliczenie. Własny mutator TypeScript
zastępuje Stryker, który wymaga w projekcie vitest 4.1 i nie działa z natywnym kompilatorem TypeScript. Sprawdzenie skuteczności technik wykonuje korpus
wstrzykniętych błędów (`git/tests/verify_corpus` w repozytorium `danaco-code-mcp`): dla każdego błędu wariant `bug` musi dać ustalenie w wierszu znacznika `BUG`,
a wariant `fixed` nie może dać żadnego.

## Etap 5: konfigurowalność

Wartości zależne od środowiska leżą w zmiennych i konfiguracji, a nie w kodzie. Test wykrywa w kodzie (poza testami i modułem konfiguracji):

- `absolute-path`, `url`, `ip-address`, `host`, `port`: ścieżki bezwzględne, adresy URL, adresy IP, nazwa `localhost` i porty zapisane literałem;
- `account-name`: nazwy kont i baz zapisane literałem (`dbname`, `username`, `database`);
- `magic-number`: limity i czasy jako liczby (`timeout`, `ttl`, `interval`, `retries`, `limit`, `max_*`, `min_*`, `batch`, `workers`);
- `default-outside-config`: wartość domyślna zmiennej środowiska ustawiona poza modułem konfiguracji składnika;
- `variable-undocumented` i `variable-unused`: zmienna czytana w kodzie bez wiersza w `.env.example` i wiersz `.env.example` bez odczytu w kodzie.

Moduły konfiguracji składnika wskazuje pole `configurability.config_modules` (wzorce fnmatch; domyślnie `config.*`, `settings.*`, `config/*`,
`constants.*`). Zmienne spoza kodu (na przykład ustawiane przez platformę) wymienia `configurability.external_variables`.

## Wyjątki

Wyjątki leżą w `.github/verify-exceptions.tsv`: reguła (albo `*`), wzorzec ścieżki, fragment treści ustalenia (może być pusty) i
uzasadnienie. Wiersz bez uzasadnienia jest błędem weryfikacji.

## Konfiguracja

| Pole `.github/verify.json` | Znaczenie |
|---|---|
| `mode` | `report` (wynik bez blokady) albo `block` |
| `base` | gałąź bazowa porównania zmian (domyślnie `origin/main`) |
| `quality.coverage`, `quality.mutation` | progi etapu 3 w procentach (100 i 90) |
| `components` | lista składników `{"path", "stack"}`; bez niej składniki wykrywają pliki `pyproject.toml`, `requirements.txt`, `package.json`, `go.mod`, `Cargo.toml` |
| `contract` | katalogi kontraktów, plik OpenAPI i nazwa zmiennej środowiska z adresem działającej aplikacji dla Schemathesis |
| `step_timeout` | limit czasu jednego kroku w sekundach (1800) |

---

<!-- Copyright (c) @@YEAR@@ Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- Support: support@danaco-group.pl -->

## Etap 3: migracje, zależności, nazwy, nagłówki, kontrakty i właściwości

Każdy obszar leży w pakiecie `tools/verify/<obszar>/` i ma technikę o tej samej nazwie (na przykład `--only migrations`). Ustalenia mają regułę, plik, wiersz, wyjaśnienie po polsku i poprawkę; tryb `--fix` poprawia tylko to, co da się zmienić bez zgadywania.

| Obszar | Reguły | `--fix` | Zmienne środowiska |
|---|---|---|---|
| `migrations` | `migrations.up-failed`, `down-failed`, `down-incomplete`, `roundtrip-schema-differs`, `irreversible-unmarked`, `destructive-unmarked`, `checksum-mismatch`, `checksum-unlisted`, `checksum-orphan` | dopisuje brakujące sumy do `.github/migration-checksums.tsv` | `DANACO_CODE_MCP_VERIFY_MIGRATIONS_{USER,TIMEOUT,REQUIRE_DOWN,CHECKSUMS,IGNORE_TABLES,DATABASE}` |
| `dependencies` | `dependencies.undeclared`, `unused`, `duplicate`, `range-conflict`, `version-skew`, `lockfile-mismatch` | brak | `DANACO_CODE_MCP_VERIFY_DEPENDENCIES_{IGNORE,MAX_FILE_BYTES}` |
| `names` | `names.polish-member`, `names.polish-identifier` | zmienia nazwę pliku i odwołania | `DANACO_CODE_MCP_VERIFY_NAMES_{MEMBERS,TRANSLATIONS,EXCEPTIONS}` |
| `headers` | `headers.responsibility-generic`, `headers.version-date`, `headers.comment-language` | usuwa datę z pola Version | `DANACO_CODE_MCP_VERIFY_HEADERS_ALLOW_DATE` |
| `contracts` | `contracts.route-missing`, `route-undocumented`, `required-unhandled`, `version-mismatch`, `status-undeclared`, `ref-unresolved` | brak | `DANACO_CODE_MCP_VERIFY_CONTRACTS_{CHECK_STATUS,MAX_FILE_BYTES}` |
| `properties` | `properties.unexpected-exception`, `hang`, `return-type` (Python, Hypothesis) | brak | `DANACO_CODE_MCP_VERIFY_PROPERTIES_{MAX_EXAMPLES,CALL_SECONDS,FILE_TIMEOUT,MAX_FILES}` |
| konfigurowalność (`configurability.py`) | dodane `domain` i `size-literal` | brak | — |

Migracje wykonują się na tymczasowym PostgreSQL (initdb, pg_ctl na 127.0.0.1 i wolnym porcie, katalog usuwany po przebiegu). Programy zewnętrzne wywołuje jedna funkcja `migrations/programs.py:run_program`, punkt podmiany na dostawcę programów. Brak słownika nazw, biblioteki yaml albo pytest z Hypothesis daje ustalenie `environment.*` (niesprawdzone), nigdy zaliczenie. Cykle importów między modułami wykrywa grupa reguł `graph` (`import-cycle`). Testy właściwości dla TypeScript (fast-check), Rust (proptest) i Go (natywny fuzzing) zgłaszają `environment.properties-<ekosystem>`: harnessu jeszcze nie ma.

<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- Support: support@danaco-group.pl -->
