<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
# Nazwy narzędzi natywnych Danaco Code CLI

Dokument ustala nazwy narzędzi, programów, poleceń i parametrów w katalogu `/danaco-nexus/danaco-projects/danaco-code-mcp/native/`. Jest wiążący dla autorów programów i dla przeglądu. Reguły sprawdza maszynowo kontrola nazw rdzenia (`/danaco-nexus/danaco-projects/danaco-code-mcp/native/core/naming.ts`), uruchamiana przy rejestracji narzędzia oraz poleceniem:

```bash
cd /danaco-nexus/danaco-projects/danaco-code-mcp/native
bun core/scripts/check.ts names          # kod 0 bez naruszeń, 1 z naruszeniami
bun core/scripts/check.ts names --list   # wykaz program<TAB>narzędzie
```

## 1. Reguły nazwy narzędzia

| Nr | Reguła | Przykład poprawny | Przykład błędny |
|---|---|---|---|
| 1 | Zapis PascalCase, jeden człon, wyrażenie `^[A-Z][A-Za-z0-9]*$`, najwyżej 64 znaki | `SearchContent` | `search_content`, `Search-Content` |
| 2 | Bez słów `Danaco`, `Shell`, `Job` w nazwie narzędzia, w nazwie parametru i w opisach (narzędzia, polecenia, parametru); w opisie dopuszczona jest nazwa zmiennej `DANACO_*` i ścieżka pliku | `Work` | `Jobs`, `DanacoRead`, `ShellRun` |
| 3 | Pierwszy człon to rodzina ze słownika (sekcja 2) albo cała nazwa jest na liście nazw bez rodziny (sekcja 3) | `GitStatus`, `Read` | `RepoStatus`, `Grep` |
| 4 | Akronim zapisany jak zwykłe słowo | `Vm`, `Lsp` | `VM`, `LSP` |
| 5 | Rodzina `Search` ma czasownik z przodu, pozostałe rodziny są rzeczownikowe | `SearchWeb`, `TaskCreate` | `WebSearch`, `CreateTask` |
| 6 | Nazwa unikalna we wszystkich programach | — | `Status` zadeklarowane w dwóch programach |
| 7 | Nazwa programu nie wchodzi do nazwy narzędzia | `Read` w programie `files` | `FilesRead` |
| 8 | Słów `Shell` i `Job` nie używa się w opisach narzędzi, parametrów i poleceń widocznych dla agenta (słowo `PowerShell` jest dozwolone) | „zadanie w tle `work-12`” | „job w tle”, „sesja shell” |

## 2. Słownik rodzin

Słownik jest zamknięty; rozszerza go wyłącznie decyzja Operatora.

| Rodzina | Pojęcie | Narzędzia w `native/` | Programy z kodem |
|---|---|---|---|
| `Search` | wyszukiwanie (czasownik z przodu) | `SearchFile`, `SearchContent`, `SearchWeb`, `SearchPrograms`, `SearchCode` | `files`, `web`, `programs`, `lsp` |
| `Task` | zadania sesji | `TaskCreate`, `TaskGet`, `TaskList`, `TaskUpdate`, `TaskDispatch` | `tasks` |
| `Agent` | agenci w tle | `AgentStart`, `AgentResult`, `AgentSend`, `AgentStop`, `AgentList`, `AgentWorkflow`, `AgentWait`, `AgentHandback`, `AgentReview`, `AgentMerge` | `agents` |
| `Vm` | maszyny wirtualne | `VmCatalog`, `Vm<Pula><Operacja>` | `vm` |
| `Programs` | katalog programów | `ProgramsCatalog`, `ProgramsDescribe`, `ProgramsRun`, `Programs<Kategoria>` | `programs` |
| `Cron` | harmonogram | `CronCreate`, `CronList`, `CronDelete` | `cron` |
| `Git` | repozytorium | `GitStatus`, `GitDiff`, `GitLog`, `GitShow`, `GitBranch`, `GitCommit`, `GitCheckpoint`, `GitStage`, `GitReview` | `git` |
| `Test` (nowa) | uruchamianie testów i bramka jakości | `TestRun`, `TestGate` | `verify` |
| `Evidence` (nowa) | dowody wykonania pracy | `EvidenceRecord`, `EvidenceVerify` | `verify` |
| `Code` (nowa) | analiza i przekształcenia kodu | `CodeAnalyze`, `CodeRename`, `CodeProfile` | `verify`, `lsp` |
| `Session` (nowa) | sterowanie i rozliczenie sesji | `SessionCost`, `SessionAudit`, `SessionPolicy` | `session` |
| `Media` (nowa, nadana przez Operatora) | odczyt obrazu, dźwięku i wideo oraz głos | `MediaRead`, `MediaVoice` | `media` |

