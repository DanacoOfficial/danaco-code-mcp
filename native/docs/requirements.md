<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
# Wymagania Operatora dla narzędzi natywnych — lista kontrolna przeglądu

Dokument zawiera wymagania Operatora wobec narzędzi w `/danaco-nexus/danaco-projects/danaco-code-mcp/native/` w postaci punktów sprawdzalnych. Każdy punkt ma identyfikator, treść wymagania i sposób sprawdzenia. Przegląd narzędzia jest zaliczony, gdy każdy punkt dotyczący tego narzędzia ma wynik „spełnione”; punkt niespełniony blokuje scalenie. Wymagania są nadrzędne i nie podlegają interpretacji.

Polecenia kontroli wykonuje się w katalogu `/danaco-nexus/danaco-projects/danaco-code-mcp/native` po wczytaniu zmiennych Bun (`. /etc/profile.d/51-danaco-cache.sh`).

## 1. Zawsze w tle

| Id | Wymaganie | Sprawdzenie |
|---|---|---|
| W1.1 | Każde wywołanie narzędzia, także milisekundowe, przechodzi przez `Executor.submit` i wraca natychmiast z potwierdzeniem `work-N`. | Test narzędzia wywołuje wyłącznie `harness.executor.submit`; w kodzie programu brak bezpośredniego wywołania `run` innego narzędzia. |
| W1.2 | Nie istnieje tryb pierwszoplanowy ani parametr, który go włącza. | `grep -rnE "foreground|background|run_in_background|sync" native/<program> --include=*.ts` nie wskazuje parametru schematu. |
| W1.3 | Praca narzędzia zaczyna się po zwróceniu potwierdzenia. | Test: `submit` długiego zadania wraca przed doręczeniem (`receipt.state` równe `running` albo `queued`, brak zdarzenia `result` w chwili zwrotu). |
| W1.4 | Proces potomny uruchamia wyłącznie `context.spawn`. Dotyczy także poleceń konsolowych programów (`cli.ts`): proces polecenia zewnętrznego uruchamia narzędzie przez `context.spawn` wykonawcy polecenia. | `grep -rnE "child_process|Bun\.spawn|execSync|spawnSync" native/<program> --include=*.ts` zwraca pusty wynik poza testami i danymi próbnymi. Rdzeń (`native/core`) nie jest programem: implementuje `context.spawn`, procesy usługowe i samosprawdzenie izolacji. |

## 2. Agent nie może chować się za procesem (wymaganie najważniejsze)

| Id | Wymaganie | Sprawdzenie |
|---|---|---|
| W2.1 | Żadne narzędzie nie ma parametru blokującego oczekiwania (`wait_s`, `wait_for`, `until` w roli oczekiwania, `timeout` rozumiany jako czas czekania agenta). | Przegląd schematu każdego narzędzia; `grep -rnE "wait_s|wait_for|wait_any" native/<program> --include=*.ts` zwraca pusty wynik. |
| W2.2 | Nie istnieje narzędzie ani polecenie, którego jedynym skutkiem jest czekanie na zadanie. Dotyczy także `Monitor`, `Work`, `AgentWait`, `AgentWorkflow`, `TestRun`. | `Monitor` i `AgentWait` rejestrują subskrypcję albo warunek i kończą wywołanie od razu; test dowodzi, że zdarzenie `result` rejestracji nadchodzi przed zakończeniem obserwowanego zadania. |
| W2.3 | Polecenia czekające w wierszu poleceń są odrzucane: `sleep`, `wait`, `tail -f`, `watch`, `read -t`, `Start-Sleep`, `Wait-Process`, `inotifywait`, pętle odpytujące. | Narzędzie przyjmujące wiersz poleceń (`Bash`, `PowerShell`, `CronCreate`, `ProgramsRun`, `Vm<Pula>Exec`) wywołuje `rejectWaitingCommand` przed uruchomieniem; test dla każdego wzorca oczekuje `ERR waiting_command`. |
| W2.4 | Żadne wywołanie nie wstrzymuje modelu do końca procesu. | Test z procesem trwającym dłużej niż wywołanie: potwierdzenie wraca w czasie poniżej 100 ms niezależnie od czasu procesu. |
| W2.5 | Opis narzędzia nie zachęca do odpytywania stanu. | W opisach brak zwrotów „sprawdzaj”, „odpytuj”, „poczekaj”; opis mówi, że wynik zostanie doręczony samoczynnie. |

## 3. Automatyczne doręczenie

