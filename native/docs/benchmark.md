# Pomiar narzędzi: MCP a natywne

Wygenerowano: 2026-11-19T21:07:57.321Z; środowisko: Bun 1.4.2; scenariusze: `/danaco-nexus/danaco-projects/danaco-code-mcp-worktrees/integration/native/bench/scenarios.json`.

## Strony pomiaru

| Strona | Stan | Narzędzia | Start (ms) | Źródło | Uwagi |
|---|---|---|---|---|---|
| MCP | dostępna | 227 | 530 | python3 /danaco-nexus/danaco-projects/danaco-code-mcp-worktrees/integration/build/danaco_mcp.py | — |
| natywne | dostępna | 121 | 40 | /danaco-nexus/danaco-projects/danaco-code-mcp-worktrees/integration/native/index.ts | — |

## Podsumowanie

- narzędzia zmierzone po obu stronach: 97 (scenariusze: 120 z 120); niezmierzone z podaną przyczyną: 1
- przyspieszenie co najmniej 2×: 68 narzędzi; poniżej: 29; wolniejsze od MCP: 1
- mediana przyspieszenia narzędzi: 2.65×; mediana oszczędności znaków: 2.29×; narzędzia z wynikiem dłuższym niż MCP: 8
- mediana czasu do zwrotu sterowania po stronie natywnej: 0.143 ms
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
| AgentList | 1 | 0.52 | 0.52 | 232 | 0.12 | 0.23 | 33 | 2.26 ~ | 7.03 | 0 |
| AgentResult | 1 | 0.42 | 0.42 | 122 | 0.12 | 0.24 | 77 | 1.79 ~ | 1.58 | 14 |
| AgentSend | 1 | 0.42 | 0.42 | 122 | 0.13 | 0.25 | 77 | 1.64 ~ | 1.58 | 14 |
| AgentStop | 1 | 0.42 | 0.42 | 122 | 0.14 | 0.27 | 77 | 1.56 ~ | 1.58 | 14 |
| Bash | 3 | 5.66 | 40.02 | 2021 | 0.17 | 29.29 | 350 | 1.86 | 9.01 | 0 |
| CronCreate | 1 | 1.13 | 1.13 | 156 | 0.13 | 0.51 | 50 | 2.22 | 3.12 | 0 |
| CronDelete | 1 | 0.96 | 0.96 | 66 | 0.13 | 0.56 | 48 | 1.71 ~ | 1.38 | 0 |
| CronList | 2 | 0.86 | 0.86 | 489 | 0.12 | 0.32 | 257 | 2.66 ~ | 2.72 | 0 |
| Edit | 2 | 2.13 | 2.13 | 317 | 0.23 | 1858.18 | 244 | 0.00 | 1.33 | 0 |
| Fetch | 2 | 2.53 | 2.53 | 1726 | 0.18 | 0.93 | 446 | 2.73 | 3.87 | 0 |
| GitBranch | 2 | 4.71 | 4.71 | 89 | 0.17 | 2.07 | 46 | 2.31 | 1.97 | 0 |
| GitCommit | 1 | 17.89 | 17.89 | 115 | 0.17 | 7.81 | 77 | 2.29 | 1.49 | 0 |
| GitDiff | 1 | 6.47 | 6.47 | 201 | 0.17 | 1.39 | 71 | 4.64 | 2.83 | 0 |
| GitLog | 1 | 3.64 | 3.64 | 126 | 0.16 | 1.23 | 78 | 2.97 | 1.61 | 0 |
| GitShow | 1 | 8.37 | 8.37 | 568 | 0.17 | 1.66 | 261 | 5.04 | 2.18 | 0 |
| GitStatus | 1 | 3.74 | 3.74 | 126 | 0.16 | 1.50 | 118 | 2.50 | 1.07 | 0 |
| Lsp | 2 | 2.07 | 2.07 | 164 | 0.17 | 0.78 | 141 | 2.65 | 1.13 | 0 |
| Monitor | 2 | 251.49 | 251.49 | 266 | 0.12 | 253.24 | 119 | 8.87 | 2.55 | 0 |
| NotebookEdit | 2 | 1.49 | 1.49 | 220 | 0.15 | 0.78 | 179 | 2.04 | 1.18 | 0 |
| PowerShell | 2 | 144.38 | 144.38 | 55 | 0.22 | 16.92 | 24 | 18.63 | 2.29 | 0 |
| Programs3d | 1 | 11.78 | 11.78 | 981 | 0.13 | 0.42 | 438 | 27.73 | 2.24 | 0 |
| ProgramsAi | 1 | 11.71 | 11.71 | 808 | 0.13 | 0.39 | 313 | 30.19 | 2.58 | 0 |
| ProgramsAudio | 1 | 11.60 | 11.60 | 1385 | 0.14 | 0.47 | 685 | 24.94 | 2.02 | 0 |
| ProgramsCatalog | 2 | 18.63 | 18.63 | 6818 | 0.14 | 0.43 | 744 | 40.70 | 9.17 | 0 |
| ProgramsCode | 1 | 11.73 | 11.73 | 5239 | 0.14 | 0.54 | 1162 | 21.84 | 4.51 | 0 |
| ProgramsData | 1 | 11.58 | 11.58 | 2742 | 0.13 | 0.45 | 1161 | 25.90 | 2.36 | 0 |
| ProgramsDescribe | 2 | 21.74 | 21.74 | 6449 | 0.14 | 0.53 | 1163 | 42.54 | 4.58 | 0 |
| ProgramsDevops | 1 | 11.70 | 11.70 | 2246 | 0.13 | 0.43 | 1160 | 27.15 | 1.94 | 0 |
| ProgramsDiagnostics | 1 | 11.57 | 11.57 | 1284 | 0.13 | 0.38 | 599 | 30.37 | 2.14 | 0 |
| ProgramsDocuments | 1 | 11.58 | 11.58 | 2093 | 0.13 | 0.42 | 947 | 27.63 | 2.21 | 0 |
| ProgramsGraphics | 1 | 11.87 | 11.87 | 1878 | 0.13 | 0.41 | 915 | 28.87 | 2.05 | 0 |
| ProgramsImages | 1 | 11.70 | 11.70 | 1235 | 0.12 | 0.37 | 563 | 31.62 | 2.19 | 0 |
| ProgramsMobile | 1 | 11.99 | 11.99 | 9376 | 0.12 | 0.46 | 1162 | 25.95 | 8.07 | 0 |
| ProgramsOwn | 1 | 11.66 | 11.66 | 7927 | 0.13 | 0.46 | 1161 | 25.62 | 6.83 | 0 |
| ProgramsRun | 1 | 60.54 | 60.54 | 304 | 0.22 | 16.48 | 52 | 3.67 | 5.85 | 0 |
| ProgramsSecurity | 1 | 11.79 | 11.79 | 1074 | 0.13 | 0.38 | 481 | 30.71 | 2.23 | 0 |
| ProgramsTests | 1 | 11.67 | 11.67 | 1331 | 0.12 | 0.37 | 594 | 31.90 | 2.24 | 0 |
| ProgramsVideo | 1 | 11.73 | 11.73 | 1212 | 0.14 | 0.39 | 581 | 30.40 | 2.09 | 0 |
| ProgramsWeb | 1 | 11.67 | 11.67 | 1354 | 0.14 | 0.39 | 566 | 29.78 | 2.39 | 0 |
| Read | 2 | 3.51 | 3.51 | 6323 | 0.14 | 0.60 | 1160 | 5.63 | 4.36 | 0 |
| Report | 3 | 1.66 | 1.66 | 265 | 0.14 | 0.78 | 161 | 2.18 | 2.15 | 0 |
| SearchCode | 1 | 13.72 | 13.72 | 2056 | 0.15 | 6.68 | 1161 | 2.05 | 1.77 | 0 |
| SearchContent | 2 | 5.31 | 5.31 | 3564 | 0.17 | 3.00 | 1059 | 1.76 | 3.30 | 0 |
| SearchFile | 1 | 8.84 | 8.84 | 5432 | 0.14 | 3.55 | 1159 | 2.49 | 4.69 | 0 |
| SearchPrograms | 1 | 64.28 | 64.28 | 6617 | 0.17 | 1.37 | 1161 | 46.78 | 5.70 | 0 |
| SearchWeb | 2 | 2.25 | 2.25 | 803 | 0.14 | 0.66 | 780 | 3.83 | 1.03 | 0 |
| Stat | 1 | 0.85 | 0.85 | 372 | 0.13 | 0.30 | 135 | 2.79 ~ | 2.76 | 0 |
| Status | 2 | 6.23 | 6.23 | 1126 | 0.14 | 0.71 | 171 | 9.13 | 4.09 | 0 |
| TaskCreate | 1 | 1.63 | 1.63 | 315 | 0.13 | 0.53 | 18 | 3.09 | 17.50 | 0 |
| TaskGet | 1 | 0.89 | 0.89 | 253 | 0.13 | 0.28 | 40 | 3.23 ~ | 6.33 | 0 |
| TaskList | 2 | 1.04 | 1.04 | 994 | 0.13 | 0.29 | 131 | 3.47 | 9.30 | 0 |
| TaskUpdate | 1 | 1.42 | 1.42 | 308 | 0.15 | 0.57 | 20 | 2.48 | 15.40 | 0 |
| VmAndroidExec | 1 | 2.69 | 2.69 | 55 | 0.15 | 1.06 | 24 | 2.55 | 2.29 | 0 |
| VmAndroidGet | 1 | 3.75 | 3.75 | 175 | 0.16 | 2.20 | 166 | 1.70 | 1.05 | 0 |
| VmAndroidInfo | 1 | 2.60 | 2.60 | 10223 | 0.14 | 0.47 | 733 | 5.52 | 13.95 | 0 |
| VmAndroidInput | 1 | 3.51 | 3.51 | 162 | 0.17 | 2.06 | 18 | 1.71 | 9.00 | 0 |
| VmAndroidInstall | 1 | 2.74 | 2.74 | 164 | 0.14 | 1.02 | 123 | 2.69 | 1.33 | 0 |
| VmAndroidLogcat | 1 | 3.67 | 3.67 | 1969 | 0.15 | 2.10 | 1163 | 1.75 | 1.69 | 0 |
| VmAndroidRun | 1 | 2.70 | 2.70 | 90 | 0.15 | 1.59 | 49 | 1.69 | 1.84 | 0 |
| VmAndroidScreenshot | 1 | 4.08 | 4.08 | 1771 | 0.15 | 2.12 | 146 | 1.93 | 12.13 | 0 |
| VmAndroidStart | 1 | 3.09 | 3.09 | 133 | 0.13 | 1.04 | 125 | 2.98 | 1.06 | 0 |
| VmAndroidStatus | 1 | 4.29 | 4.29 | 512 | 0.18 | 2.13 | 97 | 2.01 | 5.28 | 0 |
| VmAndroidStop | 1 | 2.81 | 2.81 | 89 | 0.14 | 1.53 | 235 | 1.83 | 0.38 | 0 |
| VmAndroidUi | 1 | 3.74 | 3.74 | 1263 | 0.14 | 1.95 | 430 | 1.92 | 2.94 | 0 |
| VmAndroidUpload | 1 | 2.72 | 2.72 | 163 | 0.15 | 1.53 | 173 | 1.78 | 0.94 | 0 |
| VmCatalog | 2 | 2.48 | 10.26 | 3178 | 0.15 | 1.17 | 761 | 8.12 | 3.96 | 0 |
| VmDesignStudioExec | 1 | 2.66 | 2.66 | 55 | 0.14 | 0.99 | 24 | 2.68 | 2.29 | 0 |
| VmDesignStudioGet | 1 | 3.82 | 3.82 | 180 | 0.15 | 2.23 | 171 | 1.71 | 1.05 | 0 |
| VmDesignStudioInfo | 1 | 2.54 | 2.54 | 10229 | 0.14 | 0.78 | 1162 | 3.27 | 8.80 | 0 |
| VmDesignStudioInput | 1 | 2.64 | 2.64 | 95 | 0.16 | 1.08 | 18 | 2.45 | 5.28 | 0 |
| VmDesignStudioPreview | 1 | 3.84 | 3.84 | 177 | 0.14 | 2.02 | 96 | 1.90 | 1.84 | 0 |
| VmDesignStudioProfile | 1 | 2.69 | 2.69 | 76 | 0.14 | 2.57 | 85 | 1.05 | 0.89 | 0 |
| VmDesignStudioRender | 1 | 3.64 | 3.64 | 147 | 0.14 | 1.92 | 56 | 1.90 | 2.63 | 0 |
| VmDesignStudioScreenshot | 1 | 4.04 | 4.04 | 1781 | 0.14 | 2.05 | 151 | 1.97 | 11.79 | 0 |
| VmDesignStudioSheet | 1 | 3.83 | 3.83 | 201 | 0.14 | 2.02 | 105 | 1.89 | 1.91 | 0 |
| VmDesignStudioStart | 1 | 2.98 | 2.98 | 139 | 0.14 | 1.09 | 137 | 2.73 | 1.01 | 0 |
| VmDesignStudioStatus | 1 | 3.86 | 3.86 | 524 | 0.16 | 1.89 | 97 | 2.05 | 5.40 | 0 |
| VmDesignStudioStop | 1 | 2.86 | 2.86 | 89 | 0.15 | 2.64 | 288 | 1.08 | 0.31 | 0 |
| VmDesignStudioUpload | 1 | 2.74 | 2.74 | 163 | 0.16 | 1.54 | 173 | 1.78 | 0.94 | 0 |
| VmLinuxExec | 1 | 2.73 | 2.73 | 55 | 0.14 | 0.97 | 23 | 2.80 | 2.39 | 0 |
| VmLinuxGet | 1 | 3.72 | 3.72 | 173 | 0.15 | 2.15 | 163 | 1.73 | 1.06 | 0 |
| VmLinuxInfo | 1 | 2.51 | 2.51 | 10221 | 0.14 | 0.52 | 876 | 4.82 | 11.67 | 0 |
| VmLinuxStart | 1 | 3.17 | 3.17 | 131 | 0.14 | 1.04 | 120 | 3.04 | 1.09 | 0 |
| VmLinuxStatus | 1 | 4.00 | 4.00 | 508 | 0.15 | 1.77 | 97 | 2.26 | 5.24 | 0 |
| VmLinuxStop | 1 | 2.88 | 2.88 | 89 | 0.14 | 2.73 | 268 | 1.06 | 0.33 | 0 |
| VmLinuxUpload | 2 | 2.81 | 2.81 | 163 | 0.14 | 1.22 | 108 | 2.41 | 1.86 | 0 |
| VmWindowsExec | 1 | 2.72 | 2.72 | 55 | 0.15 | 1.00 | 23 | 2.72 | 2.39 | 0 |
| VmWindowsGet | 1 | 3.87 | 3.87 | 175 | 0.16 | 2.25 | 165 | 1.72 | 1.06 | 0 |
| VmWindowsInfo | 1 | 2.42 | 2.42 | 10223 | 0.14 | 0.49 | 839 | 4.95 | 12.19 | 0 |
| VmWindowsInput | 1 | 2.65 | 2.65 | 95 | 0.16 | 1.04 | 18 | 2.55 | 5.28 | 0 |
| VmWindowsScreenshot | 1 | 4.06 | 4.06 | 1771 | 0.15 | 2.12 | 146 | 1.91 | 12.13 | 0 |
| VmWindowsStart | 1 | 3.08 | 3.08 | 133 | 0.13 | 1.03 | 124 | 2.98 | 1.07 | 0 |
| VmWindowsStatus | 1 | 3.87 | 3.87 | 512 | 0.16 | 1.92 | 97 | 2.02 | 5.28 | 0 |
| VmWindowsStop | 1 | 2.90 | 2.90 | 89 | 0.14 | 2.79 | 274 | 1.04 | 0.33 | 0 |
| VmWindowsUpload | 1 | 2.82 | 2.82 | 163 | 0.14 | 1.55 | 171 | 1.82 | 0.95 | 0 |
| Work (MCP Jobs) | 3 | 1.25 | 1.25 | 653 | 0.12 | 0.38 | 168 | 3.35 | 4.66 | 0 |
| Write | 1 | 1.69 | 1.69 | 280 | 0.14 | 0.70 | 142 | 2.41 | 1.97 | 0 |