## 3. Nazwy bez rodziny

Lista zamknięta, 19 nazw: `Read`, `Write`, `Edit`, `Stat`, `NotebookEdit`, `Bash`, `PowerShell`, `Work`, `Monitor`, `Fetch`, `Report`, `Status`, `Lsp` oraz nowe `Delete`, `Undo`, `PromptQuery`, `SubpromAssist`, `SubcorAssist`, `SubverAssist`. Nazwę `PromptQuery` nadał Operator; obowiązuje dosłownie. Nazwy `SubpromAssist`, `SubcorAssist`, `SubverAssist` nadał Operator; obowiązują dosłownie.

| Nazwa | Program | Katalog definicji |
|---|---|---|
| `Read`, `Stat` | `files` | `native/files` |
| `Write`, `Edit`, `NotebookEdit` | `files` | `native/files/write` |
| `Delete` | `files` | `native/files/delete` |
| `Undo` | `safety` | `native/safety` |
| `Bash`, `PowerShell` | `terminal` | `native/terminal` |
| `Work`, `Monitor` | `terminal` | `native/terminal/work` |
| `Fetch` | `web` | `native/web` |
| `Report`, `Status` | `session` | `native/session` |
| `Lsp` | `lsp` | `native/lsp` |
| `PromptQuery` | `prompt-query` | `native/prompt-query` |
| `SubpromAssist` | `sub-assist` | `native/sub-assist` |
| `SubcorAssist` | `sub-assist` | `native/sub-assist/coordinator` |
| `SubverAssist` | `sub-assist` | `native/sub-assist/verifier` |

## 4. Programy

Lista zamknięta, 17 pozycji tabeli: 16 programów z narzędziami w rejestrze oraz rdzeń `core`. Program importuje wyłącznie `native/core` i `native/safety`; zależność od innego programu jest wąskim interfejsem pobieranym przez `context.service`.

| Program | Katalog | Odpowiednik MCP | Podkatalogi z narzędziami |
|---|---|---|---|
| `core` | `native/core` | `core/danaco_core` | — (bez narzędzi w rejestrze) |
| `safety` | `native/safety` | — (nowy) | `Undo` |
| `files` | `native/files` | `files` | `write`, `delete` |
| `terminal` | `native/terminal` | `shell` (zmiana nazwy programu) | `work` |
| `web` | `native/web` | `web` | — |
| `tasks` | `native/tasks` | `tasks` | `dispatch` |
| `session` | `native/session` | `session` | `operator`, `attach`, `workspace`, `checkpoint`, `rewind` |
| `agents` | `native/agents` | `agents` | `orchestration`, `review`, `debug` |
| `programs` | `native/programs` | `programs` | — |
| `vm` | `native/vm` | `vm` | — |
| `cron` | `native/cron` | `cron` | — |
| `lsp` | `native/lsp` | `lsp` | `code` |
| `git` | `native/git` | `git` | — |
| `verify` | `native/verify` | — (nowy, Danaco Verify) | — |
| `prompt-query` | `native/prompt-query` | — (nowy, Danaco PromptQuery) | — |
| `sub-assist` | `native/sub-assist` | — (nowy, Danaco SubAssist) | `coordinator`, `verifier` |
| `media` | `native/media` | — (nowy, Danaco Media) | — |

Program MCP `shell` nosi w `native/` nazwę `terminal` (Danaco Terminal). Nazwa `shell` nie występuje w nazwach katalogów, plików, typów, parametrów ani opisów.

## 5. Nazwa MCP → nazwa natywna

Jedyną zmianą nazwy narzędzia względem MCP jest `Jobs` → `Work`. Pozostałe 97 narzędzi zachowuje nazwę. Kolumna „Nazwa źródłowa” podaje nazwę sprzed przebudowy MCP z manifestów `PROGRAM.md`.

### 5.1 Program `terminal` (MCP `shell`)

