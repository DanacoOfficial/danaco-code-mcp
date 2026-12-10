<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
<!-- -->
<!-- Module:           services/tasks/README.md -->
<!-- Responsibility:   Documents README.md. -->
<!-- Dependencies:     none -->
<!-- Author:           Danaco Official -->
<!-- Version:          1.0.0, 2026-12-05 -->
<!-- License:          see the LICENSE file or https://www.danaco-group.pl -->
# Danaco Tasks

Program zadań sesji serwera Danaco: `TaskCreate`, `TaskGet`, `TaskList`, `TaskUpdate`. Zadania mają zależności (`blockedBy`, `blocks`),
priorytety, tagi, termin, postęp i historię zmian; stan jest zapisywany atomowo w jednym pliku JSON na sesję.

## Co widzi operator

- Tablica `tasks.md` w katalogu wyników sesji i w `$DANACO_SESSION` (zadania ukończone są przekreślone: `~~temat~~`).
- Zdarzenia podglądu `task` przy każdej zmianie zadania (stan `ok` dla ukończonego, `stopped` dla anulowanego i usuniętego, `running` dla pozostałych).
- Zasoby MCP `danaco://task/{id}` i `danaco://tasks`; powiadomienia `updated` po zapisie magazynu.
- Liczniki zadań w pulpicie sesji (`Status` programu Session) przez czytnik `danaco_tasks.store.read_state`.

## Układ

Pakiet `danaco_tasks` (`store.py`, `views.py`, `tools.py`, `program.py`), testy w katalogu `tests`, manifest w `program.md`.
Program importuje wyłącznie `danaco_core` i własny pakiet.

## Uruchomienie testów

Z katalogu repozytorium: `PYTHONDONTWRITEBYTECODE=1 python3 -m pytest -q -p no:cacheprovider services/tasks/tests`.

<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- Support: support@danaco-group.pl -->
