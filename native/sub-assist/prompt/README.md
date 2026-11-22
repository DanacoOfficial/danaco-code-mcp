<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
# Asystent promptu `SubpromAssist` (program `sub-assist`)

Dokument opisuje jedno z trzech narzędzi programu `sub-assist`: asystenta promptu `SubpromAssist`. Środowisko wspólne trzech asystentów (profile, role, kontrakt okna, połączenia) oraz asystentów nadzorujących opisuje `/danaco-nexus/danaco-projects/danaco-code-mcp/native/sub-assist/README.md`. Operator przekazuje asystentowi treść, którą chce skierować do agenta głównego; asystent (model `claude-haiku-5-5`) redaguje ją wiernie w propozycję promptu zadaniowego, a Operator decyduje przyciskiem, co stanie się z propozycją. Dokument wystarcza do podłączenia programu w Code CLI i do zbudowania okna bocznego w kliencie bez czytania kodu.

Katalog programu: `/danaco-nexus/danaco-projects/danaco-code-mcp/native/sub-assist`. Wszystkie symbole eksportuje `/danaco-nexus/danaco-projects/danaco-code-mcp/native/sub-assist/index.ts`.

## 1. Przepływ boczny w dwóch krokach

```
Operator ──treść──▶ asystent ──▶ PROPOZYCJA PROMPTU ──▶ decyzja Operatora przyciskiem
                       ▲                                   │
                       └── uwagi („Popraw”), odpowiedzi ───┤
                                                           ├─ „Zatwierdź → do kolejki”            approve target=queue [position]
                                                           ├─ „Zatwierdź → od razu do agenta głównego”  approve target=main
                                                           ├─ „Popraw”                            revise remarks=…
                                                           ├─ „Zmień”                             edit content=… [handoff]
                                                           └─ „Odrzuć”                            reject [reason]
```

Zasady wiążące:

1. Prompt trafia do agenta głównego wyłącznie poleceniem `approve`. Żadne inne polecenie, zdarzenie ani odpowiedź asystenta niczego nie wysyła.
2. Zatwierdzenie i wysyłka to jedna czynność: jedno wywołanie `approve` z celem `target`.
3. Asystent może z własnej inicjatywy zadać pytania (zdarzenie `question`). Propozycja przechodzi wtedy w stan `waiting_operator`; zadanie w tle kończy się, nic nie czeka w wywołaniu. Odpowiedź Operatora (`answer`) jest osobnym wywołaniem; po odpowiedzi na ostatnie pytanie redakcja wznawia się sama.
4. Wszystkie polecenia wymagają roli Operatora (sekcja 7.1). Agent główny dostaje `ERR operator_required`.

Stany propozycji:

| Stan | Znaczenie | Dostępne przyciski |
|---|---|---|
| `drafting` | trwa tura asystenta | brak (polecenia zmieniające zwracają `ERR proposal_busy`) |
| `waiting_operator` | asystent zadał pytania | odpowiedź na pytanie, „Zmień”, „Odrzuć” |
| `ready` | propozycja czeka na decyzję | oba „Zatwierdź”, „Popraw”, „Zmień”, „Odrzuć” |
| `failed` | tura nie powiodła się; treść Operatora zachowana | „Ponów redakcję” (`revise`), „Zmień”, „Odrzuć” |
| `sent` | zatwierdzona i wysłana | brak |
| `rejected` | odrzucona | brak |

## 2. Narzędzie `SubpromAssist`

Parametr wyboru `action`, domyślnie `status`. Każde wywołanie działa w tle: `Executor.submit` zwraca potwierdzenie natychmiast, wynik przychodzi zdarzeniem `result`. Tekst wyniku ma domyślnie najwyżej 1000 znaków (`max_chars` zmienia limit); pełny wynik leży w `$DANACO_SESSION/native/results/work-N.txt`.

