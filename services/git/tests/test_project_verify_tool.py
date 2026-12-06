# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           git/tests/test_project_verify_tool.py
# Responsibility:   Tests of the ProjectVerify MCP tool in the git program.
# Dependencies:     git/danaco_git/verify_tool.py, danaco_verify
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Testy narzędzia ProjectVerify: rejestracja w grupie narzędzi git, wykaz obszarów, weryfikacja repozytorium próbnego z ustaleniem w dokładnym miejscu i błąd zakresu."""
from __future__ import annotations

import json
import os

from git_helpers import RepoCase, write, git


class ProjectVerifyToolTests(RepoCase):
    def verify(self, **arguments: object) -> dict:
        """Wywołuje ProjectVerify bez domyślnego pola repo (narzędzie przyjmuje path)."""
        self._id += 1
        self.server.handle({"jsonrpc": "2.0", "id": self._id, "method": "tools/call", "params": {"name": "ProjectVerify", "arguments": arguments}}, sync=True)
        return [m for m in self.messages if m.get("id") == self._id][0]["result"]

    def test_tool_is_registered_in_the_git_group_with_the_documented_parameters(self) -> None:
        from danaco_git import tools
        definition = tools.tool_definitions()["ProjectVerify"]
        self.assertEqual(sorted(definition.properties), ["areas", "format", "mode", "path", "scope"])
        self.assertEqual(definition.properties["mode"]["enum"], ["check", "fix"])
        self.assertEqual(definition.properties["scope"]["enum"], ["staged", "changed", "full", "release"])

    def test_areas_list_and_conflict_finding_with_the_exact_place(self) -> None:
        listing = self.verify(path=self.root, areas=["list"])
        self.assertIn("conflicts", json.dumps(listing))
        write(self.root, "c.py", "<<<<<<< HEAD\nx\n=======\ny\n>>>>>>> t\n")
        git(self.root, "add", "--all")
        result = self.verify(path=self.root, areas=["conflicts"], scope="full", format="json")
        self.assertIn("conflict.marker", json.dumps(result))
        self.assertIn("c.py", json.dumps(result))

    def test_unknown_scope_is_rejected(self) -> None:
        result = self.verify(path=self.root, scope="weekly")
        self.assertTrue(json.dumps(result).count("scope") >= 1)

    def test_fix_mode_applies_the_header_version_fix_once_and_check_mode_changes_nothing(self) -> None:
        write(self.root, "VERSION", "2.0.0\n")
        write(self.root, "src/c.py", "# Version:          1.0.0\nX = 1\n")
        git(self.root, "add", "--all")
        before = open(os.path.join(self.root, "src/c.py"), encoding="utf-8").read()
        checked = self.verify(path=self.root, areas=["rules-versions"], mode="check", format="json")
        self.assertIn("headers.version-source", json.dumps(checked))
        self.assertEqual(open(os.path.join(self.root, "src/c.py"), encoding="utf-8").read(), before)
        fixed = self.verify(path=self.root, areas=["rules-versions"], mode="fix", format="json")
        self.assertIn("2.0.0", open(os.path.join(self.root, "src/c.py"), encoding="utf-8").read())
        self.assertIn('"fix_applied": true', json.dumps(fixed).replace('\\"', '"'))
        again = self.verify(path=self.root, areas=["rules-versions"], mode="fix", format="json")
        self.assertIn('"findings_total": 0', json.dumps(again).replace('\\"', '"'))

    def test_unknown_area_and_mode_are_rejected_with_a_hint(self) -> None:
        self.assertIn("no-such-area", json.dumps(self.verify(path=self.root, areas=["no-such-area"])))
        self.assertIn("mode", json.dumps(self.verify(path=self.root, mode="rewrite")))

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
