<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
# Rdzeń narzędzi natywnych Danaco Code CLI (`native/core`)

Dokument opisuje interfejs rdzenia dla autorów programów w `/danaco-nexus/danaco-projects/danaco-code-mcp/native/`. Wystarcza do zbudowania i przetestowania narzędzia bez czytania kodu rdzenia. Wszystkie symbole importuje się z `../core/index.ts`, pomoce testowe z `../core/testing.ts`.

## 1. Zasady niepodlegające zmianie

| Zasada | Skutek w interfejsie |
|---|---|
| Zawsze w tle | Jedyną drogą wywołania narzędzia jest `Executor.submit(nazwa, wejście)`. Zwraca potwierdzenie natychmiast; `run` narzędzia startuje dopiero po zwróceniu potwierdzenia. Tryb pierwszoplanowy nie istnieje. |
| Brak oczekiwania | Interfejs publiczny nie zawiera funkcji ani parametru czekającego na zadanie. Narzędzie nie może dodać parametru typu `wait_s`. Polecenia czekające w wierszu poleceń odrzuca `rejectWaitingCommand`. |
| Samoczynne doręczenie | Wynik trafia do agenta zdarzeniem `result` kanału doręczeń. Agent niczego nie odpytuje. |
| Timer długich zadań | Po 60 s od przyjęcia (próg konfigurowalny) rdzeń sam wysyła zdarzenie `timer`, potem okresowo `status`, na końcu `result`. |
| Tani wynik | W kontekście najwyżej 1000 znaków (parametr `max_chars` w wywołaniu). Pełny wynik zawsze w `$DANACO_SESSION/native/results/work-N.txt`. |
| Katalog sesji | Rdzeń i programy zapisują wyłącznie w `$DANACO_SESSION/native/`. Wyjście poza katalog, także dowiązaniem, kończy się błędem `outside_session`. |
| Wyciszenie bez oczekiwania | Zdarzenie doręczenia można wyciszyć (sekcja 4.1); nie powstaje przez to żadna droga czekania, a wynik zawsze jest w pliku sesji. |
| Rola Operatora | Rolę nadaje wyłącznie kod Code CLI w `submit`; wejście narzędzia jej nie niesie (sekcja 4.3). |

## 2. Definicja narzędzia

Kontrakt jest zgodny z `/danaco-nexus/danaco-projects/danaco-code/src/tools/tool.ts` (`name`, `title`, `description`, `inputSchema`, `sideEffects`, `annotations`, `run(input, context)`), z dodatkami rdzenia.

```ts
import { defineTool } from "../core/index.ts";

export const stat = defineTool<{ file_path: string }>({
  name: "Stat",
  description: "Zwraca metadane pliku.",
  sideEffects: "read", // "read" | "write" | "exec" | "network"
  inputSchema: {
    type: "object",
    properties: { file_path: { type: "string", minLength: 1, description: "Ścieżka pliku. Domyślnie brak (wymagany)." } },
    required: ["file_path"],
    additionalProperties: false,
  },
  async run(input, context) {
    const path = context.guard.check("read", input.file_path);
    return { text: path };
  },
});
```

Pola dodatkowe definicji:

| Pole | Znaczenie | Domyślnie |
|---|---|---|
| `limitParameter` | Druga nazwa parametru limitu znaków zgodna z MCP (np. `max_output_chars`); ma pierwszeństwo przed `max_chars`. Narzędzie deklaruje ją we własnym schemacie. | brak |
| `keep` | Która część wyniku zostaje po ucięciu: `head`, `tail`, `both`. | `head` |
| `masking` | `false` wyłącza maskowanie sekretów w wyniku tego narzędzia. | `true` |
| `control` | `true` oznacza narzędzie sterujące (wykaz, zatrzymanie): pomija kolejkę i limit równoległości, nadal działa w tle. Znacznik można podać także na poleceniu (sekcja 2.1). | `false` |
| `pool` | Nazwa puli równoległości zadań długich (małe litery, cyfry, podkreślnik, np. `agent`). Zadania puli nie zajmują limitu wspólnego `WORK_PARALLEL`; mają własny limit (sekcja 4.2). Znacznik można podać także na poleceniu. | brak (limit wspólny) |
| `operator` | `true`: wywołanie wymaga roli Operatora (sekcja 4.3); bez roli jest odrzucane w potwierdzeniu błędem `operator_required`. Znacznik można podać także na poleceniu. | `false` |

Schemat wejścia obsługuje: `type` (także tablica typów), `enum`, `minimum`, `maximum`, `minLength`, `maxLength`, `pattern`, `minItems`, `maxItems`, `items`, `properties`, `required`, `additionalProperties`. Walidacja zwraca wszystkie naruszenia naraz, po polsku. Każdy parametr musi mieć `description` w języku polskim zakończony wartością domyślną.

Wynik narzędzia (`ToolResult`): `text` (obowiązkowy, czysty, bez nagłówków i powtórzeń), `data` (dane strukturalne dla Code CLI, nie trafiają do kontekstu), `isError`, `view`, `keep`, `silent` (`true` pomija zdarzenie `result` tego wywołania; sekcja 4.1), `exitCode` i `signal` (kod wyjścia i sygnał do rekordu zadania; bez nich rdzeń wpisuje wartości ostatniego procesu uruchomionego przez `context.spawn`). Błąd zgłasza się wyjątkiem `new ToolError(kod, komunikat, podpowiedź)`; agent otrzymuje `ERR kod: komunikat podpowiedź`.

### 2.1 Polecenia wewnątrz narzędzia

Jedno narzędzie to jedno pojęcie; operacje są poleceniami wybieranymi parametrem (domyślnie `action`, jak w MCP).

```ts
import { defineCommandTool } from "../core/index.ts";

export const work = defineCommandTool({
  name: "Work",
  description: "Zarządza zadaniami w tle.",
  sideEffects: "exec",
  control: true,
  parameter: "action",        // nazwa parametru wyboru; domyślnie "action"
  defaultCommand: "list",      // opcjonalnie; bez niego parametr wyboru jest wymagany
  shared: {},                   // parametry wspólne wszystkich poleceń
  commands: {
    list: { description: "wykaz zadań", sideEffects: "read", run: async (_input, context) => ({ text: context.work.list().map((item) => item.id + " " + item.state).join("\n") }) },
    stop: {
      description: "zatrzymuje zadanie",
      properties: { work_id: { type: "string", pattern: "^work-[0-9]+$", description: "Identyfikator zadania. Domyślnie brak (wymagany)." } },
      required: ["work_id"],
      run: async (input, context) => ({ text: JSON.stringify(context.work.stop(String(input["work_id"]))) }),
    },
  },
});
```

Rdzeń składa schemat zbiorczy (parametr wyboru z wykazem poleceń, parametry wspólne, parametry poleceń) i waliduje wywołanie względem schematu wybranego polecenia: parametr innego polecenia daje `nieznane pole`. Parametr o tej samej nazwie w dwóch poleceniach musi mieć identyczny schemat. Nazwy poleceń: małe litery, cyfry, podkreślnik. Wybrane polecenie jest w `context.call.command`.

Polecenie przyjmuje własne znaczniki `control`, `pool` i `operator`; znacznik polecenia ma pierwszeństwo przed znacznikiem narzędzia. Dzięki temu polecenia `status`, `list` i `stop` nie stoją w kolejce za długim `run` tego samego narzędzia:

```ts
commands: {
  run: { description: "prowadzi przepływ", pool: "agent", run: runFlow },
  status: { description: "stan przepływu", control: true, sideEffects: "read", run: flowStatus },
  stop: { description: "zatrzymuje przepływ", control: true, run: stopFlow },
  purge: { description: "usuwa historię", operator: true, run: purgeFlow },
}
```

### 2.2 Eksport z `index.ts`

Każdy przydzielony katalog (katalog programu i każdy podkatalog z narzędziami) ma `index.ts` z eksportem nazwanym `tools`:

```ts
import type { ToolDefinition } from "../core/index.ts";
export const tools: readonly ToolDefinition[] = [stat, work];
```

Kontrole rdzenia odnajdują narzędzia po tym eksporcie. Gdy `index.ts` programu dołącza tablice podkatalogów, narzędzie należy do najgłębszego katalogu, który je eksportuje. Programy importują wyłącznie `native/core` i `native/safety`.

## 3. Kontekst wywołania (`ToolContext`)

