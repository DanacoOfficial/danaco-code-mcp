# Pomiar narzędzi: MCP a natywne

Wygenerowano: 2026-11-19T20:48:07.149Z; środowisko: Bun 1.4.2; scenariusze: `/danaco-nexus/danaco-projects/danaco-code-mcp-worktrees/integration/native/bench/scenarios.json`.

## Strony pomiaru

| Strona | Stan | Narzędzia | Start (ms) | Źródło | Uwagi |
|---|---|---|---|---|---|
| MCP | dostępna | 227 | 566 | python3 /danaco-nexus/danaco-projects/danaco-code-mcp-worktrees/integration/build/danaco_mcp.py | — |
| natywne | dostępna | 121 | 44 | /danaco-nexus/danaco-projects/danaco-code-mcp-worktrees/integration/native/index.ts | — |

## Podsumowanie

- narzędzia zmierzone po obu stronach: 97 (scenariusze: 120 z 120); niezmierzone z podaną przyczyną: 1
- przyspieszenie co najmniej 2×: 65 narzędzi; poniżej: 32; wolniejsze od MCP: 2
- mediana przyspieszenia narzędzi: 2.62×; mediana oszczędności znaków: 2.29×; narzędzia z wynikiem dłuższym niż MCP: 8
- mediana czasu do zwrotu sterowania po stronie natywnej: 0.145 ms
- Metoda: serwer MCP uruchomiony raz i wywoływany przez JSON-RPC na stdio; narzędzia natywne wywoływane w procesie przez `createNative` z `native/index.ts` (ta sama droga co w Code CLI). Każdy scenariusz to 1 wywołanie rozgrzewające i 7 pomiarów (3 dla PowerShell i zadania w tle); tabele podają medianę.
- Zwrot sterowania: narzędzie natywne oddaje sterowanie po przyjęciu zadania, a wynik doręcza zdarzeniem; MCP wstrzymuje model do końca wywołania, więc po stronie MCP zwrot równa się doręczeniu.
- Pomiary poniżej 1 ms mają rozrzut porównywalny z różnicą stron; ilorazy takich narzędzi są orientacyjne.
- Monitor: scenariusz monitor-pattern mierzy samo wywołanie (MCP blokuje do pierwszego trafienia, narzędzie natywne rejestruje subskrypcję i wraca od razu), więc jego iloraz wynika z modelu pracy, nie z szybkości kodu. Scenariusz monitor-first-hit porównuje czas do pojawienia się pierwszego trafienia w kontekście: po stronie natywnej dolicza pierwsze zdarzenie stanu subskrypcji i jego znaki.
- Usprawnienia wdrożone przy pomiarze (każde z testem): SearchContent uruchamia ripgrep z jednym wątkiem dla drzewa do 400 wpisów (scenariusz 200 plików: 5,7 → 2,5 ms); kontrola składni Pythona startuje interpreter w trybie izolowanym bez modułu site, zapamiętuje wynik dla tej samej treści w obrębie wywołania i sprawdza treść przed zmianą i po zmianie równolegle (NotebookEdit, zamiana komórki: 12,6 → 6,5 ms); narzędzia Git odczytują sterowniki filtrów równolegle z ustaleniem katalogu repozytorium (GitStatus: 2,6 → 2,4 ms).
- Maszyny: pomiar nie uruchamia maszyn. Obie strony wywołują zamiennik klienta maszyn podstawiony na początku `PATH` (stałe odpowiedzi w układzie klienta, osobny egzemplarz i licznik uruchomień dla każdej strony). Mierzony jest narzut narzędzia (złożenie polecenia klienta, obróbka wyniku, stan sesji, kroki bezpieczeństwa) i liczba znaków; czasu pracy maszyny pomiar nie obejmuje. Tabela szczegółów podaje liczbę uruchomień klienta na pomiar: przy rzeczywistym kliencie to ona wyznacza czas.
- Sieć: Fetch i SearchWeb korzystają z lokalnego serwera stron próbnych (127.0.0.1, osobny proces) wskazanego obu stronom zmiennymi `DANACO_TOOLS_WEB_LOCAL_ALLOWED` i `DANACO_TOOLS_WEB_SEARCH_URL`; pomiar nie wysyła zapytań do internetu.
- Agenci: AgentResult, AgentSend i AgentStop są mierzone na ścieżce odmowy (agent nie istnieje), bo agenta po stronie MCP tworzy wyłącznie AgentStart z rzeczywistą turą modelu.

## Porównanie według narzędzia

Wiersz zestawia scenariusze narzędzia zmierzone po obu stronach: czasy i znaki to średnie median scenariuszy, ilorazy to średnie geometryczne ilorazów scenariuszy. Zwrot to czas do zwrotu sterowania, doręczenie to czas do pojawienia się wyniku w kontekście.

