# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           packages/core/src/danaco_core/cache.py
# Responsibility:   Pamięć podręczna rdzenia MCP.
# Dependencies:     none
# Author:           Danaco Official
# Version:          1.0.0, 2026-12-05
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Pamięć podręczna rdzenia MCP: skrót treści (`etag`), odpowiedź „bez zmian” i migawki stronicowania (`cursor`).

- `etag(content)` = pierwsze `DANACO_CODE_MCP_CORE_ETAG_LEN` (12) znaków sha256 treści; `is_unchanged(unchanged_since, etag)` rozstrzyga
  odpowiedź `unchanged:true` bez treści.
- `ContentCache`: LRU w pamięci procesu (limit bajtów) + dysk w `DANACO_CODE_MCP_CORE_CACHE_DIR` (limit `DANACO_CODE_MCP_CORE_CACHE_MAX_MB`,
  czyszczenie najstarszych). Wpis ma walidator (na przykład ścieżka, inode, mtime_ns, rozmiar — `file_validator`); zmiana walidatora unieważnia
  wpis.
- `SnapshotStore`: migawki wyniku dla `cursor` (TTL `DANACO_CODE_MCP_CORE_CURSOR_TTL_S`, najwyżej `DANACO_CODE_MCP_CORE_CURSOR_MAX` migawek
  na proces). Migawka wypchnięta limitem albo starsza niż TTL znika z pamięci i z dysku; plik na dysku służy tylko do odczytu
  migawki zapisanej przez ten sam proces po jego ponownym uruchomieniu. Wygasły kursor rzuca `CursorExpired` (`cursor_expired`).