| Id | Wymaganie | Sprawdzenie |
|---|---|---|
| W3.1 | Wynik zakończonego wywołania trafia do kontekstu agenta zdarzeniem `result` kanału doręczeń, bez dodatkowego wywołania. | Test odbiera wynik z `harness.channel`, nie z narzędzia odczytu stanu. |
| W3.2 | Zakończenie agenta w tle, zadania harmonogramu, startu maszyny i subskrypcji `Monitor` jest doręczane tym samym kanałem. | Test programu `agents`, `cron`, `vm`, `terminal/work` sprawdza zdarzenie po zakończeniu bez wywołania pośredniego. |
| W3.3 | Agent czyta z pliku wyłącznie część wyniku ponad limit. | Wynik mieszczący się w limicie nie zawiera wskazania pliku. |

## 4. Timer długich zadań

| Id | Wymaganie | Sprawdzenie |
|---|---|---|
| W4.1 | Zadanie trwające ponad 60 s samo rejestruje timer; próg ustawia `DANACO_TOOLS_CORE_WORK_TIMER_THRESHOLD_MS`. | Test z `ManualClock`: `clock.advance(60_000)` daje zdarzenie `timer`. |
| W4.2 | Po rejestracji timera agent dostaje okresowe zdarzenia `status` (okres `DANACO_TOOLS_CORE_WORK_TIMER_INTERVAL_MS`) i zdarzenie końcowe `result`. | Test: kolejne `advance` dają zdarzenia `status` z notatką postępu. |
| W4.3 | Narzędzie długie zgłasza postęp przez `context.emit` (do 200 znaków). | Przegląd kodu narzędzi `Bash`, `PowerShell`, `ProgramsRun`, `TestRun`, `AgentStart`, `Vm<Pula>Start`, `Fetch` wsadowego. |
| W4.4 | Narzędzie nie zakłada własnego timera, pętli odpytującej ani monitoringu. | `grep -rnE "setInterval|setTimeout\(" native/<program> --include=*.ts` wskazuje wyłącznie `context.clock.setTimeout`. |

## 5. Tani wynik

| Id | Wymaganie | Sprawdzenie |
|---|---|---|
| W5.1 | Wynik w kontekście jest ucinany domyślnie po 1000 znakach. | Test z wynikiem dłuższym niż 1000 znaków: `event.text` ma zachowaną część i wiersz `[pominięto N zn.; pełny wynik: /ścieżka]`. |
| W5.2 | Agent zmienia limit w pojedynczym wywołaniu parametrem `max_chars` (albo nazwą z `limitParameter`). | Test z `max_chars: 200` i z nazwą zgodną z MCP. |
| W5.3 | Pełny wynik zawsze trafia do pliku `$DANACO_SESSION/native/results/work-N.txt`. | Test sprawdza istnienie pliku i zgodność treści; dotyczy także wyniku krótkiego. |
| W5.4 | Żaden plik nie powstaje poza katalogiem sesji (poza plikami, które są celem operacji narzędzia). | Narzędzie zapisuje pliki pomocnicze wyłącznie przez `context.session.write` albo `context.session.area`; test z dowiązaniem prowadzącym poza sesję oczekuje `ERR outside_session`. |
| W5.5 | Ucięty wynik podaje ścieżkę bezwzględną pliku i liczbę pominiętych znaków. | Wyrażenie `\[pominięto [0-9]+ zn\.; pełny wynik: /` pasuje do końca wyniku. |
| W5.6 | Wynik jest czysty: bez wiersza z nazwą agenta, bez nagłówków, powtórzeń argumentów, ozdobników i pustych sekcji. | Przegląd próbek wyniku w testach; pierwszy wiersz wyniku niesie treść. Wynik MCP zaczyna się wierszem `Danaco Agent [danaco-agent-5-0] · Danaco Code CLI` (51 znaków z końcem wiersza) — w wyniku natywnym tego wiersza nie ma. |
| W5.7 | Narzędzie nie ucina wyniku samo i nie dopisuje wskazówek o pliku; robi to rdzeń. | Przegląd kodu: brak własnego przycinania do stałej długości poza wyborem istotnej części (np. sam koniec wyjścia przez `keep: "tail"`). |
| W5.8 | Najważniejsza informacja mieści się w pierwszych 1000 znakach: status, liczniki, miejsce błędu, identyfikatory do dalszych kroków. | Dla każdego narzędzia test wyniku dużego sprawdza, że część zachowana zawiera wiersz podsumowania. |

## 6. Ulepszenie względem MCP