## Narzędzia poniżej dwukrotnego przyspieszenia

Poniżej progu 2×: 29 z 97 zmierzonych narzędzi. Próg jest wyznacznikiem orientacyjnym, nie warunkiem odbioru.

Wolniejsze od MCP (iloraz poniżej 1): Edit.

| Narzędzie | Przyspieszenie | Oszczędność znaków | Przyczyna |
|---|---|---|---|
| AgentResult | 1.79 | 1.58 | Zmierzono wyłącznie ścieżkę odmowy (agent nie istnieje): obie strony odpowiadają poniżej 0,6 ms, różnica jest na poziomie szumu pomiaru. Pełna ścieżka wymaga pracującego agenta Code CLI. |
| AgentSend | 1.64 | 1.58 | Zmierzono wyłącznie ścieżkę odmowy (agent nie istnieje): obie strony odpowiadają poniżej 0,6 ms, różnica jest na poziomie szumu pomiaru. Pełna ścieżka wymaga pracującego agenta Code CLI. |
| AgentStop | 1.56 | 1.58 | Zmierzono wyłącznie ścieżkę odmowy (agent nie istnieje): obie strony odpowiadają poniżej 0,6 ms, różnica jest na poziomie szumu pomiaru. Pełna ścieżka wymaga pracującego agenta Code CLI. |
| Bash | 1.86 | 9.01 | Scenariusz zadania w tle trwa ok. 80 ms po obu stronach (czas samego polecenia); polecenia milisekundowe są ok. dwukrotnie szybsze. Start procesu bash z odtworzeniem i zapisem stanu sesji to ok. 4 ms. |
| CronDelete | 1.71 | 1.38 | Narzędzie natywne przenosi definicję do kosza sesji i zapisuje wpis dziennika operacji (Undo); MCP usuwa wpis bez możliwości cofnięcia. |
| Edit | 0.00 | 1.33 | Narzędzie natywne wykonuje przed zapisem analizę wpływu na elementy poza celem, migawkę i wpis dziennika operacji, a po zapisie kontrolę składni (wymaganie 7); MCP zapisuje bez tych kroków. Scenariusze zmieniają plik .ts: po zapisie narzędzie czeka na diagnostykę serwera języka (1,9–3,0 s na wywołanie w pomiarze ręcznym), a plik bez serwera języka (.txt, .md) zapisuje w 1–2 ms. Sposób doręczania diagnostyki po zapisie jest sprawą otwartą dla Operatora. |
| SearchContent | 1.76 | 3.30 | Czas wyznacza proces ripgrep, jednakowy po obu stronach. |
| VmAndroidGet | 1.70 | 1.05 | Pomiar z zamiennikiem klienta maszyn: uruchomienie zamiennika trwa ok. 1–2 ms i jest jednakowe po obu stronach, więc iloraz opisuje narzut narzędzia, nie pracę maszyny. Z rzeczywistym klientem czas wyznacza maszyna (stan puli ok. 0,1 s, start i przesył do minut) i jest jednakowy przy tej samej liczbie wywołań klienta. Narzędzie natywne pobiera do katalogu sesji, porównuje pliki z katalogiem docelowym (alarm przed nadpisaniem) i podaje skróty plików. |
| VmAndroidInput | 1.71 | 9.00 | Pomiar z zamiennikiem klienta maszyn: uruchomienie zamiennika trwa ok. 1–2 ms i jest jednakowe po obu stronach, więc iloraz opisuje narzut narzędzia, nie pracę maszyny. Z rzeczywistym klientem czas wyznacza maszyna (stan puli ok. 0,1 s, start i przesył do minut) i jest jednakowy przy tej samej liczbie wywołań klienta. |
| VmAndroidLogcat | 1.75 | 1.69 | Pomiar z zamiennikiem klienta maszyn: uruchomienie zamiennika trwa ok. 1–2 ms i jest jednakowe po obu stronach, więc iloraz opisuje narzut narzędzia, nie pracę maszyny. Z rzeczywistym klientem czas wyznacza maszyna (stan puli ok. 0,1 s, start i przesył do minut) i jest jednakowy przy tej samej liczbie wywołań klienta. |
| VmAndroidRun | 1.69 | 1.84 | Pomiar z zamiennikiem klienta maszyn: uruchomienie zamiennika trwa ok. 1–2 ms i jest jednakowe po obu stronach, więc iloraz opisuje narzut narzędzia, nie pracę maszyny. Z rzeczywistym klientem czas wyznacza maszyna (stan puli ok. 0,1 s, start i przesył do minut) i jest jednakowy przy tej samej liczbie wywołań klienta. |
| VmAndroidScreenshot | 1.93 | 12.13 | Pomiar z zamiennikiem klienta maszyn: uruchomienie zamiennika trwa ok. 1–2 ms i jest jednakowe po obu stronach, więc iloraz opisuje narzut narzędzia, nie pracę maszyny. Z rzeczywistym klientem czas wyznacza maszyna (stan puli ok. 0,1 s, start i przesył do minut) i jest jednakowy przy tej samej liczbie wywołań klienta. |
| VmAndroidStop | 1.83 | 0.38 | Pomiar z zamiennikiem klienta maszyn: uruchomienie zamiennika trwa ok. 1–2 ms i jest jednakowe po obu stronach, więc iloraz opisuje narzut narzędzia, nie pracę maszyny. Z rzeczywistym klientem czas wyznacza maszyna (stan puli ok. 0,1 s, start i przesył do minut) i jest jednakowy przy tej samej liczbie wywołań klienta. Narzędzie natywne zatrzymuje w dwóch krokach (wymaganie 5): plan z wykazem niepobranych plików i wykonanie z kontrolą aktualności wykazu, co daje dodatkowe wywołania klienta maszyn; MCP zatrzymuje jednym wywołaniem bez kontroli. |
| VmAndroidUi | 1.92 | 2.94 | Pomiar z zamiennikiem klienta maszyn: uruchomienie zamiennika trwa ok. 1–2 ms i jest jednakowe po obu stronach, więc iloraz opisuje narzut narzędzia, nie pracę maszyny. Z rzeczywistym klientem czas wyznacza maszyna (stan puli ok. 0,1 s, start i przesył do minut) i jest jednakowy przy tej samej liczbie wywołań klienta. |
| VmAndroidUpload | 1.78 | 0.94 | Pomiar z zamiennikiem klienta maszyn: uruchomienie zamiennika trwa ok. 1–2 ms i jest jednakowe po obu stronach, więc iloraz opisuje narzut narzędzia, nie pracę maszyny. Z rzeczywistym klientem czas wyznacza maszyna (stan puli ok. 0,1 s, start i przesył do minut) i jest jednakowy przy tej samej liczbie wywołań klienta. Narzędzie natywne przed wysyłką liczy skróty plików (wysyłka przyrostowa) i zapisuje wykaz wysłanych plików w katalogu sesji. |
| VmDesignStudioGet | 1.71 | 1.05 | Pomiar z zamiennikiem klienta maszyn: uruchomienie zamiennika trwa ok. 1–2 ms i jest jednakowe po obu stronach, więc iloraz opisuje narzut narzędzia, nie pracę maszyny. Z rzeczywistym klientem czas wyznacza maszyna (stan puli ok. 0,1 s, start i przesył do minut) i jest jednakowy przy tej samej liczbie wywołań klienta. Narzędzie natywne pobiera do katalogu sesji, porównuje pliki z katalogiem docelowym (alarm przed nadpisaniem) i podaje skróty plików. |
| VmDesignStudioPreview | 1.90 | 1.84 | Pomiar z zamiennikiem klienta maszyn: uruchomienie zamiennika trwa ok. 1–2 ms i jest jednakowe po obu stronach, więc iloraz opisuje narzut narzędzia, nie pracę maszyny. Z rzeczywistym klientem czas wyznacza maszyna (stan puli ok. 0,1 s, start i przesył do minut) i jest jednakowy przy tej samej liczbie wywołań klienta. |
| VmDesignStudioProfile | 1.05 | 0.89 | Pomiar z zamiennikiem klienta maszyn: uruchomienie zamiennika trwa ok. 1–2 ms i jest jednakowe po obu stronach, więc iloraz opisuje narzut narzędzia, nie pracę maszyny. Z rzeczywistym klientem czas wyznacza maszyna (stan puli ok. 0,1 s, start i przesył do minut) i jest jednakowy przy tej samej liczbie wywołań klienta. |
| VmDesignStudioRender | 1.90 | 2.63 | Pomiar z zamiennikiem klienta maszyn: uruchomienie zamiennika trwa ok. 1–2 ms i jest jednakowe po obu stronach, więc iloraz opisuje narzut narzędzia, nie pracę maszyny. Z rzeczywistym klientem czas wyznacza maszyna (stan puli ok. 0,1 s, start i przesył do minut) i jest jednakowy przy tej samej liczbie wywołań klienta. |
| VmDesignStudioScreenshot | 1.97 | 11.79 | Pomiar z zamiennikiem klienta maszyn: uruchomienie zamiennika trwa ok. 1–2 ms i jest jednakowe po obu stronach, więc iloraz opisuje narzut narzędzia, nie pracę maszyny. Z rzeczywistym klientem czas wyznacza maszyna (stan puli ok. 0,1 s, start i przesył do minut) i jest jednakowy przy tej samej liczbie wywołań klienta. |
| VmDesignStudioSheet | 1.89 | 1.91 | Pomiar z zamiennikiem klienta maszyn: uruchomienie zamiennika trwa ok. 1–2 ms i jest jednakowe po obu stronach, więc iloraz opisuje narzut narzędzia, nie pracę maszyny. Z rzeczywistym klientem czas wyznacza maszyna (stan puli ok. 0,1 s, start i przesył do minut) i jest jednakowy przy tej samej liczbie wywołań klienta. |
| VmDesignStudioStop | 1.08 | 0.31 | Pomiar z zamiennikiem klienta maszyn: uruchomienie zamiennika trwa ok. 1–2 ms i jest jednakowe po obu stronach, więc iloraz opisuje narzut narzędzia, nie pracę maszyny. Z rzeczywistym klientem czas wyznacza maszyna (stan puli ok. 0,1 s, start i przesył do minut) i jest jednakowy przy tej samej liczbie wywołań klienta. Narzędzie natywne zatrzymuje w dwóch krokach (wymaganie 5): plan z wykazem niepobranych plików i wykonanie z kontrolą aktualności wykazu, co daje dodatkowe wywołania klienta maszyn; MCP zatrzymuje jednym wywołaniem bez kontroli. |
| VmDesignStudioUpload | 1.78 | 0.94 | Pomiar z zamiennikiem klienta maszyn: uruchomienie zamiennika trwa ok. 1–2 ms i jest jednakowe po obu stronach, więc iloraz opisuje narzut narzędzia, nie pracę maszyny. Z rzeczywistym klientem czas wyznacza maszyna (stan puli ok. 0,1 s, start i przesył do minut) i jest jednakowy przy tej samej liczbie wywołań klienta. Narzędzie natywne przed wysyłką liczy skróty plików (wysyłka przyrostowa) i zapisuje wykaz wysłanych plików w katalogu sesji. |
| VmLinuxGet | 1.73 | 1.06 | Pomiar z zamiennikiem klienta maszyn: uruchomienie zamiennika trwa ok. 1–2 ms i jest jednakowe po obu stronach, więc iloraz opisuje narzut narzędzia, nie pracę maszyny. Z rzeczywistym klientem czas wyznacza maszyna (stan puli ok. 0,1 s, start i przesył do minut) i jest jednakowy przy tej samej liczbie wywołań klienta. Narzędzie natywne pobiera do katalogu sesji, porównuje pliki z katalogiem docelowym (alarm przed nadpisaniem) i podaje skróty plików. |
| VmLinuxStop | 1.06 | 0.33 | Pomiar z zamiennikiem klienta maszyn: uruchomienie zamiennika trwa ok. 1–2 ms i jest jednakowe po obu stronach, więc iloraz opisuje narzut narzędzia, nie pracę maszyny. Z rzeczywistym klientem czas wyznacza maszyna (stan puli ok. 0,1 s, start i przesył do minut) i jest jednakowy przy tej samej liczbie wywołań klienta. Narzędzie natywne zatrzymuje w dwóch krokach (wymaganie 5): plan z wykazem niepobranych plików i wykonanie z kontrolą aktualności wykazu, co daje dodatkowe wywołania klienta maszyn; MCP zatrzymuje jednym wywołaniem bez kontroli. |
| VmWindowsGet | 1.72 | 1.06 | Pomiar z zamiennikiem klienta maszyn: uruchomienie zamiennika trwa ok. 1–2 ms i jest jednakowe po obu stronach, więc iloraz opisuje narzut narzędzia, nie pracę maszyny. Z rzeczywistym klientem czas wyznacza maszyna (stan puli ok. 0,1 s, start i przesył do minut) i jest jednakowy przy tej samej liczbie wywołań klienta. Narzędzie natywne pobiera do katalogu sesji, porównuje pliki z katalogiem docelowym (alarm przed nadpisaniem) i podaje skróty plików. |
| VmWindowsScreenshot | 1.91 | 12.13 | Pomiar z zamiennikiem klienta maszyn: uruchomienie zamiennika trwa ok. 1–2 ms i jest jednakowe po obu stronach, więc iloraz opisuje narzut narzędzia, nie pracę maszyny. Z rzeczywistym klientem czas wyznacza maszyna (stan puli ok. 0,1 s, start i przesył do minut) i jest jednakowy przy tej samej liczbie wywołań klienta. |
| VmWindowsStop | 1.04 | 0.33 | Pomiar z zamiennikiem klienta maszyn: uruchomienie zamiennika trwa ok. 1–2 ms i jest jednakowe po obu stronach, więc iloraz opisuje narzut narzędzia, nie pracę maszyny. Z rzeczywistym klientem czas wyznacza maszyna (stan puli ok. 0,1 s, start i przesył do minut) i jest jednakowy przy tej samej liczbie wywołań klienta. Narzędzie natywne zatrzymuje w dwóch krokach (wymaganie 5): plan z wykazem niepobranych plików i wykonanie z kontrolą aktualności wykazu, co daje dodatkowe wywołania klienta maszyn; MCP zatrzymuje jednym wywołaniem bez kontroli. |
| VmWindowsUpload | 1.82 | 0.95 | Pomiar z zamiennikiem klienta maszyn: uruchomienie zamiennika trwa ok. 1–2 ms i jest jednakowe po obu stronach, więc iloraz opisuje narzut narzędzia, nie pracę maszyny. Z rzeczywistym klientem czas wyznacza maszyna (stan puli ok. 0,1 s, start i przesył do minut) i jest jednakowy przy tej samej liczbie wywołań klienta. Narzędzie natywne przed wysyłką liczy skróty plików (wysyłka przyrostowa) i zapisuje wykaz wysłanych plików w katalogu sesji. |

