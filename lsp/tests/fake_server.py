# Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official
"""Minimalny serwer LSP po stdio używany w testach: stałe odpowiedzi, diagnostyka po otwarciu dokumentu, tryby awarii (FAKE_MODE)."""
from __future__ import annotations

import json
import os
import sys

OPENED: dict[str, str] = {}
ANSWERS: list[object] = []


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
        send({"jsonrpc": "2.0", "id": ident, "result": {"capabilities": {"hoverProvider": True}}})
        if os.environ.get("FAKE_MODE") == "crash":
            sys.exit(3)
    elif method == "initialized":
        send({"jsonrpc": "2.0", "id": 900, "method": "workspace/configuration", "params": {"items": [{}, {}]}})
        send({"jsonrpc": "2.0", "id": 901, "method": "window/workDoneProgress/create", "params": {"token": 1}})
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
        send({"jsonrpc": "2.0", "id": ident, "result": [location(uri, 0, 4, 9)] if line != 50 else None})
    elif method == "textDocument/references":
        send({"jsonrpc": "2.0", "id": ident, "result": [location(uri, 0, 4, 9), location(uri, 1, 0, 3)]})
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
        send({"jsonrpc": "2.0", "id": ident, "result": [{"name": params["query"], "kind": 12, "containerName": "mod",
                                                          "location": location(next(iter(OPENED), "file:///none.py"), 0, 0, 3)}]})
    elif method == "fake/state":
        send({"jsonrpc": "2.0", "id": ident, "result": {"answers": ANSWERS, "texts": list(OPENED.values())}})
    elif method == "shutdown":
        send({"jsonrpc": "2.0", "id": ident, "result": None})
    elif method == "exit":
        sys.exit(0)
    elif ident is not None:
        send({"jsonrpc": "2.0", "id": ident, "error": {"code": -32601, "message": "unknown"}})


def main() -> None:
    while True:
        message = read()
        if message is None:
            return
        handle(message)


if __name__ == "__main__":
    main()
