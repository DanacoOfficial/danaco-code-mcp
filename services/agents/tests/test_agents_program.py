# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/agents/tests/test_agents_program.py
# Responsibility:   Tests the Agents program of the Danaco server: declaration, tool names and schemas, descriptions without former names, account tool filter, tool results, resources and the compatibility module of the hook.
# Dependencies:     danaco_agents, agents_support
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Program Agents serwera Danaco: deklaracja programu, nazwy i schematy narzędzi, opisy bez dawnych nazw, filtr narzędzi konta, wyniki
narzędzi, zasoby i moduł zgodności hooka. Program nie ładuje kodu spoza repozytorium."""
from __future__ import annotations

import importlib.util
import json
import os
import re
import unittest
from unittest import mock

from agents_support import ROOT, SESSION, TASK, AgentsTestCase

from danaco_agents import program, settings, tools, watch
from danaco_core import mcp_core as core
from danaco_core import registry as core_registry

NEW = {"AgentStart", "AgentResult", "AgentSend", "AgentStop", "AgentList"}
SOURCE = ROOT / "services" / "agents" / "src" / "danaco_agents"
COMPAT = ROOT / "deploy" / "compat" / "agents" / "background_agents.py"
#: Krotka wymienia atrybuty modułu `background_agents`, których używa hook trybów pracy.
HOOK_ATTRIBUTES = ("AgentError", "FINAL_STATES", "WORKING_STATES", "STATE_LABELS", "launch", "message", "zatrzymaj", "result", "watch", "zglos",
                   "agent_description", "preview_text", "list_text", "notifications", "has_pending_message", "git", "role_id", "load",
                   "session_agents", "session_dir", "seconds", "short_model", "without_signature", "agent_cost")


class ProgramTests(AgentsTestCase):
    """Klasa sprawdza deklarację programu, narzędzia i ich wyniki."""

    def setUp(self) -> None:
        """Wyłącza wątek obserwatora rejestru, który start i wiadomość uruchamiają w procesie serwera."""
        super().setUp()
        patch = mock.patch.object(watch, "ensure_started")
        self.ensure_started = patch.start()
        self.addCleanup(patch.stop)

    def call(self, name: str, arg: dict) -> object:
        """Wywołuje obsługę narzędzia programu z argumentami `arg` w sesji testowej."""
        with mock.patch.dict(os.environ, {"CLAUDE_CODE_SESSION_ID": SESSION}):
            core.begin_links()
            return program.tool_definitions()[name][0](arg)

    def test_program_declaration(self) -> None:
        """Program ma klucz agents, obszar AGENTS, czytnik pulpitu z rejestru i znane błędy agentów."""
        info = program.program()
        self.assertIsInstance(info, core_registry.ProgramInfo)
        self.assertEqual((info.key, info.title, info.area), ("agents", "Danaco Agents", "AGENTS"))
        self.assertEqual(info.readers, {"agents": "danaco_agents.registry"})
        self.assertEqual(info.server.known_errors, (program.storage.AgentError,))

    def test_tool_names_are_exact(self) -> None:
        """Program udostępnia dokładnie pięć narzędzi Agent*."""
        self.assertEqual({tool["name"] for tool in program.program().server.tools_list()}, NEW)

    def test_descriptions_have_no_former_names(self) -> None:
        """Opisy, schematy i instrukcje nie zawierają dawnych nazw narzędzi ani zmiennych."""
        text = json.dumps(program.program().server.tools_list(), ensure_ascii=False) + tools.instructions()
        for former in ("danaco_agent_", "danaco_read", "danaco_shell", "DANACO_CODE_CLI_BACKGROUND_AGENTS_", "DANACO_MAIN_AGENT_"):
            self.assertNotIn(former, text)
        self.assertIn("`AgentResult`", tools.instructions())

    def test_start_schema_lists_types_and_models_of_the_configuration(self) -> None:
        """Schemat AgentStart wymienia typy i modele z `agents.json`."""
        schema = program.tool_definitions()["AgentStart"][3]
        self.assertEqual(schema["properties"]["type"]["enum"], ["ogolny", "orkiestrator", "rozpoznanie"])
        self.assertIn("opus-5-5", schema["properties"]["model"]["description"])
        self.assertEqual(schema["required"], ["task"])

    def test_missing_configuration_gives_a_program_without_tools(self) -> None:
        """Brak `agents.json` daje program bez narzędzi zamiast błędu serwera."""
        with mock.patch.object(program.storage, "CONFIG_FILE", os.path.join(self.scratch.name, "brak.json")):
            self.assertEqual(program.tool_definitions(), {})

    def test_gate_applies_the_account_tool_filter(self) -> None:
        """Filtr narzędzi obszaru AGENTS odrzuca narzędzie spoza listy, a bez przełącznika filtra przepuszcza wszystkie."""
        self.assertIsNone(tools.gate("AgentStart"))
        with mock.patch.dict(os.environ, {"DANACO_CODE_MCP_AGENTS_TOOLS_FILTER_ENABLED": "1",
                                          "DANACO_CODE_MCP_AGENTS_TOOLS_ALLOWED": "AgentResult,AgentList"}):
            self.assertIsNone(tools.gate("AgentList"))
            refusal = tools.gate("AgentStart") or ""
        self.assertIn("DANACO_CODE_MCP_AGENTS_TOOLS_ALLOWED", refusal)

    def test_start_result_send_stop_and_list(self) -> None:
        """Narzędzia uruchamiają agenta, zwracają jego wynik, przekazują wiadomość, zatrzymują go i wymieniają w wykazie."""
        started = self.call("AgentStart", {"task": TASK, "type": "ogolny"})
        self.assertIn("Praca idzie w tle", started)
        result = self.call("AgentResult", {"number": 1})
        assert isinstance(result, tuple)
        text, data = result
        self.assertEqual((data["number"], data["state"], data["type"]), (1, "starting", "ogolny"))
        self.assertIn("Praca trwa", text)
        self.assertIn("Wiadomość trafi do działającego agenta", self.call("AgentSend", {"number": 1, "text": "Dalej."}))
        self.assertIn("stan:", self.call("AgentStop", {"number": 1}))
        self.assertIn("#1", self.call("AgentList", {"state": "all"}))

    def test_start_refuses_an_invalid_write_scope(self) -> None:
        """AgentStart odrzuca write_scope, który nie jest listą niepustych ścieżek."""
        with self.assertRaises(core.ArgumentError):
            self.call("AgentStart", {"task": TASK, "write_scope": ["", "/x"]})

    def test_list_without_agents(self) -> None:
        """Wykaz sesji bez agentów odsyła do AgentStart."""
        self.assertIn("`AgentStart`", self.call("AgentList", {}))

    def test_list_resource_and_status_resource(self) -> None:
        """Zasób wykazu i zasób stanu agenta opisują agentów tej sesji."""
        self.call("AgentStart", {"task": TASK})
        with mock.patch.dict(os.environ, {"CLAUDE_CODE_SESSION_ID": SESSION}):
            self.assertIn("#1", tools.list_resource_text())
            status, mime = watch.read_status(watch.STATUS_URI.format(number=1), {"number": "1"})
            with self.assertRaises(FileNotFoundError):
                watch.read_status(watch.STATUS_URI.format(number=9), {"number": "9"})
        self.assertEqual(mime, "text/markdown")
        self.assertIn("# Agent #1", status)

    def test_result_clock_formats_hours(self) -> None:
        """Czas pracy w opisie postępu ma postać hh:mm:ss, a niepoprawny tekst daje myślnik."""
        self.assertEqual(tools.result_clock("1:02:03"), "01:02:03")
        self.assertEqual(tools.result_clock("4:05"), "00:04:05")
        self.assertEqual(tools.result_clock("-"), "-")


class NamesTests(unittest.TestCase):
    """Klasa sprawdza, że program czyta wyłącznie nowe nazwy zmiennych i nie ładuje kodu spoza repozytorium."""

    def test_former_variable_names_appear_only_as_hook_names(self) -> None:
        """Dawne przedrostki zmiennych występują w kodzie wyłącznie jako nazwy zasad przekazywanych procesom agentów."""
        allowed = set(settings.BACKGROUND_HOOK_NAMES.values()) | set(settings.ORCHESTRATOR_HOOK_NAMES.values())
        pattern = re.compile(r"\bDANACO_(?:CODE_CLI_(?:BACKGROUND|WORKFLOW|MAIN)|BACKGROUND|WORKFLOW|MAIN_AGENT)_[A-Z_]+")
        found = {name for path in SOURCE.glob("*.py") for name in pattern.findall(path.read_text(encoding="utf-8"))}
        self.assertEqual(found - allowed, set())

    def test_no_code_is_loaded_from_outside_the_repository(self) -> None:
        """Pakiet nie odwołuje się do katalogu programów serwera ani do dawnego modułu legacy."""
        for path in SOURCE.glob("*.py"):
            text = path.read_text(encoding="utf-8")
            self.assertNotIn("danaco-programs/agents/danaco-mcp", text, path.name)
            self.assertNotIn("spec_from_file_location", text, path.name)


class CompatibilityTests(unittest.TestCase):
    """Klasa sprawdza moduł zgodności `background_agents` dla hooka trybów pracy."""

    @classmethod
    def setUpClass(cls) -> None:
        """Ładuje moduł zgodności z katalogu wdrożenia repozytorium."""
        spec = importlib.util.spec_from_file_location("background_agents_compat", COMPAT)
        assert spec is not None and spec.loader is not None
        cls.module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.module)

    def test_hook_attributes_exist(self) -> None:
        """Moduł zgodności udostępnia wszystkie atrybuty używane przez hook trybów pracy."""
        self.assertEqual([name for name in HOOK_ATTRIBUTES if not hasattr(self.module, name)], [])

    def test_former_keywords_are_renamed(self) -> None:
        """Dawne nazwy argumentów nazwanych trafiają do funkcji pod nazwami angielskimi."""
        received: dict = {}
        wrapped = self.module.english_keywords(lambda *arguments, **keywords: received.update(keywords))
        wrapped("sesja", katalog_roboczy="/x", czekaj_s=0, zyje=None, z_zadaniem=True, role="executor")
        self.assertEqual(received, {"workdir": "/x", "wait_s": 0, "alive": None, "with_task": True, "role": "executor"})

    def test_former_commands_map_to_the_new_command(self) -> None:
        """Dawne podpolecenia programu odpowiadają podpoleceniom `danaco-agents`."""
        self.assertEqual(set(self.module.LEGACY_COMMANDS.values()) - {"runner"}, set(self.module.cli.COMMANDS))


if __name__ == "__main__":
    unittest.main()

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
