# Narzędzia natywne Danaco Code CLI (`native/`)

Katalog zawiera natywne narzędzia Danaco Code CLI w TypeScript uruchamianym przez Bun: 121 narzędzi w 15 programach oraz rdzeń `core`. Serwer MCP w Pythonie (katalogi `agents`, `core`, `cron`, `files`, `git`, `lsp`, `programs`, `session`, `shell`, `tasks`, `vm`, `web` repozytorium) pozostaje bez zmian i jest specyfikacją zachowania. Narzędzia nie są jeszcze wbudowane w Danaco Code CLI; kontrakt jest zgodny z `/danaco-nexus/danaco-projects/danaco-code/src/tools/tool.ts`.

## Układ

| Ścieżka | Zawartość |
|---|---|
| `native/index.ts` | Rejestr zbiorczy: eksport `programs` (program → narzędzia), `tools`, `services`, `createRegistry(env)` i `createNative(opcje)`. |
| `native/services.ts` | Adaptery interfejsów między programami podłączane przez `context.service`. |
| `native/core/` | Rdzeń: kontrakt narzędzia, wykonawca w tle, kanał doręczeń, wynik z limitem znaków, rejestr zadań `work-N`, timer długich zadań, rejestr z kontrolą nazw, strażnica ścieżek, maskowanie, dziennik audytu, pomiary, kontrole nazw, nagłówków i licencji. Opis interfejsu: `native/core/README.md`. |
| `native/safety/` | Wspólne zabezpieczenia operacji zmieniających treść (adresowanie strukturalne, analiza wpływu, plany, migawki, kosz sesji) i narzędzie `Undo`. |
| `native/<program>/` | Programy: `files`, `terminal`, `web`, `tasks`, `session`, `agents`, `programs`, `vm`, `cron`, `lsp`, `git`, `verify`, `prompt-query`, `prompt-assist`. Każdy katalog z narzędziami ma `index.ts` (eksport `tools`), `PROGRAM.md`, `LICENSE` i `tests/`. |
| `native/tests/` | Testy zbiorcze: rejestr, przejście każdego narzędzia przez wykonawcę, połączenia między programami, połączenia programów `prompt-query` i `prompt-assist` (`prompt.test.ts`). |
| `native/bench/` | Pomiar porównawczy z serwerem MCP (`native/bench/README.md`). |
| `native/docs/` | Wymagania (`requirements.md`), mapa zgodności z MCP (`parity.md`), nazwy (`naming.md`), ustalenia przeglądu ze stanem i miejscem w kodzie (`review.md`). |
| `native/LICENSE` | Licencja; treść identyczna z `/danaco-nexus/danaco-projects/danaco-code/LICENSE`. |

Programy importują wyłącznie `native/core` i `native/safety`. Zależności między programami są wąskimi interfejsami pobieranymi przez `context.service`; łączy je wyłącznie `native/index.ts`.

## Zasady wspólne

