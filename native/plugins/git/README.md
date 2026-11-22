<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
# Plugin git — Repozytorium git

Odczyt stanu, różnic i historii repozytorium git oraz zapis pod polityką: gałęzie i drzewa robocze, indeks do poziomu wiersza, schowek, rewizje z samokontrolą i punkty kontrolne stanu roboczego. Operacje niszczące przebiegają w dwóch krokach z kopią do odzyskania; wysyłanie do repozytorium zdalnego, scalanie i przepisywanie historii nie należą do pluginu.

| | |
|---|---|
| **Nazwa** | `git` |
| **Wersja** | 1.1.0 |
| **Zakres** | rodzina `Git` |
| **Programy** | `git` |
| **Licencja** | `LICENSE` |

## Dobór narzędzia

| Zadanie | Narzędzie |
|---|---|
| stan repozytorium: gałąź, pliki zmienione, nieśledzone i w konflikcie | GitStatus |
| treść zmian roboczych, zaindeksowanych albo różnica między rewizjami | GitDiff |
| historia rewizji z filtrami i licznikami | GitLog |
| treść wskazanej rewizji albo pliku w stanie z rewizji | GitShow |
| gałęzie lokalne i drzewa robocze: wykaz, tworzenie, przełączanie, usuwanie | GitBranch |
| indeks, fragmenty zmian, schowek i odrzucenie zmian roboczych | GitStage |
| samokontrola zmian przed rewizją: sekrety, zakres zapisu, znaczniki konfliktu | GitReview |
| utworzenie rewizji z komunikatem Conventional Commits | GitCommit |
| zapis stanu plików do przywrócenia (rollback) bez tworzenia rewizji | GitCheckpoint |

## Zasady wspólne

1. Każde wywołanie działa w tle: potwierdzenie work-N wraca od razu, a wynik przychodzi zdarzeniem; żadne narzędzie nie ma parametru oczekiwania.
2. Do kontekstu trafia najwyżej 1000 znaków wyniku (parametr max_chars); pełny wynik leży w $DANACO_SESSION/native/results/work-N.txt.
3. Narzędzia rodziny niczego nie wysyłają do repozytorium zdalnego i nie scalają gałęzi.
4. Rewizja na gałęzi chronionej jest odrzucana; pracę prowadzi się na gałęzi roboczej utworzonej przez GitBranch.
5. Operacje tracące dane (usunięcie gałęzi, odrzucenie zmian, przywrócenie punktu kontrolnego) przebiegają w dwóch krokach: podgląd z planem, potem wykonanie.

## Narzędzia