| Pole | Opis |
|---|---|
| `env`, `cwd`, `clock` | Środowisko, katalog roboczy, zegar (`now`, `monotonicNow`, `setTimeout` zwracający funkcję anulującą). Narzędzie nie używa `Date.now` ani globalnego `setTimeout`. |
| `signal` | `AbortSignal` zatrzymania zadania. Narzędzie kończy pracę po sygnale i zwraca wynik częściowy. |
| `settings` | Ustawienia rdzenia (sekcja 9). |
| `call` | `{ id: "work-N", tool, command, role }`; `role` to `"operator"` albo `null` (sekcja 4.3). |
| `session` | `dir`, `id`, `area(program)` (katalog `$DANACO_SESSION/native/<program>`, tworzony przy użyciu), `path(...człony)` (ścieżka sprawdzona), `write(ścieżkaWzględna, tekst)` (zapis atomowy, zwraca ścieżkę bezwzględną). |
| `guard` | Strażnica ścieżek (sekcja 7). |
| `work` | Wgląd w rejestr zadań: `list()`, `get(id)`, `stop(id, powód)`. Bez oczekiwania. |
| `processes` | Procesy usługowe żyjące dłużej niż zadanie (sekcja 5.1). |
| `deferred` | Zadania odroczone i okresowe poza wywołaniem narzędzia (sekcja 5.2). |
| `delivery(tryb)` | Doręczanie zdarzeń tego wywołania: `all`, `error`, `none` (sekcja 4.1). |
| `timer({ thresholdMs, intervalMs })` | Próg i okres timera tego jednego zadania w ms; odliczanie progu biegnie od przyjęcia zadania. Odpowiednik `timer_interval_s` z MCP. |
| `notify({ text, topic, data })` | Zdarzenie `notice` powiązane z wywołaniem (sekcja 4). Działa także po zakończeniu wywołania, gdy narzędzie zachowało kontekst (subskrypcja, bariera). |
| `emit(notatka)` | Notatka postępu (do 200 znaków); ostatnia trafia do zdarzeń `status` i do `WorkRecord.note`. |
| `permission(prośba)` | Bramka uprawnień Code CLI; zgodę zgłasza samo narzędzie przed skutkiem ubocznym. |
| `audit(zdarzenie)` | Wpis do dziennika audytu z nazwą narzędzia i identyfikatorem zadania. |
| `spawn(żądanie)` | Proces potomny (sekcja 5). |
| `service<T>(nazwa)` | Wąski interfejs innego programu podłączony przez integratora; brak daje `ERR service_missing`. Interfejs podłączony jako `contextual((context) => …)` powstaje dla kontekstu zadania, które o niego prosi. |

Zależność od innego programu deklaruje się typem interfejsu we własnym programie i pobiera przez `context.service<Typ>("nazwa")`; w testach podaje się zaślepkę w `services`.

## 4. Wykonawca, potwierdzenie i zdarzenia

```ts
const receipt = executor.submit("Bash", { command: "make build" });
// { accepted: true, id: "work-12", tool: "Bash", command: null, state: "running" | "queued", text: "work-12" }
// odrzucenie: { accepted: false, id: null, state: "rejected", text: "ERR invalid_argument: …", error: { code, message, hint } }
```

Wywołanie niepoprawne (nieznane narzędzie, błąd schematu, pełna kolejka) jest odrzucane w potwierdzeniu i nie tworzy zadania. Każde przyjęte wywołanie jest zadaniem `work-N`.

Zdarzenia kanału doręczeń (`DeliveryChannel.deliver(event)`); pole `text` jest treścią do kontekstu agenta:

| `type` | Kiedy | Pola poza `id`, `tool`, `command`, `at`, `text` |
|---|---|---|
| `result` | zakończenie zadania | `state` (`done`, `error`, `stopped`, `lost`), `isError`, `chars`, `omitted`, `resultPath`, `durationMs`, `data`; `exitCode` i `signal`, gdy zadanie prowadziło proces albo podało je w wyniku; `foreign: true` dla zadania utraconego, którego nie zlecił odbiorca |
| `timer` | przekroczenie progu długiego zadania | `elapsedMs`, `intervalMs` |
| `status` | co okres po rejestracji timera | `state`, `elapsedMs`, `note` |
| `notice` | `context.notify(…)` narzędzia: zdarzenie subskrypcji, rozstrzygnięcie bariery | `topic`, `chars`, `omitted`, `noticePath`, `data` |
| `operator` | `executor.operatorMessage(…)` wywołane przez Code CLI: wiadomość Operatora dla agenta | `chars`, `messagePath`, `data` |
| `definition` | schemat i skill narzędzia doręczane na żądanie (sekcja 12) | `plugin`, `reason` (`first_call`, `invalid_arguments`, `explicit`, `compaction`), `chars`, `omitted`, `definitionPath`, `skill` |
| `assistant` | `executor.assistantMessage(…)`: wiadomość asystenta bocznego dla agenta (pozycja kolejki dodana przez koordynatora); nie jest wiadomością Operatora | `actor` (narzędzie asystenta), `chars`, `messagePath`, `data` |
| `escalation` | eskalacja do Operatora (pieczęć stanu Operatora, sekcja 13); zdarzenie roli Operatora — Code CLI pokazuje je Operatorowi i nie przekazuje do kontekstu agenta | `role` (`"operator"`), `topic` (`seal_violation`), `chars`, `data` (`kind`, `file`, `path`, `reason`, `restored`, `rejected_path`) |

Zdarzenie `notice` ma `id`, `tool` i `command` wywołania, które je wysłało. Treść jest maskowana i ucinana do limitu znaków wywołania; treść ucięta trafia w całości do `$DANACO_SESSION/native/results/work-N.notice-K.txt` (`noticePath`). Jedno wywołanie ma nadal dokładnie jedno zdarzenie `result`; zdarzenia pośrednie i późniejsze są typu `notice`.

Zdarzenie `operator` nie jest wynikiem narzędzia: `id` nadaje wywołujący (np. `prompt-N`), treść nie jest maskowana ani ucinana. Narzędzie nie ma drogi do wysłania tego zdarzenia; wysyła je wyłącznie kod Code CLI:

```ts
executor.operatorMessage({ id: "prompt-3", text: "treść wiadomości", tool: "PromptQuery", command: "release", messagePath: "/ścieżka/pliku", data: { remaining: 2 } });
// zdarzenie: { type: "operator", id, tool (domyślnie "Operator"), command (domyślnie null), at, text, chars, messagePath (domyślnie ""), data }
```

Wynik ucięty ma postać: zachowana część, a po niej wiersz `[pominięto N zn.; pełny wynik: /ścieżka/bezwzględna/work-N.txt]`. Kanał podłącza Code CLI przez `new Executor({ channel })` albo `executor.attach(channel)`; zdarzenia sprzed podłączenia czekają w pamięci. `eventHeading(event)` daje jednowierszowy nagłówek dla kanału tekstowego: `work-N Narzędzie polecenie [stan, kod K, czas]` dla `result` (człon `kod K` tylko przy znanym kodzie wyjścia), `work-N Narzędzie polecenie [temat]` dla `notice`, `Operator <id>` dla `operator`.

Pozostałe metody wykonawcy: `stop(id, powód)` (zadanie oczekujące kończy się od razu, działające dostaje sygnał anulowania, a po `2 × WORK_STOP_GRACE_MS + 250 ms` jest rozliczane przymusowo), `works()`, `work(id)`, `forget(id)` (usuwa z pamięci rekord zadania zakończonego, gdy narzędzie porządkujące usunęło jego plik stanu; `works()` przestaje go zwracać), `metrics()`, `tools()` (definicje do pola `tools` żądania API z dodanym `max_chars`), `configure(limity)` i `prioritize(id, priorytet)` (sterowanie Operatora), `services()` i `stopService(nazwa, powód)` (procesy usługowe, sekcja 5.1), `deferred()` i `cancelDeferred(nazwa)` (zadania odroczone, sekcja 5.2), `operatorMessage(wiadomość)`, `shutdown()` (zamknięcie przez Code CLI: zatrzymuje odliczania zadań odroczonych, zadania i procesy usługowe; obietnica spełnia się po ich rozliczeniu; od wywołania `shutdown()` metoda `submit` odrzuca każde wywołanie kodem `session_closed` bez zapisu w katalogu sesji, więc usunięty katalog nie powstaje ponownie). Pole `origin` podaje znacznik zlecającego.

Stan zadania (`WorkRecord`): `id`, `tool`, `command`, `state` (`queued`, `running`, `done`, `error`, `stopped`, `lost`), `priority`, `host` (PID procesu prowadzącego), `acceptedAt`, `startedAt`, `endedAt`, `pids`, `timer`, `note`, `resultPath`, `chars`, `inputHash`, `exitCode` i `signal` (ostatni proces zadania albo wartości z wyniku narzędzia; `null`, gdy nie dotyczy), `origin` (znacznik zlecającego), `role` (`"operator"` albo `null`), `pool` (pusty napis to limit wspólny), `control`, `delivery` (`all`, `error`, `none`), `delivered` (czy zdarzenie `result` trafiło do kanału; `null` przed zakończeniem). Osiem ostatnich pól rdzeń wypełnia zawsze; w typie są opcjonalne, aby kod budujący rekord w testach pozostał poprawny. Stan jest trwały w `$DANACO_SESSION/native/work/work-N.json`; numeracja trwa po ponownym uruchomieniu.

Zadania niezakończone procesu, który już nie istnieje, dostają stan `lost`. Zdarzenie `result` bez oznaczenia dostaje wyłącznie zlecający: wykonawca o tym samym niepustym znaczniku `origin` (`new Executor({ origin })` albo zmienna `DANACO_TOOLS_CORE_ORIGIN`; Code CLI podaje stały identyfikator swojej rozmowy). Zadanie innego zlecającego albo bez znacznika jest doręczane z `foreign: true` i tekstem `… zadanie obce, nie zlecił go odbiorca tego zdarzenia: zlecający X.`; przy `DANACO_TOOLS_CORE_WORK_LOST_FOREIGN=skip` nie jest doręczane wcale (stan `lost` i wpis dziennika powstają zawsze).

### 4.1 Wyciszenie zdarzenia doręczenia

Odpowiedniki `notify` i `deliver=none` z MCP. Wyciszenie nie tworzy żadnej drogi oczekiwania: wywołanie nadal wraca natychmiast, plik wyniku `results/work-N.txt` i rekord zadania powstają zawsze, a stan odczytuje się narzędziem `Work`.

