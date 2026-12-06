# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/git/tests/test_verify_wrapper.py
# Responsibility:   Compatibility of the verification script of the repository template with the danaco_verify package and with this repository.
# Dependencies:     services/git/src/danaco_git/templates/, tools/verify/, .githooks/, danaco_verify
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Zgodność weryfikacji wzorca repozytorium z pakietem danaco_verify: wzorzec ma tylko skrypt przekazujący (bez kontroli), skrypt i jego testy są identyczne
z wersją tego repozytorium, a każde wywołanie skryptu w hakach wzorca i repozytorium jest poprawnym wywołaniem polecenia danaco-project-verify."""
from __future__ import annotations

import os
import re
import shlex
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
TEMPLATE = ROOT / "services" / "git" / "src" / "danaco_git" / "templates"
REPOSITORY_TEMPLATE = TEMPLATE / "repository"
ENGINE = ROOT / "services" / "verify" / "src"
if str(ENGINE) not in sys.path:
    sys.path.insert(0, str(ENGINE))

from danaco_verify import cli, registry, settings

HOOK_CALL = re.compile(r"^\s*python3 -I tools/verify/verify\.py (?P<arguments>.+)$", re.MULTILINE)
PLACEHOLDERS = (("Copyright (c) @@YEAR@@", "Copyright (c) 2026"), ("Version:          @@VERSION@@, @@DATE@@", "Version:          1.0.0"))


def read(path: Path) -> str:
    """Zwraca treść pliku w UTF-8."""
    return path.read_text(encoding="utf-8")


def hook_calls() -> list[tuple[str, list[str]]]:
    """Zwraca wywołania skryptu weryfikacji z haków wzorca i repozytorium jako pary (plik haka, argumenty)."""
    found = []
    for hooks in (REPOSITORY_TEMPLATE / ".githooks", ROOT / ".githooks"):
        for hook in sorted(hooks.iterdir()):
            for match in HOOK_CALL.finditer(read(hook)):
                found.append((str(hook.relative_to(ROOT)), shlex.split(match["arguments"].replace('"$root"', "/srv/repository"))))
    return found


class TemplateWrapperTests(unittest.TestCase):
    def test_template_carries_only_the_script_and_its_description(self) -> None:
        self.assertEqual(sorted(path.name for path in (REPOSITORY_TEMPLATE / "tools" / "verify").iterdir() if path.name != "__pycache__"), ["README.md", "verify.py"])
        self.assertEqual(sorted(path.name for path in (REPOSITORY_TEMPLATE / "test-suite" / "verify").iterdir() if path.name != "__pycache__"), ["test-verify.sh", "test_verify.py"])

    def test_script_tests_and_description_match_this_repository(self) -> None:
        self.assertEqual(read(REPOSITORY_TEMPLATE / "tools" / "verify" / "verify.py"), read(ROOT / "tools" / "verify" / "verify.py"))
        self.assertEqual(read(REPOSITORY_TEMPLATE / "test-suite" / "verify" / "test_verify.py"), read(ROOT / "tests" / "verify" / "test_verify.py"))
        description = read(REPOSITORY_TEMPLATE / "tools" / "verify" / "README.md")
        for placeholder, value in PLACEHOLDERS:
            description = description.replace(placeholder, value)
        self.assertEqual(description, read(ROOT / "tools" / "verify" / "README.md"))

    def test_manifest_lists_only_existing_template_files(self) -> None:
        missing = []
        for line in read(TEMPLATE / "manifest.tsv").splitlines():
            columns = line.split("\t")
            if len(columns) >= 2 and not line.startswith("#") and not (REPOSITORY_TEMPLATE / columns[1]).exists() and not (TEMPLATE / columns[1]).exists():
                missing.append(columns[1])
        self.assertEqual(missing, [])


class HookCallTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        registry.discover(settings.Settings.from_environment().plugins)

    def test_hooks_call_the_script_with_options_of_the_command(self) -> None:
        calls = hook_calls()
        self.assertGreaterEqual(len(calls), 3)
        parser = cli.build_parser()
        for hook, arguments in calls:
            with self.subTest(hook=hook, arguments=arguments):
                parsed = parser.parse_args(arguments)
                self.assertIn(parsed.level, cli.LEVELS)
                scope = cli.LEVELS[parsed.level]
                selected = cli.selected_areas(parsed, scope)
                self.assertTrue(selected is None or selected, f"{hook}: --only nie obejmuje żadnego obszaru poziomu {parsed.level}")

    def test_pre_push_stages_of_the_template_select_the_areas_of_the_old_stages(self) -> None:
        parsed = cli.build_parser().parse_args(["--level", "pre-push", "--only", "static,tests,config,standard"])
        self.assertEqual(cli.selected_areas(parsed, "changed"), ["conflicts", "config", "standard", "whitespace", "commits", "dead-code", "shell-tests", "changed-tests"])

    def test_every_stage_alias_and_number_names_registered_areas(self) -> None:
        known = registry.areas()
        for name in [*cli.STAGE_ALIASES, *cli.STAGE_NUMBERS]:
            with self.subTest(name=name):
                expanded = cli.expand([name], prefer_stages=True)
                self.assertTrue(expanded)
                self.assertEqual([item for item in expanded if item not in known], [])

    def test_launcher_of_the_command_runs_the_package_of_its_release(self) -> None:
        launcher = ROOT / "services" / "verify" / "bin" / "danaco-project-verify"
        self.assertTrue(os.access(launcher, os.X_OK))
        self.assertIn('"src"', read(launcher))
        self.assertTrue((ENGINE / "danaco_verify" / "cli.py").is_file())


if __name__ == "__main__":
    unittest.main()

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