| Nazwa MCP | Nazwa natywna | Nazwa źródłowa | Uwagi |
|---|---|---|---|
| `Bash` | `Bash` | `danaco_shell` | parametr `shell` → `session_name`; brak `background`, `run_in_background` |
| `Jobs` | **`Work`** | `danaco_shell_job` | `job_id` → `work_id`, identyfikator `job-N` → `work-N`, polecenie `shells` → `sessions`; brak `wait_any`, `wait_s`, `wait_for`, `until` |
| `Monitor` | `Monitor` | — | `job_id` → `work_id`; brak `wait_s`, `until` |
| `PowerShell` | `PowerShell` | — | brak `background`, `run_in_background` |

### 5.2 Program `files`

| Nazwa MCP | Nazwa natywna | Nazwa źródłowa |
|---|---|---|
| `Read` | `Read` | `danaco_read` |
| `SearchFile` | `SearchFile` | `danaco_glob` |
| `SearchContent` | `SearchContent` | `danaco_grep` |
| `Stat` | `Stat` | — |
| `Write` | `Write` | `danaco_write` |
| `Edit` | `Edit` | `danaco_edit` |
| `NotebookEdit` | `NotebookEdit` | `danaco_notebook_edit` |

### 5.3 Programy `web`, `tasks`, `session`, `agents`, `cron`, `lsp`, `git`

| Program | Nazwa MCP = nazwa natywna |
|---|---|
| `web` | `Fetch`, `SearchWeb` |
| `tasks` | `TaskCreate`, `TaskGet`, `TaskList`, `TaskUpdate` |
| `session` | `Report`, `Status` |
| `agents` | `AgentStart`, `AgentResult`, `AgentSend`, `AgentStop`, `AgentList` |
| `cron` | `CronCreate`, `CronList`, `CronDelete` |
| `lsp` | `Lsp`, `SearchCode` |
| `git` | `GitStatus`, `GitDiff`, `GitLog`, `GitShow`, `GitBranch`, `GitCommit` |

### 5.4 Program `programs`

| Nazwa MCP = nazwa natywna | Uwagi |
|---|---|
| `SearchPrograms`, `ProgramsCatalog`, `ProgramsDescribe` | bez zmian |
| `ProgramsRun` | parametr `keep_job` → `keep_work` |
| `Programs3d`, `ProgramsAi`, `ProgramsAudio`, `ProgramsCode`, `ProgramsOwn`, `ProgramsData`, `ProgramsDevops`, `ProgramsDiagnostics`, `ProgramsDocuments`, `ProgramsGraphics`, `ProgramsImages`, `ProgramsMobile`, `ProgramsSecurity`, `ProgramsTests`, `ProgramsVideo`, `ProgramsWeb` | 16 narzędzi kategorii; kategoria katalogu `danaco` ma nazwę `ProgramsOwn` (zakaz słowa `Danaco`) |

### 5.5 Program `vm`

Nazwa ma postać `Vm<Pula><Operacja>`; pule: `Windows`, `Android`, `Linux`, `DesignStudio`. Parametr MCP `job` (identyfikator sesji maszyny) nosi natywnie nazwę `vm_session`.

| Pula | Operacje (nazwa MCP = nazwa natywna) | Liczba |
|---|---|---|
| — | `VmCatalog` | 1 |
| `Linux` | `VmLinuxInfo`, `VmLinuxStatus`, `VmLinuxStart`, `VmLinuxStop`, `VmLinuxExec`, `VmLinuxUpload`, `VmLinuxGet` | 7 |
| `Windows` | jak `Linux` oraz `VmWindowsScreenshot`, `VmWindowsInput` | 9 |
| `Android` | jak `Windows` oraz `VmAndroidInstall`, `VmAndroidRun`, `VmAndroidUi`, `VmAndroidLogcat` | 13 |
| `DesignStudio` | jak `Windows` oraz `VmDesignStudioSheet`, `VmDesignStudioRender`, `VmDesignStudioPreview`, `VmDesignStudioProfile` | 13 |

## 6. Nowe narzędzia (20) i ich programy

