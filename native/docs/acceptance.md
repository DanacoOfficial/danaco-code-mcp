<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
# Odbiór narzędzi natywnych Danaco Code CLI

Dokument podaje stan katalogu `/danaco-nexus/danaco-projects/danaco-code-mcp/native/` na gałęzi `danacotools-integration` po przebiegu końcowym z 19.11.2026. Wszystkie liczby pochodzą z poleceń wykonanych w tym przebiegu w katalogu `/danaco-nexus/danaco-projects/danaco-code-mcp-worktrees/integration/native` po wczytaniu `/etc/profile.d/51-danaco-cache.sh` (Bun 1.4.2, TypeScript 7.0.2). Rewizja wyjściowa przebiegu: `17d85aa`.

## 1. Rejestr narzędzi

Rejestr zbiorczy `native/index.ts` zawiera 130 narzędzi w 16 programach (odczyt eksportu `programs`). Stan obejmuje scalenie programów zbudowanych poza przebiegiem poprawek (sekcja 10).

| Program | Narzędzia | Wykaz |
|---|---|---|
| `safety` | 1 | `Undo` |
| `files` | 8 | `Read`, `SearchFile`, `SearchContent`, `Stat`, `Write`, `Edit`, `NotebookEdit`, `Delete` |
| `terminal` | 4 | `Bash`, `PowerShell`, `Work`, `Monitor` |
| `web` | 2 | `Fetch`, `SearchWeb` |
| `tasks` | 5 | `TaskCreate`, `TaskGet`, `TaskList`, `TaskUpdate`, `TaskDispatch` |
| `session` | 9 | `Report`, `Status`, `SessionCost`, `SessionAudit`, `SessionPolicy`, `SessionAttach`, `SessionWorkspace`, `SessionCheckpoint`, `SessionRewind` |
| `agents` | 11 | `AgentStart`, `AgentResult`, `AgentSend`, `AgentStop`, `AgentList`, `AgentWorkflow`, `AgentWait`, `AgentHandback`, `AgentReview`, `AgentMerge`, `AgentDebug` |
| `programs` | 20 | `SearchPrograms`, `ProgramsCatalog`, `ProgramsDescribe`, `ProgramsRun`, `Programs3d`, `ProgramsAi`, `ProgramsAudio`, `ProgramsCode`, `ProgramsOwn`, `ProgramsData`, `ProgramsDevops`, `ProgramsDiagnostics`, `ProgramsDocuments`, `ProgramsGraphics`, `ProgramsImages`, `ProgramsMobile`, `ProgramsSecurity`, `ProgramsTests`, `ProgramsVideo`, `ProgramsWeb` |
| `vm` | 43 | `VmCatalog`, `VmLinuxInfo`, `VmLinuxStatus`, `VmLinuxStart`, `VmLinuxStop`, `VmLinuxExec`, `VmLinuxUpload`, `VmLinuxGet`, `VmWindowsInfo`, `VmWindowsStatus`, `VmWindowsStart`, `VmWindowsStop`, `VmWindowsExec`, `VmWindowsUpload`, `VmWindowsGet`, `VmWindowsScreenshot`, `VmWindowsInput`, `VmAndroidInfo`, `VmAndroidStatus`, `VmAndroidStart`, `VmAndroidStop`, `VmAndroidExec`, `VmAndroidUpload`, `VmAndroidGet`, `VmAndroidScreenshot`, `VmAndroidInput`, `VmAndroidInstall`, `VmAndroidRun`, `VmAndroidUi`, `VmAndroidLogcat`, `VmDesignStudioInfo`, `VmDesignStudioStatus`, `VmDesignStudioStart`, `VmDesignStudioStop`, `VmDesignStudioExec`, `VmDesignStudioUpload`, `VmDesignStudioGet`, `VmDesignStudioScreenshot`, `VmDesignStudioInput`, `VmDesignStudioSheet`, `VmDesignStudioRender`, `VmDesignStudioPreview`, `VmDesignStudioProfile` |
| `cron` | 3 | `CronCreate`, `CronList`, `CronDelete` |
| `lsp` | 4 | `Lsp`, `SearchCode`, `CodeRename`, `CodeProfile` |
| `git` | 9 | `GitStatus`, `GitDiff`, `GitLog`, `GitShow`, `GitBranch`, `GitCommit`, `GitCheckpoint`, `GitStage`, `GitReview` |
| `verify` | 5 | `TestRun`, `TestGate`, `EvidenceRecord`, `EvidenceVerify`, `CodeAnalyze` |
| `prompt-query` | 1 | `PromptQuery` |
| `sub-assist` | 3 | `SubpromAssist`, `SubcorAssist`, `SubverAssist` |
| `media` | 2 | `MediaRead`, `MediaVoice` |
| razem: 16 | 130 | |

Ze 130 narzędzi 98 ma odpowiednik w serwerze MCP; 32 są nowe (`Undo`, `Delete`, `TaskDispatch`, `SessionCost`, `SessionAudit`, `SessionPolicy`, `AgentWorkflow`, `AgentWait`, `AgentHandback`, `AgentReview`, `AgentMerge`, `CodeRename`, `CodeProfile`, `GitCheckpoint`, `GitStage`, `GitReview`, `TestRun`, `TestGate`, `EvidenceRecord`, `EvidenceVerify`, `CodeAnalyze`, `PromptQuery`, `SubpromAssist`, `SubcorAssist`, `SubverAssist`, `SessionAttach`, `SessionWorkspace`, `SessionCheckpoint`, `SessionRewind`, `AgentDebug`, `MediaRead`, `MediaVoice`). Program `prompt-assist` z narzędziem `PromptAssist` został usunięty: zastąpił go program `sub-assist`.

## 2. Kontrola typów

| Polecenie | Wynik |
|---|---|
| `tsc --noEmit -p tsconfig.json` | kod 0, bez komunikatów |

## 3. Testy i pokrycie

Polecenie `bun test --coverage --coverage-reporter=lcov` po scaleniu programów dodatkowych: 2245 testów zaliczonych, 0 niezaliczonych, 0 pominiętych, 164 plików testów, 16923 sprawdzeń, czas 119,20 s. Testy modułów rzeczywistych programu `media` działają na katalogu zasobów przygotowanym poleceniem `bun media/assets/prepare.ts`; bez zasobów są pomijane z komunikatem. Wykaz katalogów `$TMPDIR` przed testami i po testach jest równy (testy nie zostawiają katalogów).

Pokrycie liczone z raportu `lcov` dla plików kodu poza testami, pogrupowane według katalogu programu. Katalog `tests` zawiera testy zbiorcze rejestru i połączeń między programami oraz testy odtwarzające rund weryfikacji; `bench` jest narzędziem pomiarowym, nie programem rejestru.

