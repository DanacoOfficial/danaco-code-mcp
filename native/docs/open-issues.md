# Sprawy otwarte zgłoszone przez agentów przebiegu budowy

## Stan po etapie poprawek i scaleniu końcowym (19.11.2026)

Sekcje poniżej są zapisem z przebiegu budowy i nie zostały przepisane pozycja po pozycji. Etap poprawek (gałęzie `danacotools-fix-*`) rozstrzygnął sprawy swoich programów; rozstrzygnięcia i pozycje pozostawione są opisane w `PROGRAM.md` i `README.md` każdego programu, a stan ustaleń przeglądu O1–O15 w `review.md`, sekcja 6. Scalenie końcowe zamknęło sprawy sekcji „integration”:

- analizator poleceń warstwy safety jest źródłem wykrywania poleceń czekających w rdzeniu i w strażnicy terminala;
- `startCron` i `stopCron` usunięte (terminy prowadzi rdzeń); przywrócenie pliku stanu `cron` albo `tasks` przez `Undo` zgłasza ciche wywołanie `CronList` albo `TaskList`, które uzgadnia terminy i tablicę zadań;
- interfejs `agents.subscribe` korzysta z magazynu agentów, centrala zmian stanu w procesie została usunięta; `tasks.update` ma jedną postać;
- strażnica poleceń `ProgramsRun` ocenia także ścieżki chronione;
- `ToolResult.view` jest przenoszone do zdarzenia `result`; strażnica ścieżek rozwija przedrostek `$DANACO_SESSION`;
- prawa nowego pliku z `Write mode_octal` trafiają do transakcji (`FileEdit.mode`);
- programy `prompt-query` i `prompt-assist` są w rejestrze zbiorczym, z rolą Operatora rdzenia, ochroną stanu i odmową poleceń konsolowych w strażnicy terminala oraz w `CronCreate`, `TestRun` i `EvidenceRecord` (`reviewByTerminal` rdzenia).

Pozostają otwarte: `guardOverwrites` nieużywane przez terminal (O2), `agents.describe` o dwóch postaciach i podwójna deklaracja `AgentsPort` (O11), odtworzenie `benchmark.md` i `benchmark.json`, przebieg z rzeczywistym Code CLI, klientem okienkowym i maszynami (O10) oraz decyzje Operatora (O14).

Stan po rundzie 3 weryfikacji niezależnej opisuje `review.md`, sekcja 9. Otwarte po tej rundzie: procesy odłączone bez znacznika zadania (wymaga środka systemowego po stronie Code CLI), rozmiar definicji narzędzi względem MCP (decyzja Operatora) oraz nieodtworzone niepowodzenie testu trwałej sesji PowerShell.

## core

- Hook zapisu środowiska (narzędzia Write i Edit) dopisuje na początku każdego pliku wiersz '// Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official', czyli przed wymaganym nagłówkiem. W plikach rdzenia usunąłem ten wiersz przed rewizją, bo wymaganie Operatora mówi o nagłówku od pierwszego znaku. Każdy kolejny agent musi zrobić to samo przed rewizją; kontrola nagłówków (bun core/scripts/check.ts headers) wykrywa ten wiersz jako naruszenie.
- Hook zapisu blokuje pliki, w których komentarze przekraczają 20% znaków (od 600 znaków); sam trzywierszowy nagłówek liczy się jako około 150 znaków, więc małe pliki kodu (600-750 znaków) nie mogą mieć żadnych innych komentarzy.
- Poza przydzielonymi ścieżkami dodałem trzy pliki szkieletu w native/: .gitignore (node_modules, coverage), bunfig.toml (ustawienia bun test) i bun.lock (typy Bun i TypeScript do kontroli typów). Bez nich tsc --noEmit nie działa. Każdy worktree wymaga 'bun install --frozen-lockfile' w native/ po wczytaniu /etc/profile.d/51-danaco-cache.sh.
- native/index.ts nie istnieje (składa go integrator). Skrypt kontroli nie zależy od niego: odnajduje narzędzia po eksporcie 'tools' z index.ts katalogów pod native/ (poza core i katalogami tests). Na tę chwilę kontrola zgłasza 0 narzędzi w 0 programach.
- Kontrola nagłówków traktuje pliki .py, .sh, .bash, .zsh, .ps1, .rb, .pl, .lua, .go, .rs w native/ jako naruszenie (nagłówek '//' nie jest w nich komentarzem). Dane testowe w innych językach muszą leżeć w katalogu o nazwie fixtures, który kontrola i tsconfig pomijają.
- Kontrola nazw wymaga opisu (description) każdego parametru najwyższego poziomu i odrzuca człony job, jobs, shell w nazwach parametrów oraz słowa Shell i Job w opisach. Porty z MCP muszą przemianować np. job_id na work_id.
- ToolResult rdzenia ma obowiązkowe pole text i opcjonalne view; w tool.ts repozytorium danaco-code pole view jest obowiązkowe. Przy wbudowaniu w Code CLI potrzebny będzie adapter budujący widok z tekstu oraz adapter emit(notatka) na emit(view).
- Znaczniki maskowania pozostały w brzmieniu z portu TypeScript ('[MASKED: credential value]' itd.), nie są po polsku.
- Strażnica ścieżek i sekretów leży w native/core (zgodnie z zadaniem rdzenia). Jeżeli agent safety zbuduje własną kontrolę ścieżek, integrator powinien usunąć powielenie.
- Parametr wyboru polecenia ma domyślnie nazwę 'action' (jak w MCP Jobs); narzędzie może podać inną przez pole parameter.
- Nie zbudowałem osobnego pliku pomiarowego (benchmarku); rdzeń dostarcza dane pomiarowe (metrics.jsonl, executor.metrics()), a porównanie z MCP należy do agentów programów albo integratora.
- Zdarzenie lost jest doręczane także dla zadań innego, już nieistniejącego procesu tej samej sesji; przy wielu procesach Code CLI w jednej sesji agent może dostać wynik zadania, którego sam nie zlecił.

## analysis

- Strona natywna pomiaru na pełnym rejestrze nie została sprawdzona, bo /danaco-nexus/danaco-projects/danaco-code-mcp/native/index.ts jeszcze nie istnieje; sprawdzono ją na narzędziu wzorcowym rdzenia (native/core/tests/sample-tool.ts) i na serwerze MCP repozytorium.
- Dla integratora (native/index.ts): narzędzie pomiarowe rozpoznaje eksport egzemplarza ToolRegistry, tablicy definicji (tools), zapisu program → tablica definicji albo pojedynczych definicji; opcjonalny eksport services (nazwa → implementacja) jest przekazywany wykonawcy. Inny kształt eksportu wymaga zmiany w native/bench/native-side.ts.
- naming.md ustala nazwy parametrów, których nie było w zadaniu, a które wynikają z zakazu członów job i shell w kontroli rdzenia: job_id → work_id, shell (Bash) → session_name, job (narzędzia Vm) → vm_session, keep_job → keep_work, polecenie shells → sessions, sekcja jobs (Status) → work. To moja propozycja wymagająca potwierdzenia Operatora; autorzy programów terminal, vm, programs i session powinni użyć tych samych nazw.
- naming.md przyjmuje, że 97 narzędzi zachowuje nazwę MCP (w tym 42 narzędzia Vm<Pula><Operacja> i 16 narzędzi Programs<Kategoria>), a jedyną zmianą jest Jobs → Work. Zasada „jedno narzędzie = jedno pojęcie” mogłaby oznaczać złączenie operacji maszyn w polecenia; tej decyzji nie podjąłem, do rozstrzygnięcia przez Operatora.
- Nazwy poleceń dwukrokowych plan i apply oraz nazwy usług context.service w parity.md (lsp, git, tasks, agents, verify, terminal, programs) są propozycją; wiążące będą nazwy z native/safety/README.md i z README programów udostępniających.
- Parametr owner narzędzi TaskCreate, TaskList i TaskUpdate jest w parity.md przeniesiony ze schematu MCP bez zmiany; słownik Danaco zabrania tego słowa w tekstach, więc nazwa natywna wymaga decyzji Operatora.
- Brak portu TypeScript narzędzi programu programs: w /danaco-nexus/danaco-projects/danaco-code/src/programs jest tylko klient serwera MCP (347 wierszy); 20 narzędzi trzeba zbudować od zera na podstawie programs/danaco_programs/server.py.
- Porty TypeScript mają parametry blokującego oczekiwania wait_s (shell/jobs.ts, monitor.ts, agents/result.ts, agents/list.ts, vm/operations.ts, vm/studio.ts) i model pierwszego planu 3 s; przy przenoszeniu do native/ trzeba je usunąć.
- Hook zapisu środowiska dopisuje wiersz „// Danaco Agent […]” przed nagłówkiem plików .ts (w skrypcie przed wierszem #!, co daje błąd TS18026), komentarz HTML na początku plików .md oraz klucz _danaco w plikach .json; usunąłem je przed rewizją. Każdy autor musi zrobić to samo; kontrola nagłówków rdzenia wykrywa tylko przypadek .ts.
- Hook zapisu blokuje pliki kodu z udziałem komentarzy powyżej 20% znaków; wiersz dopisany przez hook i trzywierszowy nagłówek wliczają się do progu, więc krótkie pliki (np. same typy) prawie nie mogą mieć komentarzy.
- Czas pojedynczego wywołania MCP to 1–10 ms, więc dwukrotne przyspieszenie nie wyniknie z samej zamiany języka; w parity.md wskazałem jako źródła przewagi brak procesu pośredniego, pamięć podręczną sesji i łączenie kroków w jedno wywołanie.
- Raport pomiaru nie jest w repozytorium: domyślny katalog native/bench/reports jest wyłączony z kontroli wersji (native/bench/.gitignore); raport do rewizji wymaga opcji --out.
- Rewizje scalające w danacotools-integration (1a6c7e5, 1023358) nie mają stopki Signed-off-by ani Co-Authored-By, bo zadane polecenie merge ich nie dodaje.
- Repozytorium /danaco-nexus/danaco-projects/danaco-code ma niezapisane zmiany (README.md, docs/cache/README.md, src/auth/endpoints.ts), których nie wprowadziłem; niczego w nim nie zmieniałem.

