<!-- Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official -->
# Program Git

| | |
|---|---|
| **Klucz programu** | `git` |
| **Katalog** | `native/git` (eksport `tools` z `index.ts`) |
| **Licencja** | `native/git/LICENSE` |
| **Rola** | odczyt stanu, różnic i historii repozytorium git, zapis pod polityką (gałęzie chronione, pliki z poświadczeniami), punkty kontrolne drzewa roboczego, indeks selektywny i samokontrola różnic przed rewizją |
| **Obszar sesji** | `$DANACO_SESSION/native/git/` (pełne różnice `diffs/`, kosz `trash/`, wykaz rewizji sesji `commits.jsonl`, indeksy tymczasowe) |
| **Zależności** | `native/core`, `native/safety` (plany dwukrokowe, elementy strukturalne, znacznik alarmu) |
| **Usługa dla innych programów** | eksport `service` (`GitService`: `checkpoint`, `changeStat`, `commits`) podłączany przez integratora pod nazwą `git` |

## Narzędzia

| Narzędzie | Nazwa MCP | Polecenia | Licencja | Status |
|---|---|---|---|---|
| `GitStatus` | `GitStatus` (pakiet `danaco_git`) | — | `LICENSE` | zbudowane |
| `GitDiff` | `GitDiff` (pakiet `danaco_git`) | — | `LICENSE` | zbudowane |
| `GitLog` | `GitLog` (pakiet `danaco_git`) | — | `LICENSE` | zbudowane |
| `GitShow` | `GitShow` (pakiet `danaco_git`) | — | `LICENSE` | zbudowane |
| `GitBranch` | `GitBranch` (pakiet `danaco_git`) | `list`, `create`, `switch`, `delete`, `rename`, `worktree_add`, `worktree_list` | `LICENSE` | zbudowane |
| `GitCommit` | `GitCommit` (pakiet `danaco_git`) | — (dwa kroki przez `plan_id`) | `LICENSE` | zbudowane |
| `GitCheckpoint` | brak (narzędzie nowe) | `create`, `list`, `compare`, `restore` | `LICENSE` | zbudowane |
| `GitStage` | brak (narzędzie nowe) | `list`, `add`, `unstage`, `stash_push`, `stash_list`, `stash_apply`, `restore` | `LICENSE` | zbudowane |
| `GitReview` | brak (narzędzie nowe) | — | `LICENSE` | zbudowane |

## Polecenia narzędzia `GitBranch`

Parametr wyboru: `action`; polecenie domyślne: `list`.

| Polecenie | Skutek | Parametry |
|---|---|---|
| `list` | wykaz gałęzi lokalnych; gałęzie scalone z HEAD zwinięte do licznika | — |
| `create` | tworzy gałąź z rewizji `start_point` | `name` (wymagany), `start_point`, `switch` |
| `switch` | przełącza na gałąź lokalną; niezapisane zmiany wstrzymuje alarm | `name` (wymagany), `checkpoint`, `intended` |
| `delete` | usuwa gałąź w dwóch krokach; kopia w `refs/danaco/trash/<nazwa>` | `name` (podgląd), `plan_id` (wykonanie), `intended` |
| `rename` | zmienia nazwę gałęzi i wykazuje pozostawione odwołania do starej nazwy | `name`, `new_name` (wymagane) |
| `worktree_add` | dodaje drzewo robocze dla gałęzi nowej albo istniejącej | `name`, `path` (wymagane), `start_point` |
| `worktree_list` | wykaz drzew roboczych | — |

## Polecenia narzędzia `GitCheckpoint`

Parametr wyboru: `action`; polecenie domyślne: `list`.

| Polecenie | Skutek | Parametry |
|---|---|---|
| `create` | zapisuje stan drzewa roboczego jako rewizję pod `refs/danaco/checkpoints/cp-N` | `label` |
| `list` | wykaz punktów kontrolnych od najnowszego | `limit` |
| `compare` | różnica od punktu kontrolnego do stanu roboczego albo innego punktu | `checkpoint_id` (wymagany), `against`, `stat`, `context`, `paths` |
| `restore` | przywraca pliki do stanu punktu: podgląd z planem, potem wykonanie | `checkpoint_id` (podgląd), `paths`, `plan_id` (wykonanie) |

## Polecenia narzędzia `GitStage`

Parametr wyboru: `action`; polecenie domyślne: `list`.

| Polecenie | Skutek | Parametry |
|---|---|---|
| `list` | wykaz zmian z identyfikatorami fragmentów `plik#numer:odcisk` | `paths`, `staged` |
| `add` | dodaje do indeksu ścieżki albo fragmenty | `paths`, `hunks` |
| `unstage` | zdejmuje z indeksu ścieżki albo fragmenty | `paths`, `hunks` |
| `stash_push` | odkłada zmiany do schowka | `paths`, `message`, `include_untracked` |
| `stash_list` | wykaz wpisów schowka | — |
| `stash_apply` | stosuje wpis schowka; wpis pozostaje | `stash` |
| `restore` | odrzuca zmiany robocze: podgląd z planem, potem wykonanie z punktem kontrolnym | `paths`, `hunks`, `plan_id` |

## Zmiany nazw względem MCP

Nazwy sześciu narzędzi MCP pozostają bez zmian. Parametr `save_to` został usunięty (pełny wynik jest zawsze w pliku sesji). Narzędzia `GitCheckpoint`, `GitStage` i `GitReview` nie mają odpowiednika MCP.

## Ustawienia Operatora

| Zmienna | Znaczenie | Domyślnie |
|---|---|---|
| `DANACO_TOOLS_GIT_PROTECTED_BRANCHES` | wzorce gałęzi chronionych rozdzielone przecinkami | `main,master,release/*` |
| `DANACO_TOOLS_GIT_CONVENTIONAL_COMMITS` | `0` wyłącza wymóg nagłówka Conventional Commits | `1` |
| `DANACO_TOOLS_GIT_WRITE_SCOPE` | katalogi zakresu zapisu rozdzielone dwukropkami; plik spoza zakresu blokuje rewizję | brak kontroli |
| `DANACO_TOOLS_GIT_REVIEW_STRICT` | `1`: znalezisk sekretów nie można potwierdzić parametrem `intended` | `0` |
| `DANACO_TOOLS_GIT_TIMEOUT_S` | limit czasu polecenia git w sekundach | `30` |
| `DANACO_TOOLS_GIT_COMMIT_TIMEOUT_S` | limit czasu rewizji z hakami w sekundach | `120` |
| `DANACO_TOOLS_GIT_SUBJECT_MAX` | największa długość nagłówka komunikatu w samokontroli | `72` |
| `DANACO_TOOLS_GIT_STATUS_LIMIT_DEFAULT` | domyślna liczba plików na grupę w `GitStatus` | `200` |
| `DANACO_TOOLS_GIT_LOG_MAX_COUNT_DEFAULT`, `DANACO_TOOLS_GIT_LOG_MAX_COUNT_MAX` | domyślna i największa liczba rewizji w `GitLog` | `30`, `500` |
| `DANACO_TOOLS_GIT_CAPTURE_CHARS` | liczba znaków wyjścia git trzymana w pamięci; nadwyżka jest czytana z pliku sesji | `400000` |
