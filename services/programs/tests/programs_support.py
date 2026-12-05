# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/programs/tests/programs_support.py
# Responsibility:   Wspólne elementy testów programu Programs.
# Dependencies:     none
# Author:           Danaco Official
# Version:          1.0.0, 2026-12-05
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Wspólne elementy testów programu Programs: serwer Danaco w osobnym procesie (tryb local, tymczasowy katalog programów) i dane próbne."""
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

PNG = TESTS / "fixtures" / "image.png"
LONG_DESCRIPTION = "Bardzo długi opis programu. " * 30
CATEGORIES = {"video": "Wideo.", "data": "Dane.", "code": "Kod.", "danaco": "Narzędzia własne."}
SKILLS = {"jq-skill": "Treść skilla jq.\n", "csvx-skill": "Treść skilla csvx.\n", "ffmpeg-skill": "Treść skilla ffmpeg.\n",
          "obcy-skill": "Treść skilla obcego.\n", "wspolny-skill": "---\nname: wspolny-skill\ndescription: opis z nagłówka\n---\n"
                                                                   "# Tytuł\n\nWspólny skill bez programu. Drugie zdanie.\n"}
TOOLS = [
    {"command": "jq", "category": "data", "purpose": "filtruje JSON", "skill": "jq-skill", "short_description": "Krótki opis jq."},
    {"command": "csvx", "category": "data", "purpose": "czyta CSV", "skill": "csvx-skill"},
    {"command": "wc", "category": "data", "purpose": "liczy wiersze", "skill_optional": True},
    {"command": "ffmpeg9", "category": "video", "purpose": "koduje wideo", "skill": "ffmpeg-skill", "short_description": LONG_DESCRIPTION},
    {"command": "zewnetrzny", "category": "other", "purpose": "program spoza kategorii", "skill": "obcy-skill"},
]
PROGRAMS_TOOLS = ("SearchPrograms", "ProgramsCatalog", "ProgramsDescribe", "ProgramsRun")


def write_json(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data), encoding="utf-8")


def write_skill(catalog: Path, name: str, body: str) -> Path:
    path = catalog / "skills" / name / "SKILL.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(body if body.startswith("---") else f"---\nname: {name}\ndescription: opis {name}\n---\n{body}", encoding="utf-8")
    return path


def build_catalog(root: Path, tools=None, categories=None, skills=None, vms=None) -> Path:
    """Buduje próbny katalog programów: rejestr, kategorie, skille i (opcjonalnie) vms.json."""
    catalog = root / "catalog"
    write_json(catalog / "registry" / "all.json", {"tools": TOOLS if tools is None else tools})
    write_json(catalog / "categories.json", CATEGORIES if categories is None else categories)
    for name, body in (SKILLS if skills is None else skills).items():
        write_skill(catalog, name, body)
    if vms is not None:
        write_json(catalog / "vms.json", vms)
    (root / "exchange").mkdir(exist_ok=True)
    return catalog


def base_environment(root: Path, catalog: Path) -> dict[str, str]:
    """Zwraca środowisko serwera: tryb local, katalog próbny, sesja i dzienniki w katalogu tymczasowym; bez zmiennych `DANACO_CODE_MCP_*` testującego."""
    env = {name: value for name, value in os.environ.items()
           if not name.startswith(("DANACO_CODE_MCP_", "DANACO_CODE_MCP_ASSIGNMENT", "DANACO_CODE_MCP_", "MAX_MCP_OUTPUT"))}
    env.update(DANACO_CODE_MCP_CATALOG=str(catalog), DANACO_CODE_MCP_PROGRAMS_MODE="local", DANACO_CODE_MCP_EXCHANGE_DIR=str(root / "exchange"), HOME=str(root),
               TMPDIR=str(root), DANACO_SESSION=str(root), PYTHONDONTWRITEBYTECODE="1",
               DANACO_CODE_MCP_PROGRAMS_SUBCATEGORIES_FILE=str(root / "subcategories.json"))  # Brak pliku oznacza kategorie bez podziału.
    return env


class Client:
    """Klasa uruchamia serwer w osobnym procesie: odpowiedzi zbiera według `id`, a powiadomienia (bez `id`) na liście `notes`."""

    def __init__(self, env: dict[str, str], cwd: str | None = None) -> None:
        self.process = subprocess.Popen([sys.executable, str(ENTRY)], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                        stderr=subprocess.DEVNULL, text=True, env=env, cwd=cwd)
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

    def call(self, name: str, arguments: dict | None = None, token: object = None) -> dict:
        params: dict = {"name": name, "arguments": arguments or {}}
        if token is not None:
            params["_meta"] = {"progressToken": token}
        return self.request("tools/call", params)

    def close(self) -> None:
        self.process.stdin.close()
        try:
            self.process.wait(timeout=20)
        except subprocess.TimeoutExpired:
            self.process.kill()


def tools_list(env: dict[str, str]) -> list[dict]:
    """Zwraca odpowiedź `tools/list` serwera uruchomionego w środowisku `env`."""
    client = Client(env)
    try:
        return client.request("tools/list")["result"]["tools"]
    finally:
        client.close()


def preview_events(root: Path, kind: str = "") -> list[dict]:
    """Zwraca zdarzenia podglądu z dziennika events.jsonl katalogu podglądu sesji `root` (opcjonalnie tylko jednego rodzaju)."""
    journal = root / "preview" / "events.jsonl"
    if not journal.exists():
        return []
    events = [json.loads(line) for line in journal.read_text(encoding="utf-8").splitlines() if line.strip()]
    return [event for event in events if not kind or event["kind"] == kind]

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
