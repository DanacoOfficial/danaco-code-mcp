<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
# Program `web` — narzędzia `Fetch` i `SearchWeb`

Natywne odpowiedniki narzędzi MCP z katalogu `/danaco-nexus/danaco-projects/danaco-code-mcp/web`. Kod leży w `/danaco-nexus/danaco-projects/danaco-code-mcp/native/web`, importuje wyłącznie `native/core` i nie ma zależności wykonawczych poza biblioteką standardową Bun/Node. Eksport: `tools` (definicje dla rejestru) oraz `webTools(deps)` (definicje z zaślepką rozwiązywania nazw do testów).

## Wykaz narzędzi

| Narzędzie | Działanie | Skutek uboczny |
|---|---|---|
| `Fetch` | pobiera jeden albo wiele adresów http/https i zwraca treść właściwą, jej fragment, zarys, nagłówki, odnośniki, tabele albo metadane | `network` |
| `SearchWeb` | wyszukuje w sieci (HTML DuckDuckGo bez klucza API) i zwraca tytuł, adres i fragment; na żądanie także treść pierwszych wyników | `network` |

Narzędzia nie mają poleceń (`action`); wspólny parametr `max_chars` (domyślnie 1000) dodaje rdzeń.

## Parametry `Fetch`

| Parametr | Typ | Znaczenie | Domyślnie |
|---|---|---|---|
| `url` | string | adres http/https; adres bez schematu dostaje `https://` | wymagany, gdy brak `urls` |
| `urls` | string[] | adresy pobierane równolegle w jednym wyniku (razem z `url` do 10) | brak |
| `query` | string | zapytanie tekstowe; wynik to najtrafniejsze akapity z nagłówkami sekcji | brak |
| `query_limit` | integer 1–20 | liczba akapitów wybieranych przez `query` | 5 |
| `method` | `GET`, `HEAD` | metoda; `HEAD` wymaga `result_format` `headers` albo `meta` | `GET` |
| `result_format` | `markdown`, `text`, `raw`, `headers`, `links`, `headings`, `meta`, `tables` | postać wyniku | `markdown` |
| `table` | integer ≥ 1 | numer tabeli przy `result_format=tables` | wszystkie |
| `main_only` | boolean | tylko treść główna | `true` |
| `links` | `inline`, `list`, `none` | zapis odnośników | `inline` |
| `images` | `drop`, `alt` | zapis obrazów | `alt` |
| `section` | string | tekst nagłówka sekcji do zwrócenia (HTML i dokumenty markdown) | cała strona |
| `find` | string | wyrażenie regularne; tylko pasujące akapity z kontekstem | brak |
| `find_context` | integer 0–10 | akapity kontekstu wokół trafienia `find` | 1 |
| `json_path` | string | wycinek treści JSON (`items[0].name`, `data[*].id`) | cała treść |
| `outline_first` | boolean | `true` zawsze zarys, `false` zawsze treść | zarys, gdy treść przekracza limit znaków |
| `offset` | integer ≥ 0 | początek fragmentu wyniku w znakach | 0 |
| `timeout_s` | number 1–300 | limit czasu pobrania jednego adresu | 30 |
| `follow_redirects` | boolean | podążanie za przekierowaniami z ponowną kontrolą hosta | `true` |
| `cache` | `use`, `revalidate`, `bypass`, `only` | tryb pamięci podręcznej sesji | `use` |
| `retries` | integer 0–5 | ponowienia po błędzie sieci, 429 i 5xx | 1 |
| `links_filter` | string | wyrażenie zawężające odnośniki przy `result_format=links` | brak |
| `same_host` | boolean | tylko odnośniki do tego samego hosta | `false` |
| `charset` | string | wymuszone kodowanie znaków | wykrywane |
| `headers` | object | nagłówki żądania z listy dozwolonej (`Accept`, `Accept-Language`, `Cache-Control`, `If-None-Match`, `If-Modified-Since`, `Range`, `Referer`, `User-Agent`) | brak |
| `unchanged_since` | string | etag poprzedniego wyniku; zgodny daje `= <etag>` bez treści (także dla wsadu `urls`) | brak |
| `verbosity` | `quiet`, `normal`, `verbose` | `quiet`: sama treść bez wiersza etag; `verbose`: dodatkowy wiersz `HTTP 200 · typ · kodowanie · N B · cache stan · N ms · → adres końcowy` | `normal` |
| `format` | `text`, `json` | `json`: dane strukturalne wyniku z polem `text` | `text` |
| `fields` | string[] | nazwy pól postaci `json`; nieznana nazwa to błąd z wykazem dostępnych pól | wszystkie |

Postać wyniku: pierwszy wiersz `@ etag=<12 znaków>`, dalej treść. Zarys ma wiersze `tytuł:`, `zn.:`, `sekcje (zn.):` (nagłówki z wcięciem poziomu i liczbą znaków sekcji), `początek:` oraz `pełna treść: <ścieżka bezwzględna>`. Wsad: blok `=== <adres>` na każdy adres; treść ponad udział znaków kończy wiersz `[+N zn.; pełna treść: <ścieżka>]`, wliczany do udziału adresu, ale zajmujący najwyżej jego połowę (dłuższa ścieżka katalogu sesji skraca pokazaną treść zamiast ucinać dalsze adresy), błąd adresu to wiersz `ERR kod: komunikat`.

