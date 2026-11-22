<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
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

## Polityka zapisów w repozytorium (moduł `policy`)

- `GitCommit` wymaga dokładnie jednego z: `files` (jawna lista) albo `all=true`; komunikat zgodny z Conventional Commits; stopka `Co-Authored-By: Danaco Agent in Danaco Code CLI [danaco-agent-5-0] <support@danaco-group.pl>` jest dopisywana, gdy jej brak.
- Odmowa na gałęziach chronionych (`main`, `master`, `release/*`), dla plików z poświadczeniami (`.env`, `*.pem`, `*.key`, `id_rsa*`…) i ścieżek chronionych przez `mcp_guard.check_path`.
- Katalog w `files` jest rozwijany, a każdy plik w indeksie przechodzi kontrolę (nazwy bez rozróżniania wielkości liter, `mcp_guard.is_protected`); po odmowie albo błędzie indeks wraca do stanu sprzed wywołania.
- Odmowa przy odłączonym HEAD, w trakcie rebase/cherry-pick/revert i przy niescalonych konfliktach (`ls-files --unmerged`).
- Brak `--no-verify`, push, force, usuwania gałęzi i przepisywania historii. Haki repozytorium są wykonywane; limit czasu kończy grupę procesów git i zdejmuje `index.lock` utworzony przez wywołanie.

## Odczyt i ochrona treści

- Odczyt uruchamia git z `core.fsmonitor=false`, `core.hooksPath=/dev/null`, zerowanymi poleceniami `filter.*.clean/smudge/process`, `--no-ext-diff`, `--no-textconv`, `GIT_CONFIG_NOSYSTEM=1`.
- `GitDiff` i `GitShow` wykluczają pathspec-iem `:(exclude,literal)` pliki chronione (`mcp_guard.is_protected`), wyłączają wykrywanie zmian nazw i odrzucają rewizje z dwukropkiem oraz obiekty niebędące rewizją. Wynik przechodzi przez `mask_result`.

## Zmienne

| Zmienna | Znaczenie | Domyślnie |
|---|---|---|
| `DANACO_CODE_CLI_TOOLS_GIT_ENABLED` | włączenie programu | 1 |
| `DANACO_TOOLS_GIT_TIMEOUT_S` | limit czasu jednego polecenia git | 30 |
| `DANACO_TOOLS_GIT_PROTECTED_BRANCHES` | gałęzie chronione (wzorce rozdzielone przecinkami; pusta wartość wyłącza) | `main,master,release/*` |
| `DANACO_TOOLS_GIT_CONVENTIONAL_COMMITS` | wymóg Conventional Commits (0 wyłącza) | 1 |

## Testy

`PYTHONDONTWRITEBYTECODE=1 python3 -m pytest -q -p no:cacheprovider git/tests` (repozytoria tymczasowe w `$TMPDIR`).
