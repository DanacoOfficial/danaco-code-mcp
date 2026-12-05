# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/session/tests/server_case.py
# Responsibility:   Pomoc testów programu Session.
# Dependencies:     none
# Author:           Danaco Official
# Version:          1.0.0, 2026-12-05
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Pomoc testów programu Session: serwery Session i Tasks w procesie testu (odpowiedzi trafiają do listy).

Testy integracyjne tworzą zadania narzędziami programu Tasks; kod programu Session go nie importuje. Brak pakietu
`danaco_tasks` pomija testy, które go wymagają."""
from __future__ import annotations

import importlib
import importlib.util
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT / "packages" / "core" / "src"), str(ROOT / "services" / "session" / "src"), str(ROOT / "services" / "tasks" / "src"), str(Path(__file__).resolve().parent)]

from danaco_core import mcp_core as core
from danaco_core import results_output, session_summary
from danaco_session import tools as session_tools

TASKS_AVAILABLE = importlib.util.find_spec("danaco_tasks") is not None
TASKS_REASON = "wymaga pakietu danaco_tasks (program Tasks)"
SESSION = "sess-session"
CONTROL_PREFIXES = ("DANACO_CODE_MCP_", "DANACO_CODE_MCP_", "DANACO_CODE_MCP_", "DANACO_CODE_MCP_")
KEEP = ("DANACO_CODE_MCP_CORE_RESULTS_DIR", "DANACO_CODE_MCP_CORE_AUDIT_FILE", "DANACO_CODE_MCP_CORE_CACHE_DIR", "DANACO_CODE_MCP_TASKS_DIR",
        "DANACO_CODE_MCP_CORE_SCHEMA_LEVEL", "DANACO_CODE_MCP_CORE_STRUCTURED_OUTPUT")


def tasks_tools():
    """Moduł narzędzi programu Tasks albo None, gdy pakiet nie jest dostępny."""
    return importlib.import_module("danaco_tasks.tools") if TASKS_AVAILABLE else None


class ServerCase(unittest.TestCase):
    """Serwery Session i Tasks w osobnych katalogach tymczasowych; `call` kieruje wywołanie do serwera programu, który udostępnia narzędzie."""

    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(os.path.realpath(self.tmp.name))
        self.env = mock.patch.dict(os.environ, {
            "TMPDIR": str(self.root), "CLAUDE_CODE_SESSION_ID": SESSION, "CLAUDE_CONFIG_DIR": str(self.root / "config"),
            "DANACO_CODE_MCP_CORE_RESULTS_DIR": str(self.root / "results"), "DANACO_CODE_MCP_CORE_AUDIT_FILE": str(self.root / "audit.jsonl"),
            "DANACO_CODE_MCP_CORE_CACHE_DIR": str(self.root / "cache"), "DANACO_CODE_MCP_TASKS_DIR": str(self.root / "tasks"),
            "DANACO_CODE_MCP_CORE_SCHEMA_LEVEL": "full", "DANACO_CODE_MCP_CORE_STRUCTURED_OUTPUT": "1"})
        self.env.start()
        for name in [n for n in os.environ if n.startswith(CONTROL_PREFIXES) and n not in KEEP]:
            os.environ.pop(name)
        os.environ.pop("DANACO_SESSION", None)
        session_summary._SLOTS.clear()
        session_summary._SCANS.clear()
        self.out: list = []
        self.server = self.new_server()
        self.tasks_server = self.new_tasks_server()

    def tearDown(self) -> None:
        session_summary.flush()
        self.env.stop()
        self.tmp.cleanup()

    def new_server(self) -> core.Server:
        return core.Server("Danaco", "9.9", session_tools.tool_definitions, session_tools.INSTRUCTIONS, emit=self.out.append)

    def new_tasks_server(self) -> core.Server | None:
        module = tasks_tools()
        if module is None:
            return None
        session_summary.READER_MODULES["tasks"] = "danaco_tasks.store"
        return core.Server("Danaco", "9.9", module.tool_definitions, module.INSTRUCTIONS, area="TASKS", emit=self.out.append)

    def call(self, name: str, arguments=None, id_=7) -> dict:
        if name.startswith("Task") and self.tasks_server is None:
            self.skipTest(TASKS_REASON)
        server = self.tasks_server if name.startswith("Task") else self.server
        self.out.clear()
        server.handle({"jsonrpc": "2.0", "id": id_, "method": "tools/call", "params": {"name": name, "arguments": arguments or {}}},
                      sync=True)
        self.assertEqual(len(self.out), 1)
        return self.out[0]["result"]

    def text(self, name: str, arguments=None) -> str:
        return core.strip_mark(self.call(name, arguments)["content"][0]["text"])

    def data(self, name: str, arguments=None) -> dict:
        return self.call(name, arguments)["structuredContent"]

    def create(self, subject: str, **fields) -> str:
        return self.data("TaskCreate", {"subject": subject, **fields})["created"][0]

    def session_file(self, name: str) -> Path:
        return Path(results_output.session_dir(SESSION)) / name

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
