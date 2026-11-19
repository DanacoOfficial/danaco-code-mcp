# Plugin agent — Agenci w tle

Agenci w tle jako osobne procesy Code CLI: uruchomienie, wiadomości, zatrzymanie, wykaz i odczyt wyników, drzewa agentów ze wspólnym budżetem, bariery na grupie agentów, zwrot wyniku w schemacie, przegląd zmian przez panel, scalanie pracy z worktree i agent debugowania z pełnym odczytem kodu. Jednego agenta prowadzą AgentStart, AgentSend, AgentStop, AgentResult i AgentList, wielu agentów AgentWorkflow i AgentWait, odbiór i kontrolę pracy AgentHandback, AgentReview i AgentMerge, a pełny odczyt kodu AgentDebug.

| | |
|---|---|
| **Nazwa** | `agent` |
| **Wersja** | 1.1.0 |
| **Zakres** | rodzina `Agent` |
| **Programy** | `agents` |
| **Licencja** | `LICENSE` |

## Dobór narzędzia

| Zadanie | Narzędzie |
|---|---|
| samodzielna praca jednego agenta opisana w całości w zadaniu | AgentStart |
| kilku agentów zależnych od siebie: wachlarz, potok kroków albo panel sędziów ze wspólnym budżetem | AgentWorkflow |
| błąd o nieznanej przyczynie wymagający odczytu całego zakresu kodu | AgentDebug |
| odpowiedź na pytanie agenta, korekta zadania albo kolejny etap tej samej pracy | AgentSend |
| ponowny odczyt wyniku, wybranej części raportu albo ostatnich kroków jednego agenta | AgentResult |
| wykaz agentów sesji z numerami, stanem, kosztem i pozostałym budżetem | AgentList |
| dalsza praca dopiero po zakończeniu wszystkich, dowolnego albo N z M agentów | AgentWait |
| wynik agenta jako obiekt JSON sprawdzany względem schematu | AgentHandback |
| niezależny przegląd zmiany panelem agentów tylko do odczytu | AgentReview |
| przeniesienie zmian z worktree agenta do drzewa głównego | AgentMerge |
| przerwanie pracy jednego, kilku albo wszystkich agentów | AgentStop |

## Zasady wspólne

1. Każde wywołanie działa w tle: potwierdzenie work-N wraca od razu, a wynik przychodzi zdarzeniem; żadne narzędzie nie ma parametru oczekiwania.
2. Do kontekstu trafia najwyżej 1000 znaków wyniku (parametr max_chars); pełny wynik leży w $DANACO_SESSION/native/results/work-N.txt.
3. Agent nie widzi rozmowy: zadanie musi zawierać cel, zakres, zakazy, ścieżki bezwzględne i oczekiwany wynik.
4. Wynik tury agenta przychodzi sam; AgentResult i AgentList nie służą do odpytywania w pętli.
5. Zmiany agenta w osobnym worktree trafiają do drzewa głównego dopiero przez AgentMerge (podgląd z planem, potem wykonanie cofane przez Undo).

## Narzędzia

