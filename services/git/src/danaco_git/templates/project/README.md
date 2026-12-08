<!-- Copyright (c) @@YEAR@@ Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
<!-- -->
<!-- Module:           README.md -->
<!-- Responsibility:   Describes the project directory @@PROJECT@@ on the server. -->
<!-- Dependencies:     none -->
<!-- Author:           Danaco Official -->
<!-- Version:          @@VERSION@@, @@DATE@@ -->
<!-- License:          see the LICENSE file or https://www.danaco-group.pl -->

# @@PROJECT_DIRECTORY@@ — @@TITLE@@

## Cel
@@DESCRIPTION@@ Kod jest w jednym repozytorium `repository/` z odpowiednikiem na GitHubie `@@ORGANIZATION@@/@@PROJECT@@`
(gałąź `@@DEFAULT_BRANCH@@`, zmiany przez gałąź i pull request). Profil projektu: `@@PROFILE@@`. Projekt został założony
narzędziem `GitRepository` dnia @@DATE@@.

## Układ
```text
@@PROJECT_DIRECTORY@@/
@@PROJECT_TREE@@
```

Układ jest pełny od założenia projektu (standard projektu 2.2): `releases/`, `environments/`, `build/`, `data/`, `logs/`
i `requests/` istnieją od początku i czekają na wydania serwerowe, dane, dzienniki i wnioski.

## Kto korzysta
Osoby i agenci pracujący nad projektem.

## Wykaz
| Plik lub katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | GitRepository | tak |
| `repository/main/` | klon repozytorium | GitRepository | tak |
| `repository/worktree/` | drzewa robocze gałęzi | autor zmiany | nie |
@@ACCOUNT_ROWS@@
## Sprzątanie
Drzewa robocze w `repository/worktree/` usuwa się po scaleniu gałęzi. Pozostałe katalogi nie przyrastają.
