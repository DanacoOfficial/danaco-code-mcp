# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/remote/src/danaco_remote/http_app.py
# Responsibility:   Warstwa HTTP usługi zdalnej.
# Dependencies:     none
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Warstwa HTTP usługi zdalnej: punkt MCP Streamable HTTP i punkt przekazywania plików za bramą danaco-code.

Brama przekazuje do usługi żądania `/v1/code/mcp` i `/v1/code/files/*` z nagłówkiem tożsamości użytkownika i kluczem usługi.
Usługa przyjmuje także adres `/v1/code/mcp/files/*`, bo klient w Code CLI buduje adres przekazywania plików z adresu MCP, oraz
adresy bez przedrostka `/v1/code`. Wszystkie punkty, poza `/healthz`, wymagają poprawnego klucza usługi. Dziennik żądań zawiera
metodę, rodzaj punktu, kod odpowiedzi i skrót użytkownika, a nie ścieżki plików, treści ani wyniki.
"""
from __future__ import annotations

import json
import logging
import os
import re
import threading
import time
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

from danaco_remote import safefs
from danaco_remote.auth import AuthFailure
from danaco_remote.service import Service
from danaco_remote.tool_types import Identity
from danaco_remote.transfers import CHUNK, TransferError

LOGGER = logging.getLogger("danaco_remote")
FILES_PATTERN = re.compile(r"^/transfers(?:/([^/]+)(?:/(input|results)(?:/(.*))?)?)?$")
PREFIX = "/v1/code"
CHUNK_SIZE_LINE = re.compile(rb"^[0-9A-Fa-f]{1,16}$")


def route_of(raw_path: str) -> tuple[str, str] | None:
    """Rozpoznaje rodzaj punktu (`mcp`, `files`, `health`) i zwraca go z resztą ścieżki albo None dla nieznanego adresu."""
    path = urllib.parse.urlsplit(raw_path).path
    if path == PREFIX or path.startswith(PREFIX + "/"):
        path = path[len(PREFIX):] or "/"
    if path == "/healthz":
        return "health", ""
    if path in ("/mcp", "/mcp/"):
        return "mcp", ""
    for base in ("/mcp/files", "/files"):
        if path == base or path.startswith(base + "/"):
            return "files", path[len(base):] or "/"
    return None


class LengthBody:
    """Klasa czyta treść żądania o znanej długości."""

    def __init__(self, stream: Any, length: int) -> None:
        self.stream = stream
        self.remaining = length

    def read(self, size: int) -> bytes:
        """Zwraca najwyżej `size` bajtów pozostałej treści; krótsza treść niż deklarowana kończy się pustym wynikiem."""
        if self.remaining <= 0:
            return b""
        data = self.stream.read(min(size, self.remaining))
        self.remaining -= len(data)
        if not data:
            self.remaining = 0
        return data


class ChunkedBody:
    """Klasa czyta treść żądania kodowaną fragmentami (`Transfer-Encoding: chunked`)."""

    def __init__(self, stream: Any) -> None:
        self.stream = stream
        self.remaining = 0
        self.done = False

    def read(self, size: int) -> bytes:
        """Zwraca najwyżej `size` bajtów treści; pusty wynik oznacza koniec treści."""
        if self.done:
            return b""
        if self.remaining == 0:
            line = self.stream.readline(1024).split(b";", 1)[0].strip()
            if not CHUNK_SIZE_LINE.match(line):
                self.done = True
                raise TransferError(400, "Niepoprawny rozmiar fragmentu treści (Transfer-Encoding: chunked).")
            self.remaining = int(line, 16)
            if self.remaining == 0:
                while self.stream.readline(1024) not in (b"\r\n", b"\n", b""):
                    pass
                self.done = True
                return b""
        data = self.stream.read(min(size, self.remaining))
        if not data:
            self.done = True
            raise TransferError(400, "Treść żądania jest niepełna: połączenie zakończyło się w trakcie fragmentu.")
        self.remaining -= len(data)
        if self.remaining == 0:
            self.stream.readline(8)
        return data


class BoundedThreadingHTTPServer(ThreadingHTTPServer):
    """Klasa obsługuje żądania w wątkach, ale najwyżej `max_workers` naraz; kolejne połączenia czekają w kolejce gniazda nasłuchu."""

    def __init__(self, address: tuple[str, int], handler: type, max_workers: int) -> None:
        super().__init__(address, handler)
        self.workers = threading.BoundedSemaphore(max_workers)

    def process_request(self, request: Any, client_address: Any) -> None:
        """Czeka na wolne miejsce w puli wątków i dopiero wtedy uruchamia wątek żądania."""
        self.workers.acquire()
        try:
            super().process_request(request, client_address)
        except BaseException:
            self.workers.release()
            raise

    def process_request_thread(self, request: Any, client_address: Any) -> None:
        """Obsługuje żądanie i zwalnia miejsce w puli wątków."""
        try:
            super().process_request_thread(request, client_address)
        finally:
            self.workers.release()


class RequestHandler(BaseHTTPRequestHandler):
    """Klasa obsługuje żądania HTTP usługi zdalnej i kieruje je do punktu MCP albo przekazywania plików."""

    service: Service
    protocol_version = "HTTP/1.1"
    server_version = "DanacoCodeMcp"
    sys_version = ""

    def log_message(self, format: str, *args: Any) -> None:  # noqa: A002 — podpis wymuszony przez klasę bazową
        """Wycisza dziennik klasy bazowej, ponieważ usługa zapisuje własny dziennik bez ścieżek plików."""

    def do_GET(self) -> None:
        """Obsługuje żądanie GET."""
        self._dispatch("GET")

    def do_POST(self) -> None:
        """Obsługuje żądanie POST."""
        self._dispatch("POST")

    def do_PUT(self) -> None:
        """Obsługuje żądanie PUT."""
        self._dispatch("PUT")

    def do_DELETE(self) -> None:
        """Obsługuje żądanie DELETE."""
        self._dispatch("DELETE")

    def _dispatch(self, method: str) -> None:
        began = time.monotonic()
        self._status, self._label, self._user = 0, "other", "-"
        try:
            self._route(method)
        except AuthFailure as failure:
            self._send_json(failure.status, {"error": "unauthorized" if failure.status == 401 else "rejected", "message": failure.message})
        except TransferError as failure:
            self._send_json(failure.status, {"error": "transfer", "message": failure.message})
        except safefs.PathRejected as failure:
            self._send_json(400, {"error": "path", "message": str(failure)})
        except (BrokenPipeError, ConnectionResetError):
            self.close_connection = True
        except Exception:  # noqa: BLE001 — granica żądania: błąd wewnętrzny nie ujawnia szczegółów wyjątku klientowi
            LOGGER.exception("http błąd wewnętrzny label=%s", self._label)
            self._send_json(500, {"error": "internal", "message": "Błąd wewnętrzny usługi."})
        LOGGER.info("http method=%s label=%s status=%s user=%s elapsed_ms=%d", method, self._label, self._status, self._user,
                    int((time.monotonic() - began) * 1000))

    def _route(self, method: str) -> None:
        route = route_of(self.path)
        if route is None:
            self._label = "unknown"
            self._send_json(404, {"error": "not_found", "message": "Nieznany adres."})
            return
        kind, rest = route
        self._label = kind
        if kind == "health":
            self._send_json(200, {"status": "ok"})
            return
        identity = self.service.authenticator.authenticate(self.headers)
        self._user = identity.key
        if kind == "mcp":
            if method != "POST":
                self._send_json(405, {"error": "method", "message": "Punkt MCP przyjmuje wyłącznie żądania POST."}, {"Allow": "POST"})
                return
            self._mcp(identity)
            return
        self._files(method, rest, identity)

    def _body(self) -> LengthBody | ChunkedBody:
        if "chunked" in (self.headers.get("Transfer-Encoding") or "").lower():
            return ChunkedBody(self.rfile)
        raw = self.headers.get("Content-Length")
        try:
            length = int(raw) if raw is not None else 0
        except ValueError as error:
            raise TransferError(400, "Niepoprawny nagłówek Content-Length.") from error
        if length < 0:
            raise TransferError(400, "Niepoprawny nagłówek Content-Length.")
        return LengthBody(self.rfile, length)

    def _declared_length(self) -> int | None:
        if "chunked" in (self.headers.get("Transfer-Encoding") or "").lower():
            return None
        raw = self.headers.get("Content-Length")
        return int(raw) if raw is not None and raw.isdigit() else (0 if raw is None else None)

    def _read_limited(self, limit: int) -> bytes:
        body = self._body()
        chunks: list[bytes] = []
        total = 0
        while True:
            data = body.read(CHUNK)
            if not data:
                return b"".join(chunks)
            total += len(data)
            if total > limit:
                raise TransferError(413, "Treść żądania przekracza limit.")
            chunks.append(data)

    def _mcp(self, identity: Identity) -> None:
        raw = self._read_limited(self.service.settings.max_request_bytes)
        try:
            payload = json.loads(raw)
        except ValueError:
            self._send_json(400, {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "Niepoprawny JSON."}})
            return
        status, reply = self.service.endpoint.handle_payload(identity, payload)
        if reply is None:
            self._send_empty(status)
        else:
            self._send_json(status, reply)

    def _files(self, method: str, rest: str, identity: Identity) -> None:
        match = FILES_PATTERN.match(rest)
        if match is None:
            self._label = "files:unknown"
            self._send_json(404, {"error": "not_found", "message": "Nieznany adres."})
            return
        transfer_id, area, tail = match.groups()
        store, ledger = self.service.store, self.service.ledger
        if transfer_id is None:
            self._label = "files:create"
            if method != "POST":
                self._send_json(405, {"error": "method", "message": "Dozwolone jest wyłącznie POST."}, {"Allow": "POST"})
                return
            self._read_limited(65536)
            transfer = store.create(identity.user)
            self._send_json(201, {"id": transfer.transfer_id, "inputDir": transfer.virtual_input, "resultsDir": transfer.virtual_results,
                                  "input_dir": transfer.virtual_input, "results_dir": transfer.virtual_results})
            return
        if area is None:
            self._label = "files:close"
            if method != "DELETE":
                self._send_json(405, {"error": "method", "message": "Dozwolone jest wyłącznie DELETE."}, {"Allow": "DELETE"})
                return
            store.delete(identity.user, transfer_id)
            self._send_empty(204)
            return
        transfer = store.get(identity.user, transfer_id)
        if area == "input":
            self._label = "files:input"
            if method != "PUT":
                self._send_json(405, {"error": "method", "message": "Dozwolone jest wyłącznie PUT."}, {"Allow": "PUT"})
                return
            self._put_input(identity, transfer, tail or "")
            return
        self._label = "files:results"
        if method != "GET":
            self._send_json(405, {"error": "method", "message": "Dozwolone jest wyłącznie GET."}, {"Allow": "GET"})
            return
        if not tail:
            self._send_json(200, {"files": [{"path": path, "size": size} for path, size in store.list_results(transfer)]})
            return
        parts, _ = safefs.parse_url_path(tail)
        descriptor, size = store.open_result(transfer, parts)
        self._send_file(descriptor, size)
        ledger.add(identity.user, download_bytes=size)

    def _put_input(self, identity: Identity, transfer: Any, tail: str) -> None:
        if not tail.strip("/"):
            raise TransferError(400, "Brak ścieżki pliku.")
        parts, directory = safefs.parse_url_path(tail, allow_trailing_slash=True)
        store = self.service.store
        if directory:
            self._read_limited(1)
            store.put_directory(transfer, parts)
        else:
            written = store.put_file(transfer, parts, self._body(), self._declared_length())
            self.service.ledger.add(identity.user, upload_bytes=written)
        self._send_empty(204)

    def _send_headers(self, status: int, length: int, content_type: str, extra: dict[str, str] | None = None) -> None:
        self._status = status
        if status >= 400:
            self.close_connection = True
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(length))
        self.send_header("Cache-Control", "no-store")
        if self.close_connection:
            self.send_header("Connection", "close")
        for name, value in (extra or {}).items():
            self.send_header(name, value)
        self.end_headers()

    def _send_json(self, status: int, payload: Any, extra: dict[str, str] | None = None) -> None:
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self._send_headers(status, len(data), "application/json; charset=utf-8", extra)
        self.wfile.write(data)

    def _send_empty(self, status: int) -> None:
        self._send_headers(status, 0, "application/json; charset=utf-8")

    def _send_file(self, descriptor: int, size: int) -> None:
        try:
            self._send_headers(200, size, "application/octet-stream")
            sent = 0
            while sent < size:
                chunk = os.read(descriptor, min(CHUNK, size - sent))
                if not chunk:
                    self.close_connection = True
                    break
                self.wfile.write(chunk)
                sent += len(chunk)
        finally:
            os.close(descriptor)


def make_server(service: Service) -> ThreadingHTTPServer:
    """Tworzy serwer HTTP nasłuchujący na adresie i porcie z konfiguracji; port zero wybiera wolny port.

    Bezczynne połączenie jest zamykane po `socket_timeout_s` sekundach, a liczbę równoczesnych wątków żądań ogranicza `max_workers`."""
    handler = type("BoundRequestHandler", (RequestHandler,), {"service": service, "timeout": service.settings.socket_timeout_s})
    server = BoundedThreadingHTTPServer((service.settings.listen_host, service.settings.listen_port), handler, service.settings.max_workers)
    server.daemon_threads = True
    server.request_queue_size = 64
    return server

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
