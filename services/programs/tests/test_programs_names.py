# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/programs/tests/test_programs_names.py
# Responsibility:   Nazwy narzędzi programu Programs (taksonomia nazw, sekcje „Reguły nazewnictwa”, „Program Danaco Programs” i „Kategorie programów”).
# Dependencies:     none
# Author:           Danaco Official
# Version:          1.0.0, 2026-12-05
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Nazwy narzędzi programu Programs (taksonomia nazw, sekcje „Reguły nazewnictwa”, „Program Danaco Programs” i „Kategorie programów”): narzędzia wspólne, narzędzia kategorii z tabeli aliasów, brak dawnych nazw
w opisach i instrukcjach oraz deklaracja `ProgramInfo`."""
from __future__ import annotations

import re
import tempfile
import unittest
from pathlib import Path

import programs_support as support
from programs_support import Client

from danaco_core import naming
from danaco_programs import program as programs_program
from danaco_programs import server

OLD_NAMES = re.compile(r"danaco_[a-z_]+|danaco-programs-mcp|danaco-vm-[a-z-]+-mcp|danaco-files-mcp|danaco-shell-mcp")
CATEGORIES_16 = {"3d": "Programs3d", "ai": "ProgramsAi", "audio": "ProgramsAudio", "code": "ProgramsCode", "danaco": "ProgramsOwn",
                 "data": "ProgramsData", "devops": "ProgramsDevops", "diagnostics": "ProgramsDiagnostics", "documents": "ProgramsDocuments",
                 "graphics": "ProgramsGraphics", "images": "ProgramsImages", "mobile": "ProgramsMobile", "security": "ProgramsSecurity",
                 "tests": "ProgramsTests", "video": "ProgramsVideo", "web": "ProgramsWeb"}


class CategoryNamesTests(unittest.TestCase):
    def test_sixteen_categories_map_to_taxonomy_names(self):
        for category, expected in CATEGORIES_16.items():
            with self.subTest(category=category):
                self.assertEqual(server.category_tool_name(category), expected)
                self.assertEqual(naming.problems(expected), [])

    def test_new_category_gets_pascal_case_member(self):
        self.assertEqual(server.category_tool_name("nowa-kategoria"), "ProgramsNowaKategoria")
        self.assertEqual(server.category_tool_name("Dźwięk"), "ProgramsDzwiek")

    def test_alias_table_is_part_of_the_program(self):
        self.assertEqual(server.category_aliases(), {"danaco": "Own"})

    def test_category_cannot_shadow_common_tool(self):
        self.assertIn(server.category_tool_name("catalog"), server.TOOL_NAMES.values())


class ProgramDeclarationTests(unittest.TestCase):
    def test_program_info_declares_prompts_methods_and_capabilities(self):
        info = programs_program.program()
        self.assertEqual((info.key, info.title), ("programs", "Danaco Programs"))
        self.assertEqual(info.methods, ("prompts/list", "prompts/get"))
        self.assertEqual(info.capabilities, {"prompts": {"listChanged": True}})
        self.assertIs(info.server, server.SERVER)
        self.assertIs(info.setup, server.setup)


class ToolsListTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.catalog = support.build_catalog(self.root)
        self.env = support.base_environment(self.root, self.catalog)
        for key in ("SHELL", "FILES", "WEB", "TASKS", "SESSION", "AGENTS", "VM", "CRON", "LSP", "GIT"):
            self.env[f"DANACO_CODE_MCP_{key}_ENABLED"] = "0"  # W serwerze zagregowanym tools/list zawiera tylko narzędzia Programs.
        self.client = Client(self.env)

    def tearDown(self) -> None:
        self.client.close()
        self.tmp.cleanup()

    def programs_tools(self) -> list[dict]:
        tools = self.client.request("tools/list")["result"]["tools"]
        return [tool for tool in tools if tool["name"].startswith(("Search", "Programs"))]

    def test_common_tools_and_category_tools(self):
        names = [tool["name"] for tool in self.programs_tools()]
        self.assertEqual(names[:4], list(support.PROGRAMS_TOOLS))
        self.assertEqual(sorted(names[4:]), ["ProgramsCode", "ProgramsData", "ProgramsOther", "ProgramsOwn", "ProgramsVideo"])

    def test_names_pass_naming_rules(self):
        found = naming.check({"programs": [tool["name"] for tool in self.programs_tools()]})
        self.assertEqual(found, [])

    def test_descriptions_and_instructions_use_names_after_build(self):
        for tool in self.programs_tools():
            with self.subTest(tool=tool["name"]):
                self.assertIsNone(OLD_NAMES.search(tool["description"]), tool["description"])
        instructions = self.client.init["result"]["instructions"]
        self.assertIsNone(OLD_NAMES.search(instructions))
        self.assertIn("`ProgramsDescribe`", instructions)
        self.assertIn("`Programs<Kategoria>`", instructions)

    def test_category_tool_lists_programs_and_filters_with_query(self):
        listing = self.client.call("ProgramsData")["result"]["content"][0]["text"]
        self.assertIn("- jq: Krótki opis jq.", listing)
        found = self.client.call("ProgramsData", {"query": "csv"})["result"]["content"][0]["text"]
        self.assertIn("csvx", found)
        self.assertNotIn("ffmpeg9", found)
        own = next(tool for tool in self.programs_tools() if tool["name"] == "ProgramsOwn")
        self.assertTrue(own["description"].startswith("Narzędzia własne."))


if __name__ == "__main__":
    unittest.main()

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