## Parametry `SearchWeb`

| Parametr | Typ | Znaczenie | Domyślnie |
|---|---|---|---|
| `query` | string do 500 znaków | zapytanie | wymagane, gdy brak `queries` |
| `queries` | string[] | kilka zapytań (razem z `query` do 5); wyniki scalone bez powtórzonych adresów | brak |
| `limit` | integer 1–10 | największa liczba wyników | 8 |
| `site` | string | domena, do której zawęża się wyszukiwanie | cała sieć |
| `exclude_sites` | string[] | domeny pomijane w wynikach | brak |
| `since` | `day`, `week`, `month`, `year` | największy wiek wyników | bez ograniczenia |
| `lang` | string | kod języka (`pl`, `en-US`) | ustawienie dostawcy |
| `fetch_top` | integer 0–5 | liczba pierwszych wyników, których treść jest pobierana i wstawiana pod tytułem | 0 |
| `cache` | `use`, `bypass` | pamięć podręczna wyników w sesji | `use` |
| `unchanged_since` | string | etag poprzedniego wyniku | brak |
| `cursor` | string (cyfry) | pozycja z wiersza `+M: cursor=N` poprzedniego wyniku; kolejne wyniki tych samych zapytań z pamięci podręcznej sesji | brak |
| `verbosity` | `quiet`, `normal`, `verbose` | `quiet`: jeden wiersz na wynik bez fragmentów i bez etag; `verbose`: wiersz `dostawca: host · z pamięci podręcznej: n/m` | `normal` |
| `format`, `fields` | jak w `Fetch` | postać `json` i wybór pól (`queries`, `count`, `results`, `provider`, `cached`, `etag`, `next_cursor`, `text`) | `text`, wszystkie |

Postać wyniku: `@ etag=…`, potem dwa wiersze na pozycję: `N. tytuł — adres` (adres bez `https://`, bez parametrów śledzących i fragmentu) oraz fragment do 160 znaków. Przy `fetch_top` fragment zastępują akapity strony najtrafniejsze dla zapytania, a gdy żaden akapit nie pasuje — pierwszy akapit strony. Gdy wyników jest więcej niż `limit`, ostatni wiersz to `+M: cursor=N`.

## Ulepszenia względem MCP

| Obszar | MCP | Natywnie |
|---|---|---|
| Wybór treści | `section`, `find` (wyrażenie regularne) | dodatkowo `query`: ranking BM25 akapitów z dopasowaniem odmian słów i bez znaków diakrytycznych; odnośniki wybranych akapitów jako przypisy numerowane bez powtórzeń |
| Długa strona | pierwsze 9500 bajtów, dalej kolejne wywołania z `offset` | zarys z rozmiarami sekcji i ścieżką pełnej treści; następne wywołanie (`section`, `query`, `find`) czyta z pamięci podręcznej sesji bez sieci |
| Wiele adresów | jedno wywołanie na adres | `urls`: do 10 adresów równolegle, podział limitu znaków, wspólne `query`, błąd przy adresie zamiast błędu całości |
| Dokumenty markdown | tekst bez struktury | nagłówki `#` (poza blokami kodu) działają z `section`, `query` i zarysem |
| Treść główna | nawigacja, stopki, formularze | dodatkowo platformy zgody, bloki polecane i sponsorowane, logowanie, spisy treści |
| Adres | wymagany schemat | adres bez schematu dostaje `https://` (zgodne z zapisem adresów w `SearchWeb`) |
| Wyszukiwanie | jedno zapytanie, trzy wiersze na wynik, fragment do 400 znaków | `queries`, `fetch_top`, `exclude_sites`, `since`; dwa wiersze na wynik, fragment do 160 znaków, adres bez parametrów śledzących; pamięć podręczna wyników w sesji |
| Pamięć podręczna | katalog wspólny serwera | wyłącznie `$DANACO_SESSION/native/web/`; odpowiedź przekierowania bez podążania nie korzysta z wpisu strony docelowej |
| Blokada adresów | kontrola hosta i adresów | bez zmian zakresu (adresy prywatne, lokalne, metadane chmury; kontrola po rozwiązaniu nazwy i po każdym przekierowaniu; połączenie wyłącznie z adresami sprawdzonymi) oraz lista hostów dozwolonych Operatora |
| Zatrzymanie | limit czasu | sygnał anulowania zadania zamyka połączenie od razu |
| Wynik | nagłówek etag, treść, wiersze sterujące z plikiem nadwyżki | etag i treść; nadwyżkę zapisuje rdzeń; ostrzeżenie o uciętym pobraniu w drugim wierszu |
| Tryb `cache=only` | rozwiązuje nazwę hosta przed odczytem | bez sieci: bez zapytania DNS i bez połączenia |
| Ranking `query` | brak | odmiany przez wspólny początek słowa (od 4 znaków, końcówka do 4; od 6 znaków końcówka do 5, np. install i installation) |

