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

| Nazwa w programie | Nazwa po build | Nazwa źródłowa | Podgląd | Status |
|---|---|---|---|---|
| Nurt | `Nurt` | — | brak | nowe: programy języka Danaco Nurt przez trwały proces `nurt serve --stdio` (nurt-rpc/1), kolejne żądania w kolejności, dziennik i cofanie zmian; narzędzie pierwszego wyboru, Bash i PowerShell zapasowe |
| Bash | `Bash` | `danaco_shell` | procesy | przebudowane: trwała sesja bash, przejście w tło po timeout bez przerywania |
| Jobs | `Jobs` | `danaco_shell_job` | procesy | port + akcja `shells`, zadania przeniesione z pierwszego planu |
| Monitor | `Monitor` | — | procesy | nowe: obserwacja strumieniowa wyjścia zadań z filtrem i kursorem |
| Power Shell | `PowerShell` | — | procesy | nowe: pwsh na hoście, model pierwszego planu i tła jak Bash |

Moduły: `danaco_shell/tools.py` (narzędzia), `danaco_shell/session.py` (trwała sesja bash), `danaco_shell/jobs.py` (zadania, runner),
`danaco_shell/monitor.py` (Monitor), `danaco_shell/nurt.py` (Nurt), `danaco_shell/program.py` (`ProgramInfo`, klucz `shell`).

Nurt jest wystawiany tylko wtedy, gdy plik programu istnieje: `DANACO_CODE_MCP_SHELL_NURT_PATH` albo
`/danaco-nexus/danaco-programs/code/narzedzia/nurt/current/nurt`. Wyjście błędów procesu trafia do
`$TMPDIR/danaco-tools/nurt/serve-<pid serwera>.log`. Wywołanie dłuższe niż 3 s przechodzi w tło jak inne narzędzia (zadanie job-N).

<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- Support: support@danaco-group.pl -->
