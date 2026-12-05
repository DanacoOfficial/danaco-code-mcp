# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/lsp/tests/test_operations.py
# Responsibility:   Testy operacji Lsp.
# Dependencies:     none
# Author:           Danaco Official
# Version:          1.0.0, 2026-12-05
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Testy operacji Lsp: normalizacja odpowiedzi, walidacja, serwer próbny, rezerwa lokalna i awarie serwera."""
from __future__ import annotations

import os
import shutil
import unittest
from unittest import mock

import lsp_helpers as helpers
from danaco_lsp import client, operations, pool, servers


class NormalizationTests(unittest.TestCase):
    def test_columns_utf16(self) -> None:
        text = "a😀bc"
        self.assertEqual(operations.to_lsp_column(text, 1), 0)
        self.assertEqual(operations.to_lsp_column(text, 3), 3)
        self.assertEqual(operations.from_lsp_column(text, 3), 3)
        self.assertEqual(operations.from_lsp_column(text, 0), 1)
        self.assertEqual(operations.from_lsp_column(text, 99), len(text) + 1)

    def test_hover_text(self) -> None:
        self.assertEqual(operations.hover_text({"contents": "a"}), "a")
        self.assertEqual(operations.hover_text({"contents": {"kind": "markdown", "value": " b "}}), "b")
        self.assertEqual(operations.hover_text({"contents": [{"language": "py", "value": "c"}, "d", 3]}), "c\n\nd")
        self.assertEqual(operations.hover_text(None), "")

    def test_locations(self) -> None:
        with helpers.tempfile.TemporaryDirectory() as base:
            path = helpers.write(base, "a.py", "x = 1\nyy = 2\n")
            uri = client.path_to_uri(path)
            rng = {"start": {"line": 1, "character": 0}, "end": {"line": 1, "character": 2}}
            found = operations.normalize_locations([{"uri": uri, "range": rng}, {"targetUri": uri, "targetSelectionRange": rng}, "bad"])
            self.assertEqual([(i["line"], i["column"], i["end_column"], i["text"]) for i in found], [(2, 1, 3, "yy = 2")] * 2)
            self.assertEqual(operations.normalize_locations({"uri": uri, "range": rng})[0]["path"], path)
        self.assertEqual(operations.normalize_locations(None), [])

    def test_symbols_hierarchy_and_information(self) -> None:
        with helpers.tempfile.TemporaryDirectory() as base:
            path = helpers.write(base, "a.py", "class A:\n    def f(self): ...\n")
            point = lambda line, ch: {"line": line, "character": ch}  # noqa: E731
            tree = [{"name": "A", "kind": 5, "range": {"start": point(0, 0), "end": point(1, 20)}, "selectionRange": {"start": point(0, 6), "end": point(0, 7)},
                     "children": [{"name": "f", "kind": 6, "detail": "(self)", "range": {"start": point(1, 0), "end": point(1, 20)},
                                   "selectionRange": {"start": point(1, 8), "end": point(1, 9)}}]}, "bad"]
            found = operations.normalize_symbols(tree, path)
            self.assertEqual([(i["name"], i["kind"], i["container"], i["line"]) for i in found], [("A", "class", "", 1), ("f", "method", "A", 2)])
            info = [{"name": "g", "kind": 12, "containerName": "m", "location": {"uri": client.path_to_uri(path), "range": {"start": point(1, 0), "end": point(1, 3)}}},
                    {"name": "h", "kind": 999}]
            flat = operations.normalize_symbols(info, path)
            self.assertEqual([(i["name"], i["kind"], i["container"], i["line"]) for i in flat], [("g", "function", "m", 2), ("h", "variable", "", 1)])
            self.assertEqual(operations.normalize_symbols(None, path), [])

    def test_diagnostics(self) -> None:
        with helpers.tempfile.TemporaryDirectory() as base:
            path = helpers.write(base, "a.py", "x = 1\n")
            found = operations.normalize_diagnostics([{"range": {"start": {"line": 0, "character": 2}}, "severity": 2, "message": " m ", "source": "s", "code": 5},
                                                      {"message": "bez zakresu"}], path)
            self.assertEqual(found[0], {"line": 1, "column": 3, "severity": "warning", "message": "m", "source": "s", "code": "5"})
            self.assertEqual((found[1]["severity"], found[1]["code"]), ("error", ""))


class OperationCase(helpers.ProjectCase):
    def run_op(self, name: str, **kwargs: object) -> dict:
        return operations.Operation(name, **kwargs).run()

    def expect(self, code: str, name: str, **kwargs: object) -> None:
        with self.assertRaises(operations.OperationError) as caught:
            self.run_op(name, **kwargs)
        self.assertEqual(caught.exception.code, code)


class ValidationTests(OperationCase):
    def test_errors(self) -> None:
        self.expect("invalid_argument", "unknown", file=self.module)
        self.expect("invalid_argument", "hover")
        self.expect("invalid_argument", "workspace_symbols")
        self.expect("not_found", "hover", file=os.path.join(self.root, "none.py"))
        self.expect("invalid_argument", "hover", file=os.path.join(self.root, "pyproject.toml"))
        self.expect("invalid_argument", "hover", file=self.module, language="cobol")
        self.expect("not_found", "workspace_symbols", query="x", root=os.path.join(self.root, "none"))

    def test_protected_paths(self) -> None:
        with mock.patch("danaco_core.mcp_guard.check_path", side_effect=operations.mcp_guard.PolicyDenied()):
            self.expect("protected_path", "hover", file=self.module)

    def test_root_default_is_project_marker_or_cwd(self) -> None:
        self.assertEqual(operations.Operation("hover", file=self.module).root, self.root)
        with mock.patch("os.getcwd", return_value=self.root):
            self.assertEqual(operations.Operation("workspace_symbols", query="x").root, self.root)


class FallbackTests(OperationCase):
    def test_document_symbols(self) -> None:
        result = self.run_op("document_symbols", file=self.module)
        self.assertEqual((result["analysis"], result["server"], result["language"]), ("ast", "", "python"))
        self.assertIn("Alpha", [i["name"] for i in result["symbols"]])
        self.assertEqual(self.run_op("document_symbols", file=self.module, limit=2)["total"] > 2, True)

    def test_workspace_symbols(self) -> None:
        result = self.run_op("workspace_symbols", query="widget", root=self.root)
        self.assertEqual((result["analysis"], [i["name"] for i in result["symbols"]]), ("index", ["Widget"]))
        self.assertEqual(self.run_op("workspace_symbols", query="alpha", file=self.module)["symbols"][0]["name"], "Alpha")

    def test_definition_hover_references(self) -> None:
        other = os.path.join(self.root, "pkg", "other.py")
        definition = self.run_op("definition", file=other, line=3, column=9)
        self.assertEqual((definition["analysis"], definition["locations"][0]["line"], definition["word"]), ("index", 4, "Alpha"))
        self.assertEqual(definition["locations"][0]["text"], "class Alpha:")
        hover = self.run_op("hover", file=other, line=3, column=9)
        self.assertIn("class Alpha", hover["hover"])
        references = self.run_op("references", file=other, line=3, column=9)
        self.assertEqual((references["analysis"], references["count"]), ("text", 3))

    def test_position_errors(self) -> None:
        other = os.path.join(self.root, "pkg", "other.py")
        self.expect("no_match", "definition", file=other, line=2, column=1)
        helpers.write(self.root, "pkg/lonely.py", "unknown_name = unknown_name2\n")
        self.expect("not_found", "definition", file=os.path.join(self.root, "pkg", "lonely.py"), line=1, column=17)

    def test_diagnostics_python_and_others(self) -> None:
        clean = self.run_op("diagnostics", file=self.module)
        self.assertEqual((clean["analysis"], clean["count"]), ("ast", 0))
        broken = helpers.write(self.root, "pkg/broken.py", "def (:\n")
        found = self.run_op("diagnostics", file=broken)
        self.assertEqual((found["count"], found["diagnostics"][0]["severity"], found["diagnostics"][0]["source"]), (1, "error", "ast"))
        self.expect("not_found", "diagnostics", file=os.path.join(self.root, "web", "app.js"))

    def test_unreadable_file(self) -> None:
        with mock.patch.object(operations.symbols, "MAX_FILE_BYTES", 3):
            self.expect("too_large", "document_symbols", file=self.module)


class FakeServerTests(helpers.FakeServerCase):
    def run_op(self, name: str, **kwargs: object) -> dict:
        return operations.Operation(name, lsp_pool=self.pool, **kwargs).run()

    def test_all_operations_through_server(self) -> None:
        definition = self.run_op("definition", file=self.module, line=1, column=1)
        self.assertEqual((definition["analysis"], definition["server"]), ("lsp", os.path.basename(helpers.FAKE_COMMAND[0])))
        self.assertEqual((definition["locations"][0]["line"], definition["locations"][0]["column"]), (1, 5))
        self.assertEqual(self.run_op("references", file=self.module, include_declaration=False)["count"], 2)
        self.assertIn("def x()", self.run_op("hover", file=self.module)["hover"])
        tree = self.run_op("document_symbols", file=self.module)
        self.assertEqual([(i["name"], i["container"]) for i in tree["symbols"]], [("Outer", ""), ("inner", "Outer")])
        diagnostics = self.run_op("diagnostics", file=self.module, timeout_s=10)
        self.assertEqual(diagnostics["diagnostics"][0]["message"], "uwaga")
        workspace = self.run_op("workspace_symbols", query="emit", file=self.module)
        self.assertEqual(workspace["symbols"][0]["name"], "emit")
        self.assertEqual(len(self.pool.active()), 1)

    def test_empty_definition_from_server(self) -> None:
        self.assertEqual(self.run_op("definition", file=self.module, line=51)["locations"], [])

    def test_server_error_is_reported(self) -> None:
        with self.assertRaises(operations.OperationError) as caught:
            self.run_op("hover", file=self.module, line=100)
        self.assertEqual(caught.exception.code, "invalid_argument")

    def test_timeout_falls_back_with_warning(self) -> None:
        long_file = helpers.write(self.root, "pkg/long.py", "Alpha\n" * 80)
        result = self.run_op("definition", file=long_file, line=78, column=1, timeout_s=1)
        self.assertEqual(result["analysis"], "index")
        self.assertIn("nie odpowiedział", result["warning"])

    def test_start_failure_falls_back(self) -> None:
        with mock.patch.object(self.pool, "acquire", side_effect=client.LspError("nie wystartował", "not_found")):
            result = self.run_op("document_symbols", file=self.module)
        self.assertEqual(result["analysis"], "ast")
        self.assertIn("nie wystartował", result["warning"])


@unittest.skipUnless(shutil.which("pyright-langserver"), "pyright-langserver niedostępny na hoście")
class RealServerTests(helpers.ProjectCase):
    servers_mode = "auto"

    def test_pyright_definition_and_symbols(self) -> None:
        test_pool = pool.Pool()
        self.addCleanup(test_pool.shutdown)
        other = os.path.join(self.root, "pkg", "other.py")
        found = operations.Operation("definition", file=other, line=3, column=9, timeout_s=60, lsp_pool=test_pool).run()
        if found["analysis"] != "lsp":
            self.skipTest("serwer pyright niedostępny: " + found.get("warning", ""))
        self.assertTrue(found["locations"][0]["path"].endswith("sample.py"))
        outline = operations.Operation("document_symbols", file=self.module, timeout_s=60, lsp_pool=test_pool).run()
        self.assertIn("Alpha", [item["name"] for item in outline["symbols"]])
        self.assertTrue(servers.availability()["python"])


if __name__ == "__main__":
    unittest.main()

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
