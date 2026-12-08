# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           tests/integration/test_environment_access.py
# Responsibility:   Checks that only the configuration module reads the process environment and that the variable names are consistent.
# Dependencies:     packages/core/src/danaco_core/config.py
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Test dostępu do środowiska: kod serwera czyta zmienne środowiska wyłącznie przez moduł `danaco_core.config`.

Test przechodzi przez drzewo składniowe każdego pliku kodu serwera (pakiety, programy, polecenie `danaco-header`, skrypt wdrożenia) i zgłasza użycie
`os.environ`, `os.environb`, `os.getenv`, `os.putenv`, `os.unsetenv` oraz importu tych nazw poza modułem konfiguracji. Skrypt wdrożenia ma jeden wyjątek:
funkcję `server_environment`. Samodzielna biblioteka weryfikacji ma własny moduł odczytu `danaco_git_test/settings.py` i własny wykaz zmiennych
`DANACO_CODE_MCP_GIT_TEST_*`. Test sprawdza też, że każda nazwa `DANACO_CODE_MCP_*` w kodzie jest w rejestrze (nazwy weryfikacji w wykazie biblioteki),
że rejestr jest opisany w `.env.example` i że w kodzie nie ma dawnych przedrostków. Korpus przypadków weryfikacji (`corpus/`) to dane, nie kod serwera."""
from __future__ import annotations

import ast
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "packages" / "core" / "src"))
sys.path.insert(0, str(ROOT / "services" / "git-test" / "src"))

from danaco_core import config
from danaco_git_test import settings as git_test_settings

FORBIDDEN_ATTRIBUTES = {"environ", "environb", "getenv", "getenvb", "putenv", "unsetenv"}
#: Funkcja `option` techniki migracji czyta środowisko sama, bo reguła standardu `migrations.applied-changed` uznaje każdy plik w katalogu `migrations/`
#: za zastosowaną migrację bazy danych i blokuje zmianę jego treści; plik jest kodem techniki weryfikacji, a wyjątek znika po poprawce tej reguły.
#: Funkcja `_write` pluginu pytest czyta środowisko sama, bo plugin działa w interpreterze testowanego projektu, w którym pakietu danaco_git_test nie ma.
ALLOWED_FUNCTIONS = {Path("deploy/danaco_code_mcp_deploy.py"): {"server_environment"},
                     Path("services/git-test/src/danaco_git_test/techniques/migrations/programs.py"): {"option"},
                     Path("services/git-test/src/danaco_git_test/plugins/danaco_git_test_pytest.py"): {"_write"}}
READER_MODULES = (Path("packages/core/src/danaco_core/config.py"), Path("services/git-test/src/danaco_git_test/settings.py"))
GIT_TEST_PREFIX = "DANACO_CODE_MCP_GIT_TEST_"
LEGACY = re.compile(r"\b(DANACO_TOOLS_|DANACO_CODE_CLI_TOOLS_|DANACO_CODE_CLI_MAIN_AGENT_|DANACO_MAIN_AGENT_|DANACO_CODE_CLI_BACKGROUND_AGENTS_|DCC_[A-Z])")
NAME = re.compile(r"\bDANACO_CODE_MCP_[A-Z0-9]+(?:_[A-Z0-9]+)*(?![A-Za-z0-9_<{])")


def server_files() -> list[Path]:
    """Zwraca pliki kodu serwera: źródła pakietów i programów, polecenie `danaco-header` i skrypt wdrożenia (bez testów i szablonów)."""
    found = [path for pattern in ("packages/*/src/**/*.py", "services/*/src/**/*.py") for path in ROOT.glob(pattern)
             if not {"templates", "corpus", "__pycache__"} & set(path.parts)]
    found += [ROOT / "tools" / "danaco-header", ROOT / "deploy" / "danaco_code_mcp_deploy.py"]
    return sorted(found)


def reaches_environment(node: ast.AST) -> bool:
    """Sprawdza, czy węzeł sięga do środowiska procesu: atrybut `os.environ` i pokrewne albo import tych nazw z `os`."""
    if isinstance(node, ast.Attribute):
        return node.attr in FORBIDDEN_ATTRIBUTES and isinstance(node.value, ast.Name) and node.value.id == "os"
    if isinstance(node, ast.ImportFrom):
        return node.module == "os" and any(alias.name in FORBIDDEN_ATTRIBUTES for alias in node.names)
    return False


def enclosing_function(node: ast.AST, parents: dict[ast.AST, ast.AST]) -> str:
    """Zwraca nazwę funkcji, w której stoi węzeł, albo pusty napis dla kodu poziomu modułu."""
    owner = node
    while owner in parents and not isinstance(owner, (ast.FunctionDef, ast.AsyncFunctionDef)):
        owner = parents[owner]
    return owner.name if isinstance(owner, (ast.FunctionDef, ast.AsyncFunctionDef)) else ""


def environment_uses(path: Path) -> list[tuple[int, str]]:
    """Zwraca wiersze, w których plik sięga do środowiska procesu, razem z nazwą funkcji, w której stoi użycie."""
    tree = ast.parse(path.read_text(encoding="utf-8"))
    parents: dict[ast.AST, ast.AST] = {child: parent for parent in ast.walk(tree) for child in ast.iter_child_nodes(parent)}
    return [(node.lineno, enclosing_function(node, parents)) for node in ast.walk(tree) if reaches_environment(node)]


class EnvironmentAccessTests(unittest.TestCase):
    def test_only_the_configuration_module_reads_the_environment(self) -> None:
        offenders = []
        for path in server_files():
            relative = path.relative_to(ROOT)
            if relative in READER_MODULES:
                continue
            allowed = ALLOWED_FUNCTIONS.get(relative, set())
            offenders += [f"{relative}:{line}" for line, function in environment_uses(path) if function not in allowed]
        self.assertEqual(offenders, [], "dostęp do środowiska poza modułem konfiguracji")

    def test_the_configuration_module_is_the_one_reader(self) -> None:
        for relative in READER_MODULES:
            self.assertTrue(environment_uses(ROOT / relative), str(relative))

    def test_the_corpus_is_not_scanned_as_server_code(self) -> None:
        self.assertFalse([path for path in server_files() if "corpus" in path.parts])

    def test_the_deployment_script_reads_the_environment_in_one_function(self) -> None:
        uses = environment_uses(ROOT / "deploy" / "danaco_code_mcp_deploy.py")
        self.assertEqual({function for _line, function in uses}, {"server_environment"})

    def test_every_variable_name_in_the_code_is_registered(self) -> None:
        unknown = set()
        for path in server_files():
            for name in NAME.findall(path.read_text(encoding="utf-8")):
                known = git_test_settings.known_name(name) if name.startswith(GIT_TEST_PREFIX) else config.known_name(name)
                if name == config.PREFIX.rstrip("_") or not known:
                    unknown.add(f"{path.relative_to(ROOT)}: {name}")
        self.assertEqual(sorted(unknown), [])

    def test_no_legacy_prefix_remains(self) -> None:
        found = []
        for path in server_files():
            if path.relative_to(ROOT) == Path("packages/core/src/danaco_core/config.py"):
                continue  # Moduł konfiguracji opisuje dawne przedrostki w dokumentacji.
            text = path.read_text(encoding="utf-8")
            if LEGACY.search(text):
                found.append(str(path.relative_to(ROOT)))
        self.assertEqual(found, [])

    def test_every_registered_variable_is_described_in_the_example_file(self) -> None:
        example = (ROOT / ".env.example").read_text(encoding="utf-8")
        listed = set(re.findall(r"^#?\s*(DANACO_CODE_MCP_[A-Z0-9_]+)=", example, re.MULTILINE))
        self.assertEqual(sorted(variable.name for variable in config.VARIABLES if variable.name not in listed), [])
        self.assertEqual(sorted(name for name in listed if config.find(name) is None), [])


class ConfigurationModuleTests(unittest.TestCase):
    def test_registry_is_consistent(self) -> None:
        names = [variable.name for variable in config.VARIABLES]
        self.assertEqual(len(names), len(set(names)))
        for variable in config.VARIABLES:
            self.assertIn(variable.kind, config.KINDS, variable.name)
            self.assertTrue(variable.name.startswith(config.PREFIX))
            self.assertTrue(variable.description, variable.name)
            if variable.choices and variable.default is not None:
                self.assertIn(variable.default, variable.choices, variable.name)

    def test_parse_checks_type_choices_and_minimum(self) -> None:
        number = config.Variable("X_NUMBER", "int", minimum=1)
        self.assertEqual(config.parse(number, " 7 "), 7)
        with self.assertRaises(ValueError):
            config.parse(number, "abc")
        with self.assertRaises(ValueError):
            config.parse(number, "0")
        flag = config.Variable("X_FLAG", "bool")
        self.assertIs(config.parse(flag, "tak"), True)
        self.assertIs(config.parse(flag, "0"), False)
        with self.assertRaises(ValueError):
            config.parse(flag, "może")
        mode = config.Variable("X_MODE", "str", choices=("a", "b"))
        self.assertEqual(config.parse(mode, "a"), "a")
        with self.assertRaises(ValueError):
            config.parse(mode, "c")
        self.assertEqual(config.parse(config.Variable("X_LIST", "list"), "a, b:c"), ["a", "b", "c"])

    def test_validate_reports_unknown_names_and_invalid_values(self) -> None:
        problems = config.validate({"DANACO_CODE_MCP_CORE_ETAG_LEN": "x", "DANACO_CODE_MCP_NIE_MA": "1", "DANACO_TOOLS_CORE_ETAG_LEN": "5", "PATH": "/bin"})
        self.assertEqual(len(problems), 2)
        self.assertTrue(any("CORE_ETAG_LEN" in problem for problem in problems))
        self.assertTrue(any("NIE_MA" in problem for problem in problems))
        self.assertEqual(config.validate({"DANACO_CODE_MCP_CORE_ETAG_LEN": "12", "DANACO_CODE_MCP_FILES_ENABLED": "0", "DANACO_CODE_MCP_REMOTE_LISTEN_PORT": "1"}), [])

    def test_required_variable_without_value_is_reported(self) -> None:
        required = config.Variable("X_REQUIRED", "str", required=True)
        original = config._BY_NAME
        try:
            config._BY_NAME = {**original, required.name: required}
            with self.assertRaises(ValueError):
                config.value("X_REQUIRED")
        finally:
            config._BY_NAME = original

    def test_value_returns_default_and_checked_override(self) -> None:
        import os
        from unittest import mock
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("DANACO_CODE_MCP_CORE_ETAG_LEN", None)
            self.assertEqual(config.value("CORE_ETAG_LEN"), 12)
            os.environ["DANACO_CODE_MCP_CORE_ETAG_LEN"] = "20"
            self.assertEqual(config.value("CORE_ETAG_LEN"), 20)
            os.environ["DANACO_CODE_MCP_CORE_ETAG_LEN"] = "dwadzieścia"
            with self.assertRaises(ValueError):
                config.value("CORE_ETAG_LEN")


if __name__ == "__main__":
    unittest.main()

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