| Id | Wymaganie | Sprawdzenie |
|---|---|---|
| W6.1 | Zgodność funkcjonalna z MCP: każdy parametr i każde zachowanie z `/danaco-nexus/danaco-projects/danaco-code-mcp/native/docs/parity.md` jest obsłużone albo ma tam zapisane uzasadnione usunięcie (tryb pierwszoplanowy, oczekiwanie). | Przegląd tabeli parametrów narzędzia w `parity.md` względem schematu natywnego. |
| W6.2 | Narzędzie jest szybsze od odpowiednika MCP; wyznacznikiem jest dwukrotnie krótszy czas doręczenia. | `bun bench/run.ts --only <scenariusz>`; kolumna „Przyspieszenie” raportu. Wartość poniżej 1 wymaga wyjaśnienia w `PROGRAM.md`. |
| W6.3 | Narzędzie jest tańsze w znakach. | Kolumna „Oszczędność znaków” raportu pomiaru ma wartość powyżej 1. |
| W6.4 | Narzędzie ma co najmniej jedną funkcję albo sterowanie, których MCP nie ma, z realną korzyścią dla Operatora. | `PROGRAM.md` wymienia ulepszenia; każde ma test. |
| W6.5 | Sterowanie Operatora działa przez zmienne `DANACO_TOOLS_<PROGRAM>_<NAZWA>` i nie ma parametru agenta, który je znosi. | Przegląd schematu i `README.md` programu. |

## 7. Narzędzia zmieniające i usuwające treść (priorytet)

Dotyczy `Edit`, `Write`, `NotebookEdit`, zamiany masowej, `CodeRename`, `Delete`, `GitStage`, `GitCheckpoint` (przywrócenie), `AgentMerge` oraz poleceń `Bash` i `PowerShell` o tym samym skutku.

| Id | Wymaganie | Sprawdzenie |
|---|---|---|
| W7.1 | Adresowanie strukturalne: cel można wskazać jako funkcję, klasę, metodę, klucz JSON, YAML albo TOML, sekcję Markdown, komórkę notebooka; granice wyznacza narzędzie. | Test dla każdego rodzaju celu: zmiana dotyka wyłącznie wskazanego elementu. |
| W7.2 | Dopasowanie odporne na różnice wcięć, białych znaków i końców wierszy; styl pliku (wcięcia, CRLF, końcowy znak nowego wiersza) zostaje zachowany. Różnica białych znaków nie jest powodem odmowy. | Test: fragment z innym wcięciem i z LF w pliku CRLF zostaje zamieniony, plik zachowuje CRLF. |
| W7.3 | Zamiana świadoma składni: rozróżnia kod, komentarz i napis oraz cały identyfikator i jego część. | Test: zamiana `id` nie zmienia `width`, `idx` ani napisu, o ile agent tego nie wskazał. |
| W7.4 | Zmiana symbolu obejmuje odwołania. | Test `CodeRename`: definicja, importy i użycia w innych plikach zmienione jedną operacją. |
| W7.5 | Dwa kroki: operacja masowa i każde usunięcie to najpierw podgląd z identyfikatorem planu (pliki, liczba zmian, próbka różnic), potem wykonanie z identyfikatorem planu. | Test: wykonanie bez planu jest odrzucone; wykonanie z planem stosuje dokładnie zmiany z podglądu. |
| W7.6 | Plan traci ważność po zmianie plików. | Test: zmiana pliku między podglądem a wykonaniem daje odmowę z nazwą pliku. |
| W7.7 | Głośny alarm przed zapisem: gdy zmiana ingeruje w elementy poza wskazanym celem (sąsiednie funkcje, inne klucze, miejsca użycia symbolu, pliki spoza zakresu), wynik zaczyna się wyróżnionym alarmem z wykazem, a zapis jest wstrzymany. Dotyczy także pojedynczego `Edit`. | Test „agent psuje treść obok”: plik bez zmian, wynik zaczyna się alarmem i wymienia elementy. |
| W7.8 | Kontynuacja po alarmie wymaga wywołania wymieniającego te elementy jako zamierzone. | Test: ponowienie bez wykazu jest odrzucone; ponowienie z pełnym wykazem zapisuje. |
| W7.9 | Weryfikacja po zapisie: kontrola składni (JSON, YAML, TOML, kod) i porównanie diagnostyki przed i po. | Test: zmiana psująca składnię JSON. |
| W7.10 | Nowy błąd powoduje samoczynne wycofanie z podaniem przyczyny i miejsca. | Test: plik ma treść sprzed zmiany, wynik podaje plik, wiersz i komunikat. |
| W7.11 | Kontrola kompletności: wykaz pozostawionych odwołań do usuniętego albo przemianowanego elementu w kodzie, importach, konfiguracji, dokumentacji i testach — w podglądzie i w wyniku. | Test: usunięcie pliku z importem w innym pliku wymienia ten import w obu krokach. |
| W7.12 | Operacja wieloplikowa działa na zasadzie wszystko albo nic. | Test: błąd w trzecim pliku przywraca dwa pierwsze. |
| W7.13 | Migawka przed każdą zmianą w katalogu sesji i dziennik operacji. | Po operacji istnieje migawka w `$DANACO_SESSION/native/safety/` oraz wpis dziennika z identyfikatorem, plikami i różnicą. |
| W7.14 | `Undo` cofa operację pojedynczą, wieloplikową i usunięcie; wykrywa konflikt, gdy plik zmienił się później. | Testy `Undo` dla trzech rodzajów operacji i dla konfliktu. |
| W7.15 | Usuwanie wyłącznie do kosza sesji. | `grep -rnE "rmSync|unlinkSync|rm\(|unlink\(" native/<program> --include=*.ts` poza testami wskazuje wyłącznie warstwę `native/safety`. |
| W7.16 | `Bash` i `PowerShell` odrzucają polecenia masowej edycji i usuwania (`sed -i`, `perl -pi`, `find -delete`, `rm -r`, przekierowanie nadpisujące) ze wskazaniem właściwego narzędzia. | Test strażnicy terminala dla każdego wzorca z `native/safety`. |
| W7.17 | Treść poboczna pozostaje nienaruszona. | Testy porównują skrót części pliku poza celem przed i po operacji. |