| Narzędzie | Scenariusze | MCP zwrot | MCP doręczenie | MCP znaki | Natywne zwrot | Natywne doręczenie | Natywne znaki | Przyspieszenie | Oszczędność znaków | Błędy |
|---|---|---|---|---|---|---|---|---|---|---|
| AgentList | 1 | 0.47 | 0.47 | 232 | 0.12 | 0.23 | 33 | 2.06 ~ | 7.03 | 0 |
| AgentResult | 1 | 0.44 | 0.44 | 122 | 0.12 | 0.24 | 77 | 1.88 ~ | 1.58 | 14 |
| AgentSend | 1 | 0.40 | 0.40 | 122 | 0.12 | 0.24 | 77 | 1.70 ~ | 1.58 | 14 |
| AgentStop | 1 | 0.40 | 0.40 | 122 | 0.12 | 0.23 | 77 | 1.76 ~ | 1.58 | 14 |
| Bash | 3 | 5.69 | 40.02 | 2021 | 0.17 | 29.19 | 350 | 1.96 | 9.01 | 0 |
| CronCreate | 1 | 1.17 | 1.17 | 156 | 0.14 | 0.56 | 50 | 2.08 | 3.12 | 0 |
| CronDelete | 1 | 1.08 | 1.08 | 66 | 0.14 | 0.58 | 48 | 1.86 | 1.38 | 0 |
| CronList | 2 | 0.84 | 0.84 | 489 | 0.13 | 0.32 | 257 | 2.53 ~ | 2.72 | 0 |
| Edit | 2 | 1.97 | 1.97 | 317 | 0.22 | 1858.50 | 244 | 0.00 | 1.33 | 0 |
| Fetch | 2 | 2.48 | 2.48 | 1726 | 0.16 | 0.84 | 446 | 2.99 | 3.87 | 0 |
| GitBranch | 2 | 5.55 | 5.55 | 89 | 0.21 | 2.41 | 46 | 2.32 | 1.97 | 0 |
| GitCommit | 1 | 16.45 | 16.45 | 115 | 0.18 | 7.84 | 77 | 2.10 | 1.49 | 0 |
| GitDiff | 1 | 6.03 | 6.03 | 201 | 0.15 | 1.30 | 71 | 4.65 | 2.83 | 0 |
| GitLog | 1 | 3.47 | 3.47 | 126 | 0.15 | 1.15 | 78 | 3.03 | 1.61 | 0 |
| GitShow | 1 | 9.42 | 9.42 | 568 | 0.22 | 1.96 | 261 | 4.80 | 2.18 | 0 |
| GitStatus | 1 | 3.73 | 3.73 | 126 | 0.15 | 1.29 | 118 | 2.90 | 1.07 | 0 |
| Lsp | 2 | 2.04 | 2.04 | 164 | 0.17 | 0.82 | 141 | 2.49 | 1.13 | 0 |
| Monitor | 2 | 251.46 | 251.46 | 266 | 0.13 | 252.79 | 119 | 8.71 | 2.55 | 0 |
| NotebookEdit | 2 | 1.46 | 1.46 | 220 | 0.15 | 0.82 | 179 | 1.91 | 1.18 | 0 |
| PowerShell | 2 | 148.21 | 148.21 | 55 | 0.23 | 16.68 | 24 | 18.33 | 2.29 | 0 |
| Programs3d | 1 | 12.03 | 12.03 | 981 | 0.15 | 0.47 | 438 | 25.34 | 2.24 | 0 |
| ProgramsAi | 1 | 11.96 | 11.96 | 808 | 0.14 | 0.42 | 313 | 28.61 | 2.58 | 0 |
| ProgramsAudio | 1 | 12.06 | 12.06 | 1385 | 0.14 | 0.41 | 685 | 29.57 | 2.02 | 0 |
| ProgramsCatalog | 2 | 18.40 | 18.40 | 6818 | 0.14 | 0.43 | 744 | 39.90 | 9.17 | 0 |
| ProgramsCode | 1 | 11.90 | 11.90 | 5239 | 0.15 | 0.58 | 1162 | 20.59 | 4.51 | 0 |
| ProgramsData | 1 | 13.20 | 13.20 | 2742 | 0.14 | 0.47 | 1161 | 28.03 | 2.36 | 0 |
| ProgramsDescribe | 2 | 23.46 | 23.46 | 6449 | 0.19 | 0.73 | 1163 | 35.86 | 4.58 | 0 |
| ProgramsDevops | 1 | 11.77 | 11.77 | 2246 | 0.13 | 0.42 | 1160 | 27.89 | 1.94 | 0 |
| ProgramsDiagnostics | 1 | 11.96 | 11.96 | 1284 | 0.14 | 0.44 | 599 | 27.30 | 2.14 | 0 |
| ProgramsDocuments | 1 | 11.93 | 11.93 | 2093 | 0.14 | 0.41 | 947 | 29.23 | 2.21 | 0 |
| ProgramsGraphics | 1 | 11.77 | 11.77 | 1878 | 0.12 | 0.39 | 915 | 30.04 | 2.05 | 0 |
| ProgramsImages | 1 | 11.61 | 11.61 | 1235 | 0.13 | 0.39 | 563 | 30.07 | 2.19 | 0 |
| ProgramsMobile | 1 | 11.88 | 11.88 | 9376 | 0.14 | 0.50 | 1162 | 23.57 | 8.07 | 0 |
| ProgramsOwn | 1 | 11.77 | 11.77 | 7927 | 0.13 | 0.50 | 1161 | 23.45 | 6.83 | 0 |
| ProgramsRun | 1 | 64.87 | 64.87 | 304 | 0.22 | 16.29 | 52 | 3.98 | 5.85 | 0 |
| ProgramsSecurity | 1 | 11.64 | 11.64 | 1074 | 0.14 | 0.46 | 481 | 25.48 | 2.23 | 0 |
| ProgramsTests | 1 | 13.14 | 13.14 | 1331 | 0.18 | 0.55 | 594 | 23.93 | 2.24 | 0 |
| ProgramsVideo | 1 | 13.23 | 13.23 | 1212 | 0.15 | 0.43 | 581 | 30.77 | 2.09 | 0 |
| ProgramsWeb | 1 | 13.47 | 13.47 | 1354 | 0.15 | 0.44 | 566 | 30.75 | 2.39 | 0 |
| Read | 2 | 3.51 | 3.51 | 6323 | 0.15 | 0.61 | 1160 | 5.61 | 4.36 | 0 |
| Report | 3 | 1.65 | 1.65 | 265 | 0.15 | 0.78 | 161 | 2.25 | 2.15 | 0 |
| SearchCode | 1 | 14.20 | 14.20 | 2056 | 0.17 | 7.16 | 1161 | 1.98 | 1.77 | 0 |
| SearchContent | 2 | 5.42 | 5.42 | 3565 | 0.17 | 2.89 | 1059 | 1.88 | 3.30 | 0 |
| SearchFile | 1 | 9.01 | 9.01 | 5432 | 0.23 | 3.88 | 1159 | 2.33 | 4.69 | 0 |
| SearchPrograms | 1 | 64.88 | 64.88 | 6617 | 0.15 | 1.11 | 1161 | 58.24 | 5.70 | 0 |
| SearchWeb | 2 | 2.24 | 2.24 | 803 | 0.14 | 0.65 | 780 | 3.91 | 1.03 | 0 |
| Stat | 1 | 0.92 | 0.92 | 372 | 0.14 | 0.36 | 135 | 2.58 ~ | 2.76 | 0 |
| Status | 2 | 5.83 | 5.83 | 1126 | 0.15 | 0.81 | 171 | 7.83 | 4.09 | 0 |
| TaskCreate | 1 | 1.66 | 1.66 | 315 | 0.14 | 0.57 | 18 | 2.93 | 17.50 | 0 |
| TaskGet | 1 | 0.89 | 0.89 | 253 | 0.12 | 0.26 | 40 | 3.42 ~ | 6.33 | 0 |
| TaskList | 2 | 1.05 | 1.05 | 994 | 0.12 | 0.28 | 131 | 3.66 | 9.30 | 0 |
| TaskUpdate | 1 | 1.41 | 1.41 | 308 | 0.14 | 0.53 | 20 | 2.68 | 15.40 | 0 |
| VmAndroidExec | 1 | 2.69 | 2.69 | 55 | 0.14 | 0.98 | 24 | 2.74 | 2.29 | 0 |
| VmAndroidGet | 1 | 3.72 | 3.72 | 175 | 0.16 | 2.12 | 166 | 1.76 | 1.05 | 0 |
| VmAndroidInfo | 1 | 2.55 | 2.55 | 10223 | 0.13 | 0.47 | 733 | 5.47 | 13.95 | 0 |
| VmAndroidInput | 1 | 3.58 | 3.58 | 162 | 0.17 | 2.06 | 18 | 1.74 | 9.00 | 0 |
| VmAndroidInstall | 1 | 2.60 | 2.60 | 164 | 0.15 | 0.98 | 123 | 2.66 | 1.33 | 0 |
| VmAndroidLogcat | 1 | 3.69 | 3.69 | 1969 | 0.14 | 2.02 | 1163 | 1.83 | 1.69 | 0 |
| VmAndroidRun | 1 | 2.63 | 2.63 | 90 | 0.14 | 1.52 | 49 | 1.73 | 1.84 | 0 |
| VmAndroidScreenshot | 1 | 4.15 | 4.15 | 1771 | 0.15 | 1.93 | 146 | 2.15 | 12.13 | 0 |
| VmAndroidStart | 1 | 2.87 | 2.87 | 133 | 0.14 | 1.11 | 125 | 2.58 | 1.06 | 0 |
| VmAndroidStatus | 1 | 3.98 | 3.98 | 512 | 0.16 | 1.82 | 97 | 2.19 | 5.28 | 0 |
| VmAndroidStop | 1 | 2.84 | 2.84 | 89 | 0.14 | 1.60 | 235 | 1.78 | 0.38 | 0 |
| VmAndroidUi | 1 | 3.76 | 3.76 | 1263 | 0.14 | 2.04 | 430 | 1.84 | 2.94 | 0 |
| VmAndroidUpload | 1 | 2.85 | 2.85 | 163 | 0.15 | 1.50 | 173 | 1.90 | 0.94 | 0 |
| VmCatalog | 2 | 2.42 | 10.18 | 3178 | 0.16 | 1.21 | 761 | 7.04 | 3.96 | 0 |
| VmDesignStudioExec | 1 | 2.71 | 2.71 | 55 | 0.15 | 1.09 | 24 | 2.48 | 2.29 | 0 |
| VmDesignStudioGet | 1 | 3.90 | 3.90 | 180 | 0.15 | 2.38 | 171 | 1.64 | 1.05 | 0 |
| VmDesignStudioInfo | 1 | 2.48 | 2.48 | 10229 | 0.14 | 0.78 | 1162 | 3.19 | 8.80 | 0 |
| VmDesignStudioInput | 1 | 2.66 | 2.66 | 95 | 0.17 | 1.04 | 18 | 2.55 | 5.28 | 0 |
| VmDesignStudioPreview | 1 | 3.87 | 3.87 | 177 | 0.14 | 1.96 | 96 | 1.98 | 1.84 | 0 |
| VmDesignStudioProfile | 1 | 2.64 | 2.64 | 76 | 0.15 | 2.43 | 85 | 1.09 | 0.89 | 0 |
| VmDesignStudioRender | 1 | 3.66 | 3.66 | 147 | 0.14 | 1.97 | 56 | 1.86 | 2.63 | 0 |
| VmDesignStudioScreenshot | 1 | 4.10 | 4.10 | 1781 | 0.15 | 2.06 | 151 | 1.99 | 11.79 | 0 |
| VmDesignStudioSheet | 1 | 3.90 | 3.90 | 201 | 0.14 | 2.05 | 105 | 1.90 | 1.91 | 0 |
| VmDesignStudioStart | 1 | 3.02 | 3.02 | 139 | 0.14 | 1.05 | 137 | 2.88 | 1.01 | 0 |
| VmDesignStudioStatus | 1 | 3.92 | 3.92 | 524 | 0.16 | 1.85 | 97 | 2.12 | 5.40 | 0 |
| VmDesignStudioStop | 1 | 2.76 | 2.76 | 89 | 0.14 | 2.62 | 288 | 1.05 | 0.31 | 0 |
| VmDesignStudioUpload | 1 | 2.79 | 2.79 | 163 | 0.14 | 1.46 | 173 | 1.92 | 0.94 | 0 |
| VmLinuxExec | 1 | 2.67 | 2.67 | 55 | 0.15 | 1.02 | 23 | 2.62 | 2.39 | 0 |
| VmLinuxGet | 1 | 3.93 | 3.93 | 173 | 0.14 | 2.12 | 163 | 1.86 | 1.06 | 0 |
| VmLinuxInfo | 1 | 2.49 | 2.49 | 10221 | 0.13 | 0.48 | 876 | 5.21 | 11.67 | 0 |
| VmLinuxStart | 1 | 3.16 | 3.16 | 131 | 0.15 | 1.09 | 120 | 2.91 | 1.09 | 0 |
| VmLinuxStatus | 1 | 3.76 | 3.76 | 508 | 0.17 | 1.92 | 97 | 1.96 | 5.24 | 0 |
| VmLinuxStop | 1 | 2.89 | 2.89 | 89 | 0.14 | 2.70 | 268 | 1.07 | 0.33 | 0 |
| VmLinuxUpload | 2 | 3.07 | 3.07 | 163 | 0.14 | 1.12 | 108 | 2.80 | 1.86 | 0 |
| VmWindowsExec | 1 | 2.66 | 2.66 | 55 | 0.14 | 1.00 | 23 | 2.67 | 2.39 | 0 |
| VmWindowsGet | 1 | 3.56 | 3.56 | 175 | 0.17 | 2.54 | 165 | 1.40 | 1.06 | 0 |
| VmWindowsInfo | 1 | 2.48 | 2.48 | 10223 | 0.14 | 0.51 | 839 | 4.87 | 12.19 | 0 |
| VmWindowsInput | 1 | 2.59 | 2.59 | 95 | 0.17 | 0.95 | 18 | 2.74 | 5.28 | 0 |
| VmWindowsScreenshot | 1 | 3.94 | 3.94 | 1771 | 0.14 | 2.02 | 146 | 1.95 | 12.13 | 0 |
| VmWindowsStart | 1 | 3.06 | 3.06 | 133 | 0.13 | 0.97 | 124 | 3.14 | 1.07 | 0 |
| VmWindowsStatus | 1 | 3.80 | 3.80 | 512 | 0.17 | 2.08 | 97 | 1.83 | 5.28 | 0 |
| VmWindowsStop | 1 | 2.72 | 2.72 | 89 | 0.15 | 2.83 | 274 | 0.96 | 0.33 | 0 |
| VmWindowsUpload | 1 | 2.84 | 2.84 | 163 | 0.15 | 1.54 | 171 | 1.85 | 0.95 | 0 |
| Work (MCP Jobs) | 3 | 1.22 | 1.22 | 653 | 0.12 | 0.42 | 168 | 3.06 | 4.66 | 0 |
| Write | 1 | 1.73 | 1.73 | 280 | 0.15 | 0.73 | 142 | 2.36 | 1.97 | 0 |

## Narzędzia poniżej dwukrotnego przyspieszenia

Poniżej progu 2×: 32 z 97 zmierzonych narzędzi. Próg jest wyznacznikiem orientacyjnym, nie warunkiem odbioru.

