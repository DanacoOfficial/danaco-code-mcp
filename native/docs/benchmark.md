# Pomiar narzędzi: MCP a natywne

Wygenerowano: 2026-11-19T16:26:23.429Z; środowisko: Bun 1.4.2; scenariusze: `/danaco-nexus/danaco-projects/danaco-code-mcp-worktrees/integration/native/bench/scenarios.json`.

## Strony pomiaru

| Strona | Stan | Narzędzia | Start (ms) | Źródło | Uwagi |
|---|---|---|---|---|---|
| MCP | dostępna | 227 | 532 | python3 /danaco-nexus/danaco-projects/danaco-code-mcp-worktrees/integration/build/danaco_mcp.py | — |
| natywne | dostępna | 119 | 35 | /danaco-nexus/danaco-projects/danaco-code-mcp-worktrees/integration/native/index.ts | — |

## Podsumowanie

- narzędzia zmierzone po obu stronach: 63 (scenariusze: 82 z 82); niezmierzone z podaną przyczyną: 35
- przyspieszenie co najmniej 2×: 46 narzędzi; poniżej: 17; wolniejsze od MCP: 3
- mediana przyspieszenia narzędzi: 2.89×; mediana oszczędności znaków: 2.41×; narzędzia z wynikiem dłuższym niż MCP: 2
- mediana czasu do zwrotu sterowania po stronie natywnej: 0.137 ms
- Metoda: serwer MCP uruchomiony raz i wywoływany przez JSON-RPC na stdio; narzędzia natywne wywoływane w procesie przez `createNative` z `native/index.ts` (ta sama droga co w Code CLI). Każdy scenariusz to 1 wywołanie rozgrzewające i 7 pomiarów (3 dla scenariuszy sieci, PowerShell i zadania w tle); tabele podają medianę.
- Zwrot sterowania: narzędzie natywne oddaje sterowanie po przyjęciu zadania, a wynik doręcza zdarzeniem; MCP wstrzymuje model do końca wywołania, więc po stronie MCP zwrot równa się doręczeniu.
- Pomiary poniżej 1 ms mają rozrzut porównywalny z różnicą stron; ilorazy takich narzędzi są orientacyjne.
- Monitor: iloraz wynika z modelu pracy, nie z szybkości kodu. MCP blokuje do zakończenia obserwowanego zadania (ok. 250 ms), narzędzie natywne rejestruje subskrypcję, wraca od razu i doręcza trafienia zdarzeniami.
- Usprawnienia wdrożone przy pomiarze (każde z testem): SearchContent uruchamia ripgrep z jednym wątkiem dla drzewa do 400 wpisów (scenariusz 200 plików: 5,7 → 2,5 ms); kontrola składni Pythona startuje interpreter w trybie izolowanym bez modułu site, zapamiętuje wynik dla tej samej treści w obrębie wywołania i sprawdza treść przed zmianą i po zmianie równolegle (NotebookEdit, zamiana komórki: 12,6 → 6,5 ms); narzędzia Git odczytują sterowniki filtrów równolegle z ustaleniem katalogu repozytorium (GitStatus: 2,6 → 2,4 ms).

## Porównanie według narzędzia

Wiersz zestawia scenariusze narzędzia zmierzone po obu stronach: czasy i znaki to średnie median scenariuszy, ilorazy to średnie geometryczne ilorazów scenariuszy. Zwrot to czas do zwrotu sterowania, doręczenie to czas do pojawienia się wyniku w kontekście.

