# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/cron/src/danaco_cron/actions.py
# Responsibility:   Akcje zadań cyklicznych.
# Dependencies:     none
# Author:           Danaco Official
# Version:          1.0.0, 2026-12-05
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Akcje zadań cyklicznych: polecenie bash w tle (własna grupa procesów, wyjście do pliku, limit czasu, blokada nakładania) albo wpis do
skrzynki sesji `inbox.jsonl`.

Akcje nie uruchamiają agentów AI (ryzyko „Cron uruchamia zadania poza sesją”)."""
from __future__ import annotations

import datetime
import fcntl
import hashlib
import json
import os
import signal
import subprocess
import threading
from typing import Any

from danaco_core import mcp_environment, mcp_guard, preview

from danaco_cron import store

TOOL = "CronRun"
KEEP_LOGS_PER_JOB = 10
TAIL_LINES = 5
TIMEOUT_VARIABLE = "DANACO_CODE_MCP_CRON_TIMEOUT_S"
DEFAULT_TIMEOUT_S = 900
MAX_TIMEOUT_S = 86400
KILL_GRACE_S = 3.0
WRAPPER = 'bash -c "$1"; code=$?; printf "\\n[koniec: kod %s]\\n" "$code"; exit "$code"'
_RUNNING: dict[int, tuple[str, subprocess.Popen[bytes]]] = {}
_RUNNING_LOCK = threading.Lock()


def _emit(*args: Any, **fields: Any) -> None:
    """Zdarzenie podglądu operatora; wyjątek podglądu nie przerywa wykonania ani wątku oczekującego na proces."""
    try:
        preview.emit(*args, **fields)
    except Exception:  # noqa: BLE001 — podgląd jest dodatkiem
        pass


def default_timeout() -> int:
    """Zwraca domyślny limit czasu polecenia w sekundach (zmienna środowiskowa, od 1 do doby)."""
    return min(MAX_TIMEOUT_S, max(1, mcp_environment.env_int(TIMEOUT_VARIABLE, DEFAULT_TIMEOUT_S)))


def output_directory() -> str:
    path = os.path.join(store.directory(create=True), "output")
    os.makedirs(path, mode=0o770, exist_ok=True)
    return path


def _prune_logs(directory: str, job_id: str) -> None:
    prefix = f"{job_id}-"
    logs = sorted(name for name in os.listdir(directory) if name.startswith(prefix) and name.endswith(".log"))
    for name in logs[:-KEEP_LOGS_PER_JOB]:
        try:
            os.remove(os.path.join(directory, name))
        except OSError:
            continue


def _tail(path: str) -> list[str]:
    try:
        with open(path, encoding="utf-8", errors="replace") as handle:
            lines = handle.read().splitlines()
    except OSError:
        return []
    return [mcp_guard.mask(line)[:200] for line in lines if line.strip()][-TAIL_LINES:]


def acquire_run_lock(job_id: str) -> int | None:
    """Blokada pliku zadania (`flock`, bez czekania): drugie uruchomienie tego samego zadania, także z innego procesu sesji, jest pomijane.

    Zwraca deskryptor blokady (zwalnia go koniec polecenia) albo None, gdy poprzednie uruchomienie jeszcze trwa."""
    path = os.path.join(store.directory(create=True), f"{job_id}.run.lock")
    descriptor = os.open(path, os.O_RDWR | os.O_CREAT, 0o600)
    try:
        fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        os.close(descriptor)
        return None
    return descriptor


def _kill_group(process: subprocess.Popen[bytes], sig: int) -> None:
    try:
        os.killpg(process.pid, sig)
    except (ProcessLookupError, PermissionError):
        pass


def _stop_process(process: subprocess.Popen[bytes]) -> None:
    """Kończy grupę procesów polecenia: SIGTERM, po `KILL_GRACE_S` SIGKILL."""
    _kill_group(process, signal.SIGTERM)
    try:
        process.wait(timeout=KILL_GRACE_S)
    except subprocess.TimeoutExpired:
        pass
    _kill_group(process, signal.SIGKILL)


def _finish(process: subprocess.Popen[bytes], job: dict[str, Any], log: str, started: float, lock: int | None) -> None:
    limit = int(job["action"].get("timeout_s") or default_timeout())
    timed_out = False
    try:
        code = process.wait(timeout=limit)
    except subprocess.TimeoutExpired:
        timed_out = True
        _stop_process(process)
        code = process.wait()
        with open(log, "ab") as handle:
            handle.write(f"\n[przerwano: przekroczono limit czasu {limit} s]\n".encode())
    finally:
        with _RUNNING_LOCK:
            _RUNNING.pop(process.pid, None)
        if lock is not None:
            os.close(lock)
    elapsed = round(datetime.datetime.now().timestamp() - started, 1)
    try:
        with store.transaction() as document:
            record = document.find(job["id"])
            if record is not None:
                record["last_exit"] = code
    except (OSError, store.StoreError):
        pass
    _emit("process", TOOL, "ok" if code == 0 else "error", job["id"],
                 f"Cron {job['id']}: " + (f"przerwano po {limit} s" if timed_out else f"koniec, kod {code}"),
                 job=job["id"], exit_code=code, tail=_tail(log), elapsed_s=elapsed, timed_out=timed_out)


def run_bash(job: dict[str, Any], now: datetime.datetime) -> dict[str, Any]:
    """Uruchamia polecenie zadania w odłączonej grupie procesów; wyjście trafia do pliku (0600) w katalogu programu."""
    action = job["action"]
    lock: int | None = job.pop("lock_fd", None)
    directory = output_directory()
    _prune_logs(directory, job["id"])
    log = os.path.join(directory, f"{job['id']}-{now.strftime('%Y%m%d-%H%M%S')}.log")
    cwd = action.get("cwd") or None
    try:
        if cwd:
            mcp_guard.check_path("read", cwd, tool=TOOL)
        descriptor = os.open(log, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o600)
        with os.fdopen(descriptor, "ab") as handle:
            process = subprocess.Popen(["bash", "-c", WRAPPER, "cron", action["command"]], cwd=cwd, stdin=subprocess.DEVNULL, stdout=handle,
                                       stderr=subprocess.STDOUT, start_new_session=True, env=mcp_environment.command_environment())
    except BaseException:
        if lock is not None:
            os.close(lock)
        raise
    with _RUNNING_LOCK:
        _RUNNING[process.pid] = (job["id"], process)
    digest = hashlib.sha256(action["command"].encode("utf-8", "replace")).hexdigest()[:16]
    mcp_guard.audit({"event": "cron_run", "tool": TOOL, "job": job["id"], "pid": process.pid, "command_sha": digest})
    _emit("process", TOOL, "running", job["id"], f"Cron {job['id']}: {mcp_guard.mask(action['command'])[:120]}",
                 job=job["id"], pid=process.pid, log=log)
    threading.Thread(target=_finish, args=(process, job, log, now.timestamp(), lock), name=f"cron-wait-{job['id']}", daemon=True).start()
    return {"pid": process.pid, "log": log}


def terminate_job(job_id: str) -> int:
    """Zatrzymuje działające procesy zadania (grupa procesów); zwraca liczbę zatrzymywanych procesów."""
    with _RUNNING_LOCK:
        targets = [process for owner, process in _RUNNING.values() if owner == job_id]
    for process in targets:
        _kill_group(process, signal.SIGTERM)
        threading.Timer(KILL_GRACE_S, _kill_group, args=(process, signal.SIGKILL)).start()
    return len(targets)


def terminate_all() -> int:
    """Zatrzymuje wszystkie procesy zadań (koniec procesu serwera): SIGTERM, a po krótkiej zwłoce SIGKILL."""
    with _RUNNING_LOCK:
        targets = [process for _, process in _RUNNING.values()]
    for process in targets:
        _kill_group(process, signal.SIGTERM)
    for process in targets:
        try:
            process.wait(timeout=1.0)
        except subprocess.TimeoutExpired:
            pass
        _kill_group(process, signal.SIGKILL)
    return len(targets)


def post_message(job: dict[str, Any], now: datetime.datetime) -> dict[str, Any]:
    """Dopisuje komunikat zadania do skrzynki sesji (`inbox.jsonl`, dopisywanie atomowe)."""
    path = store.inbox_path()
    os.makedirs(os.path.dirname(path), mode=0o770, exist_ok=True)
    entry = {"ts": store.format_time(now), "source": "cron", "job": job["id"], "text": job["action"]["text"]}
    descriptor = os.open(path, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o660)
    try:
        os.write(descriptor, (json.dumps(entry, ensure_ascii=False) + "\n").encode("utf-8"))
    finally:
        os.close(descriptor)
    _emit("process", TOOL, "ok", job["id"], f"Cron {job['id']}: komunikat do skrzynki sesji", job=job["id"], inbox=path)
    return {"inbox": path}


def execute(job: dict[str, Any], now: datetime.datetime) -> dict[str, Any]:
    kind = job["action"]["type"]
    if kind == "bash":
        return run_bash(job, now)
    if kind == "message":
        return post_message(job, now)
    raise ValueError(f"Nieznany rodzaj akcji: {kind}.")

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
