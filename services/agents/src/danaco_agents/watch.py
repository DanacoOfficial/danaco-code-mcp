# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/agents/src/danaco_agents/watch.py
# Responsibility:   Watches the registry entries of the session agents and sends MCP notifications on state changes; registers the MCP resources of agents (status, result, list).
# Dependencies:     packages/core/src/danaco_core/mcp_notify.py, packages/core/src/danaco_core/mcp_resources.py, services/agents/src/danaco_agents/registry.py
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Obserwator rejestru agentów w tle i zasoby MCP agentów: powiadomienia o zmianie stanu bez wywołania narzędzia przez model.

Obserwator to wątek-demon: startuje przy pierwszym AgentStart albo AgentSend w procesie (`ensure_started`), co 2 s czyta wpisy rejestru tej
sesji i przy zmianie stanu wysyła `notifications/message` (logger `danaco.agents`, według pola `notify` wpisu; bez pola zmienna
`DANACO_CODE_MCP_AGENTS_NOTIFY`, domyślnie finish), `notifications/resources/updated` dla zasobów agenta i odświeża `session.json`.
Kończy się, gdy przez 60 s żaden agent sesji nie jest w stanie starting, working albo ready.

Zasoby: `danaco://agent/{number}/status`, `danaco://agent/{number}/result`, `danaco://agents`; numer spoza sesji daje `not_found` bez
ujawniania, czy agent istnieje w innej sesji."""
from __future__ import annotations

import json
import os
import pathlib
import re
import threading
import time
from collections.abc import Callable
from typing import Any

from danaco_agents import display, registry, settings, storage
from danaco_core import mcp_core, mcp_notify, mcp_resources, session_summary

LOGGER = "danaco.agents"
INTERVAL_S = 2.0
IDLE_EXIT_S = 60.0
GOAL_LIMIT = 80
ERROR_LIMIT = 120
ACTIVE_STATES = ("starting", "working", "ready")
RESULT_STATES = ("finished", "error", "stopped")
NOTIFY_VALUES = registry.NOTIFY_VALUES
NOTIFY_DEFAULT = "finish"
STATUS_URI = "danaco://agent/{number}/status"
RESULT_URI = "danaco://agent/{number}/result"
AGENTS_URI = "danaco://agents"
RESULT_FILE = "wynik.txt"
ENTRY_NAME = re.compile(r"(\d+)\.json\Z")

_LOCK = threading.RLock()
_STATE: dict[str, Any] = {"thread": None, "stop": None, "session": None}
_PREVIOUS: dict[int, str] = {}
_WORKED: set[int] = set()


def clock() -> float:
    """Zwraca zegar monotoniczny obserwatora (testy podmieniają go, aby sprawdzić koniec po 60 s)."""
    return time.monotonic()


def read_entry(path: str) -> tuple[dict | None, bool]:
    """Zwraca parę (wpis rejestru, wpis niepełny); plik w trakcie zapisu daje (None, prawda)."""
    try:
        with open(path, encoding="utf-8") as stream:
            data = json.load(stream)
    except ValueError:
        return None, True
    except OSError:
        return None, False
    return (data if isinstance(data, dict) else None), False


def session_entries(session: str) -> tuple[list[dict[str, Any]], bool]:
    """Zwraca wpisy rejestru sesji `session` konta procesu według numeru i informację, czy któryś plik był niepełny."""
    prefix = f"{storage.system_account()}.{storage.safe_session(session)}."
    directory = registry.registry_dir()
    try:
        names = sorted(os.listdir(directory))
    except OSError:
        return [], False
    rows: list[dict[str, Any]] = []
    partial = False
    for name in names:
        if not name.startswith(prefix) or not ENTRY_NAME.fullmatch(name[len(prefix):]):
            continue
        data, broken = read_entry(os.path.join(directory, name))
        partial = partial or broken
        if data is not None and isinstance(data.get("number"), int) and data.get("session") == session:
            rows.append(data)
    return sorted(rows, key=lambda row: row["number"]), partial


def entry_for(session: str, number: int) -> dict[str, Any] | None:
    """Zwraca wpis rejestru agenta `number` sesji albo None."""
    return next((row for row in session_entries(session)[0] if row["number"] == number), None)


def default_notify() -> str:
    """Zwraca domyślny tryb powiadomień konta (`DANACO_CODE_MCP_AGENTS_NOTIFY`, bez wartości finish)."""
    value = (settings.raw("NOTIFY") or "").lower()
    return value if value in NOTIFY_VALUES else NOTIFY_DEFAULT


def notify_mode(entry: dict[str, Any]) -> str:
    """Zwraca tryb powiadomień wpisu (pole `notify`), a bez niego tryb domyślny konta."""
    value = str(entry.get("notify") or "").strip().lower()
    return value if value in NOTIFY_VALUES else default_notify()


def elapsed(entry: dict[str, Any]) -> str:
    """Zwraca czas pracy agenta z wpisu rejestru w formacie `M:SS` albo `H:MM:SS`; `-` bez czasu początku."""
    start = storage.seconds(entry.get("started_at"))
    if start is None:
        return "-"
    end = storage.seconds(entry.get("ended_at")) if entry.get("state") in RESULT_STATES else None
    total = int(max((end if end is not None else time.time()) - start, 0))
    return f"{total // 3600}:{total % 3600 // 60:02d}:{total % 60:02d}" if total >= 3600 else f"{total // 60}:{total % 60:02d}"


def usage_of(entry: dict[str, Any]) -> dict[str, Any]:
    """Zwraca słownik zużycia wpisu rejestru (pusty bez pola)."""
    return entry["usage"] if isinstance(entry.get("usage"), dict) else {}


def message_for(entry: dict[str, Any], state: str, first_work: bool) -> tuple[str, str] | None:
    """Zwraca parę (poziom, tekst) powiadomienia dla przejścia do `state` albo None, gdy przejście nie jest zgłaszane."""
    number, kind = entry["number"], entry.get("type") or "-"
    usage = usage_of(entry)
    if state == "working" and first_work:
        return "info", f"agent {number} ({kind}, {storage.short_model(entry.get('model')) or '-'}) pracuje: {display.shorten(entry.get('goal'), GOAL_LIMIT)}"
    if state == "ready":
        return "info", f"agent {number} gotowy (czeka na wiadomość)"
    if state == "finished":
        cost = float(usage.get("cost_usd") or 0)
        return "info", f"agent {number} ({kind}) zakończył: {cost:.2f} USD, {int(usage.get('turns') or 0)} tur, {elapsed(entry)}"
    if state == "error":
        reason = entry.get("error") or entry.get("last_step") or "brak komunikatu w rejestrze"
        return "error", f"agent {number} ({kind}) błąd: {display.shorten(reason, ERROR_LIMIT)}"
    if state == "stopped":
        return "info", f"agent {number} zatrzymany"
    return None


def allowed(mode: str, state: str) -> bool:
    """Zwraca, czy tryb powiadomień przepuszcza stan: none nic, error tylko błąd, finish zakończenie, błąd i zatrzymanie."""
    if mode == "none":
        return False
    if mode == "error":
        return state == "error"
    return state in RESULT_STATES


def remember(number: int, state: str) -> tuple[bool, bool]:
    """Zapamiętuje stan agenta i zwraca parę (stan się zmienił, pierwsze przejście do pracy)."""
    with _LOCK:
        if _PREVIOUS.get(number) == state:
            return False, False
        _PREVIOUS[number] = state
        first_work = state == "working" and number not in _WORKED
        if state == "working":
            _WORKED.add(number)
    return True, first_work


def poll_once(session: str) -> bool:
    """Wykonuje jeden odczyt rejestru z powiadomieniami o zmianach stanu i zwraca, czy agent sesji jest aktywny."""
    entries, _partial = session_entries(session)
    changed = False
    for entry in entries:
        number, state = entry["number"], str(entry.get("state") or "")
        moved, first_work = remember(number, state)
        if not moved:
            continue
        changed = True
        built = message_for(entry, state, first_work)
        if built and allowed(notify_mode(entry), state):
            mcp_notify.log(built[0], LOGGER, built[1])
        mcp_resources.notify_updated(STATUS_URI.format(number=number))
        if state in ("finished", "error"):
            mcp_resources.notify_updated(RESULT_URI.format(number=number))
    if changed:
        session_summary.refresh("agent", session)
    return any(entry.get("state") in ACTIVE_STATES for entry in entries)


def watch_loop(stop_event: threading.Event, session: str) -> None:
    """Czyta rejestr co INTERVAL_S i kończy wątek obserwatora po IDLE_EXIT_S bez aktywnego agenta."""
    idle_since: float | None = None
    while not stop_event.wait(INTERVAL_S):
        try:
            active = poll_once(session)
        except Exception as error:  # noqa: BLE001 - obserwator jest dodatkiem: błąd jednego cyklu nie kończy wątku
            mcp_notify.log("warning", LOGGER, f"Cykl obserwatora agentów w tle nie powiódł się ({error.__class__.__name__}: {error}).")
            continue
        now = clock()
        if active:
            idle_since = None
            continue
        idle_since = now if idle_since is None else idle_since
        if now - idle_since >= IDLE_EXIT_S:
            break
    with _LOCK:
        if _STATE["stop"] is stop_event:
            _STATE.update(thread=None, stop=None)


def ensure_started(session: str, number: int | None = None) -> None:
    """Uruchamia obserwatora, jeśli nie działa.

    Stany istniejących agentów stają się punktem odniesienia bez powiadomień, a agent `number` (właśnie uruchomiony albo wznowiony)
    zaczyna od `starting`."""
    entries, _partial = session_entries(session)
    with _LOCK:
        for entry in entries:
            _PREVIOUS.setdefault(entry["number"], str(entry.get("state") or ""))
        if number is not None:
            _PREVIOUS[number] = "starting"
        thread = _STATE["thread"]
        if thread is not None and thread.is_alive() and _STATE["session"] == session:
            return
        stop_event = threading.Event()
        thread = threading.Thread(target=watch_loop, args=(stop_event, session), name="agents-registry-watch", daemon=True)
        _STATE.update(thread=thread, stop=stop_event, session=session)
        thread.start()


def running() -> bool:
    """Zwraca, czy wątek obserwatora działa."""
    with _LOCK:
        thread = _STATE["thread"]
        return bool(thread is not None and thread.is_alive())


def stop() -> None:
    """Zatrzymuje obserwatora (zamknięcie serwera, testy)."""
    with _LOCK:
        thread, event = _STATE["thread"], _STATE["stop"]
        _STATE.update(thread=None, stop=None)
    if event is not None:
        event.set()
    if thread is not None and thread is not threading.current_thread():
        thread.join(1.0)


def reset() -> None:
    """Zatrzymuje obserwatora i czyści pamięć stanów (testy)."""
    stop()
    with _LOCK:
        _PREVIOUS.clear()
        _WORKED.clear()
        _STATE["session"] = None


def number_parameter(params: dict[str, str]) -> int:
    """Zwraca numer agenta z parametrów adresu zasobu; numer niecyfrowy zgłasza ValueError."""
    value = params.get("number", "")
    if not value.isascii() or not value.isdigit():
        raise ValueError("numer agenta musi składać się z cyfr.")
    return int(value)


def own_entry(params: dict[str, str]) -> dict[str, Any]:
    """Zwraca wpis rejestru agenta tej sesji z parametrów adresu; agent spoza sesji zgłasza FileNotFoundError."""
    entry = entry_for(mcp_core.session_id(), number_parameter(params))
    if entry is None:
        raise FileNotFoundError("agent")
    return entry


def result_path(session: str, number: int) -> str:
    """Zwraca ścieżkę pliku pełnego wyniku agenta."""
    return os.path.join(storage.agent_dir(session, number), RESULT_FILE)


#: Krotka przypisuje etykiecie stanu agenta pole wpisu rejestru wyświetlane bez zmian.
STATUS_FIELDS = (("stan", "state"), ("typ", "type"), ("rola", "team_role"), ("model", "model"))


def usage_count(usage: dict[str, Any], key: str) -> int:
    """Zwraca licznik zużycia `key` jako liczbę całkowitą (brak licznika daje 0)."""
    return int(usage.get(key) or 0)


def status_text(entry: dict[str, Any]) -> str:
    """Zwraca markdown stanu agenta z wpisu rejestru (bez treści zadania) w układzie pozycji `etykieta: treść`."""
    usage = usage_of(entry)
    tokens = (f"wejście {usage_count(usage, 'input_tokens')}, wyjście {usage_count(usage, 'output_tokens')}, "
              f"cache odczyt {usage_count(usage, 'cache_read_tokens')}, zapis {usage_count(usage, 'cache_write_tokens')}")
    rows = [("numer", entry["number"]), *((label, entry.get(key) or "-") for label, key in STATUS_FIELDS),
            ("cel", display.shorten(entry.get("goal"), 120) or "-"), ("start", entry.get("started_at") or "-"),
            ("koniec", entry.get("ended_at") or "-"), ("czas", elapsed(entry)),
            ("koszt", f"{float(usage.get('cost_usd') or 0):.2f} USD"), ("tury", usage_count(usage, "turns")), ("tokeny", tokens),
            ("ostatni krok", display.shorten(entry.get("last_step"), 160) or "-")]
    return f"# Agent #{entry['number']}\n\n" + "\n".join(f"- {label}: {value}" for label, value in rows) + "\n"


def list_status() -> list[dict[str, Any]]:
    """Zwraca wykaz zasobów stanu agentów tej sesji."""
    return [{"uri": STATUS_URI.format(number=row["number"]), "name": f"agent {row['number']} — stan",
             "description": f"Stan agenta w tle #{row['number']} ({row.get('state') or '-'})."}
            for row in session_entries(mcp_core.session_id())[0]]


def read_status(uri: str, params: dict[str, str]) -> Any:
    """Zwraca treść zasobu stanu agenta tej sesji."""
    return status_text(own_entry(params)), "text/markdown"


def list_result() -> list[dict[str, Any]]:
    """Zwraca wykaz zasobów wyniku agentów tej sesji, które mają plik wyniku."""
    session = mcp_core.session_id()
    return [{"uri": RESULT_URI.format(number=row["number"]), "name": f"agent {row['number']} — wynik",
             "description": f"Wynik agenta w tle #{row['number']} ({row.get('state')})."}
            for row in session_entries(session)[0]
            if row.get("state") in RESULT_STATES and os.path.isfile(result_path(session, row["number"]))]


def read_result(uri: str, params: dict[str, str]) -> Any:
    """Zwraca plik wyniku agenta tej sesji jako treść zasobu."""
    entry = own_entry(params)
    path = result_path(mcp_core.session_id(), entry["number"])
    if not os.path.isfile(path):
        raise FileNotFoundError(RESULT_FILE)
    return pathlib.Path(path), "text/plain"


def register_resources(list_text: Callable[[], str]) -> None:
    """Rejestruje zasoby agentów w rejestrze zasobów rdzenia; `list_text` zwraca wykaz jak AgentList bez argumentów."""
    mcp_resources.register(mcp_resources.Provider(
        STATUS_URI, "agent-status", "Stan agenta w tle tej sesji (markdown, bez treści zadania).", "text/markdown", list_status, read_status, True))
    mcp_resources.register(mcp_resources.Provider(
        RESULT_URI, "agent-result", "Plik wyniku zakończonego, zatrzymanego albo błędnego agenta w tle tej sesji.", "text/plain",
        list_result, read_result, True))
    mcp_resources.register(mcp_resources.Provider(
        AGENTS_URI, "agents", "Wykaz agentów w tle tej sesji jak `AgentList`.", "text/markdown",
        lambda: [{"uri": AGENTS_URI, "name": "agents"}], lambda uri, params: (list_text(), "text/markdown"), False))

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
