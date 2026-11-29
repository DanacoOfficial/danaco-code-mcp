<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
<p align="center">
<picture>
  <source media="(prefers-color-scheme: dark)" srcset=".github/assets/banner-dark.png">
  <img src=".github/assets/banner.png" alt="Danaco Code MCP" width="100%">
</picture>
</p>

> **About.** danaco-code-mcp: Danaco MCP tool package for Danaco Code CLI — shared core and a single Danaco MCP server. Part of [Danaco Official](https://github.com/DanacoOfficial), owned by Danaco Holding Group sp. z o.o. The documentation below is written in Polish.

# danaco-code-mcp — pakiet narzędzi MCP Danaco dla Danaco Code CLI

Monorepo narzędzi MCP Danaco. Każdy program to osobny podkatalog (podsystem), a wspólny rdzeń leży w `core/`. Entrypoint
`build/danaco_mcp.py` łączy programy w jeden serwer MCP `Danaco` (narzędzia `mcp__Danaco__<Narzędzie>`).

## Programy

| Katalog | Program | Narzędzia |
|---|---|---|
| `shell/` | Danaco Shell | `Bash`, `Jobs`, `Monitor`, `PowerShell` |
| `files/` | Danaco Files | `Read`, `Write`, `Edit`, `NotebookEdit`, `Stat`, `SearchFile`, `SearchContent` |
| `web/` | Danaco Web | `Fetch`, `SearchWeb` |
| `tasks/` | Danaco Tasks | `TaskCreate`, `TaskGet`, `TaskList`, `TaskUpdate` |
| `session/` | Danaco Session | `Report`, `Status` |
| `programs/` | Danaco Programs | `SearchPrograms`, `ProgramsCatalog`, `ProgramsDescribe`, `ProgramsRun`, `Programs<Kategoria>` (16) |
| `vm/` | Danaco Vm | `VmCatalog`, `Vm<Pula><Operacja>` (Windows, Android, Linux, DesignStudio; 42) |
| `cron/` | Danaco Cron | `CronCreate`, `CronList`, `CronDelete` |
| `lsp/` | Danaco Lsp | `Lsp`, `SearchCode` |
| `git/` | Danaco Git | `GitStatus`, `GitDiff`, `GitLog`, `GitShow`, `GitBranch`, `GitCommit` |
| `agents/` | Danaco Agents | port wstrzymany; narzędzia agentów działają na serwerze `danaco-agents-mcp` (`deploy/README.md`, sekcja „Procedura”) |

## Narzędzia natywne (`native/`)

Katalog `native/` zawiera natywne narzędzia Danaco Code CLI w TypeScript uruchamianym przez Bun: 121 narzędzi w 15 programach
(`safety`, `files`, `terminal`, `web`, `tasks`, `session`, `agents`, `programs`, `vm`, `cron`, `lsp`, `git`, `verify`, `prompt-query`,
`prompt-assist`) na wspólnym
rdzeniu `native/core`. Są narzędziami bratnimi serwera MCP: kod MCP pozostaje bez zmian i jest specyfikacją zachowania, a narzędzia
natywne nie są jeszcze wbudowane w Danaco Code CLI.

- Każde wywołanie działa w tle i wraca natychmiast; wynik jest doręczany zdarzeniem, bez narzędzi i parametrów oczekiwania.
- W kontekście najwyżej 1000 znaków wyniku; pełny wynik zawsze w `$DANACO_SESSION/native/results/`.
- Zmiany i usunięcia: plan i wykonanie, alarm przed ingerencją poza cel, kontrola po zapisie z wycofaniem, `Undo`, kosz sesji.
- Zmiany nazw względem MCP: `Jobs` zmienia nazwę na `Work`, a program `shell` na `terminal`; 20 nowych narzędzi (rodziny `Test`, `Evidence`, `Code`,
  `Session` oraz `Delete`, `GitCheckpoint`, `GitStage`, `GitReview`, `AgentWorkflow`, `AgentHandback`, `AgentWait`, `AgentReview`,
  `AgentMerge`, `TaskDispatch`) i `Undo`.
- Narzędzia Operatora: `PromptQuery` (kolejka promptów wydawanych agentowi po zakończonej turze) i `PromptAssist` (asystent redakcji
  promptów). Polecenia zmieniające wymagają roli Operatora rdzenia (`native.operator(...)`); stan obu programów w katalogu sesji
  jest ścieżką chronioną, a ich polecenia konsolowe są odrzucane przez strażnicę terminala.
- Polecenia czekające wykrywa jeden analizator składniowy rdzenia (`native/core/waitrules.ts`), wspólny dla `Bash`, `PowerShell`,
  `CronCreate`, `ProgramsRun`, `TestRun`, `EvidenceRecord` i `Vm*Exec`.
- Rejestr zbiorczy i połączenia między programami: `native/index.ts`; wykaz narzędzi, zasady i polecenia testów: `native/README.md`.
- Testy: `cd native && bun install --frozen-lockfile && bun test && bun run typecheck && bun run check`.

## Usługa zdalna (`remote/`)

Katalog `remote/` zawiera sieciową usługę MCP programów Danaco dla użytkowników Danaco Code CLI (MCP Streamable HTTP za bramą danaco-code, klucz usługi,
przekazywanie plików). Użytkownik zdalny widzi wyłącznie narzędzia programów (`SearchPrograms`, `ProgramsCatalog`, `ProgramsDescribe`, `ProgramsRun`,
`Programs<Kategoria>`) i narzędzia maszyn wirtualnych (`VmCatalog`, `Vm<Pula><Operacja>`); programy działają w jednorazowych maszynach wirtualnych Danaco
na istniejącym mechanizmie programu `vm`, a dysk i powłoka serwera nie są udostępniane. Punkt wejścia: `build/danaco_remote.py`; opis: `remote/README.md` i
`docs/remote/`. Serwer sesji lokalnych (`build/danaco_mcp.py`) działa bez zmian.

## Rdzeń i kontrakty

- `core/danaco_core` (core v1.2): protokół MCP, guard, środowisko i `DANACO_SESSION`, zasoby, dziennik, cache, `registry`
  (`ProgramInfo`, `AggregateServer`), `naming` (reguły nazw, kontrola kolizji), `preview` (podgląd operatora). Opis: `core/README.md`.
- Kontrakt programu: `docs/contracts/program-v1.md`. Taksonomia nazw: `docs/naming-taxonomy.md`.

## Podgląd operatora

Narzędzia zapisują zdarzenia podglądu (procesy, wyszukiwania, zmiany plików z diffem, git, sieć, zadania, maszyny) do katalogu
`preview` w `$DANACO_SESSION` (`events.jsonl`, `<rodzaj>.json`, `diffs/`); widok Markdown: zasób `danaco://session/preview`.

## Bash

Polecenia pierwszego planu działają w sesji bash (stan przechodzi między wywołaniami), do `timeout_s` (domyślnie 120 s, najwyżej
600 s); dłuższe polecenie nie jest przerywane i działa dalej w tle jako zadanie `Jobs`. Szczegóły: `shell/README.md`.

## Bramka i wdrożenie

- `scripts/gate.sh` — testy rdzenia i programów (osobne procesy), kontrola nazw, start serwera i `tools/list`.
- `deploy/danaco_code_mcp_deploy.py --check` — plan wdrożenia; `--apply` w sesji uwierzytelnionej przez Danaco Official
  (`deploy/README.md`).

## Nagłówek producenta

Pliki zapisane narzędziami `Write`, `Edit` i `NotebookEdit` w formatach z komentarzem dostają trzy wiersze nagłówka producenta
(`Copyright (c) {rok} Danaco Official | Danaco Holding Group Sp. z o.o.`, odnośnik do licencji, kontakt); rok to rok UTC pierwszego
wstawienia. Nagłówek nie powstaje, gdy w pierwszych 10 wierszach jest już `Danaco Holding Group Sp. z o.o.`, `Copyright` albo
`SPDX-License-Identifier` (cudzy nagłówek licencyjny zostaje nietknięty); stare oznaczenie agenta i para `Copyright` + SPDX z projektu
Danaco Nurt są zastępowane nagłówkiem. Pliki JSON, CSV, binarne i notatniki zostają bez zmian, bez pól `_danaco` i plików `*.danaco.txt`.

`python3 scripts/danaco-header --check ŚCIEŻKA…` wypisuje pliki wymagające zmiany (kod wyjścia 1), a `--apply` wstawia nagłówek albo migruje
stare oznaczenie. Treść nagłówka jest w jednym miejscu: `HEADER_TEMPLATE` w `files/danaco_files/write_tools.py`. Szczegóły: `files/README.md`.

## Konwencje

- Nazwy narzędzi: PascalCase, pierwszy człon = rodzina pojęciowa (Search, Task, Agent, Vm, Programs, Cron, Git) albo nazwa z listy
  bare (`naming.BARE`); kontrola: `python3 build/naming_check.py --list`.
- Zmienne środowiskowe: `DANACO_CODE_CLI_*` (pełna) i `DANACO_*` (krótka); forma `DCC_*` przejściowo do etapu zmiennych.
- Identyfikatory kodu po angielsku; teksty dla modelu i dokumentacja po polsku.

Repozytorium zdalne: GitHub `DanacoGroup/danaco-code-mcp` (prywatne).
