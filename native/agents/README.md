<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
# Agenci w tle (`native/agents`)

Pięć narzędzi zgodnych z MCP `agents`: `AgentStart`, `AgentResult`, `AgentSend`, `AgentStop`, `AgentList`. Agent w tle jest osobnym procesem Danaco Code CLI; nie widzi rozmowy zlecającego. Jedna tura agenta to jeden proces Code CLI prowadzony przez `context.spawn` w zadaniu `work-N` wywołania, które ją rozpoczęło. Pierwsza tura startuje z `--session-id`, każda kolejna z `--resume`, więc agent zachowuje kontekst.

## Narzędzia

| Narzędzie | Skutek | Wynik w kontekście |
|---|---|---|
| `AgentStart` | uruchamia agenta; zadanie `work-N` trwa do końca pierwszej tury | raport tury: `#3 finished wykonawca model 4m 12 tur 0.42$`, podsumowanie, `zmiany:`, `testy:`, `pytania:`, `worktree:`, `pełny wynik:` |
| `AgentSend` | wznawia agenta wiadomością albo ustawia ją w kolejce za bieżącą turą; `interrupt` przerywa bieżący krok | raport tury będącej odpowiedzią agenta, z notą sposobu doręczenia |
| `AgentStop` | kończy bieżącą turę, unieważnia wiadomości w kolejce | wiersz stanu na agenta, `poza rewizją: N plików (…)`, punkt kontrolny |
| `AgentResult` | ponowny odczyt: raport, jedna sekcja, pełny tekst, zestawienie zmian | jak wyżej albo wybrana część |
| `AgentList` | wykaz agentów sesji | wiersz na agenta, wiersz zwiniętych, ostrzeżenie o zakresach, wiersz sum |

Stany agenta: `working`, `finished`, `failed`, `stopped`. Filtr `state` narzędzia `AgentList` przyjmuje także wartości MCP `starting` (jak `working`), `ready` (jak `finished`) i `error` (jak `failed`).

Wskazanie agenta: `number` albo `work_id` (identyfikator zadania z potwierdzenia `AgentStart` lub `AgentSend`, przydatny przed końcem pierwszej tury, gdy numer nie jest jeszcze znany); `numbers` i `all` dla wielu agentów.

## Ulepszenia względem MCP

| Obszar | MCP | Natywnie |
|---|---|---|
| koniec tury | zdarzenie `[danaco-agent] #N`, potem wywołanie `AgentResult` | wynik tury jest wynikiem `AgentStart` albo `AgentSend`; zero dodatkowych wywołań |
| oczekiwanie | `wait_s` w `AgentResult` i `AgentList` | brak; schemat odrzuca `wait_s` |
| wynik | 40 wierszy i 4000 znaków tekstu | raport strukturalny do kilku wierszy; `section` czyta jedną część, `full` cały tekst |
| odpowiedź na wiadomość | osobny odczyt | doręczana jako wynik `AgentSend` |
| wiele agentów | jedno wywołanie na agenta | `numbers` w `AgentSend` i `AgentStop`, `all` w `AgentStop` |
| korekta w trakcie pracy | wiadomość przy najbliższym kroku | `interrupt=true` przerywa krok i doręcza korektę od razu; bez niego wiadomość idzie zaraz po turze |
| wyciszenie doręczenia | `notify` steruje powiadomieniem dziennika | `notify` steruje zdarzeniem `result` (`finish`, `error`, `none`); wynik zawsze w pliku sesji |
| wartości roli | z pliku konta | wbudowane typ i worktree, pozostałe pola ze zmiennej Operatora `ROLE_<ROLA>` |
| równoległość | wspólna z innymi narzędziami serwera | osobna pula `agent` rdzenia: tury agentów nie zajmują limitu wspólnego pozostałych narzędzi |
| wynik w schemacie | brak | `result_schema`: kontrola wyniku, naruszenia jako błąd, wartość zgodna w `data.structured` |
| zadania sesji | brak | `tasks`: przypisanie i status przez usługę `tasks` |
| zakres zapisu | kontrola przy starcie | kontrola przy starcie i przy wznowieniu; odmowa `scope_conflict` z numerem agenta; kolumna `zapis=` i ostrzeżenie w wykazie |
| budżet | limit agenta | limit agenta i budżet sesji Operatora; przekroczenie zatrzymuje turę i doręcza wynik częściowy; wykaz podaje sumę i resztę |
| zatrzymanie | stan agenta | stan, pliki poza rewizją, punkt kontrolny przez usługę `git` |
| zmiany agenta | brak | `diff=true`: `git diff --stat` względem rewizji wyjściowej i pliki poza rewizją |
| worktree | osobne drzewo | drzewo w katalogu sesji, gałąź `agent/<sesja>-N`, ścieżka i gałąź w każdym raporcie |
| wykaz | pełny za każdym razem | agenci zakończeni bez zmian od poprzedniego wykazu zwinięci do jednego wiersza |

