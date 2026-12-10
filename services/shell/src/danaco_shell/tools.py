#!/usr/bin/env python3
# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/shell/src/danaco_shell/tools.py
# Responsibility:   Program Shell serwera Danaco.
# Dependencies:     services/shell/src/danaco_shell/shell_*.py, services/shell/src/danaco_shell/jobs.py, services/shell/src/danaco_shell/nurt.py
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Program Shell serwera Danaco: Bash (trwała sesja bash), Jobs (zadania w tle), Monitor (obserwacja wyjścia) i PowerShell.

Logikę zadań dostarcza `danaco_shell.jobs`, trwałą sesję bash `danaco_shell.session`, a wykonanie poleceń i akcje zadań moduły
`danaco_shell.shell_*`. Nazwy pól command, background i timeout_s odczytują hooki, więc nie zmieniają się. Treści polecenia program nie
sprawdza (robi to hook); przez mcp_guard przechodzą tylko ścieżki, które otwiera sam: cwd i stdin_file.
"""
from __future__ import annotations

from danaco_core import mcp_core as core
from danaco_core import mcp_guard, mcp_notify, preview  # noqa: F401 — moduły udostępniane przez tools
from danaco_shell import jobs as shell_jobs
from danaco_shell import monitor as shell_monitor
from danaco_shell import nurt as shell_nurt
from danaco_shell.shell_environment import capped_limit, child_environment, failure_digest, failure_line  # noqa: F401 — nazwy udostępniane przez tools
from danaco_shell.shell_events import _POOLS, emit_process, finish_event, manager  # noqa: F401 — nazwy udostępniane przez tools
from danaco_shell.shell_job_actions import (explicit_progress_regex, find_job, job_data, list_jobs_result, purge_jobs_result,  # noqa: F401 — nazwy udostępniane przez tools
                                            read_job_result, rerun_job_result, shells_result, status_row, stop_job_result, wait_any_result,
                                            wait_ceiling)
from danaco_shell.shell_request import background_links, progress_message  # noqa: F401 — nazwy udostępniane przez tools
from danaco_shell.shell_resources import jobs_link, register_resources, resource_job, status_link  # noqa: F401 — nazwy udostępniane przez tools
from danaco_shell.shell_commands import powershell_binary, tool_powershell, tool_shell
from danaco_shell.shell_settings import (_MANAGERS, ACTIONS, AREA, FOREGROUND_S, VERSION, WAIT_MAX_S, WAITING_COMMAND,  # noqa: F401 — nazwy udostępniane przez tools
                                         job_uri, jobs_dir)
from danaco_shell.shell_texts import (POWERSHELL_PROPERTIES, POWERSHELL_TEXT, SHELL_JOB_LEVELS, SHELL_JOB_PROPERTIES, SHELL_JOB_RESULT,
                                      SHELL_JOB_TEXT, SHELL_LEVELS, SHELL_PROPERTIES, SHELL_RESULT, SHELL_TEXT)


def tool_monitor(arg: dict, ctx: core.Context) -> core.ToolResult:
    """Funkcja obsługuje narzędzie Monitor: obserwację wyjścia zadań w tle tej sesji."""
    return shell_monitor.run(manager(), arg, ctx)


def tool_shell_job(arg: dict, ctx: core.Context) -> core.ToolResult:
    action = core.choice_argument(arg, "action", ACTIONS, "")
    if not action:
        raise core.ArgumentError(f"Pole action jest wymagane: {', '.join(ACTIONS)}.")
    mgr = manager()
    if action == "list":
        result = list_jobs_result(mgr, explicit_progress_regex(arg))
        jobs_link(result)
        for item in result.data.get("jobs", []):
            status_link(result, item["jobId"])
        return result
    if action == "purge":
        result = purge_jobs_result(mgr, arg)
        jobs_link(result)
        return result
    if action == "wait_any":
        return wait_any_result(mgr, arg)
    if action == "shells":
        return shells_result(mgr)
    job = find_job(mgr, arg, required=action in ("stop", "rerun"))
    if action == "stop":
        result = stop_job_result(mgr, job, arg)
        status_link(result, job.job_id)
        return result
    if action == "rerun":
        return rerun_job_result(mgr, job, ctx)
    if action in ("status", "output") and arg.get("progress_regex"):
        job.progress_regex = explicit_progress_regex(arg)  # Wartość trafia tylko do pamięci tego wywołania, a plik zadania zostaje bez zmian.
    return read_job_result(mgr, job, arg, ctx, action)


TOOLS = {
    "Bash": core.ToolSpec(
        "Bash", tool_shell, "Powłoka bash", SHELL_TEXT, SHELL_PROPERTIES, ["command"],
        {"readOnlyHint": False, "destructiveHint": True, "idempotentHint": False, "openWorldHint": True}, SHELL_RESULT, "exec",
        levels=SHELL_LEVELS, target=lambda arg: str(arg.get("command") or "-"), mask_output=True),
    "Jobs": core.ToolSpec(
        "Jobs", tool_shell_job, "Zadania w tle", SHELL_JOB_TEXT, SHELL_JOB_PROPERTIES, ["action"],
        {"readOnlyHint": False, "destructiveHint": True, "idempotentHint": False, "openWorldHint": False}, SHELL_JOB_RESULT, "exec",
        levels=SHELL_JOB_LEVELS, target=lambda arg: str(arg.get("job_id") or arg.get("action") or "-"), mask_output=True),
    "Monitor": core.ToolSpec(
        "Monitor", tool_monitor, "Obserwacja zadań w tle", shell_monitor.TEXT, shell_monitor.PROPERTIES, [],
        {"readOnlyHint": True, "destructiveHint": False, "idempotentHint": False, "openWorldHint": False}, shell_monitor.RESULT, "read",
        target=lambda arg: str(arg.get("job_id") or "wszystkie"), mask_output=True),
    "PowerShell": core.ToolSpec(
        "PowerShell", tool_powershell, "PowerShell", POWERSHELL_TEXT, POWERSHELL_PROPERTIES, ["command"],
        {"readOnlyHint": False, "destructiveHint": True, "idempotentHint": False, "openWorldHint": True}, SHELL_RESULT, "exec",
        levels={k: v for k, v in SHELL_LEVELS.items() if k in POWERSHELL_PROPERTIES}, target=lambda arg: str(arg.get("command") or "-"),
        mask_output=True),
}


def bash_enabled() -> bool:
    """Zwraca, czy narzędzie Bash jest wystawione: tylko przy DANACO_CODE_MCP_SHELL_BASH=1, bo powłoką agentów jest Nurt."""
    return bool(core.setting(AREA, "BASH", default=False, kind="bool"))


def tool_definitions() -> dict:
    """Zwraca narzędzia programu; PowerShell tylko, gdy na hoście jest pwsh (albo DANACO_CODE_MCP_SHELL_POWERSHELL_PATH).

    Bash jest wystawiany tylko przy DANACO_CODE_MCP_SHELL_BASH=1 (`bash_enabled`). Definicja Nurt powstaje przy każdym wykazie
    z pamiętanego wyniku `nurt schema tool`, więc zmiana programu nurt zmienia opis.
    """
    hidden = {name for name, shown in (("PowerShell", powershell_binary()), ("Bash", bash_enabled())) if not shown}
    available = {name: spec for name, spec in TOOLS.items() if name not in hidden}
    if shell_nurt.nurt_binary():
        available = {"Nurt": shell_nurt.tool_spec(), **available}
    return available


INSTRUCTIONS = ("Nurt wykonuje programy języka Danaco Nurt z dziennikiem i cofaniem każdej zmiany; to podstawowe narzędzie pracy agenta "
                "na plikach i w systemie. Bash jest wystawiany tylko przy DANACO_CODE_MCP_SHELL_BASH=1; wtedy wykonuje polecenia, "
                "katalog i zmienne przechodzą między wywołaniami, a polecenie dłuższe niż 3 s działa dalej w tle. "
                "Jobs obsługuje zadania w tle, Monitor obserwuje ich wyjście na żywo, PowerShell wykonuje pwsh. Pełne wyjście leży w plikach "
                "zadań; wynik zawiera początek i koniec wyjścia.")

SERVER = core.Server("Danaco Shell", VERSION, tool_definitions, INSTRUCTIONS, area=AREA)


class DetachedCall:
    """Klasa reprezentuje zadanie job-N wywołania narzędzia przeniesionego w tło przez rdzeń (`mcp_detach`)."""

    def __init__(self, mgr: shell_jobs.JobManager, job: shell_jobs.Job) -> None:
        self.mgr, self.job, self.job_id = mgr, job, job.job_id

    def finish(self, text: str, failed: bool) -> None:
        self.mgr.finish_internal(self.job, mcp_guard.mask(core.strip_mark(text)), failed)  # Oznaczenie dopisuje już wynik Jobs.


def start_detached(tool: str, request_id: object, cancel) -> DetachedCall | None:
    """Obsługa rdzenia: zakłada zadanie w tle dla wywołania `tool`, które nie odpowiedziało w 3 s."""
    del request_id
    mgr = manager()
    return DetachedCall(mgr, mgr.begin_internal(tool, cancel))


core.mcp_detach.register(start_detached, exempt=tuple(TOOLS))


def tools_list() -> list[dict]:
    return SERVER.tools_list()

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
