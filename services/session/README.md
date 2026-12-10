<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
<!-- -->
<!-- Module:           services/session/README.md -->
<!-- Responsibility:   Documents README.md. -->
<!-- Dependencies:     none -->
<!-- Author:           Danaco Official -->
<!-- Version:          1.0.0, 2026-12-05 -->
<!-- License:          see the LICENSE file or https://www.danaco-group.pl -->
# Danaco Session

Program raportu i pulpitu sesji serwera Danaco: `Report` (raport sesji składany z dziennika aktywności, zadań i wpisów ręcznych) oraz
`Status` (pulpit sesji w jednym wywołaniu: zadania, zadania w tle, agenci, ostatnie zdarzenia, katalog wyników, ostrzeżenia).

## Co widzi operator

- Plik `report.md` w katalogu raportów sesji i w `$DANACO_SESSION` (autosave `render` oraz eksport `md`).
- Zdarzenia podglądu `report` przy `Report` (`render`, `export`) i przy `Status`.
- Zasób `danaco://session/status` w Markdown (moduł `danaco_session.status`, deklarowany w `ProgramInfo.status_renderer`) i powiadomienia
  o zasobie `danaco://session/report.md`.

## Zależności

Program importuje wyłącznie `danaco_core` i własny pakiet. Stan zadań czyta z plików magazynu programu Tasks (`taskfiles.py`), a pulpit
`Status` składa z `danaco_core.session_summary.build`, który sekcje zadań, zadań w tle i agentów czyta przez czytniki zadeklarowane
w `ProgramInfo.readers` właściwych programów.

## Układ

Pakiet `danaco_session` (`report.py`, `status.py`, `status_render.py`, `tools.py`, `taskfiles.py`, `program.py`), testy w katalogu `tests`, manifest w `program.md`.

## Uruchomienie testów

Z katalogu repozytorium: `PYTHONDONTWRITEBYTECODE=1 python3 -m pytest -q -p no:cacheprovider services/session/tests`.

<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- Support: support@danaco-group.pl -->