| Narzędzie | Scenariusze | MCP zwrot | MCP doręczenie | MCP znaki | Natywne zwrot | Natywne doręczenie | Natywne znaki | Przyspieszenie | Oszczędność znaków | Błędy |
|---|---|---|---|---|---|---|---|---|---|---|
| AgentList | 1 | 0.53 | 0.53 | 232 | 0.12 | 0.25 | 33 | 2.13 | 7.03 | 0 |
| AgentResult | 1 | 0.48 | 0.48 | 122 | 0.11 | 0.23 | 77 | 2.12 | 1.58 | 14 |
| AgentSend | 1 | 0.42 | 0.42 | 122 | 0.12 | 0.26 | 77 | 1.61 | 1.58 | 14 |
| AgentStop | 1 | 0.44 | 0.44 | 122 | 0.12 | 0.26 | 77 | 1.73 | 1.58 | 14 |
| Bash | 3 | 5.57 | 91.44 | 2488 | 0.18 | 67.74 | 350 | 2.19 | 11.27 | 0 |
| CronCreate | 1 | 1.03 | 1.03 | 156 | 0.14 | 0.55 | 50 | 1.88 | 3.12 | 0 |
| CronDelete | 1 | 0.90 | 0.90 | 66 | 0.14 | 0.61 | 48 | 1.46 | 1.38 | 0 |
| CronList | 2 | 0.84 | 0.84 | 489 | 0.12 | 0.29 | 257 | 2.91 | 2.72 | 0 |
| Edit | 2 | 1.90 | 1.90 | 317 | 0.15 | 1.35 | 244 | 1.41 | 1.33 | 0 |
| Fetch | 2 | 24.54 | 24.54 | 226 | 0.16 | 20.05 | 184 | 1.55 | 1.23 | 0 |
| GitBranch | 2 | 5.11 | 5.11 | 89 | 0.16 | 3.44 | 46 | 1.51 | 1.97 | 0 |
| GitCommit | 1 | 17.19 | 17.19 | 115 | 0.17 | 12.45 | 77 | 1.38 | 1.49 | 0 |
| GitDiff | 1 | 6.33 | 6.33 | 201 | 0.15 | 2.33 | 71 | 2.72 | 2.83 | 0 |
| GitLog | 1 | 3.74 | 3.74 | 126 | 0.16 | 2.33 | 78 | 1.60 | 1.61 | 0 |
| GitShow | 1 | 8.05 | 8.05 | 568 | 0.15 | 2.78 | 261 | 2.90 | 2.18 | 0 |
| GitStatus | 1 | 3.73 | 3.73 | 126 | 0.15 | 2.40 | 118 | 1.56 | 1.07 | 0 |
| Lsp | 2 | 2.22 | 2.22 | 164 | 0.16 | 0.82 | 181 | 2.69 | 0.85 | 0 |
| Monitor | 1 | 251.88 | 251.88 | 266 | 0.09 | 0.85 | 62 | 296.32 | 4.29 | 0 |
| NotebookEdit | 2 | 1.59 | 1.59 | 220 | 0.12 | 3.49 | 241 | 0.90 | 0.87 | 0 |
| PowerShell | 2 | 158.93 | 158.93 | 55 | 0.26 | 213.37 | 24 | 0.74 | 2.29 | 0 |
| Programs3d | 1 | 15.14 | 15.14 | 981 | 0.13 | 0.41 | 438 | 37.10 | 2.24 | 0 |
| ProgramsAi | 1 | 11.84 | 11.84 | 808 | 0.13 | 0.39 | 313 | 30.06 | 2.58 | 0 |
| ProgramsAudio | 1 | 14.07 | 14.07 | 1385 | 0.13 | 0.41 | 685 | 34.48 | 2.02 | 0 |
| ProgramsCatalog | 2 | 18.67 | 18.67 | 6818 | 0.14 | 0.45 | 744 | 39.25 | 9.17 | 0 |
| ProgramsCode | 1 | 12.20 | 12.20 | 5239 | 0.14 | 0.54 | 1162 | 22.48 | 4.51 | 0 |
| ProgramsData | 1 | 12.96 | 12.96 | 2742 | 0.17 | 0.52 | 1161 | 24.98 | 2.36 | 0 |
| ProgramsDescribe | 2 | 21.86 | 21.86 | 6449 | 0.12 | 0.50 | 1163 | 44.37 | 4.58 | 0 |
| ProgramsDevops | 1 | 15.12 | 15.12 | 2246 | 0.23 | 0.80 | 1160 | 19.02 | 1.94 | 0 |
| ProgramsDiagnostics | 1 | 12.09 | 12.09 | 1284 | 0.13 | 0.41 | 599 | 29.19 | 2.14 | 0 |
| ProgramsDocuments | 1 | 14.08 | 14.08 | 2093 | 0.14 | 0.44 | 947 | 32.30 | 2.21 | 0 |
| ProgramsGraphics | 1 | 12.40 | 12.40 | 1878 | 0.13 | 0.44 | 915 | 28.24 | 2.05 | 0 |
| ProgramsImages | 1 | 12.09 | 12.09 | 1235 | 0.12 | 0.37 | 563 | 32.57 | 2.19 | 0 |
| ProgramsMobile | 1 | 12.52 | 12.52 | 9376 | 0.13 | 0.47 | 1162 | 26.41 | 8.07 | 0 |
| ProgramsOwn | 1 | 11.76 | 11.76 | 7927 | 0.13 | 0.49 | 1161 | 24.19 | 6.83 | 0 |
| ProgramsRun | 1 | 60.48 | 60.48 | 304 | 0.18 | 16.08 | 174 | 3.76 | 1.75 | 0 |
| ProgramsSecurity | 1 | 12.55 | 12.55 | 1074 | 0.13 | 0.39 | 481 | 32.35 | 2.23 | 0 |
| ProgramsTests | 1 | 12.22 | 12.22 | 1331 | 0.14 | 0.42 | 594 | 29.02 | 2.24 | 0 |
| ProgramsVideo | 1 | 12.11 | 12.11 | 1212 | 0.11 | 0.36 | 581 | 33.44 | 2.09 | 0 |
| ProgramsWeb | 1 | 11.85 | 11.85 | 1354 | 0.12 | 0.36 | 566 | 32.72 | 2.39 | 0 |
| Read | 2 | 3.94 | 3.94 | 6323 | 0.13 | 0.54 | 1160 | 6.77 | 4.36 | 0 |
| Report | 3 | 1.65 | 1.65 | 261 | 0.13 | 0.66 | 276 | 2.47 | 1.45 | 0 |
| SearchCode | 1 | 14.59 | 14.59 | 2056 | 0.22 | 5.83 | 1162 | 2.50 | 1.77 | 0 |
| SearchContent | 2 | 5.67 | 5.67 | 3564 | 0.16 | 2.50 | 1059 | 2.27 | 3.30 | 0 |
| SearchFile | 1 | 8.83 | 8.83 | 5432 | 0.14 | 1.25 | 1159 | 7.07 | 4.69 | 0 |
| SearchPrograms | 1 | 66.39 | 66.39 | 6617 | 0.14 | 1.22 | 1161 | 54.60 | 5.70 | 0 |
| SearchWeb | 1 | 4.96 | 4.96 | 1350 | 0.15 | 0.42 | 1161 | 11.78 | 1.16 | 0 |
| Stat | 1 | 0.83 | 0.83 | 372 | 0.13 | 0.32 | 135 | 2.58 | 2.76 | 0 |
| Status | 1 | 6.41 | 6.41 | 2121 | 0.12 | 0.87 | 382 | 7.37 | 5.55 | 0 |
| TaskCreate | 1 | 1.51 | 1.51 | 315 | 0.13 | 0.53 | 18 | 2.85 | 17.50 | 0 |
| TaskGet | 1 | 0.87 | 0.87 | 253 | 0.13 | 0.30 | 40 | 2.89 | 6.33 | 0 |
| TaskList | 2 | 1.16 | 1.16 | 994 | 0.12 | 0.30 | 131 | 3.67 | 9.30 | 0 |
| TaskUpdate | 1 | 1.45 | 1.45 | 308 | 0.15 | 0.60 | 20 | 2.39 | 15.40 | 0 |
| VmAndroidInfo | 1 | 2.47 | 2.47 | 10195 | 0.14 | 0.51 | 733 | 4.89 | 13.91 | 0 |
| VmAndroidStatus | 1 | 73.05 | 73.05 | 631 | 0.20 | 68.11 | 97 | 1.07 | 6.50 | 0 |
| VmCatalog | 2 | 2.83 | 146.72 | 4002 | 0.22 | 123.96 | 846 | 0.22 | 4.19 | 0 |
| VmDesignStudioInfo | 1 | 2.40 | 2.40 | 10201 | 0.14 | 0.83 | 1162 | 2.89 | 8.78 | 0 |
| VmDesignStudioStatus | 1 | 53.26 | 53.26 | 1975 | 0.25 | 51.33 | 74 | 1.04 | 26.69 | 0 |
| VmLinuxInfo | 1 | 2.78 | 2.78 | 10193 | 0.14 | 0.56 | 876 | 5.00 | 11.64 | 0 |
| VmLinuxStatus | 1 | 82.19 | 82.19 | 617 | 0.21 | 68.56 | 97 | 1.20 | 6.36 | 0 |
| VmWindowsInfo | 1 | 2.76 | 2.76 | 10195 | 0.13 | 0.50 | 839 | 5.53 | 12.15 | 0 |
| VmWindowsStatus | 1 | 78.81 | 78.81 | 481 | 0.21 | 69.59 | 97 | 1.13 | 4.96 | 0 |
| Work (MCP Jobs) | 3 | 1.26 | 1.26 | 653 | 0.10 | 0.55 | 501 | 2.33 | 2.41 | 0 |
| Write | 1 | 1.70 | 1.70 | 280 | 0.14 | 0.60 | 142 | 2.82 | 1.97 | 0 |

