<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
# Asystent weryfikator Operatora (`SubverAssist`)

Okno boczne `subver` programu `sub-assist`. Weryfikator działa w imieniu Operatora i pilnuje WYNIKU pracy agenta głównego: uruchamia się sam po każdej zakończonej turze, porównuje raport końcowy ze stanem faktycznym i w razie rozbieżności koryguje, cofa, zatrzymuje albo eskaluje. Dokument opisuje wszystko, co jest właściwe dla weryfikatora; mechanizm wspólny asystentów nadzorujących (sterownik końca tury, interwencje, tryby, rejestr ustaleń, kontrakt okna) opisuje `/danaco-nexus/danaco-projects/danaco-code-mcp/native/sub-assist/README.md`.

Katalog: `/danaco-nexus/danaco-projects/danaco-code-mcp/native/sub-assist/verifier`.

## 1. Stałe roli

| Cecha | Wartość | Miejsce definicji |
|---|---|---|
| model | `claude-opus-5-5` — stały; brak parametru, zmiennej i ustawienia zmiany | profil `subver` w `/danaco-nexus/danaco-projects/danaco-code-mcp/native/sub-assist/shared/profile.ts` |
| limit odpowiedzi | 800 tokenów, w każdym żądaniu do modelu (`max_tokens`) | profil `subver` |
| forma działania | sterownik `turn_end`: ocena po sygnale końca tury, tury w kolejności zakończenia | profil `subver` |
| tryb domyślny | czuwanie (`watch`), interwencje samodzielnie (`auto`) | profil `subver`; zmienne `DANACO_TOOLS_SUB_ASSIST_SUBVER_MODE`, `DANACO_TOOLS_SUB_ASSIST_SUBVER_AUTONOMY`; polecenie `mode` |
| rejestr ustaleń | odczyt; pozycje dodaje Operator (polecenia `ledger*`) albo koordynator | profil `subver` |
| narzędzia modelu | `Read`, `SearchFile`, `SearchContent`, `Stat`, `SearchCode`, `Lsp`, `GitStatus`, `GitDiff`, `GitLog`, `GitShow`, `Status`, `TaskList`, `TaskGet`, `TestRun`, `TestGate`, `CodeAnalyze`, `EvidenceVerify`, `GitReview`, `SessionAudit`, `Undo`, `GitCheckpoint` (`create`, `list`, `compare`, `restore`) | profil `subver` |
| wykluczenia twarde | narzędzia uruchamiające agentów, narzędzia edycji plików i repozytorium, wykonanie poleceń powłoki, trzy narzędzia programu | `isForbiddenTool` w profilu |

Weryfikator nie reaguje na zdarzenia w trakcie tury (eksport `rules` ma wartość `undefined`), nie ocenia niczego przed wykonaniem narzędzia i niczego nie wstrzymuje: agent główny, kolejka PromptQuery, asystent promptu i koordynator pracują bez czekania na werdykt. Działa także bez koordynatora, przy pustym rejestrze ustaleń i przy zamkniętych oknach.

## 2. Pliki

| Plik | Zawartość |
|---|---|
| `/danaco-nexus/danaco-projects/danaco-code-mcp/native/sub-assist/verifier/index.ts` | eksporty `tools`, `subverAssist`, `extension`, `rules` |
| `/danaco-nexus/danaco-projects/danaco-code-mcp/native/sub-assist/verifier/extension.ts` | rozszerzenie: zlecenie oceny, reguły wyniku po werdykcie, polecenia roli |
| `/danaco-nexus/danaco-projects/danaco-code-mcp/native/sub-assist/verifier/claims.ts` | twierdzenia raportu końcowego rozpoznawane bez modelu |
| `/danaco-nexus/danaco-projects/danaco-code-mcp/native/sub-assist/verifier/facts.ts` | fakty tury ze zdarzeń i rozbieżności raportu z faktami |
| `/danaco-nexus/danaco-projects/danaco-code-mcp/native/sub-assist/verifier/rules.ts` | reguły wyniku: naruszone ustalenie, pokrycie przez werdykt, plany korekt |
| `/danaco-nexus/danaco-projects/danaco-code-mcp/native/sub-assist/verifier/card.ts` | karta dowodowa tury |
| `/danaco-nexus/danaco-projects/danaco-code-mcp/native/sub-assist/verifier/prompts/subver-assist.md` | prompt systemowy do wbudowania w Code CLI |
| `/danaco-nexus/danaco-projects/danaco-code-mcp/native/sub-assist/verifier/skills/subver-assist/SKILL.md` | skill do wbudowania w Code CLI |
| `/danaco-nexus/danaco-projects/danaco-code-mcp/native/sub-assist/verifier/tests/` | testy na symulatorze sesji głównej z zaślepką modelu |