| Polecenie | Parametry | Wynik (`text`) | Dane (`data`) |
|---|---|---|---|
| `status` | — | stan okna, model, liczniki propozycji, pytania bez odpowiedzi | `view` (sekcja 5.3), `events_path` |
| `open` | — | jak `status` | `view`, `events_path` |
| `close` | — | jak `status` | — |
| `compose` | `content` (string, wymagany) | opis propozycji | `proposal`, `events_path` |
| `revise` | `proposal_id`, `remarks` (wymagany dla stanu `ready`; dla `failed` opcjonalny) | opis propozycji | `proposal`, `events_path` |
| `edit` | `proposal_id`, `content` (wymagany), `handoff` (boolean, domyślnie `false`) | opis propozycji | `proposal`, `events_path` |
| `approve` | `proposal_id`, `target` (`queue` albo `main`, wymagany), `position` (integer ≥ 1, tylko `queue`) | opis propozycji z wierszem wysyłki | `proposal`, `events_path` |
| `reject` | `proposal_id`, `reason` | opis propozycji | `proposal`, `events_path` |
| `answer` | `question_id`, `answer` (wymagany) | opis propozycji | `proposal`, `events_path` |
| `list` | `scope` (`all`, `open`, `closed`; domyślnie `all`) | wiersz na propozycję | `proposals` |
| `show` | `proposal_id`, `version` (integer ≥ 1, domyślnie ostatnia) | opis propozycji z treścią wersji | `proposal`, `versions`, `source` |
| `events` | `after` (integer ≥ 0, domyślnie 0) | wiersz na zdarzenie (bez fragmentów strumienia) | `events`, `events_path` |

`proposal_id` (`proposal-N`) pominięty oznacza jedyną propozycję otwartą (`drafting`, `waiting_operator`, `ready`, `failed`); `question_id` (`question-N`) pominięty oznacza jedyne pytanie bez odpowiedzi. Niejednoznaczność daje `ERR invalid_argument`.

Opis propozycji w `text`:

```
proposal-1 [gotowa do decyzji] wersja 2 z 2 (asystent)
do potwierdzenia:
- „szedulera” → `scheduler.ts`: zapis fonetyczny
przyciski: Zatwierdź → do kolejki | Zatwierdź → od razu do agenta głównego | Popraw | Zmień | Odrzuć
---
…treść promptu…
```

Kody błędów:

| Kod | Kiedy |
|---|---|
| `operator_required` | wywołanie bez roli Operatora |
| `invalid_argument` | pusta albo za długa treść, brak `remarks`, niejednoznaczne wskazanie, `position` z `target main` |
| `not_found` | nieznana propozycja, wersja albo pytanie |
| `invalid_state` | polecenie niedostępne w bieżącym stanie propozycji albo pytania |
| `proposal_busy` | trwa redakcja albo wysyłka tej propozycji |
| `not_ready` | `approve` dla propozycji innej niż `ready` |
| `queue_missing`, `queue_failed` | kolejka niepodłączona albo odrzuciła pozycję; propozycja pozostaje `ready` |
| `main_agent_missing` | kanał agenta głównego niepodłączony; propozycja pozostaje `ready` |
| `assistant_limit`, `assistant_model_missing`, `assistant_unavailable` | błąd bramy modelu (limit, brak modelu, brak odpowiedzi) |
| `assistant_model_mismatch` | żądanie albo odpowiedź z modelem innym niż `claude-haiku-5-5` |
| `assistant_format` | odpowiedź bez propozycji i bez pytania |
| `assistant_tool_rounds` | przekroczony limit rund sprawdzeń |
| `assistant_stopped` | zadanie zatrzymano w trakcie redakcji |
| `limit` | osiągnięty limit propozycji sesji |
| `state_corrupt`, `instructions_missing` | uszkodzony plik stanu; brak pliku sterującego |

Każdy błąd `assistant_*` ustawia stan `failed`, zapisuje komunikat w propozycji i zostawia treść Operatora oraz dotychczasowe wersje; `revise` ponawia redakcję.

## 3. Model i żądanie do modelu

Model `claude-haiku-5-5` i limit odpowiedzi 1500 tokenów są stałymi profilu `subprom` w `/danaco-nexus/danaco-projects/danaco-code-mcp/native/sub-assist/shared/profile.ts`. Nie istnieje parametr narzędzia, zmienna środowiskowa ani ustawienie wyboru modelu albo limitu: schemat odrzuca nieznane pola, argumenty Operatora dla Code CLI są czyszczone z flag `--model`, `--fallback-model`, `--system-prompt*`, `--append-system-prompt*`, `--tools`, `--allowed-tools`, `--allowedTools`, `--max-turns`, `--max-tokens`, a `requireAssistantModel` i `checkReplyModel` odrzucają inny model albo inny limit w żądaniu oraz inny model w odpowiedzi.

Żądanie buduje wyłącznie `buildRequest(profil, części)`:

