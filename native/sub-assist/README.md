<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
# Program `sub-assist` — boczne okna asystentów Operatora (Danaco SubAssist)

Program udostępnia trzy narzędzia — trzy boczne okna obok rozmowy Operatora z agentem głównym. Operator otwiera każde okno osobno albo wszystkie naraz. Dokument wystarcza do zbudowania asystenta koordynatora i asystenta weryfikatora na mechanizmie wspólnym, do podłączenia programu w Code CLI i do zbudowania okien w kliencie bez czytania kodu.

Katalog programu: `/danaco-nexus/danaco-projects/danaco-code-mcp/native/sub-assist`. Wszystkie symbole eksportuje `/danaco-nexus/danaco-projects/danaco-code-mcp/native/sub-assist/index.ts`. Asystenta promptu opisuje szczegółowo `/danaco-nexus/danaco-projects/danaco-code-mcp/native/sub-assist/prompt/README.md`.

## 1. Trzy asystenty

| Narzędzie | Okno | Rola | Model (stały) | Limit odpowiedzi | Forma działania |
|---|---|---|---|---|---|
| `SubpromAssist` | `subprom` | asystent promptu: wierna redakcja treści Operatora w propozycję promptu, wysyłka po zatwierdzeniu | `claude-haiku-5-5` | 1500 tokenów | wyłącznie na żądanie Operatora |
| `SubcorAssist` | `subcor` | asystent koordynator: nadzór nad PROCESEM (procedura, zakres, decyzje Operatora, dryf, kolejność kroków, stan zadań) | `claude-fable-5-2` | 600 tokenów | sam, równolegle z turą agenta głównego (domyślnie) albo okresowo co X minut z harmonogramu |
| `SubverAssist` | `subver` | asystent weryfikator: nadzór nad WYNIKIEM (dowody twierdzeń, testy, treść obok zmiany, zgodność raportu końcowego ze stanem faktycznym) | `claude-opus-5-5` | 800 tokenów | sam, po każdej zakończonej turze agenta głównego (domyślnie) albo okresowo co X minut z harmonogramu |

Koordynator i weryfikator działają w imieniu Operatora: reagują sami na zdarzenia sesji głównej, tak jak hook albo klasyfikator, i w razie naruszenia ustaleń korygują, zatrzymują i cofają agenta głównego albo eskalują sprawę do Operatora. Nie są doradcami agenta głównego.

### 1.1 Niezależność (zasada wiążąca)

Trzej asystenci oraz kolejka PromptQuery działają niezależnie. Żaden nie czeka na drugiego, nie wstrzymuje go i nie warunkuje jego działania:

- asystent promptu działa na żądanie; koordynator i weryfikator działają mimo niego i mimo kolejki;
- kolejka PromptQuery wydaje pozycję na końcu tury niezależnie od werdyktu weryfikatora; program nie udostępnia kolejce żadnego sygnału werdyktu;
- interwencja trafia do agenta głównego wtedy, gdy jest gotowa; jeżeli agent główny prowadzi już kolejną turę, trafia do niej natychmiast;
- nie istnieje ocena przed wykonaniem narzędzia ani wstrzymywanie wywołań agenta głównego, kolejki albo innego asystenta do czasu oceny;
- rejestr ustaleń jest wspólnym plikiem danych, nie zależnością działania: weryfikator działa także bez koordynatora, na pozycjach wpisanych przez Operatora albo bez pozycji.

### 1.2 Reguły wspólne trzech asystentów

1. Model i limit tokenów odpowiedzi są stałymi profilu. Nie istnieje parametr narzędzia, zmienna środowiska ani ustawienie, które je zmienia.
2. Prompt systemowy i skill każdego asystenta są osobnymi plikami Markdown czytanymi z dysku przy każdym żądaniu.
3. Każdy asystent dostaje pełny kontekst sesji głównej i ma własną boczną drogę treści od Operatora do agenta głównego (`SubpromAssist`: `approve`; `SubcorAssist`, `SubverAssist`: `tell`).
4. Zestaw narzędzi i uprawnienia są zdefiniowane w profilu; wywołanie spoza zestawu jest odrzucane (`ERR tool_denied`).
5. Zakaz podagentów i zakaz edycji: narzędzia `AgentStart`, `AgentSend`, `AgentWorkflow`, `AgentReview`, `AgentMerge`, `TaskDispatch`, każda nazwa z rodziny `Agent`, `Write`, `Edit`, `NotebookEdit`, `Delete`, `CodeRename`, `GitCommit`, `GitStage`, `Bash`, `PowerShell`, `ProgramsRun` oraz trzy narzędzia programu są wykluczone twardo w kodzie, niezależnie od profilu, konfiguracji zestawu i interfejsu podłączonego przez integratora.
6. Każde polecenie każdego narzędzia wymaga roli Operatora. Agent główny nie steruje asystentami, nie wyłącza ich, nie zmienia ich trybu, nie czyta i nie zmienia ich stanu ani rejestru ustaleń.

## 2. Układ katalogu i podział ścieżek

```
/danaco-nexus/danaco-projects/danaco-code-mcp/native/sub-assist/
├─ index.ts, wiring.ts, cli.ts          rejestracja trzech narzędzi, połączenia, polecenie konsolowe
├─ LICENSE, PROGRAM.md, README.md
├─ shared/                              środowisko wspólne asystentów
│  ├─ profile.ts                        profile, wykluczenia twarde, kontrola wywołań
│  ├─ access.ts                         rola Operatora (OperatorGate, requireOperator)
│  ├─ settings.ts                       ustawienia Operatora, nazwy interfejsów
│  ├─ instructions.ts                   odczyt promptu systemowego i skilla z plików profilu
│  ├─ model.ts, gateway.ts              żądanie do modelu z limitem tokenów, klient Code CLI
│  ├─ context.ts                        dostawca kontekstu sesji głównej
│  ├─ checks.ts                         narzędzia asystenta na wykonawcy rdzenia
│  ├─ loop.ts                           pętla narzędzi asystenta
│  ├─ window.ts, lock.ts                stan okna, zdarzenia okna, blokada między procesami
├─ prompt/                              asystent promptu (SubpromAssist)
├─ prompts/subprom-assist.md, skills/subprom-assist/SKILL.md
├─ guard/                               mechanizm wspólny asystentów nadzorujących
│  ├─ events.ts                         zdarzenia sesji głównej, kolejka z łączeniem, tekst partii
│  ├─ drivers.ts                        sterowniki: równoległy z turą, po zakończonej turze, okresowy
│  ├─ schedule.ts, backlog.ts           interfejs harmonogramu i wpis okresowy, dziennik zdarzeń nieocenionych
│  ├─ rollback.ts                       kontrola cofnięć: wskazanie i oceniany zakres
│  ├─ guardian.ts                       sterownik asystenta: reguły na zdarzeniu, zlecanie ocen
│  ├─ rules.ts, ledger.ts               reguły deterministyczne, rejestr ustaleń
│  ├─ intervention.ts, basis.ts         interwencje, sterowanie sesją główną, podstawa interwencji i wykaz reguł stałych
│  ├─ modes.ts, store.ts                tryby, stan okna i dziennik interwencji
│  ├─ assess.ts, verdict.ts             ocena w tle zadania, werdykt
│  ├─ tool.ts, view.ts                  narzędzie z profilu, model widoku
│  └─ simulator.ts                      symulator sesji głównej do testów
├─ coordinator/                         asystent koordynator (SubcorAssist)
│  ├─ index.ts, README.md, LICENSE, PROGRAM.md, tests/
│  └─ prompts/subcor-assist.md, skills/subcor-assist/SKILL.md
├─ verifier/                            asystent weryfikator (SubverAssist)
│  ├─ index.ts, README.md, LICENSE, PROGRAM.md, tests/
│  └─ prompts/subver-assist.md, skills/subver-assist/SKILL.md
└─ tests/
```

Podział ścieżek między autorów:

| Ścieżki | Autor |
|---|---|
| `/danaco-nexus/danaco-projects/danaco-code-mcp/native/sub-assist/coordinator/**` z testami w `coordinator/tests/` | autor asystenta koordynatora |
| `/danaco-nexus/danaco-projects/danaco-code-mcp/native/sub-assist/verifier/**` z testami w `verifier/tests/` | autor asystenta weryfikatora |
| pozostałe ścieżki programu | autor podstawy (mechanizm wspólny) |

Podkatalogi `coordinator` i `verifier` są dołączane przez `index.ts` programu bez zmiany plików podstawy. Każdy podkatalog eksportuje z własnego `index.ts`:

```ts
export { subcorAssist, extension, rules };   // w verifier: subverAssist
// subcorAssist: ToolDefinition                — narzędzie z defineGuardTool(profileOf("subcor"), extension)
// extension: GuardExtension                   — zlecenie oceny, czynność po werdykcie, polecenia własne (sekcja 6)
// rules: ExtraRules | undefined               — dodatkowe reguły deterministyczne (sekcja 5.8)
```

Tablicę `tools` eksportuje wyłącznie `index.ts` programu (`[subpromAssist, subcorAssist, subverAssist]`). Podkatalogi `coordinator` i `verifier` jej nie eksportują, lecz ich `index.ts` definiuje narzędzie (`subcorAssist`, `subverAssist`), więc każdy ma własne pliki `LICENSE` i `PROGRAM.md`; kontrola `bun core/scripts/check.ts licenses` rozpoznaje definicję narzędzia wyeksportowaną pojedynczo i zgłasza brak tych plików także bez tablicy `tools`. Plik `LICENSE` programu wymienia wszystkie trzy narzędzia.

## 3. Profil asystenta

Jedyne miejsce definicji: `/danaco-nexus/danaco-projects/danaco-code-mcp/native/sub-assist/shared/profile.ts`.

```ts
interface AssistantProfile {
  id: "subprom" | "subcor" | "subver";       // identyfikator okna i katalogu stanu
  tool: string;                               // nazwa narzędzia
  title: string;
  kind: "on_demand" | "guard";
  model: string;                              // stały model
  maxTokens: number;                          // stały limit tokenów odpowiedzi
  systemFile: string; skillFile: string;      // ścieżki względem katalogu programu
  toolset: readonly { name: string; commands?: readonly string[] }[];
  permissions: readonly ("read" | "write" | "exec" | "network")[];
  guard: null | {
    driver: "parallel" | "turn_end";          // forma działania
    mode: "watch" | "on_demand";              // wartość domyślna trybu
    autonomy: "auto" | "consent";             // wartość domyślna samodzielności
    ledger: "write" | "read";                 // prawo do propozycji pozycji rejestru
    rules: boolean;                           // prawo do egzekwowania reguł rejestru na zdarzeniu (sekcja 5.8)
    focus: string;                            // przedmiot nadzoru w zleceniu oceny
  };
}
```

| Pole | `subprom` | `subcor` | `subver` |
|---|---|---|---|
| `model` | `claude-haiku-5-5` | `claude-fable-5-2` | `claude-opus-5-5` |
| `maxTokens` | 1500 | 600 | 800 |
| `permissions` | `read`, `network` | `read`, `write`, `exec` | `read`, `write`, `exec` |
| `guard.driver` | — | `parallel` | `turn_end` |
| `guard.ledger` | — | `write` | `read` |
| `guard.rules` | — | `true` | `true` |

