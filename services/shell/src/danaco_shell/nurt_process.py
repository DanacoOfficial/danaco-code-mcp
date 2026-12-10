# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           danaco_shell.nurt_process
# Responsibility:   Persistent nurt serve --stdio process of the Nurt tool: start, concurrent requests, cancellation and stop.
# Dependencies:     json, os, queue, subprocess, tempfile, threading, time; danaco_core (config, mcp_notify); the nurt program.
# Author:           Danaco Official
# Version:          see the release version of danaco-code-mcp
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Trwały proces `nurt serve --stdio` narzędzia Nurt (protokół nurt-rpc/1).

Odpowiedzi czyta osobny wątek, a każde żądanie czeka na własną odpowiedź. Anulowanie wywołania i przekroczenie czasu wysyłają do
Nurt żądanie `cancel`; proces jest zatrzymywany dopiero wtedy, gdy nie odpowie także na nie.
"""
from __future__ import annotations

import json
import os
import queue
import subprocess
import tempfile
import threading
import time
from typing import Any

from danaco_core import config, mcp_notify

PROTOCOL = "nurt-rpc/1"
START_TIMEOUT_S = 20.0
CANCEL_GRACE_S = 10.0
POLL_S = 0.25


class NurtUnavailable(Exception):
    """Proces `nurt serve` nie wystartował albo przestał odpowiadać."""


def log_path() -> str:
    """Funkcja zwraca plik w katalogu tymczasowym konta, do którego proces nurt serve zapisuje wyjście błędów."""
    directory = os.path.join(config.raw("TMPDIR") or tempfile.gettempdir(), "danaco-tools", "nurt")
    os.makedirs(directory, exist_ok=True)
    return os.path.join(directory, f"serve-{os.getpid()}.log")


class NurtCancelled(Exception):
    """Klient anulował wywołanie, a Nurt potwierdził przerwanie programu albo nie zdążył odpowiedzieć."""


class NurtServer:
    """Trwały proces `nurt serve --stdio` z odczytem odpowiedzi w osobnym wątku i współbieżnymi żądaniami.

    Każde wywołanie narzędzia czeka tylko na własną odpowiedź, więc wolny program nie blokuje odczytu, pomocy ani innych programów.
    Anulowanie wywołania przez klienta (`notifications/cancelled`, zatrzymanie zadania job-N) i przekroczenie czasu wysyłają do
    Nurt żądanie `cancel`; proces jest zatrzymywany dopiero wtedy, gdy nie odpowie także na nie.
    """

    def __init__(self, binary: str, run_wait_s: int = 0) -> None:
        """Konstruktor zapamiętuje ścieżkę programu nurt i czas pierwszego planu etapu `run` (0 zostawia wartość Nurt).

        Proces startuje dopiero przy pierwszym wywołaniu `call`.
        """
        self.binary = binary
        self.run_wait_s = run_wait_s
        self.process: subprocess.Popen[str] | None = None
        self.replies: dict[str, queue.Queue[dict[str, Any]]] = {}
        self.replies_lock = threading.Lock()
        self.start_lock = threading.Lock()
        self.send_lock = threading.Lock()
        self.next_id = 0
        self.info: dict[str, Any] = {}

    def alive(self) -> bool:
        """Funkcja zwraca prawdę, gdy proces nurt serve działa."""
        return self.process is not None and self.process.poll() is None

    def start(self) -> None:
        """Funkcja uruchamia proces nurt serve, wątek odczytu i wymianę `initialize`; brak odpowiedzi daje `NurtUnavailable`."""
        environment = dict(config.environment(), NO_COLOR="1")
        if self.run_wait_s > 0:
            environment["NURT_RUN_WAIT"] = f"{self.run_wait_s}s"
        runtime = f"/run/user/{os.getuid()}"
        if not environment.get("XDG_RUNTIME_DIR") and os.path.isdir(runtime):
            environment["XDG_RUNTIME_DIR"] = runtime  # Bez tej zmiennej nurt nie widzi działającej usługi konta (nurt service).
        stderr = open(log_path(), "a", encoding="utf-8")  # noqa: SIM115 - plik przechodzi na własność procesu potomnego
        try:
            self.process = subprocess.Popen([self.binary, "serve", "--stdio"], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                            stderr=stderr, text=True, encoding="utf-8", bufsize=1, env=environment,
                                            start_new_session=True)
        finally:
            stderr.close()
        threading.Thread(target=self.read_loop, args=(self.process,), name="nurt-serve-reader", daemon=True).start()
        self.info = self.exchange("initialize", {"protocol": PROTOCOL, "client": {"name": "danaco-shell", "version": "1"}},
                                  START_TIMEOUT_S)

    def read_loop(self, process: subprocess.Popen[str]) -> None:
        """Funkcja wątku odczytu przekazuje każdą odpowiedź do kolejki żądania o tym samym identyfikatorze; zdarzenia są pomijane."""
        assert process.stdout is not None
        for line in process.stdout:
            try:
                message = json.loads(line)
            except ValueError:
                continue
            key = message.get("id")
            if key is None:
                continue  # Zdarzenia nurt/event nie trafiają do wyniku.
            with self.replies_lock:
                box = self.replies.get(str(key))
            if box is not None:
                box.put(message)

    def send(self, message: dict[str, Any]) -> None:
        """Funkcja zapisuje jeden komunikat JSON w wierszu wejścia procesu; błąd potoku przechodzi do wywołującego."""
        with self.send_lock:
            assert self.process is not None and self.process.stdin is not None
            self.process.stdin.write(json.dumps(message, ensure_ascii=False) + "\n")
            self.process.stdin.flush()

    def wait_reply(self, box: queue.Queue[dict[str, Any]], wait_s: float, watch_cancel: bool) -> dict[str, Any] | None:
        """Funkcja czeka na odpowiedź do `wait_s`; przy `watch_cancel` kończy wcześniej, gdy klient anulował wywołanie (wynik None)."""
        deadline = time.monotonic() + wait_s
        while True:
            left = deadline - time.monotonic()
            if left <= 0:
                return None
            try:
                return box.get(timeout=min(left, POLL_S))
            except queue.Empty:
                if watch_cancel and mcp_notify.cancelled():
                    return None

    def exchange(self, method: str, params: dict[str, Any] | None, wait_s: float, watch_cancel: bool = False) -> dict[str, Any]:
        """Funkcja wysyła jedno żądanie i czeka na odpowiedź; po czasie albo po anulowaniu wysyła `cancel` i czeka jeszcze CANCEL_GRACE_S."""
        with self.replies_lock:
            self.next_id += 1
            key = str(self.next_id)
            box: queue.Queue[dict[str, Any]] = queue.Queue()
            self.replies[key] = box
        try:
            message: dict[str, Any] = {"jsonrpc": "2.0", "id": key, "method": method}
            if params is not None:
                message["params"] = params
            try:
                self.send(message)
            except (BrokenPipeError, OSError) as error:
                raise NurtUnavailable(f"proces nurt serve nie przyjmuje żądań: {error}") from None
            reply = self.wait_reply(box, wait_s, watch_cancel)
            if reply is not None:
                return reply
            cancelled = watch_cancel and mcp_notify.cancelled()
            try:
                self.send({"jsonrpc": "2.0", "id": f"{key}-cancel", "method": "cancel", "params": {"request_id": key}})
            except (BrokenPipeError, OSError):
                pass
            reply = self.wait_reply(box, CANCEL_GRACE_S, False)
            if reply is None:
                self.stop()
                if cancelled:
                    raise NurtCancelled("Nurt nie przerwał programu po anulowaniu; proces nurt serve zatrzymany")
                raise NurtUnavailable(f"nurt serve nie odpowiedział w {wait_s + CANCEL_GRACE_S:.0f} s; proces zatrzymany")
            if cancelled:
                raise NurtCancelled("program przerwany po anulowaniu wywołania")
            return reply
        finally:
            with self.replies_lock:
                self.replies.pop(key, None)

    def call(self, method: str, params: dict[str, Any], wait_s: float) -> dict[str, Any]:
        """Funkcja wysyła żądanie bez czekania na inne wywołania; martwy proces jest uruchamiany ponownie przed wysłaniem."""
        with self.start_lock:
            if not self.alive():
                self.start()
        return self.exchange(method, params, wait_s, watch_cancel=True)

    def stop(self) -> None:
        """Funkcja zatrzymuje proces nurt serve sygnałem KILL i czeka na jego koniec najwyżej 5 s."""
        process, self.process = self.process, None
        if process is None or process.poll() is not None:
            return
        try:
            process.kill()
            process.wait(timeout=5)
        except (OSError, subprocess.TimeoutExpired):
            pass


# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
