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

Odczyt stanu i zmian repozytorium oraz zapisy pod ścisłą polityką: `GitStatus`, `GitDiff`, `GitLog`, `GitShow`, `GitBranch`, `GitCommit`, `GitRepositoryCreate`.

## Działanie

- Polecenia `git` uruchamia `subprocess` bez powłoki (lista argumentów), ze środowiskiem przefiltrowanym przez rdzeń, bez pytań o hasło i bez edytora.
- Katalog repozytorium (`repo`, domyślnie katalog roboczy serwera) i każda ścieżka z `paths`/`files` przechodzą przez `mcp_guard.check_path`; ścieżka poza repozytorium jest odrzucana, a rewizje i nazwy gałęzi są walidowane (brak opcji, białych znaków i `check-ref-format`).
- `GitDiff`, `GitShow` i `GitCommit` zapisują diff przez `preview.store_diff` i zgłaszają zdarzenie `git` z `diff_ref`; `GitStatus` zgłasza gałąź i liczbę zmian. Długie wyniki ucina i przelewa do pliku rdzeń (`finalize_text`); wynik `GitLog` jest stronicowany polami `max_count` i `skip` (`next_skip`).
<<<<<<< HEAD:services/git/README.md
- Zapisy (`GitCommit`, `GitBranch`) podlegają polityce z modułu `policy` — patrz `program.md`. Push, force, `--no-verify` i usuwanie gałęzi nie są dostępne.
=======
- Zapisy (`GitCommit`, `GitBranch`) podlegają polityce z modułu `policy` — patrz `PROGRAM.md`. Push, force, `--no-verify` i usuwanie gałęzi nie są dostępne.
- `ProjectVerify` weryfikuje projekt silnikiem `danaco_verify` (katalog `verify/`): ustalenia z plikiem, wierszem, wyjaśnieniem i statusem poprawki; parametry `path`, `mode` (`check`, `fix`), `scope` (`staged`, `full`, `release`), `areas`, `format` (`text`, `json`); ten sam silnik uruchamia polecenie `danaco-project-verify`.
>>>>>>> c2e2837 (fix(verify): complete the template manifest, the Project tool family and the integration of the stage 3 modules):git/README.md
- `GitRepositoryCreate` zakłada nowy projekt (drzewo katalogów, repozytorium z szablonu, repozytorium GitHub z ustawieniami) według parametrów podanych jawnie przez wywołującego; kod nie zawiera ścieżek hosta. Pierwszy push nowego repozytorium wykonuje to narzędzie; pozostałe operacje zapisu pozostają pod polityką.

## Moduły

`repo` (wywołania git, ścieżki, rewizje), `status`, `history` (log, show, diff), `writes` (gałęzie, rewizja), `policy`, `tools` (ToolSpec), `program` (deklaracja), `repository_tool` (narzędzie GitRepositoryCreate), `repository_create` (przebieg), `repository_scaffold` (szablon), `repository_banner` (grafiki), `repository_remote` (GitHub), `repository_catalog` (wpis w katalogu projektów). Dane szablonu: `danaco_git/templates` (wykaz `manifest.tsv`, `repository/`, `project/`, `assets/`, `fonts/`).

Manifest: `program.md`. Testy: `git/tests`.

<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- Support: support@danaco-group.pl -->
