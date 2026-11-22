<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
# Narzędzia Operatora programu `session`

Katalog `/danaco-nexus/danaco-projects/danaco-code-mcp/native/session/operator` zawiera trzy narzędzia natywne Danaco Code CLI: `SessionCost`, `SessionAudit` i `SessionPolicy`. Narzędzia nie mają odpowiednika w serwerze MCP. Każde działa w tle przez wykonawcę rdzenia, wynik jest doręczany samoczynnie, tekst wyniku jest ucinany po 1000 znakach (parametr `max_chars`), a pełny wynik trafia do pliku `$DANACO_SESSION/native/results/work-N.txt`.

## 1. Pliki

| Plik | Zawartość |
|---|---|
| `index.ts` | eksport `tools` oraz typy interfejsów usług |
| `cost.ts`, `ledger.ts`, `usage.ts` | `SessionCost`: polecenia, zestawienie kosztu, wczytanie zużycia, cennik i limity |
| `audit.ts`, `chain.ts` | `SessionAudit`: polecenia, kontrola łańcucha skrótów, odmowy, anomalie |
| `policy.ts`, `profile.ts` | `SessionPolicy`: warstwy oceny, profil narzędzi, ścieżki wywołania, zakres zapisu |
| `common.ts` | odczyt plików sesji, parametry czasu, formatowanie kwot |
| `tests/*.test.ts` | testy (`cd native && bun test session/operator`) |

## 2. `SessionCost`

Cel: koszt sesji według modelu, agenta i narzędzia, oszczędność z pamięci podręcznej, pozostały budżet i limity Operatora.

### 2.1 Źródła danych

| Dane | Źródło | Uwagi |
|---|---|---|
| zużycie modeli | usługa `usage` (`UsageSource.records()`), a bez niej plik `$DANACO_SESSION/native/session/usage.jsonl` | wpis: `at` (ms epoki albo ISO 8601 w polu `ts`), `model`, `agent` (domyślnie `main`), `input_tokens`, `output_tokens`, `cache_read_tokens`, `cache_write_tokens`, opcjonalnie `cost_usd`; klucze także w zapisie camelCase |
| wywołania narzędzi | `$DANACO_SESSION/native/metrics.jsonl` (pomiary rdzenia) | liczba wywołań, błędy, znaki pełnego wyniku, znaki doręczone do kontekstu, znaki pominięte, czas |

Koszt żądania do modelu to `cost_usd` wpisu albo wyliczenie z cennika. Żądanie modelu bez ceny i bez `cost_usd` nie jest wliczane, a nazwa modelu trafia do wiersza `uwagi`. Koszt narzędzia jest szacunkiem: znaki doręczone do kontekstu podzielone przez liczbę znaków na token i pomnożone przez cenę wejścia modelu kontekstu (jednokrotne wczytanie wyniku). Ta sama miara dla znaków pominiętych daje oszczędność z ucinania wyników. Oszczędność z pamięci podręcznej to `cache_read_tokens × (input − cache_read)` pomniejszone o `cache_write_tokens × (cache_write − input)`.

### 2.2 Ustawienia Operatora

Agent nie ma parametru zmieniającego cennik ani limity.

| Zmienna | Znaczenie | Domyślnie |
|---|---|---|
| `DANACO_TOOLS_SESSION_COST_PRICES` | JSON: `{"<model>": {"input": n, "output": n, "cache_read": n, "cache_write": n}}`, ceny w USD za milion tokenów; klucz zakończony `*` jest przedrostkiem, klucz `*` ceną domyślną | brak cennika |
| `DANACO_TOOLS_SESSION_COST_BUDGET_USD` | budżet sesji w USD | nieustawiony |
| `DANACO_TOOLS_SESSION_COST_LIMITS` | JSON: `{"session": n, "model": {"<model>": n}, "agent": {"<agent>": n}, "tool": {"<Narzędzie>": n}}` | brak limitów |
| `DANACO_TOOLS_SESSION_COST_WARN_RATIO` | część limitu, od której stan to `ostrzeżenie` | 0.8 |
| `DANACO_TOOLS_SESSION_COST_CHARS_PER_TOKEN` | liczba znaków na token w szacunku kosztu narzędzi | 4 |
| `DANACO_TOOLS_SESSION_COST_CONTEXT_MODEL` | model, którego ceną wejścia wycenia się wyniki narzędzi | model o największym wejściu |

### 2.3 Parametry

