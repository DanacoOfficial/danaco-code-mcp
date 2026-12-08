<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
<!-- -->
<!-- Module:           tests/README.md -->
<!-- Responsibility:   Describes the directory tests/ of the repository. -->
<!-- Dependencies:     none -->
<!-- Author:           Danaco Official -->
<!-- Version:          0.1.0, 2026-12-05 -->
<!-- License:          see the LICENSE file or https://www.danaco-group.pl -->

# tests/

Testy przekrojowe repozytorium. Testy jednostkowe programów leżą w `services/<program>/tests/`, a testy rdzenia w `packages/core/tests/`.

- `integration/` — testy wdrożenia (`deploy/danaco_code_mcp_deploy.py`): uprawnienia wydania, fragmenty opcjonalne, ochrona wydania używanego przez proces serwera;
- `header/` — testy polecenia `danaco-header` i reguł nagłówka producenta (`tools/header/producer_header.py`); uruchamia je `tools/gate.sh`;
- `standard/`, `git-test/` — testy kontroli standardu projektu i weryfikacji lokalnej (wzorzec repozytoriów Danaco);
- `repository/` — test układu repozytorium;
- `gate/` — test bramki `tools/gate.sh`: pełny przebieg testów programów, rdzenia i wdrożenia w osobnych procesach.

`tests/run-all.sh` uruchamia każdy plik `tests/**/test-*.sh`. Testy nie zostawiają plików w katalogu tymczasowym: przebieg w `tools/git-test` dostaje
własny `TMPDIR` i kończy się niepowodzeniem, gdy po testach zostaje w nim wpis.

<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- Support: support@danaco-group.pl -->