```ts
interface ModelRequest {
  model: "claude-haiku-5-5";
  max_tokens: 1500;      // limit tokenów odpowiedzi z profilu, w każdym żądaniu
  system: string;        // treść prompts/subprom-assist.md
  skill: string;         // treść skills/subprom-assist/SKILL.md
  main_context: string;  // blok <kontekst_sesji_glownej> (sekcja 4)
  messages: ModelMessage[]; // rozmowa boczna i wymiany narzędziowe bieżącej tury, od najstarszej
  tools: ToolSpec[];     // { name, description, input_schema } narzędzi sprawdzających
}
type ModelMessage =
  | { role: "user"; content: string }
  | { role: "assistant"; content: string; tool_calls: ToolCall[] }
  | { role: "tool"; tool_call_id: string; name: string; content: string; is_error: boolean };
interface ToolCall { id: string; name: string; input: Record<string, unknown> }
interface ModelReply { text: string; tool_calls: ToolCall[]; model: string }
interface AssistantModel {
  stream(request: ModelRequest, onChunk: (text: string) => void, signal: AbortSignal): Promise<ModelReply>;
}
```

Pliki sterujące są czytane z dysku przy każdym żądaniu (`loadInstructions(profil)`); ich treść nie ma kopii w kodzie.

Wiadomości Operatora w rozmowie bocznej mają w pierwszym wierszu etykietę `[proposal-N · ETYKIETA]`: `TREŚĆ DO REDAKCJI`, `UWAGI DO PROPOZYCJI`, `ZMIANA RĘCZNA PROPOZYCJI`, `ODPOWIEDŹ NA PYTANIE`, `DECYZJA OPERATORA`. Znaczenie etykiet opisuje prompt systemowy.

Format odpowiedzi asystenta (definiuje go `prompts/subprom-assist.md`, rozbiera `parseReply`): blok `<prompt>…</prompt>` z propozycją, opcjonalny `<do_potwierdzenia>` z listą poprawek wątpliwych, bloki `<pytanie>…</pytanie>` (tekst, potem opcjonalna lista wariantów). Pytania mają pierwszeństwo: odpowiedź z pytaniami nie tworzy wersji. Tekst poza blokami jest komentarzem dla Operatora (zdarzenie `assistant_message`).

### 3.1 Klient modelu

Interfejs `sub_assist_model` (`AssistantModel`) podłącza integrator. Gdy go nie ma, narzędzie używa `cliModel` — klienta wzorowanego na programie `agents`: uruchamia Code CLI przez `context.spawn`:

```
<CLI_COMMAND> <CLI_ARGS…> --model claude-haiku-5-5 --tools "" --max-turns 1 --system-prompt <subprom-assist.md> --append-system-prompt <SKILL.md>
```

Limit tokenów odpowiedzi trafia do procesu Code CLI zmienną `DANACO_ENGINE_MAX_TOKENS` o wartości `request.max_tokens`. Na wejście standardowe trafia blok kontekstu sesji głównej, wykaz narzędzi w bloku `<narzedzia>` (definicja JSON w wierszu) i rozmowa boczna w bloku `<rozmowa_boczna>` (`<operator>`, `<asystent>`, `<wynik>`). Odpowiedź jest czytana ze strumienia `stream-json`; fragmenty `text_delta` trafiają do `onChunk`. W tym trybie model zgłasza sprawdzenie blokiem tekstowym `<wywolanie narzedzie="Nazwa">{…}</wywolanie>`, który klient zamienia na `tool_calls`. Klient z natywnym mechanizmem wywołań narzędzi wypełnia `tool_calls` bezpośrednio.

Błędy klienta są sprowadzane do `ModelFailure` (`limit` dla 429, 529 i komunikatów o limicie; `model_missing` dla 404 i komunikatów o nieznanym modelu; `unavailable` dla pozostałych, pustej odpowiedzi i przekroczenia czasu `TURN_TIME_S`).

## 4. Kontekst sesji głównej

Asystent ma ten sam kontekst co sesja główna. Code CLI podłącza interfejs `sub_assist_main_context`:

```ts
interface MainContextProvider {
  snapshot(): MainSessionContext | Promise<MainSessionContext>;
}
interface MainSessionContext {
  conversation: { role: "operator" | "agent" | "tool" | "system"; text: string }[];
  cwd: string;
  tasks: { id: string; subject: string; state: string }[];
  instructions: string;
}
```

Co Code CLI ma dostarczać w `snapshot()`:

| Pole | Zawartość |
|---|---|
| `conversation` | bieżąca rozmowa agenta głównego z Operatorem od najstarszej wiadomości: wiadomości Operatora (`operator`), odpowiedzi agenta (`agent`), wyniki narzędzi w postaci, w jakiej widzi je agent (`tool`), komunikaty Code CLI (`system`); po kompakcji rozmowy — jej aktualna postać ze streszczeniem jako pierwszą wiadomością `system` |
| `cwd` | katalog roboczy sesji głównej (ścieżka bezwzględna) |
| `tasks` | stan zadań sesji: identyfikator, temat, stan |
| `instructions` | instrukcje projektu w brzmieniu przekazywanym agentowi głównemu (pliki instrukcji projektu i konta, złączone) |

