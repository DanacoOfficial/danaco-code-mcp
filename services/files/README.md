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
| `SearchContent` | wyszukiwanie w treści (program `rg`), `output_mode`, kontekst, stronicowanie |

Ścieżki chronione (sekrety, klucze) są odrzucane przez `mcp_guard`; wyniki są maskowane. Zapis istniejącego pliku wymaga wcześniejszego
odczytu w sesji albo `expect_sha256`. Tabela nazw, podgląd operatora i moduły: `program.md`.

## Zapis bez nagłówka producenta

`Write`, `Edit` (także utworzenie pliku pustym `old_string`) i `NotebookEdit` zapisują dokładnie treść podaną w wywołaniu. Narzędzia nie
dopisują nagłówka producenta, nie zastępują dawnego oznaczenia agenta (`core.MARK_FULL`) ani pary `Copyright … Danaco Holding Group Sp. z o.o.`
+ `SPDX-License-Identifier: Apache-2.0`, nie dopisują pola `_danaco` do JSON, metadanych notebooka ani plików `<nazwa>.danaco.txt`.
Kodowanie, BOM i końce wierszy istniejącego pliku są zachowane.

Nagłówek producenta obsługuje program kontroli repozytorium:

- brak nagłówka zgłasza kontrola standardu projektu (`tools/standard/check-project-standard.py`, reguła `headers.required`) w haku
  `pre-commit`, w pełnej weryfikacji i w narzędziu `GitTest`;
- pełny nagłówek repozytorium (nota prawna, pola Module, Responsibility, Dependencies, Author, Version, License i stopka) wstawia na żądanie
  `tools/standard/add-headers.py --write`;
- trzywierszową notę prawną wstawia na żądanie polecenie `tools/danaco-header --apply` (moduł `tools/header/producer_header.py`, bez
  zależności od programów serwera; opis w docstringu modułu).

Nagłówek w wynikach narzędzi (`MARK_SHORT` i `MARK_FULL` w `core`) pozostaje bez zmian.
## Uruchomienie

```
printf '%s\n' '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{}}' '{"jsonrpc":"2.0","id":2,"method":"tools/list"}' | python3 services/server/src/mcp_server.py
```

## Testy

```
PYTHONDONTWRITEBYTECODE=1 python3 -m pytest -q -p no:cacheprovider services/files/tests packages/core/tests
```

<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- Support: support@danaco-group.pl -->