## Narzędzia poniżej dwukrotnego przyspieszenia

Poniżej progu 2×: 17 z 63 zmierzonych narzędzi. Próg jest wyznacznikiem orientacyjnym, nie warunkiem odbioru.

| Narzędzie | Przyspieszenie | Oszczędność znaków | Przyczyna |
|---|---|---|---|
| AgentSend | 1.61 | 1.58 | Zmierzono wyłącznie ścieżkę odmowy (agent nie istnieje): obie strony odpowiadają poniżej 0,6 ms, różnica jest na poziomie szumu pomiaru. Pełna ścieżka wymaga pracującego agenta Code CLI. |
| AgentStop | 1.73 | 1.58 | Zmierzono wyłącznie ścieżkę odmowy (agent nie istnieje): obie strony odpowiadają poniżej 0,6 ms, różnica jest na poziomie szumu pomiaru. Pełna ścieżka wymaga pracującego agenta Code CLI. |
| CronCreate | 1.88 | 3.12 | Obie strony odpowiadają w ok. 1 ms; narzędzie natywne dodatkowo zapisuje migawkę i wpis dziennika operacji (Undo). |
| CronDelete | 1.46 | 1.38 | Narzędzie natywne przenosi definicję do kosza sesji i zapisuje wpis dziennika operacji (Undo); MCP usuwa wpis bez możliwości cofnięcia. |
| Edit | 1.41 | 1.33 | Narzędzie natywne wykonuje przed zapisem analizę wpływu na elementy poza celem, migawkę i wpis dziennika operacji, a po zapisie kontrolę składni (wymaganie 7); MCP zapisuje bez tych kroków. Czas bezwzględny ok. 1,3 ms. |
| Fetch | 1.55 | 1.23 | Pobranie z sieci trwa 25–40 ms po obu stronach i wyznacza czas; odczyt z pamięci podręcznej jest ok. dwukrotnie szybszy. |
| GitBranch | 1.51 | 1.97 | Czas wyznaczają procesy git (ok. 1 ms każdy), jednakowe po obu stronach; narzędzie natywne dodatkowo odczytuje sterowniki filtrów repozytorium przed każdym odczytem (ochrona przed uruchomieniem obcego programu). |
| GitCommit | 1.38 | 1.49 | Czas wyznaczają procesy git (ok. 1 ms każdy), jednakowe po obu stronach; narzędzie natywne dodatkowo odczytuje sterowniki filtrów repozytorium przed każdym odczytem (ochrona przed uruchomieniem obcego programu). Rewizję poprzedza samokontrola zmian (GitReview), której MCP nie wykonuje. |
| GitLog | 1.60 | 1.61 | Czas wyznaczają procesy git (ok. 1 ms każdy), jednakowe po obu stronach; narzędzie natywne dodatkowo odczytuje sterowniki filtrów repozytorium przed każdym odczytem (ochrona przed uruchomieniem obcego programu). |
| GitStatus | 1.56 | 1.07 | Czas wyznaczają procesy git (ok. 1 ms każdy), jednakowe po obu stronach; narzędzie natywne dodatkowo odczytuje sterowniki filtrów repozytorium przed każdym odczytem (ochrona przed uruchomieniem obcego programu). |
| NotebookEdit | 0.90 | 0.87 | Zamiana komórki kodu uruchamia kontrolę składni Pythona (start interpretera 5–10 ms); MCP nie sprawdza składni. Odczyt notatnika i zamiana z validate=off trwają poniżej 1 ms. |
| PowerShell | 0.74 | 2.29 | Start pwsh trwa 110–150 ms po obu stronach. Narzędzie natywne prowadzi trwałą sesję (zmienne, funkcje, środowisko i katalog przechodzą między wywołaniami) i zlicza błędy niekończące: kod prowadzący sesję kosztuje ok. 50–60 ms na wywołanie. MCP uruchamia każde polecenie bez stanu. |
| VmAndroidStatus | 1.07 | 6.50 | Czas wyznacza proces klienta danaco-vm (40–80 ms), jednakowy po obu stronach; przewaga natywna to wynik krótszy kilkukrotnie. |
| VmCatalog | 0.22 | 4.19 | Narzędzie natywne dołącza do wykazu bieżącą zajętość pul (wolne gniazda, kolejka), co wymaga procesu klienta danaco-vm (ok. 120 ms); wykaz MCP jest statyczny. Scenariusz równoważny (wykaz i zajętość: jedno wywołanie natywne wobec pięciu MCP) daje przewagę natywną. |
| VmDesignStudioStatus | 1.04 | 26.69 | Czas wyznacza proces klienta danaco-vm (40–80 ms), jednakowy po obu stronach; przewaga natywna to wynik krótszy kilkukrotnie. |
| VmLinuxStatus | 1.20 | 6.36 | Czas wyznacza proces klienta danaco-vm (40–80 ms), jednakowy po obu stronach; przewaga natywna to wynik krótszy kilkukrotnie. |
| VmWindowsStatus | 1.13 | 4.96 | Czas wyznacza proces klienta danaco-vm (40–80 ms), jednakowy po obu stronach; przewaga natywna to wynik krótszy kilkukrotnie. |

## Narzędzia niezmierzone