| Narzędzie | Przyspieszenie | Oszczędność znaków | Przyczyna |
|---|---|---|---|
| AgentResult | 1.88 | 1.58 | Zmierzono wyłącznie ścieżkę odmowy (agent nie istnieje): obie strony odpowiadają poniżej 0,6 ms, różnica jest na poziomie szumu pomiaru. Pełna ścieżka wymaga pracującego agenta Code CLI. |
| AgentSend | 1.70 | 1.58 | Zmierzono wyłącznie ścieżkę odmowy (agent nie istnieje): obie strony odpowiadają poniżej 0,6 ms, różnica jest na poziomie szumu pomiaru. Pełna ścieżka wymaga pracującego agenta Code CLI. |
| AgentStop | 1.76 | 1.58 | Zmierzono wyłącznie ścieżkę odmowy (agent nie istnieje): obie strony odpowiadają poniżej 0,6 ms, różnica jest na poziomie szumu pomiaru. Pełna ścieżka wymaga pracującego agenta Code CLI. |
| Bash | 1.96 | 9.01 | Scenariusz zadania w tle trwa ok. 80 ms po obu stronach (czas samego polecenia); polecenia milisekundowe są ok. dwukrotnie szybsze. Start procesu bash z odtworzeniem i zapisem stanu sesji to ok. 4 ms. |
| CronDelete | 1.86 | 1.38 | Narzędzie natywne przenosi definicję do kosza sesji i zapisuje wpis dziennika operacji (Undo); MCP usuwa wpis bez możliwości cofnięcia. |
| Edit | 0.00 | 1.33 | Narzędzie natywne wykonuje przed zapisem analizę wpływu na elementy poza celem, migawkę i wpis dziennika operacji, a po zapisie kontrolę składni (wymaganie 7); MCP zapisuje bez tych kroków. Scenariusze zmieniają plik .ts: po zapisie narzędzie czeka na diagnostykę serwera języka (1,9–3,0 s na wywołanie w pomiarze ręcznym), a plik bez serwera języka (.txt, .md) zapisuje w 1–2 ms. Sposób doręczania diagnostyki po zapisie jest sprawą otwartą dla Operatora. |
| NotebookEdit | 1.91 | 1.18 | Zamiana komórki kodu uruchamia kontrolę składni Pythona (start interpretera 5–10 ms); MCP nie sprawdza składni. Odczyt notatnika i zamiana z validate=off trwają poniżej 1 ms. |
| SearchCode | 1.98 | 1.77 | Indeks symboli jest odświeżany przy każdym wywołaniu (kontrola czasów modyfikacji 200 plików). |
| SearchContent | 1.88 | 3.30 | Czas wyznacza proces ripgrep, jednakowy po obu stronach. |
| VmAndroidGet | 1.76 | 1.05 | Pomiar z zamiennikiem klienta maszyn: uruchomienie zamiennika trwa ok. 1–2 ms i jest jednakowe po obu stronach, więc iloraz opisuje narzut narzędzia, nie pracę maszyny. Z rzeczywistym klientem czas wyznacza maszyna (stan puli ok. 0,1 s, start i przesył do minut) i jest jednakowy przy tej samej liczbie wywołań klienta. Narzędzie natywne pobiera do katalogu sesji, porównuje pliki z katalogiem docelowym (alarm przed nadpisaniem) i podaje skróty plików. |
| VmAndroidInput | 1.74 | 9.00 | Pomiar z zamiennikiem klienta maszyn: uruchomienie zamiennika trwa ok. 1–2 ms i jest jednakowe po obu stronach, więc iloraz opisuje narzut narzędzia, nie pracę maszyny. Z rzeczywistym klientem czas wyznacza maszyna (stan puli ok. 0,1 s, start i przesył do minut) i jest jednakowy przy tej samej liczbie wywołań klienta. |
| VmAndroidLogcat | 1.83 | 1.69 | Pomiar z zamiennikiem klienta maszyn: uruchomienie zamiennika trwa ok. 1–2 ms i jest jednakowe po obu stronach, więc iloraz opisuje narzut narzędzia, nie pracę maszyny. Z rzeczywistym klientem czas wyznacza maszyna (stan puli ok. 0,1 s, start i przesył do minut) i jest jednakowy przy tej samej liczbie wywołań klienta. |
| VmAndroidRun | 1.73 | 1.84 | Pomiar z zamiennikiem klienta maszyn: uruchomienie zamiennika trwa ok. 1–2 ms i jest jednakowe po obu stronach, więc iloraz opisuje narzut narzędzia, nie pracę maszyny. Z rzeczywistym klientem czas wyznacza maszyna (stan puli ok. 0,1 s, start i przesył do minut) i jest jednakowy przy tej samej liczbie wywołań klienta. |
| VmAndroidStop | 1.78 | 0.38 | Pomiar z zamiennikiem klienta maszyn: uruchomienie zamiennika trwa ok. 1–2 ms i jest jednakowe po obu stronach, więc iloraz opisuje narzut narzędzia, nie pracę maszyny. Z rzeczywistym klientem czas wyznacza maszyna (stan puli ok. 0,1 s, start i przesył do minut) i jest jednakowy przy tej samej liczbie wywołań klienta. Narzędzie natywne zatrzymuje w dwóch krokach (wymaganie 5): plan z wykazem niepobranych plików i wykonanie z kontrolą aktualności wykazu, co daje dodatkowe wywołania klienta maszyn; MCP zatrzymuje jednym wywołaniem bez kontroli. |
| VmAndroidUi | 1.84 | 2.94 | Pomiar z zamiennikiem klienta maszyn: uruchomienie zamiennika trwa ok. 1–2 ms i jest jednakowe po obu stronach, więc iloraz opisuje narzut narzędzia, nie pracę maszyny. Z rzeczywistym klientem czas wyznacza maszyna (stan puli ok. 0,1 s, start i przesył do minut) i jest jednakowy przy tej samej liczbie wywołań klienta. |
| VmAndroidUpload | 1.90 | 0.94 | Pomiar z zamiennikiem klienta maszyn: uruchomienie zamiennika trwa ok. 1–2 ms i jest jednakowe po obu stronach, więc iloraz opisuje narzut narzędzia, nie pracę maszyny. Z rzeczywistym klientem czas wyznacza maszyna (stan puli ok. 0,1 s, start i przesył do minut) i jest jednakowy przy tej samej liczbie wywołań klienta. Narzędzie natywne przed wysyłką liczy skróty plików (wysyłka przyrostowa) i zapisuje wykaz wysłanych plików w katalogu sesji. |
| VmDesignStudioGet | 1.64 | 1.05 | Pomiar z zamiennikiem klienta maszyn: uruchomienie zamiennika trwa ok. 1–2 ms i jest jednakowe po obu stronach, więc iloraz opisuje narzut narzędzia, nie pracę maszyny. Z rzeczywistym klientem czas wyznacza maszyna (stan puli ok. 0,1 s, start i przesył do minut) i jest jednakowy przy tej samej liczbie wywołań klienta. Narzędzie natywne pobiera do katalogu sesji, porównuje pliki z katalogiem docelowym (alarm przed nadpisaniem) i podaje skróty plików. |
| VmDesignStudioPreview | 1.98 | 1.84 | Pomiar z zamiennikiem klienta maszyn: uruchomienie zamiennika trwa ok. 1–2 ms i jest jednakowe po obu stronach, więc iloraz opisuje narzut narzędzia, nie pracę maszyny. Z rzeczywistym klientem czas wyznacza maszyna (stan puli ok. 0,1 s, start i przesył do minut) i jest jednakowy przy tej samej liczbie wywołań klienta. |
| VmDesignStudioProfile | 1.09 | 0.89 | Pomiar z zamiennikiem klienta maszyn: uruchomienie zamiennika trwa ok. 1–2 ms i jest jednakowe po obu stronach, więc iloraz opisuje narzut narzędzia, nie pracę maszyny. Z rzeczywistym klientem czas wyznacza maszyna (stan puli ok. 0,1 s, start i przesył do minut) i jest jednakowy przy tej samej liczbie wywołań klienta. |
| VmDesignStudioRender | 1.86 | 2.63 | Pomiar z zamiennikiem klienta maszyn: uruchomienie zamiennika trwa ok. 1–2 ms i jest jednakowe po obu stronach, więc iloraz opisuje narzut narzędzia, nie pracę maszyny. Z rzeczywistym klientem czas wyznacza maszyna (stan puli ok. 0,1 s, start i przesył do minut) i jest jednakowy przy tej samej liczbie wywołań klienta. |
| VmDesignStudioScreenshot | 1.99 | 11.79 | Pomiar z zamiennikiem klienta maszyn: uruchomienie zamiennika trwa ok. 1–2 ms i jest jednakowe po obu stronach, więc iloraz opisuje narzut narzędzia, nie pracę maszyny. Z rzeczywistym klientem czas wyznacza maszyna (stan puli ok. 0,1 s, start i przesył do minut) i jest jednakowy przy tej samej liczbie wywołań klienta. |
| VmDesignStudioSheet | 1.90 | 1.91 | Pomiar z zamiennikiem klienta maszyn: uruchomienie zamiennika trwa ok. 1–2 ms i jest jednakowe po obu stronach, więc iloraz opisuje narzut narzędzia, nie pracę maszyny. Z rzeczywistym klientem czas wyznacza maszyna (stan puli ok. 0,1 s, start i przesył do minut) i jest jednakowy przy tej samej liczbie wywołań klienta. |
| VmDesignStudioStop | 1.05 | 0.31 | Pomiar z zamiennikiem klienta maszyn: uruchomienie zamiennika trwa ok. 1–2 ms i jest jednakowe po obu stronach, więc iloraz opisuje narzut narzędzia, nie pracę maszyny. Z rzeczywistym klientem czas wyznacza maszyna (stan puli ok. 0,1 s, start i przesył do minut) i jest jednakowy przy tej samej liczbie wywołań klienta. Narzędzie natywne zatrzymuje w dwóch krokach (wymaganie 5): plan z wykazem niepobranych plików i wykonanie z kontrolą aktualności wykazu, co daje dodatkowe wywołania klienta maszyn; MCP zatrzymuje jednym wywołaniem bez kontroli. |
| VmDesignStudioUpload | 1.92 | 0.94 | Pomiar z zamiennikiem klienta maszyn: uruchomienie zamiennika trwa ok. 1–2 ms i jest jednakowe po obu stronach, więc iloraz opisuje narzut narzędzia, nie pracę maszyny. Z rzeczywistym klientem czas wyznacza maszyna (stan puli ok. 0,1 s, start i przesył do minut) i jest jednakowy przy tej samej liczbie wywołań klienta. Narzędzie natywne przed wysyłką liczy skróty plików (wysyłka przyrostowa) i zapisuje wykaz wysłanych plików w katalogu sesji. |
| VmLinuxGet | 1.86 | 1.06 | Pomiar z zamiennikiem klienta maszyn: uruchomienie zamiennika trwa ok. 1–2 ms i jest jednakowe po obu stronach, więc iloraz opisuje narzut narzędzia, nie pracę maszyny. Z rzeczywistym klientem czas wyznacza maszyna (stan puli ok. 0,1 s, start i przesył do minut) i jest jednakowy przy tej samej liczbie wywołań klienta. Narzędzie natywne pobiera do katalogu sesji, porównuje pliki z katalogiem docelowym (alarm przed nadpisaniem) i podaje skróty plików. |
| VmLinuxStatus | 1.96 | 5.24 | Pomiar z zamiennikiem klienta maszyn: uruchomienie zamiennika trwa ok. 1–2 ms i jest jednakowe po obu stronach, więc iloraz opisuje narzut narzędzia, nie pracę maszyny. Z rzeczywistym klientem czas wyznacza maszyna (stan puli ok. 0,1 s, start i przesył do minut) i jest jednakowy przy tej samej liczbie wywołań klienta. Przewaga natywna to wynik krótszy kilkukrotnie. |
| VmLinuxStop | 1.07 | 0.33 | Pomiar z zamiennikiem klienta maszyn: uruchomienie zamiennika trwa ok. 1–2 ms i jest jednakowe po obu stronach, więc iloraz opisuje narzut narzędzia, nie pracę maszyny. Z rzeczywistym klientem czas wyznacza maszyna (stan puli ok. 0,1 s, start i przesył do minut) i jest jednakowy przy tej samej liczbie wywołań klienta. Narzędzie natywne zatrzymuje w dwóch krokach (wymaganie 5): plan z wykazem niepobranych plików i wykonanie z kontrolą aktualności wykazu, co daje dodatkowe wywołania klienta maszyn; MCP zatrzymuje jednym wywołaniem bez kontroli. |
| VmWindowsGet | 1.40 | 1.06 | Pomiar z zamiennikiem klienta maszyn: uruchomienie zamiennika trwa ok. 1–2 ms i jest jednakowe po obu stronach, więc iloraz opisuje narzut narzędzia, nie pracę maszyny. Z rzeczywistym klientem czas wyznacza maszyna (stan puli ok. 0,1 s, start i przesył do minut) i jest jednakowy przy tej samej liczbie wywołań klienta. Narzędzie natywne pobiera do katalogu sesji, porównuje pliki z katalogiem docelowym (alarm przed nadpisaniem) i podaje skróty plików. |
| VmWindowsScreenshot | 1.95 | 12.13 | Pomiar z zamiennikiem klienta maszyn: uruchomienie zamiennika trwa ok. 1–2 ms i jest jednakowe po obu stronach, więc iloraz opisuje narzut narzędzia, nie pracę maszyny. Z rzeczywistym klientem czas wyznacza maszyna (stan puli ok. 0,1 s, start i przesył do minut) i jest jednakowy przy tej samej liczbie wywołań klienta. |
| VmWindowsStatus | 1.83 | 5.28 | Pomiar z zamiennikiem klienta maszyn: uruchomienie zamiennika trwa ok. 1–2 ms i jest jednakowe po obu stronach, więc iloraz opisuje narzut narzędzia, nie pracę maszyny. Z rzeczywistym klientem czas wyznacza maszyna (stan puli ok. 0,1 s, start i przesył do minut) i jest jednakowy przy tej samej liczbie wywołań klienta. Przewaga natywna to wynik krótszy kilkukrotnie. |
| VmWindowsStop | 0.96 | 0.33 | Pomiar z zamiennikiem klienta maszyn: uruchomienie zamiennika trwa ok. 1–2 ms i jest jednakowe po obu stronach, więc iloraz opisuje narzut narzędzia, nie pracę maszyny. Z rzeczywistym klientem czas wyznacza maszyna (stan puli ok. 0,1 s, start i przesył do minut) i jest jednakowy przy tej samej liczbie wywołań klienta. Narzędzie natywne zatrzymuje w dwóch krokach (wymaganie 5): plan z wykazem niepobranych plików i wykonanie z kontrolą aktualności wykazu, co daje dodatkowe wywołania klienta maszyn; MCP zatrzymuje jednym wywołaniem bez kontroli. |
| VmWindowsUpload | 1.85 | 0.95 | Pomiar z zamiennikiem klienta maszyn: uruchomienie zamiennika trwa ok. 1–2 ms i jest jednakowe po obu stronach, więc iloraz opisuje narzut narzędzia, nie pracę maszyny. Z rzeczywistym klientem czas wyznacza maszyna (stan puli ok. 0,1 s, start i przesył do minut) i jest jednakowy przy tej samej liczbie wywołań klienta. Narzędzie natywne przed wysyłką liczy skróty plików (wysyłka przyrostowa) i zapisuje wykaz wysłanych plików w katalogu sesji. |