Tylko biblioteka standardowa; pliki dysku 0600, katalog 0700.
"""
from __future__ import annotations

import collections
import hashlib
import json
import os
import re
import secrets
import sys
import threading
import time
from typing import Any

from danaco_core import mcp_environment

sys.dont_write_bytecode = True


def etag_length() -> int:
    return max(4, min(64, mcp_environment.env_int("DANACO_CODE_MCP_CORE_ETAG_LEN", 12)))


def etag(content: Any, length: int | None = None) -> str:
    """Zwraca skrót treści: bytes, str albo struktura JSON (serializowana deterministycznie)."""
    if isinstance(content, str):
        raw = content.encode("utf-8", "surrogatepass")  # Nazwy plików spoza UTF-8 zawierają znaki zastępcze.
    elif isinstance(content, (bytes, bytearray)):
        raw = bytes(content)
    else:
        raw = json.dumps(content, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8", "surrogatepass")
    return hashlib.sha256(raw).hexdigest()[: length or etag_length()]


def is_unchanged(unchanged_since: Any, current: str) -> bool:
    """Czy skrót podany przez wywołującego zgadza się ze skrótem bieżącej treści."""
    return isinstance(unchanged_since, str) and bool(unchanged_since.strip()) and unchanged_since.strip() == current


def file_validator(path: str) -> tuple[Any, ...]:
    """Walidator wpisu pliku: (ścieżka, inode, mtime_ns, rozmiar); pusta krotka, gdy plik nie istnieje."""
    try:
        info = os.stat(path)
    except OSError:
        return ()
    return (path, info.st_ino, info.st_mtime_ns, info.st_size)


def cache_dir() -> str:
    return mcp_environment.env_get("DANACO_CODE_MCP_CORE_CACHE_DIR") or os.path.join(mcp_environment.temp_dir(), "danaco-tools", "cache")


def _private_dir(path: str) -> bool:
    try:
        os.makedirs(path, mode=0o700, exist_ok=True)
        return True
    except OSError:
        return False


class ContentCache:
    """Klasa przechowuje wpisy LRU w pamięci i na dysku; wartość to napis. Jest bezpieczna wątkowo."""

    def __init__(self, memory_bytes: int = 32 * 1024 * 1024, directory: str | None = None, disk_bytes: int | None = None):
        self.memory_bytes = memory_bytes
        self.directory = directory
        self.disk_bytes = disk_bytes if disk_bytes is not None else mcp_environment.env_int("DANACO_CODE_MCP_CORE_CACHE_MAX_MB", 64) * 1024 * 1024
        self._items: collections.OrderedDict[str, tuple[tuple[Any, ...], str]] = collections.OrderedDict()
        self._size = 0
        self._lock = threading.Lock()

    def _disk_path(self, key: str) -> str | None:
        directory = self.directory if self.directory is not None else cache_dir()
        return os.path.join(directory, hashlib.sha256(key.encode("utf-8")).hexdigest()[:40] + ".json") if directory else None

    def get(self, key: str, validator: tuple[Any, ...] | list[Any] = ()) -> str | None:
        """Zwraca wartość wpisu albo None (brak, inny walidator). Trafienie z dysku trafia też do pamięci."""
        with self._lock:
            item = self._items.get(key)
            if item is not None:
                if item[0] == tuple(validator):
                    self._items.move_to_end(key)
                    return item[1]
                self._drop(key)
        path = self._disk_path(key)
        if not path:
            return None
        try:
            with open(path, encoding="utf-8") as stream:
                record = json.load(stream)
        except (OSError, ValueError):
            return None
        if record.get("key") != key or record.get("validator") != list(validator):
            return None
        try:
            os.utime(path, None)
        except OSError:
            pass
        value: str = record["value"]
        self._remember(key, tuple(record["validator"]), value)
        return value

    def put(self, key: str, value: str, validator: tuple[Any, ...] | list[Any] = ()) -> None:
        self._remember(key, tuple(validator), value)
        path = self._disk_path(key)
        if not path or not _private_dir(os.path.dirname(path)):
            return
        temp = ""
        try:
            temp = f"{path}.{secrets.token_hex(3)}.tmp"
            fd = os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            with os.fdopen(fd, "w", encoding="utf-8") as stream:
                json.dump({"key": key, "validator": list(validator), "value": value}, stream, ensure_ascii=False)
            os.replace(temp, path)
            self._prune_disk(os.path.dirname(path))
        except OSError:
            if temp:
                try:
                    os.unlink(temp)
                except OSError:
                    pass

    def _remember(self, key: str, validator: tuple[Any, ...], value: str) -> None:
        with self._lock:
            if key in self._items:
                self._drop(key)
            self._items[key] = (validator, value)
            self._size += len(value)
            while self._size > self.memory_bytes and self._items:
                self._drop(next(iter(self._items)))

    def _drop(self, key: str) -> None:
        item = self._items.pop(key, None)
        if item is not None:
            self._size -= len(item[1])

    def _prune_disk(self, directory: str) -> None:
        try:
            files = [(entry.stat().st_mtime, entry.stat().st_size, entry.path) for entry in os.scandir(directory)
                     if entry.is_file() and entry.name.endswith(".json")]
        except OSError:
            return
        total = sum(size for _, size, _ in files)
        for _, size, path in sorted(files):
            if total <= self.disk_bytes:
                break
            try:
                os.unlink(path)
                total -= size
            except OSError:
                pass

    def clear(self) -> None:
        with self._lock:
            self._items.clear()
            self._size = 0


class CursorExpired(Exception):
    """Kursor wygasł, nie istnieje albo należy do innej sesji; wywołujący powtarza zapytanie."""

    code = "cursor_expired"


class SnapshotStore:
    """Klasa przechowuje migawki wyniku (lista pozycji i opis) dla stronicowania `cursor` bez ponownego przeszukiwania."""

    def __init__(self, ttl_s: int | None = None, max_snapshots: int | None = None, directory: str | None = None):
        self.ttl_s = ttl_s if ttl_s is not None else mcp_environment.env_int("DANACO_CODE_MCP_CORE_CURSOR_TTL_S", 300)
        self.max_snapshots = max_snapshots if max_snapshots is not None else mcp_environment.env_int("DANACO_CODE_MCP_CORE_CURSOR_MAX", 32)
        self.directory = directory
        self._items: collections.OrderedDict[str, dict[str, Any]] = collections.OrderedDict()
        self._lock = threading.Lock()

    def _path(self, cursor: str) -> str | None:
        directory = self.directory if self.directory is not None else os.path.join(cache_dir(), "cursors")
        return os.path.join(directory, f"{cursor}.json") if directory else None

    def put(self, items: list[Any], meta: dict[str, Any] | None = None, session: str = "") -> str:
        """Zapisuje migawkę i zwraca kursor pierwszej strony (`<id>.0`); kolejne strony daje `page`."""
        snapshot = secrets.token_urlsafe(9)
        record = {"items": list(items), "meta": dict(meta or {}), "session": session, "created": time.time()}
        with self._lock:
            self._expire()
            self._items[snapshot] = record
            while len(self._items) > self.max_snapshots:
                self._remove_file(self._items.popitem(last=False)[0])
        self._prune_directory()
        path = self._path(snapshot)
        if path and _private_dir(os.path.dirname(path)):
            try:
                fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
                with os.fdopen(fd, "w", encoding="utf-8") as stream:
                    json.dump(record, stream, ensure_ascii=False)
            except (OSError, TypeError, ValueError):
                pass
        return f"{snapshot}.0"

    @staticmethod
    def split_cursor(cursor: Any) -> tuple[str, int]:
        match = re.fullmatch(r"([A-Za-z0-9_-]{4,32})\.(\d{1,9})", cursor) if isinstance(cursor, str) else None
        if not match:
            raise CursorExpired("Kursor ma niepoprawną postać; zapytanie należy powtórzyć bez pola cursor.")
        return match.group(1), int(match.group(2))

    def get(self, cursor: str, session: str = "") -> dict[str, Any]:
        """Migawka kursora albo CursorExpired (brak, wygasła, inna sesja, zła postać)."""
        snapshot, _ = self.split_cursor(cursor)
        with self._lock:
            self._expire()
            record: dict[str, Any] | None = self._items.get(snapshot)
        if record is None:
            path = self._path(snapshot)
            try:
                if path is None:
                    raise TypeError("brak katalogu migawek")
                with open(path, encoding="utf-8") as stream:
                    record = json.load(stream)
            except (OSError, ValueError, TypeError):
                record = None
            if record is not None and time.time() - record.get("created", 0) > self.ttl_s:
                record = None
        if record is None or (record.get("session") and session and record["session"] != session):
            raise CursorExpired("Kursor wygasł albo nie istnieje; zapytanie należy powtórzyć bez pola cursor.")
        return record

    def page(self, cursor: str, size: int, session: str = "") -> tuple[list[Any], str | None, int]:
        """Zwraca stronę migawki od pozycji zakodowanej w kursorze: (pozycje, kursor następnej strony albo None, liczba pozycji)."""
        record = self.get(cursor, session)
        snapshot, start = self.split_cursor(cursor)
        end = start + max(1, size)
        items = record["items"]
        return items[start:end], (f"{snapshot}.{end}" if end < len(items) else None), len(items)

    def _expire(self) -> None:
        now = time.time()
        for key in [k for k, v in self._items.items() if now - v["created"] > self.ttl_s]:
            self._items.pop(key, None)
            self._remove_file(key)

    def _remove_file(self, snapshot: str) -> None:
        path = self._path(snapshot)
        try:
            if path:
                os.unlink(path)
        except OSError:
            pass

    def _prune_directory(self) -> None:
        """Usuwa z dysku pliki migawek starsze niż TTL (także po innych procesach)."""
        directory = os.path.dirname(self._path("x") or "")
        try:
            for entry in os.scandir(directory):
                if entry.name.endswith(".json") and time.time() - entry.stat().st_mtime > self.ttl_s:
                    os.unlink(entry.path)
        except OSError:
            pass

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
