<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
<!-- -->
<!-- Module:           services/git/program.md -->
<!-- Responsibility:   Documents program.md. -->
<!-- Dependencies:     none -->
<!-- Author:           Danaco Official -->
<!-- Version:          1.0.0, 2026-12-05 -->
<!-- License:          see the LICENSE file or https://www.danaco-group.pl -->
# Program git

Klucz: `git` · pakiet: `danaco_git` · tytuł: Danaco Git · obszar ustawień: `GIT` · status: propozycja, faza odczytu (taksonomia nazw, sekcja „Program propozycji: Git”, narzędzia od Git Status do Git Branch).

## Narzędzia

| Nazwa w programie | Po build | Podgląd | Status |
|---|---|---|---|
| Git Status | `GitStatus` | Git i diff (`git`: gałąź, liczba zmian) | zbudowane |
| Git Diff | `GitDiff` | Git i diff (`git` z `diff_ref`) | zbudowane |
| Git Log | `GitLog` | Git i diff (`git`: liczba rewizji) | zbudowane |
| Git Show | `GitShow` | Git i diff (`git` z `diff_ref`) | zbudowane |
| Git Commit | `GitCommit` | Git i diff (`git` z `diff_ref` rewizji) | zbudowane — pod polityką zapisów w repozytorium |
| Git Branch | `GitBranch` | Git i diff (`git`: gałąź bieżąca) | zbudowane — bez usuwania gałęzi |
| Git Repository | `GitRepository` | Git i diff (`git`: katalog projektu) | zbudowane — narzędzie globalne, parametry podaje wywołujący |

## Polityka zapisów w repozytorium (moduł `policy`)

- `GitCommit` wymaga dokładnie jednego z: `files` (jawna lista) albo `all=true`; komunikat zgodny z Conventional Commits; stopka `Co-Authored-By: Danaco Agent in Danaco Code CLI [danaco-agent-5-0] <support@danaco-group.pl>` jest dopisywana, gdy jej brak.
- Odmowa na gałęziach chronionych (`main`, `master`, `release/*`), dla plików z poświadczeniami (`.env`, `*.pem`, `*.key`, `id_rsa*`…) i ścieżek chronionych przez `mcp_guard.check_path`.
- Katalog w `files` jest rozwijany, a każdy plik w indeksie przechodzi kontrolę (nazwy bez rozróżniania wielkości liter, `mcp_guard.is_protected`); po odmowie albo błędzie indeks wraca do stanu sprzed wywołania.
- Odmowa przy odłączonym HEAD, w trakcie rebase/cherry-pick/revert i przy niescalonych konfliktach (`ls-files --unmerged`).
- Brak `--no-verify`, push, force, usuwania gałęzi i przepisywania historii. Haki repozytorium są wykonywane; limit czasu kończy grupę procesów git i zdejmuje `index.lock` utworzony przez wywołanie.

## Zakładanie projektu (GitRepository)

- Parametry wymagane: `name`, `parent_directory` (ścieżka bezwzględna), `owner`, `description`, `profile`. Kod nie zawiera ścieżek hosta ani wartości domyślnych na nie wskazujących; kroki zależne od serwera są opcjonalne i działają wyłącznie przy jawnych parametrach (`account_directories`, `directory_mode`, `catalog`, `token_file`).
- Lokalnie: drzewo `<parent_directory>/<name>` (`README.md`, `repository/main/`, `repository/worktree/`), szablon z `danaco_git/templates` według profilu, nagłówki i stopki plików, banery jasny i ciemny (`rsvg-convert`, czcionki dołączone do programu), jeden commit z podpisem DCO i stopką autorstwa, `core.hooksPath=.githooks`.
- GitHub (`gh`): repozytorium, ustawienia scalania, tematy, właściwości organizacji istniejące w schemacie, 12 etykiet, konfiguracja bezpieczeństwa organizacji domyślna dla widoczności repozytorium, a na koncie osobistym i w organizacji bez niej te same funkcje przez API repozytorium (alerty i aktualizacje zabezpieczeń Dependabot; w repozytorium publicznym także skanowanie sekretów z push protection i prywatne zgłaszanie podatności; bez CodeQL; stan faktyczny i różnice od standardu w wyniku), wyłączone GitHub Actions (stan sprawdzany po zmianie), zestaw reguł bez wymaganych statusów commitów: „Kolejka scalania” w organizacji (kolejka scalania merge commit; zakaz usunięcia i force-push tylko wtedy, gdy nie daje go zestaw organizacji ani przedsiębiorstwa) albo „Ochrona gałęzi domyślnej” na koncie osobistym (zakaz usunięcia i force-push; kolejka scalania istnieje tylko w organizacji), push gałęzi `main`. Po stronie GitHub nie wykonuje się żaden test ani analiza; testy i kontrole działają wyłącznie lokalnie. Zakładanie wymaga zakresu tokenu `repo`; źródłem tokenu jest konto `gh`, a przy braku zakresu plik z `GH_TOKEN` podany w `token_file`.
- Wpis w katalogu projektów (opcjonalny `catalog`): gałąź i PR bez scalania w repozytorium wskazanym przez wywołującego.
- `dry_run` zwraca plan i listę plików bez zmian. Po błędzie narzędzie cofa katalog, repozytorium GitHub i PR utworzone w tym wywołaniu (`keep_on_failure` wyłącza cofanie).
- Kody błędów: `invalid_argument`, `exists`, `not_found`, `permission`, `unavailable`, `protected_path`, `internal`.
- Polecenie `danaco-git-repository` (launcher `services/git/bin/danaco-git-repository`, moduł `danaco_git.repository_cli`) wykonuje ten sam przebieg z wiersza poleceń: opcja ma nazwę pola narzędzia z myślnikami (`--parent-directory`), pola listowe mają opcje powtarzalne (`--topic`, `--code-owner`, `--account-directory`), `--property KLUCZ=WARTOŚĆ` ustawia `custom_properties`, `--catalog PLIK` i `--arguments PLIK` (obiekt parametrów; `-` czyta standardowe wejście) czytają JSON, `--json` zwraca wynik narzędzia jako JSON. Kody wyjścia: 0 projekt założony albo plan, 1 błąd przebiegu z kodem rdzenia na stderr, 2 błąd wywołania albo parametrów.
- Dane szablonu: `danaco_git/templates` (`manifest.tsv`, `repository/`, `project/`, `labels.tsv`, `assets/`, `fonts/`). Katalog testów szablonu nazywa się `test-suite`, bo wdrożenie pomija katalogi o nazwie `tests`; w repozytorium projektu plik trafia do `tests/`. Kopią szablonu na GitHub jest `DanacoOfficial/danaco-repository-template`.

