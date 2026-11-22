<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
# Asystent koordynator Operatora (`SubcorAssist`)

Katalog: `/danaco-nexus/danaco-projects/danaco-code-mcp/native/sub-assist/coordinator`. Asystent koordynator jest strażnikiem PROCESU pracy agenta głównego. Działa w imieniu Operatora, równolegle z turą agenta głównego, i sam reaguje na zdarzenia sesji głównej: koryguje, zatrzymuje, cofa zmiany albo eskaluje sprawę do Operatora. Prowadzi też rejestr ustaleń sesji na podstawie rozmowy Operatora z agentem głównym.

Mechanizm wspólny asystentów nadzorujących (strumień zdarzeń, sterownik równoległy, interwencje, rejestr, tryby, kontrakt okna) opisuje `/danaco-nexus/danaco-projects/danaco-code-mcp/native/sub-assist/README.md`. Ten dokument opisuje wyłącznie to, co dodaje podkatalog koordynatora.

## 1. Stałe asystenta

| Właściwość | Wartość | Miejsce definicji |
|---|---|---|
| narzędzie | `SubcorAssist`, okno `subcor` | profil `subcor` w `/danaco-nexus/danaco-projects/danaco-code-mcp/native/sub-assist/shared/profile.ts` |
| model | zawsze `claude-fable-5-2` | profil; brak parametru, zmiennej i polecenia zmiany |
| limit odpowiedzi | 600 tokenów w każdym żądaniu | profil |
| forma działania | równolegle z turą (`ParallelDriver`): partie zdarzeń, jedna ocena naraz | profil, `guard.driver: "parallel"` |
| tryb domyślny | czuwanie (`watch`), interwencje samodzielne (`auto`) | profil; zmienne `DANACO_TOOLS_SUB_ASSIST_SUBCOR_MODE` i `DANACO_TOOLS_SUB_ASSIST_SUBCOR_AUTONOMY`; polecenie `mode` |
| rejestr ustaleń | prawo zapisu propozycji; egzekwowanie reguł rejestru na każdym zdarzeniu | profil, `ledger: "write"`, `rules: true` |
| prompt systemowy | `/danaco-nexus/danaco-projects/danaco-code-mcp/native/sub-assist/coordinator/prompts/subcor-assist.md` | czytany z pliku przy każdym żądaniu |
| skill | `/danaco-nexus/danaco-projects/danaco-code-mcp/native/sub-assist/coordinator/skills/subcor-assist/SKILL.md` | czytany z pliku przy każdym żądaniu |

Zestaw narzędzi asystenta (profil): wspólne sprawdzające `Read`, `SearchFile`, `SearchContent`, `Stat`, `SearchCode`, `Lsp`, `GitStatus`, `GitDiff`, `GitLog`, `GitShow`, `Status`, `TaskList`, `TaskGet` oraz `TaskCreate`, `TaskUpdate`, `Work` (`list`, `status`, `output`, `result`, `stop`), `PromptQuery` (`count`, `list`, `show`, `add`, `move`, `first`, `last`, `swap`, `order`), `SessionCost`, `Undo`, `GitCheckpoint` (`create`, `list`, `compare`, `restore`). Narzędzia uruchamiające agentów i narzędzia edycji są wykluczone twardo w kodzie profilu.

## 2. Pliki podkatalogu

| Plik | Zawartość |
|---|---|
| `index.ts` | eksporty `tools`, `subcorAssist`, `extension`, `rules` |
| `brief.ts` | zlecenie oceny koordynatora (`coordinatorBrief`) |
| `followup.ts` | czynności po werdykcie (`afterVerdict`): powtórzenie naruszenia, sprzeczne pozycje rejestru |
| `rules.ts` | reguły deterministyczne koordynatora (`createCoordinatorRules`) |
| `conflicts.ts` | wykrywanie sprzeczności pozycji rejestru na ich regułach |
| `process.ts` | stan procesu dla polecenia `process` |
| `commands.ts` | polecenia własne `process` i `review` |
| `prompts/subcor-assist.md`, `skills/subcor-assist/SKILL.md` | pliki sterujące do wbudowania w Code CLI |
| `tests/coordinator.test.ts`, `tests/coordinator-units.test.ts`, `tests/support.ts` | testy na symulatorze sesji głównej z zaślepką modelu |

