<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
<!-- -->
<!-- Module:           services/README.md -->
<!-- Responsibility:   Describes the directory services/ of the repository. -->
<!-- Dependencies:     none -->
<!-- Author:           Danaco Official -->
<!-- Version:          0.1.0, 2026-12-05 -->
<!-- License:          see the LICENSE file or https://www.danaco-group.pl -->

# services/

Programy serwera MCP Danaco i usługa zdalna. Każdy program ma katalog `services/<program>/` z podkatalogami `src/danaco_<program>/` (kod),
`tests/` (testy jednostkowe programu), plikiem `README.md` (opis i zmienne) oraz plikiem `program.md` (manifest programu według kontraktu
`docs/architecture/program-contract-v1.md`).

- `services/server/` — punkt wejścia serwera `Danaco` (`mcp_server.py`), który łączy programy w jeden serwer, i kontrola nazw narzędzi (`check_tool_names.py`);
- `services/verify/` — miejsce na program `verify` (narzędzie `ProjectVerify` w grupie `DanacoGit`, polecenie `danaco-project-verify`): kod w `services/verify/src/danaco_verify/`, testy w `services/verify/tests/`, punkt wejścia polecenia w `services/verify/bin/`; program dołącza się wpisem `verify` w `PROGRAMS` pliku `services/server/src/mcp_server.py` i w `INSTALLED_PARTS` skryptu wdrożenia;
- `services/remote/` — usługa zdalna programów Danaco (`remote_server.py`); pliki jej wdrożenia leżą w `deploy/remote/`;
- pozostałe katalogi — programy narzędzi: `shell`, `files`, `web`, `tasks`, `session`, `agents`, `programs`, `vm`, `cron`, `lsp`, `git`.

Wspólny kod programów leży w pakiecie `packages/core/src/danaco_core`; zależności między programami opisują ich pliki `program.md`.

<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- Support: support@danaco-group.pl -->
