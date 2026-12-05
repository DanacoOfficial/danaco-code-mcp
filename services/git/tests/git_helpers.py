# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/git/tests/git_helpers.py
# Responsibility:   Pomoce testów programu git.
# Dependencies:     none
# Author:           Danaco Official
# Version:          1.0.0, 2026-12-05
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Pomoce testów programu git: repozytorium tymczasowe w `$TMPDIR`, katalog sesji i wywołania narzędzi przez serwer programu."""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[3]
for entry in (ROOT / "packages" / "core" / "src", ROOT / "services" / "git" / "src"):
    if str(entry) not in sys.path:
        sys.path.insert(0, str(entry))

from danaco_git import program  # noqa: E402

# Polecenia git testu nie czytają konfiguracji konta ani systemu (podpisywanie commitów i tagów, tożsamość): repozytorium testowe ustawia je lokalnie.
CLEAN_ENV = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")} | {"GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"}


def git(root: str, *args: str, check: bool = True) -> str:
    done = subprocess.run(["git", "-C", root, *args], capture_output=True, text=True, check=check, env=CLEAN_ENV)
    return done.stdout


def write(root: str, name: str, text: str) -> str:
    path = os.path.join(root, name)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(text)
    return path


class RepoCase(unittest.TestCase):
    """Klasa tworzy repozytorium na gałęzi roboczej z jedną rewizją oraz osobny katalog sesji dla podglądu."""

    branch = "work"

    def setUp(self) -> None:
        self._temp = tempfile.TemporaryDirectory()
        self.addCleanup(self._temp.cleanup)
        base = os.path.realpath(self._temp.name)
        self.root, self.session = os.path.join(base, "repo"), os.path.join(base, "session")
        os.makedirs(self.root)
        os.makedirs(self.session)
        self.scratch = os.path.join(base, "tmp")
        os.makedirs(self.scratch)
        patcher = mock.patch.dict(os.environ, {"DANACO_SESSION": self.session, "TMPDIR": self.scratch,
                                               "DANACO_CODE_MCP_CORE_AUDIT_FILE": os.path.join(self.session, "audit.jsonl")})
        patcher.start()
        self.addCleanup(patcher.stop)
        git(self.root, "init", "-q", "-b", self.branch)
        git(self.root, "config", "user.name", "Test User")
        git(self.root, "config", "user.email", "test@example.org")
        git(self.root, "config", "commit.gpgsign", "false")
        git(self.root, "config", "tag.gpgsign", "false")
        write(self.root, "a.txt", "one\ntwo\n")
        write(self.root, "src/b.py", "print(1)\n")
        git(self.root, "add", "--all")
        git(self.root, "commit", "-q", "-m", "feat(core): initial")
        self.messages: list[dict] = []
        self.server = program.program().server
        self.server._emit = self.messages.append
        self._id = 0

    def call(self, name: str, /, **arguments: object) -> dict:
        self._id += 1
        arguments.setdefault("repo", self.root)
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
            return [event for event in map(json.loads, handle) if event["kind"] == "git" and (not tool or event["tool"] == tool)]

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
