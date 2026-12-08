<!-- Copyright (c) @@YEAR@@ Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
<!-- -->
<!-- Module:           docs/conventions/branches-and-releases.md -->
<!-- Responsibility:   Branch model, protection of main and releases. -->
<!-- Dependencies:     none -->
<!-- Author:           Danaco Official -->
<!-- Version:          @@VERSION@@, @@DATE@@ -->
<!-- License:          see the LICENSE file or https://www.danaco-group.pl -->

# Gałęzie i wydania

## Model gałęzi

Model to trunk-based development: jedna gałąź długożyjąca `main` i krótkotrwałe gałęzie zmian.

- Nazwa gałęzi: `<typ>/<opis>`, typ jak w commitach (`feat`, `fix`, `docs`, `refactor`, `test`, `build`, `ci`, `chore`),
  opis małymi literami z myślnikami, na przykład `fix/header-check`.
- Gałąź zmiany żyje do scalenia; po scaleniu GitHub usuwa ją automatycznie.
- Gałąź zmiany może mieć drzewo robocze w `repository/worktree/<typ>/<opis>` katalogu projektu; po scaleniu drzewo jest usuwane.
- Gałęzie wydań `release/*` zakłada się tylko dla składnika, który wymaga utrzymania wielu linii wydań, na polecenie Danaco Official.

## Ochrona main

- zmiana wchodzi przez pull request i kolejkę scalania GitHub (merge commit); zestaw reguł „Kolejka scalania” nie ma wymaganych
  statusów commitów;
- testy i kontrole działają wyłącznie lokalnie: pull request trafia do kolejki scalania, gdy gałąź jest aktualna względem `main`,
  a `tools/git-test/git-test.py --level full` kończy się kodem 0; po stronie GitHub nie wykonuje się żaden test ani analiza kodu (brak workflow,
  GitHub Actions wyłączone w ustawieniach repozytorium);
- zakaz force-push i usunięcia `main`;
- historia `main` zawiera merge commity, więc wymóg liniowej historii nie jest włączony (jest sprzeczny z merge commit).

## Wydania

- Wersja według Semantic Versioning 2.0.0: `MAJOR.MINOR.PATCH`; `MAJOR` przy zmianie niekompatybilnej, `MINOR` przy
  nowej możliwości zgodnej wstecz, `PATCH` przy poprawce.
- Wydanie to tag `v<wersja>` na commicie `main` i wpis `## [wersja] - RRRR-MM-DD` w `CHANGELOG.md` (Keep a Changelog 1.1.0).
- Wersje wstępne mają postać `1.2.0-rc.1`; metadane budowy po plusie.
- Wydanie serwerowe powstaje z commita wypchniętego na GitHub według `deploy/release.conf` (gdy projekt ma wydania
  serwerowe); identyfikator wydania to `<RRRRMMDD-GGMMSS>-<commit>`.

<!-- Copyright (c) @@YEAR@@ Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- Support: support@danaco-group.pl -->