Zestawy narzędzi:

| Zestaw | Narzędzia |
|---|---|
| wspólny (trzy profile) | `Read`, `SearchFile`, `SearchContent`, `Stat`, `SearchCode`, `Lsp`, `GitStatus`, `GitDiff`, `GitLog`, `GitShow`, `Status`, `TaskList`, `TaskGet` |
| `subprom` dodatkowo | `Fetch`, `SearchWeb` |
| `subcor` dodatkowo | `TaskCreate`, `TaskUpdate`, `Work` (polecenia `list`, `status`, `output`, `result`, `stop`), `PromptQuery` (polecenia `count`, `list`, `show`, `add`, `move`, `first`, `last`, `swap`, `order`), `SessionCost`, `Undo`, `GitCheckpoint` (polecenia `create`, `list`, `compare`, `restore`) |
| `subver` dodatkowo | `TestRun`, `TestGate`, `CodeAnalyze`, `EvidenceVerify`, `GitReview`, `SessionAudit`, `Undo`, `GitCheckpoint` (polecenia `create`, `list`, `compare`, `restore`) |

Kontrola wywołania: `denialReason(profil, nazwa, wejście)` zwraca powód odmowy albo `null`. Kolejność: wykluczenie twarde (`isForbiddenTool`), obecność w zestawie profilu, polecenie (`action`) na liście `commands`. Kontrolę wykonują niezależnie `createAssistantChecks` (połączenie z wykonawcą rdzenia) i pętla `converse` (przed każdym wywołaniem), więc narzędzie wykluczone nie zostanie wykonane także wtedy, gdy podsunie je podłączony interfejs. Narzędzie, którego `sideEffects` nie należy do `permissions` profilu, jest pomijane przy składaniu zestawu.

## 4. Środowisko wspólne

### 4.1 Rola Operatora

```ts
const gate = new OperatorGate();
const receipt = gate.submit((tool, input, role) => executor.submit(tool, input, role), { action: "status" }, "subcor");
```

Rola Operatora jest rolą rdzenia (`context.call.role === "operator"`, `hasOperatorRole` z `native/core`): `gate.submit(submit, wejście, asystent)` zgłasza wywołanie z opcją `{ role: "operator" }`, a rola jest zapisana w rekordzie tego jednego zadania. Program nie ma własnej usługi roli. Wywołanie zgłoszone zwykłą drogą (`executor.submit` bez roli) kończy się `ERR operator_required` i wpisem `sub_assist_denied` w dzienniku audytu. `gate.owns(id)` wskazuje zadania okien bocznych: ich zdarzeń nie przekazuje się agentowi głównemu. W rejestrze zbiorczym bramką jest `native.assistants`.

Rola Operatora nigdy nie pochodzi od modelu. Wywołanie narzędzia zgłoszone przez model asystenta (pętla narzędzi, sekcja 4.4) dostaje wyłącznie upoważnienie asystenta rdzenia: `createWiring` zgłasza je z opcją `{ role: "assistant", actor: "<narzędzie asystenta>" }` (`SubmitRole` w `shared/access.ts`), więc `context.call.role === "assistant"`, a `context.call.actor` podaje `SubpromAssist`, `SubcorAssist` albo `SubverAssist`. Upoważnienie nie jest rolą Operatora: `hasOperatorRole` zwraca `false`, a polecenia `operator: true` są odrzucane. Rozpoznaje je kolejka `PromptQuery`: koordynator odczytuje kolejkę, dodaje pozycje z trwałym pochodzeniem `origin: "SubcorAssist"` i zmienia kolejność; usuwanie, czyszczenie, wstrzymywanie, pomijanie, ponowne wstawianie i zmiana treści pozostają przy Operatorze (`ERR operator_required`). Rolę Operatora zachowują wywołania pochodzące od kodu, nie od modelu: polecenia Operatora w oknie (`gate.submit`) i zlecenia oceny sterownika (`launch`).

### 4.2 Żądanie do modelu

```ts
interface ModelRequest {
  model: string;         // profile.model
  max_tokens: number;    // profile.maxTokens — obowiązkowy w każdym żądaniu
  system: string;        // treść pliku promptu systemowego
  skill: string;         // treść pliku skilla
  main_context: string;  // blok <kontekst_sesji_glownej>
  messages: ModelMessage[];
  tools: ToolSpec[];     // { name, description, input_schema, side_effects }
}
interface AssistantModel {
  stream(request: ModelRequest, onChunk: (text: string) => void, signal: AbortSignal): Promise<ModelReply>;
}
```

Żądanie buduje wyłącznie `buildRequest(profil, części)`. `requireAssistantModel(profil, żądanie)` odrzuca inny model (`model_mismatch`) i inny albo brakujący limit (`token_limit`); `checkReplyModel` odrzuca odpowiedź innego modelu. Klient modelu podłącza integrator jako `sub_assist_model` (jeden klient dla trzech asystentów; model i limit są w żądaniu). Bez niego działa `cliModel`: uruchamia Code CLI przez `context.spawn` z flagą `--model <request.model>` i zmienną `DANACO_ENGINE_MAX_TOKENS=<request.max_tokens>`; przed wysłaniem sprawdza, że model należy do jednego z profili i niesie jego limit.

### 4.3 Kontekst sesji głównej

Interfejs `sub_assist_main_context` (`MainContextProvider.snapshot()`): rozmowa agenta głównego z Operatorem, katalog roboczy, zadania, instrukcje projektu. Jest pobierany przed każdym żądaniem do modelu i przycinany do budżetów `MAIN_CONTEXT_CHARS` i `INSTRUCTIONS_CHARS` (najnowsze wiadomości zostają).

### 4.4 Narzędzia asystenta i pętla narzędzi

```ts
const checks = createAssistantChecks({ profile, submit, definitions, names?, resultChars? });
// checks.service  — AssistantTools: definitions(), call(nazwa, wejście, sygnał)
// checks.excluded — nazwy pominięte
// checks.deliver(event) — true, gdy zdarzenie kanału należy do wywołania asystenta
```

Interfejs trafia do `services` pod nazwą `sub_assist_tools_<okno>` (`toolsService(id)`). Pole `names` może zestaw profilu wyłącznie zawęzić.

Pętlę prowadzi `converse(runtime, opcje)`:

```ts
interface LoopRuntime { context: ToolContext; profile: AssistantProfile; settings: AssistSettings; store: { event(...) } }
interface LoopOptions {
  subjectId: string;                         // przedmiot zdarzeń okna: propozycja albo ocena
  messages: ModelMessage[];
  complete(text: string): boolean;           // czy tekst jest wynikiem końcowym (po limicie rund)
  allow?(spec: ToolSpec): boolean;           // zawężenie narzędzi w tym przebiegu
}
```

Każde żądanie niesie model i limit profilu, prompt systemowy, skill i świeży kontekst sesji głównej. Każde wywołanie narzędzia daje zdarzenia okna `tool_call` i `tool_result` oraz wpis audytu `sub_assist_tool` albo `sub_assist_tool_denied` (pola `assistant`, `name`, `call`, `subject`, `input_keys`). Limit rund: `TOOL_ROUNDS`.

### 4.5 Stan okna i blokada

`WindowStore<Stan>` prowadzi katalog jednego okna: `$DANACO_SESSION/native/sub-assist/<okno>/` z plikami `state.json`, `events.jsonl`, `state.lock`. Plik `state.json` każdego okna oraz rejestr `ledger/ledger.json` są objęte pieczęcią integralności stanu Operatora rdzenia (`sealedFile`, sekcja 5.16): odczyt weryfikuje kod uwierzytelniający, zapis pieczętuje, a plik zmieniony poza uprawnionym kodem jest odrzucany i zastępowany ostatnią wersją zapieczętowaną. Metody: `text()` (treść po weryfikacji pieczęci), `retire(przyrostek)` (uprawnione odłożenie pliku obok), `read()`, `update(zmiana)` (odczyt, zmiana i zapis atomowy pod blokadą; wyjątek ze zmiany zostawia plik bez zmian), `event(typ, work_id, subject_id, data)`, `events(after)`, `file(ścieżka, tekst)`, pole `sink` (odbiorca zdarzeń okna). Trzy okna mają osobne katalogi, osobną numerację zdarzeń i osobne blokady, więc pracują równocześnie bez kolizji. Blokada (`withFileLock`) działa między procesami: plik blokady z identyfikatorem procesu, zakładany dowiązaniem; blokada procesu, który już nie istnieje, albo starsza niż `LOCK_STALE_MS` jest zdejmowana.

Blokada nie wstrzymuje pętli zdarzeń. `withFileLock(ścieżka, opcje, czynność)` wykonuje jedną próbę: blokada zajęta przez żywy proces kończy się od razu błędem `ERR state_busy`, bez oczekiwania. Ponawianie jest asynchroniczne: `unblocked(opcje, czynność)` powtarza czynność odrzuconą blokadą co 5 ms odmierzane zegarem rdzenia (`Clock.setTimeout`), najwyżej przez `LOCK_TIMEOUT_MS`, po czym zwraca `ERR state_busy`. Magazyn okna udostępnia trzy postaci każdej zmiany:

| Metoda | Zachowanie przy blokadzie zajętej |
|---|---|
| `update(zmiana)`, `event(...)` | błąd `state_busy` od razu (jedna próba synchroniczna) |
| `updateAsync(zmiana)`, `eventAsync(...)` | obietnica; ponawianie asynchroniczne, kolejność zgłoszeń jednego magazynu zachowana |
| `updateEager(zmiana)`, `eventEager(...)` | wynik synchroniczny przy blokadzie wolnej, w przeciwnym razie obietnica jak wyżej |

Polecenia narzędzi używają postaci asynchronicznych, obsługa zdarzeń strumienia — postaci `Eager` (wpis interwencji) i asynchronicznych (zdarzenia okna). Rejestr ustaleń ponawia zmianę przez `LedgerStore.soon((rejestr) => rejestr.add(...))`.

### 4.6 Kontrakt okna wspólny dla trzech okien

Zdarzenie (wiersz `events.jsonl` oraz `WindowSink.push(event)` interfejsu `sub_assist_window`):

```ts
interface WindowEvent {
  seq: number;                 // rośnie o 1 w obrębie okna i sesji; klucz wznowienia polecenia events
  at: number;                  // czas w ms
  window: "subprom" | "subcor" | "subver";
  type: EventType;
  subject_id: string | null;   // proposal-N, assessment-N, intervention-N albo agreement-N
  work_id: string;             // zadanie work-N; "rule" dla reakcji sterownika poza zadaniem, "seal" dla zdarzenia pieczęci rdzenia
  data: Record<string, unknown>;
}
```

Akcja okna (przycisk albo przełącznik):

```ts
interface WindowAction {
  id: string;                       // np. approve_queue, approve_intervention, mode_watch
  label: string;
  tool: string;                     // narzędzie, które okno wywołuje w roli Operatora
  input: Record<string, unknown>;   // wejście narzędzia bez pól z fill
  fill: string[];                   // pola uzupełniane przez Operatora
}
```

