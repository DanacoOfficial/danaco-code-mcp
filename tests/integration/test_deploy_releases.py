# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           tests/integration/test_deploy_releases.py
# Responsibility:   Checks the release flow of deploy/releases.py: build from origin/main, staging, production, rollback, lock and retention.
# Dependencies:     deploy/releases.py, git
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Testy wydań: budowa z commita `origin/main` w tymczasowym repozytorium, kontrola stanu, staging, produkcja, wycofanie, blokada i przechowywanie wydań."""
from __future__ import annotations

import datetime
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "deploy"))

import releases

SERVER = """import json, sys
TOOLS = {tools}
for line in sys.stdin:
    message = json.loads(line)
    if message.get("id") == 1:
        print(json.dumps({{"jsonrpc": "2.0", "id": 1, "result": {{}}}}), flush=True)
    elif message.get("id") == 2:
        print(json.dumps({{"jsonrpc": "2.0", "id": 2, "result": {{"tools": [{{"name": f"T{{i}}"}} for i in range(TOOLS)]}}}}), flush=True)
sys.exit({code})
"""
RECIPE = """[release]
keep = 2
min_age_days = 0

[element:demo]
parts = app
exclude = tests __pycache__
entrypoint = app/server.py
python = {python}
min_tools = 2
install_link = {install}
"""


def run(*arguments: str, cwd: Path) -> str:
    """Funkcja uruchamia polecenie w katalogu i zwraca standardowe wyjście; błąd przerywa test."""
    return subprocess.run(list(arguments), cwd=cwd, capture_output=True, text=True, check=True).stdout


class ReleaseFlowTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        base = Path(self.tmp.name)
        self.origin = base / "origin.git"
        run("git", "init", "-q", "--bare", "-b", "main", str(self.origin), cwd=base)
        self.root = base / "project"
        self.root.mkdir()
        run("git", "clone", "-q", str(self.origin), "repository", cwd=self.root)
        self.repository = self.root / "repository"
        run("git", "config", "user.email", "test@example.org", cwd=self.repository)
        run("git", "config", "user.name", "Test", cwd=self.repository)
        run("git", "checkout", "-q", "-b", "main", cwd=self.repository)
        self.install = base / "install" / "demo"
        self.project = releases.Project(self.root)
        self.moment = datetime.datetime(2026, 1, 1, tzinfo=datetime.UTC)

    def tearDown(self) -> None:
        for item in self.root.glob("releases/*"):
            releases.unseal(item)
        self.tmp.cleanup()

    def commit(self, tools: int = 3, code: int = 0, push: bool = True) -> str:
        """Metoda zapisuje serwer z podaną liczbą narzędzi i kodem wyjścia, tworzy commit i opcjonalnie wypycha go do origin/main."""
        (self.repository / "deploy").mkdir(exist_ok=True)
        (self.repository / "deploy" / "release.conf").write_text(RECIPE.format(python=sys.executable, install=self.install), encoding="utf-8")
        (self.repository / "app" / "tests").mkdir(parents=True, exist_ok=True)
        (self.repository / "app" / "server.py").write_text(SERVER.format(tools=tools, code=code), encoding="utf-8")
        (self.repository / "app" / "tests" / "test_x.py").write_text("x = 1\n", encoding="utf-8")
        run("git", "add", "-A", cwd=self.repository)
        run("git", "commit", "-q", "--allow-empty", "-m", f"serwer {tools} {code}", cwd=self.repository)
        if push:
            run("git", "push", "-q", "origin", "main", cwd=self.repository)
        return run("git", "rev-parse", "HEAD", cwd=self.repository).strip()

    def build(self, minutes: int = 0) -> Path:
        return releases.build(self.project, now=self.moment + datetime.timedelta(minutes=minutes))

    def log_rows(self) -> list[list[str]]:
        return [row.split("\t") for row in self.project.log_path.read_text(encoding="utf-8").splitlines()]

    def test_build_creates_a_sealed_release_with_manifest_from_origin_main(self) -> None:
        commit = self.commit()
        release = self.build()
        self.assertEqual(release.name, f"20260101-000000-{commit[:12]}")
        data = releases.manifest(release)
        self.assertEqual(data["commit"], commit)
        self.assertIn("app/server.py", data["files"])
        self.assertFalse((release / "app" / "tests").exists())
        self.assertFalse(os.access(release / "app" / "server.py", os.W_OK))
        self.assertEqual(self.log_rows()[0], releases.LOG_HEADER.rstrip("\n").split("\t"))
        self.assertEqual(self.log_rows()[1][1:8], ["build", "demo", "releases", release.name, commit, "ok", releases.account()])

    def test_build_refuses_a_commit_that_is_not_in_origin_main(self) -> None:
        self.commit()
        local = self.commit(push=False)
        with self.assertRaises(releases.ReleaseError) as refused:
            releases.build(self.project, reference=local)
        self.assertIn("nie jest w origin/main", str(refused.exception))
        self.assertFalse(self.project.releases.exists() and any(self.project.releases.iterdir()))

    def test_build_refuses_a_second_release_of_the_same_commit(self) -> None:
        self.commit()
        self.build()
        with self.assertRaises(releases.ReleaseError):
            self.build(minutes=1)

    def test_stage_promote_and_rollback_switch_links_atomically(self) -> None:
        self.commit(tools=3)
        first = self.build()
        self.assertEqual(releases.stage(self.project, first.name, "demo"), 3)
        self.assertEqual(os.readlink(self.project.link("staging", "demo")), f"../../releases/{first.name}")
        self.assertEqual(releases.promote(self.project, "demo", check_readiness=False), first.name)
        self.assertEqual(os.readlink(self.install), str(self.project.link("production", "demo")))
        self.commit(tools=4)
        second = self.build(minutes=1)
        releases.stage(self.project, second.name, "demo")
        releases.promote(self.project, "demo", check_readiness=False)
        self.assertEqual(self.project.current("production", "demo"), second.name)
        self.assertEqual(releases.rollback(self.project, "demo"), first.name)
        self.assertEqual(self.project.current("production", "demo"), first.name)
        self.assertEqual(self.log_rows()[-1][1:8:6], ["rollback", releases.account()])
        self.assertEqual(self.log_rows()[-1][8], second.name)

    def test_failed_health_check_keeps_the_environment(self) -> None:
        self.commit(tools=3)
        good = self.build()
        releases.stage(self.project, good.name, "demo")
        self.commit(tools=3, code=1)
        broken = self.build(minutes=1)
        with self.assertRaises(releases.ReleaseError) as refused:
            releases.stage(self.project, broken.name, "demo")
        self.assertIn("kod 1", str(refused.exception))
        self.assertEqual(self.project.current("staging", "demo"), good.name)
        self.assertEqual(self.log_rows()[-1][6], "kontrola-stanu-nieudana")

    def test_too_few_tools_fail_the_health_check(self) -> None:
        self.commit(tools=1)
        with self.assertRaises(releases.ReleaseError) as refused:
            releases.stage(self.project, self.build().name, "demo")
        self.assertIn("narzędzi 1, wymagane 2", str(refused.exception))

    def test_modified_release_file_is_detected(self) -> None:
        self.commit()
        release = self.build()
        target = release / "app" / "server.py"
        os.chmod(target, 0o644)
        target.write_text(target.read_text(encoding="utf-8") + "# zmiana\n", encoding="utf-8")
        with self.assertRaises(releases.ReleaseError) as refused:
            releases.stage(self.project, release.name, "demo")
        self.assertIn("różni się od manifestu", str(refused.exception))

    def test_promote_requires_a_staged_release(self) -> None:
        self.commit()
        self.build()
        with self.assertRaises(releases.ReleaseError):
            releases.promote(self.project, "demo", check_readiness=False)

    def test_second_operation_is_refused_while_the_lock_is_held(self) -> None:
        with releases.locked(self.project), self.assertRaises(releases.ReleaseError), releases.locked(self.project):
            pass

    def test_prune_keeps_environment_releases_and_the_newest(self) -> None:
        names = []
        for index in range(4):
            self.commit(tools=3 + index)
            names.append(self.build(minutes=index).name)
        releases.stage(self.project, names[0], "demo")
        removed = releases.prune(self.project, releases.read_recipe(RECIPE.format(python=sys.executable, install=self.install)))
        self.assertEqual(removed, [names[1]])
        self.assertEqual(sorted(item.name for item in self.project.releases.iterdir()), sorted([names[0], names[2], names[3]]))


class RecipeTests(unittest.TestCase):
    def test_repository_recipe_is_valid(self) -> None:
        recipe = releases.read_recipe((ROOT / "deploy" / "release.conf").read_text(encoding="utf-8"))
        element = recipe.elements[0]
        self.assertEqual(element.name, "danaco-code-mcp")
        self.assertTrue(all((ROOT / part).is_dir() for part in element.parts), element.parts)
        self.assertTrue((ROOT / element.entrypoint).is_file())
        self.assertEqual(element.install_link, os.path.join(releases.mcp_environment.programs_root(), "agents", "danaco-code-mcp"))

    def test_install_link_symbol_follows_the_programs_root(self) -> None:
        with mock.patch.dict(os.environ, {"DANACO_CODE_MCP_PROGRAMS_ROOT": "/opt/programs"}):
            self.assertEqual(releases.expand_install_link("{programs_root}/agents/x"), "/opt/programs/agents/x")

    def test_default_project_is_the_parent_of_the_main_clone_also_from_a_worktree(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            project = Path(directory).resolve() / "project"
            clone = project / "repository"
            clone.mkdir(parents=True)
            run = lambda *arguments: subprocess.run(["git", *arguments], cwd=clone, check=True, capture_output=True)  # noqa: E731
            run("init", "-q", "-b", "main")
            run("-c", "user.name=Test", "-c", "user.email=test@example.com", "commit", "-q", "--allow-empty", "-m", "init")
            run("worktree", "add", "-q", "-b", "fix/x", str(project / "worktrees" / "fix-x"))
            self.assertEqual(releases.default_project(clone), project)
            self.assertEqual(releases.default_project(project / "worktrees" / "fix-x"), project)
            self.assertEqual(releases.default_project(Path(directory) / "missing"), Path(directory))

    def test_invalid_recipe_is_reported(self) -> None:
        with self.assertRaises(releases.ReleaseError):
            releases.read_recipe("[release]\nkeep = 0\n")


if __name__ == "__main__":
    unittest.main()

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
