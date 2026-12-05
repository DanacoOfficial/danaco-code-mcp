# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/tasks/tests/test_tasks_update_progress.py
# Responsibility:   Pole `progress` narzędzia `TaskUpdate`.
# Dependencies:     none
# Author:           Danaco Official
# Version:          1.0.0, 2026-12-05
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Pole `progress` narzędzia `TaskUpdate`: zapis, wiele zadań, niezależność od statusu, `expect_rev`, tekst bez pola oraz odnośniki."""
from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

TESTS = Path(__file__).resolve().parent
ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT / "packages" / "core" / "src"), str(ROOT / "services" / "tasks" / "src"), str(Path(__file__).resolve().parent)]

import stdio_support as base  # noqa: E402
import test_tasks_resources as resources  # noqa: E402

ONE, TWO, BOARD = "danaco://task/1", "danaco://task/2", "danaco://session/tasks.md"


class UpdateProgressCase(resources.TasksResourceCase):
    def store(self) -> dict:
        return json.loads((Path(self.tmp) / "tasks" / f"{base.SESSION}.json").read_text(encoding="utf-8"))["tasks"]

    def started(self, count: int = 2) -> base.Stdio:
        server = self.start_tasks()
        for index in range(count):
            self.create(server, f"Zadanie {index + 1}")
        return server

    @staticmethod
    def links(result: dict) -> list[str]:
        return [block["uri"] for block in result["content"] if block["type"] == "resource_link"]


class ProgressUpdateTests(UpdateProgressCase):
    def test_single_task_progress_writes_value_history_and_revision(self):
        """Test 1: `progress: 70` daje `OK 1 r2`, kartę z 70 %, wpis historii `progress` i rewizję większą o 1."""
        server = self.started()
        before = self.store()["1"]["rev"]
        result = server.call("TaskUpdate", {"taskId": "1", "progress": 70})
        self.assertTrue(self.first_text(result).splitlines()[-1].startswith("OK 1"), self.first_text(result))
        task = self.store()["1"]
        self.assertEqual((task["progress"], task["rev"]), (70, before + 1))
        self.assertEqual(task["history"][-1]["changes"], {"progress": [None, 70]})
        card = self.first_text(server.call("TaskGet", {"taskId": "1"}))
        self.assertIn("postęp: 70 % [███████░░░]", card)

    def test_ids_set_the_same_progress_for_all_tasks(self):
        """Test 2: z `ids` ten sam postęp trafia do obu zadań."""
        server = self.started()
        server.call("TaskUpdate", {"taskId": "1", "ids": ["2"], "progress": 50})
        tasks = self.store()
        self.assertEqual((tasks["1"]["progress"], tasks["2"]["progress"]), (50, 50))

    def test_status_and_progress_do_not_affect_each_other(self):
        """Test 3: `status: completed` nie zmienia postępu, a `progress: 100` nie zmienia statusu."""
        server = self.started()
        server.call("TaskUpdate", {"taskId": "1", "progress": 70})
        server.call("TaskUpdate", {"taskId": "1", "status": "completed"})
        self.assertEqual(self.store()["1"]["progress"], 70)
        server.call("TaskUpdate", {"taskId": "2", "progress": 100})
        task = self.store()["2"]
        self.assertEqual((task["status"], task["progress"]), ("pending", 100))

    def test_zero_progress_is_stored_and_invalid_values_are_rejected(self):
        server = self.started(1)
        server.call("TaskUpdate", {"taskId": "1", "progress": 0})
        self.assertEqual(self.store()["1"]["progress"], 0)
        for value in (101, -1, 5.5, True, "x"):  # Napis z samymi cyframi jest przyjmowany jak w rdzeniu (walidator wspólny z TaskCreate).
            with self.subTest(value=value):
                result = server.call("TaskUpdate", {"taskId": "1", "progress": value})
                self.assertTrue(result.get("isError"), value)
                self.assertEqual(self.store()["1"]["progress"], 0)

    def test_expect_rev_mismatch_rejects_the_change_without_links(self):
        """Test 4: niezgodne `expect_rev` odrzuca zmianę, postęp zostaje, a wynik nie niesie bloków `resource_link`."""
        server = self.started(1)
        server.call("TaskUpdate", {"taskId": "1", "progress": 20})
        result = server.call("TaskUpdate", {"taskId": "1", "progress": 90, "expect_rev": 1})
        self.assertTrue(result.get("isError"))
        self.assertIn("stale", self.first_text(result))
        self.assertEqual(self.store()["1"]["progress"], 20)
        self.assertEqual(self.links(result), [])

    def test_missing_task_gives_no_links(self):
        server = self.started(1)
        result = server.call("TaskUpdate", {"taskId": "9", "progress": 10})
        self.assertTrue(result.get("isError"))
        self.assertEqual(self.links(result), [])


class TextAndLinksTests(UpdateProgressCase):
    def test_calls_without_progress_keep_their_text(self):
        """Test 5: wywołania bez `progress` (status, tagi, blokady) dają ten sam tekst co zrzuty (`OK <id> r<rev>`)."""
        server = self.started()
        self.assertEqual(self.first_text(server.call("TaskUpdate", {"taskId": "1", "status": "in_progress"})).splitlines()[-1], "OK 1 r2")
        self.assertEqual(self.first_text(server.call("TaskUpdate", {"taskId": "1", "add_tags": ["wazne"]})).splitlines()[-1], "OK 1 r3")
        self.assertEqual(self.first_text(server.call("TaskUpdate", {"taskId": "2", "addBlockedBy": ["1"]})).splitlines()[-1], "OK 2 r2")
        self.assertNotIn("progress", self.first_text(server.call("TaskUpdate", {"taskId": "1", "status": "completed"})))

    def test_links_point_to_changed_tasks_and_board(self):
        """Test 6: bloki `danaco://task/1`, `danaco://task/2` (ids) i tasks.md; `status: deleted` daje wyłącznie tasks.md."""
        server = self.started()
        result = server.call("TaskUpdate", {"taskId": "1", "progress": 70})
        self.assertEqual(self.links(result), [ONE, BOARD])
        result = server.call("TaskUpdate", {"taskId": "1", "ids": ["2"], "progress": 50})
        self.assertEqual(self.links(result), [ONE, TWO, BOARD])
        result = server.call("TaskUpdate", {"taskId": "2", "status": "deleted"})
        self.assertEqual(self.links(result), [BOARD])

    def test_result_links_can_be_disabled(self):
        server = self.start_tasks(DANACO_CODE_MCP_CORE_RESULT_LINKS="0")
        self.create(server, "Zadanie")
        self.assertEqual(self.links(server.call("TaskUpdate", {"taskId": "1", "progress": 10})), [])


if __name__ == "__main__":
    unittest.main()

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