| Katalog | Pliki testów | Testy zaliczone | Testy niezaliczone | Pokrycie wierszy | Pokrycie funkcji |
|---|---|---|---|---|---|
| `core` | 11 | 204 | 0 | 99,28% (4022 z 4051) | 96,17% (829 z 862) |
| `safety` | 11 | 143 | 0 | 99,89% (2821 z 2824) | 98,60% (562 z 570) |
| `files` | 16 | 273 | 0 | 98,73% (4119 z 4172) | 98,76% (797 z 807) |
| `terminal` | 12 | 286 | 0 | 99,15% (3153 z 3180) | 98,28% (571 z 581) |
| `web` | 6 | 66 | 0 | 97,80% (2442 z 2497) | 94,06% (412 z 438) |
| `tasks` | 3 | 52 | 0 | 99,80% (2022 z 2026) | 98,95% (469 z 474) |
| `session` | 15 | 152 | 0 | 99,07% (4452 z 4494) | 98,52% (998 z 1013) |
| `agents` | 14 | 176 | 0 | 99,38% (4192 z 4218) | 98,44% (823 z 836) |
| `programs` | 8 | 65 | 0 | 99,22% (1275 z 1285) | 98,58% (277 z 281) |
| `vm` | 6 | 49 | 0 | 99,63% (1873 z 1880) | 99,72% (357 z 358) |
| `cron` | 3 | 47 | 0 | 99,28% (832 z 838) | 99,29% (140 z 141) |
| `lsp` | 7 | 81 | 0 | 99,46% (2572 z 2586) | 98,56% (684 z 694) |
| `git` | 5 | 57 | 0 | 99,20% (2109 z 2126) | 99,42% (514 z 517) |
| `verify` | 9 | 94 | 0 | 99,13% (2732 z 2756) | 98,82% (502 z 508) |
| `prompt-query` | 5 | 43 | 0 | 98,99% (685 z 692) | 98,40% (184 z 187) |
| `sub-assist` | 17 | 238 | 0 | 99,69% (3843 z 3855) | 98,01% (888 z 906) |
| `media` | 5 | 58 | 0 | 99,29% (2112 z 2127) | 97,00% (421 z 434) |
| `bench` | 3 | 29 | 0 | 99,70% (993 z 996) | 96,12% (223 z 232) |
| `tests` | 8 | 132 | 0 | — | — |
| `index.ts`, `services.ts` | — | — | — | 94,58% (523 z 553) | 84,76% (139 z 164) |
| razem | 164 | 2245 | 0 | 99,19% (46777 z 47161) | 97,87% (9792 z 10005) |

Złożoność cyklomatyczna: funkcja `functionComplexities` programu `verify` na 433 plikach kodu poza testami daje 9392 funkcje, w tym 0 ponad próg 15.

## 4. Kontrola nazw, nagłówków i licencji

| Polecenie | Wynik |
|---|---|
| `bun core/scripts/check.ts all` | kod 0: `OK (names, headers, licenses): 130 narzędzi w 16 programach` |

Katalogi z narzędziami mają pliki `PROGRAM.md` (29) i `LICENSE` (29); osobno istnieje `native/LICENSE`. Żaden plik `.ts`, `.md` ani `.json` w `native/` nie zawiera dopisku hooka zapisu środowiska.

## 5. Pomiar względem serwera MCP

Narzędzie `native/bench/run.ts` uruchomiono trzy razy z rzędu; każdy przebieg wykonuje dla każdego ze 120 scenariuszy 1 wywołanie rozgrzewające i 7 pomiarów (3 dla `PowerShell` i zadania w tle) i podaje medianę. Raport `/danaco-nexus/danaco-projects/danaco-code-mcp/native/docs/benchmark.md` oraz `benchmark.json` zawiera przebieg trzeci. Tabele poniżej podają medianę z trzech przebiegów, dlatego liczby narzędzi przy progu 2× różnią się od raportu o narzędzia, których iloraz leży przy samym progu.

| Wielkość | Przebieg 1 | Przebieg 2 | Przebieg 3 (raport) | Mediana z trzech |
|---|---|---|---|---|
| narzędzia zmierzone po obu stronach | 97 | 97 | 97 | 97 |
| przyspieszenie co najmniej 2× | 67 | 65 | 68 | 66 |
| poniżej 2× | 30 | 32 | 29 | 31 |
| wolniejsze od MCP | 1 | 1 | 1 | 1 |
| mediana przyspieszenia | 2,63× | 2,63× | 2,65× | 2,66× |
| mediana oszczędności znaków | 2,29× | 2,29× | 2,29× | 2,29× |
| wynik dłuższy niż w MCP | 8 | 8 | 8 | 8 |

Mediana czasu do zwrotu sterowania po stronie natywnej: 0,143 ms. Bez pomiaru pozostaje 1 z 98 narzędzi mających odpowiednik MCP: `AgentStart` (strona MCP uruchamia agenta wyłącznie rzeczywistą turą modelu przez Code CLI).

### 5.1. Narzędzie wolniejsze od MCP

| Narzędzie | MCP doręczenie (ms) | Natywne doręczenie (ms) | Przyspieszenie | Przyczyna |
|---|---|---|---|---|
| `Edit` | 2,13 | 1858,62 | 0,001 | Scenariusze zmieniają plik `.ts`. Po zapisie narzędzie czeka na diagnostykę serwera języka (interfejs `lsp`, cisza serwera `DANACO_TOOLS_LSP_DIAGNOSTICS_QUIET_MS`, domyślnie 1500 ms), bo nowy błąd diagnostyki powoduje samoczynne wycofanie zapisu (wymaganie 5). Sterowanie wraca po 0,23 ms; opóźniony jest wynik. Plik bez serwera języka (`.txt`, `.md`) jest zapisywany w 1–2 ms. Diagnostyka zostaje w wyniku zapisu (decyzja Operatora nr 11, wariant D); krótsza cisza dla szybkiego serwera języka skraca czas wyniku. |

### 5.2. Narzędzia poniżej orientacyjnego dwukrotnego przyspieszenia

Mediana z trzech przebiegów; czasy w milisekundach. Przyczyny każdego narzędzia podaje raport (pole `remarks` pliku scenariuszy).

