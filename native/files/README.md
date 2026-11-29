<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
# Program `files`: narzędzia odczytu i wyszukiwania

Katalog `/danaco-nexus/danaco-projects/danaco-code-mcp/native/files` zawiera natywne odpowiedniki narzędzi MCP `Read`, `SearchFile`, `SearchContent` i `Stat`. Każde wywołanie wykonuje się w tle przez `Executor.submit`, wynik dociera zdarzeniem `result`, a tekst w kontekście ma najwyżej 1000 znaków (parametr `max_chars` w wywołaniu). Narzędzia nie mają parametru oczekiwania ani zapisu poza katalog sesji.

## 1. Wykaz narzędzi

| Narzędzie | Plik definicji | Skutek | Procesy potomne |
|---|---|---|---|
| `Read` | `read.ts` | treść pliku tekstowego, obrazu, PDF albo notebooka; wiele plików i zakresów jednym wywołaniem | `pdfinfo`, `pdftotext`, `pdftoppm` (tylko PDF) |
| `SearchFile` | `searchfile.ts` | lista plików i katalogów po wzorcu glob albo zapytaniu rozmytym | `git ls-files` (w repozytorium git) |
| `SearchContent` | `searchcontent.ts` | przeszukanie treści plików wyrażeniem regularnym | `rg` (jeden proces na wywołanie) |
| `Stat` | `stat.ts` | metadane wielu ścieżek | `git status` (tylko kolumna `git`) |

Parametry wspólne czterech narzędzi: `verbosity` (`quiet`, `normal`, `verbose`), `format` (`text`, `json`), `fields` (pola postaci `json`), `unchanged_since` (etag poprzedniego wyniku), `max_chars` (limit znaków w kontekście, domyślnie 1000). `SearchFile` i `SearchContent` mają także `cursor`.

## 2. `Read`

Pierwszy wiersz wyniku: `@ sha256=<12 znaków> w. <zakres>/<liczba wierszy> [opis celu] [w limicie do w. N] [next_offset=N]`. Treść: `12│tekst`; seria pustych wierszy to jeden wiersz `13–15│`. Wiersz dłuższy niż 2000 znaków kończy `…[+N zn.]`.

| Parametr | Typ | Znaczenie | Domyślnie |
|---|---|---|---|
| `file_path` | string | plik do odczytu | wymagany, gdy brak `paths` i `targets` |
| `offset`, `limit` | integer | okno wierszy; `offset` 0 oznacza 1 | 1 i 2000 |
| `ranges` | array | przedziały `[[od, do], ...]`, najwyżej 50; nakładające się są łączone | brak |
| `tail` | integer | ostatnie wiersze pliku | brak |
| `around` | object | `{pattern, context}` — okolice trafień wyrażenia, `context` 0–100 | `context` 3 |
| `symbol` | string | funkcja, klasa, metoda, typ albo zmienna (`Klasa.metoda`) | brak |
| `section` | string | sekcja Markdown (`Tytuł` albo `Tytuł > Podtytuł`) | brak |
| `key` | string | klucz YAML, TOML albo JSON (`a.b[0].c`) z numerami wierszy | brak |
| `cell` | integer albo string | komórka notebooka: indeks od 0 albo identyfikator | brak |
| `json_path`, `json_depth` | string, integer | wartość JSON pod ścieżką i głębokość podglądu | brak |
| `paths` | array | dodatkowe pliki z tym samym selektorem; razem najwyżej 20 | brak |
| `targets` | array | `[{file_path, selektor}]`, najwyżej 20; cel bez `file_path` używa `file_path` wywołania | brak |
| `syntax` | `outline`, `symbols` | zarys pliku albo same funkcje, metody, klasy i typy | brak |
| `outline_first` | boolean | zarys zamiast treści, gdy brak selektora | false |
| `header_only` | boolean | sha256, liczba wierszy, rozmiar, czas zmiany, EOL, kodowanie | false |
| `numbers` | boolean | numery wierszy i zwijanie pustych serii; `false` daje treść dosłowną | true |
| `diff_since` | string | początek sha256 wcześniejszego odczytu albo `last` | brak |
| `known` | object | `{ścieżka: początek sha256}`; plik zgodny daje wiersz `=` | brak |
| `pages`, `pdf_mode` | string | strony PDF (`3`, `1-5`, `2,5-7`) i tryb `text` albo `image` | 20 pierwszych stron, `text` |