Wiadomość bez `interrupt` trafia do pracującego agenta po zakończeniu bieżącej tury. Code CLI obsługuje wiersz użytkownika wejścia strumieniowego tak samo (tura w kolejce za bieżącą; przerwanie daje wyłącznie priorytet `now`), więc chwila doręczenia jest zgodna z MCP; uzasadnienie w `PROGRAM.md`.

## Doręczenie, kolejka i limity

- `notify` narzędzia `AgentStart`: `finish` (domyślnie) doręcza wynik każdej tury, `error` tylko wynik błędny, `none` żadnego. Wynik wyciszony jest w `$DANACO_SESSION/native/results/work-N.txt`, w `agent-N/result.txt` i w `AgentResult`; rekord zadania ma `delivered: false`. Wyciszenie obowiązuje od chwili uruchomienia agenta: odmowa uruchomienia (błędne zadanie, limit, kolizja zakresu) jest doręczana zawsze.
- `AgentStart` i `AgentSend` należą do puli równoległości `agent` rdzenia. Limit puli ustawia Operator zmienną `DANACO_TOOLS_CORE_WORK_POOL_LIMIT_AGENT` (domyślnie 16); limit pracujących agentów sesji to nadal `MAX_PARALLEL`.
- `AgentStop`, `AgentResult` i `AgentList` są sterujące: startują od razu, także przy zajętych limitach.
- Przekroczenie budżetu zatrzymuje samą turę agenta; zadanie narzędzia, które uruchomiło agenta przez usługę `agents` (`AgentWorkflow`, `TaskDispatch`, `AgentReview`), trwa dalej.

## Układ wyniku agenta

Zadanie przekazane agentowi jest poprzedzone zasadami typu, katalogiem roboczym, zakresem zapisu i wymaganiem sekcji `PODSUMOWANIE:`, `ZMIANY:`, `TESTY:`, `PYTANIA:`. Wynik bez nagłówków jest w całości podsumowaniem. Przy `result_schema` agent kończy odpowiedź blokiem JSON w ogrodzeniu.

## Pliki w katalogu sesji

```
$DANACO_SESSION/native/agents/
├─ agent-N/record.json      wpis agenta
├─ agent-N/result.txt       pełny wynik ostatniej tury
├─ agent-N/steps.log        kroki agenta (numer i opis)
├─ agent-N/messages.jsonl   zadanie i wiadomości
├─ agent-N/worktree/        drzewo git agenta (parametr worktree)
└─ list-seen.json           stan poprzedniego wykazu
```

Pełny strumień zdarzeń Code CLI zapisuje rdzeń w `$DANACO_SESSION/native/work/work-N.<k>.stdout`.

## Usługi

Udostępniana (`agentsService` z `index.ts`, nazwa `agents`): `list(context)`, `get(context, number)`, `cost(context)`, `start(context, input)`, `stop(context, number, reason)`, `result(context, number)`, `workspace(context, number)`, `subscribe(context, odbiorca)` — `start` zwraca numer agenta i obietnicę końca pierwszej tury w zadaniu wywołującego; `subscribe` zgłasza każdy zapis wpisu agenta sesji tego kontekstu (stan, krok, koszt) i zwraca funkcję wyrejestrowania. Odbiorcy są prowadzeni osobno dla każdego katalogu sesji, więc sesje jednego procesu ich nie dzielą; zmiany zapisane przez inny proces tej samej sesji nie są zgłaszane. Moduły podkatalogów `orchestration` i `review` importują te same funkcje bezpośrednio.

Używane, obie opcjonalne (brak daje jednowierszową notę w wyniku):

| Nazwa | Interfejs (`common.ts`) | Zastosowanie |
|---|---|---|
| `tasks` | `TasksService.update({ taskId, owner, status })` | parametr `tasks` narzędzia `AgentStart` |
| `git` | `GitService.checkpoint({ directory, label })` zwraca `{ id }` | punkt kontrolny w `AgentStop` |

## Zmienne Operatora (`DANACO_TOOLS_AGENTS_<NAZWA>`)