| Narzędzie | MCP doręczenie | Natywne doręczenie | Przyspieszenie | Oszczędność znaków |
|---|---|---|---|---|
| `VmWindowsStop` | 2,90 | 2,76 | 1,04 | 0,33 |
| `VmDesignStudioProfile` | 2,69 | 2,48 | 1,06 | 0,89 |
| `VmLinuxStop` | 2,88 | 2,70 | 1,07 | 0,33 |
| `VmDesignStudioStop` | 2,83 | 2,62 | 1,08 | 0,31 |
| `AgentStop` | 0,42 | 0,25 | 1,56 | 1,58 |
| `AgentSend` | 0,42 | 0,25 | 1,64 | 1,58 |
| `CronDelete` | 0,96 | 0,57 | 1,66 | 1,38 |
| `VmDesignStudioGet` | 3,75 | 2,23 | 1,69 | 1,05 |
| `VmAndroidGet` | 3,76 | 2,22 | 1,70 | 1,05 |
| `VmAndroidRun` | 2,63 | 1,52 | 1,72 | 1,84 |
| `VmLinuxGet` | 3,72 | 2,09 | 1,74 | 1,06 |
| `VmAndroidInput` | 3,54 | 2,01 | 1,77 | 9,00 |
| `VmWindowsGet` | 3,87 | 2,14 | 1,79 | 1,06 |
| `AgentResult` | 0,42 | 0,24 | 1,79 | 1,58 |
| `VmAndroidLogcat` | 3,68 | 2,06 | 1,80 | 1,69 |
| `VmDesignStudioUpload` | 2,74 | 1,51 | 1,82 | 0,94 |
| `VmWindowsUpload` | 2,82 | 1,55 | 1,82 | 0,95 |
| `VmAndroidStop` | 2,81 | 1,51 | 1,83 | 0,38 |
| `VmAndroidUpload` | 2,75 | 1,49 | 1,85 | 0,94 |
| `VmAndroidUi` | 3,75 | 2,05 | 1,86 | 2,94 |
| `Bash` | 40,06 | 28,73 | 1,89 | 9,01 |
| `VmDesignStudioSheet` | 3,85 | 2,02 | 1,89 | 1,91 |
| `SearchContent` | 5,64 | 2,98 | 1,90 | 3,30 |
| `VmDesignStudioRender` | 3,65 | 1,94 | 1,90 | 2,63 |
| `VmWindowsScreenshot` | 4,06 | 2,11 | 1,91 | 12,13 |
| `VmAndroidScreenshot` | 3,98 | 2,12 | 1,93 | 12,13 |
| `VmDesignStudioPreview` | 3,83 | 1,98 | 1,93 | 1,84 |
| `AgentList` | 0,49 | 0,23 | 1,95 | 7,03 |
| `VmDesignStudioScreenshot` | 4,04 | 2,08 | 1,95 | 11,79 |
| `NotebookEdit` | 1,49 | 0,78 | 1,97 | 1,18 |

Grupy przyczyn:

| Grupa | Narzędzia | Przyczyna |
|---|---|---|
| zatrzymanie maszyny | `VmWindowsStop`, `VmLinuxStop`, `VmDesignStudioStop`, `VmAndroidStop` | dwa kroki (plan z wykazem niepobranych plików i wykonanie z kontrolą aktualności wykazu) dają dodatkowe wywołania klienta maszyn; MCP zatrzymuje jednym wywołaniem bez kontroli |
| pozostałe narzędzia maszyn | `Vm*Get`, `Vm*Upload`, `Vm*Screenshot`, `VmAndroidRun`, `VmAndroidInput`, `VmAndroidLogcat`, `VmAndroidUi`, `VmDesignStudioProfile`, `VmDesignStudioSheet`, `VmDesignStudioRender`, `VmDesignStudioPreview` | pomiar z zamiennikiem klienta maszyn: uruchomienie zamiennika (1–2 ms) jest jednakowe po obu stronach, więc iloraz opisuje narzut narzędzia; z rzeczywistym klientem czas wyznacza maszyna. `Get` i `Upload` liczą dodatkowo skróty plików |
| ścieżka odmowy poniżej 0,6 ms | `AgentStop`, `AgentSend`, `AgentResult`, `AgentList` | obie strony odpowiadają poniżej 0,6 ms, iloraz jest na poziomie rozrzutu pomiaru; pełna ścieżka wymaga pracującego agenta Code CLI |
| czas procesu zewnętrznego | `Bash`, `SearchContent` | scenariusz zadania w tle trwa ok. 80 ms po obu stronach (czas polecenia); czas `SearchContent` wyznacza proces `rg`, jednakowy po obu stronach |
| kroki bezpieczeństwa | `CronDelete`, `NotebookEdit` | kosz sesji i wpis dziennika operacji (`Undo`); kontrola składni Pythona zamienianej komórki, której MCP nie wykonuje |

### 5.3. Narzędzia z wynikiem dłuższym niż MCP

| Narzędzie | MCP znaki | Natywne znaki | Oszczędność znaków | Przyczyna |
|---|---|---|---|---|
| `VmDesignStudioStop` | 89 | 288 | 0,31 | zatrzymanie w dwóch krokach: plan z identyfikatorem i wykazem niepobranych plików oraz potwierdzenie wykonania |
| `VmLinuxStop` | 89 | 268 | 0,33 | jak wyżej |
| `VmWindowsStop` | 89 | 274 | 0,33 | jak wyżej |
| `VmAndroidStop` | 89 | 235 | 0,38 | jak wyżej (plan bez wykazu plików) |
| `VmDesignStudioProfile` | 76 | 85 | 0,89 | wynik dopisuje stan gotowości profilu |
| `VmAndroidUpload` | 163 | 173 | 0,94 | wynik podaje liczbę i rozmiar wysłanych plików oraz ścieżkę wykazu w katalogu sesji |
| `VmDesignStudioUpload` | 163 | 173 | 0,94 | jak wyżej |
| `VmWindowsUpload` | 163 | 171 | 0,95 | jak wyżej |

## 6. Stan spraw z przebiegu budowy i przeglądu

| Źródło | Pozycje | Zamknięte | Otwarte |
|---|---|---|---|
| zgłoszenia agentów budowy (`native/docs/open-issues.md` w rewizji `5a703b5`) | 263 | 204 | 59 |
| `native/docs/review.md`, ustalenia R1–R16 | 16 | 16 | 0 |
| `native/docs/review.md`, ustalenia O1–O15 | 15 | 11 | 4 (O10, O11, O13, O14) |
| rundy 1–3 weryfikacji niezależnej (`review.md`, sekcje 7–9) | tabele ustaleń trzech rund | wszystkie poza jednym | runda 3: ustalenie 6 (częściowo) |

Pozycje otwarte zgłoszeń agentów budowy powtarzały te same sprawy w kilku sekcjach; sekcja 7 podaje je bez powtórzeń. Plik `native/docs/open-issues.md` wymienia wyłącznie decyzje Operatora nadal otwarte, z numerami kart; pełny wykaz zgłoszeń z polem stanu daje `git show 5a703b5:native/docs/open-issues.md`.

## 7. Sprawy otwarte według przyczyny

### 7.1. Wymaga Code CLI

