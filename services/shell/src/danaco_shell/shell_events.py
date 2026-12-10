# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/shell/src/danaco_shell/shell_events.py
# Responsibility:   Menedżer zadań sesji programu Shell oraz zdarzenia końca zadania: dziennik aktywności, powiadomienie klienta i podgląd procesów.
# Dependencies:     services/shell/src/danaco_shell/jobs.py, services/shell/src/danaco_shell/session.py, services/shell/src/danaco_shell/shell_settings.py
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Menedżer zadań sesji programu Shell oraz zdarzenia końca zadania.

Koniec zadania w tle zapisuje jedno zdanie w dzienniku aktywności, wysyła powiadomienie `notifications/message` (logger danaco.shell)
i zdarzenie podglądu `process`. Menedżer zadań i pula trwałych powłok powstają raz na sesję procesu."""
from __future__ import annotations

from danaco_core import activity
from danaco_core import mcp_core as core
from danaco_core import mcp_guard, mcp_notify, mcp_resources, preview, session_summary
from danaco_shell import jobs as shell_jobs
from danaco_shell import session as shell_session
from danaco_shell.shell_settings import _MANAGERS, _MANAGERS_LOCK, NOTIFY_PARAM, job_uri, jobs_dir, shell_setting


def journal_status(job: shell_jobs.Job) -> str:
    """Funkcja zwraca status zdarzenia dziennika dla zakończonego zadania: ok, stopped, limit, exited (kod ≠ 0) albo error (utrata, błąd uruchomienia)."""
    if job.state == "done":
        return "ok"
    if job.state == "stopped":
        return "stopped"
    if job.timed_out:
        return "limit"
    if job.state == "lost" or job.runner_error or job.exit_code is None:
        return "error"
    return "exited"


def finish_event(job: shell_jobs.Job) -> None:
    """Funkcja zapisuje w dzienniku aktywności wpis o zakończeniu zadania w tle (jedno zdanie, bez treści wyjścia)."""
    if not job.background or not shell_setting("JOBS_DIGEST", default=True, kind="bool") or not activity.view_enabled():
        return
    name = mcp_guard.mask(job.label) or job.job_id
    duration = activity.format_duration(job.duration_ms)
    status = journal_status(job)
    if status == "ok":
        digest = f"Zadanie {name} zakończone: kod 0, {duration}"
    elif status == "stopped":
        digest = f"Zadanie {name} zatrzymane po {duration}"
    elif status == "limit":
        digest = f"Zadanie {name} przekroczyło limit czasu {job.timeout_s} s"
    elif job.state == "lost":
        digest = f"Zadanie {name} utracone: proces nadzorujący zniknął bez wyniku"
    elif status == "exited":
        digest = f"Zadanie {name} zakończone z kodem {job.exit_code}, {duration}"
    else:
        digest = f"Zadanie {name} nie zostało wykonane: {activity.clip(job.runner_error or 'brak kodu wyjścia', 120)}"
    activity.record(activity.make_event(job.session, "Jobs", "exec", status, job.job_id, digest,
                                        elapsed_ms=job.duration_ms, ref=job.job_id, corr=job.job_id, exit_code=job.exit_code),
                    notify=False)  # Powiadomienie klienta wysyła `notify_finish` (logger danaco.shell), więc bez duplikatu danaco.activity.
    notify_finish(job)


def notify_finish(job: shell_jobs.Job) -> None:
    """Funkcja powiadamia klienta o zakończeniu zadania w tle: `JOBS_NOTIFY` = exit (domyślnie, zawsze), error (tylko kod ≠ 0) albo none."""
    mode = shell_setting(NOTIFY_PARAM, job.notify if job.notify in shell_jobs.NOTIFY_MODES else None, "exit", choices=shell_jobs.NOTIFY_MODES)
    code = job.exit_code
    failed = code != 0
    if mode == "none" or (mode == "error" and not failed):
        return
    seconds = job.duration_ms // 1000
    lines = shell_jobs.file_lines(job.stdout_path) + (shell_jobs.file_lines(job.stderr_path) if not job.merge_stderr else 0)
    text = (f"{job.job_id} zakończony: kod {'brak' if code is None else code}, "
            f"{seconds // 3600:02d}:{seconds % 3600 // 60:02d}:{seconds % 60:02d}, {lines} wierszy" + (f" · {mcp_guard.mask(job.label)}" if job.label else ""))
    mcp_notify.log("warning" if failed else "info", "danaco.shell", text)


_POOLS: dict = {}


def session_pool(mgr: shell_jobs.JobManager) -> shell_session.SessionPool:
    """Funkcja zwraca pulę trwałych powłok bieżącej sesji (katalog stanu leży obok zadań sesji)."""
    with _MANAGERS_LOCK:
        pool = _POOLS.get(mgr.session_dir)
        if pool is None:
            pool = _POOLS[mgr.session_dir] = shell_session.SessionPool(mgr.session_dir)
    return pool


def tail_lines(job: shell_jobs.Job, count: int = 5) -> list[str]:
    """Funkcja zwraca najwyżej `count` ostatnich niepustych wierszy wyjścia zadania, zamaskowanych i skróconych do 200 znaków."""
    text = shell_jobs.clean_text(shell_jobs.tail_of(job.stdout_path, 4096))
    if job.stderr_path != job.stdout_path:
        text += "\n" + shell_jobs.clean_text(shell_jobs.tail_of(job.stderr_path, 2048))
    return [mcp_guard.mask(line)[:200] for line in text.splitlines() if line.strip()][-count:]


def emit_process(job: shell_jobs.Job, tool: str, state: str, summary: str = "") -> None:
    """Funkcja wysyła zdarzenie podglądu `process` (stan, kod wyjścia, czas, ostatnie wiersze); błąd podglądu nie przerywa narzędzia."""
    code = job.exit_code if job.finished else None
    preview.emit("process", tool, state=state, target=mcp_guard.mask(job.command)[:300], summary=summary or mcp_guard.mask(job.label or ""),
                 job=job.job_id, exit_code=code, elapsed_s=round(job.duration_ms / 1000, 1), tail=tail_lines(job) if job.finished else [],
                 cwd=job.cwd, background=job.background)


def finished_state(job: shell_jobs.Job) -> str:
    """Funkcja zwraca stan zdarzenia podglądu zakończonego zadania: ok, stopped albo error."""
    return {"done": "ok", "stopped": "stopped"}.get(job.state, "error")


def on_job_finish(job: shell_jobs.Job) -> None:
    """Funkcja obsługuje koniec zadania: wysyła zdarzenie podglądu i zapisuje wpis dziennika aktywności."""
    emit_process(job, "PowerShell" if job.label.startswith("pwsh") else ("Bash" if not job.background else "Jobs"), finished_state(job))
    finish_event(job)


shell_jobs.CANCEL_CHECK = mcp_notify.cancelled  # Oczekiwanie Jobs kończy się po anulowaniu wywołania przez klienta.


def manager() -> shell_jobs.JobManager:
    """Funkcja zwraca menedżera zadań bieżącej sesji; ustawienia (limity, sprzątanie) odświeżają się przy każdym wywołaniu."""
    session, directory = core.session_id(), jobs_dir()
    with _MANAGERS_LOCK:
        mgr = _MANAGERS.get((session, directory))
        created = mgr is None
        if mgr is None:
            mgr = shell_jobs.JobManager(directory, session, on_finish=on_job_finish,
                                        on_change=lambda reason: session_summary.refresh(reason, session=session),
                                        on_state=lambda job, reason: mcp_resources.notify_updated(job_uri(job.job_id, "status")))
            _MANAGERS[(session, directory)] = mgr
    mgr.jobs_max = max(1, int(shell_setting("JOBS_MAX", default=8, kind="int")))
    mgr.keep_days = float(shell_setting("JOBS_KEEP_DAYS", default=2, kind="float"))
    mgr.stall_s = max(0, int(shell_setting("JOBS_STALL_S", default=300, kind="int")))
    if created:
        mgr.ensure_dirs()
        mgr.prune_old()
    return mgr

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
