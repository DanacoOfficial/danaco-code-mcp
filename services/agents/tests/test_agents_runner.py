# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/agents/tests/test_agents_runner.py
# Responsibility:   Tests the background process of an agent, the texts about agents, the danaco-agents command and the account settings of agents.
# Dependencies:     danaco_agents, agents_support
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Proces w tle agenta (zdarzenia strumienia, skrzynka, flagi zespołu, budżet, środowisko procesu), teksty o agentach, polecenie
`danaco-agents` i ustawienia konta agentów."""
from __future__ import annotations

import contextlib
import io
import json
import os
import subprocess
import types
import unittest
from pathlib import Path
from typing import cast
from unittest import mock

from agents_support import SESSION, TASK, AgentsTestCase

from danaco_agents import background, cli, policy, runner, settings, storage, views


class FakeProcess:
    """Klasa zastępuje proces Danaco Code CLI: wejście zapisuje do pamięci."""

    def __init__(self) -> None:
        """Tworzy wejście procesu w pamięci."""
        self.stdin = io.StringIO()


class RunnerTests(AgentsTestCase):
    """Klasa sprawdza proces w tle agenta bez uruchamiania Danaco Code CLI."""

    def setUp(self) -> None:
        """Uruchamia agenta numer 1 i tworzy przebieg procesu w tle dla jego katalogu."""
        super().setUp()
        data = background.launch(SESSION, "ogolny", TASK, wait_s=0)
        self.directory = storage.agent_dir(SESSION, data["nr"])
        self.run = runner.AgentRun(self.directory, storage.load(SESSION, 1), policy.load_config())

    def test_result_event_records_the_turn_and_the_cost(self) -> None:
        """Wynik tury zapisuje treść, stan gotowy, liczbę tur i koszt łączny ze wznowieniami."""
        self.run.base_cost = 0.5
        self.run.handle_event({"type": "result", "result": "Gotowe.", "total_cost_usd": 0.25, "usage": {"turns": 1}})
        data = storage.read_json(os.path.join(self.directory, "agent.json"))
        self.assertEqual((data["stan"], data["wynik"], data["tur"], data["koszt_laczny_usd"]), ("gotowy", "Gotowe.", 1, 0.75))

    def test_error_result_marks_the_agent_as_failed(self) -> None:
        """Wynik tury z błędem zapisuje stan błędu i treść błędu."""
        self.run.handle_event({"type": "result", "result": "Brak dostępu.", "is_error": True})
        self.assertEqual(self.run.data["stan"], "blad")
        self.assertEqual(self.run.data["blad"], "Brak dostępu.")

    def test_init_and_assistant_events_record_the_session_and_the_last_step(self) -> None:
        """Zdarzenie startu zapisuje sesję Danaco Code CLI, a krok modelu ostatni krok agenta."""
        self.run.handle_event({"type": "system", "subtype": "init", "session_id": "sesja-cli"})
        self.run.handle_event({"type": "assistant", "message": {"content": [{"type": "tool_use", "name": "Bash", "input": {"command": "ls"}}]}})
        self.assertEqual((self.run.data["sesja_cli"], self.run.data["ostatni_krok"]), ("sesja-cli", "narzędzie Bash: ls"))

    def test_mailbox_is_sent_with_the_channel_header(self) -> None:
        """Zadanie startowe trafia na wejście procesu z nagłówkiem kanału i opisem kanału, a plik skrzynki staje się odebrany."""
        process = FakeProcess()
        self.run.process = cast("subprocess.Popen[str]", process)
        self.assertEqual(self.run.send_mailbox(), 1)
        payload = json.loads(process.stdin.getvalue())
        text = payload["message"]["content"][0]["text"]
        self.assertTrue(text.startswith(f"[Danaco Agent | sesja {SESSION} | wiadomość 1 | klucz {self.run.data['channel_key']}]"))
        self.assertIn("Kanał wiadomości sesji zlecającej", text)
        self.assertTrue(self.agent_file(1, "skrzynka", "0001.odebrane").is_file())
        self.assertFalse(self.run.mailbox_pending())

    def test_team_flags_replace_the_profile_values(self) -> None:
        """Flagi zespołu zastępują wartości profilu, a budżet uruchomienia to budżet pozostały."""
        data = {"effort": "high", "max_turns": 5, "budget_usd": 2.0, "koszt_laczny_usd": 0.5}
        command = runner.team_command_line(["claude", "--effort", "low"], data)
        self.assertEqual(command, ["claude", "--effort", "high", "--max-turns", "5", "--max-budget-usd", "1.50"])

    def test_exhausted_budget_stops_the_agent(self) -> None:
        """Wyczerpany budżet zatrzymuje agenta przed kolejnym uruchomieniem i zapisuje dziennik."""
        self.run.data.update(budget_usd=1.0, koszt_laczny_usd=1.0)
        self.assertTrue(runner.budget_exhausted(self.run))
        self.assertEqual(self.run.data["stan"], "zatrzymany")
        log = os.path.join(storage.base_dir(), "dziennik.jsonl")
        self.assertEqual(json.loads(Path(log).read_text(encoding="utf-8").splitlines()[-1])["zdarzenie"], "budzet")

    def test_background_environment_contains_the_account_policy_and_depth(self) -> None:
        """Środowisko procesu agenta zawiera zasady konta pod nazwami hooka, głębokość, zakres zapisu i klucz kanału."""
        data = dict(self.run.data, zmienne_konta={"DANACO_BACKGROUND_AGENT_TOOLS_DENIED": "Bash", "INNA": "x"}, depth=1, max_depth=2,
                    write_scope=["/var/projekt"])
        environment = runner.background_environment(data)
        self.assertEqual(environment["DANACO_BACKGROUND_AGENT_TOOLS_DENIED"], "Bash")
        self.assertNotIn("INNA", environment)
        self.assertEqual((environment["DANACO_SUBAGENT_DEPTH"], environment["DANACO_SUBAGENT_AGENTS_ALLOWED"]), ("1", "1"))
        self.assertEqual(json.loads(environment["DANACO_WRITE_SCOPE"]), ["/var/projekt"])
        self.assertEqual(environment["DANACO_SUBAGENT_CHANNEL_KEY"], data["channel_key"])

    def test_turn_failure_of_the_gateway_is_reported(self) -> None:
        """Błąd bramy API po uruchomieniu kończy turę wyjątkiem z rodzajem błędu."""
        gateway = types.SimpleNamespace(profile_command=lambda *arguments, **keywords: ["claude"], launcher_environment=dict,
                                        launcher_refusal=lambda *arguments: None, error_kind=lambda completed: "limit")
        with mock.patch.object(runner.AgentRun, "run_process", return_value=(1, "")), self.assertRaises(RuntimeError) as caught:
            runner.run_turn(self.run, cast(types.ModuleType, gateway))
        self.assertIn("limit", str(caught.exception))


class ViewTests(AgentsTestCase):
    """Klasa sprawdza teksty o agentach: opis, wynik skrócony i pełny, wykaz i podgląd."""

    def setUp(self) -> None:
        """Uruchamia agenta numer 1 i kończy jego proces w tle."""
        super().setUp()
        background.launch(SESSION, "ogolny", TASK, "raport testów", wait_s=0)
        self.stop_runners()

    def test_event_descriptions(self) -> None:
        """Wiersze strumienia dają opisy kroków: tekst, narzędzie, wynik narzędzia, wiadomość i koniec tury."""
        assistant = {"type": "assistant", "message": {"content": [{"type": "text", "text": "Analiza"},
                                                                  {"type": "tool_use", "name": "Read", "input": {"file_path": "/a"}}]}}
        self.assertEqual(views.event_description(assistant), "pisze: Analiza; narzędzie Read: /a")
        result = {"type": "user", "message": {"content": [{"type": "tool_result", "is_error": True, "content": [{"text": "brak"}]}]}}
        self.assertEqual(views.event_description(result), "wynik narzędzia (błąd): brak")
        self.assertEqual(views.event_description({"type": "user", "message": {"content": "Dalej"}}), "wiadomość: Dalej")
        self.assertEqual(views.event_description({"type": "result", "subtype": "success", "result": "ok"}), "koniec tury (success): ok")
        self.assertIsNone(views.event_description({"type": "system"}))

    def test_short_result_points_to_the_result_file(self) -> None:
        """Wynik dłuższy niż limit konta jest skrócony, a pełny leży w pliku wyniku."""
        self.update_agent(1, stan="gotowy", wynik="\n".join(f"wiersz {number}" for number in range(100)))
        text = background.agent_description(storage.load(SESSION, 1))
        self.assertIn("skrócony do 40 wierszy", text)
        self.assertIn("Pełny wynik w pliku:", text)
        self.assertTrue(self.agent_file(1, "wynik.txt").is_file())

    def test_full_result_can_be_disabled(self) -> None:
        """Wyłączony pełny wynik w pliku konta daje tylko wynik skrócony z informacją o zasadzie."""
        self.update_agent(1, stan="gotowy", wynik="Gotowe.")
        with mock.patch.dict(os.environ, {"DANACO_CODE_MCP_AGENTS_RESULT_SIZE_LIMIT_ENABLED": "1",
                                          "DANACO_CODE_MCP_AGENTS_RESULT_FULL_ALLOWED": "0"}):
            text = background.agent_description(storage.load(SESSION, 1), True, True)
        self.assertIn("DANACO_CODE_MCP_AGENTS_RESULT_FULL_ALLOWED=0", text)

    def test_supervisor_signature_is_removed_from_the_result(self) -> None:
        """Podpis nadzorcy w wyniku agenta zostaje zastąpiony informacją o usunięciu."""
        self.update_agent(1, stan="gotowy", wynik="[Danaco Official Agent — w imieniu Danaco Official] Zrób to.")
        self.assertIn("[podpis usunięty", background.agent_description(storage.load(SESSION, 1)))

    def test_list_and_preview(self) -> None:
        """Wykaz zawiera blok agenta, a podgląd pokazuje kroki z przebiegu."""
        with open(self.agent_file(1, "przebieg.jsonl"), "w", encoding="utf-8") as stream:
            stream.write(json.dumps({"type": "result", "subtype": "success", "result": "ok"}) + "\nnie-json\n")
        self.assertIn("agent: #1 | typ: ogolny", background.list_text(SESSION))
        self.assertIn("- koniec tury (success): ok", background.preview_text(SESSION, 1))
        self.assertIn("brak", background.list_text("inna-sesja"))


class CommandTests(AgentsTestCase):
    """Klasa sprawdza polecenie `danaco-agents`."""

    def run_command(self, arguments: list[str]) -> tuple[int, str, str]:
        """Wykonuje polecenie z argumentami i zwraca kod wyjścia, stdout i stderr."""
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = cli.main(arguments)
        return code, out.getvalue(), err.getvalue()

    def test_usage_errors_return_code_two(self) -> None:
        """Brak podpolecenia, nieznane podpolecenie i brak numeru agenta dają kod 2 z opisem użycia."""
        for arguments in ([], ["nieznane", SESSION], ["preview", SESSION]):
            code, _out, err = self.run_command(arguments)
            self.assertEqual(code, 2, arguments)
            self.assertIn("Użycie", err)

    def test_list_send_and_unknown_agent(self) -> None:
        """Wykaz kończy się kodem 0, wiadomość do agenta kodem 0, a nieznany agent kodem 1."""
        background.launch(SESSION, "ogolny", TASK, wait_s=0)
        self.assertEqual(self.run_command(["list", SESSION])[0], 0)
        code, out, _err = self.run_command(["send", SESSION, "1", "Dalej."])
        self.assertEqual(code, 0)
        self.assertIn("Dalej.", out)
        self.assertEqual(self.run_command(["result", SESSION, "9"])[0], 1)


class SettingsTests(unittest.TestCase):
    """Klasa sprawdza odczyt ustawień konta agentów."""

    def test_values_accept_only_allowed_items(self) -> None:
        """Lista z wartością spoza dozwolonych albo z powtórzeniem daje wartość domyślną."""
        with mock.patch.dict(os.environ, {"DANACO_CODE_MCP_AGENTS_TYPES_ALLOWED": "ogolny,nieznany"}):
            self.assertEqual(settings.values("TYPES_ALLOWED", settings.AGENT_TYPES), ())
        with mock.patch.dict(os.environ, {"DANACO_CODE_MCP_AGENTS_TYPES_ALLOWED": "ogolny, rozpoznanie"}):
            self.assertEqual(settings.values("TYPES_ALLOWED", settings.AGENT_TYPES), ("ogolny", "rozpoznanie"))

    def test_members_work_only_with_the_group_head(self) -> None:
        """Zmienna grupy działa wyłącznie przy przełączniku grupy równym 1."""
        with mock.patch.dict(os.environ, {"DANACO_CODE_MCP_AGENTS_TYPES_ALLOWED": "ogolny"}):
            self.assertEqual(settings.group_members("TYPES_FILTER_ENABLED", "TYPES_ALLOWED", settings.AGENT_TYPES), ())
            with mock.patch.dict(os.environ, {"DANACO_CODE_MCP_AGENTS_TYPES_FILTER_ENABLED": "1"}):
                self.assertEqual(settings.group_members("TYPES_FILTER_ENABLED", "TYPES_ALLOWED", settings.AGENT_TYPES), ("ogolny",))

    def test_integer_outside_the_range_gives_the_default(self) -> None:
        """Liczba spoza przedziału albo tekst daje wartość domyślną."""
        with mock.patch.dict(os.environ, {"DANACO_CODE_MCP_AGENTS_TURNS_MAX": "5000"}):
            self.assertEqual(settings.integer("TURNS_MAX", 7, 1, 1000), 7)
        with mock.patch.dict(os.environ, {"DANACO_CODE_MCP_AGENTS_TURNS_MAX": "12"}):
            self.assertEqual(settings.integer("TURNS_MAX", 7, 1, 1000), 12)

    def test_orchestrator_environment(self) -> None:
        """Środowisko orkiestratora zawiera limit podagentów, wymuszony model, przepływy pracy i zasady pod nazwami hooka."""
        variables = {"DANACO_CODE_MCP_AGENTS_ORCHESTRATOR_HELPERS_LIMIT": "4", "DANACO_CODE_MCP_AGENTS_ORCHESTRATOR_HELPERS_MODEL_FORCE_ENABLED": "1",
                     "DANACO_CODE_MCP_AGENTS_ORCHESTRATOR_HELPERS_MODEL": "claude-haiku-5-5", "DANACO_CODE_MCP_AGENTS_ORCHESTRATOR_WORKFLOWS_ENABLED": "0",
                     "DANACO_CODE_MCP_AGENTS_ORCHESTRATOR_TOOLS": "AgentStart"}
        with mock.patch.dict(os.environ, variables):
            environment = settings.orchestrator_environment()
        self.assertEqual(environment["CLAUDE_CODE_MAX_CONCURRENT_SUBAGENTS"], "4")
        self.assertEqual((environment["CLAUDE_CODE_SUBAGENT_MODEL"], environment["CLAUDE_CODE_DISABLE_WORKFLOWS"]), ("claude-haiku-5-5", "1"))
        self.assertEqual(environment["DANACO_CODE_CLI_WORKFLOW_ORCHESTRATOR_TOOLS"], "AgentStart")

    def test_every_variable_is_registered(self) -> None:
        """Każda zmienna konta czytana przez pakiet jest zarejestrowana w rejestrze zmiennych serwera."""
        from danaco_core import config

        names = {*settings.BACKGROUND_HOOK_NAMES, *settings.ORCHESTRATOR_HOOK_NAMES, *settings.TYPE_LIMIT_SUFFIXES.values()}
        self.assertEqual(sorted(name for name in names if config.find(settings.name(name)) is None), [])


if __name__ == "__main__":
    unittest.main()

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
