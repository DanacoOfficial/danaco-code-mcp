# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           packages/core/src/danaco_core/session_summary.py
# Responsibility:   Pulpit sesji `session.json` w katalogu wyników.
# Dependencies:     none
# Author:           Danaco Official
# Version:          1.0.0, 2026-12-05
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Pulpit sesji `session.json` w katalogu wyników: liczniki, trwające wywołania, zadania, zadania w tle, agenci, ostatnie zdarzenia i
ostrzeżenia w jednym pliku, który aplikacja desktop czyta bez parsowania `activity.jsonl`.

Sześć serwerów jednej sesji pisze do tego samego katalogu, dlatego każdy zapis buduje cały obraz z plików (nie z pamięci procesu) i jest
szeregowany zamkiem `fcntl.flock` na pliku `session.json.lock` w katalogu sesji; ostatni piszący ma pełny obraz. Zapis jest atomowy (plik tymczasowy i
`os.replace`), prawa 0660. Liczniki są liczone przyrostowo: proces pamięta i-węzeł, przesunięcie i liczniki z poprzedniego przebiegu
i doczytuje tylko nowe bajty `activity.jsonl` (plik zmalał albo zmienił i-węzeł — liczy od nowa; pierwszy przebieg czyta najwyżej
ostatnie 20 MB i przy większym pliku ustawia `partial`).

Źródła stanu poza dziennikiem czytają funkcje `read_state` modułów `danaco_tasks.store`, `danaco_shell.jobs` i `danaco_agents.agent_registry`. Moduł należy do rdzenia,
a kontrakt importów zabrania rdzeniowi importować moduły narzędzi, więc nazwy tych modułów są rozwiązywane dopiero w chwili odczytu
(`_reader`); żaden import statyczny nie łączy rdzenia z narzędziami. Brak modułu albo błąd odczytu daje sekcję pustą (zera).

`refresh(reason)` ma okno 500 ms na katalog sesji: pierwsze wywołanie zapisuje od razu, kolejne w oknie łączą się w jeden zapis po jego
upływie (wątek-timer demon); `flush()` wykonuje zapis końcowy przed wyjściem serwera. Zmienna: DANACO_CODE_MCP_CORE_SESSION_SUMMARY (1; 0 = brak
pliku i brak wyzwalaczy); przy DANACO_CODE_MCP_CORE_ENABLED=0 pliku też nie ma (jak dziennika).

