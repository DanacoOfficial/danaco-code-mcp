<!-- Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official -->
# Program Agents

| | |
|---|---|
| **Klucz programu** | `agents` |
| **Katalog** | `native/agents` (eksport `tools` z `index.ts`) |
| **Licencja** | `native/agents/LICENSE` |
| **Rola** | agenci w tle: osobne procesy Danaco Code CLI prowadzone turami w zadaniach `work-N` |
| **Obszar sesji** | `$DANACO_SESSION/native/agents/` (wpisy, wyniki, kroki, wiadomości, worktree agentów) |
| **Podkatalogi innych autorów** | `native/agents/orchestration` (`AgentWorkflow`, `AgentWait`), `native/agents/review` (`AgentHandback`, `AgentReview`, `AgentMerge`) — własne manifesty i licencje |
| **Opis interfejsu** | `native/agents/README.md` |

## Narzędzia

| Narzędzie | Nazwa MCP | Polecenia | Licencja | Status |
|---|---|---|---|---|
| `AgentStart` | `AgentStart` (`danaco_agent_start`) | — | `LICENSE` | zbudowane |
| `AgentResult` | `AgentResult` (`danaco_agent_result`) | — | `LICENSE` | zbudowane |
| `AgentSend` | `AgentSend` (`danaco_agent_send`) | — | `LICENSE` | zbudowane |
| `AgentStop` | `AgentStop` (`danaco_agent_stop`) | — | `LICENSE` | zbudowane |
| `AgentList` | `AgentList` (`danaco_agent_list`) | — | `LICENSE` | zbudowane |

Każde narzędzie ma jedną operację, więc nie ma parametru `action`.

## Parametry

| Narzędzie | Parametry zgodne z MCP | Parametry dodane | Parametry usunięte |
|---|---|---|---|
| `AgentStart` | `task` (wymagany), `description`, `type`, `role`, `model`, `effort`, `directory`, `max_turns`, `budget_usd`, `write_scope`, `worktree` | `result_schema`, `tasks` | `notify` (koniec tury jest zawsze doręczany wynikiem zadania) |
| `AgentResult` | `number`, `full` | `work_id`, `section`, `diff` | `wait_s` (zakaz oczekiwania) |
| `AgentSend` | `number`, `text` (wymagany) | `numbers`, `work_id`, `interrupt` | — |
| `AgentStop` | `number` | `numbers`, `work_id`, `all` | — |
| `AgentList` | `state` | — | `wait_s` (zakaz oczekiwania) |

Wspólny limit znaków wyniku: `max_chars` (dodaje rdzeń, domyślnie 1000).

## Zastosowanie wymagań wspólnych

| Wymaganie | Realizacja |
|---|---|
| zawsze w tle | narzędzia działają wyłącznie przez `Executor.submit`; potwierdzenie `work-N` wraca natychmiast |
| brak oczekiwania | żaden parametr nie czeka na agenta; `wait_s` jest odrzucany przez schemat; kolejka tur agenta opiera się na obietnicach procesu, bez odpytywania |
| samoczynne doręczenie | tura agenta trwa w zadaniu `AgentStart` albo `AgentSend`; jej wynik jest zdarzeniem `result` tego zadania |
| timer długich zadań | zapewnia rdzeń; notą stanu jest ostatni krok agenta z numerem kroku i kosztem (`context.emit`) |
| tani wynik | raport do kilku wierszy: nagłówek, podsumowanie do 600 znaków, zmiany, testy, pytania; pełny tekst w `$DANACO_SESSION/native/agents/agent-N/result.txt` |
| zapis wyłącznie w katalogu sesji | wpisy, wyniki i worktree agentów w `$DANACO_SESSION/native/agents/`; poza nim pisze wyłącznie sam agent w swoim katalogu roboczym |

## Moduły

| Moduł | Rola |
|---|---|
| `start.ts`, `result.ts`, `send.ts`, `stop.ts`, `list.ts` | definicje narzędzi |
| `turn.ts` | tura agenta: proces Code CLI, strumień zdarzeń, koszt, budżet, kolejka tur, zatrzymanie |
| `store.ts` | magazyn agentów w obszarze sesji |
| `report.ts` | sekcje wyniku, kontrola `result_schema`, raport zwięzły, treść zadania |
| `workspace.ts` | zakresy zapisu, worktree, stan zmian w repozytorium |
| `common.ts` | wskazanie agenta, usługi innych programów, wynik tury |
| `settings.ts` | zmienne Operatora `DANACO_TOOLS_AGENTS_*` |
| `api.ts` | usługa `agents` dla innych programów |
