<!-- Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official -->
# Program `programs` — katalog programów Danaco (`native/programs`)

Natywne odpowiedniki narzędzi MCP programu `programs`: `SearchPrograms`, `ProgramsCatalog`, `ProgramsDescribe`, `ProgramsRun` oraz 16 narzędzi kategorii `Programs<Kategoria>`. Każde wywołanie działa w tle, wynik jest doręczany samoczynnie, w kontekście zostaje najwyżej 1000 znaków (`max_chars`), a pełny wynik leży w `$DANACO_SESSION/native/results/work-N.txt`. Same programy katalogu nie są częścią tego programu.

## Narzędzia i parametry

Parametry bez oznaczenia pochodzą z MCP; `+` oznacza parametr nowy. Każde narzędzie przyjmuje też `max_chars`.

| Narzędzie | Parametry | Wynik |
|---|---|---|
| `SearchPrograms` | `query`, `+queries`, `category`, `kind` (`all`, `programs`, `skills`), `limit` (15) | `nazwa [kategoria][karta] — przeznaczenie`; przy `queries` grupy `# zapytanie` |
| `ProgramsCatalog` | `category`, `+subcategory` | `kategoria (liczba) — opis`; z `category` podkategorie z licznikami albo programy |
| `ProgramsDescribe` | `name`, `+names`, `include_skill` (true), `+section`, `+query`, `+unchanged_since` | karta skrócona, spis sekcji skilla, reszta karty, SKILL.md |
| `ProgramsRun` | `command`*, `files`, `results_dir`, `timeout_s` (3600), `keep_work`, `+expect_files`, `+replace`, `+progress_regex`, `+output` (`auto`, `errors`, `none`), `+intended` | `EXIT kod · czas · N plików rozmiar → katalog`, pliki z rozmiarami, wyjście |
| `Programs<Kategoria>` | `query`, `subcategory` | jak `ProgramsCatalog` z `category`; z `query` jak `SearchPrograms` w kategorii |

`[karta]` oznacza program, którego kartę trzeba odczytać przed pierwszym użyciem w sesji, a jeszcze jej nie odczytano. Dopisek `(nie do tego; zamiast: X)` oznacza, że zapytanie opisuje sytuację z pola „Kiedy nie używać” programu.

## Ulepszenia względem MCP

| Obszar | MCP | Natywnie |
|---|---|---|
| wiersz wykazu | `- nazwa (+skill) [kategoria]: opis do 500 znaków`, wiersz nagłówka | `nazwa [kategoria] — opis do 90 znaków`, bez nagłówka |
| kilka zapytań | jedno zapytanie na wywołanie | `queries` (do 8) |
| ranking | nazwa, „Kiedy używać”, przeznaczenie, kategoria, skill | dodatkowo „Kiedy nie używać”: obniżenie pozycji i wskazanie zamiennika |
| nieznana nazwa | podobne tylko z wyszukiwania słów | także nazwy z literówką (odległość edycyjna) |
| indeks | odczyt znaczników 1300 plików przy wywołaniu | indeks w pamięci procesu; kontrola zmian po plikach rejestru i katalogach |
| karta | pełny opis i skill do 10 000 znaków | karta skrócona (wywołanie, pułapki) na początku, spis sekcji, `section`, `query`, `names`, `unchanged_since` |
| odczyt karty | stan poza narzędziem (hook) | `cards.json` w sesji; znacznik `[karta]` w wykazach; usługa `programs` dla `Bash` |
| pierwsze użycie programu | odmowa, osobne `ProgramsDescribe`, ponowienie (3 wywołania) | odmowa `ProgramsRun` zawiera karty skrócone i zapisuje odczyt (2 wywołania) |
| wynik uruchomienia | akapit, stdout i stderr do 4000 znaków, lista ścieżek | wiersz stanu, pliki z rozmiarami, początek i koniec wyjścia; tryby `errors`, `none` |
| kontrola wyniku | brak | `expect_files`: brak pliku oznacza błąd z wykazem |
| katalog wyników | cichy zapis do istniejącego katalogu | `replace=true`, poprzednia zawartość w koszu sesji (Undo) |
| polecenia niszczące | brak kontroli | alarm przed uruchomieniem dla celów poza `$OUTPUT_DIR`, potwierdzenie `intended`, migawka (Undo) |
| przeniesienie wyników lokalnie | `cp -a` | zmiana nazwy w obrębie systemu plików, kopia tylko między systemami plików |
| zadania ciężkie | bez kolejki | kolejka `DANACO_TOOLS_PROGRAMS_RUN_PARALLEL` |
| postęp | komunikaty „1/3, 2/3, 3/3” | ostatni wiersz wyjścia albo procent z `progress_regex` w zdarzeniach stanu |