| Parametr | Polecenia | Opis | Domyślnie |
|---|---|---|---|
| `action` | — | `summary`, `breakdown`, `budget`, `timeline`, `export` | `summary` |
| `since`, `until` | wszystkie poza `budget` | czas ISO 8601 albo minuty wstecz (`30m`) | cała sesja |
| `model`, `agent`, `tool` | wszystkie poza `budget` | zawężenie do jednej wartości | bez zawężenia |
| `by` | `breakdown` | `model`, `agent`, `tool`, `command` | `model` |
| `sort` | `breakdown` | `cost`, `tokens`, `calls` | `cost` |
| `top` | `breakdown` | liczba wierszy, 1–200 | 8 |
| `bucket_min` | `timeline` | długość przedziału w minutach, 1–1440 | 10 |
| `file_format` | `export` | `json`, `csv` | `json` |
| `format` | wszystkie | `text`, `json` | `text` |

### 2.4 Przykłady

```json
{}
```

```
koszt $5.05 (4 żądań) | budżet $10.00, pozostało $4.95 (49.5%), stan ok
tokeny: wejście 350.0k, wyjście 114.0k, pamięć odczyt 1.0M, zapis 100.0k | oszczędność z pamięci podręcznej $8.80
modele: model-a $4.40; fast-1 $0.4000; billed $0.2500
agenci: main $3.95; agent-2 $1.10
narzędzia (szac., cena wejścia model-a): Bash $0.0045/2 wyw.; Work $0.0010/1 wyw. | ucięcie wyników oszczędziło $0.1225
tempo $5.05/h; budżet wystarczy na 59 min
```

```json
{ "action": "breakdown", "by": "tool", "sort": "calls", "since": "30m" }
{ "action": "budget" }
{ "action": "timeline", "bucket_min": 30 }
{ "action": "export", "file_format": "csv" }
```

Polecenie `export` zwraca w pierwszym wierszu ścieżkę bezwzględną pliku `$DANACO_SESSION/native/session/cost-work-N.json` albo `.csv`.

## 3. `SessionAudit`

Cel: kontrola integralności dziennika `$DANACO_SESSION/native/audit.jsonl`, wyciąg wpisów, odmowy i anomalie.

### 3.1 Kontrola integralności

- Łańcuch skrótów sprawdza reguła rdzenia (`verifyAudit`) oraz kontrola własna (`chain.ts`), która liczy skrót funkcją rdzenia `auditDigest` od wartości `AUDIT_GENESIS` — bez własnej kopii reguły — nie zatrzymuje się na pierwszym zerwaniu i podaje przyczynę każdego: `wiersz nieczytelny`, `skrót poprzednika niezgodny` (wpis usunięty, wstawiony albo przestawiony), `treść wpisu zmieniona po zapisie`.
- Kotwica (`action=anchor`) zapisuje w `$DANACO_SESSION/native/session/audit-anchor.json` liczbę wpisów i skrót ostatniego wpisu. Kolejne kontrole wykrywają dzięki niej skrócenie końca dziennika i jego przepisanie, których sam łańcuch nie ujawnia. Kotwicy nie da się zapisać na dzienniku, który nie przeszedł kontroli. Kotwica leży w katalogu sesji, więc jej usunięcie przywraca stan bez kotwicy. Ochronę trwałą daje skrót przechowany poza sesją: wynik `anchor` podaje 16 znaków skrótu, a `verify` z parametrem `anchor_hash` zgłasza `ALARM`, gdy dziennik nie zawiera wpisu o tym skrócie (dziennik przepisany albo skrócony), także po usunięciu pliku kotwicy. Narzędzie nie zapisuje niczego poza katalogiem sesji; miejsce przechowania skrótu wybiera Operator.
- Wynik niezgodny zaczyna się od słowa `ALARM`, a zdarzenie `audit_alarm` trafia do dziennika.

### 3.2 Odmowy i anomalie

Odmowy: zdarzenie `reject` rdzenia (kod błędu), zdarzenie `path` z decyzją `deny` (strażnica ścieżek), dowolne zdarzenie z polem `decision` albo `behavior` równym `deny`, zdarzenia z członem `alarm` w nazwie.

| Anomalia | Waga | Znaczenie |
|---|---|---|
| `chain_break`, `anchor_mismatch` | wysoka | naruszona integralność dziennika |
| `sequence_gap`, `foreign_session`, `orphan_finish` | wysoka | luka numeracji, wpis innej sesji, zakończenie bez przyjęcia |
| `denial_burst` | wysoka | co najmniej N odmów jednego narzędzia w oknie czasu |
| `repeated_rejection` | wysoka | to samo odrzucone wywołanie (narzędzie i skrót wejścia) ponowione N razy |
| `time_regression`, `unfinished_work`, `lost_work`, `delivery_failed` | średnia | cofnięcie czasu, zadanie bez zakończenia, zadanie utracone, wynik niedoręczony |
| `limits_changed` | niska | zmiana limitów rdzenia przez Operatora |

