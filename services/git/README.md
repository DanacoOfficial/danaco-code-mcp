<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
<!-- -->
<!-- Module:           services/git/README.md -->
<!-- Responsibility:   Documents README.md. -->
<!-- Dependencies:     none -->
<!-- Author:           Danaco Official -->
<!-- Version:          1.0.0, 2026-12-05 -->
<!-- License:          see the LICENSE file or https://www.danaco-group.pl -->
# Danaco Git

Odczyt stanu i zmian repozytorium oraz zapisy pod ścisłą polityką: `GitStatus`, `GitDiff`, `GitLog`, `GitShow`, `GitBranch`, `GitCommit`, `GitRepository`.

## Działanie

- Polecenia `git` uruchamia `subprocess` bez powłoki (lista argumentów), ze środowiskiem przefiltrowanym przez rdzeń, bez pytań o hasło i bez edytora.
- Katalog repozytorium (`repo`, domyślnie katalog roboczy serwera) i każda ścieżka z `paths`/`files` przechodzą przez `mcp_guard.check_path`; ścieżka poza repozytorium jest odrzucana, a rewizje i nazwy gałęzi są walidowane (brak opcji, białych znaków i `check-ref-format`).
- `GitDiff`, `GitShow` i `GitCommit` zapisują diff przez `preview.store_diff` i zgłaszają zdarzenie `git` z `diff_ref`; `GitStatus` zgłasza gałąź i liczbę zmian. Długie wyniki ucina i przelewa do pliku rdzeń (`finalize_text`); wynik `GitLog` jest stronicowany polami `max_count` i `skip` (`next_skip`).
- Zapisy (`GitCommit`, `GitBranch`) podlegają polityce z modułu `policy` — patrz `program.md`. Push, force, `--no-verify` i usuwanie gałęzi nie są dostępne.
- `GitTest` testuje i naprawia projekt programem `danaco_git_test` (katalog `services/git-test`, opis i manifest: `services/git-test/README.md` i `services/git-test/program.md`): ustalenia z plikiem, wierszem, poziomem ważności, wyjaśnieniem, oczekiwaną wartością i statusem poprawki; akcje `run`, `status`, `results`, `stop`, `resume`, `list`; parametry `path`, `mode` (`check`, `fix`), `scope` (`staged`, `changed`, `full`, `release`), `areas`, `variant` (`fast`, `vm`, `github`), `background`, `follow_commits`. W trybie `fix` każda zmiana pliku trafia od razu do podglądu z różnicą i powodem, przechodzi weryfikację (składnia, ponowna kontrola obszaru, testy) i jest cofana przy regresji. Ten sam program uruchamia polecenie `danaco-git-test` (w PATH: `/danaco-nexus/danaco-programs/bin/danaco-git-test`).
- `GitRepository` zakłada nowy projekt (drzewo katalogów, repozytorium z szablonu, repozytorium GitHub z ustawieniami) według parametrów podanych jawnie przez wywołującego; kod nie zawiera ścieżek hosta. Pierwszy push nowego repozytorium wykonuje to narzędzie; pozostałe operacje zapisu pozostają pod polityką. Ten sam przebieg uruchamia polecenie `danaco-git-repository` (`bin/danaco-git-repository`, opcje odpowiadają polom narzędzia, opis w `program.md`).

## Moduły

`repo` (wywołania git, ścieżki, rewizje), `status`, `history` (log, show, diff), `writes` (gałęzie, rewizja), `policy`, `tools` (ToolSpec), `program` (deklaracja), `repository_tool` (narzędzie GitRepository), `repository` (przebieg), `repository_cli` (polecenie danaco-git-repository), `repository_scaffold` (szablon), `repository_banner` (grafiki), `repository_remote` (GitHub), `repository_security` (bezpieczeństwo repozytorium GitHub), `repository_catalog` (wpis w katalogu projektów). Dane szablonu: `danaco_git/templates` (wykaz `manifest.tsv`, `repository/`, `project/`, `assets/`, `fonts/`).

Manifest: `program.md`. Testy: `git/tests`.

<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- Support: support@danaco-group.pl -->
