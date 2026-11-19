# Plugin agent — Agenci w tle

Uruchamianie agentów w tle, wymiana wiadomości, odbiór wyników, bariery, przepływy, przegląd i scalanie ich pracy.

| | |
|---|---|
| **Nazwa** | `agent` |
| **Wersja** | 1.1.0 |
| **Zakres** | rodzina `Agent` |
| **Programy** | `agents` |
| **Licencja** | `LICENSE` |

## Narzędzia

| Narzędzie | Program | Polecenia | Opis krótki |
|---|---|---|---|
| `AgentDebug` | `agents` | `start`, `status`, `coverage`, `findings`, `stop`, `list` | — |
| `AgentHandback` | `agents` | `submit`, `expect`, `read`, `schema`, `list` | — |
| `AgentList` | `agents` | — | — |
| `AgentMerge` | `agents` | `preview`, `apply`, `diff` | — |
| `AgentResult` | `agents` | — | — |
| `AgentReview` | `agents` | `start`, `combine`, `show`, `list` | — |
| `AgentSend` | `agents` | — | — |
| `AgentStart` | `agents` | — | — |
| `AgentStop` | `agents` | — | — |
| `AgentWait` | `agents` | `register`, `status`, `list`, `cancel` | — |
| `AgentWorkflow` | `agents` | `run`, `plan`, `resume`, `status`, `list`, `stop` | — |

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