| Zmienna | Znaczenie | Domyślnie |
|---|---|---|
| `DANACO_TOOLS_SESSION_AUDIT_BURST_COUNT` | liczba odmów tworząca serię | 5 |
| `DANACO_TOOLS_SESSION_AUDIT_BURST_WINDOW_S` | okno serii w sekundach | 60 |
| `DANACO_TOOLS_SESSION_AUDIT_REPEAT_COUNT` | liczba powtórzeń odrzuconego wywołania | 3 |

### 3.3 Parametry

| Parametr | Polecenia | Opis | Domyślnie |
|---|---|---|---|
| `action` | — | `verify`, `extract`, `denials`, `anomalies`, `stats`, `anchor`, `export` | `verify` |
| `since`, `until`, `tool`, `work_id` | wszystkie | filtr wpisów | bez filtru |
| `event` | `extract`, `export` | lista nazw zdarzeń | wszystkie |
| `seq_from`, `seq_to` | `extract`, `export` | zakres numerów wpisów | cały dziennik |
| `order` | `extract` | `newest`, `oldest` | `newest` |
| `severity` | `anomalies` | najniższa waga: `high`, `medium`, `low` | `low` |
| `limit` | `extract`, `denials`, `anomalies`, `stats` | liczba wierszy, 1–500 | 20, dla `extract` 12 |
| `anchor_hash` | `verify` | skrót końca dziennika przechowany poza sesją, 16–64 znaków szesnastkowych | brak |
| `format` | wszystkie | `text`, `json` | `text` |

### 3.4 Przykłady

```json
{}
{ "action": "anchor" }
{ "action": "denials", "since": "60m" }
{ "action": "anomalies", "severity": "high" }
{ "action": "extract", "event": ["reject", "path"], "tool": "Bash", "limit": 10 }
{ "action": "export", "work_id": "work-12" }
```

```
ALARM łańcuch skrótów zerwany w 2 miejscach: 9 wpisów, seq 1–9, 2027-01-15T07:50:00Z – 2027-01-15T07:50:08Z
wiersz 2 (seq 2): treść wpisu zmieniona po zapisie
wiersz 5 (seq 6): skrót poprzednika niezgodny (wpis usunięty, wstawiony albo przestawiony)
kotwica: brak (polecenie anchor zapisuje stan końca dziennika i pozwala wykryć jego skrócenie)
odmowy 4, anomalie 3 (wysokie 3); szczegóły: polecenia denials i anomalies
```

## 4. `SessionPolicy`

Cel: przewidzenie decyzji dla planowanego wywołania bez jego wykonania. Narzędzie niczego nie uruchamia, nie pyta Operatora o zgodę i nie zapisuje decyzji strażnicy ścieżek; do dziennika trafia wyłącznie zdarzenie `policy_preview` z nazwą narzędzia, werdyktem i skrótem wejścia.

### 4.1 Warstwy oceny

| Warstwa | Źródło decyzji | Werdykty |
|---|---|---|
| rejestr narzędzi | usługa `tools` (istnienie narzędzia, schemat wejścia, skutek uboczny); bez niej profil wbudowany nazw | `allow`, `deny`, `?` |
| polecenie czekające | `findWaitingCommand` rdzenia dla `Bash` i `PowerShell` | `allow`, `deny` |
| strażnica ścieżek | `context.guard.isProtected` dla parametrów ścieżkowych i celów polecenia | `allow`, `deny` |
| zakres zapisu | parametr `write_scope`, a bez niego zmienna `DANACO_WRITE_SCOPE` (lista JSON albo ścieżki rozdzielone dwukropkiem); katalog sesji jest zawsze dozwolony | `allow`, `deny`, `?` |
| polecenie zmieniające pliki | `inspectCommand` warstwy bezpieczeństwa zmian (`rm`, `sed -i`, przekierowanie, `git reset --hard` i pozostałe wzorce) | `allow`, `ask` |
| hooki | usługa `hooks` | `allow`, `ask`, `deny`, `?` |
| uprawnienia | usługa `permissions` | `allow`, `ask`, `deny`, `?` |

Werdykt końcowy to najsurowszy werdykt warstw (`deny` przed `ask` przed `allow`). Znak `?` oznacza warstwę bez danych; ocena jest wtedy opisana jako częściowa. Tekst domyślny pokazuje wyłącznie warstwy inne niż `allow`; `verbose=true` pokazuje wszystkie.

Parametry ścieżkowe: `file_path`, `notebook_path`, `path`, `paths`, `files`, `directory`, `cwd`, `root`, `target`, `source`, `content_from`, `repo` (zapis dla narzędzia o skutku `write` i parametrów docelowych, w pozostałych przypadkach odczyt) oraz `save_to`, `destination`, `new_path`, `output_path` (zawsze zapis).

### 4.2 Parametry

