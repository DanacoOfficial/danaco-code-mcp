# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/git-test/tests/test_dependency_checks.py
# Responsibility:   Corpus of the dependency rules: at least five injected defects found at the exact line and three correct repositories not reported, per rule.
# Dependencies:     services/git-test/src/danaco_git_test/techniques/dependencies/checks.py, services/git-test/src/danaco_git_test/techniques/dependencies/versions.py
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Korpus reguł kontroli zależności: `undeclared`, `unused`, `duplicate`, `range-conflict`, `version-skew` i `lockfile-mismatch` dla ekosystemów Python, TypeScript, Go, Rust, NuGet
i Gradle. Przypadek `bug` podaje pliki, regułę, plik i wiersz ustalenia; przypadek `ok` nie może dać ustalenia tej reguły. Dodatkowo testy zakresów wersji."""
import json
import os
import sys
import unittest

HERE = os.path.dirname(os.path.realpath(__file__))
sys.dont_write_bytecode = True
import support  # noqa: F401
from danaco_git_test.techniques.dependencies import checks, versions  # noqa: E402

PYPROJECT = '[project]\nname = "a"\ndependencies = [\n  "requests>=2",\n]\n'
PACKAGE = '{\n  "name": "x",\n  "dependencies": {\n    "left-pad": "^1.0.0"\n  }\n}\n'
GOMOD = "module example.com/app\n\ngo 1.22\n\nrequire github.com/a/b v1.0.0\n"
CARGO = '[package]\nname = "app"\nversion = "0.1.0"\n\n[dependencies]\nserde = "1"\n'
CARGO_LOCK = 'version = 3\n\n[[package]]\nname = "app"\nversion = "0.1.0"\n\n[[package]]\nname = "serde"\nversion = "1.0.0"\n'
UV_LOCK = 'version = 1\n\n[[package]]\nname = "requests"\nversion = "2.31.0"\n'
NUGET = '<Project>\n<ItemGroup>\n<PackageReference Include="{name}" Version="{version}" />\n</ItemGroup>\n</Project>\n'


def locked(spec):
    """Funkcja zwraca package-lock.json z podanym zakresem pakietu left-pad."""
    return json.dumps({"lockfileVersion": 3, "packages": {"": {"dependencies": {"left-pad": spec}}}})


def pnpm(spec):
    """Funkcja zwraca pnpm-lock.yaml z podanym zakresem pakietu left-pad."""
    return f"lockfileVersion: '9.0'\n\nimporters:\n\n  .:\n    dependencies:\n      left-pad:\n        specifier: {spec}\n        version: 1.3.0\n"


def two(first, second):
    """Funkcja zwraca dwa pliki package.json w katalogach a i b z jednym pakietem lodash o różnych wersjach."""
    template = '{{\n  "dependencies": {{ "lodash": "{}" }}\n}}\n'
    return {"a/package.json": template.format(first), "b/package.json": template.format(second)}


# Tabela ma kolumny: nazwa, pliki, reguła, ścieżka i wiersz.
BUGS = [
    ("undeclared-py-import", {"pyproject.toml": PYPROJECT, "app.py": "import requests\nimport flask\n"}, "undeclared", "app.py", 2),
    ("undeclared-py-from", {"pyproject.toml": PYPROJECT, "app.py": "import requests\n\nfrom numpy import array\n"}, "undeclared", "app.py", 3),
    ("undeclared-ts-import", {"package.json": PACKAGE, "src/a.ts": 'import a from "lodash";\n'}, "undeclared", "src/a.ts", 1),
    ("undeclared-ts-require", {"package.json": PACKAGE, "src/a.js": 'const a = 1;\nconst x = require("express");\n'}, "undeclared", "src/a.js", 2),
    ("undeclared-ts-scoped", {"package.json": PACKAGE, "src/a.ts": 'const a = 1;\nimport type { X } from "@scope/pkg/deep";\n'}, "undeclared", "src/a.ts", 2),
    ("undeclared-go", {"go.mod": GOMOD, "main.go": 'package main\n\nimport "github.com/x/y"\n'}, "undeclared", "main.go", 3),
    ("undeclared-rust", {"Cargo.toml": CARGO, "src/main.rs": "use serde::Serialize;\nuse rand::Rng;\n"}, "undeclared", "src/main.rs", 2),
    ("unused-py-pyproject", {"pyproject.toml": PYPROJECT, "app.py": "import os\n"}, "unused", "pyproject.toml", 4),
    ("unused-py-requirements", {"requirements.txt": "flask==3.0\nrequests==2.0\n", "app.py": "import flask\n"}, "unused", "requirements.txt", 2),
    ("unused-ts", {"package.json": PACKAGE, "src/a.ts": "export const a = 1;\n"}, "unused", "package.json", 4),
    ("unused-go", {"go.mod": GOMOD, "main.go": 'package main\n\nimport "fmt"\n'}, "unused", "go.mod", 5),
    ("unused-rust", {"Cargo.toml": CARGO, "src/main.rs": "fn main() {}\n"}, "unused", "Cargo.toml", 6),
    ("duplicate-py-pyproject", {"pyproject.toml": '[project]\nname = "a"\ndependencies = [\n  "requests>=2",\n  "requests>=2.1",\n]\n', "app.py": "import requests\n"}, "duplicate", "pyproject.toml", 5),
    ("duplicate-py-requirements", {"requirements.txt": "flask==3.0\nflask==3.1\n"}, "duplicate", "requirements.txt", 2),
    ("duplicate-go", {"go.mod": GOMOD + "require github.com/a/b v1.1.0\n"}, "duplicate", "go.mod", 6),
    ("duplicate-nuget", {"a/a.csproj": '<Project>\n<ItemGroup>\n<PackageReference Include="X" Version="1" />\n<PackageReference Include="X" Version="2" />\n</ItemGroup>\n</Project>\n'}, "duplicate", "a/a.csproj", 4),
    ("duplicate-gradle", {"build.gradle": 'dependencies {\n  implementation "a:b:1"\n  implementation "a:b:2"\n}\n'}, "duplicate", "build.gradle", 3),
    ("range-py-lower-upper", {"pyproject.toml": PYPROJECT, "requirements.txt": "requests<2\n", "app.py": "import requests\n"}, "range-conflict", "requirements.txt", 1),
    ("range-py-exact", {"pyproject.toml": PYPROJECT.replace(">=2", "==1.0"), "requirements.txt": "requests==2.0\n", "app.py": "import requests\n"}, "range-conflict", "requirements.txt", 1),
    ("range-py-compatible-release", {"pyproject.toml": PYPROJECT.replace(">=2", "~=1.4"), "requirements.txt": "requests>=2.0\n", "app.py": "import requests\n"}, "range-conflict", "requirements.txt", 1),
    ("range-py-open-boundary", {"pyproject.toml": PYPROJECT.replace(">=2", "<1"), "requirements.txt": "requests>=1\n", "app.py": "import requests\n"}, "range-conflict", "requirements.txt", 1),
    ("range-py-dependency-group", {"pyproject.toml": '[project]\nname = "a"\ndependencies = ["requests>=2"]\n\n[dependency-groups]\ndev = ["requests<2"]\n', "app.py": "import requests\n"}, "range-conflict", "pyproject.toml", 6),
    ("range-npm-sections", {"package.json": '{\n  "name": "x",\n  "dependencies": {\n    "a": "^2.0.0"\n  },\n  "devDependencies": {\n    "a": "^1.0.0"\n  }\n}\n'}, "range-conflict", "package.json", 7),
    ("skew-npm", two("4.17.0", "4.17.21"), "version-skew", "b/package.json", 2),
    ("skew-cargo", {"a/Cargo.toml": CARGO.replace('"1"', '"1.0.100"'), "b/Cargo.toml": CARGO.replace('"1"', '"1.0.200"')}, "version-skew", "b/Cargo.toml", 6),
    ("skew-nuget", {"a/a.csproj": NUGET.format(name="Newtonsoft.Json", version="12.0.1"), "b/b.csproj": NUGET.format(name="Newtonsoft.Json", version="13.0.3")}, "version-skew", "b/b.csproj", 3),
    ("skew-gradle", {"a/build.gradle": 'dependencies {\n  implementation "org.x:y:1.0"\n}\n', "b/build.gradle": 'dependencies {\n  implementation "org.x:y:2.0"\n}\n'}, "version-skew", "b/build.gradle", 2),
    ("skew-npm-dev", {"a/package.json": '{\n  "devDependencies": { "jest": "29.0.0" }\n}\n', "b/package.json": '{\n  "devDependencies": { "jest": "30.0.0" }\n}\n'}, "version-skew", "b/package.json", 2),
    ("lock-py-missing", {"pyproject.toml": PYPROJECT.replace("requests", "flask"), "uv.lock": UV_LOCK, "app.py": "import flask\n"}, "lockfile-mismatch", "pyproject.toml", 4),
    ("lock-py-version", {"pyproject.toml": PYPROJECT.replace(">=2", ">=3"), "uv.lock": UV_LOCK, "app.py": "import requests\n"}, "lockfile-mismatch", "pyproject.toml", 4),
    ("lock-npm-spec", {"package.json": PACKAGE, "package-lock.json": locked("^1.1.0")}, "lockfile-mismatch", "package.json", 4),
    ("lock-npm-missing", {"package.json": PACKAGE, "package-lock.json": json.dumps({"lockfileVersion": 3, "packages": {"": {"dependencies": {"other": "1.0.0"}}}})}, "lockfile-mismatch", "package.json", 4),
    ("lock-pnpm-spec", {"package.json": PACKAGE, "pnpm-lock.yaml": pnpm("^1.1.0")}, "lockfile-mismatch", "package.json", 4),
    ("lock-cargo-missing", {"Cargo.toml": CARGO, "Cargo.lock": CARGO_LOCK.split("[[package]]\nname = \"serde\"")[0]}, "lockfile-mismatch", "Cargo.toml", 6),
    ("lock-go-sum-missing", {"go.mod": GOMOD, "go.sum": "github.com/other/pkg v1.0.0 h1:abc=\n"}, "lockfile-mismatch", "go.mod", 5),
]
# Tabela ma kolumny: nazwa, pliki i reguła.
OKS = [
    ("undeclared-alias-yaml", {"pyproject.toml": '[project]\nname = "a"\ndependencies = ["pyyaml>=6"]\n', "app.py": "import yaml\n"}, "undeclared"),
    ("undeclared-stdlib-local-optional", {"pyproject.toml": PYPROJECT, "app.py": "import os\nimport requests\nimport helper\ntry:\n    import orjson\nexcept ImportError:\n    orjson = None\n", "helper.py": "x = 1\n"}, "undeclared"),
    ("undeclared-ts-declared-builtin-relative", {"package.json": PACKAGE, "src/a.ts": 'import fs from "node:fs";\nimport p from "path";\nimport l from "left-pad/lib";\nimport b from "./b";\n'}, "undeclared"),
    ("undeclared-go-stdlib-own-module", {"go.mod": GOMOD, "main.go": 'package main\n\nimport (\n\t"fmt"\n\t"example.com/app/internal"\n\t"github.com/a/b/sub"\n)\n'}, "undeclared"),
    ("undeclared-rust-std-and-mod", {"Cargo.toml": CARGO, "src/main.rs": "mod helper;\nuse std::fmt;\nuse helper::run;\nuse serde::Serialize;\n"}, "undeclared"),
    ("unused-py-used-by-alias", {"pyproject.toml": '[project]\nname = "a"\ndependencies = [\n  "pyyaml>=6",\n]\n', "app.py": "import yaml\n"}, "unused"),
    ("unused-ts-used-in-config", {"package.json": PACKAGE, "src/a.ts": "export const a = 1;\n", "vite.config.ts": 'import x from "left-pad";\n'}, "unused"),
    ("unused-ts-used-in-script", {"package.json": '{\n  "name": "x",\n  "scripts": { "build": "left-pad run" },\n  "dependencies": {\n    "left-pad": "^1.0.0"\n  }\n}\n', "src/a.ts": "export const a = 1;\n"}, "unused"),
    ("unused-go-indirect", {"go.mod": GOMOD.replace("v1.0.0", "v1.0.0 // indirect"), "main.go": 'package main\n\nimport "fmt"\n'}, "unused"),
    ("unused-rust-used", {"Cargo.toml": CARGO, "src/main.rs": "fn main() { let _ = serde::de::IgnoredAny; }\n"}, "unused"),
    ("duplicate-py-different-groups", {"pyproject.toml": '[project]\nname = "a"\ndependencies = ["requests>=2"]\n\n[dependency-groups]\ndev = ["requests>=2"]\n', "app.py": "import requests\n"}, "duplicate"),
    ("duplicate-distinct-packages", {"requirements.txt": "flask==3.0\nrequests==2.0\n"}, "duplicate"),
    ("duplicate-go-distinct", {"go.mod": GOMOD + "require github.com/a/c v1.0.0\n"}, "duplicate"),
    ("range-py-compatible", {"pyproject.toml": PYPROJECT, "requirements.txt": "requests<3\n", "app.py": "import requests\n"}, "range-conflict"),
    ("range-py-same", {"pyproject.toml": PYPROJECT, "requirements.txt": "requests>=2\n", "app.py": "import requests\n"}, "range-conflict"),
    ("range-npm-compatible", {"package.json": '{\n  "dependencies": {\n    "a": "^1.0.0"\n  },\n  "devDependencies": {\n    "a": "~1.2.0"\n  }\n}\n'}, "range-conflict"),
    ("skew-same-version", two("4.17.21", "4.17.21"), "version-skew"),
    ("skew-workspace-specs", {"a/package.json": '{\n  "dependencies": { "core": "workspace:*" }\n}\n', "b/package.json": '{\n  "dependencies": { "core": "workspace:^" }\n}\n'}, "version-skew"),
    ("skew-different-packages", {"a/a.csproj": NUGET.format(name="A", version="1"), "b/b.csproj": NUGET.format(name="B", version="2")}, "version-skew"),
    ("lock-py-consistent", {"pyproject.toml": PYPROJECT, "uv.lock": UV_LOCK, "app.py": "import requests\n"}, "lockfile-mismatch"),
    ("lock-npm-consistent", {"package.json": PACKAGE, "package-lock.json": locked("^1.0.0")}, "lockfile-mismatch"),
    ("lock-pnpm-consistent", {"package.json": PACKAGE, "pnpm-lock.yaml": pnpm("^1.0.0")}, "lockfile-mismatch"),
    ("lock-cargo-consistent", {"Cargo.toml": CARGO, "Cargo.lock": CARGO_LOCK}, "lockfile-mismatch"),
    ("lock-go-consistent", {"go.mod": GOMOD, "go.sum": "github.com/a/b v1.0.0 h1:abc=\ngithub.com/a/b v1.0.0/go.mod h1:def=\n"}, "lockfile-mismatch"),
]


def found(files):
    """Funkcja zwraca ustalenia kontroli dla plików w pamięci."""
    return checks.analyze_files(files, {})


class Versions(unittest.TestCase):
    def test_python_ranges(self):
        self.assertTrue(versions.compatible(">=2", "<3", False))
        self.assertFalse(versions.compatible("<1", ">=1", False))
        self.assertFalse(versions.compatible("==1.0", "==2.0", False))
        self.assertTrue(versions.compatible("==1.*", ">=1.5", False))
        self.assertFalse(versions.compatible("~=1.4", ">=2", False))

    def test_npm_ranges(self):
        self.assertFalse(versions.compatible("^1.2.3", "^2.0.0", True))
        self.assertTrue(versions.compatible("^1.2.3", "~1.4.0", True))
        self.assertTrue(versions.compatible(">=1 <3", "2.0.0", True))
        self.assertTrue(versions.compatible("^1.0.0 || ^2.0.0", "3.0.0", True))

    def test_satisfies(self):
        self.assertTrue(versions.satisfies("2.31.0", ">=2", False))
        self.assertFalse(versions.satisfies("1.0.0", ">=2", False))

    def test_every_rule_has_five_bugs_and_three_correct_cases(self):
        for rule in {item[2] for item in BUGS}:
            self.assertGreaterEqual(sum(1 for item in BUGS if item[2] == rule), 5, rule)
            self.assertGreaterEqual(sum(1 for item in OKS if item[2] == rule), 3, rule)

    def test_ignore_setting_skips_package(self):
        files = {"pyproject.toml": PYPROJECT, "app.py": "import requests\nimport flask\n"}
        self.assertEqual([item for item in checks.analyze_files(files, {"ignore": ["flask"]}) if item.rule == "dependencies.undeclared"], [])

    def test_findings_are_sorted_and_have_explanations(self):
        result = found({"pyproject.toml": PYPROJECT, "app.py": "import flask\nimport numpy\n"})
        self.assertEqual([item.line for item in result if item.rule == "dependencies.undeclared"], [1, 2])
        self.assertTrue(all(item.message and item.expected for item in result))


class Corpus(unittest.TestCase):
    pass


for _name, _files, _rule, _path, _line in BUGS:
    setattr(Corpus, f"test_bug_{_name.replace('-', '_')}", (lambda files, rule, path, line: lambda self: self.assertIn((path, line), [(item.path, item.line) for item in found(files) if item.rule == f"dependencies.{rule}"],
                                                                                                                  f"brak {rule} w {path}:{line}: {[item.render() for item in found(files)]}"))(_files, _rule, _path, _line))
for _name, _files, _rule in OKS:
    setattr(Corpus, f"test_ok_{_name.replace('-', '_')}", (lambda files, rule: lambda self: self.assertEqual([item.render() for item in found(files) if item.rule == f"dependencies.{rule}"], []))(_files, _rule))


if __name__ == "__main__":
    unittest.main()

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
