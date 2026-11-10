<!-- Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official -->
# Program Files

| | |
|---|---|
| **Klucz programu** | `files` |
| **Pakiet** | `files/danaco_files` (punkt wejścia: `danaco_files.program.program()`) |
| **Źródło** | serwer plików z `/danaco-nexus/danaco-programs/agents/danaco-mcp` (rewizja `c6985fa7`) |
| **Zmienna wyłączająca** | `DANACO_CODE_CLI_TOOLS_FILES_ENABLED=0` |

## Narzędzia

| Nazwa w programie | Po build | Źródłowa | Podgląd | Status |
|---|---|---|---|---|
| Read | `Read` | `danaco_read` | — | zbudowane |
| Write | `Write` | `danaco_write` | `change` (diff unified, `+N -M`) | zbudowane |
| Edit | `Edit` | `danaco_edit` | `change` (diff unified, `+N -M`) | zbudowane |
| NotebookEdit | `NotebookEdit` | `danaco_notebook_edit` | `change` (diff unified, `+N -M`) | zbudowane |
| Stat | `Stat` | `danaco_stat` | — | zbudowane |
| Search File | `SearchFile` | `danaco_glob` | `search` (`hits`: liczba i pierwsze 10 ścieżek) | zbudowane |
| Search Content | `SearchContent` | `danaco_grep` | `search` (`hits`: liczba i pierwsze 10 pozycji `plik:wiersz`) | zbudowane |

## Podgląd operatora

- `Write`, `Edit` (także `undo` i utworzenie pliku przez pustą wartość `old_string`) oraz `NotebookEdit` po każdej zmianie zapisują diff
  unified przez `preview.store_diff` i emitują zdarzenie `change` z polami `target`, `summary` (`+N -M`), `diff_ref`, `added`, `removed`.
  Zdarzenie powstaje także wtedy, gdy wynik dla modelu ma `diff=none`. Przy `dry_run` oraz przy pominiętym zapisie identycznej treści
  (`skip_if_identical`) zdarzenia nie ma.
- `SearchFile` i `SearchContent` po każdym nowym wyszukiwaniu (bez kontynuacji przez `cursor`) emitują zdarzenie `search` z polami
  `target`, `path`, `pattern` i `hits` (`count`, `first` — najwyżej 10 pozycji). Przy `files_without_match` pozycje to ścieżki.
- Nazwy plików spoza UTF-8 trafiają do zdarzeń w postaci z sekwencjami `\x..`; błąd zapisu podglądu nie przerywa narzędzia.

## Moduły

| Moduł | Rola | Źródło |
|---|---|---|
| `program` | `program()`, serwer programu, instrukcje | `danaco-files-mcp.py` |
| `read_tools` | `Read`, `SearchFile`, `SearchContent`, `Stat` | `files_read_tools.py` |
| `write_tools` | `Write`, `Edit`, `NotebookEdit` | `files_write_tools.py` |
| `ops` | operacje na plikach (kodowania, obrazy, PDF, zarysy) | `files_ops.py` |
| `search` | silnik wyszukiwania plików i treści | `files_search.py` |
| `state` | rejestr odczytów sesji (kontrola „plik zmieniony od odczytu”) | `files_state.py` |
| `events` | zdarzenia podglądu operatora | nowy |

## Zmienne środowiska

Bez zmian względem źródła: `DANACO_CODE_CLI_TOOLS_FILES_*` (m.in. `STATE_DIR`, `STALE_CHECK`, `BACKUP`, `BACKUP_DIR`, `MAX_BYTES`, `ROOTS_ALLOWED`,
`GREP_BACKEND`, `GREP_TIMEOUT_S`) w formach rozpoznawanych przez `mcp_environment`.

## Testy

`PYTHONDONTWRITEBYTECODE=1 python3 -m pytest -q -p no:cacheprovider files/tests`

Testy źródłowe `test_files_*`, `test_grep_protection_layers`, część `test_byte_identity` (zrzuty w `files/tests/snapshots`, nazwy po build)
oraz fragmenty plików dotyczące narzędzi plikowych (`test_output_masking`, `test_result_links`, `test_guard_mask_independent`,
`test_minor_findings`, `test_markings`). Nowe: `test_files_preview` (zdarzenia podglądu).
