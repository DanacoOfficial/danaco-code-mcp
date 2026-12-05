# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/tasks/tests/test_tasks_store_gaps.py
# Responsibility:   Luki testów `tasks_store` wskazane przez testy mutacyjne.
# Dependencies:     none
# Author:           Danaco Official
# Version:          1.0.0, 2026-12-05
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Luki testów `tasks_store` wskazane przez testy mutacyjne: zależności, wczytywanie stanu, tworzenie wsadu, walidacja pól,
zmiana z kontrolą rewizji i odczyt z historią."""
from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT / "packages" / "core" / "src"), str(ROOT / "services" / "tasks" / "src"), str(Path(__file__).resolve().parent)]

from danaco_tasks import store as ts
import test_tasks_store as base


class DependencyTests(base.StoreCase):
    def test_dependency_on_a_missing_task_is_refused_but_removing_one_is_allowed(self):
        a = self.add("a")
        error = self.error(self.store.update, [a], {"addBlockedBy": ["99"]})
        self.assertEqual((error.code, error.message), ("not_found", "Pole addBlockedBy wskazuje nieistniejące zadania: 99."))
        self.assertEqual(self.error(self.store.update, [a], {"addBlocks": ["98", "99"]}).message, "Pole addBlocks wskazuje nieistniejące zadania: 98, 99.")
        self.store.update([a], {"removeBlockedBy": ["99"], "removeBlocks": ["99"]})
        self.assertEqual(self.store.get([a])[0]["rev"], 1)

    def test_a_task_cannot_wait_for_or_block_itself(self):
        a = self.add("a")
        self.assertEqual(self.error(self.store.update, [a], {"addBlockedBy": [a]}).message, "Zadanie 1 nie może czekać samo na siebie.")
        self.assertEqual(self.error(self.store.update, [a], {"addBlocks": [a]}).message, "Zadanie 1 nie może blokować samego siebie.")

    def test_history_records_both_sides_of_a_dependency_with_exact_diffs(self):
        a, b = self.add("a"), self.add("b")
        self.store.update([a], {"addBlockedBy": [b]})
        self.store.update([a], {"removeBlockedBy": [b]})
        self.store.update([a], {"addBlocks": [b]})
        history_a = self.store.get([a], history=10)[0]["history"]
        self.assertEqual([entry["changes"] for entry in history_a[1:]], [{"blockedBy": ["+2"]}, {"blockedBy": ["-2"]}, {"blocks": ["+2"]}])
        history_b = self.store.get([b], history=10)[0]["history"]
        self.assertEqual([entry["changes"] for entry in history_b[1:]], [{"blockedBy": ["+1"]}])
        self.store.update([a], {"removeBlocks": [b]})
        self.assertEqual(self.store.get([b], history=10)[0]["history"][-1]["changes"], {"blockedBy": ["-1"]})

    def test_cycles_are_reported_with_the_path(self):
        a, b = self.add("a"), self.add("b")
        self.store.update([a], {"addBlockedBy": [b]})
        error = self.error(self.store.update, [b], {"addBlockedBy": [a]})
        self.assertEqual(error.code, "invalid_argument")
        self.assertIn("Zależności tworzą cykl (1 → 2 → 1): 1 czeka na 2, 2 czeka na 1.", error.message)

    def test_deleting_a_blocker_unblocks_waiting_tasks_and_logs_the_reason(self):
        a, b = self.add("a"), self.add("b")
        self.store.update([a], {"addBlockedBy": [b]})
        result = self.store.update([b], {"status": "deleted"})
        self.assertEqual((result["deleted"], result["unblocked"]), (["2"], ["1"]))
        entry = self.store.get([a], history=10)[0]["history"][-1]
        self.assertEqual((entry["changes"], entry["comment"]), ({"blockedBy": ["-2"]}, "usunięto zadanie 2"))


class LoadTests(base.StoreCase):
    def state_file(self) -> Path:
        return self.dir / "state" / "s.json"

    def test_invalid_json_without_repair_has_a_hint_and_leaves_the_file(self):
        self.add("a")
        self.state_file().write_text("{broken", encoding="utf-8")
        error = self.error(self.store.snapshot)
        self.assertEqual(error.code, "invalid_argument")
        self.assertIn("zostanie odłożony przy najbliższej zmianie", error.message)
        self.assertIn("TaskCreate lub TaskUpdate", error.hint)
        self.assertEqual(self.state_file().read_text(encoding="utf-8"), "{broken")

    def test_repair_moves_the_file_aside_with_the_clock_time_in_its_name(self):
        self.add("a")
        self.state_file().write_text("{broken", encoding="utf-8")
        error = self.error(self.store.create, [{"subject": "b"}])
        self.assertIn("został odłożony na bok", error.message)
        self.assertTrue((self.dir / "state" / f"s.json.corrupt-{int(NOW_VALUE)}").exists())
        self.assertEqual(self.store.tasks(), {})

    def test_failed_move_aside_is_reported_with_the_system_reason(self):
        self.add("a")
        self.state_file().write_text("{broken", encoding="utf-8")
        with mock.patch.object(ts.os, "replace", side_effect=PermissionError(13, "Brak dostępu")):
            error = self.error(self.store.create, [{"subject": "b"}])
        self.assertEqual(error.code, "permission")
        self.assertIn("nie dało się go odłożyć: Brak dostępu.", error.message)

    def test_wrong_structure_is_refused_and_missing_fields_are_filled(self):
        self.state_file().parent.mkdir(parents=True, exist_ok=True)
        self.state_file().write_text(json.dumps([1, 2]), encoding="utf-8")
        self.assertEqual(self.error(self.store.snapshot).message, "Plik stanu zadań ma niepoprawną strukturę.")
        self.state_file().write_text(json.dumps({"tasks": {}}), encoding="utf-8")
        snapshot = self.store.snapshot()
        self.assertEqual((snapshot["version"], snapshot["rev"], snapshot["next_id"], snapshot["native"]), (ts.SCHEMA_VERSION, 0, 1, {}))

    def test_missing_file_gives_a_fresh_state(self):
        self.assertEqual(self.store.snapshot(), {"version": ts.SCHEMA_VERSION, "rev": 0, "next_id": 1, "tasks": {}, "native": {}})

    def test_missing_file_error_code_maps_to_not_found(self):
        self.assertEqual(ts._io_code(FileNotFoundError()), "not_found")
        self.assertEqual(ts._io_code(PermissionError()), "permission")


NOW_VALUE = base.NOW


class CreateGapTests(base.StoreCase):
    def test_dedupe_maps_refs_to_the_open_duplicate_and_creates_nothing(self):
        first = self.add("Zadanie  Jedno")
        result = self.store.create([{"subject": "zadanie jedno", "ref": "r1"}], dedupe=True)
        self.assertEqual((result["created"], result["duplicates"], result["refs"]), ([], [{"id": first, "ref": "r1"}], {"r1": first}))
        self.assertEqual(len(self.store.tasks()), 1)

    def test_refs_must_be_unique_and_resolve_inside_the_batch(self):
        self.assertEqual(self.error(self.store.create, [{"subject": "a", "ref": "x"}, {"subject": "b", "ref": "x"}]).message,
                         "Wartości ref we wsadzie muszą być unikalne.")
        result = self.store.create([{"subject": "a", "ref": "first"}, {"subject": "b", "ref": "second", "blockedBy": ["first"]},
                                    {"subject": "c", "parent_id": "first", "blocks": ["second"]}])
        self.assertEqual(result["refs"], {"first": "1", "second": "2"})
        tasks = self.store.tasks()
        self.assertEqual(tasks["2"]["blockedBy"], ["1", "3"])
        self.assertEqual(tasks["3"]["parent_id"], "1")
        error = self.error(self.store.create, [{"subject": "d", "blockedBy": ["unknown"]}])
        self.assertEqual(error.code, "not_found")
        self.assertIn("unknown", error.message)

    def test_limit_of_tasks_and_new_record_defaults(self):
        small = self.make(max_tasks=2)
        small.create([{"subject": "a"}, {"subject": "b"}])
        self.assertEqual(self.error(small.create, [{"subject": "c"}]).code, "limit")
        record = small.tasks()["1"]
        self.assertEqual((record["rev"], record["grev"], record["status"], record["priority"], record["created_at"], record["updated_at"]),
                         (1, 1, "pending", "normal", base.NOW_ISO, base.NOW_ISO))
        self.assertEqual(record["history"], [{"rev": 1, "ts": base.NOW_ISO, "event": "created"}])

    def test_creating_as_completed_sets_the_closing_time(self):
        self.add("a", status="completed")
        self.assertEqual(self.store.tasks()["1"]["closed_at"], base.NOW_ISO)


class ValidationTests(base.StoreCase):
    def test_id_lists_accept_hash_numbers_and_integers_and_drop_duplicates(self):
        self.assertEqual(ts.clean_id_list(["#12", 12, "13", "13"], "ids"), ["12", "13"])
        for bad in ([True], ["a"], [None], [1.5], "12"):
            with self.subTest(bad=bad), self.assertRaises(ts.StoreError):
                ts.clean_id_list(bad, "ids")
        self.assertEqual(ts.clean_id_list(["ref-a"], "blockedBy", allow_refs=True), ["ref-a"])
        message = self.error(ts.clean_id_list, ["zły!"], "ids").message
        self.assertEqual(message, "Identyfikator 'zły!' w polu ids jest niepoprawny; oczekiwany numer zadania.")

    def test_field_rules(self):
        invalid = [{"status": "unknown"}, {"priority": "critical"}, {"due": "jutro"}, {"estimate_min": -1}, {"estimate_min": True},
                   {"metadata": "x"}, {"tags": "a"}, {"tags": ["zły tag!"]}, {"subject": "   "}, {"unknown_field": 1}, {"ref": "1abc"},
                   {"parent_id": "abc def"}, {ts.ASSIGNEE: True}]
        for spec in invalid:
            with self.subTest(spec=spec), self.assertRaises(ts.StoreError):
                self.store.create([{"subject": "t", **spec}]) if "subject" not in spec else self.store.create([spec])
        valid = [{"due": "2026-11-05"}, {"due": "2026-11-05T10:30:00Z"}, {"estimate_min": 0}, {"estimate_min": 100000}, {"priority": "high"},
                 {"tags": ["a.b", "c:d", "e/f", "#g", "h+i", "j@k", "l-m"]}, {ts.ASSIGNEE: 3}, {"ref": "a_b.c-d"}]
        for spec in valid:
            with self.subTest(spec=spec):
                self.assertTrue(self.store.create([{"subject": "t", **spec}])["created"])

    def test_deleted_status_is_valid_only_for_updates(self):
        self.assertEqual(self.error(self.store.create, [{"subject": "a", "status": "deleted"}]).code, "invalid_argument")
        a = self.add("a")
        self.assertEqual(self.store.update([a], {"status": "deleted"})["deleted"], [a])

    def test_text_limits(self):
        self.assertEqual(self.error(ts.clean_text, "x" * 11, "pole", 10).message, "Pole pole może mieć najwyżej 10 znaków; podano 11.")
        self.assertEqual(ts.clean_text("x" * 10, "pole", 10), "x" * 10)
        self.assertEqual(self.error(ts.clean_text, None, "pole", 10, required=True).message, "Pole pole jest wymagane.")
        self.assertEqual(ts.clean_text(None, "pole", 10), "")
        self.assertEqual(self.error(ts.clean_text, 5, "pole", 10).message, "Pole pole musi być napisem.")


class UpdateGapTests(base.StoreCase):
    def test_expected_revision_must_match_and_ids_must_exist(self):
        a = self.add("a")
        error = self.error(self.store.update, [a], {"priority": "high"}, expect_rev=5)
        self.assertEqual((error.code, error.message), ("stale", "Zadanie 1 ma rewizję 1, a oczekiwano 5."))
        self.assertEqual(self.store.update([a], {"priority": "high"}, expect_rev=1)["updated"][0]["rev"], 2)
        self.assertEqual(self.error(self.store.update, ["1", "7"], {"priority": "low"}).message, "Nie ma zadań: 7.")
        self.assertEqual(self.error(self.store.update, [], {"priority": "low"}).code, "invalid_argument")

    def test_single_only_fields_and_expect_rev_are_refused_for_many_tasks(self):
        a, b = self.add("a"), self.add("b")
        self.assertIn("subject", self.error(self.store.update, [a, b], {"subject": "x"}).message)
        self.assertEqual(self.error(self.store.update, [a, b], {"priority": "low"}, expect_rev=1).message,
                         "Pole expect_rev dotyczy jednego zadania.")
        self.assertEqual([item["id"] for item in self.store.update([a, b], {"priority": "low"})["updated"]], ["1", "2"])

    def test_status_change_report_closing_time_and_unblocked(self):
        a, b = self.add("a"), self.add("b")
        self.store.update([b], {"addBlockedBy": [a]})
        self.clock[0] = base.NOW + 60
        result = self.store.update([a], {"status": "completed", "comment": "gotowe"})
        self.assertEqual(result["updated"][0]["statusChange"], {"from": "pending", "to": "completed"})
        self.assertEqual(result["unblocked"], ["2"])
        task = self.store.tasks()["1"]
        self.assertEqual(task["closed_at"], "2026-10-26T07:34:20Z")
        self.assertEqual(task["history"][-1], {"rev": 2, "ts": "2026-10-26T07:34:20Z", "changes": {"status": ["pending", "completed"]}, "comment": "gotowe"})
        self.store.update([a], {"status": "pending"})
        self.assertNotIn("closed_at", self.store.tasks()["1"])

    def test_parent_changes_are_validated_and_logged(self):
        a, b = self.add("a"), self.add("b")
        self.assertEqual(self.error(self.store.update, [a], {"parent_id": "9"}).code, "not_found")
        self.store.update([b], {"parent_id": a})
        self.assertEqual(self.store.tasks()["2"]["parent_id"], "1")
        self.assertIn("pętlę", self.error(self.store.update, [a], {"parent_id": b}).message)
        self.store.update([b], {"parent_id": ""})
        self.assertNotIn("parent_id", self.store.tasks()["2"])

    def test_tags_and_metadata_merging(self):
        a = self.add("a", tags=["x"])
        self.store.update([a], {"remove_tags": ["x"], "add_tags": ["y", "z"]})
        self.assertEqual(self.store.tasks()["1"]["tags"], ["y", "z"])
        self.store.update([a], {"add_tags": ["x"], "remove_tags": ["x"]})  # Dodawanie następuje po usuwaniu.
        self.assertEqual(self.store.tasks()["1"]["tags"], ["y", "z", "x"])
        self.store.update([a], {"metadata": {"k": 1, "j": 2}})
        self.store.update([a], {"metadata": {"k": None}})
        self.assertEqual(self.store.tasks()["1"]["metadata"], {"j": 2})
        self.store.update([a], {"metadata": {"j": None}})
        self.assertNotIn("metadata", self.store.tasks()["1"])
        self.assertEqual(self.store.tasks()["1"]["history"][-1]["changes"], {"metadata": ["j"]})

    def test_unchanged_values_do_not_bump_the_revision(self):
        a = self.add("a")
        result = self.store.update([a], {"priority": "normal", "subject": "a"})
        self.assertEqual(result["updated"][0]["fields"], [])
        self.assertEqual(self.store.tasks()["1"]["rev"], 1)


class GetTests(base.StoreCase):
    def test_history_length_and_unknown_ids(self):
        a = self.add("a")
        for priority in ("high", "low", "normal"):
            self.store.update([a], {"priority": priority})
        self.assertEqual(len(self.store.get([a], history=2)[0]["history"]), 2)
        self.assertNotIn("history", self.store.get([a], history=0)[0])
        self.assertEqual(len(self.store.get([a], history=None)[0]["history"]), 4)
        error = self.error(self.store.get, ["1", "5", "6"])
        self.assertEqual((error.code, error.message), ("not_found", "Nie ma zadań: 5, 6."))


if __name__ == "__main__":
    unittest.main()

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