| Nr | Narzędzie | Rodzina | Program | Katalog definicji | Cel |
|---|---|---|---|---|---|
| 1 | `TestRun` | Test | `verify` | `native/verify` | uruchomienie testów z wykryciem frameworka, liczniki, treść awarii, regresje, ponowienie nieudanych |
| 2 | `TestGate` | Test | `verify` | `native/verify` | pokrycie i kontrole jakości względem progów Operatora, werdykt |
| 3 | `EvidenceRecord` | Evidence | `verify` | `native/verify` | zapis twierdzenia o pracy z dowodem (polecenie, kod wyjścia, skrót wyniku, odcisk kodu) |
| 4 | `EvidenceVerify` | Evidence | `verify` | `native/verify` | aktualność dowodów dla bieżącego kodu i spełnienie `done_when` zadania |
| 5 | `CodeAnalyze` | Code | `verify` | `native/verify` | linter, typy, format, złożoność, duplikacja; ustalenia według wagi, werdykt bramki |
| 6 | `CodeRename` | Code | `lsp` | `native/lsp/code` | semantyczna zmiana nazwy symbolu w dwóch krokach z kontrolą kompletności |
| 7 | `CodeProfile` | Code | `lsp` | `native/lsp/code` | profil projektu: języki, moduły, punkty wejścia, polecenia budowania i testów |
| 8 | `Delete` | — | `files` | `native/files/delete` | usuwanie do kosza sesji w dwóch krokach, przywracanie, wykaz pozostawionych odwołań |
| 9 | `GitCheckpoint` | Git | `git` | `native/git` | punkty kontrolne drzewa roboczego poza gałęziami: utworzenie, wykaz, porównanie, przywrócenie |
| 10 | `GitStage` | Git | `git` | `native/git` | selektywne dodanie i zdjęcie z indeksu ścieżek i fragmentów, stash, przywrócenie |
| 11 | `GitReview` | Git | `git` | `native/git` | samokontrola różnic przed rewizją: sekrety, zakres zapisu, brak testów, format komunikatu |
| 12 | `AgentWorkflow` | Agent | `agents` | `native/agents/orchestration` | uruchomienie i wznowienie drzewa workflow pod limitem równoległości i budżetu |
| 13 | `AgentWait` | Agent | `agents` | `native/agents/orchestration` | rejestracja warunku na zbiór agentów; jedno zdarzenie po spełnieniu, bez blokowania |
| 14 | `AgentHandback` | Agent | `agents` | `native/agents/review` | zwrot wyniku agenta w tle w ustalonym schemacie z walidacją |
| 15 | `AgentReview` | Agent | `agents` | `native/agents/review` | niezależna weryfikacja zmiany przez panel agentów tylko do odczytu, jeden werdykt |
| 16 | `AgentMerge` | Agent | `agents` | `native/agents/review` | przeniesienie zmian z worktree agenta po kontroli zakresu zapisu i konfliktów |
| 17 | `TaskDispatch` | Task | `tasks` | `native/tasks/dispatch` | przekazanie gotowych zadań agentom w tle z zakresem zapisu i budżetem |
| 18 | `SessionCost` | Session | `session` | `native/session/operator` | koszt sesji według modelu, agenta i narzędzia, pozostały budżet, limity |
| 19 | `SessionAudit` | Session | `session` | `native/session/operator` | integralność dziennika audytu, wyciąg, odmowy i anomalie |
| 20 | `SessionPolicy` | Session | `session` | `native/session/operator` | przewidywana decyzja bramki uprawnień i zakresu zapisu bez wykonania wywołania |

Poza wykazem dwudziestu narzędzi powstaje `Undo` (program `safety`, katalog `native/safety`): cofnięcie operacji zmieniających treść. Rejestr `native/` liczy więc 98 narzędzi o nazwach z MCP (w tym `Work`), 20 nowych, `Undo`, narzędzie Operatora `PromptQuery`, trzy narzędzia asystentów bocznych (`SubpromAssist`, `SubcorAssist`, `SubverAssist`) oraz siedem narzędzi dołączonych po przebiegu poprawek (`SessionAttach`, `SessionWorkspace`, `SessionCheckpoint`, `SessionRewind`, `AgentDebug`, `MediaRead`, `MediaVoice`) — razem 130.

## 7. Polecenia wewnątrz narzędzia

