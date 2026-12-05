# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           packages/core/src/danaco_core/mcp_detach.py
# Responsibility:   Przeniesienie długiego wywołania narzędzia w tło (reguła 3 s dla wszystkich narzędzi serwera).
# Dependencies:     none
# Author:           Danaco Official
# Version:          1.0.0, 2026-12-05
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Przeniesienie długiego wywołania narzędzia w tło (reguła 3 s dla wszystkich narzędzi serwera).

`open` rejestruje trwające `tools/call` i uruchamia budzik. Gdy obsługa nie odpowie w `DANACO_CODE_MCP_CORE_DETACH_AFTER_S` sekund
(domyślnie 3), budzik zakłada zadanie w tle przez obsługę zarejestrowaną w `register` (program shell: zadanie `job-N` widoczne
w Jobs i Monitor) i od razu wysyła klientowi odpowiedź z numerem zadania. Obsługa narzędzia działa dalej w swoim wątku; jej
późniejszą odpowiedź `capture` kieruje do zadania zamiast do klienta. Narzędzia z `exempt` (własne oddawanie wyniku po 3 s)
budzika nie mają.
"""
from __future__ import annotations

import dataclasses
import threading
from collections.abc import Callable
from typing import Any, Protocol


class Handle(Protocol):
    """Protokół opisuje zadanie w tle założone dla przeniesionego wywołania."""

    job_id: str

    def finish(self, text: str, failed: bool) -> None: ...


Starter = Callable[[str, Any, Callable[[], None]], "Handle | None"]  # (narzędzie, id żądania, anulowanie) zwraca zadanie albo None.


@dataclasses.dataclass
class Slot:
    request_id: Any
    tool: str
    deliver: Callable[[str, Handle], None]
    cancel: Callable[[], None]
    state: str = "running"  # Pole zawiera stan: running, potem detached, potem done albo running, potem done.
    handle: Handle | None = None
    timer: threading.Timer | None = None


_LOCK = threading.Lock()
_SLOTS: dict[Any, Slot] = {}
_STARTER: list[Starter] = []
_EXEMPT: set[str] = set()


def register(starter: Starter | None, exempt: tuple[str, ...] | list[str] = ()) -> None:
    """Ustawia obsługę zakładania zadań w tle (None wyłącza przenoszenie) i dopisuje narzędzia wyłączone z budzika."""
    with _LOCK:
        _STARTER[:] = [starter] if starter is not None else []
        _EXEMPT.update(exempt)


def enabled_for(tool: str) -> bool:
    with _LOCK:
        return bool(_STARTER) and tool not in _EXEMPT


def open(request_id: Any, tool: str, delay_s: float, deliver: Callable[[str, Handle], None],  # noqa: A001 — para open/close
         cancel: Callable[[], None]) -> bool:
    """Rejestruje wywołanie i uruchamia budzik; False, gdy przenoszenie nie dotyczy wywołania (brak id, wyłączenie, zagnieżdżenie)."""
    if request_id is None or delay_s <= 0 or not enabled_for(tool):
        return False
    slot = Slot(request_id, tool, deliver, cancel)
    with _LOCK:
        if request_id in _SLOTS:
            return False
        _SLOTS[request_id] = slot
        slot.timer = threading.Timer(delay_s, _fire, args=(slot,))
        slot.timer.daemon = True
        slot.timer.start()
    return True


def _fire(slot: Slot) -> None:
    with _LOCK:
        if slot.state != "running" or not _STARTER:
            return
        starter = _STARTER[0]
        try:
            handle = starter(slot.tool, slot.request_id, slot.cancel)
        except Exception:  # noqa: BLE001 — błąd założenia zadania: wywołanie zostaje w pierwszym planie
            handle = None
        if handle is None:
            return
        slot.state, slot.handle = "detached", handle
    slot.deliver(slot.tool, handle)


def capture(request_id: Any, result: dict[str, Any] | None, error: dict[str, Any] | None) -> bool:
    """Odpowiedź obsługi: True, gdy wywołanie jest już w tle (odpowiedź trafia do zadania, klient jej nie dostaje)."""
    with _LOCK:
        slot = _SLOTS.get(request_id)
        if slot is None or slot.state == "done":
            return False
        detached = slot.state == "detached"
        slot.state = "done"
        if slot.timer is not None:
            slot.timer.cancel()
        handle = slot.handle
    if not detached or handle is None:
        return False
    text, failed = result_text(result, error)
    try:
        handle.finish(text, failed)
    except Exception:  # noqa: BLE001 — błąd zapisu wyniku zadania nie może przerwać wątku obsługi
        pass
    return True


def close(request_id: Any) -> None:
    """Koniec wywołania: usuwa wpis i zatrzymuje budzik (odpowiedź została już wysłana albo przechwycona)."""
    with _LOCK:
        slot = _SLOTS.pop(request_id, None)
        if slot is not None and slot.timer is not None:
            slot.timer.cancel()
        if slot is not None and slot.state == "running":
            slot.state = "done"


def result_text(result: dict[str, Any] | None, error: dict[str, Any] | None) -> tuple[str, bool]:
    """Zwraca tekst odpowiedzi narzędzia (bloki `text` i odnośniki) oraz znacznik błędu."""
    if error:
        return f"Błąd JSON-RPC {error.get('code', '')}: {error.get('message', '')}", True
    result = result or {}
    rows = []
    for block in result.get("content") or []:
        if not isinstance(block, dict):
            continue
        if block.get("type") == "text":
            rows.append(str(block.get("text", "")))
        elif block.get("type") == "resource_link":
            rows.append(f"[{block.get('name') or block.get('description') or 'odnośnik'}] {block.get('uri', '')}")
    return "\n".join(rows), bool(result.get("isError"))


def detached_notice(tool: str, job_id: str, delay_s: float) -> str:
    seconds = f"{delay_s:g}"
    return (f"BG {job_id} po {seconds}s\n{tool} działa dalej w tle jako zadanie {job_id}. Wynik zwraca Jobs (action status albo "
            f"output, job_id {job_id}), obserwację daje Monitor; Jobs action stop anuluje wywołanie.")

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
