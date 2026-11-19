<!-- Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official -->
# Program Git (`native/git`)

Natywne narzędzia git dla Danaco Code CLI: sześć odpowiedników narzędzi MCP z katalogu `/danaco-nexus/danaco-projects/danaco-code-mcp/git` oraz trzy narzędzia nowe. Każde wywołanie działa w tle przez wykonawcę rdzenia, wynik jest doręczany zdarzeniem i ucinany domyślnie do 1000 znaków (`max_chars`), a pełna treść trafia do `$DANACO_SESSION/native/results/work-N.txt`. Manifest: `/danaco-nexus/danaco-projects/danaco-code-mcp/native/git/PROGRAM.md`.

## Narzędzia i parametry

Parametry wspólne: `repo` (katalog w repozytorium, domyślnie katalog roboczy), `verbosity` (`quiet`, `normal`, `verbose`), `format` (`text`, `json`); narzędzia odczytu także `fields` (pola danych przy `format=json`).

| Narzędzie | Parametry | Wynik |
|---|---|---|
| `GitStatus` | `repos`, `untracked` (`normal`, `all`, `no`), `limit`, `stat` | `work ↑1 ↓0 [chroniona] [merge w toku] \| indeks 2 \| robocze 1 \| nieśledzone 1 \| konflikty 0`, potem pliki pogrupowane według katalogu |
| `GitDiff` | `paths`, `staged`, `base`, `target`, `stat`, `context`, `function_context`, `symbol`, `word_diff`, `ignore_whitespace`, `ignore_moved` | wiersz sumy, zestawienie plików, fragmenty bez nagłówków git |
| `GitLog` | `paths`, `range`, `author`, `since`, `until`, `grep`, `pickaxe`, `regex`, `follow`, `stat`, `group_by` (`type`, `author`, `day`), `max_count`, `skip` | `skrót data temat (autor)`; ostatni wiersz `dalej: skip=N`, gdy jest kolejna strona |
| `GitShow` | `paths`, `rev`, `revs`, `file`, `offset`, `limit`, `stat`, `context` | metadane w dwóch wierszach, treść komunikatu, zwięzła różnica; z `file` treść pliku w rewizji |
| `GitBranch` | `action`: `list`, `create`, `switch`, `delete`, `rename`, `worktree_add`, `worktree_list`; `name`, `new_name`, `start_point`, `switch`, `checkpoint`, `path`, `plan_id`, `intended` | wiersz potwierdzenia albo wykaz |
| `GitCommit` | `message`, `files`, `all`, `amend`, `signoff`, `plan_id`, `intended` | `a1b2c3d feat(x): temat \| pliki 3 +40 -12 \| gałąź` |
| `GitCheckpoint` | `action`: `create`, `list`, `compare`, `restore`; `label`, `limit`, `checkpoint_id`, `against`, `stat`, `context`, `paths`, `plan_id` | `cp-3 a1b2c3d etykieta \| względem HEAD: pliki 2 +5 -1` |
| `GitStage` | `action`: `list`, `add`, `unstage`, `stash_push`, `stash_list`, `stash_apply`, `restore`; `paths`, `hunks`, `staged`, `message`, `include_untracked`, `stash`, `plan_id` | wykaz fragmentów `plik#numer:odcisk` albo wiersz potwierdzenia ze stanem indeksu |
| `GitReview` | `paths`, `scope` (`all`, `staged`, `working`), `base`, `target`, `message`, `write_scope`, `checks` | werdykt `BLOKADA`, `UWAGI` albo `CZYSTO`, potem znaleziska `B plik:wiersz rodzaj: opis` |

## Zasady bezpieczeństwa

