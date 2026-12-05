# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/programs/tests/test_programs_catalog_links.py
# Responsibility:   Bloki `resource_link` w wyniku ProgramsCatalog.
# Dependencies:     none
# Author:           Danaco Official
# Version:          1.0.0, 2026-12-05
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Bloki `resource_link` w wyniku ProgramsCatalog: odnośnik do zasobu katalogu, odnośniki do skilli programów kategorii, odnośniki `file://`
przy wyłączonych zasobach, kategoria spoza przydziału, `DANACO_CODE_MCP_CORE_RESULT_LINKS=0` i `tools/list` bez różnic."""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

import programs_support as support
from programs_support import Client, write_json

CATALOG_DESCRIPTION = "kategorie i programy przydziału (etap 1+2)"


def links_of(result: dict) -> list[dict]:
    return [block for block in result["content"] if block["type"] == "resource_link"]


class CatalogLinksTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.catalog = support.build_catalog(self.root)
        self.env = support.base_environment(self.root, self.catalog)
        self.clients: list[Client] = []

    def tearDown(self) -> None:
        for client in self.clients:
            client.close()
        self.tmp.cleanup()

    def start(self, assignment: dict | None = None, **env: str) -> Client:
        variables = dict(self.env, **env)
        if assignment is not None:
            path = self.root / "assignment.json"
            write_json(path, assignment)
            variables["DANACO_CODE_MCP_ASSIGNMENT"] = str(path)
        client = Client(variables)
        self.clients.append(client)
        return client

    def call(self, arguments: dict, assignment: dict | None = None, **env: str) -> dict:
        return self.start(assignment, **env).call("ProgramsCatalog", arguments)["result"]

    def test_without_category_one_catalog_link(self):
        result = self.call({}, {"categories": ["data"]})
        self.assertIn("\nKategorie katalogu (", result["content"][0]["text"])
        links = links_of(result)
        self.assertEqual(len(links), 1)
        self.assertEqual((links[0]["uri"], links[0]["name"], links[0]["description"]), ("danaco://programs/catalog", "katalog", CATALOG_DESCRIPTION))
        self.assertEqual(result["content"][0]["type"], "text")

    def test_category_links_catalog_then_skills_of_programs_with_skill(self):
        result = self.call({"category": "data"}, {"categories": ["data"]})
        self.assertIn("\nKategoria data (3); ", result["content"][0]["text"])
        links = links_of(result)
        self.assertEqual([link["uri"] for link in links], ["danaco://programs/catalog", "danaco://programs/skill/csvx-skill",
                                                           "danaco://programs/skill/jq-skill"])
        self.assertEqual(links[0]["name"], "katalog")
        self.assertEqual([link["name"] for link in links[1:]], ["csvx-skill", "jq-skill"])
        self.assertTrue(all(link["mimeType"] == "text/markdown" for link in links))

    def test_category_outside_assignment_gives_error_without_links(self):
        result = self.call({"category": "video"}, {"categories": ["data"]})
        self.assertTrue(result["isError"])
        self.assertEqual(links_of(result), [])
        self.assertIn("nie istnieje", result["content"][0]["text"])

    def test_result_links_disabled_gives_no_blocks(self):
        for arguments in ({}, {"category": "data"}):
            result = self.call(arguments, {"categories": ["data"]}, DANACO_CODE_MCP_CORE_RESULT_LINKS="0")
            self.assertEqual(links_of(result), [])
            self.assertEqual(len(result["content"]), 1)

    def test_resources_disabled_gives_file_links(self):
        result = self.call({"category": "data"}, {"categories": ["data"]}, DANACO_CODE_MCP_CORE_RESOURCES="0")
        links = links_of(result)
        self.assertEqual([link["uri"] for link in links],
                         [(self.catalog / "categories.json").as_uri(), (self.catalog / "skills" / "csvx-skill" / "SKILL.md").as_uri(),
                          (self.catalog / "skills" / "jq-skill" / "SKILL.md").as_uri()])
        self.assertEqual(links[0]["mimeType"], "application/json")

    def test_links_limit_keeps_catalog_first(self):
        result = self.call({"category": "data"}, {"categories": ["data"]}, DANACO_CODE_MCP_CORE_RESULT_LINKS_MAX="2")
        self.assertEqual([link["uri"] for link in links_of(result)], ["danaco://programs/catalog", "danaco://programs/skill/csvx-skill"])

    def test_text_is_identical_with_and_without_links(self):
        for arguments in ({}, {"category": "data"}):
            with_links = self.call(arguments, {"categories": ["data"]})["content"][0]["text"]
            without = self.call(arguments, {"categories": ["data"]}, DANACO_CODE_MCP_CORE_RESULT_LINKS="0")["content"][0]["text"]
            self.assertEqual(with_links, without)

    def test_tools_list_unchanged_by_links(self):
        off = support.tools_list(dict(self.env, DANACO_CODE_MCP_CORE_RESULT_LINKS="0"))
        on = support.tools_list(dict(self.env, DANACO_CODE_MCP_CORE_RESULT_LINKS="1"))
        self.assertEqual(on, off)
        self.assertIn("ProgramsCatalog", [tool["name"] for tool in on])


if __name__ == "__main__":
    unittest.main()

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