Zakres wybiera jeden selektor; podanie dwóch daje `ERR invalid_argument`. Kody błędów: `not_found`, `is_directory`, `not_regular`, `binary_file`, `too_large`, `out_of_range`, `element_not_found`, `element_ambiguous`, `unsupported_structure`, `no_previous_read`, `invalid_json`, `invalid_notebook`, `pdf_unreadable`, `protected_path`.

Zachowanie przy limicie znaków:

- Jeden cel dłuższy niż limit, bez selektora: po nagłówku następuje `# zarys (wiersze, element)` (najwyżej 40% limitu), potem `# treść`. Nagłówek podaje ostatni wiersz widoczny w kontekście i `next_offset`. Pełny wynik zapisuje rdzeń w `$DANACO_SESSION/native/results/work-N.txt`.
- Wiele celów: limit jest dzielony między cele, a cel krótszy od udziału oddaje nadwyżkę pozostałym. Cel ucięty kończy wiersz `…[+N w.; next_offset=K]`. Pełna treść wszystkich celów trafia do `$DANACO_SESSION/native/files/read-work-N.txt`; ścieżkę podaje pierwszy wiersz wyniku.

Stan odczytów: każdy odczyt pliku tekstowego zapisuje w `$DANACO_SESSION/native/files/read-state.json` wpis `{sha256, mtimeMs, size, lines, partial, at}` pod ścieżką rozwiązaną. Funkcje `lastRead(context, ścieżka)`, `recordRead(context, ścieżka, wpis)` i `readState(context)` eksportuje `index.ts`; korzystają z nich narzędzia zapisu tego programu (wymóg odczytu przed zmianą, `expect_sha256`).

## 3. `SearchFile`

Pierwszy wiersz: `<wspólny katalog> · <liczba wpisów> [· od–do · cursor=N] [· pominięte chronione: N] [· przerwano po limicie N wpisów]`; kolejne wiersze to ścieżki względne wobec wspólnego katalogu.

| Parametr | Typ | Znaczenie | Domyślnie |
|---|---|---|---|
| `pattern` | string | wzorzec glob: `*`, `**`, `?`, `[abc]`, `{a,b}`; bez `**` obejmuje tylko katalog startowy | wymagany, gdy brak `patterns` i `query` |
| `patterns` | array | do 10 wzorców; wynik w sekcjach `# wzorzec (liczba)` | brak |
| `query` | string | dopasowanie rozmyte nazwy; zostawia wpisy pasujące | brak |
| `path` | string | katalog startowy | katalog roboczy |
| `sort`, `order` | string | `mtime`, `name`, `size`, `rank`; `asc`, `desc` | `mtime` malejąco; `rank` przy `query` |
| `limit`, `offset`, `cursor` | integer, string | stronicowanie wpisów | 1000, 0 |
| `type` | `f`, `d`, `l` | plik, katalog, dowiązanie | `f` |
| `max_depth` | integer | głębokość podkatalogów, 0 bez limitu | 0 |
| `newer_than`, `older_than` | string | data ISO, czas względny (`2h`, `7d`) albo plik wzorcowy | brak |
| `include_hidden` | boolean | wpisy z kropką w nazwie | false |
| `respect_gitignore` | boolean | pomija pliki ignorowane przez git (`type=f`) | true |
| `exclude` | array | wykluczenia w składni gitignore, najwyżej 50 | brak |
| `exclude_preset` | array | `vcs`, `deps`, `build`, `cache`, `none` | `vcs` |
| `count_only`, `group_by`, `group_depth` | boolean, string, integer | liczba wpisów; liczniki `dir` albo `ext` | false, brak, 1 |
| `columns` | array | `size`, `mtime`, `mode`, `type`, `lines` po tabulatorze | same ścieżki |
| `path_style` | string | `absolute`, `relative`, `factored` | `factored` |
| `view` | string | `list`, `tree`, `sizes` | `list` |

