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
| `control` | `true` oznacza narzędzie sterujące (wykaz, zatrzymanie): pomija kolejkę i limit równoległości, nadal działa w tle. | `false` |

Schemat wejścia obsługuje: `type` (także tablica typów), `enum`, `minimum`, `maximum`, `minLength`, `maxLength`, `pattern`, `minItems`, `maxItems`, `items`, `properties`, `required`, `additionalProperties`. Walidacja zwraca wszystkie naruszenia naraz, po polsku. Każdy parametr musi mieć `description` w języku polskim zakończony wartością domyślną.

Wynik narzędzia (`ToolResult`): `text` (obowiązkowy, czysty, bez nagłówków i powtórzeń), `data` (dane strukturalne dla Code CLI, nie trafiają do kontekstu), `isError`, `view`, `keep`. Błąd zgłasza się wyjątkiem `new ToolError(kod, komunikat, podpowiedź)`; agent otrzymuje `ERR kod: komunikat podpowiedź`.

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
| `call` | `{ id: "work-N", tool, command }`. |
| `session` | `dir`, `id`, `area(program)` (katalog `$DANACO_SESSION/native/<program>`, tworzony przy użyciu), `path(...człony)` (ścieżka sprawdzona), `write(ścieżkaWzględna, tekst)` (zapis atomowy, zwraca ścieżkę bezwzględną). |
| `guard` | Strażnica ścieżek (sekcja 7). |
| `work` | Wgląd w rejestr zadań: `list()`, `get(id)`, `stop(id, powód)`. Bez oczekiwania. |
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
| `result` | zakończenie zadania | `state` (`done`, `error`, `stopped`, `lost`), `isError`, `chars`, `omitted`, `resultPath`, `durationMs`, `data` |
| `timer` | przekroczenie progu długiego zadania | `elapsedMs`, `intervalMs` |
| `status` | co okres po rejestracji timera | `state`, `elapsedMs`, `note` |

Wynik ucięty ma postać: zachowana część, a po niej wiersz `[pominięto N zn.; pełny wynik: /ścieżka/bezwzględna/work-N.txt]`. Kanał podłącza Code CLI przez `new Executor({ channel })` albo `executor.attach(channel)`; zdarzenia sprzed podłączenia czekają w pamięci. `eventHeading(event)` daje jednowierszowy nagłówek dla kanału tekstowego.

Pozostałe metody wykonawcy: `stop(id, powód)` (zadanie oczekujące kończy się od razu, działające dostaje sygnał anulowania, a po `2 × WORK_STOP_GRACE_MS + 250 ms` jest rozliczane przymusowo), `works()`, `work(id)`, `metrics()`, `tools()` (definicje do pola `tools` żądania API z dodanym `max_chars`), `configure(limity)` i `prioritize(id, priorytet)` (sterowanie Operatora), `shutdown()` (zamknięcie przez Code CLI).

Stan zadania (`WorkRecord`): `id`, `tool`, `command`, `state` (`queued`, `running`, `done`, `error`, `stopped`, `lost`), `priority`, `host` (PID procesu prowadzącego), `acceptedAt`, `startedAt`, `endedAt`, `pids`, `timer`, `note`, `resultPath`, `chars`, `inputHash`. Stan jest trwały w `$DANACO_SESSION/native/work/work-N.json`; numeracja trwa po ponownym uruchomieniu, a zadania niezakończone procesu, który już nie istnieje, są zgłaszane zdarzeniem `result` ze stanem `lost`.

## 5. Procesy potomne

