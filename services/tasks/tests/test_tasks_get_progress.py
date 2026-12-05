# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/tasks/tests/test_tasks_get_progress.py
# Responsibility:   Karta zadania `TaskGet`.
# Dependencies:     none
# Author:           Danaco Official
# Version:          1.0.0, 2026-12-05
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Karta zadania `TaskGet`: wiersz postępu (`progress`), sufiks postępu zadania blokującego i odnośniki `resource_link` do kart zadań."""
from __future__ import annotations

import json
import re
import sys
import unittest
from pathlib import Path

TESTS = Path(__file__).resolve().parent
ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT / "packages" / "core" / "src"), str(ROOT / "services" / "tasks" / "src"), str(Path(__file__).resolve().parent)]

import stdio_support as base  # noqa: E402
import test_tasks_resources as tasks_base  # noqa: E402
from danaco_tasks import views as tv  # noqa: E402

CARD_WITHOUT_PROGRESS = "1\tpending\tnormal\tPierwsze zadanie\nrev=1\nOpis pierwszego zadania.\nr1 <TS> created"
BAR = "postęp: 40 % [████░░░░░░]"


def stamped(text: str) -> str:
    """Zwraca tekst bez znaczników czasu (`<TS>`), tak jak w zrzutach."""
    return re.sub(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z", "<TS>", text)


class ProgressCase(tasks_base.TasksResourceCase):
    def set_progress(self, values: dict[str, object]) -> None:
        store = Path(self.tmp) / "tasks" / f"{base.SESSION}.json"
        data = json.loads(store.read_text(encoding="utf-8"))
        for task_id, value in values.items():
            data["tasks"][task_id]["progress"] = value
        store.write_text(json.dumps(data), encoding="utf-8")

    def seeded(self) -> base.Stdio:
        server = self.start_tasks()
        server.call("TaskCreate", {"subject": "Pierwsze zadanie", "description": "Opis pierwszego zadania."})
        server.call("TaskCreate", {"subject": "Drugie zadanie"})
        return server

    @staticmethod
    def parsed(result: dict) -> dict:
        """Dane z wyniku w formacie json: dokument JSON zaczyna się od pierwszego wiersza `{` (wiersz podpisu rdzenia jest opcjonalny)."""
        lines = result["content"][0]["text"].splitlines()
        return json.loads(next(line for line in lines if line.startswith("{")))

    @staticmethod
    def links(result: dict) -> list[str]:
        return [block["uri"] for block in result["content"] if block["type"] == "resource_link"]


class CardTests(ProgressCase):
    def test_card_without_progress_matches_snapshot(self):
        """Test 1: zadanie bez `progress` ma kartę identyczną ze wzorcem (bez wiersza postępu)."""
        server = self.seeded()
        text = self.first_text(server.call("TaskGet", {"taskId": "1"}))
        self.assertEqual(stamped(tasks_base.normalized(text)), CARD_WITHOUT_PROGRESS)
        self.assertNotIn("postęp", text)

    def test_card_with_progress_has_bar_row_and_json_field(self):
        """Test 2: `progress: 40` na wiersz `postęp: 40 % [████░░░░░░]` po wierszach pól, przed opisem; `fields` i json niosą `progress`."""
        server = self.seeded()
        self.set_progress({"1": 40})
        text = self.first_text(server.call("TaskGet", {"taskId": "1"}))
        lines = text.splitlines()
        self.assertIn(BAR, lines)
        self.assertLess(lines.index("rev=1"), lines.index(BAR))
        self.assertLess(lines.index(BAR), lines.index("Opis pierwszego zadania."))
        markdown = self.first_text(server.call("TaskGet", {"taskId": "1", "format": "markdown"}))
        self.assertIn(BAR, markdown)
        selected = self.parsed(server.call("TaskGet", {"taskId": "1", "fields": ["progress"], "format": "json"}))
        self.assertEqual(selected, {"ok": True, "progress": 40})
        full = self.parsed(server.call("TaskGet", {"taskId": "1", "format": "json"}))
        self.assertEqual(full["progress"], 40)

    def test_bar_bounds_and_invalid_values(self):
        server = self.seeded()
        for value, row in ((0, "postęp: 0 % [░░░░░░░░░░]"), (100, "postęp: 100 % [██████████]"), (99, "postęp: 99 % [█████████░]")):
            with self.subTest(value=value):
                self.set_progress({"1": value})
                self.assertIn(row, self.first_text(server.call("TaskGet", {"taskId": "1"})).splitlines())
        for value in (-1, 101, True, "40", None):
            with self.subTest(value=value):
                self.set_progress({"1": value})
                self.assertNotIn("postęp", self.first_text(server.call("TaskGet", {"taskId": "1"})))

    def test_blocker_with_progress_has_suffix(self):
        """Test 3: `with_blockers` — wiersz zadania blokującego z postępem dostaje sufiks ` · 70 %`, bez postępu nie."""
        server = self.seeded()
        server.call("TaskCreate", {"subject": "Trzecie zadanie", "blockedBy": ["1", "2"]})
        self.set_progress({"2": 70})
        text = self.first_text(server.call("TaskGet", {"taskId": "3", "with_blockers": True}))
        lines = text.splitlines()
        self.assertIn("blocker 2 pending Drugie zadanie · 70 %", lines)
        self.assertIn("blocker 1 pending Pierwsze zadanie", lines)
        data = self.parsed(server.call("TaskGet", {"taskId": "3", "with_blockers": True, "format": "json"}))
        self.assertEqual({b["id"]: b.get("progress") for b in data["blockers"]}, {"1": None, "2": 70})


class LinkTests(ProgressCase):
    def test_links_for_all_tasks_of_result(self):
        """Test 4: bloki `danaco://task/1` i `danaco://task/2` dla `ids: ["2"]`; `unchanged_since` oraz not_found dają zero bloków."""
        server = self.seeded()
        result = server.call("TaskGet", {"taskId": "1", "ids": ["2"]})
        self.assertEqual(self.links(result), [tasks_base.ONE, tasks_base.TWO])
        self.assertEqual(result["content"][0]["type"], "text")
        single = server.call("TaskGet", {"taskId": "1"})
        self.assertEqual(self.links(single), [tasks_base.ONE])
        etag = self.parsed(server.call("TaskGet", {"taskId": "1", "format": "json"}))["etag"]
        unchanged = server.call("TaskGet", {"taskId": "1", "unchanged_since": etag})
        self.assertIn(f"= {etag}", self.first_text(unchanged).splitlines())
        self.assertEqual(self.links(unchanged), [])
        missing = server.call("TaskGet", {"taskId": "999"})
        self.assertTrue(missing["isError"])
        self.assertEqual(self.links(missing), [])

    def test_links_respect_limit(self):
        server = self.seeded()
        server.call("TaskCreate", {"subject": "Trzecie zadanie"})
        capped = self.start(DANACO_CODE_MCP_CORE_RESULT_LINKS_MAX="2")
        result = capped.call("TaskGet", {"taskId": "1", "ids": ["2", "3"]})
        self.assertEqual(self.links(result), [tasks_base.ONE, tasks_base.TWO])


class ViewUnitTests(unittest.TestCase):
    def test_progress_helpers(self):
        self.assertEqual(tv.get_progress_value({"progress": 40}), 40)
        self.assertIsNone(tv.get_progress_value({}))
        self.assertEqual(tv.get_progress_suffix({"progress": 70}), " · 70 %")
        self.assertEqual(tv.get_progress_suffix({"progress": 1.5}), "")


if __name__ == "__main__":
    unittest.main()

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
