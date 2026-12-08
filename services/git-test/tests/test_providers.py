# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/git-test/tests/test_providers.py
# Responsibility:   Tests of the program providers: local, remote with a replaced connection, chain and the missing program error.
# Dependencies:     danaco_git_test/providers.py
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Testy dostawcy programów: lokalny (katalog i PATH), zdalny (odpowiedzi serwera MCP podstawione w miejscu otwarcia połączenia), łańcuch i jawny błąd braku programu."""
import io
import json
import os
import stat
import tempfile
import unittest

import support
from danaco_git_test.providers import LocalProvider, ProgramMissing, ProviderChain, ProviderError, RemoteProvider


class FakeReply(io.BytesIO):
    def __init__(self, body, headers=None):
        super().__init__((body if isinstance(body, str) else json.dumps(body)).encode("utf-8"))
        self.headers = headers or {}

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()


class FakeServer:
    """Zastępnik serwera MCP: zapisuje wywołania i odpowiada na initialize oraz tools/call."""

    def __init__(self, tool_result):
        self.calls, self.tool_result = [], tool_result

    def __call__(self, request, timeout=0):
        message = json.loads(request.data)
        self.calls.append((message["method"], message.get("params"), dict(request.header_items())))
        if message["method"] == "initialize":
            return FakeReply({"jsonrpc": "2.0", "id": message["id"], "result": {}}, {"Mcp-Session-Id": "s1"})
        if message["method"] == "tools/call":
            return FakeReply("event: message\ndata: " + json.dumps({"jsonrpc": "2.0", "id": message["id"], "result": self.tool_result}) + "\n\n")
        return FakeReply("")


class LocalTests(unittest.TestCase):
    def test_program_from_the_configured_directory_runs_and_missing_program_gives_an_instruction(self):
        with tempfile.TemporaryDirectory() as directory:
            script = os.path.join(directory, "tool-x")
            with open(script, "w", encoding="utf-8") as stream:
                stream.write("#!/bin/sh\necho hello $1\n")
            os.chmod(script, os.stat(script).st_mode | stat.S_IXUSR)
            provider = LocalProvider([directory])
            self.assertEqual(provider.run("tool-x", ["a"], directory).stdout.strip(), "hello a")
            with self.assertRaises(ProgramMissing) as raised:
                provider.run("no-such-program-zz", [], directory)
            self.assertIn("DANACO_CODE_MCP_GIT_TEST_PROGRAMS_DIR", str(raised.exception))
            self.assertIn("DANACO_CODE_MCP_GIT_TEST_REMOTE_URL", str(raised.exception))

    def test_timeout_is_a_provider_error(self):
        with self.assertRaises(ProviderError):
            LocalProvider([], 1).run("sleep", ["5"], "/", timeout=1)


class RemoteTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.token = os.path.join(self.directory.name, "token")
        with open(self.token, "w", encoding="utf-8") as stream:
            stream.write("sekret-testowy\n")

    def provider(self, result):
        server = FakeServer(result)
        return RemoteProvider("https://mcp.example.org/mcp", self.token, "ProgramsRun", 30, server), server

    def test_files_are_sent_and_output_files_are_received_with_the_token_only_in_the_header(self):
        provider, server = self.provider(support.programs_run_result(3, "ok", "", {"out/r.json": b"{}", "a.sql": b"select 1;"}))
        done = provider.run("squawk", ["a.sql"], "/", files={"a.sql": b"select 1;"})
        self.assertEqual((done.code, done.stdout, done.files, done.source), (3, "ok", {"out/r.json": b"{}"}, "remote"))
        method, params, headers = server.calls[-1]
        self.assertEqual((method, params["name"], sorted(params["arguments"])), ("tools/call", "ProgramsRun", ["command", "timeout_s"]))
        self.assertIn("squawk a.sql", params["arguments"]["command"].splitlines())
        self.assertGreaterEqual(params["arguments"]["timeout_s"], 10)
        self.assertEqual(headers["Authorization"], "Bearer sekret-testowy")
        self.assertNotIn("sekret-testowy", json.dumps([call[1] for call in server.calls]))
        self.assertEqual([call[0] for call in server.calls[:2]], ["initialize", "notifications/initialized"])

    def test_unknown_program_on_the_server_is_missing(self):
        blocked = {"isError": True, "content": [{"type": "text", "text": "Polecenie używa programów spoza przydziału profilu: nope."}],
                   "structuredContent": {"type": "blocked", "message": "Polecenie używa programów spoza przydziału profilu: nope.", "durationMs": 0, "truncated": False}}
        for result in (blocked, support.programs_run_result(127, "", "bash: nope: command not found")):
            provider, _ = self.provider(result)
            with self.assertRaises(ProgramMissing):
                provider.run("nope", [], "/")

    def test_answers_that_cannot_be_trusted_are_provider_errors(self):
        too_big = {"big.sql": b"x" * 30000}
        cases = [(support.programs_run_result(0, "x" * 10, "", None, True), {}), ({"content": [{"type": "text", "text": "{}"}], "structuredContent": {"type": "error", "message": "brak"}}, {}),
                 (support.programs_run_result(), too_big), (support.programs_run_result(), {"../x": b"1"}), (support.programs_run_result(), {"/etc/x": b"1"})]
        for result, files in cases:
            provider, _ = self.provider(result)
            with self.assertRaises(ProviderError):
                provider.run("tool", [], "/", files=files)

    def test_empty_token_file_is_reported(self):
        with open(self.token, "w", encoding="utf-8") as stream:
            stream.write("\n")
        provider, _ = self.provider({})
        with self.assertRaises(ProviderError):
            provider.run("x", [], "/")


class ChainTests(unittest.TestCase):
    def test_local_program_never_goes_to_the_remote_and_missing_everywhere_is_an_error(self):
        def refuse(*arguments, **keywords):
            raise AssertionError("wywołanie zdalne")
        chain = ProviderChain(LocalProvider([]), RemoteProvider("https://mcp.example.org/mcp", "/nonexistent", opener=refuse))
        self.assertEqual(chain.run("echo", ["x"], "/").stdout.strip(), "x")
        with self.assertRaises(ProgramMissing) as raised:
            ProviderChain(LocalProvider([]), None).run("no-such-program-zz", [], "/")
        self.assertIn("nieskonfigurowany", str(raised.exception))

    def test_unavailable_locally_goes_to_the_remote(self):
        with tempfile.TemporaryDirectory() as directory:
            token = os.path.join(directory, "t")
            with open(token, "w", encoding="utf-8") as stream:
                stream.write("x")
            server = FakeServer(support.programs_run_result(0, "r", ""))
            chain = ProviderChain(LocalProvider([]), RemoteProvider("https://h/mcp", token, opener=server))
            self.assertEqual(chain.run("no-such-program-zz", [], "/").source, "remote")


if __name__ == "__main__":
    unittest.main()

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
