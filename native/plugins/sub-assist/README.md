<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
# Plugin sub-assist — Asystenci boczni

Trzy okna boczne asystentów Operatora: asystent promptu redaguje treść Operatora w prompt i wysyła go po zatwierdzeniu, koordynator nadzoruje proces pracy agenta głównego, a weryfikator ocenia jej wynik. Wszystkie polecenia wymagają roli Operatora; agent główny nie steruje asystentami i nie czyta ich stanu.

| | |
|---|---|
| **Nazwa** | `sub-assist` |
| **Wersja** | 1.1.0 |
| **Zakres** | program `sub-assist` |
| **Programy** | `sub-assist` |
| **Licencja** | `LICENSE` |

## Dobór narzędzia

| Zadanie | Narzędzie |
|---|---|
| redakcja treści Operatora w prompt zadaniowy i wysyłka po zatwierdzeniu | SubpromAssist |
| nadzór nad procesem pracy agenta głównego i rejestr ustaleń sesji | SubcorAssist |
| ocena wyniku tury: dowody, testy, zgodność raportu ze stanem faktycznym | SubverAssist |
| kolejka wiadomości Operatora wydawanych po zakończonej turze | PromptQuery |

## Zasady wspólne

1. Każde wywołanie działa w tle: potwierdzenie work-N wraca od razu, a wynik przychodzi zdarzeniem; żadne narzędzie nie ma parametru oczekiwania.
2. Do kontekstu trafia najwyżej 1000 znaków wyniku (parametr max_chars); pełny wynik leży w $DANACO_SESSION/native/results/work-N.txt.
3. Każde polecenie wymaga roli Operatora; agent główny nie wywołuje tych narzędzi i nie czyta ich stanu.

## Narzędzia

| Narzędzie | Program | Polecenia | Opis krótki |
|---|---|---|---|
| `SubcorAssist` | `sub-assist` | `status`, `open`, `close`, `mode`, `trigger`, `assess`, `tell`, `approve`, `dismiss`, `interventions`, `ledger`, `ledger_add`, `ledger_edit`, `ledger_confirm`, `ledger_revoke`, `events`, `process`, `review` | Okno boczne koordynatora Operatora: nadzoruje proces pracy agenta głównego (zakres, procedura, decyzje Operatora), prowadzi rejestr ustaleń i przy naruszeniu koryguje, zatrzymuje, cofa albo eskaluje do Operatora. Każde polecenie wymaga roli Operatora; agent główny go nie wywołuje. Wynik tury ocenia SubverAssist. |
| `SubpromAssist` | `sub-assist` | `status`, `open`, `close`, `compose`, `revise`, `edit`, `approve`, `reject`, `answer`, `list`, `show`, `events` | Okno boczne asystenta promptu Operatora: redaguje treść Operatora w propozycję promptu zadaniowego, a po zatwierdzeniu wysyła ją do kolejki PromptQuery albo od razu do agenta głównego. Każde polecenie wymaga roli Operatora; agent główny nie może go wywołać i otrzymuje wyłącznie zatwierdzoną treść jako wiadomość Operatora. |
| `SubverAssist` | `sub-assist` | `status`, `open`, `close`, `mode`, `trigger`, `assess`, `tell`, `approve`, `dismiss`, `interventions`, `ledger`, `ledger_add`, `ledger_edit`, `ledger_confirm`, `ledger_revoke`, `events`, `verdicts`, `evidence`, `recheck` | Okno boczne weryfikatora Operatora: po zakończonej turze agenta głównego ocenia pokrycie twierdzeń dowodami, testy i zgodność raportu końcowego, zapisuje kartę dowodową tury i przy rozbieżności interweniuje. Każde polecenie wymaga roli Operatora; agent główny go nie wywołuje. Proces pracy w trakcie tury nadzoruje SubcorAssist. |

Każde narzędzie ma katalog `tools/<Narzędzie>/` z plikami `tool.json`, `schema.json` i `SKILL.md`.

## Zmienne środowiska