| Liczba | Narzędzia | Przyczyna |
|---|---|---|
| 1 | AgentStart | Uruchamia rzeczywistego agenta Code CLI: czas wyznacza tura modelu (dziesiątki sekund), a każde powtórzenie pomiaru ma koszt wywołania modelu. Testy programu agents sprawdzają narzędzie na zamienniku Code CLI. |
| 5 | VmLinuxStart, VmLinuxStop, VmLinuxExec, VmLinuxUpload, VmLinuxGet | Operacja wymaga uruchomionej maszyny puli (start trwa od kilkudziesięciu sekund do minut i zajmuje gniazdo wspólne dla wszystkich sesji serwera); czas wyznacza maszyna i klient danaco-vm, jednakowe po obu stronach. Zmierzono Info i Status każdej puli oraz VmCatalog. |
| 7 | VmWindowsStart, VmWindowsStop, VmWindowsExec, VmWindowsUpload, VmWindowsGet, VmWindowsScreenshot, VmWindowsInput | Operacja wymaga uruchomionej maszyny puli (start trwa od kilkudziesięciu sekund do minut i zajmuje gniazdo wspólne dla wszystkich sesji serwera); czas wyznacza maszyna i klient danaco-vm, jednakowe po obu stronach. Zmierzono Info i Status każdej puli oraz VmCatalog. |
| 11 | VmAndroidStart, VmAndroidStop, VmAndroidExec, VmAndroidUpload, VmAndroidGet, VmAndroidScreenshot, VmAndroidInput, VmAndroidInstall, VmAndroidRun, VmAndroidUi, VmAndroidLogcat | Operacja wymaga uruchomionej maszyny puli (start trwa od kilkudziesięciu sekund do minut i zajmuje gniazdo wspólne dla wszystkich sesji serwera); czas wyznacza maszyna i klient danaco-vm, jednakowe po obu stronach. Zmierzono Info i Status każdej puli oraz VmCatalog. |
| 11 | VmDesignStudioStart, VmDesignStudioStop, VmDesignStudioExec, VmDesignStudioUpload, VmDesignStudioGet, VmDesignStudioScreenshot, VmDesignStudioInput, VmDesignStudioSheet, VmDesignStudioRender, VmDesignStudioPreview, VmDesignStudioProfile | Operacja wymaga uruchomionej maszyny puli (start trwa od kilkudziesięciu sekund do minut i zajmuje gniazdo wspólne dla wszystkich sesji serwera); czas wyznacza maszyna i klient danaco-vm, jednakowe po obu stronach. Zmierzono Info i Status każdej puli oraz VmCatalog. |

## Porównanie według scenariusza (mediany)

Czasy w milisekundach, rozmiary w znakach trafiających do kontekstu. Przyspieszenie to iloraz czasu doręczenia MCP do natywnego, oszczędność znaków to iloraz znaków MCP do natywnych; wartość powyżej 1 oznacza przewagę narzędzia natywnego.