## safety

- Brak pomiaru szybkości względem MCP: w MCP nie ma osobnego narzędzia cofania, więc nie istnieje odpowiednik do porównania. Zmierzono wyłącznie czasy własne biblioteki na tekście 8001 wierszy (347 670 znaków): scanRegions 12,4 ms, outline 15,3 ms, analyzeImpact 29,0 ms, unifiedDiff 0,9 ms, replaceTolerant 2,8 ms.
- Złożoność cyklomatyczna funkcji nie została sprawdzona programem; funkcje dzielono według oceny własnej (limit 15 niepotwierdzony pomiarem).
- Granice elementów w językach z klamrami są wyznaczane heurystycznie (bez parsera języka). Znane ograniczenia: dekorator wielowierszowy nie jest dołączany do elementu, typ zwracany będący literałem obiektowym myli początek bloku, pola struktury Rust oddzielone przecinkami nie są elementami, deklaracja C z typem w osobnym wierszu zaczyna się od wiersza z nazwą.
- Parsery Bun.TOML i Bun.YAML nie podają pozycji błędu; wiersz jest przybliżany najdłuższym poprawnym początkiem treści (najwyżej 300 prób), kolumna ma wartość 1.
- Polecenie wymuszone (force) nie przywraca katalogu z kosza na zajętą ścieżkę: zwraca ERR conflict i wymaga wcześniejszego zwolnienia ścieżki.
- Ścieżka przenoszenia między systemami plików (EXDEV: kopia i usunięcie źródła) nie ma testu, bo katalog sesji i pliki testowe leżą na jednym systemie plików.
- Wspólny słownik sesji zakazuje słowa „zone” w nazwach i tekstach; strefy składni noszą w API nazwę region (scanRegions, regionAt, pola region i regions). Agenci korzystający z biblioteki muszą użyć tych nazw.
- Hook zapisu dopisuje przed nagłówkiem wiersz „// Danaco Agent […]”; w plikach native/safety został usunięty przed rewizją, kontrola nagłówków rdzenia przechodzi.
- Do integratora: native/index.ts powinien dołączyć eksport tools z native/safety/index.ts (program safety, narzędzie Undo). Narzędzia Edit, Write, NotebookEdit, Delete, CodeRename i strażnice Bash oraz PowerShell muszą same wywołać context.guard.check przed przekazaniem ścieżki do biblioteki i zadeklarować parametr intended.
- Rewizja scalająca b0a0bdc nie ma stopki Signed-off-by ani Co-Authored-By, ponieważ powstała dokładnie poleceniem scalenia z zadania.

## cron

- Integrator (native/index.ts): program cron wymaga interfejsu `executor` w `services` wykonawcy: `{ submit: (nazwa, wejście) => executor.submit(nazwa, wejście) }` (typ `CronHost` z native/cron/index.ts). Bez niego CronCreate zwraca `ERR service_missing`, a CronList i CronDelete działają.
- Integrator: po starcie Code CLI należy wywołać `startCron({ sessionDir, clock, env, host, work })`, a przy zamknięciu `stopCron()` (eksporty native/cron/index.ts). Bez `startCron` zadania zapisane w katalogu sesji są podejmowane dopiero przy pierwszym wywołaniu dowolnego narzędzia Cron*.
- Rdzeń (native/core): brak wyciszenia doręczenia. Uruchomienie z deliver=none, deliver=error (sukces) i deliver=change (bez zmian) nadal daje zdarzenie result z jednym wierszem stanu; pełne pominięcie zdarzenia wymagałoby pola w ToolResult (np. `silent`).
- Rdzeń: narzędzie nie ma kanału zdarzeń poza własnym wynikiem, dlatego uruchomienie terminowe jest wywołaniem `CronCreate` z `action=run`; w rejestrze zadań i pomiarach widnieje pod nazwą CronCreate.
- Zadanie przywrócone przez Undo harmonogram podejmuje przy najbliższym wywołaniu narzędzia Cron* albo najbliższym terminie innego zadania (safety nie zgłasza programom przywrócenia pliku).
- Uruchomienia terminowe nie proszą ponownie o zgodę Code CLI (zgoda jest pobierana raz, przy CronCreate z confirm_command=true) — zachowanie zgodne z MCP, do potwierdzenia przez Operatora.
- Kontrola typów i testy uruchomione wyłącznie dla stanu gałęzi danacotools-integration z rdzeniem i safety (tsc bez błędów); w worktree wykonano `bun install --frozen-lockfile` (katalog node_modules jest ignorowany przez git).

## agents

- Różnica względem MCP: wiadomość AgentSend bez interrupt trafia do pracującego agenta po zakończeniu bieżącej tury, a nie między krokami tej tury. Przyczyna: SpawnRequest rdzenia (native/core/contract.ts, native/core/process.ts) przyjmuje stdin wyłącznie jednorazowo. Doręczanie między krokami wymaga w rdzeniu strumieniowego wejścia procesu.
- Zadania AgentStart i AgentSend zajmują miejsce w limicie równoległości rdzenia (WORK_PARALLEL=8) przez całą turę agenta; przy domyślnych 5 agentach zostają 3 miejsca dla pozostałych narzędzi. Do decyzji integratora albo autora rdzenia: wyższy limit lub wyłączenie tych narzędzi z limitu wspólnego.
- Flagi Code CLI nie zostały sprawdzone na prawdziwym programie danaco-code: testy używają mocka (native/agents/tests/fixtures/fake-cli.ts). Domyślnie przekazywane są -p --output-format stream-json --verbose, --session-id albo --resume, --model i --max-turns; flaga wysiłku jest domyślnie pusta (effort jest wtedy tylko zapisywany we wpisie). Port TypeScript w danaco-code nie przekazywał modelu ani limitu tur wcale.
- Typ agenta i write_scope są egzekwowane wyłącznie treścią zadania i zmiennymi DANACO_AGENT_TYPE, DANACO_AGENT_WRITE_SCOPE; twarde ograniczenie zapisu wymaga obsługi tych zmiennych po stronie Code CLI.
- Rdzeń nie przekazuje procesom zmiennych z poświadczeniami; jeżeli Code CLI agenta potrzebuje takiej zmiennej, Operator musi ją wymienić w DANACO_TOOLS_AGENTS_PASS_ENV.
- Integrator: podłączyć usługę agents (eksport agentsService z native/agents/index.ts) oraz usługi tasks i git. Oczekiwane interfejsy (native/agents/common.ts): tasks.update({ taskId, owner, status }) i git.checkpoint({ directory, label }) zwracające { id }; nazwy metod programów tasks i git mogą wymagać adaptera. Bez usług narzędzia działają i dopisują jednowierszową notę.
- Pole owner w interfejsie TasksService zachowuje nazwę parametru MCP TaskUpdate, choć słowo jest na liście określeń zabronionych w sesji; zmiana nazwy zależy od programu tasks.
- Limit łączny agentów (TOTAL_LIMIT) liczy agentów sesji, nie serwera jak w MCP (magazyn leży w katalogu sesji).
- Agent pracujący pod innym żywym procesem Code CLI tej samej sesji odrzuca AgentSend kodem busy (kolejka tur działa w obrębie jednego procesu).
- Hook zapisu dopisuje wiersz „// Danaco Agent […]” przed nagłówkiem przy każdym Write i Edit pliku .ts; przed rewizją został usunięty ze wszystkich plików native/agents, kontrola nagłówków przechodzi.
- Rewizja nie obejmuje native/agents/orchestration ani native/agents/review; rejestr native/index.ts składa integrator.

## new-session

- Integrator: dołączyć tablicę tools z native/session/operator/index.ts do rejestru programu session (native/session/index.ts i native/index.ts jeszcze nie importują tego katalogu).
- Integrator: podłączyć usługę usage (interfejs UsageSource, metoda records()) z księgi zużycia Code CLI. Pomiary rdzenia (metrics.jsonl) nie zawierają tokenów, modelu ani agenta, więc bez tej usługi i bez pliku $DANACO_SESSION/native/session/usage.jsonl SessionCost podaje tylko szacunek kosztu narzędzi i komunikat o braku danych zużycia.
- Integrator: podłączyć usługę tools (interfejs ToolCatalog: describe(nazwa, wejście) zwraca skutek uboczny i naruszenia schematu z ToolRegistry i validateCall). Bez niej SessionPolicy korzysta z wbudowanego wykazu nazw narzędzi, który jest moim przybliżeniem skutków ubocznych, a nie danymi z rejestru.
- Integrator: podłączyć usługi hooks (HookPreview) i permissions (PermissionPreview). Usługa permissions musi być podglądem bez pytania Operatora i bez zapisu zgody; SessionPolicy celowo nie wywołuje context.permission. Bez tych usług obie warstwy są oznaczone jako nieocenione, a ocena jako częściowa.
- Integrator i autor narzędzia Status: funkcja sessionBudget(context) z native/session/operator/index.ts zwraca stan budżetu sesji dla sekcji budżetu wymienionej w native/docs/parity.md; połączenie nie jest wykonane.
- Rdzeń (native/core): kontekst narzędzia nie udostępnia korzeni chronionych strażnicy ani funkcji skrótu łańcucha audytu. Polecenie rules opisuje listę chronioną tekstem stałym, a native/session/operator/chain.ts powtarza regułę skrótu z native/core/audit.ts; zmiana reguły w rdzeniu wymaga zmiany w obu miejscach (test porównuje wynik z verifyAudit tylko na poprawnym dzienniku).
- Ograniczenie SessionAudit: kotwica leży w katalogu sesji, więc jej usunięcie przywraca stan bez kotwicy; trwałą ochronę daje dopiero kopia skrótu poza sesją.
- Ograniczenie SessionPolicy: dla narzędzi wykonujących polecenia przy ustawionym write_scope zapis jest przewidywany tylko dla celów wykrytych wzorcami native/safety; pozostałe skutki są zgłaszane jako nieocenione. Cele ze znakami wzorców nazw i zmiennymi są pomijane.
- Koszt narzędzia w SessionCost jest szacunkiem jednokrotnego wczytania wyniku do kontekstu (znaki doręczone, domyślnie 4 znaki na token, cena wejścia modelu kontekstu), a nie kosztem rozliczonym.
- Wynik polecenia breakdown (domyślnie 10 wierszy) i extract (domyślnie 20 wierszy) może przekroczyć 1000 znaków; nadmiar ucina rdzeń ze wskazaniem pliku.
- Nie wykonano pomiaru szybkości: narzędzia nie mają odpowiednika MCP do porównania.
- Kontrolę typów uruchomiłem z dowiązaniem native/node_modules do katalogu worktree core, bo worktree nie miał zależności; dowiązanie usunąłem i nie weszło do rewizji.

