# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/shell/src/danaco_shell/shell_texts.py
# Responsibility:   Opisy, pola wejścia, poziomy schematu i schematy wyniku narzędzi Bash, Jobs i PowerShell programu Shell.
# Dependencies:     services/shell/src/danaco_shell/shell_settings.py, services/shell/src/danaco_shell/jobs.py
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Opisy, pola wejścia, poziomy schematu i schematy wyniku narzędzi Bash, Jobs i PowerShell.

Poziom `S` oznacza pole widoczne od poziomu schematu standard, a `F` pole widoczne tylko na poziomie full."""
from __future__ import annotations

from danaco_shell import jobs as shell_jobs
from danaco_shell.shell_settings import ACTIONS, FULL_LEVEL, OUTPUT_MODES, STANDARD_LEVEL, UNTIL

# Poniżej leżą definicje narzędzi.

SHELL_TEXT = """Wykonuje polecenie bash; katalog roboczy, zmienne, funkcje, aliasy, opcje i aktywowane środowiska przechodzą do kolejnych wywołań.

# Instrukcje
- Bash jest zapasowy: działania na plikach i w systemie wykonuje najpierw Nurt.
- Sesja bash trwa między wywołaniami: cd, export, source .venv/bin/activate, funkcje i aliasy działają w następnych poleceniach. Nazwana sesja (shell) daje niezależną powłokę; restart=true uruchamia sesję od nowa.
- cwd lub env uruchamia polecenie jednorazowo w podpowłoce (stan sesji bez zmian).
- Pierwszy plan trwa najwyżej 3 s; dłuższe polecenie działa dalej w tle jako job-N (wynik BG, dalej Jobs albo Monitor), a sesja wraca do migawki stanu.
- timeout_s (timeout w ms) to limit całego zadania w tle, domyślnie brak. sleep, wait, watch, tail -f i read -t są zakazane na pierwszym planie.
- background=true (albo run_in_background=true) od razu uruchamia polecenie w tle ze stanem sesji (zmienne, funkcje, katalog); zmiany stanu z tła nie wracają do sesji.
- Pełne wyjście leży w stdoutPath i stderrPath; kod różny od 0 zgłasza pierwszy wiersz EXIT, SIG, LOST albo TIMEOUT.
- exit, błąd przy set -e albo nieustawiona zmienna przy set -u kończą powłokę sesji; następne wywołanie dostaje nową powłokę z migawki stanu.
- progress_regex (grupa 1 liczbowa, przykład: (\\d+)%) dodaje procent do powiadomień postępu; notify (exit, error, none) filtruje powiadomienie o końcu zadania w tle.

NIE należy używać do programów katalogu Danaco z plikami wejściowymi i wyjściowymi; służy do tego ProgramsRun. NIE należy używać do czytania, szukania i edycji plików; służą do tego Read, SearchFile, SearchContent i Edit. NIE należy wpisywać poświadczeń w poleceniu ani w env. NIGDY nie należy uruchamiać poleceń interaktywnych, które czekają na terminal.

Przykład: command „cd /ścieżka/projektu && source .venv/bin/activate”, potem command „pytest -q” (po 3 s przechodzi w tło); w tle: command „make build”, background true, timeout_s 1800."""

SHELL_JOB_TEXT = """Obsługuje zadania w tle z Bash i PowerShell oraz wywołania innych narzędzi przeniesione w tło po 3 s: stan, wyjście przyrostowe, zatrzymanie, ponowienie, usunięcie zakończonych i stan sesji powłok.

# Instrukcje
- Bez job_id status i output dotyczą ostatniego job w tle; stop i rerun wymagają job_id.
- output zwraca nowe wyjście od cursor (pole next_cursor danych strukturalnych) albo od bajtu since.
- wait_s czeka najwyżej 3 s na koniec job lub nowe wyjście (reguła 3 sekund); dłuższe oczekiwanie wymaga kolejnego wywołania.
- stop wysyła signal do grupy procesów, a po grace_s sekundach KILL; rerun uruchamia to samo polecenie jako nowy job.
- Zadanie wywołania narzędzia („BG job-N” z innego narzędzia) zwraca wynik w output; stop anuluje wywołanie, a rerun jest niedostępny.
- Stan to wiersz: RUN, DONE, FAIL, STOP albo STALL (brak wyjścia dłużej niż 300 s), job_id, kod wyjścia i wiek w sekundach.
- Zakończone job są usuwane po DANACO_CODE_MCP_SHELL_JOBS_KEEP_DAYS dobach (domyślnie 2).
- wait_any czeka do wait_s na zakończenie dowolnego job w tle i zwraca jego stan jak status; po upływie czasu zwraca OK 0 i wiersz „w toku”.
- progress_regex (grupa 1 liczbowa, przykład: (\\d+)%) dopisuje do wiersza stanu procent postępu.
- shells zwraca sesje bash: nazwa, PID, katalog, zajętość i bieżące zadanie.
- Wyniki niosą odnośniki danaco://job/<id>/stdout, stderr i status oraz danaco://jobs.
- Obserwację na żywo wielu zadań naraz z filtrem wierszy daje Monitor.

