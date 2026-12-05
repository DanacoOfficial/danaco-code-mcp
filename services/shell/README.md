<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
<!-- -->
<!-- Module:           services/shell/README.md -->
<!-- Responsibility:   Documents README.md. -->
<!-- Dependencies:     none -->
<!-- Author:           Danaco Official -->
<!-- Version:          1.0.0, 2026-12-05 -->
<!-- License:          see the LICENSE file or https://www.danaco-group.pl -->
# Danaco Shell — Bash, Jobs, Monitor, PowerShell

Program `shell` serwera MCP `Danaco` (`mcp__Danaco__Bash`, `mcp__Danaco__Jobs`, `mcp__Danaco__Monitor`, `mcp__Danaco__PowerShell`).

## Bash

- Jeden długotrwały proces `bash --noprofile --norc` na sesję Code CLI i nazwę powłoki (`shell`, domyślnie `main`), we własnej grupie
  procesów. Polecenie trafia do pliku `user.sh` w katalogu zadania `job-N` i jest wykonywane przez `source` w procesie sesji: katalog
  roboczy, zmienne (także nieeksportowane), funkcje, aliasy, `set -o`, `shopt` i aktywacje środowisk (venv, nvm) przechodzą do
  kolejnych wywołań.
- Każde polecenie ma katalog zadania `job-N` w formacie runnera (`meta.json`, `stdout.txt`, `stderr.txt`, `result.json`, `pgid`), więc
  `Jobs` (status, output, stop, wait_for) i `Monitor` działają tak samo dla poleceń pierwszego planu i zadań w tle.
- Po każdym poleceniu powłoka zapisuje migawkę stanu w katalogu `shells/<nazwa>` katalogu zadań sesji: `state.sh` (aliasy, funkcje,
  zmienne, lista eksportów, `shopt`, `set +o` bez `errexit`) i `cwd`.
  Plik `state.sh` ma prawa 0600 (zawiera wartości zmiennych), zapisuje go tylko bieżąca powłoka (`shell.pid`), a nieużywaną migawkę usuwa sprzątanie po `JOBS_KEEP_DAYS`.
- Reguła trzech sekund (taksonomia nazw, sekcja „Program Danaco Shell”): pierwszy plan `Bash` i `PowerShell` trwa najwyżej 3 s (`FOREGROUND_S`, stała, bez zmiennej i pola).
  Dłuższe polecenie nie jest przerywane: zadanie staje się zadaniem w tle (`BG job-N po 3s`), powłoka kończy się po nim, a następne
  wywołanie dostaje nową powłokę odtworzoną z migawki.
- `timeout_s` (`timeout` w ms) jest wyłącznie limitem całego zadania w tle; po nim zadanie jest zatrzymywane. Domyślnie bez limitu.
- Stały zakaz poleceń czekających na pierwszym planie (`WAITING_COMMAND`): `sleep`, `usleep`, `wait`, `watch`, `tail -f`, `read -t`,
  `Start-Sleep`, także po `sudo`, `nohup`, `time`, `env`, `nice`. Takie polecenie uruchamia się z `background=true`.
- `wait_s` w `Jobs` i `Monitor` wynosi najwyżej 3 s (`WAIT_MAX_S`); dłuższe oczekiwanie wymaga kolejnych wywołań.
- `exit`, błąd przy `set -e`, nieustawiona zmienna przy `set -u` albo sygnał kończą powłokę; wynik ma `EXIT` albo `SIG`, następne wywołanie odtwarza stan z migawki.
- `cwd` lub `env` uruchamiają polecenie jednorazowo w podpowłoce (stan sesji bez zmian).
- `background=true` (`run_in_background=true`) uruchamia polecenie przez runner w osobnym procesie z odtworzonym stanem sesji.
- `restart=true` kasuje migawkę i uruchamia powłokę od nowa; `Jobs action=shells` pokazuje powłoki (PID, katalog, zajętość).

## Podgląd operatora

Każde polecenie zapisuje zdarzenia `process` (`danaco_core.preview`): `running` przy starcie i przejściu w tło, `ok`, `error` albo
`stopped` na końcu (kod wyjścia, czas, ostatnie wiersze wyjścia, katalog). Widok: zasób `danaco://session/preview`, pliki w katalogu
`preview` katalogu `$DANACO_SESSION`.

## Zmienne (obszar SHELL)

`DANACO_CODE_MCP_SHELL_TIMEOUT_MAX_S` (86400, górna granica `timeout_s` zadania w tle), `…_JOBS_WAIT_MAX_S` (może tylko skrócić 3 s),
`…_JOBS_DIR`, `…_JOBS_MAX` (8), `…_JOBS_KEEP_DAYS` (2), `…_JOBS_STALL_S` (300), `…_JOBS_NOTIFY` (exit), `…_POWERSHELL_PATH`.

## Testy

`PYTHONDONTWRITEBYTECODE=1 python3 -m pytest -q -p no:cacheprovider shell/tests` (katalog roboczy: korzeń repozytorium
`/danaco-nexus/danaco-projects/danaco-code-cli/danaco-code-mcp/repository`).

- `test_bash_session.py` — trwała sesja (stan, exit, przejście w tło, powłoki nazwane, podgląd).
- `test_bash_edge_cases.py` — wywołania równoległe (busy), stop z innego wywołania, stdin, składnia, `set -e`, UTF-8, limity w tle,
  katalog job-N polecenia pierwszego planu, ustawienia regionalne z przecinkiem dziesiętnym.
- `test_shell_review_fixes.py` — regresje przeglądu kodu (opcje powłoki użytkownika, migawka stanu, wyścigi przejścia w tło, rerun).
- `test_monitor_powershell.py` — Monitor (job_id, wszystkie zadania, pattern, cursor, until) i PowerShell (wymaga pwsh).
- `test_shell_mcp.py`, `test_shell_jobs.py`, `test_shell_jobs_runner.py`, `test_shell_job_policy.py`, `test_shell_job_view.py`,
  `test_shell_progress.py` — testy przeniesione z serwera `danaco-shell-mcp` (narzędzia danaco_shell na Bash, danaco_shell_job na Jobs).
  Limity zasobów (`max_mem_mb`, `max_cpu_s`, `nice`) obowiązują zadania w tle; trwała powłoka pierwszego planu ich nie stosuje.

<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- Support: support@danaco-group.pl -->