| Droga | Kto decyduje | Skutek |
|---|---|---|
| `context.delivery("all" \| "error" \| "none")` | narzędzie w trakcie pracy, zwykle z własnego parametru (`notify`, `deliver`) | `error`: zdarzenie `result` tylko dla stanu innego niż `done`; `none`: brak zdarzenia `result` tego wywołania |
| `return { text, silent: true }` | narzędzie przy zwrocie wyniku (np. `deliver=change` bez zmiany) | brak zdarzenia `result` tego jednego wyniku |
| `executor.submit(nazwa, wejście, { delivery })` | kod Code CLI | tryb początkowy wywołania |
| `context.deferred.set({ …, delivery })` | narzędzie ustawiające zadanie odroczone | tryb wywołań uruchamianych z zegara |

Żaden tryb nie wycisza zdarzeń `timer` i `status`: timer długich zadań wyłącza i zmienia wyłącznie Operator (polecenie `timers` narzędzia `Work`). Rekord ma `delivery` (tryb) i `delivered` (`false` dla wyniku wyciszonego); pomiar ma wtedy `delivered: 0`, a wpis `finish` dziennika pole `silent: true`. Zdarzenie `notice` nie podlega wyciszeniu.

### 4.2 Polecenia sterujące i pule równoległości

Wywołanie sterujące (znacznik `control` narzędzia albo polecenia) startuje od razu, poza kolejką i limitami. Pozostałe wywołania należą do puli: pusta nazwa to limit wspólny `WORK_PARALLEL` (8), nazwana pula ma limit `WORK_POOL_LIMIT_<PULA>` albo domyślny `WORK_POOL_LIMIT` (16). Zadania puli nazwanej nie zajmują limitu wspólnego, więc długie tury agentów nie blokują pozostałych narzędzi. Limit na narzędzie `WORK_PARALLEL_<NARZĘDZIE>` obowiązuje w każdej puli.

Pulę wywołania rozstrzyga pierwsza trafiona pozycja:

1. zmienna Operatora `DANACO_TOOLS_CORE_WORK_POOL_TOOL_<NARZĘDZIE>_<POLECENIE>=pula`, potem `…_<NARZĘDZIE>=pula`;
2. opcja integratora `new Executor({ pools: { "AgentStart": "agent", "AgentWorkflow.run": "agent" } })`;
3. znacznik `pool` polecenia;
4. znacznik `pool` narzędzia.

Integrator może też wskazać wywołania sterujące bez zmiany kodu programu: `new Executor({ control: ["AgentWorkflow.status", "AgentWorkflow.list", "AgentWorkflow.stop", "TaskDispatch.status"] })` (sama nazwa narzędzia obejmuje wszystkie polecenia). Rekord zadania ma pola `pool` i `control`.

### 4.3 Rola Operatora

Rola jest pojęciem rdzenia. Domyślnie wywołanie nie ma roli (`context.call.role === null`). Rolę nadaje wyłącznie kod Code CLI trzecim argumentem `submit`, gdy wywołanie pochodzi od Operatora (polecenie z klawiatury, panel Operatora), nigdy model:

```ts
executor.submit("PromptQuery", { action: "add", content: "…" }, { role: "operator" });
```

Wejście narzędzia nie niesie roli: pole `role` w wejściu jest zwykłym nieznanym polem schematu. Interfejsy przekazywane narzędziom (`context.deferred`, usługi `executor` podłączane przez integratora) wywołują `submit` bez roli; adapter integratora nie może przekazywać trzeciego argumentu z danych narzędzia.

Narzędzie wymaga roli na dwa sposoby:

- deklaracją `operator: true` na narzędziu albo poleceniu: wywołanie bez roli jest odrzucane w potwierdzeniu (`ERR operator_required: Polecenie add wymaga roli Operatora.`) i nie tworzy zadania;
- w trakcie pracy: `hasOperatorRole(context)` (wartość logiczna) albo `requireOperator(context, podpowiedź?)`, które zgłasza ten sam błąd `operator_required`.

Rola trafia do rekordu zadania (`role`) i do wpisu `accept` dziennika. Bramka programu `prompt-query` (`native/prompt-query/access.ts`: usługa `prompt_query_operator`, `OperatorGate.submit`) przełącza się na rolę rdzenia bez zmiany zachowania: `hasOperatorRole(context)` programu zastępuje funkcja rdzenia o tej samej nazwie i znaczeniu, `OperatorGate.submit(submit, wejście)` zastępuje `executor.submit("PromptQuery", wejście, { role: "operator" })`, kod błędu i brzmienie komunikatu są identyczne, a zdarzenie wydania pozycji kolejki wysyła `executor.operatorMessage` zamiast zdarzenia `result` z `data.kind`.

**Upoważnienie asystenta.** Typ `CallRole` ma dwie wartości: `"operator"` i `"assistant"`. Wartość `"assistant"` nie jest rolą Operatora: nadaje ją wyłącznie kod połączeń asystentów bocznych wywołaniom narzędzi zgłoszonym przez model asystenta, razem z nazwą narzędzia asystenta w opcji `actor`:

```ts
executor.submit("PromptQuery", { action: "add", content: "…" }, { role: "assistant", actor: "SubcorAssist", definition: false });
```

Narzędzie odczytuje je jako `context.call.role === "assistant"` i `context.call.actor`; `hasOperatorRole(context)` zwraca wtedy `false`, deklaracja `operator: true` odrzuca wywołanie, a wynik trafia do zwykłego obszaru wyników. Opcja `actor` bez roli `assistant` jest pomijana. Upoważnienie rozpoznaje program `prompt-query` (odczyt, dodanie pozycji i zmiana kolejności; pozycja dostaje pochodzenie `origin` równe `actor`). Treść napisana przez model nigdy nie jest wydawana jako wiadomość Operatora: kanał doręczeń ma dla niej osobne zdarzenie `assistant` (`executor.assistantMessage`).

Bez funkcji `permission` integratora rdzeń przepuszcza zwykłe skutki uboczne, a cel zastrzeżony dla Operatora (`target` zaczynający się od `operator:`) odrzuca: wywołanie bez roli Operatora nie przyznaje sobie sterowania Operatora. Wynik wywołania z rolą Operatora jest zapisywany w obszarze `operator-results` katalogu sesji (stała `OPERATOR_RESULTS_DIRECTORY`), który `createNative` dopisuje do ścieżek chronionych; `Work output` i `Work result` odmawiają go wywołaniu bez roli (`ERR operator_required`).

Procesy potomne dostają znacznik środowiska `DANACO_TOOLS_CORE_CALL` (`CALL_MARKER`); `launchedByTool()` rozpoznaje go we własnym środowisku albo w środowisku startowym procesu nadrzędnego, a polecenia konsolowe Operatora (`prompt-query/cli.ts`, `sub-assist/cli.ts`) odmawiają wtedy pracy także z pseudoterminalem. `rejectOperatorConsole` odrzuca uruchomienie obu plików w poleceniu terminala (`ERR operator_required`). `rejectOperatorConsole` i `reviewByTerminal` rdzenia stosują `CronCreate`, `TestRun` i `EvidenceRecord`.

## 5. Procesy potomne

Proces zadania uruchamia się wyłącznie przez `context.spawn`, proces żyjący dłużej niż zadanie wyłącznie przez `context.processes` (sekcja 5.1):

```ts
const outcome = await context.spawn({
  argv: ["git", "status", "--short"],
  cwd: "/ścieżka",            // domyślnie context.cwd
  env: { LC_ALL: "C" },       // dokładane do środowiska bez zmiennych z poświadczeniami
  stdin: "tekst",             // opcjonalnie
  timeoutMs: 30_000,          // opcjonalnie; po limicie TERM, po karencji KILL całej grupy
  captureChars: 100_000,      // ile znaków początku każdego strumienia trzymać w pamięci
  signal: own.signal,         // opcjonalnie; zatrzymuje sam proces (stopped: true), zadanie trwa dalej
  onLine: (stream, line) => context.emit(line),
  onStart: (handle) => { keep = handle; }, // opcjonalnie; uchwyt { pid, write(tekst), end() } wejścia procesu
});
// outcome: pid, exitCode, signal, timedOut, stopped, stdout, stderr, stdoutPath, stderrPath, stdoutChars, stderrChars, durationMs
```

`await` wewnątrz `run` jest poprawne, bo `run` działa w tle. Proces startuje w osobnej grupie; zatrzymanie zadania kończy całą grupę. Pełne wyjście trafia do `$DANACO_SESSION/native/work/work-N.<k>.stdout` i `.stderr`. Zmienne o nazwach zawierających `TOKEN`, `SECRET`, `PASSWORD`, `PASSWD`, `CREDENTIAL`, `API_KEY`, `APIKEY`, `PRIVATE_KEY`, `AUTH` nie są przekazywane procesowi, o ile nie podano ich w `env` żądania. `cleanOutput(tekst)` usuwa sekwencje terminala, powroty karetki, spacje końcowe i zwija powtórzone wiersze (`wiersz (×N)`).

Praca odłączona: z `lingering: true` wynik procesu przychodzi dopiero po zakończeniu procesów, które odłączyły się od grupy startowej i niosą znacznik zadania (`nohup … &`, `setsid -f`, `disown`); zadanie pozostaje czynne, podlega limitowi czasu i zatrzymaniu, a wynik ma pole `lingeredMs`. Narzędzia `Bash` i `PowerShell` ustawiają to pole zawsze.

