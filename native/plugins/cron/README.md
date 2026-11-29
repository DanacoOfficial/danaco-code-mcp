<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
# Plugin cron — Zadania terminowe

Harmonogram sesji: polecenia bash i przypomnienia wykonywane według wyrażenia cron, co interwał albo jednorazowo, z wynikiem każdego uruchomienia doręczanym zdarzeniem i terminami trwałymi po wznowieniu sesji. Zadanie tworzy i uruchamia ręcznie CronCreate, wykaz z historią uruchomień podaje CronList, a wstrzymanie, wznowienie i usunięcie do kosza sesji wykonuje CronDelete; zadania nie uruchamiają agentów.

| | |
|---|---|
| **Nazwa** | `cron` |
| **Wersja** | 1.1.0 |
| **Zakres** | rodzina `Cron` |
| **Programy** | `cron` |
| **Licencja** | `LICENSE` |

## Dobór narzędzia

| Zadanie | Narzędzie |
|---|---|
| polecenie albo przypomnienie o wyznaczonej porze, cyklicznie albo jednorazowo | CronCreate |
| wykaz zadań terminowych, następny termin i historia uruchomień | CronList |
| usunięcie, wstrzymanie albo wznowienie zadania terminowego | CronDelete |
| polecenie wykonywane teraz | Bash |
| plan pracy sesji bez terminu wykonania | TaskCreate |

## Zasady wspólne

1. Każde wywołanie działa w tle: potwierdzenie work-N wraca od razu, a wynik przychodzi zdarzeniem; żadne narzędzie nie ma parametru oczekiwania.
2. Do kontekstu trafia najwyżej 1000 znaków wyniku (parametr max_chars); pełny wynik leży w $DANACO_SESSION/native/results/work-N.txt.
3. Wynik każdego uruchomienia zadania terminowego przychodzi zdarzeniem; zadania zastępują czekanie i pętle odpytujące.
4. Usunięte zadanie trafia do kosza sesji i daje się przywrócić narzędziem Undo.

## Narzędzia

| Narzędzie | Program | Polecenia | Opis krótki |
|---|---|---|---|
| `CronCreate` | `cron` | `create`, `run`, `tick` | Tworzy zadanie terminowe sesji: polecenie bash albo przypomnienie według wyrażenia cron, interwału albo jednorazowo o wskazanej porze, z wynikiem uruchomień w zdarzeniach; uruchamia też zadanie od razu. Użyj zamiast czekania i pętli odpytującej, gdy coś ma się stać później albo cyklicznie. Nie uruchamia agentów, a polecenie na teraz wykonuje Bash. |
| `CronDelete` | `cron` | `delete`, `pause`, `resume` | Usuwa zadania terminowe sesji do kosza sesji z możliwością cofnięcia, przy wielu zadaniach po podglądzie z planem, oraz wstrzymuje je bez usuwania i wznawia. Użyj, gdy zadanie cykliczne albo przypomnienie nie jest już potrzebne lub ma zostać czasowo zawieszone. Identyfikatory zadań podaje CronList, a usunięte zadanie przywraca Undo. |
| `CronList` | `cron` | — | Zwraca wykaz zadań terminowych sesji ze stanem, harmonogramem, następnym terminem i wynikiem ostatniego uruchomienia, a dla wskazanego zadania akcję, limity i historię uruchomień z plikami wyjścia. Użyj, aby sprawdzić plan i poznać identyfikator przed wstrzymaniem albo usunięciem zadania; tworzy je CronCreate, a zmienia i usuwa CronDelete. |

Każde narzędzie ma katalog `tools/<Narzędzie>/` z plikami `tool.json`, `schema.json` i `SKILL.md`.

## Zmienne środowiska

| Zmienna | Domyślnie | Znaczenie | Źródło |
|---|---|---|---|
| `DANACO_TOOLS_CORE_DEFERRED_MAX` | 64 | limit rekordów odroczonych sesji; nie może być niższy od liczby zadań aktywnych | `cron/README.md` |
| `DANACO_TOOLS_CORE_WORK_POOL_LIMIT_CRON` | 16 | liczba równoległych uruchomień zadań harmonogramu (pula `cron`) | `cron/README.md` |
| `DANACO_TOOLS_CRON_CONSENT_EACH_RUN` | wyłączone | `1`: prośba o zgodę Code CLI przed każdym terminowym uruchomieniem polecenia | `cron/README.md` |
| `DANACO_TOOLS_CRON_HISTORY_KEEP` | 20 | liczba uruchomień w historii zadania | `cron/README.md` |
| `DANACO_TOOLS_CRON_MAX_ACTIVE` | 50 | limit zadań aktywnych i wstrzymanych | `cron/README.md` |
| `DANACO_TOOLS_CRON_MAX_RUNTIME_S` | 86400 | górna granica `timeout_s` | `cron/README.md` |
| `DANACO_TOOLS_CRON_MIN_INTERVAL_S` | 30 | najkrótszy interwał | `cron/README.md` |
| `DANACO_TOOLS_CRON_MISFIRE_S` | 120 | próg spóźnienia terminu | `cron/README.md` |
| `DANACO_TOOLS_CRON_RETRY_S` | 60 | okres ponowienia terminu nieprzyjętego przez wykonawcę | `cron/README.md` |
| `DANACO_TOOLS_CRON_TIMEOUT_S` | 900 | domyślny limit czasu uruchomienia | `cron/README.md` |

Plik generowany poleceniem `bun core/scripts/plugins.ts`; zmiany wprowadza się w `plugin.source.json`, `tool.json` i `SKILL.md`.
