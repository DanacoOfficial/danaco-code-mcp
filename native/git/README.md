<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
# Program Git (`native/git`)

Natywne narzędzia git dla Danaco Code CLI: sześć odpowiedników narzędzi MCP z katalogu `/danaco-nexus/danaco-projects/danaco-code-mcp/git` oraz trzy narzędzia nowe. Każde wywołanie działa w tle przez wykonawcę rdzenia, wynik jest doręczany zdarzeniem i ucinany domyślnie do 1000 znaków (`max_chars`), a pełna treść trafia do `$DANACO_SESSION/native/results/work-N.txt`. Manifest: `/danaco-nexus/danaco-projects/danaco-code-mcp/native/git/PROGRAM.md`.

## Narzędzia i parametry

Parametry wspólne wszystkich narzędzi: `repo` (katalog w repozytorium, domyślnie katalog roboczy), `verbosity` (`quiet`, `normal`, `verbose`), `format` (`text`, `json`), `fields` (pola danych; podanie pól samo wybiera wynik `json` zawężony do nich).

| Narzędzie | Parametry | Wynik |
|---|---|---|
| `GitStatus` | `repos`, `untracked` (`normal`, `all`, `no`), `limit`, `stat` | `work ↑1 ↓0 [chroniona] [merge w toku] \| indeks 2 \| robocze 1 \| nieśledzone 1 \| konflikty 0`, potem pliki pogrupowane według katalogu |
| `GitDiff` | `paths`, `staged`, `base`, `target`, `stat`, `context`, `function_context`, `symbol`, `word_diff`, `ignore_whitespace`, `ignore_moved` | wiersz sumy, zestawienie plików, fragmenty bez nagłówków git; `symbol` wyznacza granice elementu w nowej stronie różnicy (rewizja `target`, indeks albo plik roboczy) |
| `GitLog` | `paths`, `range`, `author`, `since`, `until`, `grep`, `pickaxe`, `regex`, `follow`, `symbol`, `stat`, `group_by` (`type`, `author`, `day`), `max_count`, `skip` | `skrót data temat (autor)`; ostatni wiersz `dalej: skip=N`, gdy jest kolejna strona |
| `GitShow` | `paths`, `rev`, `revs`, `file`, `offset`, `limit`, `stat`, `context` | metadane w dwóch wierszach, treść komunikatu, zwięzła różnica; z `file` treść pliku w rewizji |
| `GitBranch` | `action`: `list`, `create`, `switch`, `delete`, `rename`, `worktree_add`, `worktree_list`, `worktree_remove`, `trash_list`, `trash_purge`; `name`, `new_name`, `start_point`, `switch`, `checkpoint`, `path`, `names`, `plan_id`, `intended` | wiersz potwierdzenia albo wykaz |
| `GitCommit` | `message`, `files`, `all`, `staged`, `amend`, `signoff`, `plan_id`, `intended` | `a1b2c3d feat(x): temat \| pliki 3 +40 -12 \| gałąź` |
| `GitCheckpoint` | `action`: `create`, `list`, `compare`, `restore`, `delete`; `label`, `limit`, `checkpoint_id`, `against`, `stat`, `context`, `paths`, `index`, `checkpoint_ids`, `keep`, `plan_id` | `cp-3 a1b2c3d etykieta \| względem HEAD: pliki 2 +5 -1` |
| `GitStage` | `action`: `list`, `add`, `unstage`, `stash_push`, `stash_list`, `stash_apply`, `stash_drop`, `restore`; `paths`, `hunks` (`plik#numer`, `plik#numer:odcisk`, z wyborem wierszy `plik#numer@3-5,8`), `staged`, `message`, `include_untracked`, `stash`, `drop`, `plan_id` | wykaz fragmentów `plik#numer:odcisk` albo wiersz potwierdzenia ze stanem indeksu |
| `GitReview` | `paths`, `scope` (`all`, `staged`, `working`), `base`, `target`, `message`, `write_scope`, `checks` | werdykt `BLOKADA`, `UWAGI` albo `CZYSTO`, potem znaleziska `B plik:wiersz rodzaj: opis` |

## Zasady bezpieczeństwa