Wejście strumieniowe: z `onStart` wejście procesu pozostaje otwarte do `handle.end()` albo końca procesu; `stdin` (jeśli podane) jest zapisywane jako pierwsze. `handle.write(tekst)` zwraca `false`, gdy wejście jest zamknięte. Uchwyt można przekazać innemu zadaniu (np. wiadomość do pracującego agenta między krokami tury). Kod wyjścia i sygnał ostatniego procesu zadania rdzeń wpisuje do rekordu zadania i zdarzenia `result`.

Narzędzie przyjmujące wiersz poleceń wywołuje przed uruchomieniem `rejectWaitingCommand(polecenie, dialekt?, opcje?)` (dialekt `bash` albo `powershell`, opcje `{ env, stdin, maxSeconds }`). Ocena jest rozbiorem składni polecenia (`cmdline.ts`, `invocation.ts`, `waitrules.ts`), nie wzorcem tekstu: `sleep`, `wait`, `watch`, `tail -f`, `read -t`, `Start-Sleep`, `Wait-Process`, `inotifywait`, `cat` bez pliku, `yes` bez odbiorcy, `nc -l`, `ping` i `flock` ponad limit, wstrzymanie w kodzie wbudowanym interpretera oraz pętle odpytujące dają `ERR waiting_command`; polecenie o nazwie programu albo treści nieustalonej statycznie (zmienna o nieznanej wartości w pozycji programu, kod podany interpreterowi potokiem) daje `ERR unresolved_program`. `findWaitingCommand` zwraca nazwę pierwszego polecenia czekającego, `inspectWaiting` pełną listę ustaleń, `denyWaiting` jest tym samym odrzuceniem pod nazwą używaną przez `native/safety`. To jedyne źródło tej oceny dla `Bash`, `PowerShell`, `CronCreate`, `ProgramsRun`, `TestRun`, `EvidenceRecord`, `Vm*Exec` i `SessionPolicy`.

### 5.1 Procesy usługowe

Proces usługowy żyje dłużej niż zadanie, które go uruchomiło: serwer języka, trwała sesja `pwsh` albo `bash`. Jest jedyną dozwoloną drogą do takiego procesu (zamiast `node:child_process` w programie). Żadna metoda nie czeka na proces.

```ts
const running = context.processes.get("lsp-typescript") ?? context.processes.start({
  name: "lsp-typescript",                  // unikalna w sesji: litery, cyfry, kropka, podkreślnik, łącznik; do 64 znaków
  argv: ["typescript-language-server", "--stdio"],
  cwd: "/ścieżka",                          // domyślnie context.cwd
  env: { LC_ALL: "C" },                    // jak w context.spawn: bez zmiennych z poświadczeniami
  capture: "stderr",                       // "stderr" (domyślnie) | "all" | "none": strumienie zapisywane do plików sesji
  idleMs: 600_000,                         // opcjonalnie: zatrzymanie po tylu ms bez wejścia i wyjścia
});
const leave = running.subscribe({
  data: (stream, chunk) => parser.push(chunk),   // surowe bajty (Uint8Array), np. ramki Content-Length
  line: (stream, line) => lines.push(line),      // pełne wiersze tekstu
  exit: (record) => pool.delete(record.name),    // koniec procesu, rekord końcowy
});
running.write("tekst albo Uint8Array");  // false, gdy proces już nie działa
running.closeInput();
running.info();                          // ServiceProcessRecord
running.stop("powód");                   // TERM grupy, po WORK_STOP_GRACE_MS KILL; wraca natychmiast
leave();                                 // wyrejestrowanie odbiorcy
```

| Metoda `context.processes` | Działanie |
|---|---|
| `start(żądanie)` | Uruchamia proces w osobnej grupie i wraca natychmiast z uchwytem. Błędy: `service_exists` (nazwa działającego procesu), `service_limit` (limit `SERVICE_MAX`), `spawn_failed`, `invalid_argument`. |
| `get(nazwa)` | Uchwyt działającego procesu tego procesu Code CLI albo `undefined`. Uchwyt działa w każdym późniejszym zadaniu. |
| `list()` | Rekordy wszystkich procesów usługowych sesji, także zakończonych. |
| `stop(nazwa, powód?)` | `true`, gdy wysłano zatrzymanie; działa także dla procesu innego żywego procesu Code CLI tej sesji. |

Rekord (`ServiceProcessRecord`): `name`, `program`, `pid`, `host`, `state` (`running`, `exited`, `stopped`, `failed`, `lost`), `startedAt`, `endedAt`, `exitCode`, `signal`, `tool` i `work` (kto uruchomił), `stdoutPath`, `stderrPath` (pusty napis, gdy strumień nie jest zapisywany), `reason`, `stamp`. Stan jest trwały w `$DANACO_SESSION/native/services/<nazwa>.json`, wyjście w `services/<nazwa>.stdout` i `.stderr`.

Sprzątanie: `executor.shutdown()` zatrzymuje wszystkie procesy usługowe i czeka na ich koniec; przy nagłym końcu procesu Code CLI grupy dostają KILL. Proces pozostały po gospodarzu, który już nie istnieje, następny wykonawca tej sesji kończy sygnałem TERM (tylko gdy znacznik startu z systemu potwierdza, że to ten sam proces) i oznacza jako `lost`. Operator ma `executor.services()` i `executor.stopService(nazwa, powód)`; limit działających procesów ustawia `SERVICE_MAX`. Dziennik: `service_start`, `service_stop`, `service_exit`, `service_lost`.

### 5.2 Zadania odroczone i okresowe

Zadanie odroczone uruchamia wywołanie narzędzia w tle po czasie albo co okres, na zegarze rdzenia, niezależnie od tego, czy trwa jakiekolwiek wywołanie narzędzia. Przykład: zatrzymanie maszyny po `ttl_min`.

```ts
context.deferred.set({
  name: "vm-ttl-" + machine,              // unikalna w sesji; ponowne ustawienie tej samej nazwy zastępuje poprzednie
  delayMs: ttlMin * 60_000,               // liczba całkowita ≥ 0
  everyMs: 300_000,                       // opcjonalnie: okres powtórzeń, najmniej DEFERRED_MIN_INTERVAL_MS
  runs: 12,                               // opcjonalnie: najwyższa liczba uruchomień zadania okresowego
  tool: "VmStop",                         // narzędzie rejestru; wejście jest sprawdzane od razu względem schematu
  input: { machine },
  delivery: "error",                      // opcjonalnie: doręczanie uruchomionych wywołań (sekcja 4.1)
});
context.deferred.cancel("vm-ttl-" + machine);   // true, gdy zadanie istniało
context.deferred.get(nazwa); context.deferred.list();
```

Uruchomienie jest zwykłym wywołaniem: dostaje `work-N`, wynik przychodzi zdarzeniem `result` (albo zostaje wyciszony), a uprawnienia sprawdza samo narzędzie docelowe. Wywołanie z zegara nigdy nie ma roli Operatora; narzędzie wymagające roli jest odrzucane już przy `set`. `delayMs: 0` daje wywołanie następcze po bieżącym obiegu zegara (zastępuje usługę `executor` w programach, które potrzebują jedynie wywołać inne narzędzie).

Rekord (`DeferredRecord`): `name`, `tool`, `input`, `dueAt` (czas zegara w ms), `everyMs`, `runsLeft`, `delivery`, `host`, `setBy` i `work` (kto ustawił), `fired`, `lastWork`, `lastError` (tekst odrzucenia ostatniego uruchomienia, np. pełna kolejka). Stan jest trwały w `$DANACO_SESSION/native/deferred/<nazwa>.json` (wejście zapisane jawnie, plik `0600`); zadanie jednorazowe znika po uruchomieniu. `executor.shutdown()` zatrzymuje odliczania, rekordy zostają; po wznowieniu sesji następny wykonawca przejmuje zadania gospodarza, który już nie istnieje, i uruchamia zaległe w najbliższym obiegu zegara. Błędy `set`: `invalid_argument`, `unknown_tool`, `operator_required`, `deferred_limit` (limit `DEFERRED_MAX`). Operator ma `executor.deferred()` i `executor.cancelDeferred(nazwa)`. Dziennik: `deferred_set`, `deferred_fire`, `deferred_cancel`.

Sygnał okresowy Code CLI jest zadaniem okresowym bez narzędzia: `executor.setSignal({ name, delayMs, everyMs })` zapisuje rekord z polem `signal: true` (`tool` puste, `setBy: "code-cli"`), a każde uruchomienie zgłasza nazwę odbiorcom `executor.onSignal(odbiorca)` (zwraca funkcję odłączającą) i nie tworzy zadania `work-N` ani zdarzenia doręczenia. Sygnał ustawia i usuwa wyłącznie kod Code CLI (`executor.cancelDeferred(nazwa)`): `context.deferred.set` z nazwą sygnału kończy się `ERR invalid_argument`, a `context.deferred.cancel` zwraca `false`. Rekord jest trwały tak jak zadanie odroczone i po wznowieniu sesji przejmuje go następny wykonawca. Rejestr zbiorczy używa sygnałów do oceny okresowej asystentów programu `sub-assist` i usuwa je przy zamknięciu sesji.

## 6. Limit znaków i pliki wyniku

