# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/lsp/tests/lsp_helpers.py
# Responsibility:   Pomoce testów programu lsp.
# Dependencies:     none
# Author:           Danaco Official
# Version:          1.0.0, 2026-12-05
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Pomoce testów programu lsp: ścieżki importu, projekt tymczasowy, serwer próbny i wywołania narzędzi przez serwer programu."""
from __future__ import annotations

import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[3]
for entry in (ROOT / "packages" / "core" / "src", ROOT / "services" / "lsp" / "src"):
    if str(entry) not in sys.path:
        sys.path.insert(0, str(entry))

from danaco_lsp import pool, program, servers  # noqa: E402

FAKE_SERVER = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fake_server.py")
FAKE_COMMAND = (sys.executable, FAKE_SERVER)
SAMPLE = '"""Moduł próbny."""\n\n\nclass Alpha:\n    """Klasa."""\n\n    LIMIT = 3\n\n    def run(self, value, *rest, key=None):\n        return value\n\n\nasync def load(path):\n    return path\n\n\nMAX_SIZE = 10\nname = "x"\n'


def write(root: str, name: str, text: str) -> str:
    path = os.path.join(root, name)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(text)
    return path


class ProjectCase(unittest.TestCase):
    """Klasa tworzy projekt w `$TMPDIR` ze znacznikiem `pyproject.toml`, osobną sesją podglądu i wyłączonymi serwerami języków."""

    servers_mode = "off"

    def setUp(self) -> None:
        self._temp = tempfile.TemporaryDirectory()
        self.addCleanup(self._temp.cleanup)
        base = os.path.realpath(self._temp.name)
        self.root, self.session = os.path.join(base, "project"), os.path.join(base, "session")
        os.makedirs(self.root)
        os.makedirs(self.session)
        write(self.root, "pyproject.toml", "[project]\nname = 'sample'\n")
        self.module = write(self.root, "pkg/sample.py", SAMPLE)
        write(self.root, "pkg/other.py", "from pkg.sample import Alpha\n\nvalue = Alpha()\nvalue.run(1)\n")
        write(self.root, "web/app.js", "export class Widget {}\nexport function render() {}\nconst helper = (a) => a;\nconst LIMIT = 5;\n")
        write(self.root, "web/ignored/node_modules/lib.js", "function hidden() {}\n")
        patcher = mock.patch.dict(os.environ, {"DANACO_SESSION": self.session, "DANACO_CODE_MCP_CORE_AUDIT_FILE": os.path.join(self.session, "audit.jsonl"),
                                               servers.SERVERS_VARIABLE: self.servers_mode})
        patcher.start()
        self.addCleanup(patcher.stop)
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

    def data(self, result: dict) -> dict:
        return json.loads(self.text(result).split("\n", 1)[1])

    def events(self, tool: str = "") -> list[dict]:
        path = os.path.join(self.session, "preview", "events.jsonl")
        if not os.path.isfile(path):
            return []
        with open(path, encoding="utf-8") as handle:
            return [event for event in map(json.loads, handle) if event["kind"] == "search" and (not tool or event["tool"] == tool)]


class FakeServerCase(ProjectCase):
    """Projekt, w którym język Python obsługuje serwer próbny z `fake_server.py` w osobnej puli."""

    servers_mode = "auto"

    def setUp(self) -> None:
        super().setUp()
        self.pool = pool.Pool()
        self.addCleanup(self.pool.shutdown)
        patcher = mock.patch.object(servers, "find_server", lambda language: FAKE_COMMAND if language == "python" else None)
        patcher.start()
        self.addCleanup(patcher.stop)
        pool_patch = mock.patch.object(pool, "POOL", self.pool)
        pool_patch.start()
        self.addCleanup(pool_patch.stop)

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