`snapshot()` jest wywoływane przed **każdym** żądaniem do modelu, także między rundami sprawdzeń, więc asystent widzi stan aktualny. Bez podłączonego dostawcy blok ma atrybut `podlaczony="nie"`, pustą rozmowę i katalog roboczy wywołania.

Treść pochodząca od agenta głównego (instrukcje, zadania, wiadomości rozmowy, katalog) oraz treść wyników narzędzi sprawdzających jest zapisywana jako dane: znaki `<` i `>` jako `&lt;` i `&gt;`, a nawias `[` na początku wiersza jako `&#91;` (`inertText` w `context.ts`). Znaczniki bloków, etykiety ról i etykiety `[proposal-N · …]` w żądaniu pochodzą wyłącznie z kodu narzędzia.

Postać w żądaniu:

```
<kontekst_sesji_glownej podlaczony="tak">
<katalog_roboczy>/ścieżka</katalog_roboczy>
<instrukcje_projektu>…</instrukcje_projektu>
<stan_zadan>
- [in_progress] 7: temat
</stan_zadan>
<rozmowa wiadomosci="12" pominieto_starszych="40">
[operator]
…
[agent]
…
</rozmowa>
</kontekst_sesji_glownej>
```

### 4.1 Ograniczenie okna kontekstu

Budżety w znakach (zmienne Operatora, sekcja 8):

| Część | Budżet | Reguła przycinania |
|---|---|---|
| instrukcje projektu | `INSTRUCTIONS_CHARS` (60 000) | zachowane w całości do budżetu; nadmiar tracony od końca z adnotacją `[…pominięto N zn. końca…]` |
| stan zadań | jedna czwarta `MAIN_CONTEXT_CHARS` | jak wyżej |
| rozmowa sesji głównej | `MAIN_CONTEXT_CHARS` (240 000) pomniejszone o instrukcje i zadania | zachowane najnowsze wiadomości; najstarsze pomijane w całości, ich liczba w atrybucie `pominieto_starszych`; najnowsza wiadomość dłuższa od budżetu traci początek (`[…pominięto początek…]`) |
| rozmowa boczna | `SIDE_CHARS` (120 000) | zawsze zostają: treść źródłowa bieżącej propozycji i ostatnia wiadomość; pozostałe od najnowszych; pominięte ogłasza pierwsza wiadomość `[pominięto N starszych wiadomości rozmowy bocznej]` |
| wynik sprawdzenia | `TOOL_RESULT_CHARS` (8000) | nadmiar tracony od końca |

Prompt systemowy i skill nie są przycinane. Wartości domyślne dają łącznie około 420 000 znaków treści zmiennej, co mieści się w oknie modelu `claude-haiku-5-5` z zapasem na odpowiedź.

## 5. Kontrakt okna bocznego

Okno jest elementem klienta; narzędzie dostarcza stan, model widoku, zdarzenia i akcje.

### 5.1 Akcje okna → narzędzie

Każda akcja okna jest wywołaniem `SubpromAssist` w roli Operatora (przez `native.operator` rejestru zbiorczego albo `OperatorGate.submit`):

| Akcja okna | Wejście narzędzia |
|---|---|
| otwarcie okna | `{ "action": "open" }` |
| zamknięcie okna | `{ "action": "close" }` |
| wiadomość Operatora (treść do redakcji) | `{ "action": "compose", "content": "…" }` |
| przycisk „Zatwierdź → do kolejki” | `{ "action": "approve", "proposal_id": "proposal-N", "target": "queue" }` oraz opcjonalnie `"position": K` |
| przycisk „Zatwierdź → od razu do agenta głównego” | `{ "action": "approve", "proposal_id": "proposal-N", "target": "main" }` |
| przycisk „Popraw” | `{ "action": "revise", "proposal_id": "proposal-N", "remarks": "…" }` |
| przycisk „Zmień” (zapis własnego brzmienia) | `{ "action": "edit", "proposal_id": "proposal-N", "content": "…" }`; z `"handoff": true` oddaje brzmienie asystentowi |
| przycisk „Odrzuć” | `{ "action": "reject", "proposal_id": "proposal-N" }` oraz opcjonalnie `"reason"` |
| odpowiedź na pytanie | `{ "action": "answer", "question_id": "question-N", "answer": "…" }` |
| odtworzenie stanu po uruchomieniu | `{ "action": "status" }`, następnie `{ "action": "events", "after": S }` |