- Parametr wspólny `max_chars` (liczba całkowita ≥ 0) rdzeń dodaje do schematu każdego narzędzia, które go nie deklaruje. Wartość domyślna 1000, górna granica `RESULT_LIMIT_MAX` (200 000).
- Pełny wynik (po maskowaniu) zapisuje wyłącznie rdzeń, zawsze do `$DANACO_SESSION/native/results/work-N.txt`. Narzędzie nie ucina wyniku i nie dopisuje wskazówek o pliku.
- Dodatkowe pliki narzędzie zapisuje przez `context.session.write("<program>/…", tekst)` i podaje ścieżkę bezwzględną w `text` albo `data`.

Układ katalogu sesji:

```
$DANACO_SESSION/native/
├─ results/work-N.txt          pełny wynik wywołania
├─ results/work-N.notice-K.txt pełna treść K-tego zdarzenia notice, gdy została ucięta
├─ work/work-N.json            stan zadania
├─ work/work-N.<k>.stdout      wyjście k-tego procesu zadania (.stderr analogicznie)
├─ services/<nazwa>.json       stan procesu usługowego (.stdout i .stderr obok)
├─ deferred/<nazwa>.json       zadanie odroczone albo okresowe
├─ catalog/<Narzędzie>.md      pełna definicja narzędzia: schemat i cały skill (sekcja 12)
├─ catalog/loaded-<klucz>.json stan załadowania definicji zlecającego
├─ audit.jsonl                 dziennik audytu z łańcuchem skrótów
├─ metrics.jsonl               pomiary wywołań
└─ <program>/…                 obszar programu z context.session.area("<program>")
```

Potwierdzenie odrzucenia (`Receipt.text`) podlega temu samemu limitowi: treść ponad limit jest ucinana, a pełna trafia do `results/rejected-N.txt`; nazwa narzędzia w potwierdzeniu ma najwyżej 80 znaków, a komunikat walidacji wymienia najwyżej 12 naruszeń z nazwami pól do 80 znaków.

## 7. Strażnica, maskowanie, dziennik, pomiary

- `context.guard.check(op, ścieżka, cwd?)` zwraca ścieżkę rozwiązaną albo zgłasza `ERR protected_path`; decyzja trafia do dziennika jako skrót ścieżki. `isProtected(ścieżka)`, `partition(ścieżki)` (dozwolone i liczba ukrytych), `exclusionGlobs(korzeń)` (wzorce dla `rg --glob`), `rules()` (opis reguł do pokazania Operatorowi: `roots` z listy Operatora, `segments`, `names`, `trees`, `prefixes`, `repositorySegments`, `external` — czy decyduje zewnętrzne źródło sekretów; program nie powiela listy we własnym tekście). Chronione: wpisy `DANACO_TOOLS_FILES_PATHS_PROTECTED` (dwukropki), człony `.ssh`, `.gnupg`, `.sekrety`, `.aws`, pliki `.env`, `.env.*` (poza szablonami), `*.env`, `.netrc`, `.pgpass`, klucze `id_*`, drzewa `/root`, `/etc/danaco/secrets`, pliki `/etc/shadow*`, `/etc/gshadow*`; sprawdzana jest także ścieżka po rozwiązaniu dowiązań. Każde narzędzie czytające albo zmieniające plik wywołuje `check` przed operacją. Opcja wykonawcy `workspace: (host) => WorkspaceGate` podłącza przestrzeń roboczą sesji (`check(op, adres, cwd?)`): `guard.check` zamienia adres `alias:ścieżka` na ścieżkę korzenia, wykonuje własną ocenę, a dla operacji `write` i `delete` wywołuje `workspace.check`, którego odmowa (`workspace_read_only`, `workspace_scope`, `workspace_outside`) trafia do dziennika jako `deny` z `reason: "workspace"`. Bez opcji strażnica działa bez zmian. Operacje `write` i `delete` na ścieżce z członem `.git` są odrzucane niezależnie od listy ścieżek chronionych (wnętrze repozytorium zmieniają wyłącznie polecenia git); odczyt pozostaje dozwolony. Maskowanie sekretów obejmuje tekst wyniku, pole `data` i notatkę postępu z `context.emit`.
- Maskowanie: rdzeń maskuje sekrety w wyniku, w polu `data`, w zdarzeniu `notice`, w notatce postępu i w dzienniku znacznikiem po polsku z rodzajem sekretu: `[ZAMASKOWANO: klucz prywatny]`, `[ZAMASKOWANO: nagłówek autoryzacji]`, `[ZAMASKOWANO: token Bearer]`, `[ZAMASKOWANO: token dostawcy]`, `[ZAMASKOWANO: poświadczenia w adresie URL]`, `[ZAMASKOWANO: hasło w poleceniu]`, `[ZAMASKOWANO: nagłówek z kluczem]`, `[ZAMASKOWANO: wartość poświadczenia]`. Do własnych tekstów służą `maskResult(tekst, context.settings)` (zwraca tekst i rodzaje; identyfikatory rodzajów `MaskKind` pozostają angielskie, nazwy polskie są w `MASK_LABELS`) i `mask(tekst, context.settings)` (niższe progi długości, ten sam znacznik z rodzajem). Własny znacznik buduje `maskMarker(rodzaj?)`: `maskMarker()` daje `[ZAMASKOWANO]`, `maskMarker("ciasteczko")` daje `[ZAMASKOWANO: ciasteczko]`. Tekst już zamaskowany nie jest maskowany ponownie. Stała `MASK` (`[MASKED]`) pozostaje wyłącznie dla zgodności wstecz; nowy kod jej nie używa.
- Dziennik audytu `audit.jsonl`: wyłącznie dopisywany; każdy wiersz ma `seq`, `ts`, `session`, `prev`, `hash` (SHA-256 z poprzedniego skrótu i treści). Rdzeń zapisuje `accept`, `finish`, `reject`, `stop`, `timer`, `lost`, `path`, `configure`, `notice`, `operator_message`, `delivery_failed` oraz zdarzenia procesów usługowych i zadań odroczonych (sekcje 5.1 i 5.2); narzędzie dopisuje własne przez `context.audit({ event: "…" })`. `verifyAudit(tekst)` zwraca `{ ok, records, brokenAt }`. Reguła skrótu jest dostępna programom: `auditDigest(poprzedniSkrót, JSON.stringify(wierszBezPolaHash))`, pierwszy wiersz używa `AUDIT_GENESIS`.
- Pomiary `metrics.jsonl`: na wywołanie `id`, `tool`, `command`, `state`, `at`, `queuedMs`, `runMs`, `totalMs`, `chars`, `delivered`, `omitted`. `executor.metrics()` zwraca sumy z podziałem na narzędzia, `parseMetrics(tekst)` czyta plik (dane dla SessionCost i benchmarku).

## 8. Testy z kanałem w pamięci

```ts
import { afterEach, expect, test } from "bun:test";
import { createHarness, ManualClock } from "../../core/testing.ts";
import { tools } from "../index.ts";

const harness = createHarness(tools, { program: "files", env: { DANACO_TOOLS_CORE_RESULT_LIMIT: "200" }, services: { lsp: lspStub } });
afterEach(async () => { await harness.executor.shutdown(); });

test("Stat zwraca ścieżkę", async () => {
  const receipt = harness.executor.submit("Stat", { file_path: "/etc/hosts" });
  expect(receipt.accepted).toBe(true);
  const event = await harness.channel.result(receipt.id); // pomoc wyłącznie testowa
  expect(event.text).toBe("/etc/hosts");
});
```

`createHarness(narzędzia, opcje)` tworzy rejestr (z kontrolą nazw), wykonawcę, `MemoryChannel` i tymczasowy katalog sesji w `$TMPDIR`; zwraca `executor`, `channel`, `registry`, `sessionDir`, `env`, `cleanup()`. `MemoryChannel`: `events`, `of(typ)`, `result(id)`, `next(warunek)`. `ManualClock` (`advance(ms)`, `pending`) przekazany w `opcje.clock` pozwala sprawdzić timer i zadania odroczone bez czekania: `clock.advance(60_000)`. Opcje wykonawcy spoza listy (`origin`, `pools`, `control`, `secrets`, `permission`) podaje się w `opcje.overrides`; rolę i doręczanie w trzecim argumencie `harness.executor.submit(nazwa, wejście, { role: "operator", delivery: "none" })`. Wynik wyciszony nie daje zdarzenia, więc test odczytuje go z `harness.executor.work(id)` i z pliku `resultPath`. Wzorzec użycia całego interfejsu: `/danaco-nexus/danaco-projects/danaco-code-mcp/native/core/tests/sample-tool.ts` i `executor.test.ts` obok niego. Testy programu leżą w `tests/*.test.ts` jego katalogu; uruchomienie: `cd native && bun test <program>`; kontrola typów: `cd native && bun run typecheck`.

## 9. Ustawienia Operatora

Zmienne `DANACO_TOOLS_CORE_<NAZWA>`; agent nie ma parametru, który je zmienia (poza `max_chars` w granicach `RESULT_LIMIT_MAX`).

