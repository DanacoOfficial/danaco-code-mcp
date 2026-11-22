<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
# Narzędzia zapisu programu `files` (`native/files/write`)

Katalog `/danaco-nexus/danaco-projects/danaco-code-mcp/native/files/write` zawiera natywne odpowiedniki narzędzi MCP `Write`, `Edit` i `NotebookEdit`. Każda zmiana pliku przechodzi przez warstwę `native/safety`: analiza wpływu z alarmem przed zapisem, transakcja z migawką, kontrola po zapisie z samoczynnym wycofaniem, dziennik operacji dla narzędzia `Undo`. Eksport: `tools` z `index.ts` (`write`, `edit`, `notebookEdit`).

## 1. Postać wyniku

| Pierwszy wiersz | Znaczenie | Stan plików |
|---|---|---|
| `OK /ścieżka:120-134 +3 -2 sha=ab12cd34ef56 op=op-8` | zapisano; `op-N` przyjmuje `Undo` | zmienione |
| `OK /ścieżka bez zmian` | treść już zgodna | nietknięte |
| `PODGLĄD /ścieżka …` | `dry_run=true` | nietknięte |
| `plan-N: plików 4, zmian 12 (+12 -12); nic nie zapisano — wykonanie: action=apply plan_id=plan-N` | podgląd operacji dwukrokowej `Edit` | nietknięte |
| `plan-N: plików 3, w tym zmienianych istniejących 2 (+5 -3); nic nie zapisano — wykonanie: action=apply plan_id=plan-N` | podgląd wsadu `Write` zmieniającego istniejące pliki | nietknięte |
| `!!! ALARM: ZMIANA WYKRACZA POZA WSKAZANY CEL — ZAPIS WSTRZYMANY !!!` | zmiana narusza elementy poza celem; ponowienie z `intended=[…]` | nietknięte |
| `WYCOFANO op-N: …` z wierszami `plik:wiersz:kolumna komunikat [kontroler]` | zapis wprowadził nowy błąd | przywrócone |
| `PLAN ODRZUCONY: …`, `ODRZUCONO przed zapisem: …` | błąd składni wykryty przed zapisem | nietknięte |
| `ERR kod: komunikat podpowiedź` | odmowa (`ambiguous_match`, `no_match`, `not_read`, `stale`, `plan_stale`, `permission_denied`, …) | nietknięte |

Po wierszu rozstrzygającym: pozostawione odwołania (`Kontrola kompletności: …`), najwyżej 6 wierszy różnicy (`-12 stara`, `+12 nowa`), noty dopasowania. Pełna różnica operacji leży w `$DANACO_SESSION/native/safety/operations/op-N/change.diff`. Pole `data` wyniku niesie `status`, `operation`, `path`, `sha256`, `added`, `removed`, `plan_id`.

## 2. `Write`

Polecenia: `write` (domyślne), `plan`, `apply`.

| Parametr | Znaczenie | Domyślnie |
|---|---|---|
| `file_path` | ścieżka pliku | wymagany, gdy brak `files` |
| `content`, `content_from` | treść albo plik z treścią (dokładnie jedno) | brak |
| `mode` | `create`, `overwrite`, `append`, `prepend` | `overwrite` |
| `eol` | `keep`, `lf`, `crlf` | `keep` |
| `mkdir_parents`, `mode_octal` | katalogi nadrzędne, prawa pliku | `false`, prawa pliku |
| `expect_sha256` | oczekiwany skrót pliku | brak |
| `target` | zapis strukturalny: `{key}`, `{section}`, `{symbol}` — `content` zastępuje wartość klucza albo element | brak |
| `files` | wsad do 100 plików jako jedna transakcja; pozycja ma pola jak pojedynczy zapis | brak |
| `intended` | elementy z alarmu potwierdzone jako zamierzone | brak |
| `validate` | `off`, `warn`, `reject` | `reject` |
| `diff`, `dry_run`, `skip_if_identical`, `verbosity` | jak w MCP | `stat`, `false`, `true`, `normal` |