## 8. Nagłówek plików kodu

| Id | Wymaganie | Sprawdzenie |
|---|---|---|
| W8.1 | Każdy plik kodu w `native/` (także testy, skrypty, pliki pomiarowe, `tsconfig*.json`) zaczyna się od pierwszego znaku trzema wierszami nagłówka. | `bun core/scripts/check.ts headers` kończy się kodem 0. |
| W8.2 | Wiersz interpretera `#!` jest jedynym dopuszczalnym wierszem przed nagłówkiem. | Ta sama kontrola. |
| W8.3 | Przed nagłówkiem nie ma wiersza `// Danaco Agent […]` dopisywanego przez hook zapisu. | `grep -rlE "^// Danaco Agent \[" native --include=*.ts` zwraca pusty wynik przed rewizją. |
| W8.4 | W `native/` nie ma plików kodu, w których `//` nie jest komentarzem (`.py`, `.sh`, `.ps1`); katalog `fixtures` podlega tej samej kontroli (skrypt próbny w TypeScript z wierszem `#!`, próbki innych języków tworzy test w katalogu tymczasowym). | Ta sama kontrola nagłówków. |

Treść nagłówka:

```
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0
```

## 9. Licencja

| Id | Wymaganie | Sprawdzenie |
|---|---|---|
| W9.1 | `native/LICENSE` ma treść identyczną z `/danaco-nexus/danaco-projects/danaco-code/LICENSE`. | `cmp native/LICENSE /danaco-nexus/danaco-projects/danaco-code/LICENSE` (z katalogu repozytorium). |
| W9.2 | Każdy katalog z narzędziami (katalog programu i każdy podkatalog z własnym `index.ts`, który eksportuje tablicę `tools` albo pojedynczą definicję narzędzia) zawiera `LICENSE` i `PROGRAM.md`; plik `LICENSE` to wiersz `Narzędzia objęte tym plikiem licencji: A, B, C`, a po nim treść `native/LICENSE`. | `bun core/scripts/check.ts licenses` kończy się kodem 0. |
| W9.3 | Wiersz pierwszy wymienia narzędzia eksportowane z `index.ts` tego katalogu; narzędzie zdefiniowane w podkatalogu i dołączone do tablicy `tools` katalogu nadrzędnego należy do podkatalogu (kontrola wykrywa brak plików także bez tablicy `tools` w podkatalogu). | Ta sama kontrola; plik odtwarza `bun core/scripts/check.ts licenses --write-licenses`. |
| W9.4 | `PROGRAM.md` wskazuje plik licencji każdego narzędzia (wiersz „Licencja” i kolumna „Licencja”). | Przegląd manifestu; kontrola licencji. |

## 10. Nazwy

Pełne reguły: `/danaco-nexus/danaco-projects/danaco-code-mcp/native/docs/naming.md`.

