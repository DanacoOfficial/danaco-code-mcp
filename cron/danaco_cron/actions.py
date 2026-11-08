# Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official
"""Akcje zadań cyklicznych: polecenie bash w tle (proces odłączony, wyjście do pliku) albo wpis do skrzynki sesji `inbox.jsonl`.

Akcje nie uruchamiają agentów AI (polityka R13)."""
from __future__ import annotations

import datetime
import json
import os
import subprocess
import threading
from typing import Any

from danaco_core import mcp_environment, mcp_guard, preview

from danaco_cron import store

TOOL = "CronRun"
KEEP_LOGS_PER_JOB = 10
TAIL_LINES = 5
WRAPPER = 'bash -c "$1"; code=$?; printf "\\n[koniec: kod %s]\\n" "$code"; exit "$code"'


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


def _finish(process: subprocess.Popen[bytes], job: dict[str, Any], log: str, started: float) -> None:
    code = process.wait()
    elapsed = round(datetime.datetime.now().timestamp() - started, 1)
    try:
        with store.transaction() as document:
            record = document.find(job["id"])
            if record is not None:
                record["last_exit"] = code
    except OSError:
        pass
    preview.emit("process", TOOL, "ok" if code == 0 else "error", job["id"], f"Cron {job['id']}: koniec, kod {code}",
                 job=job["id"], exit_code=code, tail=_tail(log), elapsed_s=elapsed)


def run_bash(job: dict[str, Any], now: datetime.datetime) -> dict[str, Any]:
    """Uruchamia polecenie zadania w odłączonym procesie; wyjście trafia do pliku w katalogu programu."""
    action = job["action"]
    directory = output_directory()
    _prune_logs(directory, job["id"])
    log = os.path.join(directory, f"{job['id']}-{now.strftime('%Y%m%d-%H%M%S')}.log")
    cwd = action.get("cwd") or None
    with open(log, "ab") as handle:
        process = subprocess.Popen(["bash", "-c", WRAPPER, "cron", action["command"]], cwd=cwd, stdin=subprocess.DEVNULL, stdout=handle,
                                   stderr=subprocess.STDOUT, start_new_session=True, env=mcp_environment.command_environment())
    mcp_guard.audit({"event": "cron_run", "tool": TOOL, "job": job["id"], "pid": process.pid})
    preview.emit("process", TOOL, "running", job["id"], f"Cron {job['id']}: {mcp_guard.mask(action['command'])[:120]}",
                 job=job["id"], pid=process.pid, log=log)
    threading.Thread(target=_finish, args=(process, job, log, now.timestamp()), name=f"cron-wait-{job['id']}", daemon=True).start()
    return {"pid": process.pid, "log": log}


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
    preview.emit("process", TOOL, "ok", job["id"], f"Cron {job['id']}: komunikat do skrzynki sesji", job=job["id"], inbox=path)
    return {"inbox": path}


def execute(job: dict[str, Any], now: datetime.datetime) -> dict[str, Any]:
    kind = job["action"]["type"]
    if kind == "bash":
        return run_bash(job, now)
    if kind == "message":
        return post_message(job, now)
    raise ValueError(f"Nieznany rodzaj akcji: {kind}.")
