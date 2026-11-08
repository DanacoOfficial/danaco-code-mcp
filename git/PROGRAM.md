# Program git

Klucz: `git` · pakiet: `danaco_git` · tytuł: Danaco Git · obszar ustawień: `GIT` · status: propozycja, faza 1 (taksonomia C.11, lp 93–98).

## Narzędzia

| Nazwa w programie | Po build | Podgląd | Status |
|---|---|---|---|
| Git Status | `GitStatus` | D (`git`: gałąź, liczba zmian) | zbudowane |
| Git Diff | `GitDiff` | D (`git` z `diff_ref`) | zbudowane |
| Git Log | `GitLog` | D (`git`: liczba rewizji) | zbudowane |
| Git Show | `GitShow` | D (`git` z `diff_ref`) | zbudowane |
| Git Commit | `GitCommit` | D (`git` z `diff_ref` rewizji) | zbudowane — pod polityką R15 |
| Git Branch | `GitBranch` | D (`git`: gałąź bieżąca) | zbudowane — bez usuwania gałęzi |

## Polityka zapisów (R15, moduł `policy`)

- `GitCommit` wymaga dokładnie jednego z: `files` (jawna lista) albo `all=true`; komunikat zgodny z Conventional Commits; stopka `Co-Authored-By: Danaco Agent in Danaco Code CLI [danaco-agent-5-0] <support@danaco-group.pl>` jest dopisywana, gdy jej brak.
- Odmowa na gałęziach chronionych (`main`, `master`, `release/*`), dla plików z poświadczeniami (`.env`, `*.pem`, `*.key`, `id_rsa*`…) i ścieżek chronionych przez `mcp_guard.check_path`.
- Brak `--no-verify`, push, force, usuwania gałęzi i przepisywania historii. Haki repozytorium są wykonywane.

## Zmienne

| Zmienna | Znaczenie | Domyślnie |
|---|---|---|
| `DANACO_CODE_CLI_TOOLS_GIT_ENABLED` | włączenie programu | 1 |
| `DANACO_CODE_CLI_TOOLS_GIT_TIMEOUT_S` | limit czasu jednego polecenia git | 30 |
| `DANACO_CODE_CLI_TOOLS_GIT_PROTECTED_BRANCHES` | gałęzie chronione (wzorce rozdzielone przecinkami; pusta wartość wyłącza) | `main,master,release/*` |
| `DANACO_CODE_CLI_TOOLS_GIT_CONVENTIONAL_COMMITS` | wymóg Conventional Commits (0 wyłącza) | 1 |

## Testy

`PYTHONDONTWRITEBYTECODE=1 python3 -m pytest -q -p no:cacheprovider git/tests` (repozytoria tymczasowe w `$TMPDIR`).
