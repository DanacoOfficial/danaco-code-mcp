# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/git-test/tests/test_standalone_mode.py
# Responsibility:   Integration tests of the verification engine on a host without the program catalog: no PATH programs, no program directory, optionally only a remote MCP server.
# Dependencies:     danaco_git_test/engine.py, danaco_git_test/cli.py, danaco_git_test/providers.py
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Testy integracyjne trybu bez dostępu do katalogu programów Danaco: PATH zawiera wyłącznie git, żadne zmienne `DANACO_CODE_MCP_GIT_TEST_*` nie wskazują programów, a serwer MCP jest
zastąpiony zapisującym wywołania zastępnikiem. Test sprawdza trzy zachowania: obszary w czystym Pythonie działają, obszary wymagające programów kończą się jawnym błędem z instrukcją
(brak programu nie jest ciszą ani wyjątkiem), a program brakujący lokalnie jest uruchamiany na serwerze zdalnym."""
import contextlib
import io
import json
import os
import shutil
import tempfile
import unittest
from unittest import mock

import support
from danaco_git_test import cli, engine
from danaco_git_test.providers import LocalProvider, ProviderChain, RemoteProvider
from danaco_git_test.settings import Settings
from test_providers import FakeServer

PYTHON_ONLY_AREAS = ("conflicts", "config", "rules-length", "rules-directories", "rules-graph", "rules-comments")
CONFLICT = "<<<<<<< HEAD\nx = 1\n=======\nx = 2\n>>>>>>> topic\n"


class StandaloneMode(support.Repository):
    def setUp(self) -> None:
        super().setUp()
        self.bare = tempfile.TemporaryDirectory(prefix="bare-path-")
        self.addCleanup(self.bare.cleanup)
        os.symlink(shutil.which("git") or "git", os.path.join(self.bare.name, "git"))
        cleaned = {key: value for key, value in os.environ.items() if not key.startswith("DANACO_CODE_MCP_GIT_TEST_")}
        patcher = mock.patch.dict(os.environ, {**cleaned, "PATH": self.bare.name, "DANACO_CODE_MCP_GIT_TEST_EXECUTION_PLACE": "machine"}, clear=True)
        patcher.start()
        self.addCleanup(patcher.stop)

    def run_engine(self, areas, **keywords):
        return engine.run(self.root, scope="full", areas=list(areas), settings=Settings.from_environment(), **keywords)

    def test_python_only_areas_run_without_any_program(self):
        self.write("a.py", "x = 1\n")
        report = self.run_engine(PYTHON_ONLY_AREAS)
        self.assertEqual(sorted({result.status for result in report.results}), ["ok"])
        self.write("b.py", CONFLICT)
        broken = self.run_engine(["conflicts"])
        self.assertEqual([item.rule for result in broken.results for item in result.findings], ["conflict.marker"] * 3)

    def test_area_that_needs_a_program_fails_with_an_instruction(self):
        self.write("a.py", "x = 1\n")
        report = self.run_engine(["secrets"])
        self.assertFalse(report.passed)
        self.assertEqual([result.status for result in report.results], ["missing"])
        text = " ".join(report.results[0].detail)
        self.assertIn("DANACO_CODE_MCP_GIT_TEST_PROGRAMS_DIR", text)
        self.assertIn("DANACO_CODE_MCP_GIT_TEST_REMOTE_URL", text)

    def test_cli_exits_with_code_one_and_prints_the_instruction(self):
        self.write("a.py", "x = 1\n")
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = cli.main(["--path", self.root, "--areas", "secrets", "--format", "json"])
        self.assertEqual(code, 1)
        document = json.loads(out.getvalue())
        self.assertFalse(document["passed"])
        self.assertIn("DANACO_CODE_MCP_GIT_TEST_REMOTE_URL", json.dumps(document, ensure_ascii=False))

    def test_remote_server_runs_the_program_that_is_missing_locally(self):
        self.write("a.py", "x = 1\n")
        token = os.path.join(self.bare.name, "token")
        with open(token, "w", encoding="utf-8") as stream:
            stream.write("token-testowy\n")
        server = FakeServer(support.programs_run_result())
        chain = ProviderChain(LocalProvider([]), RemoteProvider("https://mcp.example.org/mcp", token, opener=server))
        report = self.run_engine(["secrets"], providers=chain)
        self.assertTrue(report.passed)
        calls = [call for call in server.calls if call[0] == "tools/call"]
        self.assertEqual([call[1]["arguments"]["command"].splitlines()[0].split()[0] for call in calls], ["gitleaks"])

    def test_remote_failure_is_reported_as_failed_step_and_not_as_exception(self):
        self.write("a.py", "x = 1\n")
        chain = ProviderChain(LocalProvider([]), RemoteProvider("https://mcp.example.org/mcp", os.path.join(self.bare.name, "no-token")))
        report = self.run_engine(["secrets"], providers=chain)
        self.assertFalse(report.passed)
        self.assertIn("token", " ".join(report.results[0].detail))


if __name__ == "__main__":
    unittest.main()

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
