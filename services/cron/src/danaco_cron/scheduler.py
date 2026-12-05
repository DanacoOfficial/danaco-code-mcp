# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/cron/src/danaco_cron/scheduler.py
# Responsibility:   Wykonawca harmonogramu.
# Dependencies:     none
# Author:           Danaco Official
# Version:          1.0.0, 2026-12-05
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Wykonawca harmonogramu: wątek w procesie serwera, odporny na wyjątki; zadania przejmowane pod blokadą pliku magazynu."""
from __future__ import annotations

import atexit
import datetime
import os
import threading
from typing import Any

from danaco_core import mcp_environment, mcp_guard, preview

from danaco_cron import actions, schedule, store

TICK_VARIABLE = "DANACO_CODE_MCP_CRON_TICK_S"
DEFAULT_TICK_S = 1.0
MISSED_GRACE_S = 120
_STATE: dict[str, Any] = {"thread": None, "stop": threading.Event()}
_LOCK = threading.Lock()


def tick_seconds() -> float:
    try:
        return max(0.05, float(str(mcp_environment.env_get(TICK_VARIABLE, "")).strip() or DEFAULT_TICK_S))
    except ValueError:
        return DEFAULT_TICK_S


def claim_due(now: datetime.datetime) -> list[dict[str, Any]]:
    """Wyznacza zadania do uruchomienia, aktualizuje liczniki i terminy oraz zwraca ich kopie; wygasłe oznacza `expired`.

    Termin spóźniony o więcej niż `MISSED_GRACE_S` jest pomijany (przeliczany bez uruchomienia). Polecenie, którego poprzednie uruchomienie
    trwa (blokada pliku zadania), jest pomijane bez zużycia licznika uruchomień; kopia zadania do uruchomienia niesie wtedy `lock_fd`."""
    due: list[dict[str, Any]] = []
    try:
        with store.transaction() as document:
            for job in document.active():
                try:
                    claimed = _claim(job, now)
                except (KeyError, TypeError, ValueError) as caught:
                    job["state"] = "expired"
                    mcp_guard.audit({"event": "cron_invalid_job", "job": job.get("id", ""), "error": type(caught).__name__})
                    continue
                if claimed is not None:
                    due.append(claimed)
    except BaseException:
        for job in due:
            if job.get("lock_fd") is not None:
                os.close(job["lock_fd"])
        raise
    return due


def _claim(job: dict[str, Any], now: datetime.datetime) -> dict[str, Any] | None:
    """Aktualizuje jedno aktywne zadanie; zwraca kopię do uruchomienia albo None."""
    if job.get("expires") and store.parse_time(job["expires"]) <= now:
        job["state"] = "expired"
        return None
    planned = store.parse_time(job["next_run"])
    if planned > now:
        return None
    parsed = schedule.parse(job["schedule"])
    if (now - planned).total_seconds() > MISSED_GRACE_S:
        job["next_run"] = store.format_time(parsed.next_after(now))
        return None
    following = store.format_time(parsed.next_after(now))
    runs = int(job.get("runs", 0)) + 1
    limit = int(job["max_runs"]) if job.get("max_runs") else 0
    bash = job["action"]["type"] == "bash"
    lock = actions.acquire_run_lock(job["id"]) if bash else None
    job["next_run"] = following
    if bash and lock is None:
        mcp_guard.audit({"event": "cron_skip_overlap", "job": job["id"]})
        return None
    job["runs"] = runs
    job["last_run"] = store.format_time(now)
    if limit and runs >= limit:
        job["state"] = "completed"
    return {**job, **({"lock_fd": lock} if lock is not None else {})}


def run_once(now: datetime.datetime | None = None) -> int:
    """Jeden obieg wykonawcy; zwraca liczbę uruchomionych zadań. Błąd jednego zadania nie przerywa pozostałych."""
    moment = now or datetime.datetime.now().replace(microsecond=0)
    started = 0
    for job in claim_due(moment):
        try:
            actions.execute(job, moment)
            started += 1
        except Exception as caught:  # noqa: BLE001 — wykonawca nie może zakończyć się z powodu jednego zadania
            if job.get("lock_fd") is not None:
                try:
                    os.close(job["lock_fd"])
                except OSError:
                    pass
            mcp_guard.audit({"event": "cron_error", "job": job["id"], "error": type(caught).__name__})
            try:
                preview.emit("process", actions.TOOL, "error", job["id"], f"Cron {job['id']}: błąd uruchomienia ({type(caught).__name__})",
                             job=job["id"])
            except Exception:  # noqa: BLE001 — błąd podglądu nie przerywa obiegu wykonawcy
                pass
    return started


def _loop(stop: threading.Event) -> None:
    while not stop.wait(tick_seconds()):
        try:
            run_once()
        except Exception as caught:  # noqa: BLE001 — pętla wykonawcy jest odporna na każdy wyjątek
            mcp_guard.audit({"event": "cron_loop_error", "error": type(caught).__name__})


def start() -> bool:
    """Uruchamia wątek wykonawcy, jeśli jeszcze nie działa; zwraca True przy nowym starcie."""
    with _LOCK:
        thread = _STATE["thread"]
        if thread is not None and thread.is_alive():
            return False
        stop = threading.Event()
        thread = threading.Thread(target=_loop, args=(stop,), name="danaco-cron", daemon=True)
        _STATE.update(thread=thread, stop=stop)
        if not _STATE.get("atexit"):
            atexit.register(actions.terminate_all)
            _STATE["atexit"] = True
        thread.start()
        return True


def stop() -> None:
    with _LOCK:
        _STATE["stop"].set()
        thread = _STATE["thread"]
    if thread is not None:
        thread.join(timeout=5)
        _STATE["thread"] = None

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
