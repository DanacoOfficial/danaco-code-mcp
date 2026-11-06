# danaco-code-mcp — pakiet narzędzi MCP Danaco dla Danaco Code CLI

Monorepo narzędzi MCP Danaco. Każdy program to osobny podkatalog (podsystem),
a wspólny rdzeń leży w `core/`. Build agreguje wszystkie programy do jednego
serwera MCP `Danaco` (namespace `mcp__Danaco__<Narzędzie>`).

## Struktura docelowa
- `core/` — wspólny rdzeń: protokół MCP, guard bezpieczeństwa, środowisko
  (wraz z odtwarzaniem `DANACO_SESSION`), zasoby, dziennik, cache.
- `<program>/` — osobne programy per podsystem (files, shell, web, tasks, agents,
  programs, vm-windows, vm-android, vm-linux, vm-studio, cron, lsp, monitor),
  każdy z własnymi modułami i testami.
- `docs/` — pełna dokumentacja projektu.

## Konwencje
- Nazwy narzędzi: PascalCase, forma runtime `mcp__Danaco__<Narzędzie>`; pierwszy
  człon = rodzina pojęciowa (Search, Task, Agent, Vm, Programs, Cron).
- Zmienne środowiskowe: `DANACO_CODE_CLI_*` (pełna) i `DANACO_*` (krótka) — bez `DCC_`.
- Bash: front wykonuje polecenia do 3 s; dłuższe procesy są wymuszane w tło (Jobs).

Repozytorium zdalne: GitHub `DanacoGroup/danaco-code-mcp` (prywatne).
