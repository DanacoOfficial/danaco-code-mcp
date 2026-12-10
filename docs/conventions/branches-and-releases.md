<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
<!-- -->
<!-- Module:           docs/conventions/branches-and-releases.md -->
<!-- Responsibility:   Branch model, protection of main and releases. -->
<!-- Dependencies:     none -->
<!-- Author:           Danaco Official -->
<!-- Version:          0.1.0, 2026-12-05 -->
<!-- License:          see the LICENSE file or https://www.danaco-group.pl -->

# Gałęzie i wydania

## Model gałęzi

Model to trunk-based development: jedna gałąź długożyjąca `main` i krótkotrwałe gałęzie zmian.

- Nazwa gałęzi: `<typ>/<opis>`, typ jak w commitach (`feat`, `fix`, `docs`, `refactor`, `test`, `build`, `ci`, `chore`),
  opis małymi literami z myślnikami, na przykład `fix/header-check`.
- Gałąź zmiany żyje do scalenia; po scaleniu GitHub usuwa ją automatycznie.
- Klon główny leży w katalogu `repository/` katalogu projektu, a drzewa robocze gałęzi zmian w katalogu `worktrees/<opis>`; po scaleniu
  drzewo robocze i lokalna gałąź są usuwane.
- Gałęzie wydań `release/*` zakłada się tylko dla składnika, który wymaga utrzymania wielu linii wydań, na polecenie Danaco Official.

## Ochrona main

- zmiana wchodzi przez pull request i kolejkę scalania GitHub (zestaw reguł repozytorium „Kolejka scalania”, merge commit);
- testy i kontrole działają wyłącznie lokalnie na serwerze Danaco (haki `pre-commit` i `pre-push`, `tools/gate.sh`, `tools/git-test/git-test.py`);
  pull request trafia do kolejki scalania dopiero po kodzie 0 `tools/gate.sh` na gałęzi aktualnej względem `main`;
- po stronie GitHub nie wykonuje się żaden test ani analiza kodu: zestawy reguł nie wymagają statusów commitów, GitHub Actions są wyłączone
  w ustawieniach repozytorium, a repozytorium nie ma workflow;
- zakaz force-push i usunięcia `main`;
- historia `main` zawiera merge commity, więc wymóg liniowej historii nie jest włączony (jest sprzeczny z merge commit).

## Wydania

- Wersja według Semantic Versioning 2.0.0: `MAJOR.MINOR.PATCH`; `MAJOR` przy zmianie niekompatybilnej, `MINOR` przy
  nowej możliwości zgodnej wstecz, `PATCH` przy poprawce.
- Wydanie to tag `v<wersja>` na commicie `main` i wpis `## [wersja] - RRRR-MM-DD` w `CHANGELOG.md` (Keep a Changelog 1.1.0).
- Wersje wstępne mają postać `1.2.0-rc.1`; metadane budowy po plusie.
- Wydanie serwerowe powstaje z commita wypchniętego na GitHub (obecnego w `origin/main`) według `deploy/release.conf`; identyfikator wydania to
  `<RRRRMMDD-GGMMSS>-<commit>`. Przebieg: `deploy/releases.py build` (katalog `releases/`), `stage` (poczekalnia `environments/staging`),
  `promote` (produkcja `environments/production`, zgoda `/wydanie`), `rollback`; konfiguracje serwera MCP używają wyłącznie produkcji.
  Szczegóły i polecenia: `deploy/README.md`, sekcja „Wydania: budowa, poczekalnia, produkcja”.

<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- Support: support@danaco-group.pl -->
