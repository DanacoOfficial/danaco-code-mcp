<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
<!-- -->
<!-- Module:           services/lsp/README.md -->
<!-- Responsibility:   Documents README.md. -->
<!-- Dependencies:     none -->
<!-- Author:           Danaco Official -->
<!-- Version:          1.0.0, 2026-12-05 -->
<!-- License:          see the LICENSE file or https://www.danaco-group.pl -->
# Danaco Lsp

Inteligencja kodu serwera MCP `Danaco`: `Lsp` (operacje serwerów języków) i `SearchCode` (wyszukiwanie definicji symboli).

## Działanie

- **Lsp:** `definition`, `references`, `hover`, `document_symbols`, `workspace_symbols`, `diagnostics`. Serwer języka dobierany jest po rozszerzeniu pliku spośród dostępnych na hoście (`command -v`); pozycje (wiersz i kolumna od 1) są przeliczane z jednostek UTF-16 protokołu na znaki.
- **Klient LSP:** ramki `Content-Length` po stdio, wątek odczytu, odpowiedzi na żądania serwera (`workspace/configuration` i tym podobne), synchronizacja dokumentów (`didOpen`, pełne `didChange`), diagnostyka z `publishDiagnostics` albo z żądania `textDocument/diagnostic`.
- **Pula:** jeden proces na parę (język, korzeń projektu), ponowny start po awarii, wygaszanie po bezczynności (wątek tła), limit liczby procesów, zamknięcie przy wyjściu.
- **SearchCode:** indeks lokalny (`ast` dla Pythona, `ctags` albo wyrażenia regularne dla pozostałych języków) z pominięciem katalogów zbędnych i chronionych; przy podanym `language` i dostępnym serwerze zapytanie trafia najpierw do `workspace/symbol`.
- **Rezerwa (gdy serwer języka jest niedostępny):** bez serwera `document_symbols` i `workspace_symbols` korzystają z indeksu lokalnego, `definition` i `hover` z dokładnego dopasowania nazwy w indeksie, `references` z wystąpień słowa, `diagnostics` z kontroli składni Pythona. Wynik wskazuje źródło w polu `analysis`; nieudany serwer dodaje ostrzeżenie.
- **Podgląd:** każde wywołanie zgłasza zdarzenie `search` z `hits` (liczba i pierwsze pozycje `plik:wiersz`).

## Moduły

`servers` (języki, wykrywanie serwerów, korzeń projektu), `client` (protokół), `pool` (pula), `symbols` (indeks lokalny), `operations` (operacje i normalizacja), `tools` (ToolSpec), `program` (deklaracja).

Manifest: `program.md`. Testy: `lsp/tests`.

<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- Support: support@danaco-group.pl -->
