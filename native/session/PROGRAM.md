<!-- Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official -->
# Program Session

| | |
|---|---|
| **Klucz programu** | `session` |
| **Katalog** | `native/session` (eksport `tools` z `index.ts`) |
| **Licencja** | `native/session/LICENSE` |
| **Rola** | pulpit sesji (`Status`) i raport z wykonanych prac (`Report`) |
| **Obszar sesji** | `$DANACO_SESSION/native/session/` (`status.json`, `report/items.jsonl`, `report/meta.json`, `report/report.<md|html|json>`) |
| **Podkatalogi programu** | `native/session/operator` (`SessionCost`, `SessionAudit`, `SessionPolicy`) — manifest szczegółowy i plik licencji w tym katalogu |

## Narzędzia

| Narzędzie | Nazwa MCP | Polecenia | Licencja | Status |
|---|---|---|---|---|
| `Report` | `Report` (`danaco_report`) | `render`, `add`, `show`, `stats`, `config`, `activity`, `export` | `LICENSE` | zbudowane |
| `Status` | `Status` (`danaco_status`) | — | `LICENSE` | zbudowane |
| `SessionCost` | brak (nowe; rozszerza koszt z `AgentList` na całą sesję) | `summary`, `breakdown`, `budget`, `timeline`, `export` | `operator/LICENSE` | zbudowane |
| `SessionAudit` | brak (nowe; rozszerza `stats` i `activity` narzędzia `Report`) | `verify`, `extract`, `denials`, `anomalies`, `stats`, `anchor`, `export` | `operator/LICENSE` | zbudowane |
| `SessionPolicy` | brak (nowe) | `check`, `batch`, `paths`, `rules` | `operator/LICENSE` | zbudowane |

Tabela obejmuje cały program. Polecenia i parametry narzędzi `SessionCost`, `SessionAudit` i `SessionPolicy` opisuje manifest szczegółowy `operator/PROGRAM.md`.

## Interfejsy między programami

Łączy je `native/index.ts` (adaptery w `native/services.ts`).

| Interfejs | Kierunek | Zakres |
|---|---|---|
| `cost` | udostępniany (`sessionBudget` z `operator/index.ts`) | sekcja `budget` narzędzia `Status` |
| `tasks`, `agents`, `verify`, `git` | pobierane | sekcje `tasks` i `agents` pulpitu; dowody i rewizje raportu |
| `tools` | pobierany przez `operator` | skutek uboczny i naruszenia schematu z rejestru narzędzi dla `SessionPolicy` |
| `usage`, `hooks`, `permissions` | pobierane przez `operator`, dostarcza Code CLI | księga zużycia modeli, podgląd reguł hooków, podgląd bramki uprawnień; bez nich narzędzia podają ocenę częściową |

## Polecenia narzędzia `Report`

Parametr wyboru: `action`; polecenie domyślne: `render` (w MCP parametr był wymagany).

| Polecenie | Skutek | Parametry własne |
|---|---|---|
| `render` | składa raport, zapisuje `report.md` (zakres inny niż `session`: `report-<zakres>.md`) i zwraca liczniki sekcji z etagiem, ścieżkę pliku i 5 ostatnich pozycji | `items`, `title`, `summary`, `unchanged_since` |
| `add` | dopisuje wpisy ręczne, tytuł i streszczenie; wpis powtórzony jest pomijany | `items`, `title`, `summary` |
| `show` | wpisy ręczne zakresu z numerami | — |
| `stats` | liczniki zdarzeń oraz czas, znaki pełne i doręczone, wyniki ucięte na narzędzie (pomiary rdzenia) | — |
| `config` | zmienne `DANACO_TOOLS_SESSION_*` ustawione przez Operatora (`verbosity=verbose`: wszystkie) | — |
| `activity` | zdarzenia dziennika od najnowszego | `statuses`, `tools`, `limit`, `cursor` |
| `export` | zapisuje raport jako `md`, `html` albo `json` w katalogu sesji; kopia poza sesją wyłącznie w katalogu Operatora i po zgodzie bramki uprawnień | `items`, `title`, `summary`, `export_format` |

Parametry wspólne poleceń: `scope` (`session`, `today`, `all`), `since`, `verbosity`, `format` (`text`, `json`), `fields`, `max_chars` (rdzeń).

## Parametry narzędzia `Status`

`sections` (`tasks`, `work`, `timers`, `agents`, `activity`, `changes`, `budget`, `results`, `warnings`), `activity_lines`, `unchanged_since`, `verbosity`, `format`, `fields`, `max_chars` (rdzeń).

## Zmiany względem MCP

