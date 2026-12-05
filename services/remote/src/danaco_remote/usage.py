# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/remote/src/danaco_remote/usage.py
# Responsibility:   Limity uruchomień i rozliczenie zużycia na użytkownika.
# Dependencies:     none
# Author:           Danaco Official
# Version:          1.0.0, 2026-12-05
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Limity uruchomień i rozliczenie zużycia na użytkownika.

Ogranicznik równoczesnych uruchomień ogranicza liczbę jednocześnie trwających uruchomień jednego użytkownika. Księga zużycia liczy
sekundy uruchomień w dobie UTC, wylicza pozostały dzienny limit i zapisuje zużycie: dziennik uruchomień w formacie JSONL oraz
dzienne podsumowanie na użytkownika. Rekordy nie zawierają treści poleceń, nazw plików ani wyników.
"""
from __future__ import annotations

import contextlib
import json
import os
import threading
import time
from collections.abc import Callable, Iterator
from typing import Any

COUNTERS = ("runs", "failed_runs", "run_seconds", "upload_bytes", "download_bytes", "machine_starts", "machine_in_bytes",
            "machine_out_bytes")
SUMMARY_INTERVAL_S = 5.0


class RunGate:
    """Klasa liczy trwające uruchomienia użytkowników i odmawia wejścia po przekroczeniu limitu równoległości."""

    def __init__(self, limit: int) -> None:
        self.limit = limit
        self._active: dict[str, int] = {}
        self._lock = threading.Lock()

    def acquire(self, user: str) -> bool:
        """Rezerwuje miejsce uruchomienia użytkownika i zwraca fałsz, gdy limit jest wyczerpany."""
        with self._lock:
            if self._active.get(user, 0) >= self.limit:
                return False
            self._active[user] = self._active.get(user, 0) + 1
            return True

    def release(self, user: str) -> None:
        """Zwalnia miejsce uruchomienia użytkownika."""
        with self._lock:
            remaining = self._active.get(user, 0) - 1
            if remaining > 0:
                self._active[user] = remaining
            else:
                self._active.pop(user, None)

    def active(self, user: str) -> int:
        """Zwraca liczbę trwających uruchomień użytkownika."""
        with self._lock:
            return self._active.get(user, 0)

    @contextlib.contextmanager
    def slot(self, user: str) -> Iterator[bool]:
        """Menedżer kontekstu rezerwuje miejsce i zwraca informację o powodzeniu, a po wyjściu zwalnia je."""
        granted = self.acquire(user)
        try:
            yield granted
        finally:
            if granted:
                self.release(user)


class UsageLedger:
    """Klasa prowadzi dzienne zużycie użytkowników: limit czasu uruchomień, podsumowanie dobowe i dziennik uruchomień."""

    def __init__(self, state_dir: str, daily_seconds: int, clock: Callable[[], float] = time.time) -> None:
        self.directory = os.path.join(state_dir, "usage")
        self.daily_seconds = daily_seconds
        self._clock = clock
        self._lock = threading.Lock()
        self._day = ""
        self._users: dict[str, dict[str, float]] = {}
        self._written = 0.0
        os.makedirs(self.directory, mode=0o700, exist_ok=True)

    def _today(self) -> str:
        return time.strftime("%Y-%m-%d", time.gmtime(self._clock()))

    def _summary_path(self, day: str) -> str:
        return os.path.join(self.directory, f"summary-{day}.json")

    def _rotate(self) -> None:
        """Wczytuje podsumowanie bieżącej doby przy pierwszym użyciu i po zmianie doby."""
        day = self._today()
        if day == self._day:
            return
        self._day = day
        try:
            with open(self._summary_path(day), encoding="utf-8") as stream:
                loaded = json.load(stream)
            self._users = {str(user): dict(values) for user, values in loaded.items() if isinstance(values, dict)}
        except (OSError, ValueError):
            self._users = {}

    def _counters(self, user: str) -> dict[str, float]:
        return self._users.setdefault(user, {name: 0 for name in COUNTERS})

    def used_seconds(self, user: str) -> float:
        """Zwraca sekundy uruchomień zużyte przez użytkownika w bieżącej dobie UTC."""
        with self._lock:
            self._rotate()
            return float(self._counters(user).get("run_seconds", 0))

    def remaining_seconds(self, user: str) -> float:
        """Zwraca pozostały dzienny limit czasu uruchomień użytkownika w sekundach (nie mniej niż zero)."""
        return max(0.0, self.daily_seconds - self.used_seconds(user))

    def add(self, user: str, **amounts: float) -> None:
        """Dolicza wartości liczników użytkownika w bieżącej dobie i zapisuje podsumowanie."""
        with self._lock:
            self._rotate()
            counters = self._counters(user)
            for name, value in amounts.items():
                counters[name] = counters.get(name, 0) + value
            if time.monotonic() - self._written >= SUMMARY_INTERVAL_S:
                self._write_summary()

    def record_run(self, user: str, record: dict[str, Any]) -> None:
        """Dopisuje rekord uruchomienia do dziennika i dolicza uruchomienie oraz jego czas do liczników użytkownika."""
        entry = {"ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(self._clock())), "user": user, **record}
        line = json.dumps(entry, ensure_ascii=False, separators=(",", ":")) + "\n"
        with self._lock:
            self._rotate()
            path = os.path.join(self.directory, f"runs-{self._day}.jsonl")
            descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
            try:
                os.write(descriptor, line.encode("utf-8"))
            finally:
                os.close(descriptor)
            counters = self._counters(user)
            counters["runs"] = counters.get("runs", 0) + 1
            counters["run_seconds"] = counters.get("run_seconds", 0) + float(record.get("seconds", 0))
            if record.get("kind") not in (None, "success"):
                counters["failed_runs"] = counters.get("failed_runs", 0) + 1
            self._write_summary()

    def summary(self, user: str) -> dict[str, float]:
        """Zwraca kopię liczników użytkownika z bieżącej doby."""
        with self._lock:
            self._rotate()
            return dict(self._counters(user))

    def flush(self) -> None:
        """Zapisuje podsumowanie bieżącej doby na dysk niezależnie od odstępu zapisów."""
        with self._lock:
            self._rotate()
            self._write_summary()

    def _write_summary(self) -> None:
        self._written = time.monotonic()
        path = self._summary_path(self._day)
        temporary = f"{path}.{os.getpid()}.tmp"
        with open(temporary, "w", encoding="utf-8") as stream:
            json.dump(self._users, stream, ensure_ascii=False)
        os.replace(temporary, path)

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
