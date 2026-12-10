<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
<!-- -->
<!-- Module:           services/shell/program.md -->
<!-- Responsibility:   Documents program.md. -->
<!-- Dependencies:     none -->
<!-- Author:           Danaco Official -->
<!-- Version:          1.0.0, 2026-12-05 -->
<!-- License:          see the LICENSE file or https://www.danaco-group.pl -->
# Program shell (Danaco Shell)

| Nazwa w programie | Nazwa narzędzia | Podgląd | Uwagi |
|---|---|---|---|
| Nurt | `Nurt` | brak | programy języka Danaco Nurt przez trwały proces `nurt serve --stdio` (protokół nurt-rpc/1); żądania w kolejności, dziennik zmian i cofanie zmian; narzędzie pierwszego wyboru, Bash i PowerShell zapasowe |
| Bash | `Bash` | procesy | trwała sesja bash; przejście w tło po 3 s bez przerywania polecenia |
| Jobs | `Jobs` | procesy | zadania w tle, także zadania przeniesione z pierwszego planu; akcja `shells` pokazuje powłoki sesji |
| Monitor | `Monitor` | procesy | obserwacja strumieniowa wyjścia zadań z filtrem wierszy i kursorem |
| Power Shell | `PowerShell` | procesy | program pwsh na hoście; pierwszy plan i tło jak w `Bash` |

Moduły: `src/danaco_shell/tools.py` (definicje narzędzi i rejestracja), `src/danaco_shell/shell_commands.py` (obsługa `Bash` i `PowerShell`),
`src/danaco_shell/shell_run.py` (pierwszy plan do 3 s, przejście w tło, trwała sesja bash, anulowanie), `src/danaco_shell/shell_request.py`
(walidacja żądania), `src/danaco_shell/shell_job_actions.py` (akcje `Jobs`), `src/danaco_shell/shell_environment.py` (środowisko procesu
potomnego), `src/danaco_shell/shell_events.py` (zdarzenia końca zadania, podgląd), `src/danaco_shell/shell_resources.py` (zasoby
`danaco://job/...`), `src/danaco_shell/shell_settings.py` (stałe i ustawienia), `src/danaco_shell/shell_texts.py` (opisy i schematy
narzędzi), `src/danaco_shell/session.py` (trwała sesja bash), `src/danaco_shell/jobs.py` (zadania, runner), `src/danaco_shell/monitor.py`
(Monitor), `src/danaco_shell/nurt.py` i `src/danaco_shell/nurt_process.py` (Nurt), `src/danaco_shell/program.py` (`ProgramInfo`, klucz
`shell`).

Nurt jest wystawiany tylko wtedy, gdy program nurt jest dostępny. Kolejność wyszukiwania: `DANACO_CODE_MCP_SHELL_NURT_PATH`, katalogi
zmiennej `PATH`, plik `<katalog programów>/code/narzedzia/nurt/current/nurt` (`<katalog programów>` to `DANACO_CODE_MCP_PROGRAMS_ROOT`,
domyślnie `/<host>/danaco-programs`). PowerShell jest wystawiany, gdy dostępny jest program pwsh: `DANACO_CODE_MCP_SHELL_POWERSHELL_PATH`,
katalogi zmiennej `PATH` albo `<katalog programów>/bin/pwsh`. Wyjście błędów procesu nurt trafia do
`$TMPDIR/danaco-tools/nurt/serve-<pid serwera>.log`. Wywołanie dłuższe niż 3 s przechodzi w tło jak inne narzędzia (zadanie `job-N`).

Klient Code CLI ze zmienną `CLAUDE_CODE_MCP_AUTO_BACKGROUND_MS` większą od zera sam przenosi wywołanie w tło i po jego końcu dostarcza
modelowi pełny wynik powiadomieniem, które budzi agenta. Przy takim kliencie serwer nie zakłada zadania `job-N` (chyba że ustawiono
`DANACO_CODE_MCP_CORE_DETACH_AFTER_S`), a proces nurt serve dostaje `NURT_RUN_WAIT` równe `DANACO_CODE_MCP_SHELL_NURT_HOST_WAIT_S`
(domyślnie 600 s): etap `run` czeka na program na pierwszym planie, więc wynik niesie wyjście programu zamiast numeru zadania Nurt.
Limit czasu wywołania jest wtedy podnoszony do co najmniej czasu pierwszego planu plus 10 s; program dłuższy przechodzi w tło jako
zadanie Nurt (`jobs "jNNNN"`). Akapit `CALL PARAMETERS` opisu z `nurt schema tool` jest pomijany, bo te parametry opisuje schemat wejścia.

<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- Support: support@danaco-group.pl -->
