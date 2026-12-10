# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/shell/src/danaco_shell/shell_resources.py
# Responsibility:   Zasoby MCP zadań w tle programu Shell: odnośniki danaco://job i danaco://jobs oraz rejestracja dostawców zasobów.
# Dependencies:     services/shell/src/danaco_shell/shell_events.py, services/shell/src/danaco_shell/shell_job_actions.py
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Zasoby MCP zadań w tle programu Shell.

Zasób `danaco://job/<id>/stdout` i `danaco://job/<id>/stderr` zwraca plik wyjścia zadania, `danaco://job/<id>/status` wiersz stanu taki
jak `action=status`, a `danaco://jobs` wykaz zadań taki jak `action=list`."""
from __future__ import annotations

import os
import pathlib

from danaco_core import mcp_core as core
from danaco_core import mcp_resources
from danaco_shell import jobs as shell_jobs
from danaco_shell.shell_events import manager
from danaco_shell.shell_job_actions import list_jobs_result, status_row
from danaco_shell.shell_settings import JOB_ID_RE, JOBS_URI, job_uri


def status_link(result: core.ToolResult, job_id: str) -> None:
    """Funkcja dokłada odnośnik `danaco://job/<id>/status`, gdy ten proces obsługuje taki zasób."""
    uri = job_uri(job_id, "status")
    if mcp_resources.is_registered(uri):
        result.add_link(uri, f"zadanie {job_id}: status", "text/plain", f"{job_id} status")


def jobs_link(result: core.ToolResult) -> None:
    """Funkcja dokłada odnośnik `danaco://jobs` (wykaz zadań), gdy ten proces obsługuje taki zasób."""
    if mcp_resources.is_registered(JOBS_URI):
        result.add_link(JOBS_URI, "wykaz zadań w tle", "text/plain", "jobs")


def resource_job(params: dict) -> shell_jobs.Job:
    """Funkcja zwraca zadanie z parametru `id` adresu zasobu; identyfikator spoza `job-N` daje ValueError, a nieznany FileNotFoundError."""
    job_id = params.get("id", "")
    if not JOB_ID_RE.fullmatch(job_id):
        raise ValueError("identyfikator zadania musi mieć postać job-N.")
    try:
        return manager().get(job_id)
    except shell_jobs.JobNotFound:
        raise FileNotFoundError(job_id) from None


def read_job_stream(kind: str):
    """Funkcja zwraca obsługę odczytu zasobu wyjścia zadania (`stdout` albo `stderr`)."""
    def reading(_uri: str, params: dict):
        """Funkcja zwraca plik wyjścia zadania i typ MIME; brak pliku daje FileNotFoundError."""
        job = resource_job(params)
        path = job.stdout_path if kind == "stdout" else job.stderr_path
        if not os.path.isfile(path):
            raise FileNotFoundError(path)
        return pathlib.Path(path), "text/plain"
    return reading


def read_job_status(_uri: str, params: dict):
    """Funkcja zwraca tekst taki jak `action=status` (wiersz stanu zadania)."""
    job = resource_job(params)
    mgr = manager()
    return status_row(mgr, mgr.refresh(job)), "text/plain"


def read_jobs(_uri: str, _params: dict):
    """Funkcja zwraca tekst taki jak `action=list`."""
    return list_jobs_result(manager()).text, "text/plain"


def list_job_resources(kind: str):
    """Funkcja zwraca obsługę wykazu zasobów rodzaju `kind` dla zadań w tle."""
    def listing() -> list[dict]:
        """Funkcja zwraca adresy i nazwy zasobów rodzaju `kind` wszystkich zadań w tle."""
        return [{"uri": job_uri(job.job_id, kind), "name": f"{job.job_id} {kind}"} for job in manager().list_jobs(background_only=True)]
    return listing


def register_resources() -> None:
    """Funkcja rejestruje zasoby zadań (`danaco://job/{id}/stdout|stderr|status`, `danaco://jobs`); serwer woła ją przed `initialize`."""
    for kind, description, read_fn in (("stdout", "Wyjście standardowe zadania w tle.", read_job_stream("stdout")),
                                       ("stderr", "Wyjście błędów zadania w tle.", read_job_stream("stderr")),
                                       ("status", "Wiersz stanu zadania w tle.", read_job_status)):
        mcp_resources.register(mcp_resources.Provider(job_uri("{id}", kind), f"job {kind}", description, "text/plain",
                                                      list_job_resources(kind), read_fn, subscribable=kind == "status"))
    mcp_resources.register(mcp_resources.Provider(
        JOBS_URI, "jobs", "Wykaz zadań w tle tej sesji.", "text/plain",
        lambda: [{"uri": JOBS_URI, "name": "jobs"}], read_jobs))

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
