<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
# Przegląd narzędzi natywnych Danaco Code CLI

Dokument zawiera ustalenia przeglądu katalogu `/danaco-nexus/danaco-projects/danaco-code-mcp/native/` względem listy kontrolnej `/danaco-nexus/danaco-projects/danaco-code-mcp/native/docs/requirements.md` i wymagań Operatora. Przegląd wykonano na gałęzi `danacotools-integration` po rewizji `484aba3`. Każde ustalenie ma wagę (krytyczna, wysoka, średnia, niska), stan (naprawione albo otwarte), miejsce w kodzie i test potwierdzający naprawę.

## 1. Sposób sprawdzenia

| Zakres | Metoda |
|---|---|
| Ścieżka pierwszoplanowa i oczekiwanie (W1, W2) | przegląd `core/executor.ts`; wyszukanie `wait_s`, `wait_for`, `wait_any`, `run_in_background`, `foreground`, `child_process`, `Bun.spawn`, `setInterval`, `setTimeout(` w kodzie poza testami; przegląd nazw parametrów i poleceń wszystkich 119 narzędzi rejestru |
| Strażnica terminala (W2.3, W7.16) | 71 poleceń czekających i 90 poleceń zmieniających pliki podanych funkcjom `rejectWaiting` i `inspectCommand`, w tym zapisy maskujące nazwę programu |
| Limit wyniku i katalog sesji (W5) | przegląd `core/result.ts`, `core/session.ts`; wyszukanie zapisów plików poza `context.session` we wszystkich programach |
| Narzędzia zapisu i usuwania (W7) | wywołania `Write`, `Edit`, `Delete`, `Undo`, `Bash`, `PowerShell` przez pełny rejestr (`createNative`) na plikach próbnych, z porównaniem skrótu treści pobocznej |
| Bezpieczeństwo (A8, T7) | próby przekazania opcji programu w parametrach `SearchContent`, `GitLog`, `GitDiff`, `GitShow`, `GitBranch`; adresy lokalne w `Fetch`; ścieżki chronione w `Read`, `Write`, `Stat`, `SearchFile`, `Bash` |
| Nagłówki, licencje, nazwy (W8, W9, N) | `bun core/scripts/check.ts all`; własne przejście po plikach śledzonych przez git |
| Złożoność (T6) | funkcja `complexityFindings` programu `verify` na wszystkich plikach kodu poza testami (2984 funkcje) |

## 2. Ustalenia naprawione

