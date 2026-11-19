# Program `lsp` narzędzi natywnych Danaco Code CLI

Katalog `/danaco-nexus/danaco-projects/danaco-code-mcp/native/lsp` zawiera narzędzia `Lsp` i `SearchCode` oraz interfejs `LspApi` dla innych programów. Każde wywołanie wykonuje się w tle przez wykonawcę rdzenia; wynik trafia do agenta zdarzeniem doręczenia, w kontekście najwyżej 1000 znaków (`max_chars`), pełny w `$DANACO_SESSION/native/results/work-N.txt`.

## Narzędzie `Lsp`

Parametr `operation` wybiera polecenie. Pozycję wskazuje `file` z `line` i `column` (od 1) albo `symbol` (nazwa lub `Kontener.nazwa`; narzędzie samo znajduje definicję w `file` albo w indeksie korzenia).

| Polecenie | Parametry własne | Wynik |
|---|---|---|
| `definition` | `file`, `line`, `column`, `symbol` | `plik:wiersz:kolumna tekst` |
| `references` | jak wyżej, `include_declaration` (true) | grupy według pliku, znaczniki `[def]`, `[imp]`, `[test]`, liczniki ról w pierwszym wierszu |
| `hover` | jak `definition` | sygnatura i pierwsze zdanie dokumentacji; `verbosity=verbose` daje pełną treść |
| `document_symbols` | `file` (wymagany) | `wiersz-koniec rodzaj Kontener.nazwa` |
| `workspace_symbols` | `query` (wymagany), `file` | `rodzaj nazwa plik:wiersz [kontener]` |
| `diagnostics` | `file`, `files`, `changed`, `severity` (hint) | `E plik:wiersz:kolumna komunikat [kod]`, bez powtórzeń, według wagi |
| `rename` | jak `definition`, `new_name` (wymagany) | plan: pliki z wierszami zmian, kolizje nazw, kontrola kompletności; bez zapisu |
| `implementations` | jak `definition` | pozycje |
| `type_definition` | jak `definition` | pozycje; bez serwera `ERR unavailable` |
| `call_hierarchy` | jak `definition`, `direction` (both) | `← wołający`, `→ wołany`, krotność `×N` |
| `code_actions` | jak `definition`, `end_line` | `rodzaj: tytuł`; bez serwera `ERR unavailable` |
| `servers` | — | aktywne serwery puli i serwery dostępne na hoście |

Parametry wspólne: `language`, `root`, `limit` (100), `timeout_s` (20), `verbosity` (`quiet`, `normal`, `verbose`), `format` (`text`, `json`), `fields`, `max_chars`.

Pierwszy wiersz wyniku zawiera licznik, źródło (`pyright-langserver`, `index`, `text`, `outline`, `syntax`) i korzeń; ścieżki w dalszych wierszach są względne wobec korzenia. Bez serwera, przy błędzie serwera albo po `timeout_s` wynik pochodzi z analizy lokalnej, a przyczyna jest w pierwszym wierszu; serwer uruchomiony przez wywołanie rozgrzewa się dalej i obsługuje następne wywołania.

## Narzędzie `SearchCode`

| Parametr | Domyślnie | Znaczenie |
|---|---|---|
| `query` | wymagany, gdy brak `queries` | nazwa lub fragment nazwy |
| `queries` | brak | kilka nazw jednym wywołaniem |
| `path` | katalog roboczy | katalog lub plik |
| `kind` | wszystkie | `class`, `function`, `method`, `variable`, `constant`, `interface`, `type`, `enum`, `module`, `struct`, `field` |
| `match` | `substring` | `substring`, `prefix`, `exact`, `regex`, `fuzzy` (słowa camelCase i snake_case) |
| `glob`, `language` | wszystkie | zawężenie plików; `language` z dostępnym serwerem kieruje zapytanie najpierw do serwera |
| `limit` | 50 | liczba symboli |
| `with_signature` | false | sygnatura pod symbolem |
| `with_references` | false | liczba odwołań w kodzie (najwyżej 20 nazw) |
| `exported_only`, `exclude_tests` | false | filtr widoczności i plików testów |
| `verbosity`, `format`, `fields`, `max_chars` | | jak w `Lsp` |

