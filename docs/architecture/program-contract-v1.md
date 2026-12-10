<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
<!-- -->
<!-- Module:           docs/architecture/program-contract-v1.md -->
<!-- Responsibility:   Documents program-contract-v1.md. -->
<!-- Dependencies:     none -->
<!-- Author:           Danaco Official -->
<!-- Version:          1.0.0, 2026-12-05 -->
<!-- License:          see the LICENSE file or https://www.danaco-group.pl -->
# Kontrakt programu monorepo (core v1)

| | |
|---|---|
| **Przedmiot** | Sposób, w jaki program monorepo `danaco-code-mcp` dołącza się do serwera MCP `Danaco` |
| **Wersja rdzenia** | `danaco_core.CORE_VERSION = "1"`, wykaz publicznych nazw `danaco_core.API_V1` |
| **Status** | obowiązujący |

## 1. Układ katalogu programu

```text
services/<klucz>/            na przykład services/shell/, services/files/, services/vm/
├─ program.md                manifest: tabela narzędzi (nazwa w programie i nazwa narzędzia), zmienne, zdarzenia podglądu, testy
├─ README.md                 opis programu
├─ src/danaco_<klucz>/       pakiet Pythona
│  ├─ __init__.py
│  ├─ program.py             obowiązkowy: funkcja program() -> danaco_core.registry.ProgramInfo
│  └─ <moduły>.py            kod programu
└─ tests/                    testy programu (pytest, unittest), uruchamiane z korzenia repozytorium
```

Serwer ładuje program, gdy klucz występuje w krotce `PROGRAMS` pliku `services/server/src/mcp_server.py`.

## 2. Zasady importów

1. Program importuje wyłącznie `danaco_core` (`from danaco_core import mcp_core as core`) i własny pakiet (`from danaco_<klucz> import …`).
2. Program nie importuje innego programu. Wspólny kod trafia do rdzenia `packages/core/src/danaco_core`; zmiana publicznego API rdzenia
   podlega zasadom wersji opisanym w `packages/core/README.md`.
3. Moduły programu importuje się z pakietu (`from danaco_shell import jobs`), a nie jako moduły najwyższego poziomu (`import jobs`).

## 3. Funkcja `program()`

```python
from danaco_core import registry

def program() -> registry.ProgramInfo:
    return registry.ProgramInfo(
        key="shell",                    # klucz = nazwa katalogu; zmienna wyłączająca DANACO_CODE_MCP_SHELL_ENABLED=0
        title="Danaco Shell",
        server=SERVER,                  # mcp_core.Server (albo podklasa) z narzędziami pod NAZWAMI PO BUILD (Bash, Jobs, …)
        setup=register_resources,       # opcjonalnie: rejestracja zasobów MCP i stanu, wołana raz przed pętlą stdio
        readers={"jobs": "danaco_shell.jobs"},          # sekcje pulpitu session.json -> moduł z read_state()
        status_renderer="",             # moduł z render_markdown(document) dla danaco://session/status (program session)
        methods=(),                     # dodatkowe metody JSON-RPC programu, np. ("prompts/list", "prompts/get")
        capabilities={},                # zdolności dokładane do initialize, np. {"prompts": {"listChanged": True}}
    )
```

Serwer programu tworzy się wywołaniem `core.Server(nazwa, wersja, narzędzia, instrukcje, area=…, gate=…)`. Klucze słownika narzędzi
i pole `ToolSpec.name` to nazwy narzędzi w zapisie PascalCase. Metoda `serve()` serwera programu nie jest
wołana; pętlę stdio prowadzi `AggregateServer`. Serwer programu obsługuje `tools/call` swoich narzędzi ze swoimi opcjami (obszar,
bramka, `known_errors`, `is_error`, `lint_tools`).

## 4. Nazwy

- Nazwa narzędzia: PascalCase, rodzina z `naming.FAMILIES` albo nazwa z `naming.BARE` (taksonomia nazw, sekcja „Reguły nazewnictwa”). Kontrola: `python3 services/server/src/check_tool_names.py`.
- Opisy i instrukcje odwołują się do innych narzędzi nazwą narzędzia (`Jobs`, `Read`).
- Pola wejścia mają zapis snake_case z wyjątkami wymienionymi w taksonomii nazw (sekcja „Zakazy w nazwie narzędzia”).
- Macierz pól wspólnych rdzenia działa przez `naming.LEGACY_SHORT`; narzędzie bez wpisu dostaje wszystkie pola wspólne.

## 5. Podgląd operatora (`danaco_core.preview`)

Narzędzie zasilające panel z taksonomii nazw (sekcja „Kryterium nadzoru w oknie klienta”) woła `preview.emit(kind, tool, state, target, summary, **pola)`:

| Rodzaj | Kiedy | Pola dodatkowe |
|---|---|---|
| `process` | start, przejście w tło, koniec procesu | `job`, `exit_code`, `tail` (ostatnie wiersze), `elapsed_s`, `task_ref` |
| `search` | po każdym wyszukiwaniu | `hits` (`{"count": n, "first": ["plik:wiersz", …]}`), `pattern`, `path` |
| `change` | po każdej zmianie pliku | `diff_ref` (ścieżka z `preview.store_diff(cel, diff)`), `added`, `removed` |
| `web` | po pobraniu adresu | `status`, `bytes` |
| `task`, `agent`, `vm`, `report`, `git` | zmiana stanu | według potrzeby |

Podgląd nie zmienia wyniku modelu; błąd zapisu podglądu nie przerywa narzędzia.

## 6. Testy i bramka

- `PYTHONDONTWRITEBYTECODE=1 python3 -m pytest -q -p no:cacheprovider services/<klucz>/tests` — testy programu dają kod 0.
- Testy zależne od repozytorium konfiguracji platformy oznacza się pominięciem warunkowym (brak modułu `secrets_guard`).
- `python3 services/server/src/check_tool_names.py` — kod 0.
- `python3 tools/generate-files.py` — aktualizacja indeksu programów w `README.md` i pliku `.env.example` po zmianie narzędzi albo zmiennych.
- `tools/gate.sh` — kod 0 przed zgłoszeniem zmiany do scalenia.

<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- Support: support@danaco-group.pl -->
