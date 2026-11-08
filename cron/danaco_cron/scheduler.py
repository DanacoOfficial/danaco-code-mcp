# Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official
"""Wykonawca harmonogramu: wątek w procesie serwera, odporny na wyjątki; zadania przejmowane pod blokadą pliku magazynu."""
from __future__ import annotations

import datetime
import threading
from typing import Any

from danaco_core import mcp_environment, mcp_guard, preview

from danaco_cron import actions, schedule, store

TICK_VARIABLE = "DANACO_CODE_CLI_TOOLS_CRON_TICK_S"
DEFAULT_TICK_S = 1.0
_STATE: dict[str, Any] = {"thread": None, "stop": threading.Event()}
_LOCK = threading.Lock()


def tick_seconds() -> float:
    try:
        return max(0.05, float(str(mcp_environment.env_get(TICK_VARIABLE, "")).strip() or DEFAULT_TICK_S))
    except ValueError:
        return DEFAULT_TICK_S


def claim_due(now: datetime.datetime) -> list[dict[str, Any]]:
    """Wyznacza zadania do uruchomienia, aktualizuje liczniki i terminy oraz zwraca ich kopie; wygasłe oznacza `expired`."""
    due: list[dict[str, Any]] = []
    with store.transaction() as document:
        for job in document.active():
            if job.get("expires") and store.parse_time(job["expires"]) <= now:
                job["state"] = "expired"
                continue
            if store.parse_time(job["next_run"]) > now:
                continue
            job["runs"] = int(job.get("runs", 0)) + 1
            job["last_run"] = store.format_time(now)
            parsed = schedule.parse(job["schedule"])
            job["next_run"] = store.format_time(parsed.next_after(now))
            limit = job.get("max_runs")
            if limit and job["runs"] >= int(limit):
                job["state"] = "completed"
            due.append(dict(job))
    return due


def run_once(now: datetime.datetime | None = None) -> int:
    """Jeden obieg wykonawcy; zwraca liczbę uruchomionych zadań. Błąd jednego zadania nie przerywa pozostałych."""
    moment = now or datetime.datetime.now().replace(microsecond=0)
    started = 0
    for job in claim_due(moment):
        try:
            actions.execute(job, moment)
            started += 1
        except Exception as caught:  # noqa: BLE001 — wykonawca nie może zakończyć się z powodu jednego zadania
            mcp_guard.audit({"event": "cron_error", "job": job["id"], "error": type(caught).__name__})
            preview.emit("process", actions.TOOL, "error", job["id"], f"Cron {job['id']}: błąd uruchomienia ({type(caught).__name__})",
                         job=job["id"])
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
        thread.start()
        return True


def stop() -> None:
    with _LOCK:
        _STATE["stop"].set()
        thread = _STATE["thread"]
    if thread is not None:
        thread.join(timeout=5)
        _STATE["thread"] = None