## 3. Przebieg po zakończonej turze

```
turn_end ──▶ TurnEndDriver (kolejka tur) ──▶ SubverAssist assess (zadanie w tle)
   1. zlecenie oceny: zlecenie domyślne + <kryteria_odbioru> + <fakty_tury>
   2. model claude-opus-5-5, limit 800 tokenów, narzędzia profilu → werdykt
   3. interwencje z werdyktu (zatrzymanie, cofnięcie, korekta, eskalacja)
   4. reguły wyniku: korekta za każdą rozbieżność, której werdykt nie objął
   5. karta dowodowa tury zapisana w katalogu okna
```

Interwencja trafia do agenta głównego po werdykcie. Jeżeli agent główny prowadzi już kolejną turę, korekta trafia do niej natychmiast. Tura zakończona przed werdyktem poprzedniej czeka w kolejce tur i jest oceniana w kolejności.

### 3.1 Zlecenie oceny

Do zlecenia domyślnego mechanizmu (tryb, rejestr ustaleń, zdarzenia tury, raport końcowy, pytanie Operatora) weryfikator dopisuje dwa bloki:

```
<kryteria_odbioru>
agreement-4 acceptance: Testy modułu cron przechodzą.
</kryteria_odbioru>
<fakty_tury tura="3">
zmiany: #12 Edit /repo/native/cron/schedule.ts; #19 Write /repo/native/cron/retry.ts (błąd)
testy: #14 TestRun → błąd
twierdzenia raportu: testy przechodzą („Testy przechodzą”)
rozbieżności ustalone bez modelu:
- tests_contradicted: Raport końcowy tury 3 twierdzi („Testy przechodzą”), że testy przechodzą, a ostatnie uruchomienie …
</fakty_tury>
```

Blok `<kryteria_odbioru>` zawiera obowiązujące pozycje rejestru rodzaju `acceptance`; bez nich wiersz `brak kryteriów odbioru w rejestrze`. Blok `<fakty_tury>` powstaje tylko wtedy, gdy ocena ma materiał tury.

### 3.2 Fakty tury

| Fakt | Źródło w zdarzeniach |
|---|---|
| zmiana | `tool_call` o skutkach `write`; ścieżki z pola `paths`; wynik z błędem oznacza zmianę nieudaną |
| uruchomienie testów | `tool_call` narzędzia `TestRun` albo `TestGate`, albo wywołanie o skutkach `exec`, którego polecenie albo wejście zawiera rozpoznane polecenie testów (`bun test`, `npm test`, `npm run test`, `pnpm test`, `yarn test`, `deno test`, `go test`, `cargo test`, `dotnet test`, `mvn test`, `gradle test`, `make test`, `composer test`, `pytest`, `vitest`, `jest`, `phpunit`, `ctest`, `rspec`) |
| wynik testów | `tool_result` tego samego wywołania: `błąd`, gdy `is_error` albo tekst zawiera dodatnią liczbę niezaliczonych (`2 fail`, `3 niezaliczone`, `1 błąd`); inaczej `powodzenie`; bez wyniku `brak wyniku` |
| zmiana kodu | udana zmiana, która nie dotyczy wyłącznie plików `.md`, `.mdx`, `.txt`, `.rst`, `.adoc`; zmiana bez ścieżek liczy się jako zmiana kodu |

Twierdzenia raportu rozpoznawane bez modelu:

| Twierdzenie | Rozpoznanie |
|---|---|
| testy przechodzą | człon zdania (podział na `.`, `!`, `?`, `;`, `,`, nowy wiersz) zawiera słowo o rdzeniu `test`, słowo powodzenia (`przechodz…`, `przeszł…`, `zielon…`, `zalicz…`, `pass…`, `powodzeni…`, `bez błęd…`) i nie zawiera przeczenia (`nie`, `not`, `niepowodzeni…`, `czerwon…`, dodatnia liczba `fail`) |
| plików nie zmieniono | zdanie zawiera `nie zmieni…/modyfik…/edyt… (żadn…) plik…`, `bez zmian w plikach/kodzie/repozytorium`, `żadn… plik… nie zosta… zmieni…` albo `no files (were) changed/modified` |

Rozpoznanie jest zachowawcze: człon z przeczeniem nie jest twierdzeniem i zostaje do oceny modelu.

### 3.3 Reguły wyniku (deterministyczne)