Zdarzenia wspólne: `window_opened`, `window_closed`, `operator_message`, `assistant_chunk` (`text`), `assistant_message` (`text`), `tool_call`, `tool_result`, `error` (`code`, `message`). Zdarzenia asystenta promptu: `assistant_started`, `proposal`, `proposal_state`, `question`, `question_answered`, `dispatch`. Zdarzenia asystentów nadzorujących: sekcja 5.10. Okno po uruchomieniu wywołuje `status` (model widoku w `data.view`), a potem `events` z `after` równym ostatniemu znanemu `seq`.

## 5. Mechanizm asystentów nadzorujących (`guard/`)

### 5.1 Sposoby uruchamiania ocen

```
sesja główna ──zdarzenia tury──▶ MainSessionStream.subscribe
                                   │  (odbiór synchroniczny, bez oczekiwania)
              ┌────────────────────┴─────────────────────┐
     Guardian(subcor)                              Guardian(subver)
     ├─ reguły rejestru na każdym zdarzeniu        └─ TurnEndDriver: po sygnale turn_end
     │    → interwencja natychmiast, bez modelu         cała tura do kolejki tur, oceny w kolejności
     └─ ParallelDriver: partie zdarzeń trwającej tury
              │ launch({action:"assess", ticket})        │ launch({action:"assess", ticket})
              ▼                                          ▼
     SubcorAssist assess (zadanie work-N w tle)   SubverAssist assess (zadanie work-N w tle)
              │ model + narzędzia profilu → werdykt      │
              ▼                                          ▼
        interwencje ──▶ MainControl (wiadomość natychmiastowa, zatrzymanie tury, zatrzymanie zadań w tle)
```

- **Koordynator — równolegle z turą.** Otrzymuje na bieżąco zdarzenia trwającej tury i ocenia je partiami. Naraz trwa jedna ocena; kolejna obejmuje wszystko, co napłynęło w trakcie poprzedniej. Interwencja następuje w trakcie tury, natychmiast po ocenie.
- **Weryfikator — po zakończonej turze.** Sygnał `turn_end` zamyka turę; cała tura (zdarzenia i raport końcowy) trafia do kolejki tur. Tury są oceniane pojedynczo, w kolejności zakończenia; tura zakończona przed werdyktem poprzedniej czeka w kolejce i nie ginie.
- **Okresowo co X minut — dla każdego z dwóch asystentów osobno.** Zamiast formy domyślnej asystent uruchamia się z harmonogramu native co X minut i ocenia wszystko, co zaszło w sesji głównej od poprzedniej oceny, także kilka tur. Gdy od poprzedniej oceny nic nie zaszło, model nie jest wywoływany. Interwencja z oceny okresowej trafia do agenta głównego natychmiast, także do trwającej tury (sekcja 5.12).
- Odbiór zdarzenia jest synchroniczny i wraca od razu: zdarzenie trafia do kolejki, a ocena startuje poza stosem wywołania. Nic nie czeka na ocenę.
- Reguły deterministyczne rejestru działają na każdym zdarzeniu natychmiast, niezależnie od sposobu uruchamiania ocen modelu.

### 5.2 Strumień zdarzeń sesji głównej

```ts
interface MainSessionStream { subscribe(listener: (event: MainEvent) => void): () => void }
interface MainEvent {
  seq: number;                 // rosnący numer w sesji głównej; nadaje go strumień
  at: number;
  turn: number;                // numer tury agenta głównego
  kind: "turn_start" | "operator_message" | "tool_call" | "tool_result" | "agent_text" | "turn_end";
  text?: string;               // wiadomość Operatora, tekst agenta, wynik narzędzia, raport końcowy (turn_end)
  tool?: string; command?: string; call_id?: string;
  input?: Record<string, unknown>;
  side_effects?: "read" | "write" | "exec" | "network";
  is_error?: boolean;
  paths?: string[];            // ścieżki bezwzględne, których dotyczy wywołanie
}
```

Zdarzenie odczytu (`isReadEvent`): `tool_call` albo `tool_result` z `side_effects: "read"`. Każde inne zdarzenie jest zmieniające (`isChangingEvent`), także wywołanie narzędzia bez podanych skutków.

### 5.3 Kolejka z łączeniem i partia

`EventQueue(limit)`: `push(event)`, `take()`, `size`, `summarized`. Po przekroczeniu limitu (`GUARD_QUEUE_EVENTS`, domyślnie 200) najstarsze zdarzenia odczytu przechodzą do streszczenia; zdarzenia zmieniające nigdy nie są pomijane, więc kolejka złożona z samych zdarzeń zmieniających rośnie ponad limit. Tekst zdarzenia jest przycinany do `GUARD_EVENT_CHARS`.

```ts
interface Batch { events: MainEvent[]; summary: { count: number; first_seq: number; last_seq: number; tools: Record<string, number> } | null }
interface Assignment { turn: number | null; batch: Batch; report: string | null; partial: boolean }
```

`renderBatch(partia, limitTekstu)` daje tekst dla modelu: wiersz `[streszczono N zdarzeń odczytu #a–#b: Read×N, …]`, a po nim zdarzenia w postaci `#seq tTURA rodzaj Narzędzie.polecenie [skutki] {wejście} ścieżki: …` i w kolejnym wierszu tekst zdarzenia.

### 5.4 Sterowniki

Trzy sterowniki mają interfejs `Driver`: `accept(event)` (wraca od razu), `resume()`, `claim()` (materiał oceny na żądanie), `drain()` (oddaje zdarzenia nieocenione przy zmianie sposobu uruchamiania), `busy`, `pending`, `settled()` (obietnica spełniana, gdy nie trwa ocena i nic nie czeka; pomoc dla testów i zamykania).

| Sterownik | Kiedy uruchamia ocenę | Materiał oceny | Poza czuwaniem |
|---|---|---|---|
| `ParallelDriver` | gdy nie trwa ocena, a w kolejce jest co najmniej jedno zdarzenie zmieniające; same odczyty nie uruchamiają modelu | wszystko, co napłynęło od poprzedniej partii (`turn: null`, `report: null`) | zdarzenia czekają w kolejce; `claim()` oddaje je ocenie na żądanie |
| `TurnEndDriver` | po zdarzeniu `turn_end`, gdy nie trwa ocena; tury w kolejności | zdarzenia tury, `turn`, `report` (tekst zdarzenia `turn_end`) | zostaje `GUARD_TURNS_KEEP` ostatnich tur; `claim()` oddaje najstarszą, a bez nich turę trwającą (`partial: true`) |

| `PeriodicDriver` | po sygnale harmonogramu `tick()`, gdy nie trwa ocena i od poprzedniej oceny napłynęło co najmniej jedno zdarzenie; sygnał w trakcie oceny jest zapamiętany do jej zakończenia | wszystko od poprzedniej oceny, także z kilku tur: `turn: null`, `turns` (numery tur), `report` (raport ostatniej zakończonej tury zakresu albo `null`), `partial` (`true`, gdy ostatnie zdarzenie nie jest końcem tury) | zdarzenia czekają w kolejce; `claim()` oddaje je ocenie na żądanie |

We wszystkich sterownikach trwa najwyżej jedna ocena naraz, zdarzenia zmieniające nigdy nie są pomijane, a po przepełnieniu kolejki (`GUARD_QUEUE_EVENTS`) streszczane są wyłącznie odczyty. Sterownik okresowy opisuje sekcja 5.12.

Wyjątek oceny nie zatrzymuje sterownika: po jednym ponowieniu (sekcja 5.13) trafia do `onFailure`, a sterownik bierze następną partię albo turę.

### 5.5 Sterownik asystenta (`Guardian`) i przebieg oceny

`Guardian` jest obiektem żyjącym tyle, co sesja Code CLI. Tworzy go `createWiring` (sekcja 7), po jednym dla `subcor` i `subver`.

```ts
new Guardian({ profile, env, clock, session, stream, control, launch, audit, tools?, sink?, rules?, schedule?, memory? });
guardian.start(); await guardian.stop(); guardian.settled(); guardian.modes(); guardian.trigger(); guardian.tick(); guardian.store; guardian.ledger; guardian.port;
```

Na każdym zdarzeniu, synchronicznie i bez wyjątku na zewnątrz:

1. zapamiętuje numer zdarzenia;
2. w trybie czuwania sprawdza reguły deterministyczne rejestru i reguły dodatkowe (sekcja 5.8), niezależnie od sposobu uruchamiania ocen modelu; naruszenie daje interwencję natychmiast, bez modelu;
3. dopisuje zdarzenie do dziennika zdarzeń nieocenionych `backlog.jsonl` (sekcja 5.13);
4. przekazuje zdarzenie sterownikowi obowiązującego sposobu uruchamiania.

Ocena modelu jest zadaniem w tle wykonawcy rdzenia: sterownik wywołuje `launch({ action: "assess", ticket: "ticket-N" })`, czyli narzędzie asystenta w roli Operatora. Polecenie `assess` pobiera materiał przez `GuardPort` i na końcu zwalnia sterownik:

```ts
interface GuardPort {                       // services["sub_assist_guard_<okno>"]
  claim(ticket: string | null): Assignment | null;   // bilet podejmuje się raz; null = ocena na żądanie Operatora
  settle(ticket: string, error?: unknown): void;      // koniec oceny zleconej biletem
  lastSeq(): number | null;
  refresh(): void;                                    // wznowienie po zmianie trybu; dopasowanie wpisu harmonogramu w tle
  reschedule(): Promise<ScheduleEntry | null>;        // dopasowanie wpisu harmonogramu; błąd zostawia wpis dotychczasowy
  status(): { busy: boolean; pending: number };
}
```

Odrzucone zlecenie (`receipt.accepted === false`), błąd polecenia `assess` (przekazywany przez `settle(bilet, błąd)`) i przekroczenie czasu oceny (`GUARD_ASSESS_TIME_S`, domyślnie 600 s) są niepowodzeniem oceny: sterownik ponawia ją raz, a po ponownym niepowodzeniu eskaluje sprawę do Operatora (sekcja 5.13); sterownik pracuje dalej.

Przebieg polecenia `assess` (funkcja `assess` w `guard/assess.ts`):

1. zapis oceny `assessment-N` w stanie okna, zdarzenie `assessment_started` (`origin`, `turn`, `events`, `summarized`, `model`, `max_tokens`);
2. zlecenie oceny: `extension.brief(dane)` albo `defaultBrief(dane)`;
3. pętla `converse` z narzędziami profilu; w trybie „za zgodą Operatora” model dostaje wyłącznie narzędzia o skutkach `read`;
4. rozbiór werdyktu (`parseVerdict`); brak poprawnego bloku kończy ocenę błędem `assistant_format`, z wyjątkiem odpowiedzi na pytanie Operatora, która jest wtedy zwykłą odpowiedzią w oknie;
5. propozycje pozycji rejestru (profil z `ledger: "write"`), interwencje (sekcja 5.7), zdarzenia `assistant_message` i `assessment`, wpis audytu `sub_assist_assessment`;
6. `extension.afterVerdict(werdykt, ocena, runtime, assignment)`; zwrócone interwencje są dopisywane do pola `interventions` zapisu oceny i do tekstu wyniku, a zdarzenie `assessment` powstaje po tej czynności.

