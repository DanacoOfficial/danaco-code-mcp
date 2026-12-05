# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/tasks/tests/test_tasks_progress.py
# Responsibility:   Pole `progress` w TaskCreate.
# Dependencies:     none
# Author:           Danaco Official
# Version:          1.0.0, 2026-12-05
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Pole `progress` w TaskCreate: walidacja, magazyn, kopia natywna, pasek postępu w widokach list|summary|board|tree i w tasks.md
(DANACO_CODE_MCP_TASKS_PROGRESS_BAR), odnośniki `danaco://task/<numer>` w wyniku."""
from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

TESTS = Path(__file__).resolve().parent
ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT / "packages" / "core" / "src"), str(ROOT / "services" / "tasks" / "src"), str(Path(__file__).resolve().parent)]

from danaco_core import mcp_core as core  # noqa: E402
from danaco_tasks import store as ts  # noqa: E402
from danaco_tasks import views as tv  # noqa: E402
import stdio_support as base  # noqa: E402

BAR_40 = " [████░░░░░░] 40 %"
BOARD = "danaco://session/tasks.md"


def text_of(result: dict) -> str:
    return core.strip_mark(result["content"][0]["text"])


def data_of(result: dict) -> dict:
    return json.loads(text_of(result))


class ProgressCase(base.StdioCase):
    def start_tasks(self, **extra: str) -> base.Stdio:
        return self.start(**extra)

    @staticmethod
    def links(result: dict) -> list[str]:
        return [block["uri"] for block in result["content"] if block["type"] == "resource_link"]

    def board_text(self) -> str:
        return (self.session_dir / "tasks.md").read_text(encoding="utf-8")


class ValidationTests(ProgressCase):
    def test_single_task_with_progress_is_created_and_shown_in_list_and_json_get(self):
        """Test 1: `{subject, progress: 40}` na `OK 1`; karta w json ma `progress: 40`, wiersz listy kończy się paskiem."""
        server = self.start_tasks()
        self.assertEqual(text_of(server.call("TaskCreate", {"subject": "a", "progress": 40})), "OK 1")
        card = data_of(server.call("TaskGet", {"taskId": "1", "format": "json"}))
        self.assertEqual(card["progress"], 40)
        listing = text_of(server.call("TaskList", {}))
        self.assertTrue(listing.endswith(BAR_40), listing)
        self.assertEqual(data_of(server.call("TaskList", {"format": "json"}))["tasks"][0]["progress"], 40)

    def test_out_of_range_and_non_numeric_values_are_argument_errors(self):
        """Test 2: 101, -1 i `"x"` na błąd argumentu `ERR invalid_argument` (także we wsadzie); napis liczbowy `"40"` jest przyjęty."""
        server = self.start_tasks()
        for value in (101, -1, "x", True, 40.5):
            with self.subTest(value=value):
                single = server.call("TaskCreate", {"subject": "a", "progress": value})
                batch = server.call("TaskCreate", {"tasks": [{"subject": "a", "progress": value}]})
                for result in (single, batch):
                    self.assertTrue(result["isError"])
                    self.assertTrue(text_of(result).startswith("ERR invalid_argument: Pole progress "), text_of(result))
                    self.assertEqual(self.links(result), [])
        self.assertEqual(text_of(server.call("TaskCreate", {"subject": "ok", "progress": "40"})), "OK 1")
        self.assertEqual(data_of(server.call("TaskGet", {"taskId": "1", "format": "json"}))["progress"], 40)

    def test_zero_is_stored_and_shown(self):
        server = self.start_tasks()
        server.call("TaskCreate", {"subject": "zero", "progress": 0})
        self.assertTrue(text_of(server.call("TaskList", {})).endswith(" [░░░░░░░░░░] 0 %"))

    def test_store_rejects_invalid_values_directly(self):
        for value in (101, -1, "x", True, None, 1.5):
            with self.subTest(value=value), self.assertRaises(ts.StoreError):
                ts.clean_progress(value)
        self.assertEqual(ts.clean_progress(" 7 "), 7)


class BatchAndViewTests(ProgressCase):
    def test_batch_with_full_progress_keeps_status_and_summary_counts_it(self):
        """Test 3: wsad 2 zadań, jedno z `progress: 100` na nadal `pending`; summary ma wiersz o postępie."""
        server = self.start_tasks()
        self.assertEqual(text_of(server.call("TaskCreate", {"tasks": [{"subject": "a", "progress": 100}, {"subject": "b"}]})), "OK 1,2")
        listing = data_of(server.call("TaskList", {"format": "json"}))
        self.assertEqual([task["status"] for task in listing["tasks"]], ["pending", "pending"])
        summary = text_of(server.call("TaskList", {"view": "summary"}))
        self.assertTrue(summary.endswith("\nPostęp: 1 zadań z postępem, średnio 100 %"), summary)
        data = data_of(server.call("TaskList", {"view": "summary", "format": "json"}))
        self.assertEqual((data["progress_tasks"], data["progress_average"]), (1, 100))

    def test_session_without_progress_renders_as_before(self):
        """Test 4: bez zadań z `progress` widoki i tasks.md nie mają ani paska, ani wiersza i kolumny postępu."""
        server = self.start_tasks()
        server.call("TaskCreate", {"tasks": [{"subject": "a", "ref": "x"}, {"subject": "b", "parent_id": "x", "tags": ["t"]}]})
        self.assertEqual(text_of(server.call("TaskList", {})), "1\tpending\tnormal\ta\n2\tpending\tnormal\tb\ttags=t")
        self.assertEqual(text_of(server.call("TaskList", {"view": "summary"})), "total=2 pending=2 progress=0%\nready=1,2")
        self.assertEqual(text_of(server.call("TaskList", {"view": "board"})), "pending 2\n  1\ta\n  2\tb\ttags=t")
        self.assertEqual(text_of(server.call("TaskList", {"view": "tree"})),
                         "1\tpending\tnormal\ta\n  2\tpending\tnormal\tb\ttags=t")
        board = self.board_text()
        self.assertNotIn("Postęp", board)
        self.assertNotIn("█", board)
        self.assertNotIn("progress", data_of(server.call("TaskGet", {"taskId": "1", "format": "json"})))

    def test_list_board_and_tree_append_the_bar_at_the_end_of_the_row(self):
        server = self.start_tasks()
        server.call("TaskCreate", {"tasks": [{"subject": "a", "ref": "x", "progress": 40, "tags": ["t"]}, {"subject": "b", "parent_id": "x"}]})
        self.assertEqual(text_of(server.call("TaskList", {})), f"1\tpending\tnormal\ta\ttags=t{BAR_40}\n2\tpending\tnormal\tb")
        self.assertEqual(text_of(server.call("TaskList", {"view": "board"})), f"pending 2\n  1\ta\ttags=t{BAR_40}\n  2\tb")
        self.assertEqual(text_of(server.call("TaskList", {"view": "tree"})),
                         f"1\tpending\tnormal\ta\ttags=t{BAR_40}\n  2\tpending\tnormal\tb")

    def test_board_file_has_progress_note_only_when_a_task_has_progress(self):
        """Test 5: `tasks.md` z postępem ma wpis `Postęp`; `PROGRESS_BAR=0` daje brak paska i wpisu, json nadal ma `progress`."""
        server = self.start_tasks()
        server.call("TaskCreate", {"tasks": [{"subject": "a", "progress": 40}, {"subject": "b"}]})
        board = self.board_text()
        self.assertIn("**1** a — Postęp [████░░░░░░] 40 %", board)
        self.assertIn("**2** b\n", board)
        self.assertEqual(board.count("Postęp"), 1)

    def test_bar_switch_off_removes_bars_and_notes_but_keeps_the_field(self):
        server = self.start_tasks(DANACO_CODE_MCP_TASKS_PROGRESS_BAR="0")
        server.call("TaskCreate", {"tasks": [{"subject": "a", "progress": 40}, {"subject": "b"}]})
        for view in ("list", "board", "tree", "summary"):
            with self.subTest(view=view):
                text = text_of(server.call("TaskList", {"view": view}))
                self.assertNotIn("█", text)
                self.assertNotIn("Postęp", text)
        self.assertNotIn("Postęp", self.board_text())
        self.assertNotIn("█", self.board_text())
        self.assertEqual(data_of(server.call("TaskGet", {"taskId": "1", "format": "json"}))["progress"], 40)
        self.assertEqual(data_of(server.call("TaskList", {"format": "json"}))["tasks"][0]["progress"], 40)

    def test_bar_rendering_rules(self):
        self.assertEqual(tv.progress_bar_text(0), "[░░░░░░░░░░] 0 %")
        self.assertEqual(tv.progress_bar_text(49), "[████░░░░░░] 49 %")
        self.assertEqual(tv.progress_bar_text(100), "[██████████] 100 %")
        self.assertEqual(tv.progress_stats([{"progress": 10}, {"progress": 25}, {}]), (2, 18))
        self.assertEqual(tv.progress_stats([{}]), (0, 0))


class LinkAndMirrorTests(ProgressCase):
    def test_result_links_point_to_created_tasks_and_board(self):
        """Test sprawdza, że wynik create daje bloki `danaco://task/<numer>` i tasks.md, a błąd (cykl, odrzucony wsad) daje 0 bloków."""
        server = self.start_tasks()
        self.assertEqual(self.links(server.call("TaskCreate", {"subject": "a"})), ["danaco://task/1", BOARD])
        batch = server.call("TaskCreate", {"tasks": [{"subject": "b"}, {"subject": "c"}]})
        self.assertEqual(self.links(batch), ["danaco://task/2", "danaco://task/3", BOARD])
        cycle = server.call("TaskCreate", {"tasks": [{"ref": "p", "subject": "p", "blockedBy": ["q"]}, {"ref": "q", "subject": "q", "blockedBy": ["p"]}]})
        self.assertTrue(cycle["isError"])
        self.assertEqual(self.links(cycle), [])

    def test_no_board_link_without_board_sync_and_no_links_on_limit_error(self):
        server = self.start_tasks(DANACO_CODE_MCP_TASKS_BOARD_SYNC="0", DANACO_CODE_MCP_TASKS_MAX="1")
        self.assertEqual(self.links(server.call("TaskCreate", {"subject": "a"})), ["danaco://task/1"])
        over = server.call("TaskCreate", {"subject": "b"})
        self.assertTrue(over["isError"])
        self.assertEqual(self.links(over), [])

    def test_native_copy_carries_progress_in_metadata(self):
        """Test 7: kopia natywna ma `metadata.progress`, a pozostałe pola kopii są takie jak bez postępu."""
        native = Path(self.tmp) / "native"
        server = self.start_tasks(DANACO_CODE_MCP_TASKS_NATIVE_DIR=str(native))
        server.call("TaskCreate", {"tasks": [{"subject": "a", "progress": 40, "metadata": {"k": "v"}}, {"subject": "b"}]})
        copy = json.loads((native / base.SESSION / "1.json").read_text(encoding="utf-8"))
        self.assertEqual(copy["metadata"], {"k": "v", "progress": 40})
        self.assertEqual(set(copy), {"id", "subject", "description", "status", "blocks", "blockedBy", "metadata"})
        plain = json.loads((native / base.SESSION / "2.json").read_text(encoding="utf-8"))
        self.assertNotIn("metadata", plain)


if __name__ == "__main__":
    unittest.main()

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