| Nr | Sprawa |
|---|---|
| C1 | Przebieg z rzeczywistym Code CLI: flagi wiersza poleceń agenta, adaptery programu `agents`, `AgentReview` i `AgentMerge` z rzeczywistymi agentami, pełna ścieżka `AgentResult`, `AgentSend`, `AgentStop` oraz pomiar `AgentStart`. Testy używają mocka `native/agents/tests/fixtures/fake-cli.ts` (O10). |
| C2 | `AgentHandback`: wspólny `DANACO_SESSION` procesu agenta i sesji zlecającej wymaga potwierdzenia. |
| C3 | `AgentSend` bez `interrupt`: doręczenie wiadomości między krokami tury; Code CLI ustawia wiersz wejścia strumieniowego w kolejce za bieżącą turą. |
| C4 | Ograniczenie zapisu agenta: zmienne `DANACO_WRITE_SCOPE` i `DANACO_SUBAGENT_NUMBER` są przekazywane, egzekwuje je Code CLI. |
| C5 | Kolejka tur agenta przy kilku procesach Code CLI w jednej sesji (`AgentSend` zwraca `busy`). |
| C6 | Interfejsy podawane w opcjach `createNative`: `usage`, `hooks`, `permissionPreview`, `vm_backends`, `sub_assist_model`, `sub_assist_main_context`, `sub_assist_window`. Bez nich `SessionCost` podaje szacunek, `SessionPolicy` ocenę częściową, a narzędzia `Vm*` używają backendów wbudowanych obu form (`createBackends`: forma lokalna na hoście Code CLI i cztery chmury maszyn Danaco). |
| C7 | Adapter `ToolResult.text` na widok oraz `emit(notatka)` na `emit(view)`. |
| C8 | Bramka uprawnień: odmowa prośbom z `outside_scope=true`, od której zależy `DANACO_TOOLS_FILES_WRITE_SCOPE`. |
| C9 | Proces odłączony od zadania bez znacznika zadania (runda 3, ustalenie 6): grupa kontrolna albo proces nadrzędny przejmujący osierocone procesy. |
| C10 | Granica oceny statycznej poleceń terminala: sandbox albo inne konto systemowe dla poleceń oraz limit czasu Operatora. |
| C11 | Odnośniki do zasobów, prompty skilli i podgląd obrazu wyniku `ProgramsRun` (pojęcia protokołu MCP bez odpowiednika w rdzeniu). |

### 7.2. Wymaga klienta okienkowego

| Nr | Sprawa |
|---|---|
| K1 | Panel zadań: odbiór zdarzenia zmiany z pola `data` wyników narzędzi `Task*`. |
| K2 | Panel maszyn: odbiór pola `data` (`pool`, `vm_session`, `state`) wyników `Start`, `Stop`, `Status`. |
| K3 | Podgląd pobrań: odbiór `view` i `data.preview` wyników `Fetch` i `SearchWeb`. |

### 7.3. Decyzja Operatora

Wykaz z numerami kart: `native/docs/open-issues.md`; decyzje z odbioru narzędzi: sekcja 8.

### 7.4. Inna

| Nr | Sprawa | Przyczyna |
|---|---|---|
| I1 | `agents.describe` o dwóch postaciach w `native/services.ts`; `AgentsPort` zadeklarowany w `native/agents/orchestration/ports.ts` i `native/tasks/dispatch/ports.ts` (O11) | programy nie importują się wzajemnie; usunięcie wymaga wspólnego modułu typów |
| I2 | Granice elementów kodu wyznacza heurystyka bez parsera języka (O13) | brak parsera języków w zależnościach; zakres opisany w `native/safety/README.md` |
| I3 | Pozycja błędu składni TOML i YAML jest przybliżana | parsery `Bun.TOML` i `Bun.YAML` nie podają pozycji |
| I4 | `Undo`: przywrócenie katalogu z kosza wymaga wolnej ścieżki | zachowanie celowe, chroni bieżącą treść |
| I5 | `SessionPolicy`: skutki poleceń nieustalone statycznie są zgłaszane jako nieocenione | granica oceny statycznej |
| I6 | `programs`: tryb zdalny bez próby na rzeczywistym połączeniu; opis skilla w indeksie odświeża się po zmianie czasu modyfikacji katalogu `skills` | wymaga drugiego serwera; ograniczenie indeksu |
| I7 | `CodeRename`: przy wielu elementach alarmu wartość `intended` przekracza limit znaków wyniku | limit wyniku jest wymaganiem nadrzędnym; pełna treść w pliku wyniku |
| I8 | `SearchWeb fetch_top` bez pasującego akapitu pozostawia fragment wyszukiwarki | ograniczenie rankingu |
| I9 | `Read`: plik z selektorem wczytywany w całości (do `READ_SELECT_MAX_BYTES`), obraz ponad limit bez skalowania; `SearchFile` z `patterns` stosuje limit na każdy wzorzec osobno | odczyt strumieniowy wymaga przebudowy `LoadedFile`; brak gwarantowanego programu skalującego |
| I10 | `vm`: kształty odpowiedzi klienta `danaco-vm`, odczyt danych pakietu APK, plan `Stop` puli Android bez wykazu plików, odświeżanie kopii zdalnej przez `rsync` | wymaga uruchomionych maszyn (gniazda wspólne dla sesji serwera) i rzeczywistego połączenia zdalnego; testy używają zamiennika klienta |
| I11 | Narzędzia poniżej progu 2× z sekcji 5.2 | czas wyznaczają procesy zewnętrzne, zamiennik klienta maszyn albo kroki bezpieczeństwa z wymagania 5 |
| I12 | `media`: język nagrania rozpoznawany z tekstu, transkrypcja częściowa bez pracy przyrostowej modelu, dekodowanie nagrania w całości do pamięci, rasteryzacja PDF w wątku głównym, synteza wyłącznie po polsku | właściwości bibliotek; opis w `native/media/README.md`, sekcja 13 |

## 8. Decyzje Operatora

Karta decyzji nr N ma numer NT-(N+3) w pliku `/danaco-nexus/danaco-cache/accounts/danaco-official/sessions/danaco-nexus-server/2026-11-19-936f9451/work/decyzje-operatora.md`; decyzje nadal otwarte wymienia `native/docs/open-issues.md`.