| Nr | Waga | Ustalenie | Miejsce naprawy | Test |
|---|---|---|---|---|
| R1 | krytyczna | Polecenie czekające przechodziło strażnicę po zmianie zapisu nazwy programu: `/bin/sleep 5`, `\sleep 5`, `"sleep" 5`, `'sleep' 5`, `sl""eep 5`, `busybox sleep 5`, `& 'Start-Sleep' 5`. Dotyczyło `Bash`, `PowerShell`, `CronCreate`, `ProgramsRun`, `Vm<Pula>Exec`, `TestRun`, `EvidenceRecord`. | `core/waiting.ts` (`plainCommand`, katalog przed nazwą programu, dodatkowe słowa poprzedzające) | `core/tests/review.test.ts`, `terminal/tests/guard.test.ts` |
| R2 | wysoka | Strażnica nie znała poleceń oczekujących: `while sleep 1; do …`, `for ((;;))`, `tail --follow=name`, `gh run watch`, `gh … --watch`, `docker wait`, `kubectl rollout status`, `kubectl … -w`, `systemd-run --wait`, `Start-Process -Wait`, `.WaitForExit()`, `[Console]::ReadKey()`, wstrzymanie w kodzie z dokumentu wbudowanego (`python3 - <<EOF`), `perl -e 'select(undef…)'`. | `core/waiting.ts`, `terminal/guard.ts` | `terminal/tests/guard.test.ts` |
| R3 | wysoka | Pętle odpytujące i śledzenie dzienników odrzucał wyłącznie program `terminal`; `CronCreate`, `ProgramsRun`, `TestRun`, `EvidenceRecord` i `Vm<Pula>Exec` przyjmowały `while ! test -f x; do :; done` oraz `journalctl -f`. Wzorce przeniesiono do rdzenia, więc obowiązują każde narzędzie przyjmujące wiersz poleceń. | `core/waiting.ts` (`BASH_WAITING`, `INLINE_CODE_WAITING`), `terminal/guard.ts` | `core/tests/review.test.ts`, `terminal/tests/guard.test.ts` |
| R4 | krytyczna | Polecenie usuwające albo edytujące masowo przechodziło strażnicę po zmianie zapisu: `/bin/rm -rf d`, `\rm -rf d`, `"rm" -rf d`, `r''m f`, `busybox rm -rf d`, `/usr/bin/sed -i …`, `cmd /c del f`, `& 'Remove-Item' f`, `iex 'rm f'`, `Get-ChildItem \| Remove-Item`. | `safety/commands.ts` (`plainCommand`, katalog przed nazwą, `NESTING_COMMAND`, wzorzec `remove-item`) | `terminal/tests/guard.test.ts`, `tests/sidecontent.test.ts` |
| R5 | wysoka | Strażnica nie wykrywała usuwania i zapisu w kodzie wbudowanym interpretera (`python3 -c "shutil.rmtree(…)"`, `node -e "fs.rmSync(…)"`, dokument wbudowany), `git rm`, skryptu edytora (`ex -sc`, `vim -es -c`) ani nadpisania `>\|`. | `safety/commands.ts` (`inspectCode`, wzorce `git-remove`, `editor-script`, `inline-delete`, `inline-write`, token `>\|`) | `terminal/tests/guard.test.ts` |
| R6 | krytyczna | Zwolnienie katalogów roboczych (`TMPDIR`, `/tmp`, `/var/tmp`) obejmowało katalog sesji i katalog bieżący, gdy leżały w takim katalogu: `rm -rf $DANACO_SESSION/native/safety` usuwało migawki, kosz i dziennik operacji bez alarmu, a `rm -rf` katalogu projektu w `TMPDIR` kończyło się `OK`. Zwolnienie nie obejmuje już katalogu sesji, katalogu bieżącego ani ich katalogów nadrzędnych (także po rozwiązaniu dowiązań). | `terminal/guard.ts` (`inScratch`, pole `sessionDir`), `terminal/execute.ts` | `terminal/tests/boundary.test.ts` |
| R7 | wysoka | `Write`, `Edit` i przekierowanie w `Bash` zapisywały pliki we wnętrzu repozytorium git (`.git/config`, `.git/hooks/pre-commit`); `Delete` odrzucał wyłącznie sam katalog `.git`. Strażnica rdzenia odrzuca operacje `write` i `delete` na ścieżce z członem `.git`; odczyt pozostaje dozwolony. | `core/guard.ts` (`REPOSITORY_SEGMENTS`) | `core/tests/review.test.ts`, `terminal/tests/boundary.test.ts`, `files/delete/tests/delete.test.ts` |
| R8 | średnia | Parametr `cwd` narzędzi `Bash` i `PowerShell` nie przechodził przez strażnicę ścieżek: polecenie uruchamiało się w katalogu chronionym (`/etc/danaco/secrets`, `.ssh`). | `terminal/execute.ts` (`context.guard.check("cwd", …)`) | `terminal/tests/boundary.test.ts` |
| R9 | średnia | Maskowanie sekretów obejmowało wyłącznie tekst wyniku; pole `data` zdarzenia `result` oraz notatka postępu (`context.emit`, zdarzenia `status`) niosły wartości niezamaskowane. | `core/executor.ts` (`maskValue`, `mask`) | `core/tests/review.test.ts` |
| R10 | wysoka | Analiza stref składni nie rozpoznawała literału wyrażenia regularnego: klamra albo cudzysłów w literale (`/export \{/`, `/["']/`) przesuwały granice funkcji do końca pliku, co fałszowało cel strukturalny `Edit`, analizę wpływu i złożoność w `CodeAnalyze`. | `safety/syntax.ts` (`regexLiteral`, `regexEnd`) | `safety/tests/text.test.ts` |
| R11 | wysoka | `applyChanges` zapisywał plik bez znacznika BOM, gdy treść powstała z tekstu odczytanego funkcją `decodeText` (`CodeRename`, `AgentMerge`, formatowanie `CodeAnalyze`); obejście istniało tylko w `Write` i `Edit`. Znacznik istniejącego pliku jest zachowywany w warstwie bezpieczeństwa. | `safety/change.ts` (`keepMark`) | `safety/tests/change.test.ts` |
| R12 | średnia | Kontrola nagłówków pomijała katalogi `fixtures`; leżał tam skrypt `sh` bez nagłówka (`vm/tests/fixtures/danaco-vm`). Skrypt przepisano na TypeScript z wierszem `#!/usr/bin/env bun` i nagłówkiem, a zwolnienie katalogu `fixtures` usunięto z kontroli. | `core/checks.ts`, `vm/tests/fixtures/danaco-vm`, `core/README.md`, `docs/requirements.md` | `core/tests/checks.test.ts`, `vm/tests/pools.test.ts` |
| R13 | średnia | Brak testu zbiorczego scenariuszy psucia treści pobocznej na pełnym rejestrze. Dodano siedem scenariuszy: nadpisanie gubiące funkcje, fragment obejmujący dwie funkcje, zamiana psująca składnię, klucz YAML z sąsiadami, zamiana masowa w dwóch krokach z unieważnieniem planu i cofnięciem, usunięcie pliku z pozostawionym importem, polecenia terminala. | `tests/sidecontent.test.ts` | ten sam plik |
| R14 | niska | Termin odświeżenia kopii katalogu porównywał czas całkowity z ułamkowym czasem modyfikacji znacznika; przy odstępie 0 odświeżenie bywało pomijane (test `programs/tests/remote.test.ts` przechodził niestabilnie). | `programs/access.ts` (`syncDue`), `vm/catalog.ts` (`syncCatalog`) | `programs/tests/remote.test.ts` |
| R15 | niska | Testy `ProgramsRun` i `TestRun` używały pętli bez końca jako polecenia długiego; po naprawie R3 takie polecenie jest odrzucane, więc testy zatrzymania i limitu czasu używają pętli obliczeniowej. | `programs/tests/run.test.ts`, `verify/tests/testrun.test.ts` | te same pliki |
| R16 | niska | Test rdzenia zakładał kolejność wierszy dwóch strumieni procesu (ostatnia notatka `err`); kolejność odczytu potoków nie jest gwarantowana i test nie przechodził w pierwszym przebiegu przeglądu. | `core/tests/executor.test.ts` | ten sam plik |

## 3. Wymagania potwierdzone bez zmian w kodzie

| Wymaganie | Wynik |
|---|---|
| W1.1–W1.3, W2.1, W2.2, W2.4 | `Executor.submit` jest synchroniczne i zwraca potwierdzenie przed uruchomieniem `run` (`defer`); w schematach 121 narzędzi nie ma parametru oczekiwania ani trybu pierwszoplanowego. Parametry `timeout_s` ograniczają czas procesu w tle, `deadline_s` w `AgentWait` zamyka barierę zdarzeniem, `interval_s` i `min_interval_s` ustawiają częstość zdarzeń. |
| W3, W4 | Timer progu i okres stanu zakłada rdzeń przy przyjęciu każdego zadania (`core/executor.ts`, `#accept`, `#onThreshold`, `#onInterval`), więc działają dla każdego programu; zdarzenie `timer` sprawdzają testy programów `terminal`, `terminal/work`, `vm`, `agents/orchestration`, `tasks/dispatch`. |
| W5.1–W5.5 | Limit 1000 znaków i zapis pełnego wyniku do `$DANACO_SESSION/native/results/work-N.txt` wykonuje rdzeń; `SessionStore` odrzuca ścieżkę bezwzględną, człon `..` i dowiązanie prowadzące poza katalog sesji. |
| W7.5–W7.14 | Potwierdzone wywołaniami przez pełny rejestr: alarm przed zapisem z wykazem elementów, odmowa przy niepełnym `intended`, samoczynne wycofanie z plikiem i wierszem, plan jednorazowy i nieważny po zmianie pliku, cofnięcie operacji wieloplikowej. |
| A8 | Opcje programu w parametrach (`--pre=`, `--output=`, `--upload-pack=`) nie dochodzą do `rg` ani `git`; `Fetch` odrzuca adresy pętli zwrotnej, metadanych chmury, zapis dziesiętny i IPv6 mapowany; `Read`, `Write`, `Stat`, `SearchFile` odrzucają ścieżki chronione. |
| W8, W9, N1–N8 | `bun core/scripts/check.ts all`: 121 narzędzi w 15 programach bez naruszeń; `native/LICENSE` identyczny z `/danaco-nexus/danaco-projects/danaco-code/LICENSE`; każdy katalog z `index.ts` eksportującym narzędzia ma `LICENSE` i `PROGRAM.md`. |