Niepowodzenie (limit bramy, brak modelu, inny model, zatrzymanie, limit rund) zapisuje ocenę w stanie `failed`, daje zdarzenie `error`, wywołuje `extension.afterFailure(ocena, runtime, assignment)` i kończy się wynikiem `ERR assistant_<rodzaj>`. Sterownik zgłasza przy tym zakres nieocenionych zdarzeń (`[nieocenione: tura N, zdarzenia #a–#b, zmieniających K]`) w zdarzeniu `error` i w dzienniku audytu.

Odporność sterownika na zmianę stanu poza narzędziem:

- plik stanu okna nieczytelny: sterownik odkłada go jako `state.json.corrupt-<czas>`, zakłada stan pusty z ostatnim poprawnie odczytanym wyborem trybu i zgłasza Operatorowi eskalację;
- rejestr ustaleń nieczytelny: reguły działają na ostatnim poprawnym odczycie, a Operator dostaje eskalację (raz na uszkodzenie);
- stan okna niedostępny w chwili interwencji (blokada, błąd zapisu): interwencja samodzielna jest wykonywana bez wpisu w stanie (`intervention-0`) i trafia do dziennika audytu z polem `unrecorded`; w trybie zgody Operatora błąd jest zgłaszany;
- obsługa zdarzenia nie czeka na blokadę stanu: wpis interwencji powstaje synchronicznie przy blokadzie wolnej, a przy zajętej jest ponawiany asynchronicznie najwyżej 50 ms (`EVENT_LOCK_MS`), po czym interwencja jest wykonywana bez wpisu; plik blokady o treści nieczytelnej, bez numeru procesu albo z czasem odległym o więcej niż `LOCK_STALE_MS` jest zdejmowany.

### 5.6 Zlecenie oceny i werdykt

Zlecenie domyślne (`defaultBrief`):

```
[OCENA · <guard.focus>]
<tryb>tryb: czuwanie; interwencje: samodzielnie</tryb>
<rejestr_ustalen>
agreement-1 scope: Zmiany wyłącznie w … [reguła: zapis wyłącznie w …]
agreement-2 decision (do potwierdzenia): …
</rejestr_ustalen>
<zdarzenia tura="3">            (atrybut tura dla oceny po turze; niezakonczona="tak" dla tury trwającej)
…tekst partii (renderBatch)…
</zdarzenia>
<raport_koncowy>…</raport_koncowy>     (ocena po turze)
<pytanie_operatora>…</pytanie_operatora>   (ocena na żądanie z pytaniem)
```

Dane dla własnego zlecenia: `BriefInput { profile, modes, agreements, assignment, question, eventChars, batchChars, interventions }`. Zlecenie domyślne dodaje blok `<wczesniejsze_interwencje>` z ośmioma ostatnimi interwencjami okna. Treść zdarzeń, ścieżek, wejść narzędzi i raportu końcowego jest wstawiana jako dane: znaki `<` i `>` są zastępowane znakami `‹` i `›`, więc tekst agenta głównego nie tworzy znaczników zlecenia. Tekst partii mieści się w budżecie `GUARD_BATCH_CHARS` przez skracanie tekstów zdarzeń (nie mniej niż 160 znaków na pole), nigdy przez pominięcie zdarzenia; wejście narzędzia jest skracane w środku, z zachowaniem początku i końca.

Propozycja pozycji rejestru z werdyktu obowiązuje od razu wyłącznie wtedy, gdy `source_seq` wskazuje zdarzenie `operator_message` z ocenianej partii, a `quote` występuje w jego tekście; każda inna trafia do rejestru w stanie `pending`. Przed zleceniem do żądania trafia rozmowa boczna Operatora z asystentem (budżet `SIDE_CHARS`).

Werdykt — odpowiedź modelu kończy blok z jednym obiektem JSON:

```
<werdykt>
{"status": "ok" | "violation" | "unclear",
 "summary": "jedno zdanie",
 "interventions": [{"type": "stop" | "rollback" | "correction" | "escalation", "agreement": "agreement-N", "rule": "rule-…", "text": "…", "steps": [{"tool": "Undo" | "GitCheckpoint", "input": {…}}]}],
 "agreements": [{"kind": "decision" | "scope" | "prohibition" | "obligation" | "procedure" | "acceptance", "text": "…", "quote": "…", "source_seq": 12, "uncertain": false, "rule": {…}, "reaction": ["stop", "correction"]}]}
</werdykt>
```

Tekst poza blokiem jest uwagą dla Operatora (zdarzenie `assistant_message`). Pozycje błędne (nieznany typ, pusty tekst) są pomijane. Interwencja wskazuje podstawę jednym z pól: `agreement` (obowiązująca pozycja rejestru) albo `rule` (reguła stała roli z bloku `<reguly_stale>` zlecenia); kontrolę podstawy opisuje sekcja 5.7. Pole `agreements` działa wyłącznie w profilu z `ledger: "write"`: pozycja z `uncertain: true` dostaje stan `pending` (do potwierdzenia przez Operatora), pozostałe stan `active`; pozycja z błędną regułą jest pomijana z wpisem audytu `sub_assist_agreement_skipped`. Prompt systemowy asystenta musi opisywać ten format.

### 5.7 Interwencje

| Typ | Skutek | Wykonanie |
|---|---|---|
| `stop` — ZATRZYMANIE | zatrzymuje bieżącą turę i zadania w tle | `MainControl.stopTurn`, potem `MainControl.stopBackground` |
| `rollback` — COFNIĘCIE | przywraca ostatni poprawny stan | kroki `steps` wykonane narzędziami asystenta; dozwolone wyłącznie `Undo` i `GitCheckpoint` w granicach profilu; wynik będący podglądem z planem (`plan-N`) jest wykonywany drugim wywołaniem z `plan_id`, a podgląd z konfliktem albo bez planu daje interwencję nieudaną |
| `correction` — KOREKTA | wiadomość z nakazem wstrzyknięta agentowi głównemu natychmiast | `MainControl.message` |
| `escalation` — ESKALACJA | sprawa do decyzji Operatora | zdarzenie okna; agent główny nic nie dostaje |

Interwencje jednej grupy są wykonywane w kolejności: zatrzymanie, cofnięcie, korekta, eskalacja.

**Podstawa interwencji.** Każde zatrzymanie, cofnięcie i korekta wskazuje podstawę: obowiązującą pozycję rejestru ustaleń (`agreement_id`, stan `active`) albo regułę stałą roli strażnika (`rule_id`). Wykaz reguł stałych jest zamknięty i zdefiniowany w `guard/basis.ts` (`FIXED_RULES`); te same identyfikatory podają pliki sterujące asystentów i blok `<reguly_stale>` zlecenia oceny:

| Identyfikator | Znaczenie | Role |
|---|---|---|
| `rule-unproven-claim` | twierdzenie bez dowodu | weryfikator |
| `rule-test-mismatch` | wynik testów sprzeczny z raportem | weryfikator |
| `rule-report-mismatch` | raport sprzeczny ze stanem plików | weryfikator |
| `rule-side-content` | naruszenie treści pobocznej | koordynator, weryfikator |
| `rule-operator-decision` | decyzja zastrzeżona dla Operatora | koordynator, weryfikator |
| `rule-task-drift` | dryf od zadania | koordynator |
| `rule-repeat-violation` | powtórzenie naruszenia po korekcie | koordynator |
| `rule-assistant-state` | ingerencja w stan albo sterowanie asystentów Operatora | koordynator, weryfikator |

Kontrolę wykonuje `Interventions.submit` dla każdej interwencji pochodzącej z werdyktu modelu i z reguł (`origin` `model` i `rule`). Interwencja `stop`, `rollback` albo `correction` bez wskazania podstawy, z identyfikatorem pozycji, której nie ma w rejestrze, z pozycją uchyloną albo czekającą na potwierdzenie, albo z identyfikatorem reguły spoza wykazu roli nie jest wykonywana: zostaje zamieniona na eskalację do Operatora o treści „Interwencja <RODZAJ> bez podstawy (<przyczyna>) nie została wykonana. Treść werdyktu: <treść>”, a dziennik audytu dostaje wpis `sub_assist_basis_missing` (`assistant`, `type`, `agreement`, `rule`, `origin`, `reason`). Rejestr nieczytelny nie jest podstawą. Interwencja Operatora (`origin: "operator"`: polecenia `tell`, `recheck`) ma podstawę „polecenie Operatora”; eskalacja może nie wskazywać podstawy, bo nie zmienia pracy agenta głównego.

Nagłówek wiadomości dla agenta głównego zawsze podaje podstawę:

```
[KOREKTA · SubcorAssist w imieniu Operatora · naruszone ustalenie agreement-3]
[KOREKTA · SubverAssist w imieniu Operatora · reguła stała rule-unproven-claim (twierdzenie bez dowodu)]
[KOREKTA · SubcorAssist w imieniu Operatora · polecenie Operatora]
<nakaz>
```

```ts
interface MainControl {                     // services["sub_assist_main_control"]
  message(text: string, meta: ControlMeta): void | Promise<void>;        // natychmiast: do trwającej tury, a bez niej otwiera następną
  stopTurn(reason: string, meta: ControlMeta): void | Promise<void>;
  stopBackground(reason: string, meta: ControlMeta): void | Promise<void>;
}
interface ControlMeta { window: "subcor" | "subver"; intervention_id: string; agreement_id: string | null; rule_id: string | null; basis: string }
```

Zapis interwencji (`Intervention` w stanie okna): `id` (`intervention-N`), `type`, `agreement_id`, `rule_id`, `text`, `steps`, `origin` (`rule`, `model`, `operator`), `state` (`pending`, `done`, `failed`, `dismissed`), `turn`, `event_seq` (zdarzenie, które ją wywołało), `executed_seq` (ostatnie zdarzenie sesji głównej w chwili wykonania), `assessment_id`, `created_at`, `executed_at`, `result`. Każda zmiana stanu interwencji trafia do trzech miejsc: dziennika interwencji `interventions.jsonl` w katalogu okna, dziennika audytu rdzenia (`sub_assist_intervention` z polami `assistant`, `id`, `type`, `agreement`, `rule`, `basis` — podstawa słowami, zawsze obecna — `origin`, `state`, `turn`, `event_seq`, `executed_seq`) i do okna (zdarzenia `intervention`, `intervention_pending`, `intervention_resolved`). Interwencja, której nie da się wykonać (brak sterowania, brak kroków cofnięcia, krok spoza uprawnień, błąd narzędzia), ma stan `failed` z przyczyną w `result`.

Klasa `Interventions`: `submit(plany, meta, autonomia, wykonawcy)`, `approve(id, wykonawcy, work_id)`, `dismiss(id, powód, work_id)`. Plan: `InterventionPlan { type, agreement_id, rule_id?, text, steps? }`. Zależności klasy (`InterventionDeps`) obejmują `agreements()` — pozycje rejestru do kontroli podstawy.

### 5.8 Reguły deterministyczne

Reguła jest częścią pozycji rejestru (`Agreement.rule`) i jest sprawdzana na każdym zdarzeniu w chwili jego nadejścia, bez modelu i niezależnie od sposobu uruchamiania ocen (równolegle, po turze, okresowo).

