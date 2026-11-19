# Program Web

| | |
|---|---|
| **Klucz programu** | `web` |
| **Katalog** | `native/web` (eksport `tools` z `index.ts`) |
| **Licencja** | `native/web/LICENSE` |
| **Rola** | pobieranie stron i danych spod adresów http/https oraz wyszukiwanie w sieci |
| **Obszar sesji** | `$DANACO_SESSION/native/web/` (`cache/` — pamięć podręczna pobrań, `pages/` — pełna treść stron, `search/` — pamięć podręczna wyników wyszukiwania) |
| **Opis** | `native/web/README.md` |

## Narzędzia

| Narzędzie | Nazwa MCP | Polecenia | Licencja | Status |
|---|---|---|---|---|
| `Fetch` | `Fetch` (dawniej `danaco_web_fetch`) | — | `LICENSE` | zbudowane |
| `SearchWeb` | `SearchWeb` | — | `LICENSE` | zbudowane |

Oba narzędzia mają jedno działanie, więc nie mają parametru wyboru polecenia; odmiany działania wybierają parametry (`result_format`, `query`, `urls`, `fetch_top`).

## Zgodność z MCP

Każdy parametr MCP narzędzi `Fetch` i `SearchWeb` ma odpowiednik o tej samej nazwie, z wyjątkami:

| Element MCP | Postać natywna | Uzasadnienie |
|---|---|---|
| `save_to` (`Fetch`, `SearchWeb`) | usunięty | pełny wynik zapisuje rdzeń w `$DANACO_SESSION/native/results/work-N.txt`, pełną treść strony program w `$DANACO_SESSION/native/web/pages/`; zapis poza katalogiem sesji jest zabroniony |
| `max_bytes` (`Fetch`) | wspólny `max_chars` rdzenia | jeden limit wyniku dla wszystkich narzędzi, liczony w znakach; limit pobieranej treści ustawia Operator (`MAX_RESPONSE_BYTES`) |
| `offset` w bajtach UTF-8 (`Fetch`) | `offset` w znakach | zgodny z jednostką `max_chars` i z liczbami znaków w zarysie strony |
| `format`: `text`, `json`, `markdown`, `compact` | `text`, `json` | dane strukturalne są zawsze w `ToolResult.data`; postać `json` zwraca je razem z polem `text` |
| `cursor` (`SearchWeb`) | `cursor` jako pozycja wyniku | dostawca zwraca jedną stronę; kolejne wyniki tej strony wracają z pamięci podręcznej sesji bez żądania do dostawcy |
| `verbosity`, `fields`, `unchanged_since` | bez zmian | — |
| kanał podglądu `preview/events.jsonl` | pola `view` wyniku i `data.preview` zdarzenia `result` | zdarzenie wyniku niesie stan, cel i streszczenie pobrania; wywołanie zakończone błędem ma wyłącznie tekst `ERR kod: komunikat` (rdzeń nie przyjmuje danych podglądu od wyjątku) |
| wyłączenie `SEARCH_ENABLED=0` | `ERR disabled` oraz pominięcie `SearchWeb` w rejestrze | rejestr składa `native/index.ts` (`createRegistry`); eksport `tools` programu jest stały |

Parametry dodane względem MCP: `urls`, `query`, `query_limit`, `charset` (`Fetch`); `queries`, `fetch_top`, `exclude_sites`, `since`, `cache` (`SearchWeb`).

## Zastosowanie wymagań wspólnych

| Wymaganie | Realizacja |
|---|---|
| Zawsze w tle | narzędzia działają wyłącznie przez wykonawcę rdzenia; brak parametru oczekiwania |
| Samoczynne doręczenie | wynik wraca zdarzeniem `result`; postęp wsadu i ponowienia zgłasza notatka zadania (`context.emit`) |
| Tani wynik | limit 1000 znaków (`max_chars`); strona dłuższa niż limit wraca jako zarys, a pełna treść trafia do `$DANACO_SESSION/native/web/pages/`; `verbosity=quiet` pomija wiersz etag |
| Katalog sesji | pamięć podręczna, pełna treść stron i wyniki wyszukiwania wyłącznie w `$DANACO_SESSION/native/web/` |
| Zatrzymanie | sygnał anulowania zadania zamyka połączenie; wsad zwraca wynik częściowy |
| Uprawnienia | każde wywołanie pyta bramkę uprawnień Code CLI o żądanie sieciowe przed pierwszym połączeniem |
| Blokada adresów | adresy prywatne, lokalne i metadanych chmury odrzucane przed połączeniem, po rozwiązaniu nazwy i po każdym przekierowaniu; połączenie wyłącznie do adresów sprawdzonych (opis etapów w `README.md`) |
| Złożoność | wszystkie funkcje katalogu mają złożoność cyklomatyczną do 15 według kontroli `complexityFindings` programu `verify` |

## Pomiar względem MCP

Pomiar `bun bench/run.ts --only fetch-cached,fetch-network,search-web --repeat 7` (mediany, czas do doręczenia wyniku):

| Scenariusz | MCP | Natywnie przed poprawkami | Natywnie po poprawkach | Znaki MCP / natywnie |
|---|---|---|---|---|
| `fetch-cached` | 2,03–2,42 ms | 0,92 ms | 0,74 ms | 226 / 182 |
| `fetch-network` | 35,55–41,09 ms | 38,32 ms | 37,61 ms | 226 / 182 |
| `search-web` | 4,83–5,44 ms | 0,44 ms | 0,42 ms | 1357–1509 / 1159 |

Trafienie w pamięci podręcznej nie rozwiązuje już nazwy hosta. Czas pobrania z sieci wyznacza odpowiedź serwera (ok. 25 ms na żądanie do `example.com`); próba z połączeniami podtrzymywanymi nie skróciła go, więc każde żądanie otwiera własne połączenie do adresów sprawdzonych.