| Nr | Decyzja | Stan w kodzie |
|---|---|---|
| 1 | Nazwy zastępujące człony zakazane: `work_id`, `session_name`, `vm_session`, `keep_work`, polecenie `sessions`, sekcja `work` | nazwy użyte w kodzie i w `native/docs/naming.md` |
| 2 | Nazwa parametru przypisania w `TaskCreate`, `TaskList`, `TaskUpdate` | zachowana nazwa MCP, zabroniona w słowniku sesji; pole rekordu nosi nazwę `assignee` |
| 3 | Złączenie 42 narzędzi `Vm<Pula><Operacja>` i 16 narzędzi `Programs<Kategoria>` w polecenia jednego narzędzia | narzędzia osobne, zgodnie z nazwami MCP |
| 4 | `TestGate`: próg wagi podatności zależności | `high` (`DANACO_TOOLS_VERIFY_VULNERABILITY_LEVEL`); waga nieznana liczona jako przekroczenie |
| 5 | `TestGate`: sposób liczenia pokrycia ścieżek krytycznych | łącznie dla plików pasujących do wzorców, nie osobno dla pliku |
| 6 | `TestGate`: punkt odniesienia regresji pokrycia | najwyższe pokrycie wcześniejszych bramek sesji albo `baseline_file` |
| 7 | `CronCreate`: ponowna zgoda przed każdym uruchomieniem terminowym | domyślnie bez ponownej zgody; włącza ją `DANACO_TOOLS_CRON_CONSENT_EACH_RUN=1` |
| 8 | `Write`: wsad `files` bez podglądu | rozstrzygnięta (karta NT-11), wariant B: wsad zmieniający istniejące pliki zwraca podgląd z planem, wykonanie `action=apply` z `plan_id`; same nowe pliki jednym krokiem w transakcji |
| 9 | Odstępstwa od MCP w narzędziach zapisu: `NotebookEdit replace` nie czyści wyjść, `whitespace` domyślnie `normalize`, `validate` domyślnie `reject`, `view` domyślnie `outline` | opisane w `native/files/write/PROGRAM.md` |
| 10 | `git rm --cached` w `Bash` | dozwolone bez alarmu |
| 11 | `Edit`, `Write`, `NotebookEdit`: diagnostyka serwera języka po zapisie w wyniku zapisu (ok. 1,9 s dla pliku `.ts`, z samoczynnym wycofaniem) albo osobnym zdarzeniem po wyniku | rozstrzygnięta (karta NT-14), wariant D: diagnostyka w wyniku zapisu; czasy w zmiennych Operatora `DANACO_TOOLS_LSP_DIAGNOSTICS_QUIET_MS` (1500 ms) i `DANACO_TOOLS_FILES_WRITE_DIAGNOSTICS_TIMEOUT_S` (5 s) |
| 12 | Rozmiar definicji narzędzi względem MCP: ładowanie definicji na żądanie w Code CLI albo ograniczenie parametrów (runda 3, ustalenie 26) | rozstrzygnięta (karta NT-15): Code CLI ładuje definicje na żądanie; na starcie model dostaje wykaz opisów krótkich (45 746 znaków wobec 368 551 znaków pełnych definicji), schemat i skill doręcza zdarzenie `definition` przy pierwszym wywołaniu, a po kompakcji kontekstu doręczenie jest ponawiane; parametrów nie ograniczano |
| 13 | Przepisanie historii dla rewizji scalających bez wiersza `Signed-off-by` (O15) | rozstrzygnięta (karta NT-16): w gałęzi głównej (`5a703b5`) 100 rewizji scalających, 0 bez `Co-Authored-By`, 18 bez `Signed-off-by` (1 z 6.11.2026 i 17 z 8.11.2026: scalenia serwera MCP sprzed narzędzi natywnych, opublikowane w `origin/main`); historia gałęzi narzędzi natywnych została uzupełniona, opublikowanej historii nie przepisywano |
| 14 | `GitCommit`: blokada rewizji przy znalezisku sekretu bez możliwości potwierdzenia | domyślnie potwierdzenie przez `intended`; blokadę włącza `DANACO_TOOLS_GIT_REVIEW_STRICT=1` |
| 15 | Próg długości maskowanej wartości w wyniku (runda 2, ustalenie 15) | ustawienie Operatora |

Decyzja nr 16 (scalenie gałęzi dodatkowych) jest zamknięta (karta NT-19): programy tych gałęzi są w gałęzi głównej (sekcja 10), a gałęzie `danacotools-extra-*` i `danacotools-subassist` oraz ich worktree usunięto.

## 9. Połączenia do wykonania w etapie wbudowania

### 9.1. Code CLI

| Połączenie | Miejsce po stronie narzędzi |
|---|---|
| Utworzenie sesji narzędzi: `createNative({ env, cwd, channel, permission, permissionPreview, secrets, origin, services })`; `env` zawiera `DANACO_SESSION` | `native/index.ts` |
| Wywołania modelu przez `native.submit(narzędzie, wejście)`; potwierdzenie `work-N` wraca od razu | `native/index.ts`, `native/core/executor.ts` |
| Kanał doręczeń (`channel` albo `native.attach`): zdarzenia `result`, `timer`, `status`, `notice`, `operator` trafiają do kontekstu agenta | `native/core/delivery.ts` |
| Czynności Operatora przez `native.operator(narzędzie, wejście)`; `native.isOperatorWork(id)` kieruje zdarzenia zadań Operatora poza kontekst agenta | `native/index.ts` |
| `native.promptRelease.turnEnded({ turn_id })` po raporcie końcowym tury | `native/prompt-query` |
| `native.shutdown(powód)` przy zamknięciu sesji | `native/index.ts` |
| Bramka uprawnień `permission` (zgody, odmowa `outside_scope`, zgoda uruchomień terminowych) i podgląd `permissionPreview` | `native/core/contract.ts`, `native/session/operator` |
| Interfejsy `usage`, `hooks`, `vm_backends`, `sub_assist_model`, `sub_assist_main_context`, `sub_assist_window` w opcji `services` | `native/README.md`, sekcja „Interfejsy między programami” |
| Strumień zdarzeń sesji głównej `sub_assist_main_stream` (`MainSessionStream`) i sterowanie `sub_assist_main_control` (`MainControl`) w opcji `services`; bez nich asystenci nadzorujący działają na żądanie | `native/sub-assist/README.md`, sekcja 7 |
| Okna boczne asystentów: `native.assistants.submit(native.operator, wejście, okno)`; zdarzenia zadań, dla których `native.assistants.owns(id)` albo `native.isOperatorWork(id)` jest prawdą, trafiają do okna | `native/index.ts`, `native/sub-assist` |
| Sygnał końca tury `turnSignal` (`onTurnEnd`) w opcjach `createNative`: stan początkowy i punkt `SessionCheckpoint` po każdej turze | `native/session/checkpoint` |
| Sterowanie rozmową `conversation` (`turns`, `stop`, `truncate`, `inject`, `restore`) dla `SessionRewind` | `native/session/rewind/README.md`, sekcja 4 |
| Model agenta debugowania `agent_debug_model` (`step`) dla `AgentDebug` | `native/agents/debug/README.md` |
| Model sesji dla opisu obrazu `media_model`, pętla rozmowy głosowej `media_voice_agent` | `native/media/README.md`, sekcja 8 |
| Źródło strumieni załączników `attach_source` | `native/session/attach/README.md` |
| Adapter `ToolResult.text` na widok i `emit(notatka)` na `emit(view)` | `native/core/contract.ts` |
| Program agenta w tle: flagi wiersza poleceń, zmienne `DANACO_WRITE_SCOPE`, `DANACO_SUBAGENT_NUMBER`, wspólny `DANACO_SESSION`, wejście strumieniowe | `native/agents` |
| Środek wykonawczy dla poleceń terminala: sandbox albo inne konto systemowe, limit czasu, przejmowanie procesów osieroconych | `native/terminal`, `native/core/process.ts` |
| Ładowanie definicji narzędzi na żądanie: wykaz `executor.catalog()` na starcie sesji i `executor.compacted()` po kompakcji kontekstu (wykonane w Code CLI, karta NT-15) | `native/core/executor.ts`, `native/core/catalog.ts` |

### 9.2. Klient okienkowy

