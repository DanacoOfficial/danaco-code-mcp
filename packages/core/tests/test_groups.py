# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           packages/core/tests/test_groups.py
# Responsibility:   Pozycje startowe serwera Danaco (moduł `groups`).
# Dependencies:     none
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Pozycje startowe serwera Danaco (moduł `groups`): lista płaska i tryb grup, otwarcie grupy z `list_changed`, kategorie programów,
pule maszyn, limity opisów i kontrola nazw pozycji."""
from __future__ import annotations

import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from danaco_core import groups, mcp_core, naming, registry

LONG = "Pierwsze zdanie opisu kategorii programów. " + "Dalsza treść opisu z instrukcjami. " * 30


def _spec(name: str, description: str = "") -> mcp_core.ToolSpec:
    return mcp_core.ToolSpec(name=name, handler=lambda arg, ctx: mcp_core.ToolResult(text=f"wynik {name}"), title=name,
                             description=description or f"{name}: opis narzędzia.\n\n# Instrukcje\n- szczegół", properties={})


def _server(names: list[str], descriptions: dict[str, str] | None = None, emit=None) -> mcp_core.Server:
    descriptions = descriptions or {}
    return mcp_core.Server("t", "1", lambda: {name: _spec(name, descriptions.get(name, "")) for name in names},
                           f"Instrukcje programu {names[0]}.", emit=emit)


class GroupsModuleTests(unittest.TestCase):
    def test_entry_descriptions_fit_limit(self) -> None:
        self.assertEqual(len(groups.ENTRIES), 30)
        self.assertEqual(len(set(groups.ENTRY_NAMES)), 30)
        for item in groups.ENTRIES:
            self.assertLessEqual(len(item.description), groups.DESCRIPTION_LIMIT, item.name)
            self.assertEqual(groups.problems(item.name), [], item.name)

    def test_entry_names_outside_tool_naming(self) -> None:
        self.assertTrue(groups.problems("Shell"))
        self.assertTrue(groups.problems("Danaco_shell"))
        self.assertTrue(naming.problems("DanacoShell"))  # Pozycja grupy nie jest nazwą narzędzia programu.

    def test_shorten(self) -> None:
        self.assertEqual(groups.shorten("Krótki opis.\n\n# Instrukcje\n- a"), "Krótki opis.")
        text = groups.shorten("Słowo " * 200)
        self.assertLessEqual(len(text), groups.DESCRIPTION_LIMIT)
        self.assertTrue(text.endswith("…"))

    def test_category_entries_point_to_category_tools(self) -> None:
        categories = [item for item in groups.ENTRIES if item.category]
        self.assertEqual(len(categories), 16)
        self.assertTrue(all(groups.is_category(item.category) for item in categories))
        self.assertEqual(groups.entry("DanacoWebsites").category, "ProgramsWeb")
        self.assertEqual(groups.entry("DanacoOwn").category, "ProgramsOwn")

    def test_membership_pools_and_catalog(self) -> None:
        by_program = {"vm": ["VmCatalog", "VmLinuxStart", "VmLinuxExec"], "programs": ["Programs3d", "ProgramsRun", "ProgramsDescribe"]}
        members = groups.membership(by_program)
        self.assertEqual(members["DanacoVmLinux"], ["VmLinuxStart", "VmLinuxExec", "VmCatalog"])
        self.assertNotIn("DanacoVmWindows", members)  # Pula poza przydziałem nie ma pozycji, także bez samego VmCatalog.
        self.assertEqual(sorted(members["Programs"]), ["ProgramsDescribe", "ProgramsRun"])
        self.assertEqual(members["Danaco3d"], ["Programs3d"])
        self.assertNotIn("DanacoAudio", members)
        self.assertTrue(groups.is_category("Programs3d"))
        self.assertFalse(groups.is_category("ProgramsRun"))

    def test_windows_pools_do_not_share_tools(self) -> None:
        by_program = {"vm": ["VmCatalog", "VmWindowsExec", "VmWindowsArmExec", "VmWindowsArmStatus"]}
        members = groups.membership(by_program)
        self.assertEqual(members["DanacoVmWindows"], ["VmWindowsExec", "VmCatalog"])
        self.assertEqual(members["DanacoVmWindowsArm"], ["VmWindowsArmExec", "VmWindowsArmStatus", "VmCatalog"])


class GroupsHarness(unittest.TestCase):
    def setUp(self) -> None:
        self.saved = list(registry._PROGRAMS)
        registry._PROGRAMS.clear()
        self.messages: list[dict] = []
        emit = self.messages.append
        registry.register(registry.ProgramInfo("shell", "Danaco Shell", _server(["Bash", "Jobs"], emit=emit)))
        registry.register(registry.ProgramInfo("files", "Danaco Files", _server(["Read", "Write"], emit=emit)))
        registry.register(registry.ProgramInfo("programs", "Danaco Programs", _server(
            ["ProgramsDescribe", "SearchPrograms", "ProgramsRun", "Programs3d"], {"Programs3d": LONG}, emit=emit)))
        registry.register(registry.ProgramInfo("vm", "Danaco Vm", _server(["VmCatalog", "VmLinuxStart"], emit=emit)))
        registry.register(registry.ProgramInfo("misc", "Misc", _server(["Fetch"], emit=emit)))  # Program spoza grup jest widoczny zawsze.
        self.server = registry.AggregateServer("9", "Wstęp.")
        self.server._emit = emit
        self.no_subcategories = mock.patch.object(groups, "subcategories_file", return_value="")  # Test działa bez pliku katalogu produkcyjnego.
        self.no_subcategories.start()
        groups._SUBCATEGORIES.clear()

    def tearDown(self) -> None:
        self.no_subcategories.stop()
        groups._SUBCATEGORIES.clear()
        registry._PROGRAMS[:] = self.saved

    def initialize(self, client: str | None = "claude-code") -> dict:
        params = {"protocolVersion": "2025-06-18"} | ({"clientInfo": {"name": client, "version": "1"}} if client else {})
        self.server.handle({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": params})
        return [m for m in self.messages if m.get("id") == 1][-1]["result"]

    def names(self) -> list[str]:
        return [tool["name"] for tool in self.server.tools_list()]

    def call(self, id_: int, name: str, arguments: dict | None = None) -> dict:
        self.server.handle({"jsonrpc": "2.0", "id": id_, "method": "tools/call",
                            "params": {"name": name, "arguments": arguments or {}}}, sync=True)
        return [m for m in self.messages if m.get("id") == id_][-1]

    def notifications(self) -> list[dict]:
        return [m for m in self.messages if m.get("method") == "notifications/tools/list_changed"]

class AggregateGroupsTests(GroupsHarness):
    def test_flat_without_client(self) -> None:
        names = self.names()
        self.assertEqual(names[:4], ["DanacoShell", "DanacoFiles", "Danaco3d", "DanacoVmLinux"])
        self.assertTrue({"Bash", "Read", "ProgramsRun", "Programs3d", "VmLinuxStart", "Fetch"} <= set(names))

    def test_flat_for_render_client_and_variable(self) -> None:
        self.initialize("render")
        self.assertIn("Read", self.names())
        self.initialize()
        with mock.patch.dict(os.environ, {"DANACO_CODE_MCP_CORE_GROUPS": "0"}):
            self.assertIn("Read", self.names())
        self.assertNotIn("Read", self.names())

    def test_start_positions_in_group_mode(self) -> None:
        result = self.initialize()
        self.assertEqual(result["instructions"], groups.INSTRUCTIONS)
        self.assertEqual(self.names(), ["DanacoShell", "DanacoFiles", "Danaco3d", "DanacoVmLinux", "Fetch"])
        tools = {tool["name"]: tool for tool in self.server.tools_list()}
        self.assertEqual(tools["DanacoFiles"]["inputSchema"], groups.tool_group_schema())
        self.assertEqual(tools["Danaco3d"]["inputSchema"], groups.EMPTY_SCHEMA)

    def test_group_listing_then_single_tool(self) -> None:
        self.initialize()
        reply = self.call(5, "DanacoFiles")
        text = reply["result"]["content"][0]["text"]
        self.assertIn(f"- Read: {groups.LEVEL2['Read']}", text)  # Opis poziomu drugiego pochodzi z groups.LEVEL2.
        with mock.patch.dict(groups.LEVEL2, clear=True):
            self.assertIn("- Read: Read: opis narzędzia.", groups.listing("DanacoFiles", [{"name": "Read",
                          "description": "Read: opis narzędzia.\n\n# Instrukcje\n- szczegół"}]))  # Bez wpisu test oczekuje pierwszego akapitu.
        self.assertNotIn("# Instrukcje", text)
        self.assertIn("Instrukcje programu Read.", text)
        self.assertEqual(self.notifications(), [])  # Sam wykaz nie udostępnia schematów narzędzi grupy.
        self.assertNotIn("Read", self.names())
        enabled = self.call(6, "DanacoFiles", {"tool": "Read"})
        self.assertIn("mcp__Danaco__Read", enabled["result"]["content"][0]["text"])
        self.assertEqual(len(self.notifications()), 1)
        self.assertLess(self.messages.index(self.notifications()[0]), self.messages.index(enabled))
        self.assertIn("Read", self.names())
        self.assertNotIn("Write", self.names())  # Odsłonięte jest tylko wybrane narzędzie, a nie cała grupa.
        self.call(7, "DanacoFiles", {"tool": "Read"})
        self.assertEqual(len(self.notifications()), 1)
        self.assertTrue(self.call(8, "DanacoFiles", {"tool": "Bash"})["result"]["isError"])

    def test_shell_group_brings_program_card_tools(self) -> None:
        self.initialize()
        listing = self.call(5, "DanacoShell")["result"]["content"][0]["text"]
        self.assertIn("- ProgramsDescribe:", listing)
        self.call(6, "DanacoShell", {"tool": "Bash"})
        self.call(7, "DanacoShell", {"tool": "ProgramsDescribe"})
        self.assertTrue({"Bash", "ProgramsDescribe"} <= set(self.names()))
        self.assertFalse({"Jobs", "SearchPrograms", "ProgramsRun"} & set(self.names()))

    def test_category_call_unlocks_catalog_and_delegates(self) -> None:
        self.initialize()
        reply = self.call(7, "Danaco3d")
        self.assertIn("wynik Programs3d", reply["result"]["content"][0]["text"])
        self.assertEqual(len(self.notifications()), 1)
        self.assertTrue({"ProgramsDescribe", "ProgramsRun", "SearchPrograms"} <= set(self.names()))
        self.assertNotIn("Programs3d", self.names())  # Narzędzie kategorii pozostaje za pozycją Danaco3d.
        self.assertIn("wynik Programs3d", self.call(11, "Programs3d")["result"]["content"][0]["text"])

    def test_vm_group(self) -> None:
        self.initialize()
        self.assertIn("- VmLinuxStart:", self.call(8, "DanacoVmLinux")["result"]["content"][0]["text"])
        self.call(9, "DanacoVmLinux", {"tool": "VmLinuxStart"})
        self.assertIn("VmLinuxStart", self.names())
        self.assertNotIn("VmCatalog", self.names())

    def test_hidden_tool_still_callable(self) -> None:
        self.initialize()
        self.assertIn("wynik Read", self.call(9, "Read")["result"]["content"][0]["text"])

    def test_group_without_tools(self) -> None:
        self.initialize()
        self.assertNotIn("DanacoGit", self.names())
        reply = self.call(10, "DanacoGit")
        self.assertTrue(reply["result"]["isError"])

    def test_entry_collision_refused(self) -> None:
        registry.register(registry.ProgramInfo("bad", "Bad", _server(["DanacoFiles"])))
        with self.assertRaises(naming.NamingError):
            self.server.check_names()


class SubcategoryTests(GroupsHarness):
    """Podkategorie katalogu: widoczne po otwarciu kategorii, wywołanie przekazuje klucz podkategorii narzędziu kategorii."""

    def setUp(self) -> None:
        super().setUp()
        self.tmp = tempfile.TemporaryDirectory()
        path = os.path.join(self.tmp.name, "subcategories.json")
        with open(path, "w", encoding="utf-8") as handle:
            json.dump({"3d": [{"key": "3d-cad", "tool": "Danaco3dCad", "description": "Modele CAD.", "programs": ["freecad"]},
                              {"key": "3d-render", "tool": "Danaco3dRendering", "description": "Rendery.", "programs": ["blender"]}]},
                      handle)
        self.patch = mock.patch.object(groups, "subcategories_file", return_value=path)
        self.patch.start()
        groups._SUBCATEGORIES.clear()
        echo = mcp_core.ToolSpec(name="Programs3d", handler=lambda arg, ctx: mcp_core.ToolResult(text=f"argumenty {json.dumps(arg)}"),
                                 title="Programs3d", description="Programy 3D.",
                                 properties={"subcategory": {"type": "string", "description": "Podkategoria."}})
        registry.register(registry.ProgramInfo("programs", "Danaco Programs", mcp_core.Server(
            "t", "1", lambda: {"Programs3d": echo, "ProgramsDescribe": _spec("ProgramsDescribe")}, "", emit=self.messages.append)))

    def tearDown(self) -> None:
        self.patch.stop()
        groups._SUBCATEGORIES.clear()
        self.tmp.cleanup()
        super().tearDown()

    def test_subcategories_appear_after_opening_the_category(self) -> None:
        self.initialize()
        self.assertNotIn("Danaco3dCad", self.names())
        self.call(20, "Danaco3d")
        self.assertTrue({"Danaco3dCad", "Danaco3dRendering"} <= set(self.names()))

    def test_subcategory_call_passes_the_key(self) -> None:
        self.initialize()
        self.call(21, "Danaco3d")
        reply = self.call(22, "Danaco3dCad")
        self.assertIn('"subcategory": "3d-cad"', reply["result"]["content"][0]["text"])

    def test_flat_list_contains_subcategories(self) -> None:
        self.assertIn("Danaco3dRendering", self.names())

    def test_subcategory_names_are_checked(self) -> None:
        self.server.check_names()
        self.assertEqual({item.parent for item in groups.sub_entries()}, {"Danaco3d"})


if __name__ == "__main__":
    unittest.main()

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