| Element MCP | Natywnie | Powód |
|---|---|---|
| wartość `jobs` parametru `sections` | `work` | zarządzona zmiana nazwy |
| `save_to` | brak | pełny wynik i raport zawsze w katalogu sesji |
| `format`: `markdown`, `compact` | `text`, `json` | decyzja mapy zgodności |
| `cursor` polecenia `render` | brak | pełna treść raportu jest w pliku |
| `activity_lines` domyślnie 10 | domyślnie 3 (ustawienie Operatora) | pulpit w 1000 znaków |
| stany `statuses`: `unchanged`, `limit`, `exited` | przyjmowane; `limit` oznacza wynik ucięty, `exited` błąd wykonania, `unchanged` nie występuje; nowe `rejected`, `lost` | źródłem jest dziennik audytu rdzenia |
| `DANACO_TOOLS_SESSION_RESULTS_DIR` | `DANACO_TOOLS_SESSION_SESSIONS_DIR` | katalog nadrzędny sesji dla zakresów `today` i `all` |
| sekcja zadań w tle z pliku programu powłoki | rejestr rdzenia (`context.work`) | brak pliku stanu poza rdzeniem |

## Lista kontrolna mapy zgodności

| Pozycja | Stan |
|---|---|
| `Report`: `render` zwraca streszczenie i ścieżkę, pełna treść w pliku | wykonane |
| `Report`: sekcja „dowody” (interfejs `verify`) powiązana z pozycjami „wykonane” przez `ref` | wykonane; dane dostarcza interfejs podłączany przez integratora |
| `Report`: sekcja „zmiany” z dziennika `native/safety` i rewizji (interfejs `git`) | wykonane |
| `Report`: `stats` z `metrics.jsonl` | wykonane |
| `Report`: format i katalog eksportu ustawiane przez Operatora, zgoda na zapis poza sesją | wykonane |
| `Status`: pulpit w 1000 znaków, wiersz liczników na sekcję, 3 pozycje wymagające uwagi | wykonane |
| `Status`: sekcje `work`, `timers`, `changes`, `budget` | wykonane; `budget` wymaga interfejsu `cost` |
| `Status`: `unchanged_since` z odciskiem magazynów bez składania sekcji | wykonane |
| scenariusz pomiaru w `native/bench/scenarios.json` | niewykonane: plik należy do innego autora; treść scenariuszy w `README.md` |

## Interfejsy innych programów

Pobierane przez `context.service`; brak podłączenia pomija sekcję, błąd odczytu daje ostrzeżenie. Typy eksportuje `index.ts`.

| Nazwa | Typ | Metody | Użycie |
|---|---|---|---|
| `tasks` | `TasksReader` | `list()`, opcjonalnie `revision()` | liczniki i pozycje zadań |
| `agents` | `AgentsReader` | `list()`, opcjonalnie `revision()` | liczniki agentów, oczekiwanie na decyzję |
| `verify` | `VerifyReader` | `list()` | sekcja „dowody” raportu |
| `git` | `GitReader` | `revisions(sinceMs)` | rewizje w sekcji „zmiany” |
| `cost` | `CostReader` | `budget()` | sekcja `budget` pulpitu |

## Zastosowanie wymagań wspólnych

| Wymaganie | Realizacja |
|---|---|
| zawsze w tle, bez oczekiwania | wyłącznie `Executor.submit`; brak parametru oczekiwania; opis `Status` zabrania odpytywania w oczekiwaniu na zadanie |
| tani wynik | pierwszy wiersz rozstrzygający (etag, liczniki); pozycje dopiero po nim; `unchanged_since` daje jeden wiersz |
| zapis wyłącznie w katalogu sesji | `context.session.write`; kopia eksportu poza sesją tylko w katalogu Operatora, po `context.guard.check` i `context.permission` |
| maskowanie | wpisy ręczne, tytuł, streszczenie i wartości ustawień maskowane przed zapisem |

## Moduły

| Moduł | Rola |
|---|---|
| `status.ts`, `status-build.ts`, `status-render.ts` | narzędzie `Status`: źródła i odcisk, obiekt pulpitu, tekst |
| `report.ts` | narzędzie `Report`: polecenia i zakres wywołania |
| `report-store.ts` | wpisy ręczne, tytuł i streszczenie |
| `report-build.ts` | składanie sekcji, Markdown, streszczenie |
| `report-export.ts` | postaci `html` i `json`, zapis i kopia Operatora |
| `report-stats.ts` | statystyki i wykaz ustawień |
| `activity.ts` | zdarzenia z dziennika audytu rdzenia, zakresy, kursor |
| `services.ts` | typy interfejsów innych programów, liczniki zadań |
| `settings.ts`, `common.ts` | ustawienia Operatora, pomoce wyniku |

## Testy

`cd native && bun test session` — `tests/status.test.ts`, `tests/report.test.ts`, `tests/units.test.ts`; narzędzia próbne w `tests/support.ts`.
