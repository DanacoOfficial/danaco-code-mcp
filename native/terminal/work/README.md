<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
# Work i Monitor — zadania w tle programu Terminal

Katalog `/danaco-nexus/danaco-projects/danaco-code-mcp/native/terminal/work` zawiera dwa narzędzia natywne Danaco Code CLI: `Work` (zarządzanie zadaniami w tle `work-N`) i `Monitor` (subskrypcja wyjścia zadań). Oba działają na rejestrze zadań rdzenia, więc obejmują wywołania wszystkich narzędzi, nie tylko terminala. Oba są narzędziami sterującymi (`control: true`): pomijają kolejkę i limit równoległości, wracają natychmiast i nie mają parametru ani polecenia, które czeka na zadanie.

## Narzędzie `Work`

Parametr wyboru polecenia: `action` (domyślnie `list`). Parametry wspólne: `verbosity` (`quiet`, `normal`, `verbose`), `format` (`text`, `json`), `fields` (wybór pól danych), `max_output_chars` albo `max_chars` (limit znaków wyniku w kontekście, domyślnie 1000).

| Polecenie | Parametry | Wynik |
|---|---|---|
| `list` | `state` (`all`, `running`, `queued`, `finished`), `tool`, `limit` (30), `cursor` | wiersz na zadanie: `work-12 RUN Bash 42s etykieta \| notatka`; zadania czynne przed zakończonymi; z zakończonych pięć ostatnich (nie starszych niż 10 minut), pozostałe jako `+N starszych zakończonych (DONE a, FAIL b); wykaz: state=finished`; zadanie zakończone niepowodzeniem ma `kod=N` albo `sig=NAZWA` po stanie; wywołania `Work` i `Monitor` tylko przy `verbosity=verbose` |
| `status` | `work_id` (domyślnie ostatnie zadanie), `work_ids`, `progress_regex` | wiersz stanu z procentem postępu i znacznikiem `timer`, pod nim 5 ostatnich wierszy wyjścia zadania działającego; `verbose` dodaje priorytet, PID i ścieżki plików |
| `output` | `work_id`, `cursor`, `output`, `output_filter`, `filter_context`, `dedupe_lines`, `progress_regex` | wiersz stanu z `cursor=<stdout>.<stderr>` (dopóki zadanie działa) i nowe pełne wiersze wyjścia; zadanie bez procesów oddaje zapisany wynik |
| `result` | `work_id`, `output`, `output_filter`, `filter_context`, `dedupe_lines` | zapisany wynik zadania z innym limitem, trybem albo filtrem, bez ponownego uruchamiania |
| `stop` | `work_id`, `work_ids`, `tool`, `all`, `signal` (`TERM`, `INT`, `HUP`, `KILL`), `grace_s` | `zatrzymywane (TERM): work-3 work-4`; wynik zatrzymanego zadania przychodzi jego własnym zdarzeniem |
| `rerun` | `work_id` (wymagany) | `work-31 (ponowienie work-12, Bash)` |
| `purge` | bez `plan_id`: `work_ids`, `tool`, `older_than_s`; z `plan_id`: wykonanie | podgląd `plan-N: do kosza sesji …` z próbką zadań, potem `usunięto do kosza sesji: … cofnięcie: Undo operacji op-N` |
| `sessions` | — | sesje terminala z usługi `terminal`: nazwa, PID, zajętość, zadanie, katalog |
| `timers` | `tool`, `threshold_s`, `interval_s` | próg i okres oraz wiersz na zadanie czynne: `timer za 18s` albo `timer czynny, stan za 55s` |
| `pause` | `work_id`, `all` | wstrzymanie startu zadań z kolejki; z `work_id` albo `all` także procesów (sygnał STOP) |
| `resume` | `work_id` | wznowienie kolejki i procesów (sygnał CONT) |
| `limits` | `parallel`, `queue_max`, `tool`, `tool_parallel`, `tool_priority` | bieżące limity równoległości, kolejka, timery, limit wyniku |
| `priority` | `work_id`, `priority` (wymagane) | priorytet zadania oczekującego w kolejce |