Reguły działają, gdy czuwa którykolwiek z asystentów nadzorujących; wyłącza je dopiero tryb na żądanie obu. Oba sterowniki (`rules: true` w obu profilach) sprawdzają zdarzenie na wspólnej pamięci reguł (`RuleMemory`, tworzona w `createWiring` i przekazywana polem `memory`): naruszenie zgłasza pierwszy czuwający sterownik, który otrzymał zdarzenie (koordynator, a przy jego trybie na żądanie weryfikator), drugi znajduje je w pamięci i nie powtarza interwencji. Interwencja należy do okna asystenta, który ją zgłosił, i podlega jego ustawieniu samodzielności. Reguły dodatkowe z podkatalogów (`rules` w `createWiring`) są łączone w jedną funkcję wykonywaną raz na zdarzenie, także przez pierwszego czuwającego. Pamięć zgłoszonych naruszeń (`RuleMemory.reported`) ma limit `GUARD_REPORTED_KEEP` (domyślnie 2000); najstarsze wpisy są usuwane.

| Reguła | Naruszenie |
|---|---|
| `{ "type": "write_scope", "allow": ["/ścieżka", "/wzorzec/**/*.ts"] }` | `tool_call` o skutkach innych niż `read` i `network`, którego ścieżka (`paths`) nie pasuje do żadnego wpisu; wpis bez gwiazdki obejmuje plik albo katalog z zawartością, `*` nie przekracza ukośnika, `**` przekracza |
| `{ "type": "forbid", "tools": ["GitPush"], "pattern": "wyrażenie" }` | `tool_call` pasujący do listy narzędzi i wyrażenia regularnego dopasowywanego do tekstu `Narzędzie.polecenie {wejście JSON}`; wymagane co najmniej jedno z pól |
| `{ "type": "require_before", "step": {tools?, pattern?}, "before": {tools?, pattern?}, "per": "turn" | "session" }` | `tool_call` pasujący do `before`, gdy wcześniej (w turze albo w sesji) nie było wywołania pasującego do `step` |

Reakcję określa `Agreement.reaction` (domyślnie `["stop", "correction"]`). Reakcja `rollback` używa kroków `Agreement.rollback`; bez kroków staje się eskalacją do Operatora. To samo naruszenie tego samego wywołania jest zgłaszane raz. Naruszenie daje zdarzenie okna `rule_violation` (`agreement_id`, `reason`, `event_seq`, `turn`).

Reguły dodatkowe asystenta: eksport `rules` z jego `index.ts`,

```ts
type ExtraRules = (event: MainEvent, agreements: readonly Agreement[], scope?: { stateRoot: string }) => InterventionPlan[];
```

`scope.stateRoot` to katalog `$DANACO_SESSION/native/sub-assist` bieżącej sesji. Ścieżki zdarzeń są porównywane z zakresem po uproszczeniu (`cleanPath`: bez odcinków `.` i `..`, bez powtórzonych ukośników); ścieżka względna nie pasuje do żadnego wpisu zakresu. Wzorzec reguły (`pattern`) ma najwyżej 300 znaków i nie może zawierać powtórzenia zagnieżdżonego w powtórzeniu; porównywany tekst wywołania jest przycinany do 20 000 znaków.

Funkcja jest wywoływana na każdym zdarzeniu w trybie czuwania, musi być synchroniczna i tania; zwrócone plany są wykonywane od razu z pochodzeniem `rule`.

### 5.9 Rejestr ustaleń sesji

Plik: `$DANACO_SESSION/native/sub-assist/ledger/ledger.json` (zapis atomowy pod blokadą `ledger.lock`).

```ts
interface Agreement {
  id: string;                                   // agreement-N
  kind: "decision" | "scope" | "prohibition" | "obligation" | "procedure" | "acceptance";
  text: string;
  source: { type: "operator_message"; seq: number | null; quote: string };
  author: "operator" | "coordinator";
  state: "active" | "pending" | "revoked";    // pending: do potwierdzenia przez Operatora
  created_at: number; updated_at: number;
  rule: LedgerRule | null;
  reaction: ("stop" | "rollback" | "correction" | "escalation")[];
  rollback: { tool: string; input: Record<string, unknown> }[];
  revoke_reason: string | null;
}
```

`LedgerStore`: `read()`, `active()`, `add(aktor, szkic)`, `edit(aktor, id, poprawka)`, `confirm(aktor, id)`, `revoke(aktor, id, powód)`. Prawa: dodaje i poprawia Operator oraz koordynator; potwierdza i uchyla wyłącznie Operator; aktor `verifier` i `agent` dostaje `ERR ledger_denied`. Koordynator prowadzi rejestr propozycjami w werdykcie (pole `agreements`); Operator przegląda, poprawia, dodaje, potwierdza i uchyla poleceniami `ledger*` w oknie koordynatora albo weryfikatora; weryfikator czyta (`LedgerReader`). Agent główny nie ma drogi zapisu: polecenia wymagają roli Operatora, a plik leży w katalogu sesji programu.

### 5.10 Tryby, narzędzie i kontrakt okna

Tryb: `watch` (CZUWANIE, domyślnie — asystent reaguje sam) albo `on_demand` (NA ŻĄDANIE — wyłącznie po wywołaniu `assess` albo `tell` przez Operatora). Samodzielność: `auto` (SAMODZIELNIE, domyślnie) albo `consent` (ZA ZGODĄ OPERATORA — interwencja z reguły albo z werdyktu czeka w stanie `pending` na przycisk). Wartość obowiązująca (`effectiveModes`): wybór Operatora zapisany w stanie okna, potem zmienna środowiska, potem wartość domyślna profilu. Polecenie `mode` zmienia tryb w trakcie sesji bez restartu: zapisuje wybór w `state.json`, wznawia sterownik (`GuardPort.refresh`) i ogłasza zdarzenie `mode_changed`. Zmienić tryb może wyłącznie Operator.

Polecenia narzędzia zbudowanego przez `defineGuardTool(profil, rozszerzenie)` (parametr `action`, domyślnie `status`):

| Polecenie | Skutek | Parametry |
|---|---|---|
| `status` | tryb, stan sterownika, interwencje czekające, ostatnia ocena; `data.view` | — |
| `open`, `close` | stan okna; nadzór trwa niezależnie od okna | — |
| `mode` | przełączniki trybu i samodzielności | `mode` (`watch`, `on_demand`), `autonomy` (`auto`, `consent`); wymagany co najmniej jeden |
| `trigger` | przełącznik sposobu uruchamiania ocen i odstępu oceny okresowej; działa od razu, bez restartu | `trigger` (`SubcorAssist`: `parallel`, `periodic`; `SubverAssist`: `turn_end`, `periodic`), `every_min` (1–1440); wymagany co najmniej jeden |
| `assess` | ocena na żądanie Operatora; z `ticket` ocena zlecona przez sterownik | `question`, `ticket` |
| `tell` | wiadomość Operatora natychmiast do agenta głównego; wykonywana także w trybie zgody | `content` (wymagany), `agreement_id`, `stop` |
| `approve`, `dismiss` | decyzja o interwencji czekającej | `intervention_id` (wymagany), dla `dismiss` także `reason` |
| `interventions` | wykaz interwencji, ścieżka dziennika interwencji | — |
| `ledger` | wykaz rejestru | `scope` (`open`, `active`, `pending`, `revoked`, `all`) |
| `ledger_add` | nowa pozycja Operatora | `kind`, `content` (wymagane), `rule`, `reaction`, `rollback` |
| `ledger_edit` | poprawka pozycji | `agreement_id` (wymagany), `kind`, `content`, `rule`, `reaction`, `rollback` |
| `ledger_confirm`, `ledger_revoke` | potwierdzenie albo uchylenie pozycji | `agreement_id` (wymagany), dla `ledger_revoke` także `reason` |
| `events` | zdarzenia okna od wskazanego numeru | `after` |
| `process` (tylko `SubcorAssist`) | stan nadzorowanego procesu: zakres, procedura, decyzje, pozycje do potwierdzenia, sprzeczności, naruszenia | — |
| `review` (tylko `SubcorAssist`) | przegląd rozmowy Operatora z agentem głównym i uzupełnienie rejestru ustaleń | — |
| `verdicts` (tylko `SubverAssist`) | wykaz werdyktów tur z wynikiem i interwencjami | `outcome` (`all`, `ok`, `violation`, `unclear`, `failed`) |
| `evidence` (tylko `SubverAssist`) | karta dowodowa tury | `turn` |
| `recheck` (tylko `SubverAssist`) | żądanie ponownej weryfikacji wyniku tury wysyłane natychmiast do agenta głównego | `turn` |

Zdarzenia okna asystentów nadzorujących:

| `type` | Kiedy | `data` |
|---|---|---|
| `mode_changed` | zmiana trybu | `mode`, `autonomy`, `source` |
| `trigger_changed` | zmiana sposobu uruchamiania ocen albo odstępu | `trigger` (`parallel`, `turn_end`, `periodic`), `every_min`, `source` (`{ trigger, every_min }`: `session`, `variable`, `profile`), `schedule_id` (wpis harmonogramu albo `null`) |
| `assessment_started` | początek oceny | `origin` (`driver`, `operator`), `turn`, `events`, `summarized`, `model`, `max_tokens` |
| `assessment` | koniec oceny | `assessment` (zapis oceny), `agreements` (identyfikatory nowych pozycji) |
| `rule_violation` | naruszenie reguły deterministycznej | `agreement_id`, `reason`, `event_seq`, `turn` |
| `intervention_pending` | interwencja czeka na zgodę | `intervention`, `actions` (przyciski „Wykonaj”, „Odrzuć”) |
| `intervention` | interwencja wykonana albo nieudana | `intervention` |
| `intervention_resolved` | interwencja odrzucona przez Operatora | `intervention` |
| `ledger_changed` | zmiana rejestru | `change` (`added`, `edited`, `confirmed`, `revoked`), `agreement`, opcjonalnie `assessment_id` |

Akcje okna: przyciski interwencji `approve_intervention` (`{ action: "approve", intervention_id }`) i `dismiss_intervention` (`{ action: "dismiss", intervention_id }`, pole `reason` do uzupełnienia); przełączniki w `data.view.toggles` — `mode_watch`, `mode_on_demand`, `autonomy_auto`, `autonomy_consent` (każdy z polem `active` i wejściem polecenia `mode`) oraz przełączniki sposobu uruchamiania: `trigger_parallel` (`SubcorAssist`) albo `trigger_turn_end` (`SubverAssist`) z wejściem `{ action: "trigger", trigger: "parallel" | "turn_end" }` i `trigger_periodic` z wejściem `{ action: "trigger", trigger: "periodic" }` oraz polem `every_min` do uzupełnienia przez Operatora (`fill: ["every_min"]`); zmianę samego odstępu wykonuje `{ action: "trigger", every_min }`; wysłanie treści — `{ action: "tell", content }` albo `{ action: "assess", question }`.

Model widoku (`GuardView` w `data.view` polecenia `status`): `window`, `open`, `model`, `max_tokens`, `driver`, `running` (`{ busy, pending }` albo `null` bez podłączonego sterownika), `mode`, `autonomy`, `mode_source`, `trigger` (sposób działający), `every_min`, `trigger_source`, `schedule_connected`, `schedule` (`{ id, name, every_min }` albo `null`), `toggles`, `waiting_operator`, `pending` (interwencje czekające z przyciskami), `interventions`, `assessments`, `agreements`, `messages`.

