# Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official
"""Kanał zdarzeń podglądu dla operatora (taksonomia C.0): procesy, wyszukiwania, zmiany plików z diffem, zadania, agenci, sieć.

Zdarzenie trafia do `<katalog podglądu>/events.jsonl` (dopisywanie, rotacja po `PREVIEW_MAX_BYTES`), stan ostatnich zdarzeń każdego
rodzaju do `<katalog podglądu>/<rodzaj>.json`, a widok Markdown do zasobu `danaco://session/preview`. Katalog podglądu to
`$DANACO_SESSION/preview`, a bez katalogu sesji — `preview/` w katalogu wyników sesji. Wynik modelu nie zależy od kanału podglądu.
"""
from __future__ import annotations

import datetime
import json
import os
import threading
from typing import Any

from danaco_core import mcp_environment, results_output

KINDS = ("task", "process", "search", "change", "agent", "vm", "report", "web", "git")
STATES = ("running", "ok", "error", "stopped")
URI = "danaco://session/preview"
KEEP_PER_KIND = 20
PREVIEW_MAX_BYTES = 8 * 1024 * 1024
DIFF_MAX_BYTES = 2 * 1024 * 1024
_LOCK = threading.Lock()
_SEQ = {"n": 0}


def enabled() -> bool:
    return str(mcp_environment.env_get("DANACO_CODE_CLI_TOOLS_CORE_PREVIEW_ENABLED", "1")).strip() != "0"


def directory(create: bool = False) -> str:
    session = mcp_environment.writable_session_dir()
    base = session or results_output.session_dir(mcp_environment.session_id(), create=create)
    path = os.path.join(base, "preview")
    if create:
        os.makedirs(os.path.join(path, "diffs"), mode=0o770, exist_ok=True)
    return path


def _now() -> str:
    return datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def store_diff(target: str, diff_text: str) -> str:
    """Zapisuje diff unified zmiany pliku i zwraca ścieżkę pliku `.diff` (pusty napis przy wyłączonym podglądzie albo pustym diffie)."""
    if not enabled() or not diff_text.strip():
        return ""
    with _LOCK:
        _SEQ["n"] += 1
        seq = _SEQ["n"]
    stamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
    name = f"{stamp}-{os.getpid()}-{seq:04d}-{os.path.basename(target) or 'plik'}.diff"
    path = os.path.join(directory(create=True), "diffs", name)
    data = diff_text.encode("utf-8", "replace")[:DIFF_MAX_BYTES]
    with open(path, "wb") as handle:
        handle.write(data)
    return path


def emit(kind: str, tool: str, state: str = "ok", target: str = "", summary: str = "", **extra: Any) -> dict[str, Any] | None:
    """Zapisuje zdarzenie podglądu; pola dodatkowe: `progress`, `diff_ref`, `hits`, `task_ref`, `job`, `exit_code`, `tail` i inne.

    Błąd zapisu nie przerywa narzędzia (podgląd jest kanałem pomocniczym); zwraca zapisane zdarzenie albo None."""
    if not enabled() or kind not in KINDS:
        return None
    from danaco_core import naming
    event: dict[str, Any] = {"ts": _now(), "tool": tool, "family": naming.family(tool) or tool, "kind": kind,
                             "state": state if state in STATES else "ok", "target": target, "summary": summary}
    event.update({key: value for key, value in extra.items() if value not in (None, "", [], {})})
    try:
        _append(event)
    except (OSError, ValueError):
        return None
    _notify()
    return event


def _append(event: dict[str, Any]) -> None:
    root = directory(create=True)
    line = json.dumps(event, ensure_ascii=False) + "\n"  # nazwy plików spoza UTF-8 (surogaty) jako \udcXX po backslashreplace
    with _LOCK:
        journal = os.path.join(root, "events.jsonl")
        try:
            if os.path.getsize(journal) > PREVIEW_MAX_BYTES:
                os.replace(journal, journal + ".1")
        except OSError:
            pass
        fd = os.open(journal, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o660)
        try:
            os.write(fd, line.encode("utf-8", "backslashreplace"))
        finally:
            os.close(fd)
        latest = os.path.join(root, f"{event['kind']}.json")
        items = _load(latest)
        key = event.get("job") or event.get("task_ref") or event.get("target")
        if event["kind"] in ("process", "task", "agent", "vm") and key:
            items = [item for item in items if (item.get("job") or item.get("task_ref") or item.get("target")) != key]
        items.insert(0, event)
        temp = f"{latest}.{os.getpid()}.tmp"
        with open(temp, "w", encoding="utf-8", errors="backslashreplace") as handle:
            json.dump(items[:KEEP_PER_KIND], handle, ensure_ascii=False, indent=1)
        os.replace(temp, latest)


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
    """Widok podglądu: procesy, wyszukiwania, zmiany plików, sieć i agenci — ostatnie zdarzenia każdego rodzaju."""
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
