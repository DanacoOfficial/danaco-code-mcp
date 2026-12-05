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
| **Data** | 2026-11-08 |
| **Autor** | Danaco Agent [danaco-agent-5-0] · Danaco Code CLI |

## 1. Układ katalogu programu

```
<klucz>/                     np. shell/, files/, vm/
├─ program.md                manifest: tabela narzędzi (nazwa w programie → nazwa po build → nazwa źródłowa), zmienne, testy
├─ README.md                 opis programu
├─ danaco_<klucz>/           pakiet Pythona
│  ├─ __init__.py
│  ├─ program.py             OBOWIĄZKOWY: funkcja program() -> danaco_core.registry.ProgramInfo
│  └─ <moduły>.py            kod programu (port modułów źródłowych)
└─ tests/                    testy programu (pytest/unittest), uruchamiane z katalogu repozytorium
```

## 2. Zasady importów

1. Program importuje wyłącznie `danaco_core` (`from danaco_core import mcp_core as core`) i własny pakiet (`from danaco_<klucz> import …`).
2. Program nie importuje innego programu. Wspólny kod trafia do `core/` (zmiana rdzenia wymaga uzgodnienia z sesją główną).
3. Moduły źródłowe w płaskim układzie (`import shell_jobs`) zamienia się na import z pakietu (`from danaco_shell import jobs`).

## 3. Funkcja `program()`

```python
from danaco_core import registry

def program() -> registry.ProgramInfo:
    return registry.ProgramInfo(
        key="shell",                    # klucz = nazwa katalogu; zmienna wyłączająca DANACO_CODE_CLI_TOOLS_SHELL_ENABLED=0
        title="Danaco Shell",
        server=SERVER,                  # mcp_core.Server (albo podklasa) z narzędziami pod NAZWAMI PO BUILD (Bash, Jobs, …)
        setup=register_resources,       # opcjonalnie: rejestracja zasobów MCP i stanu, wołana raz przed pętlą stdio
        readers={"jobs": "danaco_shell.jobs"},          # sekcje pulpitu session.json -> moduł z read_state()
        status_renderer="",             # moduł z render_markdown(document) dla danaco://session/status (program session)
        methods=(),                     # dodatkowe metody JSON-RPC programu, np. ("prompts/list", "prompts/get")
        capabilities={},                # zdolności dokładane do initialize, np. {"prompts": {"listChanged": True}}
    )
```

Serwer programu tworzy się jak w rewizji źródłowej (`core.Server(nazwa, wersja, narzędzia, instrukcje, area=…, gate=…)`), ale
**klucze słownika narzędzi i pole `ToolSpec.name` to nazwy po zbudowaniu** (PascalCase). Metoda `serve()` serwera programu nie jest
wołana; pętlę stdio prowadzi `AggregateServer`. Serwer programu obsługuje `tools/call` swoich narzędzi ze swoimi opcjami (obszar,
bramka, `known_errors`, `is_error`, `lint_tools`).

## 4. Nazwy

- Nazwa po build: PascalCase, rodzina z `naming.FAMILIES` albo nazwa z `naming.BARE` (taksonomia nazw, sekcja „Reguły nazewnictwa”). Kontrola: `python3 services/server/src/check_tool_names.py`.
- Odwołania w opisach i instrukcjach do innych narzędzi piszemy nazwą po build (`Jobs`, `Read`), nie nazwą źródłową (`danaco_shell_job`).
- Pola wejścia (parametry) zachowują nazwy źródłowe (taksonomia nazw, sekcja „Zakazy w nazwie narzędzia”, zakaz zmiany nazw pól wejścia).
- Macierz pól wspólnych rdzenia działa przez `naming.LEGACY_SHORT`; nowe narzędzie bez wpisu dostaje pola wspólne „dla wszystkich”.

## 5. Podgląd operatora (`danaco_core.preview`)

Narzędzie zasilające panel z taksonomii nazw (sekcja „Kryterium nadzoru w oknie klienta”) woła `preview.emit(kind, tool, state, target, summary, **pola)`:

| Rodzaj | Kiedy | Pola dodatkowe |
|---|---|---|
| `process` | start, przejście w tło, koniec procesu | `job`, `exit_code`, `tail` (ostatnie wiersze), `elapsed_s`, `task_ref` |
| `search` | po każdym wyszukiwaniu | `hits` (`{"count": n, "first": ["plik:wiersz", …]}`), `pattern`, `path` |
| `change` | po każdej zmianie pliku | `diff_ref` (ścieżka z `preview.store_diff(cel, diff)`), `added`, `removed` |
| `web` | po pobraniu adresu | `status`, `bytes` |
| `task`, `agent`, `vm`, `report`, `git` | zmiana stanu | wg potrzeby |

Podgląd nie zmienia wyniku modelu; błąd zapisu podglądu nie przerywa narzędzia.

## 6. Testy i bramka

- `PYTHONDONTWRITEBYTECODE=1 python3 -m pytest -q -p no:cacheprovider <klucz>/tests` — testy programu zielone.
- Testy źródłowe przenosi się z `/danaco-nexus/danaco-programs/agents/danaco-mcp/tests` (rewizja `c6985fa7`) z poprawionymi importami i
  nazwami narzędzi; testy zależne od repozytorium konfiguracji oznacza się pominięciem warunkowym (brak `secrets_guard`).
- `python3 services/server/src/check_tool_names.py` — kod 0.
- Uruchomienie serwera: `printf '{"jsonrpc":"2.0","id":1,"method":"tools/list"}\n' | python3 services/server/src/mcp_server.py`.

<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- Support: support@danaco-group.pl -->