| Narzędzie | Program | Polecenia | Opis krótki |
|---|---|---|---|
| `AgentDebug` | `agents` | `start`, `status`, `coverage`, `findings`, `stop`, `list` | Uruchamia agenta debugowania, który musi odczytać każdy wiersz każdego pliku zakresu jednego repozytorium, zanim zakończy pracę, szuka przyczyny błędu, może poprawiać odczytany kod i zwraca ustalenia z dowodami oraz edycje możliwe do cofnięcia. Użyj przy błędzie o nieznanej przyczynie, gdy wymagany jest pełny przegląd kodu z mierzonym pokryciem. Zadanie naprawcze o znanym miejscu zleca AgentStart. |
| `AgentHandback` | `agents` | `submit`, `expect`, `read`, `schema`, `list` | Przyjmuje od agenta w tle wynik jako obiekt JSON i sprawdza go względem schematu zarejestrowanego przez zlecającego, a przy niezgodności podaje wszystkie naruszenia naraz. Zlecający rejestruje nim schemat i odczytuje przyjęty wynik albo jedno jego pole. Użyj, gdy wynik agenta ma być przetwarzany jako dane, a nie czytany jako tekst z AgentResult. |
| `AgentList` | `agents` | — | Zwraca wykaz agentów w tle tej sesji: numer, stan, typ, czas, koszt, cel i zakres zapisu oraz sumę kosztu i pozostały budżet. Użyj po wznowieniu sesji, przed uruchomieniem kolejnego agenta albo gdy numer agenta jest nieznany. Wynik jednego agenta odczytuje AgentResult. |
| `AgentMerge` | `agents` | `preview`, `apply`, `diff` | Przenosi zmiany z worktree agenta do drzewa głównego w dwóch krokach: podgląd z kontrolą zakresu zapisu i konfliktów tworzy plan, a wykonanie planu zapisuje pliki jedną operacją cofaną przez Undo, bez rewizji scalającej. Użyj po zakończeniu agenta pracującego w osobnym worktree, najlepiej po AgentReview. Agent bez worktree zapisuje od razu w drzewie głównym i scalenia nie wymaga. |
| `AgentResult` | `agents` | — | Odczytuje ponownie stan i wynik jednego agenta w tle: raport zwięzły, wybraną część, pełny tekst, ostatnie kroki albo zestawienie zmian w jego katalogu. Użyj, gdy raport tury wymaga uzupełnienia albo trzeba sprawdzić, co robi pracujący agent. Wynik tury przychodzi sam, więc narzędzie nie służy do odpytywania, a wykaz wszystkich agentów daje AgentList. |
| `AgentReview` | `agents` | `start`, `combine`, `show`, `list` | Zleca niezależny przegląd zmiany panelowi agentów tylko do odczytu, osobno dla poprawności, bezpieczeństwa, pokrycia testami, nazewnictwa i dokumentacji, i zwraca jeden werdykt z oceną 0–100 oraz ważonymi ustaleniami. Przedmiotem jest drzewo robocze, rewizja, zmiany przygotowane do rewizji, wskazane pliki albo worktree agenta. Użyj przed rewizją lub przed AgentMerge, a szybką samokontrolę różnic bez agentów wykonuje GitReview. |
| `AgentSend` | `agents` | — | Przesyła wiadomość agentowi w tle i doręcza jego odpowiedź jako wynik: wznawia agenta zakończonego albo zatrzymanego z zachowaniem kontekstu, a pracującemu przekazuje korektę po bieżącej turze lub natychmiast z przerwaniem kroku. Użyj do decyzji, o którą agent pyta, korekty zadania albo kolejnego etapu tej samej pracy. Nową, niezależną pracę uruchamia AgentStart. |
| `AgentStart` | `agents` | — | Uruchamia agenta w tle jako osobny proces Code CLI, który nie widzi rozmowy, i po zakończeniu jego tury doręcza raport: stan, podsumowanie, zmiany, testy, pytania i koszt. Użyj do samodzielnej, dłuższej albo równoległej pracy, którą da się opisać w całości w zadaniu. Kilku agentów zależnych od siebie prowadzi AgentWorkflow, a krótki odczyt albo jedno polecenie wykonuj bezpośrednio. |
| `AgentStop` | `agents` | — | Zatrzymuje jednego, kilku albo wszystkich pracujących agentów w tle i zwraca ich stan, pliki zmienione poza rewizją oraz punkt kontrolny tych zmian. Użyj, gdy praca agenta jest zbędna, wykracza poza zadanie albo przekracza budżet. Zatrzymanego agenta wznawia AgentSend, a całe drzewo agentów zatrzymuje AgentWorkflow. |
| `AgentWait` | `agents` | `register`, `status`, `list`, `cancel` | Rejestruje barierę na zbiorze agentów w tle i kończy się od razu, a po spełnieniu warunku (wszyscy, dowolny albo N z M zakończonych) lub po upływie terminu doręcza jedno zdarzenie ze stanem agentów. Użyj, gdy dalsza praca ma ruszyć dopiero po wynikach kilku agentów uruchomionych osobno. Agentów jednego drzewa rozlicza AgentWorkflow, a bieżący stan bez bariery podaje AgentList. |
| `AgentWorkflow` | `agents` | `run`, `plan`, `resume`, `status`, `list`, `stop` | Uruchamia drzewo agentów w tle jednym wywołaniem: wachlarz równoległy, potok kroków z przekazaniem wyniku i panel sędziów z kworum, ze wspólnym budżetem, planem bez uruchamiania, wznowieniem i zatrzymaniem. Zwraca jedno rozliczenie wszystkich węzłów po zakończeniu całości. Użyj zamiast serii AgentStart, gdy agenci zależą od siebie albo mają dzielić limit równoległości i budżet. |

Każde narzędzie ma katalog `tools/<Narzędzie>/` z plikami `tool.json`, `schema.json` i `SKILL.md`.

## Zmienne środowiska