## Narzędzia z wynikiem dłuższym niż MCP

Wynik dłuższy niż w MCP: 8 z 97 zmierzonych narzędzi.

| Narzędzie | MCP znaki | Natywne znaki | Oszczędność znaków | Przyczyna |
|---|---|---|---|---|
| VmAndroidStop | 89 | 235 | 0.38 | Zatrzymanie w dwóch krokach (wymaganie 5): do kontekstu trafia plan z identyfikatorem i wykazem niepobranych plików oraz potwierdzenie wykonania; MCP zwraca jeden wiersz bez planu. |
| VmAndroidUpload | 163 | 173 | 0.94 | Wynik podaje liczbę i rozmiar wysłanych plików oraz ścieżkę wykazu w katalogu sesji; MCP zwraca sam wiersz potwierdzenia. |
| VmDesignStudioProfile | 76 | 85 | 0.89 | Wynik dopisuje stan gotowości profilu odczytany ze stanu puli; MCP zwraca sam wiersz zmiany profilu. |
| VmDesignStudioStop | 89 | 288 | 0.31 | Zatrzymanie w dwóch krokach (wymaganie 5): do kontekstu trafia plan z identyfikatorem i wykazem niepobranych plików oraz potwierdzenie wykonania; MCP zwraca jeden wiersz bez planu. |
| VmDesignStudioUpload | 163 | 173 | 0.94 | Wynik podaje liczbę i rozmiar wysłanych plików oraz ścieżkę wykazu w katalogu sesji; MCP zwraca sam wiersz potwierdzenia. |
| VmLinuxStop | 89 | 268 | 0.33 | Zatrzymanie w dwóch krokach (wymaganie 5): do kontekstu trafia plan z identyfikatorem i wykazem niepobranych plików oraz potwierdzenie wykonania; MCP zwraca jeden wiersz bez planu. |
| VmWindowsStop | 89 | 274 | 0.33 | Zatrzymanie w dwóch krokach (wymaganie 5): do kontekstu trafia plan z identyfikatorem i wykazem niepobranych plików oraz potwierdzenie wykonania; MCP zwraca jeden wiersz bez planu. |
| VmWindowsUpload | 163 | 171 | 0.95 | Wynik podaje liczbę i rozmiar wysłanych plików oraz ścieżkę wykazu w katalogu sesji; MCP zwraca sam wiersz potwierdzenia. |

