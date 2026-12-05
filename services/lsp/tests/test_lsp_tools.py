# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/lsp/tests/test_lsp_tools.py
# Responsibility:   Testy narzędzi Lsp i SearchCode przez serwer programu.
# Dependencies:     none
# Author:           Danaco Official
# Version:          1.0.0, 2026-12-05
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Testy narzędzi Lsp i SearchCode przez serwer programu: wyniki, błędy, serwer próbny i zdarzenia podglądu wyszukiwań."""
from __future__ import annotations

import os
import unittest
from unittest import mock

import lsp_helpers as helpers
from danaco_core import naming
from danaco_lsp import program, servers, tools


class ProgramTests(unittest.TestCase):
    def test_declaration(self) -> None:
        info = program.program()
        self.assertEqual((info.key, info.title), ("lsp", "Danaco Lsp"))
        self.assertEqual(info.tool_names(), ["Lsp", "SearchCode"])
        self.assertEqual(naming.check({"lsp": info.tool_names()}), [])

    def test_descriptions_follow_style(self) -> None:
        for spec in program.program().server._tools().values():
            self.assertIn("# Instrukcje", spec.description)
            self.assertIn("NIE należy używać", spec.description)
            self.assertIn("Przykład:", spec.description)

    def test_instructions_list_available_servers(self) -> None:
        with mock.patch("shutil.which", side_effect=lambda name: "/bin/gopls" if name == "gopls" else None):
            self.assertIn("go (gopls)", tools.instructions())
        with mock.patch("shutil.which", return_value=None):
            self.assertIn("brak serwerów", tools.instructions())

    def test_setup_registers_shutdown(self) -> None:
        with mock.patch("atexit.register") as register:
            tools.register_state()
        register.assert_called_once()


class SearchCodeTests(helpers.ProjectCase):
    def test_search_and_preview(self) -> None:
        result = self.call("SearchCode", query="alpha", path=self.root)
        self.assertFalse(result.get("isError"))
        self.assertIn("pkg/sample.py:4 class Alpha", self.text(result))
        event = self.events("SearchCode")[0]
        self.assertEqual((event["kind"], event["family"], event["state"]), ("search", "Search", "ok"))
        self.assertEqual(event["hits"], {"count": 1, "first": ["pkg/sample.py:4"]})
        self.assertEqual((event["pattern"], event["path"]), ("alpha", self.root))

    def test_filters(self) -> None:
        self.assertIn("run", self.text(self.call("SearchCode", query="run", path=self.root, kind="method", match="exact")))
        self.assertIn("Brak symboli", self.text(self.call("SearchCode", query="zzz", path=self.root)))
        self.assertIn("Widget", self.text(self.call("SearchCode", query="Widget", path=self.root, glob="*.js", language="javascript")))
        self.assertIn("Alpha", self.text(self.call("SearchCode", query="^Al", path=self.module, match="regex")))

    def test_limit_hint_and_json(self) -> None:
        text = self.text(self.call("SearchCode", query="a", path=self.root, limit=2))
        self.assertIn("pokazano 2 z", text)
        data = self.data(self.call("SearchCode", query="Alpha", path=self.root, format="json"))
        self.assertEqual((data["count"], data["analysis"]), (1, "index"))

    def test_default_path_is_working_directory(self) -> None:
        with mock.patch("os.getcwd", return_value=self.root):
            self.assertIn("Alpha", self.text(self.call("SearchCode", query="Alpha")))

    def test_files_cap_warning(self) -> None:
        with mock.patch.object(tools.symbols, "MAX_FILES", 1):
            self.assertIn("przeszukano tylko 1 plików", self.text(self.call("SearchCode", query="a", path=self.root)))

    def test_errors(self) -> None:
        cases = (({"query": "x", "path": os.path.join(self.root, "none")}, "not_found"), ({"query": "("  , "match": "regex"}, "invalid_argument"),
                 ({"query": "x", "language": "cobol"}, "invalid_argument"), ({"query": "x", "match": "fuzzy"}, "invalid_argument"),
                 ({"query": "x", "limit": 0}, "invalid_argument"), ({}, "invalid_argument"))
        for arguments, code in cases:
            with self.subTest(arguments=arguments):
                arguments.setdefault("path", self.root)
                result = self.call("SearchCode", **arguments)
                self.assertTrue(result["isError"])
                self.assertIn(code, self.text(result))

    def test_protected_path(self) -> None:
        with mock.patch("danaco_core.mcp_guard.check_path", side_effect=tools.mcp_guard.PolicyDenied()):
            self.assertIn("protected_path", self.text(self.call("SearchCode", query="x", path=self.root)))


class LspToolTests(helpers.ProjectCase):
    def test_document_symbols_and_preview(self) -> None:
        result = self.call("Lsp", operation="document_symbols", file=self.module)
        self.assertIn("pkg/sample.py:4 class Alpha", self.text(result).replace(self.root + "/", ""))
        event = self.events("Lsp")[0]
        self.assertEqual((event["analysis"], event["hits"]["count"] > 3), ("ast", True))

    def test_definition_and_hover_fallback(self) -> None:
        other = os.path.join(self.root, "pkg", "other.py")
        self.assertIn("class Alpha", self.text(self.call("Lsp", operation="definition", file=other, line=3, column=9)))
        self.assertIn("class Alpha", self.text(self.call("Lsp", operation="hover", file=other, line=3, column=9)))
        self.assertIn("other.py:3:9", self.text(self.call("Lsp", operation="references", file=other, line=3, column=9)))
        self.assertEqual(self.events("Lsp")[-1]["summary"], "references: 3 wyników (text)")

    def test_diagnostics_text(self) -> None:
        broken = helpers.write(self.root, "pkg/broken.py", "def (:\n")
        self.assertIn("1:", self.text(self.call("Lsp", operation="diagnostics", file=broken)))
        self.assertIn("Brak wyników", self.text(self.call("Lsp", operation="diagnostics", file=self.module)))

    def test_workspace_symbols(self) -> None:
        self.assertIn("Widget", self.text(self.call("Lsp", operation="workspace_symbols", query="widget", root=self.root)))

    def test_errors(self) -> None:
        for arguments in ({}, {"operation": "rename", "file": "x"}, {"operation": "hover"}, {"operation": "hover", "file": "/nonexistent/a.py"},
                          {"operation": "hover", "file": "x", "line": 0}, {"operation": "hover", "file": "x", "timeout_s": 500}):
            with self.subTest(arguments=arguments):
                self.assertTrue(self.call("Lsp", **arguments)["isError"])

    def test_empty_hover_message(self) -> None:
        empty = {"operation": "hover", "analysis": "lsp", "server": "x", "language": "python", "file": self.module, "root": self.root, "hover": ""}
        with mock.patch.object(tools.operations.Operation, "run", return_value=empty):
            self.assertIn("Brak informacji hover", self.text(self.call("Lsp", operation="hover", file=self.module)))

    def test_warning_is_appended(self) -> None:
        data = {"operation": "definition", "analysis": "index", "server": "", "language": "python", "file": self.module, "root": self.root,
                "locations": [], "count": 0, "total": 0, "warning": "serwer padł"}
        with mock.patch.object(tools.operations.Operation, "run", return_value=data):
            self.assertIn("ostrzeżenie: serwer padł", self.text(self.call("Lsp", operation="definition", file=self.module)))


class FakeServerToolTests(helpers.FakeServerCase):
    def test_lsp_through_server(self) -> None:
        text = self.text(self.call("Lsp", operation="references", file=self.module, line=1, column=1))
        self.assertIn("sample.py:1:5", text)
        event = self.events("Lsp")[0]
        self.assertEqual(event["analysis"], "lsp")
        data = self.data(self.call("Lsp", operation="hover", file=self.module, format="json"))
        self.assertEqual((data["analysis"], data["server"] != ""), ("lsp", True))

    def test_search_code_prefers_server_with_language(self) -> None:
        result = self.call("SearchCode", query="emit", path=self.root, language="python")
        self.assertIn("function emit", self.text(result).replace(self.root + "/", ""))
        self.assertEqual(self.events("SearchCode")[0]["analysis"], "lsp")

    def test_search_code_kind_filter_and_fallback(self) -> None:
        result = self.call("SearchCode", query="Alpha", path=self.root, language="python", kind="class")
        self.assertIn("Alpha", self.text(result))
        self.assertEqual(self.events("SearchCode")[0]["analysis"], "index")

    def test_search_code_regex_skips_server(self) -> None:
        self.call("SearchCode", query="^Alpha", path=self.root, language="python", match="regex")
        self.assertEqual(self.events("SearchCode")[0]["analysis"], "index")

    def test_server_failure_falls_back_to_index(self) -> None:
        with mock.patch.object(tools.operations.Operation, "run", side_effect=tools.operations.OperationError("timeout", "x")):
            self.call("SearchCode", query="Alpha", path=self.root, language="python")
        self.assertEqual(self.events("SearchCode")[0]["analysis"], "index")
        self.assertTrue(servers.find_server("python"))


if __name__ == "__main__":
    unittest.main()

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