## session

- Integrator: narzędzia pobierają dane innych programów przez context.service pod nazwami `tasks` (TasksReader: list(), opcjonalnie revision()), `agents` (AgentsReader: list(), opcjonalnie revision()), `verify` (VerifyReader: list()), `git` (GitReader: revisions(sinceMs)), `cost` (CostReader: budget() zwracające {spent, limit, unit}). Typy eksportuje /danaco-nexus/danaco-projects/danaco-code-mcp-worktrees/session/native/session/index.ts. Bez podłączenia sekcje tasks, agents, budget pulpitu oraz dowody i rewizje raportu są pomijane — żaden z tych interfejsów nie został sprawdzony z rzeczywistym programem, wyłącznie z zaślepkami w testach.
- Integrator: `native/session/index.ts` eksportuje tylko Report i Status; dołączenie tablicy `tools` z `native/session/operator` (SessionCost, SessionAudit, SessionPolicy, scalone osobno) oraz adapter interfejsu `cost` na dane SessionCost pozostają do wykonania.
- Scenariusz pomiaru nie został dopisany do `native/bench/scenarios.json` (plik innego autora). Do dopisania: `status-default` (Status bez argumentów), `status-unchanged` (Status z unchanged_since), `report-render` (Report action=render). Porównanie szybkości z MCP nie zostało zmierzone — brak liczb do podania.
- Pole zadania w interfejsie `tasks` nosi nazwę `assignee` (MCP: `owner`), ponieważ słowo `owner` jest zabronione w nazwach; adapter programu tasks musi je przemapować.
- Różnice względem MCP opisane w PROGRAM.md: `activity_lines` domyślnie 3 zamiast 10 (limit 1000 znaków); `format` tylko text i json; brak `save_to` i brak `cursor` w render (pełna treść w pliku); wartość `jobs` parametru sections zastąpiona przez `work`; stany `statuses` zgodności: `limit` oznacza wynik ucięty, `exited` błąd wykonania, `unchanged` nie występuje w dzienniku rdzenia; zmienna `RESULTS_DIR` zastąpiona przez `SESSIONS_DIR`.
- Hook zapisu środowiska dopisuje wiersz `// Danaco Agent […]` przed nagłówkiem plików .ts; został usunięty przed rewizją (kontrola nagłówków rdzenia: 0 naruszeń). W plikach PROGRAM.md i README.md pozostał pierwszy wiersz komentarza HTML hooka, tak jak w manifestach pozostałych programów.
- W $DANACO_SESSION/README.md dopisano wiersz rejestru zmian dla tego zadania (wymóg komunikatu sesji).

## tasks

- Nie wykonano pomiaru porównawczego z serwerem MCP (`native/bench` należy do innego agenta); podane czasy dotyczą wyłącznie strony natywnej, więc dwukrotne przyspieszenie nie jest potwierdzone pomiarem.
- Integrator (`native/index.ts`): dołączyć `tools` z `native/tasks/index.ts` oraz podłączyć usługę `tasks` przez `createTasksService({ session, clock, env })`.
- Usługi `verify` i `agents` nie są jeszcze podłączone; oczekiwane interfejsy to `verify.evidence(taskId) -> { id, claim, passed, fresh, command? }[]` i `agents.describe(przypisanie) -> { id, state, note? } | null` (typy eksportuje `native/tasks/index.ts`). Do czasu podłączenia zamknięcie zadania ze sprawdzalnym `done_when` przechodzi z notą, a `with_evidence` i `with_work` zwracają notę o braku usługi. Programy `verify` i `agents` muszą dostarczyć te metody albo integrator adapter.
- Parametr `owner` zachowano dla zgodności z MCP i `native/docs/parity.md`, choć słownik sesji zabrania słowa „owner” w nazwach; w opisach i wynikach użyto słowa „przypisanie”, a pole rekordu nosi nazwę `assignee`. Ewentualna zmiana nazwy parametru wymaga decyzji Operatora i zmiany listy wyjątków w `native/core/naming.ts` oraz w `native/docs`.
- Odstępstwa od MCP opisane w `native/tasks/PROGRAM.md`: domyślny widok TaskList to `summary` (widok MCP daje `view=list`); usunięto `save_to`; brak kopii zadań poza katalogiem sesji (MCP `NATIVE_SYNC`); tablica wyłącznie w `$DANACO_SESSION/native/tasks/tasks.md`, nie w `$DANACO_SESSION/tasks.md`; `status=deleted` zwraca plan zamiast usuwać od razu.
- Nie przeniesiono zdarzeń podglądu `task` dla panelu Operatora (`preview.emit` w MCP) — rdzeń nie udostępnia takiego kanału; zmiany trafiają do dziennika audytu (`task_create`, `task_delete`, `task_restore`) i do tablicy `tasks.md`.
- `Undo op-N` po usunięciu przywraca cały plik stanu; tablica `tasks.md` odświeża się dopiero przy następnej zmianie zadań. Precyzyjne przywrócenie daje `TaskUpdate action=restore`.
- Złożoność cyklomatyczna funkcji nie została zmierzona narzędziem; funkcje pisano z myślą o limicie 15 i jedną (`run` w `get.ts`) rozbito ręcznie.
- Katalogu `native/tasks/dispatch` nie dotykano; `native/tasks/PROGRAM.md` wymienia go jako podkatalog innego autora z własnym manifestem i licencją.

## programs

- Integrator: podłączyć usługę `programs` w `native/index.ts` (`services: { programs: programsCards }`, eksport z `native/programs/index.ts`); program `terminal` może nią sprawdzać karty w `Bash`.
- Integrator i program `terminal`: `ProgramsRun` oczekuje opcjonalnej usługi `terminal` o interfejsie `CommandReview.review(command, context): string | null` (powód odrzucenia). Interfejs jest moją propozycją, bo program `terminal` jeszcze nie istniał; przy innym kształcie potrzebny jest adapter. Bez usługi działa własna kontrola (polecenia czekające z rdzenia, wzorce poleceń niszczących z `native/safety`).
- Narzędzia kategorii są eksportowane statycznie (16 pozycji z `native/programs/data/categories.json`), aby LICENSE, PROGRAM.md i kontrola nazw były stałe; nowa kategoria w rejestrze katalogu wymaga dopisania do tej tabeli albo wywołania `categoryTools(tabela)` przez integratora.
- `native/programs/data/subcategories.json` jest kopią `programs/danaco_programs/subcategories.json` z MCP; zmiana podkategorii w MCP wymaga ponownego skopiowania albo ustawienia `DANACO_TOOLS_PROGRAMS_SUBCATEGORIES_FILE`.
- Różnice celowe względem MCP: pełne stdout i stderr leżą wyłącznie w plikach sesji (bez `output-stdout.txt` i `output-stderr.txt` w `results_dir`); lokalny katalog roboczy uruchomienia leży w `$DANACO_SESSION/native/programs/run/`, a nie w katalogu wymiany; kopia katalogu w trybie zdalnym leży w obszarze sesji, więc każda sesja zdalna synchronizuje ją od nowa; `results_dir` z zawartością jest odrzucany bez `replace=true`.
- Nie przeniesiono z MCP: odnośników `resource_link`, promptów skilli (`prompts.py`), zdarzeń podglądu i podglądu obrazu wyniku (`RUN_PREVIEW_IMAGES`) — kontrakt rdzenia nie ma dla nich odpowiednika.
- Tryb zdalny (ssh, rsync) sprawdzono wyłącznie na zamiennikach `ssh` i `rsync` tworzonych w testach; nie wykonano próby na rzeczywistym połączeniu z drugiego serwera. Limitu czasu polecenia (`TIMEOUT`) nie obejmuje żaden test, bo najmniejsza wartość `timeout_s` to 10 s.
- Zmiana opisu w nagłówku SKILL.md bez zmiany czasu modyfikacji katalogu `skills` nie odświeża opisu skilla w indeksie do ponownego uruchomienia procesu (etag karty reaguje na zmianę pliku od razu).
- Pomiar szybkości wykonałem doraźnie na funkcjach obsługi MCP i narzędziach natywnych; scenariuszy dla `native/bench` nie dodałem (ścieżka spoza przydziału).
- W worktree użyłem dowiązania `native/node_modules` do katalogu z worktree `core` (bez rewizji, usunięte po pracy); `native/node_modules` nie jest objęte `.gitignore`.

## new-code