Parametry MCP pominięte: `save_to` i `max_bytes` (limit znaków i plik pełnego wyniku zapewnia rdzeń; uzasadnienie w `PROGRAM.md`). Kanał podglądu MCP (`preview/events.jsonl`) zastępują pola `view` wyniku i `data.preview` zdarzenia `result`: `kind`, `tool`, `state`, `target`, `summary`, a dla pojedynczego pobrania także `status` i `bytes`.

## Ochrona adresów (SSRF)

| Etap | Kontrola |
|---|---|
| Adres wejściowy | schemat wyłącznie http/https, bez danych uwierzytelniających i znaków sterujących; host normalizowany (zapis dziesiętny i szesnastkowy IPv4 staje się adresem IP) |
| Przed pamięcią podręczną | listy hostów Operatora, nazwy `localhost` i metadanych chmury oraz adres IP podany wprost; trafienie w pamięci podręcznej nie rozwiązuje nazwy i nie otwiera połączenia |
| Po rozwiązaniu nazwy | każdy adres IP odpowiedzi DNS: prywatny, lokalny, pętli zwrotnej, łącza lokalnego, metadanych chmury, IPv4 ukryty w IPv6 (mapowany, 6to4, Teredo, NAT64); jeden adres niepubliczny blokuje całość |
| Połączenie | wyłącznie do adresów sprawdzonych (`lookup` połączenia zwraca listę z kontroli), więc zmiana odpowiedzi DNS między kontrolą a połączeniem nie zmienia celu; każde żądanie otwiera własne połączenie (bez puli połączeń), a zmienne serwera pośredniczącego nie zmieniają trasy |
| Przekierowanie | adres z `Location` przechodzi całą kontrolę od nowa (schemat, nazwa, rozwiązanie, adresy); niepoprawny `Location` to `ERR network` |
| Ponowienie | każda próba rozwiązuje nazwę i sprawdza adresy od nowa |

Zmiana list hostów Operatora unieważnia wpisy pamięci podręcznej (listy wchodzą do klucza wpisu).

## Ustawienia Operatora

Zmienne `DANACO_TOOLS_WEB_<NAZWA>`; agent nie ma parametru, który je zmienia.

| Zmienna | Znaczenie | Domyślnie |
|---|---|---|
| `ALLOWED_HOSTS` | lista hostów dozwolonych (z poddomenami); niepusta blokuje pozostałe | pusta |
| `BLOCKED_HOSTS`, `HOSTS_DENIED` | hosty i sieci (`adres/prefiks`) zablokowane | puste |
| `MAX_RESPONSE_BYTES` (`FETCH_MAX_BYTES`) | największa pobierana treść po dekompresji | 2097152 |
| `TIMEOUT_S` (`FETCH_TIMEOUT_S`) | limit czasu pobrania | 30 |
| `LOCAL_ALLOWED` | zgoda na adresy lokalne i prywatne | wyłączona |
| `FETCH_CACHE_TTL_S`, `FETCH_CACHE_MAX_BYTES` | termin ważności i rozmiar pamięci podręcznej pobrań | 900, 67108864 |
| `FETCH_RETRIES`, `FETCH_MAX_REDIRECTS` | ponowienia i przekierowania | 1, 5 |
| `FETCH_BATCH_MAX`, `FETCH_BATCH_WORKERS` | adresy w wywołaniu i pobrania równoległe | 10, 4 |
| `QUERY_LIMIT` | akapity wybierane przez `query` | 5 |
| `FETCH_USER_AGENT`, `TLS_CA_FILE` | nazwa klienta i dodatkowy certyfikat CA | `Danaco Code CLI`, brak |
| `SEARCH_ENABLED`, `SEARCH_URL` | włączenie i adres dostawcy wyszukiwania | włączone, `https://html.duckduckgo.com/html/` |
| `SEARCH_CACHE_TTL_S` | termin ważności wyników wyszukiwania w sesji | 900 |
| `SEARCH_DEFAULT_LIMIT`, `SEARCH_MAX_LIMIT`, `SEARCH_MAX_SNIPPET` | liczba wyników i długość fragmentu | 8, 10, 160 |

Pełny wykaz z wartościami domyślnymi: stała `WEB_DEFAULTS` w `/danaco-nexus/danaco-projects/danaco-code-mcp/native/web/config.ts`.

## Testy

```bash
cd /danaco-nexus/danaco-projects/danaco-code-mcp/native
bun test web --coverage
```

Testy nie korzystają z sieci: strony podaje lokalny serwer testu (`tests/helpers.ts`), nazwy hostów rozwiązuje zaślepka, a dostawcę wyszukiwania zastępuje trasa `/find` tego serwera. `tests/policy.test.ts` sprawdza blokadę adresów po przekierowaniu i po rozwiązaniu nazwy z podmienioną funkcją wysyłki (`FetchOptions.send`), `tests/parity.test.ts` — parametry wspólne MCP, `cursor` i funkcje po rozbiciu.
