# Plugin git — Repozytorium git

Odczyt stanu, różnic i historii repozytorium git oraz zapis pod polityką: gałęzie i drzewa robocze, indeks do poziomu wiersza, schowek, rewizje z samokontrolą i punkty kontrolne stanu roboczego. Operacje niszczące przebiegają w dwóch krokach z kopią do odzyskania; wysyłanie do repozytorium zdalnego, scalanie i przepisywanie historii nie należą do pluginu.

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
| `GitBranch` | `git` | `list`, `create`, `switch`, `delete`, `rename`, `worktree_add`, `worktree_list`, `trash_list`, `trash_purge` | Zarządza gałęziami lokalnymi i drzewami roboczymi: wykaz, tworzenie, przełączanie, zmiana nazwy, usuwanie w dwóch krokach z kopią w koszu odwołań oraz dodawanie drzewa roboczego. Użyj, aby rozpocząć pracę na gałęzi roboczej, gdy bieżąca jest chroniona, albo uporządkować gałęzie. Nie scala gałęzi i niczego nie wysyła do repozytorium zdalnego. |
| `GitCheckpoint` | `git` | `create`, `list`, `compare`, `restore`, `delete` | Zapisuje stan plików roboczych i indeksu jako punkt kontrolny poza gałęziami i historią, a potem pozwala go wypisać, porównać z bieżącym stanem, przywrócić w dwóch krokach albo usunąć. Użyj przed ryzykowną zmianą wielu plików, aby mieć punkt powrotu bez tworzenia rewizji; pojedynczą operację cofa Undo, a trwały zapis pracy daje GitCommit. |
| `GitCommit` | `git` | — | Tworzy rewizję z jawnie wskazanych plików albo, w dwóch krokach, ze wszystkich zmian, z komunikatem Conventional Commits, podpisem i stopką autorstwa; przed zapisem sam sprawdza zmiany i wstrzymuje rewizję alarmem przy sekrecie, pliku poza zakresem zapisu albo znaczniku konfliktu. Użyj po zakończeniu spójnej zmiany na gałęzi roboczej; niczego nie wysyła do repozytorium zdalnego i nie przepisuje historii. |
| `GitDiff` | `git` | — | Pokazuje treść zmian roboczych, zaindeksowanych albo różnicę między rewizjami w zwięzłej postaci: wiersz sumy, zestawienie plików i fragmenty; potrafi zawęzić wynik do jednej funkcji, porównać słowa i zwinąć bloki przeniesione. Użyj, aby przeczytać własne zmiany przed rewizją albo porównać gałęzie; zmiany jednej rewizji pokazuje GitShow, a ich ocenę daje GitReview. |
| `GitLog` | `git` | — | Zwraca historię rewizji po jednym wierszu na rewizję, z filtrami zakresu, ścieżek, autora, dat, komunikatu i treści zmian, ze śledzeniem zmian nazwy pliku, historią jednej funkcji oraz licznikami według typu, autora albo dnia. Użyj, aby znaleźć rewizję, która coś wprowadziła, albo poznać konwencję komunikatów; treść znalezionej rewizji pokazuje GitShow. |
| `GitReview` | `git` | — | Sprawdza zmiany przed rewizją i zwraca werdykt BLOKADA, UWAGI albo CZYSTO z listą znalezisk: sekrety i pliki z poświadczeniami, pliki poza zakresem zapisu, znaczniki konfliktu, końcowe białe znaki, pozostawioną diagnostykę, brak zmian w testach i format komunikatu. Użyj po zakończeniu zmian, zanim wywołasz GitCommit; narzędzie niczego nie zmienia, a samą treść zmian pokazuje GitDiff. |
| `GitShow` | `git` | — | Pokazuje jedną albo kilka rewizji: autora, datę, komunikat i zwięzłą różnicę, albo treść wskazanego pliku w stanie z danej rewizji. Użyj po GitLog, aby przeczytać konkretną rewizję lub dawną wersję pliku bez przełączania gałęzi; różnicę między dowolnymi dwiema rewizjami i zmiany niezapisane pokazuje GitDiff. |
| `GitStage` | `git` | `list`, `add`, `unstage`, `stash_push`, `stash_list`, `stash_apply`, `stash_drop`, `restore` | Pracuje na indeksie i zmianach roboczych: wypisuje fragmenty zmian z identyfikatorami, dodaje do indeksu i zdejmuje z niego ścieżki, fragmenty albo pojedyncze wiersze, odkłada zmiany do schowka i je przywraca oraz odrzuca zmiany robocze w dwóch krokach z punktem kontrolnym. Użyj, aby rozdzielić zmiany, odłożyć je na później albo wycofać wybrany fragment; rewizję tworzy GitCommit. |
| `GitStatus` | `git` | — | Zwraca stan repozytorium git: gałąź, śledzenie zdalne, operację w toku, znacznik gałęzi chronionej oraz pliki w indeksie, zmienione, nieśledzone i w konflikcie, pogrupowane według katalogu; obsługuje kilka repozytoriów i drzew roboczych naraz. Użyj na początku pracy i przed rewizją, aby ustalić, co jest zmienione; treść zmian pokazuje GitDiff, a historię GitLog. |

Każde narzędzie ma katalog `tools/<Narzędzie>/` z plikami `tool.json`, `schema.json` i `SKILL.md`.

## Zmienne środowiska

Programy pluginu nie deklarują zmiennych w tabelach README.

Plik generowany poleceniem `bun core/scripts/plugins.ts`; zmiany wprowadza się w `plugin.source.json`, `tool.json` i `SKILL.md`.