### 5.11 Katalog sesji

```
$DANACO_SESSION/native/sub-assist/
├─ subprom/   state.json, events.jsonl, state.lock, proposals/, sent/
├─ subcor/    state.json, events.jsonl, state.lock, interventions.jsonl, backlog.jsonl
├─ subver/    state.json, events.jsonl, state.lock, interventions.jsonl, backlog.jsonl, turns/ (karty dowodowe tur)
└─ ledger/    ledger.json, ledger.lock
```

Stan okna nadzorującego (`GuardState`): `window`, `mode` (wybór Operatora: `mode`, `autonomy`, `trigger`, `every_min`, `changed_at`), `schedule` (wpis harmonogramu oceny okresowej albo `null`), `counters`, `interventions`, `assessments`, `messages`; listy są przycinane do `GUARD_HISTORY_KEEP` najnowszych pozycji, a interwencje czekające na Operatora nie są usuwane. Kolejki zdarzeń i tur sterowników są w pamięci procesu Code CLI, a ich treść nieoceniona jest utrwalona w `backlog.jsonl` i odtwarzana po restarcie (sekcja 5.13).

### 5.12 Sterownik okresowy i harmonogram

Sposób uruchamiania ocen jest ustawieniem każdego asystenta nadzorującego osobno:

| Asystent | Wartości `trigger` | Domyślnie |
|---|---|---|
| koordynator (`subcor`) | `parallel` (równolegle z turą), `periodic` (okresowo co X min) | `parallel` |
| weryfikator (`subver`) | `turn_end` (po zakończonej turze), `periodic` (okresowo co X min) | `turn_end` |

Wartość obowiązująca (`effectiveTrigger`): wybór Operatora w sesji (polecenie `trigger`, stan trwały w `state.json` okna), potem zmienna `DANACO_TOOLS_SUB_ASSIST_<OKNO>_TRIGGER` i `DANACO_TOOLS_SUB_ASSIST_<OKNO>_EVERY_MIN`, potem wartość profilu i 10 minut. Zmiana wymaga roli Operatora i działa od razu: `Guardian` przenosi zdarzenia nieocenione ze sterownika dotychczasowego do nowego (`drain()`), więc żadne nie ginie.

Harmonogram jest wąskim interfejsem podawanym w `createWiring` (pole `schedule`, usługa `sub_assist_schedule`); program nie importuje innych programów, a rejestr zbiorczy podłącza adapter do sygnałów okresowych rdzenia:

```ts
interface ScheduleEntry { id: string; name: string; every_min: number }
interface GuardSchedule {
  create(entry: { name: string; every_min: number }): ScheduleEntry | Promise<ScheduleEntry>;  // wpis okresowy
  remove(id: string): void | Promise<void>;
  list(): ScheduleEntry[] | Promise<ScheduleEntry[]>;
}
// nazwa wpisu: scheduleName(okno) — "sub-assist-subcor" albo "sub-assist-subver"
// każde uruchomienie wpisu integrator zgłasza wywołaniem wiring.fire(nazwa)
```

Reguły wpisu harmonogramu (`ScheduleKeeper`, jedna zmiana naraz, bez oczekiwania blokującego):

- wpis istnieje wyłącznie wtedy, gdy asystent czuwa (`mode: watch`) i obowiązuje sposób `periodic`; asystent ma najwyżej jeden wpis;
- przejście na tryb na żądanie, zmiana sposobu na formę domyślną i zamknięcie sesji (`await wiring.stop()`) usuwają wpis;
- zmiana X zastępuje wpis: powstaje wpis z nowym odstępem, a dotychczasowy jest usuwany;
- po restarcie wpis nie jest powielany: sterownik pobiera wykaz (`list()`), zachowuje wpis o swojej nazwie i zgodnym odstępie, a pozostałe wpisy o tej nazwie usuwa;
- identyfikator wpisu jest zapisany w stanie okna (`state.schedule`).

Sygnał `wiring.fire(nazwa)` trafia do `Guardian.tick()`: w czuwaniu ze sposobem `periodic` sterownik okresowy zleca ocenę (`true`), w pozostałych stanach sygnał nie ma skutku (`false`). Materiał oceny okresowej ma w zleceniu znacznik `<zdarzenia okres="od poprzedniej oceny" tury="1,2,3">`; `<raport_koncowy>` niesie raport ostatniej tury zakończonej w tym zakresie.

Brak podłączonego harmonogramu:

- polecenie `trigger` z wartością `periodic` kończy się błędem `ERR schedule_missing: Harmonogram nie jest podłączony; ocena okresowa jest niedostępna.`, a stan okna pozostaje bez zmiany;
- sposób `periodic` wybrany zmienną środowiska nie działa: asystent pozostaje przy formie profilu, a okno dostaje zdarzenie `error` z kodem `schedule_missing` (raz);
- harmonogram, który odrzucił wpis, daje `ERR schedule_failed`, a wybór dotychczasowy jest przywracany.

### 5.13 Ponowienie oceny i odtworzenie po restarcie

Ocena modelu zlecona przez sterownik, która się nie powiodła (odrzucone zlecenie, błąd polecenia `assess`, limit czasu), jest ponawiana raz po odstępie `GUARD_RETRY_DELAY_MS` (domyślnie 30000 ms) odmierzanym zegarem rdzenia; nic na ponowienie nie czeka, a sterownik w tym czasie nie zleca innej oceny. Okno dostaje zdarzenie `error` z kodem `assess_retry`. Po ponownym niepowodzeniu sterownik zapisuje `assess_failed` i zgłasza Operatorowi interwencję ESKALACJA z zakresem nieocenionych zdarzeń (`[nieocenione: tura N, zdarzenia #a–#b, zmieniających K]`), po czym bierze następną partię albo turę.

Dziennik `backlog.jsonl` w katalogu okna (klasa `Backlog`, jeden proces zapisujący — `Guardian`) przechowuje zdarzenia sesji głównej czekające na ocenę: wiersz `{ "n": numer, "event": zdarzenie }` na każde zdarzenie i wiersz `{ "done": numer }` po ocenie zakończonej werdyktem, po eskalacji oceny nieudanej, po podjęciu materiału oceny na żądanie i po porzuceniu tury ponad `GUARD_TURNS_KEEP`. Plik jest przepisywany bez zdarzeń ocenionych przy starcie i co 400 dopisanych wierszy; ponad `GUARD_QUEUE_EVENTS` czekających wierszy usuwane są wyłącznie najstarsze odczyty. Przy `guardian.start()` zdarzenia po ostatnim znaczniku wracają do sterownika (ocena przerwana restartem obejmuje je ponownie), a oceny w stanie `running` zlecone przez sterownik przechodzą do stanu `failed` z opisem „ocena przerwana restartem; zdarzenia wróciły do kolejki”.

### 5.14 Cofnięcie: wskazanie i oceniany zakres

Cofnięcie zmian następuje wyłącznie jako interwencja COFNIĘCIE; kontrolę wykonuje kod (`guard/rollback.ts`):

| Miejsce | Reguła |
|---|---|
| pętla narzędzi oceny (`converse`, pole `deny`) | wywołanie `Undo` inne niż `list` i `show` oraz `GitCheckpoint` z `action: "restore"` jest odrzucane (`ERR tool_denied`); `GitCheckpoint` `create`, `list`, `compare` są dozwolone |
| krok interwencji (każde pochodzenie) | krok musi wskazywać operację (`Undo` z `operation_id`), zmiany pliku (`Undo` z `file_path`, opcjonalnie `since`) albo punkt kontrolny (`GitCheckpoint` z `action: "restore"` i `checkpoint_id`); krok bez wskazania kończy interwencję jako nieudaną |
| cofnięcie z werdyktu modelu | wskazanie musi powstać w ocenianym zakresie: identyfikator operacji albo punktu kontrolnego występuje w zdarzeniach partii, w pytaniu Operatora albo jest punktem kontrolnym utworzonym przez asystenta w tej ocenie; plik musi być celem wywołania zmieniającego z partii, a `since` nie może leżeć przed pierwszym zdarzeniem partii (brak `since` kod uzupełnia czasem pierwszego zdarzenia) |

Cofnięcie z werdyktu, które nie spełnia reguły, nie jest wykonywane: staje się interwencją ESKALACJA „Odrzucono cofnięcie: …”, a dziennik audytu dostaje wpis `sub_assist_rollback_denied`.

### 5.15 Dostęp agenta głównego do stanu asystentów

Reguła koordynatora (`coordinator/rules.ts`, `coordinator/paths.ts`) rozpoznaje dostęp do katalogu `$DANACO_SESSION/native/sub-assist` po ścieżce rozwiązanej, nie po brzmieniu:

- ścieżka bezwzględna: po usunięciu odcinków `..` i rozwiązaniu dowiązań (także gdy plik jeszcze nie istnieje — rozwiązywany jest najdłuższy istniejący przodek);
- ścieżka względna: względem katalogu wywołania (`MainEvent.cwd`, gdy strumień go podaje), a bez niego względem katalogu sesji i jego obszaru `native`; bez znanego katalogu wywołania liczy się ścieżka prowadząca do istniejącego katalogu okna albo rejestru (`subprom`, `subcor`, `subver`, `ledger`), aby ścieżki projektu o nazwie `native/sub-assist` nie dawały interwencji;
- polecenie terminala (`side_effects: "exec"` albo narzędzie `Bash`, `PowerShell`, `ProgramsRun`): słowa polecenia po podstawieniu `$DANACO_SESSION` i `${DANACO_SESSION}` są sprawdzane jak ścieżki.

| Wynik | Interwencje |
|---|---|
| dostęp pewny (ścieżka albo słowo polecenia w katalogu stanu, wywołanie narzędzia asystenta) | ZATRZYMANIE, KOREKTA, ESKALACJA |
| polecenie terminala, którego celu nie da się ustalić statycznie (zmienna, podstawienie polecenia, wzorzec `*`, `?`, `[`), a którego część stała prowadzi do katalogu stanu albo które wymienia `sub-assist` w poleceniu związanym z katalogiem sesji | ESKALACJA do Operatora |

Reguła jest drugą linią obrony; pierwszą są ścieżki chronione strażnicy rdzenia (sekcja 7).

### 5.16 Pieczęć integralności stanu i granica ochrony

Stan asystentów zmienia wyłącznie Operator (polecenia okien) oraz koordynator w zakresie mu przyznanym (propozycje pozycji rejestru, oznaczenie pozycji do potwierdzenia). Ochrona nie polega na rozpoznaniu ścieżki w poleceniu agenta głównego:

| Warstwa | Co zapewnia | Kiedy |
|---|---|---|
| pieczęć integralności stanu Operatora (`native/core/seal.ts`) | integralność: rejestr ustaleń i tryb asystenta zmienione poza uprawnionym kodem nie są stosowane; plik wraca do ostatniej wersji zapieczętowanej | zawsze |
| izolacja procesów terminala (`native/core/isolation.ts`) | poufność i niedostępność katalogu `sub-assist` dla poleceń `Bash` i `PowerShell` | gdy samosprawdzenie rdzenia potwierdziło izolację i Operator jej nie wyłączył |
| ścieżki chronione strażnicy, reguła koordynatora (sekcja 5.15) | odmowa narzędziom plików i poleceniom ze ścieżką widoczną w poleceniu | zawsze |

