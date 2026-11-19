# Plugin code — Analiza i przekształcenia kodu

Analiza kodu narzędziami projektu, profil projektu oraz zmiana nazwy symbolu wraz z odwołaniami.

| | |
|---|---|
| **Nazwa** | `code` |
| **Wersja** | 1.1.0 |
| **Zakres** | rodzina `Code` |
| **Programy** | `lsp`, `verify` |
| **Licencja** | `LICENSE` |

## Narzędzia

| Narzędzie | Program | Polecenia | Opis krótki |
|---|---|---|---|
| `CodeAnalyze` | `verify` | `check`, `show`, `format`, `tools` | — |
| `CodeProfile` | `lsp` | `show`, `refresh` | — |
| `CodeRename` | `lsp` | `plan`, `apply` | — |

Każde narzędzie ma katalog `tools/<Narzędzie>/` z plikami `tool.json`, `schema.json` i `SKILL.md`.

## Zmienne środowiska

| Zmienna | Domyślnie | Znaczenie | Źródło |
|---|---|---|---|
| `DANACO_TOOLS_LSP_FILE_BYTES_MAX` | 1048576 | limit rozmiaru pliku | `lsp/README.md` |
| `DANACO_TOOLS_LSP_IDLE_S` | 600 | wygaszenie serwera po bezczynności | `lsp/README.md` |
| `DANACO_TOOLS_LSP_INDEX_MAX_FILES` | 20000 | limit plików indeksu | `lsp/README.md` |
| `DANACO_TOOLS_LSP_MAX_SERVERS` | 4 | limit serwerów w puli | `lsp/README.md` |
| `DANACO_TOOLS_LSP_PROFILE_HOTSPOT_DAYS` | 90 | domyślny okres historii zmian | `lsp/code/README.md` |
| `DANACO_TOOLS_LSP_PROFILE_MAX_FILES` | 50000 | najwyższa liczba plików wykazu | `lsp/code/README.md` |
| `DANACO_TOOLS_LSP_PROFILE_TTL_S` | 600 | czas ważności pamięci podręcznej w sekundach | `lsp/code/README.md` |
| `DANACO_TOOLS_LSP_RENAME_MAX_FILES` | 500 | najwyższa liczba plików jednej zmiany | `lsp/code/README.md` |
| `DANACO_TOOLS_LSP_RENAME_TEXT` | włączona | `0` wyłącza analizę tekstową (pozostaje wyłącznie serwer języka) | `lsp/code/README.md` |
| `DANACO_TOOLS_LSP_RENAME_TIMEOUT_S` | 20 | domyślny limit pracy serwera języka | `lsp/code/README.md` |
| `DANACO_TOOLS_LSP_RETRY_S` | 300 | czas bez ponownych prób po nieudanym uruchomieniu serwera | `lsp/README.md` |
| `DANACO_TOOLS_LSP_SERVERS` | all | `off` albo lista dozwolonych serwerów lub języków | `lsp/README.md` |
| `DANACO_TOOLS_LSP_TIMEOUT_MAX_S` | 120 | górna granica `timeout_s` | `lsp/README.md` |
| `DANACO_TOOLS_LSP_TIMEOUT_S` | 20 | domyślny limit pracy serwera | `lsp/README.md` |

Plik generowany poleceniem `bun core/scripts/plugins.ts`; zmiany wprowadza się w `plugin.source.json`, `tool.json` i `SKILL.md`.
