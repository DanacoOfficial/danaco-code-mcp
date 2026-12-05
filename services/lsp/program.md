<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
<!-- -->
<!-- Module:           services/lsp/program.md -->
<!-- Responsibility:   Documents program.md. -->
<!-- Dependencies:     none -->
<!-- Author:           Danaco Official -->
<!-- Version:          1.0.0, 2026-12-05 -->
<!-- License:          see the LICENSE file or https://www.danaco-group.pl -->
# Program lsp

Klucz: `lsp` · pakiet: `danaco_lsp` · tytuł: Danaco Lsp · obszar ustawień: `LSP` · status: nowy (taksonomia nazw, sekcja „Programy nowe: Cron, Lsp”, narzędzia Lsp i Search Code).

## Narzędzia

| Nazwa w programie | Po build | Podgląd | Status |
|---|---|---|---|
| Lsp | `Lsp` | podgląd wyszukiwania (`search` z `hits`) | zbudowane — operacje: definition, references, hover, document_symbols, workspace_symbols, diagnostics |
| Search Code | `SearchCode` | podgląd wyszukiwania (`search` z `hits`, `pattern`, `path`) | zbudowane |

Operacje `implementations` z taksonomii nazw (sekcja „Programy nowe: Cron, Lsp”) nie są częścią tego wydania — zakres według zlecenia etapu budowy programów nowych.

## Serwery języków (R12)

| Język | Rozszerzenia | Serwer (kolejność preferencji) |
|---|---|---|
| python | `.py`, `.pyi` | `pyright-langserver`, `pylsp`, `jedi-language-server` |
| typescript | `.ts`, `.tsx`, `.mts`, `.cts` | `typescript-language-server` |
| javascript | `.js`, `.jsx`, `.mjs`, `.cjs` | `typescript-language-server` |
| go | `.go` | `gopls` |
| rust | `.rs` | `rust-analyzer` |
| c, cpp | `.c`, `.h`, `.cc`, `.cpp`, `.cxx`, `.hpp`, `.hh`, `.hxx` | `clangd` |

Serwer jest uruchamiany przy pierwszym użyciu jako proces stdio LSP, współdzielony przez parę (język, korzeń projektu), wygaszany po bezczynności i ograniczony liczbą procesów. Bez serwera (albo przy awarii) działa rezerwa lokalna: `ast` dla Pythona, `ctags` (gdy dostępny) i wyrażenia regularne dla pozostałych języków. Pole wyniku `analysis` podaje źródło: `lsp`, `ast`, `ctags`, `regex`, `index` albo `text`.

## Ochrona i odporność

- Lokalizacje i symbole z plików chronionych (`mcp_guard.is_protected`) są odrzucane w wynikach serwera; wiersze takich plików nie są czytane; `hover` jest pusty, gdy definicja symbolu leży w pliku chronionym. Wynik przechodzi przez `mask_result`. Korzeń projektu przechodzi przez `check_path`.
- Indeks lokalny, `SearchCode` i synchronizacja dokumentów czytają tylko zwykłe pliki do 1 MB (bez potoków i urządzeń).
- Zapis do serwera idzie przez osobny wątek i kolejkę, więc serwer niereagujący nie blokuje wywołań; żądania mają limit czasu. `close()` kończy całą grupę procesów serwera i jest wykonywane poza blokadą puli.
- `rust-analyzer` dostaje ustawienia bez skryptów budowania i makr proceduralnych. Pozostałe serwery (gopls, typescript-language-server, clangd, pyright) mogą wykonywać kod projektu zgodnie ze swoją konfiguracją — nie używaj ich na niezaufanych repozytoriach.

## Zdarzenia podglądu

| Rodzaj | Kiedy | Pola |
|---|---|---|
| `search` | po każdym wywołaniu `Lsp` i `SearchCode` | `hits` (`count`, `first` jako `plik:wiersz`), `pattern`, `path`, `analysis` |

## Zmienne

| Zmienna | Znaczenie | Domyślnie |
|---|---|---|
| `DANACO_CODE_MCP_LSP_ENABLED` | włączenie programu | 1 |
| `DANACO_CODE_MCP_LSP_SERVERS` | `off` wyłącza uruchamianie serwerów języków (zostaje rezerwa lokalna) | auto |
| `DANACO_CODE_MCP_LSP_IDLE_S` | bezczynność, po której serwer jest zamykany (s) | 300 |
| `DANACO_CODE_MCP_LSP_MAX_SERVERS` | najwyżej tyle jednoczesnych procesów serwerów | 4 |

## Testy

`PYTHONDONTWRITEBYTECODE=1 python3 -m pytest -q -p no:cacheprovider lsp/tests` — testy używają serwera próbnego (`tests/fake_server.py`); test z `pyright-langserver` jest pomijany, gdy serwera brak.

<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- Support: support@danaco-group.pl -->
