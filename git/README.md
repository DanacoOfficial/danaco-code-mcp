<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
# Danaco Git

Odczyt stanu i zmian repozytorium oraz zapisy pod ścisłą polityką: `GitStatus`, `GitDiff`, `GitLog`, `GitShow`, `GitBranch`, `GitCommit`.

## Działanie

- Polecenia `git` uruchamia `subprocess` bez powłoki (lista argumentów), ze środowiskiem przefiltrowanym przez rdzeń, bez pytań o hasło i bez edytora.
- Katalog repozytorium (`repo`, domyślnie katalog roboczy serwera) i każda ścieżka z `paths`/`files` przechodzą przez `mcp_guard.check_path`; ścieżka poza repozytorium jest odrzucana, a rewizje i nazwy gałęzi są walidowane (brak opcji, białych znaków i `check-ref-format`).
- `GitDiff`, `GitShow` i `GitCommit` zapisują diff przez `preview.store_diff` i zgłaszają zdarzenie `git` z `diff_ref`; `GitStatus` zgłasza gałąź i liczbę zmian. Długie wyniki ucina i przelewa do pliku rdzeń (`finalize_text`); wynik `GitLog` jest stronicowany polami `max_count` i `skip` (`next_skip`).
- Zapisy (`GitCommit`, `GitBranch`) podlegają polityce z modułu `policy` — zob. `PROGRAM.md`. Push, force, `--no-verify` i usuwanie gałęzi nie są dostępne.

## Moduły

`repo` (wywołania git, ścieżki, rewizje), `status`, `history` (log, show, diff), `writes` (gałęzie, rewizja), `policy`, `tools` (ToolSpec), `program` (deklaracja).

Manifest: `PROGRAM.md`. Testy: `git/tests`.
