# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/agents/tests/test_agents_program.py
# Responsibility:   Program Agents serwera Danaco.
# Dependencies:     none
# Author:           Danaco Official
# Version:          1.0.0, 2026-12-05
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Program Agents serwera Danaco: nazwy narzędzi, schematy zgodne z serwerem legacy, nowe nazwy w opisach i wynikach, kontrola dostępu
agenta głównego, zasoby, porządek `sys.path` i odporność na brak pliku legacy. Prawdziwi agenci nie są uruchamiani."""
from __future__ import annotations

import contextlib
import io
import json
import os
import subprocess
import sys
import textwrap
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.realpath(__file__)))))
for _entry in ("packages/core/src", "services/agents/src"):
    _path = os.path.join(ROOT, _entry)
    if _path not in sys.path:
        sys.path.insert(0, _path)

from danaco_core import mcp_core as core  # noqa: E402
from danaco_core import mcp_resources, registry  # noqa: E402
from danaco_agents import program as agents  # noqa: E402

NEW = {"AgentStart", "AgentResult", "AgentSend", "AgentStop", "AgentList"}
LEGACY_DIR = os.path.dirname(agents.LEGACY_FILE)
FILTER = {"DANACO_CODE_CLI_MAIN_AGENT_BACKGROUND_TOOLS_FILTER_ENABLED": "1"}


def run_python(code: str) -> subprocess.CompletedProcess:
    script = f"import sys; sys.path[:0] = [{os.path.join(ROOT, 'packages', 'core', 'src')!r}, {os.path.join(ROOT, 'services', 'agents', 'src')!r}]\n" + textwrap.dedent(code)
    return subprocess.run([sys.executable, "-c", script], capture_output=True, text=True, timeout=120, cwd=ROOT, check=False)


@unittest.skipUnless(os.path.isfile(agents.LEGACY_FILE), "brak serwera legacy agentów")
class AgentsProgramTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.info = agents.program()
        cls.module = agents.legacy()

    def test_program_info(self):
        self.assertIsInstance(self.info, registry.ProgramInfo)
        self.assertEqual((self.info.key, self.info.title), ("agents", "Danaco Agents"))
        self.assertIs(self.info.server, agents.SERVER)
        self.assertIsNotNone(self.info.setup)
        self.assertEqual(self.info.server.known_errors, (self.module.A.AgentError,))

    def test_tool_names_exact(self):
        self.assertEqual({tool["name"] for tool in self.info.server.tools_list()}, NEW)
        self.assertEqual(set(self.info.tool_names()), NEW)

    def test_no_old_names_in_descriptions_and_instructions(self):
        for tool in self.info.server.tools_list():
            with self.subTest(tool=tool["name"]):
                self.assertNotIn("danaco_agent_", json.dumps(tool, ensure_ascii=False))
                self.assertNotIn("danaco_read", tool["description"])
                self.assertNotIn("danaco_shell", tool["description"])
        text = agents.instructions()
        self.assertTrue(text)
        self.assertNotIn("danaco_agent_", text)
        self.assertIn("`AgentResult`", text)

    def test_input_schemas_equal_legacy(self):
        result = run_python(f"""
            import importlib.util, json
            spec = importlib.util.spec_from_file_location("raw_legacy", {agents.LEGACY_FILE!r})
            raw = importlib.util.module_from_spec(spec); spec.loader.exec_module(raw)
            old = {{name: entry[3] for name, entry in raw.tool_definitions().items()}}
            from danaco_agents import program as agents
            new = {{tool["name"]: tool["inputSchema"] for tool in agents.program().server.tools_list()}}
            print(json.dumps({{"old": old, "new": new}}))
        """)
        self.assertEqual(result.returncode, 0, result.stderr)
        data = json.loads(result.stdout.strip().splitlines()[-1])
        mapping = {f"danaco_agent_{key}": new for key, new in agents.NEW_NAMES.items()}
        self.assertEqual({mapping[name]: schema for name, schema in data["old"].items()}, data["new"])

    def test_wrapped_handler_renames_text_and_moves_links(self):
        legacy_core = self.module.core

        def handler(arg):
            legacy_core.add_call_link("danaco://agent/3/status", "stan `danaco_agent_result`", "text/markdown", "agent 3")
            return ("Wynik: `danaco_agent_result`, wiadomość: mcp__danaco-agents-mcp__danaco_agent_send.",
                    {"message": "wykaz: danaco_agent_list", "number": 3})

        core.begin_links()
        text, data = agents.wrap(self.module, handler)({})
        self.assertEqual(text, "Wynik: `AgentResult`, wiadomość: mcp__Danaco__AgentSend.")
        self.assertEqual(data, {"message": "wykaz: AgentList", "number": 3})
        links = core.take_links()[1]
        self.assertEqual(len(links), 1)
        self.assertEqual(links[0]["uri"], "danaco://agent/3/status")
        self.assertEqual(links[0]["description"], "stan `AgentResult`")
        self.assertEqual(legacy_core.take_links(), ([], []))

    def test_wrapped_handler_plain_text_and_errors(self):
        self.assertEqual(agents.wrap(self.module, lambda arg: "start: danaco_agent_start")({}), "start: AgentStart")

        def bad_argument(arg):
            raise self.module.core.ArgumentError("Pole number: zobacz danaco_agent_list.")

        with self.assertRaises(core.ArgumentError) as caught:
            agents.wrap(self.module, bad_argument)({})
        self.assertEqual(str(caught.exception), "Pole number: zobacz AgentList.")

        def agent_error(arg):
            raise self.module.A.AgentError("Nieznany agent; wykaz daje danaco_agent_list.")

        with self.assertRaises(self.module.A.AgentError) as caught:
            agents.wrap(self.module, agent_error)({})
        self.assertNotIn("danaco_agent_", str(caught.exception))

    def test_gate_accepts_old_and_new_names(self):
        with mock.patch.dict(os.environ, {**FILTER, "DANACO_MAIN_AGENT_BACKGROUND_TOOLS_ALLOWED": "danaco_agent_start,AgentList"}):
            self.assertIsNone(agents.gate("AgentStart"))
            self.assertIsNone(agents.gate("AgentList"))
            refusal = agents.gate("AgentStop")
        self.assertIsNotNone(refusal)
        self.assertIn("AgentStop", refusal)
        self.assertNotIn("danaco_agent_", refusal)
        with mock.patch.dict(os.environ, {**FILTER, "DANACO_MAIN_AGENT_BACKGROUND_TOOLS_ALLOWED": "AgentResult"}):
            self.assertIsNone(agents.gate("AgentResult"))
            self.assertIsNotNone(agents.gate("AgentStart"))
        with mock.patch.dict(os.environ, {"DANACO_CODE_CLI_MAIN_AGENT_BACKGROUND_TOOLS_FILTER_ENABLED": "0",
                                          "DANACO_MAIN_AGENT_BACKGROUND_TOOLS_ALLOWED": "AgentResult"}):
            self.assertIsNone(agents.gate("AgentStop"))

    def test_setup_registers_resources(self):
        with mock.patch.object(self.module.mcp_notify, "_log_state", dict(self.module.mcp_notify._log_state)):
            self.info.setup()
            self.assertIs(self.module.mcp_notify._log_state["send"], agents.send_notification)
        providers = {provider.uri: provider for provider in mcp_resources.providers()}
        for uri in (self.module.W.STATUS_URI, self.module.W.RESULT_URI, self.module.W.AGENTS_URI):
            self.assertIn(uri, providers)
        self.assertIn("AgentList", providers[self.module.W.AGENTS_URI].description)
        self.assertTrue(mcp_resources.is_registered("danaco://agent/3/status"))
        self.assertTrue(mcp_resources.is_registered("danaco://agents"))

    def test_notification_renames_old_names(self):
        sent = []
        with mock.patch.object(agents.SERVER, "_send", sent.append):
            agents.send_notification({"jsonrpc": "2.0", "method": "notifications/message",
                                      "params": {"level": "info", "data": "odbierz `danaco_agent_result` 3"}})
        self.assertEqual(sent[0]["params"]["data"], "odbierz `AgentResult` 3")


class AgentsIsolationTests(unittest.TestCase):
    @unittest.skipUnless(os.path.isfile(agents.LEGACY_FILE), "brak serwera legacy agentów")
    def test_imports_and_sys_path_after_legacy(self):
        result = run_python(f"""
            import importlib, os, sys
            sys.path[:0] = [os.path.join({ROOT!r}, name) for name in ("services/files/src", "services/programs/src", "services/shell/src", "services/web/src", "services/tasks/src", "services/session/src", "services/vm/src", "services/cron/src", "services/lsp/src", "services/git/src")]
            from danaco_agents import program as agents
            assert agents.legacy() is not None
            assert sys.path[-1] == {LEGACY_DIR!r}, sys.path[-3:]
            for name in ("danaco_core.mcp_core", "danaco_core.registry", "danaco_core.mcp_resources", "danaco_core.naming"):
                importlib.import_module(name)
            for key in ("shell", "files", "web", "tasks", "session", "programs", "vm", "cron", "lsp", "git"):
                if importlib.util.find_spec(f"danaco_{{key}}") is not None:
                    importlib.import_module(f"danaco_{{key}}.program")
            print("ok")
        """)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.strip().splitlines()[-1], "ok")

    def test_missing_legacy_gives_program_without_tools(self):
        saved = dict(agents._STATE)
        agents._STATE.update({"legacy": None, "error": "", "tools": None})
        error = io.StringIO()
        try:
            with mock.patch.object(agents, "LEGACY_FILE", "/nieistniejacy/danaco-agents-mcp.py"), contextlib.redirect_stderr(error):
                info = agents.program()
                self.assertEqual(info.server.tools_list(), [])
                self.assertEqual(info.tool_names(), [])
                self.assertEqual(agents.instructions(), "")
                self.assertIsNone(agents.gate("AgentStart"))
                info.setup()
        finally:
            agents._STATE.clear()
            agents._STATE.update(saved)
        self.assertIn("program agents", error.getvalue())


if __name__ == "__main__":
    unittest.main()

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
