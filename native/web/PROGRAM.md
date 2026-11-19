<!-- Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official -->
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

## Nazwy MCP → nazwy natywne

| MCP | Natywnie | Zmiana |
|---|---|---|
| `Fetch` | `Fetch` | nazwa bez zmian; usunięte `save_to` i `max_bytes`, `offset` liczony w znakach |
| `SearchWeb` | `SearchWeb` | nazwa bez zmian; usunięte `save_to` i `cursor` |

## Zastosowanie wymagań wspólnych

| Wymaganie | Realizacja |
|---|---|
| Zawsze w tle | narzędzia działają wyłącznie przez wykonawcę rdzenia; brak parametru oczekiwania |
| Samoczynne doręczenie | wynik wraca zdarzeniem `result`; postęp wsadu i ponowienia zgłasza notatka zadania (`context.emit`) |
| Tani wynik | limit 1000 znaków (`max_chars`); strona dłuższa niż limit wraca jako zarys, a pełna treść trafia do `$DANACO_SESSION/native/web/pages/` |
| Katalog sesji | pamięć podręczna, pełna treść stron i wyniki wyszukiwania wyłącznie w `$DANACO_SESSION/native/web/` |
| Zatrzymanie | sygnał anulowania zadania zamyka połączenie; wsad zwraca wynik częściowy |
| Uprawnienia | każde wywołanie pyta bramkę uprawnień Code CLI o żądanie sieciowe przed pierwszym połączeniem |