| Zmienna | Pole `settings` | Domyślnie |
|---|---|---|
| `RESULT_LIMIT` | `resultLimit` | 1000 |
| `RESULT_LIMIT_MAX` | `resultLimitMax` | 200000 |
| `WORK_PARALLEL` | `parallel` | 8 |
| `WORK_PARALLEL_<NARZĘDZIE>` | `parallelPerTool` | bez limitu |
| `WORK_PRIORITY_<NARZĘDZIE>` | `priorities` | 0 (wyższy startuje wcześniej) |
| `WORK_QUEUE_MAX` | `queueMax` | 256 |
| `WORK_TIMER_THRESHOLD_MS` | `timerThresholdMs` | 60000 |
| `WORK_TIMER_INTERVAL_MS` | `timerIntervalMs` | 60000 |
| `WORK_STOP_GRACE_MS` | `stopGraceMs` | 2000 |
| `MASK_RESULTS` | `maskResults` | włączone |
| `MASK_MIN_VALUE`, `MASK_MIN_RESULT_VALUE` | `maskMinValue`, `maskMinResultValue` | 8, 16 |
| `PATH_HASH_LEN` | `pathHashLength` | 12 |
| `WORK_POOL_LIMIT` | `poolLimit` | 16 (limit puli bez własnego wpisu) |
| `WORK_POOL_LIMIT_<PULA>` | `pools` | `WORK_POOL_LIMIT` |
| `WORK_POOL_TOOL_<NARZĘDZIE>`, `WORK_POOL_TOOL_<NARZĘDZIE>_<POLECENIE>` | `toolPools` | brak (wartość to nazwa puli) |
| `WORK_LOST_FOREIGN` | `lostForeign` | `mark` (`skip` nie doręcza zadań utraconych obcego zlecającego) |
| `ORIGIN` | pole `origin` wykonawcy | pusty (ustępuje opcji `origin`) |
| `SERVICE_MAX` | `serviceMax` | 16 |
| `DEFERRED_MAX` | `deferredMax` | 64 |
| `DEFERRED_MIN_INTERVAL_MS` | `deferredMinIntervalMs` | 1000 |
| `DEFINITION_DELIVERY` | `definitionDelivery` | włączone (doręczanie definicji przy pierwszym wywołaniu; sekcja 12) |
| `DEFINITION_LIMIT` | `definitionLimit` | 24000 (limit znaków zdarzenia `definition`, minimum 200) |
| `DEFINITION_SKILL_LIMIT` | `definitionSkillLimit` | 3000 (limit części zasadniczej skilla w zdarzeniu) |
| `ISOLATION_PROGRAM` | program izolacji procesów potomnych (sekcja 14) | pusty: `unshare`, potem `bwrap` |

`<NARZĘDZIE>` to nazwa wielkimi literami (`DANACO_TOOLS_CORE_WORK_PARALLEL_BASH=2`). Ustawienia własne programu czyta program z `context.env` pod przedrostkiem `DANACO_TOOLS_<PROGRAM>_`.

## 10. Nazwy, nagłówki, licencje

Reguły nazw (kontrola przy rejestracji i w skrypcie):

- nazwa narzędzia `^[A-Z][A-Za-z0-9]*$`, najwyżej 64 znaki, bez słów `Danaco`, `Shell`, `Job`;
- pierwszy człon z rodzin: `Search`, `Task`, `Agent`, `Vm`, `Programs`, `Cron`, `Git`, `Test`, `Evidence`, `Code`, `Session`, `Media`; albo nazwa z listy: `Read`, `Write`, `Edit`, `Stat`, `NotebookEdit`, `Bash`, `PowerShell`, `Work`, `Monitor`, `Fetch`, `Report`, `Status`, `Lsp`, `Delete`, `Undo`, `PromptQuery`, `SubpromAssist`, `SubcorAssist`, `SubverAssist` (cztery ostatnie nadał Operator; obowiązują dosłownie);
- program z listy `PROGRAMS`: `core`, `safety`, `files`, `terminal`, `web`, `tasks`, `session`, `agents`, `programs`, `vm`, `cron`, `lsp`, `git`, `verify`, `prompt-query`, `sub-assist`, `media`; lista `ANNOUNCED_PROGRAMS` (programy nadane przez Operatora przed scaleniem ich gałęzi) jest pusta. Kontrola nazw i rejestr dopuszczają obie listy; gałąź programu dopisuje swój program do `PROGRAMS` przy scaleniu. Program `prompt-assist` i nazwa `PromptAssist` zostały usunięte: zastąpił je program `sub-assist`;
- parametry w snake_case (wyjątki: `taskId`, `blockedBy`, `activeForm`, `addBlockedBy`, `removeBlockedBy`, `addBlocks`, `removeBlocks`, `-A`, `-B`, `-C`, `-i`, `-n`), bez członów `job`, `jobs`, `shell`; każdy z opisem;
- opisy narzędzi, parametrów i poleceń bez słów `Shell` i `Job` (słowo `PowerShell` jest dozwolone);
- nazwa unikalna we wszystkich programach.

Nagłówek: każdy plik kodu (`.ts`, `.tsx`, `.mts`, `.cts`, `.js`, `.jsx`, `.mjs`, `.cjs`, `tsconfig*.json`, plik z wierszem `#!`) zaczyna się od pierwszego znaku trzema wierszami; wiersz `#!` jest jedynym dopuszczalnym wierszem przed nimi:

```
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0
```

Pliki `.py`, `.sh`, `.ps1` i podobne są w `native/` naruszeniem (nagłówek `//` nie jest w nich komentarzem); katalog `fixtures` nie jest zwolniony z kontroli: skrypt danych testowych pisze się w TypeScript (wiersz `#!/usr/bin/env bun`, po nim nagłówek), a próbki kodu w innych językach test tworzy w katalogu tymczasowym. Uwaga: hook zapisu środowiska dopisuje przed nagłówkiem wiersz `// Danaco Agent […]`; przed rewizją trzeba go usunąć, kontrola nagłówków go wykrywa.

Licencja: każdy katalog z narzędziami zawiera `LICENSE`, którego pierwszy wiersz brzmi `Narzędzia objęte tym plikiem licencji: A, B, C`, a dalsza treść jest identyczna z `native/LICENSE`. Plik tworzy polecenie z `--write-licenses`. Katalogiem z narzędziami jest każdy katalog, którego `index.ts` eksportuje tablicę `tools` albo pojedynczą definicję narzędzia (podkatalog definiujący narzędzie dołączane do tablicy `tools` katalogu nadrzędnego, np. `sub-assist/coordinator`); narzędzie należy do najgłębszego takiego katalogu.

Manifest `PROGRAM.md` w każdym katalogu z narzędziami wymienia każde narzędzie w odwrotnych apostrofach i wskazuje plik licencji:

```markdown
# Program Files

| | |
|---|---|
| **Klucz programu** | `files` |
| **Katalog** | `native/files` (eksport `tools` z `index.ts`) |
| **Licencja** | `native/files/LICENSE` |

## Narzędzia

| Narzędzie | Nazwa MCP | Polecenia | Licencja | Status |
|---|---|---|---|---|
| `Read` | `Read` (`danaco_read`) | — | `LICENSE` | zbudowane |
| `Work` | `Jobs` | `list`, `status`, `stop` | `LICENSE` | zbudowane |
```

Kontrole (kod wyjścia 0 bez naruszeń, 1 z naruszeniami na stderr, 2 przy błędnym użyciu):

```bash
cd /danaco-nexus/danaco-projects/danaco-code-mcp/native
bun core/scripts/check.ts all                 # nazwy, nagłówki, licencje, pluginy; kontrola pluginów zawsze ścisła (braki treści dają kod 1)
bun core/scripts/check.ts plugins             # sama kontrola pluginów
bun core/scripts/plugins.ts                   # generator pluginów: szkielety i pliki generowane
bun core/scripts/check.ts names --list        # wykaz program<TAB>narzędzie
bun core/scripts/check.ts headers
bun core/scripts/check.ts licenses --write-licenses   # zapis plików LICENSE i ponowna kontrola
bun core/scripts/check.ts all --root /inny/katalog/native --json
```

Te same kontrole jako funkcje do testów: `checkNames`, `toolProblems`, `checkHeaders(katalog)`, `headerProblem(ścieżka, treść)`, `discoverTools(katalogNative)`, `checkLicenses(katalogNative, narzędzia)`, `checkAll(katalogNative)`.

Kontrola `plugins` (układ `native/plugins`, zgodność `schema.json` i `plugin.json` z kodem, opisy krótkie, skille) oraz generator są opisane w `/danaco-nexus/danaco-projects/danaco-code-mcp/native/plugins/README.md`; funkcje `checkPlugins` i `generatePlugins` eksportuje `native/core/plugins.ts`.

## 11. Zastosowanie nowości w programach

Wykaz zmian, które zamykają braki zgłoszone wobec rdzenia; każda korzysta wyłącznie z interfejsu opisanego wyżej.

