<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
<!-- -->
<!-- Module:           services/server/README.md -->
<!-- Responsibility:   Documents the entry point of the Danaco MCP server and the tool name check. -->
<!-- Dependencies:     none -->
<!-- Author:           Danaco Official -->
<!-- Version:          1.0.0 -->
<!-- License:          see the LICENSE file or https://www.danaco-group.pl -->
# Punkt wejścia serwera MCP Danaco

Katalog zawiera dwa programy:

| Plik | Działanie | Kody wyjścia |
|---|---|---|
| `src/mcp_server.py` | Serwer MCP `Danaco` na stdio. Program dołącza do `sys.path` źródła rdzenia `packages/core/src` i programów `services/<program>/src`, ładuje deklaracje `danaco_<program>.program:program`, rejestruje je w `danaco_core.registry` i obsługuje protokół MCP serwerem zagregowanym `AggregateServer`. | 0 koniec strumienia wejścia, 2 naruszenie reguł nazw narzędzi przy starcie |
| `src/check_tool_names.py` | Kontrola reguł i unikalności nazw narzędzi bez uruchamiania pętli stdio. Opcja `--list` wypisuje pary program i pełna nazwa narzędzia, opcja `--json` wypisuje nazwy według programów. | 0 nazwy poprawne, 1 naruszenia wypisane na stderr |

Program wyłączony zmienną `DANACO_CODE_MCP_<OBSZAR>_ENABLED=0` nie udostępnia narzędzi. Kontrolę nazw i start serwera z odpowiedzią
`tools/list` wykonuje bramka `tools/gate.sh`.

<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- Support: support@danaco-group.pl -->
