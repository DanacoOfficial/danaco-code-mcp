# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/vm/tests/test_vm_catalog_links.py
# Responsibility:   Narzędzie VmCatalog.
# Dependencies:     none
# Author:           Danaco Official
# Version:          1.0.0, 2026-12-05
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Narzędzie VmCatalog: tekst wykazu, bloki `resource_link` (wykaz maszyn `danaco://programs/vms`, skill puli, skill wspólny i `vms.json`),
wyłączenie odnośników zmienną `DANACO_CODE_MCP_CORE_RESULT_LINKS` oraz zasób wykazu maszyn. Serwer Danaco w osobnym procesie na katalogu próbnym."""
from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

import vm_support as support
from vm_support import Client

POOLS = {
    "linux": {"system": "Debian 13", "slots": 2, "skill": "linux-machine", "description": "Linux."},
    "design-studio-graphics": {"system": "Debian 13", "slots": 1, "skill": "vm-design-studio", "profiles": ["gimp"],
                               "description": "Grafika."},
    "design-studio-3d": {"system": "Debian 13", "slots": 1, "skill": "vm-design-studio", "profiles": ["blender"], "description": "Modele 3D."},
    "design-studio-video": {"system": "Debian 13", "slots": 1, "skill": "vm-design-studio", "profiles": ["kdenlive"], "description": "Wideo."},
}
GROUPS = {"design-studio": ["design-studio-graphics", "design-studio-3d", "design-studio-video"]}
SKILLS = ("linux-machine", "vm-design-studio", "common-machines")


def links_of(reply: dict) -> list[dict]:
    return [block for block in reply["result"]["content"] if block["type"] == "resource_link"]


class VmCatalogLinkTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.catalog = self.root / "catalog"
        support.write_json(self.catalog / "registry" / "all.json", {"tools": []})
        support.write_json(self.catalog / "categories.json", {})
        support.write_json(self.catalog / "vms.json", {"command": "danaco-vm", "common_skill": "common-machines", "queue": ["nexus"],
                                                       "vms": POOLS, "groups": GROUPS})
        for name in SKILLS:
            path = self.catalog / "skills" / name / "SKILL.md"
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(f"---\nname: {name}\ndescription: opis {name}\n---\nSkill maszyny {name}.\n", encoding="utf-8")
        self.env = support.base_environment(self.root, self.catalog)
        self.clients: list[Client] = []

    def tearDown(self) -> None:
        for client in self.clients:
            client.close()
        self.tmp.cleanup()

    def start(self, **env: str) -> Client:
        client = Client(dict(self.env, **env))
        self.clients.append(client)
        return client

    def call(self, client: Client, arguments: dict) -> dict:
        return client.call("VmCatalog", arguments)

    def test_listing_has_single_vms_link(self):
        reply = self.call(self.start(), {})
        links = links_of(reply)
        self.assertEqual(reply["result"]["content"][0]["type"], "text")
        self.assertEqual([(b["uri"], b["description"]) for b in links], [("danaco://programs/vms", "wykaz maszyn wirtualnych")])
        self.assertEqual(reply["result"]["content"][1], links[0])

    def test_listing_names_the_tools_after_build(self):
        text = self.call(self.start(), {})["result"]["content"][0]["text"]
        self.assertIn("`VmCatalog`", text)
        self.assertIn("`ProgramsDescribe`", text)
        self.assertNotIn("danaco_", text)

    def test_pool_links_follow_skill_common_and_definition(self):
        client = self.start()
        reply = self.call(client, {"pool": "linux", "include_skill": False})
        links = links_of(reply)
        self.assertEqual([b["uri"] for b in links], [
            "danaco://programs/skill/linux-machine", "danaco://programs/skill/common-machines",
            (self.catalog / "vms.json").as_uri()])
        self.assertEqual([b["description"] for b in links], ["skill puli linux", "skill wspólny maszyn wirtualnych", "definicja pul"])
        self.assertNotIn("SKILL:", reply["result"]["content"][0]["text"])
        with_skill = self.call(client, {"pool": "linux"})
        self.assertEqual(links_of(with_skill), links, "odnośniki nie zależą od include_skill")
        self.assertTrue(with_skill["result"]["content"][0]["text"].startswith(reply["result"]["content"][0]["text"]))
        read = client.request("resources/read", {"uri": links[0]["uri"]})["result"]["contents"][0]["text"]
        self.assertIn("Skill maszyny linux-machine.", read)

    def test_design_studio_links_cover_every_pool_skill(self):
        reply = self.call(self.start(), {"pool": "design-studio"})
        uris = [b["uri"] for b in links_of(reply)]
        self.assertGreaterEqual(len(uris), 3)
        self.assertEqual(uris, ["danaco://programs/skill/vm-design-studio", "danaco://programs/skill/common-machines",
                                (self.catalog / "vms.json").as_uri()])
        self.assertEqual(len(uris), len(set(uris)), "skill wspólny trzech pul występuje raz")

    def test_resources_disabled_use_file_links(self):
        reply = self.call(self.start(DANACO_CODE_MCP_CORE_RESOURCES="0"), {"pool": "linux", "include_skill": False})
        self.assertEqual([b["uri"] for b in links_of(reply)], [
            (self.catalog / "skills" / "linux-machine" / "SKILL.md").as_uri(),
            (self.catalog / "skills" / "common-machines" / "SKILL.md").as_uri(), (self.catalog / "vms.json").as_uri()])
        self.assertEqual(links_of(self.call(self.start(DANACO_CODE_MCP_CORE_RESOURCES="0"), {})), [])

    def test_skill_outside_assignment_gives_file_link(self):
        (self.root / "assignment.json").write_text(json.dumps({"categories": ["nic"], "all": False}), encoding="utf-8")
        reply = self.call(self.start(DANACO_CODE_MCP_ASSIGNMENT=str(self.root / "assignment.json")), {"pool": "linux", "include_skill": False})
        self.assertEqual([b["uri"] for b in links_of(reply)][0], "danaco://programs/skill/linux-machine")

    def test_result_links_off_keeps_text_and_adds_no_blocks(self):
        for arguments in ({}, {"pool": "linux", "include_skill": False}, {"pool": "design-studio"}):
            on = self.call(self.start(), arguments)
            off = self.call(self.start(DANACO_CODE_MCP_CORE_RESULT_LINKS="0"), arguments)
            self.assertEqual(links_of(off), [])
            self.assertEqual([b["type"] for b in off["result"]["content"]], ["text"])
            self.assertEqual(off["result"]["content"][0], on["result"]["content"][0])

    def test_errors_carry_no_links(self):
        client = self.start()
        for arguments in ({"pool": "nieistniejaca"}, {"include_skill": False}):
            reply = self.call(client, arguments)
            self.assertTrue(reply["result"]["isError"])
            self.assertEqual(links_of(reply), [])

    def test_tools_list_schema_has_no_new_fields(self):
        tools = self.start().request("tools/list")["result"]["tools"]
        schema = next(t for t in tools if t["name"] == "VmCatalog")["inputSchema"]
        self.assertEqual(sorted(schema["properties"]), ["include_skill", "pool"])
        self.assertIs(schema["additionalProperties"], False)
        self.assertEqual(json.loads(json.dumps(schema)), schema)

    def test_vms_resource_is_listed_and_matches_listing(self):
        client = self.start()
        listed = [r["uri"] for r in client.request("resources/list")["result"]["resources"]]
        self.assertIn("danaco://programs/vms", listed)
        content = client.request("resources/read", {"uri": "danaco://programs/vms"})["result"]["contents"][0]
        self.assertEqual(content["mimeType"], "text/markdown")
        self.assertTrue(self.call(client, {})["result"]["content"][0]["text"].endswith(content["text"]))


if __name__ == "__main__":
    unittest.main()

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
