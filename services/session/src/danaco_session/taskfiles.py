# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/session/src/danaco_session/taskfiles.py
# Responsibility:   Odczyt zadań sesji z plików magazynu programu Tasks, bez importu tego programu (programy nie importują się wzajemnie).
# Dependencies:     none
# Author:           Danaco Official
# Version:          1.0.0, 2026-12-05
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Odczyt zadań sesji z plików magazynu programu Tasks, bez importu tego programu (programy nie importują się wzajemnie).

Plik to JSON `{"tasks": {numer: zadanie}, …}` zapisywany atomowo przez program Tasks; odczyt nie blokuje i nie zmienia pliku.
Moduł ma tylko funkcje potrzebne raportowi: wczytanie, czas, gotowość, kolejność i liczniki statusów."""
from __future__ import annotations

import calendar
import contextlib
import json
import os
import re
import secrets
import sys
import time

sys.dont_write_bytecode = True

STATUSES = ("pending", "in_progress", "completed", "blocked", "cancelled")
RESOLVED = ("completed", "cancelled")
PRIORITY_RANK = {"urgent": 0, "high": 1, "normal": 2, "low": 3}
#: Słownik zawiera wartości domyślne ustawień obszaru zadań, które wypisuje akcja config raportu (zgodne z `danaco_tasks.store.SETTING_DEFAULTS`).
TASKS_SETTING_DEFAULTS = {"MAX": 500, "HISTORY_KEEP": 50, "LIST_DONE_DAYS": 7, "LIST_FORMAT": "compact", "AUTO_UNBLOCK": True,
                          "BOARD_SYNC": True, "DEDUPE": False, "NATIVE_SYNC": True}


class StoreError(Exception):
    """Wyjątek opisuje błąd odczytu magazynu albo argumentów raportu: kod zgodny z kodami rdzenia, komunikat (pełne zdanie) i podpowiedź."""

    def __init__(self, code: str, message: str, hint: str = ""):
        super().__init__(message)
        self.code, self.message, self.hint = code, message, hint


def iso(timestamp: float) -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(timestamp))


def parse_time(text: str) -> float | None:
    """Zamienia czas UTC z `RRRR-MM-DD[THH:MM[:SS]][Z]` na sekundy epoki; dla pustego albo niepoprawnego zapisu zwraca None."""
    match = re.match(r"^(\d{4})-(\d{2})-(\d{2})(?:[T ](\d{2}):(\d{2})(?::(\d{2}))?)?Z?$", text or "")
    if not match:
        return None
    parts = [int(g) if g else 0 for g in match.groups()]
    try:
        return float(calendar.timegm((parts[0], parts[1], parts[2], parts[3], parts[4], parts[5], 0, 0, 0)))
    except (ValueError, OverflowError):
        return None


def atomic_write(path: str, text: str, mode: int = 0o660) -> None:
    """Zapis przez plik tymczasowy w tym samym katalogu, `fsync` i `os.replace`; błąd nie zostawia pliku częściowego."""
    os.makedirs(os.path.dirname(path), mode=0o770, exist_ok=True)
    temp = f"{path}.{secrets.token_hex(4)}.tmp"
    fd = os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, mode)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            stream.write(text)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temp, path)
    except BaseException:
        with contextlib.suppress(OSError):
            os.unlink(temp)
        raise


def read_tasks(path: str) -> dict[str, dict]:
    """Zadania z pliku magazynu (numer na zadanie); brak pliku daje pusty słownik, plik nieczytelny albo uszkodzony błąd `StoreError`."""
    try:
        with open(path, encoding="utf-8") as stream:
            data = json.load(stream)
    except FileNotFoundError:
        return {}
    except ValueError:
        raise StoreError("invalid_argument", "Plik stanu zadań zawiera niepoprawny JSON; zostanie odłożony przy najbliższej zmianie.",
                         "Plik zostanie odłożony przy najbliższej zmianie zadań tej sesji (TaskCreate lub TaskUpdate); "
                         "odczyt go nie naprawia.") from None
    except OSError as error:
        code = "permission" if isinstance(error, PermissionError) else "not_found"
        raise StoreError(code, f"Plik stanu zadań jest nieczytelny: {error.strerror or error.__class__.__name__}.",
                         "Powtórz wywołanie; plik stanu nie został zmieniony.") from None
    if not isinstance(data, dict) or not isinstance(data.get("tasks"), dict):
        raise StoreError("invalid_argument", "Plik stanu zadań ma niepoprawną strukturę.")
    return data["tasks"]


def views(tasks: dict[str, dict]) -> list[dict]:
    """Zwraca widoki zadań dla raportu: pola zadania bez historii i rewizji magazynu, z wyliczonym `blocks`."""
    blocks: dict[str, list[str]] = {tid: [] for tid in tasks}
    for tid, task in tasks.items():
        for blocker in task.get("blockedBy", []):
            if blocker in blocks:
                blocks[blocker].append(tid)
    return [{**{k: v for k, v in task.items() if k not in ("history", "grev")}, "blocks": sorted(blocks.get(tid, []), key=int)}
            for tid, task in tasks.items()]


def is_ready(task: dict, by_id: dict) -> bool:
    """Zadanie `pending`, którego wszystkie blokady są zakończone albo anulowane (usunięta blokada nie blokuje)."""
    return task.get("status") == "pending" and all(by_id.get(b, {}).get("status", "completed") in RESOLVED
                                                   for b in task.get("blockedBy", []))


def unresolved(task: dict, by_id: dict) -> list[str]:
    """Blokady zadania, które nie są jeszcze zakończone ani anulowane."""
    return [b for b in task.get("blockedBy", []) if by_id.get(b, {}).get("status", "completed") not in RESOLVED]


def sort_tasks(items: list[dict], sort: str = "id") -> list[dict]:
    """Sortowanie według `priority` (pilne najpierw) albo `id`; remis rozstrzyga numer zadania."""
    if sort == "priority":
        return sorted(items, key=lambda t: (PRIORITY_RANK.get(t.get("priority", "normal"), 2), int(t["id"])))
    return sorted(items, key=lambda t: int(t["id"]))


def counts(items: list[dict]) -> dict:
    result = {status: 0 for status in STATUSES}
    for task in items:
        result[task["status"]] += 1
    return result

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
