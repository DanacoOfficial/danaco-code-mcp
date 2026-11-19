<!-- Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official -->
# Danaco Session (`native/session`)

Natywne narzędzia pulpitu i raportu sesji Danaco Code CLI: `Status` i `Report`. Manifest: `PROGRAM.md`, licencja: `LICENSE`. Narzędzia `SessionCost`, `SessionAudit`, `SessionPolicy` leżą w podkatalogu `operator` i mają własny manifest.

## Narzędzia i polecenia

| Narzędzie | Polecenia | Wynik |
|---|---|---|
| `Status` | — | pulpit: wiersz `etag=… uwaga=N`, najwyżej 3 wiersze `!` z pozycjami wymagającymi uwagi, po jednym wierszu liczników na sekcję |
| `Report` | `render` (domyślne), `add`, `show`, `stats`, `config`, `activity`, `export` | streszczenie i ścieżka pliku raportu; pełna treść w `$DANACO_SESSION/native/session/report/` |

## Parametry

`Status`:

| Parametr | Znaczenie | Domyślnie |
|---|---|---|
| `sections` | `tasks`, `work`, `timers`, `agents`, `activity`, `changes`, `budget`, `results`, `warnings` | wszystkie |
| `activity_lines` | liczba ostatnich zdarzeń dziennika (0 wyłącza wykaz) | 3 |
| `unchanged_since` | etag poprzedniego wyniku; zgodny daje `bez zmian etag=…` | brak |
| `verbosity` | `quiet` (jeden wiersz), `normal`, `verbose` (wykazy pozycji) | `normal` |
| `format`, `fields` | `json` zwraca obiekt pulpitu, `fields` wybiera pola (także `work.running`) | `text`, wszystkie |

`Report`:

| Parametr | Polecenia | Znaczenie | Domyślnie |
|---|---|---|---|
| `action` | — | wybór polecenia | `render` |
| `items`, `title`, `summary` | `add`, `render`, `export` | wpisy `{kind, text, ref}`, tytuł, streszczenie | brak |
| `unchanged_since` | `render` | etag poprzedniego raportu | brak |
| `export_format` | `export` | `md`, `html`, `json` | ustawienie Operatora (`md`) |
| `statuses`, `tools`, `limit`, `cursor` | `activity` | filtry, liczba zdarzeń, starsza strona | wszystkie, 50 |
| `scope`, `since` | wszystkie | `session`, `today`, `all`; dolna granica czasu UTC | `session`, bez granicy |
| `verbosity`, `format`, `fields` | wszystkie | jak w `Status` | `normal`, `text` |

Limit znaków wyniku ustawia parametr rdzenia `max_chars` (domyślnie 1000).

## Ulepszenia względem MCP

- Pulpit mieści się w 1000 znaków: liczniki zamiast wykazów, pozycje dopiero przy `verbosity=verbose`; pierwszy wiersz niesie etag i liczbę pozycji wymagających uwagi, więc ucięcie nie usuwa informacji rozstrzygającej.
- Pozycje wymagające uwagi: agent czekający na decyzję, błąd albo utrata zadania w tle z ostatnich 30 minut (z notatką postępu), zadanie zablokowane z wykazem zadań blokujących.
- Nowe sekcje pulpitu: `work` i `timers` z rejestru rdzenia, `changes` (operacje `native/safety` możliwe do cofnięcia narzędziem `Undo`), `budget`.
- Etag w każdym wyniku pulpitu; `unchanged_since` rozstrzyga przed składaniem sekcji, z odcisku stanów zadań i rewizji magazynów. Własne wywołania `Status` nie zmieniają etagu.
- `Report` bez `action` wykonuje `render`; `render` i `export` przyjmują `items`, `title`, `summary`, więc dopisanie wpisów i raport to jedno wywołanie zamiast dwóch.
- `render` zwraca liczniki sekcji, ścieżkę pliku i 5 ostatnich pozycji (najpierw problemy i następne kroki); pełny raport wyłącznie w pliku. Etag raportu i `unchanged_since` dają jednowierszowe potwierdzenie.
- Sekcje raportu „Dowody” (interfejs `verify`; wpis z `ref` równym identyfikatorowi dowodu dostaje dopisek z werdyktem) i „Zmiany” (operacje `native/safety`, rewizje z interfejsu `git`).
- `stats` podaje na narzędzie liczbę wywołań, czas, znaki pełne i doręczone oraz liczbę wyników uciętych z `metrics.jsonl`.
- `add` pomija wpis powtórzony i podaje stan po zapisie; `activity` stronicuje kursorem z pierwszego wiersza wyniku.
- Źródłem zdarzeń jest dziennik audytu rdzenia z łańcuchem skrótów (`audit.jsonl`), bez osobnego dziennika programu.

## Ustawienia Operatora

Zmienne `DANACO_TOOLS_SESSION_<NAZWA>`; agent nie ma parametru, który je znosi. Wartość obowiązującą pokazuje `Report` `action=config`.

| Zmienna | Znaczenie | Domyślnie |
|---|---|---|
| `STATUS_ENABLED`, `REPORT_ENABLED` | wyłączenie narzędzia | 1 |
| `ACTIVITY_LINES_DEFAULT`, `ACTIVITY_LINES_MAX` | wiersze dziennika w pulpicie | 3, 50 |
| `ATTENTION_SHOWN`, `ATTENTION_WINDOW_S` | liczba pozycji wymagających uwagi i okno błędów zadań w tle | 3, 1800 |
| `ITEMS_SHOWN` | pozycje sekcji przy `verbosity=verbose` | 8 |
| `ITEMS_PER_CALL`, `ITEM_TEXT_MAX`, `ITEM_REF_MAX`, `TITLE_MAX`, `SUMMARY_MAX` | limity wpisów ręcznych | 50, 500, 200, 120, 600 |
| `REPORT_MAX_LINES` | pozycje jednej sekcji w pliku `md` i `html` (0: bez limitu; `json` zawsze pełny) | 40 |
| `RECENT_SHOWN` | ostatnie pozycje w streszczeniu `render` | 5 |
| `ACTIVITY_LIMIT_DEFAULT`, `ACTIVITY_LIMIT_MAX` | zdarzenia polecenia `activity` | 50, 500 |
| `STATS_TOOLS_SHOWN` | narzędzia w `stats` | 10 |
| `REPORT_EXPORT_FORMAT` | domyślna postać eksportu (zapasowo `DANACO_TOOLS_CORE_REPORT_EXPORT_FORMAT`) | `md` |
| `EXPORT_DIR` | katalog kopii eksportu poza sesją; zapis po zgodzie bramki uprawnień | brak |
| `SESSIONS_DIR` | katalog sesji dla zakresów `today` i `all` | katalog nadrzędny sesji |
| `ETAG_LEN` | długość etagu | 12 |

## Podłączenie przez integratora

Program importuje wyłącznie `native/core` i `native/safety`. Dane innych programów pobiera przez `context.service` pod nazwami `tasks`, `agents`, `verify`, `git`, `cost`; typy interfejsów (`TasksReader`, `AgentsReader`, `VerifyReader`, `GitReader`, `CostReader`) eksportuje `index.ts`. Bez podłączenia odpowiednia sekcja jest pomijana.

Scenariusze pomiaru do dopisania w `native/bench/scenarios.json`: `status-default` (`Status` bez argumentów), `status-unchanged` (`Status` z `unchanged_since`), `report-render` (`Report` z `action=render`).

## Testy

```bash
cd /danaco-nexus/danaco-projects/danaco-code-mcp/native
bun test session
bun test --coverage session/tests
```
