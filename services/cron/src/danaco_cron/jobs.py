# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/cron/src/danaco_cron/jobs.py
# Responsibility:   Operacje na zadaniach cyklicznych.
# Dependencies:     none
# Author:           Danaco Official
# Version:          1.0.0, 2026-12-05
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Operacje na zadaniach cyklicznych: tworzenie z walidacją i limitami (ryzyko „Cron uruchamia zadania poza sesją”), wykaz, usuwanie."""
from __future__ import annotations

import datetime
from typing import Any

from danaco_core import mcp_guard

from danaco_cron import actions, schedule, store

MAX_COMMAND = 4000
MAX_TEXT = 2000
MAX_RUNS_LIMIT = 100000


class JobError(ValueError):
    """Błąd walidacji albo limitu; `code` odpowiada kodom błędów rdzenia."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


def create(spec: dict[str, Any], now: datetime.datetime | None = None) -> dict[str, Any]:
    """Tworzy zadanie. `spec`: schedule, command albo message, cwd, max_runs, expires, name. Zwraca zapisane zadanie."""
    moment = now or datetime.datetime.now().replace(microsecond=0)
    command, message = (spec.get("command") or "").strip(), (spec.get("message") or "").strip()
    if bool(command) == bool(message):
        raise JobError("invalid_argument", "Należy podać dokładnie jedno z pól: command (polecenie bash) albo message (komunikat do skrzynki sesji).")
    if len(command) > MAX_COMMAND or len(message) > MAX_TEXT:
        raise JobError("invalid_argument", f"Polecenie może mieć do {MAX_COMMAND} znaków, komunikat do {MAX_TEXT}.")
    try:
        parsed = schedule.parse(spec.get("schedule", ""))
        expires = schedule.parse_expiry(spec["expires"], moment) if spec.get("expires") else None
        first = parsed.next_after(moment)
    except schedule.ScheduleError as error:
        raise JobError("invalid_argument", str(error)) from None
    max_runs = spec.get("max_runs")
    try:
        if max_runs is not None and not 1 <= int(max_runs) <= MAX_RUNS_LIMIT:
            raise ValueError
    except (TypeError, ValueError):
        raise JobError("invalid_argument", f"Pole max_runs musi być liczbą całkowitą od 1 do {MAX_RUNS_LIMIT}.") from None
    if command and spec.get("confirm_command") is not True:
        raise JobError("invalid_argument", "Polecenie bash w zadaniu cyklicznym wymaga jawnej zgody: ustaw confirm_command=true. "
                       "Polecenie crona nie przechodzi przez hooki w chwili wykonania, a zadanie działa także po zmianie stanu blokad sesji.")
    action: dict[str, Any] = {"type": "bash", "command": command} if command else {"type": "message", "text": message}
    if command:
        timeout = spec.get("timeout_s")
        try:
            if timeout is not None and not 1 <= int(timeout) <= actions.MAX_TIMEOUT_S:
                raise ValueError
        except (TypeError, ValueError):
            raise JobError("invalid_argument", f"Pole timeout_s musi być liczbą całkowitą od 1 do {actions.MAX_TIMEOUT_S}.") from None
        action["timeout_s"] = int(timeout) if timeout is not None else actions.default_timeout()
        action["confirmed"] = True
    if command and spec.get("cwd"):
        try:
            action["cwd"] = mcp_guard.check_path("read", str(spec["cwd"]), tool="CronCreate")
        except mcp_guard.PolicyDenied as error:
            raise JobError("protected_path", str(error)) from None
    with store.transaction() as document:
        if len(document.active()) >= store.max_jobs():
            raise JobError("limit", f"Osiągnięto limit aktywnych zadań cyklicznych ({store.max_jobs()}); usuń zbędne narzędziem CronDelete.")
        job = {"id": document.next_id(), "name": (spec.get("name") or "").strip()[:80], "schedule": parsed.text, "action": action,
               "state": "active", "created": store.format_time(moment), "next_run": store.format_time(first), "last_run": "",
               "runs": 0, "max_runs": int(max_runs) if max_runs else None,
               "expires": store.format_time(expires) if expires else ""}
        document.jobs.append(job)
    mcp_guard.audit({"event": "cron_create", "tool": "CronCreate", "job": job["id"], "action": action["type"]})
    return dict(job)


def list_jobs(state: str = "all") -> list[dict[str, Any]]:
    jobs = store.snapshot()
    return jobs if state == "all" else [job for job in jobs if job.get("state") == state]


def delete(job_id: str) -> dict[str, Any]:
    with store.transaction() as document:
        job = document.find(job_id)
        if job is None:
            raise JobError("not_found", f"Nie znaleziono zadania cyklicznego {job_id}.")
        document.jobs.remove(job)
    actions.terminate_job(job_id)
    mcp_guard.audit({"event": "cron_delete", "tool": "CronDelete", "job": job_id})
    return job


def action_text(job: dict[str, Any]) -> str:
    action = job["action"]
    return f"bash: {action['command']}" if action["type"] == "bash" else f"komunikat: {action['text']}"

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
