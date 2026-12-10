<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
<!-- -->
<!-- Module:           README.md -->
<!-- Responsibility:   Describes the repository: layout, programs, contracts, checks, deployment, conventions and license. -->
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

> **About.** danaco-code-mcp: Danaco MCP tool package for Danaco Code CLI — shared core and a single Danaco MCP server. Part of [Danaco Official](https://github.com/DanacoOfficial), owned by Danaco Holding Group Sp. z o.o. The documentation below is written in Polish.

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
tests/                     testy przekrojowe: integration/ (wdrożenie), header/ (polecenie danaco-header), standard/, git-test/, repository/
tools/                     gate.sh (bramka testów), danaco-header i header/ (nagłówek producenta), standard/ (kontrola standardu), git-test/ (testy projektu), ci/
.github/ .githooks/        przypisania przeglądu, szablony, konfiguracja kontroli; haki pre-commit i pre-push
```

## Programy

<!-- program-index:start: sekcję generuje tools/generate-files.py -->

Serwer `Danaco` udostępnia 91 narzędzi stałych w 11 programach; pełna nazwa narzędzia w sesji ma postać `mcp__Danaco__<Narzędzie>`. Narzędzia zależne od hosta program rejestruje tylko przy wskazanym wyposażeniu hosta.

| Katalog | Program | Liczba narzędzi stałych | Narzędzia stałe | Narzędzia zależne od hosta |
|---|---|---|---|---|
| `services/shell/` | Danaco Shell | 2 | `Jobs`, `Monitor` | `Nurt` (gdy dostępny jest program nurt), `PowerShell` (gdy dostępny jest program pwsh), `Bash` (tylko przy `DANACO_CODE_MCP_SHELL_BASH=1`) |
| `services/files/` | Danaco Files | 7 | `Read`, `SearchFile`, `SearchContent`, `Stat`, `Write`, `Edit`, `NotebookEdit` | — |
| `services/web/` | Danaco Web | 2 | `Fetch`, `SearchWeb` | — |
| `services/tasks/` | Danaco Tasks | 4 | `TaskCreate`, `TaskGet`, `TaskList`, `TaskUpdate` | — |
| `services/session/` | Danaco Session | 2 | `Report`, `Status` | — |
| `services/agents/` | Danaco Agents | 5 | `AgentStart`, `AgentResult`, `AgentSend`, `AgentStop`, `AgentList` | — |
| `services/programs/` | Danaco Programs | 4 | `SearchPrograms`, `ProgramsCatalog`, `ProgramsDescribe`, `ProgramsRun` | `Programs<Kategoria>`: jedno narzędzie na kategorię katalogu programów hosta |
| `services/vm/` | Danaco Vm | 52 | `VmCatalog`, `VmWindowsInfo`, `VmWindowsStatus`, `VmWindowsStart`, `VmWindowsStop`, `VmWindowsExec`, `VmWindowsUpload`, `VmWindowsGet`, `VmWindowsScreenshot`, `VmWindowsInput`, `VmWindowsArmInfo`, `VmWindowsArmStatus`, `VmWindowsArmStart`, `VmWindowsArmStop`, `VmWindowsArmExec`, `VmWindowsArmUpload`, `VmWindowsArmGet`, `VmWindowsArmScreenshot`, `VmWindowsArmInput`, `VmAndroidInfo`, `VmAndroidStatus`, `VmAndroidStart`, `VmAndroidStop`, `VmAndroidExec`, `VmAndroidUpload`, `VmAndroidGet`, `VmAndroidScreenshot`, `VmAndroidInput`, `VmAndroidInstall`, `VmAndroidRun`, `VmAndroidUi`, `VmAndroidLogcat`, `VmLinuxInfo`, `VmLinuxStatus`, `VmLinuxStart`, `VmLinuxStop`, `VmLinuxExec`, `VmLinuxUpload`, `VmLinuxGet`, `VmDesignStudioInfo`, `VmDesignStudioStatus`, `VmDesignStudioStart`, `VmDesignStudioStop`, `VmDesignStudioExec`, `VmDesignStudioUpload`, `VmDesignStudioGet`, `VmDesignStudioScreenshot`, `VmDesignStudioInput`, `VmDesignStudioSheet`, `VmDesignStudioRender`, `VmDesignStudioPreview`, `VmDesignStudioProfile` | — |
| `services/cron/` | Danaco Cron | 3 | `CronCreate`, `CronList`, `CronDelete` | — |
| `services/lsp/` | Danaco Lsp | 2 | `Lsp`, `SearchCode` | — |
| `services/git/` | Danaco Git | 8 | `GitStatus`, `GitDiff`, `GitLog`, `GitShow`, `GitBranch`, `GitCommit`, `GitRepository`, `GitTest` | — |

| Katalog | Składnik bez narzędzi MCP |
|---|---|
| `services/server/` | Punkt wejścia serwera MCP Danaco |
| `services/remote/` | Usługa zdalna programów Danaco |
| `services/git-test/` | Biblioteka weryfikacji projektu (danaco_git_test) |

<!-- program-index:end -->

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

- `packages/core/src/danaco_core` (core v1): protokół MCP, guard, środowisko i `DANACO_SESSION`, zasoby, dziennik, cache, `registry`
  (`ProgramInfo`, `AggregateServer`), `naming` (reguły nazw, kontrola kolizji), `preview` (podgląd operatora). Opis: `packages/core/README.md`.
- Kontrakt programu: `docs/architecture/program-contract-v1.md`. Reguły nazw narzędzi, programów i zmiennych: `docs/architecture/naming-taxonomy.md`.

## Podgląd operatora

Narzędzia zapisują zdarzenia podglądu (procesy, wyszukiwania, zmiany plików z diffem, git, sieć, zadania, maszyny) do katalogu
`preview` w `$DANACO_SESSION` (`events.jsonl`, `<rodzaj>.json`, `diffs/`); widok Markdown: zasób `danaco://session/preview`.

## Bash

Narzędzie `Bash` jest ukryte, a powłoką agentów jest `Nurt`; zmienna `DANACO_CODE_MCP_SHELL_BASH=1` wystawia je ponownie. `PowerShell`
zostaje wystawiony, gdy host ma program pwsh. Polecenia Bash działają w trwałej sesji bash: katalog roboczy, zmienne, funkcje i aliasy przechodzą między wywołaniami. Pierwszy plan trwa
najwyżej 3 s; dłuższe polecenie nie jest przerywane i działa dalej w tle jako zadanie `job-N`, którym zarządza `Jobs`, a którego wyjście
obserwuje `Monitor`. Pole `timeout_s` ogranicza cały czas zadania. Szczegóły: `services/shell/README.md`.

## Testy, kontrole i wdrożenie

- `tools/gate.sh` — testy rdzenia i programów (osobne procesy), testy przekrojowe, kontrola nazw narzędzi, zgodność plików generowanych,
  start serwera i `tools/list`; kod wyjścia 0 jest warunkiem zgłoszenia zmiany do scalenia.
- `python3 tools/generate-files.py` — zapis plików generowanych: `.env.example` z rejestru zmiennych i sekcji „Programy” tego pliku
  z rejestru programów; opcja `--check` sprawdza ich zgodność bez zapisu.
- `python3 -I tools/standard/check-project-standard.py --full` — kontrola standardu projektu (naruszeń ma być 0).
- Haki git (`git config core.hooksPath .githooks`): `pre-commit` odrzuca zapisy rozmów, sprawdza pliki generowane i uruchamia poziom
  `pre-commit` weryfikacji lokalnej na zmianach w indeksie; `pre-push` odrzuca wypchnięcie do `main`, skanuje wypychane commity programem
  gitleaks i uruchamia pełną kontrolę standardu.
- `deploy/danaco_code_mcp_deploy.py --check` — plan wdrożenia; `--apply` w sesji uwierzytelnionej przez Danaco Official; `--rollback KOPIA`
  przywraca pliki i dowiązanie instalacji (`deploy/README.md`).

## Nagłówek producenta

Narzędzia `Write`, `Edit` i `NotebookEdit` zapisują dokładnie podaną treść i nie wstawiają nagłówka producenta. Nagłówek obsługuje
program kontroli repozytorium:

- brak nagłówka zgłasza kontrola standardu projektu (`tools/standard/check-project-standard.py`, reguła `headers.required`) w haku
  `pre-commit`, w pełnej weryfikacji i w narzędziu `GitTest`;
- pełny nagłówek repozytorium (nota prawna, pola Module, Responsibility, Dependencies, Author, Version, License i stopka) wstawia na żądanie
  `python3 -I tools/standard/add-headers.py --write`;
- trzywierszową notę prawną (`Copyright (c) {rok} Danaco Official | Danaco Holding Group Sp. z o.o.`, odnośnik do licencji, kontakt)
  sprawdza `python3 tools/danaco-header --check ŚCIEŻKA…` (kod wyjścia 1, gdy są pliki do zmiany), a wstawia albo migruje stare
  oznaczenie `--apply`. Reguły i treść noty (`HEADER_TEMPLATE`) leżą w samodzielnym module `tools/header/producer_header.py`.

## Konwencje

- Nazwy narzędzi: PascalCase, pierwszy człon = rodzina pojęciowa (Search, Task, Agent, Vm, Programs, Cron, Git) albo nazwa z listy
  bare (`naming.BARE`); kontrola: `python3 services/server/src/check_tool_names.py --list`.
- Zmienne środowiskowe: `DANACO_CODE_MCP_<OBSZAR>_<PARAMETR>`, opisane w `.env.example` i w rejestrze `VARIABLES` modułu `packages/core/src/danaco_core/config.py`, który jako jedyny czyta środowisko procesu; zmienne platformy (`DANACO_SESSION`, `CLAUDE_*`, `HOME`, `PATH`, `TMPDIR`) zostają bez zmian.
- Nazwy plików, katalogów i identyfikatory po angielsku; komentarze, dokumentacja i opisy narzędzi po polsku.

## Licencja

Oprogramowanie własnościowe Danaco Holding Group Sp. z o.o. Repozytorium jest publicznie widoczne, ale widoczność nie udziela licencji:
zgodnie z warunkami korzystania z GitHub użytkownicy mogą je przeglądać i tworzyć rozwidlenia w serwisie GitHub, a kopiowanie, zmiana,
rozpowszechnianie i użycie poza tymi funkcjami wymaga pisemnej zgody społki. Warunki: plik `LICENSE`; znaki towarowe i składniki osób
trzecich: plik `NOTICE`. Zgłoszenia bezpieczeństwa: plik `SECURITY.md`.

Repozytorium zdalne: GitHub `DanacoOfficial/danaco-code-mcp`.

<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- Support: support@danaco-group.pl -->
