<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
# Pomiar narzędzi: MCP a natywne (`native/bench`)

Narzędzie pomiarowe uruchamia to samo zadanie przez narzędzie serwera MCP i przez narzędzie natywne, mierzy czas do zwrotu sterowania, czas do doręczenia wyniku i liczbę znaków trafiających do kontekstu, a wynik zapisuje jako raport Markdown i JSON. Katalog nie zawiera narzędzi rejestru (brak `index.ts`, `PROGRAM.md` i `LICENSE`); obowiązuje go licencja `/danaco-nexus/danaco-projects/danaco-code-mcp/native/LICENSE`.

## Uruchomienie

```bash
cd /danaco-nexus/danaco-projects/danaco-code-mcp/native
. /etc/profile.d/51-danaco-cache.sh
bun bench/run.ts                                   # scenarios.json, obie strony, raport w bench/reports/
bun bench/run.ts --only read-head,git-status       # wybrane scenariusze
bun bench/run.ts --side mcp --repeat 10            # sama strona MCP, 10 pomiarów
bun bench/run.ts --out docs                        # raport do rewizji: native/docs/benchmark.md i benchmark.json (nadpisuje poprzedni)
bun bench/run.ts --scenarios bench/scenarios.sample.json --native-module core/tests/sample-tool.ts   # narzędzie wzorcowe rdzenia
bun test bench                                     # testy narzędzia pomiarowego
```

| Opcja | Znaczenie | Domyślnie |
|---|---|---|
| `--scenarios <plik>` | plik scenariuszy JSON | `/danaco-nexus/danaco-projects/danaco-code-mcp/native/bench/scenarios.json` |
| `--only <id,id>` | tylko wskazane scenariusze | wszystkie |
| `--side both\|mcp\|native` | mierzone strony | `both` |
| `--repeat <n>` | liczba pomiarów scenariusza | z pliku scenariuszy (5) |
| `--warmup <n>` | wywołania rozgrzewające, pomijane w wyniku | z pliku scenariuszy (1) |
| `--timeout-ms <n>` | limit jednego wywołania | 30000 |
| `--native-module <plik>` | moduł z definicjami narzędzi natywnych | `/danaco-nexus/danaco-projects/danaco-code-mcp/native/index.ts` |
| `--mcp-command <polecenie>` | polecenie serwera MCP na stdio | `python3 /danaco-nexus/danaco-projects/danaco-code-mcp/build/danaco_mcp.py` |
| `--out <katalog>` | katalog raportu (`benchmark.md`, `benchmark.json`) | `/danaco-nexus/danaco-projects/danaco-code-mcp/native/bench/reports` (poza kontrolą wersji) |
| `--keep` | zachowuje dane próbne i katalogi sesji pomiaru | usuwane po pomiarze |
| `--samples` | zapisuje w `benchmark.json` pojedyncze pomiary każdego scenariusza | zapis median, minimów i maksimów |

Kody wyjścia: 0 — wykonano co najmniej jeden pomiar, 1 — żaden scenariusz nie został zmierzony, 2 — błędne użycie albo błędny plik scenariuszy.

## Co jest mierzone

| Wielkość | Strona MCP | Strona natywna |
|---|---|---|
| Zwrot sterowania (`returnMs`) | czas od wysłania `tools/call` do odpowiedzi JSON-RPC — przez ten czas model jest wstrzymany | czas wykonania `Executor.submit` do zwrotu potwierdzenia `work-N` |
| Doręczenie wyniku (`deliveryMs`) | równe zwrotowi sterowania; dla zadania przeniesionego w tło (`JOB job-N`, `BG job-N`) czas do chwili, w której `Jobs` z `action=output` przestaje zgłaszać stan `RUN` (odpytywanie co 50 ms) | czas od `submit` do zdarzenia `result` w kanale doręczeń |
| Znaki w kontekście (`chars`) | suma długości bloków `content` odpowiedzi (tekst oraz bloki odnośników w postaci JSON), łącznie z odpowiedziami odpytywania | długość potwierdzenia i długość `event.text` (po ucięciu do limitu znaków) |
| Treść (`textChars`) | długość samych bloków tekstowych | długość `event.text` |
| Pełny wynik (`fullChars`) | niedostępne | `event.chars` — rozmiar pliku `$DANACO_SESSION/native/results/work-N.txt` |
| Wywołania dodatkowe (`extraCalls`) | liczba wywołań `Jobs` potrzebnych do odebrania wyniku zadania w tle oraz kroków `follow` | liczba kroków `follow` |
| Wywołania klienta maszyn (`clientCalls`) | liczba uruchomień zamiennika klienta maszyn w pomiarze, bez kroków `setup` | to samo |