| Zmienna | Znaczenie | Domyślnie |
|---|---|---|
| `MAX_PARALLEL` | najwyższa liczba pracujących agentów sesji | 5 |
| `TOTAL_LIMIT` | najwyższa liczba agentów sesji | 1000 |
| `BUDGET_USD_TOTAL` | budżet wszystkich agentów sesji; 0 wyłącza | 0 |
| `MAX_TURNS` | górna granica parametru `max_turns` | 1000 |
| `MAX_BUDGET_USD` | górna granica parametru `budget_usd` | 1000 |
| `TASK_MIN_CHARS` | najmniejsza długość zadania `task` w znakach | 20 |
| `TASK_MAX_CHARS` | największa długość zadania `task` w znakach | 100000 |
| `MESSAGE_MAX_CHARS` | największa długość wiadomości `text` narzędzia `AgentSend` w znakach | 50000 |
| `SUMMARY_CHARS` | długość podsumowania wyniku agenta w znakach | 600 |
| `GOAL_LIMIT` | długość celu agenta w znakach | 120 |
| `STEP_LIMIT` | długość opisu kroku agenta w znakach | 160 |
| `WORK_TIME_S` | najdłuższy czas jednej tury | 14400 |
| `CLI_COMMAND` | program Code CLI uruchamiany jako agent | `danaco-code` |
| `CLI_ARGS` | argumenty stałe programu Code CLI (lista albo tablica JSON) | `-p --output-format stream-json --verbose` |
| `CLI_MODEL_FLAG` | flaga modelu; pusta wartość pomija flagę | `--model` |
| `CLI_TURNS_FLAG` | flaga limitu tur; pusta wartość pomija flagę | `--max-turns` |
| `CLI_EFFORT_FLAG` | flaga wysiłku; pusta wartość pomija flagę | `--effort` |
| `CLI_BUDGET_FLAG` | flaga budżetu pozostałego na to uruchomienie; pusta wartość pomija flagę | `--max-budget-usd` |
| `NOTIFY` | wartość domyślna parametru `notify`: `finish`, `error` albo `none` | `finish` |
| `ROLE_RESEARCHER` | wartości domyślne roli `researcher` jako obiekt JSON z polami `type`, `worktree`, `model`, `effort`, `max_turns`, `budget_usd`, `write_scope`; pola błędnego typu i błędny JSON są pomijane | wbudowane `type` i `worktree` roli |
| `ROLE_EXECUTOR` | wartości domyślne roli `executor` jako obiekt JSON z polami `type`, `worktree`, `model`, `effort`, `max_turns`, `budget_usd`, `write_scope`; pola błędnego typu i błędny JSON są pomijane | wbudowane `type` i `worktree` roli |
| `ROLE_CONTROLLER` | wartości domyślne roli `controller` jako obiekt JSON z polami `type`, `worktree`, `model`, `effort`, `max_turns`, `budget_usd`, `write_scope`; pola błędnego typu i błędny JSON są pomijane | wbudowane `type` i `worktree` roli |
| `ROLE_DEBUGGER` | wartości domyślne roli `debugger` jako obiekt JSON z polami `type`, `worktree`, `model`, `effort`, `max_turns`, `budget_usd`, `write_scope`; pola błędnego typu i błędny JSON są pomijane | wbudowane `type` i `worktree` roli |
| `MODELS` | dozwolone modele agentów | brak |
| `DEFAULT_MODEL` | model domyślny agenta | brak |
| `DEFAULT_TYPE` | typ domyślny agenta | `ogolny` |
| `PASS_ENV` | nazwy zmiennych przekazywanych procesowi agenta mimo filtra poświadczeń rdzenia | brak |

Proces agenta dostaje zmienne `DANACO_SUBAGENT=1`, `DANACO_SUBAGENT_NUMBER`, `DANACO_WRITE_SCOPE` (lista JSON katalogów zapisu, tylko przy niepustym zakresie; czyta ją hook zakresu zapisu Code CLI), `DANACO_TOOLS_AGENTS_NUMBER` (dla `AgentHandback`) oraz `DANACO_AGENT_NUMBER`, `DANACO_AGENT_TYPE`, `DANACO_AGENT_WRITE_SCOPE`. Wywołanie `AgentStart` w procesie z `DANACO_SUBAGENT=1` jest odrzucane.

## Testy

`cd native && bun test agents/tests` (mock Code CLI w `tests/fixtures/fake-cli.ts`, katalog sesji w `$TMPDIR`), pokrycie: `bun test agents/tests --coverage`. Pule, wyciszenie, wartości ról, zmienne procesu agenta, budżet tury i rozdzielenie odbiorców między sesjami sprawdza `tests/closure.test.ts`.
