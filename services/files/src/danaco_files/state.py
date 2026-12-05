# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/files/src/danaco_files/state.py
# Responsibility:   Rejestr odczytów sesji dla narzędzi plikowych programu Files.
# Dependencies:     none
# Author:           Danaco Official
# Version:          1.0.0, 2026-12-05
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Rejestr odczytów sesji dla narzędzi plikowych programu Files: podstawa kontroli „plik zmieniony od odczytu”.

Interfejs używany przez narzędzia zapisu (`Edit`, `Write`):
- `record_read(session, path, sha256, mtime, size=None, partial=False, ranges=None)` zapisuje odczyt pliku w sesji;
- `get_read(session, path)` zwraca ostatni zapis `{"sha256", "mtime", "size", "partial", "ranges", "time"}` albo None.

`sha256` dotyczy całego pliku. Odczyt częściowy (`partial=True`) niesie `ranges`: scaloną listę par `[od, do]` numerów wierszy
(od 1, włącznie), które model faktycznie zobaczył; pusta lista oznacza odczyt bez wierszy (zarys, nagłówek, obraz). Kolejne odczyty
częściowe tego samego skrótu sumują zakresy, a odczyt pełny nie jest obniżany przez późniejszy częściowy. Zmiana skrótu zaczyna
rejestr pliku od nowa.

