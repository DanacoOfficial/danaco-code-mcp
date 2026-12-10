<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
<!-- -->
<!-- Module:           services/files/program.md -->
<!-- Responsibility:   Documents program.md. -->
<!-- Dependencies:     none -->
<!-- Author:           Danaco Official -->
<!-- Version:          1.0.0, 2026-12-05 -->
<!-- License:          see the LICENSE file or https://www.danaco-group.pl -->
# Program Files

| | |
|---|---|
| **Klucz programu** | `files` |
| **Pakiet** | `services/files/src/danaco_files` (punkt wejścia: `danaco_files.program.program()`) |
| **Zmienna wyłączająca** | `DANACO_CODE_MCP_FILES_ENABLED=0` |

## Narzędzia

| Nazwa w programie | Nazwa narzędzia | Podgląd |
|---|---|---|
| Read | `Read` | — |
| Write | `Write` | `change` (diff unified, `+N -M`) |
| Edit | `Edit` | `change` (diff unified, `+N -M`) |
| NotebookEdit | `NotebookEdit` | `change` (diff unified, `+N -M`) |
| Stat | `Stat` | — |
| Search File | `SearchFile` | `search` (`hits`: liczba i pierwsze 10 ścieżek) |
| Search Content | `SearchContent` | `search` (`hits`: liczba i pierwsze 10 pozycji `plik:wiersz`) |

## Podgląd operatora

- `Write`, `Edit` (także `undo` i utworzenie pliku przez pustą wartość `old_string`) oraz `NotebookEdit` po każdej zmianie zapisują diff
  unified przez `preview.store_diff` i emitują zdarzenie `change` z polami `target`, `summary` (`+N -M`), `diff_ref`, `added`, `removed`.
  Zdarzenie powstaje także wtedy, gdy wynik dla modelu ma `diff=none`. Przy `dry_run` oraz przy pominiętym zapisie identycznej treści
  (`skip_if_identical`) zdarzenia nie ma.
- `SearchFile` i `SearchContent` po każdym nowym wyszukiwaniu (bez kontynuacji przez `cursor`) emitują zdarzenie `search` z polami
  `target`, `path`, `pattern` i `hits` (`count`, `first` — najwyżej 10 pozycji). Przy `files_without_match` pozycje to ścieżki.
- Nazwy plików spoza UTF-8 trafiają do zdarzeń w postaci z sekwencjami `\x..`; błąd zapisu podglądu nie przerywa narzędzia.

## Moduły

| Moduł | Rola |
|---|---|
| `program` | `program()`, serwer programu, instrukcje |
| `read_tools` | `Read`, `SearchFile`, `SearchContent`, `Stat` |
| `write_tools` | `Write`, `Edit`, `NotebookEdit` |
| `ops` | wywołanie programów zewnętrznych, symbole i zarysy plików, obrazy, PDF, notatniki, diff |
| `file_text` | odczyt pliku tekstowego: kodowanie, BOM, wiersze, zakresy, strony |
| `outline` | zarysy plików Python, Markdown, JSON i CSV, wybór ścieżki JSON |
| `search` | wyszukiwanie plików i treści |
| `state` | rejestr odczytów sesji (kontrola „plik zmieniony od odczytu”) |
| `events` | zdarzenia podglądu operatora |

## Nagłówek producenta

Narzędzia zapisu nie wstawiają nagłówka producenta ani dawnych oznaczeń (wiersz `core.MARK_FULL`, pole `_danaco` w JSON, metadane notebooka,
pliki `*.danaco.txt`): `Write`, `Edit` i `NotebookEdit` zapisują dokładnie podaną treść. Reguły nagłówka (`HEADER_TEMPLATE`, `comment_syntax`,
`header_state`, `apply_header`, migracja oznaczenia i pary Danaco Nurt) leżą w samodzielnym module `tools/header/producer_header.py`,
uruchamianym poleceniem `tools/danaco-header`; brak nagłówka zgłasza kontrola standardu projektu. Oznaczenie wyników narzędzi
ustalają stałe `MARK_FULL` i `MARK_SHORT` modułu `danaco_core.mcp_core`.

## Zmienne środowiska

Zmienne `DANACO_CODE_MCP_FILES_*` (między innymi `STATE_DIR`, `STALE_CHECK`, `BACKUP`, `BACKUP_DIR`, `MAX_BYTES`, `ROOTS_ALLOWED`,
`GREP_BACKEND`, `GREP_TIMEOUT_S`); rodzaj, wartość domyślną i opis każdej zmiennej podaje plik `.env.example`.

## Testy

`PYTHONDONTWRITEBYTECODE=1 python3 -m pytest -q -p no:cacheprovider services/files/tests`

Zakres: testy `test_files_*` narzędzi plikowych, ochrona wyszukiwania (`test_grep_protection_layers`), zgodność bajtowa odpowiedzi
ze zrzutami w `services/files/tests/snapshots` (`test_files_byte_identity`), maskowanie poświadczeń, odnośniki wyników i zdarzenia
podglądu (`test_files_preview`, `test_files_preview_limits`).

<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- Support: support@danaco-group.pl -->