Różnice celowe: pełne wyjście polecenia leży w plikach sesji (`data.stdoutPath`, `data.stderrPath`), a nie w `output-stdout.txt` w `results_dir`; lokalny katalog roboczy leży w obszarze sesji, nie w katalogu wymiany; kopia katalogu w trybie zdalnym leży w obszarze sesji.

## Przebieg `ProgramsRun`

1. Odrzucenie polecenia czekającego i kontrola usługi `terminal` (gdy podłączona).
2. Przydział profilu, pliki wejściowe (istnienie, różne nazwy, strażnica ścieżek), `progress_regex`.
3. Kontrola kart: program bez odczytanej karty wstrzymuje wywołanie (`ERR card_required` z kartami skróconymi).
4. Alarm: cel polecenia zmieniającego albo usuwającego pliki poza `$OUTPUT_DIR` (ścieżka bezwzględna, `~`, `..`, zmienna inna niż `$OUTPUT_DIR`, polecenie po `cd`) wymaga `intended`.
5. Katalog wyników (strażnica, `replace`), zgoda Code CLI, miejsce w kolejce zadań ciężkich.
6. Katalog roboczy `input` (dowiązania) i `output`, wykonanie `bash -lc`, przeniesienie `output` do `results_dir`, sprzątanie.

Tryb zdalny (`DANACO_PROGRAMS_MODE=remote` albo inna nazwa hosta niż `DANACO_NEXUS_HOST`): pliki wysyła `rsync`, polecenie wykonuje `ssh`, wyniki pobiera `rsync`; katalog roboczy leży w `DANACO_EXCHANGE_DIR/<konto>/<host>/`.

## Usługi między programami

| Usługa | Kierunek | Interfejs |
|---|---|---|
| `programs` | udostępniana (`programsCards` z `index.ts`) | `missing(command, context): string[]`, `deliver(names, context): string` |
| `terminal` | używana, opcjonalna | `CommandReview.review(command, context): string \| null` (powód odrzucenia) |

`categoryTools(tabela)` buduje narzędzia kategorii z dowolnej tabeli `{ klucz: { member, summary } }`; integrator może podać tabelę zbudowaną z rejestru katalogu.

## Ustawienia Operatora

| Zmienna | Znaczenie | Domyślnie |
|---|---|---|
| `DANACO_CATALOG` | katalog programów | `/danaco-nexus/danaco-programs/catalog`; zdalnie `$DANACO_SESSION/native/programs/catalog` |
| `DANACO_PROGRAMS_MODE` | `local` albo `remote` | według nazwy hosta |
| `DANACO_NEXUS_HOST` | serwer programów | `danaco-nexus` |
| `DANACO_EXCHANGE_DIR` | katalog wymiany zadań zdalnych | `/danaco-nexus/danaco-cache/system/programs-jobs` |
| `DANACO_ASSIGNMENT` | plik przydziału programów profilu | cały katalog |
| `DANACO_TOOLS_PROGRAMS_CARD_GATE` | kontrola kart: `block`, `warn`, `off` | `block` |
| `DANACO_TOOLS_PROGRAMS_RUN_PARALLEL` | liczba równoległych uruchomień | 1 |
| `DANACO_TOOLS_PROGRAMS_RUN_LOGIN` | `0` wyłącza powłokę logowania (`bash -c`) | 1 |
| `DANACO_TOOLS_PROGRAMS_LINE_CHARS` | długość opisu w wierszu wykazu | 90 |
| `DANACO_TOOLS_PROGRAMS_SUBCATEGORIES_FILE` | plik podkategorii | `data/subcategories.json` |
| `DANACO_TOOLS_PROGRAMS_NEXUS_CATALOG` | katalog źródłowy kopii zdalnej | `/danaco-nexus/danaco-programs/catalog` |
| `DANACO_TOOLS_PROGRAMS_SYNC_INTERVAL_S`, `DANACO_TOOLS_PROGRAMS_SYNC_RETRY_S` | odstęp odświeżeń kopii i ponowienia po błędzie | 600, 180 |

## Testy

`cd native && bun test programs`; pokrycie `bun test programs --coverage`.