1. Zawsze w tle. Każde wywołanie przechodzi przez `submit`, wraca natychmiast z identyfikatorem `work-N` i wykonuje się w tle. Tryb pierwszoplanowy nie istnieje.
2. Bez oczekiwania. Nie istnieje narzędzie ani parametr czekający na zadanie; polecenia czekające (`sleep`, `wait`, `tail -f`, `watch`, `read -t`, pętle odpytujące, `cat` bez pliku, `yes` bez odbiorcy, `nc -l`, wstrzymanie w kodzie wbudowanym) są odrzucane (`ERR waiting_command`), podobnie polecenia o nazwie programu albo treści nieustalonej statycznie (`ERR unresolved_program`). Źródłem jest jeden analizator składniowy rdzenia (`native/core/cmdline.ts`, `invocation.ts`, `waitrules.ts`; funkcje `rejectWaitingCommand`, `findWaitingCommand`, `denyWaiting`, `inspectWaiting`), używany przez `Bash`, `PowerShell`, `CronCreate`, `ProgramsRun`, `TestRun`, `EvidenceRecord`, `Vm*Exec` i `SessionPolicy`; `native/safety` udostępnia go bez zmian.
3. Samoczynne doręczenie. Wynik trafia do agenta zdarzeniem `result` kanału doręczeń, bez dodatkowego wywołania.
4. Timer długich zadań. Zadanie dłuższe niż 60 s (próg `DANACO_TOOLS_CORE_WORK_TIMER_THRESHOLD_MS`) samo rejestruje timer: zdarzenie `timer`, potem okresowo `status`, na końcu `result`.
5. Tani wynik. W kontekście najwyżej 1000 znaków (parametr `max_chars` w wywołaniu); pełny wynik zawsze w `$DANACO_SESSION/native/results/work-N.txt`, a wynik ucięty kończy wiersz `[pominięto N zn.; pełny wynik: /ścieżka/bezwzględna]`.
6. Zapis wyłącznie w `$DANACO_SESSION/native/`; pliki projektu zmieniają tylko narzędzia zapisu.
7. Zmiana i usuwanie treści (`Edit`, `Write`, `NotebookEdit`, `Delete`, `CodeRename`, `AgentMerge`, polecenia `Bash` i `PowerShell` o tym samym skutku): operacja masowa i usunięcie w dwóch krokach (`plan`, potem `apply` z identyfikatorem planu), alarm przed zapisem przy ingerencji poza wskazany cel (kontynuacja wymaga `intended`), kontrola składni i diagnostyki po zapisie z samoczynnym wycofaniem, wykaz pozostawionych odwołań, migawka i dziennik operacji w katalogu sesji, cofnięcie przez `Undo`, usuwanie wyłącznie do kosza sesji.
8. Nazwy według `docs/naming-taxonomy.md`: PascalCase, rodziny `Search`, `Task`, `Agent`, `Vm`, `Programs`, `Cron`, `Git`, `Test`, `Evidence`, `Code`, `Session` oraz lista nazw bez rodziny. Narzędzie MCP `Jobs` nosi nazwę `Work`, program `shell` nazwę `terminal`.
9. Każdy plik kodu zaczyna się nagłówkiem (wiersz `#!` jest jedynym dopuszczalnym wierszem przed nim):

```
// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0
```

10. Każdy katalog z narzędziami ma plik `LICENSE`: wiersz wymieniający objęte narzędzia i treść `native/LICENSE`.

## Użycie rejestru zbiorczego

```ts
import { createNative } from "/danaco-nexus/danaco-projects/danaco-code-mcp/native/index.ts";

const native = createNative({ env: process.env, cwd: process.cwd(), channel });
const receipt = native.submit("Bash", { command: "make build" }); // { accepted: true, id: "work-1", … }
// wynik: channel.deliver({ type: "result", id: "work-1", text, resultPath, … })
await native.shutdown();
```

`createNative` tworzy rejestr, wykonawcę i interfejsy między programami (terminy zadań `Cron*` i zadań odroczonych wznawia rdzeń) i zwraca `registry`, `executor`, `work`, `submit`, `operator`, `isOperatorWork`, `promptRelease`, `attach(kanał)` oraz `shutdown()`. Wywołania należy przyjmować przez `native.submit` (zapisuje wejście dla `Work rerun`). Opcje: `env` (wymaga `DANACO_SESSION`), `cwd`, `clock`, `channel`, `permission` (bramka uprawnień), `permissionPreview` (podgląd bramki dla `SessionPolicy`), `secrets`, `origin` (stały identyfikator rozmowy Code CLI; bez niego zadania utracone są zgłaszane jako obce), `services` (interfejsy dostarczane przez Code CLI: `usage`, `hooks`, `vm_client`, `prompt_assist_model`, `prompt_assist_main_context`, `prompt_assist_window`). `DANACO_TOOLS_WEB_SEARCH_ENABLED=0` usuwa `SearchWeb` z rejestru.

### Rola Operatora, PromptQuery i PromptAssist

```ts
native.operator("PromptQuery", { action: "add", content: "Uruchom testy" });   // polecenie wpisane przez Operatora
native.operator("PromptAssist", { action: "compose", content: "…" });          // czynność Operatora w oknie bocznym
const outcome = await native.promptRelease.turnEnded({ turn_id: "tura-42" });  // po raporcie końcowym tury
```

