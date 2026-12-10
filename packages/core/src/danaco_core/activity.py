# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           packages/core/src/danaco_core/activity.py
# Responsibility:   Digest po polsku i dziennik aktywności narzędzi MCP — jedno źródło formatu strumienia zdarzeń dla widoku verbose.
# Dependencies:     packages/core/src/danaco_core/activity_digest.py
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Digest po polsku i dziennik aktywności narzędzi MCP — jedno źródło formatu strumienia zdarzeń dla widoku verbose.

Jedno zdarzenie = jedno wywołanie narzędzia (albo początek długiej operacji). To samo zdarzenie jest wpisem `activity.jsonl`,
wierszem `activity.md` i polem `structuredContent.activity` odpowiedzi — rdzeń (`mcp_core.Server`) wywołuje `record` jednolicie po
każdym wywołaniu, więc żadne narzędzie nie może tego pominąć.

Pola zdarzenia (klucze angielskie; pola puste pomijane): v, seq, ts, session, agent, tool, kind, phase, status, target, digest,
elapsed_ms, ref, corr, parent, note, detail, exit_code, truncated (tylko `true`, gdy tekst wyniku ucięto do limitu; czyta je pulpit sesji
`session.json`, `session_summary.py`). Wartości `status` w danych: ok, unchanged, error, denied, limit, running,
exited, stopped; w wierszu czytelnym wyświetlane po polsku: OK, BEZ ZMIAN, BŁĄD, ODMOWA, LIMIT, W TOKU, KOD <n>, ZATRZYMANO.
Status `exited` oznacza zadanie zakończone kodem wyjścia ≠ 0 (pole `exit_code`), a `stopped` zadanie zatrzymane na żądanie;
żaden z nich nie jest błędem narzędzia (`error`).

Wiersz czytelny (activity.md; czcionka o stałej szerokości, ≤ 200 znaków):
    <HH:MM:SS>Z <STATUS:10> <tool:13> <target> — <digest> [<czas>]