- Integrator: native/files/index.ts ma dołączyć eksport tools z native/files/delete/index.ts, a native/lsp/index.ts eksport tools z native/lsp/code/index.ts (nie importowałem kodu innych agentów).
- Integrator / program lsp: CodeRename pobiera context.service("lsp") o typie LanguageService (eksport z native/lsp/code/index.ts): rename({ file, line, column, newName, root, timeoutMs, signal }) → { edits: [{ path, line, column, endLine, endColumn, newText }], server } albo null; opcjonalnie diagnostics({ file, root, timeoutMs }) → [{ line, column, message, severity? }] albo null. Wiersze i kolumny od 1, kolumny w jednostkach UTF-16, ścieżki bezwzględne. native/lsp/api.ts powinien dostarczyć obiekt o tym kształcie; bez niego działa wyłącznie analiza tekstowa.
- Integrator / program files: CodeProfile opcjonalnie pobiera context.service("files") o typie ProjectFilesService: list({ root, limit }) → ścieżki względne albo null. Bez podłączenia używa git ls-files albo przejścia po katalogach. Nazwę usługi "files" przyjąłem sam — należy ją uzgodnić z programem files.
- Ścieżka semantyczna CodeRename jest sprawdzona wyłącznie na zaślepce serwera języka w testach; z prawdziwym serwerem języka nie była uruchamiana, bo interfejs programu lsp jeszcze nie istnieje.
- Strażnice Bash i PowerShell (program terminal) powinny wskazywać Delete przy wzorcach usuwania; to zmiana w cudzych plikach, niewykonana.
- Brak pomiaru bench dla tych narzędzi: nie mają odpowiedników MCP, więc scenariuszy porównawczych w native/bench nie dodałem.
- Ograniczenie Delete: kontrola odwołań obejmuje pierwsze 20 pozycji planu (limit Operatora) i szuka nazwy pliku, nazwy modułu oraz nazwy katalogu w zapisie ścieżki; plików wewnątrz usuwanego katalogu pojedynczo nie sprawdza.
- Ograniczenie CodeRename: przy wielu elementach alarmu wartość intended może przekroczyć limit 1000 znaków wyniku; pełną treść agent odczytuje wtedy z pliku wyniku.
- Ograniczenie CodeProfile: ogniska zmian liczą wszystkie pliki z historii, także pliki blokad i konfiguracji; zmiany niezatwierdzone w pamięci podręcznej odświeżają się dopiero po upływie czasu ważności (600 s) albo poleceniem refresh.
- Hook zapisu zgłaszał ostrzeżenia nieblokujące: ścieżki względne w danych testowych oraz identyfikatory z członem „hotspot” uznane za polskie (HOTSPOT_DAYS, hotspotLines w native/lsp/code/profile.ts). Pozostawiłem bez zmian.
- Dopisałem jeden wiersz do rejestru zmian w README.md katalogu sesji, zgodnie z komunikatem sesji; to jedyny zapis poza przydzielonymi ścieżkami.

## terminal-work

- Integrator (native/index.ts): usługę work trzeba podłączyć wynikiem createWorkHost({ executor, channel, env }) z native/terminal/work/index.ts pod nazwą WORK_SERVICE ('work'); Code CLI powinno wywoływać workHost.submit zamiast executor.submit, inaczej rerun zgłasza rerun_unavailable (brak zapisanego wejścia). Przy zamknięciu sesji: workHost.monitors.close(). Bez usługi nie działają: rerun, pause/resume kolejki, priority, zmiana limits i timers, Monitor subscribe (oddaje wtedy tylko stan bieżący z notą).
- native/core (cudzy plik): WorkRecord nie przechowuje wejścia wywołania ani kodu wyjścia procesu, a ToolContext nie udostępnia submit, configure, prioritize ani kanału doręczeń; obejście to usługa work. Wiersz stanu nie podaje więc kodu wyjścia (MCP go podawał) — potrzebne pole w WorkRecord albo w wyniku spawn.
- native/core: brak timera o okresie dla pojedynczego zadania; pozycja mapy zgodności timer_interval_s (okres jednego zadania) nie jest zrealizowana — polecenie timers zmienia próg i okres globalnie przez executor.configure. Zmiana progu nie dotyczy zadań już przyjętych (rdzeń planuje próg przy przyjęciu).
- native/core: zdarzenia subskrypcji Monitor są typu status (pole id = identyfikator subskrypcji, tool = Monitor); koniec subskrypcji to status ze state=done, a nie drugie zdarzenie result — aby jedno id nie miało dwóch zdarzeń result. Mapa zgodności mówiła o zdarzeniu result subskrypcji; do rozstrzygnięcia przez integratora lub osobny typ zdarzenia w rdzeniu.
- native/terminal (agent Bash/PowerShell): polecenie Work sessions oczekuje usługi 'terminal' z metodą sessions(): { name, pid, cwd, busy, work_id }[]; bez niej zwraca jednowierszową notę. Katalog native/terminal nie ma jeszcze index.ts dołączającego tablicę tools z native/terminal/work/index.ts.
- native/bench/scenarios.json (cudzy plik): nie dopisano scenariuszy pomiaru natywnego Work i Monitor; porównanie czasu z MCP (work-list 1,22 ms) nie zostało zmierzone — brak rejestru zbiorczego native/index.ts. Przewaga szybkości nie jest więc potwierdzona pomiarem.
- Samoczynne usuwanie zakończonych zadań po 2 dobach (MCP) celowo nie istnieje: usunięcie wymaga dwóch kroków. Po purge rdzeń nadal trzyma rekordy w pamięci procesu; narzędzia ukrywają je po braku pliku stanu, ale executor.works() nadal je zwraca.
- Hook zapisu środowiska dopisuje przed nagłówkiem wiersz '// Danaco Agent […]' przy każdym Write i Edit; w rewizji wiersze są usunięte (kontrola nagłówków rdzenia przechodzi), lecz każda późniejsza edycja pliku wymaga ponownego usunięcia.
- Rewizja scalająca 2ce683f powstała poleceniem z zadania bez -s i bez stopki Co-Authored-By; rewizja robocza 90203d9 ma obie.
- Złożoność cyklomatyczna funkcji nie była mierzona narzędziem (tylko ocena przy pisaniu); pokrycie mierzone przez bun test --coverage dla wierszy i funkcji.

## new-agents-review

- Integrator: narzędzia pobierają context.service<AgentsService>("agents") (typy w native/agents/review/services.ts, eksport z index.ts). Program native/agents musi dostarczyć: describe(number) → { number, active, directory, worktree, branch, writeScope }; run(request) → uruchomienie agenta typu weryfikator bez prawa zapisu do końca tury z resultSchema, signal i onProgress, zwrot { number, state, text, result, costUsd }; opcjonalnie handback(number, path).
- Bez interfejsu agents działają tylko: AgentHandback w całości, AgentReview combine/show/list, AgentMerge z parametrem worktree; AgentReview start i AgentMerge z number zwracają ERR service_missing. Przebieg z prawdziwymi agentami nie był testowany — testy używają zaślepki.
- Integrator / native/agents: AgentStart powinien ustawiać w procesie agenta zmienną DANACO_TOOLS_AGENTS_NUMBER oraz przy result_schema wywoływać expectHandback(context, number, schema); wynik do zdarzenia result czytać przez readHandback. Zakłada to wspólny katalog DANACO_SESSION procesu agenta i sesji zlecającej (stan w $DANACO_SESSION/native/agents/handback/agent-N.json) — do potwierdzenia.
- Integrator: native/index.ts musi dołączyć eksport tools z native/agents/review/index.ts (program agents); do cofania scaleń potrzebny jest Undo z native/safety w rejestrze.
- AgentMerge nie tworzy rewizji w drzewie głównym, nie usuwa worktree ani gałęzi agenta; zmiany zostają jako niezatwierdzone pliki. Dowiązania symboliczne i inne pliki niezwykłe są pomijane z przyczyną, zmiany nazw są przenoszone jako usunięcie i dodanie.
- AgentMerge: wymaganie adresowania strukturalnego i analizy wpływu na poziomie elementów (W7.1, W7.3, W7.4) nie ma zastosowania — celem jest plik; alarm obejmuje pliki poza zakresem i nadpisania. Kontrola kompletności obejmuje tylko pliki usuwane (najwyżej 5 nazw na scalenie).
- Brak scenariusza pomiarowego w native/bench: narzędzia nie mają odpowiednika MCP, więc przyspieszenia i oszczędności znaków (W6.2, W6.3) nie zmierzono.
- Złożoność cyklomatyczną funkcji (limit 15) oceniono przeglądem, nie narzędziem pomiarowym.
- native/node_modules utworzono w worktree poleceniem bun install --frozen-lockfile; katalog nie wszedł do rewizji.
- Repozytorium /danaco-nexus/danaco-projects/danaco-code (tylko do odczytu) pokazuje w git status zmiany README.md, docs/cache/README.md i src/auth/endpoints.ts; nie pochodzą z tego zadania — niczego tam nie zapisywałem.

## web

- Nie wykonano pomiaru szybkości względem serwera MCP w Pythonie (brak benchmarku w `native/web`); deklaracja „szybciej” nie jest potwierdzona liczbą — do zmierzenia przez integratora w `native/bench`.
- Parametry wspólne MCP `verbosity`, `fields`, `format` oraz `cursor` (SearchWeb) nie zostały przeniesione: rdzeń ich nie obsługuje, a mapa zgodności wymienia do usunięcia tylko `save_to`; `max_bytes` usunięty, `offset` liczony w znakach (zmiana jednostki względem MCP).
- Kanał podglądu MCP (`preview/events.jsonl`) nie został przeniesiony; dane strukturalne trafiają do pola `data` zdarzenia `result`. Jeżeli Code CLI potrzebuje osobnego kanału podglądu, wymaga to interfejsu w `native/core`.
- `SEARCH_ENABLED=0` nie usuwa SearchWeb z eksportu `tools` (eksport jest statyczny); wywołanie zwraca `ERR disabled`. Usunięcie narzędzia z rejestru przy wyłączeniu musiałby zrobić integrator w `native/index.ts`.
- Dla integratora: `native/index.ts` powinien dołączyć `tools` z `native/web/index.ts` pod programem `web`; narzędzia nie wymagają usług `context.service`.
- Ranking `query` dopasowuje odmiany przez wspólny początek słowa (co najmniej 4 znaki, końcówka do 4 znaków); nie rozpoznaje derywacji typu install/installation.
- `fetch_top` bez akapitu pasującego do zapytania zostawia sam fragment wyszukiwarki (bez treści strony).
- Hook zapisu środowiska dopisuje wiersz `// Danaco Agent […]` przed nagłówkiem przy każdym zapisie; w rewizji został usunięty, ale każda późniejsza edycja plików `native/web/*.ts` narzędziami sesji wymaga ponownego usunięcia przed rewizją.
- Pliki przeniesione z portu (`html.ts`, `renderer.ts`, `content.ts`, `ResultParser` w `search.ts`) nie były osobno mierzone pod kątem złożoności cyklomatycznej do 15.