| Scenariusz | MCP zwrot | MCP doręczenie | MCP znaki | Natywne zwrot | Natywne doręczenie | Natywne znaki | Przyspieszenie | Oszczędność znaków |
|---|---|---|---|---|---|---|---|---|
| read-head | 2.22 | 2.22 | 2531 | 0.13 | 0.42 | 1158 | 5.34 | 2.19 |
| read-full | 5.65 | 5.65 | 10115 | 0.13 | 0.66 | 1161 | 8.58 | 8.71 |
| search-content-files | 5.76 | 5.76 | 4329 | 0.16 | 2.50 | 959 | 2.31 | 4.51 |
| search-content-lines | 5.58 | 5.58 | 2798 | 0.16 | 2.50 | 1159 | 2.23 | 2.41 |
| search-file-glob | 8.83 | 8.83 | 5432 | 0.14 | 1.25 | 1159 | 7.07 | 4.69 |
| stat-path | 0.83 | 0.83 | 372 | 0.13 | 0.32 | 135 | 2.58 | 2.76 |
| bash-echo | 5.35 | 5.35 | 55 | 0.17 | 1.98 | 23 | 2.71 | 2.39 |
| bash-output | 9.13 | 9.13 | 4407 | 0.15 | 3.09 | 1005 | 2.95 | 4.38 |
| bash-background | 2.24 | 259.82 | 3001 | 0.23 | 198.15 | 22 | 1.31 | 136.41 |
| work-list | 1.33 | 1.33 | 815 | 0.09 | 0.48 | 1158 | 2.76 | 0.70 |
| git-status | 3.73 | 3.73 | 126 | 0.15 | 2.40 | 118 | 1.56 | 1.07 |
| git-diff | 6.33 | 6.33 | 201 | 0.15 | 2.33 | 71 | 2.72 | 2.83 |
| git-log | 3.74 | 3.74 | 126 | 0.16 | 2.33 | 78 | 1.60 | 1.61 |
| status-default | 6.41 | 6.41 | 2121 | 0.12 | 0.87 | 382 | 7.37 | 5.55 |
| task-list | 0.71 | 0.71 | 165 | 0.12 | 0.23 | 14 | 3.13 | 11.79 |
| report-render | 2.00 | 2.00 | 267 | 0.13 | 0.61 | 382 | 3.27 | 0.70 |
| cron-list | 0.66 | 0.66 | 73 | 0.11 | 0.21 | 18 | 3.12 | 4.06 |
| powershell-echo | 152.48 | 152.48 | 55 | 0.24 | 213.79 | 24 | 0.71 | 2.29 |
| write-create | 1.70 | 1.70 | 280 | 0.14 | 0.60 | 142 | 2.82 | 1.97 |
| edit-replace | 1.87 | 1.87 | 317 | 0.13 | 1.29 | 190 | 1.45 | 1.67 |
| edit-multi | 1.92 | 1.92 | 317 | 0.17 | 1.41 | 298 | 1.37 | 1.06 |
| notebook-read | 1.13 | 1.13 | 150 | 0.12 | 0.44 | 269 | 2.57 | 0.56 |
| notebook-replace | 2.06 | 2.06 | 289 | 0.12 | 6.54 | 212 | 0.32 | 1.36 |
| work-status | 1.15 | 1.15 | 501 | 0.10 | 0.47 | 56 | 2.44 | 8.95 |
| work-output | 1.29 | 1.29 | 642 | 0.12 | 0.68 | 290 | 1.89 | 2.21 |
| monitor-pattern | 251.88 | 251.88 | 266 | 0.09 | 0.85 | 62 | 296.32 | 4.29 |
| git-show | 8.05 | 8.05 | 568 | 0.15 | 2.78 | 261 | 2.90 | 2.18 |
| git-branch-list | 4.57 | 4.57 | 87 | 0.15 | 2.75 | 56 | 1.66 | 1.55 |
| git-branch-create | 5.66 | 5.66 | 90 | 0.16 | 4.13 | 36 | 1.37 | 2.50 |
| git-commit | 17.19 | 17.19 | 115 | 0.17 | 12.45 | 77 | 1.38 | 1.49 |
| lsp-symbols | 2.43 | 2.43 | 220 | 0.17 | 0.84 | 172 | 2.91 | 1.28 |
| lsp-definition | 2.01 | 2.01 | 108 | 0.16 | 0.81 | 190 | 2.49 | 0.57 |
| search-code | 14.59 | 14.59 | 2056 | 0.22 | 5.83 | 1162 | 2.50 | 1.77 |
| task-create | 1.51 | 1.51 | 315 | 0.13 | 0.53 | 18 | 2.85 | 17.50 |
| task-get | 0.87 | 0.87 | 253 | 0.13 | 0.30 | 40 | 2.89 | 6.33 |
| task-update | 1.45 | 1.45 | 308 | 0.15 | 0.60 | 20 | 2.39 | 15.40 |
| task-list-filled | 1.61 | 1.61 | 1822 | 0.12 | 0.37 | 248 | 4.31 | 7.35 |
| cron-create | 1.03 | 1.03 | 156 | 0.14 | 0.55 | 50 | 1.88 | 3.12 |
| cron-delete | 0.90 | 0.90 | 66 | 0.14 | 0.61 | 48 | 1.46 | 1.38 |
| cron-list-filled | 1.02 | 1.02 | 905 | 0.12 | 0.38 | 495 | 2.71 | 1.83 |
| report-add | 0.65 | 0.65 | 188 | 0.13 | 0.30 | 34 | 2.15 | 5.53 |
| report-stats | 2.29 | 2.29 | 327 | 0.14 | 1.07 | 411 | 2.14 | 0.80 |
| agent-list | 0.53 | 0.53 | 232 | 0.12 | 0.25 | 33 | 2.13 | 7.03 |
| agent-result-missing | 0.48 | 0.48 | 122 | 0.11 | 0.23 | 77 | 2.12 | 1.58 |
| agent-send-missing | 0.42 | 0.42 | 122 | 0.12 | 0.26 | 77 | 1.61 | 1.58 |
| agent-stop-missing | 0.44 | 0.44 | 122 | 0.12 | 0.26 | 77 | 1.73 | 1.58 |
| search-programs | 66.39 | 66.39 | 6617 | 0.14 | 1.22 | 1161 | 54.60 | 5.70 |
| programs-catalog | 11.90 | 11.90 | 8280 | 0.16 | 0.52 | 907 | 22.89 | 9.13 |
| programs-catalog-category | 25.43 | 25.43 | 5356 | 0.12 | 0.38 | 581 | 67.28 | 9.22 |
| programs-describe | 21.77 | 21.77 | 2802 | 0.13 | 0.40 | 1162 | 53.90 | 2.41 |
| programs-describe-skill | 21.95 | 21.95 | 10096 | 0.12 | 0.60 | 1163 | 36.53 | 8.68 |
| programs-run | 60.48 | 60.48 | 304 | 0.18 | 16.08 | 174 | 3.76 | 1.75 |
| programs-3d-list | 15.14 | 15.14 | 981 | 0.13 | 0.41 | 438 | 37.10 | 2.24 |
| programs-ai-list | 11.84 | 11.84 | 808 | 0.13 | 0.39 | 313 | 30.06 | 2.58 |
| programs-audio-list | 14.07 | 14.07 | 1385 | 0.13 | 0.41 | 685 | 34.48 | 2.02 |
| programs-code-list | 12.20 | 12.20 | 5239 | 0.14 | 0.54 | 1162 | 22.48 | 4.51 |
| programs-own-list | 11.76 | 11.76 | 7927 | 0.13 | 0.49 | 1161 | 24.19 | 6.83 |
| programs-data-list | 12.96 | 12.96 | 2742 | 0.17 | 0.52 | 1161 | 24.98 | 2.36 |
| programs-devops-list | 15.12 | 15.12 | 2246 | 0.23 | 0.80 | 1160 | 19.02 | 1.94 |
| programs-diagnostics-list | 12.09 | 12.09 | 1284 | 0.13 | 0.41 | 599 | 29.19 | 2.14 |
| programs-documents-list | 14.08 | 14.08 | 2093 | 0.14 | 0.44 | 947 | 32.30 | 2.21 |
| programs-graphics-list | 12.40 | 12.40 | 1878 | 0.13 | 0.44 | 915 | 28.24 | 2.05 |
| programs-images-list | 12.09 | 12.09 | 1235 | 0.12 | 0.37 | 563 | 32.57 | 2.19 |
| programs-mobile-list | 12.52 | 12.52 | 9376 | 0.13 | 0.47 | 1162 | 26.41 | 8.07 |
| programs-security-list | 12.55 | 12.55 | 1074 | 0.13 | 0.39 | 481 | 32.35 | 2.23 |
| programs-tests-list | 12.22 | 12.22 | 1331 | 0.14 | 0.42 | 594 | 29.02 | 2.24 |
| programs-video-list | 12.11 | 12.11 | 1212 | 0.11 | 0.36 | 581 | 33.44 | 2.09 |
| programs-web-list | 11.85 | 11.85 | 1354 | 0.12 | 0.36 | 566 | 32.72 | 2.39 |
| vm-catalog | 2.54 | 2.54 | 2150 | 0.21 | 121.56 | 846 | 0.02 | 2.54 |
| vm-catalog-occupancy | 3.11 | 290.91 | 5854 | 0.23 | 126.36 | 846 | 2.30 | 6.92 |
| vm-linux-info | 2.78 | 2.78 | 10193 | 0.14 | 0.56 | 876 | 5.00 | 11.64 |
| vm-linux-status | 82.19 | 82.19 | 617 | 0.21 | 68.56 | 97 | 1.20 | 6.36 |
| vm-windows-info | 2.76 | 2.76 | 10195 | 0.13 | 0.50 | 839 | 5.53 | 12.15 |
| vm-windows-status | 78.81 | 78.81 | 481 | 0.21 | 69.59 | 97 | 1.13 | 4.96 |
| vm-android-info | 2.47 | 2.47 | 10195 | 0.14 | 0.51 | 733 | 4.89 | 13.91 |
| vm-android-status | 73.05 | 73.05 | 631 | 0.20 | 68.11 | 97 | 1.07 | 6.50 |
| vm-designstudio-info | 2.40 | 2.40 | 10201 | 0.14 | 0.83 | 1162 | 2.89 | 8.78 |
| vm-designstudio-status | 53.26 | 53.26 | 1975 | 0.25 | 51.33 | 74 | 1.04 | 26.69 |
| powershell-once | 165.37 | 165.37 | 55 | 0.28 | 212.94 | 24 | 0.78 | 2.29 |
| fetch-cached | 1.95 | 1.95 | 226 | 0.15 | 0.98 | 184 | 1.99 | 1.23 |
| fetch-network | 47.13 | 47.13 | 226 | 0.17 | 39.12 | 184 | 1.21 | 1.23 |
| search-web | 4.96 | 4.96 | 1350 | 0.15 | 0.42 | 1161 | 11.78 | 1.16 |