Moduł nie importuje `mcp_core`. Stan: pamięć procesu oraz plik JSON na sesję w `DANACO_CODE_MCP_FILES_STATE_DIR` (domyślnie
`$TMPDIR/danaco-tools/files-state`), zapisywany atomowo pod `flock`, więc kilka procesów tej samej sesji widzi te same odczyty.
Rejestr trzyma najwyżej `MAX_ENTRIES` plików na sesję. Migawki treści dla `diff_since` (`save_snapshot`, `load_snapshot`) są
ograniczone do `MAX_SNAPSHOTS` na sesję; przy przekroczeniu usuwane są najstarsze.
"""
from __future__ import annotations

import contextlib
import fcntl
import hashlib
import json
import os
import re
import tempfile
import threading
import time

from danaco_core import mcp_environment

MAX_ENTRIES = 5000
MAX_SNAPSHOTS = 200
_LOCK = threading.RLock()
_MEMORY: dict[str, dict] = {}


def state_dir() -> str:
    return str(mcp_environment.env_get("DANACO_CODE_MCP_FILES_STATE_DIR", "")).strip() or os.path.join(mcp_environment.temp_dir(), "danaco-tools",
                                                                                   "files-state")


def _safe(session: str) -> str:
    return re.sub(r"[^A-Za-z0-9_.-]", "_", session or "")[:80] or "session"


def _session_dir(session: str) -> str:
    return os.path.join(state_dir(), _safe(session))


def _key(path: str) -> str:
    return os.path.normpath(os.path.realpath(path))


def _ensure(directory: str) -> bool:
    try:
        os.makedirs(directory, mode=0o700, exist_ok=True)
        return True
    except OSError:
        return False


def _read_disk(session: str) -> dict:
    try:
        with open(os.path.join(_session_dir(session), "reads.json"), encoding="utf-8") as stream:
            data = json.load(stream)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _atomic_write(path: str, text: str) -> None:
    fd, temporary = tempfile.mkstemp(prefix=".tmp-", dir=os.path.dirname(path))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            stream.write(text)
        os.chmod(temporary, 0o600)
        os.replace(temporary, path)
    except OSError:
        with contextlib.suppress(OSError):
            os.unlink(temporary)
        raise


def merge_spans(spans) -> list[list[int]]:
    """Scala pary `[od, do]` (nakładające się i sąsiadujące łączy) i sortuje je rosnąco."""
    merged: list[list[int]] = []
    for low, high in sorted((int(a), int(b)) for a, b in spans):
        if merged and low <= merged[-1][1] + 1:
            merged[-1][1] = max(merged[-1][1], high)
        else:
            merged.append([low, high])
    return merged


def _combined(previous: dict | None, sha256: str, partial: bool, ranges) -> tuple[bool, list[list[int]] | None]:
    if not partial:
        return False, None
    new_spans = [list(span) for span in (ranges or [])]
    if previous and previous.get("sha256") == sha256:
        if not previous.get("partial"):
            return False, None
        new_spans += previous.get("ranges") or []
    return True, merge_spans(new_spans)


def record_read(session: str, path: str, sha256: str, mtime: float, size: int | None = None, partial: bool = False,
                ranges=None) -> None:
    """Zapisuje odczyt pliku w sesji; `ranges` (pary `[od, do]`) dotyczy odczytu częściowego."""
    key = _key(path)
    with _LOCK:
        directory = _session_dir(session)
        entry = {"sha256": sha256, "mtime": mtime, "size": size, "time": time.time()}
        previous = get_read(session, path)
        entry["partial"], entry["ranges"] = _combined(previous, sha256, partial, ranges)
        _MEMORY.setdefault(session, {})[key] = entry
        if not _ensure(directory):
            return
        try:
            with open(os.path.join(directory, ".lock"), "a+") as lock:
                fcntl.flock(lock, fcntl.LOCK_EX)
                try:
                    merged = _read_disk(session)
                    merged[key] = entry
                    if len(merged) > MAX_ENTRIES:
                        for old in sorted(merged, key=lambda k: merged[k].get("time", 0))[: len(merged) - MAX_ENTRIES]:
                            merged.pop(old, None)
                    _atomic_write(os.path.join(directory, "reads.json"), json.dumps(merged, ensure_ascii=False))
                finally:
                    fcntl.flock(lock, fcntl.LOCK_UN)
        except OSError:
            return  # Rejestr w pamięci procesu zostaje; brak zapisu na dysk nie przerywa odczytu.


def get_read(session: str, path: str) -> dict | None:
    """Zwraca ostatni odczyt pliku w sesji (pamięć procesu, potem dysk) albo None."""
    key = _key(path)
    with _LOCK:
        entry = _MEMORY.get(session, {}).get(key)
    disk = _read_disk(session).get(key)
    if disk and (entry is None or disk.get("time", 0) > entry.get("time", 0)):
        entry = disk
    return dict(entry) if entry else None


def _snapshot_dir(session: str) -> str:
    return os.path.join(_session_dir(session), "snapshots")


def _snapshot_path(session: str, path: str) -> str:
    return os.path.join(_snapshot_dir(session), hashlib.sha256(_key(path).encode("utf-8", "replace")).hexdigest()[:24])


def _prune_snapshots(directory: str) -> None:
    entries = []
    with contextlib.suppress(OSError):
        entries = [(os.stat(item.path).st_mtime, item.path) for item in os.scandir(directory) if item.is_file()]
    for _, path in sorted(entries)[: max(len(entries) - MAX_SNAPSHOTS, 0)]:
        with contextlib.suppress(OSError):
            os.unlink(path)


def save_snapshot(session: str, path: str, sha256: str, text: str, max_bytes: int) -> bool:
    """Zapisuje treść ostatnio odczytanego pliku (jedna migawka na plik); `max_bytes` <= 0 wyłącza. Zwraca, czy zapisano."""
    if max_bytes <= 0 or len(text.encode("utf-8", "replace")) > max_bytes:
        return False
    target = _snapshot_path(session, path)
    if not _ensure(os.path.dirname(target)):
        return False
    try:
        _atomic_write(target, json.dumps({"sha256": sha256, "text": text}, ensure_ascii=False))
    except OSError:
        return False
    _prune_snapshots(os.path.dirname(target))
    return True


def load_snapshot(session: str, path: str) -> tuple[str, str] | None:
    """Zwraca parę (sha256, treść) poprzedniej migawki albo None."""
    try:
        with open(_snapshot_path(session, path), encoding="utf-8") as stream:
            data = json.load(stream)
        return data["sha256"], data["text"]
    except (OSError, ValueError, KeyError, TypeError):
        return None

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
