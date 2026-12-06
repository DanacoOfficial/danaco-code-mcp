<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
<!-- -->
<!-- Module:           services/verify/plugin-interface.md -->
<!-- Responsibility:   Documents plugin-interface.md. -->
<!-- Dependencies:     none -->
<!-- Author:           Danaco Official -->
<!-- Version:          1.0.0, 2026-12-05 -->
<!-- License:          see the LICENSE file or https://www.danaco-group.pl -->

# Interfejs wtyczek silnika weryfikacji (danaco_verify 1.0.0)

Dokument opisuje, jak dodać obszar kontroli do silnika weryfikacji w repozytorium danaco-code-mcp. Silnik jest jedną biblioteką Pythona (`danaco_verify`), z której korzystają narzędzie MCP `ProjectVerify`, polecenie `danaco-project-verify` i szablon repozytorium. Logiki nie kopiuje się w dwóch miejscach.

## 1. Położenie

| Element | Układ bieżący (origin/main) | Układ docelowy (gałąź refactor/repository-layout agenta #12) |
|---|---|---|
| silnik | `verify/danaco_verify/` | `services/verify/src/danaco_verify/` |
| testy silnika | `verify/tests/` | `services/verify/tests/` |
| narzędzie MCP | `git/danaco_git/verify_tool.py` | `services/git/src/danaco_git/verify_tool.py` |
| test narzędzia | `git/tests/test_project_verify_tool.py` | `services/git/tests/test_project_verify_tool.py` |
| korpus obszarów | `verify/danaco_verify/corpus/<obszar>/<przypadek>/` | `services/verify/src/danaco_verify/corpus/<obszar>/<przypadek>/` |

Ścieżkę docelową potwierdza agent #12; przeniesienie nie zmienia importów (`import danaco_verify`). Narzędzie `verify_tool.py` dodaje katalog silnika do `sys.path` względem własnego położenia; po ustaleniu układu #12 zastępuje to wpisem w budowie serwera.

Kod silnika nie zawiera ścieżek serwera (`/danaco-nexus`, `/etc/danaco`, katalogów kont); pilnuje tego test `test_the_engine_code_has_no_host_paths`.

## 2. Obszar (moduł wtyczki)

Obszar to klasa dziedzicząca po `danaco_verify.Area`, zarejestrowana dekoratorem `@register`. Moduł leży w `danaco_verify/areas/<nazwa>.py` i rejestruje się przy imporcie; wszystkie moduły tego pakietu są importowane automatycznie. Wtyczka zewnętrzna to dowolny moduł Pythona wskazany zmienną `DANACO_CODE_MCP_VERIFY_PLUGINS`.

Pola klasy:

| Pole | Znaczenie | Domyślnie |
|---|---|---|
| `id` | identyfikator (małe litery, myślniki), unikalny; niepusty | brak (wymagane) |
| `title` | tytuł w raportach, po polsku | brak (wymagane) |
| `scopes` | zakresy, w których obszar działa: `staged`, `changed`, `full`, `release`; obszar zakresu `staged` działa także w `changed` (`Area.runs_in`) | `("full", "release")` |
| `ecosystems` | ekosystemy obsługiwane (opis, nie ogranicza) | `()` |
| `programs` | programy zewnętrzne używane przez obszar (opis w wykazie obszarów) | `()` |
| `fixable` | czy obszar potrafi zapisać poprawki w trybie `fix` | `False` |

Metody:

- `analyze(self, ctx: AreaContext) -> list[Finding]` — zwraca ustalenia; to jedyna metoda wymagana. Silnik owija wynik w krok ze statusem i czasem.
- `run(self, ctx) -> list[AreaResult]` — nadpisuje się tylko wtedy, gdy obszar chce zwrócić kilka kroków (na przykład po jednym na ekosystem). Domyślna implementacja:
  - `ProgramMissing` daje krok `missing` z instrukcją (błąd, nie pominięcie);
  - `ProviderError` daje krok `fail`;
  - ustalenia środowiskowe (reguła zaczyna się od `environment.`) bez innych dają krok `missing` („niesprawdzone”);
  - ustalenia z `fix_applied=False` dają `fail`; same poprawione dają `ok`.

### Kontekst `AreaContext`

| Element | Opis |
|---|---|
| `root` | korzeń repozytorium (ścieżka bezwzględna) |
| `scope`, `mode` | zakres i tryb (`check` albo `fix`); `ctx.fix` to `mode == "fix"` |
| `files` | pliki zakresu (względne): indeks w `staged`, pliki zmienione względem gałęzi bazowej i nowe w `changed`, wszystkie śledzone i nowe nieignorowane w `full` i `release`; `ctx.limited` jest prawdą w `staged` i `changed` |
| `all_files` | wszystkie pliki repozytorium niezależnie od zakresu (do reguł globalnych: graf importów, powielenia) |
| `config`, `area_config(id)` | zawartość `.github/verify.json`; konfiguracja obszaru to sekcja `areas.<id>` |
| `settings` | `Settings` ze zmiennych `DANACO_CODE_MCP_VERIFY_*` |
| `workdir` | katalog roboczy przebiegu, usuwany po przebiegu; tu piszą programy zewnętrzne (cache, wyniki) |
| `read(path)`, `path(rel)`, `select(*sufiksy)` | odczyt UTF-8, ścieżka bezwzględna, filtr plików zakresu po rozszerzeniu |
| `git(*argumenty)` | wyjście polecenia git w korzeniu (bez zmiennych `GIT_*` z hooków) |
| `run_program(nazwa, argumenty, cwd=, extra=, env=, stdin=, timeout=, files=)` | uruchomienie programu zewnętrznego przez dostawcę (sekcja 4); zwraca `RunResult(code, stdout, stderr, files, source)` |

### Ustalenie `Finding`

Pola: `rule`, `path` (względem korzenia), `line`, `column` (od 1), `message` (wyjaśnienie po polsku), `expected` (oczekiwana wartość albo poprawka), `area`, `ecosystem`, `fix_applied`, `reproduction`, `stack`. Wiersz i kolumna są dokładne: kontrole bez miejsca (katalog, plik w całości) podają `line=1`, `column=1`. W trybie `fix` obszar zapisuje poprawkę i zwraca to samo ustalenie z `fix_applied=True`; kolejny przebieg w trybie `fix` nie zwraca go ponownie (poprawka idempotentna). Tryb `check` nie zmienia żadnego pliku.

Reguła ma postać `<grupa>.<nazwa>` (`conflict.marker`, `structure.file-length`). Ustalenia środowiskowe (`environment.<nazwa>`: brak zależności projektu, na przykład `node_modules`) nie są błędem projektu i dają status `missing`, nigdy `ok`.

Pozostałe elementy: `AreaResult(area, name, status, seconds, detail, findings)` ze statusami `ok`, `fail`, `missing`, `unsupported`, `skipped`; `Report` (`passed`, `summary()`, `to_dict()`, `render(fmt)`).

### Wzór

`danaco_verify/areas/conflicts.py` jest kompletnym wzorem: rejestracja, ustalenia z miejscem, korpus w `danaco_verify/corpus/conflicts/`.

```python
from danaco_verify.area import Area, AreaContext
from danaco_verify.finding import Finding
from danaco_verify.registry import register

@register
class Moj(Area):
    id = "moj-obszar"
    title = "mój obszar"
    scopes = ("staged", "full", "release")

    def analyze(self, ctx: AreaContext) -> list[Finding]:
        found = []
        for name in ctx.select(".py"):
            for number, line in enumerate(ctx.read(name).splitlines(), 1):
                if "XXX" in line:
                    found.append(Finding("moj.znacznik", name, number, line.index("XXX") + 1, "znacznik XXX w kodzie", "usuń znacznik"))
        return found
```

## 3. Konfiguracja

Wyłącznie zmienne środowiska `DANACO_CODE_MCP_VERIFY_<NAZWA>`, czytane w jednym module (`settings.py`) z typem, wartością domyślną i walidacją; niepoprawna wartość to `SettingsError` z nazwą zmiennej. Obszar nie czyta `os.environ` sam; potrzebne mu ustawienie dodaje do `settings.py` i do tabeli poniżej.

| Zmienna | Znaczenie | Domyślnie |
|---|---|---|
| `DANACO_CODE_MCP_VERIFY_PROGRAMS_DIR` | katalogi z programami (separator ścieżek systemu), przed PATH | brak |
| `DANACO_CODE_MCP_VERIFY_REMOTE_URL` | adres HTTPS serwera MCP Danaco dostarczającego programy | brak (tylko źródło lokalne) |
| `DANACO_CODE_MCP_VERIFY_REMOTE_TOKEN_FILE` | bezwzględna ścieżka pliku z tokenem (wymagana z adresem); wartość tokenu nie trafia do wyników | brak |
| `DANACO_CODE_MCP_VERIFY_REMOTE_TOOL` | nazwa narzędzia serwera uruchamiającego programy | `ProgramsRun` |
| `DANACO_CODE_MCP_VERIFY_REMOTE_TIMEOUT` | limit jednego wywołania zdalnego, sekundy (5..86400) | 900 |
| `DANACO_CODE_MCP_VERIFY_STEP_TIMEOUT` | limit jednego programu lokalnego, sekundy (5..86400) | 900 |
| `DANACO_CODE_MCP_VERIFY_PLUGINS` | moduły z dodatkowymi obszarami, po przecinku | brak |
| `DANACO_CODE_MCP_VERIFY_WORKDIR` | katalog nadrzędny katalogów roboczych | katalog tymczasowy systemu |
| `DANACO_CODE_MCP_VERIFY_BASE` | gałąź bazowa porównań zmian | `origin/main` |

Konfiguracja repozytorium (progi, wyjątki, ustawienia obszaru) leży w `.github/verify.json`, sekcja `areas.<id>`.

## 4. Dostawca programów

Programy zewnętrzne (lintery, analizatory, PostgreSQL, przeglądarka, programy SEO) obszar uruchamia wyłącznie przez `ctx.run_program`. Kolejność źródeł:

1. lokalnie: katalogi z `PROGRAMS_DIR`, potem PATH; `extra` dodaje katalogi projektu (na przykład `node_modules/.bin`, `.venv/bin`);
2. zdalnie, gdy skonfigurowano `REMOTE_URL`: serwer MCP Danaco po HTTPS (sesja `initialize`, potem `tools/call`), narzędzie z `REMOTE_TOOL`; silnik wysyła pliki wejściowe (`files={ścieżka: bajty}`, base64), program, argumenty i limit czasu, a odbiera `exit_code`, `stdout`, `stderr` i pliki wynikowe. Program znaleziony lokalnie nigdy nie idzie na serwer zdalny.

Brak programu w obu źródłach to `ProgramMissing` z instrukcją (co zainstalować, które zmienne ustawić) i krok `missing`: błąd, nie pominięcie. Postać argumentów i wyniku narzędzia zdalnego jest zebrana w dwóch metodach (`RemoteProvider.remote_arguments` i `remote_result`); schemat `ProgramsRun` po stronie serwera wymaga potwierdzenia na żywym serwerze (w testach jest podstawiony zastępnik połączenia).

Obszar, który potrzebuje całych plików projektu na hoście zdalnym, przekazuje je w `files`; obszar zależny od zasobów hosta (baza PostgreSQL na gnieździe, przeglądarka) deklaruje to w opisie i używa programu zdalnego.

## 5. Korpus

Każdy obszar ma korpus wstrzykniętych błędów: `danaco_verify/corpus/<obszar>/<przypadek>/{case.json, bug/, fixed/}`. Test `tests/test_corpus.py` uruchamia wszystkie przypadki silnikiem.

`case.json`:

| Pole | Znaczenie | Domyślnie |
|---|---|---|
| `area` | identyfikator obszaru | nazwa katalogu nadrzędnego |
| `expect` | lista `{ "rule": prefiks reguły, "path": plik, "line": wiersz }`; `line` opcjonalne | wymagane |
| `config` | sekcja `areas.<id>` konfiguracji repozytorium dla przypadku | `{}` |
| `scope` | zakres przebiegu | `full` |

Wariant `bug` musi dać ustalenie reguły w pliku i w wierszu ze znacznikiem `BUG` (albo w wierszu `line`); wariant `fixed` nie może dać żadnego ustalenia. Brak programu daje pominięcie z napisem „niesprawdzone”, nigdy zaliczenie. Obszar bez korpusu nie jest przyjmowany.

## 6. Narzędzie MCP i polecenie

`mcp__Danaco__ProjectVerify` (grupa narzędzi git; rodzina nazw `Project` dopisana do słownika rodzin w `core/danaco_core/naming.py`): `path`, `mode` (`check`, `fix`), `scope` (`staged`, `changed`, `full`, `release`), `areas` (lista; `["list"]` zwraca wykaz), `format` (`text`, `json`). Wynik: `passed`, `findings_total`, `fixed_total`, `by_rule`, `results[]` z ustaleniami (`rule`, `path`, `line`, `column`, `message`, `expected`, `fix_applied`).

`danaco-project-verify [--root|--path P] [--level pre-commit|pre-push|full|release | --scope staged|changed|full|release] [--only a,b] [--areas a,b] [--mode check|fix|report|block] [--fix|--check] [--base B] [--mutation-scope changed|all] [--format text|json] [--json] [--post-status] [--target-url U] [--list-areas] [--version]`; kody wyjścia: 0 zaliczone albo tryb `report`, 1 niezaliczone, 2 błąd wywołania, konfiguracji albo zgłoszenia statusu. Brak programu jest niepowodzeniem tylko w trybie `block` zakresów `full` i `release`. Uruchomienie bez instalacji: `python3 -m danaco_verify` z katalogu `services/verify/src` albo uruchamiacz `services/verify/bin/danaco-project-verify`.

## 7. Przepinanie modułów etapów 2–5

1. Moduł technik (`detect_*.py`, `rules_*.py`) staje się obszarem albo kilkoma obszarami w `danaco_verify/areas/` (jeden obszar na rodzinę kontroli: `static-deep`, `tests`, `race`, `hollow`, `mutation`, `flaky`, `rules`, `config`, `standard`, `secrets`).
2. `run_tool` i `local_program` z `findings.py` zastępuje `ctx.run_program`; `ToolMissing` zastępuje `ProgramMissing`; `Finding.technique` to `Finding.area`.
3. Przypadki korpusu przenosi się do `danaco_verify/corpus/<obszar>/` w układzie z sekcji 5 (`bug/`, `fixed/` bez zmian).
4. Testy modułu przenosi się do `verify/tests/` i używa `support.Repository`.
5. Szablon repozytorium (`tools/verify/`, `tools/standard/`) staje się cienkim uruchamiaczem silnika albo jego dołączoną wersją z numerem; do czasu ustalenia układu przez #12 stary `verify.py` pozostaje bez nowych funkcji.

## 8. Testy

`cd verify/tests && python3 -B -m unittest discover -s . -p 'test_*.py'` (silnik, bez narzędzi zewnętrznych) i `python3 -m pytest git/tests/test_project_verify_tool.py` (narzędzie MCP). Stan: 31 testów silnika i 3 testy narzędzia zaliczone.

## 9. Obszary wbudowane (stan po przepięciu etapu 2)

| Obszar | Zakresy | Opis | Poprawki |
|---|---|---|---|
| `conflicts` | staged, full, release | znaczniki konfliktu scalania, pliki pozostawione przez narzędzia scalania, wpisy niescalone | nie |
| `static-deep` | staged, full, release | analiza statyczna głęboka: ruff i mypy (Python), tsc i oxlint (TypeScript, JavaScript), go vet, staticcheck i nilaway (Go), clippy (Rust), squawk i sqlfluff (SQL) | tak (ruff, tryb fix) |
| `tests` | full, release | testy projektu z miejscem niezaliczonej asercji albo wyjątku w kodzie źródłowym; brak testów to ustalenie środowiskowe | nie |
| `race` | full, release | wyścigi danych (Go z detektorem wyścigów) | nie |
| `hollow` | staged, full, release | testy bez asercji, tautologie, testy tylko ze snapshotem | nie |
| `mutation` | full, release | przeżywające mutanty; w full pliki zmienione względem bazy, w release całe repozytorium (albo `mutation_scope: all` w sekcji obszaru) | nie |
| `flaky` | release | testy niestabilne (powtarzane uruchomienia) | nie |
| `rules-length`, `rules-versions`, `rules-comments` | staged, full, release | długość pliku i funkcji, złożoność cyklomatyczna; wersje nagłówków z jednego źródła; komentarze formalne | wersje nagłówków |
| `rules-duplicates`, `rules-directories`, `rules-graph`, `rules-documentation` | full, release | powielony kod; głębokość i katalogi przejściowe; cykle importów i kierunki zależności; aktualność dokumentacji | nie |
| `config` | staged, full, release | wartości środowiska w kodzie, zmienne `DANACO_<PROJEKT>_<NAZWA>` (przedrostek, odczyt tylko w module konfiguracji, opis w `.env.example`) | nie |
| `standard` | staged, full, release | warstwa 1 standardu projektu: skrypt `tools/standard/check-project-standard.py` repozytorium (TSV: reguła, ścieżka, wiersz, opis, poprawka) | nie |
| `secrets` | staged, full, release | gitleaks; w wyniku plik, wiersz i reguła, nigdy wartość | nie |
| `audit` | release | osv-scanner offline | nie |
| `migrations` | full, release | migracje SQL: kierunek down, operacje destrukcyjne, sumy kontrolne (statycznie) oraz zastosowanie, powrót i ponowne zastosowanie na tymczasowym klastrze PostgreSQL (programy initdb, pg_ctl, psql z dostawcy) | sumy kontrolne |
| `dependencies` | full, release | zależności Python, npm, Go, Rust, NuGet i Gradle: przypięcie wersji, plik blokady, zgodność z manifestem (obszar całego repozytorium) | nie |
| `names` | staged, full, release | nazwy plików, katalogów i identyfikatorów względem słownika członów polskich; propozycja zmiany nazwy (zmienne `DANACO_CODE_MCP_VERIFY_NAMES_*`) | zmiana nazwy |
| `headers` | staged, full, release | nagłówki: konkretne pola Responsibility i Dependencies, data w polu Version, język komentarzy | nie |

Moduły wykrywania (`detect_*.py`, `rules_*.py`, `jsmutate.py`, `configurability.py`) leżą w `danaco_verify/techniques/`. Adapter `techniques/compat.py` dostarcza im ustalenie silnika, `need`, `run_tool`, `local_program` i `relative` oraz kieruje uruchomienia przez dostawcę programów bieżącego przebiegu: program lokalny działa lokalnie, a gdy go nie ma i skonfigurowano serwer zdalny, uruchomienie idzie na serwer razem z plikami śledzonymi repozytorium (limit 64 MiB; przekroczenie to błąd z opisem).

Korpus etapu 2 (51 przypadków) leży w `danaco_verify/corpus/<obszar>/<ekosystem>-<przypadek>/`; stary katalog `git/tests/verify_corpus` i test `git/tests/test_verify_corpus.py` zostały usunięte, a korpus uruchamia `verify/tests/test_corpus.py`. Pliki korpusu są danymi testowymi z celowymi błędami: w repozytorium muszą być objęte `header_exempt` (wzorzec `**/corpus/**`).

## 10. Braki

- Szablon repozytorium (`tools/verify/*`, `tools/standard/*`) nadal zawiera własną kopię modułów etapu 2; zamiana na cienki uruchamiacz silnika albo dołączoną wersję z numerem wymaga zmiany `repository_scaffold` i czeka na układ #12.
- Schemat narzędzia zdalnego (`ProgramsRun`) po stronie serwera jest niepotwierdzony; sprawdza go test z zastępnikiem połączenia.
- Obszary dalszych patchów #14 (dane losowe, kontrakty, zestawy Python i TypeScript, SEO, runtime w przeglądarce, projekt graficzny, platformy) są przepinane po ich dostarczeniu tą samą drogą: moduł do `danaco_verify/techniques/`, importy przez adapter `compat`, obszar w `areas/techniques.py`, testy do `verify/tests/`.

<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- Support: support@danaco-group.pl -->