Nadpisanie istniejącego pliku: elementy zmienione są celem zapisu, elementy znikające (funkcje, klucze, sekcje) wstrzymują zapis alarmem. Zachowywane są: BOM, końce wierszy, końcowy znak nowego wiersza, prawa pliku.

Wsad `files` (wymaganie W7.5): same nowe pliki `write` zapisuje jednym krokiem. Wsad, w którym choć jedna pozycja zmienia treść istniejącego pliku (`overwrite`, `append`, `prepend`, `target`), niczego nie zapisuje i zwraca podgląd z planem: wiersz `plan-N`, wykaz plików z licznikami i rodzajem (`nowy`, `zmiana`, `bez zmian`) oraz próbkę różnic plików zmienianych. `plan` daje taki podgląd dla dowolnego wsadu, także samych nowych plików. `apply` z `plan_id` zapisuje wszystkie pliki jedną transakcją (jedna operacja `op-N`) z treścią z chwili podglądu, także dla pozycji z `content_from`. Alarm, brak odczytu i nowy błąd składni są zgłaszane już w podglądzie (`PLAN ODRZUCONY: …`), a plan wtedy nie powstaje. Plan jest jednorazowy, ważny 900 s i traci ważność po zmianie któregokolwiek pliku wsadu, także po pojawieniu się pliku planowanego jako nowy (`ERR plan_stale` z nazwą pliku).

## 3. `Edit`

Polecenia: `edit` (domyślne), `plan`, `apply`.

| Parametr zmiany | Znaczenie | Domyślnie |
|---|---|---|
| `old_string`, `new_string` | fragment i tekst zastępczy; pusty `old_string` w nieistniejącym pliku tworzy plik | brak |
| `replace_all`, `occurrence`, `expected_count`, `in_lines` | rozstrzyganie wielu dopasowań | `false`, brak |
| `whitespace` | `exact`, `trailing`, `indent`, `normalize` | `normalize` |
| `regex` | wyrażenie regularne, grupy `$1` albo `\1` | `false` |
| `line_range`, `insert_after`, `insert_before`, `at_line` | zakres wierszy, wstawienie przy kotwicy albo w wierszu | brak |
| `target` | `{symbol}`, `{key}`, `{section}`, `{cell}`; wyszukiwanie wyłącznie w granicach celu; bez `old_string` zamiana całego elementu (dla klucza: wartości) we wcięciu elementu i jednostce wcięcia pliku; komentarz nad symbolem zostaje, gdy `new_string` nie zaczyna się komentarzem | brak |
| `scope` | `code`, `comments`, `strings`, `all` | `code` przy `replace_all` identyfikatora w pliku kodu, inaczej `all` |
| `whole_identifier` | wyłącznie cały identyfikator | `true` przy `replace_all` identyfikatora |
| `on_missing` | `error`, `skip` | `error` |
| `edits` | seria zmian jednego pliku (wszystko albo nic); w `plan` pozycja może mieć `file_path` | brak |

Pozostałe parametry `edit`: `file_path`, `intended`, `validate`, `dry_run`, `expect_sha256`, `diff`, `context_lines`, `undo` (`op-N` albo `last`), `verbosity`. Parametry `plan`: jak wyżej oraz `files`, `glob`, `path`; `expected_count` oznacza sumę zmian. Parametr `apply`: `plan_id`.

Cel zmiany dla analizy wpływu: element z `target`, a bez niego element obejmujący dopasowanie. Zmiana, która narusza inny element (sąsiednią funkcję, inny klucz, treść poza elementami), wstrzymuje zapis alarmem. Usunięcie całego elementu (`target` z pustym `new_string`) oraz zmiana wielu plików wymagają `plan` i `apply`. Plan jest jednorazowy, ważny 900 s i traci ważność po zmianie któregokolwiek pliku; alarm i błąd składni są zgłaszane już w podglądzie, a plan wtedy nie powstaje.

## 4. `NotebookEdit`