## lsp

- Integrator: podłączyć `api` z /danaco-nexus/danaco-projects/danaco-code-mcp/native/lsp/index.ts jako `services.lsp` wykonawcy (stała LSP_SERVICE) i wywołać `api.shutdown()` przy zamykaniu Code CLI; narzędzia i interfejs dzielą jedną pulę serwerów tylko wtedy, gdy pochodzą z tego samego eksportu.
- Rdzeń (native/core) nie ma interfejsu procesu długo żyjącego: `context.spawn` kończy proces razem z zadaniem. Serwery języka są uruchamiane bezpośrednio przez node:child_process w /danaco-nexus/danaco-projects/danaco-code-mcp/native/lsp/protocol.ts (środowisko z `childEnvironment` rdzenia). Do rozważenia w rdzeniu: usługa procesów trwałych z rejestrem i zamykaniem w `Executor.shutdown()`.
- Zatrzymanie zadania (context.signal) nie przerywa żądania już wysłanego do serwera języka; żądanie kończy się najpóźniej po timeout_s.
- Host: typescript-language-server nie uruchamia się w projekcie bez zależności typescript ("Could not find a valid TypeScript installation"); narzędzie wraca wtedy do analizy lokalnej. Operator może wskazać tsserver zmienną DANACO_TOOLS_LSP_INIT_TYPESCRIPT (initializationOptions) — nie sprawdzono z rzeczywistą ścieżką.
- Rzeczywiste serwery sprawdzono ręcznie tylko dla pyright-langserver (definition, references, hover, diagnostics, rename, call_hierarchy, document_symbols, workspace/symbol); gopls, rust-analyzer i clangd nie były uruchamiane. Testy automatyczne używają serwera w pamięci i jednego procesu próbnego.
- Nie wykonano pomiaru w native/bench (porównanie czasu i znaków z MCP); zmierzono jedynie ręcznie: pierwsze wywołanie z zimnym pyright 204 ms, kolejne 3–60 ms.
- Format wyniku `markdown` i `compact` oraz `save_to` z MCP nie są obsługiwane (zgodnie z mapą zgodności zostają `text` i `json`); `query` w SearchCode nie jest wymagany w schemacie, bo zastępuje go `queries` — brak obu daje ERR invalid_argument.
- Złożoność cyklomatyczna funkcji nie była mierzona narzędziem (brak linteru w native/); oceniona wyłącznie przeglądem.
- Dopisano wiersz do rejestru zmian w /danaco-nexus/danaco-cache/accounts/danaco-official/sessions/danaco-nexus-server/2026-11-19-936f9451/README.md (wymóg sesji), poza przydzielonymi ścieżkami repozytorium.

## new-agents-flow

- Integrator (native/index.ts): podłączyć usługę `agents` zgodną z typem AgentsPort z /danaco-nexus/danaco-projects/danaco-code-mcp/native/agents/orchestration/ports.ts — start(żądanie) zwracający stan po uruchomieniu bez czekania na koniec tury, get(numer), list() z write_scope, stop(numer, powód), subscribe(słuchacz) zgłaszający każdą zmianę stanu agenta. Korzystają AgentWorkflow, AgentWait i TaskDispatch; bez subskrypcji narzędzia nie mają źródła zdarzeń.
- Integrator: podłączyć usługę `executor` (ExecutorPort: submit(narzędzie, wejście) przekazujące do Executor.submit). AgentWait używa jej do jedynego zdarzenia po rozstrzygnięciu bariery (wywołanie `AgentWait status`); bez niej rejestracja kończy się ERR service_missing.
- Integrator: podłączyć usługę `tasks` zgodną z TasksPort z /danaco-nexus/danaco-projects/danaco-code-mcp/native/tasks/dispatch/ports.ts — ready() (zadania pending bez otwartych blokad z polami write_scope i budget_usd), get(numer), update(numer, {status, owner, note}). Program tasks musi przechowywać write_scope i budget_usd na zadaniu.
- Typy AgentsPort są zadeklarowane dwukrotnie (agents/orchestration/ports.ts i tasks/dispatch/ports.ts), bo programy nie importują się wzajemnie; w tasks/dispatch żądanie ma dodatkowe pole `tasks`. Zmiana interfejsu wymaga zmiany w obu plikach.
- Rdzeń (native/core, cudzy plik): znacznik `control` dotyczy całego narzędzia, nie polecenia. Polecenia status, list i stop narzędzi AgentWorkflow i TaskDispatch stoją w kolejce razem z długim run; gdy limit równoległości jest zajęty, zatrzymanie umożliwia tylko `Work stop work-N`. Potrzebny `control` na poziomie polecenia.
- Rdzeń: brak w ToolContext drogi do zdarzenia po zakończeniu wywołania; dlatego AgentWait korzysta z usługi `executor`. Zdarzenie bariery ma etykietę `AgentWait status`, a nie osobny typ zdarzenia.
- Stan przebiegów działających (kontrolery zatrzymania, uzbrojone bariery) żyje w pamięci procesu. Po ponownym uruchomieniu workflow i przekazanie mają stan interrupted (workflow wznawia `resume`, przekazanie zamyka `stop`); TaskDispatch nie ma polecenia wznowienia.
- Pomiar szybkości i znaków względem MCP (bench) nie został wykonany: MCP nie ma odpowiedników tych trzech narzędzi; zapisane w obu PROGRAM.md.
- Złożoność cyklomatyczna oceniona przeglądem, bez narzędzia pomiarowego (CodeAnalyze jeszcze nie istnieje).
- Temat rewizji ma zakres `native` zamiast nazwy programu: `feat(native): dodaj narzędzia AgentWorkflow, AgentWait i TaskDispatch`.
- Repozytorium /danaco-nexus/danaco-projects/danaco-code ma niezatwierdzone zmiany (README.md, docs/cache/README.md, src/auth/endpoints.ts), których ten agent nie wykonał; nie pisałem w tym repozytorium.

## files-read

