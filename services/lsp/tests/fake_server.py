# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/lsp/tests/fake_server.py
# Responsibility:   Minimalny serwer LSP po stdio używany w testach.
# Dependencies:     none
# Author:           Danaco Official
# Version:          1.0.0, 2026-12-05
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Minimalny serwer LSP po stdio używany w testach: stałe odpowiedzi, diagnostyka po otwarciu dokumentu, tryby awarii (FAKE_MODE)."""
from __future__ import annotations

import json
import os
import subprocess
import sys
import time

OPENED: dict[str, str] = {}
ANSWERS: list[object] = []
INIT: dict[str, object] = {}
CONFIG: dict[str, object] = {}


def option(name: str) -> str:
    """Zwraca ustawienie trybu pracy: z pliku JSON podanego jako pierwszy argument albo ze zmiennej FAKE_<NAZWA>."""
    return str(CONFIG.get(name) or os.environ.get("FAKE_" + name.upper(), ""))


def read() -> dict | None:
    length = 0
    while True:
        line = sys.stdin.buffer.readline()
        if not line:
            return None
        text = line.decode().strip()
        if not text:
            break
        if text.lower().startswith("content-length:"):
            length = int(text.split(":", 1)[1])
    return json.loads(sys.stdin.buffer.read(length))


def send(message: dict) -> None:
    body = json.dumps(message).encode()
    sys.stdout.buffer.write(f"Content-Length: {len(body)}\r\n\r\n".encode() + body)
    sys.stdout.buffer.flush()


def location(uri: str, line: int, start: int, end: int) -> dict:
    return {"uri": uri, "range": {"start": {"line": line, "character": start}, "end": {"line": line, "character": end}}}


def handle(message: dict) -> None:
    method, ident, params = message.get("method"), message.get("id"), message.get("params") or {}
    if method is None:
        ANSWERS.append(message.get("result"))
        return
    uri = (params.get("textDocument") or {}).get("uri", "")
    if method == "initialize":
        INIT["options"] = params.get("initializationOptions")
        send({"jsonrpc": "2.0", "id": ident, "result": {"capabilities": {"hoverProvider": True, "definitionProvider": True}}})
        if option("mode") == "crash":
            sys.exit(3)
    elif method == "initialized":
        send({"jsonrpc": "2.0", "id": 900, "method": "workspace/configuration", "params": {"items": [{}, {}]}})
        send({"jsonrpc": "2.0", "id": 901, "method": "window/workDoneProgress/create", "params": {"token": 1}})
        send({"jsonrpc": "2.0", "id": 902, "method": "workspace/configuration", "params": {"items": [{"section": "rust-analyzer.procMacro"}, {"section": "other"}]}})
        if option("mode") == "mute":
            time.sleep(120)
    elif method == "textDocument/didOpen":
        OPENED[uri] = params["textDocument"]["text"]
        send({"jsonrpc": "2.0", "method": "textDocument/publishDiagnostics", "params": {"uri": uri, "diagnostics": [
            {"range": {"start": {"line": 0, "character": 2}, "end": {"line": 0, "character": 5}}, "severity": 2, "message": "uwaga",
             "source": "fake", "code": 7}]}})
    elif method == "textDocument/didChange":
        OPENED[uri] = params["contentChanges"][0]["text"]
        send({"jsonrpc": "2.0", "method": "textDocument/publishDiagnostics", "params": {"uri": uri, "diagnostics": []}})
    elif method == "textDocument/definition":
        line = params["position"]["line"]
        if line == 77:
            return
        foreign = option("foreign_uri")
        found = [location(foreign, 0, 4, 9)] if foreign and line == 10 else [location(uri, 0, 4, 9)]
        send({"jsonrpc": "2.0", "id": ident, "result": found if line != 50 else None})
    elif method == "textDocument/references":
        extra = [location(option("foreign_uri"), 0, 4, 9)] if option("foreign_uri") else []
        send({"jsonrpc": "2.0", "id": ident, "result": [location(uri, 0, 4, 9), location(uri, 1, 0, 3), *extra]})
    elif method == "textDocument/hover":
        if params["position"]["line"] == 99:
            send({"jsonrpc": "2.0", "id": ident, "error": {"code": -32603, "message": "boom"}})
        else:
            send({"jsonrpc": "2.0", "id": ident, "result": {"contents": [{"language": "python", "value": "def x()"}, "opis"]}})
    elif method == "textDocument/documentSymbol":
        send({"jsonrpc": "2.0", "id": ident, "result": [{"name": "Outer", "kind": 5, "range": {"start": {"line": 0, "character": 0},
              "end": {"line": 4, "character": 0}}, "selectionRange": {"start": {"line": 0, "character": 6}, "end": {"line": 0, "character": 11}},
              "children": [{"name": "inner", "kind": 6, "detail": "(self)", "range": {"start": {"line": 1, "character": 0}, "end": {"line": 2, "character": 0}},
                            "selectionRange": {"start": {"line": 1, "character": 4}, "end": {"line": 1, "character": 9}}}]}]})
    elif method == "workspace/symbol":
        symbols = [{"name": params["query"], "kind": 12, "containerName": "mod", "location": location(next(iter(OPENED), "file:///none.py"), 0, 0, 3)}]
        if option("foreign_uri"):
            symbols.append({"name": params["query"] + "_foreign", "kind": 12, "containerName": "mod",
                            "location": location(option("foreign_uri"), 0, 0, 3)})
        send({"jsonrpc": "2.0", "id": ident, "result": symbols})
    elif method == "fake/state":
        send({"jsonrpc": "2.0", "id": ident, "result": {"answers": ANSWERS, "texts": list(OPENED.values()), "init": INIT.get("options")}})
    elif method == "shutdown":
        send({"jsonrpc": "2.0", "id": ident, "result": None})
    elif method == "exit":
        sys.exit(0)
    elif ident is not None:
        send({"jsonrpc": "2.0", "id": ident, "error": {"code": -32601, "message": "unknown"}})


def main() -> None:
    if len(sys.argv) > 1:
        with open(sys.argv[1], encoding="utf-8") as source:
            CONFIG.update(json.load(source))
    pidfile = option("child_pidfile")
    if pidfile:
        child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(90)"])
        with open(pidfile, "w", encoding="utf-8") as target:
            target.write(str(child.pid))
    while True:
        message = read()
        if message is None:
            return
        handle(message)


if __name__ == "__main__":
    main()

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