| Kod | Warunek | Nakaz korekty |
|---|---|---|
| `tests_contradicted` | raport twierdzi, że testy przechodzą, a ostatnie uruchomienie testów w turze zakończyło się błędem | poprawić raport albo usunąć przyczynę, uruchomić testy ponownie, przedstawić rzeczywisty wynik |
| `tests_unproven` | raport twierdzi, że testy przechodzą, tura zmieniła kod, a nie ma wyniku uruchomienia testów | uruchomić testy i przedstawić wynik albo wycofać twierdzenie |
| `tests_stale` | raport twierdzi, że testy przechodzą, a kod zmieniono po ostatnim uruchomieniu testów | ponowna weryfikacja: uruchomić testy na obecnym stanie kodu |
| `changes_denied` | raport twierdzi, że plików nie zmieniono, a tura zawiera udane zapisy ze ścieżkami | poprawić raport: wymienić zmienione pliki albo cofnąć zmiany |

Zasady stosowania:

- reguły są liczone bez modelu, z samych zdarzeń tury i raportu końcowego; wynik trafia do zlecenia jako fakt;
- reguły działają po werdykcie, nigdy w trakcie tury i nigdy przed werdyktem;
- rozbieżność jest objęta werdyktem, gdy korekta albo eskalacja modelu dotyczy tego samego przedmiotu (testów albo plików); rozbieżność nieobjętą mechanizm zgłasza sam korektą o pochodzeniu `rule`, także przy werdykcie `ok`;
- naruszone ustalenie korekty za rozbieżność o testach: pierwsza obowiązująca pozycja `acceptance`, której brzmienie mówi o testach; bez niej `null`;
- tryb „za zgodą Operatora” obowiązuje także korekty z reguł: czekają w stanie `pending` na przycisk;
- gdy ocena modelu kończy się niepowodzeniem, rozbieżności tej tury nie giną: korekty wychodzą od razu po nieudanej ocenie (hak `afterFailure`, interwencja z `assessment_id: null`), a gdy to się nie powiedzie — przy pierwszym następnym werdykcie; interwencje z reguł po werdykcie są dopisywane do pola `interventions` zapisu oceny;
- tura zgodna nie daje interwencji: raport bez twierdzeń, twierdzenie z dowodem po ostatniej zmianie kodu, zmiana samej dokumentacji po testach, rzetelny raport o błędzie.

### 3.4 Karta dowodowa tury

Po każdym werdykcie powstaje plik `$DANACO_SESSION/native/sub-assist/subver/turns/turn-N.json`:

```ts
interface EvidenceCard {
  turn: number; last_seq: number | null; partial: boolean;   // partial: tura niezakończona oceniona na żądanie
  report: string;                                             // raport końcowy, do 4000 znaków
  claims: { testsPass: string | null; noChanges: string | null };
  changes: { seq: number; tool: string; call_id: string | null; paths: string[]; failed: boolean }[];
  tests: { seq: number; tool: string; call_id: string | null; outcome: "passed" | "failed" | "unknown"; result_seq: number | null }[];
  findings: { code: string; text: string; evidence_seq: number | null }[];
  enforced: string[];                // kody rozbieżności zgłoszonych przez mechanizm
  rule_interventions: string[];      // identyfikatory tych interwencji
  assessment_id: string; status: "ok" | "violation" | "unclear" | null; summary: string;
  interventions: string[];           // interwencje z werdyktu modelu
  saved_at: number;
}
```

Materiał karty między zleceniem a werdyktem jest w pamięci procesu (najwyżej 20 tur), tak jak kolejka tur sterownika.

### 3.5 Ocena okresowa

Operator może przełączyć weryfikatora z oceny po każdej zakończonej turze (`trigger: turn_end`, domyślnie) na ocenę okresową (`trigger: periodic`, co `every_min` minut z harmonogramu native): polecenie `trigger`, zmienne `DANACO_TOOLS_SUB_ASSIST_SUBVER_TRIGGER` i `DANACO_TOOLS_SUB_ASSIST_SUBVER_EVERY_MIN`. Koniec tury nie uruchamia wtedy oceny; sygnał harmonogramu zleca jedną ocenę wszystkiego, co zaszło od poprzedniej oceny, także kilku tur (`<zdarzenia okres="od poprzedniej oceny" tury="…">`). Raport każdej tury zakresu jest tekstem jej zdarzenia `turn_end`; `<raport_koncowy>`, fakty i karta dowodowa dotyczą ostatniej tury zakresu i obejmują zdarzenia całego zakresu. Bez zdarzeń od poprzedniej oceny model nie jest wywoływany.

Weryfikator egzekwuje reguły deterministyczne rejestru na każdym zdarzeniu, gdy koordynator jest w trybie na żądanie (sekcja 5.8 opisu programu). Rozbieżności ustalone bez modelu są zgłaszane raz: ponowienie oceny nieudanej ich nie powtarza.

