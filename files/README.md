<!-- Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official -->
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
odczytu w sesji albo `expect_sha256`. Tabela nazw, podgląd operatora i moduły: `PROGRAM.md`.

## Uruchomienie

```
printf '%s\n' '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{}}' '{"jsonrpc":"2.0","id":2,"method":"tools/list"}' | python3 build/danaco_mcp.py
```

## Testy

```
PYTHONDONTWRITEBYTECODE=1 python3 -m pytest -q -p no:cacheprovider files/tests core/tests
```