| Połączenie | Źródło danych |
|---|---|
| Panel zadań | pole `data` wyników narzędzi `Task*`; tablica `$DANACO_SESSION/native/tasks/tasks.md` |
| Panel maszyn | pole `data` wyników `Vm*Start`, `Vm*Stop`, `Vm*Status` |
| Podgląd pobrań i wyników | `view` i `data.preview` zdarzenia `result` |
| Okna boczne asystentów (`subprom`, `subcor`, `subver`) | interfejs `sub_assist_window` (pole `window` zdarzenia), zdarzenia zadań z rolą Operatora, narzędzia `SubpromAssist`, `SubcorAssist`, `SubverAssist` przez `native.assistants` |
| Załączniki rozmowy | interfejs `attach_window`, narzędzie `SessionAttach` przez `native.operator` |
| Głos: mikrofon i głośnik | interfejs `media_voice_client`, narzędzie `MediaVoice` przez `native.operator` |
| Panel przestrzeni roboczej, punktów kontrolnych i ponownego wykonania tury | pole `data` wyników `SessionWorkspace`, `SessionCheckpoint`, `SessionRewind` |
| Kolejka promptów Operatora | narzędzie `PromptQuery` przez `native.operator`, zdarzenie `operator` |
| Zadania w tle i subskrypcje | zdarzenia `status`, `timer`, `notice`; narzędzia `Work` i `Monitor` |
| Kotwica dziennika audytu | skrót z `SessionAudit` przechowany poza katalogiem sesji i podawany parametrem `anchor_hash` |

## 10. Scalenie programów zbudowanych poza przebiegiem poprawek

Programy z gałęzi `danacotools-extra-session-files`, `danacotools-extra-session-restore`, `danacotools-extra-agent-debug`, `danacotools-extra-media` i `danacotools-subassist` są w gałęzi głównej (rewizje scalające `8816b08`: `SessionAttach` i `SessionWorkspace`; `2647908`: `SessionCheckpoint` i `SessionRewind`; `e960bed`: `AgentDebug`; `6c8ee40`: program `media`; `1b00ef2`: program `sub-assist`). Wcześniejsze skróty tych scaleń (`6216f24`, `6d8523a`, `4c805c4`, `a086af2`, `49d027c`) pochodzą sprzed przepisania historii i nie są przodkami gałęzi głównej.

| Zakres | Wynik | Sprawdzenie |
|---|---|---|
| Program `sub-assist` (`SubpromAssist`, `SubcorAssist`, `SubverAssist`) w miejsce `prompt-assist` | katalog `native/prompt-assist` usunięty; kontrola nazw odrzuca program `prompt-assist` i nazwę `PromptAssist` | `native/core/tests/naming.test.ts`, `native/tests/registry.test.ts` |
| Rola Operatora asystentów | rola rdzenia zamiast usługi `sub_assist_operator` | `native/sub-assist/tests`, `native/tests/prompt.test.ts` |
| Harmonogram oceny okresowej | sygnały okresowe rdzenia (`executor.setSignal`, `executor.onSignal`); wpis usuwany przy `native.shutdown()` | `native/core/tests/lifecycle.test.ts`, `native/tests/extra.test.ts` |
| Stan asystentów i rejestr ustaleń | obszar `$DANACO_SESSION/native/sub-assist` na liście ścieżek chronionych; odmowa uruchomienia `sub-assist/cli.ts` i `prompt-query/cli.ts` w strażnicy terminala | `native/tests/extra.test.ts`, `native/tests/prompt.test.ts` |
| Program `media` (`MediaRead`, `MediaVoice`) | cztery zależności wykonawcze dopuszczone wymaganiem A5; katalog zasobów modeli przygotowany skryptem programu (kontrola `--check`: kod 0) | `native/media/tests` (58 testów, 0 pominiętych) |
| `SessionAttach`, `SessionWorkspace` | przestrzeń robocza w strażnicy rdzenia, w programie `git` (przez strażnicę) i w terminalu; wyszukiwanie i punkt wspólny na interfejsach rejestru; wskazanie `MediaRead` w opisie załącznika | `native/tests/extra.test.ts` |
| `SessionCheckpoint`, `SessionRewind` | korzenie do zapisu z interfejsu `workspace`, opcja `turnSignal`, magazyn punktów i rejestr prób na liście ścieżek chronionych | `native/tests/extra.test.ts` |
| `AgentDebug` | narzędzie programu `agents`; usługa modelu z `options.services` | `native/tests/extra.test.ts` |

Sprawy tych programów ze stanem po scaleniu: sekcja „merge-extra” wersji `native/docs/open-issues.md` z rewizji `5a703b5`; otwarte połączenia z Code CLI i klientem okienkowym podaje sekcja 9. Tabele sekcji 5–8 opisują stan sprzed scalenia i nie obejmują narzędzi dołączonych (pomiar względem serwera MCP dotyczy 98 narzędzi mających odpowiednik MCP).

## 11. Porządki przebiegu końcowego

| Czynność | Wynik |
|---|---|
| Worktree gałęzi scalonych | usunięto `/danaco-nexus/danaco-projects/danaco-code-mcp-worktrees/promptquery` (gałąź `danacotools-promptquery` scalona, drzewo bez zmian); worktree pozostałych gałęzi usunięto po ich scaleniu (karta NT-19) |
| Worktree gałęzi programów dodatkowych | po scaleniu usunięto `subassist`, `extra-media`, `extra-session-files`, `extra-session-restore`, `extra-agent-debug` z `/danaco-nexus/danaco-projects/danaco-code-mcp-worktrees` (drzewa bez zmian); gałęzie `danacotools-subassist` i `danacotools-extra-*` usunięto po scaleniu (karta NT-19) |
| Katalogi `danaco-native-*` w `$TMPDIR` | usunięto 134 katalogi starsze niż początek przebiegu, nieużywane przez żaden działający proces konta |

## 12. Katalog narzędzi z ładowaniem na żądanie (standard, mechanizm, kontrola)

Stan po zbudowaniu standardu `native/plugins`, mechanizmu w rdzeniu i kontroli `plugins`; treści narzędzi (opisy krótkie, skille) są do uzupełnienia w następnym kroku.

| Pozycja | Wynik |
|---|---|
| Pluginy i narzędzia | 19 pluginów, 130 narzędzi: `agent` 11, `code` 3, `cron` 3, `evidence` 2, `files` 6, `git` 9, `lsp` 1, `media` 2, `programs` 19, `prompt-query` 1, `safety` 1, `search` 5, `session` 9, `sub-assist` 3, `task` 5, `terminal` 4, `test` 2, `vm` 43, `web` 1 |
| Pliki w `native/plugins` | 467: standard `README.md`, 19 × (`plugin.json`, `plugin.source.json`, `README.md`, `LICENSE`), 130 × (`tool.json`, `schema.json`, `SKILL.md`) |
| `bun core/scripts/check.ts all` | kod 0: `OK (names, headers, licenses, plugins): 130 narzędzi w 16 programach`; rozjazd z kodem 0, braki treści 387 (129 narzędzi × opis krótki, pole `related`, skill) |
| Narzędzie wzorcowe | `Stat`: opis krótki, `related` i skill bez braków w trybie ścisłym |
| `bun test` | 2284 testy zaliczone, 0 niezaliczonych, 166 plików testów, 17426 sprawdzeń, 120,99 s |
| Pokrycie mechanizmu | `core/catalog.ts`, `core/definitions.ts`, `core/plugins.ts`, `core/scripts/plugins.ts`, `core/scripts/check.ts`: 100% wierszy i funkcji |
| `tsc --noEmit -p tsconfig.json` | kod 0 |
| Złożoność cyklomatyczna | najwyższa w plikach mechanizmu: `ToolCatalog.load` 14, `Executor.submit` 13, `structureProblems` 13 (próg 15) |
| Pomiar | wykaz startowy 21 015 znaków wobec 348 705 znaków pełnych definicji (nazwa, opis, schemat) i 5575 znaków skilli: 5,93% |