NIE należy używać do uruchamiania nowych poleceń; służy do tego Bash. NIE należy odpytywać job w pętli bez wait_s. NIE należy stosować rerun do poleceń nieidempotentnych (wdrożenie, zapis do bazy, wysyłka) bez potwierdzenia.

Przykład: action output, job_id „job-3”, cursor z poprzedniego wyniku, wait_s 3."""

SHELL_PROPERTIES = {
    "command": {"type": "string", "minLength": 1, "maxLength": 100000,
                "description": "Polecenie bash do wykonania. Domyślnie brak (wymagany)."},
    "cwd": {"type": "string", "description": "Katalog jednorazowego wykonania w podpowłoce (stan sesji bez zmian). Domyślnie katalog sesji bash."},
    "timeout_s": {"type": "integer", "minimum": 1, "maximum": 86400,
                  "description": "Limit całego zadania w tle w sekundach; po nim zadanie jest zatrzymywane. Pierwszy plan trwa zawsze najwyżej 3 s. Domyślnie bez limitu."},
    "timeout": {"type": "integer", "minimum": 1, "maximum": 86400000,
                "description": "Limit całego zadania w tle w milisekundach (równoważnik timeout_s). Domyślnie bez limitu."},
    "background": {"type": "boolean", "default": False,
                   "description": "Uruchamia polecenie jako job w tle ze stanem sesji i od razu zwraca jobId. Domyślnie false."},
    "run_in_background": {"type": "boolean", "default": False, "description": "Równoważnik background. Domyślnie false."},
    "shell": {"type": "string", "pattern": "^[A-Za-z0-9_-]{1,32}$",
              "description": "Nazwa sesji bash; inna nazwa daje niezależną powłokę. Domyślnie main."},
    "restart": {"type": "boolean", "default": False, "description": "Uruchamia sesję bash od nowa przed poleceniem (czysty stan). Domyślnie false."},
    "stdin": {"type": "string", "description": "Tekst przekazany poleceniu na standardowe wejście, do 1000000 znaków. Domyślnie brak."},
    "env": {"type": "object", "additionalProperties": {"type": "string"},
            "description": "Dodatkowe zmienne środowiska {nazwa: wartość} z listy dozwolonej (DANACO_SESSION, TMPDIR); bez poświadczeń. Domyślnie brak."},
    "max_output_chars": {"type": "integer", "minimum": 0, "maximum": 10000,
                         "description": "Najwyższa liczba znaków wyjścia w wyniku (początek i koniec). Domyślnie 4000."},
    "tail": {"type": "boolean", "default": False,
             "description": "Zwraca tylko koniec wyjścia; równoważne output=tail, gdy output jest pominięty. Domyślnie false."},
    "merge_stderr": {"type": "boolean", "default": False,
                     "description": "Zapisuje stderr razem ze stdout w kolejności zdarzeń. Domyślnie false."},
    "description": {"type": "string", "maxLength": 200,
                    "description": "Krótki opis polecenia; służy jako label, gdy label jest pominięty. Domyślnie brak."},
    "output": {"type": "string", "enum": list(OUTPUT_MODES),
               "description": "Tryb wyjścia w wyniku: auto, head_tail, head, tail, stderr, errors, summary albo none. Domyślnie auto."},
    "output_filter": {"type": "string", "maxLength": 500,
                      "description": "Wyrażenie regularne; wynik zawiera tylko pasujące wiersze. Domyślnie brak."},
    "filter_context": {"type": "integer", "minimum": 0, "maximum": 20,
                       "description": "Liczba wierszy kontekstu wokół trafień output_filter. Domyślnie 0."},
    "dedupe_lines": {"type": "boolean",
                     "description": "Zwija kolejne identyczne wiersze do postaci wiersz (×N). Domyślnie true."},
    "quiet_on_success": {"type": "boolean",
                         "description": "Przy kodzie wyjścia 0 zwraca tylko wiersz OK bez wyjścia. Domyślnie false."},
    "label": {"type": "string", "maxLength": 80,
              "description": "Etykieta job widoczna na liście i w dzienniku. Domyślnie początek description."},
    "stdin_file": {"type": "string", "description": "Plik przekazany poleceniu na standardowe wejście. Domyślnie brak."},
    "max_mem_mb": {"type": "integer", "minimum": 0, "description": "Limit pamięci wirtualnej polecenia w MB; na pierwszym planie polecenie działa wtedy w podpowłoce (stan sesji bez zmian); 0 oznacza brak limitu. Domyślnie 0."},
    "max_cpu_s": {"type": "integer", "minimum": 0, "description": "Limit czasu CPU polecenia w sekundach; na pierwszym planie w podpowłoce (stan sesji bez zmian); 0 oznacza brak limitu. Domyślnie 0."},
    "nice": {"type": "integer", "minimum": 0, "maximum": 19, "description": "Obniżenie priorytetu polecenia (nice), 0–19; na pierwszym planie w podpowłoce (stan sesji bez zmian). Domyślnie 0."},
    "progress_regex": {"type": "string", "maxLength": shell_jobs.PROGRESS_REGEX_MAX,
                       "description": "Wyrażenie regularne z grupą 1 liczbową, przykład: (\\d+)%; ostatnie trafienie w wyjściu daje procent postępu "
                                      "w powiadomieniu postępu i w wierszu stanu zadania. Domyślnie wartość DANACO_CODE_MCP_SHELL_PROGRESS_REGEX (pusta = wyłączone)."},
    "notify": {"type": "string", "enum": list(shell_jobs.NOTIFY_MODES),
               "description": "Z background=true: powiadomienie dziennika do klienta po zakończeniu zadania: exit (zawsze), error (tylko kod "
                              "wyjścia różny od zera) albo none. Domyślnie wartość DANACO_CODE_MCP_SHELL_JOBS_NOTIFY (exit)."},
}
SHELL_LEVELS = {k: STANDARD_LEVEL for k in ("output", "output_filter", "filter_context", "dedupe_lines", "quiet_on_success", "label",
                                            "progress_regex", "notify", "shell", "restart")}
SHELL_LEVELS.update({k: STANDARD_LEVEL for k in ("max_mem_mb", "max_cpu_s", "nice")})
SHELL_LEVELS.update({"stdin_file": FULL_LEVEL})
SHELL_RESULT = {
    "exitCode": {"type": "integer"}, "signal": {"type": "string"}, "timedOut": {"type": "boolean"}, "durationMs": {"type": "integer"},
    "cwd": {"type": "string"}, "stdoutPath": {"type": "string"}, "stderrPath": {"type": "string"}, "truncated": {"type": "boolean"},
    "jobId": {"type": "string"}, "state": {"type": "string"}, "outputLines": {"type": "integer"}, "errorLines": {"type": "integer"},
    "runnerError": {"type": "string"}, "usage": {"type": "object"}, "shell": {"type": "string"}, "background": {"type": "boolean"},
    "notes": {"type": "array", "items": {"type": "string"}}}

SHELL_JOB_PROPERTIES = {
    "action": {"type": "string", "enum": list(ACTIONS),
               "description": "Operacja: status, output, stop, list, rerun, purge albo shells (sesje bash). Wartość wait_any czeka do wait_s na zakończenie dowolnego "
                              "zadania w tle tej sesji i zwraca jego wynik jak status; bez zadań w toku zwraca OK 0. Domyślnie brak (wymagany)."},
    "job_id": {"type": "string",
               "description": "Identyfikator job w formacie job-N. Domyślnie ostatni job w tle; stop i rerun wymagają wartości."},
    "since": {"type": "integer", "minimum": 0,
              "description": "Bajt, od którego czytać oba strumienie wyjścia; przy czytaniu przyrostowym służy cursor. Domyślnie 0."},
    "wait_s": {"type": "integer", "minimum": 0, "maximum": 3,
               "description": "Sekundy oczekiwania na zdarzenie, najwyżej 3 (reguła 3 sekund). Domyślnie 0; z wait_for lub until 3."},
    "max_output_chars": {"type": "integer", "minimum": 0, "maximum": 10000,
                         "description": "Najwyższa liczba znaków wyjścia w wyniku. Domyślnie 4000."},
    "wait_for": {"type": "string", "maxLength": 500,
                 "description": "Wyrażenie regularne; czeka na wiersz od cursor lub since i zwraca pasujące wiersze. Domyślnie brak."},
    "until": {"type": "string", "enum": list(UNTIL),
              "description": "Zdarzenie kończące oczekiwanie: exit, output albo any. Domyślnie exit przy status, any przy output."},
    "output": {"type": "string", "enum": list(OUTPUT_MODES),
               "description": "Tryb wyjścia w wyniku: auto, head_tail, head, tail, stderr, errors, summary albo none. Domyślnie auto."},
    "output_filter": {"type": "string", "maxLength": 500,
                      "description": "Wyrażenie regularne; wynik zawiera tylko pasujące wiersze. Domyślnie brak."},
    "filter_context": {"type": "integer", "minimum": 0, "maximum": 20,
                       "description": "Liczba wierszy kontekstu wokół trafień output_filter. Domyślnie 0."},
    "dedupe_lines": {"type": "boolean",
                     "description": "Zwija kolejne identyczne wiersze do postaci wiersz (×N). Domyślnie true."},
    "signal": {"type": "string", "enum": list(shell_jobs.SIGNAL_NAMES),
               "description": "Sygnał dla action=stop: TERM, INT, HUP albo KILL. Domyślnie TERM."},
    "grace_s": {"type": "number", "minimum": 0, "maximum": 60,
                "description": "Sekundy zwłoki przed wysłaniem KILL przy action=stop. Domyślnie 5."},
    "older_than_s": {"type": "integer", "minimum": 0,
                     "description": "Dla action=purge: usuwa zakończone job starsze niż podana liczba sekund. Domyślnie 0 (wszystkie zakończone)."},
    "progress_regex": {"type": "string", "maxLength": shell_jobs.PROGRESS_REGEX_MAX,
                       "description": "Dla status i output: wyrażenie regularne z grupą 1 liczbową, przykład: (\\d+)%; ostatnie trafienie w wyjściu "
                                      "zadania daje procent na końcu wiersza stanu i w powiadomieniu postępu. Domyślnie wartość zapisana przy "
                                      "starcie zadania albo DANACO_CODE_MCP_SHELL_PROGRESS_REGEX (bez dopisku w wierszu stanu)."},
}
SHELL_JOB_LEVELS = {k: STANDARD_LEVEL for k in ("wait_for", "until", "output", "output_filter", "filter_context", "dedupe_lines",
                                                "signal", "grace_s", "progress_regex")}
SHELL_JOB_LEVELS["older_than_s"] = FULL_LEVEL
SHELL_JOB_RESULT = {
    "jobId": {"type": "string"}, "label": {"type": "string"}, "state": {"type": "string"}, "exitCode": {"type": "integer"},
    "signal": {"type": "string"}, "timedOut": {"type": "boolean"}, "ageSeconds": {"type": "integer"}, "idleSeconds": {"type": "integer"},
    "stalled": {"type": "boolean"}, "percent": {"type": "number"}, "cwd": {"type": "string"}, "stdoutPath": {"type": "string"},
    "stderrPath": {"type": "string"}, "progressPath": {"type": "string"}, "durationMs": {"type": "integer"},
    "truncated": {"type": "boolean"}, "outputLines": {"type": "integer"}, "errorLines": {"type": "integer"},
    "runnerError": {"type": "string"}, "usage": {"type": "object"}, "jobs": {"type": "array", "items": {"type": "object"}}, "purged": {"type": "integer"}}

POWERSHELL_TEXT = """Wykonuje polecenie PowerShell (pwsh) na hoście sesji z tym samym modelem pierwszego planu i tła co Bash.

