# Program Lsp

| | |
|---|---|
| **Klucz programu** | `lsp` |
| **Katalog** | `native/lsp` (eksport `tools` z `index.ts`) |
| **Licencja** | `native/lsp/LICENSE` |
| **Rola** | nawigacja po kodzie: definicje, odwołania, diagnostyka, wyszukiwanie symboli; pula serwerów języka i indeks symboli sesji |
| **Obszar sesji** | `$DANACO_SESSION/native/lsp/index/` (indeks symboli każdego przeszukanego korzenia) |
| **Interfejs dla innych programów** | `native/lsp/api.ts` — `LspApi` pod nazwą usługi `lsp` (`references`, `rename`, `diagnostics`, `definitions`, `shutdown`) |
| **Podkatalog innego autora** | `native/lsp/code` (`CodeRename`, `CodeProfile`) — własny manifest i własny plik licencji |

## Narzędzia

| Narzędzie | Nazwa MCP | Polecenia | Licencja | Status |
|---|---|---|---|---|
| `Lsp` | `Lsp` | `definition`, `references`, `hover`, `document_symbols`, `workspace_symbols`, `diagnostics`, `rename`, `implementations`, `type_definition`, `call_hierarchy`, `code_actions`, `servers` | `LICENSE` | zbudowane |
| `SearchCode` | `SearchCode` | — | `LICENSE` | zbudowane |

## Polecenia narzędzia `Lsp`

Parametr wyboru: `operation` (wyjątek zgodności z MCP; bez polecenia domyślnego). Parametry wspólne: `language`, `root`, `limit` (100), `timeout_s` (20), `verbosity`, `format`, `fields`, `max_chars`.

| Polecenie | Skutek | Parametry |
|---|---|---|
| `definition` | definicja symbolu pod pozycją | `file`, `line`, `column`, `symbol` |
| `references` | odwołania według pliku z rolą: definicja, import, użycie, test | `file`, `line`, `column`, `symbol`, `include_declaration` |
| `hover` | sygnatura i pierwsze zdanie dokumentacji | `file`, `line`, `column`, `symbol` |
| `document_symbols` | symbole pliku | `file` (wymagany) |
| `workspace_symbols` | symbole projektu po fragmencie nazwy | `query` (wymagany), `file` |
| `diagnostics` | diagnostyka jednego albo wielu plików według wagi | `file`, `files`, `changed`, `severity` |
| `rename` | plan zmiany nazwy z kontrolą kompletności, bez zapisu | `file`, `line`, `column`, `symbol`, `new_name` (wymagany) |
| `implementations` | implementacje interfejsu, typy pochodne | `file`, `line`, `column`, `symbol` |
| `type_definition` | definicja typu (wyłącznie serwer języka) | `file`, `line`, `column`, `symbol` |
| `call_hierarchy` | wołający i wołani | `file`, `line`, `column`, `symbol`, `direction` |
| `code_actions` | wykaz akcji kodu dla zakresu wierszy (wyłącznie serwer języka) | `file`, `line`, `column`, `symbol`, `end_line` |
| `servers` | stan puli i serwery dostępne na hoście | — |

## Zmiany względem MCP

| Element MCP | Stan natywny |
|---|---|
| `timeout_s` jako czas czekania agenta | limit pracy serwera języka wewnątrz zadania w tle; po limicie wynik z analizy lokalnej |
| `save_to` | usunięty; pełny wynik zawsze w `$DANACO_SESSION/native/results/work-N.txt` |
| `format` `markdown`, `compact` | usunięte; zostają `text` i `json` |
| diagnostyka bez serwera wyłącznie dla Pythona | kontrola składni warstwy `safety` dla wszystkich jej formatów |

## Ustawienia Operatora

`DANACO_TOOLS_LSP_SERVERS`, `DANACO_TOOLS_LSP_COMMAND_<JĘZYK>`, `DANACO_TOOLS_LSP_INIT_<JĘZYK>`, `DANACO_TOOLS_LSP_RETRY_S`, `DANACO_TOOLS_LSP_IDLE_S`, `DANACO_TOOLS_LSP_MAX_SERVERS`, `DANACO_TOOLS_LSP_TIMEOUT_S`, `DANACO_TOOLS_LSP_TIMEOUT_MAX_S`, `DANACO_TOOLS_LSP_INDEX_MAX_FILES`, `DANACO_TOOLS_LSP_FILE_BYTES_MAX` — opis i wartości domyślne w `native/lsp/README.md`.
