<!-- Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official -->
# Program Safety

| | |
|---|---|
| **Klucz programu** | `safety` |
| **Katalog** | `native/safety` (eksport `tools` z `index.ts`) |
| **Licencja** | `native/safety/LICENSE` |
| **Rola** | wspólna warstwa bezpieczeństwa zmian (biblioteka dla programów `files`, `terminal`, `lsp`, `git`) oraz narzędzie `Undo` |
| **Obszar sesji** | `$DANACO_SESSION/native/safety/` (migawki, dziennik operacji, kosz, plany) |
| **Opis interfejsu biblioteki** | `native/safety/README.md` |

## Narzędzia

| Narzędzie | Nazwa MCP | Polecenia | Licencja | Status |
|---|---|---|---|---|
| `Undo` | parametr `undo` narzędzia `Edit` (`danaco_edit`); w MCP bez osobnego narzędzia | `last`, `operation`, `file`, `list`, `show` | `LICENSE` | zbudowane |

## Polecenia narzędzia `Undo`

Parametr wyboru: `action`; polecenie domyślne: `last`.

| Polecenie | Skutek | Parametry |
|---|---|---|
| `last` | cofa ostatnią operację sesji; operacje cofające i już cofnięte są pomijane, więc kolejne wywołania idą wstecz | `force`, `dry_run`, `plan_id` |
| `operation` | cofa operację o identyfikatorze `op-N`, także operację cofającą (ponowienie) | `operation_id` (wymagany), `force`, `dry_run`, `plan_id` |
| `file` | cofa wszystkie zmiany jednego pliku od wskazanego momentu | `file_path` (wymagany), `since` (`op-N` albo czas ISO 8601; domyślnie początek sesji), `force`, `dry_run`, `plan_id` |
| `list` | wykaz operacji od najnowszej | `file_path`, `limit` (domyślnie 20), `deleted` (tylko operacje z usunięciami) |
| `show` | szczegóły operacji z różnicą treści | `operation_id` (wymagany) |

Zasady wykonania:

- Cofnięcie jednego pliku przez przywrócenie treści albo wpisu z kosza wykonuje się od razu.
- Cofnięcie obejmujące więcej niż jeden plik albo usuwające plik (cofnięcie utworzenia) jest dwukrokowe: pierwsze wywołanie zwraca podgląd z identyfikatorem `plan-N`, drugie wykonuje go parametrem `plan_id`. Plan jest jednorazowy, ważny 900 s (`DANACO_TOOLS_SAFETY_PLAN_TTL_S`) i traci ważność po zmianie któregokolwiek pliku.
- Plik zmieniony po operacji (przez późniejszą operację albo poza dziennikiem) daje `ERR conflict` z nazwą późniejszej operacji; `force=true` cofa mimo konfliktu, a nadpisana treść trafia do migawki.
- Każde cofnięcie jest nową operacją dziennika (`op-N`, pole `undoes`) i samo daje się cofnąć.
- Ścieżki przechodzą przez strażnicę ścieżek rdzenia; zgoda Code CLI jest pobierana przed zmianą plików.

## Zastosowanie wymagań wspólnych

| Wymaganie | Realizacja |
|---|---|
| zawsze w tle, bez oczekiwania | narzędzie działa wyłącznie przez `Executor.submit`; brak parametru oczekiwania |
| tani wynik | wynik cofnięcia: jeden wiersz nagłówka i jeden wiersz na plik; pełna różnica wyłącznie w poleceniu `show` |
| zapis wyłącznie w katalogu sesji | migawki, kosz, dziennik i plany w `$DANACO_SESSION/native/safety/` |
| dwa kroki | podgląd z planem dla cofnięć wieloplikowych i usuwających |
| wszystko albo nic | cofnięcie jest transakcją; błąd w trakcie przywraca stan sprzed cofnięcia |

## Moduły

| Moduł | Rola |
|---|---|
| `store.ts` | magazyn operacji: transakcja wieloplikowa, migawki, dziennik, kosz sesji, obserwacja poleceń zewnętrznych, cofanie |
| `plans.ts` | magazyn planów dwukrokowych |
| `structure.ts` | granice elementów strukturalnych (kod, JSON, YAML, TOML, Markdown) |
| `impact.ts` | analiza wpływu, alarm, potwierdzenie elementów |
| `match.ts` | dopasowanie odporne i zachowanie stylu pliku |
| `syntax.ts` | strefy kodu, komentarzy i napisów; zamiana świadoma składni |
| `verify.ts` | kontrola składni i porównanie diagnostyki |
| `change.ts` | pełny przebieg zmiany: analiza, alarm, transakcja, kontrola, wycofanie |
| `completeness.ts` | wykaz pozostawionych odwołań |
| `commands.ts` | wzorce poleceń terminala o skutku edycji albo usuwania |
| `text.ts` | wiersze, końce wierszy, wcięcia, różnica unified, skróty |
| `undo.ts` | narzędzie `Undo` |

## Zmienne środowiska

| Zmienna | Znaczenie | Domyślnie |
|---|---|---|
| `DANACO_TOOLS_SAFETY_PLAN_TTL_S` | ważność planu dwukrokowego w sekundach | 900 |
| `DANACO_TOOLS_SAFETY_OBSERVE_MAX_FILES` | najwyższa liczba plików w migawce obserwacji polecenia | 2000 |
| `DANACO_TOOLS_SAFETY_OBSERVE_MAX_BYTES` | najwyższy łączny rozmiar migawek obserwacji w bajtach | 67108864 |

## Testy

`cd native && bun test safety` (katalog sesji w `$TMPDIR`), pokrycie: `bun test safety --coverage`.