Obiekt (`schema_version` 1): generated_at, session, account, server, counters {calls, ok, unchanged, error, denied, limit, exited,
stopped, masked, truncated, partial}, running, tasks, jobs, agents, last_events, results_dir, results {files, reports, overflow},
warnings. `calls` to liczba zdarzeń końcowych (status inny niż `running`); `masked` liczy zdarzenia ze szczegółem `zamaskowano: …`,
`truncated` zdarzenia z polem `truncated` (tekst wyniku ucięty do limitu). Wszystkie napisy mają najwyżej 200 znaków i są po `mask`.
"""
from __future__ import annotations

import fcntl
import importlib
import json
import os
import pwd
import secrets
import sys
import tempfile
import threading
import time
from types import ModuleType
from typing import Any

from danaco_core import activity
from danaco_core import mcp_environment
from danaco_core import mcp_guard
from danaco_core import results_output
from . import config

sys.dont_write_bytecode = True

SCHEMA_VERSION = 1
FILE_NAME = "session.json"
LOCK_NAME = "session.json.lock"
WINDOW_S = 0.5                    # Stała określa okno łączenia zapisów.
TEXT_LIMIT = 200                  # Stała określa najdłuższy napis w obiekcie.
SCAN_LIMIT = 20 * 1024 * 1024     # Ile bajtów dziennika czyta jeden przebieg (i pierwszy przebieg w całości).
TAIL_BYTES = 64 * 1024            # Ile końca activity.md wystarcza na ostatnie zdarzenia.
RUNNING_KEEP = 200                # Stała ogranicza liczbę niezakończonych wywołań w pamięci przebiegu.
STATUS_COUNTERS = ("ok", "unchanged", "error", "denied", "limit", "exited", "stopped")
COUNTER_KEYS = ("calls", *STATUS_COUNTERS, "masked", "truncated")
TASK_KEYS = ("total", "open", "pending", "in_progress", "blocked", "ready", "done", "cancelled", "overdue")
#: Moduły narzędzi czytane bez importu statycznego: sekcja na nazwa modułu (kontrakt importów: rdzeń nie importuje narzędzi).
READER_MODULES = {"tasks": "danaco_tasks.store", "jobs": "danaco_shell.jobs", "agents": "danaco_agents.agent_registry"}  # Programy nadpisują przez ProgramInfo.readers.

_SERVER = {"name": ""}
_LOCK = threading.Lock()
_SLOTS: dict[str, dict[str, Any]] = {}   # Katalog sesji na {next, timer, pending, session}.
_SCANS: dict[str, dict[str, Any]] = {}   # Słownik przypisuje katalogowi sesji stan przyrostowego odczytu dziennika.
_WRITE_LOCK = threading.Lock()


def enabled() -> bool:
    return mcp_environment.core_enabled() and mcp_environment.env_get("DANACO_CODE_MCP_CORE_SESSION_SUMMARY", "1").strip() != "0"


def set_server(name: str) -> None:
    """Nazwa serwera piszącego (pole `server`); ustawia ją rdzeń przy tworzeniu `Server`."""
    _SERVER["name"] = name


def _text(value: Any) -> str:
    masked = mcp_guard.mask(str(value))
    return masked if len(masked) <= TEXT_LIMIT else activity.clip(masked, TEXT_LIMIT)  # Wiersze activity.md zachowują odstępy.


def _clean(value: Any) -> Any:
    """Zwraca kopię struktury z napisami po `mask` i przyciętymi do TEXT_LIMIT."""
    if isinstance(value, str):
        return _text(value)
    if isinstance(value, dict):
        return {str(key): _clean(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_clean(item) for item in value]
    return value


def _reader(section: str) -> ModuleType | None:
    try:
        return importlib.import_module(READER_MODULES[section])
    except Exception:  # noqa: BLE001 — brak albo błąd modułu źródła = sekcja pusta
        return None


def _setting(area: str, param: str) -> str:
    for name in dict.fromkeys((f"DANACO_CODE_MCP_{area}_{param}", f"DANACO_CODE_MCP_CORE_{param}")):
        raw = mcp_environment.env_get(name)
        if raw and raw.strip():
            return raw.strip()
    return ""


def tasks_state_path(session_name: str) -> str:
    """Zwraca plik stanu zadań sesji (tak samo jak `danaco_tasks.store.store_path`)."""
    explicit = _setting("TASKS", "DIR")
    if explicit:
        base = explicit
    elif config.raw("DANACO_SESSION", "").strip() and (mcp_environment.writable_session_dir()
                                                         or not os.path.exists(config.raw("DANACO_SESSION").strip())):
        base = os.path.join(config.raw("DANACO_SESSION").strip(), "tasks")
    else:
        base = os.path.join(mcp_environment.temp_dir(), "danaco-tools", "tasks")
    return os.path.join(base, session_name + ".json")


def jobs_directory() -> str:
    """Zwraca katalog zadań w tle (tak samo jak `danaco_shell.tools.jobs_dir`)."""
    return _setting("SHELL", "JOBS_DIR") or os.path.join(config.raw("TMPDIR") or tempfile.gettempdir(), "danaco-tools", "shell-jobs")


def account() -> str:
    """Zwraca konto serwera: DANACO_CODE_MCP_ACCOUNT albo nazwę użytkownika procesu (bez poświadczeń)."""
    name = config.raw("DANACO_CODE_MCP_ACCOUNT", "").strip()
    if name:
        return name
    try:
        return pwd.getpwuid(os.getuid()).pw_name
    except (KeyError, OSError):
        return ""


def server_name() -> str:
    return _SERVER["name"] or os.path.splitext(os.path.basename(sys.argv[0] or ""))[0]


# Poniżej leży dziennik: liczniki przyrostowe i trwające wywołania.

def _fresh_scan() -> dict[str, Any]:
    return {"inode": None, "offset": 0, "counters": dict.fromkeys(COUNTER_KEYS, 0), "partial": False, "open": {}}


def _absorb(scan: dict[str, Any], event: dict[str, Any]) -> None:
    status = event.get("status")
    open_calls: dict[str, dict[str, Any]] = scan["open"]
    if status == "running":
        keys = [str(k) for k in (event.get("corr"), event.get("ref")) if k] or [f"seq-{event.get('seq')}"]
        for key in keys:  # Zadanie w tle kończy zdarzenie z corr=ref=job-N: wpis musi być osiągalny po obu kluczach.
            open_calls[key] = event
        while len(open_calls) > RUNNING_KEEP:
            open_calls.pop(next(iter(open_calls)))
        return
    counters = scan["counters"]
    counters["calls"] += 1
    if status in STATUS_COUNTERS:
        counters[status] += 1
    if any(str(line).startswith("zamaskowano") for line in event.get("detail") or ()):
        counters["masked"] += 1
    if event.get("truncated"):
        counters["truncated"] += 1
    ended = {str(k) for k in (event.get("corr"), event.get("ref")) if k}
    for key, item in list(open_calls.items()):
        if key in ended or {str(item.get("corr") or ""), str(item.get("ref") or "")} & ended:
            open_calls.pop(key, None)


def _scan_events(directory: str) -> dict[str, Any]:
    """Zwraca stan odczytu `activity.jsonl` po doczytaniu nowych bajtów (całych wierszy)."""
    scan = _SCANS.setdefault(directory, _fresh_scan())
    path = os.path.join(directory, "activity.jsonl")
    try:
        info = os.stat(path)
    except OSError:
        scan.update(_fresh_scan())
        return scan
    if scan["inode"] != info.st_ino or info.st_size < scan["offset"]:
        scan.update(_fresh_scan(), inode=info.st_ino)
    if info.st_size == scan["offset"]:
        return scan
    start, skip_fragment = scan["offset"], False
    if info.st_size - start > SCAN_LIMIT:
        start, skip_fragment, scan["partial"] = info.st_size - SCAN_LIMIT, True, True
    try:
        with open(path, "rb") as stream:
            stream.seek(start)
            data = stream.read(info.st_size - start)
    except OSError:
        return scan
    if skip_fragment:
        cut = data.find(b"\n") + 1
        data, start = data[cut:], start + cut
    end = data.rfind(b"\n") + 1
    for raw in data[:end].split(b"\n"):
        if not raw.strip():
            continue
        try:
            event = json.loads(raw)
        except ValueError:
            continue
        if isinstance(event, dict):
            _absorb(scan, event)
    scan["offset"] = start + end
    return scan


def _running(scan: dict[str, Any]) -> list[dict[str, Any]]:
    return [{"tool": event.get("tool", ""), "target": event.get("target", ""), "since": event.get("ts", ""), "progress_pct": None}
            for event in scan["open"].values()]


def _last_events(directory: str, limit: int) -> list[str]:
    """Zwraca ostatnie `limit` wierszy `activity.md` (bez oznaczenia pliku i bez wierszy `  > przyczyna`)."""
    path = os.path.join(directory, "activity.md")
    try:
        with open(path, "rb") as stream:
            size = os.fstat(stream.fileno()).st_size
            stream.seek(max(0, size - TAIL_BYTES))
            raw = stream.read()
    except OSError:
        return []
    lines = raw.decode("utf-8", "replace").split("\n")
    if size > TAIL_BYTES:
        lines = lines[1:]  # Pierwszy wiersz może być ucięty.
    rows = [line for line in lines if line.strip() and not line.startswith("  > ") and not line.startswith("Danaco Agent [")]
    return rows[-limit:] if limit > 0 else []


# Poniżej leżą pliki wyników.

def _count_files(directory: str) -> int:
    total = 0
    for _root, _dirs, names in os.walk(directory):
        total += len(names)
    return total


def _overflow_count() -> int:
    from danaco_core import mcp_core  # Import w funkcji: rdzeń importuje ten moduł (cykl).
    base = config.raw("TMPDIR") or os.path.join(os.path.expanduser("~"), ".cache")
    try:
        return sum(1 for name in os.listdir(os.path.join(base, mcp_core.DEFAULT_OVERFLOW_DIR)) if name.endswith(".txt"))
    except OSError:
        return 0


# Poniżej leży budowa obiektu.

def _tasks(session_name: str) -> dict[str, int]:
    module = _reader("tasks")
    try:
        return dict(module.read_state(tasks_state_path(session_name))) if module else dict.fromkeys(TASK_KEYS, 0)
    except Exception:  # noqa: BLE001 — źródło zawiodło: sekcja zer
        return dict.fromkeys(TASK_KEYS, 0)


def _jobs(session: str) -> list[dict[str, Any]]:
    module = _reader("jobs")
    try:
        return list(module.read_state(jobs_directory(), session)) if module else []
    except Exception:  # noqa: BLE001
        return []


def _agents(session: str) -> list[dict[str, Any]]:
    module = _reader("agents")
    try:
        return list(module.read_state(session)) if module else []
    except Exception:  # noqa: BLE001
        return []


def _warnings(counters: dict[str, Any], tasks: dict[str, int], jobs: list[dict[str, Any]]) -> list[str]:
    warnings = []
    if mcp_guard.status().get("source") == "fallback":
        warnings.append("guard_source=fallback")
    if counters["truncated"]:
        warnings.append(f"wyniki ucięte: {counters['truncated']}")
    if tasks.get("overdue"):
        warnings.append(f"zadania po terminie: {tasks['overdue']}")
    lost = sum(1 for job in jobs if job.get("state") == "lost")
    if lost:
        warnings.append(f"zadania w tle utracone: {lost}")
    if counters["partial"]:
        warnings.append("liczniki z ostatnich 20 MB dziennika")
    return warnings


def build(session_dir: str, limit_events: int = 10, session: str | None = None) -> dict[str, Any]:
    """Obiekt pulpitu zbudowany z plików sesji (`session_dir` to katalog wyników sesji); nie zapisuje niczego.

    `session` to identyfikator sesji; bez niego: identyfikator procesu, o ile daje tę samą nazwę katalogu, inaczej nazwa katalogu."""
    name = os.path.basename(os.path.normpath(session_dir))
    if session is None:
        current = mcp_environment.session_id()
        session = current if results_output.safe_session(current) == name else name
    with _WRITE_LOCK:
        scan = _scan_events(session_dir)
        counters = {**scan["counters"], "partial": bool(scan["partial"])}
        running = _running(scan)
    tasks, jobs = _tasks(name), _jobs(session)
    document = {
        "schema_version": SCHEMA_VERSION, "generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "session": session,
        "account": account(), "server": server_name(), "counters": counters, "running": running, "tasks": tasks, "jobs": jobs,
        "agents": _agents(session), "last_events": _last_events(session_dir, limit_events), "results_dir": session_dir,
        "results": {"files": _count_files(os.path.join(session_dir, "files")), "reports": _count_files(os.path.join(session_dir, "reports")),
                    "overflow": _overflow_count()},
        "warnings": _warnings(counters, tasks, jobs)}
    return _clean(document)


def _write_atomic(path: str, text: str) -> None:
    temporary = f"{path}.{os.getpid()}.{secrets.token_hex(3)}.tmp"
    descriptor = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o660)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as stream:
            os.fchmod(stream.fileno(), 0o660)
            stream.write(text)
        os.replace(temporary, path)
    except BaseException:
        try:
            os.unlink(temporary)
        except OSError:
            pass
        raise


def _write(directory: str, session: str, create: bool) -> None:
    """Jeden zapis pod zamkiem `session.json.lock`; błędy wejścia-wyjścia są połykane (pulpit jest dodatkiem)."""
    try:
        if create:
            os.makedirs(directory, mode=0o770, exist_ok=True)
        elif not os.path.isdir(directory):
            return  # Katalog zniknął (sesja posprzątana): nie odtwarzamy go.
        descriptor = os.open(os.path.join(directory, LOCK_NAME), os.O_RDWR | os.O_CREAT, 0o660)
        try:
            fcntl.flock(descriptor, fcntl.LOCK_EX)
            document = build(directory, session=session)
            _write_atomic(os.path.join(directory, FILE_NAME), json.dumps(document, ensure_ascii=False, indent=1) + "\n")
        finally:
            os.close(descriptor)
        activity.notify_resources(session, (FILE_NAME,))
    except (OSError, ValueError):
        pass


def _fire(directory: str) -> None:
    with _LOCK:
        slot = _SLOTS.get(directory)
        if slot is None or slot["timer"] is None:
            return
        slot.update(timer=None, next=time.monotonic() + WINDOW_S)
        session = slot["session"]
    _write(directory, session, create=False)


def refresh(reason: str, session: str | None = None) -> None:
    """Odświeża `session.json` po zdarzeniu (`reason`: activity, tasks, job-start, job-exit, job-stop…).

    Pierwsze wywołanie dla katalogu sesji zapisuje od razu; kolejne w oknie 500 ms łączą się w jeden zapis po upływie okna."""
    if not enabled():
        return
    session = session or mcp_environment.session_id()
    directory = results_output.session_dir(session)
    with _LOCK:
        slot = _SLOTS.setdefault(directory, {"next": 0.0, "timer": None, "session": session})
        slot["session"], now = session, time.monotonic()
        if slot["timer"] is None and now >= slot["next"]:
            slot["next"] = now + WINDOW_S
            immediate = True
        else:
            immediate = False
            if slot["timer"] is None:
                timer = threading.Timer(max(0.0, slot["next"] - now), _fire, args=(directory,))
                timer.daemon = True
                slot["timer"] = timer
                timer.start()
    if immediate:
        _write(directory, session, create=True)


def flush() -> None:
    """Zapis końcowy przed wyjściem serwera: anuluje zegary i zapisuje obraz każdej sesji obsługiwanej przez ten proces."""
    if not enabled():
        return
    with _LOCK:
        targets = []
        for directory, slot in _SLOTS.items():
            if slot["timer"] is not None:
                slot["timer"].cancel()
                slot["timer"] = None
            targets.append((directory, slot["session"]))
    for directory, session in targets:
        _write(directory, session, create=False)

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
