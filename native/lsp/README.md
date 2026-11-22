<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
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

Pierwszy wiersz wyniku zawiera licznik, źródło (`pyright-langserver`, `index`, `text`, `outline`, `syntax`) i korzeń; ścieżki w dalszych wierszach są względne wobec korzenia. Korzeń równy katalogowi roboczemu jest pomijany (` w <korzeń>` nie występuje), korzeń wewnątrz katalogu roboczego jest zapisany względnie, pozostałe bezwzględnie; `data.root` jest zawsze bezwzględny. Bez serwera, przy błędzie serwera albo po `timeout_s` wynik pochodzi z analizy lokalnej, a przyczyna jest w pierwszym wierszu; serwer uruchomiony przez wywołanie rozgrzewa się dalej i obsługuje następne wywołania.

Polecenie `servers` jest poleceniem sterującym rdzenia (`control`): nie stoi w kolejce za innymi zadaniami.

## Serwery języka

| Zagadnienie | Zachowanie |
|---|---|
| Proces | Serwer jest procesem usługowym rdzenia (`context.processes`), nie procesem `node:child_process`. Nazwa: `lsp-<program>-<8 znaków skrótu korzenia>`, przy zajętej nazwie z przyrostkiem `-2`, `-3`. Stan w `$DANACO_SESSION/native/services/<nazwa>.json`, wyjście błędów serwera w `services/<nazwa>.stderr`. |
| Koniec procesu | Wygaszenie puli po `DANACO_TOOLS_LSP_IDLE_S`, limit `DANACO_TOOLS_LSP_MAX_SERVERS`, `api.shutdown()`, `Executor.shutdown()` rdzenia, `executor.stopService(nazwa)` Operatora; proces bez wejścia i wyjścia przez `IDLE_S` + 120 s zatrzymuje rdzeń. |
| Odmowa uruchomienia | Błąd rdzenia (`service_limit`, `spawn_failed`) daje wynik z analizy lokalnej z przyczyną w pierwszym wierszu i okres bez ponownych prób (`DANACO_TOOLS_LSP_RETRY_S`). |
| Koniec serwera z błędem | Uwaga w pierwszym wierszu zawiera ostatni wiersz wyjścia błędów serwera. |
| Ładowanie projektu | Klient śledzi prace serwera (`$/progress` `begin` i `end`, `experimental/serverStatus`). Odpowiedź pusta albo błędna z okresu ładowania jest ponawiana po jego zakończeniu w budżecie `timeout_s`; odpowiedź niepusta z okresu ładowania jest ponawiana jeden raz, o ile ładowanie skończy się w 5 s. |
| Pliki nieznane serwerowi | `references` i `rename` otwierają w serwerze do 60 plików projektu zawierających nazwę (wykaz z `rg`), aby odpowiedź nie pomijała plików, których serwer jeszcze nie wczytał. |
| Zgodność z dyskiem | Przed każdym użyciem serwera dokumenty otwarte wcześniej są porównywane z dyskiem (czas zmiany i rozmiar): plik zmieniony dostaje nową treść, usunięty jest zamykany. |
| Diagnostyka | Serwer z `diagnosticProvider` jest odpytywany; pozostałe publikują diagnostykę. Gdy po zmianie treści serwer bez prac w toku milczy 1,5 s, obowiązuje ostatnia publikacja dokumentu (serwery pomijające publikację niezmienionej diagnostyki). |
| Zatrzymanie zadania | `context.signal` anuluje żądanie po stronie serwera (`$/cancelRequest`) i kończy oczekiwanie na uruchomienie serwera oraz na diagnostykę. |
| TypeScript bez zależności | `typescript-language-server` w projekcie bez `node_modules/typescript` dostaje bibliotekę `tsserver` hosta (program `tsserver` z `PATH`) w `initializationOptions.tsserver.path`; `DANACO_TOOLS_LSP_INIT_TYPESCRIPT` ma pierwszeństwo. |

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
6. Pula serwerów między wywołaniami: jeden proces usługowy rdzenia na parę (serwer, korzeń) z własnym `TMPDIR` (`$TMPDIR/danaco-lsp-*`, a gdy `TMPDIR` sesji nie istnieje albo nie przyjmuje zapisu, katalog `danaco-lsp-*` w katalogu tymczasowym systemu; bez obu serwer startuje z odziedziczonym `TMPDIR`) usuwanym po zakończeniu procesu, TypeScript i JavaScript dzielą serwer, wygaszanie po bezczynności, limit liczby, postęp indeksowania przez notatkę zadania, ponowienie żądania po zakończeniu ładowania projektu.
7. Indeks symboli w `$DANACO_SESSION/native/lsp/index/<skrót>.json`, odświeżany po `mtime` i rozmiarze; `SearchCode` z `queries`, `fuzzy`, `with_signature`, `with_references`, `exported_only`, `exclude_tests`.
8. Wynik bez wiersza nagłówka i bez powtórzeń ścieżki korzenia; korzeń równy katalogowi roboczemu pominięty.
9. Sygnatura `hover` zapisana przez serwer w wielu wierszach jest łączona w jeden wiersz.