- `native.operator(narzędzie, wejście)` przyjmuje wywołanie z rolą Operatora rdzenia (`executor.submit(…, { role: "operator" })`). Code CLI wywołuje tę metodę wyłącznie na skutek czynności Operatora; wywołania modelu idą przez `native.submit` i roli nie mają, więc dostają `ERR operator_required`. Pole `role` w wejściu narzędzia jest odrzucane jako nieznane.
- `native.isOperatorWork(id)` wskazuje zadania przyjęte z rolą Operatora: ich zdarzenia należą do Operatora (okno boczne, konsola), nie do kontekstu agenta.
- `native.promptRelease.turnEnded(...)` wydaje najwyżej jedną pozycję kolejki po zakończonej turze. Wiadomość dociera kanałem doręczeń jako zdarzenie `operator` (`executor.operatorMessage`), tak samo jak prompt zatwierdzony w `PromptAssist` z `target main`.
- `PromptAssist` z `target queue` dodaje pozycję do kolejki `PromptQuery` (interfejs `prompt_assist_queue`). Narzędzia sprawdzające asystenta (`prompt_assist_tools`: wyłącznie narzędzia rejestru o skutku `read` albo `network`) są wywoływane przez wykonawcę, a ich zdarzenia nie trafiają do agenta głównego.
- Ochrona stanu Operatora: `createNative` dopisuje `$DANACO_SESSION/native/prompt-query` i `$DANACO_SESSION/native/prompt-assist` do ścieżek chronionych strażnicy (`DANACO_TOOLS_FILES_PATHS_PROTECTED`), więc narzędzia plików i polecenia terminala wymieniające te ścieżki kończą się `ERR protected_path`. Strażnica terminala odrzuca uruchomienie `prompt-query/cli.ts` i `prompt-assist/cli.ts` (`ERR operator_required`), także przez `ProgramsRun`; same polecenia konsolowe wymagają ponadto terminala Operatora.

### Interfejsy między programami

| Nazwa | Dostawca | Odbiorcy |
|---|---|---|
| `agents` | `agents` | `AgentWorkflow`, `AgentWait`, `TaskDispatch`, `AgentReview`, `AgentMerge`, `TaskGet`, `Status` |
| `tasks` | `tasks` | `AgentStart`, `TaskDispatch`, `EvidenceVerify`, `Status`, `Report` |
| `verify` | `verify` | `TaskGet`, `TaskUpdate`, `Status`, `Report` |
| `git` | `git` | `AgentStop`, `Report` |
| `lsp` | `lsp` | `CodeRename`, `Write`, `Edit`, `NotebookEdit` |
| `reads`, `files` | `files` | `Write`, `Edit`, `NotebookEdit` (wymóg odczytu przed zmianą); `CodeProfile` (wykaz plików) |
| `terminal` | `terminal` | `Work` (sesje terminala), `ProgramsRun` (strażnica poleceń) |
| `work`, `executor` | `terminal/work`, rdzeń | `Work`, `Monitor`; `CronCreate`, `AgentWait` |
| `cost` | `session/operator` | `Status` (sekcja `budget`) |
| `tools` | rejestr | `SessionPolicy` |
| `programs` | `programs` | stan odczytu kart programów |
| `prompt_assist_tools`, `prompt_assist_queue`, `prompt_assist_main_agent` | rejestr zbiorczy (wykonawca, `prompt-query`, kanał wiadomości Operatora) | `PromptAssist` |
| `usage`, `hooks`, `permissions`, `vm_client`, `prompt_assist_model`, `prompt_assist_main_context`, `prompt_assist_window` | Danaco Code CLI (opcje `createNative`) | `SessionCost`, `SessionPolicy`, narzędzia `Vm*`, `PromptAssist` |

Interfejs wymagający kontekstu wywołania powstaje funkcją `contextual` rdzenia: `context.service` zwraca go związanego z zadaniem narzędzia, które o niego prosi.

## Narzędzia

Polecenia wybiera parametr `action` (w `Lsp`: `operation`); „—” oznacza narzędzie o jednej operacji. Parametry, różnice względem MCP i ulepszenia opisuje `PROGRAM.md` katalogu narzędzia.