## Narzędzia niezmierzone

| Liczba | Narzędzia | Przyczyna |
|---|---|---|
| 1 | AgentStart | Strona MCP uruchamia agenta wyłącznie przez launcher Code CLI z profilem podagenta i kontem modelu (stały program, stała ścieżka systemowa, wspólny rejestr agentów wszystkich sesji) i nie przyjmuje zamiennika, więc pomiar wymagałby rzeczywistej tury modelu: dziesiątki sekund i koszt wywołania modelu przy każdym powtórzeniu. Strona natywna przyjmuje zamiennik (DANACO_TOOLS_AGENTS_CLI_COMMAND) i jest sprawdzona testami programu agents; bez strony MCP nie ma ilorazu. |

## Porównanie według scenariusza (mediany)

Czasy w milisekundach, rozmiary w znakach trafiających do kontekstu. Przyspieszenie to iloraz czasu doręczenia MCP do natywnego, oszczędność znaków to iloraz znaków MCP do natywnych; wartość powyżej 1 oznacza przewagę narzędzia natywnego. Znak `~` przy przyspieszeniu oznacza iloraz orientacyjny: obie strony poniżej 1 ms.

| Scenariusz | MCP zwrot | MCP doręczenie | MCP znaki | Natywne zwrot | Natywne doręczenie | Natywne znaki | Przyspieszenie | Oszczędność znaków |
|---|---|---|---|---|---|---|---|---|
| read-head | 2.36 | 2.36 | 2531 | 0.15 | 0.45 | 1158 | 5.19 | 2.19 |
| read-full | 4.66 | 4.66 | 10115 | 0.15 | 0.77 | 1161 | 6.07 | 8.71 |
| search-content-files | 5.05 | 5.05 | 4329 | 0.15 | 2.86 | 959 | 1.77 | 4.51 |
| search-content-lines | 5.79 | 5.79 | 2801 | 0.18 | 2.92 | 1159 | 1.99 | 2.42 |
| search-file-glob | 9.01 | 9.01 | 5432 | 0.23 | 3.88 | 1159 | 2.33 | 4.69 |
| stat-path | 0.92 | 0.92 | 372 | 0.14 | 0.36 | 135 | 2.58 ~ | 2.76 |
| bash-echo | 5.29 | 5.29 | 55 | 0.15 | 2.31 | 23 | 2.28 | 2.39 |
| bash-output | 9.24 | 9.24 | 4507 | 0.16 | 3.65 | 1005 | 2.53 | 4.49 |
| bash-background | 2.54 | 105.53 | 1501 | 0.20 | 81.61 | 22 | 1.29 | 68.23 |
| work-list | 1.32 | 1.32 | 815 | 0.11 | 0.61 | 258 | 2.18 | 3.16 |
| git-status | 3.73 | 3.73 | 126 | 0.15 | 1.29 | 118 | 2.90 | 1.07 |
| git-diff | 6.03 | 6.03 | 201 | 0.15 | 1.30 | 71 | 4.65 | 2.83 |
| git-log | 3.47 | 3.47 | 126 | 0.15 | 1.15 | 78 | 3.03 | 1.61 |
| status-default | 6.11 | 6.11 | 2169 | 0.17 | 1.12 | 307 | 5.45 | 7.07 |
| status-unchanged | 5.54 | 5.54 | 83 | 0.13 | 0.49 | 35 | 11.26 | 2.37 |
| task-list | 0.81 | 0.81 | 165 | 0.13 | 0.26 | 14 | 3.17 ~ | 11.79 |
| report-render | 1.71 | 1.71 | 267 | 0.15 | 0.71 | 222 | 2.41 | 1.20 |
| cron-list | 0.56 | 0.56 | 73 | 0.12 | 0.24 | 18 | 2.31 ~ | 4.06 |
| powershell-echo | 147.37 | 147.37 | 55 | 0.21 | 2.09 | 24 | 70.48 | 2.29 |
| write-create | 1.73 | 1.73 | 280 | 0.15 | 0.73 | 142 | 2.36 | 1.97 |
| edit-replace | 1.91 | 1.91 | 317 | 0.20 | 1858.97 | 190 | 0.00 | 1.67 |
| edit-multi | 2.02 | 2.02 | 317 | 0.24 | 1858.03 | 298 | 0.00 | 1.06 |
| notebook-read | 1.11 | 1.11 | 150 | 0.15 | 0.47 | 148 | 2.37 | 1.01 |
| notebook-replace | 1.80 | 1.80 | 289 | 0.15 | 1.16 | 210 | 1.55 | 1.38 |
| work-status | 1.08 | 1.08 | 501 | 0.12 | 0.31 | 52 | 3.52 | 9.63 |
| work-output | 1.26 | 1.26 | 642 | 0.12 | 0.34 | 193 | 3.72 | 3.33 |
| monitor-pattern | 251.61 | 251.61 | 266 | 0.10 | 1.65 | 62 | 152.21 | 4.29 |
| monitor-first-hit | 251.31 | 251.31 | 266 | 0.15 | 503.92 | 176 | 0.50 | 1.51 |
| git-show | 9.42 | 9.42 | 568 | 0.22 | 1.96 | 261 | 4.80 | 2.18 |
| git-branch-list | 4.92 | 4.92 | 87 | 0.23 | 1.99 | 56 | 2.48 | 1.55 |
| git-branch-create | 6.17 | 6.17 | 90 | 0.19 | 2.84 | 36 | 2.17 | 2.50 |
| git-commit | 16.45 | 16.45 | 115 | 0.18 | 7.84 | 77 | 2.10 | 1.49 |
| lsp-symbols | 2.39 | 2.39 | 220 | 0.18 | 0.96 | 172 | 2.50 | 1.28 |
| lsp-definition | 1.68 | 1.68 | 108 | 0.16 | 0.68 | 109 | 2.49 | 0.99 |
| search-code | 14.20 | 14.20 | 2056 | 0.17 | 7.16 | 1161 | 1.98 | 1.77 |
| task-create | 1.66 | 1.66 | 315 | 0.14 | 0.57 | 18 | 2.93 | 17.50 |
| task-get | 0.89 | 0.89 | 253 | 0.12 | 0.26 | 40 | 3.42 ~ | 6.33 |
| task-update | 1.41 | 1.41 | 308 | 0.14 | 0.53 | 20 | 2.68 | 15.40 |
| task-list-filled | 1.28 | 1.28 | 1822 | 0.12 | 0.30 | 248 | 4.22 | 7.35 |
| cron-create | 1.17 | 1.17 | 156 | 0.14 | 0.56 | 50 | 2.08 | 3.12 |
| cron-delete | 1.08 | 1.08 | 66 | 0.14 | 0.58 | 48 | 1.86 | 1.38 |
| cron-list-filled | 1.12 | 1.12 | 905 | 0.14 | 0.41 | 495 | 2.76 | 1.83 |
| report-add | 0.82 | 0.82 | 188 | 0.14 | 0.32 | 34 | 2.59 ~ | 5.53 |
| report-stats | 2.40 | 2.40 | 341 | 0.14 | 1.32 | 228 | 1.82 | 1.50 |
| agent-list | 0.47 | 0.47 | 232 | 0.12 | 0.23 | 33 | 2.06 ~ | 7.03 |
| agent-result-missing | 0.44 | 0.44 | 122 | 0.12 | 0.24 | 77 | 1.88 ~ | 1.58 |
| agent-send-missing | 0.40 | 0.40 | 122 | 0.12 | 0.24 | 77 | 1.70 ~ | 1.58 |
| agent-stop-missing | 0.40 | 0.40 | 122 | 0.12 | 0.23 | 77 | 1.76 ~ | 1.58 |
| search-programs | 64.88 | 64.88 | 6617 | 0.15 | 1.11 | 1161 | 58.24 | 5.70 |
| programs-catalog | 11.88 | 11.88 | 8280 | 0.14 | 0.42 | 907 | 28.57 | 9.13 |
| programs-catalog-category | 24.91 | 24.91 | 5356 | 0.14 | 0.45 | 581 | 55.73 | 9.22 |
| programs-describe | 21.47 | 21.47 | 2802 | 0.13 | 0.40 | 1162 | 54.08 | 2.41 |
| programs-describe-skill | 25.45 | 25.45 | 10096 | 0.26 | 1.07 | 1163 | 23.78 | 8.68 |
| programs-run | 64.87 | 64.87 | 304 | 0.22 | 16.29 | 52 | 3.98 | 5.85 |
| programs-3d-list | 12.03 | 12.03 | 981 | 0.15 | 0.47 | 438 | 25.34 | 2.24 |
| programs-ai-list | 11.96 | 11.96 | 808 | 0.14 | 0.42 | 313 | 28.61 | 2.58 |
| programs-audio-list | 12.06 | 12.06 | 1385 | 0.14 | 0.41 | 685 | 29.57 | 2.02 |
| programs-code-list | 11.90 | 11.90 | 5239 | 0.15 | 0.58 | 1162 | 20.59 | 4.51 |
| programs-own-list | 11.77 | 11.77 | 7927 | 0.13 | 0.50 | 1161 | 23.45 | 6.83 |
| programs-data-list | 13.20 | 13.20 | 2742 | 0.14 | 0.47 | 1161 | 28.03 | 2.36 |
| programs-devops-list | 11.77 | 11.77 | 2246 | 0.13 | 0.42 | 1160 | 27.89 | 1.94 |
| programs-diagnostics-list | 11.96 | 11.96 | 1284 | 0.14 | 0.44 | 599 | 27.30 | 2.14 |
| programs-documents-list | 11.93 | 11.93 | 2093 | 0.14 | 0.41 | 947 | 29.23 | 2.21 |
| programs-graphics-list | 11.77 | 11.77 | 1878 | 0.12 | 0.39 | 915 | 30.04 | 2.05 |
| programs-images-list | 11.61 | 11.61 | 1235 | 0.13 | 0.39 | 563 | 30.07 | 2.19 |
| programs-mobile-list | 11.88 | 11.88 | 9376 | 0.14 | 0.50 | 1162 | 23.57 | 8.07 |
| programs-security-list | 11.64 | 11.64 | 1074 | 0.14 | 0.46 | 481 | 25.48 | 2.23 |
| programs-tests-list | 13.14 | 13.14 | 1331 | 0.18 | 0.55 | 594 | 23.93 | 2.24 |
| programs-video-list | 13.23 | 13.23 | 1212 | 0.15 | 0.43 | 581 | 30.77 | 2.09 |
| programs-web-list | 13.47 | 13.47 | 1354 | 0.15 | 0.44 | 566 | 30.75 | 2.39 |
| vm-catalog | 2.34 | 2.34 | 2150 | 0.14 | 0.42 | 732 | 5.52 | 2.94 |
| vm-catalog-occupancy | 2.50 | 18.01 | 4206 | 0.17 | 2.00 | 789 | 8.99 | 5.33 |
| vm-linux-info | 2.49 | 2.49 | 10221 | 0.13 | 0.48 | 876 | 5.21 | 11.67 |
| vm-linux-status | 3.76 | 3.76 | 508 | 0.17 | 1.92 | 97 | 1.96 | 5.24 |
| vm-windows-info | 2.48 | 2.48 | 10223 | 0.14 | 0.51 | 839 | 4.87 | 12.19 |
| vm-windows-status | 3.80 | 3.80 | 512 | 0.17 | 2.08 | 97 | 1.83 | 5.28 |
| vm-android-info | 2.55 | 2.55 | 10223 | 0.13 | 0.47 | 733 | 5.47 | 13.95 |
| vm-android-status | 3.98 | 3.98 | 512 | 0.16 | 1.82 | 97 | 2.19 | 5.28 |
| vm-designstudio-info | 2.48 | 2.48 | 10229 | 0.14 | 0.78 | 1162 | 3.19 | 8.80 |
| vm-designstudio-status | 3.92 | 3.92 | 524 | 0.16 | 1.85 | 97 | 2.12 | 5.40 |
| powershell-once | 149.05 | 149.05 | 55 | 0.25 | 31.27 | 24 | 4.77 | 2.29 |
| fetch-cached | 2.42 | 2.42 | 1726 | 0.15 | 0.70 | 446 | 3.46 | 3.87 |
| fetch-local | 2.54 | 2.54 | 1726 | 0.16 | 0.98 | 446 | 2.58 | 3.87 |
| search-web | 2.08 | 2.08 | 818 | 0.13 | 0.35 | 780 | 6.03 | 1.05 |
| search-web-fresh | 2.40 | 2.40 | 788 | 0.15 | 0.95 | 780 | 2.54 | 1.01 |
| vm-linux-start | 3.16 | 3.16 | 131 | 0.15 | 1.09 | 120 | 2.91 | 1.09 |
| vm-linux-exec | 2.67 | 2.67 | 55 | 0.15 | 1.02 | 23 | 2.62 | 2.39 |
| vm-linux-upload | 3.28 | 3.28 | 163 | 0.15 | 1.38 | 171 | 2.37 | 0.95 |
| vm-linux-get | 3.93 | 3.93 | 173 | 0.14 | 2.12 | 163 | 1.86 | 1.06 |
| vm-linux-stop | 2.89 | 2.89 | 89 | 0.14 | 2.70 | 268 | 1.07 | 0.33 |
| vm-windows-start | 3.06 | 3.06 | 133 | 0.13 | 0.97 | 124 | 3.14 | 1.07 |
| vm-windows-exec | 2.66 | 2.66 | 55 | 0.14 | 1.00 | 23 | 2.67 | 2.39 |
| vm-windows-upload | 2.84 | 2.84 | 163 | 0.15 | 1.54 | 171 | 1.85 | 0.95 |
| vm-windows-get | 3.56 | 3.56 | 175 | 0.17 | 2.54 | 165 | 1.40 | 1.06 |
| vm-windows-stop | 2.72 | 2.72 | 89 | 0.15 | 2.83 | 274 | 0.96 | 0.33 |
| vm-windows-screenshot | 3.94 | 3.94 | 1771 | 0.14 | 2.02 | 146 | 1.95 | 12.13 |
| vm-windows-input | 2.59 | 2.59 | 95 | 0.17 | 0.95 | 18 | 2.74 | 5.28 |
| vm-android-start | 2.87 | 2.87 | 133 | 0.14 | 1.11 | 125 | 2.58 | 1.06 |
| vm-android-exec | 2.69 | 2.69 | 55 | 0.14 | 0.98 | 24 | 2.74 | 2.29 |
| vm-android-upload | 2.85 | 2.85 | 163 | 0.15 | 1.50 | 173 | 1.90 | 0.94 |
| vm-android-get | 3.72 | 3.72 | 175 | 0.16 | 2.12 | 166 | 1.76 | 1.05 |
| vm-android-stop | 2.84 | 2.84 | 89 | 0.14 | 1.60 | 235 | 1.78 | 0.38 |
| vm-android-screenshot | 4.15 | 4.15 | 1771 | 0.15 | 1.93 | 146 | 2.15 | 12.13 |
| vm-android-input | 3.58 | 3.58 | 162 | 0.17 | 2.06 | 18 | 1.74 | 9.00 |
| vm-designstudio-start | 3.02 | 3.02 | 139 | 0.14 | 1.05 | 137 | 2.88 | 1.01 |
| vm-designstudio-exec | 2.71 | 2.71 | 55 | 0.15 | 1.09 | 24 | 2.48 | 2.29 |
| vm-designstudio-upload | 2.79 | 2.79 | 163 | 0.14 | 1.46 | 173 | 1.92 | 0.94 |
| vm-designstudio-get | 3.90 | 3.90 | 180 | 0.15 | 2.38 | 171 | 1.64 | 1.05 |
| vm-designstudio-stop | 2.76 | 2.76 | 89 | 0.14 | 2.62 | 288 | 1.05 | 0.31 |
| vm-designstudio-screenshot | 4.10 | 4.10 | 1781 | 0.15 | 2.06 | 151 | 1.99 | 11.79 |
| vm-designstudio-input | 2.66 | 2.66 | 95 | 0.17 | 1.04 | 18 | 2.55 | 5.28 |
| vm-android-install | 2.60 | 2.60 | 164 | 0.15 | 0.98 | 123 | 2.66 | 1.33 |
| vm-android-run | 2.63 | 2.63 | 90 | 0.14 | 1.52 | 49 | 1.73 | 1.84 |
| vm-android-ui | 3.76 | 3.76 | 1263 | 0.14 | 2.04 | 430 | 1.84 | 2.94 |
| vm-android-logcat | 3.69 | 3.69 | 1969 | 0.14 | 2.02 | 1163 | 1.83 | 1.69 |
| vm-designstudio-sheet | 3.90 | 3.90 | 201 | 0.14 | 2.05 | 105 | 1.90 | 1.91 |
| vm-designstudio-render | 3.66 | 3.66 | 147 | 0.14 | 1.97 | 56 | 1.86 | 2.63 |
| vm-designstudio-preview | 3.87 | 3.87 | 177 | 0.14 | 1.96 | 96 | 1.98 | 1.84 |
| vm-designstudio-profile | 2.64 | 2.64 | 76 | 0.15 | 2.43 | 85 | 1.09 | 0.89 |
| vm-linux-upload-repeat | 2.86 | 2.86 | 163 | 0.14 | 0.86 | 45 | 3.31 | 3.62 |

