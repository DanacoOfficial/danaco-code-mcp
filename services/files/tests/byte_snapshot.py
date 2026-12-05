# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/files/tests/byte_snapshot.py
# Responsibility:   Zrzut wyników narzędzi programu Files do porównania bajt w bajt ze zrzutami źródłowego serwera plików (PW-01).
# Dependencies:     none
# Author:           Danaco Official
# Version:          1.0.0, 2026-12-05
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Zrzut wyników narzędzi programu Files do porównania bajt w bajt ze zrzutami źródłowego serwera plików (PW-01).

Serwer startuje jak w produkcji (`env -i`, `/usr/bin/python3 -I`, punkt wejścia serwera zagregowanego) w ustalonym środowisku próbnym.
Dla przypadku zapisywany jest pierwszy blok `text` odpowiedzi (`<narzędzie>-<nr>.txt`) oraz `isError` i typy bloków `content`
(`<narzędzie>-<nr>.json`). Normalizowane są wyłącznie fragmenty zmienne w czasie: czasy, daty ISO i katalog tymczasowy.
"""
from __future__ import annotations

import difflib
import json
import os
import re
import shutil
import subprocess
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[3]
FIXTURES = Path(__file__).resolve().parent / "snapshots" / "fixtures"
RESULTS = Path(__file__).resolve().parent / "snapshots" / "results"
TIMEOUT_S = 60
FX = "{FX}"
NOTE = f"{FX}/notes.ipynb"
FIXED_MTIME = 1767225600


@dataclass
class Case:
    tool: str
    args: dict[str, Any]


CASES: list[Case] = [
    Case("Read", {"file_path": f"{FX}/plik.txt", "offset": 10, "limit": 5}),
    Case("Read", {"offset": 1}),
    Case("Read", {"file_path": f"{FX}/plik.txt", "limit": 3, "verbosity": "quiet"}),
    Case("Read", {"file_path": f"{FX}/plik.txt", "header_only": True}),
    Case("Read", {"file_path": f"{FX}/plik.json", "json_path": "zagniezdzony.a"}),
    Case("Read", {"file_path": f"{FX}/obraz.png"}),
    Case("Read", {"file_path": f"{FX}/plik.txt", "around": {"pattern": "wiersz 060", "context": 2}}),
    Case("Read", {"file_path": f"{FX}/sample_module.py", "syntax": "outline"}),
    Case("Read", {"file_path": f"{FX}/plik.txt", "limit": 2, "format": "json"}),
    Case("Read", {"file_path": f"{FX}/plik.txt", "limit": 2, "format": "markdown"}),
    Case("Read", {"file_path": f"{FX}/sekret.env"}),
    Case("SearchFile", {"pattern": "**/*.txt", "path": f"{FX}/drzewo"}),
    Case("SearchFile", {"path": f"{FX}/drzewo"}),
    Case("SearchFile", {"pattern": "**/*.txt", "path": f"{FX}/drzewo", "verbosity": "quiet"}),
    Case("SearchFile", {"pattern": "**/*.txt", "path": f"{FX}/drzewo", "count_only": True}),
    Case("SearchFile", {"pattern": "**/*", "path": f"{FX}/drzewo", "group_by": "ext"}),
    Case("SearchFile", {"pattern": "**/*", "path": f"{FX}/drzewo", "view": "tree"}),
    Case("SearchFile", {"pattern": "**/*.txt", "path": f"{FX}/drzewo", "format": "json"}),
    Case("SearchFile", {"pattern": "**/*.txt", "path": f"{FX}/drzewo", "format": "markdown"}),
    Case("SearchContent", {"pattern": "wzorzec", "path": f"{FX}/drzewo", "sort": "path", "output_mode": "content"}),
    Case("SearchContent", {"pattern": "wzorzec", "path": f"{FX}/drzewo", "sort": "path", "output_mode": "files_with_matches"}),
    Case("SearchContent", {"pattern": "wzorzec", "path": f"{FX}/drzewo", "sort": "path", "output_mode": "count"}),
    Case("SearchContent", {"pattern": "wzorzec", "path": f"{FX}/drzewo", "sort": "path", "count_by": "ext"}),
    Case("SearchContent", {"pattern": "wzorzec", "path": f"{FX}/drzewo", "sort": "path", "adaptive": True}),
    Case("SearchContent", {"path": f"{FX}/drzewo"}),
    Case("SearchContent", {"pattern": "wzorzec", "path": f"{FX}/drzewo", "sort": "path", "verbosity": "quiet"}),
    Case("SearchContent", {"pattern": "wzorzec", "path": f"{FX}/drzewo", "sort": "path", "format": "json"}),
    Case("SearchContent", {"pattern": "wzorzec", "path": f"{FX}/drzewo", "sort": "path", "format": "markdown"}),
    Case("Stat", {"paths": [f"{FX}/plik.txt", f"{FX}/drzewo", f"{FX}/brak.txt"]}),
    Case("Stat", {"paths": [f"{FX}/plik.txt"], "hash": True}),
    Case("Stat", {}),
    Case("Stat", {"paths": [f"{FX}/plik.txt"], "verbosity": "quiet"}),
    Case("Stat", {"paths": [f"{FX}/plik.txt"], "format": "json"}),
    Case("Stat", {"paths": [f"{FX}/plik.txt"], "format": "markdown"}),
    Case("Write", {"file_path": f"{FX}/nowy.txt", "content": "alfa\nbeta\ngamma\n", "mode": "create"}),
    Case("Write", {"file_path": f"{FX}/nowy.txt", "content": "alfa\nbeta\ngamma\n", "mode": "overwrite", "skip_if_identical": True}),
    Case("Write", {"file_path": f"{FX}/nowy.txt", "content": "zmieniona\n", "mode": "overwrite", "dry_run": True}),
    Case("Write", {"file_path": f"{FX}/zly.json", "content": "{niepoprawny", "validate": "reject"}),
    Case("Write", {"content": "bez sciezki"}),
    Case("Write", {"file_path": f"{FX}/cichy.txt", "content": "x\n", "verbosity": "quiet"}),
    Case("Edit", {"file_path": f"{FX}/nowy.txt", "old_string": "alfa", "new_string": "ALFA"}),
    Case("Edit", {"file_path": f"{FX}/nowy.txt", "old_string": "t", "new_string": "T", "replace_all": True}),
    Case("Edit", {"file_path": f"{FX}/nowy.txt", "old_string": "gamma", "new_string": "GAMMA", "dry_run": True}),
    Case("Edit", {"file_path": f"{FX}/nowy.txt", "line_range": [2, 2], "new_string": "linia zastępcza"}),
    Case("Edit", {"file_path": f"{FX}/nowy.txt", "edits": [{"old_string": "ALFA", "new_string": "alfa"},
                                                           {"old_string": "gamma", "new_string": "Gamma"}]}),
    Case("Edit", {"file_path": f"{FX}/nowy.txt", "old_string": "nie ma takiego tekstu", "new_string": "x"}),
    Case("Edit", {"file_path": f"{FX}/nowy.txt", "old_string": "alfa", "new_string": "x", "verbosity": "quiet"}),
    Case("NotebookEdit", {"file_path": NOTE, "action": "read"}),
    Case("NotebookEdit", {"file_path": NOTE, "action": "read", "view": "outline"}),
    Case("NotebookEdit", {"file_path": NOTE, "action": "replace", "cell_id": "c2", "source": "x = 10\nprint(x)"}),
    Case("NotebookEdit", {"file_path": NOTE, "action": "insert", "index": 1, "cell_type": "markdown", "source": "wstawiona"}),
    Case("NotebookEdit", {"file_path": NOTE, "action": "export", "export_format": "py"}),
    Case("NotebookEdit", {"file_path": NOTE}),
    Case("NotebookEdit", {"file_path": NOTE, "action": "read", "verbosity": "quiet"}),
    Case("NotebookEdit", {"file_path": NOTE, "action": "read", "format": "json"}),
    Case("NotebookEdit", {"file_path": NOTE, "action": "read", "format": "markdown"}),
    Case("Read", {"file_path": f"{FX}/sample_module.py", "syntax": "symbols"}),
    Case("Read", {"file_path": f"{FX}/plik.txt", "syntax": "symbols"}),
]

TS_PATTERN = re.compile(r"\d{4}-\d\d-\d\d[T ]\d\d:\d\d:\d\d(?:\.\d+)?(?:Z|[+-]\d\d:?\d\d)?")


def case_id(index: int) -> str:
    """Zwraca identyfikator przypadku `<narzędzie>-<nr>`; numer liczony w obrębie narzędzia, od 01."""
    tool = CASES[index].tool
    return f"{tool}-{sum(1 for other in CASES[:index + 1] if other.tool == tool):02d}"


def normalize(text: str, tmp: str) -> str:
    for path in sorted({tmp, os.path.realpath(tmp)}, key=len, reverse=True):
        text = text.replace(path, "<TMP>")
    text = re.sub(r'(etag(?:=|":"|": "|: ))[0-9a-f]{12}\b', r"\1<ETAG>", text)
    text = re.sub(r"(OK insert |\] (?:markdown|code|raw) )[0-9a-f]{8}\b", r"\1<CELL>", text)
    text = re.sub(r'("id":")[0-9a-f]{8}(")', r"\1<CELL>\2", text)
    text = re.sub(r"\bundo=[0-9a-f]{8}\b", "undo=<ID>", text)
    text = re.sub(r'"mtime":\d+(?:\.\d+)?', '"mtime":<TS>', text)
    text = re.sub(r"\[\d+ ms\]", "[<N> ms]", text)
    text = re.sub(r"(?<![\w.])\d+(?:\.\d+)?ms\b", "<N>ms", text)
    return TS_PATTERN.sub("<TS>", text)


def substitute(value: Any, fixtures: str) -> Any:
    if isinstance(value, str):
        return value.replace(FX, fixtures)
    if isinstance(value, list):
        return [substitute(item, fixtures) for item in value]
    if isinstance(value, dict):
        return {key: substitute(item, fixtures) for key, item in value.items()}
    return value


def fix_times(root: Path) -> None:
    """Stałe czasy i prawa plików wzorcowych (prawa z checkoutu zależą od umask konta, a zrzuty zawierają `mode`)."""
    for path in sorted(root.rglob("*"), reverse=True):
        if path.is_file() and not path.is_symlink():
            os.chmod(path, 0o644)
        os.utime(path, (FIXED_MTIME, FIXED_MTIME))
    os.utime(root, (FIXED_MTIME, FIXED_MTIME))


class ServerProcess:
    """Serwer MCP po stdio; wywołania są sekwencyjne, więc stan narzędzi jest deterministyczny."""

    def __init__(self, env: dict[str, str]) -> None:
        arguments = ["env", "-i", *[f"{key}={value}" for key, value in env.items()], "/usr/bin/python3", "-I", str(ROOT / "services" / "server" / "src" / "mcp_server.py")]
        self.process = subprocess.Popen(arguments, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True,
                                        encoding="utf-8", cwd=env["TMPDIR"])
        self.next_id = 0
        self.request("initialize", {"protocolVersion": "2025-06-18"})
        self.process.stdin.write(json.dumps({"jsonrpc": "2.0", "method": "notifications/initialized"}) + "\n")

    def request(self, method: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        self.next_id += 1
        message: dict[str, Any] = {"jsonrpc": "2.0", "id": self.next_id, "method": method}
        if params is not None:
            message["params"] = params
        self.process.stdin.write(json.dumps(message) + "\n")
        self.process.stdin.flush()
        deadline = time.monotonic() + TIMEOUT_S
        while time.monotonic() < deadline:
            line = self.process.stdout.readline()
            if not line:
                break
            reply = json.loads(line)
            if reply.get("id") == self.next_id:
                return reply
        raise RuntimeError(f"Brak odpowiedzi serwera na {method}.")

    def close(self) -> None:
        self.process.stdin.close()
        try:
            self.process.wait(timeout=10)
        except subprocess.TimeoutExpired:
            self.process.kill()


def describe(reply: dict[str, Any]) -> tuple[str, dict[str, Any]]:
    result = reply.get("result")
    if result is None:
        return json.dumps(reply.get("error"), ensure_ascii=False, sort_keys=True), {"isError": None, "content": [], "protocolError": True}
    blocks = result.get("content", [])
    text = next((block.get("text", "") for block in blocks if block.get("type") == "text"), "")
    return text, {"isError": result.get("isError"), "content": [block.get("type") for block in blocks]}


def run_cases() -> dict[str, bytes]:
    """Wykonuje `CASES`; zwraca zrzuty (nazwa pliku względem `results/` na bajty)."""
    snapshots: dict[str, bytes] = {}
    with tempfile.TemporaryDirectory(prefix="result-snapshot-") as tmp:
        shutil.copytree(FIXTURES, Path(tmp) / "fx")
        fix_times(Path(tmp) / "fx")
        fixtures = str(Path(tmp) / "fx")
        env = {"PYTHONDONTWRITEBYTECODE": "1", "TMPDIR": tmp, "DANACO_SESSION": tmp, "DANACO_CODE_MCP_CORE_RESULTS_DIR": f"{tmp}/activity",
               "DANACO_CODE_MCP_FILES_STATE_DIR": f"{tmp}/state", "DANACO_CODE_MCP_CORE_AUDIT_FILE": f"{tmp}/audit.jsonl",
               "DANACO_CODE_MCP_CORE_CACHE_DIR": f"{tmp}/cache", "HOME": tmp}
        process = ServerProcess(env)
        try:
            for index, case in enumerate(CASES):
                text, info = describe(process.request("tools/call", {"name": case.tool, "arguments": substitute(case.args, fixtures)}))
                snapshots[f"{case_id(index)}.txt"] = normalize(text, tmp).encode("utf-8")
                snapshots[f"{case_id(index)}.json"] = (json.dumps(info, ensure_ascii=False, sort_keys=True, indent=1) + "\n").encode("utf-8")
        finally:
            process.close()
    return snapshots


def compare(snapshots: dict[str, bytes], names: set[str] | None = None) -> list[str]:
    """Różnice (diff) między bieżącymi wynikami a zrzutami na dysku; puste, gdy zrzuty są identyczne bajt w bajt."""
    problems: list[str] = []
    for relative, current in sorted(snapshots.items()):
        if names is not None and relative not in names:
            continue
        path = RESULTS / relative
        if not path.exists():
            problems.append(f"{relative}: brak zrzutu")
        elif path.read_bytes() != current:
            diff = difflib.unified_diff(path.read_bytes().decode("utf-8", "replace").splitlines(),
                                        current.decode("utf-8", "replace").splitlines(), "zrzut", "bieżący", lineterm="")
            problems.append(f"{relative}:\n" + "\n".join(diff))
    return problems

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
