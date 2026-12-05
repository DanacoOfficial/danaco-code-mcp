# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/lsp/tests/test_symbols.py
# Responsibility:   Testy lokalnego indeksu symboli.
# Dependencies:     none
# Author:           Danaco Official
# Version:          1.0.0, 2026-12-05
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Testy lokalnego indeksu symboli: ast, ctags, wyrażenia regularne, przeglądanie plików, wyszukiwanie i rezerwa referencji."""
from __future__ import annotations

import os
import unittest
from unittest import mock

import lsp_helpers as helpers
from danaco_lsp import symbols


def names(items: list[dict], kind: str = "") -> list[str]:
    return [item["name"] for item in items if not kind or item["kind"] == kind]


class PythonSymbolTests(unittest.TestCase):
    def test_structure(self) -> None:
        found = symbols.python_symbols("m.py", helpers.SAMPLE)
        by_name = {item["name"]: item for item in found}
        self.assertEqual(by_name["Alpha"]["kind"], "class")
        self.assertEqual((by_name["Alpha"]["line"], by_name["Alpha"]["end_line"]), (4, 10))
        self.assertEqual((by_name["run"]["kind"], by_name["run"]["container"]), ("method", "Alpha"))
        self.assertEqual(by_name["run"]["detail"], "def run(self, value, *rest, key)")
        self.assertEqual(by_name["load"]["detail"], "async def load(path)")
        self.assertEqual((by_name["LIMIT"]["kind"], by_name["MAX_SIZE"]["kind"], by_name["name"]["kind"]), ("field", "constant", "variable"))

    def test_nested_and_annotated(self) -> None:
        found = symbols.python_symbols("m.py", "class A:\n    class B:\n        def f(self, **kw): ...\nx: int = 1\nfor i in []: pass\na, b = 1, 2\n")
        self.assertEqual([(i["name"], i["container"]) for i in found], [("A", ""), ("B", "A"), ("f", "A.B"), ("x", "")])

    def test_syntax_error_gives_empty(self) -> None:
        self.assertEqual(symbols.python_symbols("m.py", "def (:\n"), [])
        self.assertEqual(symbols.python_symbols("m.py", "x = \x00\n"), [])


class RegexSymbolTests(unittest.TestCase):
    def test_javascript_and_typescript(self) -> None:
        text = ("export class Widget {}\nexport default async function render() {}\nconst helper = async (a) => a;\n"
                "const LIMIT = 5;\ninterface Props {}\nexport type Id = string;\nexport const enum Mode {}\nfunction* gen() {}\n")
        self.assertEqual(names(symbols.regex_symbols("a.ts", text, "typescript")), ["Widget", "render", "helper", "LIMIT", "Props", "Id", "Mode", "gen"])
        self.assertEqual(names(symbols.regex_symbols("a.js", text, "javascript")), ["Widget", "render", "helper", "LIMIT", "gen"])

    def test_go_rust_c(self) -> None:
        go = "package x\nfunc Run(a int) {}\nfunc (s *S) Method() {}\ntype Server struct {}\nconst Max = 1\n"
        self.assertEqual(names(symbols.regex_symbols("a.go", go, "go")), ["Run", "Method", "Server", "Max"])
        rust = "pub fn run() {}\npub(crate) async fn go() {}\nstruct S;\npub enum E {}\npub trait T {}\nmod m {}\n"
        self.assertEqual(names(symbols.regex_symbols("a.rs", rust, "rust")), ["run", "go", "S", "E", "T", "m"])
        c = "#define SIZE 4\nstruct node {\n};\nint main(int argc, char **argv) {\n}\n"
        self.assertEqual(names(symbols.regex_symbols("a.c", c, "c")), ["SIZE", "node", "main"])
        self.assertIn("Foo", names(symbols.regex_symbols("a.cpp", "class Foo {\n};\n", "cpp")))
        self.assertEqual(symbols.regex_symbols("a.txt", "def x", "plain"), [])

    def test_kind_normalization(self) -> None:
        self.assertEqual(symbols.normalize_kind("Member"), "method")
        self.assertEqual(symbols.normalize_kind("namespace"), "module")
        self.assertEqual(symbols.normalize_kind(" CLASS "), "class")
        self.assertEqual(symbols.normalize_kind(""), "")


@unittest.skipUnless(symbols.ctags_available(), "ctags niedostępny na hoście")
class CtagsTests(helpers.ProjectCase):
    def test_ctags_symbols(self) -> None:
        found = symbols.ctags_symbols([os.path.join(self.root, "web", "app.js")])
        self.assertIn("Widget", names(found))
        self.assertEqual(symbols.ctags_symbols([]), [])

    def test_file_symbols_sources(self) -> None:
        found, source = symbols.file_symbols(os.path.join(self.root, "web", "app.js"))
        self.assertEqual(source, "ctags")
        self.assertIn("render", names(found))

    def test_ctags_failure_modes(self) -> None:
        import subprocess
        with mock.patch("subprocess.run", side_effect=subprocess.TimeoutExpired("ctags", 1)):
            self.assertEqual(symbols.ctags_symbols(["x.js"]), [])
        with mock.patch("subprocess.run", side_effect=OSError):
            self.assertEqual(symbols.ctags_symbols(["x.js"]), [])
        completed = mock.Mock(stdout='nie-json\n{"_type": "ptag", "name": "x"}\n{"_type": "tag", "name": "ok", "kind": "function", "path": "p", "line": 3}\n')
        with mock.patch("subprocess.run", return_value=completed):
            self.assertEqual(names(symbols.ctags_symbols(["x.js"])), ["ok"])


class IndexTests(helpers.ProjectCase):
    def test_file_symbols_python_regex_and_none(self) -> None:
        found, source = symbols.file_symbols(self.module)
        self.assertEqual(source, "ast")
        self.assertIn("Alpha", names(found))
        with mock.patch.object(symbols, "ctags_available", return_value=False):
            found, source = symbols.file_symbols(os.path.join(self.root, "web", "app.js"))
            self.assertEqual(source, "regex")
            self.assertIn("Widget", names(found))
            self.assertEqual(symbols.file_symbols(os.path.join(self.root, "pyproject.toml")), ([], "none"))
        self.assertEqual(symbols.file_symbols(os.path.join(self.root, "missing.py")), ([], "none"))
        self.assertEqual(symbols.file_symbols("x.py", "def a(): ...")[1], "ast")

    def test_read_text_limit(self) -> None:
        with mock.patch.object(symbols, "MAX_FILE_BYTES", 5):
            self.assertIsNone(symbols.read_text(self.module))

    def test_iter_files_skips_and_filters(self) -> None:
        files = [os.path.relpath(path, self.root) for path in symbols.iter_files(self.root)]
        self.assertEqual(files, ["pkg/other.py", "pkg/sample.py", "web/app.js"])
        self.assertEqual([os.path.basename(p) for p in symbols.iter_files(self.root, language="javascript")], ["app.js"])
        self.assertEqual([os.path.basename(p) for p in symbols.iter_files(self.root, glob="sample.*")], ["sample.py"])
        self.assertEqual([os.path.basename(p) for p in symbols.iter_files(self.root, glob="web/*.js")], ["app.js"])
        self.assertEqual(symbols.iter_files(self.module), [self.module])

    def test_iter_files_respects_protection_and_cap(self) -> None:
        with mock.patch("danaco_core.mcp_guard.is_protected", side_effect=lambda path, *a, **k: path.endswith("other.py")):
            self.assertNotIn("other.py", [os.path.basename(p) for p in symbols.iter_files(self.root)])
        with mock.patch.object(symbols, "MAX_FILES", 1):
            self.assertEqual(len(symbols.iter_files(self.root)), 1)
            self.assertTrue(symbols.index(self.root)[2])

    def test_index_without_ctags_uses_regex(self) -> None:
        with mock.patch.object(symbols, "ctags_available", return_value=False):
            _, sources, _ = symbols.index(self.root)
        self.assertEqual(sources, {"ast": 2, "regex": 1})

    def test_index_failed_ctags_falls_back_to_regex(self) -> None:
        with mock.patch.object(symbols, "ctags_available", return_value=True), mock.patch.object(symbols, "ctags_symbols", return_value=[]):
            found, sources, _ = symbols.index(self.root)
        self.assertEqual(sources, {"ast": 2, "regex": 1})
        self.assertIn("Widget", names(found))

    def test_search_ranking_modes_and_kinds(self) -> None:
        found = symbols.search(self.root, "alpha")
        self.assertEqual(names(found["symbols"]), ["Alpha"])
        self.assertEqual(found["sources"].get("ast"), 2)
        self.assertEqual(names(symbols.search(self.root, "l", kind="class")["symbols"]), ["Alpha", "Widget"][:len(names(symbols.search(self.root, "l", kind="class")["symbols"]))])
        self.assertEqual(names(symbols.search(self.root, "^A", mode="regex")["symbols"]), ["Alpha"])
        self.assertEqual(names(symbols.search(self.root, "run", mode="exact")["symbols"]), ["run"])
        self.assertEqual(names(symbols.search(self.root, "MAX", mode="prefix")["symbols"]), ["MAX_SIZE"])
        self.assertEqual(symbols.search(self.root, "nothing")["total"], 0)
        everything = symbols.search(self.root, "", limit=3)
        self.assertEqual((len(everything["symbols"]), everything["truncated"]), (3, True))
        with self.assertRaises(Exception):
            symbols.search(self.root, "(", mode="regex")

    def test_search_orders_exact_first(self) -> None:
        helpers.write(self.root, "pkg/more.py", "def run(): ...\ndef runner(): ...\ndef rerun(): ...\n")
        order = names(symbols.search(self.root, "run", language="python")["symbols"])
        self.assertEqual(order[:2], ["run", "run"])
        self.assertLess(order.index("runner"), order.index("rerun"))


class WordTests(unittest.TestCase):
    def test_word_at(self) -> None:
        text = "def emit(kind, $x):\n    return emit\n"
        self.assertEqual(symbols.word_at(text, 1, 5), "emit")
        self.assertEqual(symbols.word_at(text, 1, 9), "emit")
        self.assertEqual(symbols.word_at(text, 1, 16), "$x")
        self.assertEqual(symbols.word_at(text, 2, 12), "emit")
        self.assertEqual(symbols.word_at("a  b\n", 1, 3), "")
        self.assertEqual(symbols.word_at(text, 9, 1), "")


class UsesTests(helpers.ProjectCase):
    def test_find_uses(self) -> None:
        uses = symbols.find_uses(self.root, "Alpha")
        self.assertEqual([(os.path.basename(u["path"]), u["line"], u["column"]) for u in uses],
                         [("other.py", 1, 24),("other.py", 3, 9), ("sample.py", 4, 7)])
        self.assertEqual(symbols.find_uses(self.root, "Alpha", limit=1)[0]["text"], "from pkg.sample import Alpha")
        self.assertEqual(symbols.find_uses(self.root, "Alph"), [])
        self.assertEqual(symbols.find_uses(self.root, "Alpha", language="javascript"), [])


if __name__ == "__main__":
    unittest.main()

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