## Szczegóły

Wywołania klienta maszyn to mediana uruchomień zamiennika klienta na pomiar; z rzeczywistym klientem każde trwa od ok. 0,1 s (stan puli) do minut (start, przesył).

| Scenariusz | Strona | Narzędzie | Pomiar | Błędy | Wywołania dodatkowe | Wywołania klienta maszyn | Pełny wynik (zn.) | Uwagi |
|---|---|---|---|---|---|---|---|---|
| read-head | MCP | Read | zmierzono 7× | 0 | 0 | 0 | — | — |
| read-head | natywne | Read | zmierzono 7× | 0 | 0 | 0 | 2529 | — |
| read-full | MCP | Read | zmierzono 7× | 0 | 0 | 0 | — | — |
| read-full | natywne | Read | zmierzono 7× | 0 | 0 | 0 | 25452 | — |
| search-content-files | MCP | SearchContent | zmierzono 7× | 0 | 0 | 0 | — | — |
| search-content-files | natywne | SearchContent | zmierzono 7× | 0 | 0 | 0 | 952 | — |
| search-content-lines | MCP | SearchContent | zmierzono 7× | 0 | 0 | 0 | — | — |
| search-content-lines | natywne | SearchContent | zmierzono 7× | 0 | 0 | 0 | 1159 | — |
| search-file-glob | MCP | SearchFile | zmierzono 7× | 0 | 0 | 0 | — | — |
| search-file-glob | natywne | SearchFile | zmierzono 7× | 0 | 0 | 0 | 1257 | — |
| stat-path | MCP | Stat | zmierzono 7× | 0 | 0 | 0 | — | — |
| stat-path | natywne | Stat | zmierzono 7× | 0 | 0 | 0 | 128 | — |
| bash-echo | MCP | Bash | zmierzono 7× | 0 | 0 | 0 | — | — |
| bash-echo | natywne | Bash | zmierzono 7× | 0 | 0 | 0 | 16 | — |
| bash-output | MCP | Bash | zmierzono 7× | 0 | 0 | 0 | — | — |
| bash-output | natywne | Bash | zmierzono 7× | 0 | 0 | 0 | 998 | — |
| bash-background | MCP | Bash | zmierzono 3× | 0 | 7 | 0 | — | — |
| bash-background | natywne | Bash | zmierzono 3× | 0 | 0 | 0 | 15 | — |
| work-list | MCP | Jobs | zmierzono 7× | 0 | 0 | 0 | — | — |
| work-list | natywne | Work | zmierzono 7× | 0 | 0 | 0 | 251 | — |
| git-status | MCP | GitStatus | zmierzono 7× | 0 | 0 | 0 | — | — |
| git-status | natywne | GitStatus | zmierzono 7× | 0 | 0 | 0 | 111 | — |
| git-diff | MCP | GitDiff | zmierzono 7× | 0 | 0 | 0 | — | — |
| git-diff | natywne | GitDiff | zmierzono 7× | 0 | 0 | 0 | 64 | — |
| git-log | MCP | GitLog | zmierzono 7× | 0 | 0 | 0 | — | — |
| git-log | natywne | GitLog | zmierzono 7× | 0 | 0 | 0 | 71 | — |
| status-default | MCP | Status | zmierzono 7× | 0 | 0 | 0 | — | — |
| status-default | natywne | Status | zmierzono 7× | 0 | 0 | 0 | 299 | — |
| status-unchanged | MCP | Status | zmierzono 7× | 0 | 0 | 0 | — | — |
| status-unchanged | natywne | Status | zmierzono 7× | 0 | 0 | 0 | 27 | — |
| task-list | MCP | TaskList | zmierzono 7× | 0 | 0 | 0 | — | — |
| task-list | natywne | TaskList | zmierzono 7× | 0 | 0 | 0 | 6 | — |
| report-render | MCP | Report | zmierzono 7× | 0 | 0 | 0 | — | — |
| report-render | natywne | Report | zmierzono 7× | 0 | 0 | 0 | 214 | — |
| cron-list | MCP | CronList | zmierzono 7× | 0 | 0 | 0 | — | — |
| cron-list | natywne | CronList | zmierzono 7× | 0 | 0 | 0 | 10 | — |
| powershell-echo | MCP | PowerShell | zmierzono 3× | 0 | 0 | 0 | — | — |
| powershell-echo | natywne | PowerShell | zmierzono 3× | 0 | 0 | 0 | 16 | — |
| write-create | MCP | Write | zmierzono 7× | 0 | 0 | 0 | — | — |
| write-create | natywne | Write | zmierzono 7× | 0 | 0 | 0 | 134 | — |
| edit-replace | MCP | Edit | zmierzono 7× | 0 | 0 | 0 | — | — |
| edit-replace | natywne | Edit | zmierzono 7× | 0 | 0 | 0 | 182 | — |
| edit-multi | MCP | Edit | zmierzono 7× | 0 | 0 | 0 | — | — |
| edit-multi | natywne | Edit | zmierzono 7× | 0 | 0 | 0 | 290 | — |
| notebook-read | MCP | NotebookEdit | zmierzono 7× | 0 | 0 | 0 | — | — |
| notebook-read | natywne | NotebookEdit | zmierzono 7× | 0 | 0 | 0 | 140 | — |
| notebook-replace | MCP | NotebookEdit | zmierzono 7× | 0 | 0 | 0 | — | — |
| notebook-replace | natywne | NotebookEdit | zmierzono 7× | 0 | 0 | 0 | 202 | — |
| work-status | MCP | Jobs | zmierzono 7× | 0 | 0 | 0 | — | — |
| work-status | natywne | Work | zmierzono 7× | 0 | 0 | 0 | 44 | — |
| work-output | MCP | Jobs | zmierzono 7× | 0 | 0 | 0 | — | — |
| work-output | natywne | Work | zmierzono 7× | 0 | 0 | 0 | 185 | — |
| monitor-pattern | MCP | Monitor | zmierzono 7× | 0 | 0 | 0 | — | — |
| monitor-pattern | natywne | Monitor | zmierzono 7× | 0 | 0 | 0 | 54 | — |
| monitor-first-hit | MCP | Monitor | zmierzono 7× | 0 | 0 | 0 | — | — |
| monitor-first-hit | natywne | Monitor | zmierzono 7× | 0 | 0 | 0 | 54 | — |
| git-show | MCP | GitShow | zmierzono 7× | 0 | 0 | 0 | — | — |
| git-show | natywne | GitShow | zmierzono 7× | 0 | 0 | 0 | 253 | — |
| git-branch-list | MCP | GitBranch | zmierzono 7× | 0 | 0 | 0 | — | — |
| git-branch-list | natywne | GitBranch | zmierzono 7× | 0 | 0 | 0 | 48 | — |
| git-branch-create | MCP | GitBranch | zmierzono 7× | 0 | 0 | 0 | — | — |
| git-branch-create | natywne | GitBranch | zmierzono 7× | 0 | 0 | 0 | 28 | — |
| git-commit | MCP | GitCommit | zmierzono 7× | 0 | 0 | 0 | — | — |
| git-commit | natywne | GitCommit | zmierzono 7× | 0 | 0 | 0 | 69 | — |
| lsp-symbols | MCP | Lsp | zmierzono 7× | 0 | 0 | 0 | — | — |
| lsp-symbols | natywne | Lsp | zmierzono 7× | 0 | 0 | 0 | 164 | — |
| lsp-definition | MCP | Lsp | zmierzono 7× | 0 | 0 | 0 | — | — |
| lsp-definition | natywne | Lsp | zmierzono 7× | 0 | 0 | 0 | 101 | — |
| search-code | MCP | SearchCode | zmierzono 7× | 0 | 0 | 0 | — | — |
| search-code | natywne | SearchCode | zmierzono 7× | 0 | 0 | 0 | 1997 | — |
| task-create | MCP | TaskCreate | zmierzono 7× | 0 | 0 | 0 | — | — |
| task-create | natywne | TaskCreate | zmierzono 7× | 0 | 0 | 0 | 10 | — |
| task-get | MCP | TaskGet | zmierzono 7× | 0 | 0 | 0 | — | — |
| task-get | natywne | TaskGet | zmierzono 7× | 0 | 0 | 0 | 32 | — |
| task-update | MCP | TaskUpdate | zmierzono 7× | 0 | 0 | 0 | — | — |
| task-update | natywne | TaskUpdate | zmierzono 7× | 0 | 0 | 0 | 12 | — |
| task-list-filled | MCP | TaskList | zmierzono 7× | 0 | 0 | 0 | — | — |
| task-list-filled | natywne | TaskList | zmierzono 7× | 0 | 0 | 0 | 240 | — |
| cron-create | MCP | CronCreate | zmierzono 7× | 0 | 0 | 0 | — | — |
| cron-create | natywne | CronCreate | zmierzono 7× | 0 | 0 | 0 | 42 | — |
| cron-delete | MCP | CronDelete | zmierzono 7× | 0 | 0 | 0 | — | — |
| cron-delete | natywne | CronDelete | zmierzono 7× | 0 | 0 | 0 | 40 | — |
| cron-list-filled | MCP | CronList | zmierzono 7× | 0 | 0 | 0 | — | — |
| cron-list-filled | natywne | CronList | zmierzono 7× | 0 | 0 | 0 | 487 | — |
| report-add | MCP | Report | zmierzono 7× | 0 | 0 | 0 | — | — |
| report-add | natywne | Report | zmierzono 7× | 0 | 0 | 0 | 26 | — |
| report-stats | MCP | Report | zmierzono 7× | 0 | 0 | 0 | — | — |
| report-stats | natywne | Report | zmierzono 7× | 0 | 0 | 0 | 220 | — |
| agent-list | MCP | AgentList | zmierzono 7× | 0 | 0 | 0 | — | — |
| agent-list | natywne | AgentList | zmierzono 7× | 0 | 0 | 0 | 25 | — |
| agent-result-missing | MCP | AgentResult | zmierzono 7× | 7 | 0 | 0 | — | — |
| agent-result-missing | natywne | AgentResult | zmierzono 7× | 7 | 0 | 0 | 69 | — |
| agent-send-missing | MCP | AgentSend | zmierzono 7× | 7 | 0 | 0 | — | — |
| agent-send-missing | natywne | AgentSend | zmierzono 7× | 7 | 0 | 0 | 69 | — |
| agent-stop-missing | MCP | AgentStop | zmierzono 7× | 7 | 0 | 0 | — | — |
| agent-stop-missing | natywne | AgentStop | zmierzono 7× | 7 | 0 | 0 | 69 | — |
| search-programs | MCP | SearchPrograms | zmierzono 7× | 0 | 0 | 0 | — | — |
| search-programs | natywne | SearchPrograms | zmierzono 7× | 0 | 0 | 0 | 1723 | — |
| programs-catalog | MCP | ProgramsCatalog | zmierzono 7× | 0 | 0 | 0 | — | — |
| programs-catalog | natywne | ProgramsCatalog | zmierzono 7× | 0 | 0 | 0 | 899 | — |
| programs-catalog-category | MCP | ProgramsCatalog | zmierzono 7× | 0 | 0 | 0 | — | — |
| programs-catalog-category | natywne | ProgramsCatalog | zmierzono 7× | 0 | 0 | 0 | 573 | — |
| programs-describe | MCP | ProgramsDescribe | zmierzono 7× | 0 | 0 | 0 | — | — |
| programs-describe | natywne | ProgramsDescribe | zmierzono 7× | 0 | 0 | 0 | 2111 | — |
| programs-describe-skill | MCP | ProgramsDescribe | zmierzono 7× | 0 | 0 | 0 | — | — |
| programs-describe-skill | natywne | ProgramsDescribe | zmierzono 7× | 0 | 0 | 0 | 11809 | — |
| programs-run | MCP | ProgramsRun | zmierzono 7× | 0 | 0 | 0 | — | — |
| programs-run | natywne | ProgramsRun | zmierzono 7× | 0 | 0 | 0 | 44 | — |
| programs-3d-list | MCP | Programs3d | zmierzono 7× | 0 | 0 | 0 | — | — |
| programs-3d-list | natywne | Programs3d | zmierzono 7× | 0 | 0 | 0 | 430 | — |
| programs-ai-list | MCP | ProgramsAi | zmierzono 7× | 0 | 0 | 0 | — | — |
| programs-ai-list | natywne | ProgramsAi | zmierzono 7× | 0 | 0 | 0 | 305 | — |
| programs-audio-list | MCP | ProgramsAudio | zmierzono 7× | 0 | 0 | 0 | — | — |
| programs-audio-list | natywne | ProgramsAudio | zmierzono 7× | 0 | 0 | 0 | 677 | — |
| programs-code-list | MCP | ProgramsCode | zmierzono 7× | 0 | 0 | 0 | — | — |
| programs-code-list | natywne | ProgramsCode | zmierzono 7× | 0 | 0 | 0 | 2351 | — |
| programs-own-list | MCP | ProgramsOwn | zmierzono 7× | 0 | 0 | 0 | — | — |
| programs-own-list | natywne | ProgramsOwn | zmierzono 7× | 0 | 0 | 0 | 1754 | — |
| programs-data-list | MCP | ProgramsData | zmierzono 7× | 0 | 0 | 0 | — | — |
| programs-data-list | natywne | ProgramsData | zmierzono 7× | 0 | 0 | 0 | 1208 | — |
| programs-devops-list | MCP | ProgramsDevops | zmierzono 7× | 0 | 0 | 0 | — | — |
| programs-devops-list | natywne | ProgramsDevops | zmierzono 7× | 0 | 0 | 0 | 1035 | — |
| programs-diagnostics-list | MCP | ProgramsDiagnostics | zmierzono 7× | 0 | 0 | 0 | — | — |
| programs-diagnostics-list | natywne | ProgramsDiagnostics | zmierzono 7× | 0 | 0 | 0 | 591 | — |
| programs-documents-list | MCP | ProgramsDocuments | zmierzono 7× | 0 | 0 | 0 | — | — |
| programs-documents-list | natywne | ProgramsDocuments | zmierzono 7× | 0 | 0 | 0 | 939 | — |
| programs-graphics-list | MCP | ProgramsGraphics | zmierzono 7× | 0 | 0 | 0 | — | — |
| programs-graphics-list | natywne | ProgramsGraphics | zmierzono 7× | 0 | 0 | 0 | 907 | — |
| programs-images-list | MCP | ProgramsImages | zmierzono 7× | 0 | 0 | 0 | — | — |
| programs-images-list | natywne | ProgramsImages | zmierzono 7× | 0 | 0 | 0 | 555 | — |
| programs-mobile-list | MCP | ProgramsMobile | zmierzono 7× | 0 | 0 | 0 | — | — |
| programs-mobile-list | natywne | ProgramsMobile | zmierzono 7× | 0 | 0 | 0 | 2040 | — |
| programs-security-list | MCP | ProgramsSecurity | zmierzono 7× | 0 | 0 | 0 | — | — |
| programs-security-list | natywne | ProgramsSecurity | zmierzono 7× | 0 | 0 | 0 | 473 | — |
| programs-tests-list | MCP | ProgramsTests | zmierzono 7× | 0 | 0 | 0 | — | — |
| programs-tests-list | natywne | ProgramsTests | zmierzono 7× | 0 | 0 | 0 | 586 | — |
| programs-video-list | MCP | ProgramsVideo | zmierzono 7× | 0 | 0 | 0 | — | — |
| programs-video-list | natywne | ProgramsVideo | zmierzono 7× | 0 | 0 | 0 | 573 | — |
| programs-web-list | MCP | ProgramsWeb | zmierzono 7× | 0 | 0 | 0 | — | — |
| programs-web-list | natywne | ProgramsWeb | zmierzono 7× | 0 | 0 | 0 | 558 | — |
| vm-catalog | MCP | VmCatalog | zmierzono 7× | 0 | 0 | 0 | — | — |
| vm-catalog | natywne | VmCatalog | zmierzono 7× | 0 | 0 | 0 | 724 | — |
| vm-catalog-occupancy | MCP | VmCatalog | zmierzono 7× | 0 | 28 | 4 | — | — |
| vm-catalog-occupancy | natywne | VmCatalog | zmierzono 7× | 0 | 0 | 1 | 781 | — |
| vm-linux-info | MCP | VmLinuxInfo | zmierzono 7× | 0 | 0 | 0 | — | — |
| vm-linux-info | natywne | VmLinuxInfo | zmierzono 7× | 0 | 0 | 0 | 868 | — |
| vm-linux-status | MCP | VmLinuxStatus | zmierzono 7× | 0 | 0 | 1 | — | — |
| vm-linux-status | natywne | VmLinuxStatus | zmierzono 7× | 0 | 0 | 1 | 89 | — |
| vm-windows-info | MCP | VmWindowsInfo | zmierzono 7× | 0 | 0 | 0 | — | — |
| vm-windows-info | natywne | VmWindowsInfo | zmierzono 7× | 0 | 0 | 0 | 831 | — |
| vm-windows-status | MCP | VmWindowsStatus | zmierzono 7× | 0 | 0 | 1 | — | — |
| vm-windows-status | natywne | VmWindowsStatus | zmierzono 7× | 0 | 0 | 1 | 89 | — |
| vm-android-info | MCP | VmAndroidInfo | zmierzono 7× | 0 | 0 | 0 | — | — |
| vm-android-info | natywne | VmAndroidInfo | zmierzono 7× | 0 | 0 | 0 | 725 | — |
| vm-android-status | MCP | VmAndroidStatus | zmierzono 7× | 0 | 0 | 1 | — | — |
| vm-android-status | natywne | VmAndroidStatus | zmierzono 7× | 0 | 0 | 1 | 89 | — |
| vm-designstudio-info | MCP | VmDesignStudioInfo | zmierzono 7× | 0 | 0 | 0 | — | — |
| vm-designstudio-info | natywne | VmDesignStudioInfo | zmierzono 7× | 0 | 0 | 0 | 3251 | — |
| vm-designstudio-status | MCP | VmDesignStudioStatus | zmierzono 7× | 0 | 0 | 1 | — | — |
| vm-designstudio-status | natywne | VmDesignStudioStatus | zmierzono 7× | 0 | 0 | 1 | 89 | — |
| powershell-once | MCP | PowerShell | zmierzono 3× | 0 | 0 | 0 | — | — |
| powershell-once | natywne | PowerShell | zmierzono 3× | 0 | 0 | 0 | 16 | — |
| fetch-cached | MCP | Fetch | zmierzono 7× | 0 | 0 | 0 | — | — |
| fetch-cached | natywne | Fetch | zmierzono 7× | 0 | 0 | 0 | 438 | — |
| fetch-local | MCP | Fetch | zmierzono 7× | 0 | 0 | 0 | — | — |
| fetch-local | natywne | Fetch | zmierzono 7× | 0 | 0 | 0 | 438 | — |
| search-web | MCP | SearchWeb | zmierzono 7× | 0 | 0 | 0 | — | — |
| search-web | natywne | SearchWeb | zmierzono 7× | 0 | 0 | 0 | 772 | — |
| search-web-fresh | MCP | SearchWeb | zmierzono 7× | 0 | 0 | 0 | — | — |
| search-web-fresh | natywne | SearchWeb | zmierzono 7× | 0 | 0 | 0 | 772 | — |
| vm-linux-start | MCP | VmLinuxStart | zmierzono 7× | 0 | 0 | 1 | — | — |
| vm-linux-start | natywne | VmLinuxStart | zmierzono 7× | 0 | 0 | 1 | 112 | — |
| vm-linux-exec | MCP | VmLinuxExec | zmierzono 7× | 0 | 0 | 1 | — | — |
| vm-linux-exec | natywne | VmLinuxExec | zmierzono 7× | 0 | 0 | 1 | 15 | — |
| vm-linux-upload | MCP | VmLinuxUpload | zmierzono 7× | 0 | 0 | 1 | — | — |
| vm-linux-upload | natywne | VmLinuxUpload | zmierzono 7× | 0 | 0 | 1 | 163 | — |
| vm-linux-get | MCP | VmLinuxGet | zmierzono 7× | 0 | 0 | 1 | — | — |
| vm-linux-get | natywne | VmLinuxGet | zmierzono 7× | 0 | 0 | 1 | 155 | — |
| vm-linux-stop | MCP | VmLinuxStop | zmierzono 7× | 0 | 0 | 1 | — | — |
| vm-linux-stop | natywne | VmLinuxStop | zmierzono 7× | 0 | 7 | 5 | 33 | — |
| vm-windows-start | MCP | VmWindowsStart | zmierzono 7× | 0 | 0 | 1 | — | — |
| vm-windows-start | natywne | VmWindowsStart | zmierzono 7× | 0 | 0 | 1 | 116 | — |
| vm-windows-exec | MCP | VmWindowsExec | zmierzono 7× | 0 | 0 | 1 | — | — |
| vm-windows-exec | natywne | VmWindowsExec | zmierzono 7× | 0 | 0 | 1 | 15 | — |
| vm-windows-upload | MCP | VmWindowsUpload | zmierzono 7× | 0 | 0 | 1 | — | — |
| vm-windows-upload | natywne | VmWindowsUpload | zmierzono 7× | 0 | 0 | 1 | 163 | — |
| vm-windows-get | MCP | VmWindowsGet | zmierzono 7× | 0 | 0 | 1 | — | — |
| vm-windows-get | natywne | VmWindowsGet | zmierzono 7× | 0 | 0 | 1 | 157 | — |
| vm-windows-stop | MCP | VmWindowsStop | zmierzono 7× | 0 | 0 | 1 | — | — |
| vm-windows-stop | natywne | VmWindowsStop | zmierzono 7× | 0 | 7 | 3 | 35 | — |
| vm-windows-screenshot | MCP | VmWindowsScreenshot | zmierzono 7× | 0 | 0 | 1 | — | — |
| vm-windows-screenshot | natywne | VmWindowsScreenshot | zmierzono 7× | 0 | 0 | 1 | 137 | — |
| vm-windows-input | MCP | VmWindowsInput | zmierzono 7× | 0 | 0 | 1 | — | — |
| vm-windows-input | natywne | VmWindowsInput | zmierzono 7× | 0 | 0 | 1 | 9 | — |
| vm-android-start | MCP | VmAndroidStart | zmierzono 7× | 0 | 0 | 1 | — | — |
| vm-android-start | natywne | VmAndroidStart | zmierzono 7× | 0 | 0 | 1 | 116 | — |
| vm-android-exec | MCP | VmAndroidExec | zmierzono 7× | 0 | 0 | 1 | — | — |
| vm-android-exec | natywne | VmAndroidExec | zmierzono 7× | 0 | 0 | 1 | 15 | — |
| vm-android-upload | MCP | VmAndroidUpload | zmierzono 7× | 0 | 0 | 1 | — | — |
| vm-android-upload | natywne | VmAndroidUpload | zmierzono 7× | 0 | 0 | 1 | 164 | — |
| vm-android-get | MCP | VmAndroidGet | zmierzono 7× | 0 | 0 | 1 | — | — |
| vm-android-get | natywne | VmAndroidGet | zmierzono 7× | 0 | 0 | 1 | 157 | — |
| vm-android-stop | MCP | VmAndroidStop | zmierzono 7× | 0 | 0 | 1 | — | — |
| vm-android-stop | natywne | VmAndroidStop | zmierzono 7× | 0 | 7 | 1 | 35 | — |
| vm-android-screenshot | MCP | VmAndroidScreenshot | zmierzono 7× | 0 | 0 | 1 | — | — |
| vm-android-screenshot | natywne | VmAndroidScreenshot | zmierzono 7× | 0 | 0 | 1 | 137 | — |
| vm-android-input | MCP | VmAndroidInput | zmierzono 7× | 0 | 0 | 3 | — | — |
| vm-android-input | natywne | VmAndroidInput | zmierzono 7× | 0 | 0 | 3 | 9 | — |
| vm-designstudio-start | MCP | VmDesignStudioStart | zmierzono 7× | 0 | 0 | 1 | — | — |
| vm-designstudio-start | natywne | VmDesignStudioStart | zmierzono 7× | 0 | 0 | 1 | 128 | — |
| vm-designstudio-exec | MCP | VmDesignStudioExec | zmierzono 7× | 0 | 0 | 1 | — | — |
| vm-designstudio-exec | natywne | VmDesignStudioExec | zmierzono 7× | 0 | 0 | 1 | 15 | — |
| vm-designstudio-upload | MCP | VmDesignStudioUpload | zmierzono 7× | 0 | 0 | 1 | — | — |
| vm-designstudio-upload | natywne | VmDesignStudioUpload | zmierzono 7× | 0 | 0 | 1 | 164 | — |
| vm-designstudio-get | MCP | VmDesignStudioGet | zmierzono 7× | 0 | 0 | 1 | — | — |
| vm-designstudio-get | natywne | VmDesignStudioGet | zmierzono 7× | 0 | 0 | 1 | 162 | — |
| vm-designstudio-stop | MCP | VmDesignStudioStop | zmierzono 7× | 0 | 0 | 1 | — | — |
| vm-designstudio-stop | natywne | VmDesignStudioStop | zmierzono 7× | 0 | 7 | 5 | 41 | — |
| vm-designstudio-screenshot | MCP | VmDesignStudioScreenshot | zmierzono 7× | 0 | 0 | 1 | — | — |
| vm-designstudio-screenshot | natywne | VmDesignStudioScreenshot | zmierzono 7× | 0 | 0 | 1 | 142 | — |
| vm-designstudio-input | MCP | VmDesignStudioInput | zmierzono 7× | 0 | 0 | 1 | — | — |
| vm-designstudio-input | natywne | VmDesignStudioInput | zmierzono 7× | 0 | 0 | 1 | 9 | — |
| vm-android-install | MCP | VmAndroidInstall | zmierzono 7× | 0 | 0 | 1 | — | — |
| vm-android-install | natywne | VmAndroidInstall | zmierzono 7× | 0 | 0 | 1 | 114 | — |
| vm-android-run | MCP | VmAndroidRun | zmierzono 7× | 0 | 0 | 1 | — | — |
| vm-android-run | natywne | VmAndroidRun | zmierzono 7× | 0 | 0 | 2 | 40 | — |
| vm-android-ui | MCP | VmAndroidUi | zmierzono 7× | 0 | 0 | 1 | — | — |
| vm-android-ui | natywne | VmAndroidUi | zmierzono 7× | 0 | 0 | 1 | 421 | — |
| vm-android-logcat | MCP | VmAndroidLogcat | zmierzono 7× | 0 | 0 | 1 | — | — |
| vm-android-logcat | natywne | VmAndroidLogcat | zmierzono 7× | 0 | 0 | 1 | 1919 | — |
| vm-designstudio-sheet | MCP | VmDesignStudioSheet | zmierzono 7× | 0 | 0 | 1 | — | — |
| vm-designstudio-sheet | natywne | VmDesignStudioSheet | zmierzono 7× | 0 | 0 | 1 | 96 | — |
| vm-designstudio-render | MCP | VmDesignStudioRender | zmierzono 7× | 0 | 0 | 1 | — | — |
| vm-designstudio-render | natywne | VmDesignStudioRender | zmierzono 7× | 0 | 0 | 1 | 47 | — |
| vm-designstudio-preview | MCP | VmDesignStudioPreview | zmierzono 7× | 0 | 0 | 1 | — | — |
| vm-designstudio-preview | natywne | VmDesignStudioPreview | zmierzono 7× | 0 | 0 | 1 | 87 | — |
| vm-designstudio-profile | MCP | VmDesignStudioProfile | zmierzono 7× | 0 | 0 | 1 | — | — |
| vm-designstudio-profile | natywne | VmDesignStudioProfile | zmierzono 7× | 0 | 0 | 2 | 76 | — |
| vm-linux-upload-repeat | MCP | VmLinuxUpload | zmierzono 7× | 0 | 0 | 1 | — | — |
| vm-linux-upload-repeat | natywne | VmLinuxUpload | zmierzono 7× | 0 | 0 | 0 | 36 | — |