## 4. Ustalenia otwarte

| Nr | Waga | Ustalenie | Miejsce |
|---|---|---|---|
| O1 | wysoka | Strażnica poleceń jest oparta na wzorcach tekstu, a nie na rozbiorze składni powłoki. Nadal przechodzą: nazwa programu z rozwinięcia (`x=sleep; $x 5`, `$(echo sleep) 5`, `echo sleep 5 \| sh`), ukośnik wsteczny w środku słowa (`s\leep`), polecenia blokujące bez słowa kluczowego (`cat /dev/zero`, `yes`, `nc -l`, `ping -c 60`, `timeout 60 cat`, `flock`), `node -e 'setTimeout(…)'`, pętla `for` z odpytywaniem. Pełna ochrona wymaga limitu czasu procesu egzekwowanego przez Operatora albo sandboxu. | `core/waiting.ts`, `terminal/guard.ts` |
| O2 | wysoka | Strażnica nie obejmuje poleceń, które zmieniają albo nadpisują pliki inną drogą: `cp`, `mv`, `git mv`, `install`, `ln -sf`, `sponge`, `patch`, `git apply`, `rename`, `curl -o`, `wget -O`, `tar x`, `unzip -o`, `chmod -R`, `chown -R`, `git branch -D`, `Move-Item`, `Rename-Item`, `New-Item -Force`, `Add-Content`. Część jest zwykłą pracą budowania, więc odrzucenie wymaga decyzji Operatora o polityce. | `safety/commands.ts` |
| O3 | średnia | `lsp/protocol.ts` uruchamia serwery języka przez `node:child_process` poza `context.spawn` (niezgodność z W1.4); rdzeń nie ma interfejsu procesu żyjącego dłużej niż zadanie. Z tego samego powodu `PowerShell` uruchamia nowy proces `pwsh` na wywołanie i jest wolniejszy od MCP (198,34 ms wobec 145,50 ms). | `lsp/protocol.ts`, `core/process.ts`, `terminal/execute.ts` |
| O4 | średnia | 26 funkcji ma złożoność cyklomatyczną ponad 15 według kontroli wbudowanej `verify` (wartości przybliżone, pomiar po naprawie R10, 3303 funkcje): `agents/start.ts` `readParameters` 23, `core/process.ts` `runProcess` 18, `files/rg.ts` `rgArguments` 17, `files/walk.ts` `listTree` 18, `git/patch.ts` `hunkRuns` 16, `git/status.ts` `parseStatus` 16, `lsp/navigate.ts` `flattenSymbols` 17, `safety/structure.ts` `readStatement` 16, `tasks/mutations.ts` `applyDependencies` 17, `terminal/execute.ts` `statusLine` 16, `terminal/work/host.ts` `createWorkHost` 17, `verify/frameworks.ts` `parseJunit` 16, `parseGoJson` 23 i `parseJest` 21, `vm/studio.ts` `toolSheet` 16, `web/html.ts` `tokenize` 17, `web/http.ts` `fetchUrl` 30, `web/render.ts` `decodeBody` 17, `classify` 18, `selectContent` 21, `renderPlain` 18 i `renderResponse` 20, `web/search.ts` `ResultParser.start` 17, `web/select.ts` `pathStep` 17, `web/transport.ts` `singleRequest` 22, `web/url.ts` `parseUrl` 19. Kontrola liczy operatory `?`, `&&`, `\|\|`, `??` oraz funkcje zagnieżdżone razem z funkcją nadrzędną, więc zawyża wynik względem linterów. | pliki wymienione |
| O5 | średnia | Polecenia `plan` i `apply` narzędzia `Edit` nie wymagają wcześniejszego odczytu plików narzędziem `Read`; wymóg odczytu działa w poleceniu `edit` i w `Write`. Podgląd pokazuje różnice, ale zgodność z regułą MCP „zmiana wymaga odczytu” jest niepełna. | `files/write/steps.ts` |
| O6 | średnia | Pomiar względem MCP obejmuje 18 scenariuszy; narzędzia programów `web`, `vm`, `programs`, `agents`, `lsp`, `verify` oraz `Write`, `Edit`, `NotebookEdit` nie mają scenariuszy, więc W6.2 i W6.3 nie są dla nich potwierdzone liczbą. `Report` zwraca więcej znaków niż MCP (381 wobec 267). | `bench/scenarios.json` |
| O7 | średnia | Znacznik `control` działa na całe narzędzie: polecenia `status`, `list`, `stop` narzędzi `AgentWorkflow` i `TaskDispatch` stoją w kolejce razem z długim `run`; `AgentStart` i `AgentSend` zajmują miejsca wspólnego limitu równoległości (8). | `core/executor.ts`, `core/contract.ts` |
| O8 | średnia | Rdzeń nie ma wyciszenia zdarzenia doręczenia (`CronCreate deliver=none`, brak `notify` w `Bash`), `WorkRecord` nie przechowuje kodu wyjścia, a zdarzenie `lost` trafia także do innego procesu tej samej sesji. | `core/executor.ts`, `core/work.ts` |
| O9 | średnia | `ttl_min` maszyny wirtualnej zatrzymuje ją dopiero przy następnym wywołaniu narzędzia `Vm`; rdzeń nie ma zadania odroczonego poza wywołaniem narzędzia. | `vm/` |
| O10 | średnia | Adaptery programu `agents`, klient maszyn i ścieżka semantyczna `CodeRename` są sprawdzone wyłącznie na mockach; zwrot wyniku przez `AgentHandback` zakłada wspólny `DANACO_SESSION` procesu agenta i sesji zlecającej. | `services.ts`, `agents/`, `vm/`, `lsp/code/rename.ts` |
| O11 | niska | Interfejsy `tasks` i `agents` w `services.ts` rozróżniają odbiorców typem argumentu, bo programy zadeklarowały różne kształty pod jedną nazwą; centrala zmian stanu agentów jest wspólna dla procesu. | `services.ts`, `index.ts` |
| O12 | niska | Znaczniki maskowania są po angielsku (`[MASKED: …]`); notatka postępu ma znacznik bez rodzaju (`[MASKED]`). | `core/mask.ts` |
| O13 | niska | Granice elementów w językach z klamrami wyznacza heurystyka bez parsera języka: dekorator wielowierszowy, typ zwracany będący literałem obiektowym, pola struktury Rust. Literał wyrażenia regularnego po identyfikatorze albo nawiasie zamykającym jest traktowany jako dzielenie (reguła składni JavaScript). | `safety/structure.ts`, `safety/syntax.ts` |
| O14 | do decyzji Operatora | Parametr z nazwą zabronioną w słowniku sesji w narzędziach `TaskCreate`, `TaskList`, `TaskUpdate`; nazwy `work_id`, `session_name`, `vm_session`; próg wagi podatności i sposób liczenia pokrycia ścieżek krytycznych w `TestGate`; brak ponownej zgody przy uruchomieniach terminowych `CronCreate`; wsad `files` w `Write` bez podglądu. | `tasks/`, `docs/naming.md`, `verify/testgate.ts`, `cron/`, `files/write/write.ts` |
| O15 | niska | Rewizje scalające gałęzi `danacotools-*` nie mają stopek `Signed-off-by` ani `Co-Authored-By`; historii nie przepisywano. | historia gałęzi `danacotools-integration` |