| Zmienna | Domyślnie | Znaczenie | Źródło |
|---|---|---|---|
| `DANACO_TOOLS_AGENTS_BUDGET_USD_TOTAL` | 0 | budżet wszystkich agentów sesji; 0 wyłącza | `agents/README.md` |
| `DANACO_TOOLS_AGENTS_CLI_ARGS` | -p --output-format stream-json --verbose | program Code CLI i jego argumenty stałe (lista albo tablica JSON) | `agents/README.md` |
| `DANACO_TOOLS_AGENTS_CLI_BUDGET_FLAG` | --max-budget-usd | flagi modelu, limitu tur, wysiłku i budżetu pozostałego na to uruchomienie; pusta wartość pomija flagę | `agents/README.md` |
| `DANACO_TOOLS_AGENTS_CLI_COMMAND` | danaco-code | program Code CLI i jego argumenty stałe (lista albo tablica JSON) | `agents/README.md` |
| `DANACO_TOOLS_AGENTS_CLI_EFFORT_FLAG` | --effort | flagi modelu, limitu tur, wysiłku i budżetu pozostałego na to uruchomienie; pusta wartość pomija flagę | `agents/README.md` |
| `DANACO_TOOLS_AGENTS_CLI_MODEL_FLAG` | --model | flagi modelu, limitu tur, wysiłku i budżetu pozostałego na to uruchomienie; pusta wartość pomija flagę | `agents/README.md` |
| `DANACO_TOOLS_AGENTS_CLI_TURNS_FLAG` | --max-turns | flagi modelu, limitu tur, wysiłku i budżetu pozostałego na to uruchomienie; pusta wartość pomija flagę | `agents/README.md` |
| `DANACO_TOOLS_AGENTS_DEBUG_CONTEXT_CHARS` | 600000 | rozmiar rozmowy, po którego przekroczeniu najstarsze kroki są zastępowane streszczeniem stanu (najmniej 2000) | `agents/debug/README.md` |
| `DANACO_TOOLS_AGENTS_DEBUG_MAX_PARALLEL` | 4 | najwyższa liczba równocześnie pracujących przebiegów sesji | `agents/debug/README.md` |
| `DANACO_TOOLS_AGENTS_DEBUG_PAGE_CHARS` | 200000 | najwyższa liczba znaków strony odczytu (najmniej 200) | `agents/debug/README.md` |
| `DANACO_TOOLS_AGENTS_DEBUG_PAGE_LINES` | 2000 | najwyższa liczba wierszy strony odczytu | `agents/debug/README.md` |
| `DANACO_TOOLS_AGENTS_DEBUG_STALL_NOTICE` | 10 | liczba odrzuconych prób zakończenia bez postępu między zdarzeniami `stall` | `agents/debug/README.md` |
| `DANACO_TOOLS_AGENTS_DEFAULT_MODEL` | brak | dozwolone modele, model i typ domyślny | `agents/README.md` |
| `DANACO_TOOLS_AGENTS_DEFAULT_TYPE` | ogolny | dozwolone modele, model i typ domyślny | `agents/README.md` |
| `DANACO_TOOLS_AGENTS_GOAL_LIMIT` | 120 | długość podsumowania, celu i opisu kroku | `agents/README.md` |
| `DANACO_TOOLS_AGENTS_HANDBACK_MAX_ATTEMPTS` | 5 | liczba prób zwrotu wyniku niezgodnego ze schematem | `agents/review/README.md` |
| `DANACO_TOOLS_AGENTS_HANDBACK_MAX_CHARS` | 200000 | najwyższy rozmiar wyniku w znakach JSON | `agents/review/README.md` |
| `DANACO_TOOLS_AGENTS_HANDBACK_REQUIRE_SCHEMA` | 0 | `1` odrzuca zwrot bez schematu | `agents/review/README.md` |
| `DANACO_TOOLS_AGENTS_MAX_BUDGET_USD` | 1000 | górne granice parametrów `max_turns` i `budget_usd` | `agents/README.md` |
| `DANACO_TOOLS_AGENTS_MAX_PARALLEL` | 5 | najwyższa liczba pracujących agentów sesji | `agents/README.md` |
| `DANACO_TOOLS_AGENTS_MAX_TURNS` | 1000 | górne granice parametrów `max_turns` i `budget_usd` | `agents/README.md` |
| `DANACO_TOOLS_AGENTS_MERGE_ALLOW_THEIRS` | 1 | `0` wyłącza `on_conflict=theirs` | `agents/review/README.md` |
| `DANACO_TOOLS_AGENTS_MERGE_MAX_FILES` | 500 | najwyższa liczba plików jednego scalenia | `agents/review/README.md` |
| `DANACO_TOOLS_AGENTS_MERGE_REQUIRE_SCOPE` | 0 | `1` odrzuca scalenie bez zakresu zapisu | `agents/review/README.md` |
| `DANACO_TOOLS_AGENTS_MESSAGE_MAX_CHARS` | 50000 | granice długości zadania i wiadomości | `agents/README.md` |
| `DANACO_TOOLS_AGENTS_MODELS` | brak | dozwolone modele, model i typ domyślny | `agents/README.md` |
| `DANACO_TOOLS_AGENTS_NOTIFY` | finish | wartość domyślna parametru `notify`: `finish`, `error` albo `none` | `agents/README.md` |
| `DANACO_TOOLS_AGENTS_NUMBER` | brak | numer bieżącego agenta w tle; ustawia `AgentStart` w procesie agenta | `agents/review/PROGRAM.md` |
| `DANACO_TOOLS_AGENTS_PASS_ENV` | brak | nazwy zmiennych przekazywanych procesowi agenta mimo filtra poświadczeń rdzenia | `agents/README.md` |
| `DANACO_TOOLS_AGENTS_REVIEW_BUDGET_USD` | 0 (bez limitu) | budżet przeglądu dzielony równo między recenzentów; `budget_usd` nie przekroczy udziału | `agents/review/README.md` |
| `DANACO_TOOLS_AGENTS_REVIEW_MAX_DIFF_CHARS` | 2000000 | najwyższy rozmiar materiału przeglądu | `agents/review/README.md` |
| `DANACO_TOOLS_AGENTS_REVIEW_MAX_PANEL` | 10 | najwyższa liczba recenzentów jednego przeglądu | `agents/review/README.md` |
| `DANACO_TOOLS_AGENTS_REVIEW_MODEL` | model konta | model recenzentów, gdy wywołanie nie podaje `model` | `agents/review/README.md` |
| `DANACO_TOOLS_AGENTS_ROLE_CONTROLLER` | wbudowane type i worktree roli | wartości domyślne roli jako obiekt JSON z polami `type`, `worktree`, `model`, `effort`, `max_turns`, `budget_usd`, `write_scope`; pola błędnego typu i błędny JSON są pomijane | `agents/README.md` |
| `DANACO_TOOLS_AGENTS_ROLE_DEBUGGER` | wbudowane type i worktree roli | wartości domyślne roli jako obiekt JSON z polami `type`, `worktree`, `model`, `effort`, `max_turns`, `budget_usd`, `write_scope`; pola błędnego typu i błędny JSON są pomijane | `agents/README.md` |
| `DANACO_TOOLS_AGENTS_ROLE_EXECUTOR` | wbudowane type i worktree roli | wartości domyślne roli jako obiekt JSON z polami `type`, `worktree`, `model`, `effort`, `max_turns`, `budget_usd`, `write_scope`; pola błędnego typu i błędny JSON są pomijane | `agents/README.md` |
| `DANACO_TOOLS_AGENTS_ROLE_RESEARCHER` | wbudowane type i worktree roli | wartości domyślne roli jako obiekt JSON z polami `type`, `worktree`, `model`, `effort`, `max_turns`, `budget_usd`, `write_scope`; pola błędnego typu i błędny JSON są pomijane | `agents/README.md` |
| `DANACO_TOOLS_AGENTS_STEP_LIMIT` | 160 | długość podsumowania, celu i opisu kroku | `agents/README.md` |
| `DANACO_TOOLS_AGENTS_SUMMARY_CHARS` | 600 | długość podsumowania, celu i opisu kroku | `agents/README.md` |
| `DANACO_TOOLS_AGENTS_TASK_MAX_CHARS` | 100000 | granice długości zadania i wiadomości | `agents/README.md` |
| `DANACO_TOOLS_AGENTS_TASK_MIN_CHARS` | 20 | granice długości zadania i wiadomości | `agents/README.md` |
| `DANACO_TOOLS_AGENTS_TOTAL_LIMIT` | 1000 | najwyższa liczba agentów sesji | `agents/README.md` |
| `DANACO_TOOLS_AGENTS_WAIT_DEADLINE_MAX_S` | 0 (brak) | górna granica terminu i termin domyślny | `agents/orchestration/README.md` |
| `DANACO_TOOLS_AGENTS_WAIT_MAX_ACTIVE` | 32 | najwyższa liczba czynnych barier | `agents/orchestration/README.md` |
| `DANACO_TOOLS_AGENTS_WORK_TIME_S` | 14400 | najdłuższy czas jednej tury | `agents/README.md` |
| `DANACO_TOOLS_AGENTS_WORKFLOW_BUDGET_USD` | 0 (brak) | górna granica budżetu łącznego i budżet domyślny | `agents/orchestration/README.md` |
| `DANACO_TOOLS_AGENTS_WORKFLOW_MAX_AGENTS` | 32 | najwyższa liczba agentów w drzewie | `agents/orchestration/README.md` |
| `DANACO_TOOLS_AGENTS_WORKFLOW_MAX_DEPTH` | 8 | najwyższa głębokość drzewa | `agents/orchestration/README.md` |
| `DANACO_TOOLS_AGENTS_WORKFLOW_MAX_PARALLEL` | 4 | górna granica `max_parallel` | `agents/orchestration/README.md` |

Plik generowany poleceniem `bun core/scripts/plugins.ts`; zmiany wprowadza się w `plugin.source.json`, `tool.json` i `SKILL.md`.