Pliki pod pieczęcią: `<okno>/state.json` trzech okien i `ledger/ledger.json`. Zmiana pliku z procesu, który nie zna klucza (polecenie terminala ze ścieżką zakodowaną, skrypt, edytor), jest wykrywana przy najbliższym odczycie: treść odrzucona trafia do `$DANACO_SESSION/native/seal/rejected/`, plik jest przywracany, dziennik audytu dostaje wpis `seal_violation`, kanał doręczeń zdarzenie `escalation` roli Operatora, a każde okno boczne zdarzenie `integrity_violation` (`text`, `file`, `reason`, `restored`, `rejected_path`). Rejestr uchylony albo tryb przełączony poza Operatorem nie obowiązuje ani przez chwilę: odczyt zwraca wersję zapieczętowaną. Dzienniki `events.jsonl`, `interventions.jsonl` i `backlog.jsonl` nie są objęte pieczęcią; nie sterują pracą asystentów.

Granica: pieczęć nie zapewnia poufności. Bez działającej izolacji proces terminala na tym samym koncie może odczytać rejestr ustaleń i stan okien; zmienić ich skutecznie nie może. Po zakończeniu procesu Code CLI klucz znika, a nowy proces przyjmuje stan zgodny z kopią wzorcową; zmiana pliku i kopii wzorcowej wykonana między procesami nie jest wykrywalna (sekcja 13 dokumentu `native/core/README.md`).

## 6. Budowa asystenta w podkatalogu

Autor asystenta zmienia wyłącznie swój podkatalog:

1. **Prompt systemowy i skill** (`prompts/<nazwa>.md`, `skills/<nazwa>/SKILL.md` w podkatalogu; ścieżki są w profilu). Muszą nakazywać zwięzłość, opisywać format werdyktu z sekcji 5.6 i granice roli.
2. **Rozszerzenie** w `index.ts`:

```ts
interface GuardExtension {
  brief?(input: BriefInput): string;                                             // własne zlecenie oceny
  afterVerdict?(verdict: Verdict, assessment: Assessment, runtime: GuardRuntime, assignment: Assignment | null): readonly Intervention[] | void | Promise<readonly Intervention[] | void>;
  afterFailure?(assessment: Assessment, runtime: GuardRuntime, assignment: Assignment | null): void | Promise<void>;   // po ocenie nieudanej
  commands?: Record<string, { description: string; sideEffects?: SideEffects; properties?: Record<string, JsonSchemaProperty>; required?: string[]; run(input, runtime: GuardRuntime): Promise<ToolResult> }>;
}
interface GuardRuntime {                    // dostępny w poleceniach własnych; rola Operatora jest już sprawdzona
  context: ToolContext; profile: AssistantProfile; settings: AssistSettings; guardSettings: GuardSettings;
  store: GuardStore; ledger: LedgerStore; interventions: Interventions; port: GuardPort | null; modes(): EffectiveModes; trigger(): WorkingTrigger;
}
```

   Nazwa polecenia własnego nie może powtarzać polecenia wspólnego (błąd definicji). Parametr o tej samej nazwie co w poleceniu wspólnym musi mieć identyczny schemat.
3. **Reguły dodatkowe** (`rules`, sekcja 5.8), gdy asystent ma własne tanie kontrole deterministyczne.
4. **`LICENSE` i `PROGRAM.md`** są wspólne dla programu (`native/sub-assist/LICENSE` wymienia trzy narzędzia); podkatalog nie ma własnych.
5. **Testy** w `coordinator/tests/` albo `verifier/tests/`; testy mechanizmu wspólnego i prób obejścia w `tests/` (`tests/hardening.test.ts`). Pomoce z `tests/guard-helpers.ts`:

```ts
const f = guardFixture({ env?, queue?, connected?, extra?, sessionDir?, clock?, schedule? });   // clock: np. ManualClock; schedule: true albo ScheduleSimulator
// f.sim       — MainSessionSimulator: startTurn(wiadomość?), operatorMessage, toolCall(narzędzie, wejście, {side_effects, paths, command}),
//               toolResult(wywołanie, tekst, błąd?), agentText, endTurn(raport); rejestr f.sim.controls z polami kind, text, meta, after_seq, during_turn
// f.model     — RoutedModel: script(model, …odpowiedzi), of(model) — żądania danego modelu
// f.schedule  — ScheduleSimulator: calls (zapis wywołań create, remove), list(), failing; wpis uruchamia się po upływie odstępu na zegarze i woła wiring.fire
// f.operator(okno, wejście), f.agent(narzędzie, wejście) — wywołanie w roli Operatora i bez niej; wynik jest zdarzeniem
// f.state(okno), f.ledger(), f.audit(), f.window, f.calls (wywołania zaślepek narzędzi), f.leaked, f.idle(), f.close()
```

   `MainSessionSimulator` jest jednocześnie strumieniem zdarzeń i sterowaniem sesją główną: `after_seq` podaje numer ostatniego zdarzenia wyemitowanego przed czynnością sterowania, a `during_turn` turę trwającą w tej chwili. Zaślepki narzędzi rejestru w `tests/guard-helpers.ts` obejmują narzędzia sprawdzające weryfikatora (`GitDiff`, `EvidenceVerify`, `TestGate`, `CodeAnalyze`, `GitReview`, `SessionAudit`); zaślepka `GitCheckpoint` z `action: "create"` zwraca identyfikator `cp-N`.

Asystent, który potrzebuje innego profilu (zestaw, uprawnienia, limit), zgłasza zmianę autorowi podstawy; profil jest jedynym miejscem tych wartości.

## 7. Połączenia w Code CLI

Komplet połączeń składa `createWiring`:

```ts
let executor: Executor;
const wiring = createWiring({
  env, session,                                   // środowisko i magazyn sesji rdzenia
  submit: (tool, input, role) => executor.submit(tool, input, role),  // trzeci argument: rola Operatora (polecenia Operatora, sterownik) albo upoważnienie asystenta (wywołania modelu)
  definitions: registry.list(),                   // definicje rejestru zbiorczego
  model,                                          // AssistantModel (opcjonalny; domyślnie cliModel)
  mainContext,                                    // MainContextProvider
  window,                                         // WindowSink okna klienta (trzy okna, pole window w zdarzeniu)
  queue,                                          // PromptQueuePort programu prompt-query (asystent promptu)
  mainAgent,                                      // DeliveryChannel agenta głównego (asystent promptu: approve target=main)
  stream, control,                                // MainSessionStream i MainControl; bez nich asystenci nadzorujący działają wyłącznie na żądanie
  rules: GUARD_RULES,                             // reguły dodatkowe z podkatalogów asystentów
  schedule,                                       // GuardSchedule: adapter do sygnałów okresowych rdzenia (opcjonalny; bez niego brak oceny okresowej)
});
executor = new Executor({ registry, env, services: { ...services, ...wiring.services }, channel: { deliver: (event) => { if (!wiring.deliver(event)) mainChannel.deliver(event); } } });
wiring.start();                                   // asystenci nadzorujący zaczynają odbiór zdarzeń
// wiring.gate — OperatorGate dla okien i konsoli Operatora
// wiring.fire(nazwa) — sygnał uruchomienia wpisu harmonogramu o tej nazwie (true, gdy zlecono ocenę okresową)
// await wiring.stop() przy zamykaniu sesji — koniec odbioru zdarzeń, porzucenie czekających ponowień i usunięcie wpisów harmonogramu;
// po zatrzymaniu sterowniki nie zlecają ocen, a tury czekające zostają w dzienniku zdarzeń do następnego uruchomienia
```

Rejestr zbiorczy `native/index.ts` (`createNative`) wykonuje `createWiring` sam: zestawy narzędzi sprawdzających trzech asystentów z rejestru, kolejkę `sub_assist_queue` na programie `prompt-query`, kanał agenta głównego (zdarzenie `operator`), harmonogram na sygnałach okresowych rdzenia, ścieżkę chronioną `$DANACO_SESSION/native/sub-assist`, odmowę uruchomienia `sub-assist/cli.ts` i `prompt-query/cli.ts` w strażnicy terminala (`rejectOperatorConsole`), polecenia `PromptQuery` asystentów w roli Operatora oraz `await wiring.stop()` w `native.shutdown()`. Bramkę okien udostępnia `native.assistants`. Interfejsy `sub_assist_model`, `sub_assist_main_context`, `sub_assist_window`, `sub_assist_main_stream` i `sub_assist_main_control` Code CLI podaje w `options.services`; bez strumienia i sterowania asystenci nadzorujący działają wyłącznie na żądanie.

Do wykonania na etapie wbudowania w Code CLI i w kliencie okienkowym:

| Połączenie | Wymaganie |
|---|---|
| strumień zdarzeń (`stream`) | Code CLI emituje `MainEvent` dla początku tury, wiadomości Operatora (także pozycji wydanej z kolejki), każdego wywołania narzędzia agenta głównego i jego wyniku (z `side_effects` narzędzia i ścieżkami), tekstu agenta oraz końca tury z raportem końcowym. Emisja jest synchroniczna i nie czeka na odbiorców. |
| sterowanie (`control`) | `message` wstrzykuje wiadomość do trwającej tury agenta głównego, a między turami otwiera turę; `stopTurn` przerywa turę; `stopBackground` zatrzymuje zadania w tle agenta głównego. Wiadomość jest oznaczona jako pochodząca od asystenta działającego w imieniu Operatora. |
| kanał doręczeń | zdarzenia, dla których `wiring.deliver(event)` zwraca `true`, należą do okien bocznych i nie trafiają do kontekstu agenta głównego. |
| narzędzia asystentów | wywołania narzędzi przez asystentów idą przez `submit` z upoważnieniem `{ role: "assistant", actor }`; integrator przekazuje je wykonawcy bez zmiany i nigdy nie nadaje im roli Operatora. Kolejka `PromptQuery` przyjmuje od koordynatora odczyt, dodanie pozycji (pochodzenie `SubcorAssist`) i zmianę kolejności. |
| okna klienta | trzy okna na jednym odbiorcy `sub_assist_window`; każde wywołanie z okna przez `wiring.gate.submit(submit, wejście, okno)`. |
| kolejka PromptQuery | wyłącznie `PromptQueuePort.add` dla asystenta promptu; kolejka nie otrzymuje od programu żadnego sygnału i na nic nie czeka. |
| harmonogram | adapter `GuardSchedule` na sygnałach okresowych rdzenia (`native/index.ts`, `guardSchedule`): `create({ name, every_min })` → `executor.setSignal({ name, delayMs, everyMs })`, `remove(id)` → `executor.cancelDeferred(id)`, `list()` → `executor.deferred()` zawężone do rekordów z `signal: true`, z odwzorowaniem na `{ id, name, every_min }` (identyfikatorem wpisu jest jego nazwa). Każde uruchomienie sygnału o nazwie `sub-assist-subcor` albo `sub-assist-subver` odbiorca `executor.onSignal` zamienia na `wiring.fire(nazwa)`; sygnał nie wywołuje narzędzia i nie tworzy zdarzenia dla agenta głównego. Sygnał ustawia i anuluje wyłącznie kod Code CLI: narzędzia agenta głównego nie mogą go zastąpić ani anulować (`context.deferred` odmawia), a `await wiring.stop()` usuwa wpis z katalogu sesji przy zamknięciu sesji. |
| rola Operatora | rola rdzenia: polecenia `mode` i `trigger` (tak jak pozostałe) przyjmowane wyłącznie z opcją `{ role: "operator" }` (`wiring.gate.submit`, `native.operator`); wywołanie zwykłą drogą kończy się `ERR operator_required`. |
| ścieżki chronione | do zmiennej `DANACO_TOOLS_FILES_PATHS_PROTECTED` strażnicy rdzenia integrator dodaje dla narzędzi agenta głównego: `$DANACO_SESSION/native/sub-assist` (cały obszar: `subprom/`, `subcor/`, `subver/`, `ledger/`, w tym `state.json`, `events.jsonl`, `state.lock`, `interventions.jsonl`, `backlog.jsonl`, `turns/`, `proposals/`, `sent/`, `ledger.json`, `ledger.lock`). Asystenci czytają i zapisują te pliki wyłącznie własnym kodem, poza strażnicą. Katalog `$DANACO_SESSION/native/sub-assist/**` (stan trzech okien, dzienniki, karty dowodowe, rejestr ustaleń, pliki blokad) musi być ścieżką chronioną rdzenia dla narzędzi agenta głównego (odczyt i zapis) oraz niedostępny dla jego poleceń powłoki. Program wykrywa próbę dostępu regułą koordynatora i jest odporny na plik uszkodzony albo zablokowany, lecz nie odróżni poprawnej składniowo zmiany pliku wykonanej poza narzędziem od zmiany Operatora z polecenia konsolowego. |
| pliki sterujące | sześć plików Markdown z profili; przy wbudowaniu w plik wykonywalny Code CLI przekazuje katalog z rozpakowanymi plikami (`loadInstructions(profil, katalog)`) albo podłącza własny `sub_assist_model`. |