## 5. Stan końcowy

Polecenia wykonane w `/danaco-nexus/danaco-projects/danaco-code-mcp-worktrees/integration/native` po wczytaniu `/etc/profile.d/51-danaco-cache.sh`:

| Polecenie | Wynik |
|---|---|
| `tsc --noEmit -p tsconfig.json` | kod 0 |
| `bun core/scripts/check.ts all` | `OK (names, headers, licenses): 121 narzędzi w 15 programach` |
| `bun test` | 1256 zaliczonych, 0 niezaliczonych, 91 plików |

## 6. Stan ustaleń otwartych po etapie poprawek i scaleniu końcowym (19.11.2026)

Stan dotyczy gałęzi `danacotools-integration` po scaleniu gałęzi `danacotools-fix-*`, `danacotools-promptquery` i `danacotools-promptassist`. Wartości pomiaru w sekcjach wcześniejszych i w `benchmark.md` pochodzą sprzed etapu poprawek.

| Nr | Stan | Uzasadnienie |
|---|---|---|
| O1 | zamknięte | Polecenia czekające ocenia rozbiór składni (`core/cmdline.ts`, `core/invocation.ts`, `core/waitrules.ts`); `rejectWaitingCommand` i `findWaitingCommand` rdzenia korzystają z niego, a strażnica terminala, `CronCreate`, `ProgramsRun`, `TestRun`, `EvidenceRecord`, `Vm*Exec` i `SessionPolicy` mają jedno źródło oceny. Polecenie o nazwie programu albo treści nieustalonej statycznie daje `ERR unresolved_program`. Pozostaje z natury analizy statycznej: treść skryptu wskazanego plikiem nie jest czytana. |
| O2 | częściowo | Analizator skutków `inspectCommand` obejmuje polecenia kopiowania, przenoszenia i nadpisywania; biblioteka `guardOverwrites` (`safety/overwrite.ts`, migawka celów i plan ponad próg) nie jest wywoływana przez `terminal/execute.ts` — terminal stosuje własny alarm z parametrem `intended` i obserwację celów potwierdzonych. |
| O3 | zamknięte | Serwery języka i trwała sesja `pwsh` działają jako procesy usługowe rdzenia (`context.processes`). |
| O4 | częściowo | Programy rozbiły funkcje wskazane w swoich zakresach; wykaz funkcji ponad próg wymaga ponownego pomiaru narzędziem `CodeAnalyze`. |
| O5 | zamknięte | `Edit plan` wymaga odczytu plików narzędziem `Read`. |
| O6 | częściowo | Scenariusze pomiaru obejmują 97 z 98 narzędzi MCP (bez `AgentStart`); pliki `docs/benchmark.md` i `docs/benchmark.json` nie zostały odtworzone po etapie poprawek. |
| O7 | zamknięte | Pule i wywołania sterujące na poziomie polecenia (`pool`, `control` w rdzeniu, użyte przez programy `agents` i `tasks`). |
| O8 | zamknięte | Tryb doręczenia (`delivery`), kod wyjścia w `WorkRecord`, oznaczenie zadań utraconych obcych (`origin` w `createNative`). |
| O9 | zamknięte | `ttl_min` przez zadanie odroczone rdzenia. |
| O10 | otwarte | Przebieg z rzeczywistym Code CLI i maszynami nie był wykonywany; testy używają mocków. |
| O11 | częściowo | `tasks.update` ma jedną postać (`{ taskId, status?, owner?, note? }`); centrala zmian stanu agentów w procesie została usunięta (odbiorcy korzystają z `agentsService.subscribe`). Pozostaje `agents.describe` rozróżniane typem argumentu (numer agenta albo napis przypisania) oraz podwójna deklaracja `AgentsPort`. |
| O12 | zamknięte | Znaczniki `[ZAMASKOWANO: rodzaj]`; stała `MASK` usunięta z rdzenia. |
| O13 | częściowo | Bez parsera języka; zakres opisany w `safety/README.md`. |
| O14 | do decyzji Operatora | Bez zmian. |
| O15 | bez zmian | Rewizje scalające od etapu poprawek mają stopki; wcześniejszej historii nie przepisywano. |

## 7. Stan po rundzie 1 weryfikacji niezależnej (19.11.2026)

Ustalenia rundy 1 naprawiono na gałęzi `danacotools-integration`; każde ma test odtwarzający w `core/tests/waiting-closure.test.ts` (ustalenia 1–5) albo `tests/closure.test.ts` (ustalenia 6–22).

