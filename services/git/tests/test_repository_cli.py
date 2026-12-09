# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/git/tests/test_repository_cli.py
# Responsibility:   Testy polecenia danaco-git-repository.
# Dependencies:     danaco_git.repository_cli
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Testy polecenia danaco-git-repository: podgląd, wynik JSON, plik parametrów, kody wyjścia, założenie projektu bez GitHub i launcher."""
from __future__ import annotations

import contextlib
import io
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path
from unittest import mock

import git_helpers as helpers

from danaco_git import repository_cli

DESCRIPTION = "Próbny projekt do sprawdzenia polecenia danaco-git-repository."
LAUNCHER = Path(__file__).resolve().parents[1] / "bin" / "danaco-git-repository"


class RepositoryCliTests(helpers.unittest.TestCase):
    """Testy wywołują polecenie w katalogu tymczasowym bez GitHub (opcje --local-only i --dry-run)."""

    def setUp(self) -> None:
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        base = os.path.realpath(temporary.name)
        self.home = os.path.join(base, "home")
        os.makedirs(self.home)
        Path(self.home, ".gitconfig").write_text("[user]\n\tname = Test User\n\temail = test@example.org\n[commit]\n\tgpgsign = false\n", encoding="utf-8")
        patcher = mock.patch.dict(os.environ, {"HOME": self.home})
        patcher.start()
        self.addCleanup(patcher.stop)
        self.base = base
        self.parent = os.path.join(base, "projects")
        os.makedirs(self.parent)

    def run_main(self, *extra: str, name: str = "acme-sample") -> tuple[int, str, str]:
        """Uruchamia polecenie z parametrami wymaganymi i opcją --local-only; zwraca kod wyjścia, stdout i stderr."""
        arguments = ["--name", name, "--parent-directory", self.parent, "--owner", "AcmeOrg", "--description", DESCRIPTION,
                     "--profile", "usluga", "--local-only", *extra]
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = repository_cli.main(arguments)
        return code, out.getvalue(), err.getvalue()

    def test_dry_run_returns_the_plan_and_creates_nothing(self) -> None:
        code, out, _err = self.run_main("--dry-run")
        self.assertEqual(code, 0)
        self.assertIn("podgląd (dry_run)", out)
        self.assertEqual(os.listdir(self.parent), [])

    def test_json_output_contains_the_plan_of_the_tool(self) -> None:
        code, out, _err = self.run_main("--dry-run", "--json")
        self.assertEqual(code, 0)
        data = json.loads(out)
        self.assertTrue(data["dry_run"])
        self.assertEqual(data["project_directory"], os.path.join(self.parent, "acme-sample"))
        self.assertIn("template", [item["step"] for item in data["plan"]])

    def test_options_take_precedence_over_the_arguments_file(self) -> None:
        path = Path(self.base, "arguments.json")
        path.write_text(json.dumps({"name": "from-file", "topics": ["danaco"], "visibility": "public"}), encoding="utf-8")
        code, out, _err = self.run_main("--dry-run", "--json", "--arguments", str(path), name="from-option")
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out)["project_directory"], os.path.join(self.parent, "from-option"))

    def test_invalid_parameters_end_with_code_2(self) -> None:
        code, _out, err = self.run_main("--dry-run", "--visibility", "internal")
        self.assertEqual(code, 2)
        self.assertIn("invalid_argument", err)

    def test_property_without_equals_sign_ends_with_code_2(self) -> None:
        code, _out, err = self.run_main("--dry-run", "--property", "profil")
        self.assertEqual(code, 2)
        self.assertIn("KLUCZ=WARTOŚĆ", err)

    def test_local_project_is_created_with_the_first_commit(self) -> None:
        code, out, err = self.run_main()
        self.assertEqual(code, 0, err)
        repository = os.path.join(self.parent, "acme-sample", "repository", "main")
        self.assertTrue(os.path.isfile(os.path.join(repository, "README.md")))
        self.assertEqual(helpers.git(repository, "rev-list", "--count", "HEAD").strip(), "1")
        self.assertIn("pominięto github: local_only=true", out)

    def test_launcher_works_through_a_symbolic_link(self) -> None:
        link = Path(self.base, "danaco-git-repository")
        link.symlink_to(LAUNCHER)
        done = subprocess.run([sys.executable, str(link), "--version"], capture_output=True, text=True, check=False, timeout=60)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(done.stdout.strip(), f"danaco-git-repository {repository_cli.VERSION}")


if __name__ == "__main__":
    helpers.unittest.main()

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
