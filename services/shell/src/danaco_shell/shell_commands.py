# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/shell/src/danaco_shell/shell_commands.py
# Responsibility:   Obsługa narzędzi Bash i PowerShell: start zadania w tle, wynik startu i wybór programu PowerShell.
# Dependencies:     services/shell/src/danaco_shell/shell_run.py, services/shell/src/danaco_shell/shell_request.py, services/shell/src/danaco_shell/jobs.py
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Obsługa narzędzi Bash i PowerShell.

Moduł przyjmuje wywołanie narzędzia, zatwierdza żądanie (`parse_shell_request`) i kieruje polecenie do trwałej sesji bash,
do zadania w tle albo do osobnego procesu PowerShell.
"""
from __future__ import annotations

import os
import shlex
import shutil

from danaco_core import mcp_core as core
from danaco_core import mcp_environment
from danaco_shell import jobs as shell_jobs
from danaco_shell.shell_environment import child_environment
from danaco_shell.shell_events import emit_process, manager, session_pool
from danaco_shell.shell_request import ShellRequest, background_links, parse_shell_request
from danaco_shell.shell_run import follow_enabled, followed_result, foreground_result, run_in_session
from danaco_shell.shell_settings import shell_setting


def start_job(mgr: shell_jobs.JobManager, request: ShellRequest, rerun_of: str = "") -> shell_jobs.Job:
    """Funkcja uruchamia zadanie w tle z zatwierdzonego żądania (Bash background, rerun); stan trwałej powłoki odtwarza przed poleceniem."""
    prelude = session_pool(mgr).prelude(request.shell)
    if prelude and request.extra_env:  # Eksporty z migawki nie mogą nadpisać pola env.
        prelude += "\n" + "".join(f"export {name}={shlex.quote(str(value))}; " for name, value in request.extra_env.items()) + "true"
    return mgr.start(request.command, cwd=request.cwd, env=child_environment(request.extra_env), timeout_s=request.timeout_s,
                     stdin_text=request.stdin_text, stdin_file=request.stdin_file or None, merge_stderr=request.merge_stderr,
                     label=request.label, limits=request.limits, background=request.background, track_cwd=False,
                     extra_env=request.extra_env, rerun_of=rerun_of, progress_regex=request.progress_regex, notify=request.notify,
                     prelude=prelude)


def background_result(job: shell_jobs.Job, request: ShellRequest, tool: str) -> core.ToolResult:
    """Funkcja zwraca wynik startu zadania w tle: numer zadania, katalog i pliki wyjścia."""
    data = {"jobId": job.job_id, "cwd": request.cwd, "stdoutPath": job.stdout_path, "stderrPath": job.stderr_path, "state": "running",
            "truncated": False}
    line = f"JOB {job.job_id}"
    result = core.ToolResult(data=data, confirm={"quiet": line, "compact": line}, digest=f"Uruchomiono zadanie {job.job_id} w tle",
                             target=request.command, ref=job.job_id, status="running", allow_save=False)
    background_links(result, job)
    emit_process(job, tool, "running", "w tle")
    return result


def tool_shell(arg: dict, ctx: core.Context) -> core.ToolResult:
    """Funkcja obsługuje narzędzie Bash: polecenie pierwszego planu w trwałej sesji albo zadanie w tle; zgłasza ToolError przy limicie zadań."""
    mgr = manager()
    request = parse_shell_request(arg, ctx, mgr)
    if not request.background:
        return run_in_session(mgr, request)
    try:
        job = start_job(mgr, request)
    except shell_jobs.JobLimit as error:
        raise core.ToolError("limit", str(error), "Zatrzymaj zbędne zadanie: Jobs z action=stop albo poczekaj.") from None
    if follow_enabled():
        return followed_result(mgr, job, request, "Bash")
    return background_result(job, request, "Bash")


POWERSHELL_ARGV = ("-NoLogo", "-NoProfile", "-NonInteractive", "-Command")


def powershell_binary() -> str:
    """Funkcja zwraca program PowerShell: zmienna DANACO_CODE_MCP_SHELL_POWERSHELL_PATH, potem PATH, potem katalog `bin` programów Danaco.

    Katalog programów Danaco jest ostatnim źródłem, bo PATH procesu serwera MCP bywa systemowy i nie zawiera katalogu programów."""
    configured = str(shell_setting("POWERSHELL_PATH", default="") or "")
    catalog = os.path.join(mcp_environment.programs_root(), "bin", "pwsh")
    fallback = catalog if os.access(catalog, os.X_OK) else ""
    return configured or shutil.which("pwsh") or shutil.which("powershell") or fallback


def tool_powershell(arg: dict, ctx: core.Context) -> core.ToolResult:
    """Funkcja obsługuje narzędzie PowerShell w osobnym procesie; zgłasza ToolError bez programu pwsh i przy limicie zadań."""
    binary = powershell_binary()
    if not binary:
        raise core.ToolError("unavailable", "Brak programu pwsh na hoście sesji.", "Polecenia PowerShell w maszynie Windows: VmWindowsExec.")
    mgr = manager()
    request = parse_shell_request(arg, ctx, mgr)
    label = request.label or "pwsh"
    request.label = label if label.startswith("pwsh") else f"pwsh: {label}"
    try:
        job = mgr.start(request.command, cwd=request.cwd, env=child_environment(request.extra_env),
                        timeout_s=request.timeout_s, stdin_text=request.stdin_text,
                        stdin_file=request.stdin_file or None, merge_stderr=request.merge_stderr, label=request.label, limits=request.limits,
                        background=request.background, track_cwd=False, extra_env=request.extra_env, progress_regex=request.progress_regex,
                        notify=request.notify, argv=[binary, *POWERSHELL_ARGV])
    except shell_jobs.JobLimit as error:
        raise core.ToolError("limit", str(error), "Zatrzymaj zbędne zadanie: Jobs z action=stop albo poczekaj.") from None
    if request.background:
        if follow_enabled():
            return followed_result(mgr, job, request, "PowerShell")
        return background_result(job, request, "PowerShell")
    return foreground_result(mgr, job, request, "PowerShell")

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