| Nr | Stan | Zmiana |
|---|---|---|
| 1 | naprawione, z granicą | Kod wbudowany interpretera ocenia `core/embedded.ts`: połączenie napisów, zapis kodami znaków, nazwy zastępcze, funkcje wstrzymujące, `select`, pętla z zegarem, uruchamianie poleceń z listy napisów; wartość wyliczana daje `unresolved_program`. |
| 2 | naprawione, z granicą | Rozbiór poleceń przekazanych opcją albo językiem programu (`sed e`, `gdb`, `sqlite3`, `script -qc`, `perf`, `tar`, `hash -p`, `tclsh`, `make`, kontener, `awk system`, skrypt zapisany w tym samym poleceniu) oraz reguła polecenia wstrzymującego w argumentach. |
| 3 | naprawione, z granicą | Pętla zajęta (zegar, warunek stały, treść bez polecenia), suma limitów w łańcuchu poleceń, opcje limitu programów sieciowych. |
| 4 | naprawione | Potok nazwany utworzony w poleceniu, `socat …LISTEN`, `openssl s_server`, `yes` z odbiorcą bez ograniczenia. |
| 5 | naprawione, z granicą | PowerShell: nazwa zastępcza (`Set-Alias`), typ w zmiennej, metoda z wyrażenia, metody blokujące, pętla pusta, pętla z zegarem albo stanem procesu, nasłuch gniazda. |
| 6 | naprawione | Bez funkcji `permission` cel `operator:…` jest odrzucany. |
| 7 | naprawione | Potwierdzenie odrzucenia w limicie znaków z kopią w katalogu sesji; komunikat walidacji ograniczony. |
| 8 | naprawione | Kolejka zmian na ścieżkę w `Edit` i `Write` oraz kontrola treści przed zapisem w `applyChanges` (`ERR stale`). |
| 9, 11, 19 | naprawione, z granicą | Strażnica terminala śledzi `cd`, ocenia wzorce nazw, katalogi nadrzędne obszarów chronionych, dowiązania tworzone w poleceniu i ścieżkę składaną w kodzie wbudowanym. |
| 10, 12 | naprawione | `planOverwrites` wpięte w strażnicę terminala (migawka celów `cp`, `mv`, `install`, `ln -sf`, `sort -o`, `patch`); reguły porzucenia zmian gita rozszerzone; potwierdzone porzucenie zakłada migawkę plików zmienionych i nieśledzonych. Zamyka O2. |
| 13 | naprawione | Obszar `safety` katalogu sesji jest ścieżką chronioną; `Undo` porównuje migawkę z `beforeHash` (`ERR snapshot_damaged`). |
| 14 | naprawione | Element znikający w całości nie jest celem domyślnym zmiany jednym krokiem; `replace_all` ponad `DANACO_TOOLS_FILES_WRITE_MASS_ELEMENTS` (domyślnie 3) elementów bez celu wymaga potwierdzenia. |
| 15 | naprawione | Plik bez elementów struktury: utrata co najmniej 2 wierszy i połowy treści albo 100 wierszy wymaga potwierdzenia pozycji `(utrata treści)`. |
| 16 | naprawione | `CodeRename` w analizie tekstowej alarmuje o lokalnej deklaracji tej samej nazwy i o pliku bez importu symbolu. |
| 17 | naprawione | Plik o kilku dowiązaniach twardych jest zapisywany w miejscu. |
| 18, 20 | naprawione, z granicą | `CronCreate`, `TestRun` i `EvidenceRecord` stosują `reviewByTerminal` (konsola Operatora, ścieżki chronione); polecenia konsolowe rozpoznają uruchomienie przez narzędzie (`launchedByTool`). |
| 21 | naprawione | Wyniki wywołań z rolą Operatora w obszarze chronionym `operator-results`; `Work output` i `Work result` wymagają roli. |
| 22 | naprawione | Kontrola nazw obejmuje słowo `Danaco` w opisach; siedem opisów poprawiono. |
| 23 | naprawione | `naming.md` i niniejszy dokument zgodne z kodem (17 nazw bez rodziny, 121 narzędzi w 15 programach). |

Granica wspólna ustaleń 1–3, 5, 9, 18–20: ocena jest statyczna. Praca procesora nie różni się statycznie od oczekiwania, a proces o tym samym koncie systemowym ma dostęp do plików katalogu sesji drogą, której treść polecenia nie ujawnia. Pełne domknięcie wymaga środka wykonawczego poza poleceniem: sandboxu albo innego konta systemowego dla poleceń terminala oraz limitu czasu Operatora.

## 8. Stan po rundzie 2 weryfikacji niezależnej (19.11.2026)

Każde ustalenie odtwarza test w `native/tests/round2.test.ts`.

| Ustalenie | Stan | Rozstrzygnięcie |
|---|---|---|
| 1 | naprawione | Ocena kodu wbudowanego działa na treści ze zwiniętymi ciągami białych znaków, a wzorce z dowolnym odcinkiem wiersza mają granicę długości (`native/core/embedded.ts`, `native/core/waitrules.ts`, `native/terminal/guard.ts`). |
| 2 | naprawione | Zatrzymanie, limit czasu i zamknięcie sesji kończą grupę startową oraz procesy, które ją opuściły: potomków według `/proc` i procesy ze znacznikiem `DANACO_TOOLS_CORE_CALL_ID` (`killTree` w `native/core/process.ts`). |
| 3 | naprawione, z granicą | Reguły czasu dla programów okresowych (`vmstat`, `iostat`, `top -b`, `free -s`), `stress`, `ffmpeg -re`, `openssl speed`, `seq`, ograniczenia przepustowości i zapytań rekurencyjnych; limit domyślny polecenia `DANACO_TOOLS_TERMINAL_DEFAULT_TIMEOUT_S` (3600). |
| 4 | naprawione, z granicą | Dodane zapisy: kolejki blokujące, gniazda, sygnały wstrzymania, pętle bez treści, zegar pod własną nazwą funkcji, iteratory bez końca, wielka liczba w zmiennej, wybór funkcji przez `vars` i `dir`. |
| 5 | naprawione, z granicą | Program sieciowy bez opcji limitu (`curl`, `wget`, `nc`, `ssh`, `scp`, `sftp`, `telnet`, `openssl s_client`, `/dev/tcp`, `Invoke-WebRequest`) jest odrzucany; `timeout N` liczy się jako jego limit; `ping` w PowerShell na tym serwerze ma znaczenie systemowe. Polecenia sieciowe programu `git` nie mają opcji limitu połączenia i pozostają dozwolone. |
| 6 | naprawione | Ograniczenie odczytu urządzenia nieskończonego ma granice wielkości; liczba wierszy nie ogranicza odczytu `/dev/zero`. |
| 7 | naprawione | Sygnały wstrzymania (`kill -STOP`, `-TSTP`, `-19`) i `suspend` są odrzucane, także w kodzie wbudowanym. |
| 8 | naprawione, z granicą | Serwery i obserwatorzy z modułu albo opcji interpretera, `socat` z podtrzymaniem odczytu, `nc -u` bez limitu. |
| 9 | naprawione | Plik tymczasowy zapisu w katalogu sesji ma nazwę losową i powstaje wyłącznie jako nowy plik. |
| 10 | naprawione | Zdarzenia `timer` i `status` nie podlegają wyciszeniu przez wywołanie; `timer_interval_s` ma górną granicę `DANACO_TOOLS_TERMINAL_TIMER_INTERVAL_MAX_S` (600). |
| 11 | naprawione | Dopasowanie odporne wymaga zgodnego układu wcięć względnych; wzorzec wielowierszowy dopasowany dosłownie nie dostaje dopisanego wcięcia. |
| 12 | naprawione | Zapis całej treści pliku ze strukturą ocenia utratę wierszy w elementach pozostających z nazwy; wiersz zastępnika treści wymaga potwierdzenia pozycji `(utrata treści)`. |
| 13, 19 | naprawione | Nadpisanie istniejącego pliku poleceniem (`cp`, `mv`, `install`, `ln -sf`, `sort -o`, `rsync`, `curl -o`, `gzip`, `Copy-Item`) wstrzymuje alarm do potwierdzenia w `intended`; cel nieustalony statycznie daje alarm `overwrite-undetermined`; cel dostarczany przez `find -exec` i `xargs` jest odrzucany; zmienne pętli `for`, zmienne z tego samego polecenia oraz zmienne, aliasy i funkcje trwałej sesji bash są rozwijane. |
| 14 | naprawione | Przekierowanie `>& plik` jest nadpisaniem. |
| 15 | naprawione, z granicą | Program czytający treść w głąb (`grep -r`, `rg --hidden`, `find -exec`, `xargs`) nie dostaje katalogu ze ścieżką chronioną; nazwa chroniona składana z części, z ukośnikiem odwrotnym albo wskazana wzorcem nazw jest odrzucana. Próg długości maskowanej wartości w wyniku pozostaje ustawieniem Operatora. |
| 16 | naprawione, z granicą | Ukośnik odwrotny, podstawienie polecenia w ścieżce, zmienna o nieznanej wartości i kod wyliczający zawartość katalogu sesji są odrzucane razem z obszarami stanu Operatora. |
| 17 | naprawione, z granicą | Kopiowanie, zmiana nazwy i strumienie zapisu w kodzie wbudowanym oraz metody .NET dają alarm; istniejące pliki nazwane w kodzie trafiają do alarmu i migawki; `npx -c` jest rozbierane jak polecenie. |
| 18 | naprawione | Alias git jest rozwijany z opcji `-c alias.` i z konfiguracji repozytorium; polecenie podrzędne spoza listy wbudowanych bez znanej treści wymaga potwierdzenia. |
| 20 | naprawione | Element objęty dopasowaniem w całości jest celem zamiast elementu nadrzędnego. |
| 21 | naprawione | `Edit` i `Write` wymieniają pozostałe odwołania do elementów kodu usuniętych jednym krokiem. |
| 22 | naprawione | Analiza tekstowa `CodeRename` nie zamienia dostępu do pola i klucza literału o nazwie symbolu niebędącego składową; alarm wymienia te miejsca. |
| 23 | naprawione | Plik bez prawa zapisu daje `ERR read_only`. |
| 24 | naprawione | Zapis całej treści po zmianie pliku przez równoległe wywołanie daje `ERR stale`. |
| 25 | naprawione | `GitCheckpoint restore` i `GitStage restore` zapisują operację w dzienniku cofaną przez `Undo`. |