## Narzędzia niezmierzone

| Liczba | Narzędzia | Przyczyna |
|---|---|---|
| 1 | AgentStart | Strona MCP uruchamia agenta wyłącznie przez launcher Code CLI z profilem podagenta i kontem modelu (stały program, stała ścieżka systemowa, wspólny rejestr agentów wszystkich sesji) i nie przyjmuje zamiennika, więc pomiar wymagałby rzeczywistej tury modelu: dziesiątki sekund i koszt wywołania modelu przy każdym powtórzeniu. Strona natywna przyjmuje zamiennik (DANACO_TOOLS_AGENTS_CLI_COMMAND) i jest sprawdzona testami programu agents; bez strony MCP nie ma ilorazu. |

## Porównanie według scenariusza (mediany)

Czasy w milisekundach, rozmiary w znakach trafiających do kontekstu. Przyspieszenie to iloraz czasu doręczenia MCP do natywnego, oszczędność znaków to iloraz znaków MCP do natywnych; wartość powyżej 1 oznacza przewagę narzędzia natywnego. Znak `~` przy przyspieszeniu oznacza iloraz orientacyjny: obie strony poniżej 1 ms.

| Scenariusz | MCP zwrot | MCP doręczenie | MCP znaki | Natywne zwrot | Natywne doręczenie | Natywne znaki | Przyspieszenie | Oszczędność znaków |
|---|---|---|---|---|---|---|---|---|
| read-head | 2.32 | 2.32 | 2531 | 0.14 | 0.46 | 1158 | 5.00 | 2.19 |
| read-full | 4.70 | 4.70 | 10115 | 0.14 | 0.74 | 1161 | 6.33 | 8.71 |
| search-content-files | 4.91 | 4.91 | 4329 | 0.16 | 3.04 | 959 | 1.61 | 4.51 |
| search-content-lines | 5.71 | 5.71 | 2798 | 0.18 | 2.96 | 1159 | 1.93 | 2.41 |
| search-file-glob | 8.84 | 8.84 | 5432 | 0.14 | 3.55 | 1159 | 2.49 | 4.69 |
| stat-path | 0.85 | 0.85 | 372 | 0.13 | 0.30 | 135 | 2.79 ~ | 2.76 |
| bash-echo | 5.13 | 5.13 | 55 | 0.16 | 2.46 | 23 | 2.09 | 2.39 |
| bash-output | 9.47 | 9.47 | 4507 | 0.17 | 4.00 | 1005 | 2.37 | 4.49 |
| bash-background | 2.37 | 105.44 | 1501 | 0.19 | 81.40 | 22 | 1.29 | 68.23 |
| work-list | 1.34 | 1.34 | 815 | 0.11 | 0.51 | 258 | 2.63 | 3.16 |
| git-status | 3.74 | 3.74 | 126 | 0.16 | 1.50 | 118 | 2.50 | 1.07 |
| git-diff | 6.47 | 6.47 | 201 | 0.17 | 1.39 | 71 | 4.64 | 2.83 |
| git-log | 3.64 | 3.64 | 126 | 0.16 | 1.23 | 78 | 2.97 | 1.61 |
| status-default | 6.40 | 6.40 | 2169 | 0.14 | 0.92 | 307 | 6.95 | 7.07 |
| status-unchanged | 6.05 | 6.05 | 83 | 0.14 | 0.51 | 35 | 11.99 | 2.37 |
| task-list | 0.77 | 0.77 | 165 | 0.13 | 0.25 | 14 | 3.04 ~ | 11.79 |
| report-render | 1.76 | 1.76 | 267 | 0.14 | 0.66 | 222 | 2.68 | 1.20 |
| cron-list | 0.58 | 0.58 | 73 | 0.12 | 0.23 | 18 | 2.47 ~ | 4.06 |
| powershell-echo | 143.44 | 143.44 | 55 | 0.20 | 1.88 | 24 | 76.38 | 2.29 |
| write-create | 1.69 | 1.69 | 280 | 0.14 | 0.70 | 142 | 2.41 | 1.97 |
| edit-replace | 1.86 | 1.86 | 317 | 0.21 | 1858.07 | 190 | 0.00 | 1.67 |
| edit-multi | 2.39 | 2.39 | 317 | 0.24 | 1858.30 | 298 | 0.00 | 1.06 |
| notebook-read | 1.11 | 1.11 | 150 | 0.14 | 0.45 | 148 | 2.48 | 1.01 |
| notebook-replace | 1.87 | 1.87 | 289 | 0.15 | 1.11 | 210 | 1.68 | 1.38 |
| work-status | 1.16 | 1.16 | 501 | 0.12 | 0.29 | 52 | 3.98 | 9.63 |
| work-output | 1.24 | 1.24 | 642 | 0.12 | 0.35 | 193 | 3.58 | 3.33 |
| monitor-pattern | 251.53 | 251.53 | 266 | 0.10 | 1.59 | 62 | 157.90 | 4.29 |
| monitor-first-hit | 251.46 | 251.46 | 266 | 0.14 | 504.89 | 176 | 0.50 | 1.51 |
| git-show | 8.37 | 8.37 | 568 | 0.17 | 1.66 | 261 | 5.04 | 2.18 |
| git-branch-list | 4.13 | 4.13 | 87 | 0.18 | 1.64 | 56 | 2.52 | 1.55 |
| git-branch-create | 5.29 | 5.29 | 90 | 0.15 | 2.49 | 36 | 2.12 | 2.50 |
| git-commit | 17.89 | 17.89 | 115 | 0.17 | 7.81 | 77 | 2.29 | 1.49 |
| lsp-symbols | 2.35 | 2.35 | 220 | 0.18 | 0.90 | 172 | 2.63 | 1.28 |
| lsp-definition | 1.78 | 1.78 | 108 | 0.15 | 0.67 | 109 | 2.67 | 0.99 |
| search-code | 13.72 | 13.72 | 2056 | 0.15 | 6.68 | 1161 | 2.05 | 1.77 |
| task-create | 1.63 | 1.63 | 315 | 0.13 | 0.53 | 18 | 3.09 | 17.50 |
| task-get | 0.89 | 0.89 | 253 | 0.13 | 0.28 | 40 | 3.23 ~ | 6.33 |
| task-update | 1.42 | 1.42 | 308 | 0.15 | 0.57 | 20 | 2.48 | 15.40 |
| task-list-filled | 1.31 | 1.31 | 1822 | 0.13 | 0.33 | 248 | 3.96 | 7.35 |
| cron-create | 1.13 | 1.13 | 156 | 0.13 | 0.51 | 50 | 2.22 | 3.12 |
| cron-delete | 0.96 | 0.96 | 66 | 0.13 | 0.56 | 48 | 1.71 ~ | 1.38 |
| cron-list-filled | 1.15 | 1.15 | 905 | 0.13 | 0.40 | 495 | 2.87 | 1.83 |
| report-add | 0.64 | 0.64 | 188 | 0.13 | 0.31 | 34 | 2.04 ~ | 5.53 |
| report-stats | 2.59 | 2.59 | 341 | 0.14 | 1.37 | 228 | 1.89 | 1.50 |
| agent-list | 0.52 | 0.52 | 232 | 0.12 | 0.23 | 33 | 2.26 ~ | 7.03 |
| agent-result-missing | 0.42 | 0.42 | 122 | 0.12 | 0.24 | 77 | 1.79 ~ | 1.58 |
| agent-send-missing | 0.42 | 0.42 | 122 | 0.13 | 0.25 | 77 | 1.64 ~ | 1.58 |
| agent-stop-missing | 0.42 | 0.42 | 122 | 0.14 | 0.27 | 77 | 1.56 ~ | 1.58 |
| search-programs | 64.28 | 64.28 | 6617 | 0.17 | 1.37 | 1161 | 46.78 | 5.70 |
| programs-catalog | 12.00 | 12.00 | 8280 | 0.14 | 0.41 | 907 | 28.99 | 9.13 |
| programs-catalog-category | 25.25 | 25.25 | 5356 | 0.14 | 0.44 | 581 | 57.12 | 9.22 |
| programs-describe | 21.61 | 21.61 | 2802 | 0.14 | 0.40 | 1162 | 54.03 | 2.41 |
| programs-describe-skill | 21.87 | 21.87 | 10096 | 0.14 | 0.65 | 1163 | 33.49 | 8.68 |
| programs-run | 60.54 | 60.54 | 304 | 0.22 | 16.48 | 52 | 3.67 | 5.85 |
| programs-3d-list | 11.78 | 11.78 | 981 | 0.13 | 0.42 | 438 | 27.73 | 2.24 |
| programs-ai-list | 11.71 | 11.71 | 808 | 0.13 | 0.39 | 313 | 30.19 | 2.58 |
| programs-audio-list | 11.60 | 11.60 | 1385 | 0.14 | 0.47 | 685 | 24.94 | 2.02 |
| programs-code-list | 11.73 | 11.73 | 5239 | 0.14 | 0.54 | 1162 | 21.84 | 4.51 |
| programs-own-list | 11.66 | 11.66 | 7927 | 0.13 | 0.46 | 1161 | 25.62 | 6.83 |
| programs-data-list | 11.58 | 11.58 | 2742 | 0.13 | 0.45 | 1161 | 25.90 | 2.36 |
| programs-devops-list | 11.70 | 11.70 | 2246 | 0.13 | 0.43 | 1160 | 27.15 | 1.94 |
| programs-diagnostics-list | 11.57 | 11.57 | 1284 | 0.13 | 0.38 | 599 | 30.37 | 2.14 |
| programs-documents-list | 11.58 | 11.58 | 2093 | 0.13 | 0.42 | 947 | 27.63 | 2.21 |
| programs-graphics-list | 11.87 | 11.87 | 1878 | 0.13 | 0.41 | 915 | 28.87 | 2.05 |
| programs-images-list | 11.70 | 11.70 | 1235 | 0.12 | 0.37 | 563 | 31.62 | 2.19 |
| programs-mobile-list | 11.99 | 11.99 | 9376 | 0.12 | 0.46 | 1162 | 25.95 | 8.07 |
| programs-security-list | 11.79 | 11.79 | 1074 | 0.13 | 0.38 | 481 | 30.71 | 2.23 |
| programs-tests-list | 11.67 | 11.67 | 1331 | 0.12 | 0.37 | 594 | 31.90 | 2.24 |
| programs-video-list | 11.73 | 11.73 | 1212 | 0.14 | 0.39 | 581 | 30.40 | 2.09 |
| programs-web-list | 11.67 | 11.67 | 1354 | 0.14 | 0.39 | 566 | 29.78 | 2.39 |
| vm-catalog | 2.46 | 2.46 | 2150 | 0.13 | 0.34 | 732 | 7.28 | 2.94 |
| vm-catalog-occupancy | 2.50 | 18.06 | 4206 | 0.17 | 2.00 | 789 | 9.05 | 5.33 |
| vm-linux-info | 2.51 | 2.51 | 10221 | 0.14 | 0.52 | 876 | 4.82 | 11.67 |
| vm-linux-status | 4.00 | 4.00 | 508 | 0.15 | 1.77 | 97 | 2.26 | 5.24 |
| vm-windows-info | 2.42 | 2.42 | 10223 | 0.14 | 0.49 | 839 | 4.95 | 12.19 |
| vm-windows-status | 3.87 | 3.87 | 512 | 0.16 | 1.92 | 97 | 2.02 | 5.28 |
| vm-android-info | 2.60 | 2.60 | 10223 | 0.14 | 0.47 | 733 | 5.52 | 13.95 |
| vm-android-status | 4.29 | 4.29 | 512 | 0.18 | 2.13 | 97 | 2.01 | 5.28 |
| vm-designstudio-info | 2.54 | 2.54 | 10229 | 0.14 | 0.78 | 1162 | 3.27 | 8.80 |
| vm-designstudio-status | 3.86 | 3.86 | 524 | 0.16 | 1.89 | 97 | 2.05 | 5.40 |
| powershell-once | 145.32 | 145.32 | 55 | 0.24 | 31.97 | 24 | 4.55 | 2.29 |
| fetch-cached | 2.53 | 2.53 | 1726 | 0.20 | 0.82 | 446 | 3.06 | 3.87 |
| fetch-local | 2.52 | 2.52 | 1726 | 0.17 | 1.04 | 446 | 2.43 | 3.87 |
| search-web | 2.10 | 2.10 | 818 | 0.14 | 0.35 | 780 | 5.97 | 1.05 |
| search-web-fresh | 2.40 | 2.40 | 788 | 0.15 | 0.98 | 780 | 2.46 | 1.01 |
| vm-linux-start | 3.17 | 3.17 | 131 | 0.14 | 1.04 | 120 | 3.04 | 1.09 |
| vm-linux-exec | 2.73 | 2.73 | 55 | 0.14 | 0.97 | 23 | 2.80 | 2.39 |
| vm-linux-upload | 2.88 | 2.88 | 163 | 0.14 | 1.55 | 171 | 1.85 | 0.95 |
| vm-linux-get | 3.72 | 3.72 | 173 | 0.15 | 2.15 | 163 | 1.73 | 1.06 |
| vm-linux-stop | 2.88 | 2.88 | 89 | 0.14 | 2.73 | 268 | 1.06 | 0.33 |
| vm-windows-start | 3.08 | 3.08 | 133 | 0.13 | 1.03 | 124 | 2.98 | 1.07 |
| vm-windows-exec | 2.72 | 2.72 | 55 | 0.15 | 1.00 | 23 | 2.72 | 2.39 |
| vm-windows-upload | 2.82 | 2.82 | 163 | 0.14 | 1.55 | 171 | 1.82 | 0.95 |
| vm-windows-get | 3.87 | 3.87 | 175 | 0.16 | 2.25 | 165 | 1.72 | 1.06 |
| vm-windows-stop | 2.90 | 2.90 | 89 | 0.14 | 2.79 | 274 | 1.04 | 0.33 |
| vm-windows-screenshot | 4.06 | 4.06 | 1771 | 0.15 | 2.12 | 146 | 1.91 | 12.13 |
| vm-windows-input | 2.65 | 2.65 | 95 | 0.16 | 1.04 | 18 | 2.55 | 5.28 |
| vm-android-start | 3.09 | 3.09 | 133 | 0.13 | 1.04 | 125 | 2.98 | 1.06 |
| vm-android-exec | 2.69 | 2.69 | 55 | 0.15 | 1.06 | 24 | 2.55 | 2.29 |
| vm-android-upload | 2.72 | 2.72 | 163 | 0.15 | 1.53 | 173 | 1.78 | 0.94 |
| vm-android-get | 3.75 | 3.75 | 175 | 0.16 | 2.20 | 166 | 1.70 | 1.05 |
| vm-android-stop | 2.81 | 2.81 | 89 | 0.14 | 1.53 | 235 | 1.83 | 0.38 |
| vm-android-screenshot | 4.08 | 4.08 | 1771 | 0.15 | 2.12 | 146 | 1.93 | 12.13 |
| vm-android-input | 3.51 | 3.51 | 162 | 0.17 | 2.06 | 18 | 1.71 | 9.00 |
| vm-designstudio-start | 2.98 | 2.98 | 139 | 0.14 | 1.09 | 137 | 2.73 | 1.01 |
| vm-designstudio-exec | 2.66 | 2.66 | 55 | 0.14 | 0.99 | 24 | 2.68 | 2.29 |
| vm-designstudio-upload | 2.74 | 2.74 | 163 | 0.16 | 1.54 | 173 | 1.78 | 0.94 |
| vm-designstudio-get | 3.82 | 3.82 | 180 | 0.15 | 2.23 | 171 | 1.71 | 1.05 |
| vm-designstudio-stop | 2.86 | 2.86 | 89 | 0.15 | 2.64 | 288 | 1.08 | 0.31 |
| vm-designstudio-screenshot | 4.04 | 4.04 | 1781 | 0.14 | 2.05 | 151 | 1.97 | 11.79 |
| vm-designstudio-input | 2.64 | 2.64 | 95 | 0.16 | 1.08 | 18 | 2.45 | 5.28 |
| vm-android-install | 2.74 | 2.74 | 164 | 0.14 | 1.02 | 123 | 2.69 | 1.33 |
| vm-android-run | 2.70 | 2.70 | 90 | 0.15 | 1.59 | 49 | 1.69 | 1.84 |
| vm-android-ui | 3.74 | 3.74 | 1263 | 0.14 | 1.95 | 430 | 1.92 | 2.94 |
| vm-android-logcat | 3.67 | 3.67 | 1969 | 0.15 | 2.10 | 1163 | 1.75 | 1.69 |
| vm-designstudio-sheet | 3.83 | 3.83 | 201 | 0.14 | 2.02 | 105 | 1.89 | 1.91 |
| vm-designstudio-render | 3.64 | 3.64 | 147 | 0.14 | 1.92 | 56 | 1.90 | 2.63 |
| vm-designstudio-preview | 3.84 | 3.84 | 177 | 0.14 | 2.02 | 96 | 1.90 | 1.84 |
| vm-designstudio-profile | 2.69 | 2.69 | 76 | 0.14 | 2.57 | 85 | 1.05 | 0.89 |
| vm-linux-upload-repeat | 2.75 | 2.75 | 163 | 0.14 | 0.88 | 45 | 3.13 | 3.62 |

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
| search-file-glob | natywne | SearchFile | zmierzono 7× | 0 | 0 | 0 | 1258 | — |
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