| Id | Wymaganie | Sprawdzenie |
|---|---|---|
| N1 | Nazwa narzędzia w PascalCase, jeden człon, bez podkreślników, myślników i słów `Danaco`, `Shell`, `Job`. | `bun core/scripts/check.ts names` kończy się kodem 0. |
| N2 | Pierwszy człon należy do słownika rodzin albo nazwa jest na liście nazw bez rodziny. | Ta sama kontrola. |
| N3 | Narzędzie MCP `Jobs` nosi nazwę `Work`; identyfikatory zadań mają postać `work-N`; program `shell` nosi nazwę `terminal`. | `grep -rniE "\bjobs?\b|job[-_]|shell" native/<program>` wskazuje wyłącznie słowo `PowerShell` i odwołania do nazw MCP w `PROGRAM.md`. |
| N4 | Operacje na jednym pojęciu są poleceniami narzędzia (parametr `action`), nie osobnymi narzędziami. | Przegląd `index.ts`: liczba narzędzi programu zgodna z `naming.md`. |
| N5 | Parametry w snake_case (z wyjątkami zgodnymi z MCP), bez członów `job`, `jobs`, `shell`; każdy z opisem po polsku zakończonym wartością domyślną. | Kontrola nazw; przegląd schematu. |
| N6 | Opisy narzędzi, parametrów i poleceń po polsku z pełnymi znakami diakrytycznymi, bez słów `Danaco`, `Shell` i `Job` (dopuszczona nazwa zmiennej `DANACO_*` i ścieżka pliku). | Kontrola nazw; przegląd. |
| N7 | Każdy katalog z narzędziami ma `PROGRAM.md` (program, narzędzia, polecenia, nazwa MCP → nazwa natywna, plik licencji). | Kontrola licencji i przegląd manifestu. |
| N8 | Rejestr zawiera komplet 20 nowych narzędzi z `naming.md` oraz `Undo`. | `bun core/scripts/check.ts names --list`. |

## 11. Architektura

| Id | Wymaganie | Sprawdzenie |
|---|---|---|
| A1 | Kod MCP w Pythonie (katalogi `agents`, `core`, `cron`, `files`, `git`, `lsp`, `programs`, `session`, `shell`, `tasks`, `vm`, `web`, `build`) pozostaje bez zmian. | `git diff --stat danacotools-integration...<gałąź> -- . ':!native'` zwraca pusty wynik. |
| A2 | Repozytorium `/danaco-nexus/danaco-projects/danaco-code` jest tylko do odczytu. | `git -C /danaco-nexus/danaco-projects/danaco-code status --short` bez zmian po pracy. |
| A3 | Program importuje wyłącznie `native/core` i `native/safety`. | `grep -rnE "from \"\.\./\.\./?(files|terminal|web|tasks|session|agents|programs|vm|cron|lsp|git|verify)/" native/<program>` zwraca pusty wynik (poza własnym programem). |
| A4 | Zależność od innego programu jest interfejsem pobieranym przez `context.service`; w testach zaślepka. | Przegląd kodu i testów; wymagane połączenia opisane dla integratora. |
| A5 | Zależności wykonawcze spoza biblioteki standardowej Bun i Node są dopuszczone wyłącznie dla bibliotek programu `media` działających w procesie Code CLI: `tesseract.js`, `@hyzyla/pdfium`, `node-av-lgpl`, `sherpa-onnx-node` (decyzja Operatora: całość w procesie, ryzyko awarii procesu przyjęte, licencje bez dalszych działań, komunikat „Moduł <funkcja> niedostępny” zatwierdzony). Pozostałe programy nie mają zależności wykonawczych. | Sekcja `dependencies` w `native/package.json` zawiera wyłącznie te cztery pakiety w wersjach dokładnych; importują je tylko pliki `native/media/backends` i skrypt plików próbnych `native/media/tests/fixtures/make.ts`. |
| A6 | Kontrakt narzędzia zgodny z `/danaco-nexus/danaco-projects/danaco-code/src/tools/tool.ts` (`name`, `description`, `inputSchema`, `sideEffects`, `annotations`, `run(input, context)`). | Definicja przez `defineTool` albo `defineCommandTool`. |
| A7 | Każdy katalog z narzędziami eksportuje z `index.ts` tablicę `tools`. | `bun core/scripts/check.ts names --list` wymienia narzędzia katalogu. |
| A8 | Odczyt i zapis pliku poprzedza `context.guard.check`; ścieżki chronione i sekrety nie trafiają do wyniku. | Test ze ścieżką chronioną oczekuje `ERR protected_path`; wynik z sekretem ma `[MASKED: rodzaj]`. |
| A9 | Skutek uboczny poprzedza prośba `context.permission`. | Przegląd kodu narzędzi o `sideEffects` innym niż `read`. |

## 12. Testy i jakość kodu

| Id | Wymaganie | Sprawdzenie |
|---|---|---|
| T1 | Testy w `tests/*.test.ts` katalogu programu; katalog sesji testu jest katalogiem tymczasowym w `$TMPDIR`. | `bun test <program>`; testy używają `createHarness`. |
| T2 | Pokrycie instrukcji: 90% dla `core`, `safety` i narzędzi zapisu, 80% dla pozostałych. | `bun test <program> --coverage`. |
| T3 | Kontrola typów bez błędów. | `bun run typecheck` kończy się kodem 0. |
| T4 | Testy nie korzystają z sieci, nie uruchamiają maszyn wirtualnych ani agentów; zależności zewnętrzne zastępuje zaślepka. | Przegląd testów. |
| T5 | Nazwy opisują funkcję; komentarze krótkie i formalne po polsku (pojedynczy do 350 znaków, udział komentarzy poniżej 20% znaków pliku); bez zakomentowanego kodu i logów diagnostycznych. | Hook zapisu środowiska; przegląd. |
| T6 | Złożoność cyklomatyczna funkcji najwyżej 15. | `CodeAnalyze` albo przegląd funkcji z wieloma rozgałęzieniami. |
| T7 | W kodzie brak sekretów. | `GitReview` albo przegląd różnic przed rewizją. |