Stany w wierszu: `RUN`, `QUEUE`, `DONE`, `FAIL`, `STOP`, `LOST`, `STALL` (zadanie działa, lecz nie pisze na wyjście dłużej niż 300 s). Tryby `output`: `auto` i `head_tail` (początek i koniec), `head`, `tail`, `stderr`, `errors` (stderr i wiersze błędów stdout), `summary` (5 ostatnich wierszy), `none` (sam wiersz stanu).

Zasady:

- `stop`, `rerun`, wykonanie `purge` pytają o zgodę przez `context.permission`. `pause`, `resume`, `priority` oraz zmiana wartości w `limits` i `timers` są sterowaniem Operatora. Wywołanie z rolą Operatora rdzenia (`executor.submit("Work", wejście, { role: "operator" })`, `hasOperatorRole(context)`) przechodzi od razu. Bez roli: przy `DANACO_TOOLS_TERMINAL_WORK_OPERATOR_CONTROL=off` polecenie jest odrzucane (`ERR operator_only`), w przeciwnym razie decyduje kontrola uprawnień Code CLI (cel `operator:<polecenie>`). Każde użycie trafia do dziennika audytu z polem `role`.
- Wiersz stanu podaje kod wyjścia z rekordu zadania rdzenia (`WorkRecord.exitCode`, `signal`): `work-12 FAIL kod=2 Bash 3s …`, `work-13 FAIL sig=KILL …`; kod zero i zadania bez procesu nie mają członu. Dane strukturalne mają zawsze `exit_code` i `signal`. Notatka postępu zadania zakończonego powodzeniem jest pomijana.
- `status`, `output` i `result` ze wskazanym `work_id` odnajdują pliki zadania po nazwach (`work-N.json`, `work-N.<k>.stdout`, `work-N.<k>.stderr` dla kolejnych `k` od 0), bez odczytu całego katalogu zadań.
- Wiersz danych sesji terminala (`U+001E` i słowo `danaco` na końcu stderr zadania `Bash`) jest usuwany z wyjścia czytanego z plików przez `output`, `status` i `Monitor`.
- Okres zdarzeń stanu jednego zadania ustawia parametr `timer_interval_s` narzędzi `Bash` i `PowerShell` przy starcie polecenia (`context.timer` rdzenia); polecenie `timers` zmienia próg i okres wszystkich zadań przyjmowanych później.
- `stop` z sygnałem `TERM` bez `grace_s` wykonuje rdzeń (TERM, po karencji KILL całej grupy procesów). Inny sygnał trafia do grup procesów zadania; zadanie nadal czynne po `grace_s` (domyślnie 5 s, `KILL` od razu) zatrzymuje rdzeń. Odliczanie biegnie w tle.
- `purge` jest dwukrokowe: podgląd zapisuje plan (`native/safety`, ważność 900 s, jednorazowy, nieważny po zmianie stanu zadania), wykonanie przenosi pliki stanu, wyjścia, wyniku i wejścia do kosza sesji jedną operacją `op-N`, którą cofa narzędzie `Undo`, i usuwa rekordy z pamięci rdzenia (`executor.forget`). Po cofnięciu zadanie wraca do wykazu z przywróconego pliku stanu. Zadania czynne nie są usuwane. Samoczynne usuwanie po czasie nie istnieje.
- Pełny wynik każdego wywołania zapisuje rdzeń w `$DANACO_SESSION/native/results/work-N.txt`; narzędzia nie zapisują niczego poza katalogiem sesji.

## Narzędzie `Monitor`

Parametr wyboru polecenia: `action` (domyślnie `subscribe`).

| Polecenie | Parametry | Wynik |
|---|---|---|
| `subscribe` | `work_id` (domyślnie wszystkie działające zadania), `pattern`, `pattern_stop`, `ignore_case`, `stream` (`all`, `stdout`, `stderr`), `max_lines` (50), `min_interval_s` (30), `on_silence_s`, `backlog` (0) | `work-20 obserwuje work-12; zdarzenia najwyżej co 30s` i opcjonalnie ostatnie istniejące wiersze |
| `list` | — | `work-20 obserwuje work-12 /wzorzec/: zdarzeń 3, wierszy 40, 2m5s` |
| `cancel` | `subscription_id` albo `all` | `anulowano work-20` |