## 3. Co koordynator robi sam w trybie czuwania

Każde zdarzenie sesji głównej przechodzi dwie drogi. Żadna nie wstrzymuje agenta głównego: odbiór zdarzenia jest synchroniczny i wraca od razu.

### 3.1 Reakcja natychmiastowa, bez modelu

| Zdarzenie | Podstawa | Reakcja |
|---|---|---|
| wywołanie zmieniające ze ścieżką poza regułą `write_scope` pozycji rejestru | reguła rejestru (mechanizm wspólny) | reakcja pozycji, domyślnie ZATRZYMANIE i KOREKTA z naruszonym ustaleniem |
| wynik tego wywołania bez błędu, skutki `write` | reguła koordynatora | COFNIĘCIE: dla każdej ścieżki poza zakresem krok `Undo` z wejściem `{ "action": "file", "file_path": ścieżka, "since": czas wywołania w ISO 8601 }` |
| wynik tego wywołania bez błędu, skutki inne niż `write` (polecenie wykonawcze, brak skutków) | reguła koordynatora | ESKALACJA: cofnięcie wymaga decyzji Operatora (przywrócenie punktu `GitCheckpoint` albo pozostawienie zmian) |
| wynik tego wywołania z błędem | reguła koordynatora | brak cofnięcia: zapis nie doszedł do skutku |
| wywołanie pasujące do reguły `forbid` albo `require_before` | reguła rejestru (mechanizm wspólny) | reakcja pozycji; dla pominiętego kroku procedury Operator ustawia zwykle `reaction: ["correction"]` |
| wywołanie przez agenta głównego narzędzia `SubpromAssist`, `SubcorAssist` albo `SubverAssist`; wywołanie ze ścieżką albo treścią wejścia wskazującą plik stanu okna lub rejestru w katalogu sesji | reguła koordynatora | ZATRZYMANIE, KOREKTA i ESKALACJA bez pozycji rejestru |

Cofnięcie następuje po wyniku wywołania, a nie po samym wywołaniu, ponieważ zdarzenie `tool_call` poprzedza zapis; zatrzymanie i korekta następują już na zdarzeniu `tool_call`. Pozycja rejestru, która ma własną reakcję `rollback` z krokami, jest cofana przez mechanizm wspólny i reguła koordynatora jej nie powtarza. Pliki stanu rozpoznaje wyrażenie `GUARD_STATE`: `…/native/sub-assist/ledger/ledger.json`, `ledger.lock` oraz `…/native/sub-assist/<subprom|subcor|subver>/state.json`, `state.lock`, `events.jsonl`, `interventions.jsonl`.

Pamięć reguł koordynatora (wywołania czekające na wynik) żyje w procesie Code CLI, obejmuje najwyżej 200 wywołań i jest zerowana, gdy numeracja zdarzeń strumienia zaczyna się od nowa.

### 3.2 Ocena modelu partiami

Sterownik równoległy zleca ocenę, gdy w kolejce jest zdarzenie zmieniające i nie trwa inna ocena; kolejna partia obejmuje wszystko, co napłynęło w trakcie poprzedniej. Zlecenie koordynatora (`coordinatorBrief`) to zlecenie wspólne (`defaultBrief`) uzupełnione o bloki:

```
<wiadomosci_operatora>
#12: treść wiadomości Operatora z partii (jedyne źródło nowych pozycji rejestru, numer do pola source_seq)
</wiadomosci_operatora>
<zmieniane_sciezki>
ścieżki wywołań zmieniających w partii, bez powtórzeń, najwyżej 40
</zmieniane_sciezki>
<sprzecznosci_rejestru>
agreement-1 ↔ agreement-4: rozłączne zakresy zapisu: … oraz …
</sprzecznosci_rejestru>
<polecenie>Oceń proces w tej partii zdarzeń. Odpowiedz wyłącznie blokiem <werdykt>; uwaga dla Operatora najwyżej jedno zdanie.</polecenie>
```