## 13. Rewizje i scalenie

| Id | Wymaganie | Sprawdzenie |
|---|---|---|
| R1 | Komunikat w formacie Conventional Commits 1.0.0: `<type>(<scope>): <subject>`, temat po polsku, tryb rozkazujący, małe litery, bez kropki. | `git log --format=%s danacotools-integration..<gałąź>`. |
| R2 | Rewizja podpisana (`git commit -s`) ze stopką `Co-Authored-By: Danaco Agent in Danaco Code CLI [danaco-agent-5-0] <support@danaco-group.pl>`. | `git log --format=%B`. |
| R3 | Rewizja obejmuje wyłącznie ścieżki przydzielone autorowi. | `git diff --stat danacotools-integration...<gałąź>`. |
| R4 | Gałąź `main` bez zmian; nic nie jest wypychane do repozytorium zdalnego. | `git log main -1` oraz `git status -sb`. |
| R5 | Przed rewizją przechodzą: testy własne, kontrola typów, `bun core/scripts/check.ts all`. | Kody wyjścia 0. |

## 14. Katalog narzędzi z ładowaniem na żądanie

Standard plików: `/danaco-nexus/danaco-projects/danaco-code-mcp/native/plugins/README.md`. Mechanizm: `/danaco-nexus/danaco-projects/danaco-code-mcp/native/core/README.md`, sekcja 12.

| Nr | Wymaganie | Sprawdzenie |
|---|---|---|
| K1 | Na starcie sesji agent dostaje pełny wykaz narzędzi wyłącznie z opisami krótkimi do 350 znaków (limit twardy 500), bez parametrów. | `executor.catalog()`; testy `core/tests/catalog.test.ts` i `tests/catalog.test.ts`. |
| K2 | Pełny schemat i skill narzędzia są doręczane jednym zdarzeniem `definition` przy pierwszym wywołaniu w sesji; wywołanie z poprawnymi argumentami wykonuje się od razu. | Test „ładuje schemat i skill raz i wykonuje się bez dodatkowej rundy”. |
| K3 | Błędne argumenty zwracają schemat z wykazem błędów; kolejne wywołania niczego nie ładują ponownie; stan załadowania jest trwały w katalogu sesji. | Testy „błędne argumenty…” i „stan załadowania przetrwa ponowne uruchomienie…”. |
| K4 | Agent może pobrać definicję bez wykonania (`{"definition": true}`), a Code CLI ponawia doręczenie po kompakcji (`executor.compacted`). | Testy „jawna prośba…” i „kompakcja…”. |
| K5 | Zdarzenie `definition` ma własny limit i plik pełnej treści; limit 1000 znaków wyniku pozostaje bez zmian. | Test „limity zdarzenia ucinają skill i całość…”. |
| K6 | Każde narzędzie ma opis krótki od 40 do 350 znaków, `schema.json` generowany z kodu i `SKILL.md` z siedmioma sekcjami standardu; każda rodzina i każdy program z narzędziami bez rodziny ma plugin z `plugin.json` i `LICENSE`. | `bun core/scripts/check.ts all` (kontrola pluginów zawsze w trybie ścisłym, kod 0); `bun core/scripts/plugins.ts --check` kończy się kodem 1 przy opisie krótkim ponad 350 znaków także bez `--strict`; test „każde narzędzie rejestru ma opis krótki do 350 znaków, schemat z pluginu zgodny z kodem i kompletny skill” w `tests/catalog.test.ts`. |
| K7 | Pliki generowane są zgodne z kodem. | `bun core/scripts/plugins.ts --check` (kod 0); część `plugins` w `bun core/scripts/check.ts all`. |
| K8 | Brak treści pisanej ręcznie (opis krótki, pole `related`, skill, pola opisowe pluginu) jest naruszeniem kontroli zbiorczej, a nie uwagą. | `bun core/scripts/check.ts all` kończy się kodem 1 przy każdym braku; testy „skrypt kontroli” w `core/tests/checks.test.ts` i „skrypty generatora i kontroli” w `core/tests/catalog.test.ts`. |
| K9 | Plugin o co najmniej dwóch narzędziach ma tabelę doboru narzędzia (pole `selection`) i może mieć zasady wspólne (pole `rules`); obie trafiają do `README.md` pluginu. | Test „tabela doboru i zasady wspólne z plugin.source.json trafiają do README pluginu i są sprawdzane”. |
| K10 | Wykaz startowy obejmuje komplet narzędzi rejestru, opisy krótkie nie powtarzają się, a pierwsze wywołanie każdego narzędzia doręcza schemat i skill dokładnie raz. | Testy zbiorcze w `tests/catalog.test.ts`: „każde narzędzie rejestru…” oraz „pierwsze wywołanie każdego narzędzia doręcza schemat i skill dokładnie raz, kolejne sam schemat” (130 narzędzi). |
| K11 | Wykaz startowy jest wielokrotnie mniejszy od sumy pełnych definicji. | `bun core/scripts/plugins.ts measure`; stan w `native/docs/acceptance.md`, sekcja 13. |

