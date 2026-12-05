# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/lsp/src/danaco_lsp/client.py
# Responsibility:   Klient LSP po stdio.
# Dependencies:     none
# Author:           Danaco Official
# Version:          1.0.0, 2026-12-05
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Klient LSP po stdio: ramki Content-Length, żądania z oczekiwaniem, powiadomienia, diagnostyka i synchronizacja dokumentów."""
from __future__ import annotations

import json
import os
import pathlib
import queue
import signal
import subprocess
import threading
import time
from typing import Any, BinaryIO

from danaco_core import mcp_environment

from danaco_lsp import files, symbols

INITIALIZE_TIMEOUT_S = 40.0
REQUEST_TIMEOUT_S = 20.0
CLOSE_GRACE_S = 2.0
WRITE_QUEUE_LIMIT = 512
#: Słownik zawiera ustawienia bez wykonywania kodu projektu (skrypty budowania i makra proceduralne) według nazwy serwera.
SAFE_SETTINGS: dict[str, dict[str, Any]] = {
    "rust-analyzer": {"cargo": {"buildScripts": {"enable": False}}, "procMacro": {"enable": False}, "checkOnSave": False}}
CAPABILITIES: dict[str, Any] = {
    "textDocument": {
        "synchronization": {"didSave": False},
        "definition": {"linkSupport": True},
        "references": {},
        "hover": {"contentFormat": ["markdown", "plaintext"]},
        "documentSymbol": {"hierarchicalDocumentSymbolSupport": True},
        "publishDiagnostics": {},
        "diagnostic": {"dynamicRegistration": False},
    },
    "workspace": {"workspaceFolders": True, "symbol": {}, "configuration": True},
}


class LspError(Exception):
    """Wyjątek opisuje błąd klienta LSP: przekroczenie czasu, awaria procesu albo odpowiedź błędu serwera."""

    def __init__(self, message: str, code: str = "internal") -> None:
        super().__init__(message)
        self.code = code


def encode(message: dict[str, Any]) -> bytes:
    body = json.dumps(message, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    return f"Content-Length: {len(body)}\r\n\r\n".encode("ascii") + body


def read_message(stream: BinaryIO) -> dict[str, Any] | None:
    """Odczytuje jedną ramkę; None przy końcu strumienia."""
    length = 0
    while True:
        line = stream.readline()
        if not line:
            return None
        text = line.decode("ascii", "replace").strip()
        if not text:
            break
        name, _, value = text.partition(":")
        if name.lower() == "content-length" and value.strip().isdigit():
            length = int(value.strip())
    if length <= 0:
        return {}
    body = stream.read(length)
    if len(body) < length:
        return None
    try:
        message = json.loads(body.decode("utf-8", "replace"))
    except ValueError:
        return {}
    return message if isinstance(message, dict) else {}


def path_to_uri(path: str) -> str:
    return pathlib.Path(path).as_uri()


def uri_to_path(uri: str) -> str:
    from urllib.parse import unquote, urlsplit
    return unquote(urlsplit(uri).path) if uri.startswith("file:") else uri


def _kill_group(process: subprocess.Popen[bytes]) -> None:
    """Kończy grupę procesów serwera (SIGTERM, po `CLOSE_GRACE_S` SIGKILL), aby nie zostały procesy potomne (tsserver, cargo, makra)."""
    try:
        os.killpg(process.pid, signal.SIGTERM)
        process.wait(timeout=CLOSE_GRACE_S)
    except (ProcessLookupError, PermissionError, subprocess.TimeoutExpired):
        pass
    try:
        os.killpg(process.pid, signal.SIGKILL)
    except (ProcessLookupError, PermissionError):
        pass
    try:
        process.wait(timeout=CLOSE_GRACE_S)
    except subprocess.TimeoutExpired:
        pass


def configuration_value(section: str, name: str) -> Any:
    """Odpowiedź na `workspace/configuration` dla sekcji `serwer.a.b` z ustawień bezpiecznych serwera `name`; brak sekcji daje None."""
    settings = SAFE_SETTINGS.get(name)
    parts = (section or "").split(".")
    if settings is None or parts[0] != name:
        return None
    node: Any = settings
    for part in parts[1:]:
        if not isinstance(node, dict) or part not in node:
            return None
        node = node[part]
    return node


class LspClient:
    """Klasa prowadzi jeden proces serwera języka z pętlą odczytu w wątku tła."""

    def __init__(self, command: tuple[str, ...], root: str, name: str = "") -> None:
        self.command, self.root, self.name = command, root, name or os.path.basename(command[0])
        self.process: subprocess.Popen[bytes] | None = None
        self.capabilities: dict[str, Any] = {}
        self.last_used = time.monotonic()
        self._outbox: queue.Queue[bytes | None] = queue.Queue(maxsize=WRITE_QUEUE_LIMIT)
        self._threads: list[threading.Thread] = []
        self._write_failed = False
        self._state = threading.Condition()
        self._next_id = 0
        self._pending: dict[int, dict[str, Any]] = {}
        self._diagnostics: dict[str, list[dict[str, Any]]] = {}
        self._versions: dict[str, tuple[int, str]] = {}
        self._stderr: list[str] = []

    # Poniżej leży cykl życia klienta.
    @property
    def alive(self) -> bool:
        return self.process is not None and self.process.poll() is None

    def start(self, timeout: float = INITIALIZE_TIMEOUT_S) -> None:
        env = mcp_environment.command_environment()
        self.process = subprocess.Popen(list(self.command), cwd=self.root, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                        stderr=subprocess.PIPE, start_new_session=True, env=env)
        self._outbox = queue.Queue(maxsize=WRITE_QUEUE_LIMIT)
        self._threads = [threading.Thread(target=self._read_loop, name=f"lsp-read-{self.name}", daemon=True),
                         threading.Thread(target=self._drain_stderr, name=f"lsp-err-{self.name}", daemon=True),
                         threading.Thread(target=self._write_loop, args=(self.process, self._outbox), name=f"lsp-write-{self.name}", daemon=True)]
        for thread in self._threads:
            thread.start()
        params = {"processId": os.getpid(), "rootUri": path_to_uri(self.root), "rootPath": self.root, "capabilities": CAPABILITIES,
                  "workspaceFolders": [{"uri": path_to_uri(self.root), "name": os.path.basename(self.root) or "root"}],
                  "clientInfo": {"name": "danaco-lsp", "version": "1.0.0"}}
        if self.name in SAFE_SETTINGS:
            params["initializationOptions"] = SAFE_SETTINGS[self.name]
        try:
            result = self.request("initialize", params, timeout)
        except LspError:
            self.close()
            raise
        self.capabilities = (result or {}).get("capabilities", {}) if isinstance(result, dict) else {}
        self.notify("initialized", {})

    def close(self) -> None:
        """Zamyka serwer: shutdown i exit, potem zakończenie całej grupy procesów (serwer i potomkowie), dołączenie wątków, zamknięcie strumieni."""
        process, self.process = self.process, None
        if process is None:
            return
        if process.poll() is None:
            try:
                self._send({"jsonrpc": "2.0", "id": self._take_id(), "method": "shutdown"}, process)
                self._send({"jsonrpc": "2.0", "method": "exit"}, process)
                process.wait(timeout=CLOSE_GRACE_S)
            except (LspError, OSError, subprocess.TimeoutExpired, ValueError):
                pass
        _kill_group(process)
        try:
            self._outbox.put_nowait(None)
        except queue.Full:
            pass
        for thread in self._threads:
            thread.join(timeout=1)
        if not any(thread.is_alive() for thread in self._threads):
            for stream in (process.stdin, process.stdout, process.stderr):
                try:
                    if stream:
                        stream.close()
                except OSError:
                    continue
        with self._state:
            self._state.notify_all()

    # Poniżej leży transport.
    def _take_id(self) -> int:
        with self._state:
            self._next_id += 1
            return self._next_id

    def _send(self, message: dict[str, Any], process: subprocess.Popen[bytes] | None = None) -> None:
        """Kolejkuje ramkę do wątku zapisu; zapis do serwera, który nie czyta, nie blokuje wywołującego ani wątku odczytu."""
        target = process or self.process
        if target is None or target.stdin is None or target.stdin.closed or self._write_failed:
            raise LspError("Serwer języka nie działa.", "not_found")
        try:
            self._outbox.put_nowait(encode(message))
        except queue.Full:
            raise LspError("Serwer języka nie odbiera danych (kolejka zapisu jest pełna).", "timeout") from None

    def _write_loop(self, process: subprocess.Popen[bytes], outbox: queue.Queue[bytes | None]) -> None:
        while True:
            data = outbox.get()
            if data is None or process.stdin is None:
                return
            try:
                process.stdin.write(data)
                process.stdin.flush()
            except (OSError, ValueError):
                self._write_failed = True
                return

    def _read_loop(self) -> None:
        process = self.process
        while process is not None and process.stdout is not None:
            try:
                message = read_message(process.stdout)
            except (OSError, ValueError):
                message = None
            if message is None:
                break
            self._dispatch(message)
        with self._state:
            self._state.notify_all()

    def _drain_stderr(self) -> None:
        process = self.process
        while process is not None and process.stderr is not None:
            try:
                line = process.stderr.readline()
            except (OSError, ValueError):
                return
            if not line:
                return
            self._stderr = [*self._stderr[-19:], line.decode("utf-8", "replace").rstrip()]

    def _dispatch(self, message: dict[str, Any]) -> None:
        method, ident = message.get("method"), message.get("id")
        if method is None and ident is not None:
            with self._state:
                slot = self._pending.get(ident)
                if slot is not None:
                    slot.update(message=message, done=True)
                self._state.notify_all()
        elif method == "textDocument/publishDiagnostics":
            params = message.get("params") or {}
            with self._state:
                self._diagnostics[params.get("uri", "")] = params.get("diagnostics", [])
                self._state.notify_all()
        elif method is not None and ident is not None:
            self._answer_server_request(method, ident, message.get("params") or {})

    def _answer_server_request(self, method: str, ident: Any, params: dict[str, Any]) -> None:
        result: Any = None
        if method == "workspace/configuration":
            result = [configuration_value(str(item.get("section", "")) if isinstance(item, dict) else "", self.name)
                      for item in params.get("items", [])]
        elif method == "workspace/workspaceFolders":
            result = [{"uri": path_to_uri(self.root), "name": os.path.basename(self.root) or "root"}]
        try:
            self._send({"jsonrpc": "2.0", "id": ident, "result": result})
        except LspError:
            return

    # Poniżej leżą żądania.
    def notify(self, method: str, params: dict[str, Any]) -> None:
        self._send({"jsonrpc": "2.0", "method": method, "params": params})

    def request(self, method: str, params: dict[str, Any] | None, timeout: float = REQUEST_TIMEOUT_S) -> Any:
        ident = self._take_id()
        slot: dict[str, Any] = {"done": False}
        with self._state:
            self._pending[ident] = slot
        try:
            self._send({"jsonrpc": "2.0", "id": ident, "method": method, "params": params})
            deadline = time.monotonic() + timeout
            with self._state:
                while not slot["done"]:
                    remaining = deadline - time.monotonic()
                    if remaining <= 0:
                        raise LspError(f"Serwer języka nie odpowiedział na {method} w {timeout:g} s.", "timeout")
                    if not self.alive and not slot["done"]:
                        raise LspError("Serwer języka zakończył pracę: " + (" | ".join(self._stderr[-3:]) or "brak komunikatu") + ".", "not_found")
                    self._state.wait(min(remaining, 0.5))
        finally:
            with self._state:
                self._pending.pop(ident, None)
        self.last_used = time.monotonic()
        reply = slot["message"]
        if "error" in reply:
            raise LspError(str(reply["error"].get("message", "błąd serwera języka")), "invalid_argument")
        return reply.get("result")

    # Poniżej leżą dokumenty i diagnostyka.
    def sync_document(self, path: str, language_id: str) -> str:
        """Otwiera dokument albo wysyła pełną zmianę, gdy treść na dysku się zmieniła; zwraca URI."""
        uri = path_to_uri(path)
        text = files.read_text(path, symbols.MAX_FILE_BYTES)
        if text is None:
            raise LspError(f"Plik jest nieczytelny, nie jest zwykłym plikiem albo przekracza {symbols.MAX_FILE_BYTES} bajtów.", "too_large")
        known = self._versions.get(uri)
        if known is None:
            self._versions[uri] = (1, text)
            self.notify("textDocument/didOpen", {"textDocument": {"uri": uri, "languageId": language_id, "version": 1, "text": text}})
        elif known[1] != text:
            version = known[0] + 1
            self._versions[uri] = (version, text)
            with self._state:
                self._diagnostics.pop(uri, None)
            self.notify("textDocument/didChange", {"textDocument": {"uri": uri, "version": version},
                                                   "contentChanges": [{"text": text}]})
        return uri

    def diagnostics(self, uri: str, timeout: float) -> list[dict[str, Any]]:
        """Diagnostyka dokumentu: z powiadomienia `publishDiagnostics` (czeka do `timeout`) albo z żądania `textDocument/diagnostic`."""
        if self.capabilities.get("diagnosticProvider"):
            try:
                report = self.request("textDocument/diagnostic", {"textDocument": {"uri": uri}}, timeout)
                if isinstance(report, dict) and isinstance(report.get("items"), list):
                    return report["items"]
            except LspError:
                pass
        deadline = time.monotonic() + timeout
        with self._state:
            while uri not in self._diagnostics:
                remaining = deadline - time.monotonic()
                if remaining <= 0 or not self.alive:
                    break
                self._state.wait(min(remaining, 0.5))
            return list(self._diagnostics.get(uri, []))

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