- Odczyt nie wykonuje kodu z repozytorium: haki, monitor plików, zewnętrzne programy różnic i sterowniki filtrów z konfiguracji repozytorium są wyłączone; git działa bez powłoki, z limitem czasu.
- Zapis jest odrzucany na gałęziach chronionych (`main`, `master`, `release/*`), przy odłączonym HEAD, w trakcie rebase, cherry-pick, revert i bisect, w trakcie merge (poza dokończeniem scalenia przez `GitCommit staged=true`) oraz przy niescalonych konfliktach.
- Pliki z poświadczeniami (`.env`, `*.pem`, `*.key`, klucze `id_*`, `credentials*`, `secrets.*`) i ścieżki chronione strażnicą nie trafiają do rewizji, indeksu, schowka ani punktu kontrolnego; w różnicach są pomijane z licznikiem `ukryte polityką`.
- Dwa kroki: `GitCommit all=true` i dokończenie scalenia (`staged=true` przy MERGE_HEAD), `GitBranch action=delete`, `action=worktree_remove` i `action=trash_purge`, `GitCheckpoint action=restore` i `action=delete`, `GitStage action=restore` i `action=stash_drop` najpierw zwracają plan (`plan-N`, wykaz plików, próbka różnic), a wykonują po wywołaniu z `plan_id`. Plan traci ważność po zmianie plików albo stanu repozytorium (`ERR plan_stale`).
- Alarm przed wykonaniem (`!!! ALARM`): sekret, plik poza zakresem zapisu albo znacznik konfliktu w rewizji, przełączenie gałęzi przy niezapisanych zmianach, usunięcie gałęzi niescalonej, usunięcie drzewa roboczego z niezatwierdzonymi zmianami. Kontynuacja wymaga parametru `intended` z elementami wymienionymi w alarmie.
- Nic nie ginie: przywrócenie punktu kontrolnego i odrzucenie zmian roboczych zapisują wcześniej kolejny punkt kontrolny, pliki usuwane trafiają do `$DANACO_SESSION/native/git/trash/`, usunięta gałąź zostaje pod `refs/danaco/trash/<nazwa>`, usunięty wpis schowka pod `refs/danaco/trash/stash-<skrót>`, niezatwierdzone zmiany usuwanego drzewa roboczego w punkcie kontrolnym, punkt kontrolny przechowuje także stan indeksu (`restore index=true`), a nieudana rewizja przywraca indeks z kopii w katalogu sesji. Kosz odwołań opróżnia wyłącznie `GitBranch action=trash_purge`, punkty kontrolne usuwa `GitCheckpoint action=delete`.
- Kontrola kompletności: `GitBranch` po usunięciu i zmianie nazwy gałęzi wykazuje pozostawione odwołania do starej nazwy w plikach śledzonych.

## Ulepszenia względem MCP

| Obszar | MCP | Natywnie |
|---|---|---|
| Znaki | stan czystego repozytorium 126 znaków; różnica z nagłówkami `diff --git`, `index`, `---`, `+++` | stan czystego repozytorium 57 znaków; różnica bez nagłówków git, pliki generowane, blokady zależności i binarne w jednym wierszu |
| Liczba wywołań | jedno repozytorium, jedna rewizja, jeden plik na wywołanie | `repos`, `revs`, `stat` w `GitStatus` i `GitLog`, `checkpoint=true` przy przełączeniu, samokontrola wbudowana w `GitCommit` |
| Różnice | unified z kontekstem | `symbol` (fragmenty jednej funkcji, także między rewizjami i w indeksie), `function_context`, `word_diff` (suma w słowach), `ignore_whitespace`, `ignore_moved` (blok przeniesiony w jednym wierszu) |
| Historia | lista rewizji | `pickaxe`, `regex`, `follow`, `symbol` (historia jednej funkcji przez `git log -L`), `group_by`, treść pliku w rewizji (`GitShow file`) |
| Gałęzie | `list`, `create`, `switch` | dodatkowo `delete` w dwóch krokach z kopią odwołania, `rename`, `worktree_add`, `worktree_list`, `worktree_remove` w dwóch krokach z punktem kontrolnym niezatwierdzonych zmian i koszem sesji dla plików ignorowanych i z poświadczeniami, kosz odwołań (`trash_list`, `trash_purge`), zwijanie gałęzi scalonych |
| Rewizja | Conventional Commits, stopka autorstwa | dodatkowo `signoff` domyślnie, `amend` dla rewizji z bieżącej sesji, dwa kroki dla `all=true`, `staged=true` dokładnie z indeksu i dokończenie scalenia w dwóch krokach, blokada sekretów z plikiem i wierszem |
| Nowe narzędzia | brak | `GitCheckpoint` (punkt kontrolny poza gałęziami z przywróceniem (rollback) w dwóch krokach), `GitStage` (indeks selektywny do poziomu fragmentu i wiersza, schowek z usuwaniem wpisów), `GitReview` (samokontrola przed rewizją) |
| Szybkość | kilka wywołań git na narzędzie, każde po kolei | położenie repozytorium z dysku bez procesu git, wykaz filtrów pamiętany do zmiany plików konfiguracji, odczyty niezależne równolegle; `GitStatus`, `GitDiff`, `GitLog`, `GitShow` i wykaz gałęzi to jedna runda procesów. Pomiar: przyspieszenie od 2,18× (`git-branch-create`) do 6,71× (`git-show`); tabela w `PROGRAM.md`, sekcja „Szybkość” |

## Uruchomienie testów

```
cd /danaco-nexus/danaco-projects/danaco-code-mcp/native && . /etc/profile.d/51-danaco-cache.sh && bun test git --coverage
```

Testy tworzą repozytoria i katalog sesji w `$TMPDIR` i usuwają je po zakończeniu.
