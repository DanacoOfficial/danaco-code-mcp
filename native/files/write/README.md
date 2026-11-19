# Narzędzia zapisu programu `files` (`native/files/write`)

Katalog `/danaco-nexus/danaco-projects/danaco-code-mcp/native/files/write` zawiera natywne odpowiedniki narzędzi MCP `Write`, `Edit` i `NotebookEdit`. Każda zmiana pliku przechodzi przez warstwę `native/safety`: analiza wpływu z alarmem przed zapisem, transakcja z migawką, kontrola po zapisie z samoczynnym wycofaniem, dziennik operacji dla narzędzia `Undo`. Eksport: `tools` z `index.ts` (`write`, `edit`, `notebookEdit`).

## 1. Postać wyniku

| Pierwszy wiersz | Znaczenie | Stan plików |
|---|---|---|
| `OK /ścieżka:120-134 +3 -2 sha=ab12cd34ef56 op=op-8` | zapisano; `op-N` przyjmuje `Undo` | zmienione |
| `OK /ścieżka bez zmian` | treść już zgodna | nietknięte |
| `PODGLĄD /ścieżka …` | `dry_run=true` | nietknięte |
| `plan-N: plików 4, zmian 12 (+12 -12); nic nie zapisano — wykonanie: action=apply plan_id=plan-N` | podgląd operacji dwukrokowej | nietknięte |
| `!!! ALARM: ZMIANA WYKRACZA POZA WSKAZANY CEL — ZAPIS WSTRZYMANY !!!` | zmiana narusza elementy poza celem; ponowienie z `intended=[…]` | nietknięte |
| `WYCOFANO op-N: …` z wierszami `plik:wiersz:kolumna komunikat [kontroler]` | zapis wprowadził nowy błąd | przywrócone |
| `PLAN ODRZUCONY: …`, `ODRZUCONO przed zapisem: …` | błąd składni wykryty przed zapisem | nietknięte |
| `ERR kod: komunikat podpowiedź` | odmowa (`ambiguous_match`, `no_match`, `not_read`, `stale`, `plan_stale`, `permission`, …) | nietknięte |

Po wierszu rozstrzygającym: pozostawione odwołania (`Kontrola kompletności: …`), najwyżej 6 wierszy różnicy (`-12 stara`, `+12 nowa`), noty dopasowania. Pełna różnica operacji leży w `$DANACO_SESSION/native/safety/operations/op-N/change.diff`. Pole `data` wyniku niesie `status`, `operation`, `path`, `sha256`, `added`, `removed`, `plan_id`.

## 2. `Write`

| Parametr | Znaczenie | Domyślnie |
|---|---|---|
| `file_path` | ścieżka pliku | wymagany, gdy brak `files` |
| `content`, `content_from` | treść albo plik z treścią (dokładnie jedno) | brak |
| `mode` | `create`, `overwrite`, `append`, `prepend` | `overwrite` |
| `eol` | `keep`, `lf`, `crlf` | `keep` |
| `mkdir_parents`, `mode_octal` | katalogi nadrzędne, prawa pliku | `false`, prawa pliku |
| `expect_sha256` | oczekiwany skrót pliku | brak |
| `target` | zapis strukturalny: `{key}`, `{section}`, `{symbol}` — `content` zastępuje wartość klucza albo element | brak |
| `files` | wsad plików jako jedna transakcja; pozycja ma pola jak pojedynczy zapis | brak |
| `intended` | elementy z alarmu potwierdzone jako zamierzone | brak |
| `validate` | `off`, `warn`, `reject` | `reject` |
| `diff`, `dry_run`, `skip_if_identical`, `verbosity` | jak w MCP | `stat`, `false`, `true`, `normal` |

Nadpisanie istniejącego pliku: elementy zmienione są celem zapisu, elementy znikające (funkcje, klucze, sekcje) wstrzymują zapis alarmem. Zachowywane są: BOM, końce wierszy, końcowy znak nowego wiersza, prawa pliku.

## 3. `Edit`

Polecenia: `edit` (domyślne), `plan`, `apply`.

| Parametr zmiany | Znaczenie | Domyślnie |
|---|---|---|
| `old_string`, `new_string` | fragment i tekst zastępczy; pusty `old_string` w nieistniejącym pliku tworzy plik | brak |
| `replace_all`, `occurrence`, `expected_count`, `in_lines` | rozstrzyganie wielu dopasowań | `false`, brak |
| `whitespace` | `exact`, `trailing`, `indent`, `normalize` | `normalize` |
| `regex` | wyrażenie regularne, grupy `$1` albo `\1` | `false` |
| `line_range`, `insert_after`, `insert_before`, `at_line` | zakres wierszy, wstawienie przy kotwicy albo w wierszu | brak |
| `target` | `{symbol}`, `{key}`, `{section}`, `{cell}`; wyszukiwanie wyłącznie w granicach celu; bez `old_string` zamiana całego elementu (dla klucza: wartości) | brak |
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
| `Write` | jeden plik, cała treść | wsad `files`, zapis strukturalny `target` |

Pomiar na pliku 400 wierszy (mediana z 6 wywołań, stanowisko testowe z kanałem w pamięci): `Edit` 4,8 ms od przyjęcia do doręczenia i 180 znaków wyniku, `Write` 1,1 ms i 125 znaków. Scenariuszy `Edit`, `Write` i `NotebookEdit` nie ma w `/danaco-nexus/danaco-projects/danaco-code-mcp/native/bench/scenarios.json`, więc porównanie z MCP narzędziem pomiarowym nie zostało wykonane.

## 6. Ustawienia Operatora

Zmienne `DANACO_TOOLS_FILES_WRITE_<NAZWA>`; agent nie ma parametru, który je znosi.

| Zmienna | Znaczenie | Domyślnie |
|---|---|---|
| `SCOPE` | korzenie zapisu rozdzielone dwukropkiem; zapis poza nimi trafia do `context.permission` z polem `outside_scope=true` i wymaga odpowiedzi `allow` | brak ograniczenia |
| `VALIDATE` | najniższy poziom kontroli po zapisie (`off`, `warn`, `reject`); niższa wartość parametru `validate` jest podnoszona | `off` |
| `REQUIRE_READ` | wymóg odczytu pliku w sesji przed zmianą (działa z usługą `reads`) | `1` |
| `MAX_BYTES` | największy plik dopuszczony do zmiany | 8388608 |
| `MAX_EDITS` | największa liczba pozycji `edits` | 200 |
| `MASS_MAX_FILES` | największa liczba plików planu | 500 |
| `DIFF_LINES` | liczba wierszy różnicy w wyniku | 6 |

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