| Narzędzie | Program | Polecenia | Opis krótki |
|---|---|---|---|
| `GitBranch` | `git` | `list`, `create`, `switch`, `delete`, `rename`, `worktree_add`, `worktree_list`, `worktree_remove`, `trash_list`, `trash_purge` | Zarządza gałęziami lokalnymi i drzewami roboczymi: wykaz, tworzenie, przełączanie, zmiana nazwy, usuwanie w dwóch krokach z kopią w koszu odwołań oraz dodawanie i usuwanie drzew roboczych. Użyj, aby zacząć pracę na gałęzi roboczej, gdy bieżąca jest chroniona, albo uporządkować gałęzie. Nie scala gałęzi i niczego nie wysyła do repozytorium zdalnego. |
| `GitCheckpoint` | `git` | `create`, `list`, `compare`, `restore`, `delete` | Zapisuje stan plików roboczych i indeksu jako punkt kontrolny poza gałęziami i historią, a potem wypisuje go, porównuje z bieżącym stanem, przywraca w dwóch krokach albo usuwa. Użyj przed ryzykowną zmianą wielu plików, aby móc wrócić do tego stanu bez tworzenia rewizji; pojedynczą operację cofa Undo, a trwały zapis pracy daje GitCommit. |
| `GitCommit` | `git` | — | Tworzy rewizję z plików, dokładnie z indeksu albo dwuetapowo ze wszystkich zmian i przy dokończeniu scalenia; komunikat Conventional Commits, podpis i stopka autorstwa, alarm przy sekrecie, pliku poza zakresem zapisu albo znaczniku konfliktu. Użyj po spójnej zmianie na gałęzi roboczej; niczego nie wysyła, poprawia tylko ostatnią rewizję sesji. |
| `GitDiff` | `git` | — | Pokazuje zmiany robocze, zaindeksowane albo różnicę między rewizjami w zwięzłej postaci: wiersz sumy, zestawienie plików i fragmenty; zawęża wynik do jednej funkcji, porównuje słowa i zwija bloki przeniesione. Użyj, aby przeczytać własne zmiany przed rewizją albo porównać gałęzie; jedną rewizję pokazuje GitShow, a ocenę zmian daje GitReview. |
| `GitLog` | `git` | — | Zwraca historię rewizji po jednym wierszu na rewizję, z filtrami zakresu, ścieżek, autora, dat, komunikatu i treści zmian, śledzeniem zmian nazwy pliku, historią jednej funkcji i licznikami według typu, autora albo dnia. Użyj, aby znaleźć rewizję, która coś wprowadziła, albo poznać konwencję komunikatów; treść rewizji pokazuje GitShow. |
| `GitReview` | `git` | — | Sprawdza zmiany przed rewizją i zwraca werdykt BLOKADA, UWAGI albo CZYSTO ze znaleziskami: sekrety i pliki z poświadczeniami, pliki poza zakresem zapisu, znaczniki konfliktu, końcowe białe znaki, pozostawiona diagnostyka, brak zmian w testach i format komunikatu. Użyj przed GitCommit; niczego nie zmienia, a treść zmian pokazuje GitDiff. |
| `GitShow` | `git` | — | Pokazuje jedną albo kilka rewizji: autora, datę, komunikat i zwięzłą różnicę, albo treść wskazanego pliku w stanie z danej rewizji. Użyj po GitLog, aby przeczytać konkretną rewizję lub dawną wersję pliku bez przełączania gałęzi; różnicę między dowolnymi dwiema rewizjami i zmiany niezapisane pokazuje GitDiff. |
| `GitStage` | `git` | `list`, `add`, `unstage`, `stash_push`, `stash_list`, `stash_apply`, `stash_drop`, `restore` | Pracuje na indeksie i zmianach roboczych: wypisuje fragmenty zmian z identyfikatorami, dodaje do indeksu i zdejmuje z niego ścieżki, fragmenty albo wiersze, odkłada zmiany do schowka i przywraca je oraz odrzuca zmiany robocze w dwóch krokach z punktem kontrolnym. Użyj, aby rozdzielić, odłożyć albo wycofać wybrane zmiany; rewizję tworzy GitCommit. |
| `GitStatus` | `git` | — | Zwraca stan repozytorium git: gałąź, śledzenie zdalne, operację w toku, znacznik gałęzi chronionej oraz pliki w indeksie, zmienione, nieśledzone i w konflikcie według katalogu, także dla kilku repozytoriów i drzew roboczych. Użyj na początku pracy i przed rewizją, aby ustalić, co zmieniono; treść zmian pokazuje GitDiff, a historię GitLog. |

Każde narzędzie ma katalog `tools/<Narzędzie>/` z plikami `tool.json`, `schema.json` i `SKILL.md`.

## Zmienne środowiska

| Zmienna | Domyślnie | Znaczenie | Źródło |
|---|---|---|---|
| `DANACO_TOOLS_GIT_CAPTURE_CHARS` | 400000 | liczba znaków wyjścia git trzymana w pamięci; nadwyżka jest czytana z pliku sesji | `git/PROGRAM.md` |
| `DANACO_TOOLS_GIT_COMMIT_TIMEOUT_S` | 120 | limit czasu rewizji z hakami w sekundach | `git/PROGRAM.md` |
| `DANACO_TOOLS_GIT_CONVENTIONAL_COMMITS` | 1 | `0` wyłącza wymóg nagłówka Conventional Commits | `git/PROGRAM.md` |
| `DANACO_TOOLS_GIT_LOG_MAX_COUNT_DEFAULT` | 30 | domyślna i największa liczba rewizji w `GitLog` | `git/PROGRAM.md` |
| `DANACO_TOOLS_GIT_LOG_MAX_COUNT_MAX` | 500 | domyślna i największa liczba rewizji w `GitLog` | `git/PROGRAM.md` |
| `DANACO_TOOLS_GIT_PROTECTED_BRANCHES` | main,master,release/* | wzorce gałęzi chronionych rozdzielone przecinkami | `git/PROGRAM.md` |
| `DANACO_TOOLS_GIT_REVIEW_STRICT` | 0 | `1`: znalezisk sekretów nie można potwierdzić parametrem `intended` | `git/PROGRAM.md` |
| `DANACO_TOOLS_GIT_STATUS_LIMIT_DEFAULT` | 200 | domyślna liczba plików na grupę w `GitStatus` | `git/PROGRAM.md` |
| `DANACO_TOOLS_GIT_SUBJECT_MAX` | 72 | największa długość nagłówka komunikatu w samokontroli | `git/PROGRAM.md` |
| `DANACO_TOOLS_GIT_TIMEOUT_S` | 30 | limit czasu polecenia git w sekundach | `git/PROGRAM.md` |
| `DANACO_TOOLS_GIT_WRITE_SCOPE` | brak kontroli | katalogi zakresu zapisu rozdzielone dwukropkami; plik spoza zakresu blokuje rewizję | `git/PROGRAM.md` |

Plik generowany poleceniem `bun core/scripts/plugins.ts`; zmiany wprowadza się w `plugin.source.json`, `tool.json` i `SKILL.md`.