Etag (`@ etag=…` w pierwszym wierszu) pojawia się przy `verbosity=verbose` albo po podaniu `unchanged_since`; zgodny etag zwraca `= bez zmian etag=…`.

## 4. `SearchContent`

Pierwszy wiersz: `<wspólny katalog> · <trafienia> w <pliki> [· wzorzec: liczba, ...] [· wiersze od–do · cursor=N]`. Tryb `content`: ścieżka względna, pod nią `wiersz: treść` (trafienie) i `wiersz- treść` (kontekst).

| Parametr | Typ | Znaczenie | Domyślnie |
|---|---|---|---|
| `pattern` | string | wyrażenie regularne ripgrep, do 5000 znaków | wymagany, gdy brak `patterns` |
| `patterns` | array | do 10 wyrażeń; liczniki na wzorzec w pierwszym wierszu | brak |
| `path`, `paths` | string, array | pliki i katalogi do przeszukania (`paths` do 200) | katalog roboczy |
| `glob`, `type` | string | filtr nazw (kilka po spacji) i typ plików ripgrep | brak |
| `output_mode` | string | `files_with_matches`, `content`, `count` | `files_with_matches` |
| `-A`, `-B`, `-C` | integer | kontekst 0–100, tylko `content` | 0 |
| `-i`, `-n` | boolean | bez rozróżniania wielkości liter; numery wierszy | false, true |
| `multiline`, `fixed_strings` | boolean | dopasowanie przez granice wierszy; tekst dosłowny | false |
| `head_limit`, `offset`, `cursor` | integer, string | stronicowanie wierszy wyniku | 1000, 0 |
| `sort` | string | `path`, `mtime`, `rank` | kolejność ripgrep |
| `max_columns`, `max_count_per_file` | integer | długość wiersza wyniku; trafienia na plik | 500, 0 |
| `files_without_match` | boolean | pliki bez trafień | false |
| `adaptive` | boolean | `true`: liczniki zamiast treści powyżej 50 trafień; `false`: sama treść | liczniki przed treścią, gdy treść przekracza limit znaków |
| `count_by` | string | liczniki według `file`, `dir`, `ext` | brak |
| `dedupe_lines`, `only_matching`, `trim` | boolean | zwijanie powtórzeń; same fragmenty; bez białych znaków na brzegach | false |
| `enclosing` | boolean | wiersz `▸ Klasa.metoda` przed trafieniami elementu | false |
| `scope` | string | `code`, `comments`, `strings` | brak |
| `include_hidden` | boolean | pliki i katalogi z kropką w nazwie | false |

Kody błędów: `invalid_pattern` (z komunikatem ripgrep o wzorcu), `not_found` (nieistniejąca ścieżka wyszukiwania, sprawdzana przed uruchomieniem ripgrep), `search_failed` (inny błąd ripgrep), `protected_path`, `invalid_argument`.

Liczba wątków ripgrep: drzewo do 400 wpisów (licznik przerywany po przekroczeniu progu) jest przeszukiwane jednym wątkiem (`-j 1`), bo uruchomienie puli wątków trwa tam dłużej niż samo przeszukanie; przy większym drzewie liczbę wątków wybiera ripgrep.

## 5. `Stat`

Jedna ścieżka: jeden wiersz `ścieżka<TAB>wartości`. Wiele ścieżek: pierwszy wiersz `<wspólny katalog> · N ścieżek, <suma rozmiarów>[, brak: N][, chronione: N] · <nazwy kolumn>`, potem wiersze ze ścieżkami względnymi.

| Parametr | Typ | Znaczenie | Domyślnie |
|---|---|---|---|
| `paths` | array | ścieżki albo wzorce glob, najwyżej 200 | wymagany |
| `columns` | array | `exists`, `type`, `size`, `mtime`, `mode`, `account`, `symlink`, `sha256`, `lines`, `encoding`, `eol`, `protected`, `git`, `symbols` | `type`, `size`, `mtime` |
| `hash` | boolean | dodaje kolumnę `sha256` | false |
| `known` | object | `{ścieżka: początek sha256}`; plik zgodny ma `=` po ścieżce | brak |