## 15. Stan Operatora: integralność, poufność i rola

Mechanizm: `/danaco-nexus/danaco-projects/danaco-code-mcp/native/core/README.md`, sekcje 4.3, 13 i 14. Stan Operatora to kolejka promptów (`prompt-query/queue.json`), rejestr ustaleń (`sub-assist/ledger/ledger.json`) i stan okien asystentów (`sub-assist/<okno>/state.json`) w `$DANACO_SESSION/native`.

| Nr | Wymaganie | Sprawdzenie |
|---|---|---|
| O1 | Zmiany kolejki, rejestru ustaleń i trybów asystentów pochodzą wyłącznie od Operatora albo od koordynatora w zakresie mu przyznanym. Ochrona nie polega na rozpoznaniu ścieżki w poleceniu. | Testy `core/tests/seal.test.ts`, `prompt-query/tests/seal.test.ts`, `tests/seal.test.ts`: zapis bezpośredni z procesu potomnego ze ścieżką zakodowaną. |
| O2 | Integralność zapewnia pieczęć rdzenia zawsze: każdy zapis uprawnionego kodu niesie kod uwierzytelniający liczony kluczem trzymanym wyłącznie w pamięci procesu Code CLI; każdy odczyt go weryfikuje; plik zmieniony poza uprawnionym kodem jest odrzucany i zastępowany ostatnią wersją zapieczętowaną. | `grep -rn "sealedFile" native/prompt-query native/sub-assist --include=*.ts` wskazuje magazyny `store.ts`, `shared/window.ts`, `guard/ledger.ts`; testy z O1. |
| O3 | Pozycja kolejki o niezgodnej pieczęci nigdy nie jest wydawana; tryb asystenta i rejestr ustaleń o niezgodnej pieczęci nie są stosowane. | Testy „pozycja zmieniona poza uprawnionym kodem nie jest wydawana…” i „kolejka, rejestr ustaleń i tryb asystenta zmienione z procesu potomnego…”. |
| O4 | Odrzucona zmiana trafia do dziennika audytu (`seal_violation`) i do Operatora: zdarzenie `escalation` kanału doręczeń (rola Operatora), zdarzenie `integrity_violation` w oknach bocznych, ostrzeżenie pulpitu `Status`. | Test `tests/seal.test.ts`. |
| O5 | Klucz pieczęci nie jest zapisywany na dysk ani przekazywany procesom potomnym. Po restarcie procesu stan zgodny z kopią wzorcową jest pieczętowany ponownie; stan różny od kopii wzorcowej wraca do kopii wzorcowej. | Testy „restart procesu…” i „klucz pieczęci nie trafia do katalogu sesji ani do środowiska procesu”. |
| O6 | Poufność treści kolejki i stanu asystentów wobec procesów terminala zapewnia wyłącznie izolacja procesów (`DANACO_TOOLS_TERMINAL_ISOLATION`, domyślnie `auto`: włączona, gdy samosprawdzenie rdzenia ją potwierdziło). Brak izolacji jest widoczny w pulpicie `Status`; ustawienie `on` odrzuca polecenie bez izolacji. | Testy „izolacja terminala…”, „izolacja wyłączona ustawieniem…”, „izolacja wymagana ustawieniem…” w `tests/seal.test.ts`. |
| O7 | Granica ochrony jest udokumentowana: pieczęć nie zapewnia poufności; zmiana pliku i kopii wzorcowej wykonana, gdy żaden proces nie trzyma pieczęci, nie jest wykrywalna; izolacja obejmuje `Bash` i `PowerShell`, a programy z bitem setuid w niej nie działają; konto z uprawnieniami administratora omija każdą warstwę. | `native/core/README.md` sekcje 13 i 14; `native/prompt-query/README.md` sekcja 4; `native/sub-assist/README.md` sekcja 5.16; `native/terminal/README.md`. |
| O8 | Rola Operatora nigdy nie pochodzi od modelu. Wywołanie narzędzia zgłoszone przez model asystenta bocznego ma wyłącznie upoważnienie `assistant` z nazwą asystenta; kolejka przyjmuje od koordynatora odczyt, dodanie pozycji i zmianę kolejności. | `grep -n 'role: "operator"' native/index.ts` wskazuje wyłącznie `Native.operator`; testy „upoważnienie asystenta nie obejmuje…” i „wywołanie narzędzia zgłoszone przez model asystenta…”. |
| O9 | Pozycja kolejki dodana przez koordynatora ma trwałe pochodzenie `origin: "SubcorAssist"`, jest oznaczona w wykazie kolejki, a przy wydaniu ma nagłówek koordynatora i zdarzenie `assistant`, nie `operator`. | Testy `prompt-query/tests/assistant.test.ts` i `tests/prompt.test.ts`. |
| O10 | Każda interwencja asystenta nadzorującego wskazuje podstawę: obowiązującą pozycję rejestru ustaleń albo regułę stałą roli z zamkniętego wykazu `FIXED_RULES`. Zatrzymanie, cofnięcie i korekta bez podstawy nie są wykonywane; ich treść trafia do Operatora jako eskalacja. Nagłówek korekty i wpis audytu zawsze podają podstawę. | Test `sub-assist/tests/basis.test.ts`. |