Wiersz wyniku: `rodzaj nazwa plik:wiersz [kontener]`; wspólny katalog trafień jest w pierwszym wierszu. Pomijane: `.git`, `node_modules`, `__pycache__`, `venv`, `.venv`, ścieżki chronione, pliki większe niż limit.

## Ulepszenia względem MCP

1. Polecenia `rename`, `implementations`, `type_definition`, `call_hierarchy`, `code_actions`, `servers`.
2. Adresowanie po nazwie (`symbol`) bez wcześniejszego wyszukiwania pozycji.
3. `diagnostics` dla wielu plików i plików zmienionych w sesji (`changed`), filtr `severity`, kontrola składni JSON, YAML, TOML i kodu bez serwera.
4. `references` z rolami i licznikami; `hover` skrócony.
5. Analiza lokalna dla Java, C#, PHP, Kotlin i Swift oraz wszystkich języków z serwerem (zarys warstwy `safety`).
6. Pula serwerów między wywołaniami: jeden proces na parę (serwer, korzeń), TypeScript i JavaScript dzielą serwer, wygaszanie po bezczynności, limit liczby, postęp indeksowania przez notatkę zadania.
7. Indeks symboli w `$DANACO_SESSION/native/lsp/index/<skrót>.json`, odświeżany po `mtime` i rozmiarze; `SearchCode` z `queries`, `fuzzy`, `with_signature`, `with_references`, `exported_only`, `exclude_tests`.
8. Wynik bez wiersza nagłówka i bez powtórzeń ścieżki korzenia.

## Interfejs `LspApi` (`api.ts`)

Integrator podłącza `api` z `index.ts` jako `services.lsp`; program korzystający pobiera go przez `context.service<LspApi>("lsp")`. Metody przyjmują `ToolContext` wywołującego i niczego nie zapisują w projekcie.

| Metoda | Wynik |
|---|---|
| `references({ symbol \| file+line+column, root, include_declaration }, context)` | `{ symbol, root, analysis, positions[] }` z polem `role` |
| `rename({ …, new_name }, context)` | `RenamePlan`: `files[].edits[]` (`line`, `column`, `end_line`, `end_column`, `new_text`), `total`, `conflicts`, `leftovers` |
| `diagnostics({ file, text?, root? }, context)` | `{ path, analysis, items[] }`; `text` sprawdza treść przed zapisem |
| `definitions({ symbol, file?, root? }, context)` | symbole z `line` i `end_line` |
| `shutdown()` | zamyka serwery języka; wywołać przy zamykaniu Code CLI |

## Ustawienia Operatora

| Zmienna | Domyślnie | Znaczenie |
|---|---|---|
| `DANACO_TOOLS_LSP_SERVERS` | `all` | `off` albo lista dozwolonych serwerów lub języków |
| `DANACO_TOOLS_LSP_COMMAND_<JĘZYK>` | brak | polecenie serwera z argumentami |
| `DANACO_TOOLS_LSP_INIT_<JĘZYK>` | brak | obiekt JSON opcji inicjalizacji serwera (np. ścieżka `tsserver`) |
| `DANACO_TOOLS_LSP_RETRY_S` | 300 | czas bez ponownych prób po nieudanym uruchomieniu serwera |
| `DANACO_TOOLS_LSP_IDLE_S` | 600 | wygaszenie serwera po bezczynności |
| `DANACO_TOOLS_LSP_MAX_SERVERS` | 4 | limit serwerów w puli |
| `DANACO_TOOLS_LSP_TIMEOUT_S` | 20 | domyślny limit pracy serwera |
| `DANACO_TOOLS_LSP_TIMEOUT_MAX_S` | 120 | górna granica `timeout_s` |
| `DANACO_TOOLS_LSP_INDEX_MAX_FILES` | 20000 | limit plików indeksu |
| `DANACO_TOOLS_LSP_FILE_BYTES_MAX` | 1048576 | limit rozmiaru pliku |

## Testy

```bash
cd /danaco-nexus/danaco-projects/danaco-code-mcp/native
bun test lsp/tests --coverage
bun run typecheck
bun core/scripts/check.ts all
```

Testy używają serwera języka w pamięci (`tests/mock-server.ts`) i jednego rzeczywistego procesu potomnego; nie korzystają z sieci ani z serwerów języka hosta.
