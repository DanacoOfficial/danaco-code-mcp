# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/vm/tests/test_vm_review.py
# Responsibility:   Testy regresji ustaleń przeglądu kodu programu Vm.
# Dependencies:     none
# Author:           Danaco Official
# Version:          1.0.0, 2026-12-05
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Testy regresji ustaleń przeglądu kodu programu Vm: przydział maszyn (sekcja `vms`), identyfikator zadania z sesji Code CLI,
unikalne nazwy plików tymczasowych, katalog bez programu Programs i panel maszyn."""
from __future__ import annotations

import json
import re
import tempfile
import unittest
from pathlib import Path

import vm_support as support
from vm_support import Client, write_json

VMS = {"command": "danaco-vm", "queue": ["nexus"], "common_skill": "maszyny-wirtualne",
       "vms": {"windows": {"system": "Windows 11", "slots": 1, "skill": "maszyna-windows", "description": "Okna."},
               "linux": {"system": "Debian 13", "slots": 1, "skill": "maszyna-linux", "description": "Linuks."}}}
SESSION = "0123abcd-4567-4890-8abc-def012345678"


class VmReviewTestCase(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        support.install_fake_vm(self.root)
        self.catalog = self.root / "catalog"
        write_json(self.catalog / "vms.json", VMS)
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

    def vm_tools(self, client: Client) -> list[str]:
        return [tool["name"] for tool in client.request("tools/list")["result"]["tools"] if tool["name"].startswith("Vm")]


class ZonesTests(VmReviewTestCase):
    """Ustalenie 2: przydział maszyn `vms` pliku DANACO_CODE_MCP_ASSIGNMENT ogranicza narzędzia, wykaz i wywołania."""

    def assign(self, data) -> str:
        path = self.root / "assignment.json"
        path.write_text(data if isinstance(data, str) else json.dumps(data), encoding="utf-8")
        return str(path)

    def test_zones_limit_tools_to_assigned_pools(self):
        client = self.start(DANACO_CODE_MCP_ASSIGNMENT=self.assign({"all": True, "vms": {"zones": ["linux"], "all": False}}))
        names = self.vm_tools(client)
        self.assertEqual(names[0], "VmCatalog")
        self.assertTrue(all(name.startswith("VmLinux") for name in names[1:]))
        self.assertEqual(len(names), 8)

    def test_catalog_lists_only_assigned_machines(self):
        client = self.start(DANACO_CODE_MCP_ASSIGNMENT=self.assign({"vms": {"zones": ["linux"], "all": False}}))
        listing = client.call("VmCatalog")["result"]["content"][0]["text"]
        self.assertIn("- linux —", listing)
        self.assertNotIn("windows", listing)
        details = client.call("VmCatalog", {"pool": "windows"})
        self.assertTrue(details["result"]["isError"])
        self.assertIn("Dostępne pule: linux", details["result"]["content"][0]["text"])

    def test_call_of_pool_outside_zones_is_refused(self):
        client = self.start(DANACO_CODE_MCP_ASSIGNMENT=self.assign({"vms": {"zones": ["linux"], "all": False}}))
        reply = client.call("VmWindowsStatus", {"job": "j"})
        self.assertEqual(reply["error"]["code"], -32602)
        self.assertEqual(support.preview_events(self.root), [])

    def test_assignment_change_applies_without_restart(self):
        path = self.assign({"vms": {"zones": ["linux"], "all": False}})
        client = self.start(DANACO_CODE_MCP_ASSIGNMENT=path)
        self.assertEqual(len(self.vm_tools(client)), 8)
        self.assign({"vms": {"zones": ["windows", "linux"], "all": False}})
        self.assertIn("VmWindowsExec", self.vm_tools(client))
        self.assertFalse(client.call("VmWindowsStatus", {"job": "j"})["result"].get("isError"))

    def test_without_vms_section_or_with_all_every_pool_stays(self):
        for data in ({"all": True}, {"vms": {"all": True, "zones": []}}):
            with self.subTest(data=data):
                self.assertEqual(len(self.vm_tools(self.start(DANACO_CODE_MCP_ASSIGNMENT=self.assign(data)))), 43)
        self.assertEqual(len(self.vm_tools(self.start())), 43)

    def test_unreadable_or_invalid_assignment_closes_all_pools(self):
        for data in ("{niepoprawny json", {"vms": {"zones": "linux"}}, {"vms": []}):
            with self.subTest(data=data):
                self.assertEqual(self.vm_tools(self.start(DANACO_CODE_MCP_ASSIGNMENT=self.assign(data))), ["VmCatalog"])
        self.assertEqual(self.vm_tools(self.start(DANACO_CODE_MCP_ASSIGNMENT=str(self.root / "missing.json"))), ["VmCatalog"])


class SessionJobTests(VmReviewTestCase):
    """Ustalenie 10: domyślne `job` pochodzi z DANACO_CODE_CLI_SESSION_ID, a bez niej z CLAUDE_CODE_SESSION_ID."""

    def args(self, **env: str) -> str:
        env.setdefault("DANACO_CODE_CLI_SESSION_ID", "")  # Identyfikator sesji uruchamiającej testy nie przesłania wartości testu.
        reply = self.start(**env).call("VmLinuxStatus")
        return reply["result"]["content"][0]["text"]

    def test_default_job_from_code_cli_session_variable(self):
        self.assertIn("args: --zadanie 0123abcd linux stan", self.args(DANACO_CODE_CLI_SESSION_ID=SESSION))

    def test_default_job_from_fallback_variable(self):
        self.assertIn("args: --zadanie 0123abcd linux stan", self.args(CLAUDE_CODE_SESSION_ID=SESSION))

    def test_code_cli_variable_has_priority(self):
        other = "99999999-4567-4890-8abc-def012345678"
        self.assertIn("--zadanie 0123abcd", self.args(DANACO_CODE_CLI_SESSION_ID=SESSION, CLAUDE_CODE_SESSION_ID=other))

    def test_explicit_job_wins(self):
        reply = self.start(DANACO_CODE_CLI_SESSION_ID=SESSION).call("VmLinuxStatus", {"job": "moje"})
        self.assertIn("args: --zadanie moje linux stan", reply["result"]["content"][0]["text"])


class TemporaryFilesTests(VmReviewTestCase):
    """Ustalenie 12: równoległe operacje tej samej puli nie nadpisują zrzutów ani wyników."""

    def test_default_screenshot_paths_are_unique(self):
        client = self.start()
        paths = []
        for _ in range(3):
            text = client.call("VmWindowsScreenshot", {"job": "j"})["result"]["content"][0]["text"]
            paths.append(re.search(r"^zrzut: (.+)$", text, re.MULTILINE).group(1))
        self.assertEqual(len(set(paths)), 3)
        for path in paths:
            self.assertTrue(Path(path).is_file())

    def test_long_result_files_are_unique(self):
        from danaco_vm import pools
        text = "x" * (pools.RESULT_LIMIT + 10)
        first, second = pools.clip_result(text, "linux", "exec"), pools.clip_result(text, "linux", "exec")
        self.assertNotEqual(first.rsplit("całość: ", 1)[1], second.rsplit("całość: ", 1)[1])


class CatalogWithoutProgramsTests(VmReviewTestCase):
    """Ustalenie 14: przy wyłączonym programie Programs wykaz maszyn nie odsyła do nieobecnego ProgramsDescribe."""

    def test_listing_does_not_mention_programs_describe_when_programs_disabled(self):
        disabled = self.start(DANACO_CODE_MCP_PROGRAMS_ENABLED="0").call("VmCatalog")["result"]["content"][0]["text"]
        enabled = self.start().call("VmCatalog")["result"]["content"][0]["text"]
        self.assertNotIn("ProgramsDescribe", disabled)
        self.assertIn("ProgramsDescribe", enabled)


class VmPanelTests(VmReviewTestCase):
    """Ustalenie 11: panel maszyn trzyma jeden wpis na sesję (cel), a nie osobny wpis `running` obok wyniku."""

    def test_start_leaves_single_panel_entry(self):
        client = self.start()
        client.call("VmLinuxStart", {"job": "sesja1"})
        items = json.loads((self.root / "preview" / "vm.json").read_text(encoding="utf-8"))
        self.assertEqual([(item["tool"], item["state"], item["target"]) for item in items], [("VmLinuxStart", "ok", "linux/sesja1")])
        self.assertEqual([event["state"] for event in support.preview_events(self.root)], ["running", "ok"])


if __name__ == "__main__":
    unittest.main()

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