Proces uruchamia się wyłącznie przez `context.spawn`:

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
});
// outcome: pid, exitCode, signal, timedOut, stopped, stdout, stderr, stdoutPath, stderrPath, stdoutChars, stderrChars, durationMs
```

`await` wewnątrz `run` jest poprawne, bo `run` działa w tle. Proces startuje w osobnej grupie; zatrzymanie zadania kończy całą grupę. Pełne wyjście trafia do `$DANACO_SESSION/native/work/work-N.<k>.stdout` i `.stderr`. Zmienne o nazwach zawierających `TOKEN`, `SECRET`, `PASSWORD`, `PASSWD`, `CREDENTIAL`, `API_KEY`, `APIKEY`, `PRIVATE_KEY`, `AUTH` nie są przekazywane procesowi, o ile nie podano ich w `env` żądania. `cleanOutput(tekst)` usuwa sekwencje terminala, powroty karetki, spacje końcowe i zwija powtórzone wiersze (`wiersz (×N)`).

Narzędzie przyjmujące wiersz poleceń wywołuje przed uruchomieniem `rejectWaitingCommand(polecenie)`: `sleep`, `wait`, `watch`, `tail -f`, `read -t`, `Start-Sleep`, `Wait-Process`, `inotifywait` oraz pętle odpytujące z tymi poleceniami dają `ERR waiting_command`.

## 6. Limit znaków i pliki wyniku

- Parametr wspólny `max_chars` (liczba całkowita ≥ 0) rdzeń dodaje do schematu każdego narzędzia, które go nie deklaruje. Wartość domyślna 1000, górna granica `RESULT_LIMIT_MAX` (200 000).
- Pełny wynik (po maskowaniu) zapisuje wyłącznie rdzeń, zawsze do `$DANACO_SESSION/native/results/work-N.txt`. Narzędzie nie ucina wyniku i nie dopisuje wskazówek o pliku.
- Dodatkowe pliki narzędzie zapisuje przez `context.session.write("<program>/…", tekst)` i podaje ścieżkę bezwzględną w `text` albo `data`.

Układ katalogu sesji:

```
$DANACO_SESSION/native/
├─ results/work-N.txt          pełny wynik wywołania
├─ work/work-N.json            stan zadania
├─ work/work-N.<k>.stdout      wyjście k-tego procesu zadania (.stderr analogicznie)
├─ audit.jsonl                 dziennik audytu z łańcuchem skrótów
├─ metrics.jsonl               pomiary wywołań
└─ <program>/…                 obszar programu z context.session.area("<program>")
```

## 7. Strażnica, maskowanie, dziennik, pomiary

- `context.guard.check(op, ścieżka, cwd?)` zwraca ścieżkę rozwiązaną albo zgłasza `ERR protected_path`; decyzja trafia do dziennika jako skrót ścieżki. `isProtected(ścieżka)`, `partition(ścieżki)` (dozwolone i liczba ukrytych), `exclusionGlobs(korzeń)` (wzorce dla `rg --glob`). Chronione: wpisy `DANACO_TOOLS_FILES_PATHS_PROTECTED` (dwukropki), człony `.ssh`, `.gnupg`, `.sekrety`, `.aws`, pliki `.env`, `.env.*` (poza szablonami), `*.env`, `.netrc`, `.pgpass`, klucze `id_*`, drzewa `/root`, `/etc/danaco/secrets`, pliki `/etc/shadow*`, `/etc/gshadow*`; sprawdzana jest także ścieżka po rozwiązaniu dowiązań. Każde narzędzie czytające albo zmieniające plik wywołuje `check` przed operacją. Operacje `write` i `delete` na ścieżce z członem `.git` są odrzucane niezależnie od listy ścieżek chronionych (wnętrze repozytorium zmieniają wyłącznie polecenia git); odczyt pozostaje dozwolony. Maskowanie sekretów obejmuje tekst wyniku, pole `data` i notatkę postępu z `context.emit`.
- Maskowanie: rdzeń maskuje sekrety w wyniku (`[MASKED: rodzaj]`) przed zapisem pliku i doręczeniem. Do własnych tekstów służą `maskResult(tekst, context.settings)` i `mask(tekst, context.settings)`.
- Dziennik audytu `audit.jsonl`: wyłącznie dopisywany; każdy wiersz ma `seq`, `ts`, `session`, `prev`, `hash` (SHA-256 z poprzedniego skrótu i treści). Rdzeń zapisuje `accept`, `finish`, `reject`, `stop`, `timer`, `lost`, `path`, `configure`; narzędzie dopisuje własne przez `context.audit({ event: "…" })`. `verifyAudit(tekst)` zwraca `{ ok, records, brokenAt }`.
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

`createHarness(narzędzia, opcje)` tworzy rejestr (z kontrolą nazw), wykonawcę, `MemoryChannel` i tymczasowy katalog sesji w `$TMPDIR`; zwraca `executor`, `channel`, `registry`, `sessionDir`, `env`, `cleanup()`. `MemoryChannel`: `events`, `of(typ)`, `result(id)`, `next(warunek)`. `ManualClock` (`advance(ms)`, `pending`) przekazany w `opcje.clock` pozwala sprawdzić timer bez czekania: `clock.advance(60_000)`. Wzorzec użycia całego interfejsu: `/danaco-nexus/danaco-projects/danaco-code-mcp/native/core/tests/sample-tool.ts` i `executor.test.ts` obok niego. Testy programu leżą w `tests/*.test.ts` jego katalogu; uruchomienie: `cd native && bun test <program>`; kontrola typów: `cd native && bun run typecheck`.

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

`<NARZĘDZIE>` to nazwa wielkimi literami (`DANACO_TOOLS_CORE_WORK_PARALLEL_BASH=2`). Ustawienia własne programu czyta program z `context.env` pod przedrostkiem `DANACO_TOOLS_<PROGRAM>_`.

## 10. Nazwy, nagłówki, licencje

Reguły nazw (kontrola przy rejestracji i w skrypcie):

- nazwa narzędzia `^[A-Z][A-Za-z0-9]*$`, najwyżej 64 znaki, bez słów `Danaco`, `Shell`, `Job`;
- pierwszy człon z rodzin: `Search`, `Task`, `Agent`, `Vm`, `Programs`, `Cron`, `Git`, `Test`, `Evidence`, `Code`, `Session`; albo nazwa z listy: `Read`, `Write`, `Edit`, `Stat`, `NotebookEdit`, `Bash`, `PowerShell`, `Work`, `Monitor`, `Fetch`, `Report`, `Status`, `Lsp`, `Delete`, `Undo`;
- program z listy: `core`, `safety`, `files`, `terminal`, `web`, `tasks`, `session`, `agents`, `programs`, `vm`, `cron`, `lsp`, `git`, `verify`;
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

Licencja: każdy katalog z narzędziami zawiera `LICENSE`, którego pierwszy wiersz brzmi `Narzędzia objęte tym plikiem licencji: A, B, C`, a dalsza treść jest identyczna z `native/LICENSE`. Plik tworzy polecenie z `--write-licenses`.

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
bun core/scripts/check.ts all                 # nazwy, nagłówki, licencje
bun core/scripts/check.ts names --list        # wykaz program<TAB>narzędzie
bun core/scripts/check.ts headers
bun core/scripts/check.ts licenses --write-licenses   # zapis plików LICENSE i ponowna kontrola
bun core/scripts/check.ts all --root /inny/katalog/native --json
```

Te same kontrole jako funkcje do testów: `checkNames`, `toolProblems`, `checkHeaders(katalog)`, `headerProblem(ścieżka, treść)`, `discoverTools(katalogNative)`, `checkLicenses(katalogNative, narzędzia)`, `checkAll(katalogNative)`.
