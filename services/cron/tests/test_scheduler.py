# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/cron/tests/test_scheduler.py
# Responsibility:   Testy magazynu, zadań i wykonawcy harmonogramu.
# Dependencies:     none
# Author:           Danaco Official
# Version:          1.0.0, 2026-12-05
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Testy magazynu, zadań i wykonawcy harmonogramu: akcje, limity, wygaśnięcie, odporność, preview."""
from __future__ import annotations

import datetime
import json
import os
import time
import unittest
from unittest import mock

import cron_helpers as helpers
from danaco_cron import actions, jobs, scheduler, store

NOW = datetime.datetime(2026, 11, 8, 20, 31, 45)


class StoreTests(helpers.SessionCase):
    def test_directory_from_session(self) -> None:
        self.assertEqual(store.directory(), os.path.join(self.session, "cron"))
        self.assertEqual(store.inbox_path(), os.path.join(self.session, "inbox.jsonl"))

    def test_directory_without_session_uses_results(self) -> None:
        with mock.patch.dict(os.environ, {"DANACO_SESSION": "", "DANACO_CODE_MCP_CORE_RESULTS_DIR": os.path.join(self.session, "results"),
                                          "CLAUDE_CODE_SESSION_ID": "1dd06cdc"}):
            self.assertEqual(store.directory(), os.path.join(self.session, "results", "1dd06cdc", "cron"))

    def test_persistence_between_transactions(self) -> None:
        jobs.create({"schedule": "every 1m", "message": "a"}, NOW)
        self.assertEqual([job["id"] for job in store.snapshot()], ["cron-1"])
        self.assertTrue(os.path.isfile(os.path.join(self.session, "cron", "jobs.json")))

    def test_corrupted_file_is_quarantined(self) -> None:
        os.makedirs(os.path.join(self.session, "cron"))
        for content in ("{niepoprawny", "[1]"):
            path = os.path.join(self.session, "cron", "jobs.json")
            with open(path, "w", encoding="utf-8") as handle:
                handle.write(content)
            with self.assertRaises(store.StoreError):
                store.snapshot()
            self.assertFalse(os.path.exists(path))
            self.assertEqual(store.snapshot(), [])
        kept = [name for name in os.listdir(os.path.join(self.session, "cron")) if ".corrupt-" in name]
        self.assertEqual(len(kept), 2)

    def test_empty_file_is_an_empty_store(self) -> None:
        os.makedirs(os.path.join(self.session, "cron"))
        open(os.path.join(self.session, "cron", "jobs.json"), "w").close()
        self.assertEqual(store.snapshot(), [])

    def test_no_write_without_change(self) -> None:
        store.snapshot()
        self.assertFalse(os.path.exists(os.path.join(self.session, "cron", "jobs.json")))

    def test_max_jobs_variable(self) -> None:
        with mock.patch.dict(os.environ, {store.MAX_JOBS_VARIABLE: "x"}):
            self.assertEqual(store.max_jobs(), store.DEFAULT_MAX_JOBS)
        with mock.patch.dict(os.environ, {store.MAX_JOBS_VARIABLE: "2"}):
            jobs.create({"schedule": "every 1m", "message": "a"}, NOW)
            jobs.create({"schedule": "every 1m", "message": "b"}, NOW)
            with self.assertRaises(jobs.JobError) as caught:
                jobs.create({"schedule": "every 1m", "message": "c"}, NOW)
            self.assertEqual(caught.exception.code, "limit")


class JobTests(helpers.SessionCase):
    def test_validation(self) -> None:
        cases = [{"schedule": "every 1m"}, {"schedule": "every 1m", "command": "a", "message": "b"}, {"schedule": "zły", "message": "b"},
                 {"schedule": "every 1m", "message": "b", "expires": "kiedyś"}, {"schedule": "every 1m", "message": "b", "max_runs": 0},
                 {"schedule": "every 1m", "command": "x" * 5000, "confirm_command": True}]
        for spec in cases:
            with self.subTest(spec=spec), self.assertRaises(jobs.JobError) as caught:
                jobs.create(spec, NOW)
            self.assertEqual(caught.exception.code, "invalid_argument")

    def test_cwd_policy(self) -> None:
        with mock.patch("danaco_core.mcp_guard.check_path", side_effect=jobs.mcp_guard.PolicyDenied()):
            with self.assertRaises(jobs.JobError) as caught:
                jobs.create({"schedule": "every 1m", "command": "ls", "cwd": "/chroniony", "confirm_command": True}, NOW)
            self.assertEqual(caught.exception.code, "protected_path")
        created = jobs.create({"schedule": "every 1m", "command": "ls", "cwd": self.session, "confirm_command": True}, NOW)
        self.assertEqual(created["action"]["cwd"], os.path.realpath(self.session))

    def test_list_filter_and_delete(self) -> None:
        first = jobs.create({"schedule": "every 1m", "message": "a", "name": "pierwsze"}, NOW)
        jobs.create({"schedule": "0 8 * * *", "command": "true", "confirm_command": True, "max_runs": 2, "expires": "2h"}, NOW)
        self.assertEqual(len(jobs.list_jobs()), 2)
        self.assertEqual(len(jobs.list_jobs("expired")), 0)
        self.assertEqual(jobs.delete(first["id"])["id"], "cron-1")
        with self.assertRaises(jobs.JobError) as caught:
            jobs.delete("cron-1")
        self.assertEqual(caught.exception.code, "not_found")
        self.assertEqual(jobs.action_text(jobs.list_jobs()[0]), "bash: true")
        self.assertEqual(jobs.action_text(first), "komunikat: a")


class SchedulerTests(helpers.SessionCase):
    def inbox(self) -> list[dict]:
        path = store.inbox_path()
        if not os.path.isfile(path):
            return []
        with open(path, encoding="utf-8") as handle:
            return [json.loads(line) for line in handle]

    def test_message_action_runs_when_due(self) -> None:
        jobs.create({"schedule": "every 1m", "message": "przypomnienie"}, NOW)
        self.assertEqual(scheduler.run_once(NOW + datetime.timedelta(seconds=30)), 0)
        later = NOW + datetime.timedelta(minutes=2)
        self.assertEqual(scheduler.run_once(later), 1)
        entry = self.inbox()[0]
        self.assertEqual((entry["source"], entry["job"], entry["text"]), ("cron", "cron-1", "przypomnienie"))
        job = store.snapshot()[0]
        self.assertEqual((job["runs"], job["state"]), (1, "active"))
        self.assertEqual(job["next_run"], store.format_time(later + datetime.timedelta(minutes=1)))
        event = self.events("process")[-1]
        self.assertEqual((event["tool"], event["state"], event["job"]), ("CronRun", "ok", "cron-1"))
        self.assertEqual(event["family"], "Cron")

    def test_max_runs_completes(self) -> None:
        jobs.create({"schedule": "every 1m", "message": "x", "max_runs": 2}, NOW)
        scheduler.run_once(NOW + datetime.timedelta(minutes=2))
        scheduler.run_once(NOW + datetime.timedelta(minutes=4))
        self.assertEqual(scheduler.run_once(NOW + datetime.timedelta(minutes=6)), 0)
        job = store.snapshot()[0]
        self.assertEqual((job["state"], job["runs"]), ("completed", 2))
        self.assertEqual(len(self.inbox()), 2)

    def test_expiry(self) -> None:
        jobs.create({"schedule": "every 1m", "message": "x", "expires": "90s"}, NOW)
        self.assertEqual(scheduler.run_once(NOW + datetime.timedelta(minutes=2)), 0)
        self.assertEqual(store.snapshot()[0]["state"], "expired")

    def test_invalid_job_does_not_stop_others(self) -> None:
        jobs.create({"schedule": "every 1m", "message": "zły"}, NOW)
        jobs.create({"schedule": "every 1m", "message": "dobry"}, NOW)
        with store.transaction() as document:
            document.jobs[0]["schedule"] = "x"
        self.assertEqual(scheduler.run_once(NOW + datetime.timedelta(minutes=2)), 1)
        self.assertEqual([entry["text"] for entry in self.inbox()], ["dobry"])
        self.assertEqual([job["state"] for job in store.snapshot()], ["expired", "active"])

    def test_failed_store_write_releases_run_locks(self) -> None:
        jobs.create({"schedule": "every 1m", "command": "true", "confirm_command": True}, NOW)
        with mock.patch.object(store, "_write", side_effect=OSError("disk")), self.assertRaises(OSError):
            scheduler.claim_due(NOW + datetime.timedelta(minutes=2))
        lock = actions.acquire_run_lock("cron-1")
        self.assertIsNotNone(lock)
        os.close(lock)

    def test_bash_action_runs_detached_and_reports(self) -> None:
        jobs.create({"schedule": "every 1m", "command": "echo cron-test; exit 3", "cwd": self.session, "confirm_command": True}, NOW)
        self.assertEqual(scheduler.run_once(NOW + datetime.timedelta(minutes=2)), 1)
        deadline = time.time() + 10
        while time.time() < deadline and not [e for e in self.events("process") if e["state"] == "error"]:
            time.sleep(0.05)
        events = self.events("process")
        self.assertEqual(events[0]["state"], "running")
        final = [e for e in events if e["state"] == "error"][0]
        self.assertEqual(final["exit_code"], 3)
        self.assertIn("cron-test", "\n".join(final["tail"]))
        logs = os.listdir(os.path.join(self.session, "cron", "output"))
        self.assertEqual(len(logs), 1)
        deadline = time.time() + 5
        while time.time() < deadline and store.snapshot()[0].get("last_exit") != 3:
            time.sleep(0.05)
        self.assertEqual(store.snapshot()[0]["last_exit"], 3)

    def test_bash_success_emits_ok(self) -> None:
        jobs.create({"schedule": "every 1m", "command": "true", "confirm_command": True}, NOW)
        scheduler.run_once(NOW + datetime.timedelta(minutes=2))
        deadline = time.time() + 10
        while time.time() < deadline and not [e for e in self.events("process") if e["state"] == "ok"]:
            time.sleep(0.05)
        self.assertEqual([e for e in self.events("process") if e["state"] == "ok"][0]["exit_code"], 0)

    def test_old_logs_pruned(self) -> None:
        directory = actions.output_directory()
        for index in range(15):
            open(os.path.join(directory, f"cron-1-2026010{index % 10}-0000{index:02d}.log"), "w").close()
        actions._prune_logs(directory, "cron-1")
        self.assertEqual(len(os.listdir(directory)), actions.KEEP_LOGS_PER_JOB)
        with mock.patch("os.remove", side_effect=OSError):
            actions._prune_logs(directory, "cron-1")

    def test_tail_of_missing_file(self) -> None:
        self.assertEqual(actions._tail(os.path.join(self.session, "missing.log")), [])

    def test_failing_action_does_not_stop_others(self) -> None:
        jobs.create({"schedule": "every 1m", "message": "pierwsze"}, NOW)
        jobs.create({"schedule": "every 1m", "message": "drugie"}, NOW)
        original = actions.execute

        def flaky(job: dict, now: datetime.datetime) -> dict:
            if job["id"] == "cron-1":
                raise OSError("awaria")
            return original(job, now)

        with mock.patch.object(actions, "execute", flaky):
            self.assertEqual(scheduler.run_once(NOW + datetime.timedelta(minutes=2)), 1)
        self.assertEqual([entry["text"] for entry in self.inbox()], ["drugie"])
        self.assertEqual([e["state"] for e in self.events("process") if e["job"] == "cron-1"], ["error"])

    def test_unknown_action_kind(self) -> None:
        with self.assertRaises(ValueError):
            actions.execute({"id": "cron-9", "action": {"type": "agent"}}, NOW)

    def test_second_claim_does_not_repeat(self) -> None:
        jobs.create({"schedule": "every 1m", "message": "x"}, NOW)
        later = NOW + datetime.timedelta(minutes=2)
        self.assertEqual(len(scheduler.claim_due(later)), 1)
        self.assertEqual(len(scheduler.claim_due(later)), 0)

    def test_tick_seconds(self) -> None:
        self.assertEqual(scheduler.tick_seconds(), scheduler.DEFAULT_TICK_S)
        with mock.patch.dict(os.environ, {scheduler.TICK_VARIABLE: "0.2"}):
            self.assertEqual(scheduler.tick_seconds(), 0.2)
        with mock.patch.dict(os.environ, {scheduler.TICK_VARIABLE: "abc"}):
            self.assertEqual(scheduler.tick_seconds(), scheduler.DEFAULT_TICK_S)

    def test_thread_runs_jobs_and_survives_exceptions(self) -> None:
        jobs.create({"schedule": "every 30s", "message": "z wątku"})
        calls = {"n": 0}
        real = scheduler.run_once

        def unstable(now: datetime.datetime | None = None) -> int:
            calls["n"] += 1
            if calls["n"] == 1:
                raise RuntimeError("awaria obiegu")
            return real(datetime.datetime.now() + datetime.timedelta(minutes=1))

        with mock.patch.dict(os.environ, {scheduler.TICK_VARIABLE: "0.05"}), mock.patch.object(scheduler, "run_once", unstable):
            self.addCleanup(scheduler.stop)
            self.assertTrue(scheduler.start())
            self.assertFalse(scheduler.start())
            deadline = time.time() + 10
            while time.time() < deadline and not self.inbox():
                time.sleep(0.05)
        scheduler.stop()
        self.assertGreaterEqual(calls["n"], 2)
        self.assertEqual(self.inbox()[0]["text"], "z wątku")
        scheduler.stop()


if __name__ == "__main__":
    unittest.main()

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
