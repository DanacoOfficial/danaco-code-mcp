# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/vm/tests/test_vm_server.py
# Responsibility:   Testy narzędzi pul maszyn wirtualnych (program Vm w serwerze Danaco).
# Dependencies:     none
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Testy narzędzi pul maszyn wirtualnych (program Vm w serwerze Danaco): lista narzędzi, budowa polecenia `danaco-vm`, błędy, zrzut ekranu.

Backend `danaco-vm` jest mockiem w katalogu tymczasowym (skrypt sh na początku PATH), więc testy nie dotykają maszyn."""
from __future__ import annotations

import base64
import re
import tempfile
import unittest
from pathlib import Path

import vm_support as support
from vm_support import Client

from danaco_core import naming
from danaco_vm import pools
from danaco_vm import program as vm_program

EXPECTED = {
    "windows": ["Info", "Status", "Start", "Stop", "Exec", "Upload", "Get", "Screenshot", "Input"],
    "windows-arm": ["Info", "Status", "Start", "Stop", "Exec", "Upload", "Get", "Screenshot", "Input"],
    "android": ["Info", "Status", "Start", "Stop", "Exec", "Upload", "Get", "Screenshot", "Input", "Install", "Run", "Ui", "Logcat"],
    "linux": ["Info", "Status", "Start", "Stop", "Exec", "Upload", "Get"],
    "design-studio": ["Info", "Status", "Start", "Stop", "Exec", "Upload", "Get", "Screenshot", "Input", "Sheet", "Render", "Preview",
                      "Profile"],
}
PREFIX = {"windows": "VmWindows", "windows-arm": "VmWindowsArm", "android": "VmAndroid", "linux": "VmLinux", "design-studio": "VmDesignStudio"}
OLD_NAMES = re.compile(r"danaco_[a-z_]+|danaco-vm-[a-z-]+|danaco-programs-mcp|danaco_shell")


class VmServerTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        support.install_fake_vm(self.root)
        self.catalog = self.root / "catalog"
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

    @staticmethod
    def text(response: dict) -> str:
        return response["result"]["content"][0]["text"].partition("\n")[2]  # Pierwszy wiersz niesie znak Danaco.

    def tools(self, client: Client) -> list[str]:
        return [tool["name"] for tool in client.request("tools/list")["result"]["tools"] if tool["name"].startswith("Vm")]

    def test_program_lists_catalog_and_all_pool_tools(self):
        client = self.start()
        names = self.tools(client)
        self.assertEqual(names[0], "VmCatalog")
        for pool, operations in EXPECTED.items():
            with self.subTest(pool=pool):
                own = [name for name in names if name in {PREFIX[pool] + op for op in operations}]
                self.assertEqual(own, [PREFIX[pool] + op for op in operations])
        self.assertEqual(len(names), 52)
        self.assertEqual(naming.check({"vm": names}), [])

    def test_initialize_declares_core_capabilities_and_pool_instructions(self):
        init = self.start().init["result"]
        self.assertEqual(init["serverInfo"]["name"], "Danaco")
        self.assertTrue({"tools", "logging", "resources"} <= set(init["capabilities"]))
        self.assertIn("jednorazowa sesja", init["instructions"])
        self.assertIn("`VmDesignStudioStart`", init["instructions"])
        self.assertIsNone(OLD_NAMES.search(init["instructions"]))

    def test_descriptions_reference_tools_of_the_same_pool_after_build(self):
        tools = {tool["name"]: tool for tool in self.start().request("tools/list")["result"]["tools"]}
        for pool, operations in EXPECTED.items():
            for operation in operations:
                description = tools[PREFIX[pool] + operation]["description"]
                with self.subTest(tool=PREFIX[pool] + operation):
                    self.assertIsNone(OLD_NAMES.search(description), description)
                    self.assertRegex(description, r"^[^\n]+\n\n# Instrukcje\n")
        self.assertIn("`VmLinuxStart`", tools["VmLinuxStatus"]["description"])
        self.assertIn("`VmWindowsInfo`", tools["VmWindowsExec"]["description"])
        self.assertIn("`VmAndroidInput`", tools["VmAndroidUi"]["description"])

    def test_exec_builds_the_backend_command(self):
        answer = self.start().call("VmLinuxExec", {"job": "job1", "command": "ls -la", "timeout_s": 30})
        self.assertFalse(answer["result"]["isError"])
        self.assertIn("args: --zadanie job1 linux shell ls -la --czas 30", self.text(answer))

    def test_windows_uses_powershell_verb_and_desktop_flag(self):
        answer = self.start().call("VmWindowsExec", {"job": "j", "command": "dir", "desktop": True})
        self.assertIn("args: --zadanie j windows ssh dir --pulpit", self.text(answer))

    def test_design_studio_start_maps_public_names_to_backend_arguments(self):
        answer = self.start().call("VmDesignStudioStart", {"job": "j", "profile": "graphics", "project": "/danaco-nexus/danaco-projects/x"})
        self.assertIn("args: --zadanie j design-studio start --profil grafika --projekt /danaco-nexus/danaco-projects/x", self.text(answer))

    def test_android_start_maps_profile(self):
        answer = self.start().call("VmAndroidStart", {"job": "j", "profile": "tablet", "wait_s": 5})
        self.assertIn("args: --zadanie j android start --czekaj 5 --profil tablet", self.text(answer))

    def test_nonzero_exit_code_is_reported_as_error(self):
        answer = self.start().call("VmWindowsExec", {"job": "j", "command": "fail"})
        self.assertTrue(answer["result"]["isError"])
        self.assertTrue(self.text(answer).startswith("kod wyjścia: 3\n"))

    def test_argument_errors_are_reported_with_a_sentence(self):
        client = self.start()
        answers = [client.call("VmLinuxExec", {}), client.call("VmLinuxExec", {"command": "x", "pole_spoza_schematu": 1}),
                   client.call("VmLinuxGet", {"paths": [], "target_dir": "/t"})]
        for answer in answers:
            self.assertTrue(answer["result"]["isError"])
            self.assertIn("Błąd argumentów:", self.text(answer))

    def test_unknown_tool_is_rejected(self):
        answer = self.start().call("VmLinuxScreenshot")
        self.assertEqual(answer["error"]["code"], -32602)  # Maszyna bez grafiki nie ma tego narzędzia.

    def test_screenshot_returns_text_and_image_block(self):
        target = self.root / "screen.png"
        answer = self.start().call("VmWindowsScreenshot", {"job": "j", "path": str(target)})
        content = answer["result"]["content"]
        self.assertFalse(answer["result"]["isError"])
        self.assertEqual([block["type"] for block in content], ["text", "image"])
        self.assertIn(f"zrzut: {target}", content[0]["text"])
        self.assertEqual(content[1]["mimeType"], "image/png")
        self.assertEqual(base64.b64decode(content[1]["data"]), b"PNG")

    def test_missing_backend_is_reported(self):
        answer = self.start(PATH="/usr/bin:/bin").call("VmLinuxStatus", {"job": "j"})
        self.assertTrue(answer["result"]["isError"])
        self.assertIn("kod wyjścia: 127", self.text(answer))
        self.assertIn("Nie znaleziono polecenia danaco-vm", self.text(answer))


class ProgramDeclarationTests(unittest.TestCase):
    def test_program_info_has_key_title_server_and_setup(self):
        info = vm_program.program()
        self.assertEqual((info.key, info.title), ("vm", "Danaco Vm"))
        self.assertIs(info.server, pools.SERVER)
        self.assertEqual(sorted(info.tool_names())[:1], ["VmAndroidExec"])
        self.assertEqual(len(info.tool_names()), 52)

    def test_tool_name_builds_pascal_case(self):
        self.assertEqual(pools.tool_name("design-studio", "screenshot"), "VmDesignStudioScreenshot")
        self.assertEqual(pools.tool_name("windows", "info"), "VmWindowsInfo")
        self.assertEqual(pools.tool_name("windows-arm", "exec"), "VmWindowsArmExec")


if __name__ == "__main__":
    unittest.main()

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
