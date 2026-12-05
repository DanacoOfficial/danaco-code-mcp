<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
<!-- -->
<!-- Module:           README.md -->
<!-- Responsibility:   Documents README.md. -->
<!-- Dependencies:     none -->
<!-- Author:           Danaco Official -->
<!-- Version:          1.0.0, 2026-12-05 -->
<!-- License:          see the LICENSE file or https://www.danaco-group.pl -->
<p align="center">
<picture>
  <source media="(prefers-color-scheme: dark)" srcset=".github/assets/banner-dark.png">
  <img src=".github/assets/banner.png" alt="Danaco Code MCP" width="100%">
</picture>
</p>

> **About.** danaco-code-mcp: Danaco MCP tool package for Danaco Code CLI — shared core and a single Danaco MCP server. Part of [Danaco Official](https://github.com/DanacoOfficial), owned by Danaco Holding Group sp. z o.o. The documentation below is written in Polish.

# danaco-code-mcp — pakiet narzędzi MCP Danaco dla Danaco Code CLI

Repozytorium usługi o profilu `usluga` (standard projektów Danaco, rozdział 2.3): jedna wdrażana usługa, serwer MCP `Danaco`
(narzędzia `mcp__Danaco__<Narzędzie>`), złożona z programów w `services/<program>/` i ze wspólnego rdzenia `packages/core/`.
Punkt wejścia serwera: `services/server/src/mcp_server.py`.

## Układ repozytorium

```text
packages/core/             wspólny rdzeń danaco_core: protokół MCP, guard, środowisko, zasoby, dziennik, rejestr, nazewnictwo
services/<program>/        program narzędzi: src/danaco_<program>/, tests/, README.md, program.md
services/server/           punkt wejścia serwera Danaco (mcp_server.py) i kontrola nazw narzędzi (check_tool_names.py)
services/remote/           usługa zdalna programów Danaco (punkt wejścia remote_server.py)
deploy/                    wdrożenie serwera na hoście (danaco_code_mcp_deploy.py), servers.tsv, pliki usługi zdalnej
docs/                      architecture/ (kontrakt programu, taksonomia nazw, usługa zdalna), runbooks/, conventions/
tests/                     testy przekrojowe: integration/ (wdrożenie), standard/, verify/, repository/
tools/                     gate.sh (bramka testów), danaco-header, standard/ (kontrola standardu), verify/ (weryfikacja lokalna), ci/
.github/ .githooks/        przypisania przeglądu, szablony, konfiguracja kontroli; haki pre-commit i pre-push
```

## Programy

| Katalog | Program | Narzędzia |
|---|---|---|
<<<<<<< HEAD
| `services/shell/` | Danaco Shell | `Bash`, `Jobs`, `Monitor`, `PowerShell` |
| `services/files/` | Danaco Files | `Read`, `Write`, `Edit`, `NotebookEdit`, `Stat`, `SearchFile`, `SearchContent` |
| `services/web/` | Danaco Web | `Fetch`, `SearchWeb` |
| `services/tasks/` | Danaco Tasks | `TaskCreate`, `TaskGet`, `TaskList`, `TaskUpdate` |
| `services/session/` | Danaco Session | `Report`, `Status` |
| `services/programs/` | Danaco Programs | `SearchPrograms`, `ProgramsCatalog`, `ProgramsDescribe`, `ProgramsRun`, `Programs<Kategoria>` (16) |
| `services/vm/` | Danaco Vm | `VmCatalog`, `Vm<Pula><Operacja>` (Windows, Android, Linux, DesignStudio; 42) |
| `services/cron/` | Danaco Cron | `CronCreate`, `CronList`, `CronDelete` |
| `services/lsp/` | Danaco Lsp | `Lsp`, `SearchCode` |
| `services/git/` | Danaco Git | `GitStatus`, `GitDiff`, `GitLog`, `GitShow`, `GitBranch`, `GitCommit`, `GitRepositoryCreate`, `ProjectVerify` |
| `services/agents/` | Danaco Agents | narzędzia `AgentStart`, `AgentResult`, `AgentSend`, `AgentStop`, `AgentList` (opis: `services/agents/program.md`) |
=======
| `shell/` | Danaco Shell | `Bash`, `Jobs`, `Monitor`, `PowerShell` |
| `files/` | Danaco Files | `Read`, `Write`, `Edit`, `NotebookEdit`, `Stat`, `SearchFile`, `SearchContent` |
| `web/` | Danaco Web | `Fetch`, `SearchWeb` |
| `tasks/` | Danaco Tasks | `TaskCreate`, `TaskGet`, `TaskList`, `TaskUpdate` |
| `session/` | Danaco Session | `Report`, `Status` |
| `programs/` | Danaco Programs | `SearchPrograms`, `ProgramsCatalog`, `ProgramsDescribe`, `ProgramsRun`, `Programs<Kategoria>` (16) |
| `vm/` | Danaco Vm | `VmCatalog`, `Vm<Pula><Operacja>` (Windows, Android, Linux, DesignStudio; 42) |
| `cron/` | Danaco Cron | `CronCreate`, `CronList`, `CronDelete` |
| `lsp/` | Danaco Lsp | `Lsp`, `SearchCode` |
| `git/` | Danaco Git | `GitStatus`, `GitDiff`, `GitLog`, `GitShow`, `GitBranch`, `GitCommit`, `GitRepositoryCreate`, `ProjectVerify` |
| `agents/` | Danaco Agents | port wstrzymany; narzędzia agentów działają na serwerze `danaco-agents-mcp` (`deploy/README.md`, sekcja „Procedura”) |
>>>>>>> c2e2837 (fix(verify): complete the template manifest, the Project tool family and the integration of the stage 3 modules)

## Narzędzia natywne

Natywne narzędzia Danaco Code CLI (TypeScript uruchamiany przez Bun) są rozwijane wyłącznie w repozytorium
`DanacoOfficial/danaco-code-cli`, w katalogu `src/tools/native`. To repozytorium nie zawiera ich kopii.

## Usługa zdalna

Katalog `services/remote/` zawiera sieciową usługę MCP programów Danaco dla użytkowników Danaco Code CLI (MCP Streamable HTTP za bramą danaco-code, klucz usługi,
przekazywanie plików). Użytkownik zdalny widzi wyłącznie narzędzia programów (`SearchPrograms`, `ProgramsCatalog`, `ProgramsDescribe`, `ProgramsRun`,
`Programs<Kategoria>`) i narzędzia maszyn wirtualnych (`VmCatalog`, `Vm<Pula><Operacja>`); programy działają w jednorazowych maszynach wirtualnych Danaco
na istniejącym mechanizmie programu `vm`, a dysk i powłoka serwera nie są udostępniane. Punkt wejścia: `services/remote/src/remote_server.py`;
opis: `services/remote/README.md`, `docs/architecture/remote-*.md` i `docs/runbooks/remote-operations.md`; pliki usługi: `deploy/remote/`.

## Rdzeń i kontrakty

- `packages/core/src/danaco_core` (core v1.2): protokół MCP, guard, środowisko i `DANACO_SESSION`, zasoby, dziennik, cache, `registry`
  (`ProgramInfo`, `AggregateServer`), `naming` (reguły nazw, kontrola kolizji), `preview` (podgląd operatora). Opis: `packages/core/README.md`.
- Kontrakt programu: `docs/architecture/program-contract-v1.md`. Taksonomia nazw: `docs/architecture/naming-taxonomy.md`.

## Podgląd operatora

Narzędzia zapisują zdarzenia podglądu (procesy, wyszukiwania, zmiany plików z diffem, git, sieć, zadania, maszyny) do katalogu
`preview` w `$DANACO_SESSION` (`events.jsonl`, `<rodzaj>.json`, `diffs/`); widok Markdown: zasób `danaco://session/preview`.

## Bash

Polecenia pierwszego planu działają w sesji bash (stan przechodzi między wywołaniami), do `timeout_s` (domyślnie 120 s, najwyżej
600 s); dłuższe polecenie nie jest przerywane i działa dalej w tle jako zadanie `Jobs`. Szczegóły: `services/shell/README.md`.

## Testy, kontrole i wdrożenie

- `tools/gate.sh` — testy rdzenia i programów (osobne procesy), testy wdrożenia, kontrola nazw, start serwera i `tools/list`.
- `python3 -I tools/standard/check-project-standard.py --full` — kontrola standardu projektu (naruszeń ma być 0).
- Haki git (`git config core.hooksPath .githooks`): `pre-commit` uruchamia kontrolę standardu na zmianach w indeksie, `pre-push` pełną kontrolę
  standardu; testy programów uruchamia `tools/gate.sh` jednym przebiegiem przed zgłoszeniem zmiany do scalenia.
- `deploy/danaco_code_mcp_deploy.py --check` — plan wdrożenia; `--apply` w sesji uwierzytelnionej przez Danaco Official; `--rollback KOPIA`
  przywraca pliki i dowiązanie instalacji (`deploy/README.md`).

## Nagłówek producenta

Pliki zapisane narzędziami `Write`, `Edit` i `NotebookEdit` w formatach z komentarzem dostają trzy wiersze nagłówka producenta
(`Copyright (c) {rok} Danaco Official | Danaco Holding Group Sp. z o.o.`, odnośnik do licencji, kontakt); rok to rok UTC pierwszego
wstawienia. Nagłówek nie powstaje, gdy w pierwszych 10 wierszach jest już `Danaco Holding Group Sp. z o.o.`, `Copyright` albo
`SPDX-License-Identifier` (cudzy nagłówek licencyjny zostaje nietknięty); stare oznaczenie agenta i para `Copyright` + SPDX z projektu
Danaco Nurt są zastępowane nagłówkiem. Pliki JSON, CSV, binarne i notatniki zostają bez zmian, bez pól `_danaco` i plików `*.danaco.txt`.

`python3 tools/danaco-header --check ŚCIEŻKA…` wypisuje pliki wymagające zmiany (kod wyjścia 1), a `--apply` wstawia nagłówek albo migruje
stare oznaczenie. Treść nagłówka jest w jednym miejscu: `HEADER_TEMPLATE` w `services/files/src/danaco_files/write_tools.py`. Pełny nagłówek
repozytorium (pola Module, Responsibility, Dependencies, Author, Version, License i stopka) wstawia `tools/standard/add-headers.py`.

## Konwencje

- Nazwy narzędzi: PascalCase, pierwszy człon = rodzina pojęciowa (Search, Task, Agent, Vm, Programs, Cron, Git) albo nazwa z listy
  bare (`naming.BARE`); kontrola: `python3 services/server/src/check_tool_names.py --list`.
- Zmienne środowiskowe: `DANACO_CODE_MCP_<OBSZAR>_<PARAMETR>`, opisane w `.env.example` i w rejestrze `VARIABLES` modułu `packages/core/src/danaco_core/config.py`, który jako jedyny czyta środowisko procesu; zmienne platformy (`DANACO_SESSION`, `CLAUDE_*`, `HOME`, `PATH`, `TMPDIR`) zostają bez zmian.
- Nazwy plików, katalogów i identyfikatory po angielsku; komentarze, dokumentacja i opisy narzędzi po polsku.

Repozytorium zdalne: GitHub `DanacoOfficial/danaco-code-mcp` (prywatne).

<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- Support: support@danaco-group.pl -->
