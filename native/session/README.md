<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
# Danaco Session (`native/session`)

Natywne narzędzia pulpitu i raportu sesji Danaco Code CLI: `Status` i `Report`. Manifest: `PROGRAM.md`, licencja: `LICENSE`. Narzędzia `SessionCost`, `SessionAudit`, `SessionPolicy` leżą w podkatalogu `operator` i mają własny manifest. Podkatalogi `attach`, `workspace`, `checkpoint` i `rewind` zawierają narzędzia `SessionAttach`, `SessionWorkspace`, `SessionCheckpoint` i `SessionRewind` z własnymi manifestami i dokumentami.

## Narzędzia i polecenia

| Narzędzie | Polecenia | Wynik |
|---|---|---|
| `Status` | — | pulpit: wiersz `etag=… uwaga=N`, najwyżej 3 wiersze `!` z pozycjami wymagającymi uwagi, po jednym wierszu liczników na sekcję |
| `Report` | `render` (domyślne), `add`, `show`, `stats`, `config`, `activity`, `export` | streszczenie i plik raportu; pełna treść w `$DANACO_SESSION/native/session/report/` |

## Parametry

`Status`:

| Parametr | Znaczenie | Domyślnie |
|---|---|---|
| `sections` | `tasks`, `work`, `timers`, `agents`, `activity`, `changes`, `budget`, `results`, `warnings` | wszystkie |
| `activity_lines` | liczba ostatnich zdarzeń dziennika (0 wyłącza wykaz) | 3 |
| `unchanged_since` | etag poprzedniego wyniku; zgodny daje `bez zmian etag=…` | brak |
| `verbosity` | `quiet` (jeden wiersz), `normal`, `verbose` (wykazy pozycji, ścieżki bezwzględne) | `normal` |
| `format`, `fields` | `json` zwraca obiekt pulpitu, `fields` wybiera pola (także `work.running`) | `text`, wszystkie |

Sekcja `warnings` dołącza ostrzeżenia integratora o ochronie stanu Operatora (interfejs opcjonalny `session_warnings` z metodą `warnings(): string[]`, podłączany przez `createNative`): izolacja poleceń terminala niedostępna albo wyłączona ustawieniem `DANACO_TOOLS_TERMINAL_ISOLATION` oraz liczba zmian plików stanu Operatora odrzuconych przez pieczęć rdzenia. Ostrzeżenia wchodzą do odcisku stanu, więc ich zmiana unieważnia `unchanged_since`.

`Report`:

| Parametr | Polecenia | Znaczenie | Domyślnie |
|---|---|---|---|
| `action` | — | wybór polecenia | `render` |
| `items`, `title`, `summary` | `add`, `render`, `export` | wpisy `{kind, text, ref}`, tytuł, streszczenie | brak |
| `unchanged_since` | `render` | etag poprzedniego raportu | brak |
| `export_format` | `export` | `md`, `html`, `json` | ustawienie Operatora (`md`) |
| `statuses`, `tools`, `limit`, `cursor` | `activity` | filtry, liczba zdarzeń, starsza strona | wszystkie, 50 |
| `scope`, `since` | `render`, `show`, `stats`, `activity`, `export` | `session`, `today`, `all`; dolna granica czasu UTC | `session`, bez granicy |
| `verbosity`, `format`, `fields` | wszystkie | jak w `Status` | `normal`, `text` |

Limit znaków wyniku ustawia parametr rdzenia `max_chars` (domyślnie 1000).

## Postać wyniku

```text
raport: wykonane 2, problemy 1 | etag=4cf249120ae4
plik: $DANACO_SESSION/native/session/report/report.md
[problemy] Bash error ×1
[wykonane] Wywołania narzędzi: Bash ×4, Read ×2
[wykonane] Testy przechodzą [ev-3]
```

- `render`: liczniki tylko niepustych sekcji (raport bez pozycji: `raport: pusty`), plik, potem najwyżej 5 ostatnich pozycji po 110 znaków.
- Ścieżka pliku sesji ma zapis `$DANACO_SESSION/…`; ścieżkę bezwzględną zwraca `verbosity=verbose` oraz pola danych `report_file`, `export.path`, `results.dir` (`format=json`). Narzędzia plikowe wymagają ścieżki bezwzględnej.
- `stats`: `events=392 cut=48 exited=2 czas=9.0s`, potem 5 narzędzi w postaci `Read 32× 3ms 227.1k→21.7kzn ucięte 16`; znaki doręczone tylko wtedy, gdy różnią się od pełnych; liczby od 10 000 w tysiącach (wartości dokładne w danych). `verbosity=verbose` pokazuje wszystkie narzędzia.
- `activity`: `10:00:02 Bash ok 5ms 9zn work-7 exit=3`; dopisek `exit=N` przy kodzie wyjścia różnym od zera, filtr `statuses=["exited"]` wybiera takie zadania.
- `stats` i `activity` pomijają własne, trwające wywołanie; polecenia `show`, `stats`, `config`, `activity` startują poza kolejką zadań (znacznik `control`).

## Ulepszenia względem MCP

