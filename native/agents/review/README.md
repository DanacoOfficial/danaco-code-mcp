<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
# Przegląd i przekazanie pracy agentów (`native/agents/review`)

Katalog zawiera trzy narzędzia programu `agents`: `AgentHandback` (zwrot wyniku agenta w tle w ustalonym schemacie), `AgentReview` (niezależna weryfikacja zmiany przez panel agentów tylko do odczytu z jednym werdyktem) i `AgentMerge` (przeniesienie zmian z worktree agenta do drzewa głównego po kontroli zakresu zapisu i konfliktów). Dokument opisuje cel, polecenia, parametry, postać wyniku, sterowanie Operatora i połączenia wymagane od integratora.

Każde wywołanie przechodzi przez `Executor.submit`, wraca natychmiast z potwierdzeniem `work-N`, a wynik jest doręczany zdarzeniem `result`. Żadne narzędzie nie ma parametru oczekiwania. Wynik w kontekście ma najwyżej 1000 znaków (parametr `max_chars`), pełny wynik leży w `$DANACO_SESSION/native/results/work-N.txt`.

## 1. `AgentHandback`

### 1.1 Cel

Agent w tle kończy pracę obiektem JSON o znanych polach zamiast tekstu, który zlecający musiałby skracać i interpretować. Zlecający rejestruje schemat, agent zwraca wynik, narzędzie sprawdza zgodność i przy niezgodności podaje wszystkie naruszenia naraz, aby agent poprawił je w jednej próbie.

### 1.2 Polecenia i parametry

Parametr wyboru: `action`; domyślnie `submit`. Parametr wspólny `number` (liczba całkowita ≥ 1) wskazuje agenta; domyślnie numer ze zmiennej `DANACO_TOOLS_AGENTS_NUMBER`, którą program `agents` ustawia w procesie agenta. Brak numeru daje `ERR number_required`.

| Polecenie | Parametr | Typ | Znaczenie | Domyślnie |
|---|---|---|---|---|
| `submit` | `result` | object | wynik agenta | brak (wymagany) |
| | `status` | `done`, `partial`, `failed` | stan pracy | `done` |
| | `summary` | string do 500 znaków | podsumowanie do wykazu | puste |
| | `artifacts` | tablica ścieżek (do 50) | pliki będące częścią wyniku; muszą istnieć, przechodzą przez strażnicę ścieżek | brak |
| | `replace` | boolean | zastępuje wynik już przyjęty | `false` |
| `expect` | `schema` | object | schemat JSON wyniku | brak (wymagany) |
| `read` | `field` | string | ścieżka pola (`files[0].path`); zwracana jest tylko wartość | cały wynik |
| `schema` | — | | schemat wymagany od agenta | |
| `list` | — | | wykaz zwrotów sesji | |

Schemat musi mieć `type: "object"` i `properties`. Obsługiwane słowa: `type`, `enum`, `minimum`, `maximum`, `minLength`, `maxLength`, `minItems`, `maxItems`, `pattern`, `items`, `properties`, `required`, `additionalProperties`, `description`, `title`, `default`, `examples`. Słowo spoza listy (`oneOf`, `$ref`) daje `ERR invalid_schema` z wykazem, aby walidacja nie była po cichu słabsza od zadeklarowanej.

### 1.3 Zachowanie

- Wynik niezgodny: `ERR schema_mismatch: Wynik agenta #3 niezgodny ze schematem (próba 1/5): pole: przyczyna; …`. Po wyczerpaniu prób `ERR attempts_exhausted`, a zwrot jest zamknięty.
- Agent o numerze ze zmiennej nie zwróci wyniku za innego agenta (`ERR foreign_agent`).
- Bez zarejestrowanego schematu przyjmowany jest dowolny obiekt, o ile Operator nie ustawił `DANACO_TOOLS_AGENTS_HANDBACK_REQUIRE_SCHEMA=1`.
- Sekrety w wartościach wyniku są maskowane przed zapisem.
- Ponowna rejestracja schematu sprawdza wynik już przyjęty; niezgodny przestaje być przyjęty.
- Stan leży w `$DANACO_SESSION/native/agents/handback/agent-N.json`.

