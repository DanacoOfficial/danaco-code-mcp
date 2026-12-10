# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/shell/src/danaco_shell/shell_request.py
# Responsibility:   Żądanie narzędzia Bash: odczyt pól wywołania, katalog po poleceniu, dane i odnośniki wyniku oraz opis postępu.
# Dependencies:     services/shell/src/danaco_shell/shell_environment.py, services/shell/src/danaco_shell/shell_events.py
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Żądanie narzędzia Bash i PowerShell oraz części wyniku wspólne dla pierwszego planu i tła.

Polecenie czekające (sleep, wait, watch, tail -f, read -t) jest odrzucane na pierwszym planie zgodnie z regułą trzech sekund."""
from __future__ import annotations

import dataclasses
import math
import os
import re
import time

from danaco_core import activity
from danaco_core import mcp_core as core
from danaco_core import mcp_guard, mcp_resources
from danaco_shell import jobs as shell_jobs
from danaco_shell import session as shell_session
from danaco_shell.shell_environment import (capped_limit, env_argument, failure_digest, failure_line, output_options, regex_argument,
                                            resolve_cwd)
from danaco_shell.shell_events import journal_status
from danaco_shell.shell_settings import NOTIFY_PARAM, PROGRESS_REGEX_PARAM, UNLIMITED_CHARS, WAITING_COMMAND, shell_setting


@dataclasses.dataclass
class ShellRequest:
    """Klasa opisuje sprawdzone pola wywołania Bash albo PowerShell: polecenie, tryb, limity, opcje wyjścia i katalog roboczy."""

    command: str
    background: bool
    timeout_s: int
    stdin_text: str | None
    stdin_file: str
    label: str
    limits: dict
    options: shell_jobs.OutputOptions
    quiet_success: bool
    extra_env: dict
    merge_stderr: bool
    cwd: str
    progress_regex: str = ""
    notify: str = ""
    shell: str = shell_session.DEFAULT_NAME
    restart: bool = False
    one_off_cwd: str = ""


def progress_regex_argument(arg: dict) -> str:
    """Funkcja zwraca pole `progress_regex` albo DANACO_CODE_MCP_SHELL_PROGRESS_REGEX; pusty napis oznacza brak postępu w procentach.

    Pole ma do 200 znaków i musi być poprawnym wyrażeniem. Wyrażenie ze zmiennej, które jest niepoprawne albo za długie, jest pomijane,
    bo zmienna nie jest argumentem wywołania."""
    source = core.text_argument(arg, "progress_regex", high=shell_jobs.PROGRESS_REGEX_MAX)
    if source:
        try:
            re.compile(source)
        except re.error as error:
            raise core.ToolError("invalid_argument", f"Błąd argumentów: progress_regex: {error}.",
                                 r"Użyj składni Pythona (re) z grupą 1 liczbową, przykład: (\d+)%.") from None
        return source
    default = str(shell_setting(PROGRESS_REGEX_PARAM, default="") or "")
    return default if shell_jobs.compile_progress_regex(default) is not None else ""


def notify_argument(arg: dict) -> str:
    """Funkcja zwraca pole `notify` (none, exit, error) albo DANACO_CODE_MCP_SHELL_JOBS_NOTIFY (domyślnie exit); poza background=true nie ma skutku."""
    explicit = core.choice_argument(arg, "notify", shell_jobs.NOTIFY_MODES, "")
    return shell_setting(NOTIFY_PARAM, explicit or None, "exit", choices=shell_jobs.NOTIFY_MODES)


def check_foreground_allowed(command: str, background: bool) -> None:
    """Funkcja zgłasza ToolError, gdy polecenie czekające albo każde polecenie pierwszego planu jest zakazane."""
    waiting = None if background else WAITING_COMMAND.search(command)
    if waiting:
        name = waiting.group("name").split()[0]
        raise core.ToolError("denied", f"Polecenie czekające `{name}` jest zakazane na pierwszym planie (reguła 3 sekund).",
                             "Uruchom polecenie z background=true, a wynik odczytaj narzędziem Jobs albo Monitor (wait_s najwyżej 3).")
    if not background and not shell_setting("FOREGROUND", default=True, kind="bool"):
        raise core.ToolError("disabled", "Polecenia na pierwszym planie są wyłączone (DANACO_CODE_MCP_SHELL_FOREGROUND=0).",
                             "Dodaj background=true i odczytaj wynik narzędziem Jobs.")


def timeout_argument(arg: dict) -> int:
    """Funkcja zwraca limit całego zadania w sekundach z pola `timeout_s` albo `timeout` (milisekundy); 0 oznacza brak limitu.

    Czas pierwszego planu jest stały (FOREGROUND_S) i nie zależy od tego pola.
    """
    timeout_max = max(1, int(shell_setting("TIMEOUT_MAX_S", default=86400, kind="int")))
    if arg.get("timeout") is not None and arg.get("timeout_s") is None:
        milliseconds = core.integer_argument(arg, "timeout", 0, 1, timeout_max * 1000)
        return max(1, math.ceil(milliseconds / 1000))
    return core.integer_argument(arg, "timeout_s", 0, 1, timeout_max) if arg.get("timeout_s") is not None else 0


def shell_name_argument(arg: dict) -> str:
    """Funkcja zwraca nazwę trwałej powłoki z pola `shell`; zła nazwa daje ArgumentError."""
    shell = core.text_argument(arg, "shell", high=32) or shell_session.DEFAULT_NAME
    if not shell_session.NAME_RE.fullmatch(shell):
        raise core.ArgumentError("Pole shell musi mieć postać [A-Za-z0-9_-]{1,32}.")
    return shell


def stdin_arguments(arg: dict) -> tuple[str | None, str]:
    """Funkcja zwraca wejście polecenia: tekst pola `stdin` i sprawdzoną ścieżkę `stdin_file`.

    Zgłasza ArgumentError przy złym polu stdin i ToolError, gdy plik stdin_file nie istnieje.
    """
    stdin = arg.get("stdin")
    if stdin is not None and (not isinstance(stdin, str) or len(stdin) > 1_000_000):
        raise core.ArgumentError("Pole stdin musi być napisem do 1000000 znaków.")
    stdin_file = core.text_argument(arg, "stdin_file", high=4096)
    if stdin_file:
        stdin_file = mcp_guard.check_path("read", stdin_file, tool="Bash")
        if not os.path.isfile(stdin_file):
            raise core.ToolError("not_found", "Plik stdin_file nie istnieje.", "Podaj istniejący plik albo użyj pola stdin.")
    return stdin, stdin_file


def parse_shell_request(arg: dict, ctx: core.Context, mgr: shell_jobs.JobManager) -> ShellRequest:
    """Funkcja zwraca sprawdzone żądanie z pól wywołania; złe pole daje ArgumentError, a polecenie czekające na pierwszym planie ToolError."""
    command = core.text_argument(arg, "command", required=True, low=1, high=100000)
    if "\x00" in command:
        raise core.ArgumentError("Pole command nie może zawierać znaku NUL.")
    background = core.boolean_argument(arg, "background", False) or core.boolean_argument(arg, "run_in_background", False)
    check_foreground_allowed(command, background)
    timeout_s = timeout_argument(arg)
    shell = shell_name_argument(arg)
    stdin, stdin_file = stdin_arguments(arg)
    options = output_options(arg, pattern=regex_argument(arg, "output_filter"))
    if ctx.save_to:
        options.limit = UNLIMITED_CHARS
    return ShellRequest(
        command=command, background=background, timeout_s=timeout_s, stdin_text=stdin, stdin_file=stdin_file,
        label=core.text_argument(arg, "label", high=80) or activity.clip(core.text_argument(arg, "description", high=200), 80),
        limits={"max_mem_mb": capped_limit(core.integer_argument(arg, "max_mem_mb", 0, 0, 10**6), "LIMIT_MEM_MB"),
                "max_cpu_s": capped_limit(core.integer_argument(arg, "max_cpu_s", 0, 0, 10**6), "LIMIT_CPU_S"),
                "nice": core.integer_argument(arg, "nice", 0, 0, 19)},
        options=options,
        quiet_success=shell_setting("QUIET_ON_SUCCESS", core.boolean_argument(arg, "quiet_on_success", None, allow_none=True), False, "bool"),
        extra_env=env_argument(arg), merge_stderr=core.boolean_argument(arg, "merge_stderr", False),
        cwd=resolve_cwd(mgr, core.text_argument(arg, "cwd", high=4096), shell),
        progress_regex=progress_regex_argument(arg), notify=notify_argument(arg), shell=shell,
        restart=core.boolean_argument(arg, "restart", False), one_off_cwd=core.text_argument(arg, "cwd", high=4096) and "explicit")


def remember_end_cwd(mgr: shell_jobs.JobManager, job: shell_jobs.Job, start_cwd: str) -> str:
    """Zapamiętuje katalog, w którym polecenie zakończyło pracę (na przykład po `cd`), o ile nie jest chroniony; zwraca katalog do raportu."""
    end_cwd = mgr.consume_cwd(job)
    if not end_cwd or end_cwd == start_cwd:
        return start_cwd
    try:
        mcp_guard.check_path("read", end_cwd, tool="Bash")
    except mcp_guard.PolicyDenied:
        return start_cwd
    mgr.set_cwd(end_cwd)
    return end_cwd


def session_end_cwd(mgr: shell_jobs.JobManager, job: shell_jobs.Job, request: ShellRequest) -> str:
    """Zwraca katalog trwałej powłoki po poleceniu (plik `cwd` zadania); zapamiętuje go także dla zadań w tle i PowerShell."""
    try:
        with open(os.path.join(job.directory, "cwd"), encoding="utf-8") as handle:
            value = handle.read()
    except OSError:
        return remember_end_cwd(mgr, job, request.cwd)
    if value and os.path.isdir(value) and not mcp_guard.is_protected(value):
        mgr.set_cwd(value)
        return value
    return request.cwd


def foreground_data(mgr: shell_jobs.JobManager, job: shell_jobs.Job, request: ShellRequest, out: shell_jobs.Output) -> dict:
    """Buduje dane wyniku polecenia na pierwszym planie (kod, sygnał, błąd runnera, zużycie zasobów i ścieżki wyjścia)."""
    data = {"timedOut": job.timed_out, "durationMs": job.duration_ms, "cwd": session_end_cwd(mgr, job, request),
            "stdoutPath": job.stdout_path, "stderrPath": job.stderr_path, "truncated": out.truncated, "jobId": job.job_id,
            "state": job.state, "outputLines": out.stdout_lines + out.stderr_lines}
    if job.exit_code is not None:
        data["exitCode"] = job.exit_code
    if job.signal_name:
        data["signal"] = job.signal_name
    if job.runner_error:
        data["runnerError"] = job.runner_error
    if out.error_count and request.options.mode == "summary":
        data["errorLines"] = out.error_count
    if shell_setting("USAGE", default=True, kind="bool") and job.usage:
        data["usage"] = job.usage
    return data


def failed_foreground_result(job: shell_jobs.Job, result: core.ToolResult, out: shell_jobs.Output, suffix: str, digest_data: dict) -> core.ToolResult:
    """Buduje wynik polecenia zakończonego niepowodzeniem: pierwszy wiersz TIMEOUT, SIG, LOST albo EXIT, potem wyjście."""
    text = failure_line(job) + suffix + ("\n" + out.text if out.text else "")
    result.text, result.confirm = text, {"quiet": text, "compact": text}
    result.status = journal_status(job)
    result.is_error = True
    result.detail = [x for x in out.text.split("\n") if x.strip()][-3:] or [failure_line(job)]
    result.digest = failure_digest(job, digest_data)
    return result


PROGRESS_COUNT_MAX_BYTES = 64 * 1024 * 1024  # Powyżej tego rozmiaru wyjścia licznik wierszy w postępie jest pomijany (liczenie byłoby drogie).


def hhmmss(seconds: float) -> str:
    """Funkcja zwraca czas w postaci `GG:MM:SS`."""
    total = int(seconds)
    return f"{total // 3600:02d}:{total % 3600 // 60:02d}:{total % 60:02d}"


def progress_message(job: shell_jobs.Job, label: str, started: float, memory: dict | None = None) -> str:
    """Funkcja zwraca opis postępu polecenia: nazwę, czas i liczbę wierszy wyjścia zebranych do tej pory.

    Gdy `progress_regex` trafiło w wyjście, opis kończy się ` · <p> %`; `memory` zachowuje ostatni znany procent, gdy trafienie wypadło
    z przeszukiwanego końca pliku."""
    paths = [job.stdout_path] if job.merge_stderr else [job.stdout_path, job.stderr_path]
    if all(shell_jobs.file_size(path) <= PROGRESS_COUNT_MAX_BYTES for path in paths):
        text = f"{label} · {hhmmss(time.monotonic() - started)} · {sum(shell_jobs.file_lines(path) for path in paths)} wierszy"
    else:
        text = f"{label} · {hhmmss(time.monotonic() - started)}"
    percent = job.progress_pct
    if memory is not None:
        percent = memory["percent"] = percent if percent is not None else memory.get("percent")
    return text if percent is None else f"{text} · {percent:g} %"


def foreground_links(result: core.ToolResult, job: shell_jobs.Job) -> None:
    """Funkcja dokłada odnośnik do pełnego wyjścia polecenia, gdy wynik je ucina.

    Pliki wyjścia zadania istnieją zawsze (stdoutPath, stderrPath), więc nic nie jest zapisywane dodatkowo; pusty stderr i wspólny plik
    przy merge_stderr nie dają drugiego odnośnika."""
    result.add_link(job.stdout_path, "pełne wyjście", "text/plain", f"{job.job_id} stdout")
    if job.stderr_path != job.stdout_path and shell_jobs.file_size(job.stderr_path) > 0:
        result.add_link(job.stderr_path, "pełne wyjście stderr", "text/plain", f"{job.job_id} stderr")


def background_links(result: core.ToolResult, job: shell_jobs.Job) -> None:
    """Funkcja dokłada odnośniki zadania w tle: `danaco://job/<id>/stdout|stderr|status` albo pliki wyjścia (`file://`).

    Zasób jest używany, gdy ten proces go obsługuje; status nie ma pliku, więc bez zasobu nie ma odnośnika."""
    for kind, path in (("stdout", job.stdout_path), ("stderr", job.stderr_path), ("status", "")):
        uri = f"danaco://job/{job.job_id}/{kind}"
        if mcp_resources.is_registered(uri):
            result.add_link(uri, f"zadanie {job.job_id}: {kind}", "text/plain", f"{job.job_id} {kind}")
        elif path and not (kind == "stderr" and job.merge_stderr):
            result.add_link(path, f"zadanie {job.job_id}: {kind}", "text/plain", f"{job.job_id} {kind}")

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