- Odczyt nie wykonuje kodu z repozytorium: haki, monitor plików, zewnętrzne programy różnic i sterowniki filtrów z konfiguracji repozytorium są wyłączone; git działa bez powłoki, z limitem czasu.
- Zapis jest odrzucany na gałęziach chronionych (`main`, `master`, `release/*`), przy odłączonym HEAD, w trakcie rebase, merge, cherry-pick, revert i bisect oraz przy niescalonych konfliktach.
- Pliki z poświadczeniami (`.env`, `*.pem`, `*.key`, klucze `id_*`, `credentials*`, `secrets.*`) i ścieżki chronione strażnicą nie trafiają do rewizji, indeksu, schowka ani punktu kontrolnego; w różnicach są pomijane z licznikiem `ukryte polityką`.
- Dwa kroki: `GitCommit all=true`, `GitBranch action=delete`, `GitCheckpoint action=restore` i `GitStage action=restore` najpierw zwracają plan (`plan-N`, wykaz plików, próbka różnic), a wykonują po wywołaniu z `plan_id`. Plan traci ważność po zmianie plików albo stanu repozytorium (`ERR plan_stale`).
- Alarm przed wykonaniem (`!!! ALARM`): sekret, plik poza zakresem zapisu albo znacznik konfliktu w rewizji, przełączenie gałęzi przy niezapisanych zmianach, usunięcie gałęzi niescalonej. Kontynuacja wymaga parametru `intended` z elementami wymienionymi w alarmie.
- Nic nie ginie: przywrócenie punktu kontrolnego i odrzucenie zmian roboczych zapisują wcześniej kolejny punkt kontrolny, pliki usuwane trafiają do `$DANACO_SESSION/native/git/trash/`, usunięta gałąź zostaje pod `refs/danaco/trash/<nazwa>`, a nieudana rewizja przywraca indeks.
- Kontrola kompletności: `GitBranch` po usunięciu i zmianie nazwy gałęzi wykazuje pozostawione odwołania do starej nazwy w plikach śledzonych.

## Ulepszenia względem MCP

| Obszar | MCP | Natywnie |
|---|---|---|
| Znaki | stan czystego repozytorium 126 znaków; różnica z nagłówkami `diff --git`, `index`, `---`, `+++` | stan czystego repozytorium 57 znaków; różnica bez nagłówków git, pliki generowane, blokady zależności i binarne w jednym wierszu |
| Liczba wywołań | jedno repozytorium, jedna rewizja, jeden plik na wywołanie | `repos`, `revs`, `stat` w `GitStatus` i `GitLog`, `checkpoint=true` przy przełączeniu, samokontrola wbudowana w `GitCommit` |
| Różnice | unified z kontekstem | `symbol` (fragmenty jednej funkcji), `function_context`, `word_diff`, `ignore_whitespace`, `ignore_moved` (blok przeniesiony w jednym wierszu) |
| Historia | lista rewizji | `pickaxe`, `regex`, `follow`, `group_by`, treść pliku w rewizji (`GitShow file`) |
| Gałęzie | `list`, `create`, `switch` | dodatkowo `delete` w dwóch krokach z kopią odwołania, `rename`, `worktree_add`, `worktree_list`, zwijanie gałęzi scalonych |
| Rewizja | Conventional Commits, stopka autorstwa | dodatkowo `signoff` domyślnie, `amend` dla rewizji z bieżącej sesji, dwa kroki dla `all=true`, blokada sekretów z plikiem i wierszem |
| Nowe narzędzia | brak | `GitCheckpoint` (punkt powrotu poza gałęziami), `GitStage` (indeks selektywny do poziomu fragmentu, schowek), `GitReview` (samokontrola przed rewizją) |
| Szybkość | kilka wywołań git na narzędzie | `GitStatus` to jedno wywołanie `git status --porcelain=v2 --branch -z`; statystyki liczone z jednej różnicy; pomiar porównawczy z MCP nie został wykonany w tym programie |

## Uruchomienie testów

```
cd /danaco-nexus/danaco-projects/danaco-code-mcp/native && bun test git --coverage
```

Testy tworzą repozytoria i katalog sesji w `$TMPDIR` i usuwają je po zakończeniu.
