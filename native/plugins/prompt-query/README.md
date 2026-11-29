<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
# Plugin prompt-query — Kolejka wiadomości Operatora

Kolejka wiadomości Operatora wydawanych agentowi pojedynczo po każdej turze zakończonej raportem końcowym. Kolejkę prowadzi wyłącznie Operator; agent odczytuje jedynie liczbę pozycji oczekujących i stan wydawania.

| | |
|---|---|
| **Nazwa** | `prompt-query` |
| **Wersja** | 1.1.0 |
| **Zakres** | program `prompt-query` |
| **Programy** | `prompt-query` |
| **Licencja** | `LICENSE` |

## Narzędzia

| Narzędzie | Program | Polecenia | Opis krótki |
|---|---|---|---|
| `PromptQuery` | `prompt-query` | `count`, `list`, `show`, `add`, `edit`, `move`, `first`, `last`, `swap`, `order`, `remove`, `skip`, `requeue`, `clear`, `pause`, `resume` | Kolejka wiadomości Operatora: po każdej turze agenta zakończonej raportem końcowym wydaje mu jedną pozycję jako kolejną wiadomość Operatora. Agent może wyłącznie odczytać liczbę pozycji oczekujących i stan wydawania; dodawanie, podgląd, zmiana kolejności i usuwanie są zastrzeżone dla Operatora. Własne zadania agent prowadzi w TaskCreate i TaskList. |

Każde narzędzie ma katalog `tools/<Narzędzie>/` z plikami `tool.json`, `schema.json` i `SKILL.md`.

## Zmienne środowiska

| Zmienna | Domyślnie | Znaczenie | Źródło |
|---|---|---|---|
| `DANACO_TOOLS_PROMPT_QUERY_CONTENT_MAX` | 100000 | największa długość treści pozycji w znakach | `prompt-query/README.md` |
| `DANACO_TOOLS_PROMPT_QUERY_HISTORY_MAX` | 1000 | liczba zachowanych wpisów historii; starsze są usuwane | `prompt-query/README.md` |
| `DANACO_TOOLS_PROMPT_QUERY_LOCK_STALE_MS` | 30000 | wiek, po którym blokada jest uznawana za porzuconą | `prompt-query/README.md` |
| `DANACO_TOOLS_PROMPT_QUERY_LOCK_TIMEOUT_MS` | 5000 | limit oczekiwania na blokadę | `prompt-query/README.md` |
| `DANACO_TOOLS_PROMPT_QUERY_QUEUE_MAX` | 500 | największa liczba pozycji oczekujących | `prompt-query/README.md` |

Plik generowany poleceniem `bun core/scripts/plugins.ts`; zmiany wprowadza się w `plugin.source.json`, `tool.json` i `SKILL.md`.
