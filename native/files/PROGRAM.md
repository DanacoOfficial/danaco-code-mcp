<!-- Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official -->
# Program Files

| | |
|---|---|
| **Klucz programu** | `files` |
| **Katalog** | `/danaco-nexus/danaco-projects/danaco-code-mcp/native/files` (eksport `tools` z `index.ts`) |
| **Licencja** | `/danaco-nexus/danaco-projects/danaco-code-mcp/native/files/LICENSE` |
| **Rola** | odczyt plików i wyszukiwanie: treść tekstu, obrazu, PDF i notebooka, lista plików, przeszukiwanie treści, metadane ścieżek |
| **Obszar sesji** | `$DANACO_SESSION/native/files/` (stan odczytów `read-state.json`, pełna treść odczytu wielu celów `read-work-N.txt`, obrazy stron PDF `pdf-work-N-pK.png`) |
| **Podkatalogi z narzędziami** | `write` (`Write`, `Edit`, `NotebookEdit`) i `delete` (`Delete`) — osobne manifesty i pliki licencji w tych katalogach |
| **Opis parametrów i ulepszeń** | `/danaco-nexus/danaco-projects/danaco-code-mcp/native/files/README.md` |

## Narzędzia

| Narzędzie | Nazwa MCP | Polecenia | Licencja | Status |
|---|---|---|---|---|
| `Read` | `Read` (`danaco_read`) | — | `LICENSE` | zbudowane |
| `SearchFile` | `SearchFile` (`danaco_glob`) | — | `LICENSE` | zbudowane |
| `SearchContent` | `SearchContent` (`danaco_grep`) | — | `LICENSE` | zbudowane |
| `Stat` | `Stat` | — | `LICENSE` | zbudowane |

Narzędzia tego katalogu nie mają poleceń: każde wykonuje jedną operację, a jej wariant wybierają parametry (selektor zakresu w `Read`, `output_mode` w `SearchContent`, `view` w `SearchFile`, `columns` w `Stat`).

## Zmiany nazw i parametrów względem MCP

| Element MCP | Postać natywna | Powód |
|---|---|---|
| parametr `save_to` (`Read`, `SearchFile`, `SearchContent`) | usunięty | pełny wynik zapisuje rdzeń w `$DANACO_SESSION/native/results/work-N.txt` |
| parametr `max_chars` narzędzia `Read` (domyślnie 10000) | wspólny `max_chars` rdzenia (domyślnie 1000) | jeden limit znaków dla wszystkich narzędzi |
| `format`: `text`, `json`, `markdown`, `compact` | `text`, `json` | dane strukturalne są zawsze w `ToolResult.data` |
| wiersz `@ etag=…` w `Read` | wiersz `@ sha256=…` (12 znaków) | jeden identyfikator dla `unchanged_since`, `known`, `diff_since` i `expect_sha256` narzędzia `Edit` |
| `path_style` domyślnie `absolute` (`SearchFile`) | domyślnie `factored` | wspólny katalog wypisany raz |
| `respect_gitignore` domyślnie `false` (`SearchFile`) | domyślnie `true` w repozytorium git | pliki ignorowane nie zajmują wyniku |
| `adaptive` domyślnie `false` (`SearchContent`) | bez wartości: liczniki przed treścią, gdy treść przekracza limit znaków | wynik rozstrzygający mieści się w limicie |

## Ustawienia Operatora

Zmienne `DANACO_TOOLS_FILES_<NAZWA>`; wykaz z wartościami domyślnymi zawiera `/danaco-nexus/danaco-projects/danaco-code-mcp/native/files/README.md`, sekcja „Ustawienia Operatora”.
