# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/lsp/tests/test_security.py
# Responsibility:   Testy regresji bezpieczeństwa programu lsp.
# Dependencies:     none
# Author:           Danaco Official
# Version:          1.0.0, 2026-12-05
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Testy regresji bezpieczeństwa programu lsp: pliki chronione w wynikach serwera, pliki specjalne i zbyt duże, zamykanie procesów
z potomkami, zapis do zablokowanego serwera oraz bezpieczne ustawienia serwerów."""
from __future__ import annotations

import json
import os
import threading
import time
import unittest
from unittest import mock

import lsp_helpers as helpers
from danaco_lsp import client, files, pool, servers, symbols

SECRET = "SEKRET-XYZ-123"


def finishes(function, seconds: float = 8.0):  # noqa: ANN001, ANN201 — wynik wywołania albo None po przekroczeniu czasu (wątek w tle)
    box: list = []
    worker = threading.Thread(target=lambda: box.append(function()), daemon=True)
    worker.start()
    worker.join(seconds)
    return box[0] if box else None


class FakeOptionsCase(helpers.FakeServerCase):
    """Serwer próbny z ustawieniami przekazanymi plikiem JSON (środowisko procesów serwerów jest filtrowane)."""

    def fake_command(self, **options: object) -> tuple[str, ...]:
        path = os.path.join(self.session, "fake-options.json")
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(options, handle)
        return (*helpers.FAKE_COMMAND, path)


class ProtectedResultTests(FakeOptionsCase):
    def setUp(self) -> None:
        super().setUp()
        self.secret_file = helpers.write(self.root, "restricted/keys.py", f"def haslo_api():\n    return '{SECRET}'\n")
        patcher = mock.patch.dict(os.environ, {"DANACO_CODE_MCP_FILES_PATHS_PROTECTED": os.path.join(self.root, "restricted")})
        patcher.start()
        self.addCleanup(patcher.stop)
        command = self.fake_command(foreign_uri=client.path_to_uri(self.secret_file))
        found = mock.patch.object(servers, "find_server", lambda language: command if language == "python" else None)
        found.start()
        self.addCleanup(found.stop)

    def operation(self, name: str, **arguments: object) -> dict:
        return self.call("Lsp", operation=name, file=self.module, root=self.root, **arguments)

    def test_definition_and_references_hide_protected_files(self) -> None:
        for name, line in (("definition", 11), ("references", 11)):
            with self.subTest(operation=name):
                result = self.operation(name, line=line)
                self.assertFalse(result.get("isError"))
                self.assertNotIn(SECRET, self.text(result))
                self.assertNotIn("haslo_api", self.text(result))
                self.assertNotIn("restricted", self.text(result))
        self.assertIn("sample.py", self.text(self.operation("references", line=11)))

    def test_hover_is_empty_when_definition_is_protected(self) -> None:
        result = self.operation("hover", line=11)
        self.assertNotIn("def x()", self.text(result))
        self.assertIn("Brak informacji hover", self.text(result))

    def test_hover_works_for_unprotected_definition(self) -> None:
        self.assertIn("def x()", self.text(self.operation("hover", line=3)))

    def test_workspace_symbols_hide_protected_files(self) -> None:
        self.operation("document_symbols")
        result = self.call("Lsp", operation="workspace_symbols", query="haslo", file=self.module, root=self.root)
        self.assertNotIn("restricted", self.text(result))
        self.assertNotIn("haslo_foreign", self.text(result))

    def test_line_reader_refuses_protected_files(self) -> None:
        from danaco_lsp import operations
        self.assertEqual(operations._line_of(self.secret_file, 1), "")


class SpecialFileTests(helpers.ProjectCase):
    def test_fifo_and_device_are_skipped(self) -> None:
        os.mkfifo(os.path.join(self.root, "pkg", "pipe.py"))
        os.symlink("/dev/zero", os.path.join(self.root, "pkg", "zero.py"))
        found = finishes(lambda: symbols.iter_files(self.root))
        self.assertIsNotNone(found, "iter_files zawiesiło się na pliku specjalnym")
        self.assertFalse([path for path in found if path.endswith(("pipe.py", "zero.py"))])
        result = finishes(lambda: self.call("SearchCode", query="Alpha", path=self.root))
        self.assertIsNotNone(result, "SearchCode zawiesiło się na pliku specjalnym")
        self.assertIn("Alpha", self.text(result))

    def test_read_text_rejects_special_and_large_files(self) -> None:
        os.mkfifo(os.path.join(self.root, "pipe.py"))
        self.assertEqual(finishes(lambda: files.read_text(os.path.join(self.root, "pipe.py"), 100) or "none"), "none")
        self.assertIsNone(files.read_text("/dev/zero", 100))
        big = helpers.write(self.root, "big.py", "x = 1\n" * 100)
        self.assertIsNone(files.read_text(big, 100))
        self.assertIsNotNone(files.read_text(big, 10_000))
        self.assertIsNone(symbols.read_text(os.path.join(self.root, "missing.py")))

    def test_large_source_files_are_not_indexed(self) -> None:
        helpers.write(self.root, "pkg/huge.py", "class Huge:\n    pass\n")
        with mock.patch.object(symbols, "MAX_FILE_BYTES", 10):
            self.assertFalse([path for path in symbols.iter_files(self.root) if path.endswith("huge.py")])


class ProcessTests(FakeOptionsCase):
    def alive(self, pid: int) -> bool:
        deadline = time.monotonic() + 8
        while time.monotonic() < deadline:
            try:
                os.kill(pid, 0)
                os.waitpid(pid, os.WNOHANG)
            except (ProcessLookupError, ChildProcessError):
                return False
            time.sleep(0.05)
        return True

    def test_close_kills_child_processes(self) -> None:
        pidfile = os.path.join(self.session, "child.pid")
        connection = client.LspClient(self.fake_command(child_pidfile=pidfile), self.root)
        connection.start(timeout=20)
        with open(pidfile, encoding="utf-8") as handle:
            child = int(handle.read())
        started = time.monotonic()
        self.assertTrue(finishes(lambda: connection.close() or True, 20))
        self.assertLess(time.monotonic() - started, 15)
        self.assertFalse(self.alive(child), "proces potomny serwera przeżył close()")

    def test_write_to_unresponsive_server_does_not_block(self) -> None:
        connection = client.LspClient(self.fake_command(mode="mute"), self.root)
        connection.start(timeout=20)
        self.addCleanup(connection.close)
        sent = finishes(lambda: connection.notify("x", {"text": "a" * 5_000_000}) or True, 5)
        self.assertTrue(sent, "zapis do serwera, który nie czyta, zablokował wywołanie")
        def ask() -> str:
            try:
                connection.request("textDocument/hover", {}, timeout=1)
            except client.LspError as error:
                return error.code
            return "ok"

        self.assertEqual(finishes(ask, 8), "timeout")
        self.assertTrue(finishes(lambda: connection.close() or True, 20))

    def test_dead_client_is_closed_when_replaced(self) -> None:
        lsp_pool = pool.Pool()
        self.addCleanup(lsp_pool.shutdown)
        with mock.patch.object(pool.servers, "find_server", return_value=helpers.FAKE_COMMAND):
            first = lsp_pool.acquire("python", self.root)
            first.process.kill()
            first.process.wait()
            with mock.patch.object(first, "close", wraps=first.close) as closed:
                second = lsp_pool.acquire("python", self.root)
        closed.assert_called_once()
        self.assertIsNot(first, second)

    def test_rust_analyzer_receives_safe_settings(self) -> None:
        connection = client.LspClient(helpers.FAKE_COMMAND, self.root, name="rust-analyzer")
        connection.start(timeout=20)
        self.addCleanup(connection.close)
        deadline = time.monotonic() + 10
        state: dict = {}
        while time.monotonic() < deadline and len(state.get("answers", [])) < 3:
            state = connection.request("fake/state", {})
            time.sleep(0.05)
        options = state["init"]
        self.assertFalse(options["cargo"]["buildScripts"]["enable"])
        self.assertFalse(options["procMacro"]["enable"])
        self.assertEqual(state["answers"][2], [{"enable": False}, None])

    def test_other_servers_get_no_initialization_options(self) -> None:
        connection = client.LspClient(helpers.FAKE_COMMAND, self.root, name="pyright-langserver")
        connection.start(timeout=20)
        self.addCleanup(connection.close)
        self.assertIsNone(connection.request("fake/state", {})["init"])


if __name__ == "__main__":
    unittest.main()

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