| Program | Zmiana |
|---|---|
| `lsp` (`protocol.ts`) | Serwer języka przez `context.processes.start({ name: "lsp-<język>", argv, capture: "stderr", idleMs })`; ramki protokołu z odbiorcy `data`; pula serwerów odtwarzana z `context.processes.get(nazwa)`. Wywołanie `api.shutdown()` przez integratora przestaje być potrzebne. |
| `terminal` (`PowerShell`, `Bash`) | Trwała sesja przez proces usługowy `pwsh -NoLogo -NoProfile -Command -` o nazwie sesji; polecenie zapisywane metodą `write`, koniec polecenia rozpoznawany po wierszu znacznika w odbiorcy `line`. Parametr `notify` przez `context.delivery`. Wiersz stanu z kodem wyjścia z `WorkRecord.exitCode`. |
| `vm` | `ttl_min` przez `context.deferred.set({ name: "vm-ttl-<maszyna>", delayMs, tool: <narzędzie zatrzymania>, input, delivery: "error" })`, anulowanie przy ręcznym zatrzymaniu. |
| `cron` | `deliver=none` i `deliver=error` przez `context.delivery`, `deliver=change` bez zmiany przez `silent: true`; uruchomienia terminowe przez `context.deferred` z `everyMs` zamiast długiego wywołania. |
| `agents` | `AgentStart`, `AgentSend` i polecenia `run` w puli `agent` (znacznik `pool` albo opcja `pools` integratora); polecenia `status`, `list`, `stop` z `control: true`; wiadomość między krokami tury uchwytem `onStart`; rozstrzygnięcie bariery `AgentWait` przez `context.notify({ topic: "barrier" })`. |
| `terminal/work` (`Monitor`, `Work`) | Zdarzenia subskrypcji przez `context.notify({ topic: "subscription" })`; okres timera jednego zadania przez `context.timer`; po `purge` wywołanie `executor.forget(id)`. |
| `session` | Opis listy chronionej z `context.guard.rules()`, skrót łańcucha z `auditDigest`. |
| `web` | Znacznik ciasteczka przez `maskMarker("ciasteczko")` zamiast stałej `MASK`. |
| `prompt-query`, `sub-assist` | Rola z `context.call.role` (`hasOperatorRole`, `requireOperator` rdzenia), wiadomość Operatora przez `executor.operatorMessage`. |
| integrator (`native/index.ts`) | `new Executor({ origin, pools, control })`; nadanie roli wyłącznie w kodzie obsługi poleceń Operatora. |

## 12. Katalog narzędzi i definicje na żądanie

Na starcie sesji agent dostaje wykaz wszystkich narzędzi z opisami krótkimi, bez schematów. Schemat i skill narzędzia trafiają do kontekstu dopiero przy pierwszym wywołaniu tego narzędzia. Treści leżą w `native/plugins` (standard: `/danaco-nexus/danaco-projects/danaco-code-mcp/native/plugins/README.md`).

### 12.1 Interfejs dla Code CLI

```ts
const executor = new Executor({ registry, env, channel, definitions: true, plugins: "/ścieżka/native/plugins" });

const start = executor.catalog();
// { plugins: [{ name: "files", title: "Pliki", tools: [{ name: "Read", short: "…" }] }], tools: 130, text: "…", chars: 21015 }
const loaded = executor.load("Stat");       // schemat i skill z plików pluginu, bez doręczania
const event = executor.describe("Stat");    // doręcza zdarzenie definition bez wykonania narzędzia
const reset = executor.compacted(["Stat"]); // po kompakcji kontekstu; zwraca narzędzia, których stan wyzerowano
executor.definitions();                     // narzędzia z definicją w kontekście
executor.catalogMeasure();                  // { tools, plugins, catalogChars, wireChars, skillChars, fullChars, ratio }
```

| Element | Działanie |
|---|---|
| Opcja `definitions` | `true` włącza doręczanie definicji w `submit`; domyślnie `false` (wykonawca z `createHarness` działa bez zmian). `createNative` włącza je, chyba że dostanie `definitions: false`. Operator wyłącza je zmienną `DANACO_TOOLS_CORE_DEFINITION_DELIVERY=0`. |
| Opcja `plugins` | Katalog pluginów; domyślnie `plugins` obok katalogu `core`. |
| `catalog()` | Wykaz startowy: każde narzędzie rejestru z nazwą i opisem krótkim, pogrupowane według pluginu (`pluginOf(nazwa, program)`), bez parametrów. `text` jest gotową treścią do kontekstu, `chars` jej rozmiarem. Opis krótki pochodzi z `plugin.json`; pusty zastępuje pierwsze zdanie opisu z kodu (do 500 znaków). |
| `load(nazwa)` | `{ tool, plugin, program, short, schema, schemaSource, skill, skillPath, essential }`. `schema` z `schema.json` pluginu (`schemaSource: "plugin"`); gdy pliku nie ma albo jest uszkodzony, schemat powstaje z definicji w kodzie (`"code"`). `skill` ma wartość `null`, gdy pliku nie ma albo jest szkieletem. `essential` to sekcje „Do czego służy”, „Zasady działania” i „Pułapki i typowe błędy”. Nieznane narzędzie: `ERR unknown_tool`. |
| `describe(nazwa)` | Składa i doręcza zdarzenie `definition` z powodem `explicit`; oznacza narzędzie jako załadowane. Działa także przy wyłączonym doręczaniu. |
| `compacted(nazwy?)` | Zeruje stan załadowania zlecającego (każde narzędzie dostanie definicję ponownie przy następnym wywołaniu) i od razu doręcza definicje wskazanych narzędzi z powodem `compaction`. Nazwy spoza rejestru są pomijane. |

### 12.2 Zachowanie `submit`

| Wywołanie | Skutek |
|---|---|
| pierwsze poprawne wywołanie narzędzia w sesji | zadanie `work-N` jest przyjęte i wykonywane od razu; potwierdzenie ma pole `definitionPath`; kanał dostaje zdarzenie `definition` (`id` zadania, `reason: "first_call"`) przed zdarzeniem `result` |
| kolejne wywołania tego narzędzia | bez zdarzenia `definition` |
| błędne argumenty (`invalid_argument`) | odrzucenie; tekst potwierdzenia kończy się wierszem `Schemat narzędzia doręczono zdarzeniem definition; pełna definicja: <ścieżka>`; zdarzenie `definition` (`id` `definition-N`, `reason: "invalid_arguments"`) niesie wiersz `Błędy wywołania: …` i schemat; skill jest dołączony tylko wtedy, gdy narzędzie nie było załadowane |
| wejście `{"definition": true}` (jedyne pole) | narzędzie nie jest wykonywane i nie powstaje zadanie; potwierdzenie `{ accepted: true, id: "definition-N", state: "running", text: "definition-N (definicja narzędzia X, bez wykonania)" }`; zdarzenie `definition` z powodem `explicit` |
| `submit(…, { definition: false })`, rola Operatora, wywołanie z zegara (`context.deferred`) | bez zdarzeń `definition`: wywołanie nie należy do kontekstu agenta |
| nieznane narzędzie, `operator_required`, pełna kolejka | odrzucenie bez zdarzenia `definition` |

Nazwa parametru `definition` jest zastrzeżona: narzędzie nie może jej deklarować (kontrola `plugins`). Zdarzenie jest doręczane po zwrocie potwierdzenia (`setImmediate`), przed startem `run` narzędzia.

### 12.3 Zdarzenie `definition`

Pole `text`:

```
Definicja narzędzia Stat (plugin files): pierwsze wywołanie w sesji; wywołanie work-3 zostało przyjęte i jest wykonywane.
Schemat wejścia:
{"type":"object","properties":{…},"required":["paths"],"additionalProperties":false}
Polecenia (parametr action, domyślnie list):          ← tylko narzędzie z poleceniami
- stop: zatrzymuje zadanie; wymagane: work_id; parametry: work_id
Skill, część zasadnicza:
## Do czego służy
…
Pełna definicja (schemat i cały skill): /…/native/catalog/Stat.md
```

Schemat trafia do kontekstu w całości. Część zasadnicza skilla jest ucinana do `DEFINITION_SKILL_LIMIT` (3000), a całe zdarzenie do `DEFINITION_LIMIT` (24000); treść ucięta kończy się wierszem `[pominięto N zn.; pełny wynik: <ścieżka>]`. Pełna definicja (schemat z wcięciami i cały skill bez nagłówka YAML) jest zapisywana przy każdym doręczeniu w `$DANACO_SESSION/native/catalog/<Narzędzie>.md` (`definitionPath`). Pola: `chars` to rozmiar pliku pełnej definicji, `omitted` liczba znaków, które nie trafiły do kontekstu, `skill` informuje, czy zdarzenie niesie skill. Zdarzenie nie podlega limitowi `max_chars` wyniku ani maskowaniu (treść pochodzi z plików repozytorium) i nie zmienia limitu 1000 znaków zdarzenia `result`. `eventHeading` daje `work-N Narzędzie [definicja]`. Dziennik: `definition` (`tool`, `reason`, `chars`, `delivered`), `definition_state_failed`.

### 12.4 Stan załadowania

Stan jest trwały w `$DANACO_SESSION/native/catalog/loaded-<klucz>.json` (`{ seq, tools: { Narzędzie: { at, by } } }`); `<klucz>` to `session` dla wykonawcy bez znacznika zlecającego albo 12 znaków skrótu SHA-256 znacznika `origin`, więc każda rozmowa Code CLI w tej samej sesji ma własny stan. Następny wykonawca tej sesji i tego zlecającego odczytuje stan przy starcie: narzędzie załadowane przed ponownym uruchomieniem nie dostaje definicji drugi raz. Plik uszkodzony jest traktowany jak pusty. Błąd zapisu w katalogu sesji nie przerywa wywołania (`definitionPath` jest wtedy pusty).

### 12.5 Pomiar

`executor.catalogMeasure()` i `bun core/scripts/plugins.ts measure` porównują rozmiar wykazu startowego (`catalogChars`) z sumą pełnych definicji: `wireChars` (nazwa, opis z kodu i schemat każdego narzędzia w zapisie JSON) oraz `skillChars` (skille bez nagłówka YAML); `ratio` to `catalogChars / (wireChars + skillChars)`.