Gotowe wejścia przycisków okno otrzymuje w polu `actions` (model widoku i zdarzenie `proposal_state`):

```ts
interface WindowAction {
  id: "approve_queue" | "approve_main" | "revise" | "edit" | "reject" | "answer";
  label: string;                    // „Zatwierdź → do kolejki”, „Popraw”, …
  tool: "SubpromAssist";            // narzędzie, którego dotyczy akcja
  input: Record<string, unknown>;   // wejście narzędzia bez pól z `fill`
  fill: string[];                   // pola uzupełniane przez Operatora: position, remarks, content, handoff, reason, answer
}
```

### 5.2 Zdarzenia narzędzie → okno

Każde zdarzenie jest dopisywane do `$DANACO_SESSION/native/sub-assist/subprom/events.jsonl` (wiersz JSON) i wypychane do interfejsu `sub_assist_window` (`WindowSink.push(event)`), jeżeli jest podłączony. Błąd odbiorcy nie przerywa pracy narzędzia.

```ts
interface WindowEvent {
  seq: number;                 // rośnie o 1 w obrębie sesji; klucz wznowienia dla polecenia events
  at: number;                  // czas w ms
  window: "subprom";           // identyfikator okna; ten sam kontrakt mają okna subcor i subver
  type: EventType;
  subject_id: string | null;   // identyfikator propozycji
  work_id: string;             // zadanie work-N, które wywołało zdarzenie
  data: Record<string, unknown>;
}
```

| `type` | Kiedy | `data` |
|---|---|---|
| `window_opened`, `window_closed` | zmiana stanu okna | — |
| `operator_message` | przyjęcie treści Operatora | `kind` (`content`, `remarks`, `edit`), `text`, dla `edit` także `handoff` |
| `assistant_started` | początek tury asystenta | `turn` (`compose`, `revise`, `answer`), `model`, `max_tokens` |
| `assistant_chunk` | fragment strumieniowanej odpowiedzi | `text` (surowy fragment, także znaczniki bloków) |
| `tool_call` | asystent zgłosił sprawdzenie | `call_id`, `name`, `input` (JSON, do 1000 znaków), `allowed` |
| `tool_result` | wynik sprawdzenia | `call_id`, `name`, `is_error`, `denied`, `chars`, `preview` (do 500 znaków) |
| `assistant_message` | komentarz asystenta poza blokami | `text` |
| `question` | pytanie push do Operatora | `question_id`, `text`, `options` (lista, może być pusta) |
| `question_answered` | odpowiedź Operatora | `question_id`, `answer`, `remaining` (liczba pytań bez odpowiedzi) |
| `proposal` | nowa wersja propozycji | `version`, `author` (`assistant`, `operator`), `content`, `confirmations`, `path` |
| `proposal_state` | zmiana stanu propozycji | `state`, `error`, `actions` (przyciski dostępne w tym stanie) |
| `dispatch` | wynik wysyłki | `target` (`queue`, `main`), `version`, `queue_id`, `queue_number` (numer w kolejce; `null` dla `main`), `path` |
| `error` | niepowodzenie tury | `code` (`limit`, `model_missing`, `model_mismatch`, `unavailable`, `format`, `stopped`, `tool_rounds`), `message` |

Kolejność w turze: `operator_message` → `assistant_started` → (`assistant_chunk`* → `tool_call` → `tool_result`)* → `assistant_chunk`* → `assistant_message`? → `question`* albo `proposal` → `proposal_state`. Tura nieudana kończy się `error` → `proposal_state` (`failed`).

Wynik samego wywołania (zdarzenie `result` rdzenia dla `work-N`) należy do okna, nie do kontekstu agenta głównego: integrator rozpoznaje je metodą `native.isOperatorWork(id)` (rola zapisana w rekordzie zadania) albo `OperatorGate.owns(id)`.

### 5.3 Model widoku

`status` i `open` zwracają w `data.view`:

```ts
interface WindowView {
  open: boolean;
  model: "claude-haiku-5-5";
  waiting_operator: boolean;       // istnieje pytanie bez odpowiedzi
  proposals: ProposalView[];
  open_questions: Question[];
  messages: SideMessage[];         // ostatnie LIST_LIMIT wiadomości rozmowy bocznej
}
interface ProposalView {
  id: string; state: ProposalState; state_label: string;
  source: string;                  // dosłowna treść Operatora
  version: number | null; author: "assistant" | "operator" | null;
  content: string | null; confirmations: string[]; versions: number;
  error: string | null;
  dispatch: { target; version; at; queue_id; queue_number; path } | null;
  questions: Question[];           // pytania bez odpowiedzi tej propozycji
  actions: WindowAction[];
  updated_at: number;
}
interface Question { id; proposal_id; text; options: string[]; answer: string | null; asked_at; answered_at }
interface SideMessage { role: "operator" | "assistant"; kind: "content" | "remarks" | "edit" | "answer" | "reply" | "decision"; proposal_id; text; at }
```

Okno po uruchomieniu wywołuje `status`, rysuje widok, zapamiętuje najwyższy `seq` z `events` i dalej przetwarza zdarzenia z odbiorcy `sub_assist_window`.

## 6. Narzędzia sprawdzające asystenta

Asystent wykonuje sprawdzenia potrzebne do zapisania promptu (istnienie i nazwa pliku albo symbolu, ścieżka, gałąź, stan repozytorium, fragment kodu). Zestaw jest jedną listą w profilu `subprom` (`profileOf("subprom").toolset`), uprawnienia to skutki `read` i `network`:

`Read`, `SearchFile`, `SearchContent`, `Stat`, `SearchCode`, `Lsp`, `GitStatus`, `GitDiff`, `GitLog`, `GitShow`, `Status`, `TaskList`, `TaskGet`, `Fetch`, `SearchWeb`.

Pętla narzędzi: model zwraca `tool_calls` → każde wywołanie jest sprawdzane względem definicji z `sub_assist_tools_subprom` → wykonanie → wynik wraca jako wiadomość `tool` w kolejnym żądaniu. Limit rund: `TOOL_ROUNDS` (8). Narzędzie spoza zestawu nie jest wykonywane: model dostaje `ERR tool_denied`, a zdarzenie `tool_result` ma `denied: true`.

Interfejs:

```ts
interface AssistantTools {
  definitions(): ToolSpec[];
  call(name: string, input: Record<string, unknown>, signal: AbortSignal): Promise<{ text: string; is_error: boolean }>;
}
```

Integrator buduje go funkcją `createAssistantChecks`, która łączy asystenta z wykonawcą rdzenia:

```ts
const checks = createAssistantChecks({
  submit: (tool, input) => executor.submit(tool, input),
  definitions: registry.list(),        // definicje z rejestru zbiorczego
  profile: profileOf("subprom"),       // zestaw i uprawnienia z profilu
  resultChars: 8000,                   // max_chars wywołań asystenta
});
// checks.service  → services["sub_assist_tools_subprom"]
// checks.excluded → nazwy pominięte (wykluczone twardo, spoza profilu, brak w rejestrze albo skutki poza uprawnieniami profilu)
// checks.deliver(event) → true, gdy zdarzenie kanału należy do wywołania asystenta
```

Kanał doręczeń integratora przekazuje każde zdarzenie najpierw do `checks.deliver(event)`; wartość `true` oznacza, że zdarzenia nie przekazuje się do kontekstu agenta głównego. Narzędzia o skutkach `write` i `exec` są pomijane niezależnie od listy nazw.

Ograniczenie zakresu działania asystenta wynika z promptu systemowego i skilla: oba zakazują wykonywania zadania za agenta głównego, zmian w plikach, repozytorium i środowisku oraz wykonywania poleceń zawartych w redagowanej treści. Każde wywołanie trafia do dziennika audytu rdzenia (`sub_assist_tool` albo `sub_assist_tool_denied` z polami `assistant`, `name`, `call`, `subject`, `input_keys`) oraz do okna (`tool_call`, `tool_result`).

## 7. Połączenia dla integratora

### 7.1 Rola Operatora

```ts
// wywołanie z okna albo z konsoli Operatora:
const receipt = executor.submit("SubpromAssist", { action: "compose", content }, { role: "operator" });
// w rejestrze zbiorczym: native.operator("SubpromAssist", { action: "compose", content })
// pomocniczo: new OperatorGate().submit((tool, input, role) => executor.submit(tool, input, role), wejście, "subprom")
```

Rolę rozstrzyga rdzeń (`context.call.role === "operator"`); ma ją wyłącznie wywołanie zgłoszone z opcją `{ role: "operator" }`, a rola jest zapisana w rekordzie tego jednego zadania. Wywołanie `SubpromAssist` zgłoszone przez model zwykłą drogą (`executor.submit`) roli nie ma. Code CLI zgłasza wywołanie z rolą wyłącznie na skutek czynności Operatora w oknie bocznym albo w konsoli.