# Instrukcje
- PowerShell jest narzędziem zapasowym: działania na plikach i w systemie wykonuje najpierw Nurt.
- Każde wywołanie to osobny proces pwsh -NoProfile -NonInteractive; stan nie przechodzi między wywołaniami.
- Pierwszy plan trwa najwyżej 3 s; dłuższe polecenie działa dalej w tle jako job-N (Jobs, Monitor). timeout_s jest limitem całego zadania w tle.
- Polecenia czekające (Start-Sleep, sleep, wait) są zakazane na pierwszym planie; uruchamia się je z background=true.
- Katalog roboczy: cwd albo bieżący katalog sesji bash.

NIE należy używać do poleceń w maszynie Windows; służy do tego VmWindowsExec. NIE należy używać do poleceń bash; służy do tego Bash.

Przykład: command „Get-ChildItem -Recurse -Filter *.ps1 | Measure-Object”."""

POWERSHELL_PROPERTIES = {key: value for key, value in SHELL_PROPERTIES.items() if key not in ("shell", "restart")}
POWERSHELL_PROPERTIES["command"] = {"type": "string", "minLength": 1, "maxLength": 100000,
                                    "description": "Polecenie PowerShell do wykonania. Domyślnie brak (wymagany)."}
POWERSHELL_PROPERTIES["cwd"] = {"type": "string", "description": "Katalog roboczy polecenia. Domyślnie bieżący katalog sesji bash."}

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