Polecenia i tryb wykonania opisuje `native/files/write/PROGRAM.md`. Parametry: `file_path`, `action`, `cell_id`, `index`, `new_index`, `cell_type`, `source`, `find`, `scope`, `whole_identifier`, `reset_outputs`, `view`, `index_range`, `cell_ids`, `outputs`, `source_max_chars`, `unchanged_since`, `format`, `ops`, `export_format`, `expect_sha256`, `intended`, `validate`, `dry_run`, `plan_id`, `verbosity`.

- Komórki nietknięte wracają do pliku znak w znak (wcięcia, kolejność kluczy, zapis liczb), więc różnica w git obejmuje wyłącznie zmienione komórki.
- Rozbieżność `cell_id` i `index` wstrzymuje zapis alarmem; po potwierdzeniu (`intended=["cells[N]"]`) zmieniana jest komórka o podanym `cell_id`.
- Błąd składni Pythona w zmienionej albo nowej komórce kodu odrzuca zmianę przed zapisem (magie `%`, `!`, `?` i komórki `%%` są pomijane).
- Podgląd usunięcia wymienia nazwy zdefiniowane w usuwanych komórkach, których używają pozostałe komórki.

## 5. Ulepszenia względem MCP

| Obszar | MCP | Natywnie |
|---|---|---|
| Cel zmiany | fragment tekstu, zakres wierszy | dodatkowo funkcja, klasa, metoda, klucz JSON, YAML, TOML, sekcja Markdown, komórka notebooka |
| Zmiana poza celem | brak kontroli | alarm przed zapisem, zapis po `intended` |
| Dopasowanie | dokładne, tolerancja na żądanie | odporne domyślnie, styl pliku zachowany; odmowa wyłącznie przy niejednoznaczności, z kandydatami i symbolami |
| `replace_all` | każde wystąpienie napisu | cały identyfikator, wyłącznie kod; pominięte wystąpienia policzone w wyniku |
| Błąd składni | ostrzeżenie | samoczynne wycofanie z plikiem, wierszem i komunikatem |
| Zmiana wielu plików | osobne wywołania | `plan` i `apply`: jedna transakcja, jedna operacja `op-N` |
| Zmiana nazwy i usunięcie | brak kontroli | wykaz pozostawionych odwołań w podglądzie i w wyniku |
| Cofanie | pojedyncza edycja | każda operacja, także wieloplikowa, przez `Undo` |
| Wynik | nagłówek agenta, odnośniki, pełna różnica | jeden wiersz rozstrzygający i najwyżej 6 wierszy różnicy |
| `Write` | jeden plik, cała treść | wsad `files` z planem, gdy zmienia istniejące pliki; zapis strukturalny `target` |

Pomiar na pliku 400 wierszy (mediana z 6 wywołań, stanowisko testowe z kanałem w pamięci): `Edit` 4,8 ms od przyjęcia do doręczenia i 180 znaków wyniku, `Write` 1,1 ms i 125 znaków. Scenariuszy `Edit`, `Write` i `NotebookEdit` nie ma w `/danaco-nexus/danaco-projects/danaco-code-mcp/native/bench/scenarios.json`, więc porównanie z MCP narzędziem pomiarowym nie zostało wykonane.

## 6. Ustawienia Operatora

Zmienne `DANACO_TOOLS_FILES_WRITE_<NAZWA>`; agent nie ma parametru, który je znosi.

