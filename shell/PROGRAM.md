<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
# Program shell (Danaco Shell)

| Nazwa w programie | Nazwa po build | Nazwa źródłowa | Podgląd | Status |
|---|---|---|---|---|
| Bash | `Bash` | `danaco_shell` | procesy | przebudowane: trwała sesja bash, przejście w tło po timeout bez przerywania |
| Jobs | `Jobs` | `danaco_shell_job` | procesy | port + akcja `shells`, zadania przeniesione z pierwszego planu |
| Monitor | `Monitor` | — | procesy | nowe: obserwacja strumieniowa wyjścia zadań z filtrem i kursorem |
| Power Shell | `PowerShell` | — | procesy | nowe: pwsh na hoście, model pierwszego planu i tła jak Bash |

Moduły: `danaco_shell/tools.py` (narzędzia), `danaco_shell/session.py` (trwała sesja bash), `danaco_shell/jobs.py` (zadania, runner),
`danaco_shell/monitor.py` (Monitor), `danaco_shell/program.py` (`ProgramInfo`, klucz `shell`).