- native/bench/scenarios.json (plik wspólny, poza przydziałem): nie dopisano scenariuszy pomiaru dla Read, SearchFile, SearchContent i Stat — do dodania przez integratora; porównanie szybkości z MCP nie zostało wykonane, zmierzono tylko czasy natywne.
- native/index.ts (integrator): native/files/index.ts eksportuje wyłącznie własne narzędzia (Read, SearchFile, SearchContent, Stat); tablice z native/files/write i native/files/delete trzeba dołączyć w rejestrze zbiorczym.
- Narzędzia zapisu (native/files/write, native/files/delete): stan odczytów udostępniają funkcje lastRead, recordRead i readState z native/files/index.ts (plik $DANACO_SESSION/native/files/read-state.json); nie sprawdzono, czy tamte katalogi z nich korzystają.
- Usługa lsp nie jest używana: granice symboli i element obejmujący pochodzą z native/safety (outline); dokładność zależy od rozbioru tej warstwy.
- Read: nagłówek ze skrótem i zakresem jest pierwszym wierszem wyniku, a nie końcowym, jak zapisano w mapie zgodności — wiersz końcowy znikałby po ucięciu do limitu znaków.
- Read: plik ponad READ_MAX_BYTES z selektorem jest nadal wczytywany w całości do pamięci (brak odczytu strumieniowego zakresu).
- Read: obraz ponad READ_IMAGE_MAX_BYTES zwraca sam opis bez skalowania (port TypeScript skalował obraz programem zewnętrznym); formaty WebP nie mają odczytu wymiarów (wynik 0x0).
- SearchContent: rdzeń nie daje uchwytu do przerwania procesu po osiągnięciu limitu wierszy, więc rg działa do końca albo do SEARCH_TIMEOUT_S; treść ponad 50000 wierszy jest liczona bez zachowania. Liczniki na wzorzec (patterns) wyznacza wyrażenie JavaScript, więc wzorzec o składni wyłącznie ripgrep jest w licznikach pomijany.
- SearchFile: z patterns limit działa na każdy wzorzec osobno i nie ma cursor; wykluczenia exclude obsługują podzbiór składni gitignore (bez negacji !).
- Parametr fields działa wyłącznie z postacią json (podanie fields włącza json); wartości format markdown i compact z MCP usunięto zgodnie z mapą zgodności.
- W worktree nie było native/node_modules; do kontroli typów użyto tymczasowego dowiązania do node_modules z worktree core (usunięte po pracy, poza rewizją).
- Hook zapisu środowiska zgłasza ostrzeżenia sciezka-wzgledna dla wzorców glob w testach i opisach (np. **/*.ts); pozostawiono, bo są to wzorce, a nie ścieżki.
- Złożoność cyklomatyczna funkcji nie była mierzona narzędziem; funkcje dzielono ręcznie.

## vm

- `ttl_min` nie zatrzymuje maszyny w chwili upływu limitu: sesję bezczynną zatrzymuje dopiero najbliższe wywołanie dowolnego narzędzia Vm (z pobraniem `get_on_stop`). Zatrzymanie dokładnie o czasie wymaga w `native/core` interfejsu zadania odroczonego uruchamianego poza wywołaniem narzędzia (albo spięcia z programem cron przez integratora).
- Kształty odpowiedzi klienta `danaco-vm` (`strefy`, `stan`, `ui`, `instaluj`, `podglad`) odczytałem z kodu `/danaco-nexus/danaco-services/vm-broker/vm_broker`, ale nie sprawdziłem ich na działającej maszynie — testy używają wyłącznie zaślepki klienta. Do potwierdzenia przy integracji: zajętość w VmCatalog, wiersze Status, pole `pakiet` po Install, format elementów Ui.
- Akcje `drag` i `scroll` istnieją tylko w puli Android (jako gest przesunięcia). Klient VNC (Windows, DesignStudio) nie ma ich odpowiedników, więc schemat tych pul ich nie przyjmuje. `key_combo` jest przekazywane jako `key a+b` — zapis niepotwierdzony na maszynie.
- Install nie odczytuje nazwy pakietu, wersji ani aktywności z pliku APK lokalnie; dane pochodzą z odpowiedzi klienta. Gdy odpowiedź nie zawiera pola `pakiet`, `run=true` wymaga parametru `package`.
- Wykaz niepobranych plików w planie Stop jest niedostępny dla puli Android (plan powstaje z informacją o braku wykazu).
- `since_start` w Logcat porównuje znaczniki czasu dziennika z zegarem serwera; przy rozjechanym zegarze urządzenia filtr będzie niedokładny.
- Odświeżanie kopii katalogu w trybie zdalnym (`rsync`) ma test tylko dla odmowy bramki uprawnień; ścieżka z udanym połączeniem nie była uruchamiana.
- Dla integratora: klient maszyn można podłączyć jako usługę `vm_client` (typ `VmClient` z `native/vm/index.ts`); bez niej narzędzia używają klienta procesowego polecenia `danaco-vm` przez `context.spawn`. Zdarzenia dla panelu maszyn Operatora nie są emitowane osobnym kanałem — stan sesji (`pool`, `vm_session`, `state`) jest w polu `data` wyniku Start, Stop i Status.
- Nie mierzyłem szybkości względem MCP; przyspieszenie wynika z konstrukcji (wysyłka przyrostowa, łączenie wywołań), bez pomiaru porównawczego.
- Rewizje scalające w `danacotools-integration` powstały poleceniem z zadania, więc nie mają stopki Signed-off-by ani Co-Authored-By (rewizje gałęzi `danacotools-vm` je mają).
- Pliki tworzone narzędziami Write i Edit środowiska dostają wiersz `// Danaco Agent […]` przed nagłówkiem; usunąłem go w pięciu plikach testów przed rewizją (kontrola nagłówków przechodzi).

## git

- Integrator: dołączyć `tools` z `/danaco-nexus/danaco-projects/danaco-code-mcp/native/git/index.ts` do `native/index.ts` oraz podłączyć eksport `service` pod nazwą usługi `git` (mapa zgodności przewiduje jej użycie przez programy `agents` i `session`); interfejs `GitService` nie był uzgadniany z autorami tych programów.
- Porównanie szybkości z MCP nie zostało zmierzone (narzędzie pomiarowe `native/bench` leży poza przydzielonymi ścieżkami); twierdzenie o szybkości opiera się wyłącznie na liczbie wywołań git, a testy pokazują czasy rzędu 10–60 ms na scenariusz z kilkoma wywołaniami.
- `GitDiff symbol`: granice elementu są wyznaczane z pliku roboczego (`native/safety` `outline`), więc dla różnic między rewizjami zakres wierszy jest przybliżony; wariant `git log -L` z mapy zgodności nie został zbudowany.
- `GitDiff ignore_moved`: własne wykrywanie bloków (co najmniej 3 wiersze identyczne po obcięciu białych znaków), nie mechanizm git; `word_diff` podaje w sumie liczbę zmienionych segmentów słów, nie wierszy.
- `fields` działa wyłącznie przy `format=json`; `save_to` usunięte zgodnie z mapą zgodności.
- `GitCheckpoint restore` przywraca pliki robocze, indeksu nie zmienia; brak polecenia usuwania punktów kontrolnych (odwołania `refs/danaco/checkpoints/` i `refs/danaco/trash/` narastają).
- `GitStage`: wybór do poziomu fragmentu (hunk), bez wyboru pojedynczych wierszy; brak `stash pop` i `stash drop` (wpis schowka zawsze pozostaje).
- `GitCommit`: znaleziska blokujące samokontroli da się potwierdzić parametrem `intended` (wzorzec alarmu z wymagania 7); blokada bez możliwości potwierdzenia sekretów wymaga ustawienia `DANACO_TOOLS_GIT_REVIEW_STRICT=1` przez Operatora.
- `GitStage` nie odrzuca pracy przy odłączonym HEAD ani w trakcie operacji git (dodanie do indeksu służy rozwiązywaniu konfliktów); odrzuca wyłącznie gałęzie chronione.
- Hook zapisu środowiska dopisuje przed nagłówkiem wiersz `// Danaco Agent […]`; został usunięty ze wszystkich plików przed rewizją, kontrola nagłówków rdzenia przechodzi. Hook zgłasza też ostrzeżenia `sciezka-wzgledna` dla ścieżek względnych repozytorium w danych testowych; pozostawione, bo są to dane wejściowe narzędzi.
- Repozytorium `/danaco-nexus/danaco-projects/danaco-code` ma 96 niezatwierdzonych pozycji w `git status`; nie pochodzą z tej pracy (repozytorium było wyłącznie czytane), stan zastany nie był sprawdzany na początku.

## files-write

- Integrator (native/index.ts): podłączyć usługę `reads` o interfejsie `ReadLedger { seen(ścieżka): sha256 | null; note(ścieżka, sha256): void }` (typ w native/files/write/common.ts). native/files/state.ts udostępnia `lastRead(context, ścieżka)` i `recordRead(context, ścieżka, wpis)` wymagające kontekstu, więc potrzebny jest adapter związany z sesją. Bez usługi wymóg odczytu przed zmianą nie działa (działa tylko `expect_sha256`).
- Integrator: podłączyć usługę `lsp` o interfejsie `DiagnosticsProvider { diagnostics(ścieżka): Promise<SyntaxProblem[]> }`; nazwa i kształt są założeniem tego katalogu, do uzgodnienia z native/lsp. Bez usługi kontrola po zapisie obejmuje samą składnię.
- Integrator: native/files/index.ts nie dołącza eksportu `tools` z native/files/write/index.ts — nie sprawdzałem, czy rejestr zbiorczy widzi Write, Edit, NotebookEdit.
- native/bench/scenarios.json (cudzy plik): brak scenariuszy Edit, Write i NotebookEdit, a tabela 1.4 w native/docs/parity.md nie ma dla nich pomiaru MCP. Wymagania W6.2 i W6.3 (szybciej, taniej w znakach) nie zostały zweryfikowane narzędziem pomiarowym; podane czasy to pomiar własny bez odniesienia do MCP.
- native/safety (cudzy plik): `applyChanges` czyta treść przez `decodeText`, które gubi BOM, i nie przyjmuje praw nowego pliku. Obejście w tym katalogu: dla plików z BOM analiza i kontrola składni na treści bez znacznika, a zapis ze znacznikiem i bez kontroli po zapisie (błąd składni odrzucany przed zapisem; diagnostyka `lsp` dla takich plików pominięta); `mode_octal` ustawiane przez chmod po transakcji, poza dziennikiem operacji.
- `DANACO_TOOLS_FILES_WRITE_SCOPE` działa tylko wtedy, gdy bramka `context.permission` Code CLI odmawia prośbom z `outside_scope=true`; domyślna bramka wykonawcy odpowiada `allow`, więc bez tej obsługi ustawienie nie blokuje zapisu.
- Odstępstwa od MCP wprowadzone celowo, opisane w native/files/write/PROGRAM.md, do potwierdzenia: NotebookEdit `replace` nie czyści wyjść (czyści `reset_outputs=true`); identyfikatory komórek nadaje tylko `normalize` i nowa komórka; `view` domyślnie outline; `whitespace` domyślnie normalize; `validate` domyślnie reject; `skip_if_identical=false` nie wymusza ponownego zapisu identycznej treści (magazyn operacji pomija brak różnic).
- Usunięcie całego elementu (`target` z pustym `new_string`) działa wyłącznie przez `plan`/`apply`; w poleceniu `edit` zwraca ERR two_step_required. Zwykłe usunięcie fragmentu (`old_string` z pustym `new_string`, `line_range`) pozostaje jednokrokowe.
- Wsad `files` w Write jest jednokrokowy (transakcja bez planu) — uznałem go za zapis jawnie wskazanych plików, nie za operację masową; do decyzji, czy ma wymagać podglądu.
- Złożoność cyklomatyczna sprawdzona tylko przybliżonym licznikiem własnym (najwyższa wartość 14), nie narzędziem lintującym. Zatrzymanie przez `context.signal` w wyliczaniu planu nie ma testu.
- Zainstalowałem zależności deweloperskie poleceniem `bun install --frozen-lockfile` w worktree (katalog native/node_modules, ignorowany przez git) — poza przydzielonymi ścieżkami, bez zmian w plikach śledzonych.

## new-verify

- Integrator: podłączyć w native/index.ts usługę `verify` — obiekt `verifyService` eksportowany z native/verify/index.ts (metody taskEvidence, doneWhen, lastTestRun, lastGate, lastAnalysis; pierwszy argument to ToolContext). Korzystają z niej programy tasks i session.
- Integrator: podłączyć usługę `tasks` z metodą get(taskId) zwracającą { id, subject?, status?, done_when? } albo undefined (typ TasksApi w native/verify/evidencetools.ts). Bez niej EvidenceVerify działa, ale kryteria trzeba podać parametrem done_when (wynik zawiera notę).
- Usługi `lsp` i `git` nie są używane: kontrola typów idzie przez tsc i mypy, a odcisk kodu przez bezpośrednie wywołania git w context.spawn. Zestawienie w native/docs/parity.md (sekcja 14) wymienia verify jako korzystający z obu — do decyzji, czy to uzupełnić.
- Decyzja Operatora: polityka mówi tylko „podatności zależności”; przyjąłem próg wagi `high` (DANACO_TOOLS_VERIFY_VULNERABILITY_LEVEL), a podatność o nieznanej wadze (pip-audit, govulncheck, cargo audit) liczę jako przekroczenie.
- Decyzja Operatora: próg 90% dla ścieżek krytycznych liczę łącznie dla plików pasujących do wzorców (DANACO_TOOLS_VERIFY_CRITICAL_PATHS i parametr critical), nie osobno dla każdego pliku; bez wzorców kontrola jest tylko odnotowana w uwadze.
- Decyzja Operatora: punkt odniesienia regresji pokrycia to najwyższe pokrycie wcześniejszych bramek projektu w tej sesji albo raport z parametru baseline_file; pierwsza bramka sesji nie ma punktu odniesienia.
- Zmiana w cudzym pliku (native/safety/structure.ts): analiza struktury gubi granice funkcji, gdy literał wyrażenia regularnego zawiera nawias klamrowy (np. /export \{/) — funkcja „rozciąga się” do końca pliku i zawyża złożoność. We własnym kodzie obszedłem to zapisem \x7b; CodeAnalyze może zawyżać złożoność w cudzych plikach z takimi literałami.
- Kontrola złożoności jest przybliżona: funkcje zagnieżdżone i strzałkowe wewnątrz funkcji liczą się do funkcji nadrzędnej (outline z native/safety ich nie wydziela), a anonimowy eksport domyślny nie jest liczony.
- Testy integracyjne wykonują rzeczywiste programy bun, git, tsc, prettier i ruff z PATH; na serwerze bez nich część testów CodeAnalyze i TestRun nie przejdzie. Programy audytu zależności są w testach zastępowane skryptami w $TMPDIR.
- Nie sprawdzono na żywo: przebiegi vitest, jest, go test, cargo test i pytest (tylko budowa wiersza poleceń i parsery na próbkach), rzeczywiste audyty npm, pnpm, pip-audit, govulncheck i cargo audit (parsery na próbkach; format bun audit potwierdzony na rzeczywistym wyjściu) oraz narzędzia biome, eslint, mypy, go vet, gofmt, clippy i rustfmt w CodeAnalyze.
- Pomiar pokrycia pytest wymaga pytest-cov, a cargo wymaga cargo-llvm-cov; przy ich braku bramka zgłasza kontrolę pokrycia jako niesprawdzoną i wskazuje parametr coverage_file.
- Nie wykonano pomiaru szybkości względem MCP (brak odpowiednika MCP); w native/bench nic nie dodałem.

## terminal-exec

- Trwały proces `bash` i `pwsh` na sesję (pozycja mapy zgodności) nie został wykonany: wymaganie W1.4 dopuszcza proces wyłącznie przez `context.spawn`, który prowadzi proces do końca jednego zadania. Sesję realizuje migawka stanu. Trwały proces wymaga w `native/core` interfejsu procesu żyjącego dłużej niż zadanie (zapis na stdin i odczyt strumieniowy); dotyczy głównie PowerShell, którego start trwa około 0,3 s na wywołanie.
- Parametr `notify` pominięty: `native/core` nie udostępnia wyciszenia zdarzenia końcowego (uzasadnienie w `PROGRAM.md`).
- Dla integratora: polecenie `sessions` narzędzia `Work` (`native/terminal/work`) pobiera `context.service("terminal")`; obiekt o zgodnym kształcie zwraca `sessionsService(executor.session)` z `/danaco-nexus/danaco-projects/danaco-code-mcp-worktrees/terminal-exec/native/terminal/index.ts` — należy podać go w `services` wykonawcy. `native/terminal/index.ts` eksportuje `tools` = [Bash, PowerShell]; tablicę podkatalogu `work` dołącza integrator.
- Plik `native/bench/scenarios.json` (cudza ścieżka) nie zawiera scenariusza dla `PowerShell`; propozycja: `{ "id": "powershell-echo", "mcp": { "tool": "PowerShell", "arguments": { "command": "Write-Output bench" } }, "native": { "tool": "PowerShell", "arguments": { "command": "Write-Output bench" } } }`.
- Ostatni wiersz pliku stderr zadania (`work-N.k.stderr`) zawiera wiersz danych sesji poprzedzony znakiem U+001E; narzędzie usuwa go z wyniku, ale narzędzia czytające plik surowy (`Work`, `Monitor`) powinny go pomijać (wzorzec `^\u001edanaco `).
- Proces uruchomiony w poleceniu przez `&` bez przekierowania wyjścia utrzymuje zadanie do swojego zakończenia (własność `context.spawn`: zakończenie po zamknięciu potoków).
- Sesja PowerShell zapisuje zmienne przez `Export-Clixml`: obiekty żywe wracają jako dane; zmienne usunięte ze środowiska w PowerShell nie są śledzone (w bash są).
- Kontrole typu grep z `requirements.md` dają w `native/terminal` trafienia pozorne: W7.15 (`rm\(`) trafia w `commandAlarm(` i `-Confirm(` w `guard.ts`, W4.4 trafia w `clock.setTimeout(` oraz we wzorzec strażnicy `setInterval`; W1.2 trafia w słowa `async` i `readFileSync`. Żadne nie jest parametrem schematu ani własnym timerem.
- Hook zapisu środowiska dopisuje wiersz `// Danaco Agent […]` przed nagłówkiem przy każdej edycji pliku `.ts`; wiersze zostały usunięte przed rewizją, kontrola `bun core/scripts/check.ts all` kończy się kodem 0.
- Złożoność cyklomatyczna funkcji nie została zmierzona narzędziem (brak `CodeAnalyze` w tej sesji); funkcje z wieloma rozgałęzieniami zostały podzielone ręcznie.
- Obserwacja: `git -C /danaco-nexus/danaco-projects/danaco-code status --short` pokazuje zmiany w `README.md`, `docs/cache/README.md`, `src/auth/endpoints.ts`; nie pochodzą z tego zadania (repozytorium było wyłącznie czytane).

## integration

- PowerShell jest wolniejszy od MCP (198,34 ms wobec 145,50 ms): każde wywołanie uruchamia nowy proces pwsh, bo rdzeń nie ma procesu żyjącego dłużej niż zadanie. Report render zwraca więcej znaków niż MCP (381 wobec 267).
- Pomiar porównawczy obejmuje 18 scenariuszy (Read, SearchContent, SearchFile, Stat, Bash, PowerShell, Work, GitStatus, GitDiff, GitLog, Status, TaskList, Report, CronList). Narzędzia programów web, vm, programs, agents, lsp, verify oraz Write, Edit i NotebookEdit nie mają scenariuszy, więc ich przewaga nad MCP nie jest zmierzona.
- Interfejsy usage, hooks, permissions i vm_client musi dostarczyć Code CLI w opcjach createNative (services, permissionPreview). Bez nich SessionCost podaje tylko szacunek kosztu narzędzi, SessionPolicy ocenę częściową, a narzędzia Vm używają polecenia danaco-vm.
- Adaptery agents nie były sprawdzone z prawdziwym Code CLI ani z prawdziwymi maszynami: testy połączeń używają mocka native/agents/tests/fixtures/fake-cli.ts, a test rejestru wyłącza klienta maszyn. Ścieżka CodeRename z prawdziwym serwerem języka nadal niesprawdzona (w teście brak serwera, wynik z analizy tekstowej).
- Zwrot wyniku przez AgentHandback zakłada, że proces agenta ma ten sam DANACO_SESSION co sesja zlecająca; nie zostało to potwierdzone z prawdziwym Code CLI.
- Adapter usługi tasks i agents rozróżnia odbiorców typem argumentu (update(obiekt) albo update(id, zmiana); describe(numer) albo describe(przypisanie)), bo programy zadeklarowały różne kształty pod tą samą nazwą usługi. Ujednolicenie wymaga zmiany interfejsów w programach.
- Nierozwiązane w kodzie, z wykazu etapu budowy: zadania AgentStart i AgentSend zajmują miejsca wspólnego limitu równoległości (8); znacznik control działa na całe narzędzie, nie na polecenie; brak wyciszenia zdarzenia doręczenia (cron deliver=none, notify); WorkRecord bez kodu wyjścia; ttl_min maszyny zatrzymuje ją dopiero przy następnym wywołaniu Vm; zdarzenie lost trafia także do innego procesu tej samej sesji; applyChanges w safety gubi BOM; analiza struktury w safety myli się na literale wyrażenia regularnego z klamrą (zawyża złożoność w CodeAnalyze).
- Do decyzji Operatora pozostają: parametr owner narzędzi Task* (słowo zabronione w słowniku sesji), nazwy parametrów z native/docs/naming.md (work_id, session_name, vm_session), próg wagi podatności i sposób liczenia pokrycia ścieżek krytycznych w TestGate, brak ponownej zgody przy uruchomieniach terminowych Cron.
- Centrala zmian stanu agentów i tablica services są wspólne dla procesu (eksport modułu native/index.ts); kilka sesji createNative w jednym procesie dzieli słuchaczy AgentWait.
- Rewizje scalające gałęzi danacotools-* w danacotools-integration nie mają stopek Signed-off-by ani Co-Authored-By (powstały poleceniem scalenia z zadań agentów); nie przepisywałem historii. Rewizja integracji 484aba3 ma obie stopki.
- W $TMPDIR pozostało 25 katalogów danaco-native-* po testach programów z etapu budowy; testy dodane w integracji nie zostawiają katalogów (sprawdzone licznikiem przed i po). Nie usuwałem ich, bo nie da się ustalić, czy nie należą do innej działającej sesji.
- Hook zapisu środowiska nadal dopisuje wiersz „// Danaco Agent […]” przed nagłówkiem plików .ts, komentarz HTML w .md i klucz _danaco w .json; przed rewizją zostały usunięte (kontrola nagłówków: 0 naruszeń), ale każda kolejna edycja narzędziami sesji wymaga ponownego usunięcia.
- Strażnica ścieżek pozostała w native/core; native/safety nie zbudował własnej, więc powielenia nie ma. Znaczniki maskowania nadal po angielsku ([MASKED: …]).

## review

- O1 (wysoka): strażnica poleceń opiera się na wzorcach tekstu, nie na rozbiorze składni powłoki. Nadal przechodzą: nazwa programu z rozwinięcia (x=sleep; $x 5, $(echo sleep) 5, echo sleep 5 | sh), s\leep, polecenia blokujące bez słowa kluczowego (cat /dev/zero, yes, nc -l, ping -c 60, timeout 60 cat, flock), node -e 'setTimeout(…)', pętla for z odpytywaniem. Pełna ochrona wymaga limitu czasu procesu egzekwowanego przez Operatora albo sandboxu.
- O2 (wysoka): strażnica nie obejmuje poleceń zmieniających pliki inną drogą: cp, mv, git mv, install, ln -sf, sponge, patch, git apply, rename, curl -o, wget -O, tar x, unzip -o, chmod -R, chown -R, git branch -D, Move-Item, Rename-Item, New-Item -Force, Add-Content. Część to zwykła praca budowania — odrzucanie wymaga decyzji Operatora o polityce.
- O3 (średnia): native/lsp/protocol.ts uruchamia serwery języka przez node:child_process poza context.spawn (niezgodność z W1.4), bo rdzeń nie ma procesu żyjącego dłużej niż zadanie; z tego samego powodu PowerShell jest wolniejszy od MCP (198,34 ms wobec 145,50 ms).
- O4 (średnia): 26 funkcji ma złożoność cyklomatyczną ponad 15 według przybliżonej kontroli wbudowanej verify (najwyższe: web/http.ts fetchUrl 30, agents/start.ts readParameters 23, verify/frameworks.ts parseGoJson 23, web/transport.ts singleRequest 22); pełny wykaz w native/docs/review.md. Nie zostały rozbite w tym przeglądzie.
- O5 (średnia): polecenia plan i apply narzędzia Edit nie wymagają wcześniejszego odczytu plików narzędziem Read (wymóg działa w poleceniu edit i w Write).
- O6 (średnia): pomiar względem MCP obejmuje 18 scenariuszy; web, vm, programs, agents, lsp, verify oraz Write, Edit, NotebookEdit nie mają scenariuszy, więc szybkość i oszczędność znaków nie są dla nich potwierdzone liczbą. Report zwraca więcej znaków niż MCP (381 wobec 267).
- O7 (średnia): znacznik control działa na całe narzędzie — polecenia status, list, stop narzędzi AgentWorkflow i TaskDispatch stoją w kolejce razem z długim run; AgentStart i AgentSend zajmują miejsca wspólnego limitu równoległości (8).
- O8 (średnia): rdzeń nie ma wyciszenia zdarzenia doręczenia (CronCreate deliver=none, brak notify), WorkRecord nie przechowuje kodu wyjścia, zdarzenie lost trafia także do innego procesu tej samej sesji.
- O9 (średnia): ttl_min maszyny wirtualnej zatrzymuje ją dopiero przy następnym wywołaniu narzędzia Vm.
- O10 (średnia): adaptery programu agents, klient maszyn i ścieżka semantyczna CodeRename są sprawdzone wyłącznie na mockach; AgentHandback zakłada wspólny DANACO_SESSION procesu agenta i sesji zlecającej.
- O11 (niska): interfejsy tasks i agents w native/services.ts rozróżniają odbiorców typem argumentu; centrala zmian stanu agentów jest wspólna dla procesu.
- O12 (niska): znaczniki maskowania są po angielsku ([MASKED: …]); notatka postępu ma znacznik bez rodzaju ([MASKED]).
- O13 (niska): granice elementów w językach z klamrami wyznacza heurystyka bez parsera (dekorator wielowierszowy, typ zwracany będący literałem obiektowym, pola struktury Rust); literał wyrażenia regularnego po identyfikatorze albo nawiasie zamykającym jest traktowany jako dzielenie.
- O14 (do decyzji Operatora): nazwa parametru przypisania w TaskCreate, TaskList, TaskUpdate zabroniona w słowniku sesji; nazwy work_id, session_name, vm_session; próg wagi podatności i sposób liczenia pokrycia ścieżek krytycznych w TestGate; brak ponownej zgody przy uruchomieniach terminowych CronCreate; wsad files w Write bez podglądu; git rm --cached pozostawiono jako dozwolone w Bash.
- O15 (niska): rewizje scalające gałęzi danacotools-* nie mają stopek Signed-off-by ani Co-Authored-By; historii nie przepisywano.
- Zmiana zachowania do wiadomości: Delete na katalogu .git zwraca teraz ERR protected_path (wcześniej ERR refused_path z opisem „dane repozytorium git”); kontrola nagłówków nie zwalnia już katalogów fixtures, więc próbki kodu w innych językach test musi tworzyć w katalogu tymczasowym.
- W $TMPDIR nadal leżą katalogi danaco-native-* po testach programów z etapu budowy; nie usuwałem ich, bo nie da się ustalić, czy nie należą do innej działającej sesji. Repozytorium /danaco-nexus/danaco-projects/danaco-code ma niezatwierdzone zmiany, których ten przegląd nie wprowadził (repozytorium było wyłącznie czytane).

## benchmark

- Niezmierzone 35 z 98 narzędzi mających odpowiednik MCP: AgentStart (uruchamia rzeczywistego agenta Code CLI, koszt modelu) oraz 34 narzędzia Vm wymagające uruchomionej maszyny (Start, Stop, Exec, Upload, Get, Screenshot, Input, Install, Run, Ui, Logcat, Sheet, Render, Preview, Profile). Maszyn nie uruchamiałem, bo zajmują gniazda wspólne dla wszystkich sesji serwera; przyczyny są w raporcie.
- AgentResult, AgentSend i AgentStop zmierzone wyłącznie na ścieżce odmowy (agent nie istnieje); pełna ścieżka wymaga pracującego agenta.
- PowerShell jest wolniejszy od MCP: 213 ms wobec 159 ms (0,74×). Kod prowadzący trwałą sesję kosztuje ok. 50–60 ms na wywołanie, także przy jednorazowym cwd (bez zapisu stanu). Nie poprawiałem: wymaga przepisania kodu prowadzącego w native/terminal/session.ts (polecenia PowerShell na wywołania .NET) albo trwałego procesu pwsh, którego rdzeń nie udostępnia.
- VmCatalog jest wolniejszy od MCP w prostym wykazie: 122 ms wobec 2,5 ms, bo dołącza zajętość pul przez proces klienta danaco-vm. W scenariuszu równoważnym (wykaz i zajętość: 1 wywołanie natywne wobec 5 MCP) 126 ms wobec 291 ms. Do decyzji: zajętość na żądanie parametrem zamiast domyślnie.
- NotebookEdit: zamiana komórki kodu 6,5 ms wobec 2,1 ms MCP, bo kontrola składni startuje interpreter Pythona; python3 z PATH tej sesji to środowisko wirtualne startujące ok. 10 ms (systemowy ok. 4 ms). Wynik NotebookEdit i Lsp jest dłuższy niż w MCP (0,87× i 0,85×) przez wiersz nagłówka ze ścieżką i etag.
- Pozostałe narzędzia poniżej 2× (łącznie 17 z 63): Edit 1,41×, Fetch 1,55×, GitBranch 1,51×, GitCommit 1,38×, GitLog 1,60×, GitStatus 1,56×, CronCreate 1,88×, CronDelete 1,46×, AgentSend 1,61×, AgentStop 1,73×, Vm*Status 1,04–1,20×. Czas wyznaczają procesy zewnętrzne (git, klient danaco-vm, sieć) albo kroki bezpieczeństwa z wymagania 7; przyczyny są w raporcie.
- Monitor: iloraz 296× wynika z modelu pracy, nie z szybkości kodu — MCP blokuje do końca obserwowanego zadania (252 ms), narzędzie natywne rejestruje subskrypcję i wraca (0,85 ms). Trafień doręczanych zdarzeniami status pomiar nie obejmuje.
- SearchWeb i scenariusz fetch-cached mierzą odczyt z pamięci podręcznej po wywołaniu rozgrzewającym; pobranie z sieci mierzy osobny scenariusz fetch-network (3 pomiary, example.com).
- Pomiary poniżej 1 ms mają rozrzut porównywalny z różnicą stron, a na serwerze pracowali równolegle inni agenci; ilorazy takich narzędzi są orientacyjne.
- docs/benchmark.json ma 410 KB (pojedyncze próbki i podglądy wyników) i zawiera ścieżki bezwzględne katalogu tymczasowego pomiaru; każde uruchomienie z --out native/docs nadpisuje raport.
- Zmiany poza native/bench i native/docs, w plikach innych autorów: native/files/rg.ts, native/files/write/common.ts, native/files/README.md, native/git/runner.ts, native/safety/verify.ts, native/tasks/mutations.ts, native/tasks/update.ts oraz ich testy.
- Dopisałem wiersz do rejestru zmian w /danaco-nexus/danaco-cache/accounts/danaco-official/sessions/danaco-nexus-server/2026-11-19-936f9451/README.md (wymóg sesji).