| Zmienna | Znaczenie | Domyślnie |
|---|---|---|
| `SCOPE` | korzenie zapisu rozdzielone dwukropkiem; zapis poza nimi trafia do `context.permission` z polem `outside_scope=true` i wymaga odpowiedzi `allow` | brak ograniczenia |
| `SCOPE_MODE` | `deny`: zapis poza korzeniami `SCOPE` jest odrzucany (`ERR outside_scope`) bez pytania o zgodę, o ile wywołanie nie ma roli Operatora; każda inna wartość zostawia decyzję bramce zgody | pytanie o zgodę |
| `VALIDATE` | najniższy poziom kontroli po zapisie (`off`, `warn`, `reject`); niższa wartość parametru `validate` jest podnoszona | `off` |
| `REQUIRE_READ` | wymóg odczytu pliku w sesji przed zmianą (działa z usługą `reads`); obejmuje `NotebookEdit` oraz polecenia `write`, `plan` i `apply` narzędzia `Write` i polecenia `edit`, `plan` i `apply` narzędzia `Edit` | `1` |
| `PYTHON_SERVICE` | `0` wyłącza trwały proces kontroli składni Pythona; kontrola startuje wtedy interpreter przy każdej zmianie | `1` |
| `PYTHON_IDLE_S` | czas bezczynności, po którym proces kontroli składni Pythona jest zatrzymywany | 300 |
| `MAX_BYTES` | największy plik dopuszczony do zmiany | 8388608 |
| `MAX_EDITS` | największa liczba pozycji `edits` | 200 |
| `MASS_MAX_FILES` | największa liczba plików planu | 500 |
| `MASS_ELEMENTS` | liczba elementów, powyżej której `replace_all` jednym krokiem bez celu wymaga potwierdzenia elementów w `intended` albo planu | 3 |
| `DIFF_LINES` | liczba wierszy różnicy w wyniku | 6 |
| `DIAGNOSTICS_TIMEOUT_S` | ile sekund kontrola po zapisie czeka na diagnostykę serwera języka (usługa `lsp`); ciszę serwera ustawia `DANACO_TOOLS_LSP_DIAGNOSTICS_QUIET_MS` | 5 |

## 7. Usługi wstrzykiwane (`context.service`)

| Nazwa | Interfejs (typ w `common.ts`) | Skutek braku |
|---|---|---|
| `reads` | `ReadLedger`: `seen(ścieżka): sha256 \| null`, `note(ścieżka, sha256)` | zmiana nie wymaga wcześniejszego odczytu; `expect_sha256` działa |
| `lsp` | `DiagnosticsProvider`: `diagnostics(ścieżka): Promise<SyntaxProblem[]>` | kontrola po zapisie obejmuje samą składnię |

## 8. Testy

```bash
cd /danaco-nexus/danaco-projects/danaco-code-mcp/native
bun test files/write --coverage
bun run typecheck
```

## 9. Zmiany po przeglądzie

### 9.1 Wymóg odczytu w `plan` i `apply` (O5)

- `Edit action=plan`: każdy plik, który plan zmienia, musi mieć aktualny odczyt narzędziem `Read` w tej sesji albo zgodną sumę kontrolną. Sumy podaje `known` (`{ścieżka: początek sha256}`, ścieżki względne liczone od katalogu roboczego) albo `expect_sha256` dla planu jednego pliku. Pliki zakresu bez dopasowania nie wymagają odczytu.
- Brak odczytu wielu plików jest jednym błędem: `ERR not_read: Plików bez aktualnego odczytu w tej sesji: N w /katalog/: a.ts, b.ts.`; plan nie powstaje.
- Plan zapisuje sumę każdego zmienianego pliku z chwili podglądu (`sources`). `Edit action=apply` sprawdza te sumy przed zapisem, więc wykonanie zawsze ma zgodną sumę kontrolną albo kończy się odmową (`ERR plan_stale` albo `ERR stale`).
- Wyliczanie planu oddaje sterowanie co 25 plików; zatrzymanie zadania kończy je wynikiem `ERR stopped: Zatrzymano przed zapisem; pliki bez zmian.`

### 9.2 Kontrola składni Pythona bez startu interpretera

Kontrola składni plików `.py`, `.pyi` i komórek notebooka idzie do trwałego procesu usługowego sesji `files-python-check` (`context.processes` rdzenia; plik `pycheck.ts`). Proces startuje przy pierwszej kontroli, kończy się po `PYTHON_IDLE_S` sekundach bezczynności i przy zamknięciu wykonawcy. Brak procesu, brak odpowiedzi w 5 s albo błąd inny niż składniowy dają zwykłe uruchomienie `python3` — wynik kontroli jest taki sam w obu drogach.

### 9.3 Kontrola kompletności i treść poboczna