| Parametr | Polecenia | Opis | Domyślnie |
|---|---|---|---|
| `action` | — | `check`, `batch`, `paths`, `rules` | `check` |
| `tool` | `check` | nazwa narzędzia planowanego wywołania | wymagany |
| `input` | `check` | parametry planowanego wywołania | `{}` |
| `verbose` | `check` | także warstwy z werdyktem `allow` | `false` |
| `calls` | `batch` | 1–50 obiektów `{tool, input}` | wymagany |
| `paths` | `paths` | 1–200 ścieżek | wymagany |
| `op` | `paths` | `read`, `write` | `write` |
| `write_scope` | wszystkie | katalogi dozwolone do zapisu; pusta lista wyłącza ograniczenie | zakres ze środowiska |
| `cwd` | wszystkie | katalog dla ścieżek względnych | katalog roboczy sesji |
| `format` | wszystkie | `text`, `json` | `text` |

Polecenie `rules` opisuje listę chronioną danymi strażnicy rdzenia (`context.guard.rules()`): katalogi Operatora, człony ścieżek, nazwy plików, drzewa i wnętrze repozytorium; ścieżki w katalogu sesji w zapisie zwięzłym `$DANACO_SESSION/…`, pełny wykaz w polu `guard` danych. Gdy sekrety rozstrzyga usługa Code CLI, wiersz to zaznacza.

### 4.3 Przykłady

```json
{ "tool": "Edit", "input": { "file_path": "/srv/projekt/.env", "old_string": "A", "new_string": "B" } }
```

```
deny Edit [write] — ocena pełna
deny strażnica ścieżek: ścieżka chroniona: file_path=/srv/projekt/.env
```

```json
{ "tool": "Bash", "input": { "command": "rm -rf build" }, "verbose": true }
{ "action": "batch", "calls": [{ "tool": "Read", "input": { "file_path": "a.ts" } }, { "tool": "Bash", "input": { "command": "tail -f log" } }] }
{ "action": "paths", "paths": ["src/a.ts", "/etc/hosts"], "op": "write", "write_scope": ["/srv/projekt/src"] }
{ "action": "rules" }
```

## 5. Interfejsy usług

Usługi podłącza integrator w `ExecutorOptions.services`; w testach podaje się zaślepki w `services`.

```ts
interface UsageSource { records(): readonly unknown[] | Promise<readonly unknown[]> }
interface ToolCatalog { describe(name: string, input: Record<string, unknown>): { sideEffects: SideEffects; problems?: readonly string[] } | null }
interface HookPreview { preview(call: { tool: string; input: Record<string, unknown>; cwd: string }): readonly HookFinding[] | Promise<readonly HookFinding[]> }
interface PermissionPreview { preview(request: PermissionRequest): PermissionDecision | Promise<PermissionDecision> }
```

`HookFinding`: `rule`, `decision` (`allow`, `ask`, `deny`, `context`, `warn`), `reason`, `observe` (reguła w trybie obserwacji nie blokuje). Usługa `permissions` zwraca decyzję bez pytania Operatora i bez zapisu zgody.

## 6. Postać wyniku

- Ścieżki plików w katalogu sesji (`export`, `anchor`) mają w tekście zapis `$DANACO_SESSION/native/session/…`; ścieżka bezwzględna jest w polu `path` danych.
- Wiersz wyciągu `extract`: numer, godzina (wpis z innego dnia: pełny znacznik czasu), zdarzenie, narzędzie, zadanie, pola wpisu bez wartości pustych i bez `omitted=0`. Dwanaście wierszy domyślnych mieści się w 1000 znaków.
- Wiersz `breakdown`: pamięć podręczna i oszczędność tylko przy wartościach niezerowych; znaki pełne obok doręczonych tylko wtedy, gdy wynik był ucinany. Osiem wierszy domyślnych mieści się w 1000 znaków.

## 7. Ograniczenia i sprawy poza programem

- Usługi `usage` i `hooks` dostarcza Code CLI; bez nich `SessionCost` podaje szacunek kosztu narzędzi, a `SessionPolicy` ocenę częściową z warstwą oznaczoną `?`. Usługi `tools`, `permissions` (opcja `permissionPreview`) i `cost` podłącza `native/index.ts`.
- `SessionPolicy` przy ustawionym `write_scope` przewiduje zapis poleceń tylko dla celów wykrytych wzorcami `native/safety`; cele ze znakami wzorców nazw i zmiennymi są pomijane, a pozostałe skutki oznaczone jako nieocenione.
- Koszt narzędzia w `SessionCost` jest szacunkiem jednokrotnego wczytania wyniku do kontekstu, nie kosztem rozliczonym.
- Narzędzia nie mają odpowiednika MCP, więc nie mają pomiaru porównawczego.

## 8. Testy

```bash
cd /danaco-nexus/danaco-projects/danaco-code-mcp/native
bun test session/operator --coverage
bun run typecheck
bun core/scripts/check.ts all
```