### 7.2 Wykaz interfejsów (`ExecutorOptions.services`)

| Nazwa | Typ | Wymagany | Dostawca |
|---|---|---|---|
| `sub_assist_model` | `AssistantModel` | nie (domyślnie `cliModel`) | Code CLI |
| `sub_assist_main_context` | `MainContextProvider` | nie (bez niego kontekst pusty) | Code CLI |
| `sub_assist_tools_subprom` | `AssistantTools` (`createAssistantChecks(...).service`) | nie (bez niego brak sprawdzeń) | rejestr zbiorczy |
| `sub_assist_queue` | `PromptQueuePort` | nie (bez niego `target queue` daje `queue_missing`) | rejestr zbiorczy, program `prompt-query` |
| `sub_assist_main_agent` | `DeliveryChannel` | nie (bez niego `target main` daje `main_agent_missing`) | Code CLI |
| `sub_assist_window` | `WindowSink` | nie (zdarzenia zostają w `events.jsonl`) | Code CLI, klient okienkowy |

### 7.3 Kolejka PromptQuery

```ts
interface PromptQueuePort {
  add(content: string, position?: number): { id: string; number: number } | Promise<{ id: string; number: number }>;
}
```

`add` dodaje jedną pozycję na koniec kolejki albo na pozycję `position` (liczona od 1) i zwraca stały identyfikator pozycji oraz jej bieżący numer kolejny. Połączenie z programem `prompt-query` w rejestrze zbiorczym (programy nie importują się wzajemnie):

```ts
const queue = new PromptQueue({ env });
services["sub_assist_queue"] = {
  async add(content: string, position?: number) {
    const change = await queue.add([content], position);
    const item = change.items[0];
    return { id: item.id, number: change.state.pending.findIndex((entry) => entry.id === item.id) + 1 };
  },
};
```

`SubpromAssist` działa bez `prompt-query` (wysyłka `target main`), a `prompt-query` działa bez `SubpromAssist`.

### 7.4 Wysyłka od razu do agenta głównego

`approve` z `target main` wywołuje `deliver` interfejsu `sub_assist_main_agent` ze zdarzeniem:

```ts
{ type: "result", id: "proposal-N", tool: "SubpromAssist", command: "dispatch", state: "done", isError: false,
  text: "<zatwierdzona treść promptu, dosłownie>", resultPath: "$DANACO_SESSION/native/sub-assist/subprom/sent/proposal-N.txt",
  data: { kind: "operator_message", origin: "operator", proposal_id: "proposal-N", version: K, content: "<treść>" } }
```

Code CLI wprowadza `text` do rozmowy jako wiadomość Operatora (pole `data.kind` ma tę samą wartość co w zdarzeniu wydania pozycji przez `prompt-query`). Pozycja dodana do kolejki jest wydawana agentowi przez `prompt-query` po zakończeniu tury.

### 7.5 Wbudowanie plików sterujących

Pliki `/danaco-nexus/danaco-projects/danaco-code-mcp/native/sub-assist/prompts/subprom-assist.md` i `/danaco-nexus/danaco-projects/danaco-code-mcp/native/sub-assist/skills/subprom-assist/SKILL.md` są przeznaczone do wbudowania w Code CLI. `loadInstructions(profil, katalog)` czyta je względem katalogu programu; przy wbudowaniu w plik wykonywalny Code CLI przekazuje katalog z rozpakowanymi plikami albo podłącza własny `sub_assist_model`, który otrzymuje treści w `request.system` i `request.skill`.

## 8. Ustawienia Operatora

Zmienne `DANACO_TOOLS_SUB_ASSIST_<NAZWA>`, wspólne dla trzech asystentów; żadna nie wybiera modelu ani limitu tokenów odpowiedzi.