Raport zawiera tabelę według narzędzia (średnie median scenariuszy narzędzia, ilorazy jako średnie geometryczne ilorazów scenariuszy), wykaz narzędzi poniżej dwukrotnego przyspieszenia z przyczyną z pola `remarks` (z osobnym wierszem narzędzi wolniejszych od MCP), wykaz narzędzi z wynikiem dłuższym niż w MCP z przyczyną z pola `output_remarks`, wykaz narzędzi niezmierzonych oraz tabelę według scenariusza. Raport podaje medianę, minimum i maksimum z pomiarów scenariusza oraz dwa ilorazy: „Przyspieszenie” (czas doręczenia MCP do natywnego) i „Oszczędność znaków” (znaki MCP do natywnych). Wartość powyżej 1 oznacza przewagę narzędzia natywnego. Znak `~` przy przyspieszeniu oznacza iloraz orientacyjny: mediany obu stron są poniżej 1 ms, więc rozrzut pomiaru jest porównywalny z różnicą stron. Odpytywanie po stronie MCP jest gęstsze niż rytm pracy agenta, więc zmierzony czas doręczenia MCP jest dolnym oszacowaniem.

## Scenariusze

Scenariusz opisuje jedno zadanie dla obu stron. Plik JSON:

```json
{
  "version": 1,
  "defaults": { "repeat": 5, "warmup": 1 },
  "scenarios": [
    {
      "id": "read-head",
      "title": "Read: pierwsze 40 wierszy pliku tekstowego",
      "repeat": 5,
      "mcp": { "tool": "Read", "arguments": { "file_path": "{text}", "limit": 40 } },
      "native": { "tool": "Read", "arguments": { "file_path": "{text}", "limit": 40 } }
    }
  ]
}
```

- `id`: małe litery, cyfry i myślnik, unikalne w pliku; `title` i `repeat` są opcjonalne.
- `mcp`, `native`: nazwa narzędzia i argumenty; scenariusz ma co najmniej jedną stronę. Strona pominięta trafia do raportu jako „scenariusz nie definiuje tej strony”.
- Symbole zastępcze w napisach argumentów (także zagnieżdżonych):

| Symbol | Wartość |
|---|---|
| `{text}` | plik tekstowy 400 wierszy |
| `{tree}` | katalog z 10 podkatalogami po 20 plików `.ts`; co piąty plik zawiera `benchNeedle(` |
| `{repo}` | repozytorium git z jedną rewizją, plikiem zmienionym i plikiem nieśledzonym |
| `{fixture}` | katalog danych próbnych (`text`, `tree`, `repo`) |
| `{root}` | katalog główny repozytorium `danaco-code-mcp` |
| `{py}` | plik Python z funkcją i klasą (scenariusze `Lsp`) |
| `{notebook}` | notatnik Jupyter o trzech komórkach, tylko do odczytu |
| `{web}` | adres lokalnego serwera stron próbnych (`http://127.0.0.1:<port>`); strony `/page` i `/search?q=` |
| `{side}` | nazwa mierzonej strony: `mcp` albo `native` |
| `{n}` | numer wywołania scenariusza od 0 (łącznie z rozgrzewką); daje każdemu pomiarowi własny plik albo nazwę |
| `{last}` | identyfikator zadania w tle z ostatniego kroku (`job-N` po stronie MCP, `work-N` po stronie natywnej) |

Scenariusze zmieniające pliki korzystają z danych osobnych dla każdej strony i każdego numeru wywołania: `{fixture}/edit/{side}/f-{n}.ts`, `g-{n}.ts`, `nb-{n}.ipynb` (po 24 pliki) oraz repozytorium `{fixture}/repo-{side}`. Scenariusze maszyn korzystają z `{fixture}/vm/app.apk`, `{fixture}/vm/project` oraz katalogów wyników `{fixture}/vm/{side}`.