| Narzędzie | Program | Polecenia | Licencja |
|---|---|---|---|
| `Undo` | `safety` | `last`, `operation`, `file`, `list`, `show` | `native/safety/LICENSE` |
| `Read` | `files` | — | `native/files/LICENSE` |
| `SearchFile` | `files` | — | `native/files/LICENSE` |
| `SearchContent` | `files` | — | `native/files/LICENSE` |
| `Stat` | `files` | — | `native/files/LICENSE` |
| `Write` | `files` | — | `native/files/write/LICENSE` |
| `Edit` | `files` | `edit`, `plan`, `apply` | `native/files/write/LICENSE` |
| `NotebookEdit` | `files` | `read`, `replace`, `insert`, `delete`, `move`, `copy`, `clear_outputs`, `normalize`, `export`, `ops`, `apply` | `native/files/write/LICENSE` |
| `Delete` | `files` | `plan`, `apply`, `restore`, `list` | `native/files/delete/LICENSE` |
| `Bash` | `terminal` | — | `native/terminal/LICENSE` |
| `PowerShell` | `terminal` | — | `native/terminal/LICENSE` |
| `Work` | `terminal` | `list`, `status`, `output`, `result`, `stop`, `rerun`, `purge`, `sessions`, `timers`, `pause`, `resume`, `limits`, `priority` | `native/terminal/work/LICENSE` |
| `Monitor` | `terminal` | `subscribe`, `list`, `cancel` | `native/terminal/work/LICENSE` |
| `Fetch` | `web` | — | `native/web/LICENSE` |
| `SearchWeb` | `web` | — | `native/web/LICENSE` |
| `TaskCreate` | `tasks` | — | `native/tasks/LICENSE` |
| `TaskGet` | `tasks` | — | `native/tasks/LICENSE` |
| `TaskList` | `tasks` | — | `native/tasks/LICENSE` |
| `TaskUpdate` | `tasks` | `update`, `plan`, `apply`, `restore` | `native/tasks/LICENSE` |
| `TaskDispatch` | `tasks` | `plan`, `run`, `resume`, `status`, `list`, `stop` | `native/tasks/dispatch/LICENSE` |
| `Report` | `session` | `render`, `add`, `show`, `stats`, `config`, `activity`, `export` | `native/session/LICENSE` |
| `Status` | `session` | — | `native/session/LICENSE` |
| `SessionCost` | `session` | `summary`, `breakdown`, `budget`, `timeline`, `export` | `native/session/operator/LICENSE` |
| `SessionAudit` | `session` | `verify`, `extract`, `denials`, `anomalies`, `stats`, `anchor`, `export` | `native/session/operator/LICENSE` |
| `SessionPolicy` | `session` | `check`, `batch`, `paths`, `rules` | `native/session/operator/LICENSE` |
| `AgentStart` | `agents` | — | `native/agents/LICENSE` |
| `AgentResult` | `agents` | — | `native/agents/LICENSE` |
| `AgentSend` | `agents` | — | `native/agents/LICENSE` |
| `AgentStop` | `agents` | — | `native/agents/LICENSE` |
| `AgentList` | `agents` | — | `native/agents/LICENSE` |
| `AgentWorkflow` | `agents` | `run`, `plan`, `resume`, `status`, `list`, `stop` | `native/agents/orchestration/LICENSE` |
| `AgentWait` | `agents` | `register`, `status`, `list`, `cancel` | `native/agents/orchestration/LICENSE` |
| `AgentHandback` | `agents` | `submit`, `expect`, `read`, `schema`, `list` | `native/agents/review/LICENSE` |
| `AgentReview` | `agents` | `start`, `combine`, `show`, `list` | `native/agents/review/LICENSE` |
| `AgentMerge` | `agents` | `preview`, `apply`, `diff` | `native/agents/review/LICENSE` |
| `SearchPrograms` | `programs` | — | `native/programs/LICENSE` |
| `ProgramsCatalog` | `programs` | — | `native/programs/LICENSE` |
| `ProgramsDescribe` | `programs` | — | `native/programs/LICENSE` |
| `ProgramsRun` | `programs` | — | `native/programs/LICENSE` |
| `Programs3d` | `programs` | — | `native/programs/LICENSE` |
| `ProgramsAi` | `programs` | — | `native/programs/LICENSE` |
| `ProgramsAudio` | `programs` | — | `native/programs/LICENSE` |
| `ProgramsCode` | `programs` | — | `native/programs/LICENSE` |
| `ProgramsOwn` | `programs` | — | `native/programs/LICENSE` |
| `ProgramsData` | `programs` | — | `native/programs/LICENSE` |
| `ProgramsDevops` | `programs` | — | `native/programs/LICENSE` |
| `ProgramsDiagnostics` | `programs` | — | `native/programs/LICENSE` |
| `ProgramsDocuments` | `programs` | — | `native/programs/LICENSE` |
| `ProgramsGraphics` | `programs` | — | `native/programs/LICENSE` |
| `ProgramsImages` | `programs` | — | `native/programs/LICENSE` |
| `ProgramsMobile` | `programs` | — | `native/programs/LICENSE` |
| `ProgramsSecurity` | `programs` | — | `native/programs/LICENSE` |
| `ProgramsTests` | `programs` | — | `native/programs/LICENSE` |
| `ProgramsVideo` | `programs` | — | `native/programs/LICENSE` |
| `ProgramsWeb` | `programs` | — | `native/programs/LICENSE` |
| `VmCatalog` | `vm` | — | `native/vm/LICENSE` |
| `VmLinuxInfo` | `vm` | — | `native/vm/LICENSE` |
| `VmLinuxStatus` | `vm` | — | `native/vm/LICENSE` |
| `VmLinuxStart` | `vm` | — | `native/vm/LICENSE` |
| `VmLinuxStop` | `vm` | — | `native/vm/LICENSE` |
| `VmLinuxExec` | `vm` | — | `native/vm/LICENSE` |
| `VmLinuxUpload` | `vm` | — | `native/vm/LICENSE` |
| `VmLinuxGet` | `vm` | — | `native/vm/LICENSE` |
| `VmWindowsInfo` | `vm` | — | `native/vm/LICENSE` |
| `VmWindowsStatus` | `vm` | — | `native/vm/LICENSE` |
| `VmWindowsStart` | `vm` | — | `native/vm/LICENSE` |
| `VmWindowsStop` | `vm` | — | `native/vm/LICENSE` |
| `VmWindowsExec` | `vm` | — | `native/vm/LICENSE` |
| `VmWindowsUpload` | `vm` | — | `native/vm/LICENSE` |
| `VmWindowsGet` | `vm` | — | `native/vm/LICENSE` |
| `VmWindowsScreenshot` | `vm` | — | `native/vm/LICENSE` |
| `VmWindowsInput` | `vm` | — | `native/vm/LICENSE` |
| `VmAndroidInfo` | `vm` | — | `native/vm/LICENSE` |
| `VmAndroidStatus` | `vm` | — | `native/vm/LICENSE` |
| `VmAndroidStart` | `vm` | — | `native/vm/LICENSE` |
| `VmAndroidStop` | `vm` | — | `native/vm/LICENSE` |
| `VmAndroidExec` | `vm` | — | `native/vm/LICENSE` |
| `VmAndroidUpload` | `vm` | — | `native/vm/LICENSE` |
| `VmAndroidGet` | `vm` | — | `native/vm/LICENSE` |
| `VmAndroidScreenshot` | `vm` | — | `native/vm/LICENSE` |
| `VmAndroidInput` | `vm` | — | `native/vm/LICENSE` |
| `VmAndroidInstall` | `vm` | — | `native/vm/LICENSE` |
| `VmAndroidRun` | `vm` | — | `native/vm/LICENSE` |
| `VmAndroidUi` | `vm` | — | `native/vm/LICENSE` |
| `VmAndroidLogcat` | `vm` | — | `native/vm/LICENSE` |
| `VmDesignStudioInfo` | `vm` | — | `native/vm/LICENSE` |
| `VmDesignStudioStatus` | `vm` | — | `native/vm/LICENSE` |
| `VmDesignStudioStart` | `vm` | — | `native/vm/LICENSE` |
| `VmDesignStudioStop` | `vm` | — | `native/vm/LICENSE` |
| `VmDesignStudioExec` | `vm` | — | `native/vm/LICENSE` |
| `VmDesignStudioUpload` | `vm` | — | `native/vm/LICENSE` |
| `VmDesignStudioGet` | `vm` | — | `native/vm/LICENSE` |
| `VmDesignStudioScreenshot` | `vm` | — | `native/vm/LICENSE` |
| `VmDesignStudioInput` | `vm` | — | `native/vm/LICENSE` |
| `VmDesignStudioSheet` | `vm` | — | `native/vm/LICENSE` |
| `VmDesignStudioRender` | `vm` | — | `native/vm/LICENSE` |
| `VmDesignStudioPreview` | `vm` | — | `native/vm/LICENSE` |
| `VmDesignStudioProfile` | `vm` | — | `native/vm/LICENSE` |
| `CronCreate` | `cron` | `create`, `run`, `tick` | `native/cron/LICENSE` |
| `CronList` | `cron` | — | `native/cron/LICENSE` |
| `CronDelete` | `cron` | `delete`, `pause`, `resume` | `native/cron/LICENSE` |
| `Lsp` | `lsp` | `definition`, `references`, `hover`, `document_symbols`, `workspace_symbols`, `diagnostics`, `rename`, `implementations`, `type_definition`, `call_hierarchy`, `code_actions`, `servers` | `native/lsp/LICENSE` |
| `SearchCode` | `lsp` | — | `native/lsp/LICENSE` |
| `CodeRename` | `lsp` | `plan`, `apply` | `native/lsp/code/LICENSE` |
| `CodeProfile` | `lsp` | `show`, `refresh` | `native/lsp/code/LICENSE` |
| `GitStatus` | `git` | — | `native/git/LICENSE` |
| `GitDiff` | `git` | — | `native/git/LICENSE` |
| `GitLog` | `git` | — | `native/git/LICENSE` |
| `GitShow` | `git` | — | `native/git/LICENSE` |
| `GitBranch` | `git` | `list`, `create`, `switch`, `delete`, `rename`, `worktree_add`, `worktree_list`, `trash_list`, `trash_purge` | `native/git/LICENSE` |
| `GitCommit` | `git` | — | `native/git/LICENSE` |
| `GitCheckpoint` | `git` | `create`, `list`, `compare`, `restore`, `delete` | `native/git/LICENSE` |
| `GitStage` | `git` | `list`, `add`, `unstage`, `stash_push`, `stash_list`, `stash_apply`, `stash_drop`, `restore` | `native/git/LICENSE` |
| `GitReview` | `git` | — | `native/git/LICENSE` |
| `TestRun` | `verify` | `run`, `failed`, `show`, `list` | `native/verify/LICENSE` |
| `TestGate` | `verify` | `check`, `policy`, `show` | `native/verify/LICENSE` |
| `EvidenceRecord` | `verify` | `record`, `list`, `revoke` | `native/verify/LICENSE` |
| `EvidenceVerify` | `verify` | `check`, `refresh` | `native/verify/LICENSE` |
| `CodeAnalyze` | `verify` | `check`, `show`, `format`, `tools` | `native/verify/LICENSE` |
| `PromptQuery` | `prompt-query` | `count`, `list`, `show`, `add`, `edit`, `move`, `first`, `last`, `swap`, `order`, `remove`, `skip`, `requeue`, `clear`, `pause`, `resume` | `native/prompt-query/LICENSE` |
| `PromptAssist` | `prompt-assist` | `status`, `open`, `close`, `compose`, `revise`, `edit`, `approve`, `reject`, `answer`, `list`, `show`, `events` | `native/prompt-assist/LICENSE` |