- `NotebookEdit replace` (także z `find`): definicja, która znika ze zmienianej komórki, a jest używana w innych komórkach, daje wiersz `POZOSTAŁE UŻYCIA nazw usuniętych definicji: nazwa — komórki N` w wyniku i w podglądzie planu.
- Cel `key` w YAML i TOML: zakres wartości nie obejmuje komentarza kończącego wiersz; znak `#` w napisie nie jest komentarzem. Dotyczy `Edit` z `target` bez `old_string` oraz `Write` z `target`.
- `NotebookEdit action=read`: pierwszy wiersz nie powtarza ścieżki z wywołania (`komórek 3 etag=…`).
- Plik ze znacznikiem BOM przechodzi pełną kontrolę po zapisie z wycofaniem: znacznik przywraca warstwa `native/safety`.
- Cel `symbol` bez `old_string` (`Edit`, `Write`): zamiennik dostaje wcięcie elementu, wcięcia względne przechodzą w jednostkę wcięcia pliku, zamiennik z wcięciem pliku w kolejnych wierszach dostaje wcięcie wyłącznie w pierwszym wierszu. Komentarz nad elementem zostaje, gdy zamiennik nie zaczyna się komentarzem. Zamiana całego elementu zachowuje jego końcowe puste wiersze.
- Cel `key` w JSON: wielowierszowa wartość dostaje wcięcie wiersza klucza.
- Wstawienie (`insert_after`, `insert_before`, `at_line`) na końcu pliku bez końcowego znaku nowego wiersza nie dopisuje go. Wiersz wstawiony na początku elementu (przed funkcją albo jej komentarzem) ma ten element za cel.
- `NotebookEdit`: w zmienianej komórce pola nieobjęte zmianą wracają do pliku znak w znak (układ wiersza, zapis liczb); całą komórkę zapisuje na nowo wyłącznie zmiana zestawu pól (zmiana typu, `normalize`), w jednym wierszu, gdy tak była zapisana. Nowa komórka w pliku o komórkach jednowierszowych zajmuje jeden wiersz z separatorami pliku (`, ` i `: ` albo zwartymi), kopia komórki powtarza zapis oryginału.
- Odmowa zgody Code CLI ma kod `permission_denied` we wszystkich narzędziach zapisu.

### 9.4 Macierz scenariuszy psucia treści pobocznej

Plik `tests/sidecontent.test.ts` sprawdza dla każdego trybu, że alarm powstaje przed zapisem (plik znak w znak, brak operacji w dzienniku sesji), także przy `dry_run=true`.

| Narzędzie | Tryby objęte testem |
|---|---|
| `Edit` | `old_string` przez granicę funkcji, `regex`, `line_range`, `insert_after`, `insert_before` z `at_line`, `target` z treścią połykającą sąsiada, seria `edits`, `occurrence`, `replace_all` z celem, `in_lines`, pusty `old_string` na istniejącym pliku, `undo` po późniejszej zmianie, `plan` wielu plików, kontrola kompletności w `plan` i `apply` |
| `Write` | `content_from`, `dry_run`, wsad `files` (alarm w podglądzie planu), `append`, `prepend`, `create`, `target` |
| `NotebookEdit` | `replace`, `replace` z `find`, `clear_outputs`, `insert`, `copy`, `move`, rozbieżne `cell_id` i `index`, `delete`, `ops`, zamiana w wielu komórkach, `normalize` |

### 9.5 Ograniczenia pozostawione świadomie

- `mode_octal` ustawia prawa po transakcji, poza dziennikiem operacji: `FileEdit` warstwy `native/safety` nie przyjmuje praw pliku.
- Nowa treść zaczynająca się znacznikiem BOM w pliku bez znacznika jest zapisywana bez kontroli po zapisie (błąd składni jest odrzucany przed zapisem).
- Czas `Edit` wyznaczają kroki warstwy `native/safety` i rdzenia (migawka, dziennik, zapis atomowy, numer operacji); w `native/files/write` nie ma kroku do skrócenia bez utraty ochrony.
