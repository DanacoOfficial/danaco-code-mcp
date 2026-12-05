<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
<!-- -->
<!-- Module:           services/files/README.md -->
<!-- Responsibility:   Documents README.md. -->
<!-- Dependencies:     none -->
<!-- Author:           Danaco Official -->
<!-- Version:          1.0.0, 2026-12-05 -->
<!-- License:          see the LICENSE file or https://www.danaco-group.pl -->
# Program Files

Narzędzia plikowe serwera MCP `Danaco` (`mcp__Danaco__<Narzędzie>`): odczyt, zapis i edycja plików oraz notatników, metadane ścieżek,
wyszukiwanie plików po nazwie i treści. Port programu Danaco Files bez zmiany funkcji; dodane jest wyłącznie zasilanie podglądu operatora.

| Narzędzie | Zastosowanie |
|---|---|
| `Read` | tekst, obrazy, PDF, notatniki; zakresy, zarys, etag, odczyt rejestrowany dla kontroli zmian |
| `Write` | zapis atomowy (`create`, `overwrite`, `append`, `prepend`), `dry_run`, `diff`, `validate`, `backup` |
| `Edit` | zastąpienia (także wyrażenia regularne, zakresy wierszy, kotwice), `undo`, wsad `edits` |
| `NotebookEdit` | odczyt i zmiana komórek notatników `.ipynb`, eksport |
| `Stat` | metadane wielu ścieżek, sumy kontrolne, kontrola `known` |
| `SearchFile` | wyszukiwanie plików po wzorcu, rozmiary, stronicowanie `cursor` |
| `SearchContent` | wyszukiwanie w treści (silnik `rg`), `output_mode`, kontekst, stronicowanie |

Ścieżki chronione (sekrety, klucze) są odrzucane przez `mcp_guard`; wyniki są maskowane. Zapis istniejącego pliku wymaga wcześniejszego
odczytu w sesji albo `expect_sha256`. Tabela nazw, podgląd operatora i moduły: `program.md`.

## Nagłówek producenta w zapisywanych plikach

`Write`, `Edit` (także utworzenie pliku pustym `old_string`) i `NotebookEdit` dopisują do plików w formatach z komentarzem uniwersalny
nagłówek producenta zamiast dawnego oznaczenia agenta. Są to trzy wiersze ASCII, każdy jako osobny komentarz w składni formatu
(`# `, `// `, `-- `, `<!-- … -->`, `/* … */`):

```
Copyright (c) {rok} Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
https://github.com/DanacoOfficial | support@danaco-group.pl
```

- Treść nagłówka jest w stałej `HEADER_TEMPLATE` (`danaco_files/write_tools.py`); `{rok}` to bieżący rok UTC w chwili pierwszego wstawienia,
  a kolejne zapisy go nie zmieniają.
- Pozycja wstawienia: po shebangu i wierszu kodowania Pythona, po frontmatter Markdown, po `<!DOCTYPE>`, `<?xml` i `<?php`; w pozostałych
  plikach na początku. Kodowanie, BOM i końce wierszy pliku są zachowane.
- Bez duplikatów i bez cudzego autorstwa: gdy w pierwszych 10 wierszach jest `Danaco Holding Group Sp. z o.o.`, inny wiersz z `Copyright`
  albo `SPDX-License-Identifier`, nagłówka nie ma; cudzy nagłówek licencyjny zostaje nietknięty.
- Migracja: wiersz komentarza z dawnym oznaczeniem agenta (`core.MARK_FULL`) w pierwszych 10 wierszach oraz para `Copyright … Danaco Holding
  Group Sp. z o.o.` + `SPDX-License-Identifier: Apache-2.0` z projektu Danaco Nurt są zastępowane nagłówkiem.
- Pliki bez komentarza (JSON, CSV, TSV, `.txt`, binarne, notatniki `.ipynb`) zostają bez zmian: nie powstaje pole `_danaco`, metadane
  notebooka ani plik `<nazwa>.danaco.txt`.
- Nagłówek w wynikach narzędzi (`MARK_SHORT` i `MARK_FULL` w `core`) pozostaje bez zmian.

### Polecenie `danaco-header`

Moduł `danaco_files/header.py` korzysta z tych samych funkcji co narzędzia zapisu (`apply_header`, `atomic_write`). Punkt wejścia:
`tools/danaco-header` (`python3 tools/danaco-header …`).

```
tools/danaco-header --check ŚCIEŻKA…   # pliki bez nagłówka, ze starym oznaczeniem albo z parą Nurt; kod wyjścia 1, gdy są
tools/danaco-header --apply ŚCIEŻKA…   # wstawia nagłówek albo migruje; zapis atomowy z zachowaniem kodowania, BOM i końców wierszy
```

Opcja `--quiet` wypisuje tylko wiersz z liczbami: zmienione, zmigrowane, bez zmian, pominięte według powodu. Pomijane są katalogi
`.git`, `node_modules`, `vendor`, `third_party`, `target`, `dist`, `build`, `__pycache__`, `.venv` oraz dane testowe (`testdata`,
`fixtures`, `golden`, `corpus`, `snapshots`, `__snapshots__`): pod katalogiem argumentu, a plik podany wprost leżący pod takim katalogiem
też jest pominięty (powód „katalog wyłączony”); sam katalog z listy wskazany w argumencie (na przykład `build`) jest przetwarzany. Pomijane
są także pliki `*.min.*`, `*.lock`, `package-lock.json`, `Cargo.lock`, pliki wygenerowane (`@generated`, `Code generated … DO NOT EDIT`,
„Plik wygenerowany”, „Wygenerowano automatycznie”, „Wygenerowane przez”, „Nie edytować”, „Nie edytuj ręcznie”; wielkość liter bez
znaczenia), pliki skompilowane (pragma `@bytecode`), `LICENSE*`, `NOTICE*`, `COPYING*`, pliki binarne, niedekodowalne, dowiązania
symboliczne i formaty bez komentarza; każdy pominięty plik jest wypisany z powodem. Narzędzia `Write` i `Edit` stosują te same reguły
(katalogi, pliki wygenerowane i skompilowane nie dostają nagłówka). Wiersz `#!` oraz pragma `// @bun` zostają na początku pliku, a nagłówek
wchodzi po nich; plik z rozszerzeniem komentarza `#`, którego treść jest XML-em (na przykład `.conf`), dostaje komentarz XML po deklaracji
`<?xml … ?>`. Pola `_danaco` nie dopisuje żadna ścieżka zapisu (w tym do `settings.json`, `package.json`, `tsconfig*.json`). Kody wyjścia: 0 (zgodne albo zapisane), 1 (`--check` znalazł
pliki do zmiany albo zapis się nie powiódł), 2 (błąd użycia albo brak ścieżki).

## Uruchomienie

```
printf '%s\n' '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{}}' '{"jsonrpc":"2.0","id":2,"method":"tools/list"}' | python3 services/server/src/mcp_server.py
```

## Testy

```
PYTHONDONTWRITEBYTECODE=1 python3 -m pytest -q -p no:cacheprovider files/tests core/tests
```

<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- Support: support@danaco-group.pl -->