plus najwyżej `DANACO_CODE_MCP_CORE_ACTIVITY_VIEW_DETAIL_LINES` wierszy `  > przyczyna` (tylko error/denied/limit/exited). Zapis: jeden `write` w
trybie O_APPEND na plik (wiersz JSON ≤ 1000 B). Zmienne: DANACO_CODE_MCP_CORE_ACTIVITY_LEVEL (off|mutations|all; domyślnie all),
DANACO_CODE_MCP_CORE_ACTIVITY_KEEP_DAYS (14), DANACO_CODE_MCP_CORE_DIGEST_MAX_CHARS (280), DANACO_CODE_MCP_CORE_ACTIVITY_VIEW (1),
DANACO_CODE_MCP_CORE_ACTIVITY_VIEW_TARGET_MAX (120), DANACO_CODE_MCP_CORE_ACTIVITY_VIEW_DETAIL_LINES (3),
DANACO_CODE_MCP_CORE_ACTIVITY_VIEW_BLOCK_ON (all|errors|mutations; zdarzenia dołączające blok dla użytkownika przy ACTIVITY_VIEW_BLOCK=1).
Zapisane zdarzenie trafia też do klienta jako `notifications/message` (logger danaco.activity; poziomy w NOTIFY_LEVELS).
"""
from __future__ import annotations

import fcntl
import json
import os
import sys
import threading
import time
from collections.abc import Iterator
from typing import Any, TypedDict, Unpack

from danaco_core import mcp_environment
from danaco_core import mcp_guard
from danaco_core import mcp_notify
from danaco_core import results_output
from danaco_core.activity_digest import DIGESTS, UNCHANGED_DIGESTS, digest_for, plural  # noqa: F401 — nazwy digestu udostępniane przez activity
from danaco_core.activity_digest import clip, digest_limit, format_duration, short_target

sys.dont_write_bytecode = True

FORMAT_VERSION = 1
KINDS = ("read", "write", "exec", "net", "task", "report")
MUTATING = ("write", "exec", "net", "task")
STATUS_LABELS = {"ok": "OK", "unchanged": "BEZ ZMIAN", "error": "BŁĄD", "denied": "ODMOWA", "limit": "LIMIT", "running": "W TOKU",
                 "exited": "KOD", "stopped": "ZATRZYMANO"}
DETAIL_STATUSES = ("error", "denied", "limit", "exited")
BLOCK_ERROR_STATUSES = DETAIL_STATUSES  # `ACTIVITY_VIEW_BLOCK_ON=errors`.
BLOCK_MUTATING = ("write", "exec", "task", "report")  # `ACTIVITY_VIEW_BLOCK_ON=mutations`.
STATUS_WIDTH = 10
ROW_LIMIT = 200
JSON_LIMIT = 1000
_LOCK = threading.Lock()
_PRUNED = {"done": False}


def activity_level() -> str:
    value = mcp_environment.env_get("DANACO_CODE_MCP_CORE_ACTIVITY_LEVEL", "all").strip().lower()
    return value if value in ("off", "mutations", "all") else "all"


def view_enabled() -> bool:
    return mcp_environment.core_enabled() \
        and mcp_environment.env_get("DANACO_CODE_MCP_CORE_ACTIVITY_VIEW", "1").strip() != "0" and activity_level() != "off"


def block_wanted(event: dict[str, Any]) -> bool:
    """Czy zdarzenie dołącza wiersz aktywności do wyniku jako blok dla użytkownika (przy `ACTIVITY_VIEW_BLOCK=1`).

    Zmienna `DANACO_CODE_MCP_CORE_ACTIVITY_VIEW_BLOCK_ON` przyjmuje wartości: `all` (domyślnie) oznacza każde zdarzenie; `errors` oznacza status error, denied, limit albo exited;
    `mutations` oznacza rodzaj write, exec, task albo report. Nieznana wartość działa jak `all`."""
    mode = mcp_environment.env_get("DANACO_CODE_MCP_CORE_ACTIVITY_VIEW_BLOCK_ON", "all").strip().lower()
    if mode == "errors":
        return event.get("status") in BLOCK_ERROR_STATUSES
    if mode == "mutations":
        return event.get("kind") in BLOCK_MUTATING
    return True


class EventOptions(TypedDict, total=False):
    """Opisuje pola zdarzenia podawane jako argumenty nazwane `make_event`."""

    phase: str
    elapsed_ms: int | None
    ref: str
    corr: str
    parent: str
    note: str
    detail: list[str] | None
    agent: int | None
    exit_code: int | None
    truncated: bool


def _exit_code(status: str, exit_code: int | None) -> int | None:
    return exit_code if status == "exited" and isinstance(exit_code, int) else None


def _detail_rows(detail: list[str] | None, status: str) -> list[str]:
    if not detail or status not in DETAIL_STATUSES:
        return []
    limit = mcp_environment.env_int("DANACO_CODE_MCP_CORE_ACTIVITY_VIEW_DETAIL_LINES", 3)
    return [clip(mcp_guard.mask(line), ROW_LIMIT - 4) for line in detail[: max(0, limit)]]


def make_event(session: str, tool: str, kind: str, status: str, target: str = "", digest: str = "",
               **options: Unpack[EventOptions]) -> dict[str, Any]:
    """Buduje zdarzenie strumienia bez `seq` (nadawany przy zapisie); pola puste są pomijane. `exit_code` dotyczy statusu `exited`."""
    event_status = status if status in STATUS_LABELS else "ok"
    event: dict[str, Any] = {
        "v": FORMAT_VERSION, "ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "session": session,
        "agent": options.get("agent"), "tool": tool.removeprefix("danaco_"), "kind": kind if kind in KINDS else "read",
        "phase": options.get("phase", "end"), "status": event_status, "target": short_target(target),
        "digest": clip(mcp_guard.mask(digest), digest_limit()), "elapsed_ms": options.get("elapsed_ms"),
        "ref": options.get("ref") or None, "corr": options.get("corr") or None, "parent": options.get("parent") or None,
        "note": clip(options.get("note", ""), 160) or None, "exit_code": _exit_code(event_status, options.get("exit_code")),
        "detail": _detail_rows(options.get("detail"), event_status), "truncated": True if options.get("truncated") else None,
    }
    return {k: v for k, v in event.items() if v not in (None, "", [])}


def format_row(event: dict[str, Any]) -> str:
    """Zwraca wiersz czytelny (bez końcowego \\n) z ewentualnymi wierszami `detail`, ≤ 200 znaków każdy."""
    clock = event.get("ts", "")[11:19] or "00:00:00"
    label = STATUS_LABELS.get(event.get("status", "ok"), "OK")
    if event.get("status") == "exited" and event.get("exit_code") is not None:
        label = f"{label} {event['exit_code']}"
    tail = ""
    if event.get("phase") == "end" and event.get("elapsed_ms") is not None:
        tail = f" [{format_duration(event['elapsed_ms'])}]"
    elif event.get("status") == "running":
        tail = " […]"
    head = f"{clock}Z {label:<{STATUS_WIDTH}} {event.get('tool', ''):<13} "
    body = f"{event.get('target', '-')} — {event.get('digest') or '-'}"
    room = ROW_LIMIT - len(head) - len(tail)
    row = head + (body if len(body) <= room else clip(body, room)) + tail
    return "\n".join([row] + [f"  > {line}" for line in event.get("detail", [])])


def _next_seq(directory: str) -> int:
    fd = os.open(os.path.join(directory, "seq"), os.O_RDWR | os.O_CREAT, 0o660)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        raw = os.read(fd, 32).strip()
        number = (int(raw) if raw.isdigit() else 0) + 1
        os.lseek(fd, 0, os.SEEK_SET)
        os.ftruncate(fd, 0)
        os.write(fd, str(number).encode())
        return number
    finally:
        os.close(fd)


def _append(path: str, data: bytes, header: bytes = b"") -> None:
    """Dopisuje `data`; `header` (oznaczenie) trafia na początek pliku tylko przy jego tworzeniu, w jednym zapisie."""
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o660)
    try:
        if header and os.fstat(fd).st_size == 0:
            data = header + data
        os.write(fd, data)
    finally:
        os.close(fd)


def _fit(event: dict[str, Any]) -> bytes:
    """Wiersz JSON ≤ 1000 B: skraca kolejno digest, target, ref i note, odrzuca detail; w ostateczności zdarzenie minimalne."""
    for _ in range(60):
        line = (json.dumps(event, ensure_ascii=False, separators=(",", ":")) + "\n").encode("utf-8")
        if len(line) <= JSON_LIMIT:
            return line
        if event.get("detail"):
            event = {k: v for k, v in event.items() if k != "detail"}
            continue
        for key, floor in (("digest", 40), ("target", 20), ("ref", 60), ("note", 20)):
            if len(event.get(key, "")) > floor:
                event[key] = clip(event[key], max(floor, len(event[key]) - 40))
                break
        else:
            break
    minimal = {k: event[k] for k in ("v", "seq", "ts", "tool", "status", "truncated") if k in event}
    return (json.dumps(minimal, ensure_ascii=False, separators=(",", ":")) + "\n").encode("utf-8")


def should_record(event: dict[str, Any], level: str | None = None) -> bool:
    level = level or activity_level()
    if level == "off" or not view_enabled():
        return False
    return level == "all" or event.get("kind") in MUTATING or event.get("status") in ("denied", "error", "limit")


NOTIFY_LEVELS = {"error": "error", "denied": "warning", "limit": "warning", "exited": "warning", "stopped": "info", "ok": "info",
                 "unchanged": "info", "running": "info"}


def notify_client(event: dict[str, Any]) -> None:
    """Zdarzenie zapisane do dziennika trafia do klienta jako `notifications/message` (logger `danaco.activity`)."""
    try:
        row = format_row(event).split("\n")[0]
        mcp_notify.log(NOTIFY_LEVELS.get(event.get("status", "ok"), "info"), "danaco.activity", row, detail=event.get("detail") or None)
    except Exception:  # noqa: BLE001 — powiadomienie jest dodatkiem: jego błąd nie zmienia wyniku narzędzia
        pass


def record(event: dict[str, Any], force: bool = False, notify: bool = True) -> dict[str, Any]:
    """Nadaje `seq`, dopisuje do activity.jsonl i activity.md sesji; zwraca zdarzenie (z `seq`). Błędy zapisu są połykane.

    `notify=False` pomija powiadomienie klienta (zdarzenie ma własne źródło, na przykład zakończenie zadania w tle)."""
    if not (force or should_record(event)):
        return event
    try:
        with _LOCK:
            directory = results_output.session_dir(event.get("session", ""), create=True)
            event = dict(event, seq=_next_seq(directory))
            ordered = {k: event[k] for k in ("v", "seq", *[k for k in event if k not in ("v", "seq")]) if k in event}
            _append(os.path.join(directory, "activity.jsonl"), _fit(ordered))
            from danaco_core import mcp_core  # Import w funkcji: rdzeń importuje ten moduł (cykl).
            _append(os.path.join(directory, "activity.md"), (format_row(ordered) + "\n").encode("utf-8"),
                    header=(mcp_core.MARK_FULL + "\n").encode("utf-8"))
            prune_once()
        refresh_summary(ordered.get("session", ""))
        if notify:
            notify_client(ordered)
        notify_resources(ordered.get("session", ""), ("activity.md", "activity.jsonl"))
        return ordered
    except OSError:
        return event


def notify_resources(session: str, names: tuple[str, ...]) -> None:
    """Zgłasza zmianę plików sesji modułowi zasobów (`mcp_resources.session_changed`), o ile jest załadowany i dotyczy to bieżącej sesji
    procesu; bez modułu albo subskrypcji nic się nie dzieje, błąd nie wraca do wywołującego."""
    registry = sys.modules.get("mcp_resources") or sys.modules.get("danaco_core.mcp_resources")
    if registry is None or session != mcp_environment.session_id():
        return
    try:
        registry.session_changed(*names)
    except Exception:  # noqa: BLE001 — powiadomienie jest dodatkiem: jego błąd nie może zmienić wyniku narzędzia
        pass


def refresh_summary(session: str) -> None:
    """Zgłasza zdarzenie pulpitowi sesji (`session_summary.refresh`, plik session.json); żaden błąd nie wraca do wywołującego."""
    try:
        from danaco_core import session_summary  # Import w funkcji: pulpit czyta ten moduł (cykl).
        session_summary.refresh("activity", session=session)
    except Exception:  # noqa: BLE001 — pulpit jest dodatkiem: jego błąd nie może zmienić wyniku narzędzia
        pass


STRUCTURED_FILE = "structured.jsonl"
STRING_LIMIT = 4000


def _masked(value: Any) -> Any:
    """Zwraca kopię struktury z zamaskowanymi poświadczeniami i przyciętymi długimi napisami."""
    if isinstance(value, str):
        return clip_text(mcp_guard.mask(value))
    if isinstance(value, dict):
        return {str(k): _masked(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_masked(v) for v in value]
    return value


def clip_text(text: str) -> str:
    return text if len(text) <= STRING_LIMIT else text[:STRING_LIMIT] + f"…[+{len(text) - STRING_LIMIT} znaków]"


def record_structured(session: str, request_id: str, tool: str, envelope: dict[str, Any], status: str = "ok", seq: int | None = None) -> None:
    """Funkcja dopisuje pełną kopertę wyniku (dane strukturalne) do pliku structured.jsonl sesji.

    Rekord niesie identyfikator żądania JSON-RPC i nazwę narzędzia, więc panel albo klient wiąże go z wywołaniem. Przy wyłączonym
    dzienniku (ACTIVITY_LEVEL=off albo przełącznik obszaru CORE równy 0) rekord nie powstaje. Błędy zapisu są pomijane."""
    if activity_level() == "off" or not view_enabled():
        return
    from danaco_core import mcp_core  # Import w funkcji: rdzeń importuje ten moduł (cykl).
    record = {"v": FORMAT_VERSION, "ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "session": session,
              "request_id": request_id, "tool": tool, "status": status, "seq": seq, "danaco": dict(mcp_core.DANACO_META),
              "data": _masked(envelope)}
    try:
        line = (json.dumps({k: v for k, v in record.items() if v is not None}, ensure_ascii=False, separators=(",", ":"), default=str)
                + "\n").encode("utf-8")
        with _LOCK:
            _append(os.path.join(results_output.session_dir(session, create=True), STRUCTURED_FILE), line)
    except OSError:
        pass


def prune_once() -> None:
    """Raz na proces: usuwa dzienniki aktywności starsze niż KEEP_DAYS (tylko pliki dziennika, nie wyniki `save_to`)."""
    if _PRUNED["done"]:
        return
    _PRUNED["done"] = True
    cutoff = time.time() - max(1, mcp_environment.env_int("DANACO_CODE_MCP_CORE_ACTIVITY_KEEP_DAYS", 14)) * 86400
    try:
        for entry in os.scandir(results_output.results_dir()):
            log = os.path.join(entry.path, "activity.jsonl")
            if entry.is_dir() and os.path.isfile(log) and os.path.getmtime(log) < cutoff:
                for name in ("activity.jsonl", "activity.md", STRUCTURED_FILE, "seq"):
                    try:
                        os.unlink(os.path.join(entry.path, name))
                    except FileNotFoundError:
                        pass
    except OSError:
        pass


def iter_events(session: str) -> Iterator[dict[str, Any]]:
    """Zwraca zdarzenia sesji z activity.jsonl w kolejności zapisu (dla `danaco_report`); uszkodzone wiersze są pomijane."""
    path = os.path.join(results_output.session_dir(session), "activity.jsonl")
    try:
        with open(path, encoding="utf-8") as stream:
            for line in stream:
                try:
                    yield json.loads(line)
                except ValueError:
                    continue
    except OSError:
        return

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