Ścieżka nieistniejąca ma `missing`, chroniona `protected`. Kolumna `git`: `clean`, `modified`, `untracked`, `ignored`, `-` poza repozytorium.

## 6. Ulepszenia względem MCP

| Obszar | MCP | Natywnie |
|---|---|---|
| Plik dłuższy niż limit | ucięta treść (pomiar 400 wierszy: 10115 znaków) | nagłówek z `next_offset`, zarys i początek treści w 1000 znakach |
| Odczyt strukturalny | `symbol` tylko dla Pythona | `symbol` dla języków z klamrami i Pythona, `section`, `key`, `cell` |
| Wiele zakresów | `paths` z jednym selektorem | `targets` z selektorem na cel i podziałem limitu znaków |
| Numeracja | numer wyrównany spacjami i tabulator | `12│`, serie pustych wierszy zwinięte |
| Skrót pliku | osobny `Stat` albo `header_only` | `sha256` w pierwszym wierszu każdego odczytu |
| Brak zmian | odczyt i porównanie | `unchanged_since` i `known` odpowiadają ze stanu sesji bez czytania pliku |
| Lista plików | ścieżki bezwzględne (pomiar 50 wpisów: 5432 znaki) | wspólny katalog raz; przy przekroczeniu limitu liczniki katalogów przed listą |
| Szukanie po nazwie | dokładny wzorzec glob | `query` z rankingiem trafności, `patterns` |
| Pliki ignorowane | `respect_gitignore=false` | pomijane w repozytorium git (`git ls-files`) |
| Trafienia w treści | wiersz `ścieżka:wiersz:treść` (pomiar 40 plików: 4329 znaków) | grupowanie według pliku, liczniki i pierwsze trafienia przed treścią |
| Świadomość składni | `enclosing` tylko dla Pythona | `enclosing` dla wszystkich formatów struktury, `scope`, `sort=rank` |
| Metadane | ścieżki dosłowne | wzorce glob, kolumny `git` i `symbols`, wiersz podsumowania |
| Procesy | interpreter Pythona na wywołanie | kod w procesie Code CLI; jeden proces `rg` albo `git` tam, gdzie jest potrzebny |

## 7. Ustawienia Operatora

Zmienne środowiska `DANACO_TOOLS_FILES_<NAZWA>`; agent nie ma parametru, który je zmienia.

| Zmienna | Znaczenie | Domyślnie |
|---|---|---|
| `READ_MAX_BYTES` | największy plik czytany bez selektora | 10000000 |
| `READ_SELECT_MAX_BYTES` | największy plik czytany z selektorem zakresu; większy jest odrzucany (`ERR too_large`) przed wczytaniem | 200000000 |
| `READ_MAX_LINES` | domyślna wartość `limit` | 2000 |
| `READ_LINE_MAX` | największa długość wiersza w wyniku (minimum 20) | 2000 |
| `READ_IMAGE_MAX_BYTES` | największy obraz dołączany jako podgląd | 5000000 |
| `READ_PDF_MAX_PAGES` | strony PDF na odczyt | 20 |
| `READ_PDF_IMAGE_PAGES` | strony PDF jako obrazy na odczyt | 3 |
| `READ_PDF_DPI` | rozdzielczość obrazów stron | 100 |
| `PROGRAM_TIMEOUT_S` | limit czasu `pdfinfo`, `pdftotext`, `pdftoppm`, `git status` | 30 |
| `SEARCH_MAX_ENTRIES` | limit przeglądanych wpisów drzewa | 200000 |
| `SEARCH_TIMEOUT_S` | limit czasu `rg` i `git ls-files` | 30 |
| `SEARCH_MAX_FILESIZE` | największy przeszukiwany plik (`rg --max-filesize`) | 5M |
| `SEARCH_ADAPTIVE_THRESHOLD` | liczba trafień, od której wynik `content` dostaje liczniki | 50 |
| `SEARCH_STRUCTURE_MAX_BYTES` | największy plik analizowany dla `scope` i `enclosing` | 1000000 |
| `SEARCH_MAX_ROWS` | liczba wierszy treści, po której proces `rg` jest przerywany; pierwszy wiersz wyniku dostaje notę „przerwano po limicie wierszy treści (liczniki częściowe)”, a `data.cut_short` wartość `true` | 50000 |
| `STAT_MAX_PATHS` | największa liczba ścieżek po rozwinięciu wzorców | 200 |

