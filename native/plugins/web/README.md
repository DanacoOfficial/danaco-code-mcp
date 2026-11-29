<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
# Plugin web — Sieć

Pobieranie stron i danych spod adresów http i https z wyborem wycinka treści, pamięcią podręczną sesji i blokadą adresów lokalnych oraz prywatnych.

| | |
|---|---|
| **Nazwa** | `web` |
| **Wersja** | 1.1.0 |
| **Zakres** | program `web` |
| **Programy** | `web` |
| **Licencja** | `LICENSE` |

## Narzędzia

| Narzędzie | Program | Polecenia | Opis krótki |
|---|---|---|---|
| `Fetch` | `web` | — | Pobiera stronę albo dane spod znanego adresu http lub https i zwraca treść główną jako markdown albo wybrany wycinek: sekcję, akapity na zadany temat, tabelę, odnośniki, nagłówki odpowiedzi lub fragment JSON. Użyj, gdy adres źródła jest znany; adresy stron na dany temat znajdzie SearchWeb, a pliki lokalne czyta Read. |

Każde narzędzie ma katalog `tools/<Narzędzie>/` z plikami `tool.json`, `schema.json` i `SKILL.md`.

## Zmienne środowiska

| Zmienna | Domyślnie | Znaczenie | Źródło |
|---|---|---|---|
| `DANACO_TOOLS_WEB_ALLOWED_HOSTS` | pusta | lista hostów dozwolonych (z poddomenami); niepusta blokuje pozostałe | `web/README.md` |
| `DANACO_TOOLS_WEB_BLOCKED_HOSTS` | puste | hosty i sieci (`adres/prefiks`) zablokowane | `web/README.md` |
| `DANACO_TOOLS_WEB_FETCH_BATCH_MAX` | 10 | adresy w wywołaniu i pobrania równoległe | `web/README.md` |
| `DANACO_TOOLS_WEB_FETCH_BATCH_WORKERS` | 4 | adresy w wywołaniu i pobrania równoległe | `web/README.md` |
| `DANACO_TOOLS_WEB_FETCH_CACHE_MAX_BYTES` | 67108864 | termin ważności i rozmiar pamięci podręcznej pobrań | `web/README.md` |
| `DANACO_TOOLS_WEB_FETCH_CACHE_TTL_S` | 900 | termin ważności i rozmiar pamięci podręcznej pobrań | `web/README.md` |
| `DANACO_TOOLS_WEB_FETCH_MAX_BYTES` | 2097152 | największa pobierana treść po dekompresji | `web/README.md` |
| `DANACO_TOOLS_WEB_FETCH_MAX_REDIRECTS` | 5 | ponowienia i przekierowania | `web/README.md` |
| `DANACO_TOOLS_WEB_FETCH_RETRIES` | 1 | ponowienia i przekierowania | `web/README.md` |
| `DANACO_TOOLS_WEB_FETCH_TIMEOUT_S` | 30 | limit czasu pobrania | `web/README.md` |
| `DANACO_TOOLS_WEB_FETCH_USER_AGENT` | Danaco Code CLI | nazwa klienta i dodatkowy certyfikat CA | `web/README.md` |
| `DANACO_TOOLS_WEB_HOSTS_DENIED` | puste | hosty i sieci (`adres/prefiks`) zablokowane | `web/README.md` |
| `DANACO_TOOLS_WEB_LOCAL_ALLOWED` | wyłączona | zgoda na adresy lokalne i prywatne | `web/README.md` |
| `DANACO_TOOLS_WEB_MAX_RESPONSE_BYTES` | 2097152 | największa pobierana treść po dekompresji | `web/README.md` |
| `DANACO_TOOLS_WEB_QUERY_LIMIT` | 5 | akapity wybierane przez `query` | `web/README.md` |
| `DANACO_TOOLS_WEB_SEARCH_CACHE_TTL_S` | 900 | termin ważności wyników wyszukiwania w sesji | `web/README.md` |
| `DANACO_TOOLS_WEB_SEARCH_DEFAULT_LIMIT` | 8 | liczba wyników i długość fragmentu | `web/README.md` |
| `DANACO_TOOLS_WEB_SEARCH_ENABLED` | włączone | włączenie i adres dostawcy wyszukiwania | `web/README.md` |
| `DANACO_TOOLS_WEB_SEARCH_MAX_LIMIT` | 10 | liczba wyników i długość fragmentu | `web/README.md` |
| `DANACO_TOOLS_WEB_SEARCH_MAX_SNIPPET` | 160 | liczba wyników i długość fragmentu | `web/README.md` |
| `DANACO_TOOLS_WEB_SEARCH_URL` | https://html.duckduckgo.com/html/ | włączenie i adres dostawcy wyszukiwania | `web/README.md` |
| `DANACO_TOOLS_WEB_TIMEOUT_S` | 30 | limit czasu pobrania | `web/README.md` |
| `DANACO_TOOLS_WEB_TLS_CA_FILE` | brak | nazwa klienta i dodatkowy certyfikat CA | `web/README.md` |

Plik generowany poleceniem `bun core/scripts/plugins.ts`; zmiany wprowadza się w `plugin.source.json`, `tool.json` i `SKILL.md`.