### 1.4 Przykłady

```json
{ "action": "expect", "number": 3, "schema": { "type": "object", "properties": { "status": { "type": "string", "enum": ["ok", "failed"] }, "files": { "type": "array", "items": { "type": "string" } } }, "required": ["status", "files"], "additionalProperties": false } }
```

Wynik: `#3 oczekiwany wynik: pól 2 (wymagane 2)`.

```json
{ "result": { "status": "ok", "files": ["src/a.ts"] }, "summary": "jeden plik" }
```

Wynik (w procesie agenta #3): `#3 wynik przyjęty: status done, pól 2, 36 zn.`

```json
{ "action": "read", "number": 3, "field": "files[0]" }
```

Wynik: `src/a.ts`.

## 2. `AgentReview`

### 2.1 Cel

Zmiana jest oceniana przez recenzentów, którzy jej nie pisali i nie widzą ocen pozostałych. Każdy punkt listy kontrolnej (`correctness`, `security`, `coverage`, `naming`, `documentation`) dostaje osobnego agenta typu `weryfikator`. Ustalenia są sprawdzane względem schematu, łączone (to samo miejsce i ten sam problem zgłoszone przez kilku recenzentów stają się jednym ustaleniem o podniesionej wadze), ważone i sprowadzane do jednej decyzji z oceną 0–100.

### 2.2 Polecenia i parametry

Parametr wyboru: `action`; domyślnie `start`.

| Polecenie | Parametr | Typ | Znaczenie | Domyślnie |
|---|---|---|---|---|
| `start` | `revision` | string | rewizja albo zakres `a..b` | brak |
| | `staged` | boolean | zmiany przygotowane do rewizji | `false` |
| | `files` | tablica ścieżek (1–200) | pliki do przeglądu w całości | brak |
| | `number` | integer | agent w tle, którego worktree podlega przeglądowi | brak |
| | `directory` | string | katalog repozytorium | katalog roboczy sesji |
| | `checklist` | tablica punktów listy | oceniane punkty | wszystkie pięć |
| | `panel_size` | integer 1–3 | recenzenci na punkt listy | 1 |
| | `focus` | string do 2000 znaków | dodatkowe wskazania | brak |
| | `model`, `effort`, `max_turns`, `budget_usd` | | ustawienia recenzentów | wartości konta i Operatora |
| | `weights` | object (`punkt: 0–10`) | wagi punktów w ocenie łącznej | 3, 3, 2, 1, 1 |
| | `block_on` | `critical`, `high`, `medium` | najniższa waga wymuszająca poprawki | `high` |
| | `min_score` | integer 0–100 | próg oceny łącznej | 0 |
| `combine` | `reports` | tablica `{ item, reviewer?, result }` | gotowe raporty w schemacie ustaleń | brak (wymagany) |
| | `weights`, `block_on`, `min_score` | | jak w `start` | |
| `show` | `review_id` | `review-N` | przegląd do odczytu | brak (wymagany) |
| | `min_severity`, `item`, `file`, `detail` | | filtr ustaleń i dowody | wszystkie, bez dowodów |
| `list` | — | | wykaz przeglądów sesji | |

Parametry `revision`, `staged`, `files`, `number` wykluczają się. Bez żadnego z nich przedmiotem jest drzewo robocze względem `HEAD` wraz z plikami nieśledzonymi.

### 2.3 Werdykt

Schemat raportu recenzenta: `verdict` (`pass`, `concerns`, `fail`), `summary`, `findings[]` (`severity`: `critical`, `high`, `medium`, `low`, `info`; `file`, `line`, `title`, `detail`, `fix`, `confidence` 0–1).

| Element | Reguła |
|---|---|
| waga ustalenia | kara wagi (40, 20, 8, 3, 0) × pewność (domyślnie 0,8) × (1 + 0,25 × liczba dodatkowych recenzentów zgłaszających to samo) |
| ocena punktu listy | 100 minus suma wag ustaleń punktu, nie mniej niż 0 |
| ocena łączna | średnia ocen punktów ważona `weights` |
| `REJECT` | ustalenie `critical` o pewności co najmniej 0,5 |
| `REQUEST_CHANGES` | ustalenie o wadze co najmniej `block_on`, ocena recenzenta `fail` albo ocena łączna poniżej `min_score` |
| `INCOMPLETE` | brak oceny któregokolwiek recenzenta (awaria, zatrzymanie, wynik niezgodny ze schematem) przy braku ustaleń blokujących |
| `APPROVE_WITH_COMMENTS` | pozostały ustalenia inne niż `info` |
| `APPROVE` | brak ustaleń albo wyłącznie `info` |

Postać wyniku:

```
review-1 REQUEST_CHANGES ocena 87/100; ustalenia 2 (wysoka 1, niska 1); recenzenci 5/5; koszt 0.50 USD
correctness 78 · security 78 · coverage 100 · naming 98 · documentation 100
1. [wysoka] correctness+security src/alpha.ts:2 Zwracana wartość łamie kontrakt wywołujących — przywrócić 1 (×2)
2. [niska] naming src/alpha.ts:1 Nazwa alpha nie opisuje funkcji
```

Brak oceny recenzenta jest wierszem `BRAK OCENY punkt recenzent: przyczyna`. Materiał (różnica albo wykaz plików) i raport z pełnymi raportami recenzentów leżą w `$DANACO_SESSION/native/agents/review/review-N/` (`material.diff`, `report.json`); ścieżki są w polu `data` wyniku.

### 2.4 Zabezpieczenia

- Pliki chronione nie trafiają do materiału; wartości wyglądające na sekrety są w materiale maskowane, a recenzent dostaje o tym informację.
- Nazwa rewizji zaczynająca się od myślnika albo zawierająca znaki spoza nazw git daje `ERR invalid_argument`.
- Przed panelem i po nim liczony jest odcisk stanu przedmiotu przeglądu; różnica daje w drugim wierszu wyniku ostrzeżenie `UWAGA: pliki przedmiotu przeglądu zmieniły się w trakcie pracy panelu`.
- Awaria jednego recenzenta nie przerywa panelu.

### 2.5 Przykłady

```json
{ "revision": "HEAD~3..HEAD", "checklist": ["correctness", "security"], "panel_size": 2, "block_on": "medium" }
```

```json
{ "number": 4, "focus": "zmiana dotyczy wyłącznie modułu płatności" }
```

```json
{ "action": "show", "review_id": "review-1", "min_severity": "high", "detail": true }
```

## 3. `AgentMerge`

### 3.1 Cel

Zmiany agenta pracującego we własnym worktree trafiają do drzewa głównego jako zmiana plików w drzewie roboczym: bez rewizji scalającej, w jednej operacji `op-N` warstwy `native/safety`, którą cofa `Undo`. Przed zapisem narzędzie sprawdza, czy agent nie wyszedł poza zakres zapisu i czy jego zmiany nie kolidują ze zmianami wykonanymi w tym czasie w drzewie głównym, także niezatwierdzonymi.

### 3.2 Polecenia i parametry

Parametr wyboru: `action`; domyślnie `preview`.

| Polecenie | Parametr | Typ | Znaczenie | Domyślnie |
|---|---|---|---|---|
| `preview` | `number` | integer | agent w tle; worktree, drzewo główne i zakres zapisu pochodzą z jego rekordu | brak |
| | `worktree` | string | katalog worktree, gdy nie podano `number` | brak |
| | `directory` | string | katalog drzewa głównego | katalog agenta albo katalog roboczy sesji |
| | `write_scope` | tablica ścieżek | dozwolone katalogi i pliki, gdy rekord agenta nie ma zakresu | bez kontroli zakresu |
| | `files` | tablica ścieżek | przenosi wyłącznie wskazane pliki i katalogi | wszystkie zmienione |
| | `committed_only` | boolean | stan zatwierdzony gałęzi bez zmian niezatwierdzonych | `false` |
| | `on_conflict` | `stop`, `skip`, `theirs` | postępowanie z konfliktem | `stop` |
| | `intended` | tablica ścieżek | pliki potwierdzone po alarmie | brak |
| | `diff_lines` | integer 0–400 | wiersze próbki różnic | 20 |
| `apply` | `plan_id` | `plan-N` | plan z podglądu | brak (wymagany) |
| `diff` | `plan_id` | `plan-N` | plan z podglądu | brak (wymagany) |
| | `file_path` | string | jeden plik planu | wszystkie pliki |

### 3.3 Rozstrzygnięcie pliku

Rewizją wspólną jest `git merge-base` gałęzi drzewa głównego i worktree. Dla każdego pliku zmienionego w worktree (z plikami nieśledzonymi, o ile nie podano `committed_only`) porównywane są trzy stany: rewizja wspólna, bieżący plik drzewa głównego, plik worktree.

| Stan | Rozstrzygnięcie | Znak w wykazie |
|---|---|---|
| drzewo główne zgodne z worktree | pominięcie, licznik „już zgodne” | — |
| drzewo główne zgodne z rewizją wspólną | wersja worktree (dodanie, zmiana albo usunięcie do kosza sesji) | `A`, `M`, `D` |
| zmiany po obu stronach, różne miejsca pliku tekstowego | scalenie trójstronne `git merge-file` | `M … [scalenie trójstronne]` |
| zmiany po obu stronach w tym samym miejscu, usunięcie kontra zmiana, dodanie po obu stronach, plik binarny | konflikt | `K` |
| dowiązanie albo inny plik niezwykły | pominięcie z przyczyną | `S` |
| plik chroniony | nieprzenoszony, licznik „chronione” | — |

`on_conflict=stop` wstrzymuje podgląd bez planu, `skip` pomija pliki w konflikcie, `theirs` bierze wersję worktree i wymaga wymienienia tych plików w `intended`.

### 3.4 Alarm, plan, weryfikacja

- Plik poza zakresem zapisu oraz plik, w którym wersja worktree nadpisuje rozbieżną zmianę drzewa głównego, wstrzymują podgląd. Wynik zaczyna się blokiem `!!! ALARM: ZMIANA WYKRACZA POZA WSKAZANY CEL — ZAPIS WSTRZYMANY !!!` z wykazem plików i wzorem `intended=[…]`; plan nie powstaje. Ponowienie bez pełnego wykazu daje ten sam alarm.
- Plan `plan-N` zapisuje odcisk każdego pliku docelowego i źródłowego oraz skrót zbioru zmian. `apply` po zmianie któregokolwiek pliku, po dodaniu pliku w worktree albo po upływie ważności (`DANACO_TOOLS_SAFETY_PLAN_TTL_S`, 900 s) daje `ERR plan_stale` albo `ERR plan_expired`. Plan jest jednorazowy; odmowa zgody go nie zużywa.
- `apply` zapisuje wszystkie pliki jedną transakcją z migawkami. Po zapisie sprawdzana jest składnia każdego pliku tekstowego; błąd, którego nie było przed zapisem, wycofuje wszystkie pliki: `WYCOFANO op-N: …` z wierszami `plik:wiersz:kolumna komunikat [kontroler]`.
- Dla plików usuwanych podgląd i wynik zawierają wykaz pozostawionych odwołań (kod, importy, konfiguracja, dokumentacja, testy).
- Prawa pliku worktree (bit wykonywalności) są przenoszone; pliki binarne są przenoszone bez zmiany bajtów.

Postać wyniku:

```
plan-1 PODGLĄD scalenia agenta #3 → /repo: plików 3 (dodane 1, zmienione 1, usunięte 1); +2 −2
Wykonanie: AgentMerge action=apply plan_id=plan-1 (plan traci ważność po zmianie plików); pełna różnica: action=diff plan_id=plan-1
Pozostawione odwołania do usuwanego src/legacy_helper.ts: …
  M src/alpha.ts +1 −1
  D src/legacy_helper.ts −1
  A src/new_module.ts +1 −0
Próbka różnic:
…
```

```
op-1 scalono agenta #3 → /repo: plików 3 (dodane 1, zmienione 1, usunięte 1); +2 −2
Cofnięcie: Undo action=operation operation_id=op-1
```

### 3.5 Przykłady

```json
{ "number": 3 }
```

```json
{ "worktree": "/repo-worktrees/agent-3", "directory": "/repo", "write_scope": ["src/payments"], "on_conflict": "skip" }
```

```json
{ "number": 3, "intended": ["docs/guide.md"] }
```

```json
{ "action": "apply", "plan_id": "plan-1" }
```

## 4. Sterowanie Operatora

Zmienne `DANACO_TOOLS_AGENTS_<NAZWA>`; agent nie ma parametru, który je znosi.

| Zmienna | Znaczenie | Domyślnie |
|---|---|---|
| `HANDBACK_MAX_ATTEMPTS` | liczba prób zwrotu wyniku niezgodnego ze schematem | 5 |
| `HANDBACK_MAX_CHARS` | najwyższy rozmiar wyniku w znakach JSON | 200000 |
| `HANDBACK_REQUIRE_SCHEMA` | `1` odrzuca zwrot bez schematu | 0 |
| `REVIEW_MAX_PANEL` | najwyższa liczba recenzentów jednego przeglądu | 10 |
| `REVIEW_BUDGET_USD` | budżet przeglądu dzielony równo między recenzentów; `budget_usd` nie przekroczy udziału | 0 (bez limitu) |
| `REVIEW_MODEL` | model recenzentów, gdy wywołanie nie podaje `model` | model konta |
| `REVIEW_MAX_DIFF_CHARS` | najwyższy rozmiar materiału przeglądu | 2000000 |
| `MERGE_MAX_FILES` | najwyższa liczba plików jednego scalenia | 500 |
| `MERGE_REQUIRE_SCOPE` | `1` odrzuca scalenie bez zakresu zapisu | 0 |
| `MERGE_ALLOW_THEIRS` | `0` wyłącza `on_conflict=theirs` | 1 |

## 5. Połączenia wymagane od integratora

Narzędzia nie importują kodu innych programów. Interfejs programu `agents` jest pobierany przez `context.service<AgentsService>("agents")` (typy w `services.ts`, eksport z `index.ts`):

```ts
interface AgentsService {
  describe(number: number): AgentRecord | undefined;      // number, active, directory, worktree, branch, writeScope
  run(request: PanelRequest): Promise<PanelOutcome>;      // agent tylko do odczytu do końca tury
  handback?(number: number, path: string): void;          // powiadomienie o przyjętym wyniku
}
```

| Połączenie | Strona programu `agents` |
|---|---|
| `describe` | rekord agenta: `active` (tura w toku), `directory` (drzewo główne), `worktree` (ścieżka albo `null`), `writeScope` |
| `run` | uruchomienie agenta typu `weryfikator` bez prawa zapisu z `resultSchema` (rejestracja przez `expectHandback`), zwrot `number`, `state`, `text`, `result` (wynik z `readHandback`), `costUsd`; obsługa `signal` i `onProgress` |
| `handback` | dołączenie przyjętego wyniku do zdarzenia `result` wywołania `AgentStart` |
| zmienna `DANACO_TOOLS_AGENTS_NUMBER` | ustawiana przez `AgentStart` w środowisku procesu agenta |
| `result_schema` w `AgentStart` | wywołanie `expectHandback(context, number, schema)` z tego katalogu |

Bez interfejsu `agents` działają: `AgentHandback` w całości, `AgentReview` w poleceniach `combine`, `show`, `list`, `AgentMerge` z parametrem `worktree`. Pozostałe wywołania zwracają `ERR service_missing`.

## 6. Testy

```bash
cd /danaco-nexus/danaco-projects/danaco-code-mcp/native
. /etc/profile.d/51-danaco-cache.sh
bun test agents/review
bun test agents/review --coverage
```

Testy używają `createHarness` z zaślepką interfejsu `agents`; repozytoria próbne i katalog sesji powstają w `$TMPDIR`. Testy nie korzystają z sieci i nie uruchamiają agentów.