Oba kroki następne wykonano: treści 129 narzędzi uzupełnił przebieg z sekcji 13, a wykaz `executor.catalog()` w miejsce pełnych definicji i wywołanie `executor.compacted()` po kompakcji kontekstu wpiął Code CLI (karta NT-15).

## 13. Katalog narzędzi z ładowaniem na żądanie (komplet treści i przegląd)

Stan po uzupełnieniu opisów krótkich i skilli wszystkich narzędzi, przeglądzie jakości i poprawkach kodu z uwag autorów skilli. Wynik przeglądu: `/danaco-nexus/danaco-projects/danaco-code-mcp/native/docs/plugins-review.md`.

| Pozycja | Wynik |
|---|---|
| Pluginy i narzędzia | 19 pluginów, 130 narzędzi w 16 programach; komplet (opis krótki, `schema.json`, `SKILL.md`, pole `related`) ma 130 z 130 narzędzi |
| Tabela doboru narzędzia | 15 pluginów o co najmniej dwóch narzędziach ma pole `selection`; 4 pluginy jednego narzędzia (`lsp`, `prompt-query`, `safety`, `web`) go nie wymagają |
| Pliki w `native/plugins` | 467: standard `README.md`, 19 × (`plugin.json`, `plugin.source.json`, `README.md`, `LICENSE`), 130 × (`tool.json`, `schema.json`, `SKILL.md`) |
| Opis krótki | od 240 do 457 znaków, średnio 348; limit 500 |
| Rozmiar wykazu startowego | 48 290 znaków (`bun core/scripts/plugins.ts measure`) |
| Suma pełnych definicji | 351 922 znaki definicji przekazywanych modelowi (nazwa, opis, schemat) i 1 087 502 znaki skilli, razem 1 439 424 znaki |
| Wykaz wobec pełnych definicji | 3,35% łącznie ze skillami; 13,72% samych definicji |
| `bun core/scripts/check.ts all` | kod 0: `OK (names, headers, licenses, plugins): 130 narzędzi w 16 programach`; kontrola pluginów zawsze w trybie ścisłym, rozjazd z kodem 0, braki treści 0 |
| `bun core/scripts/plugins.ts` | `zapisano 0 plików`: pliki generowane zgodne z kodem |
| `tsc --noEmit -p tsconfig.json` | kod 0 |
| `bun test` | 2298 testów zaliczonych, 0 niezaliczonych, 167 plików testów, 19566 sprawdzeń |
| Test zbiorczy katalogu | `tests/catalog.test.ts`: wykaz startowy obejmuje komplet rejestru; dla każdego ze 130 narzędzi `load` zwraca schemat z pluginu równy schematowi z kodu oraz skill z częścią zasadniczą do 3000 znaków; pierwsze wywołanie każdego narzędzia doręcza schemat i skill raz, drugie sam schemat |
| Poprawki kodu z uwag autorów skilli | 20 pozycji w 14 programach i rdzeniu, wykaz z testami w `docs/plugins-review.md`, sekcja 5 |
| Uwagi pozostawione do decyzji albo naprawy | 16 pozycji, `docs/plugins-review.md`, sekcja 6 |

Wykaz `executor.catalog()` w miejsce pełnych definicji z `executor.tools()` i wywołanie `executor.compacted()` po kompakcji kontekstu wpiął Code CLI (karta NT-15).

## 14. Przebieg końcowy po pełnym audycie skilli (20.11.2026)

Rewizja wyjściowa przebiegu: `79f6c94` (gałąź `danacotools-integration` po scaleniu gałęzi `danacotools-defects-*` i `danacotools-skills-*`). Wynik audytu i wykaz napraw: `/danaco-nexus/danaco-projects/danaco-code-mcp/native/docs/plugins-review.md`, sekcje 7 i 8.

| Pozycja | Wynik |
|---|---|
| Scalone gałęzie | `danacotools-defects-write`, `danacotools-defects-guard`, `danacotools-defects-session` i 7 gałęzi `danacotools-skills-*`; żadna nie ma rewizji spoza `danacotools-integration`; ich worktree i gałęzie usunięto |
| Pluginy i narzędzia | 19 pluginów, 130 narzędzi w 16 programach |
| Skille poprawione w audycie | 105 ze 130; w 29 przebieg końcowy opisał zachowanie po naprawie kodu |
| Usterki kodu z audytu skilli | 23 zgłoszone, 23 naprawione, każda z testem odtwarzającym; otwarte 0 |
| Opis krótki | od 240 do 457 znaków, średnio 344; 52 ponad cel 350 znaków, limit 500 (stan przed rewizją `2c60c1e`; stan bieżący w sekcji 15) |
| Rozmiar wykazu startowego | 47 806 znaków; pełne definicje 352 599 znaków, skille 1 147 984 znaki |
| `bun core/scripts/plugins.ts --check` | `OK (plugins): 19 pluginów, rozjazd z kodem: 0, braki treści: 0` |
| `bun core/scripts/check.ts all` | `OK (names, headers, licenses, plugins): 130 narzędzi w 16 programach` |
| `tsc --noEmit -p tsconfig.json` | kod 0 |
| `bun test` | 2476 testów zaliczonych, 0 niezaliczonych, 179 plików testów, 20 711 sprawdzeń, czas 139,47 s |
| Pozostałości w `$TMPDIR` | testy `lsp` (`bun test lsp`, 81 testów) zostawiają puste katalogi serwerów języka: `pyright-<pid>-*`, `proc-macro-srv*-0` i dwa katalogi o nazwie 32 znaków szesnastkowych; pozostałe testy nie zostawiają plików. Usterka zamknięta rewizją `a9ce05b`; `bun test verify` zostawiał też katalog `node-compile-cache` (sekcja 15) |

Zmiana zachowania widoczna dla klienta okienkowego: sesja głosowa zakończona błędem ma stan `failed` (zdarzenie `state`), a nie `stopped`. Zmiana wymagająca potwierdzenia w maszynie Windows: `stdin` narzędzia `VmWindowsExec` trafia na standardowe wejście procesu potomnego PowerShell przez plik tymczasowy.

## 15. Poprawki po przebiegu końcowym (20.11.2026)

Rewizja wyjściowa: `5a703b5` (gałąź główna po scaleniu gałęzi `danacotools-fix-*`).