## Szczegóły

| Scenariusz | Strona | Narzędzie | Pomiar | Błędy | Wywołania dodatkowe | Pełny wynik (zn.) | Uwagi |
|---|---|---|---|---|---|---|---|
| read-head | MCP | Read | zmierzono 7× | 0 | 0 | — | — |
| read-head | natywne | Read | zmierzono 7× | 0 | 0 | 2529 | — |
| read-full | MCP | Read | zmierzono 7× | 0 | 0 | — | — |
| read-full | natywne | Read | zmierzono 7× | 0 | 0 | 25452 | — |
| search-content-files | MCP | SearchContent | zmierzono 7× | 0 | 0 | — | — |
| search-content-files | natywne | SearchContent | zmierzono 7× | 0 | 0 | 952 | — |
| search-content-lines | MCP | SearchContent | zmierzono 7× | 0 | 0 | — | — |
| search-content-lines | natywne | SearchContent | zmierzono 7× | 0 | 0 | 1159 | — |
| search-file-glob | MCP | SearchFile | zmierzono 7× | 0 | 0 | — | — |
| search-file-glob | natywne | SearchFile | zmierzono 7× | 0 | 0 | 1258 | — |
| stat-path | MCP | Stat | zmierzono 7× | 0 | 0 | — | — |
| stat-path | natywne | Stat | zmierzono 7× | 0 | 0 | 128 | — |
| bash-echo | MCP | Bash | zmierzono 7× | 0 | 0 | — | — |
| bash-echo | natywne | Bash | zmierzono 7× | 0 | 0 | 16 | — |
| bash-output | MCP | Bash | zmierzono 7× | 0 | 0 | — | — |
| bash-output | natywne | Bash | zmierzono 7× | 0 | 0 | 998 | — |
| bash-background | MCP | Bash | zmierzono 3× | 0 | 15 | — | — |
| bash-background | natywne | Bash | zmierzono 3× | 0 | 0 | 15 | — |
| work-list | MCP | Jobs | zmierzono 7× | 0 | 0 | — | — |
| work-list | natywne | Work | zmierzono 7× | 0 | 0 | 1027 | — |
| git-status | MCP | GitStatus | zmierzono 7× | 0 | 0 | — | — |
| git-status | natywne | GitStatus | zmierzono 7× | 0 | 0 | 111 | — |
| git-diff | MCP | GitDiff | zmierzono 7× | 0 | 0 | — | — |
| git-diff | natywne | GitDiff | zmierzono 7× | 0 | 0 | 64 | — |
| git-log | MCP | GitLog | zmierzono 7× | 0 | 0 | — | — |
| git-log | natywne | GitLog | zmierzono 7× | 0 | 0 | 71 | — |
| status-default | MCP | Status | zmierzono 7× | 0 | 0 | — | — |
| status-default | natywne | Status | zmierzono 7× | 0 | 0 | 374 | — |
| task-list | MCP | TaskList | zmierzono 7× | 0 | 0 | — | — |
| task-list | natywne | TaskList | zmierzono 7× | 0 | 0 | 6 | — |
| report-render | MCP | Report | zmierzono 7× | 0 | 0 | — | — |
| report-render | natywne | Report | zmierzono 7× | 0 | 0 | 374 | — |
| cron-list | MCP | CronList | zmierzono 7× | 0 | 0 | — | — |
| cron-list | natywne | CronList | zmierzono 7× | 0 | 0 | 10 | — |
| powershell-echo | MCP | PowerShell | zmierzono 3× | 0 | 0 | — | — |
| powershell-echo | natywne | PowerShell | zmierzono 3× | 0 | 0 | 16 | — |
| write-create | MCP | Write | zmierzono 7× | 0 | 0 | — | — |
| write-create | natywne | Write | zmierzono 7× | 0 | 0 | 134 | — |
| edit-replace | MCP | Edit | zmierzono 7× | 0 | 0 | — | — |
| edit-replace | natywne | Edit | zmierzono 7× | 0 | 0 | 182 | — |
| edit-multi | MCP | Edit | zmierzono 7× | 0 | 0 | — | — |
| edit-multi | natywne | Edit | zmierzono 7× | 0 | 0 | 290 | — |
| notebook-read | MCP | NotebookEdit | zmierzono 7× | 0 | 0 | — | — |
| notebook-read | natywne | NotebookEdit | zmierzono 7× | 0 | 0 | 261 | — |
| notebook-replace | MCP | NotebookEdit | zmierzono 7× | 0 | 0 | — | — |
| notebook-replace | natywne | NotebookEdit | zmierzono 7× | 0 | 0 | 204 | — |
| work-status | MCP | Jobs | zmierzono 7× | 0 | 0 | — | — |
| work-status | natywne | Work | zmierzono 7× | 0 | 0 | 48 | — |
| work-output | MCP | Jobs | zmierzono 7× | 0 | 0 | — | — |
| work-output | natywne | Work | zmierzono 7× | 0 | 0 | 282 | — |
| monitor-pattern | MCP | Monitor | zmierzono 7× | 0 | 0 | — | — |
| monitor-pattern | natywne | Monitor | zmierzono 7× | 0 | 0 | 54 | — |
| git-show | MCP | GitShow | zmierzono 7× | 0 | 0 | — | — |
| git-show | natywne | GitShow | zmierzono 7× | 0 | 0 | 253 | — |
| git-branch-list | MCP | GitBranch | zmierzono 7× | 0 | 0 | — | — |
| git-branch-list | natywne | GitBranch | zmierzono 7× | 0 | 0 | 48 | — |
| git-branch-create | MCP | GitBranch | zmierzono 7× | 0 | 0 | — | — |
| git-branch-create | natywne | GitBranch | zmierzono 7× | 0 | 0 | 28 | — |
| git-commit | MCP | GitCommit | zmierzono 7× | 0 | 0 | — | — |
| git-commit | natywne | GitCommit | zmierzono 7× | 0 | 0 | 69 | — |
| lsp-symbols | MCP | Lsp | zmierzono 7× | 0 | 0 | — | — |
| lsp-symbols | natywne | Lsp | zmierzono 7× | 0 | 0 | 164 | — |
| lsp-definition | MCP | Lsp | zmierzono 7× | 0 | 0 | — | — |
| lsp-definition | natywne | Lsp | zmierzono 7× | 0 | 0 | 182 | — |
| search-code | MCP | SearchCode | zmierzono 7× | 0 | 0 | — | — |
| search-code | natywne | SearchCode | zmierzono 7× | 0 | 0 | 2078 | — |
| task-create | MCP | TaskCreate | zmierzono 7× | 0 | 0 | — | — |
| task-create | natywne | TaskCreate | zmierzono 7× | 0 | 0 | 10 | — |
| task-get | MCP | TaskGet | zmierzono 7× | 0 | 0 | — | — |
| task-get | natywne | TaskGet | zmierzono 7× | 0 | 0 | 32 | — |
| task-update | MCP | TaskUpdate | zmierzono 7× | 0 | 0 | — | — |
| task-update | natywne | TaskUpdate | zmierzono 7× | 0 | 0 | 12 | — |
| task-list-filled | MCP | TaskList | zmierzono 7× | 0 | 0 | — | — |
| task-list-filled | natywne | TaskList | zmierzono 7× | 0 | 0 | 240 | — |
| cron-create | MCP | CronCreate | zmierzono 7× | 0 | 0 | — | — |
| cron-create | natywne | CronCreate | zmierzono 7× | 0 | 0 | 42 | — |
| cron-delete | MCP | CronDelete | zmierzono 7× | 0 | 0 | — | — |
| cron-delete | natywne | CronDelete | zmierzono 7× | 0 | 0 | 40 | — |
| cron-list-filled | MCP | CronList | zmierzono 7× | 0 | 0 | — | — |
| cron-list-filled | natywne | CronList | zmierzono 7× | 0 | 0 | 487 | — |
| report-add | MCP | Report | zmierzono 7× | 0 | 0 | — | — |
| report-add | natywne | Report | zmierzono 7× | 0 | 0 | 26 | — |
| report-stats | MCP | Report | zmierzono 7× | 0 | 0 | — | — |
| report-stats | natywne | Report | zmierzono 7× | 0 | 0 | 403 | — |
| agent-list | MCP | AgentList | zmierzono 7× | 0 | 0 | — | — |
| agent-list | natywne | AgentList | zmierzono 7× | 0 | 0 | 25 | — |
| agent-result-missing | MCP | AgentResult | zmierzono 7× | 7 | 0 | — | — |
| agent-result-missing | natywne | AgentResult | zmierzono 7× | 7 | 0 | 69 | — |
| agent-send-missing | MCP | AgentSend | zmierzono 7× | 7 | 0 | — | — |
| agent-send-missing | natywne | AgentSend | zmierzono 7× | 7 | 0 | 69 | — |
| agent-stop-missing | MCP | AgentStop | zmierzono 7× | 7 | 0 | — | — |
| agent-stop-missing | natywne | AgentStop | zmierzono 7× | 7 | 0 | 69 | — |
| search-programs | MCP | SearchPrograms | zmierzono 7× | 0 | 0 | — | — |
| search-programs | natywne | SearchPrograms | zmierzono 7× | 0 | 0 | 1723 | — |
| programs-catalog | MCP | ProgramsCatalog | zmierzono 7× | 0 | 0 | — | — |
| programs-catalog | natywne | ProgramsCatalog | zmierzono 7× | 0 | 0 | 899 | — |
| programs-catalog-category | MCP | ProgramsCatalog | zmierzono 7× | 0 | 0 | — | — |
| programs-catalog-category | natywne | ProgramsCatalog | zmierzono 7× | 0 | 0 | 573 | — |
| programs-describe | MCP | ProgramsDescribe | zmierzono 7× | 0 | 0 | — | — |
| programs-describe | natywne | ProgramsDescribe | zmierzono 7× | 0 | 0 | 2111 | — |
| programs-describe-skill | MCP | ProgramsDescribe | zmierzono 7× | 0 | 0 | — | — |
| programs-describe-skill | natywne | ProgramsDescribe | zmierzono 7× | 0 | 0 | 11809 | — |
| programs-run | MCP | ProgramsRun | zmierzono 7× | 0 | 0 | — | — |
| programs-run | natywne | ProgramsRun | zmierzono 7× | 0 | 0 | 166 | — |
| programs-3d-list | MCP | Programs3d | zmierzono 7× | 0 | 0 | — | — |
| programs-3d-list | natywne | Programs3d | zmierzono 7× | 0 | 0 | 430 | — |
| programs-ai-list | MCP | ProgramsAi | zmierzono 7× | 0 | 0 | — | — |
| programs-ai-list | natywne | ProgramsAi | zmierzono 7× | 0 | 0 | 305 | — |
| programs-audio-list | MCP | ProgramsAudio | zmierzono 7× | 0 | 0 | — | — |
| programs-audio-list | natywne | ProgramsAudio | zmierzono 7× | 0 | 0 | 677 | — |
| programs-code-list | MCP | ProgramsCode | zmierzono 7× | 0 | 0 | — | — |
| programs-code-list | natywne | ProgramsCode | zmierzono 7× | 0 | 0 | 2351 | — |
| programs-own-list | MCP | ProgramsOwn | zmierzono 7× | 0 | 0 | — | — |
| programs-own-list | natywne | ProgramsOwn | zmierzono 7× | 0 | 0 | 1754 | — |
| programs-data-list | MCP | ProgramsData | zmierzono 7× | 0 | 0 | — | — |
| programs-data-list | natywne | ProgramsData | zmierzono 7× | 0 | 0 | 1208 | — |
| programs-devops-list | MCP | ProgramsDevops | zmierzono 7× | 0 | 0 | — | — |
| programs-devops-list | natywne | ProgramsDevops | zmierzono 7× | 0 | 0 | 1035 | — |
| programs-diagnostics-list | MCP | ProgramsDiagnostics | zmierzono 7× | 0 | 0 | — | — |
| programs-diagnostics-list | natywne | ProgramsDiagnostics | zmierzono 7× | 0 | 0 | 591 | — |
| programs-documents-list | MCP | ProgramsDocuments | zmierzono 7× | 0 | 0 | — | — |
| programs-documents-list | natywne | ProgramsDocuments | zmierzono 7× | 0 | 0 | 939 | — |
| programs-graphics-list | MCP | ProgramsGraphics | zmierzono 7× | 0 | 0 | — | — |
| programs-graphics-list | natywne | ProgramsGraphics | zmierzono 7× | 0 | 0 | 907 | — |
| programs-images-list | MCP | ProgramsImages | zmierzono 7× | 0 | 0 | — | — |
| programs-images-list | natywne | ProgramsImages | zmierzono 7× | 0 | 0 | 555 | — |
| programs-mobile-list | MCP | ProgramsMobile | zmierzono 7× | 0 | 0 | — | — |
| programs-mobile-list | natywne | ProgramsMobile | zmierzono 7× | 0 | 0 | 2040 | — |
| programs-security-list | MCP | ProgramsSecurity | zmierzono 7× | 0 | 0 | — | — |
| programs-security-list | natywne | ProgramsSecurity | zmierzono 7× | 0 | 0 | 473 | — |
| programs-tests-list | MCP | ProgramsTests | zmierzono 7× | 0 | 0 | — | — |
| programs-tests-list | natywne | ProgramsTests | zmierzono 7× | 0 | 0 | 586 | — |
| programs-video-list | MCP | ProgramsVideo | zmierzono 7× | 0 | 0 | — | — |
| programs-video-list | natywne | ProgramsVideo | zmierzono 7× | 0 | 0 | 573 | — |
| programs-web-list | MCP | ProgramsWeb | zmierzono 7× | 0 | 0 | — | — |
| programs-web-list | natywne | ProgramsWeb | zmierzono 7× | 0 | 0 | 558 | — |
| vm-catalog | MCP | VmCatalog | zmierzono 7× | 0 | 0 | — | — |
| vm-catalog | natywne | VmCatalog | zmierzono 7× | 0 | 0 | 838 | — |
| vm-catalog-occupancy | MCP | VmCatalog | zmierzono 7× | 0 | 28 | — | — |
| vm-catalog-occupancy | natywne | VmCatalog | zmierzono 7× | 0 | 0 | 838 | — |
| vm-linux-info | MCP | VmLinuxInfo | zmierzono 7× | 0 | 0 | — | — |
| vm-linux-info | natywne | VmLinuxInfo | zmierzono 7× | 0 | 0 | 868 | — |
| vm-linux-status | MCP | VmLinuxStatus | zmierzono 7× | 0 | 0 | — | — |
| vm-linux-status | natywne | VmLinuxStatus | zmierzono 7× | 0 | 0 | 89 | — |
| vm-windows-info | MCP | VmWindowsInfo | zmierzono 7× | 0 | 0 | — | — |
| vm-windows-info | natywne | VmWindowsInfo | zmierzono 7× | 0 | 0 | 831 | — |
| vm-windows-status | MCP | VmWindowsStatus | zmierzono 7× | 0 | 0 | — | — |
| vm-windows-status | natywne | VmWindowsStatus | zmierzono 7× | 0 | 0 | 89 | — |
| vm-android-info | MCP | VmAndroidInfo | zmierzono 7× | 0 | 0 | — | — |
| vm-android-info | natywne | VmAndroidInfo | zmierzono 7× | 0 | 0 | 725 | — |
| vm-android-status | MCP | VmAndroidStatus | zmierzono 7× | 0 | 0 | — | — |
| vm-android-status | natywne | VmAndroidStatus | zmierzono 7× | 0 | 0 | 89 | — |
| vm-designstudio-info | MCP | VmDesignStudioInfo | zmierzono 7× | 0 | 0 | — | — |
| vm-designstudio-info | natywne | VmDesignStudioInfo | zmierzono 7× | 0 | 0 | 3251 | — |
| vm-designstudio-status | MCP | VmDesignStudioStatus | zmierzono 7× | 0 | 0 | — | — |
| vm-designstudio-status | natywne | VmDesignStudioStatus | zmierzono 7× | 0 | 0 | 66 | — |
| powershell-once | MCP | PowerShell | zmierzono 3× | 0 | 0 | — | — |
| powershell-once | natywne | PowerShell | zmierzono 3× | 0 | 0 | 16 | — |
| fetch-cached | MCP | Fetch | zmierzono 3× | 0 | 0 | — | — |
| fetch-cached | natywne | Fetch | zmierzono 3× | 0 | 0 | 176 | — |
| fetch-network | MCP | Fetch | zmierzono 3× | 0 | 0 | — | — |
| fetch-network | natywne | Fetch | zmierzono 3× | 0 | 0 | 176 | — |
| search-web | MCP | SearchWeb | zmierzono 3× | 0 | 0 | — | — |
| search-web | natywne | SearchWeb | zmierzono 3× | 0 | 0 | 1120 | — |
