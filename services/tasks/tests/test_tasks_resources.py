# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/tasks/tests/test_tasks_resources.py
# Responsibility:   Zasoby sesji programu Tasks.
# Dependencies:     none
# Author:           Danaco Official
# Version:          1.0.0, 2026-12-05
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Zasoby sesji programu Tasks: `danaco://task/{id}` i `danaco://tasks` (wykaz, odczyt, błędy adresu), powiadomienia `updated` z haków
magazynu zadań (bez obserwatora mtime) oraz liczniki zadań w zasobie `danaco://session/status`."""
from __future__ import annotations

import json
import sys
import time
import unittest
from pathlib import Path

TESTS = Path(__file__).resolve().parent
ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT / "packages" / "core" / "src"), str(ROOT / "services" / "tasks" / "src"), str(Path(__file__).resolve().parent)]

import stdio_support as base  # noqa: E402
from danaco_core import mcp_resources  # noqa: E402

BOARD = "danaco://session/tasks.md"
ALL_TASKS, ONE, TWO = "danaco://tasks", "danaco://task/1", "danaco://task/2"
WINDOW_S = 1.0


def normalized(text: str) -> str:
    """Zwraca tekst bez wiersza etag (`@ …`), wiersza podpisu rdzenia (`Danaco Agent […]`) i białych znaków na końcach wierszy."""
    return "\n".join(line.rstrip() for line in text.splitlines() if not line.startswith(("@ ", "Danaco Agent ["))).strip()


class TasksResourceCase(base.StdioCase):
    def start_tasks(self, **extra: str) -> base.Stdio:
        return self.start(**extra)

    @staticmethod
    def first_text(result: dict) -> str:
        return result["content"][0]["text"]

    @staticmethod
    def create(server: base.Stdio, subject: str) -> dict:
        return server.call("TaskCreate", {"subject": subject, "description": "opis"})

    @staticmethod
    def read(server: base.Stdio, uri: str) -> dict:
        return server.request("resources/read", {"uri": uri})

    def subscribe(self, server: base.Stdio, *uris: str) -> None:
        for uri in uris:
            self.assertEqual(server.request("resources/subscribe", {"uri": uri})["result"], {})


class ListingTests(TasksResourceCase):
    def test_listing_contains_tasks_resources_after_creating_a_task(self):
        """Test 1: po utworzeniu zadania wykaz zawiera `danaco://tasks` i `danaco://task/1` obok zasobów rdzenia; szablon `danaco://task/{id}`."""
        server = self.start_tasks()
        self.create(server, "Pierwsze zadanie")
        listing = {item["uri"]: item for item in server.request("resources/list")["result"]["resources"]}
        self.assertIn(ALL_TASKS, listing)
        self.assertIn(ONE, listing)
        self.assertEqual(listing[ONE]["name"], "1 Pierwsze zadanie")
        self.assertEqual((listing[ONE]["mimeType"], listing[ALL_TASKS]["mimeType"]), ("text/markdown", "text/plain"))
        self.assertIn("danaco://session/status", listing)
        templates = [item["uriTemplate"] for item in server.request("resources/templates/list")["result"]["resourceTemplates"]]
        self.assertIn("danaco://task/{id}", templates)

    def test_listing_has_no_task_entries_without_tasks_and_closed_old_tasks_are_hidden(self):
        server = self.start_tasks()
        self.assertNotIn(ONE, [item["uri"] for item in server.request("resources/list")["result"]["resources"]])
        self.create(server, "Do zamknięcia")
        self.create(server, "Otwarte")
        server.call("TaskUpdate", {"taskId": "1", "status": "completed"})
        uris = [item["uri"] for item in server.request("resources/list")["result"]["resources"]]
        self.assertIn(ONE, uris)  # Zadanie zamknięte przed chwilą mieści się w oknie LIST_DONE_DAYS.
        store = Path(self.tmp) / "tasks" / f"{base.SESSION}.json"
        data = json.loads(store.read_text(encoding="utf-8"))
        data["tasks"]["1"]["closed_at"] = "2020-01-01T00:00:00Z"
        store.write_text(json.dumps(data), encoding="utf-8")
        uris = [item["uri"] for item in server.request("resources/list")["result"]["resources"]]
        self.assertNotIn(ONE, uris)
        self.assertIn(TWO, uris)

    def test_disabled_area_hides_task_resources(self):
        server = self.start(DANACO_CODE_MCP_TASKS_ENABLED="0")
        uris = [item["uri"] for item in server.request("resources/list")["result"]["resources"]]
        self.assertNotIn(ALL_TASKS, uris)


class ReadTests(TasksResourceCase):
    def test_read_matches_tool_text(self):
        """Test 2: `danaco://task/1` to tekst `TaskGet {taskId: "1"}`, `danaco://tasks` to tekst `TaskList {}`."""
        server = self.start_tasks()
        self.create(server, "Pierwsze zadanie")
        self.create(server, "Drugie zadanie")
        server.call("TaskUpdate", {"taskId": "1", "status": "in_progress", "comment": "start"})
        card = self.read(server, ONE)["result"]["contents"][0]
        self.assertEqual((card["uri"], card["mimeType"]), (ONE, "text/markdown"))
        self.assertEqual(normalized(card["text"]), normalized(self.first_text(server.call("TaskGet", {"taskId": "1"}))))
        self.assertIn("Pierwsze zadanie", card["text"])
        board = self.read(server, ALL_TASKS)["result"]["contents"][0]
        self.assertEqual(board["mimeType"], "text/plain")
        self.assertEqual(normalized(board["text"]), normalized(self.first_text(server.call("TaskList", {}))))
        self.assertIn("Drugie zadanie", board["text"])

    def test_read_of_empty_list_matches_tool_text(self):
        server = self.start_tasks()
        text = self.read(server, ALL_TASKS)["result"]["contents"][0]["text"]
        self.assertEqual(normalized(text), normalized(self.first_text(server.call("TaskList", {}))))

    def test_invalid_and_missing_ids(self):
        """Test 5: `danaco://task/abc` to -32602, `danaco://task/999` to not_found (-32002); numer dłuższy niż 9 cyfr też jest nieprawidłowy."""
        server = self.start_tasks()
        self.create(server, "Jedyne zadanie")
        invalid = self.read(server, "danaco://task/abc")["error"]
        self.assertEqual(invalid["code"], -32602)
        self.assertTrue(invalid["message"].startswith("ERR invalid_argument"))
        self.assertEqual(self.read(server, "danaco://task/1234567890")["error"]["code"], -32602)
        missing = self.read(server, "danaco://task/999")["error"]
        self.assertEqual(missing["code"], -32002)
        self.assertTrue(missing["message"].startswith("ERR not_found"))
        self.assertIn("result", self.read(server, ONE))

    def test_status_resource_counts_tasks_through_the_reader_declared_by_the_program(self):
        """Zasób `danaco://session/status` to render Markdown pulpitu, a liczniki zadań pochodzą z `read_state` programu Tasks."""
        server = self.start_tasks()
        self.create(server, "Zadanie do pulpitu")
        content = self.read(server, "danaco://session/status")["result"]["contents"][0]
        self.assertEqual(content["mimeType"], "text/markdown")
        self.assertTrue(content["text"].startswith("### Zadania"), content["text"])
        self.assertIn("otwarte: 1", content["text"])


class NotificationTests(TasksResourceCase):
    def test_update_notifies_from_store_hook_within_one_second(self):
        """Test sprawdza, że po `TaskUpdate` serwer zgłasza `updated` dla `tasks.md`, `danaco://task/1` i `danaco://tasks` w ciągu 1 s, a nie dla `danaco://task/2`."""
        server = self.start_tasks()
        self.create(server, "Pierwsze")
        self.create(server, "Drugie")
        self.subscribe(server, BOARD, ONE, ALL_TASKS, TWO)
        before = {uri: len(server.updates(uri)) for uri in (BOARD, ONE, ALL_TASKS, TWO)}
        time.sleep(0.6)  # Okno 500 ms po zdarzeniach tworzenia (nie dotyczy świeżych subskrypcji, ale odcina zaległe zegary).
        started = time.monotonic()
        server.call("TaskUpdate", {"taskId": "1", "status": "in_progress"})
        for uri in (BOARD, ONE, ALL_TASKS):
            with self.subTest(uri=uri):
                self.assertTrue(server.wait_update(uri, WINDOW_S, before[uri]), uri)
        self.assertLess(time.monotonic() - started, WINDOW_S + 0.5)
        time.sleep(0.3)
        self.assertEqual(len(server.updates(TWO)), before[TWO])

    def test_hook_beats_observer_with_single_notification_per_change(self):
        """Hak magazynu ustawia stan znany obserwatorowi: po upływie okresu obserwatora `tasks.md` nie dostaje drugiego `updated`."""
        server = self.start_tasks()
        self.create(server, "Pierwsze")
        self.subscribe(server, BOARD)
        server.call("TaskUpdate", {"taskId": "1", "priority": "high"})
        self.assertTrue(server.wait_update(BOARD, WINDOW_S))
        time.sleep(mcp_resources.OBSERVE_INTERVAL_S + 0.8)
        self.assertEqual(len(server.updates(BOARD)), 1)

    def test_create_and_delete_notify_the_changed_task(self):
        server = self.start_tasks()
        self.subscribe(server, ONE, ALL_TASKS)
        self.create(server, "Nowe")
        self.assertTrue(server.wait_update(ONE, WINDOW_S))
        self.assertTrue(server.wait_update(ALL_TASKS, WINDOW_S))
        time.sleep(0.6)
        after = len(server.updates(ONE))
        server.call("TaskUpdate", {"taskId": "1", "status": "deleted"})
        self.assertTrue(server.wait_update(ONE, WINDOW_S, after))
        self.assertEqual(self.read(server, ONE)["error"]["code"], -32002)

    def test_unsubscribed_resources_are_not_notified(self):
        server = self.start_tasks()
        self.create(server, "Pierwsze")
        self.assertEqual(server.updates(), [])

    def test_board_not_notified_without_board_sync(self):
        server = self.start_tasks(DANACO_CODE_MCP_TASKS_BOARD_SYNC="0")
        self.create(server, "Pierwsze")
        self.subscribe(server, BOARD, ALL_TASKS)
        server.call("TaskUpdate", {"taskId": "1", "priority": "high"})
        self.assertTrue(server.wait_update(ALL_TASKS, WINDOW_S))
        self.assertEqual(server.updates(BOARD), [])

    def test_notifications_disabled_with_resources_off(self):
        server = self.start_tasks(DANACO_CODE_MCP_CORE_RESOURCES="0")
        self.assertNotIn("resources", server.init["result"]["capabilities"])
        self.create(server, "Pierwsze")
        self.assertEqual(server.updates(), [])


class StoreHookTests(unittest.TestCase):
    def test_on_saved_receives_changed_and_deleted_ids_and_its_failure_is_ignored(self):
        import tempfile

        from danaco_tasks import store as ts
        calls: list[list[str]] = []
        with tempfile.TemporaryDirectory(prefix="tasks-hook-") as tmp:
            store = ts.TaskStore(str(Path(tmp) / "s.json"), on_saved=calls.append)
            store.create([{"subject": "a"}, {"subject": "b"}])
            self.assertEqual(calls[-1], ["1", "2"])
            store.update(["1"], {"priority": "high"})
            self.assertEqual(calls[-1], ["1"])
            store.update(["2"], {"status": "deleted"})
            self.assertEqual(calls[-1], ["2"])
            count = len(calls)
            store.update(["1"], {"priority": "high"})  # Bez zmiany nie ma zapisu ani haka.
            self.assertEqual(len(calls), count)

            def failing(_ids: list[str]) -> None:
                raise RuntimeError("hak")
            broken = ts.TaskStore(str(Path(tmp) / "s.json"), on_saved=failing)
            self.assertEqual(broken.update(["1"], {"priority": "low"})["updated"][0]["id"], "1")


if __name__ == "__main__":
    unittest.main()

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