| Pozycja | Wynik |
|---|---|
| Serwer języka bez katalogu `TMPDIR` sesji | `processLauncher` (`native/lsp/protocol.ts`) zakłada katalog roboczy serwera w `TMPDIR` sesji, a gdy ten nie istnieje albo nie przyjmuje zapisu, w katalogu tymczasowym systemu; bez obu serwer startuje z odziedziczonym `TMPDIR`. Sprzątanie z rewizji `a9ce05b` działa bez zmian. Wcześniej brak katalogu `TMPDIR` kończył uruchomienie serwera błędem `ENOENT` |
| Opis krótki | od 240 do 350 znaków, średnio 329 (rewizja `2c60c1e`); wykaz startowy 45 746 znaków wobec 368 551 znaków pełnych definicji i 1 316 388 znaków skilli: 2,71% łącznie ze skillami, 12,41% samych definicji |
| Kontrola pluginów | pole spoza standardu w `plugin.source.json` jest brakiem treści; z `native/plugins/vm/plugin.source.json` usunięto klucz `_danaco` dopisany przez hook zapisu, pozostałe 18 plików `plugin.source.json` nie ma pól spoza standardu |
| `bun test verify` | nie zostawia `node-compile-cache`: katalog zakładał w `$TMPDIR` program `prettier` (`module.enableCompileCache()` Node) uruchamiany przez `CodeAnalyze` i `TestGate`; wykonawca testów `verify` przekazuje programom własny `TMPDIR` usuwany przy zamknięciu |
| Testy przy długiej ścieżce `TMPDIR` | przyczyna: ścieżki bezwzględne katalogu sesji w wyniku przy stałym limicie znaków. `Fetch` we wsadzie wlicza dopisek ze ścieżką pliku pełnej treści do udziału adresu (najwyżej połowa udziału), `SessionPolicy rules` podaje ścieżki strażnicy w katalogu sesji zapisem `$DANACO_SESSION/…`, a testy `Fetch` liczą limit wsadu z długości katalogu sesji. W klonie pod ścieżką 199 znaków z `TMPDIR` o długości 240 znaków testy `web` i `session/tests/defects.test.ts` przechodzą (72 zaliczone, 0 niezaliczonych) |
| Decyzje zamknięte | nr 12 (karta NT-15), nr 13 (NT-16), nr 16 (NT-19). Narzędzia Code CLI wstrzymujące turę (karta NT-01) rozstrzygnęła w Code CLI rewizja `98fa578`; usunięcie pozostałości (ścieżka synchroniczna `Agent`, ustawienia `DANACO_AGENT_SYNC_*`, wpis w `docs/tools/native-loop.md`) należy do repozytorium Code CLI |
| `tsc --noEmit -p tsconfig.json` | kod 0 |
| `bun core/scripts/check.ts all` | `OK (names, headers, licenses, plugins): 130 narzędzi w 16 programach` |
| `bun core/scripts/plugins.ts --check` | `OK (plugins): 19 pluginów, rozjazd z kodem: 0, opisy krótkie ponad 350 znaków: 0, braki treści: 0` |
| `bun test` | 2640 testów zaliczonych, 26 pominiętych, 0 niezaliczonych, 195 plików testów, 24 947 sprawdzeń, czas 148,99 s |
| Pozostałości w `$TMPDIR` po `bun test` | jeden katalog sesji `danaco-native-*` z testów `native/vm/tests/pools.test.ts`; uruchamiane osobno `archive.test.ts`, `cloud-operations.test.ts` i `cloud-transport.test.ts` zostawiają katalogi `danaco-vm-packed-*`, a `local-studio.test.ts` katalog `danaco-studio-input-*`. Testy pozostałych programów nie zostawiają plików. Usunięte w sekcji 16 |

## 16. Scalenie prac z 20.11.2026 i poprawki kontroli

Gałęzie `danacotools-native-core-docs`, `danacotools-native-vm` i `danacotools-native-files-git` (wszystkie od `5a703b5`) scalono do gałęzi głównej w tej kolejności; gałąź `danacotools-native-files-git` dostała przed scaleniem bieżącą gałąź główną (konflikty wyłącznie w `native/docs`). Poprawki ustaleń niezależnej kontroli mają testy, które bez poprawki nie przechodzą.

| Pozycja | Wynik |
|---|---|
| Karty wykonane | NT-02 (B), NT-03 (A), NT-11 (B), NT-14 (D), NT-20 (A), NT-21 (A), NT-22 (A), VM-9 (A), vm-2 (D, bez próby na żywo), vm-4 (A), vm-5 (B), D2 (C, część native); vm-3 (B) częściowo: mechanizm hasła VNC gotowy, wartość domyślna `DANACO_VM_LOCAL_WINDOWS_VNC_PASSWORD_CHARS` to 0 do próby na żywo z kontenerem dockur |
| `GitBranch worktree_remove` | pliki pasujące do `.gitignore` (`git status --ignored=matching`), pliki z poświadczeniami i ścieżki chronione są wykazywane osobno w podglądzie i w alarmie, a przed `git worktree remove` trafiają do kosza sesji operacją `op-N` (cofnięcie `Undo`); nieudane usunięcie drzewa wycofuje przeniesienie. Katalog roboczy narzędzi w podkatalogu drzewa o nazwie zaczynającej się od `..` blokuje usunięcie |
| Android formy lokalnej: stan kontenera | kontener jest uznany za usunięty wyłącznie przy komunikacie `no such object` albo `no such container` z `inspect`; niedostępny demon, brak uprawnień do gniazda i przekroczony limit kroku dają błąd `stan kontenera … nieznany`, a gniazdo i katalog działającej sesji zostają |
| Android formy lokalnej: narzędzia urządzenia | pliki z obrazu (`/opt/urzadzenie/bin`) i z `DANACO_VM_LOCAL_ANDROID_DEVICE_TOOLS_DIR` idą osobnymi `adb push`; brak curl w obrazie Operatora daje uwagę w wyniku startu i nie blokuje narzędzi hosta |
| `Write` w dwóch krokach | test wycofania całego wsadu `action=apply` z plikami istniejącymi po nowym błędzie diagnostyki (W7.12) |
| Testy programu `vm` w `$TMPDIR` | `removeTemporary` w testach archiwum, chmury i studia oraz zamknięcie wykonawcy w `pools.test.ts`; pełny `bun test` nie zostawia katalogów w `$TMPDIR` |
| `SKILL.md` programu `sub-assist` | trzy pliki bez dopisku hooka zapisu; test `core/tests/checks.test.ts` sprawdza wszystkie pliki `SKILL.md` poza pluginami |
| `tsc --noEmit -p tsconfig.json` | kod 0 |
| `bun core/scripts/check.ts all` | `OK (names, headers, licenses, plugins): 130 narzędzi w 16 programach` |
| `bun core/scripts/plugins.ts --check` | `OK (plugins): 19 pluginów, rozjazd z kodem: 0, opisy krótkie ponad 350 znaków: 0, braki treści: 0` |
| `bun test` (stan scalony, `TMPDIR` o długości 73 znaków) | 2663 testy zaliczone, 26 pominiętych, 1 niezaliczony, 196 plików testów, 25 182 sprawdzenia, czas 258,15 s; niezaliczony test `tests/round3.test.ts` (ustalenie 1) przechodzi osobno. Testy czasowe ustalenia 6 w `tests/round3.test.ts` (proces odłączony `nohup`, `setsid`, `disown`) zawodzą przy obciążeniu hosta (średnie obciążenie 51 na 32 procesorach) tak samo na kodzie `5a703b5`, więc nie są skutkiem scalenia |