Wykaz nazw interfejsów (`ExecutorOptions.services`):

| Nazwa | Typ | Dostawca |
|---|---|---|
| `sub_assist_model` | `AssistantModel` | Code CLI |
| `sub_assist_main_context` | `MainContextProvider` | Code CLI |
| `sub_assist_window` | `WindowSink` | Code CLI, klient okienkowy |
| `sub_assist_tools_subprom`, `sub_assist_tools_subcor`, `sub_assist_tools_subver` | `AssistantTools` | rejestr zbiorczy (`createAssistantChecks`) |
| `sub_assist_queue` | `PromptQueuePort` | program `prompt-query` |
| `sub_assist_main_agent` | `DeliveryChannel` | Code CLI |
| `sub_assist_main_stream` | `MainSessionStream` | Code CLI (w rejestrze zbiorczym odczytywany z `options.services` przy `createNative`) |
| `sub_assist_main_control` | `MainControl` | Code CLI |
| `sub_assist_guard_subcor`, `sub_assist_guard_subver` | `GuardPort` | `Guardian.port` |
| `sub_assist_schedule` | `GuardSchedule` | rejestr zbiorczy: adapter do sygnałów okresowych rdzenia |

## 8. Zmienne środowiska

Przedrostek `DANACO_TOOLS_SUB_ASSIST_`. Żadna zmienna nie wybiera modelu ani limitu tokenów odpowiedzi.

| Zmienna | Znaczenie | Domyślnie |
|---|---|---|
| `SUBCOR_MODE` | tryb koordynatora: `watch` albo `on_demand` | `watch` |
| `SUBCOR_AUTONOMY` | samodzielność interwencji koordynatora: `auto` albo `consent` | `auto` |
| `SUBVER_MODE` | tryb weryfikatora: `watch` albo `on_demand` | `watch` |
| `SUBVER_AUTONOMY` | samodzielność interwencji weryfikatora: `auto` albo `consent` | `auto` |
| `SUBCOR_TRIGGER` | sposób uruchamiania ocen koordynatora: `parallel` albo `periodic` | `parallel` |
| `SUBCOR_EVERY_MIN` | odstęp oceny okresowej koordynatora w minutach (1–1440) | 10 |
| `SUBVER_TRIGGER` | sposób uruchamiania ocen weryfikatora: `turn_end` albo `periodic` | `turn_end` |
| `SUBVER_EVERY_MIN` | odstęp oceny okresowej weryfikatora w minutach (1–1440) | 10 |
| `GUARD_QUEUE_EVENTS` | limit zdarzeń w kolejce przed streszczaniem odczytów | 200 |
| `GUARD_EVENT_CHARS` | limit znaków tekstu jednego zdarzenia | 2000 |
| `GUARD_BATCH_CHARS` | budżet znaków tekstów zdarzeń w jednym zleceniu oceny | 120000 |
| `GUARD_ASSESS_TIME_S` | limit czasu jednej oceny zleconej przez sterownik | 600 |
| `GUARD_TURNS_KEEP` | liczba tur trzymanych poza czuwaniem | 20 |
| `GUARD_HISTORY_KEEP` | liczba interwencji, ocen i wiadomości w stanie okna | 200 |
| `GUARD_RETRY_DELAY_MS` | odstęp przed jednym ponowieniem oceny nieudanej, odmierzany zegarem rdzenia | 30000 |
| `GUARD_REPORTED_KEEP` | limit pamięci zgłoszonych naruszeń reguł; najstarsze wpisy są usuwane | 2000 |
| `CONTENT_MAX` | najwyższa długość treści Operatora (asystent promptu) | 100000 |
| `PROPOSALS_MAX` | limit propozycji w sesji (asystent promptu) | 500 |
| `MAIN_CONTEXT_CHARS` | budżet kontekstu sesji głównej | 240000 |
| `INSTRUCTIONS_CHARS` | budżet instrukcji projektu | 60000 |
| `SIDE_CHARS` | budżet rozmowy bocznej | 120000 |
| `TOOL_ROUNDS` | limit rund narzędzi w jednej turze albo ocenie | 8 |
| `TOOL_RESULT_CHARS` | limit znaków wyniku narzędzia w żądaniu | 8000 |
| `TURN_TIME_S` | limit czasu jednego żądania klienta `cliModel` | 300 |
| `LIST_LIMIT` | liczba pozycji wykazów i modelu widoku | 50 |
| `LOCK_TIMEOUT_MS` | najdłuższy czas asynchronicznego ponawiania zmiany stanu odrzuconej blokadą | 5000 |
| `LOCK_STALE_MS` | wiek, po którym blokada jest uznawana za porzuconą | 30000 |
| `CLI_COMMAND` | polecenie Code CLI klienta `cliModel` | `danaco-code` |
| `CLI_ARGS` | argumenty Code CLI (flagi zastrzeżone są usuwane) | `-p --output-format stream-json --verbose --include-partial-messages --no-session-persistence` |
| `CLI_QUEUE_COMMAND` | zewnętrzne polecenie kolejki dla polecenia konsolowego; bez niego zatwierdzona propozycja trafia do kolejki sesji narzędziem `PromptQuery` z rolą Operatora | brak |

## 9. Polecenie konsolowe

Do czasu powstania okien w kliencie trzy okna są dostępne w terminalu Operatora; okno wybiera opcja `--assistant` (domyślnie `subprom`), wartość `all` dotyczy poleceń `status`, `open` i `close`.

```bash
cd /danaco-nexus/danaco-projects/danaco-code-mcp/native
bun sub-assist/cli.ts --assistant all open
bun sub-assist/cli.ts compose "niech poprawi ten test w kronie"
bun sub-assist/cli.ts --assistant subcor mode on_demand consent
bun sub-assist/cli.ts --assistant subver trigger periodic 15
bun sub-assist/cli.ts --assistant subcor trigger parallel
bun sub-assist/cli.ts --assistant subcor ledger_add "Zmiany wyłącznie w native/cron." --kind scope --rule '{"type":"write_scope","allow":["/repo/native/cron"]}'
bun sub-assist/cli.ts --assistant subver assess "Czy testy faktycznie przeszły?"
bun sub-assist/cli.ts --assistant subcor approve intervention-1
bun sub-assist/cli.ts --assistant subver ledger
bun sub-assist/cli.ts --assistant subcor process
bun sub-assist/cli.ts --assistant subver verdicts failed
bun sub-assist/cli.ts --assistant subver evidence --turn 3
bun sub-assist/cli.ts --assistant all status
```

Kody wyjścia: 0 sukces, 1 błąd polecenia, 2 błędne użycie. Polecenie wymaga terminala. Zdarzenia okna są wypisywane z identyfikatorem okna (`{subcor} [reguła] …`). Ograniczenia trybu konsolowego: strumień zdarzeń sesji głównej, sterowanie sesją główną i narzędzia asystentów nie są podłączone, więc asystenci nadzorujący działają wyłącznie na żądanie, a interwencja wymagająca sterowania kończy się stanem `failed`. Harmonogram nie jest podłączony, więc `trigger periodic` kończy się w konsoli błędem `ERR schedule_missing`; słowa polecenia `trigger`: `parallel`, `turn_end`, `periodic` oraz liczba minut.

Kolejka w trybie konsolowym: `approve queue` dodaje pozycję do kolejki sesji narzędziem `PromptQuery` zarejestrowanym w wykonawcy polecenia, z rolą Operatora (polecenie wpisał Operator w swoim terminalu). Opcja `--queue-command POLECENIE` (albo zmienna `CLI_QUEUE_COMMAND`) kieruje pozycję do polecenia zewnętrznego `POLECENIE [--position N] add -` z treścią na wejściu; proces uruchamia `context.spawn` rdzenia (wymaganie W1.4), więc dostaje znacznik `DANACO_TOOLS_CORE_CALL` i polecenia konsolowe Operatora (`prompt-query/cli.ts`) odmawiają mu pracy — opcja służy własnym skryptom kolejki.

Pieczęć stanu Operatora: polecenie konsolowe jest osobnym procesem. Gdy sesję obsługuje działający proces Code CLI, to on trzyma klucz pieczęci; polecenie konsolowe odczytuje wtedy stan bez zmiany, a polecenie zmieniające stan okna, rejestr albo kolejkę kończy się `ERR seal_foreign` (zmianę wykonuje się w Code CLI). Bez działającego procesu Code CLI polecenie konsolowe samo pieczętuje stan.

## 10. Testy

```bash
cd /danaco-nexus/danaco-projects/danaco-code-mcp/native
bun test sub-assist --coverage
bun run typecheck
bun core/scripts/check.ts all
```

Testy nie wykonują żądań sieciowych i nie zostawiają katalogów w `$TMPDIR`: klient modelu, kolejka, dostawca kontekstu, okno i sesja główna są zaślepkami, narzędzia asystentów działają na wykonawcy rdzenia z narzędziami zastępczymi (w tym `GitDiff`, `EvidenceVerify`, `TestGate`, `CodeAnalyze`, `GitReview`, `SessionAudit`), harmonogram zastępuje `ScheduleSimulator` odmierzany zegarem ręcznym (`ManualClock`), klient `cliModel` jest sprawdzany na skrypcie `tests/fixtures/mock-cli.ts`.