Granica ustaleń 3–5, 8, 15–17 pozostaje ta sama co w rundzie 1: ocena jest statyczna, więc zapis wstrzymania, połączenia albo zapisu pliku spoza znanych wzorców nie jest rozpoznawany przed uruchomieniem. Środkiem wykonawczym po stronie narzędzi jest limit domyślny czasu polecenia i zakończenie wszystkich procesów zadania.

## 9. Stan po rundzie 3 weryfikacji niezależnej (19.11.2026)

Każde ustalenie odtwarza test w `native/tests/round3.test.ts`.

| Ustalenie | Stan | Rozstrzygnięcie |
|---|---|---|
| 1 | naprawione | Katalogi robocze strażnicy pochodzą wyłącznie ze środowiska sesji (`scratchRoots` w `native/terminal/execute.ts`), a katalog sesji z `context.session.dir` (`sessionRoots` w `native/terminal/guard.ts`): parametr `env` ani przypisanie `DANACO_SESSION=` w poleceniu nie zmieniają decyzji strażnicy. |
| 2 | naprawione | Podstawienia polecenia w rozwinięciu parametru, w arytmetyce, we wzorcu `case` i w wartości przypisania w apostrofach są rozbierane (`embeddedCommands` w `native/core/cmdline.ts`, `Resolver.#embedded` w `native/core/invocation.ts`). |
| 3 | naprawione | Program poprzedzający bez polecenia pod `xargs` (`xargs env`, `xargs timeout 9`), napis zastępowany `-I` na miejscu programu i `parallel` bez polecenia dają treść nieustaloną statycznie. |
| 4 | naprawione | Skrót długiej opcji jest rozwijany do nazwy pełnej przed oceną reguły (`ABBREVIATED` w `native/core/waitrules.ts`). |
| 5 | naprawione, z granicą | Warunek pętli odczytujący stan albo treść pliku, pętla licząca z odczytem i wyjściem oraz pętla i `xargs -n` zasilane generatorem bez końca są odrzucane. Pętla, której treść sama zmienia sprawdzany plik, jest odrzucana tak samo; wymaga zapisu z jawną granicą obrotów. |
| 6 | naprawione częściowo | Polecenie terminala trwa do końca procesów, które odłączyły się od grupy startowej i niosą znacznik zadania (`lingering` w `SpawnRequest`, `whenSettled` w `native/core/process.ts`); znacznik nie jest przenoszony między wywołaniami trwałej sesji. Proces uruchomiony z wyczyszczonym środowiskiem i własną sesją nie niesie znacznika — wymaga środka systemowego po stronie Code CLI (grupa kontrolna albo proces nadrzędny przejmujący osierocone procesy). |
| 7 | naprawione | Urządzenie nieskończone jest rozpoznawane po ścieżce znormalizowanej i przez dowiązanie utworzone w tym samym poleceniu; `grep -m`, `grep -q` oraz `awk` z wyjściem warunkowym nie ograniczają odczytu. |
| 8, 11 | naprawione | Skrypt powłoki trafia do `bash -n` wejściem standardowym; kod 126 programu sprawdzającego oznacza brak kontroli, nie błąd składni (`native/safety/verify.ts`). |
| 9 | naprawione, z granicą | Pętla, której nagłówek czyta zegar poleceniem zewnętrznym przez `getline`, jest odrzucana. Granica oceny statycznej kodu wbudowanego pozostaje. |
| 10, 19 | naprawione | Podgląd pomiaru skraca ścieżki bezwzględne do ostatniego członu; tekst zdarzenia `Monitor` rezerwuje miejsce na ścieżkę pełnego zapisu. Niepowodzenia testu trwałej sesji PowerShell (19, 30) nie udało się odtworzyć. |
| 12 | naprawione | Moduł o nazwie pospolitej albo krótkiej jest wyszukiwany nazwą modułu w trybie ścisłym: liczy się wiersz importu, którego ścieżka albo nazwy członów prowadzą do usuwanej pozycji (`native/files/delete/references.ts`). |
| 13 | naprawione, z granicą | Alarm przed zapisem dla rozpakowania archiwum, pliku wyjściowego w opcji albo argumencie, zapisu z treści programu `awk`, `sed`, `sqlite3`, przekierowania `1<>` oraz `Export-Clixml` i `Start-Transcript`. Zabezpieczenie ogólne: istniejące pliki wymienione w poleceniu trafiają do migawki bez alarmu, więc zmianę programem nieznanym strażnicy cofa `Undo`. Plik niewymieniony w poleceniu i zmieniony programem nieznanym pozostaje poza migawką. |
| 14 | naprawione | `git worktree remove --force`, `git update-ref -d`, `git reflog expire`, `git gc --prune`, `git reset --merge` i `--keep` wymagają potwierdzenia; łatka ze strumienia daje alarm `overwrite-undetermined` z migawką plików zmienionych; `xargs git checkout` jest odrzucane. |
| 15 | naprawione, z granicą | Ścieżka wyliczana z katalogu sesji (podstawienie polecenia, rozwinięcie z operatorem, `printf -v`) oraz program czytający albo pakujący drzewo katalogu nadrzędnego sesji są odrzucane. |
| 16 | naprawione | Zapis strukturalny zgłasza elementy znikające z wnętrza celu (`nested` w `FileEdit`, `droppedInside` w `native/safety/impact.ts`). |
| 17 | naprawione | `Write` w trybach `append` i `prepend` rozdziela wiersze znakiem końca wiersza pliku. |
| 18 | naprawione, z granicą | `tar -c`, `zip -r`, `7z a`, `rsync -a` na katalogu ze ścieżką chronioną, `git grep` oraz kod wbudowany wyliczający katalog są odrzucane; wiersz pliku środowiska (`NAZWA_PASSWORD=wartość`) jest maskowany od 6 znaków wartości. Polecenia `git diff`, `git show` i `git log -p` w terminalu nie ukrywają plików chronionych zapisanych w repozytorium; robią to narzędzia `GitDiff`, `GitShow`, `GitLog`. |
| 20 | naprawione | Wykaz porzucanych plików jest pełny; wykaz ponad limit migawki, treść ponad limit rozmiaru albo nieodczytany stan repozytorium wstrzymuje polecenie osobnym alarmem (`snapshot-incomplete`). |
| 21 | naprawione | Dane `stdin` zaczynające się od znacznika końca dokumentu osadzonego są odrzucane. |
| 22 | naprawione | `Work stop`, `rerun` i `purge` nie obejmują zadań przyjętych z rolą Operatora, gdy wywołanie nie ma tej roli. |
| 23 | naprawione | Treść agenta głównego i wyników narzędzi trafia do żądania asystenta jako dane (`inertText` w `native/prompt-assist/context.ts`). |
| 24 | naprawione | `count --json` bez terminala wypisuje wyłącznie liczbę pozycji i stan wydawania. |
| 25 | naprawione | Filtry `regex` i `pickaxe` narzędzia `GitLog` pomijają pliki ukryte polityką. |
| 26 | otwarte | Definicje do żądania API nie powtarzają opisów pól pozycji list wsadowych (`compactItems` w `native/core/registry.ts`); definicje pozostają większe niż w MCP, bo niosą dodatkowe parametry. Rozstrzygnięcie należy do Operatora: ładowanie definicji na żądanie w Code CLI albo ograniczenie parametrów. |
| 27 | naprawione częściowo | Pomiar odtworzony po zmianach rundy 3 (`docs/benchmark.md`, 121 narzędzi w rejestrze): 97 narzędzi zmierzonych po obu stronach w 120 scenariuszach, niezmierzone 1 (`AgentStart`); przyspieszenie co najmniej 2× ma 65 narzędzi, poniżej 32, wolniejsze od MCP są `Edit` i `VmWindowsStop` (0,96); wynik dłuższy niż MCP ma 8 narzędzi maszyn (`Stop`, `Upload`, `VmDesignStudioProfile`). `Edit` pliku `.ts` czeka po zapisie na diagnostykę serwera języka (1,9 s w pomiarze); sposób doręczania tej diagnostyki wymaga decyzji Operatora. Scenariusz `bash-background` używa polecenia, które przechodzi strażnicę poleceń czekających. |
| 28 | naprawione | Zakresy `GitStatus limit`, `GitDiff context`, `GitShow context` i `CronCreate name` zgodne z MCP. |
| 29 | naprawione | `gitCommand`, `readCarried` i `toolExec` mają złożoność do 15. |
| 31 | naprawione | `naming.md` podaje 121 narzędzi; tytuł `ProgramsOwn` nie zawiera słowa zakazanego. |

