<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
<!-- -->
<!-- Module:           services/web/program.md -->
<!-- Responsibility:   Documents program.md. -->
<!-- Dependencies:     none -->
<!-- Author:           Danaco Official -->
<!-- Version:          1.0.0, 2026-12-05 -->
<!-- License:          see the LICENSE file or https://www.danaco-group.pl -->
# Program web

Manifest programu Web serwera Danaco (kontrakt programu v1, `docs/architecture/program-contract-v1.md`). Klucz programu: `web`; pakiet: `web/danaco_web`.

## Narzędzia

| Nazwa w programie | Po build | Źródłowa | Podgląd | Status |
|---|---|---|---|---|
| `Fetch` (`fetch.FETCH`) | `Fetch` | `danaco_web_fetch` | `preview.emit("web", "Fetch", target=url, summary="HTTP kod · typ · N B", status=kod HTTP, bytes=rozmiar)` po każdym pobraniu (także z błędem HTTP i ze stanem `error`; pobranie wsadowe: jedno zdarzenie na adres) | port bez zmiany funkcji |
| `SearchWeb` (`search.SEARCH`) | `SearchWeb` | — (nowe) | `preview.emit("web", "SearchWeb", target=zapytanie, summary="N wyników", hits={"count": N, "first": [do 3 pierwszych adresów]})`; przy błędzie stan `error` | nowe |

## Moduły pakietu

| Moduł | Źródło | Zawartość |
|---|---|---|
| `danaco_web/http.py` | `web_http.py` | transport HTTP, ochrona SSRF, pamięć podręczna (port; zmieniono nazwy zmiennych i `DEFAULT_USER_AGENT`) |
| `danaco_web/render.py` | `web_render.py` | dekodowanie, konwersja HTML na markdown/tekst/tabele (port) |
| `danaco_web/fetch.py` | `danaco-web-mcp.py` | schemat i obsługa `Fetch`, zdarzenia podglądu |
| `danaco_web/search.py` | — | `SearchWeb`: żądanie do dostawcy, parser wyników, schemat |
| `danaco_web/program.py` | — | `program()` dla `registry`; lista narzędzi z uwzględnieniem `SEARCH_ENABLED` |

## Zmienne (`DANACO_CODE_CLI_TOOLS_WEB_*`)

| Zmienna | Domyślna | Działanie |
|---|---|---|
| `ENABLED` | 1 | `0` wyłącza cały program (obsługa w rdzeniu) |
| `SEARCH_ENABLED` | 1 | `0` usuwa `SearchWeb` z listy narzędzi |
| `SEARCH_URL` | `https://html.duckduckgo.com/html/` | adres dostawcy wyszukiwania; przechodzi te same kontrole SSRF co `Fetch` |
| `FETCH_MAX_BYTES`, `FETCH_TIMEOUT_S`, `FETCH_CACHE_TTL_S`, `FETCH_MAIN_ONLY`, `FETCH_LINKS`, `FETCH_IMAGES`, `FETCH_OUTLINE_THRESHOLD`, `FETCH_REVALIDATE`, `FETCH_BATCH`, `FETCH_BATCH_MAX`, `FETCH_RETRIES`, `FETCH_COMPRESSION`, `FETCH_PAGE_BYTES`, `PROGRESS_MIN_BYTES` | jak w źródle | ustawienia pobierania (dotyczą też klienta HTTP `SearchWeb`) |
| `FETCH_USER_AGENT` | `Danaco Code CLI` | nagłówek User-Agent; domyślnie ogólna nazwa klienta, bez adresów e-mail |
| `LOCAL_ALLOWED`, `HOSTS_DENIED` | 0, puste | zasady adresów (SSRF) wspólne dla `Fetch` i `SearchWeb` |

## Testy

`PYTHONDONTWRITEBYTECODE=1 python3 -m pytest -q -p no:cacheprovider web/tests`

| Plik | Zakres |
|---|---|
| `test_web_http.py`, `test_web_render.py`, `test_web_tables.py`, `test_web_mcp.py` | testy źródłowe `Fetch` (lokalny serwer HTTP, bez sieci zewnętrznej) |
| `test_web_search.py` | parser na plikach-wzorcach `tests/fixtures/search`, żądanie, SSRF, wyłączanie zmienną, podgląd `SearchWeb` |
| `test_web_preview.py` | zdarzenia podglądu `Fetch` |

Test z `openssl` jest pomijany przy braku programu (`skipUnless`). Żaden test nie wymaga repozytorium konfiguracji ani sieci zewnętrznej.

<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- Support: support@danaco-group.pl -->
