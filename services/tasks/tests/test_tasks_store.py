# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/tasks/tests/test_tasks_store.py
# Responsibility:   Testy magazynu zadań (tasks_store) i widoków (tasks_views).
# Dependencies:     none
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Testy magazynu zadań (tasks_store) i widoków (tasks_views): bez mcp_core."""
from __future__ import annotations

import json
import multiprocessing
import os
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT / "packages" / "core" / "src"), str(ROOT / "services" / "tasks" / "src"), str(Path(__file__).resolve().parent)]

from danaco_tasks import store as ts
from danaco_tasks import views as tv

NOW = 1_793_000_000.0  # 2026-10-26T07:33:20Z.
NOW_ISO = "2026-10-26T07:33:20Z"
ASSIGNEE = ts.ASSIGNEE


def create_in_process(path: str, count: int) -> None:
    store = ts.TaskStore(path)
    for index in range(count):
        store.create([{"subject": f"zadanie {os.getpid()}-{index}"}])


class StoreCase(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(os.path.realpath(self.tmp.name))
        self.clock = [NOW]
        self.store = self.make()

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def make(self, **kwargs) -> ts.TaskStore:
        return ts.TaskStore(str(self.dir / "state" / "s.json"), clock=lambda: self.clock[0], **kwargs)

    def add(self, subject: str, **fields) -> str:
        return self.store.create([{"subject": subject, **fields}])["created"][0]

    def error(self, call, *args, **kwargs) -> ts.StoreError:
        with self.assertRaises(ts.StoreError) as caught:
            call(*args, **kwargs)
        return caught.exception


class CreateTests(StoreCase):
    def test_ids_are_sequential_and_never_reused(self):
        first, second = self.add("a"), self.add("b")
        self.assertEqual((first, second), ("1", "2"))
        self.store.update(["2"], {"status": "deleted"})
        self.assertEqual(self.add("c"), "3")

    def test_defaults_and_history(self):
        task = self.store.get([self.add("temat", description="opis")], history=5)[0]
        self.assertEqual((task["status"], task["priority"], task["tags"], task["blockedBy"], task["blocks"]),
                         ("pending", "normal", [], [], []))
        self.assertEqual(task["rev"], 1)
        self.assertEqual(task["history"][0]["event"], "created")
        self.assertEqual(task["created_at"], NOW_ISO)

    def test_batch_with_local_refs_including_forward_reference(self):
        outcome = self.store.create([{"ref": "tests", "subject": "testy", "blockedBy": ["impl"]},
                                     {"ref": "impl", "subject": "implementacja", "blocks": []}])
        self.assertEqual(outcome["refs"], {"tests": "1", "impl": "2"})
        self.assertEqual(self.store.get(["1"])[0]["blockedBy"], ["2"])
        self.assertEqual(self.store.get(["2"])[0]["blocks"], ["1"])

    def test_batch_is_atomic(self):
        self.add("istniejące")
        error = self.error(self.store.create, [{"subject": "dobre"}, {"subject": "złe", "blockedBy": ["99"]}])
        self.assertEqual(error.code, "not_found")
        self.assertEqual(list(self.store.tasks()), ["1"])
        self.assertEqual(self.store.snapshot()["next_id"], 2)

    def test_blocks_on_existing_task_adds_dependency(self):
        target = self.add("czeka")
        new = self.store.create([{"subject": "blokuje", "blocks": [target]}])["created"][0]
        self.assertEqual(self.store.get([target])[0]["blockedBy"], [new])

    def test_dedupe_returns_existing_open_task(self):
        first = self.add("Napisz  testy")
        outcome = self.store.create([{"subject": "napisz testy"}], dedupe=True)
        self.assertEqual((outcome["created"], outcome["duplicates"]), ([], [{"id": first}]))
        self.store.update([first], {"status": "completed"})
        self.assertEqual(len(self.store.create([{"subject": "napisz testy"}], dedupe=True)["created"]), 1)

    def test_limit(self):
        small = ts.TaskStore(str(self.dir / "small.json"), max_tasks=2)
        small.create([{"subject": "a"}, {"subject": "b"}])
        self.assertEqual(self.error(small.create, [{"subject": "c"}]).code, "limit")

    def test_validation_errors(self):
        for spec in ({}, {"subject": ""}, {"subject": "x", "status": "bogus"}, {"subject": "x", "tags": "a"},
                     {"subject": "x", "tags": ["a b"]}, {"subject": "x", "unknown": 1}, {"subject": "x", "due": "jutro"},
                     {"subject": "x", "metadata": []}, {"subject": "x", "estimate_min": -1}, {"subject": "x" * 301}):
            with self.subTest(spec=spec):
                self.assertEqual(self.error(self.store.create, [spec]).code, "invalid_argument")
        self.assertEqual(self.error(self.store.create, [{"ref": "a", "subject": "x"}, {"ref": "a", "subject": "y"}]).code, "invalid_argument")

    def test_assignee_accepts_agent_number(self):
        self.assertEqual(self.store.get([self.add("a", **{ASSIGNEE: 7})])[0][ASSIGNEE], "7")


class DependencyTests(StoreCase):
    def test_find_cycle(self):
        self.assertIsNone(ts.find_cycle({"1": ["2"], "2": ["3"], "3": []}))
        self.assertEqual(ts.find_cycle({"1": ["2"], "2": ["1"]}), ["1", "2", "1"])
        self.assertEqual(ts.find_cycle({"1": ["1"]}), ["1", "1"])
        self.assertIsNotNone(ts.find_cycle({"1": [], "2": ["3"], "3": ["4"], "4": ["2"]}))

    def test_update_rejects_cycle_and_leaves_state_unchanged(self):
        a, b, c = self.add("a"), self.add("b"), self.add("c")
        self.store.update([b], {"addBlockedBy": [a]})
        self.store.update([c], {"addBlockedBy": [b]})
        before = self.store.snapshot()
        error = self.error(self.store.update, [a], {"addBlockedBy": [c]})
        self.assertEqual(error.code, "invalid_argument")
        self.assertIn("cykl", error.message)
        self.assertEqual(self.store.snapshot(), before)

    def test_add_blocks_cycle_and_self_dependency(self):
        a, b = self.add("a"), self.add("b", blockedBy=["1"])
        self.assertIn("cykl", self.error(self.store.update, [a], {"addBlockedBy": [b]}).message)
        self.assertIn("samo na siebie", self.error(self.store.update, [a], {"addBlockedBy": [a]}).message)
        self.assertIn("samego siebie", self.error(self.store.update, [a], {"addBlocks": [a]}).message)

    def test_batch_cycle_is_rejected(self):
        error = self.error(self.store.create, [{"ref": "x", "subject": "x", "blockedBy": ["y"]},
                                               {"ref": "y", "subject": "y", "blockedBy": ["x"]}])
        self.assertIn("cykl", error.message)
        self.assertEqual(self.store.tasks(), {})

    def test_unknown_blocker_is_not_found(self):
        a = self.add("a")
        self.assertEqual(self.error(self.store.update, [a], {"addBlockedBy": ["42"]}).code, "not_found")

    def test_remove_dependencies_and_add_blocks_both_directions(self):
        a, b = self.add("a"), self.add("b")
        self.store.update([a], {"addBlocks": [b]})
        self.assertEqual(self.store.get([b])[0]["blockedBy"], [a])
        self.store.update([a], {"removeBlocks": [b]})
        self.assertEqual(self.store.get([b])[0]["blockedBy"], [])
        self.store.update([b], {"addBlockedBy": [a]})
        self.store.update([b], {"removeBlockedBy": [a]})
        self.assertEqual(self.store.get([a])[0]["blocks"], [])

    def test_ready_and_unblocked(self):
        a, b, c = self.add("a"), self.add("b", blockedBy=["1"]), self.add("c", blockedBy=["1", "2"])
        tasks = self.store.tasks()
        self.assertEqual([t for t in tasks if ts.is_ready(tasks[t], tasks)], [a])
        outcome = self.store.update([a], {"status": "completed"})
        self.assertEqual(outcome["unblocked"], [b])
        outcome = self.store.update([b], {"status": "cancelled"})
        self.assertEqual(outcome["unblocked"], [c])

    def test_delete_removes_task_from_dependencies_and_parents(self):
        a = self.add("a")
        b = self.add("b", blockedBy=[a])
        child = self.add("dziecko", parent_id=b)
        outcome = self.store.update([a], {"status": "deleted"})
        self.assertEqual((outcome["deleted"], outcome["unblocked"]), ([a], [b]))
        self.assertEqual(self.store.get([b])[0]["blockedBy"], [])
        self.store.update([b], {"status": "deleted"})
        self.assertNotIn("parent_id", self.store.get([child])[0])


class UpdateTests(StoreCase):
    def test_status_change_and_updated_fields(self):
        a = self.add("a")
        item = self.store.update([a], {"status": "in_progress", ASSIGNEE: "agent-3"})["updated"][0]
        self.assertEqual(item["fields"], sorted([ASSIGNEE, "status"]))
        self.assertEqual(item["statusChange"], {"from": "pending", "to": "in_progress"})
        self.assertEqual(item["rev"], 2)

    def test_closed_at_set_and_cleared(self):
        a = self.add("a")
        self.store.update([a], {"status": "completed", "done_summary": "zrobione"})
        self.assertEqual(self.store.get([a])[0]["closed_at"], NOW_ISO)
        self.store.update([a], {"status": "pending"})
        self.assertNotIn("closed_at", self.store.get([a])[0])

    def test_no_change_keeps_revision(self):
        a = self.add("a")
        rev = self.store.snapshot()["rev"]
        outcome = self.store.update([a], {"priority": "normal", "status": "pending"})
        self.assertEqual(outcome["updated"][0]["fields"], [])
        self.assertEqual(self.store.snapshot()["rev"], rev)
        self.assertEqual(self.store.get([a])[0]["rev"], 1)

    def test_bulk_update_and_single_only_fields(self):
        a, b = self.add("a"), self.add("b")
        outcome = self.store.update([a, b], {"status": "completed"})
        self.assertEqual([i["id"] for i in outcome["updated"]], [a, b])
        self.assertEqual(self.error(self.store.update, [a, b], {"subject": "x"}).code, "invalid_argument")
        self.assertEqual(self.error(self.store.update, [a, b], {"status": "pending"}, expect_rev=1).code, "invalid_argument")

    def test_expect_rev(self):
        a = self.add("a")
        self.store.update([a], {"priority": "high"})
        error = self.error(self.store.update, [a], {"priority": "low"}, expect_rev=1)
        self.assertEqual(error.code, "stale")
        self.store.update([a], {"priority": "low"}, expect_rev=2)

    def test_missing_task_and_invalid_status(self):
        self.assertEqual(self.error(self.store.update, ["9"], {"status": "pending"}).code, "not_found")
        a = self.add("a")
        self.assertEqual(self.error(self.store.update, [a], {"status": "done"}).code, "invalid_argument")

    def test_tags_replace_add_remove(self):
        a = self.add("a", tags=["x", "y"])
        self.store.update([a], {"add_tags": ["z"], "remove_tags": ["x"]})
        self.assertEqual(self.store.get([a])[0]["tags"], ["y", "z"])
        self.store.update([a], {"tags": ["q"]})
        self.assertEqual(self.store.get([a])[0]["tags"], ["q"])

    def test_metadata_merge_and_null_removes_key(self):
        a = self.add("a", metadata={"k": 1, "z": 2})
        self.store.update([a], {"metadata": {"k": None, "n": 3}})
        self.assertEqual(self.store.get([a])[0]["metadata"], {"z": 2, "n": 3})
        self.store.update([a], {"metadata": {"z": None, "n": None}})
        self.assertNotIn("metadata", self.store.get([a])[0])

    def test_assignee_can_be_cleared(self):
        a = self.add("a", **{ASSIGNEE: "x"})
        self.store.update([a], {ASSIGNEE: ""})
        self.assertNotIn(ASSIGNEE, self.store.get([a])[0])

    def test_parent_loop_is_rejected(self):
        a, b = self.add("a"), self.add("b")
        self.store.update([b], {"parent_id": a})
        self.assertIn("pętlę", self.error(self.store.update, [a], {"parent_id": b}).message)

    def test_history_is_trimmed_and_keeps_comment(self):
        short = self.make(history_keep=3)
        a = short.create([{"subject": "a"}])["created"][0]
        for index in range(6):
            short.update([a], {"priority": "high" if index % 2 else "low", "comment": f"k{index}"})
        history = short.get([a], history=10)[0]["history"]
        self.assertEqual(len(history), 3)
        self.assertEqual(history[-1]["comment"], "k5")
        self.assertEqual(history[-1]["changes"]["priority"], ["low", "high"])

    def test_global_revision_tracks_changes(self):
        a = self.add("a")
        self.add("b")
        self.store.update([a], {"priority": "high"})
        grevs = {t: v["grev"] for t, v in self.store.tasks().items()}
        self.assertEqual(grevs, {"1": 3, "2": 2})
        self.assertEqual(self.store.snapshot()["rev"], 3)


class PersistenceTests(StoreCase):
    def test_failed_write_leaves_previous_state_and_no_temp_files(self):
        a = self.add("a")
        with mock.patch("os.replace", side_effect=OSError("brak miejsca")), self.assertRaises(OSError):
            self.store.update([a], {"priority": "high"})
        self.assertEqual(self.store.get([a])[0]["priority"], "normal")
        self.assertEqual([p for p in os.listdir(self.dir / "state") if p.endswith(".tmp")], [])

    def state_names(self) -> list[str]:
        return sorted(p for p in os.listdir(self.dir / "state") if not p.endswith(".lock"))

    def test_invalid_json_is_moved_aside_only_by_a_mutation(self):
        self.add("a")
        (self.dir / "state" / "s.json").write_text("{broken", encoding="utf-8")
        for read in (self.store.snapshot, self.store.tasks, lambda: self.store.get(["1"])):
            self.assertEqual(self.error(read).code, "invalid_argument")
        self.assertEqual(self.state_names(), ["s.json"])
        self.assertEqual(self.error(self.store.create, [{"subject": "b"}]).code, "invalid_argument")
        self.assertTrue(any(".corrupt-" in p for p in self.state_names()))
        self.assertEqual(self.store.tasks(), {})

    def test_read_error_never_moves_or_resets_state(self):
        self.add("a")
        before = (self.dir / "state" / "s.json").read_bytes()
        with mock.patch("builtins.open", side_effect=PermissionError(13, "Brak dostępu")):
            for call in (self.store.snapshot, lambda: self.store.update(["1"], {"priority": "high"}),
                         lambda: self.store.create([{"subject": "b"}])):
                error = self.error(call)
                self.assertEqual(error.code, "permission")
                self.assertIn("nieczytelny", error.message)
        self.assertEqual(self.state_names(), ["s.json"])
        self.assertEqual((self.dir / "state" / "s.json").read_bytes(), before)
        self.assertEqual(list(self.store.tasks()), ["1"])
        self.assertEqual(self.add("c"), "2")

    def test_concurrent_threads_do_not_corrupt_state(self):
        def worker(index: int) -> None:
            store = ts.TaskStore(str(self.dir / "state" / "s.json"))
            for step in range(10):
                store.create([{"subject": f"w{index}-{step}"}])

        threads = [threading.Thread(target=worker, args=(i,)) for i in range(8)]
        [t.start() for t in threads]
        [t.join() for t in threads]
        data = json.loads((self.dir / "state" / "s.json").read_text(encoding="utf-8"))
        self.assertEqual(sorted(map(int, data["tasks"])), list(range(1, 81)))
        self.assertEqual((data["next_id"], len({t["subject"] for t in data["tasks"].values()})), (81, 80))

    def test_concurrent_processes_do_not_corrupt_state(self):
        path = str(self.dir / "state" / "p.json")
        context = multiprocessing.get_context("spawn")  # Proces pytest ma wątki, więc fork grozi zakleszczeniem procesu potomnego.
        processes = [context.Process(target=create_in_process, args=(path, 10)) for _ in range(4)]
        [p.start() for p in processes]
        [p.join(60) for p in processes]
        self.assertEqual([p.exitcode for p in processes], [0] * 4)
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        self.assertEqual(sorted(map(int, data["tasks"])), list(range(1, 41)))

    def test_on_change_runs_after_save_under_lock(self):
        seen = []
        store = self.make(on_change=lambda data: seen.append((data["rev"], sorted(data["tasks"]))) or ["ostrzeżenie"])
        outcome = store.create([{"subject": "a"}])
        self.assertEqual(seen, [(1, ["1"])])
        self.assertEqual(outcome["warnings"], ["ostrzeżenie"])
        store.get(["1"])
        self.assertEqual(len(seen), 1)


class MirrorTests(StoreCase):
    def setUp(self) -> None:
        super().setUp()
        self.native = self.dir / "native" / "sess"
        self.store = self.make(native=str(self.native))

    def read(self, name: str) -> dict:
        return json.loads((self.native / name).read_text(encoding="utf-8"))

    def test_files_follow_code_cli_layout(self):
        self.add("a", description="opis", activeForm="Robię a", **{ASSIGNEE: "agent-1"})
        b = self.add("b", blockedBy=["1"], status="blocked", metadata={"k": 1})
        self.assertEqual(self.read("1.json"), {"id": "1", "subject": "a", "description": "opis", "activeForm": "Robię a",
                                               "status": "pending", "blocks": ["2"], "blockedBy": [], ASSIGNEE: "agent-1"})
        second = self.read(f"{b}.json")
        self.assertEqual((second["status"], second["blockedBy"], second["metadata"]), ("pending", ["1"], {"k": 1, "danacoStatus": "blocked"}))
        self.assertEqual((self.native / ".highwatermark").read_text(encoding="utf-8"), "2")
        self.assertTrue((self.native / ".lock").exists())

    def test_status_updates_and_cancel_removes_file(self):
        a = self.add("a")
        self.store.update([a], {"status": "in_progress"})
        self.assertEqual(self.read("1.json")["status"], "in_progress")
        self.store.update([a], {"status": "cancelled"})
        self.assertFalse((self.native / "1.json").exists())
        self.store.update([a], {"status": "completed"})
        self.assertEqual(self.read("1.json")["status"], "completed")

    def test_delete_removes_file(self):
        a = self.add("a")
        self.store.update([a], {"status": "deleted"})
        self.assertFalse((self.native / "1.json").exists())

    def overwrite_foreign(self, name: str = "1.json") -> None:
        (self.native / name).write_text('{"id": "1", "subject": "cudze"}', encoding="utf-8")

    def test_foreign_file_is_not_overwritten(self):
        self.add("moje")
        self.overwrite_foreign()
        outcome = self.store.update(["1"], {"priority": "high"})
        self.assertEqual(self.read("1.json")["subject"], "cudze")
        self.assertIn("cudzą treść", outcome["warnings"][0])

    def test_conflict_warning_only_for_tasks_changed_now(self):
        self.add("moje")
        self.overwrite_foreign()
        self.assertEqual(len(self.store.update(["1"], {"priority": "high"})["warnings"]), 1)
        self.assertEqual(self.store.update(["1"], {"priority": "high"})["warnings"], [])
        other = self.store.create([{"subject": "inne"}])
        self.assertEqual(other["warnings"], [])
        self.assertEqual(self.store.update([other["created"][0]], {"priority": "high"})["warnings"], [])
        self.assertEqual(len(self.store.update(["1"], {"priority": "urgent"})["warnings"]), 1)

    def test_numbers_skip_ids_taken_in_code_cli_directory(self):
        self.native.mkdir(parents=True)
        (self.native / "7.json").write_text('{"id": "7", "subject": "foreign"}', encoding="utf-8")
        (self.native / ".highwatermark").write_text("9", encoding="utf-8")
        first = self.add("a")
        self.assertEqual(first, "10")
        self.assertEqual(self.read("10.json")["subject"], "a")
        (self.native / ".highwatermark").write_text("14", encoding="utf-8")
        self.assertEqual(self.add("b"), "15")
        self.assertEqual(self.read("7.json")["subject"], "foreign")

    def test_unwritable_directory_gives_warning_not_failure(self):
        blocked = self.dir / "regular-file"
        blocked.write_text("x", encoding="utf-8")
        store = self.make(native=str(blocked / "sess"))
        outcome = store.create([{"subject": "a"}])
        self.assertEqual(outcome["created"], ["1"])
        self.assertTrue(outcome["warnings"])


def make_views(*specs) -> dict:
    """Zwraca zadania jako słownik widoków dla testów widoków: ts.public na ręcznie złożonych rekordach."""
    tasks = {}
    for index, spec in enumerate(specs, start=1):
        tasks[str(index)] = {"id": str(index), "subject": spec["subject"], "description": "", "status": spec.get("status", "pending"),
                             "priority": spec.get("priority", "normal"), "tags": spec.get("tags", []),
                             "blockedBy": spec.get("blockedBy", []), "rev": 1, "grev": spec.get("grev", index),
                             "created_at": "2026-10-26T00:00:00Z", "updated_at": spec.get("updated_at", "2026-10-26T00:00:00Z"),
                             **{k: v for k, v in spec.items() if k in (ASSIGNEE, "due", "parent_id", "closed_at", "done_summary")}}
    return tasks


class ViewTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tasks = make_views(
            {"subject": "pierwsze", "status": "completed", "closed_at": "2026-10-20T00:00:00Z", "done_summary": "gotowe"},
            {"subject": "drugie", "status": "in_progress", "priority": "high", ASSIGNEE: "agent 5"},
            {"subject": "trzecie", "blockedBy": ["2"], "tags": ["db"]},
            {"subject": "czwarte", "blockedBy": ["1"], "priority": "urgent", "due": "2026-10-25"},
            {"subject": "piąte", "status": "blocked", "parent_id": "2"},
            {"subject": "szóste", "status": "cancelled"})
        self.views = [ts.public(t, self.tasks, keep_revision=True) for t in self.tasks.values()]

    def pick(self, **kwargs):
        selected, hidden = tv.filter_tasks(self.views, self.tasks, now=NOW, **kwargs)
        return [t["id"] for t in selected], hidden

    def test_filters(self):
        self.assertEqual(self.pick(status="open")[0], ["2", "3", "4", "5"])
        self.assertEqual(self.pick(status="completed")[0], ["1"])
        self.assertEqual(self.pick(assignee="agent 5")[0], ["2"])
        self.assertEqual(self.pick(tag="db")[0], ["3"])
        self.assertEqual(self.pick(ready=True)[0], ["4"])
        self.assertEqual(self.pick(search="TRZE")[0], ["3"])
        self.assertEqual(self.pick(overdue=True)[0], ["4"])
        self.assertEqual(self.pick(changed_since=4)[0], ["5", "6"])
        self.assertEqual(self.pick(parent_id="2")[0], ["5"])

    def test_old_done_tasks_are_hidden_with_counter(self):
        ids, hidden = self.pick(include_done=False, done_days=3)
        self.assertEqual((ids, hidden), (["2", "3", "4", "5", "6"], 1))
        self.assertIn("1", self.pick(include_done=False, done_days=30)[0])
        self.assertIn("1", self.pick(include_done=False, done_days=3, status="completed")[0])

    def test_sort_and_group(self):
        self.assertEqual([t["id"] for t in tv.sort_tasks(self.views, "priority")][:3], ["4", "2", "1"])
        self.assertEqual([t["id"] for t in tv.sort_tasks(self.views, "id", "desc")][:2], ["6", "5"])
        groups = tv.group_tasks(self.views, "status")
        self.assertEqual([g for g, _ in groups], ["in_progress", "pending", "blocked", "completed", "cancelled"])

    def test_list_rows_are_tab_separated_with_markers(self):
        text = tv.render_list(self.views[1:4], self.tasks)
        self.assertEqual(text.split("\n")[0], f"2\tin_progress\thigh\tdrugie\t{ASSIGNEE}=\"agent 5\"")
        self.assertEqual(text.split("\n")[1], "3\tpending\tnormal\ttrzecie\twait=2 tags=db")
        self.assertEqual(text.split("\n")[2], "4\tpending\turgent\tczwarte\tdue=2026-10-25")
        self.assertEqual(tv.render_list([], self.tasks), "0")

    def test_summary_board_and_tree(self):
        data = tv.summary_data(self.views, self.tasks)
        self.assertEqual((data["total"], data["progress"], data["ready"]), (6, 20, ["4"]))
        self.assertEqual(tv.render_summary(data).split("\n"), ["total=6 pending=2 in_progress=1 completed=1 blocked=1 cancelled=1 progress=20%",
                                                               "ready=4"])
        board = tv.render_board(self.views, self.tasks).split("\n")
        self.assertEqual(board[0], "in_progress 1")
        self.assertEqual(board[1], f"  2\tdrugie\t{ASSIGNEE}=\"agent 5\"")
        self.assertIn("pending 2", board)
        tree = tv.render_tree(self.views, self.tasks).split("\n")
        self.assertEqual(tree[1].split("\t")[0], "2")
        self.assertEqual(tree[2].split("\t")[0], "  5")

    def test_markdown_views(self):
        self.assertTrue(tv.render_markdown_list(self.views, self.tasks).startswith("| id | status"))
        self.assertIn("## in_progress (1)", tv.render_markdown_board(self.views, self.tasks))
        self.assertIn("  - 5. [blocked] piąte", tv.render_markdown_tree(self.views, self.tasks))
        self.assertIn("| pending | 2 |", tv.render_markdown_summary(tv.summary_data(self.views, self.tasks)))

    def test_card_contains_blockers_and_history(self):
        view = ts.public(self.tasks["3"], self.tasks)
        card = tv.render_card({**view, "description": "dłuższy opis zadania"}, self.tasks,
                              [{"id": "2", "status": "in_progress", "subject": "drugie"}], False,
                              [{"rev": 2, "ts": "2026-10-26T01:00:00Z", "changes": {"status": ["pending", "in_progress"]}, "comment": "start"}],
                              description_max=6)
        lines = card.split("\n")
        self.assertEqual(lines[0], "3\tpending\tnormal\ttrzecie")
        self.assertIn("blockedBy=2", lines[1])
        self.assertIn("dłuższ…", lines)
        self.assertIn("blocker 2 in_progress drugie", lines)
        self.assertIn("r2 2026-10-26T01:00:00Z status:pending→in_progress — start", lines)

    def test_board_file_has_counter_and_sections(self):
        text = tv.render_board_file(self.tasks, "sesja-1", 7, NOW)
        lines = text.split("\n")
        self.assertEqual(lines[0], "# Zadania sesji sesja-1")
        self.assertEqual(lines[2], "Licznik: **otwarte 3 · w toku 1 · zrobione 1** · zablokowane 1 · anulowane 1 · postęp 20%")
        self.assertIn("## W toku (1)", lines)
        self.assertIn("- [ ] **2** drugie — wykonawca agent 5 · priorytet high", lines)
        self.assertIn("- [x] **1** ~~pierwsze~~ — gotowe", lines)
        self.assertIn("- [ ] **3** trzecie — czeka na 2 · tagi db", lines)
        self.assertTrue(text.endswith("\n") and not text.endswith("\n\n"))
        self.assertIn("Brak zadań.", tv.render_board_file({}, "s", 1, NOW))

    def test_parse_time(self):
        self.assertEqual(tv.parse_time("2026-10-26"), 1792972800.0)
        self.assertEqual(tv.parse_time(NOW_ISO), NOW)
        self.assertIsNone(tv.parse_time("jutro"))


if __name__ == "__main__":
    unittest.main()

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