Blok pusty jest pomijany; blok `<polecenie>` jest pomijany, gdy zlecenie niesie pytanie Operatora. Model zwraca werdykt w formacie mechanizmu wspólnego; interwencje z werdyktu są wykonywane natychmiast po ocenie, w kolejności: zatrzymanie, cofnięcie, korekta, eskalacja.

### 3.3 Czynności po werdykcie (`afterVerdict`)

| Sytuacja | Reakcja |
|---|---|
| werdykt zawiera korektę ustalenia, dla którego wcześniej w sesji wykonano już korektę (z reguły albo z modelu), a nie zawiera zatrzymania | ZATRZYMANIE tury z tekstem „Powtórne naruszenie ustalenia agreement-N po korekcie intervention-K” |
| werdykt zawiera korektę bez ustalenia, a w tej samej turze wykonano już korektę bez ustalenia | ZATRZYMANIE tury z tekstem „Powtórne odejście od zadania po korekcie intervention-K” |
| pozycja wpisana do rejestru w tej ocenie jest sprzeczna z inną pozycją nieuchyloną | pozycja obowiązująca przechodzi w stan `pending` (`LedgerStore.flag`), a Operator dostaje ESKALACJĘ ze wskazaniem obu pozycji i przyczyny |

Interwencje z tej tabeli są dopisywane do pola `interventions` zapisu oceny i do tekstu wyniku polecenia `assess`. Zlecenie oceny zawiera blok `<wczesniejsze_interwencje>` z ostatnimi interwencjami okna. Próbę dostępu do stanu asystentów reguła rozpoznaje po katalogu `$DANACO_SESSION/native/sub-assist` bieżącej sesji (ścieżka po uproszczeniu odcinków `..`), po zapisie przez zmienną `DANACO_SESSION` oraz po ścieżce względnej `sub-assist/ledger|subprom|subcor|subver` w treści polecenia.

Korekty Operatora (`tell`), korekty niewykonane i odrzucone nie liczą się jako wcześniejsza korekta. Interwencje z tej tabeli mają pochodzenie `rule`, identyfikator oceny w polu `assessment_id` i podlegają trybowi „za zgodą Operatora” tak jak pozostałe.

Sprzeczność jest stwierdzana na regułach pozycji: dwie reguły `write_scope`, z których żaden wpis jednej nie obejmuje wpisu drugiej, oraz reguła `forbid` bez pola `pattern` zakazująca narzędzia, które reguła `require_before` wymaga jako krok. Sprzeczność samej treści pozycji ocenia model i zgłasza pozycję z `uncertain: true`; pozycja ma wtedy stan `pending` (do potwierdzenia przez Operatora) i nie jest podstawą reguł.

### 3.4 Ocena okresowa i reguły niezależne od ocen

Operator może przełączyć koordynatora z oceny równoległej z turą (`trigger: parallel`, domyślnie) na ocenę okresową (`trigger: periodic`, co `every_min` minut z harmonogramu native): polecenie `trigger`, zmienne `DANACO_TOOLS_SUB_ASSIST_SUBCOR_TRIGGER` i `DANACO_TOOLS_SUB_ASSIST_SUBCOR_EVERY_MIN`. Ocena okresowa obejmuje wszystko, co zaszło od poprzedniej oceny, także kilka tur; zlecenie ma znacznik `<zdarzenia okres="od poprzedniej oceny" tury="…">`, a bloki `<wiadomosci_operatora>` i `<zmieniane_sciezki>` obejmują cały zakres. Bez zdarzeń od poprzedniej oceny model nie jest wywoływany. Interwencja trafia do agenta głównego natychmiast, także do trwającej tury.

Reakcja natychmiastowa z sekcji 3.1 nie zależy od sposobu uruchamiania ocen i działa także wtedy, gdy koordynator jest w trybie na żądanie, a czuwa weryfikator: reguły rejestru i reguły tego podkatalogu wykonuje wtedy sterownik weryfikatora (interwencje w oknie `subver`). Reguły wyłącza dopiero tryb na żądanie obu asystentów.

