# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/tasks/tests/stdio_support.py
# Responsibility:   Pomoc testów.
# Dependencies:     none
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Pomoc testów: serwer Danaco (skrypt `services/server/src/mcp_server.py`) w osobnym procesie po stdio, w izolowanym środowisku.

Odpowiedzi są dopasowywane po `id`, powiadomienia trafiają na listę `notes`. Moduł nie zależy od innych programów monorepo.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
ENTRY = ROOT / "services" / "server" / "src" / "mcp_server.py"
SESSION = "sess-stdio"
PYTHON = sys.executable


def server_environment(tmp: str) -> dict[str, str]:
    """Środowisko serwera: wszystkie katalogi stanu w `tmp`, `DANACO_SESSION` wskazuje `tmp`."""
    return {"PYTHONDONTWRITEBYTECODE": "1", "TMPDIR": tmp, "DANACO_SESSION": tmp, "DANACO_CODE_MCP_CORE_RESULTS_DIR": f"{tmp}/activity",
            "DANACO_CODE_MCP_TASKS_DIR": f"{tmp}/tasks", "DANACO_CODE_MCP_CORE_AUDIT_FILE": f"{tmp}/audit.jsonl",
            "DANACO_CODE_MCP_CORE_CACHE_DIR": f"{tmp}/cache", "HOME": tmp, "CLAUDE_CODE_SESSION_ID": SESSION}


class Stdio:
    """Klasa uruchamia proces serwera MCP po stdio; odpowiedzi zbiera według `id`, a powiadomienia na liście `notes` z czasem odbioru."""

    def __init__(self, tmp: str, extra: dict[str, str] | None = None) -> None:
        env = {**server_environment(tmp), **(extra or {})}
        self.tmp = tmp
        self.process = subprocess.Popen(["env", "-i", *[f"{key}={value}" for key, value in env.items()], PYTHON, "-I", str(ENTRY)],
                                        stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True,
                                        encoding="utf-8", cwd=tmp)
        self.replies: dict[int, dict] = {}
        self.notes: list[tuple[float, dict]] = []
        self.lock = threading.Lock()
        self.next_id = 0
        self.reader = threading.Thread(target=self._read, daemon=True)
        self.reader.start()
        self.init = self.request("initialize", {"protocolVersion": "2025-06-18"})

    def _read(self) -> None:
        for line in self.process.stdout:
            message = json.loads(line)
            with self.lock:
                if "id" in message:
                    self.replies[message["id"]] = message
                else:
                    self.notes.append((time.monotonic(), message))

    def request(self, method: str, params: dict | None = None, timeout: float = 30.0) -> dict:
        self.next_id += 1
        message = {"jsonrpc": "2.0", "id": self.next_id, "method": method, **({"params": params} if params is not None else {})}
        self.process.stdin.write(json.dumps(message) + "\n")
        self.process.stdin.flush()
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            with self.lock:
                if self.next_id in self.replies:
                    return self.replies[self.next_id]
            time.sleep(0.01)
        raise AssertionError(f"Brak odpowiedzi na {method}.")

    def call(self, name: str, arguments: dict) -> dict:
        return self.request("tools/call", {"name": name, "arguments": arguments})["result"]

    def updates(self, uri: str | None = None) -> list[dict]:
        with self.lock:
            found = [message for _stamp, message in self.notes if message.get("method") == "notifications/resources/updated"]
        return [m for m in found if uri is None or m["params"]["uri"] == uri]

    def wait_update(self, uri: str, timeout: float, after: int = 0) -> bool:
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if len(self.updates(uri)) > after:
                return True
            time.sleep(0.05)
        return False

    def close(self) -> None:
        """Metoda kończy proces serwera i zamyka oba potoki; wątek czytający kończy się przed zamknięciem potoku wyjścia."""
        self.process.stdin.close()
        try:
            self.process.wait(timeout=15)
        except subprocess.TimeoutExpired:
            self.process.kill()
            self.process.wait()
        self.reader.join(timeout=5)
        self.process.stdout.close()


class StdioCase(unittest.TestCase):
    """Klasa tworzy przypadek testowy z katalogiem tymczasowym `self.tmp` i zamyka serwery po teście."""

    def setUp(self) -> None:
        self.dir = tempfile.TemporaryDirectory(prefix="stdio-test-")
        self.addCleanup(self.dir.cleanup)
        self.tmp = os.path.realpath(self.dir.name)
        self.opened: list[Stdio] = []
        self.addCleanup(lambda: [server.close() for server in self.opened])

    def start(self, **extra: str) -> Stdio:
        server = Stdio(self.tmp, extra)
        self.opened.append(server)
        return server

    @property
    def session_dir(self) -> Path:
        return Path(self.tmp) / "activity" / SESSION

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