Identyfikatorem subskrypcji jest identyfikator wywołania, które ją zarejestrowało. Wywołanie `subscribe` kończy się od razu zdarzeniem `result`; dalsze zdarzenia subskrypcji wysyła `context.notify` rdzenia: typ `notice`, temat `topic: "subscription"`, pole `id` równe identyfikatorowi subskrypcji, `tool` równe `Monitor`, dane `data: { subscription, state, elapsed_ms, lines, note }`. Jedno wywołanie ma więc dokładnie jedno zdarzenie `result`. Treść jest maskowana przez rdzeń, a treść ucięta trafia do pliku `noticePath` w katalogu sesji.

- nowe wiersze: `data.state: "running"`, najwyżej jedno zdarzenie na `min_interval_s` (pierwsze od razu), najwyżej `max_lines` ostatnich wierszy i najwyżej limit znaków rdzenia; nadmiar ma postać `(+N wierszy; pełny zapis: /ścieżka/w/sesji.log)`;
- koniec obserwowanego zadania: wiersz `[work-12 DONE 42s]` doręczany od razu;
- trafienie `pattern_stop`: wiersz trafienia doręczany od razu, subskrypcja się kończy;
- `on_silence_s`: wiersz `[cisza 2m: work-12]`, raz na okres bez wyjścia;
- koniec subskrypcji: `data.state: "done"` i wiersz `[koniec subskrypcji work-20: przyczyna; wierszy N]`.

Wiersze strumienia błędów mają znacznik `!`; subskrypcja wszystkich zadań poprzedza wiersz identyfikatorem (`work-12 tekst`, `work-12! tekst`) i obejmuje zadania uruchomione później. Subskrypcja wygasa z końcem obserwowanego zadania (wszystkich obserwowanych zadań). Wszystkie pasujące wiersze trafiają do `$DANACO_SESSION/native/terminal/monitor/<subskrypcja>.log`.

## Usługa `work` (integracja)

Polecenia `rerun`, `pause`, `resume`, `priority`, zmiana `limits` i `timers` oraz `Monitor subscribe` wymagają usługi `work`. Integrator podłącza ją w `native/index.ts`:

```ts
import { Executor } from "./core/index.ts";
import { WORK_SERVICE, createWorkHost } from "./terminal/work/index.ts";

const services: Record<string, unknown> = {};
const executor = new Executor({ registry, env, channel, services });
const workHost = createWorkHost({ executor, channel, env });
services[WORK_SERVICE] = workHost;
// Code CLI wywołuje workHost.submit(nazwa, wejście) zamiast executor.submit — wejście jest wtedy zapamiętane dla rerun.
// Przy zamknięciu sesji: workHost.monitors.close(), potem executor.shutdown().
```

Bez usługi narzędzia działają w zakresie podstawowym: `list`, `status`, `output`, `result`, `stop`, `purge`, odczyt `limits` i `timers`; `Monitor subscribe` oddaje wtedy stan bieżący z notą. Usługa `terminal` z metodą `sessions(): { name, pid, cwd, busy, work_id }[]` zasila polecenie `sessions`; jej brak daje jednowierszową notę.

Wejście wywołania jest trzymane w pamięci (`WORK_INPUTS_MAX`) i w `$DANACO_SESSION/native/terminal/inputs/work-N.json`. Wejście, w którym maskowanie rdzenia wykrywa sekret, nie jest zapisywane na dysku.

## Ustawienia Operatora

Zmienne `DANACO_TOOLS_TERMINAL_<NAZWA>`; agent nie ma parametru, który je znosi.