| Zmienna | Domyślnie | Znaczenie | Źródło |
|---|---|---|---|
| `DANACO_TOOLS_SUB_ASSIST_CLI_ARGS` | -p --output-format stream-json --verbose --include-partial-messages --no-session-persistence | argumenty Code CLI (flagi zastrzeżone są usuwane) | `sub-assist/README.md` |
| `DANACO_TOOLS_SUB_ASSIST_CLI_COMMAND` | danaco-code | polecenie Code CLI klienta `cliModel` | `sub-assist/README.md` |
| `DANACO_TOOLS_SUB_ASSIST_CLI_QUEUE_COMMAND` | brak | zewnętrzne polecenie kolejki dla polecenia konsolowego; bez niego zatwierdzona propozycja trafia do kolejki sesji narzędziem `PromptQuery` z rolą Operatora | `sub-assist/README.md` |
| `DANACO_TOOLS_SUB_ASSIST_CONTENT_MAX` | 100000 | najwyższa długość treści Operatora (asystent promptu) | `sub-assist/README.md` |
| `DANACO_TOOLS_SUB_ASSIST_GUARD_ASSESS_TIME_S` | 600 | limit czasu jednej oceny zleconej przez sterownik | `sub-assist/README.md` |
| `DANACO_TOOLS_SUB_ASSIST_GUARD_BATCH_CHARS` | 120000 | budżet znaków tekstów zdarzeń w jednym zleceniu oceny | `sub-assist/README.md` |
| `DANACO_TOOLS_SUB_ASSIST_GUARD_EVENT_CHARS` | 2000 | limit znaków tekstu jednego zdarzenia | `sub-assist/README.md` |
| `DANACO_TOOLS_SUB_ASSIST_GUARD_HISTORY_KEEP` | 200 | liczba interwencji, ocen i wiadomości w stanie okna | `sub-assist/README.md` |
| `DANACO_TOOLS_SUB_ASSIST_GUARD_QUEUE_EVENTS` | 200 | limit zdarzeń w kolejce przed streszczaniem odczytów | `sub-assist/README.md` |
| `DANACO_TOOLS_SUB_ASSIST_GUARD_REPORTED_KEEP` | 2000 | limit pamięci zgłoszonych naruszeń reguł; najstarsze wpisy są usuwane | `sub-assist/README.md` |
| `DANACO_TOOLS_SUB_ASSIST_GUARD_RETRY_DELAY_MS` | 30000 | odstęp przed jednym ponowieniem oceny nieudanej, odmierzany zegarem rdzenia | `sub-assist/README.md` |
| `DANACO_TOOLS_SUB_ASSIST_GUARD_TURNS_KEEP` | 20 | liczba tur trzymanych poza czuwaniem | `sub-assist/README.md` |
| `DANACO_TOOLS_SUB_ASSIST_INSTRUCTIONS_CHARS` | 60000 | budżet instrukcji projektu | `sub-assist/README.md` |
| `DANACO_TOOLS_SUB_ASSIST_LIST_LIMIT` | 50 | liczba pozycji wykazów i modelu widoku | `sub-assist/README.md` |
| `DANACO_TOOLS_SUB_ASSIST_LOCK_STALE_MS` | 30000 | wiek, po którym blokada jest uznawana za porzuconą | `sub-assist/README.md` |
| `DANACO_TOOLS_SUB_ASSIST_LOCK_TIMEOUT_MS` | 5000 | najdłuższy czas asynchronicznego ponawiania zmiany stanu odrzuconej blokadą | `sub-assist/README.md` |
| `DANACO_TOOLS_SUB_ASSIST_MAIN_CONTEXT_CHARS` | 240000 | budżet kontekstu sesji głównej | `sub-assist/README.md` |
| `DANACO_TOOLS_SUB_ASSIST_PROPOSALS_MAX` | 500 | limit propozycji w sesji (asystent promptu) | `sub-assist/README.md` |
| `DANACO_TOOLS_SUB_ASSIST_SIDE_CHARS` | 120000 | budżet rozmowy bocznej | `sub-assist/README.md` |
| `DANACO_TOOLS_SUB_ASSIST_SUBCOR_AUTONOMY` | auto | samodzielność interwencji koordynatora: `auto` albo `consent` | `sub-assist/README.md` |
| `DANACO_TOOLS_SUB_ASSIST_SUBCOR_EVERY_MIN` | 10 | odstęp oceny okresowej koordynatora w minutach (1–1440) | `sub-assist/README.md` |
| `DANACO_TOOLS_SUB_ASSIST_SUBCOR_MODE` | watch | tryb koordynatora: `watch` albo `on_demand` | `sub-assist/README.md` |
| `DANACO_TOOLS_SUB_ASSIST_SUBCOR_TRIGGER` | parallel | sposób uruchamiania ocen koordynatora: `parallel` albo `periodic` | `sub-assist/README.md` |
| `DANACO_TOOLS_SUB_ASSIST_SUBVER_AUTONOMY` | auto | samodzielność interwencji weryfikatora: `auto` albo `consent` | `sub-assist/README.md` |
| `DANACO_TOOLS_SUB_ASSIST_SUBVER_EVERY_MIN` | 10 | odstęp oceny okresowej weryfikatora w minutach (1–1440) | `sub-assist/README.md` |
| `DANACO_TOOLS_SUB_ASSIST_SUBVER_MODE` | watch | tryb weryfikatora: `watch` albo `on_demand` | `sub-assist/README.md` |
| `DANACO_TOOLS_SUB_ASSIST_SUBVER_TRIGGER` | turn_end | sposób uruchamiania ocen weryfikatora: `turn_end` albo `periodic` | `sub-assist/README.md` |
| `DANACO_TOOLS_SUB_ASSIST_TOOL_RESULT_CHARS` | 8000 | limit znaków wyniku narzędzia w żądaniu | `sub-assist/README.md` |
| `DANACO_TOOLS_SUB_ASSIST_TOOL_ROUNDS` | 8 | limit rund narzędzi w jednej turze albo ocenie | `sub-assist/README.md` |
| `DANACO_TOOLS_SUB_ASSIST_TURN_TIME_S` | 300 | limit czasu jednego żądania klienta `cliModel` | `sub-assist/README.md` |

Plik generowany poleceniem `bun core/scripts/plugins.ts`; zmiany wprowadza się w `plugin.source.json`, `tool.json` i `SKILL.md`.
