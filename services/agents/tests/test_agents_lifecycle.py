# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/agents/tests/test_agents_lifecycle.py
# Responsibility:   Tests the life cycle of a background agent: start, refusals of account rules, message, resume, stop, result, requests and notifications for the main agent.
# Dependencies:     danaco_agents, agents_support
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Cykl życia agenta w tle: start, odmowy zasad konta, wiadomość, wznowienie, zatrzymanie, wynik, prośba agenta i powiadomienia agenta
głównego. Proces w tle zastępuje krótkotrwały proces Pythona; Danaco Code CLI nie jest uruchamiany."""
from __future__ import annotations

import contextlib
import json
import os
import time
import unittest
from unittest import mock

from agents_support import SESSION, TASK, AgentsTestCase

from danaco_agents import background, events, processes, registry, storage


class LaunchTests(AgentsTestCase):
    """Klasa sprawdza uruchomienie agenta i zasady konta."""

    def test_launch_writes_state_mailbox_and_registry_entry(self) -> None:
        """Start zapisuje `agent.json`, zadanie startowe w skrzynce i wpis rejestru z pid procesu w tle."""
        data = background.launch(SESSION, "ogolny", TASK, "raport testów", wait_s=0)
        self.assertEqual((data["nr"], data["typ"], data["model"]), (1, "ogolny", "claude-sonnet-5-5"))
        self.assertEqual(data["miejsce"], "konto-testowe/subagent-ogolny")
        self.assertEqual(data["blokady"], "praca")
        first = json.loads(self.agent_file(1, "skrzynka", "0001.json").read_text(encoding="utf-8"))
        self.assertEqual((first["od"], first["tekst"]), ("agent główny", TASK))
        entries = registry.read_entries()
        self.assertEqual([entry["number"] for entry in entries], [1])
        self.assertEqual(data["pid_runnera"], self.runners[0].pid)

    def test_launch_is_refused_without_the_launch_switch(self) -> None:
        """Brak `DANACO_CODE_MCP_AGENTS_LAUNCH_ENABLED=1` daje odmowę z nową nazwą zmiennej."""
        with (mock.patch.dict(os.environ, {"DANACO_CODE_MCP_AGENTS_LAUNCH_ENABLED": "0"}),
              self.assertRaises(storage.AgentError) as caught):
            background.launch(SESSION, "ogolny", TASK, wait_s=0)
        self.assertIn("DANACO_CODE_MCP_AGENTS_LAUNCH_ENABLED", str(caught.exception))

    def test_former_variable_names_have_no_effect(self) -> None:
        """Dawne nazwy zmiennych konta nie włączają uruchamiania agentów."""
        with (mock.patch.dict(os.environ, {"DANACO_CODE_MCP_AGENTS_LAUNCH_ENABLED": "",
                                           "DANACO_CODE_CLI_BACKGROUND_AGENTS_LAUNCH_ENABLED": "1"}),
              self.assertRaises(storage.AgentError)):
            background.launch(SESSION, "ogolny", TASK, wait_s=0)
        self.assertEqual(storage.numbers(SESSION), [])

    def test_type_filter_refuses_a_type_outside_the_list(self) -> None:
        """Filtr rodzajów konta odrzuca rodzaj spoza listy dozwolonych."""
        with (mock.patch.dict(os.environ, {"DANACO_CODE_MCP_AGENTS_TYPES_FILTER_ENABLED": "1",
                                           "DANACO_CODE_MCP_AGENTS_TYPES_ALLOWED": "rozpoznanie"}),
              self.assertRaises(storage.AgentError) as caught):
            background.launch(SESSION, "ogolny", TASK, wait_s=0)
        self.assertIn("DANACO_CODE_MCP_AGENTS_TYPES_ALLOWED", str(caught.exception))

    def test_task_size_limit_refuses_a_short_task(self) -> None:
        """Limit długości zadania konta odrzuca zadanie krótsze niż najmniejsza liczba znaków."""
        with (mock.patch.dict(os.environ, {"DANACO_CODE_MCP_AGENTS_TASK_SIZE_LIMIT_ENABLED": "1",
                                           "DANACO_CODE_MCP_AGENTS_TASK_MIN_CHARS": "500"}),
              self.assertRaises(storage.AgentError) as caught):
            background.launch(SESSION, "ogolny", TASK, wait_s=0)
        self.assertIn("TASK_MIN_CHARS", str(caught.exception))

    def test_overlapping_write_scope_is_refused(self) -> None:
        """Zakres zapisu nakładający się na zakres pracującego agenta sesji daje odmowę."""
        scope = os.path.join(self.scratch.name, "projekt")
        os.makedirs(scope)
        background.launch(SESSION, "ogolny", TASK, workdir=self.scratch.name, write_scope=[scope], wait_s=0)
        with self.assertRaises(storage.AgentError) as caught:
            background.launch(SESSION, "ogolny", TASK, workdir=self.scratch.name, write_scope=[os.path.join(scope, "src")], wait_s=0)
        self.assertIn("nakłada się", str(caught.exception))

    def test_unknown_model_is_refused(self) -> None:
        """Model spoza listy konta daje odmowę z listą modeli."""
        with self.assertRaises(storage.AgentError) as caught:
            background.launch(SESSION, "ogolny", TASK, model="model-nieznany", wait_s=0)
        self.assertIn("claude-opus-5-5", str(caught.exception))

    def test_account_policy_is_passed_to_the_agent_process(self) -> None:
        """Zasady procesu agenta trafiają do `agent.json` pod nazwami czytanymi przez hook w procesie agenta."""
        with mock.patch.dict(os.environ, {"DANACO_CODE_MCP_AGENTS_BACKGROUND_TOOLS_DENIED": "Bash"}):
            data = background.launch(SESSION, "ogolny", TASK, wait_s=0)
        self.assertEqual(data["zmienne_konta"], {"DANACO_BACKGROUND_AGENT_TOOLS_DENIED": "Bash"})


class MessageTests(AgentsTestCase):
    """Klasa sprawdza wiadomości, wznowienie, zatrzymanie i wynik agenta."""

    def setUp(self) -> None:
        """Uruchamia agenta numer 1 sesji testowej."""
        super().setUp()
        background.launch(SESSION, "ogolny", TASK, wait_s=0)

    def test_message_to_a_running_agent_waits_in_the_mailbox(self) -> None:
        """Wiadomość do pracującego agenta trafia do skrzynki bez wznowienia."""
        data = background.send(SESSION, 1, "Zastosuj wariant B.", background.MAIN_AGENT)
        self.assertFalse(data["_wznowiony"])
        self.assertTrue(self.agent_file(1, "skrzynka", "0002.json").is_file())
        self.assertTrue(background.has_pending_message(SESSION, 1))

    def test_message_to_a_finished_agent_resumes_it(self) -> None:
        """Wiadomość do zakończonego agenta uruchamia nowy proces w tle i zwiększa licznik wznowień."""
        self.stop_runners()
        self.update_agent(1, stan="gotowy", sesja_zalozona=True)
        data = background.send(SESSION, 1, "Kolejny etap.", background.MAIN_AGENT)
        self.assertTrue(data["_wznowiony"])
        self.assertEqual((data["wznowien"], len(self.runners)), (1, 2))

    def test_resume_limit_of_the_account_refuses_a_message(self) -> None:
        """Limit wznowień konta odrzuca wiadomość, która wznowiłaby agenta ponad limit."""
        self.stop_runners()
        self.update_agent(1, stan="gotowy", sesja_zalozona=True, wznowien=1)
        with (mock.patch.dict(os.environ, {"DANACO_CODE_MCP_AGENTS_RESUME_LIMIT_ENABLED": "1", "DANACO_CODE_MCP_AGENTS_RESUME_MAX": "1"}),
              self.assertRaises(storage.AgentError) as caught):
            background.send(SESSION, 1, "Kolejny etap.", background.MAIN_AGENT)
        self.assertIn("RESUME_MAX", str(caught.exception))

    def test_empty_message_is_refused(self) -> None:
        """Pusta wiadomość daje odmowę."""
        with self.assertRaises(storage.AgentError):
            background.send(SESSION, 1, "  ")

    def test_stop_writes_the_marker_and_terminates_after_grace(self) -> None:
        """Zatrzymanie zapisuje znacznik, a po czasie łaski proces w tle dostaje SIGTERM."""
        background.stop(SESSION, 1)
        self.assertTrue(self.agent_file(1, "zatrzymaj").is_file())
        deadline = time.time() + 5
        while self.runners[0].poll() is None and time.time() < deadline:
            time.sleep(0.05)
        self.assertIsNotNone(self.runners[0].poll())

    def test_stop_of_a_finished_agent_returns_its_state(self) -> None:
        """Zatrzymanie zakończonego agenta zwraca stan bez znacznika zatrzymania."""
        self.stop_runners()
        self.update_agent(1, stan="gotowy")
        self.assertEqual(background.stop(SESSION, 1)["stan"], "gotowy")
        self.assertFalse(self.agent_file(1, "zatrzymaj").exists())

    def test_dead_runner_marks_the_agent_as_failed(self) -> None:
        """Proces w tle, który zginął bez zapisu stanu, oznacza agenta stanem błędu."""
        self.stop_runners()
        data = background.result(SESSION, 1, 0)
        self.assertEqual(data["stan"], "blad")
        self.assertIn("bez zapisu stanu", data["blad"])

    def test_unknown_agent_is_reported(self) -> None:
        """Nieznany numer agenta daje błąd z odesłaniem do wykazu."""
        with self.assertRaises(storage.AgentError) as caught:
            background.load(SESSION, 7)
        self.assertIn("#7", str(caught.exception))


class EventTests(AgentsTestCase):
    """Klasa sprawdza prośby agenta i powiadomienia agenta głównego."""

    def setUp(self) -> None:
        """Uruchamia agenta numer 1, kończy jego proces w tle i oznacza zadanie startowe jako odebrane."""
        super().setUp()
        background.launch(SESSION, "ogolny", TASK, "raport testów", wait_s=0)
        self.stop_runners()
        first = self.agent_file(1, "skrzynka", "0001.json")
        first.rename(first.with_suffix(".odebrane"))

    def agent_environment(self, **extra: str) -> contextlib.AbstractContextManager[object]:
        """Zwraca podmianę środowiska procesu agenta numer 1 sesji testowej."""
        return mock.patch.dict(os.environ, {"DANACO_SUBAGENT": "1", "DANACO_PARENT_SESSION": SESSION, "DANACO_SUBAGENT_NUMBER": "1", **extra})

    def test_request_is_delivered_once(self) -> None:
        """Prośba agenta trafia do powiadomienia agenta głównego dokładnie raz."""
        with self.agent_environment():
            confirmation = background.report("Który wariant wybrać?")
        self.assertIn("Zgłoszenie #1", confirmation)
        first = background.notifications(SESSION)
        self.assertIn("potrzebuje decyzji: Który wariant wybrać?", first)
        self.assertIn("AgentSend nr 1", first)
        self.assertEqual(background.notifications(SESSION), "")

    def test_requests_can_be_disabled_in_the_agent_process(self) -> None:
        """Zasada przekazana procesowi agenta wyłącza prośby."""
        with self.agent_environment(DANACO_CODE_CLI_BACKGROUND_AGENT_REQUESTS_ENABLED="0"), self.assertRaises(storage.AgentError):
            background.report("Który wariant wybrać?")

    def test_request_outside_an_agent_process_is_refused(self) -> None:
        """Prośba spoza procesu agenta w tle daje odmowę."""
        with self.assertRaises(storage.AgentError):
            background.report("Który wariant wybrać?", SESSION, 1)

    def test_end_of_turn_is_notified_once_with_the_first_sentence(self) -> None:
        """Koniec tury trafia do powiadomienia raz, z pierwszym zdaniem wyniku i odesłaniem do AgentResult."""
        self.update_agent(1, stan="gotowy", wynik="## Gotowe. Szczegóły w raporcie.\nDalsza treść.")
        text = background.notifications(SESSION)
        self.assertIn("zakończył: Gotowe.", text)
        self.assertIn("AgentResult nr 1", text)
        self.assertEqual(background.notifications(SESSION), "")

    def test_notifications_can_be_disabled(self) -> None:
        """Wyłączone powiadomienia w pliku konta dają pusty tekst."""
        self.update_agent(1, stan="gotowy", wynik="Gotowe.")
        with mock.patch.dict(os.environ, {"DANACO_CODE_MCP_AGENTS_NOTIFICATIONS_ENABLED": "0"}):
            self.assertEqual(background.notifications(SESSION), "")

    def test_watch_returns_a_wakeup_line(self) -> None:
        """Czuwanie zwraca jednowierszowy komunikat wybudzenia po końcu tury agenta."""
        self.update_agent(1, stan="gotowy", wynik="Gotowe.")
        text = background.watch(SESSION, limit_s=2, period_s=0.05, collect_s=0, interval_s=0)
        self.assertTrue(text.startswith("[danaco-agent] #1 raport testów zakończył"))
        self.assertIn("AgentResult 1", text)

    def test_watch_without_agents_returns_nothing(self) -> None:
        """Czuwanie sesji bez agentów kończy się od razu bez komunikatu."""
        self.assertEqual(background.watch("inna-sesja", limit_s=1, period_s=0.05), "")

    def test_first_sentence_skips_markdown_markers(self) -> None:
        """Pierwsze zdanie pomija znaczniki Markdown i obcina tekst do limitu."""
        self.assertEqual(events.first_sentence("\n# **Wynik gotowy. Reszta.", 50), "Wynik gotowy.")
        self.assertEqual(len(events.first_sentence("x" * 100, 10)), 10)


class LimitTests(AgentsTestCase):
    """Klasa sprawdza pułap łączny agentów serwera."""

    def test_total_limit_refuses_a_start(self) -> None:
        """Pułap łączny agentów serwera daje odmowę przed uruchomieniem procesu w tle."""
        with mock.patch.object(registry, "TOTAL_LIMIT", 0), self.assertRaises(storage.AgentError) as caught:
            background.launch(SESSION, "ogolny", TASK, wait_s=0)
        self.assertIn("pułap łączny", str(caught.exception))
        self.assertEqual(self.runners, [])

    def test_total_limit_error_names_the_tools(self) -> None:
        """Odmowa pułapu łącznego odsyła do AgentResult i AgentStop."""
        text = str(processes.total_limit_error(registry.TotalLimitReachedError(5, 5)))
        self.assertIn("AgentResult", text)
        self.assertIn("AgentStop", text)


if __name__ == "__main__":
    unittest.main()

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
