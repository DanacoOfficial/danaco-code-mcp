# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/remote/src/danaco_remote/mcp.py
# Responsibility:   Protokół MCP Streamable HTTP po stronie usługi zdalnej.
# Dependencies:     none
# Author:           Danaco Official
# Version:          1.0.0, 2026-12-05
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Protokół MCP Streamable HTTP po stronie usługi zdalnej: obsługa komunikatów JSON-RPC bez sesji serwera.

Usługa odpowiada na każde żądanie POST pojedynczą odpowiedzią `application/json`, nie wydaje identyfikatora sesji i nie otwiera
strumienia zdarzeń serwera, co specyfikacja dopuszcza. Obsługiwane metody to `initialize`, `ping`, `tools/list` i `tools/call`;
zasoby, prompty i pozostałe metody są odrzucane kodem `-32601`.
"""
from __future__ import annotations

from typing import Any

from danaco_remote import VERSION
from danaco_remote.tool_types import Identity
from danaco_remote.tools import ToolRegistry

SUPPORTED_VERSIONS = ("2025-06-18", "2025-03-26", "2024-11-05")
SERVER_NAME = "Danaco"


def _error(message_id: Any, code: int, text: str) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": message_id, "error": {"code": code, "message": text}}


class McpEndpoint:
    """Klasa obsługuje komunikaty JSON-RPC protokołu MCP w imieniu użytkownika wskazanego tożsamością."""

    def __init__(self, registry: ToolRegistry) -> None:
        self.registry = registry

    def handle(self, identity: Identity, message: Any) -> dict[str, Any] | None:
        """Obsługuje jeden komunikat i zwraca odpowiedź albo None dla powiadomienia, które odpowiedzi nie ma."""
        if not isinstance(message, dict) or message.get("jsonrpc") != "2.0":
            return _error(None, -32600, "Komunikat JSON-RPC musi być obiektem z polem jsonrpc równym 2.0.")
        method, message_id = message.get("method"), message.get("id")
        if not isinstance(method, str):
            return None if "method" not in message and "id" in message else _error(message_id, -32600, "Brak metody.")
        if "id" not in message:
            return None
        params = message.get("params") or {}
        if not isinstance(params, dict):
            return _error(message_id, -32602, "Pole params musi być obiektem.")
        if method == "initialize":
            requested = params.get("protocolVersion")
            version = requested if requested in SUPPORTED_VERSIONS else SUPPORTED_VERSIONS[0]
            return {"jsonrpc": "2.0", "id": message_id,
                    "result": {"protocolVersion": version, "capabilities": {"tools": {"listChanged": False}},
                               "serverInfo": {"name": SERVER_NAME, "version": VERSION}, "instructions": self.registry.instructions()}}
        if method == "ping":
            return {"jsonrpc": "2.0", "id": message_id, "result": {}}
        if method == "tools/list":
            return {"jsonrpc": "2.0", "id": message_id, "result": {"tools": [tool.listing() for tool in self.registry.tools().values()]}}
        if method == "tools/call":
            name = params.get("name")
            if not isinstance(name, str):
                return _error(message_id, -32602, "Pole name musi być nazwą narzędzia.")
            try:
                result = self.registry.call(identity, name, params.get("arguments"))
            except KeyError:
                return _error(message_id, -32602, f"Nieznane narzędzie: {name}.")
            return {"jsonrpc": "2.0", "id": message_id, "result": result}
        return _error(message_id, -32601, f"Nieobsługiwana metoda: {method}")

    def handle_payload(self, identity: Identity, payload: Any) -> tuple[int, Any]:
        """Obsługuje treść żądania (komunikat albo tablicę) i zwraca kod HTTP oraz treść odpowiedzi (None dla kodu 202)."""
        if isinstance(payload, list):
            if not payload:
                return 400, _error(None, -32600, "Pusta tablica komunikatów.")
            replies = [reply for reply in (self.handle(identity, item) for item in payload) if reply is not None]
            return (200, replies) if replies else (202, None)
        reply = self.handle(identity, payload)
        return (200, reply) if reply is not None else (202, None)

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