## 16. Maszyny wirtualne: formy pracy i dokumentacja

| Id | Wymaganie | Sprawdzenie |
|---|---|---|
| V1 | Każde z czterech środowisk (`linux`, `windows`, `android`, `design-studio`) działa w formie `local` (kontener-maszyna na hoście Code CLI) i `cloud` (maszyny chmury środowiska protokołem maszyn Danaco); formę wybiera pole `form`, bez pola forma z rejestru sesji, potem `DANACO_TOOLS_VM_FORM_DEFAULT` (`auto`, `local`, `cloud`). | `bun test vm/tests/forms.test.ts`; schemat każdego narzędzia `Vm<Pula><Operacja>` ma pole `form`. |
| V2 | Konfiguracja form leży w gałęziach `DANACO_TOOLS_VM_*` (wspólna), `DANACO_VM_LOCAL_*` i `DANACO_VM_CLOUD_*`; żadna zmienna nie wyłącza formy, a liczby, ścieżki, adresy, obrazy i programy mają wartości domyślne w obiektach ustawień. | `bun test vm/tests/contract.test.ts`; `grep -rn "readBranch(" native/vm --include=*.ts`. |
| V3 | Forma niedostępna na hoście daje wynik błędu z kodem `DANACO_TOOLS_VM_UNAVAILABLE_CODE` (69), powodami i stanem drugiej formy, bez wykonania operacji. | `bun test vm/tests/forms.test.ts vm/tests/pools.test.ts vm/tests/local-core.test.ts`. |
| V4 | Token chmury nie trafia do środowiska procesów, dziennika, notatek, rozliczenia ani wyniku. | `bun test vm/tests/cloud-transport.test.ts`. |
| V5 | Skill każdego z 43 narzędzi programu `vm` ma sekcję „Formy pracy” z podsekcjami formy lokalnej i chmury oraz przykłady wywołań obu form zgodne ze schematem (`VmCatalog`: sekcja bez przykładów `form`). | `bun test vm/tests/documentation.test.ts`. |
| V6 | Dokumentacja ośmiu trybów leży w `native/vm/guides/<środowisko>-<forma>.md` (kopia w Code CLI przez `scripts/tools-import.ts`), ma rozdziały 1–6 standardu dokumentacji i wymienia każdą zmienną swoich gałęzi z wartością domyślną z kodu. | `bun test vm/tests/documentation.test.ts`. |
| V7 | `Vm<Pula>Info` zapisuje w `$DANACO_SESSION/native/vm/guides/` dokumentację środowiska dla formy z pola `form`, bez pola dla obu form; `section` zwraca rozdział dokumentacji, gdy skill maszyny nie ma sekcji. | `bun test vm/tests/guides.test.ts`. |
| V8 | Testy programu `vm` nie uruchamiają kontenerów ani maszyn i nie łączą się z `/run/danaco-vm-broker/api.sock` ani z siecią: programy zastępcze w `$TMPDIR` na początku `PATH`, serwery zastępcze `Bun.listen` i `Bun.serve` na gnieździe uniksowym w `$TMPDIR` albo na `127.0.0.1`. | Przegląd `vm/tests/helpers.ts`, `vm/tests/local-helpers.ts`, `vm/tests/cloud-server.ts`. |