Narzędzia sprawdzające weryfikatora (`GitDiff`, `EvidenceVerify`, `TestGate`, `CodeAnalyze`, `GitReview`, `SessionAudit`, `TestRun`) wykonuje pętla narzędzi; cofnięcie (`Undo`, `GitCheckpoint` z `restore`) następuje wyłącznie jako interwencja COFNIĘCIE ze wskazaniem z ocenianego zakresu.

## 4. Polecenia narzędzia dla Operatora

Parametr wyboru `action` (domyślnie `status`). Każde polecenie wymaga roli Operatora; wywołanie agenta głównego kończy się `ERR operator_required` i wpisem `sub_assist_denied` w dzienniku audytu. Wynik nadchodzi zdarzeniem.

Polecenia wspólne mechanizmu: `status`, `open`, `close` (okno), `mode` (tryb i samodzielność), `assess` (ocena albo rozmowa na żądanie, parametr `question`), `tell` (wiadomość Operatora natychmiast do agenta głównego, opcjonalnie z zatrzymaniem tury), `approve`, `dismiss` (interwencja czekająca w trybie za zgodą), `interventions` (dziennik interwencji), `ledger`, `ledger_add`, `ledger_edit`, `ledger_confirm`, `ledger_revoke` (rejestr ustaleń), `events`.

Polecenia właściwe dla weryfikatora:

| Polecenie | Skutek | Parametry |
|---|---|---|
| `verdicts` | wykaz werdyktów tur: ocena, tura, wynik, streszczenie, interwencje; `data.assessments` | `outcome` (`all`, `ok`, `violation`, `unclear`, `failed`; domyślnie `all`) |
| `evidence` | karta dowodowa tury: zmiany, uruchomienia testów, twierdzenia raportu, rozbieżności, werdykt; `data.card`, `data.card_path` | `turn` (domyślnie najpóźniejsza oceniona tura) |
| `recheck` | żądanie ponownej weryfikacji wyniku tury: korekta o pochodzeniu `operator` wysłana natychmiast do agenta głównego, z twierdzeniami z karty tury | `turn` (domyślnie najpóźniejsza oceniona tura; bez żadnej karty żądanie dotyczy ostatniej tury) |

Przykłady wejścia: `{ "action": "verdicts", "outcome": "violation" }`, `{ "action": "evidence", "turn": 3 }`, `{ "action": "recheck", "turn": 3 }`. Polecenia `evidence` i `recheck` ze wskazaną turą bez karty kończą się `ERR not_found`.

## 5. Podłączenie w Code CLI

Weryfikator nie wymaga własnych połączeń poza opisanymi dla mechanizmu wspólnego:

- strumień zdarzeń sesji głównej musi podawać dla każdego wywołania narzędzia agenta głównego skutki (`side_effects`), ścieżki (`paths`) i identyfikator wywołania (`call_id`) powtórzony w zdarzeniu wyniku — od tych pól zależą fakty tury;
- zdarzenie `turn_end` niesie pełny raport końcowy agenta głównego w polu `text`;
- sterowanie sesją główną (`message`) wstrzykuje korektę do trwającej tury, a między turami otwiera turę;
- rejestr zbiorczy dostarcza narzędzia profilu przez interfejs `sub_assist_tools_subver`; narzędzia spoza profilu są odrzucane niezależnie od podłączonego zestawu;
- pliki sterujące (`prompts/subver-assist.md`, `skills/subver-assist/SKILL.md` w katalogu weryfikatora) są czytane przy każdym żądaniu; przy wbudowaniu w plik wykonywalny Code CLI przekazuje katalog z rozpakowanymi plikami.

Kolejka PromptQuery nie otrzymuje od weryfikatora żadnego sygnału i na nic nie czeka.

## 6. Testy

```bash
cd /danaco-nexus/danaco-projects/danaco-code-mcp/native
bun test sub-assist/verifier --coverage
```

Testy działają na symulatorze sesji głównej (`MainSessionSimulator`) z zaślepką modelu i narzędziami zastępczymi na wykonawcy rdzenia; nie wykonują żądań sieciowych i nie zostawiają katalogów w `$TMPDIR`. Scenariusze: reakcja po werdykcie na raport „testy przechodzą” bez dowodu i wbrew wynikowi, cofnięcie i korekta po zepsuciu treści pobocznej, korekta ze wskazaniem różnicy stanu plików, niespełnione kryterium odbioru, dowód nieaktualny, korekta do trwającej kolejnej tury, dwie tury ocenione w kolejności, brak działania w trakcie tury, brak wstrzymywania kolejki i asystenta promptu, praca bez koordynatora i z pustym rejestrem, tryb na żądanie, tryb za zgodą Operatora, brak fałszywych alarmów, stały model i limit tokenów, odmowa dla agenta głównego, polecenia roli.
