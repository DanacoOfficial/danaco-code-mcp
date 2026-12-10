# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           git/tests/test_git_test_tool.py
# Responsibility:   Tests of the GitTest MCP tool in the git program.
# Dependencies:     git/danaco_git/git_test_tool.py, danaco_git_test
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Testy narzędzia GitTest: rejestracja w grupie narzędzi git, wykaz obszarów, weryfikacja repozytorium próbnego z ustaleniem w dokładnym miejscu, błąd zakresu
oraz akcje przebiegów (dziennik, status, stronicowane ustalenia, przebieg w tle, wariant vm bez gniazda brokera i z niedozwolonymi polami, niedostępny wariant github, nieznany przebieg)."""
from __future__ import annotations

import json
import os
import tempfile
import time
from unittest import mock

from git_helpers import RepoCase, write, git


class GitTestToolTests(RepoCase):
    def setUp(self) -> None:
        super().setUp()
        self.runs = tempfile.TemporaryDirectory()
        self.addCleanup(self.runs.cleanup)
        self.socket = os.path.join(self.runs.name, "broker.sock")
        patcher = mock.patch.dict(os.environ, {"DANACO_CODE_MCP_GIT_TEST_RUNS_DIR": self.runs.name, "DANACO_CODE_MCP_CORE_STRUCTURED_OUTPUT": "1",
                                               "DANACO_CODE_MCP_GIT_TEST_BROKER_SOCKET": self.socket})
        patcher.start()
        self.addCleanup(patcher.stop)

    def call(self, **arguments: object) -> dict:
        """Wywołuje GitTest bez domyślnego pola repo (narzędzie przyjmuje path)."""
        self._id += 1
        self.server.handle({"jsonrpc": "2.0", "id": self._id, "method": "tools/call", "params": {"name": "GitTest", "arguments": arguments}}, sync=True)
        return [m for m in self.messages if m.get("id") == self._id][0]["result"]

    def test_tool_is_registered_in_the_git_group_with_the_documented_parameters(self) -> None:
        from danaco_git import tools
        definition = tools.tool_definitions()["GitTest"]
        self.assertEqual(sorted(definition.properties), ["action", "area", "areas", "background", "follow_commits", "format", "limit", "mode", "offset", "path", "rule", "run_id",
                                                         "scope", "severity", "variant"])
        self.assertEqual(definition.properties["variant"]["enum"], ["vm", "github"])
        self.assertEqual(definition.properties["action"]["enum"], ["run", "status", "results", "stop", "resume", "list"])
        self.assertEqual(definition.properties["mode"]["enum"], ["check", "fix"])
        self.assertEqual(definition.properties["scope"]["enum"], ["staged", "changed", "full", "release"])

    def test_areas_list_and_conflict_finding_with_the_exact_place(self) -> None:
        listing = self.call(path=self.root, areas=["list"])
        self.assertIn("conflicts", json.dumps(listing))
        write(self.root, "c.py", "<<<<<<< HEAD\nx\n=======\ny\n>>>>>>> t\n")
        git(self.root, "add", "--all")
        result = self.call(path=self.root, areas=["conflicts"], scope="full", format="json")
        self.assertIn("conflict.marker", json.dumps(result))
        self.assertIn("c.py", json.dumps(result))

    def test_unknown_scope_is_rejected(self) -> None:
        result = self.call(path=self.root, scope="weekly")
        self.assertTrue(json.dumps(result).count("scope") >= 1)

    def test_fix_mode_applies_the_header_version_fix_once_and_check_mode_changes_nothing(self) -> None:
        write(self.root, "VERSION", "2.0.0\n")
        write(self.root, "src/c.py", "# Version:          1.0.0\nX = 1\n")
        git(self.root, "add", "--all")
        before = open(os.path.join(self.root, "src/c.py"), encoding="utf-8").read()
        checked = self.call(path=self.root, areas=["rules-versions"], mode="check", format="json")
        self.assertIn("headers.version-source", json.dumps(checked))
        self.assertEqual(open(os.path.join(self.root, "src/c.py"), encoding="utf-8").read(), before)
        fixed = self.call(path=self.root, areas=["rules-versions"], mode="fix", format="json")
        self.assertIn("2.0.0", open(os.path.join(self.root, "src/c.py"), encoding="utf-8").read())
        self.assertIn('"fix_applied": true', json.dumps(fixed).replace('\\"', '"'))
        again = self.call(path=self.root, areas=["rules-versions"], mode="fix", format="json")
        self.assertIn('"findings_total": 0', json.dumps(again).replace('\\"', '"'))

    def conflict_run(self) -> dict:
        """Zapisuje plik ze znacznikami konfliktu i wykonuje przebieg obszaru conflicts; zwraca wynik narzędzia."""
        write(self.root, "c.py", "<<<<<<< HEAD\nx\n=======\ny\n>>>>>>> t\n")
        git(self.root, "add", "--all")
        return self.call(path=self.root, areas=["conflicts"], scope="full", format="json")

    def test_run_has_a_log_with_status_and_paged_results(self) -> None:
        run_id = self.conflict_run()["structuredContent"]["run_id"]
        status = self.call(action="status", run_id=run_id)["structuredContent"]
        self.assertEqual((status["status"], status["units"]), ("failed", "1/1"))
        first = self.call(action="results", run_id=run_id, limit=1)["structuredContent"]
        self.assertEqual((first["total"], len(first["findings"]), first["next_offset"]), (3, 1, 1))
        rest = self.call(action="results", run_id=run_id, offset=1, limit=10)["structuredContent"]
        self.assertEqual((len(rest["findings"]), rest["next_offset"]), (2, None))
        self.assertIn(run_id, json.dumps(self.call(action="list")))

    def test_status_and_results_give_the_summary_severity_and_filters(self) -> None:
        run_id = self.conflict_run()["structuredContent"]["run_id"]
        status = self.call(action="status", run_id=run_id)
        summary = status["structuredContent"]["summary"]
        self.assertEqual((summary["total"], summary["blocking"], summary["by_area"]), (3, 3, {"conflicts": 3}))
        self.assertTrue(os.path.isdir(status["structuredContent"]["run_directory"]))
        self.assertIn("blokujących wydanie 3", json.dumps(status, ensure_ascii=False))
        page = self.call(action="results", run_id=run_id, severity="blocker", rule="conflict.")["structuredContent"]
        self.assertEqual((page["total"], {item["severity"] for item in page["findings"]}), (3, {"blocker"}))
        self.assertEqual(self.call(action="results", run_id=run_id, severity="style")["structuredContent"]["total"], 0)

    def test_background_run_returns_the_id_at_once_and_finishes(self) -> None:
        write(self.root, "c.py", "X = 1\n")
        git(self.root, "add", "--all")
        started = self.call(path=self.root, areas=["conflicts"], scope="full", background=True)["structuredContent"]
        deadline = time.monotonic() + 60
        status = {}
        while time.monotonic() < deadline:
            status = self.call(action="status", run_id=started["run_id"])["structuredContent"]
            if status["status"] not in ("starting", "running"):
                break
            time.sleep(0.2)
        self.assertEqual(status["status"], "passed")

    def on_host(self) -> None:
        """Przywraca warunki hosta serwera: miejsce wykonania nie jest ustawione, więc przebieg idzie do maszyny."""
        patcher = mock.patch.dict(os.environ)
        patcher.start()
        self.addCleanup(patcher.stop)
        os.environ.pop("DANACO_CODE_MCP_GIT_TEST_EXECUTION_PLACE", None)

    def test_vm_without_the_broker_socket_and_github_are_unavailable(self) -> None:
        self.on_host()
        for variant in ("vm", "github"):
            with self.subTest(variant=variant):
                result = self.call(path=self.root, variant=variant)
                self.assertTrue(result.get("isError"))
                self.assertIn("unavailable", json.dumps(result))
        self.assertIn("broker.sock", json.dumps(self.call(path=self.root, variant="vm")))

    def test_vm_with_the_broker_socket_rejects_fix_mode_and_the_changed_scope(self) -> None:
        self.on_host()
        write(self.runs.name, "broker.sock", "")
        for arguments in ({"mode": "fix"}, {"scope": "changed"}, {"follow_commits": True}):
            with self.subTest(arguments=arguments):
                result = self.call(path=self.root, variant="vm", **arguments)
                self.assertTrue(result.get("isError"))
                self.assertIn("invalid_argument", json.dumps(result))

    def test_unknown_run_and_finished_stop(self) -> None:
        self.assertIn("not_found", json.dumps(self.call(action="status", run_id="20200101-000000-abcd")))
        run_id = self.conflict_run()["structuredContent"]["run_id"]
        self.assertEqual(self.call(action="stop", run_id=run_id)["structuredContent"]["status"], "failed")
        self.assertIn("not_found", json.dumps(self.call(action="resume", run_id=run_id)))

    def test_unknown_area_and_mode_are_rejected_with_a_hint(self) -> None:
        self.assertIn("no-such-area", json.dumps(self.call(path=self.root, areas=["no-such-area"])))
        self.assertIn("mode", json.dumps(self.call(path=self.root, mode="rewrite")))

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