## 10. Stan końcowy ustaleń (przebieg końcowy, 19.11.2026)

Sekcja zastępuje stany podane w sekcjach 4–6. Stan ustalono z kodu gałęzi `danacotools-integration` i z jej historii. Sekcje 1–9 pozostają zapisem kolejnych etapów.

### 10.1. Ustalenia naprawione w przeglądzie (R1–R16)

Wszystkie ustalenia R1–R16 z sekcji 2 zamyka rewizja `670b01e`; testy wymienione w sekcji 2 przechodzą w pełnym `bun test` przebiegu końcowego.

### 10.2. Ustalenia otwarte przeglądu (O1–O15)

| Nr | Stan | Rewizja albo przyczyna |
|---|---|---|
| O1 | zamknięta | `646da71`, `a2ec18b`, `439751b`, `51b13bb`, `17d85aa`: rozbiór składni poleceń w `native/core/cmdline.ts`, `native/core/invocation.ts`, `native/core/waitrules.ts`, jedno źródło oceny dla wszystkich narzędzi przyjmujących wiersz poleceń. Granica oceny statycznej (treść skryptu wskazanego plikiem, zapis spoza znanych wzorców) wymaga środka wykonawczego po stronie Code CLI: sandboxu albo innego konta systemowego oraz limitu czasu Operatora. |
| O2 | zamknięta | `439751b`, `51b13bb`, `17d85aa`: `planOverwrites` wpięte w strażnicę terminala, alarm przed nadpisaniem z potwierdzeniem w `intended`, migawka celów i cofnięcie przez `Undo`. |
| O3 | zamknięta | `6a10877` (procesy usługowe rdzenia `context.processes`), `a454590` (serwery języka), `d769678` (trwały proces `pwsh`). W kodzie poza testami `node:child_process` występuje wyłącznie w rdzeniu (`native/core/process.ts`, `native/core/service.ts`), w strażnicy jako wzorzec tekstu i w narzędziu pomiarowym. |
| O4 | zamknięta | Pomiar funkcją `functionComplexities` programu `verify` w przebiegu końcowym: 7707 funkcji w 328 plikach kodu poza testami, 0 funkcji ponad próg 15. Funkcje z wykazu rozbiły rewizje `6a10877`, `25b3864`, `e909f5f`, `9875655`, `a454590`, `c4a5a0a`, `d769678`, `93a44cd`, `1f5c347`, `188f3ac`, `17d85aa`. |
| O5 | zamknięta | `e909f5f`: `Edit plan` i `apply` wymagają odczytu albo zgodnej sumy każdego zmienianego pliku. |
| O6 | zamknięta | `d3d1459` oraz pomiar końcowy: 120 scenariuszy, 97 z 98 narzędzi mających odpowiednik MCP zmierzonych po obu stronach; bez pomiaru pozostaje `AgentStart` (wymaga rzeczywistej tury modelu przez Code CLI). `Report` zwraca mniej znaków niż MCP. |
| O7 | zamknięta | `6a10877`, `25b3864`, `c4a5a0a`: znaczniki `control` i `pool` na poziomie polecenia, pula `agent`. |
| O8 | zamknięta | `6a10877`: tryb doręczenia, kod wyjścia i sygnał w rekordzie zadania, oznaczenie zadań utraconych obcego zlecającego. |
| O9 | zamknięta | `1f5c347`: zadanie odroczone rdzenia `idle_stop`. |
| O10 | otwarta — wymaga Code CLI | Przebieg z rzeczywistym Code CLI i z rzeczywistymi maszynami nie był wykonany; adaptery programu `agents` i klient maszyn są sprawdzone na mockach. Ścieżkę semantyczną `CodeRename` z rzeczywistymi serwerami języka zamknęła rewizja `a454590`. |
| O11 | otwarta — inna | `tasks.update` ma jedną postać (`a2ec18b`), centrala zmian stanu agentów usunięta (`25b3864`, `a2ec18b`). Pozostaje `agents.describe` rozróżniane typem argumentu w `native/services.ts` oraz deklaracja `AgentsPort` w dwóch plikach (`native/agents/orchestration/ports.ts`, `native/tasks/dispatch/ports.ts`); usunięcie wymaga wspólnego modułu typów dla programów, które nie importują się wzajemnie. |
| O12 | zamknięta | `6a10877`: znaczniki `[ZAMASKOWANO: rodzaj]`, także w notatce postępu. |
| O13 | otwarta — inna | `646da71` obsłużyła przypadki wymienione w ustaleniu; granice elementów nadal wyznacza heurystyka bez parsera języka (zakres w `native/safety/README.md`). |
| O14 | otwarta — decyzja Operatora | Wykaz decyzji z numerami kart w `/danaco-nexus/danaco-projects/danaco-code-mcp/native/docs/open-issues.md`. Ponowną zgodę uruchomień terminowych włącza `DANACO_TOOLS_CRON_CONSENT_EACH_RUN=1` (`1258e0e`); do decyzji pozostaje wartość domyślna (karta NT-10). |
| O15 | zamknięta (karta NT-16) | W gałęzi głównej (`5a703b5`) jest 100 rewizji scalających: 0 bez wiersza `Co-Authored-By`, 18 bez wiersza `Signed-off-by` (1 z 6.11.2026 i 17 z 8.11.2026: scalenia serwera MCP sprzed narzędzi natywnych, opublikowane w `origin/main`). Historia gałęzi narzędzi natywnych została uzupełniona przy przepisaniu; opublikowanej historii nie przepisywano. |

