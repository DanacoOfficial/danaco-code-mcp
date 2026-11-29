<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
# Plugin lsp — Serwery języka

Nawigacja po kodzie i diagnostyka plików przez serwer języka z analizą lokalną jako rezerwą: definicje, odwołania, sygnatury, symbole, implementacje, hierarchia wywołań i podgląd zmiany nazwy.

| | |
|---|---|
| **Nazwa** | `lsp` |
| **Wersja** | 1.1.0 |
| **Zakres** | program `lsp` |
| **Programy** | `lsp` |
| **Licencja** | `LICENSE` |

## Narzędzia

| Narzędzie | Program | Polecenia | Opis krótki |
|---|---|---|---|
| `Lsp` | `lsp` | `definition`, `references`, `hover`, `document_symbols`, `workspace_symbols`, `diagnostics`, `rename`, `implementations`, `type_definition`, `call_hierarchy`, `code_actions`, `servers` | Odpowiada na pytania o znaczenie kodu przez serwer języka: definicja, odwołania, sygnatura, symbole pliku, błędy kompilatora, implementacje, hierarchia wywołań i podgląd zmiany nazwy. Użyj, gdy symbol jest znany, i po edycji do sprawdzenia błędów; symbol po fragmencie nazwy znajdzie SearchCode, a tekst SearchContent. |

Każde narzędzie ma katalog `tools/<Narzędzie>/` z plikami `tool.json`, `schema.json` i `SKILL.md`.

## Zmienne środowiska

| Zmienna | Domyślnie | Znaczenie | Źródło |
|---|---|---|---|
| `DANACO_TOOLS_LSP_DIAGNOSTICS_QUIET_MS` | 1500 | cisza serwera bez prac w toku (ms, co najmniej 50), po której obowiązuje ostatnia publikacja diagnostyki dokumentu; skraca czas kontroli po zapisie `Edit`, `Write` i `NotebookEdit` dla szybkich serwerów języka | `lsp/README.md` |
| `DANACO_TOOLS_LSP_FILE_BYTES_MAX` | 1048576 | limit rozmiaru pliku | `lsp/README.md` |
| `DANACO_TOOLS_LSP_IDLE_S` | 600 | wygaszenie serwera po bezczynności | `lsp/README.md` |
| `DANACO_TOOLS_LSP_INDEX_MAX_FILES` | 20000 | limit plików indeksu | `lsp/README.md` |
| `DANACO_TOOLS_LSP_MAX_SERVERS` | 4 | limit serwerów w puli | `lsp/README.md` |
| `DANACO_TOOLS_LSP_RETRY_S` | 300 | czas bez ponownych prób po nieudanym uruchomieniu serwera | `lsp/README.md` |
| `DANACO_TOOLS_LSP_SERVERS` | all | `off` albo lista dozwolonych serwerów lub języków | `lsp/README.md` |
| `DANACO_TOOLS_LSP_TIMEOUT_MAX_S` | 120 | górna granica `timeout_s` | `lsp/README.md` |
| `DANACO_TOOLS_LSP_TIMEOUT_S` | 20 | domyślny limit pracy serwera | `lsp/README.md` |

Plik generowany poleceniem `bun core/scripts/plugins.ts`; zmiany wprowadza się w `plugin.source.json`, `tool.json` i `SKILL.md`.