1. Jedno narzędzie to jedno pojęcie. Nowa operacja na istniejącym pojęciu jest poleceniem narzędzia, nie nowym narzędziem. Przykład: podgląd i wykonanie zamiany masowej to polecenia `Edit`, przywrócenie z kosza to polecenie `Delete`, ponowienie zadania to polecenie `Work`.
2. Parametr wyboru polecenia nosi nazwę `action` (jak w MCP `Jobs`, `Report`, `NotebookEdit`, `GitBranch`). Wyjątek zgodności: `Lsp` zachowuje `operation`.
3. Nazwa polecenia: małe litery, cyfry i podkreślnik (`list`, `stop`, `clear_outputs`).
4. Narzędzie o jednej operacji nie ma parametru `action`.
5. Operacja dwukrokowa używa nazw poleceń `plan` (podgląd z identyfikatorem planu) i `apply` (wykonanie z `plan_id`), o ile `/danaco-nexus/danaco-projects/danaco-code-mcp/native/safety/README.md` nie ustala innych nazw magazynu planów; wtedy obowiązują nazwy z tego pliku.

## 8. Parametry

1. Zapis snake_case. Wyjątki zgodne z MCP: `taskId`, `blockedBy`, `activeForm`, `addBlockedBy`, `removeBlockedBy`, `addBlocks`, `removeBlocks`, `-A`, `-B`, `-C`, `-i`, `-n`.
2. Parametr zachowuje nazwę, typ i znaczenie z MCP, o ile nie stoi w tabeli poniżej.
3. Człony `job`, `jobs`, `shell` są w nazwie parametru zakazane.
4. Każdy parametr ma opis po polsku zakończony wartością domyślną („Domyślnie …”).
5. Wspólny limit znaków wyniku nosi nazwę `max_chars`. Narzędzie, które w MCP ma własną nazwę limitu (`max_output_chars` w `Bash`, `PowerShell`, `Jobs`), deklaruje ją polem `limitParameter` definicji; obie nazwy działają.

| Parametr MCP | Narzędzia MCP | Parametr natywny | Powód |
|---|---|---|---|
| `job_id` | `Jobs`, `Monitor` | `work_id` | zakaz członu `job`; identyfikator ma postać `work-N` |
| `shell` | `Bash` | `session_name` | zakaz członu `shell` |
| `job` | wszystkie `Vm<Pula>*` | `vm_session` | zakaz członu `job` |
| `keep_job` | `ProgramsRun` | `keep_work` | zakaz członu `job` |
| `background`, `run_in_background` | `Bash`, `PowerShell` | usunięte | każde wywołanie działa w tle |
| `wait_s` | `Jobs`, `Monitor`, `AgentResult`, `AgentList`, `VmLinuxStart` i odpowiedniki pul, `VmDesignStudioSheet`, `VmDesignStudioRender` | usunięte | zakaz blokującego oczekiwania |
| `wait_for`, `until` | `Jobs`, `Monitor` | usunięte w roli oczekiwania; filtr subskrypcji `Monitor` nosi nazwę `pattern` | zakaz blokującego oczekiwania |
| wartość `wait_any` parametru `action` | `Jobs` | usunięta | zakaz blokującego oczekiwania |
| wartość `shells` parametru `action` | `Jobs` | `sessions` | zakaz słowa `Shell` |
| wartość `jobs` parametru `sections` | `Status` | `work` | zakaz słowa `Job` |

## 9. Pojęcie „work” w kodzie i tekstach

| Miejsce | Zapis |
|---|---|
| Identyfikator zadania w tle | `work-12` (wyrażenie `^work-[0-9]+$`) |
| Typy i pliki rdzenia | `WorkRecord`, `WorkRegistry`, `work.ts`, katalog `$DANACO_SESSION/native/work/` |
| Opis dla agenta | „zadanie w tle”, „zadanie `work-12`” |
| Zmienne ustawień | `DANACO_TOOLS_CORE_WORK_PARALLEL`, `DANACO_TOOLS_CORE_WORK_TIMER_THRESHOLD_MS` |
| Program | `terminal`, „Danaco Terminal”, „sesja terminala” |

## 10. Manifest i licencja

Każdy katalog z narzędziami zawiera `PROGRAM.md` z tabelą `Narzędzie | Nazwa MCP | Polecenia | Licencja | Status` oraz plik `LICENSE`, którego pierwszy wiersz brzmi `Narzędzia objęte tym plikiem licencji: A, B, C`, a dalsza treść jest identyczna z `/danaco-nexus/danaco-projects/danaco-code-mcp/native/LICENSE`. Narzędzie nowe ma w kolumnie „Nazwa MCP” znak `—`.