Nowe narzędzia bez odpowiednika MCP (20): `TestRun`, `TestGate`, `EvidenceRecord`, `EvidenceVerify`, `CodeAnalyze`, `CodeRename`, `CodeProfile`, `Delete`, `GitCheckpoint`, `GitStage`, `GitReview`, `AgentWorkflow`, `AgentHandback`, `AgentWait`, `AgentReview`, `AgentMerge`, `TaskDispatch`, `SessionCost`, `SessionAudit`, `SessionPolicy`. Ponadto `Undo` (program `safety`) oraz narzędzia Operatora `PromptQuery` i `PromptAssist`.

## Pomiar względem serwera MCP

Pomiar `bun native/bench/run.ts` z 19.11.2026 na danaco-nexus (mediana czasu wywołania i liczba znaków wyniku w kontekście; scenariusze w `native/bench/scenarios.json`):

| Scenariusz | MCP | Natywne |
|---|---|---|
| `read-head` | 2,36 ms, 2531 zn. | 0,43 ms, 1158 zn. |
| `read-full` | 5,34 ms, 10115 zn. | 0,50 ms, 1161 zn. |
| `search-content-files` | 5,76 ms, 4329 zn. | 5,46 ms, 959 zn. |
| `search-content-lines` | 5,54 ms, 2801 zn. | 4,51 ms, 1159 zn. |
| `search-file-glob` | 8,87 ms, 5432 zn. | 1,12 ms, 1159 zn. |
| `stat-path` | 0,85 ms, 372 zn. | 0,29 ms, 135 zn. |
| `bash-echo` | 5,37 ms, 55 zn. | 1,91 ms, 23 zn. |
| `bash-output` | 8,98 ms, 4405 zn. | 2,94 ms, 1005 zn. |
| `bash-background` | 260,73 ms, 3001 zn. | 195,23 ms, 22 zn. |
| `work-list` | 1,44 ms, 815 zn. | 0,45 ms, 776 zn. |
| `git-status` | 3,91 ms, 126 zn. | 2,91 ms, 118 zn. |
| `git-diff` | 6,37 ms, 201 zn. | 2,50 ms, 71 zn. |
| `git-log` | 3,73 ms, 126 zn. | 2,48 ms, 78 zn. |
| `status-default` | 5,67 ms, 2195 zn. | 0,73 ms, 377 zn. |
| `task-list` | 0,77 ms, 165 zn. | 0,19 ms, 13 zn. |
| `report-render` | 1,82 ms, 267 zn. | 0,52 ms, 381 zn. |
| `cron-list` | 0,66 ms, 73 zn. | 0,17 ms, 17 zn. |
| `powershell-echo` | 145,50 ms, 55 zn. | 198,34 ms, 24 zn. |

