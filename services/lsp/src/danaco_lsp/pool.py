# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/lsp/src/danaco_lsp/pool.py
# Responsibility:   Pula procesów serwerów języków.
# Dependencies:     none
# Author:           Danaco Official
# Version:          1.0.0, 2026-12-05
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Pula procesów serwerów języków: jeden proces na parę (język, korzeń projektu), wygaszanie po bezczynności, limit liczby procesów."""
from __future__ import annotations

import threading
import time

from danaco_core import mcp_environment, mcp_guard

from danaco_lsp import client, servers

IDLE_VARIABLE = "DANACO_CODE_MCP_LSP_IDLE_S"
MAX_VARIABLE = "DANACO_CODE_MCP_LSP_MAX_SERVERS"
DEFAULT_IDLE_S = 300
DEFAULT_MAX = 4
REAP_INTERVAL_S = 15.0


def idle_seconds() -> int:
    return max(1, mcp_environment.env_int(IDLE_VARIABLE, DEFAULT_IDLE_S))


def max_servers() -> int:
    return max(1, mcp_environment.env_int(MAX_VARIABLE, DEFAULT_MAX))


class Pool:
    """Klasa przechowuje pulę klientów LSP; dostęp serializuje blokada, a wygaszanie wykonuje wątek tła uruchamiany przy pierwszym użyciu."""

    def __init__(self, factory=client.LspClient) -> None:  # noqa: ANN001 — fabryka podmieniana w testach
        self._factory = factory
        self._clients: dict[tuple[str, str], client.LspClient] = {}
        self._lock = threading.RLock()
        self._stop = threading.Event()
        self._reaper: threading.Thread | None = None

    def acquire(self, language: str, root: str) -> client.LspClient:
        """Działający klient dla (język, korzeń); uruchamia serwer przy pierwszym użyciu lub po awarii."""
        command = servers.find_server(language)
        if command is None:
            raise client.LspError(f"Brak serwera języka dla {language} na hoście.", "not_found")
        key = (language, root)
        retired: list[client.LspClient] = []
        try:
            with self._lock:
                current = self._clients.get(key)
                if current is not None and current.alive:
                    current.last_used = time.monotonic()
                    return current
                if current is not None:
                    retired.append(self._clients.pop(key))
                retired += self._evict_for_capacity()
                fresh = self._factory(command, root)
                fresh.start()
                self._clients[key] = fresh
                mcp_guard.audit({"event": "lsp_start", "tool": "Lsp", "language": language, "server": fresh.name})
                self._ensure_reaper()
                return fresh
        finally:
            for old in retired:
                old.close()

    def _evict_for_capacity(self) -> list[client.LspClient]:
        """Wyjmuje z puli najdawniej używane serwery ponad limit; zamyka je wywołujący po zwolnieniu blokady puli."""
        evicted = []
        while len(self._clients) >= max_servers():
            oldest = min(self._clients, key=lambda item: self._clients[item].last_used)
            evicted.append(self._clients.pop(oldest))
        return evicted

    def reap(self, now: float | None = None) -> int:
        """Zamyka serwery bezczynne dłużej niż limit oraz martwe; zwraca liczbę zamkniętych."""
        moment = time.monotonic() if now is None else now
        expired = []
        with self._lock:
            for key in list(self._clients):
                current = self._clients[key]
                if not current.alive or moment - current.last_used > idle_seconds():
                    expired.append(self._clients.pop(key))
        for current in expired:
            current.close()
        return len(expired)

    def _ensure_reaper(self) -> None:
        if self._reaper is not None and self._reaper.is_alive():
            return
        self._stop.clear()
        self._reaper = threading.Thread(target=self._reap_loop, name="danaco-lsp-reaper", daemon=True)
        self._reaper.start()

    def _reap_loop(self) -> None:
        while not self._stop.wait(min(REAP_INTERVAL_S, max(0.05, idle_seconds() / 4))):
            self.reap()

    def active(self) -> list[tuple[str, str, str]]:
        with self._lock:
            return [(language, root, current.name) for (language, root), current in self._clients.items()]

    def shutdown(self) -> None:
        self._stop.set()
        with self._lock:
            clients, self._clients = list(self._clients.values()), {}
        for current in clients:
            current.close()
        reaper, self._reaper = self._reaper, None
        if reaper is not None and reaper is not threading.current_thread():
            reaper.join(timeout=2)


POOL = Pool()

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
