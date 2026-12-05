# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/cron/src/danaco_cron/store.py
# Responsibility:   Trwały magazyn zadań cyklicznych.
# Dependencies:     none
# Author:           Danaco Official
# Version:          1.0.0, 2026-12-05
# License:          see the LICENSE file or https://www.danaco-group.pl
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

MAX_JOBS_VARIABLE = "DANACO_CODE_MCP_CRON_MAX_JOBS"
DEFAULT_MAX_JOBS = 50
TIME_FORMAT = "%Y-%m-%dT%H:%M:%S"
STATES = ("active", "completed", "expired")
_THREAD_LOCK = threading.RLock()


class StoreError(Exception):
    """Magazyn zadań jest nieczytelny (uszkodzony JSON); transakcja zostaje przerwana bez nadpisania pliku."""


def session_base(create: bool = False) -> str:
    """Zwraca katalog sesji: `$DANACO_SESSION` albo katalog wyników sesji (`results_output`), gdy zmiennej brak."""
    session = mcp_environment.writable_session_dir()
    if session:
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
    """Klasa przechowuje zawartość magazynu w trakcie transakcji: `jobs` (lista słowników) i licznik identyfikatorów `seq`."""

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
    """Zapewnia wyłączny dostęp do magazynu: odczytuje i modyfikuje `Document`, a przy wyjściu bez wyjątku zapisuje go atomowo."""
    root = directory(create=True)
    with _THREAD_LOCK, open(os.path.join(root, "jobs.lock"), "a+", opener=lambda name, flags: os.open(name, flags, 0o600)) as lock:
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
    """Zawartość magazynu; brak pliku lub pusty plik to pusty magazyn, a uszkodzony plik jest odkładany i zgłaszany jako `StoreError`."""
    try:
        with open(path, encoding="utf-8") as handle:
            content = handle.read()
    except OSError:
        return {}
    if not content.strip():
        return {}
    try:
        data = json.loads(content)
    except ValueError:
        data = None
    if isinstance(data, dict):
        return data
    kept = f"{path}.corrupt-{datetime.datetime.now().strftime('%Y%m%d-%H%M%S-%f')}"
    try:
        os.replace(path, kept)
    except OSError:
        kept = path
    raise StoreError(f"Magazyn zadań cyklicznych jest uszkodzony; plik zachowano jako {kept}, a magazyn rozpoczyna się od nowa.")


def _write(path: str, data: dict[str, Any]) -> None:
    temp = f"{path}.{os.getpid()}.tmp"
    descriptor = os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
        json.dump(data, handle, ensure_ascii=False, indent=1)
    os.replace(temp, path)


def snapshot() -> list[dict[str, Any]]:
    """Zwraca kopię wszystkich zadań (bez modyfikacji magazynu poza utworzeniem katalogu)."""
    with transaction() as document:
        return [dict(job) for job in document.jobs]

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