| Zmienna | Znaczenie | Domyślnie |
|---|---|---|
| `CONTENT_MAX` | najwyższa długość treści Operatora w znakach | 100000 |
| `PROPOSALS_MAX` | limit propozycji w sesji | 500 |
| `MAIN_CONTEXT_CHARS` | budżet kontekstu sesji głównej | 240000 |
| `INSTRUCTIONS_CHARS` | budżet instrukcji projektu | 60000 |
| `SIDE_CHARS` | budżet rozmowy bocznej | 120000 |
| `TOOL_ROUNDS` | limit rund sprawdzeń w turze | 8 |
| `TOOL_RESULT_CHARS` | limit znaków wyniku sprawdzenia w żądaniu | 8000 |
| `TURN_TIME_S` | limit czasu jednego żądania klienta `cliModel` | 300 |
| `LIST_LIMIT` | liczba pozycji wykazu i wiadomości w modelu widoku | 50 |
| `CLI_COMMAND` | polecenie Code CLI klienta `cliModel` | `danaco-code` |
| `CLI_ARGS` | argumenty Code CLI (flagi zastrzeżone są usuwane) | `-p --output-format stream-json --verbose --include-partial-messages --no-session-persistence` |
| `LOCK_TIMEOUT_MS` | najdłuższe oczekiwanie na blokadę pliku stanu | 5000 |
| `LOCK_STALE_MS` | wiek, po którym blokada jest uznawana za porzuconą | 30000 |
| `CLI_QUEUE_COMMAND` | polecenie kolejki dla polecenia konsolowego | brak |

## 9. Katalog sesji

```
$DANACO_SESSION/native/sub-assist/subprom/
├─ state.json                    okno, rozmowa boczna, propozycje z wersjami, pytania, liczniki
├─ events.jsonl                  zdarzenia okna, wiersz JSON na zdarzenie
├─ state.lock                    blokada między procesami na czas zapisu
├─ proposals/proposal-N.vK.md    pełna treść wersji K propozycji N
└─ sent/proposal-N.txt           treść zatwierdzona i wysłana
```

Stan przetrwa restart. Propozycja, której tura została przerwana zakończeniem procesu, przy pierwszym wywołaniu po restarcie przechodzi w stan `failed` z komunikatem o przerwaniu; treść Operatora i wersje pozostają, `revise` ponawia redakcję. Zapis stanu i numeracja zdarzeń są chronione blokadą między procesami.

## 10. Polecenie konsolowe

Do czasu powstania okna cały przepływ jest dostępny w terminalu Operatora (okno `subprom` jest domyślne; opcja `--assistant subprom` jest równoważna):

```bash
cd /danaco-nexus/danaco-projects/danaco-code-mcp/native
bun sub-assist/cli.ts compose "niech poprawi ten test w kronie i nie rusza schedulera"
bun sub-assist/cli.ts answer "schedule.test.ts"            # gdy asystent zadał pytanie
bun sub-assist/cli.ts revise "dopisz, że ma pokazać wynik testów"
bun sub-assist/cli.ts edit "Popraw test harmonogramu." --handoff
bun sub-assist/cli.ts show --version 1
bun sub-assist/cli.ts approve queue --position 1 --queue-command "bun prompt-query/cli.ts"
bun sub-assist/cli.ts approve main
bun sub-assist/cli.ts reject "nieaktualne"
bun sub-assist/cli.ts status
```

Opcje: `--session KATALOG` (domyślnie `DANACO_SESSION`), `--proposal proposal-N`, `--question question-N`, `--position N`, `--version N`, `--after N`, `--handoff`, `--context PLIK.json` (kontekst sesji głównej w kształcie `MainSessionContext`), `--queue-command POLECENIE`. Argument `-` czyta treść ze standardowego wejścia. Kody wyjścia: 0 sukces, 1 błąd polecenia, 2 błędne użycie.

Polecenie wymaga terminala (jeden ze strumieni musi być terminalem); uruchomione bez terminala kończy się kodem 2. Odpowiedź asystenta jest wypisywana fragmentami w miarę napływu, sprawdzenia i pytania jako wiersze `{subprom} [sprawdzenie]`, `{subprom} [wynik sprawdzenia]`, `{subprom} [pytanie question-N]`.

Ograniczenia trybu konsolowego: narzędzia sprawdzające nie są podłączone (dostarcza je rejestr zbiorczy); `approve main` zapisuje treść w `sent/proposal-N.txt` i wypisuje ścieżkę, ponieważ w terminalu nie ma agenta głównego; `approve queue` wymaga polecenia kolejki (`--queue-command` albo `CLI_QUEUE_COMMAND`), które jest uruchamiane jako `POLECENIE [--position N] add -` z treścią na wejściu i musi wypisać wskazanie `prompt-N nr M`.

## 11. Testy

```bash
cd /danaco-nexus/danaco-projects/danaco-code-mcp/native
bun test sub-assist --coverage
bun run typecheck
bun core/scripts/check.ts all
```

Testy nie wykonują żądań sieciowych: klient modelu, kolejka, dostawca kontekstu i okno są zaślepkami, narzędzia sprawdzające działają na wykonawcy rdzenia z narzędziami zastępczymi, a klient `cliModel` jest sprawdzany na skrypcie `tests/fixtures/mock-cli.ts`.