## Warstwa 1 kontroli standardu projektu

Szablon repozytorium zawiera kontrolę zgodności ze standardem projektu Danaco: `tools/standard/check-project-standard.py` (tylko biblioteka standardowa Pythona, bez sieci, tylko `git ls-files` i drzewo robocze), `tools/standard/polish-members.txt` (wykaz członów polskich), `.github/project-standard.json` (profil, `mode` report albo block, `host_independent`, `root_allow`, `case_exempt`), `.github/standard-exceptions.tsv` (wyjątki z uzasadnieniem w każdym wierszu) i testy `tests/standard`. Reguły: `layout.required`, `layout.root-entries`, `layout.nesting`, `naming.language`, `naming.case`, `transient.extension`, `transient.name`, `docs.phase-document`, `scripts.unreferenced`, `worktree.untracked`, `host.paths`. Punkty egzekwowania: hak `pre-commit` (`--staged`, podzbiór), hak `pre-push` i pełna weryfikacja lokalna (`--full`), test układu `tests/repository/test-layout.sh`. Narzędzie `GitRepository` zakłada warstwę 1 w każdym projekcie (parametry `standard_mode` i `host_independent`); kontrola serwerowa `project.layer1-copy` (program danaco-standards-monitor) porównuje kopię z tym wzorcem. Opis reguł: `templates/repository/tools/standard/README.md`.

## Odczyt i ochrona treści

- Odczyt uruchamia git z `core.fsmonitor=false`, `core.hooksPath=/dev/null`, zerowanymi poleceniami `filter.*.clean/smudge/process`, `--no-ext-diff`, `--no-textconv`, `GIT_CONFIG_NOSYSTEM=1`.
- `GitDiff` i `GitShow` wykluczają pathspec-iem `:(exclude,literal)` pliki chronione (`mcp_guard.is_protected`), wyłączają wykrywanie zmian nazw i odrzucają rewizje z dwukropkiem oraz obiekty niebędące rewizją. Wynik przechodzi przez `mask_result`.

## Zmienne

| Zmienna | Znaczenie | Domyślnie |
|---|---|---|
| `DANACO_CODE_MCP_GIT_ENABLED` | włączenie programu | 1 |
| `DANACO_CODE_MCP_GIT_TIMEOUT_S` | limit czasu jednego polecenia git | 30 |
| `DANACO_CODE_MCP_GIT_PROTECTED_BRANCHES` | gałęzie chronione (wzorce rozdzielone przecinkami; pusta wartość wyłącza) | `main,master,release/*` |
| `DANACO_CODE_MCP_GIT_CONVENTIONAL_COMMITS` | wymóg Conventional Commits (0 wyłącza) | 1 |

## Testy

`PYTHONDONTWRITEBYTECODE=1 python3 -m pytest -q -p no:cacheprovider git/tests` (repozytoria tymczasowe w `$TMPDIR`).

<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- Support: support@danaco-group.pl -->