### 10.3. Rundy weryfikacji niezależnej

| Runda | Rewizja | Test odtwarzający | Pozostaje otwarte |
|---|---|---|---|
| 1 | `439751b` | `native/core/tests/waiting-closure.test.ts`, `native/tests/closure.test.ts` | granica oceny statycznej poleceń (wymaga Code CLI: sandbox albo inne konto systemowe, limit czasu Operatora) |
| 2 | `51b13bb` | `native/tests/round2.test.ts` | ta sama granica; próg długości maskowanej wartości w wyniku jest ustawieniem Operatora (decyzja otwarta, karta NT-18) |
| 3 | `17d85aa` | `native/tests/round3.test.ts` | ustalenie 6: proces odłączony bez znacznika zadania (wymaga Code CLI: grupa kontrolna albo proces nadrzędny przejmujący osierocone procesy). Ustalenie 26 (rozmiar definicji narzędzi względem MCP) jest zamknięte: Code CLI ładuje definicje na żądanie (karta NT-15) |

Ustalenie 27 rundy 3 (pomiar) jest zamknięte pomiarem końcowym z `/danaco-nexus/danaco-projects/danaco-code-mcp/native/docs/benchmark.md`. Jedynym narzędziem wolniejszym od MCP jest `Edit` pliku z serwerem języka: po zapisie narzędzie czeka na diagnostykę serwera języka, która uczestniczy w samoczynnym wycofaniu (1,86 s w pomiarze wobec 2,1 ms w MCP; sterowanie wraca po 0,25 ms). Sposób doręczania tej diagnostyki jest decyzją Operatora (karta NT-14). Niepowodzenie testu trwałej sesji PowerShell z ustaleń 10 i 19 rundy 3 nie wystąpiło w pełnym `bun test` przebiegu końcowego.

### 10.4. Polecenia przebiegu końcowego

Polecenia wykonane w `/danaco-nexus/danaco-projects/danaco-code-mcp-worktrees/integration/native` po wczytaniu `/etc/profile.d/51-danaco-cache.sh`:

| Polecenie | Wynik |
|---|---|
| `tsc --noEmit -p tsconfig.json` (TypeScript 7.0.2) | kod 0 |
| `bun core/scripts/check.ts all` | `OK (names, headers, licenses): 121 narzędzi w 15 programach` |
| `bun test --coverage` (Bun 1.4.2) | 1897 zaliczonych, 0 niezaliczonych, 134 pliki; pokrycie wierszy 99,17%, funkcji 97,87% |
| `bun bench/run.ts --out docs` (trzy przebiegi) | 97 narzędzi zmierzonych, mediana przyspieszenia 2,66×, mediana oszczędności znaków 2,29× |
