# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/tasks/tests/test_tasks_timeline.py
# Responsibility:   Widok `view=timeline` narzędzia TaskList.
# Dependencies:     none
# Author:           Danaco Official
# Version:          1.0.0, 2026-12-05
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Widok `view=timeline` narzędzia TaskList: grupy według terminu due (funkcje widoku ze stałym czasem i serwer po stdio), stronicowanie,
konflikt z group_by, format json, brak zmian widoków list/summary/board/tree oraz odnośniki `resource_link` wyniku listy."""
from __future__ import annotations

import calendar
import datetime
import json
import re
import sys
import unittest
from pathlib import Path

TESTS = Path(__file__).resolve().parent
ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT / "packages" / "core" / "src"), str(ROOT / "services" / "tasks" / "src"), str(Path(__file__).resolve().parent)]

from danaco_tasks import views as tv  # noqa: E402
import stdio_support as base  # noqa: E402

WEDNESDAY = "2026-11-04"          # Środa; niedziela tygodnia to 2026-11-08.
NOW = float(calendar.timegm((2026, 11, 4, 10, 30, 0, 0, 0, 0)))


def task(identifier: str, due: str = "", estimate: int | None = None, status: str = "pending") -> dict:
    item = {"id": identifier, "subject": f"Zadanie {identifier}", "status": status, "priority": "normal"}
    if due:
        item["due"] = due
    if estimate is not None:
        item["estimate_min"] = estimate
    return item


def week_tasks() -> list[dict]:
    return [task("1", "2026-11-03", 10), task("2", WEDNESDAY, 20), task("3", "2026-11-07", 0), task("4", "2026-11-09", 5),
            task("5", "2027-01-01"), task("6")]


class TimelineViewTests(unittest.TestCase):
    def test_groups_headers_and_order(self):
        """Test sprawdza pięć grup w kolejności z nagłówkami i sumą estimate_min (pomijaną dla 0)."""
        items = week_tasks()
        text = tv.render_view("timeline", list(reversed(items)), {t["id"]: t for t in items}, False, "", now=NOW)
        headers = [line for line in text.splitlines() if line.startswith("==")]
        self.assertEqual(headers, ["== po terminie (1) · 10 min ==", "== dziś (1) · 20 min ==", "== ten tydzień (1) ==",
                                   "== później (2) · 5 min ==", "== bez terminu (1) =="])
        lines = text.splitlines()
        self.assertEqual([line.split("\t")[0] for line in lines if not line.startswith("==")], ["1", "2", "3", "4", "5", "6"])
        self.assertIn("due=2026-11-03", lines[1])

    def test_week_ends_on_sunday(self):
        self.assertEqual(tv.timeline_group(task("1", "2026-11-08"), NOW), "ten tydzień")
        self.assertEqual(tv.timeline_group(task("1", "2026-11-09"), NOW), "później")
        self.assertEqual(tv.timeline_group(task("1", "2026-11-08T23:59:00Z"), NOW), "ten tydzień")
        sunday = float(calendar.timegm((2026, 11, 8, 12, 0, 0, 0, 0, 0)))
        self.assertEqual(tv.timeline_group(task("1", "2026-11-08"), sunday), "dziś")
        self.assertEqual(tv.timeline_group(task("1", "2026-11-09"), sunday), "później")
        self.assertEqual(tv.timeline_group(task("1", "nieprawidłowy"), NOW), "bez terminu")

    def test_rows_inside_group_sorted_by_due_then_input_order(self):
        items = [task("7", "2026-11-30"), task("8", "2026-11-12"), task("9", "2026-11-12")]
        text = tv.render_timeline(items, {}, NOW)
        self.assertEqual([line.split("\t")[0] for line in text.splitlines() if not line.startswith("==")], ["8", "9", "7"])

    def test_empty_and_markdown(self):
        self.assertEqual(tv.render_view("timeline", [], {}, False, "", now=NOW), "0")
        self.assertEqual(tv.render_view("timeline", [], {}, True, "", now=NOW), "Brak zadań.")
        markdown = tv.render_view("timeline", week_tasks(), {}, True, "", now=NOW)
        self.assertIn("## po terminie (1) · 10 min", markdown)
        self.assertIn("- 2. [pending] Zadanie 2 (due 2026-11-04)", markdown)

    def test_other_views_unchanged_by_the_now_parameter(self):
        items = week_tasks()
        by_id = {t["id"]: t for t in items}
        for view in ("list", "summary", "board", "tree"):
            self.assertEqual(tv.render_view(view, items, by_id, False), tv.render_view(view, items, by_id, False, "", now=NOW))


class TimelineServerCase(base.StdioCase):
    @staticmethod
    def today() -> datetime.date:
        return datetime.datetime.now(datetime.timezone.utc).date()

    def make_tasks(self, server: base.Stdio) -> int:
        """Pięć zadań: wczoraj, dziś, w tygodniu (jeśli dziś nie jest niedzielą), za 30 dni, bez terminu; zwraca liczbę niepustych grup."""
        today = self.today()
        specs = [((today - datetime.timedelta(days=1)).isoformat(), 10), (today.isoformat(), 20), ("", None),
                 ((today + datetime.timedelta(days=30)).isoformat(), 5), ("", None)]
        if today.weekday() != 6:
            specs[2] = ((today + datetime.timedelta(days=1)).isoformat(), 0)
        for number, (due, estimate) in enumerate(specs, 1):
            arguments: dict = {"subject": f"Zadanie {number}"}
            if due:
                arguments["due"] = due
            if estimate is not None:
                arguments["estimate_min"] = estimate
            server.call("TaskCreate", arguments)
        return 5 if today.weekday() != 6 else 4

    @staticmethod
    def text(result: dict) -> str:
        return result["content"][0]["text"]


class TimelineToolTests(TimelineServerCase):
    def test_timeline_groups_over_stdio(self):
        server = self.start()
        groups = self.make_tasks(server)
        text = self.text(server.call("TaskList", {"view": "timeline"}))
        self.assertIn("== po terminie (1) · 10 min ==", text)
        self.assertIn("== dziś (1) · 20 min ==", text)
        self.assertIn("== później (1) · 5 min ==", text)
        undated = 2 if self.today().weekday() == 6 else 1  # W niedzielę zadanie "w tygodniu" nie ma terminu.
        self.assertIn(f"== bez terminu ({undated}) ==", text)
        self.assertEqual(len(re.findall(r"^== ", text, re.M)), groups)
        self.assertLess(text.index("po terminie"), text.index("dziś"))
        self.assertLess(text.index("później"), text.index("bez terminu"))

    def test_limit_counts_task_rows_and_cursor_returns_the_rest(self):
        """Test 2: limit 2 na dwa wiersze zadań i nagłówki niepustych grup strony; cursor zwraca resztę."""
        server = self.start()
        self.make_tasks(server)
        first = self.text(server.call("TaskList", {"view": "timeline", "limit": 2}))
        rows = [line for line in first.splitlines() if line and line[0].isdigit()]
        self.assertEqual(len(rows), 2)
        self.assertEqual(len(re.findall(r"^== ", first, re.M)), 2)
        match = re.search(r"^…\[\+3L, cursor=(\S+?)\]$", first, re.M)
        self.assertIsNotNone(match, first)
        rest = self.text(server.call("TaskList", {"view": "timeline", "cursor": match.group(1)}))
        self.assertEqual(len([line for line in rest.splitlines() if line and line[0].isdigit()]), 3)
        self.assertNotIn("po terminie", rest)

    def test_group_by_is_rejected(self):
        """Test 3: group_by z view=timeline to błąd argumentów."""
        server = self.start()
        self.make_tasks(server)
        result = server.call("TaskList", {"view": "timeline", "group_by": "status"})
        self.assertTrue(result["isError"])
        self.assertIn("ERR invalid_argument: group_by nie łączy się z view=timeline", self.text(result))

    def test_json_format_has_groups(self):
        """Test 4: format json niesie `groups` z elementami {name, count, estimate_min, tasks}."""
        server = self.start()
        groups = self.make_tasks(server)
        result = server.call("TaskList", {"view": "timeline", "format": "json"})
        data = json.loads("\n".join(line for line in self.text(result).splitlines() if not line.startswith("Danaco Agent [")))
        names = [group["name"] for group in data["groups"]]
        self.assertEqual(len(names), groups)
        self.assertEqual(names[0], "po terminie")
        self.assertEqual(data["groups"][0]["estimate_min"], 10)
        self.assertEqual(data["groups"][0]["count"], 1)
        self.assertEqual(data["groups"][0]["tasks"][0]["subject"], "Zadanie 1")

    def test_other_views_still_work_without_progress_tasks(self):
        """Test 5: widoki list, summary, board, tree nie zawierają nagłówków osi czasu."""
        server = self.start()
        self.make_tasks(server)
        for view in ("list", "summary", "board", "tree"):
            text = self.text(server.call("TaskList", {"view": view}))
            self.assertNotIn("==", text)
        listing = self.text(server.call("TaskList", {}))
        self.assertEqual(len([line for line in listing.splitlines() if line and line[0].isdigit()]), 5)


class TimelineLinksTests(TimelineServerCase):
    @staticmethod
    def links(result: dict) -> list[str]:
        return [block["uri"] for block in result["content"] if block["type"] == "resource_link"]

    def test_links_of_list_result(self):
        """Test 6: `danaco://tasks`, `danaco://session/tasks.md` i `danaco://task/<id>` strony; `= <etag>` i RESULT_LINKS=0 daje brak odnośników."""
        server = self.start()
        self.make_tasks(server)
        result = server.call("TaskList", {"view": "timeline", "limit": 2})
        links = self.links(result)
        self.assertIn("danaco://tasks", links)
        self.assertIn("danaco://session/tasks.md", links)
        task_links = [uri for uri in links if uri.startswith("danaco://task/")]
        self.assertEqual(len(task_links), 2)
        full_result = server.call("TaskList", {})
        full = self.links(full_result)
        self.assertEqual(len([uri for uri in full if uri.startswith("danaco://task/")]), 5)
        verbose = server.call("TaskList", {"verbosity": "verbose"})
        etag = re.search(r"etag=(\S+)", self.text(verbose)).group(1)
        same = server.call("TaskList", {"unchanged_since": etag, "verbosity": "verbose"})
        self.assertTrue(self.text(same).endswith(f"= {etag}"))
        self.assertEqual(self.links(same), [])

    def test_links_disabled(self):
        server = self.start(DANACO_CODE_MCP_CORE_RESULT_LINKS="0")
        self.make_tasks(server)
        self.assertEqual(self.links(server.call("TaskList", {})), [])

    def test_links_capped_by_links_max(self):
        server = self.start(DANACO_CODE_MCP_CORE_RESULT_LINKS_MAX="3")
        self.make_tasks(server)
        self.assertEqual(len(self.links(server.call("TaskList", {}))), 3)


if __name__ == "__main__":
    unittest.main()

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