## 13. Pieczęć integralności stanu Operatora

Moduł `native/core/seal.ts` jest jedynym miejscem, w którym stan Operatora dostaje i traci ważność. Chroni pliki, których treść zmienia wyłącznie Operator (albo koordynator w zakresie mu przyznanym): kolejkę `prompt-query/queue.json`, rejestr ustaleń `sub-assist/ledger/ledger.json` i stan okien `sub-assist/<okno>/state.json`. Ochrona nie polega na rozpoznaniu ścieżki w poleceniu: proces, który zapisze plik inną drogą niż uprawniony kod, nie zna klucza i nie wytworzy poprawnej pieczęci.

```ts
import { sealedFile, sealAuthority } from "../core/index.ts";

const file = sealedFile(session, "prompt-query/queue.json");   // SessionAccess i ścieżka względem $DANACO_SESSION/native
const text = file.read();        // treść zweryfikowana albo null; treść o niezgodnej pieczęci jest odrzucana
file.write(next);                // zapis z pieczęcią: najpierw kopia wzorcowa, potem plik stanu
file.retire(".corrupt-1");       // uprawnione odłożenie pliku obok; stan zapieczętowany staje się pusty
sealAuthority(session).onViolation((violation) => …);   // file, path, reason, restored, rejectedPath, escalate, text
```

| Element | Zachowanie |
|---|---|
| klucz | 32 bajty losowane w pamięci procesu przy pierwszym użyciu pieczęci sesji (`SealAuthority`); nie jest zapisywany na dysk, nie trafia do środowiska procesów potomnych i nie jest dostępny przez żaden interfejs modułu |
| kod uwierzytelniający | HMAC-SHA-256 z klucza, ścieżki względnej, znacznika obecności pliku i treści; porównanie w stałym czasie |
| zapis | `write` zapisuje kopię wzorcową `$DANACO_SESSION/native/seal/<ścieżka z „__” zamiast „/”>.master` (`version`, `file`, `present`, `content`, `mac`, `sealed_at`), potem plik stanu; ten sam stan zostaje w pamięci procesu |
| odczyt | `read` liczy kod uwierzytelniający treści z dysku i porównuje z zapieczętowanym; zgodność zwraca treść |
| niezgodność | treść z dysku trafia do `seal/rejected/<plik>-<czas>-<numer>.txt`, plik stanu jest zastępowany ostatnią wersją zapieczętowaną (albo usuwany, gdy zapieczętowany był brak pliku), kopia wzorcowa jest zapisywana ponownie, a `read` zwraca wersję zapieczętowaną; przyczyny: `modified`, `removed`, `created` |
| zgłoszenie | wiersz `seal/journal.jsonl`, wpis `seal_violation` dziennika audytu, zdarzenie `escalation` kanału doręczeń (rola Operatora); `createNative` dopisuje zdarzenie `integrity_violation` w oknach bocznych i ostrzeżenie pulpitu `Status` |
| start procesu | pierwszy odczyt pliku porównuje go z kopią wzorcową: zgodność pieczętuje stan nowym kluczem; różnica (`restart_mismatch`) przywraca kopię wzorcową i jest zgłaszana; plik bez kopii wzorcowej jest przyjmowany wpisem `seal_adopted` (bez eskalacji); kopia nieczytelna (`master_unreadable`) jest zgłaszana, a stan z dysku przyjmowany |
| posiadacz pieczęci | `seal/holder.json` (`pid`, znacznik startu procesu, `at`); proces Code CLI przejmuje pieczęć zawsze (`ExecutorOptions.claimSeal`, ustawiane przez `createNative`); inny proces (polecenie konsolowe Operatora) pieczętuje stan tylko bez żyjącego posiadacza, a obok niego jest gościem: odczytuje stan bez weryfikacji i każdy zapis kończy błędem `ERR seal_foreign` |

Skutki dla programów: pozycja kolejki zmieniona poza uprawnionym kodem nigdy nie jest wydawana (wydanie czyta kolejkę przez `read`), a tryb asystenta i rejestr ustaleń o niezgodnej pieczęci nie są stosowane. `Executor` udostępnia pieczęć sesji w polu `seal` (`status()`: `mode`, `holderPid`, `files`, `violations`) i zwalnia zapis posiadacza w `shutdown`. `forgetSeal(katalogSesji)` usuwa pieczęć z pamięci procesu jak po jego zakończeniu; służy testom restartu.

Granica ochrony:

- pieczęć zapewnia integralność zawsze, także bez izolacji procesów; nie zapewnia poufności — proces na tym samym koncie może plik odczytać;
- klucz żyje w pamięci jednego procesu. Po zakończeniu procesu Code CLI stan chroni wyłącznie zgodność pliku z kopią wzorcową: zmiana obu plików wykonana, gdy żaden proces nie trzyma pieczęci, nie jest wykrywalna. Izolacja (sekcja 14) usuwa tę drogę dla poleceń terminala, bo obszar `seal` jest dla nich niedostępny;
- odczyt pamięci procesu Code CLI przez proces potomny blokuje ustawienie systemu `kernel.yama.ptrace_scope` ≥ 1 (proces potomny nie śledzi procesu nadrzędnego); pieczęć tego ustawienia nie sprawdza;
- konto z uprawnieniami administratora (`sudo`) omija każdą z warstw.

## 14. Izolacja procesów potomnych

Moduł `native/core/isolation.ts` uruchamia proces w osobnej przestrzeni nazw montowań, w której katalogi stanu Operatora są przesłonięte pustym systemem plików w pamięci, a pliki plikiem `/dev/null`. Reszta systemu plików pozostaje bez zmian.

```ts
const outcome = await context.spawn({ argv, isolate: true });   // outcome.isolated === true, gdy proces działał w izolacji
context.processes.start({ name, argv, isolate: true });         // proces usługowy
const status = await context.isolation();                       // { state, mechanism, reason, hidden }
```

| Element | Zachowanie |
|---|---|
| mechanizmy | `unshare` (util-linux): przestrzeń nazw użytkownika i montowań bez uprawnień administratora, przesłonięcie programem `mount`, zdjęcie uprawnień przestrzeni nazw programem `setpriv`, po czym polecenie zastępuje proces (ten sam PID, sygnały i kod wyjścia bez pośrednika); `bwrap` jako mechanizm zapasowy (proces pośredni: PID procesu usługowego jest PID-em `bwrap`, a zakończenie sygnałem widać jako kod 128+N) |
| wybór | zmienna `DANACO_TOOLS_CORE_ISOLATION_PROGRAM` (nazwa albo ścieżka `unshare` lub `bwrap`); bez niej rdzeń próbuje `unshare`, potem `bwrap`. Programy są szukane wyłącznie w `/usr/bin`, `/bin`, `/usr/sbin`, `/sbin`; `PATH` wywołania nie ma na nie wpływu |
| samosprawdzenie | raz na proces, przy pierwszym `context.isolation()` albo `spawn` z `isolate` (w `createNative` przy starcie): znacznik zapisany w obszarze `seal` musi być niewidoczny dla procesu izolowanego. Wynik: `available` z mechanizmem albo `unavailable` z przyczyną każdej próby |
| ścieżki przesłaniane | obszary `seal` i `operator-results` oraz `ExecutorOptions.hidden`; `createNative` podaje obszary stanu Operatora: `prompt-query`, `sub-assist`, `operator-results`, `seal`, `safety`, `session/workspace`, `session/checkpoint`, `session/rewind` |
| brak izolacji | `spawn` z `isolate: true` rusza bez zmian (`outcome.isolated === false`); o odmowie decyduje narzędzie (ustawienie `DANACO_TOOLS_TERMINAL_ISOLATION=on`) |
| błąd przesłonięcia | skrypt izolacji kończy się kodem 126 przed uruchomieniem polecenia |

Z izolacji korzystają narzędzia `Bash` i `PowerShell` (ustawienie `DANACO_TOOLS_TERMINAL_ISOLATION`: `auto` — włączona, gdy dostępna; `on` — wymagana; `off` — wyłączona). Pozostałe narzędzia uruchamiające procesy nie ustawiają `isolate`; wobec nich stan Operatora chroni pieczęć i strażnica ścieżek.

Skutki uboczne izolacji: w przestrzeni nazw użytkownika nie działają programy z bitem setuid (`sudo`, `su`, `ping` bez uprawnień plikowych); konta i grupy inne niż własne są widoczne jako `nobody` i `nogroup`, a prawa dostępu działają bez zmian. Polecenie wymagające `sudo` wykonuje się przy ustawieniu `off`.

Wynik prób w środowisku budowy (jądro 7.0.0-38, `kernel.unprivileged_userns_clone=1`, `kernel.apparmor_restrict_unprivileged_userns=0`, `kernel.yama.ptrace_scope=1`): oba mechanizmy działają bez uprawnień administratora; proces izolowany nie odczytuje i nie zapisuje katalogu przesłoniętego, nie zdejmuje przesłonięcia poleceniem `umount` (także z zagnieżdżonej przestrzeni nazw) i nie sięga do plików przez `/proc/<pid>/root` ani `/proc/<pid>/fd` procesu spoza przestrzeni nazw. Landlock jest obecny na liście modułów bezpieczeństwa jądra, lecz nie jest używany: wymaga flagi `no_new_privs` i wywołań systemowych niedostępnych z poziomu Bun bez kodu natywnego, a przestrzeń nazw montowań daje ten sam skutek.
