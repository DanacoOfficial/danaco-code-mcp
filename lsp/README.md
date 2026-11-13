# Danaco Lsp

Inteligencja kodu serwera MCP `Danaco`: `Lsp` (operacje serwerów języków) i `SearchCode` (wyszukiwanie definicji symboli).

## Działanie

- **Lsp:** `definition`, `references`, `hover`, `document_symbols`, `workspace_symbols`, `diagnostics`. Serwer języka dobierany jest po rozszerzeniu pliku spośród dostępnych na hoście (`command -v`); pozycje (wiersz i kolumna od 1) są przeliczane z jednostek UTF-16 protokołu na znaki.
- **Klient LSP:** ramki `Content-Length` po stdio, wątek odczytu, odpowiedzi na żądania serwera (`workspace/configuration` itp.), synchronizacja dokumentów (`didOpen`, pełne `didChange`), diagnostyka z `publishDiagnostics` albo z żądania `textDocument/diagnostic`.
- **Pula:** jeden proces na parę (język, korzeń projektu), ponowny start po awarii, wygaszanie po bezczynności (wątek tła), limit liczby procesów, zamknięcie przy wyjściu.
- **SearchCode:** indeks lokalny (`ast` dla Pythona, `ctags` albo wyrażenia regularne dla pozostałych języków) z pominięciem katalogów zbędnych i chronionych; przy podanym `language` i dostępnym serwerze zapytanie trafia najpierw do `workspace/symbol`.
- **Rezerwa (gdy serwer języka jest niedostępny):** bez serwera `document_symbols` i `workspace_symbols` korzystają z indeksu lokalnego, `definition` i `hover` z dokładnego dopasowania nazwy w indeksie, `references` z wystąpień słowa, `diagnostics` z kontroli składni Pythona. Wynik wskazuje źródło w polu `analysis`; nieudany serwer dodaje ostrzeżenie.
- **Podgląd:** każde wywołanie zgłasza zdarzenie `search` z `hits` (liczba i pierwsze pozycje `plik:wiersz`).

## Moduły

`servers` (języki, wykrywanie serwerów, korzeń projektu), `client` (protokół), `pool` (pula), `symbols` (indeks lokalny), `operations` (operacje i normalizacja), `tools` (ToolSpec), `program` (deklaracja).

Manifest: `PROGRAM.md`. Testy: `lsp/tests`.
