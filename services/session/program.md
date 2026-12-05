<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
<!-- -->
<!-- Module:           services/session/program.md -->
<!-- Responsibility:   Documents program.md. -->
<!-- Dependencies:     none -->
<!-- Author:           Danaco Official -->
<!-- Version:          1.0.0, 2026-12-05 -->
<!-- License:          see the LICENSE file or https://www.danaco-group.pl -->
# Program Session (`session`)

Manifest programu Danaco Session serwera Danaco. Kontrakt programu: `/danaco-nexus/danaco-projects/danaco-code-cli/danaco-code-mcp/repository/docs/architecture/program-contract-v1.md`;
nazwy narzędzi: `/danaco-nexus/danaco-projects/danaco-code-cli/danaco-code-mcp/repository/docs/architecture/naming-taxonomy.md` (sekcje „Reguły nazewnictwa” i „Program Danaco Session”).

## Narzędzia

| Nazwa w programie | Po build | Źródłowa | Podgląd | Status |
|---|---|---|---|---|
| Report | `Report` | `danaco_report` | `report` — akcje `render` i `export` | zbudowane |
| Status | `Status` | `danaco_status` | `report` — każde wywołanie | zbudowane |

Port bez zmiany funkcji; zmieniono nazwy narzędzi i odwołania tekstowe (`TaskGet`, `TaskUpdate`, `Jobs`). Program wydzielono z serwera zadań:
nie importuje programu Tasks.

## Rozszerzenia dla operatora

### Podgląd (`danaco_core.preview`, rodzaj `report`)

| Wywołanie | `tool` | `target` | `summary` | `state` |
|---|---|---|---|---|
| `Report` akcja `render` | `Report` | `render` | `Raport: <n> pozycji` | `ok` |
| `Report` akcja `export` | `Report` | `export` | `Wyeksportowano raport (<postać>, <n> B): <ścieżka>` | `ok` |
| `Status` | `Status` | `pulpit` albo lista sekcji | `pulpit: zadania <n>, joby <n>, agenci <n>` | `ok` |

Pozostałe akcje raportu (`add`, `show`, `stats`, `config`, `activity`) oraz strony kursora nie wysyłają zdarzeń. Błąd zapisu podglądu nie przerywa narzędzia.

### Raport w katalogu sesji

- `report.md` (autosave akcji `render` przy `scope=session` oraz eksport `export` w postaci `md`) jest zapisywany w katalogu raportów sesji
  (`<katalog wyników sesji>/reports/report.md`) i — gdy zmienna `DANACO_SESSION` wskazuje istniejący katalog — także w `$DANACO_SESSION/report.md`.
  Eksport `html` i `json` nie tworzy kopii. Nieudany zapis kopii daje ostrzeżenie w wyniku i nie cofa zapisu głównego.
- Tablicę `tasks.md` do `$DANACO_SESSION` zapisuje program Tasks.

## Źródła danych bez zależności od innych programów

- Zadania: raport czyta pliki magazynu programu Tasks (`<katalog zadań>/<sesja>.json`) przez moduł `taskfiles.py`; ścieżkę wyznacza
  `danaco_core.session_summary.tasks_state_path`. Plik nieczytelny albo uszkodzony jest pomijany z wierszem w sekcji problemów.
- Pulpit `Status`: jedyne źródło to `danaco_core.session_summary.build`. Sekcje `tasks`, `jobs`, `agents` czytają moduły zadeklarowane
  w `ProgramInfo.readers` programów Tasks (`danaco_tasks.store`), shell i agents.

## Deklaracja programu (`ProgramInfo`)

| Pole | Wartość |
|---|---|
| `key` | `session` |
| `status_renderer` | `danaco_session.status` — funkcja `render_markdown` dla zasobu `danaco://session/status` |
| `setup` | `register_resources` — powiadomienie o zasobie `danaco://session/report.md` po zapisie raportu |
| obszar | ustawienia `CORE`: `DANACO_CODE_MCP_CORE_REPORT_ENABLED`, `DANACO_CODE_MCP_CORE_STATUS_ENABLED`, głowa `DANACO_CODE_MCP_CORE_ENABLED` |

## Moduły

| Moduł | Źródło |
|---|---|
| `report.py` | `report_tool.py` (wpisy ręczne, składanie raportu, statystyki, konfiguracja, eksport) |
| `status.py` | `status_tool.py` (pulpit sesji, render Markdown, etag) |
| `tools.py` | część raportowa `danaco-tasks-mcp.py` (obsługa akcji `Report`, definicje narzędzi, podgląd, kopie plików) |
| `taskfiles.py` | nowy: odczyt plików magazynu zadań, bez importu programu Tasks |
| `program.py` | nowy (`ProgramInfo`) |

Zmiany względem źródła poza nazwami: klucz porównania nazw narzędzi w akcji `activity` (`tools`) nie rozróżnia wielkości liter i znaków `_`
(nazwy w dzienniku mają teraz postać PascalCase); wiersze własne `Status` w odcisku pulpitu rozpoznaje nazwa `Status`.

## Testy

Katalog `tests`: `test_report.py`, `test_report_activity_export.py`, `test_status_tool.py`, `test_session_summary.py` (przeniesione ze źródła),
`test_session_resources.py` (nowy), pomoce `server_case.py`, `stdio_support.py`, `stub_jobs.py`, `stub_agents.py`. Testy integracyjne zadań wymagają
pakietu `danaco_tasks` (w przeciwnym razie są pomijane); sekcje zadań w tle i agentów zasilają źródła zastępcze, a ich właściwe czytniki testują
programy shell i agents.

Uruchomienie z katalogu repozytorium: `PYTHONDONTWRITEBYTECODE=1 python3 -m pytest -q -p no:cacheprovider session/tests`.

<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- Support: support@danaco-group.pl -->
