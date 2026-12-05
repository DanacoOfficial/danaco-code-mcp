# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/lsp/tests/test_client_pool.py
# Responsibility:   Testy klienta LSP (ramki, żądania, dokumenty, diagnostyka, awarie) i puli procesów (ponowne użycie, wygaszanie, limit).
# Dependencies:     none
# Author:           Danaco Official
# Version:          1.0.0, 2026-12-05
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Testy klienta LSP (ramki, żądania, dokumenty, diagnostyka, awarie) i puli procesów (ponowne użycie, wygaszanie, limit)."""
from __future__ import annotations

import io
import os
import sys
import time
import unittest
from unittest import mock

import lsp_helpers as helpers
from danaco_lsp import client, pool, servers


class FramingTests(unittest.TestCase):
    def test_roundtrip(self) -> None:
        message = {"jsonrpc": "2.0", "id": 1, "method": "x", "params": {"tekst": "zażółć"}}
        self.assertEqual(client.read_message(io.BytesIO(client.encode(message) + client.encode({"id": 2}))), message)

    def test_stream_edge_cases(self) -> None:
        self.assertIsNone(client.read_message(io.BytesIO(b"")))
        self.assertIsNone(client.read_message(io.BytesIO(b"Content-Length: 50\r\n\r\nshort")))
        self.assertEqual(client.read_message(io.BytesIO(b"X-Other: 1\r\n\r\n")), {})
        self.assertEqual(client.read_message(io.BytesIO(b"Content-Length: 5\r\n\r\n{abc}")), {})
        self.assertEqual(client.read_message(io.BytesIO(b"Content-Length: 2\r\n\r\n[]")), {})

    def test_uris(self) -> None:
        uri = client.path_to_uri("/tmp/a b/ż.py")
        self.assertTrue(uri.startswith("file:///tmp/a%20b/"))
        self.assertEqual(client.uri_to_path(uri), "/tmp/a b/ż.py")
        self.assertEqual(client.uri_to_path("plain"), "plain")


class ClientTests(helpers.ProjectCase):
    def make(self) -> client.LspClient:
        connection = client.LspClient(helpers.FAKE_COMMAND, self.root)
        connection.start(timeout=20)
        self.addCleanup(connection.close)
        return connection

    def test_initialize_and_requests(self) -> None:
        connection = self.make()
        self.assertTrue(connection.alive)
        self.assertEqual(connection.name, "python3" if os.path.basename(sys.executable) == "python3" else os.path.basename(sys.executable))
        self.assertTrue(connection.capabilities["hoverProvider"])
        result = connection.request("textDocument/documentSymbol", {"textDocument": {"uri": "file:///x.py"}})
        self.assertEqual(result[0]["name"], "Outer")

    def test_server_requests_are_answered(self) -> None:
        connection = self.make()
        deadline = time.time() + 10
        answers: list = []
        while time.time() < deadline and len(answers) < 2:
            answers = connection.request("fake/state", {})["answers"]
            time.sleep(0.05)
        self.assertEqual(answers[0], [None, None])
        self.assertIsNone(answers[1])

    def test_sync_document_open_change_and_diagnostics(self) -> None:
        connection = self.make()
        uri = connection.sync_document(self.module, "python")
        items = connection.diagnostics(uri, 10)
        self.assertEqual(items[0]["message"], "uwaga")
        self.assertEqual(connection.sync_document(self.module, "python"), uri)
        with open(self.module, "a", encoding="utf-8") as handle:
            handle.write("# zmiana\n")
        connection.sync_document(self.module, "python")
        self.assertEqual(connection.diagnostics(uri, 10), [])
        texts = connection.request("fake/state", {})["texts"]
        self.assertTrue(texts[0].endswith("# zmiana\n"))

    def test_diagnostics_timeout_returns_empty(self) -> None:
        connection = self.make()
        self.assertEqual(connection.diagnostics("file:///never.py", 0.2), [])

    def test_pull_diagnostics_when_supported(self) -> None:
        connection = self.make()
        connection.capabilities["diagnosticProvider"] = {"interFileDependencies": False}
        with mock.patch.object(connection, "request", return_value={"kind": "full", "items": [{"message": "pull"}]}):
            self.assertEqual(connection.diagnostics("file:///x.py", 1), [{"message": "pull"}])
        with mock.patch.object(connection, "request", side_effect=client.LspError("nie")):
            self.assertEqual(connection.diagnostics("file:///never.py", 0.1), [])

    def test_error_response_and_timeout(self) -> None:
        connection = self.make()
        with self.assertRaises(client.LspError) as caught:
            connection.request("textDocument/hover", {"textDocument": {"uri": "file:///x"}, "position": {"line": 99, "character": 0}})
        self.assertEqual((caught.exception.code, str(caught.exception)), ("invalid_argument", "boom"))
        with self.assertRaises(client.LspError) as caught:
            connection.request("textDocument/definition", {"textDocument": {"uri": "file:///x"}, "position": {"line": 77, "character": 0}}, 0.3)
        self.assertEqual(caught.exception.code, "timeout")

    def test_unknown_method_error(self) -> None:
        with self.assertRaises(client.LspError):
            self.make().request("nieznana/metoda", {})

    def test_crash_during_initialize(self) -> None:
        with mock.patch.dict(os.environ, {"FAKE_MODE": "crash"}):
            connection = client.LspClient(helpers.FAKE_COMMAND, self.root)
            connection.start(timeout=20)
        self.addCleanup(connection.close)
        deadline = time.time() + 10
        while connection.alive and time.time() < deadline:
            time.sleep(0.05)
        with self.assertRaises(client.LspError) as caught:
            connection.request("textDocument/hover", {})
        self.assertEqual(caught.exception.code, "not_found")

    def test_request_to_stopped_client(self) -> None:
        connection = client.LspClient(helpers.FAKE_COMMAND, self.root)
        with self.assertRaises(client.LspError):
            connection.request("x", {})

    def test_close_is_idempotent(self) -> None:
        connection = self.make()
        connection.close()
        connection.close()
        self.assertFalse(connection.alive)

    def test_initialize_timeout_closes_process(self) -> None:
        connection = client.LspClient((sys.executable, "-c", "import time; time.sleep(30)"), self.root)
        with self.assertRaises(client.LspError) as caught:
            connection.start(timeout=0.3)
        self.assertEqual(caught.exception.code, "timeout")
        self.assertFalse(connection.alive)

    def test_write_failure_is_reported(self) -> None:
        connection = self.make()
        connection.process.stdin.close()
        with self.assertRaises(client.LspError):
            connection.notify("x", {})


class PoolTests(helpers.FakeServerCase):
    def test_reuse_and_active(self) -> None:
        first = self.pool.acquire("python", self.root)
        self.assertIs(self.pool.acquire("python", self.root), first)
        self.assertEqual(self.pool.active(), [("python", self.root, first.name)])

    def test_restart_after_death(self) -> None:
        first = self.pool.acquire("python", self.root)
        first.close()
        second = self.pool.acquire("python", self.root)
        self.assertIsNot(first, second)
        self.assertTrue(second.alive)

    def test_missing_server(self) -> None:
        with self.assertRaises(client.LspError) as caught:
            self.pool.acquire("go", self.root)
        self.assertEqual(caught.exception.code, "not_found")

    def test_capacity_evicts_least_recently_used(self) -> None:
        second, third = self.root + "-b", self.root + "-c"
        os.makedirs(second)
        os.makedirs(third)
        with mock.patch.dict(os.environ, {pool.MAX_VARIABLE: "2"}):
            a = self.pool.acquire("python", self.root)
            b = self.pool.acquire("python", second)
            a.last_used = time.monotonic() - 100
            self.pool.acquire("python", third)
        self.assertFalse(a.alive)
        self.assertTrue(b.alive)
        self.assertEqual(len(self.pool.active()), 2)

    def test_reap_idle_and_dead(self) -> None:
        current = self.pool.acquire("python", self.root)
        self.assertEqual(self.pool.reap(), 0)
        with mock.patch.dict(os.environ, {pool.IDLE_VARIABLE: "10"}):
            self.assertEqual(self.pool.reap(time.monotonic() + 60), 1)
        self.assertFalse(current.alive)
        self.assertEqual(self.pool.active(), [])
        dead = self.pool.acquire("python", self.root)
        dead.close()
        self.assertEqual(self.pool.reap(), 1)

    def test_reaper_thread_closes_idle_server(self) -> None:
        with mock.patch.dict(os.environ, {pool.IDLE_VARIABLE: "1"}):
            current = self.pool.acquire("python", self.root)
            deadline = time.time() + 15
            while current.alive and time.time() < deadline:
                time.sleep(0.1)
        self.assertFalse(current.alive)

    def test_settings_and_shutdown(self) -> None:
        self.assertEqual((pool.idle_seconds(), pool.max_servers()), (pool.DEFAULT_IDLE_S, pool.DEFAULT_MAX))
        with mock.patch.dict(os.environ, {pool.IDLE_VARIABLE: "x", pool.MAX_VARIABLE: "0"}):
            self.assertEqual((pool.idle_seconds(), pool.max_servers()), (pool.DEFAULT_IDLE_S, 1))
        current = self.pool.acquire("python", self.root)
        self.pool.shutdown()
        self.assertFalse(current.alive)
        self.pool.shutdown()


class ServerCatalogTests(unittest.TestCase):
    def test_languages(self) -> None:
        self.assertEqual(servers.language_for("a/b.PY"), "python")
        self.assertEqual(servers.language_for("x.tsx"), "typescript")
        self.assertEqual(servers.language_id("x.tsx", "typescript"), "typescriptreact")
        self.assertEqual(servers.language_id("x.ts", "typescript"), "typescript")
        self.assertIsNone(servers.language_for("notes.txt"))

    def test_find_server_uses_which_and_switch(self) -> None:
        with mock.patch("shutil.which", side_effect=lambda name: "/bin/" + name if name == "pylsp" else None):
            self.assertEqual(servers.find_server("python"), ("/bin/pylsp",))
            self.assertIsNone(servers.find_server("go"))
            self.assertEqual(servers.availability()["python"], "pylsp")
        with mock.patch("shutil.which", return_value="/bin/gopls"):
            self.assertEqual(servers.find_server("go"), ("/bin/gopls",))
            with mock.patch.dict(os.environ, {servers.SERVERS_VARIABLE: "off"}):
                self.assertIsNone(servers.find_server("go"))
            self.assertIsNone(servers.find_server("cobol"))

    def test_project_root(self) -> None:
        with helpers.tempfile.TemporaryDirectory() as base:
            base = os.path.realpath(base)
            nested = helpers.write(base, "a/b/c.py", "x = 1\n")
            self.assertEqual(servers.project_root(nested), os.path.dirname(nested))
            helpers.write(base, "a/package.json", "{}")
            self.assertEqual(servers.project_root(nested), os.path.join(base, "a"))
            self.assertEqual(servers.project_root(os.path.join(base, "a", "b")), os.path.join(base, "a"))


if __name__ == "__main__":
    unittest.main()

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
