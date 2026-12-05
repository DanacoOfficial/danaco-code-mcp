# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/vm/tests/vm_support.py
# Responsibility:   Wspólne elementy testów programu Vm.
# Dependencies:     none
# Author:           Danaco Official
# Version:          1.0.0, 2026-12-05
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Wspólne elementy testów programu Vm: serwer Danaco w osobnym procesie z mockiem klienta `danaco-vm` i próbnym katalogiem programów."""
from __future__ import annotations

import json
import os
import queue
import subprocess
import sys
import threading
import time
from pathlib import Path

TESTS = Path(__file__).resolve().parent
ROOT = TESTS.parents[2]
ENTRY = ROOT / "services" / "server" / "src" / "mcp_server.py"
for entry in (ROOT / "packages" / "core" / "src", ROOT / "services" / "programs" / "src", ROOT / "services" / "vm" / "src"):
    if str(entry) not in sys.path:
        sys.path.insert(0, str(entry))

FAKE_VM = """#!/bin/sh
# mock danaco-vm: wypisuje argumenty; kod 3 dla polecenia „fail”; operacja ekran zapisuje plik; podglad drukuje adres
echo "args: $*"
for last; do :; done
case "$*" in *ekran*) printf 'PNG' > "$last" ;; esac
case "$*" in *podglad*) echo "tunel: http://127.0.0.1:6080/vnc.html" ;; esac
case "$*" in *fail*) exit 3 ;; esac
exit 0
"""


def write_json(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data), encoding="utf-8")


def install_fake_vm(root: Path) -> None:
    fake = root / "bin" / "danaco-vm"
    fake.parent.mkdir(parents=True, exist_ok=True)
    fake.write_text(FAKE_VM, encoding="utf-8")
    fake.chmod(0o755)


def base_environment(root: Path, catalog: Path, with_fake_vm: bool = True) -> dict[str, str]:
    """Zwraca środowisko serwera: mock `danaco-vm` stoi na początku PATH, katalog próbny, sesja w katalogu tymczasowym; bez zmiennych testującego."""
    env = {name: value for name, value in os.environ.items()
           if not name.startswith(("DANACO_CODE_MCP_", "DANACO_CODE_MCP_ASSIGNMENT", "DANACO_CODE_MCP_", "MAX_MCP_OUTPUT"))}
    path = f"{root / 'bin'}:/usr/bin:/bin" if with_fake_vm else "/usr/bin:/bin"
    env.update(PATH=path, DANACO_CODE_MCP_CATALOG=str(catalog), DANACO_CODE_MCP_PROGRAMS_MODE="local", DANACO_CODE_MCP_EXCHANGE_DIR=str(root / "exchange"),
               HOME=str(root), TMPDIR=str(root), DANACO_SESSION=str(root), PYTHONDONTWRITEBYTECODE="1", CLAUDE_CODE_SESSION_ID="")
    (root / "exchange").mkdir(exist_ok=True)
    return env


class Client:
    """Klasa uruchamia serwer w osobnym procesie: odpowiedzi zbiera według `id`, a powiadomienia (bez `id`) na liście `notes`."""

    def __init__(self, env: dict[str, str]) -> None:
        self.process = subprocess.Popen([sys.executable, str(ENTRY)], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                        stderr=subprocess.DEVNULL, text=True, env=env)
        self.lines: queue.Queue[str] = queue.Queue()
        self.notes: list[dict] = []
        self.next_id = 0
        threading.Thread(target=lambda: [self.lines.put(line) for line in self.process.stdout], daemon=True).start()
        self.init = self.request("initialize", {"protocolVersion": "2025-06-18"})

    def request(self, method: str, params: dict | None = None, timeout: float = 60.0) -> dict:
        self.next_id += 1
        message = {"jsonrpc": "2.0", "id": self.next_id, "method": method, **({"params": params} if params is not None else {})}
        self.process.stdin.write(json.dumps(message) + "\n")
        self.process.stdin.flush()
        deadline = time.monotonic() + timeout
        while True:
            reply = json.loads(self.lines.get(timeout=max(0.1, deadline - time.monotonic())))
            if reply.get("id") == self.next_id:
                return reply
            self.notes.append(reply)

    def call(self, name: str, arguments: dict | None = None) -> dict:
        return self.request("tools/call", {"name": name, "arguments": arguments or {}})

    def close(self) -> None:
        self.process.stdin.close()
        try:
            self.process.wait(timeout=20)
        except subprocess.TimeoutExpired:
            self.process.kill()


def preview_events(root: Path, kind: str = "vm") -> list[dict]:
    """Zwraca zdarzenia podglądu z dziennika events.jsonl katalogu podglądu sesji `root` (rodzaj `kind`)."""
    journal = root / "preview" / "events.jsonl"
    if not journal.exists():
        return []
    events = [json.loads(line) for line in journal.read_text(encoding="utf-8").splitlines() if line.strip()]
    return [event for event in events if event["kind"] == kind]

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