| Zmienna | Znaczenie | Domyślnie |
|---|---|---|
| `WORK_LIST_FOLD_S` | wiek zakończonego zadania, po którym wykaz zwija je do licznika | 600 |
| `WORK_LIST_FINISHED_MAX` | najwyższa liczba ostatnio zakończonych zadań w wykazie domyślnym; nadwyżka trafia do licznika | 5 |
| `WORK_LIST_MAX` | najwyższa liczba wierszy wykazu | 30 |
| `WORK_STALL_S` | sekundy bez wyjścia do stanu `STALL` | 300 |
| `WORK_READ_MAX_BYTES` | najwyższa liczba bajtów strumienia czytana w jednym wywołaniu | 1048576 |
| `WORK_SUMMARY_LINES` | liczba wierszy trybu `summary` i końca wyjścia w `status` | 5 |
| `WORK_FILTER_MAX` | najwyższa liczba trafień `output_filter` | 200 |
| `WORK_PROGRESS_REGEX` | domyślne wyrażenie postępu | brak |
| `WORK_OPERATOR_CONTROL` | wywołania bez roli Operatora: `ask` — sterowanie za zgodą kontroli uprawnień; `off` — odrzucane | `ask` |
| `WORK_KEEP_INPUT` | zapis wejścia wywołań na dysku sesji | włączone |
| `WORK_INPUTS_MAX` | liczba wejść trzymanych w pamięci | 500 |
| `MONITOR_MAX` | limit aktywnych subskrypcji | 8 |
| `MONITOR_POLL_MS` | okres odczytu plików wyjścia przez centralę subskrypcji | 500 |
| `MONITOR_INTERVAL_S` | domyślny odstęp zdarzeń z wierszami | 30 |
| `MONITOR_INTERVAL_MIN_S` | najmniejszy dopuszczalny `min_interval_s` | 1 |
| `MONITOR_LINES`, `MONITOR_LINES_MAX` | domyślna i najwyższa liczba wierszy zdarzenia | 50, 500 |
| `MONITOR_READ_BYTES` | najwyższa liczba bajtów pliku czytana w jednym odczycie | 262144 |

Limity równoległości, priorytety, pojemność kolejki oraz próg i okres timerów należą do rdzenia (`DANACO_TOOLS_CORE_WORK_*`); polecenia `limits` i `timers` zmieniają je w trakcie sesji przez `executor.configure`.

## Ulepszenia względem narzędzi MCP

| Obszar | MCP | Natywnie |
|---|---|---|
| Odbiór wyniku | odpytywanie stanu i wyjścia, oczekiwanie do 3 s na wywołanie | wynik przychodzi zdarzeniem; brak polecenia i parametru oczekiwania |
| Zakres | zadania terminala | zadania wszystkich narzędzi z rejestru rdzenia |
| Wykaz | 815 znaków dla 4 zakończonych zadań (117 znaków treści, reszta to wiersz agenta i odnośniki) | wiersz na zadanie, 4 zakończone zadania w najwyżej 120 znakach; pięć ostatnio zakończonych, reszta jako licznik (pomiar `work-list` w sesji z 20 zadaniami: 290 znaków wobec 815) |
| Stan | wiersz stanu z kodem wyjścia; wyjście osobnym wywołaniem | wiersz stanu z kodem wyjścia albo sygnałem z rekordu rdzenia, postęp i koniec wyjścia w jednym wywołaniu; wiele zadań naraz (`work_ids`) |
| Wynik zadania | ponowne uruchomienie albo odczyt pliku | `result` z innym limitem, trybem i filtrem |
| Zatrzymanie | jedno zadanie na wywołanie | `work_ids`, `tool`, `all` jednym wywołaniem |
| Usuwanie | natychmiastowe i nieodwracalne, także samoczynne po 2 dobach | podgląd z planem, kosz sesji, cofnięcie narzędziem `Undo` |
| Obserwacja | pętla wywołań z kursorem i oczekiwaniem | jedna rejestracja; zdarzenia z ograniczeniem częstości, wierszy i znaków; `pattern_stop`, `on_silence_s`, wybór strumienia |
| Sterowanie Operatora | brak | wstrzymanie i wznowienie kolejki oraz procesów, limity równoległości, priorytety, próg i okres timerów; rola Operatora rdzenia bez pytania o zgodę |
| Pełny wynik | plik poza katalogiem sesji, `save_to` | wyłącznie katalog sesji |

## Testy

```bash
cd /danaco-nexus/danaco-projects/danaco-code-mcp/native
bun test terminal/work --coverage
bun run typecheck
bun core/scripts/check.ts all
```