- Pulpit mieści się w 1000 znaków: liczniki zamiast wykazów, pozycje dopiero przy `verbosity=verbose`; pierwszy wiersz niesie etag i liczbę pozycji wymagających uwagi, więc ucięcie nie usuwa informacji rozstrzygającej.
- Pozycje wymagające uwagi: agent czekający na decyzję, błąd albo utrata zadania w tle z ostatnich 30 minut (z notatką postępu), zadanie zablokowane z wykazem zadań blokujących.
- Nowe sekcje pulpitu: `work` i `timers` z rejestru rdzenia, `changes` (operacje `native/safety` możliwe do cofnięcia narzędziem `Undo`), `budget`.
- Etag w każdym wyniku pulpitu; `unchanged_since` rozstrzyga przed składaniem sekcji, z odcisku stanów zadań i rewizji magazynów. Własne wywołania `Status` nie zmieniają etagu.
- `Report` bez `action` wykonuje `render`; `render` i `export` przyjmują `items`, `title`, `summary`, więc dopisanie wpisów i raport to jedno wywołanie zamiast dwóch.
- `render` zwraca liczniki niepustych sekcji, plik i 5 ostatnich pozycji (najpierw problemy i następne kroki); pełny raport wyłącznie w pliku. Etag raportu i `unchanged_since` dają jednowierszowe potwierdzenie.
- Sekcje raportu „Dowody” (interfejs `verify`; wpis z `ref` równym identyfikatorowi dowodu dostaje dopisek z werdyktem) i „Zmiany” (operacje `native/safety`, rewizje z interfejsu `git`).
- `stats` podaje na narzędzie liczbę wywołań, czas, znaki pełne i doręczone oraz liczbę wyników uciętych z `metrics.jsonl`, a licznik `exited` i filtr `exited` polecenia `activity` korzystają z kodu wyjścia zapisanego w rekordzie zadania rdzenia.
- `add` pomija wpis powtórzony i podaje stan po zapisie; `activity` stronicuje kursorem z pierwszego wiersza wyniku.
- Źródłem zdarzeń jest dziennik audytu rdzenia z łańcuchem skrótów (`audit.jsonl`), bez osobnego dziennika programu.

## Ustawienia Operatora

Zmienne `DANACO_TOOLS_SESSION_<NAZWA>`; agent nie ma parametru, który je znosi. Wartość obowiązującą pokazuje `Report` `action=config`.

| Zmienna | Znaczenie | Domyślnie |
|---|---|---|
| `STATUS_ENABLED` | wyłączenie narzędzia `Status` (wartość 0) | 1 |
| `REPORT_ENABLED` | wyłączenie narzędzia `Report` (wartość 0) | 1 |
| `ACTIVITY_LINES_DEFAULT` | domyślna liczba wierszy dziennika w pulpicie | 3 |
| `ACTIVITY_LINES_MAX` | limit parametru `activity_lines`; wartość wyższa jest obniżana do limitu z notą w wyniku | 50 |
| `ATTENTION_SHOWN` | liczba pozycji wymagających uwagi w pulpicie | 3 |
| `ATTENTION_WINDOW_S` | okno błędów zadań w tle w sekundach | 1800 |
| `ITEMS_SHOWN` | pozycje sekcji przy `verbosity=verbose` | 8 |
| `ITEMS_PER_CALL` | największa liczba wpisów ręcznych w jednym wywołaniu | 50 |
| `ITEM_TEXT_MAX` | największa długość treści wpisu ręcznego w znakach | 500 |
| `ITEM_REF_MAX` | największa długość odnośnika wpisu ręcznego w znakach | 200 |
| `TITLE_MAX` | największa długość tytułu raportu w znakach; dłuższy jest odrzucany | 120 |
| `SUMMARY_MAX` | największa długość streszczenia raportu w znakach; dłuższe jest odrzucane | 600 |
| `REPORT_MAX_LINES` | pozycje jednej sekcji w pliku `md` i `html` (0: bez limitu; `json` zawsze pełny) | 40 |
| `RECENT_SHOWN` | ostatnie pozycje w streszczeniu `render` | 5 |
| `ACTIVITY_LIMIT_DEFAULT` | domyślna liczba zdarzeń polecenia `activity` | 50 |
| `ACTIVITY_LIMIT_MAX` | limit parametru `limit` polecenia `activity`; wartość wyższa jest obniżana do limitu z notą w pierwszym wierszu | 500 |
| `STATS_TOOLS_SHOWN` | narzędzia w `stats` | 5 |
| `REPORT_EXPORT_FORMAT` | domyślna postać eksportu (zapasowo `DANACO_TOOLS_CORE_REPORT_EXPORT_FORMAT`) | `md` |
| `EXPORT_DIR` | katalog kopii eksportu poza sesją; zapis po zgodzie bramki uprawnień | brak |
| `SESSIONS_DIR` | katalog sesji dla zakresów `today` i `all` | katalog nadrzędny sesji |
| `ETAG_LEN` | długość etagu | 12 |

## Podłączenie przez integratora

Program importuje wyłącznie `native/core` i `native/safety`. Dane innych programów pobiera przez `context.service` pod nazwami `tasks`, `agents`, `verify`, `git`, `cost`; typy interfejsów (`TasksReader`, `AgentsReader`, `VerifyReader`, `GitReader`, `CostReader`) eksportuje `index.ts`. Bez podłączenia odpowiednia sekcja jest pomijana.

Interfejsy łączy `native/index.ts` adapterami z `native/services.ts` (pole przypisania zadania jest przepisywane na `assignee`). Scenariusze pomiaru w `native/bench/scenarios.json`: `status-default`, `status-unchanged`, `report-render`, `report-add`, `report-stats`; wyniki pomiaru przed poprawkami i po nich podaje `PROGRAM.md`.

## Testy

```bash
cd /danaco-nexus/danaco-projects/danaco-code-mcp/native
bun test session
bun test --coverage session/tests
```