Ścieżki chronione wyznacza strażnica rdzenia (`DANACO_TOOLS_FILES_PATHS_PROTECTED`).

## 8. Testy

```bash
cd /danaco-nexus/danaco-projects/danaco-code-mcp/native
bun test files/tests --coverage
tsc --noEmit -p tsconfig.json
bun core/scripts/check.ts all
```

Testy tworzą drzewo plików i katalog sesji w `$TMPDIR` i usuwają je po zakończeniu. Test PDF wymaga programów `pdfinfo`, `pdftotext` i `pdftoppm`, testy wyszukiwania treści programu `rg`, testy repozytorium programu `git`.

## 9. Zmiany po przeglądzie

| Zmiana | Miejsce | Test |
|---|---|---|
| `SearchContent` przerywa proces `rg` po `SEARCH_MAX_ROWS` wierszach treści (sygnał `SpawnRequest.signal` rdzenia) zamiast czytać wynik do końca | `rg.ts` (`runRipgrep`, `stopAfterRows`), `searchcontent.ts` | `tests/fixes.test.ts` |
| Liczniki na wzorzec (`patterns`): początkowa flaga `(?i)`, `(?s)`, `(?m)` jest uwzględniana; wzorzec o składni bez odpowiednika w JavaScript dostaje `?` zamiast cichego pominięcia | `searchcontent.ts` (`countExpression`) | `tests/fixes.test.ts` |
| `SearchFile` `exclude`: wzorzec z `!` przywraca wpis, rozstrzyga ostatni pasujący wzorzec (jak w gitignore); wpis wewnątrz wykluczonego katalogu nie jest przywracany | `walk.ts` (`excludeRule`, `excludeTest`) | `tests/fixes.test.ts` |
| `Read`: wymiary obrazu WebP (`VP8 `, `VP8L`, `VP8X`) | `media.ts` (`webpSize`) | `tests/fixes.test.ts` |
| `Read`: plik ponad `READ_SELECT_MAX_BYTES` jest odrzucany także z selektorem (ochrona pamięci procesu) | `loader.ts` | `tests/fixes.test.ts` |
| Funkcje `rgArguments` (19), `runRipgrep` (16) i `listTree` (18) rozbite; najwyższa złożoność cyklomatyczna w `native/files` według kontroli programu `verify` wynosi 15 | `rg.ts`, `walk.ts` | testy istniejące bez zmian |

Ograniczenia pozostawione świadomie:

- Plik z selektorem jest wczytywany w całości do pamięci (do `READ_SELECT_MAX_BYTES`); odczyt strumieniowy zakresu wymaga przebudowy `LoadedFile` (skrót całości, liczba wierszy i zarys powstają z pełnej treści).
- Obraz ponad `READ_IMAGE_MAX_BYTES` zwraca sam opis z wymiarami, bez skalowania: skalowanie wymaga programu zewnętrznego, którego obecność nie jest gwarantowana.
- `SearchFile` z `patterns`: `limit` działa na każdy wzorzec osobno i wynik nie ma `cursor`; dalsze strony jednego wzorca zwraca wywołanie z samym `pattern` i `cursor`.
- Granice symboli i element obejmujący pochodzą z analizy `native/safety`, nie z usługi `lsp`: odczyt i wyszukiwanie nie czekają na start serwera języka.
- Parametr `fields` działa z postacią `json`; wartości `format` `markdown` i `compact` z MCP nie istnieją (wynik tekstowy jest już zwarty, a nagłówki Markdown zwiększały liczbę znaków).
- Nagłówek `Read` ze skrótem i zakresem jest pierwszym wierszem wyniku: wiersz końcowy znikałby po ucięciu do limitu znaków.
