# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           packages/core/src/danaco_core/preview.py
# Responsibility:   Kanał zdarzeń podglądu dla operatora (taksonomia C.0).
# Dependencies:     none
# Author:           Danaco Official
# Version:          1.0.0, 2026-12-05
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Kanał zdarzeń podglądu dla operatora (taksonomia C.0): procesy, wyszukiwania, zmiany plików z diffem, zadania, agenci, sieć.

Zdarzenie trafia do `<katalog podglądu>/events.jsonl` (dopisywanie, rotacja po `PREVIEW_MAX_BYTES`), stan ostatnich zdarzeń każdego
rodzaju do `<katalog podglądu>/<rodzaj>.json`, a widok Markdown do zasobu `danaco://session/preview`. Katalog podglądu to
`$DANACO_SESSION/preview`, a bez katalogu sesji — `preview/` w katalogu wyników sesji. Wynik modelu nie zależy od kanału podglądu.
"""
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

KINDS = ("task", "process", "search", "change", "agent", "vm", "report", "web", "git")
STATES = ("running", "ok", "error", "stopped")
URI = "danaco://session/preview"
KEEP_PER_KIND = 20
PREVIEW_MAX_BYTES = 8 * 1024 * 1024
DIFF_MAX_BYTES = 2 * 1024 * 1024
DIFFS_MAX_FILES = 500
DIFFS_MAX_BYTES = 200 * 1024 * 1024
PRUNE_EVERY = 50
NAME_MAX = 100
FILE_MODE = 0o660
DIFF_MODE = 0o600  # Diff niesie treść pliku: wyłącznie konto sesji.
DIRECTORY_MODE = 0o770
DEDUPLICATED = ("process", "task", "agent", "vm")
_LOCK = threading.Lock()
_SEQ = {"n": 0}


def enabled() -> bool:
    return str(mcp_environment.env_get("DANACO_CODE_MCP_CORE_PREVIEW_ENABLED", "1")).strip() != "0"


def directory(create: bool = False) -> str:
    session = mcp_environment.writable_session_dir()
    base = session or results_output.session_dir(mcp_environment.session_id(), create=create)
    path = os.path.join(base, "preview")
    if create:
        for item in (path, os.path.join(path, "diffs")):
            if not os.path.isdir(item):
                os.makedirs(item, mode=DIRECTORY_MODE, exist_ok=True)
                with contextlib.suppress(OSError):
                    os.chmod(item, DIRECTORY_MODE)
    return path


def _now() -> str:
    return datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def _mask(value: Any) -> Any:
    """Maskuje poświadczenia w polach zdarzenia przed zapisem na dysk (napisy rekurencyjnie, także w listach i słownikach)."""
    from danaco_core import mcp_guard
    if isinstance(value, str):
        return mcp_guard.mask(value)
    if isinstance(value, dict):
        return {key: _mask(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_mask(item) for item in value]
    return value


@contextlib.contextmanager
def _locked(root: str) -> Iterator[None]:
    """Zakłada blokadę wątków i procesów piszących do tego samego katalogu podglądu (kilka serwerów sesji, ponowne starty)."""
    with _LOCK:
        fd = os.open(os.path.join(root, ".lock"), os.O_WRONLY | os.O_CREAT, FILE_MODE)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX)
            yield
        finally:
            os.close(fd)


def _write_new(path: str, data: bytes, mode: int) -> None:
    temp = f"{path}.{os.getpid()}.{threading.get_ident()}.tmp"
    fd = os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, mode)
    try:
        os.write(fd, data)
    finally:
        os.close(fd)
    os.replace(temp, path)


def store_diff(target: str, diff_text: str) -> str:
    """Zapisuje zamaskowany diff unified zmiany pliku i zwraca ścieżkę pliku `.diff`; pusty napis przy wyłączonym podglądzie, pustym
    diffie albo błędzie zapisu (podgląd nie może zmienić wyniku narzędzia)."""
    if not enabled() or not diff_text.strip():
        return ""
    try:
        from danaco_core import mcp_guard
        with _LOCK:
            _SEQ["n"] += 1
            seq = _SEQ["n"]
        stamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
        base = (os.path.basename(target) or "plik")[:NAME_MAX]
        root = directory(create=True)
        path = os.path.join(root, "diffs", f"{stamp}-{os.getpid()}-{seq:04d}-{base}.diff")
        masked, _ = mcp_guard.mask_result(diff_text)
        _write_new(path, masked.encode("utf-8", "backslashreplace")[:DIFF_MAX_BYTES], DIFF_MODE)
        if seq % PRUNE_EVERY == 1:
            prune_diffs(os.path.join(root, "diffs"))
        return path
    except (OSError, ValueError):
        return ""


def prune_diffs(folder: str, max_files: int = DIFFS_MAX_FILES, max_bytes: int = DIFFS_MAX_BYTES) -> int:
    """Usuwa najstarsze pliki `.diff` ponad limit liczby i sumy rozmiarów; zwraca liczbę usuniętych."""
    try:
        entries = [entry for entry in os.scandir(folder) if entry.is_file() and entry.name.endswith(".diff")]
    except OSError:
        return 0
    entries.sort(key=lambda entry: entry.stat().st_mtime, reverse=True)
    total, removed = 0, 0
    for index, entry in enumerate(entries):
        total += entry.stat().st_size
        if index >= max_files or total > max_bytes:
            with contextlib.suppress(OSError):
                os.unlink(entry.path)
                removed += 1
    return removed


def emit(kind: str, tool: str, state: str = "ok", target: str = "", summary: str = "", **extra: Any) -> dict[str, Any] | None:
    """Zapisuje zdarzenie podglądu (pola tekstowe zamaskowane); pola dodatkowe: `progress`, `diff_ref`, `hits`, `task_ref`, `job`,
    `exit_code`, `tail` i inne. Błąd zapisu nie przerywa narzędzia (podgląd jest kanałem pomocniczym); zwraca zdarzenie albo None."""
    if not enabled() or kind not in KINDS:
        return None
    try:
        from danaco_core import naming
        event: dict[str, Any] = {"ts": _now(), "tool": tool, "family": naming.family(tool) or tool, "kind": kind,
                                 "state": state if state in STATES else "ok", "target": target, "summary": summary}
        event.update({key: value for key, value in extra.items() if value not in (None, "", [], {})})
        event = _mask(event)
        _append(event)
    except Exception:  # noqa: BLE001 — kanał pomocniczy: żaden błąd podglądu nie trafia do narzędzia
        return None
    _notify()
    return event


def _key(item: dict[str, Any]) -> Any:
    return item.get("job") or item.get("task_ref") or item.get("target")


def _append(event: dict[str, Any]) -> None:
    root = directory(create=True)
    line = json.dumps(event, ensure_ascii=False) + "\n"  # Nazwy plików spoza UTF-8 (surogaty) trafiają do zapisu jako \udcXX po backslashreplace.
    with _locked(root):
        journal = os.path.join(root, "events.jsonl")
        try:
            if os.path.getsize(journal) > PREVIEW_MAX_BYTES:  # Rozmiar sprawdzany pod blokadą: jedna rotacja naraz.
                os.replace(journal, journal + ".1")
        except OSError:
            pass
        fd = os.open(journal, os.O_WRONLY | os.O_APPEND | os.O_CREAT, FILE_MODE)
        try:
            os.write(fd, line.encode("utf-8", "backslashreplace"))
        finally:
            os.close(fd)
        latest_path = os.path.join(root, f"{event['kind']}.json")
        items = _load(latest_path)
        key = _key(event)
        if event["kind"] in DEDUPLICATED and key:
            items = [item for item in items if _key(item) != key]
        items.insert(0, event)
        text = json.dumps(items[:KEEP_PER_KIND], ensure_ascii=False, indent=1)
        _write_new(latest_path, text.encode("utf-8", "backslashreplace"), FILE_MODE)


def _load(path: str) -> list[dict[str, Any]]:
    try:
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, ValueError):
        return []
    return data if isinstance(data, list) else []


def latest(kind: str) -> list[dict[str, Any]]:
    return _load(os.path.join(directory(), f"{kind}.json"))


def _notify() -> None:
    try:
        from danaco_core import mcp_resources
        mcp_resources.notify_updated(URI)
    except Exception:  # noqa: BLE001 — powiadomienie o zasobie jest pomocnicze
        pass


def render_markdown() -> str:
    """Buduje widok podglądu: procesy, wyszukiwania, zmiany plików, sieć i agenci, czyli ostatnie zdarzenia każdego rodzaju."""
    titles = {"process": "Procesy", "search": "Wyszukiwania", "change": "Zmiany plików", "git": "Git", "web": "Sieć", "agent": "Agenci",
              "task": "Zadania", "vm": "Maszyny", "report": "Raport"}
    lines = ["# Podgląd sesji", ""]
    for kind, title in titles.items():
        items = latest(kind)
        if not items:
            continue
        lines += [f"## {title}", "", "| czas | stan | narzędzie | cel | opis |", "|---|---|---|---|---|"]
        for item in items[:10]:
            target = str(item.get("target", "")).replace("|", "\\|")[:120]
            summary = str(item.get("summary", "")).replace("|", "\\|").replace("\n", " ")[:160]
            if item.get("diff_ref"):
                summary += f" ([diff]({item['diff_ref']}))"
            lines.append(f"| {str(item.get('ts', ''))[11:19]} | {item.get('state', '')} | {item.get('tool', '')} | {target} | {summary} |")
        lines.append("")
    if len(lines) == 2:
        lines.append("Brak zdarzeń podglądu.")
    return "\n".join(lines) + "\n"


def register_resource() -> None:
    from danaco_core import mcp_resources
    mcp_resources.register(mcp_resources.Provider(
        uri=URI, name="preview", description="Podgląd sesji dla operatora: procesy, wyszukiwania, zmiany plików z diffem, sieć, agenci.",
        mime="text/markdown", list_fn=lambda: [{"uri": URI, "name": "preview", "mimeType": "text/markdown"}],
        read_fn=lambda _uri, _params: (render_markdown(), "text/markdown"), subscribable=True))

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
