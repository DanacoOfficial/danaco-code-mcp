# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/cron/tests/cron_helpers.py
# Responsibility:   Wspólne pomoce testów programu cron.
# Dependencies:     none
# Author:           Danaco Official
# Version:          1.0.0, 2026-12-05
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Wspólne pomoce testów programu cron: ścieżki importu, katalog sesji tymczasowej i wywołania narzędzi przez serwer programu."""
from __future__ import annotations

import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[3]
for entry in (ROOT / "packages" / "core" / "src", ROOT / "services" / "cron" / "src"):
    if str(entry) not in sys.path:
        sys.path.insert(0, str(entry))

from danaco_cron import program  # noqa: E402


class SessionCase(unittest.TestCase):
    """Klasa przygotowuje test z osobnym katalogiem sesji (`DANACO_SESSION`) i serwerem programu zbierającym odpowiedzi."""

    def setUp(self) -> None:
        self._temp = tempfile.TemporaryDirectory()
        self.session = self._temp.name
        patcher = mock.patch.dict(os.environ, {"DANACO_SESSION": self.session, "DANACO_CODE_MCP_CORE_AUDIT_FILE": os.path.join(self.session, "audit.jsonl")})
        patcher.start()
        self.addCleanup(patcher.stop)
        self.addCleanup(self._temp.cleanup)
        self.messages: list[dict] = []
        self.server = program.program().server
        self.server._emit = self.messages.append
        self._id = 0

    def call(self, name: str, /, **arguments: object) -> dict:
        self._id += 1
        self.server.handle({"jsonrpc": "2.0", "id": self._id, "method": "tools/call", "params": {"name": name, "arguments": arguments}}, sync=True)
        return [m for m in self.messages if m.get("id") == self._id][0]["result"]

    @staticmethod
    def text(result: dict) -> str:
        return "\n".join(block.get("text", "") for block in result["content"] if block.get("type") == "text")

    def events(self, kind: str) -> list[dict]:
        path = os.path.join(self.session, "preview", "events.jsonl")
        if not os.path.isfile(path):
            return []
        with open(path, encoding="utf-8") as handle:
            return [event for event in map(json.loads, handle) if event["kind"] == kind]

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
