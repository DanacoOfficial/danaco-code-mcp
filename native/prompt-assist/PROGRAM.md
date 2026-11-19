# Program PromptAssist

| | |
|---|---|
| **Klucz programu** | `prompt-assist` |
| **Katalog** | `native/prompt-assist` (eksport `tools` z `index.ts`) |
| **Licencja** | `native/prompt-assist/LICENSE` |
| **Rola** | asystent redakcji promptów Operatora w oknie bocznym: z treści Operatora tworzy propozycję promptu dla agenta głównego; prompt opuszcza narzędzie wyłącznie po zatwierdzeniu przez Operatora |
| **Model asystenta** | zawsze `claude-haiku-5-5` (stała `ASSISTANT_MODEL`; brak parametru, zmiennej i ustawienia wyboru) |
| **Pliki sterujące** | `native/prompt-assist/prompts/system.md` (prompt systemowy), `native/prompt-assist/skills/prompt-assist/SKILL.md` (skill) — do wbudowania w Code CLI |
| **Obszar sesji** | `$DANACO_SESSION/native/prompt-assist/` (`state.json`, `events.jsonl`, `proposals/proposal-N.vK.md`, `sent/proposal-N.txt`) |
| **Rola wymagana** | rola Operatora rdzenia (`context.call.role`, nadawana przez `executor.submit(…, { role: "operator" })`); bez niej każde polecenie kończy się odmową |
| **Interfejsy opcjonalne** | `prompt_assist_model` (`AssistantModel`), `prompt_assist_main_context` (`MainContextProvider`), `prompt_assist_tools` (`AssistantTools`), `prompt_assist_queue` (`PromptQueuePort`), `prompt_assist_main_agent` (`DeliveryChannel`), `prompt_assist_window` (`WindowSink`) |
| **Polecenie konsolowe** | `bun native/prompt-assist/cli.ts` |
| **Opis** | `native/prompt-assist/README.md` |

## Narzędzia

| Narzędzie | Nazwa MCP | Polecenia | Licencja | Status |
|---|---|---|---|---|
| `PromptAssist` | — (nowe) | `status`, `open`, `close`, `compose`, `revise`, `edit`, `approve`, `reject`, `answer`, `list`, `show`, `events` | `LICENSE` | zbudowane |

## Polecenia

Parametr wyboru: `action` (domyślnie `status`). Parametr wspólny: `max_chars`. Każde polecenie wymaga roli Operatora.

| Polecenie | Przycisk okna | Skutek | Parametry |
|---|---|---|---|
| `status` | — | stan okna, liczniki propozycji, pytania bez odpowiedzi; w `data.view` model widoku | — |
| `open`, `close` | otwarcie, zamknięcie okna | zmienia stan okna; stan rozmowy pozostaje | — |
| `compose` | wysłanie treści w oknie | tworzy propozycję i uruchamia redakcję | `content` (wymagany) |
| `revise` | „Popraw” | nowa wersja według uwag; bez uwag ponawia redakcję po błędzie | `proposal_id`, `remarks` |
| `edit` | „Zmień” | brzmienie Operatora jako nowa wersja; `handoff` oddaje je asystentowi | `proposal_id`, `content` (wymagany), `handoff` |
| `approve` | „Zatwierdź → do kolejki”, „Zatwierdź → od razu do agenta głównego” | zatwierdza i wysyła w jednej czynności | `proposal_id`, `target` (`queue`, `main`; wymagany), `position` |
| `reject` | „Odrzuć” | zamyka propozycję bez wysyłki | `proposal_id`, `reason` |
| `answer` | odpowiedź na pytanie | zapisuje odpowiedź; po ostatniej wznawia redakcję | `question_id`, `answer` (wymagany) |
| `list` | — | wykaz propozycji | `scope` (`all`, `open`, `closed`) |
| `show` | — | podgląd propozycji z wersjami | `proposal_id`, `version` |
| `events` | — | zdarzenia okna od wskazanego numeru | `after` |

`proposal_id` i `question_id` pominięte oznaczają jedyną propozycję otwartą i jedyne pytanie bez odpowiedzi.

## Zastosowanie wymagań wspólnych

| Wymaganie | Realizacja |
|---|---|
| Zawsze w tle | każde wywołanie jest zadaniem `work-N` wykonawcy rdzenia; narzędzie sterujące (`control`), więc nie czeka w kolejce zadań; wywołanie modelu trwa w tle zadania |
| Brak oczekiwania | brak parametru czekającego; pytanie asystenta kończy zadanie stanem `waiting_operator`, a odpowiedź jest osobnym wywołaniem |
| Samoczynne doręczenie | wynik polecenia jest zdarzeniem `result`; przebieg redakcji ogłaszają zdarzenia okna (`events.jsonl`, interfejs `prompt_assist_window`) |
| Tani wynik | stan, przyciski i treść propozycji; limit 1000 znaków i plik pełnego wyniku zapewnia rdzeń |
| Katalog sesji | cały stan w `$DANACO_SESSION/native/prompt-assist/`; zapis atomowy przez magazyn sesji rdzenia |
| Uprawnienia | każde polecenie wymaga roli Operatora; odmowa trafia do dziennika audytu (`prompt_assist_denied`) |
| Dziennik audytu | `prompt_assist_tool`, `prompt_assist_tool_denied`, `prompt_assist_dispatch`, `prompt_assist_reject`, `prompt_assist_failed`, `prompt_assist_denied`; bez treści Operatora i bez wartości parametrów sprawdzeń |
| Importy | wyłącznie `native/core`; zależności od innych programów przez interfejsy z `context.service` |