Strona scenariusza przyjmuje pola dodatkowe:

| Pole | Znaczenie |
|---|---|
| `setup` | kroki `{tool, arguments}` wykonywane przed każdym pomiarem i nieliczone (odczyt pliku przed `Edit`, utworzenie zadania do usunięcia); błąd kroku przerywa pomiar i trafia do licznika błędów |
| `follow` | kroki wykonywane po wywołaniu głównym i liczone łącznie z nim: czasy doręczenia i znaki są sumowane, a każdy krok zwiększa „Wywołania dodatkowe” (operacja wymagająca kilku wywołań) |
| `capture` | `{name, pattern}` w kroku albo w wywołaniu głównym: pierwsza grupa wyrażenia dopasowanego do wyniku staje się symbolem `{name}` dalszych kroków |
| `detach` | krok `setup` nie czeka na wynik zadania w tle, dalsze kroki działają na zadaniu jeszcze pracującym |
| `awaitStatus` | strona natywna dolicza do pomiaru pierwsze zdarzenie stanu zadania (trafienie subskrypcji `Monitor`): czas doręczenia liczy się do tego zdarzenia, a jego treść do znaków; strona MCP pomija pole |

Pola najwyższego poziomu pliku: `remarks` (zapis narzędzie natywne → przyczyna wyniku poniżej dwukrotnego przyspieszenia), `output_remarks` (zapis narzędzie natywne → przyczyna wyniku dłuższego niż w MCP) i `unmeasured` (lista `{tools, reason}` narzędzi bez pomiaru). Wszystkie trafiają do raportu; test `tests/steps.test.ts` sprawdza, że każde z 98 narzędzi mających odpowiednik MCP jest mierzone albo wymienione w `unmeasured`.

Dane próbne powstają przy każdym uruchomieniu w `$TMPDIR/danaco-bench-*` razem z osobnymi katalogami sesji obu stron (`mcp-session`, `native-session`) i osobnymi katalogami tymczasowymi (`mcp-tmp`, `native-tmp`, przekazywanymi stronom jako `TMPDIR`); katalog sesji bieżącej pracy nie jest używany. Obie strony dostają stały identyfikator sesji Code CLI pomiaru, więc nie widzą agentów ani maszyn sesji uruchamiającej.

## Pomiar bez sieci, maszyn i modelu

| Zakres | Sposób | Plik |
|---|---|---|
| narzędzia `Vm*` (42 narzędzia pul i `VmCatalog`) | strona MCP uruchamia polecenie `danaco-vm` z `PATH`: pomiar dopisuje na początku `PATH` katalog z zamiennikiem klienta (`mcp-bin`) i ustawia `DANACO_TOOLS_VM_CLIENT=danaco-vm`; strona natywna dostaje interfejs `vm_backends` z backendami pomiaru obu form (`native-bin`), które odpowiadają z tych samych plików i dopisują każde wykonanie do `calls.log`; odpowiedzi mają stałą treść w układzie klienta: stan puli i wykaz pul jako JSON, dziennik startu, wykaz plików katalogu pracy, plik `wynik.txt` przy pobraniu, obraz PNG 320x240 przy zrzucie, drzewo interfejsu, dziennik urządzenia, stan arkusza, adres podglądu | `local.ts` (`writeVmClient`), `vm-backends.ts` (`benchVmBackends`) |
| `Fetch`, `SearchWeb` | serwer stron w osobnym procesie na `127.0.0.1` z portem przydzielonym przez system; obie strony dostają `DANACO_TOOLS_WEB_LOCAL_ALLOWED=1` i `DANACO_TOOLS_WEB_SEARCH_URL=<adres>/search` | `web-server.ts`, `local.ts` (`startWebServer`) |
| `AgentStart` | niemierzone: strona MCP uruchamia agenta wyłącznie przez launcher Code CLI z kontem modelu i nie przyjmuje zamiennika; przyczyna jest w polu `unmeasured` | `scenarios.json` |

