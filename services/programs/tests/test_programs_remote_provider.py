#!/usr/bin/env python3
# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/programs/tests/test_programs_remote_provider.py
# Responsibility:   Contract test of the git-test remote provider against the real ProgramsRun tool of the Programs server.
# Dependencies:     services/programs/tests/programs_support.py, services/programs/tests/test_programs_run_view.py, services/git-test/src/danaco_git_test/providers.py
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Zgodność dostawcy zdalnego programu git-test z prawdziwym narzędziem ProgramsRun: argumenty dostawcy spełniają schemat wejścia narzędzia z `tools/list`, a wywołania
przechodzą przez serwer Programs w trybie local (stdio, bez nexusa): kod wyjścia, stdout, stderr, pliki wejściowe i wynikowe, brak programu, polecenie zablokowane przez przydział
i wynik obcięty. Zastępnik HTTP przekazuje żądania JSON-RPC dostawcy do procesu serwera."""
from __future__ import annotations

import io
import json
import sys
import tempfile
import unittest
from pathlib import Path

import programs_support as support
from test_programs_run_view import RunServer

sys.path.insert(0, str(support.ROOT / "services" / "git-test" / "src"))
from danaco_git_test.providers import ProgramMissing, ProviderError, RemoteProvider  # noqa: E402

TYPES = {"string": str, "integer": int, "boolean": bool, "array": list}


class Reply(io.BytesIO):
    """Klasa Reply jest odpowiedzią HTTP zastępnika: treść JSON i nagłówki."""

    def __init__(self, body: dict, headers: dict | None = None) -> None:
        super().__init__(json.dumps(body).encode("utf-8"))
        self.headers = headers or {}

    def __enter__(self) -> Reply:
        return self

    def __exit__(self, *arguments: object) -> None:
        self.close()


class ServerOpener:
    """Klasa ServerOpener zastępuje połączenie HTTP: wywołania narzędzi trafiają do procesu serwera Programs, reszta dostaje pustą odpowiedź."""

    def __init__(self, server: RunServer) -> None:
        self.server = server
        self.calls: list[dict] = []

    def __call__(self, request, timeout=0) -> Reply:  # noqa: ANN001
        message = json.loads(request.data)
        if message["method"] == "initialize":
            return Reply({"jsonrpc": "2.0", "id": message["id"], "result": {}}, {"Mcp-Session-Id": "s1"})
        if message["method"] != "tools/call":
            return Reply({})
        self.calls.append(message["params"])
        result = self.server.client.call(message["params"]["name"], message["params"]["arguments"])["result"]
        return Reply({"jsonrpc": "2.0", "id": message["id"], "result": result})


def violations(schema: dict, arguments: dict) -> list[str]:
    """Funkcja zwraca naruszenia schematu wejścia przez argumenty: brak pola wymaganego, pole spoza schematu, zły typ, długość albo zakres."""
    problems = [f"brak pola {name}" for name in schema.get("required", []) if name not in arguments]
    for name, value in arguments.items():
        rule = schema["properties"].get(name)
        if rule is None:
            problems.append(f"pole {name} spoza schematu")
            continue
        if not isinstance(value, TYPES[rule["type"]]) or isinstance(value, bool) != (rule["type"] == "boolean"):
            problems.append(f"pole {name}: zły typ")
        elif "maxLength" in rule and len(value) > rule["maxLength"]:
            problems.append(f"pole {name}: za długie")
        elif "minimum" in rule and value < rule["minimum"]:
            problems.append(f"pole {name}: poniżej minimum")
    return problems


class RemoteProviderContract(unittest.TestCase):
    def setUp(self) -> None:
        self.directory = tempfile.TemporaryDirectory(prefix="remote-provider-")
        self.addCleanup(self.directory.cleanup)
        self.tmp = self.directory.name
        token = Path(self.tmp) / "token"
        token.write_text("token-testowy\n", encoding="utf-8")
        self.token = str(token)

    def provider(self, assignment: dict | None = None) -> tuple[RemoteProvider, ServerOpener, RunServer]:
        server = RunServer(self.tmp, assignment=assignment)
        self.addCleanup(server.close)
        opener = ServerOpener(server)
        return RemoteProvider("https://mcp.example.org/mcp", self.token, "ProgramsRun", 120, opener), opener, server

    def test_arguments_satisfy_the_input_schema_of_the_tool(self) -> None:
        provider, _, server = self.provider()
        tool = next(item for item in server.client.request("tools/list")["result"]["tools"] if item["name"] == "ProgramsRun")
        for program, arguments, files in (("squawk", ["a.sql"], {"a.sql": b"select 1;"}), ("gitleaks", ["detect", "--no-git"], {}), ("tool", ["x y", "'z'"], {"d/e.txt": b"\x00\xff"})):
            self.assertEqual([], violations(tool["inputSchema"], provider.remote_arguments(program, arguments, files, 5)), program)

    def test_exit_code_streams_and_files_round_trip_through_the_real_tool(self) -> None:
        provider, opener, _ = self.provider()
        done = provider.run("sh", ["-c", "cat in/x.txt; printf err >&2; mkdir -p out; printf data > out/made.txt; exit 3"], self.tmp, files={"in/x.txt": b"abc"})
        self.assertEqual((3, "abc", "err", {"out/made.txt": b"data"}, "remote"), (done.code, done.stdout, done.stderr, done.files, done.source))
        self.assertEqual(["ProgramsRun"], [call["name"] for call in opener.calls])

    def test_program_without_output_and_zero_exit(self) -> None:
        provider, _, _ = self.provider()
        done = provider.run("true", [], self.tmp)
        self.assertEqual((0, "", "", {}), (done.code, done.stdout, done.stderr, done.files))

    def test_missing_program_and_blocked_program_are_missing(self) -> None:
        provider, _, _ = self.provider()
        with self.assertRaises(ProgramMissing):
            provider.run("no-such-program-danaco", [], self.tmp)
        restricted, _, _ = self.provider({"categories": ["data"], "all": False})
        with self.assertRaises(ProgramMissing):
            restricted.run("ffmpeg9", ["-version"], self.tmp)

    def test_truncated_output_is_a_provider_error(self) -> None:
        provider, _, _ = self.provider()
        with self.assertRaises(ProviderError):
            provider.run("sh", ["-c", "head -c 400000 /dev/zero | tr '\\0' a"], self.tmp)


if __name__ == "__main__":
    unittest.main()

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
