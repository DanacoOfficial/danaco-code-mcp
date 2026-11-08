# Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official
"""Trwały magazyn zadań cyklicznych: plik JSON w katalogu `cron` sesji, chroniony blokadą pliku (`flock`) i blokadą wątków."""
from __future__ import annotations

import contextlib
import datetime
import fcntl
import json
import os
import threading
from collections.abc import Iterator
from typing import Any

from danaco_core import mcp_environment, results_output

MAX_JOBS_VARIABLE = "DANACO_CODE_CLI_TOOLS_CRON_MAX_JOBS"
DEFAULT_MAX_JOBS = 50
TIME_FORMAT = "%Y-%m-%dT%H:%M:%S"
STATES = ("active", "completed", "expired")
_THREAD_LOCK = threading.RLock()


def session_base(create: bool = False) -> str:
    """Katalog sesji: `$DANACO_SESSION` albo katalog wyników sesji (`results_output`), gdy zmiennej brak."""
    session = os.environ.get("DANACO_SESSION", "")
    if session and os.path.isdir(session):
        return session
    return results_output.session_dir(mcp_environment.session_id(), create=create)


def directory(create: bool = False) -> str:
    path = os.path.join(session_base(create), "cron")
    if create:
        os.makedirs(path, mode=0o770, exist_ok=True)
    return path


def inbox_path() -> str:
    return os.path.join(session_base(), "inbox.jsonl")


def max_jobs() -> int:
    return max(1, mcp_environment.env_int(MAX_JOBS_VARIABLE, DEFAULT_MAX_JOBS))


def format_time(moment: datetime.datetime) -> str:
    return moment.strftime(TIME_FORMAT)


def parse_time(text: str) -> datetime.datetime:
    return datetime.datetime.strptime(text, TIME_FORMAT)


class Document:
    """Zawartość magazynu w trakcie transakcji: `jobs` (lista słowników) i licznik identyfikatorów `seq`."""

    def __init__(self, data: dict[str, Any]) -> None:
        self.seq = int(data.get("seq", 0))
        self.jobs: list[dict[str, Any]] = [job for job in data.get("jobs", []) if isinstance(job, dict) and "id" in job]

    def next_id(self) -> str:
        self.seq += 1
        return f"cron-{self.seq}"

    def find(self, job_id: str) -> dict[str, Any] | None:
        return next((job for job in self.jobs if job["id"] == job_id), None)

    def active(self) -> list[dict[str, Any]]:
        return [job for job in self.jobs if job.get("state") == "active"]

    def dump(self) -> dict[str, Any]:
        return {"version": 1, "seq": self.seq, "jobs": self.jobs}


@contextlib.contextmanager
def transaction() -> Iterator[Document]:
    """Wyłączny dostęp do magazynu: odczyt, modyfikacja `Document` i atomowy zapis przy wyjściu bez wyjątku."""
    root = directory(create=True)
    with _THREAD_LOCK, open(os.path.join(root, "jobs.lock"), "a+") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        try:
            path = os.path.join(root, "jobs.json")
            document = Document(_read(path))
            before = json.dumps(document.dump(), sort_keys=True)
            yield document
            if json.dumps(document.dump(), sort_keys=True) != before:
                _write(path, document.dump())
        finally:
            fcntl.flock(lock, fcntl.LOCK_UN)


def _read(path: str) -> dict[str, Any]:
    try:
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def _write(path: str, data: dict[str, Any]) -> None:
    temp = f"{path}.{os.getpid()}.tmp"
    with open(temp, "w", encoding="utf-8") as handle:
        json.dump(data, handle, ensure_ascii=False, indent=1)
    os.replace(temp, path)


def snapshot() -> list[dict[str, Any]]:
    """Kopia wszystkich zadań (bez modyfikacji magazynu poza utworzeniem katalogu)."""
    with transaction() as document:
        return [dict(job) for job in document.jobs]
