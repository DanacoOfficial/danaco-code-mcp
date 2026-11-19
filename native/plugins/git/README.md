# Plugin git — Repozytorium git

Stan, różnice, historia, gałęzie, przygotowanie i zapis rewizji, punkty kontrolne oraz przegląd zmian w repozytorium git.

| | |
|---|---|
| **Nazwa** | `git` |
| **Wersja** | 1.1.0 |
| **Zakres** | rodzina `Git` |
| **Programy** | `git` |
| **Licencja** | `LICENSE` |

## Narzędzia

| Narzędzie | Program | Polecenia | Opis krótki |
|---|---|---|---|
| `GitBranch` | `git` | `list`, `create`, `switch`, `delete`, `rename`, `worktree_add`, `worktree_list`, `trash_list`, `trash_purge` | — |
| `GitCheckpoint` | `git` | `create`, `list`, `compare`, `restore`, `delete` | — |
| `GitCommit` | `git` | — | — |
| `GitDiff` | `git` | — | — |
| `GitLog` | `git` | — | — |
| `GitReview` | `git` | — | — |
| `GitShow` | `git` | — | — |
| `GitStage` | `git` | `list`, `add`, `unstage`, `stash_push`, `stash_list`, `stash_apply`, `stash_drop`, `restore` | — |
| `GitStatus` | `git` | — | — |

Każde narzędzie ma katalog `tools/<Narzędzie>/` z plikami `tool.json`, `schema.json` i `SKILL.md`.

## Zmienne środowiska

Programy pluginu nie deklarują zmiennych w tabelach README.

Plik generowany poleceniem `bun core/scripts/plugins.ts`; zmiany wprowadza się w `plugin.source.json`, `tool.json` i `SKILL.md`.
