# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/programs/tests/test_programs_describe_links.py
# Responsibility:   Bloki `resource_link` wyniku ProgramsDescribe.
# Dependencies:     none
# Author:           Danaco Official
# Version:          1.0.0, 2026-12-05
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Bloki `resource_link` wyniku ProgramsDescribe: skill (zasób `danaco://programs/skill/…`), plik programu (`file://`, tylko gdy istnieje
lokalnie) i wpis rejestru; tekst wyniku bez zmian, brak bloków przy błędzie i przy `DANACO_CODE_MCP_CORE_RESULT_LINKS=0`. Serwer Danaco
w osobnym procesie na tymczasowym katalogu programów (tryb local)."""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

import programs_support as support
from programs_support import Client, write_json

TOOL = "ProgramsDescribe"
PROMPT_PREFIX = "/mcp__Danaco__"
SKILLS = {"jq-skill": "Treść skilla jq.\n", "wspolny-skill": "Treść skilla wspólnego.\n"}


class DescribeLinksTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.catalog = self.root / "catalog"
        self.binary = self.root / "bin" / "jq"
        self.binary.parent.mkdir()
        self.binary.write_text("#!/bin/sh\n", encoding="utf-8")
        write_json(self.catalog / "registry" / "data.json", {"tools": [
            {"command": "jq", "category": "data", "purpose": "filtruje JSON", "skill": "jq-skill", "path": str(self.binary)},
            {"command": "csvx", "category": "data", "purpose": "czyta CSV", "skill": "jq-skill", "path": str(self.root / "bin" / "missing")},
            {"command": "wc", "category": "data", "purpose": "liczy wiersze", "skill_optional": True}]})
        write_json(self.catalog / "registry" / "video.json", {"tools": [
            {"command": "ffmpeg9", "category": "video", "purpose": "koduje wideo", "skill_optional": True}]})
        write_json(self.catalog / "categories.json", support.CATEGORIES)
        write_json(self.catalog / "vms.json", {"command": "danaco-vm", "queue": ["nexus"], "vms": {}})
        for name, body in SKILLS.items():
            support.write_skill(self.catalog, name, body)
        (self.root / "exchange").mkdir()
        self.env = support.base_environment(self.root, self.catalog)
        self.clients: list[Client] = []

    def tearDown(self) -> None:
        for client in self.clients:
            client.close()
        self.tmp.cleanup()

    def describe(self, arguments: dict, assignment: dict | None = None, **env: str) -> dict:
        variables = dict(self.env, **env)
        if assignment is not None:
            path = self.root / "assignment.json"
            write_json(path, assignment)
            variables["DANACO_CODE_MCP_ASSIGNMENT"] = str(path)
        client = Client(variables)
        self.clients.append(client)
        return client.call(TOOL, arguments)["result"]

    @staticmethod
    def links(result: dict) -> list[dict]:
        return [block for block in result["content"] if block["type"] == "resource_link"]

    def test_program_with_skill_has_skill_program_and_registry_links_in_order(self):
        result = self.describe({"name": "jq"})
        self.assertFalse(result["isError"])
        self.assertEqual(result["content"][0]["type"], "text")
        self.assertIn("--- SKILL:", result["content"][0]["text"])
        links = self.links(result)
        self.assertEqual([b["uri"] for b in links], ["danaco://programs/skill/jq-skill", self.binary.as_uri(),
                                                     (self.catalog / "registry" / "data.json").as_uri()])
        self.assertEqual(links[0]["description"], "SKILL.md w całości · prompt " + PROMPT_PREFIX + "jq-skill")
        self.assertEqual(links[0]["mimeType"], "text/markdown")
        self.assertEqual(result["content"][1:], links, "bloki resource_link tuż po tekście")

    def test_program_file_link_only_when_file_exists(self):
        links = self.links(self.describe({"name": "csvx"}))
        self.assertEqual([b["uri"] for b in links], ["danaco://programs/skill/jq-skill", (self.catalog / "registry" / "data.json").as_uri()])

    def test_shared_skill_without_skill_text_keeps_skill_link(self):
        full = self.describe({"name": "csvx"})
        short = self.describe({"name": "csvx", "include_skill": False})
        self.assertNotIn("--- SKILL:", short["content"][0]["text"])
        self.assertIn("--- SKILL:", full["content"][0]["text"])
        self.assertEqual(self.links(short), self.links(full))
        self.assertEqual(self.links(short)[0]["uri"], "danaco://programs/skill/jq-skill")

    def test_standalone_skill_has_only_skill_link(self):
        links = self.links(self.describe({"name": "wspolny-skill"}))
        self.assertEqual([b["uri"] for b in links], ["danaco://programs/skill/wspolny-skill"])

    def test_program_without_skill_has_no_skill_link(self):
        links = self.links(self.describe({"name": "wc"}))
        self.assertEqual([b["uri"] for b in links], [(self.catalog / "registry" / "data.json").as_uri()])

    def test_prompts_disabled_description_without_prompt(self):
        links = self.links(self.describe({"name": "jq"}, DANACO_CODE_MCP_PROGRAMS_PROMPTS="0"))
        self.assertEqual(links[0]["description"], "SKILL.md w całości")

    def test_resources_disabled_skill_link_falls_back_to_file(self):
        links = self.links(self.describe({"name": "jq"}, DANACO_CODE_MCP_CORE_RESOURCES="0"))
        self.assertEqual(links[0]["uri"], (self.catalog / "skills" / "jq-skill" / "SKILL.md").as_uri())

    def test_outside_assignment_has_no_blocks(self):
        result = self.describe({"name": "ffmpeg9"}, assignment={"categories": ["data"]})
        self.assertEqual(len(result["content"]), 1)
        self.assertIn("Nie znam „ffmpeg9”", result["content"][0]["text"])

    def test_error_has_no_blocks(self):
        result = self.describe({"name": "nie-ma-takiego-programu"})
        self.assertEqual(len(result["content"]), 1)
        self.assertEqual(self.links(result), [])

    def test_result_links_disabled_gives_zero_blocks(self):
        result = self.describe({"name": "jq"}, DANACO_CODE_MCP_CORE_RESULT_LINKS="0")
        self.assertEqual(self.links(result), [])
        self.assertEqual(len(result["content"]), 1)

    def test_text_is_identical_with_and_without_links(self):
        on = self.describe({"name": "jq"})["content"][0]["text"]
        off = self.describe({"name": "jq"}, DANACO_CODE_MCP_CORE_RESULT_LINKS="0")["content"][0]["text"]
        self.assertEqual(on, off)

    def test_tools_list_schema_of_describe_is_unchanged(self):
        schema = next(tool for tool in support.tools_list(self.env) if tool["name"] == TOOL)["inputSchema"]
        self.assertEqual(sorted(schema["properties"]), ["include_skill", "name"])
        self.assertIs(schema["additionalProperties"], False)


if __name__ == "__main__":
    unittest.main()

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
