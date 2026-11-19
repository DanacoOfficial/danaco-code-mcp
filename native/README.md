# Narzędzia natywne Danaco Code CLI (`native/`)

Katalog zawiera natywne narzędzia Danaco Code CLI w TypeScript uruchamianym przez Bun. Serwer MCP w Pythonie (katalogi `agents`, `core`, `cron`, `files`, `git`, `lsp`, `programs`, `session`, `shell`, `tasks`, `vm`, `web` repozytorium) pozostaje bez zmian i jest specyfikacją zachowania.

## Układ

| Ścieżka | Zawartość |
|---|---|
| `native/core/` | Rdzeń: kontrakt narzędzia, wykonawca w tle, kanał doręczeń, wynik z limitem znaków, rejestr zadań `work-N`, timer długich zadań, rejestr z kontrolą nazw, strażnica ścieżek, maskowanie, dziennik audytu, pomiary, kontrole nazw, nagłówków i licencji. Opis interfejsu: `native/core/README.md`. |
| `native/safety/` | Wspólne zabezpieczenia operacji zmieniających treść. |
| `native/<program>/` | Programy: `files`, `terminal`, `web`, `tasks`, `session`, `agents`, `programs`, `vm`, `cron`, `lsp`, `git`, `verify`. Każdy katalog z narzędziami ma `index.ts` (eksport `tools`), `PROGRAM.md`, `LICENSE` i `tests/`. |
| `native/LICENSE` | Licencja; treść identyczna z `/danaco-nexus/danaco-projects/danaco-code/LICENSE`. |
| `native/index.ts` | Rejestr zbiorczy składany przez integratora. |

Programy importują wyłącznie `native/core` i `native/safety`; zależności między programami są interfejsami podłączanymi przez `context.service`.

## Zasady wykonania

1. Każde wywołanie narzędzia przechodzi przez `Executor.submit`, wraca natychmiast z identyfikatorem `work-N` i wykonuje się w tle.
2. Nie istnieje funkcja ani parametr czekający na zadanie; polecenia czekające są odrzucane.
3. Wynik trafia do agenta zdarzeniem kanału doręczeń; zadanie dłuższe niż 60 s samo rejestruje timer.
4. W kontekście najwyżej 1000 znaków wyniku (parametr `max_chars`); pełny wynik w `$DANACO_SESSION/native/results/`.
5. Zapis wyłącznie w `$DANACO_SESSION/native/`.

## Polecenia

```bash
cd /danaco-nexus/danaco-projects/danaco-code-mcp/native
. /etc/profile.d/51-danaco-cache.sh      # zmienne Bun na danaco-nexus
bun install --frozen-lockfile            # typy Bun i TypeScript do kontroli typów
bun test core                            # testy jednego katalogu
bun test core --coverage                 # z pokryciem
bun run typecheck                        # tsc --noEmit -p tsconfig.json
bun run check                            # nazwy, nagłówki, licencje (kod wyjścia 1 przy naruszeniu)
```

Każdy plik kodu zaczyna się nagłówkiem:

```
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0
```