Narzędzia natywne są szybsze w 17 z 18 scenariuszy. `PowerShell` jest wolniejszy, bo każde wywołanie uruchamia nowy proces `pwsh` (rdzeń nie ma procesu żyjącego dłużej niż zadanie); `Report render` zwraca więcej znaków niż MCP. Narzędzia bez odpowiednika MCP oraz narzędzia programów `web`, `vm`, `programs`, `agents`, `lsp` i `verify` nie mają scenariuszy porównawczych.

## Testy i kontrole

```bash
cd /danaco-nexus/danaco-projects/danaco-code-mcp/native
. /etc/profile.d/51-danaco-cache.sh      # zmienne Bun na danaco-nexus
bun install --frozen-lockfile            # typy Bun i TypeScript do kontroli typów
bun test                                 # wszystkie testy
bun test ./tests                         # testy zbiorcze rejestru i połączeń między programami
bun test files                           # testy jednego programu
bun test core --coverage                 # z pokryciem
bun run typecheck                        # tsc --noEmit -p tsconfig.json
bun run check                            # nazwy, nagłówki, licencje (kod wyjścia 1 przy naruszeniu)
bun core/scripts/check.ts names --list   # wykaz program<TAB>narzędzie
bun bench/run.ts --out "$TMPDIR/bench"   # pomiar porównawczy z serwerem MCP
```

Testy używają tymczasowego katalogu sesji w `$TMPDIR`. Testy programów `verify`, `git`, `terminal` i `lsp` uruchamiają programy z `PATH` (`bun`, `git`, `tsc`, `bash`, `pwsh`, `rg`). Test zbiorczy rejestru działa z pustym `PATH`, odmową bramki uprawnień i wyłączonym klientem maszyn, więc nie uruchamia programów zewnętrznych ani maszyn wirtualnych.
