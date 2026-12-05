# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/programs/tests/test_prompts.py
# Responsibility:   Prompty MCP i zasoby katalogu programu Programs.
# Dependencies:     none
# Author:           Danaco Official
# Version:          1.0.0, 2026-12-05
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Prompty MCP i zasoby katalogu programu Programs: `prompts/list`, `prompts/get`, zasoby `danaco://programs/…`, przeładowanie przydziału
i zdolności `initialize` na tymczasowym katalogu programów (serwer Danaco w trybie local)."""
from __future__ import annotations

import json
import os
import re
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import programs_support as support
from programs_support import Client, write_json
from danaco_core import assignment
from danaco_programs import prompts as programs_prompts

NAME = re.compile(r"^[a-zA-Z0-9_-]{1,64}$")
VMS = {"command": "danaco-vm", "queue": ["nexus"], "vms": {"linux": {"system": "Debian 13", "slots": 2, "description": "Linux."}}}


class PromptsTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.catalog = support.build_catalog(self.root, vms=VMS)
        self.env = support.base_environment(self.root, self.catalog)
        self.clients: list[Client] = []

    def tearDown(self) -> None:
        for client in self.clients:
            client.close()
        self.tmp.cleanup()

    def write_skill(self, name: str, body: str) -> Path:
        return support.write_skill(self.catalog, name, body)

    def assign(self, data: dict) -> Path:
        path = self.root / "assignment.json"
        write_json(path, data)
        return path

    def start(self, assignment_data: dict | None = None, **env: str) -> Client:
        variables = dict(self.env, **env)
        if assignment_data is not None:
            variables["DANACO_CODE_MCP_ASSIGNMENT"] = str(self.assign(assignment_data))
        client = Client(variables)
        self.clients.append(client)
        return client

    def names(self, client: Client) -> list[str]:
        return [p["name"] for p in client.request("prompts/list")["result"]["prompts"]]

    def test_list_has_one_prompt_per_assigned_skill(self):
        client = self.start({"categories": ["data"]})
        prompts = client.request("prompts/list")["result"]["prompts"]
        self.assertEqual([p["name"] for p in prompts], ["csvx-skill", "jq-skill", "wspolny-skill"])
        for prompt in prompts:
            self.assertRegex(prompt["name"], NAME)
            self.assertLessEqual(len(prompt["description"]), 250)
            self.assertEqual(prompt["arguments"], [{"name": "zadanie", "description": "Zadanie do wykonania tym skillem (opcjonalne).",
                                                    "required": False}])
        by_name = {p["name"]: p for p in prompts}
        self.assertEqual(by_name["jq-skill"]["title"], "jq")
        self.assertEqual(by_name["jq-skill"]["description"], "Krótki opis jq.")
        self.assertEqual(by_name["csvx-skill"]["description"], "czyta CSV")
        self.assertEqual(by_name["wspolny-skill"]["title"], "wspolny-skill")
        self.assertEqual(by_name["wspolny-skill"]["description"], "Wspólny skill bez programu.")
        self.assertNotIn("wc", [p["title"] for p in prompts])

    def test_get_returns_skill_text_and_optional_task(self):
        client = self.start({"categories": ["data"]})
        first = self.names(client)[0]
        plain = client.request("prompts/get", {"name": first})["result"]
        self.assertEqual(len(plain["messages"]), 1)
        self.assertEqual(plain["messages"][0]["role"], "user")
        self.assertEqual(plain["messages"][0]["content"], {"type": "text", "text": (self.catalog / "skills" / "csvx-skill" / "SKILL.md").read_text(encoding="utf-8")})
        self.assertEqual(plain["description"], "czyta CSV")
        with_task = client.request("prompts/get", {"name": first, "arguments": {"zadanie": "x"}})["result"]
        self.assertEqual(len(with_task["messages"]), 2)
        self.assertEqual(with_task["messages"][0], plain["messages"][0])
        self.assertEqual(with_task["messages"][1]["content"], {"type": "text", "text": "Zadanie: x"})
        blank = client.request("prompts/get", {"name": first, "arguments": {"zadanie": "  "}})["result"]
        self.assertEqual(len(blank["messages"]), 1)

    def test_get_standalone_skill_and_invalid_arguments(self):
        client = self.start({"categories": ["data"]})
        text = client.request("prompts/get", {"name": "wspolny-skill"})["result"]["messages"][0]["content"]["text"]
        self.assertIn("Wspólny skill bez programu.", text)
        for params in ({}, {"name": ""}, {"name": 5}, {"name": "jq-skill", "arguments": []}, {"name": "jq-skill", "arguments": {"zadanie": 3}}):
            with self.subTest(params=params):
                error = client.request("prompts/get", params)["error"]
                self.assertEqual(error["code"], -32602)
                self.assertIn("invalid_argument", error["message"])

    def test_skill_outside_assignment_is_not_found(self):
        client = self.start({"categories": ["data"]})
        for name in ("ffmpeg-skill", "obcy-skill", "nie-ma-takiego"):
            with self.subTest(name=name):
                error = client.request("prompts/get", {"name": name})["error"]
                self.assertEqual(error["code"], -32602)
                self.assertTrue(error["message"].startswith("ERR not_found: skill "), error["message"])
        self.assertNotIn("ffmpeg-skill", self.names(client))

    def test_all_assignment_lists_every_skill_in_catalog_order(self):
        names = self.names(self.start({"all": True}))
        self.assertEqual(sorted(names), sorted(support.SKILLS))
        self.assertEqual(names[:4], ["ffmpeg-skill", "csvx-skill", "jq-skill", "obcy-skill"])
        self.assertEqual(names[-1], "wspolny-skill")

    def test_no_assignment_lists_every_skill(self):
        self.assertEqual(sorted(self.names(self.start())), sorted(support.SKILLS))

    def test_prompts_max_limits_list(self):
        client = self.start({"all": True}, DANACO_CODE_MCP_PROGRAMS_PROMPTS_MAX="1")
        self.assertEqual(self.names(client), ["ffmpeg-skill"])
        self.assertIn("messages", client.request("prompts/get", {"name": "wspolny-skill"})["result"])
        self.assertEqual(len(self.names(self.start({"all": True}, DANACO_CODE_MCP_PROGRAMS_PROMPTS_MAX="2"))), 2)
        self.assertEqual(len(self.names(self.start({"all": True}, DANACO_CODE_MCP_PROGRAMS_PROMPTS_MAX="nie-liczba"))), len(support.SKILLS))

    def test_prompts_disabled_leaves_initialize_and_methods_unchanged(self):
        client = self.start({"all": True}, DANACO_CODE_MCP_PROGRAMS_PROMPTS="0")
        self.assertNotIn("prompts", client.init["result"]["capabilities"])
        for method in ("prompts/list", "prompts/get"):
            self.assertEqual(client.request(method, {"name": "jq-skill"})["error"]["code"], -32601)
        enabled = self.start({"all": True})
        self.assertEqual(enabled.init["result"]["capabilities"]["prompts"], {"listChanged": True})

    def test_capabilities_differ_only_by_prompts(self):
        off = self.start({"all": True}, DANACO_CODE_MCP_PROGRAMS_PROMPTS="0").init["result"]
        on = self.start({"all": True}).init["result"]
        self.assertEqual(on["capabilities"]["tools"], {"listChanged": True})
        on["capabilities"].pop("prompts")
        self.assertEqual(on["capabilities"], off["capabilities"])

    def test_names_are_sanitized_and_unique(self):
        used: set[str] = set()
        for directory in ("dziwny skill.v2", "dziwny-skill.v2", "dziwny skill-v2", "x" * 80, "ąę"):
            name = programs_prompts.prompt_name(directory, used)
            self.assertRegex(name, NAME)
            self.assertNotIn(name, used)
            used.add(name)
        self.assertTrue({"dziwny-skill-v2", "dziwny-skill-v2-2", "dziwny-skill-v2-3", "--"} <= used, sorted(used))
        self.assertIn("x" * 64, used)
        self.write_skill("dziwny skill.v2", "Pierwszy.\n")
        self.write_skill("dziwny-skill.v2", "Drugi.\n")
        names = self.names(self.start({"all": True}))
        self.assertIn("dziwny-skill-v2", names)
        self.assertIn("dziwny-skill-v2-2", names)
        client = self.clients[-1]
        text = client.request("prompts/get", {"name": "dziwny-skill-v2-2"})["result"]["messages"][0]["content"]["text"]
        self.assertIn("Drugi.", text)

    def test_get_masks_credentials_and_cuts_to_resource_limit(self):
        secret = "ghp_" + "a1B2c3D4" * 5
        self.write_skill("csvx-skill", f"GITHUB_TOKEN={secret}\n" + "Wiersz skilla.\n" * 400)
        client = self.start({"categories": ["data"]}, DANACO_CODE_MCP_CORE_RESOURCES_MAX_BYTES="2048")
        text = client.request("prompts/get", {"name": "csvx-skill"})["result"]["messages"][0]["content"]["text"]
        self.assertNotIn(secret, text)
        self.assertIn("ZAMASKOWANO", text)
        self.assertRegex(text, r"…\[\+\d+ bajtów, plik=.*SKILL\.md\]$")
        self.assertLessEqual(len(text.encode("utf-8")), 2048 + 400)

    def test_catalog_resource_lists_assigned_categories_only(self):
        client = self.start({"categories": ["data"]})
        listed = {r["uri"]: r for r in client.request("resources/list")["result"]["resources"]}
        self.assertIn("danaco://programs/catalog", listed)
        self.assertIn("danaco://programs/skill/jq-skill", listed)
        self.assertNotIn("danaco://programs/skill/ffmpeg-skill", listed)
        templates = [t["uriTemplate"] for t in client.request("resources/templates/list")["result"]["resourceTemplates"]]
        self.assertIn("danaco://programs/skill/{nazwa}", templates)
        content = client.request("resources/read", {"uri": "danaco://programs/catalog"})["result"]["contents"][0]
        self.assertEqual(content["mimeType"], "text/markdown")
        self.assertIn("- data (3)", content["text"])
        self.assertIn("## data", content["text"])
        self.assertIn("- jq: Krótki opis jq.", content["text"])
        self.assertIn("- wc [skill opcjonalny]: liczy wiersze", content["text"])
        self.assertIn("`VmCatalog`", content["text"])
        for outside in ("ffmpeg9", "zewnetrzny", "video"):
            self.assertNotIn(outside, content["text"])

    def test_skill_resource_equals_skill_file(self):
        client = self.start({"categories": ["data"]})
        expected = (self.catalog / "skills" / "jq-skill" / "SKILL.md").read_text(encoding="utf-8")
        content = client.request("resources/read", {"uri": "danaco://programs/skill/jq-skill"})["result"]["contents"][0]
        self.assertEqual((content["mimeType"], content["text"]), ("text/markdown", expected))
        standalone = client.request("resources/read", {"uri": "danaco://programs/skill/wspolny-skill"})["result"]["contents"][0]
        self.assertIn("Wspólny skill", standalone["text"])
        for name in ("ffmpeg-skill", "obcy-skill", "nie-ma"):
            with self.subTest(name=name):
                error = client.request("resources/read", {"uri": f"danaco://programs/skill/{name}"})["error"]
                self.assertEqual(error["code"], -32002)
                self.assertIn("ERR not_found", error["message"])

    def test_vms_resource_matches_vm_catalog_text(self):
        client = self.start({"categories": ["data"]})
        content = client.request("resources/read", {"uri": "danaco://programs/vms"})["result"]["contents"][0]["text"]
        tool = client.call("VmCatalog")["result"]["content"][0]["text"]
        self.assertIn("Maszyny (1):", content)
        self.assertTrue(tool.endswith(content), "wynik VmCatalog kończy się tekstem zasobu")

    def test_resources_disabled_do_not_expose_programs_uris(self):
        client = self.start({"all": True}, DANACO_CODE_MCP_CORE_RESOURCES="0")
        self.assertEqual(client.request("resources/read", {"uri": "danaco://programs/catalog"})["error"]["code"], -32601)
        self.assertIn("prompts", client.init["result"]["capabilities"])

    def test_reload_enabled_notifies_and_refreshes_lists(self):
        client = self.start({"categories": ["data"]}, DANACO_CODE_MCP_PROGRAMS_ASSIGNMENT_RELOAD="1")
        self.assertEqual(client.init["result"]["capabilities"]["tools"], {"listChanged": True})
        self.assertEqual(self.names(client), ["csvx-skill", "jq-skill", "wspolny-skill"])
        self.assertEqual(client.notes, [])
        path = self.assign({"categories": ["video"], "programs": [], "all": False})
        os.utime(path, ns=(path.stat().st_atime_ns, path.stat().st_mtime_ns + 5_000_000_000))
        self.assertEqual(self.names(client), ["ffmpeg-skill", "wspolny-skill"])
        self.assertEqual(sorted(note["method"] for note in client.notes),
                         ["notifications/prompts/list_changed", "notifications/resources/list_changed",
                          "notifications/tools/list_changed"])
        self.assertIn("video", client.call("ProgramsCatalog")["result"]["content"][0]["text"])
        self.assertEqual(len(client.notes), 3, "bez kolejnej zmiany pliku brak ponownego przeładowania")
        names = [tool["name"] for tool in client.request("tools/list")["result"]["tools"]]
        self.assertIn("ProgramsVideo", names)
        self.assertNotIn("ProgramsData", names)

    def test_reload_with_invalid_file_empties_catalog(self):
        client = self.start({"categories": ["data"]}, DANACO_CODE_MCP_PROGRAMS_ASSIGNMENT_RELOAD="1")
        self.assertEqual(len(self.names(client)), 3)
        path = self.root / "assignment.json"
        path.write_text("{niepoprawny json", encoding="utf-8")
        self.assertEqual(self.names(client), ["wspolny-skill"])
        self.assertEqual(len(client.notes), 3)
        listing = client.call("ProgramsCatalog")["result"]["content"][0]["text"]
        self.assertIn("0 poleceń", listing)

    def test_reload_disabled_keeps_old_list_and_sends_nothing(self):
        client = self.start({"categories": ["data"]})
        before = self.names(client)
        path = self.assign({"all": True})
        os.utime(path, ns=(path.stat().st_atime_ns, path.stat().st_mtime_ns + 5_000_000_000))
        self.assertEqual(self.names(client), before)
        client.call("ProgramsCatalog")
        self.assertEqual(client.notes, [])

    def test_assignment_signature_tracks_file(self):
        path = self.assign({"all": True})
        with mock.patch.dict(os.environ, {"DANACO_CODE_MCP_ASSIGNMENT": str(path)}):
            stat = assignment.signature()
            self.assertFalse(assignment.changed_since(stat))
            path.write_text(json.dumps({"all": False, "categories": ["data"]}), encoding="utf-8")
            self.assertTrue(assignment.changed_since(stat))
            path.unlink()
            self.assertIsNone(assignment.signature())
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("DANACO_CODE_MCP_ASSIGNMENT", None)
            self.assertIsNone(assignment.signature())
            self.assertFalse(assignment.changed_since(None))

    def test_tools_list_differs_only_by_prompts_capability(self):
        off = self.start({"all": True}, DANACO_CODE_MCP_PROGRAMS_PROMPTS="0")
        on = self.start({"all": True})
        self.assertEqual(on.request("tools/list")["result"], off.request("tools/list")["result"])
        capabilities = dict(on.init["result"]["capabilities"])
        self.assertEqual(capabilities.pop("prompts"), {"listChanged": True})
        self.assertEqual(capabilities, off.init["result"]["capabilities"])


if __name__ == "__main__":
    unittest.main()

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