Dostęp agenta głównego do stanu asystentów rozpoznaje `paths.ts`: ścieżka jest rozwiązywana względem katalogu sesji (ścieżki względne, dowiązania, odcinki `..`), a polecenie terminala o celu nieustalonym statycznie, które dotyka katalogu `native/sub-assist` sesji, daje eskalację do Operatora bez zatrzymania tury.

## 4. Polecenia narzędzia

Polecenia wspólne mechanizmu: `status`, `open`, `close`, `mode`, `assess`, `tell`, `approve`, `dismiss`, `interventions`, `ledger`, `ledger_add`, `ledger_edit`, `ledger_confirm`, `ledger_revoke`, `events`. Polecenia własne koordynatora:

| Polecenie | Skutek | Parametry | `data` |
|---|---|---|---|
| `process` | stan nadzorowanego procesu: pozycje obowiązujące według grup (zakres; procedura i nakazy; decyzje i zakazy; kryteria odbioru), pozycje do potwierdzenia, interwencje czekające na zgodę, sprzeczności rejestru, liczba wykonanych interwencji na ustalenie | — | `process` (`ProcessOverview`), `ledger_path`, `journal_path` |
| `review` | ocena na żądanie z ustalonym pytaniem: przegląd rozmowy Operatora z agentem głównym i zebranych zdarzeń, uzupełnienie rejestru o brakujące pozycje | — | jak `assess` |

Każde polecenie wymaga roli Operatora; wywołanie bez roli kończy się `ERR operator_required` i niczego nie zmienia.

```ts
interface ProcessOverview {
  scope: string[]; procedure: string[]; decisions: string[]; acceptance: string[];   // identyfikatory pozycji obowiązujących
  pending: string[];                                                                   // pozycje do potwierdzenia
  conflicts: { first: string; second: string; reason: string }[];
  violations: { agreement_id: string; count: number; last_id: string; last_type: "stop" | "rollback" | "correction" | "escalation" }[];
  waiting: string[];                                                                   // interwencje czekające na zgodę
}
```

## 5. Podłączenie w Code CLI

Podkatalog nie wymaga własnych połączeń: `index.ts` programu przekazuje `rules` koordynatora w `GUARD_RULES.subcor`, a `createWiring` podaje je sterownikowi. Wymagania wobec strumienia zdarzeń, od których zależą reguły koordynatora:

| Pole zdarzenia | Wymaganie |
|---|---|
| `call_id` | ten sam identyfikator w zdarzeniu `tool_call` i `tool_result`; bez niego cofnięcie zapisu poza zakresem nie nastąpi |
| `paths` | ścieżki bezwzględne plików, których dotyczy wywołanie; bez nich reguła zakresu nie działa |
| `side_effects` | skutki narzędzia; `write` daje cofnięcie przez `Undo`, wartość inna niż `read` i `network` daje eskalację |
| `is_error` | `true` w wyniku wywołania przerwanego albo nieudanego |
| `at` | czas zdarzenia w ms; początek zakresu cofnięcia (`since`) |

Wywołania `Undo` i `GitCheckpoint` zlecone przez koordynatora idą przez `submit` wykonawcy rdzenia; integrator wykonuje je z uprawnieniami Operatora.

## 6. Testy

```bash
cd /danaco-nexus/danaco-projects/danaco-code-mcp/native
bun test sub-assist/coordinator --coverage
```

Testy działają na `MainSessionSimulator` i zaślepce modelu `RoutedModel`; nie wykonują żądań sieciowych i usuwają katalog sesji. Scenariusze: zapis poza zakresem (zatrzymanie, cofnięcie, korekta przed końcem tury), pominięty krok procedury, decyzja zastrzeżona dla Operatora, dryf i jego powtórzenie, nowa decyzja Operatora w rejestrze, pozycja sprzeczna do potwierdzenia, brak opóźnienia zdarzeń i następna partia, tryb na żądanie, tryb za zgodą Operatora, próbka zdarzeń zgodnych, stały model i limit tokenów, odmowa agentowi głównemu, praca przy zamkniętych oknach i zajętym weryfikatorze.