## Interfejs `LspApi` (`api.ts`)

Integrator podłącza `api` z `index.ts` jako `services.lsp`; program korzystający pobiera go przez `context.service<LspApi>("lsp")`. Metody przyjmują `ToolContext` wywołującego i niczego nie zapisują w projekcie.

| Metoda | Wynik |
|---|---|
| `references({ symbol \| file+line+column, root, include_declaration }, context)` | `{ symbol, root, analysis, positions[] }` z polem `role` |
| `rename({ …, new_name }, context)` | `RenamePlan`: `files[].edits[]` (`line`, `column`, `end_line`, `end_column`, `new_text`), `total`, `conflicts`, `leftovers` |
| `diagnostics({ file, text?, root? }, context)` | `{ path, analysis, items[] }`; `text` sprawdza treść przed zapisem |
| `definitions({ symbol, file?, root? }, context)` | symbole z `line` i `end_line` |
| `shutdown()` | zamyka serwery języka; wywołać przy zamykaniu Code CLI |

`languageService(api)` (eksport z `index.ts`) zwraca interfejs `LanguageService` narzędzia `CodeRename` (`rename`, `diagnostics`; wiersze i kolumny od 1, ścieżki bezwzględne, `null` przy braku serwera, błędzie albo limicie czasu) zbudowany na `LspApi`. Integrator podłącza go jako `services.lsp` dla `CodeRename`; testy z rzeczywistymi serwerami używają tej samej drogi.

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
| `DANACO_TOOLS_LSP_DIAGNOSTICS_QUIET_MS` | 1500 | cisza serwera bez prac w toku (ms, co najmniej 50), po której obowiązuje ostatnia publikacja diagnostyki dokumentu; skraca czas kontroli po zapisie `Edit`, `Write` i `NotebookEdit` dla szybkich serwerów języka |

## Testy

```bash
cd /danaco-nexus/danaco-projects/danaco-code-mcp/native
bun test lsp
bun run typecheck
bun core/scripts/check.ts all
```

| Plik | Zakres |
|---|---|
| `tests/units.test.ts` | protokół, klient, pula, ustawienia, symbole, proces usługowy rdzenia jako serwer |
| `tests/server.test.ts` | polecenia `Lsp` i `SearchCode` na serwerze w pamięci (`tests/mock-server.ts`) |
| `tests/lifecycle.test.ts` | ładowanie projektu, zgodność dokumentów z dyskiem, zatrzymanie zadania, odmowa uruchomienia, zapis korzenia |
| `tests/local.test.ts` | analiza lokalna bez serwera |
| `tests/real.test.ts` | rzeczywiste serwery hosta: `pyright-langserver`, `typescript-language-server`, `gopls`, `clangd`, `rust-analyzer`; `Lsp` oraz `CodeRename` (plan i wykonanie) przez `languageService`. Test serwera, którego nie ma w `PATH`, jest pomijany z przyczyną w nazwie. |

Testy nie korzystają z sieci. Katalogi próbne powstają w `$TMPDIR` i są usuwane po każdym teście. `tests/real.test.ts` przekazuje serwerom pusty `TMPDIR` i po ich zamknięciu sprawdza, że nic w nim nie zostało.
