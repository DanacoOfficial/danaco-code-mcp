# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           packages/core/src/danaco_core/mcp_notify.py
# Responsibility:   Powiadomienia serwerów MCP.
# Dependencies:     none
# Author:           Danaco Official
# Version:          1.0.0, 2026-12-05
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Powiadomienia serwerów MCP: postęp (`notifications/progress`, wywołania z `_meta.progressToken`) i dziennik (`logging`); tekst wyniku bez zmian.

Moduł rdzenia: nie importuje narzędzi, z rdzenia używa tylko `mcp_core` (ustawienia) i `mcp_guard` (maskowanie). Kontekst wywołania
leży w `threading.local` (wątek na wywołanie); Server otwiera go (`open_call`) i zamyka (`close_call`), narzędzia wołają `progress`
albo `ticker`. Ustawienia: DANACO_CODE_MCP_CORE_PROGRESS, DANACO_CODE_MCP_CORE_PROGRESS_AFTER_MS, DANACO_CODE_MCP_CORE_PROGRESS_INTERVAL_MS. Dziennik: DANACO_CODE_MCP_CORE_LOG_NOTIFY_LEVEL (`log`, `logging/setLevel`).
"""
from __future__ import annotations

import contextlib
import threading
import time
from collections.abc import Callable, Iterator
from typing import Any

from danaco_core import mcp_guard

MESSAGE_MAX = 120
DEFAULT_AFTER_MS = 1000
DEFAULT_INTERVAL_MS = 1000
MIN_INTERVAL_MS = 100
TICKER_JOIN_S = 1.0

_local = threading.local()


def _settings(area: str) -> tuple[bool, float, float]:
    from danaco_core import mcp_core as core  # noqa: PLC0415 — mcp_core importuje ten moduł, więc import dopiero w chwili użycia

    enabled = core.setting(area, "PROGRESS", default=True, kind="bool") is True
    after_ms = max(0, int(core.setting(area, "PROGRESS_AFTER_MS", default=DEFAULT_AFTER_MS, kind="int")))
    interval_ms = int(core.setting(area, "PROGRESS_INTERVAL_MS", default=DEFAULT_INTERVAL_MS, kind="int"))
    if interval_ms < MIN_INTERVAL_MS:
        mcp_guard.audit({"event": "setting_clamped", "variable": "DANACO_CODE_MCP_CORE_PROGRESS_INTERVAL_MS", "minimum": MIN_INTERVAL_MS})
        interval_ms = MIN_INTERVAL_MS
    return enabled, after_ms / 1000, interval_ms / 1000


class CallContext:
    """Stan powiadomień jednego `tools/call`; ustawienia czytane raz, przy otwarciu (bez tokena nie są czytane)."""

    def __init__(self, token: str | int | float | None, send: Callable[[dict[str, Any]], None], request_id: Any = None,
                 area: str = "CORE") -> None:
        self.token, self.send, self.request_id = token, send, request_id
        self.started = time.monotonic()
        self.last_sent: float | None = None
        self.closed = False
        self.progress_count = 0
        self.lock = threading.Lock()  # Po zamknięciu wywołania nie wychodzi już żadne powiadomienie.
        self.enabled, self.after_s, self.interval_s = (False, 0.0, 0.0) if token is None else _settings(area)


# Poniżej leży obsługa anulowania wywołań (`notifications/cancelled`, MCP): jedno zdarzenie przypada na identyfikator żądania trwającego `tools/call`.
_CANCEL_LOCK = threading.Lock()
_CANCEL_EVENTS: dict[Any, threading.Event] = {}
_SUPPRESSED: set[Any] = set()
CANCEL_KEEP = 256


def register_call(request_id: Any) -> threading.Event | None:
    """Rejestruje trwające wywołanie (przed startem wątku), aby powiadomienie o anulowaniu mogło je znaleźć."""
    if request_id is None:
        return None
    with _CANCEL_LOCK:
        if len(_CANCEL_EVENTS) >= CANCEL_KEEP:
            _CANCEL_EVENTS.pop(next(iter(_CANCEL_EVENTS)))
        return _CANCEL_EVENTS.setdefault(request_id, threading.Event())


def cancel(request_id: Any) -> bool:
    """Oznacza wywołanie jako anulowane; odpowiedź na nie nie zostanie wysłana. Zwraca, czy wywołanie było zarejestrowane."""
    with _CANCEL_LOCK:
        event = _CANCEL_EVENTS.get(request_id)
        if event is None:
            return False
        event.set()
        _SUPPRESSED.add(request_id)
        return True


def unregister_call(request_id: Any) -> None:
    with _CANCEL_LOCK:
        _CANCEL_EVENTS.pop(request_id, None)
        _SUPPRESSED.discard(request_id)


def cancelled() -> bool:
    """Czy bieżące wywołanie (wątek) zostało anulowane przez klienta."""
    ctx = current()
    event = getattr(ctx, "cancel_event", None)
    return bool(event is not None and event.is_set())


def response_suppressed(request_id: Any) -> bool:
    with _CANCEL_LOCK:
        return request_id in _SUPPRESSED


def open_call(token: Any, send: Callable[[dict[str, Any]], None], request_id: Any = None, area: str = "CORE") -> CallContext:
    """Otwiera kontekst wywołania w bieżącym wątku; token inny niż napis albo liczba (także wartość logiczna) oznacza brak tokena."""
    if isinstance(token, bool) or not isinstance(token, (str, int, float)):
        token = None
    _local.ctx = CallContext(token, send, request_id, area)
    with _CANCEL_LOCK:
        _local.ctx.cancel_event = _CANCEL_EVENTS.get(request_id) if request_id is not None else None
    return _local.ctx


def close_call() -> None:
    ctx = getattr(_local, "ctx", None)
    if ctx is not None:
        with ctx.lock:
            ctx.closed = True
        unregister_call(ctx.request_id)
    _local.ctx = None


def current() -> CallContext | None:
    return getattr(_local, "ctx", None)


def response_started(request_id: Any) -> None:
    """Server woła tuż przed zapisem odpowiedzi na wywołanie: od tej chwili jego powiadomienia są wstrzymane."""
    ctx = current()
    if ctx is not None and ctx.request_id is not None and ctx.request_id == request_id:
        with ctx.lock:
            ctx.closed = True


def _emit(ctx: CallContext | None, value: float, total: float | None, message: str) -> bool:
    if ctx is None or ctx.token is None or not ctx.enabled or time.monotonic() - ctx.started < ctx.after_s:
        return False
    params: dict[str, Any] = {"progressToken": ctx.token, "progress": value}
    if total is not None:
        params["total"] = total
    text = mcp_guard.mask(message or "")[:MESSAGE_MAX]
    if text:
        params["message"] = text
    final = total is not None and value == total  # Wiadomość końcowa nie podlega odstępowi.
    with ctx.lock:
        if ctx.closed or (not final and ctx.last_sent is not None and time.monotonic() - ctx.last_sent < ctx.interval_s):
            return False
        try:
            ctx.send({"jsonrpc": "2.0", "method": "notifications/progress", "params": params})
        except Exception:  # noqa: BLE001 — zerwane wyjście nie przerywa narzędzia
            return False
        ctx.last_sent = time.monotonic()
        ctx.progress_count += 1
    return True


def progress(current: float, total: float | None = None, message: str = "") -> None:  # noqa: A002 — nazwa z kontraktu
    """Powiadomienie o postępie bieżącego wywołania; bez tokena, po odpowiedzi, przy PROGRESS=0, przed AFTER_MS i częściej niż co
    INTERVAL_MS (poza wiadomością końcową, `current == total`) nie robi nic."""
    _emit(getattr(_local, "ctx", None), current, total, message)


@contextlib.contextmanager
def ticker(message_fn: Callable[[], str], total: float | None = None, step_s: float | None = None) -> Iterator[None]:
    """Wątek-demon wysyła co INTERVAL_MS (albo `step_s`, gdy większy) `progress(sekundy od startu bloku, total, message_fn())`.

    `message_fn` działa w wątku tickera: ma być tanie i bezpieczne. Po wyjściu z bloku ticker jest zatrzymywany (join do 1 s)."""
    ctx = getattr(_local, "ctx", None)
    if ctx is None or ctx.token is None or not ctx.enabled:
        yield
        return
    stop = threading.Event()
    begin = time.monotonic()
    interval = max(step_s or 0.0, ctx.interval_s)

    def run() -> None:
        if stop.wait(max(0.0, ctx.after_s - (time.monotonic() - ctx.started))):
            return
        while not stop.is_set():
            elapsed = round(time.monotonic() - begin, 3)
            try:
                text = message_fn()
            except Exception:  # noqa: BLE001 — błąd opisu nie psuje narzędzia
                text = ""
            if stop.is_set():
                return
            _emit(ctx, elapsed, total if total is None or elapsed <= total else None, text)
            last = ctx.last_sent
            wait = interval if last is None else interval - (time.monotonic() - last)
            if stop.wait(max(0.02, wait)):
                return

    thread = threading.Thread(target=run, name="mcp-notify-ticker", daemon=True)
    thread.start()
    try:
        yield
    finally:
        stop.set()
        thread.join(TICKER_JOIN_S)


LEVELS = ("debug", "info", "notice", "warning", "error", "critical", "alert", "emergency")
LOG_DATA_MAX = 600
LOG_VARIABLE_CHOICES = ("off", "error", "warning", "notice", "info")
LOG_DEFAULT_LEVEL = "warning"

_log_state: dict[str, Any] = {"level": None, "send": None, "mask": None}


def attach(send: Callable[[dict[str, Any]], None], mask: Callable[[str], str]) -> None:
    """Server woła przy `initialize` (od tej chwili jest klient); `mask` wstrzykuje Server."""
    _log_state["send"], _log_state["mask"] = send, mask


def detach() -> None:
    """Server woła po zamknięciu wejścia: `log` nic już nie wysyła."""
    _log_state["send"] = None


def _core_setting(param: str, default: Any, kind: str = "str", choices: tuple[str, ...] | None = None) -> Any:
    from danaco_core import mcp_core as core  # noqa: PLC0415 — mcp_core importuje ten moduł, więc import dopiero w chwili użycia

    return core.setting("CORE", param, default=default, kind=kind, choices=choices)


def _variable_level() -> str:
    return str(_core_setting("LOG_NOTIFY_LEVEL", LOG_DEFAULT_LEVEL, choices=LOG_VARIABLE_CHOICES))


def channel_enabled() -> bool:
    return _variable_level() != "off"


def set_level(level: str) -> None:
    """Ustawia poziom z `logging/setLevel` (do końca procesu); przy `off` w zmiennej jest ignorowany."""
    if level in LEVELS and channel_enabled():
        _log_state["level"] = level


def effective_level() -> str | None:
    """Zwraca poziom z `logging/setLevel` albo ze zmiennej; None, gdy kanał jest wyłączony."""
    variable = _variable_level()
    return None if variable == "off" else (_log_state["level"] or variable)


def log(level: str, logger: str, text: str, detail: list[str] | None = None) -> None:
    """Wysyła `notifications/message` (`data` po `mask`, ≤ 600 znaków); bez klienta, przy `off` i poniżej poziomu nic nie robi."""
    send, mask = _log_state["send"], _log_state["mask"]
    if send is None or level not in LEVELS:
        return
    try:
        threshold = effective_level()
        if threshold is None or LEVELS.index(level) < LEVELS.index(threshold):
            return
        rows = [str(line) for line in (detail or [])][: max(0, int(_core_setting("ACTIVITY_VIEW_DETAIL_LINES", 3, kind="int")))]
        data = "\n".join([str(text), *rows])
        data = (mask(data) if mask is not None else data)[:LOG_DATA_MAX]
        send({"jsonrpc": "2.0", "method": "notifications/message", "params": {"level": level, "logger": logger, "data": data}})
    except Exception:  # noqa: BLE001 — dziennik jest dodatkiem: jego błąd nie zmienia przebiegu narzędzia
        return

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