Zamiennik klienta nie uruchamia maszyny, więc pomiar narzędzi `Vm*` obejmuje narzut narzędzia (złożenie polecenia klienta, obróbkę wyniku, stan sesji, kroki bezpieczeństwa) i liczbę znaków, a nie czas pracy maszyny. Każde uruchomienie zamiennika jest zapisywane w `calls.log` jego katalogu; raport podaje medianę uruchomień na pomiar („Wywołania klienta maszyn”), bo przy rzeczywistym kliencie to liczba uruchomień wyznacza czas. Maszyny rzeczywistej narzędzie pomiarowe nie uruchamia w żadnym trybie.

Pliki w repozytorium: `scenarios.json` (120 scenariuszy dla 97 z 98 narzędzi mających odpowiednik MCP) oraz `scenarios.sample.json` (narzędzie wzorcowe rdzenia `TestSample`, `TestSampleRead`). Autor programu dopisuje scenariusze swoich narzędzi do `scenarios.json`. Polecenia w scenariuszach `Bash` nie mogą zawierać poleceń czekających (`sleep`, `wait`), bo strona natywna je odrzuca.

## Odporność na brak narzędzia

| Sytuacja | Skutek w raporcie |
|---|---|
| serwer MCP się nie uruchamia albo nie odpowiada na `initialize` | strona MCP „niedostępna” z powodem; scenariusze mierzone po stronie natywnej |
| brak pliku rejestru natywnego, błąd importu, moduł bez definicji | strona natywna „niedostępna” z powodem; scenariusze mierzone po stronie MCP |
| narzędzia nie ma w `tools/list` albo w rejestrze | strona scenariusza „pominięto: brak narzędzia X” |
| scenariusz używa `{repo}`, a `git` jest niedostępny | „brak danych próbnych: repo” |
| wywołanie kończy się wyjątkiem albo przekracza limit czasu | licznik błędów scenariusza, pozostałe pomiary trwają |
| wynik z `isError` | pomiar zachowany, licznik błędów zwiększony |

## Moduł narzędzi natywnych

Strona natywna importuje moduł wskazany przez `--native-module`. Gdy moduł eksportuje funkcję `createNative` (rejestr zbiorczy `native/index.ts`), pomiar używa złożonej przez nią sesji: wywołania idą tą samą drogą co w Code CLI, z interfejsami między programami. W pozostałych przypadkach rejestr powstaje z eksportów modułu. Rozpoznawane postaci: egzemplarz `ToolRegistry`, tablica definicji (`tools`), zapis `program → tablica definicji`, pojedyncze definicje. Opcjonalny eksport `services` (zapis nazwa → implementacja) jest przekazywany wykonawcy jako usługi `context.service`. Definicja naruszająca kontrolę nazw jest pomijana i wymieniona w kolumnie „Uwagi” raportu. Każde wywołanie przechodzi przez `Executor.submit` rdzenia, a wynik jest odbierany wyłącznie z kanału doręczeń.

## Pliki

| Plik | Zawartość |
|---|---|
| `run.ts` | wiersz poleceń |
| `bench.ts` | przebieg pomiaru (`runBench`) |
| `scenarios.ts` | odczyt i kontrola pliku scenariuszy, symbole zastępcze |
| `fixture.ts` | dane próbne i katalogi sesji pomiaru |
| `mcp-side.ts` | klient JSON-RPC serwera MCP na stdio i pomiar strony MCP |
| `native-side.ts` | rejestr z modułu, wykonawca w tle, kanał doręczeń z pomiarem czasu |
| `measure.ts` | powtórzenia, mediany, ilorazy |
| `report.ts` | raport Markdown i JSON; zapis bez ścieżek katalogu tymczasowego (`{tmp}`) |
| `local.ts` | zamiennik klienta maszyn i uruchomienie lokalnego serwera stron |
| `vm-backends.ts` | backendy pomiaru obu form maszyn strony natywnej (interfejs `vm_backends`) |
| `web-server.ts` | lokalny serwer stron próbnych i wyników wyszukiwania |
| `tests/bench.test.ts`, `tests/steps.test.ts`, `tests/local.test.ts`, `tests/fake-mcp-server.ts` | testy i zastępczy serwer MCP |
