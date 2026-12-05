# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/cron/tests/test_security.py
# Responsibility:   Testy regresji bezpieczeństwa programu cron.
# Dependencies:     none
# Author:           Danaco Official
# Version:          1.0.0, 2026-12-05
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Testy regresji bezpieczeństwa programu cron: zgoda na polecenie, limit czasu, blokada nakładania, kończenie grup procesów,
terminy zaległe, prawa plików i wartości spoza ASCII w harmonogramie."""
from __future__ import annotations

import datetime
import os
import stat
import time
import unittest
from unittest import mock

import cron_helpers as helpers
from danaco_cron import actions, jobs, schedule, scheduler, store

NOW = datetime.datetime(2026, 11, 8, 12, 0, 0)
LATER = NOW + datetime.timedelta(minutes=2)


def wait_until(condition, seconds: float = 10.0) -> bool:  # noqa: ANN001 — warunek sprawdzany w pętli do upływu czasu
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        if condition():
            return True
        time.sleep(0.05)
    return False


def gone(pid: int) -> bool:
    try:
        os.kill(pid, 0)
        os.waitpid(pid, os.WNOHANG)
    except (ProcessLookupError, ChildProcessError):
        return True
    return False


class CommandConsentTests(helpers.SessionCase):
    def test_command_requires_explicit_confirmation(self) -> None:
        with self.assertRaises(jobs.JobError) as caught:
            jobs.create({"schedule": "every 1m", "command": "true"}, NOW)
        self.assertEqual(caught.exception.code, "invalid_argument")
        self.assertIn("confirm_command", str(caught.exception))
        result = self.call("CronCreate", schedule="every 1m", command="true")
        self.assertTrue(result["isError"])
        self.assertIn("hooki", self.text(result))
        self.assertEqual(store.snapshot(), [])

    def test_confirmed_command_stores_timeout(self) -> None:
        created = jobs.create({"schedule": "every 1m", "command": "true", "confirm_command": True, "timeout_s": 5}, NOW)
        self.assertEqual((created["action"]["timeout_s"], created["action"]["confirmed"]), (5, True))
        default = jobs.create({"schedule": "every 1m", "command": "true", "confirm_command": True}, NOW)
        self.assertEqual(default["action"]["timeout_s"], actions.DEFAULT_TIMEOUT_S)
        with mock.patch.dict(os.environ, {actions.TIMEOUT_VARIABLE: "42"}):
            self.assertEqual(jobs.create({"schedule": "every 1m", "command": "true", "confirm_command": True}, NOW)["action"]["timeout_s"], 42)

    def test_invalid_numbers_are_rejected(self) -> None:
        for extra in ({"timeout_s": 0}, {"timeout_s": "abc"}, {"max_runs": "abc"}, {"max_runs": 0}):
            with self.subTest(extra=extra), self.assertRaises(jobs.JobError):
                jobs.create({"schedule": "every 1m", "command": "true", "confirm_command": True, **extra}, NOW)

    def test_description_mentions_hooks_and_limits(self) -> None:
        from danaco_cron import tools
        text = tools.CREATE_DESCRIPTION
        for fragment in ("confirm_command", "NIE przechodzi przez hooki", "timeout_s", "pomijany"):
            self.assertIn(fragment, text)


class ProcessControlTests(helpers.SessionCase):
    def finished(self, count: int) -> None:
        """Czeka na końcowe zdarzenia wątków oczekujących na procesy, aby sprzątanie katalogu sesji nie kolidowało z zapisem podglądu."""
        self.assertTrue(wait_until(lambda: len([e for e in self.events("process") if e["state"] in ("ok", "error")]) >= count, 20))

    def start(self, command: str, **extra: object) -> int:
        jobs.create({"schedule": "every 1m", "command": command, "confirm_command": True, **extra}, NOW)
        self.assertEqual(scheduler.run_once(LATER), 1)
        self.assertTrue(wait_until(lambda: [e for e in self.events("process") if e["state"] == "running"]))
        return [e for e in self.events("process") if e["state"] == "running"][-1]["pid"]

    def test_timeout_kills_process_group(self) -> None:
        pid = self.start("sleep 60 & wait", timeout_s=1)
        self.assertTrue(wait_until(lambda: [e for e in self.events("process") if e["state"] == "error"], 20))
        final = [e for e in self.events("process") if e["state"] == "error"][-1]
        self.assertTrue(final["timed_out"])
        self.assertTrue(wait_until(lambda: gone(pid)))
        self.assertTrue(wait_until(lambda: store.snapshot()[0].get("last_exit") not in (None, 0)))

    def test_overlapping_run_is_skipped_without_consuming_a_run(self) -> None:
        self.start("sleep 30")
        later = LATER + datetime.timedelta(minutes=1)
        self.assertEqual(scheduler.run_once(later), 0)
        job = store.snapshot()[0]
        self.assertEqual(job["runs"], 1)
        self.assertEqual(job["next_run"], store.format_time(later + datetime.timedelta(minutes=1)))
        actions.terminate_all()
        self.finished(1)

    def test_run_lock_is_exclusive_between_holders(self) -> None:
        first = actions.acquire_run_lock("cron-7")
        self.assertIsNotNone(first)
        self.assertIsNone(actions.acquire_run_lock("cron-7"))
        os.close(first)
        second = actions.acquire_run_lock("cron-7")
        self.assertIsNotNone(second)
        os.close(second)

    def test_delete_kills_running_process_group(self) -> None:
        pid = self.start("sleep 60 & wait")
        jobs.delete("cron-1")
        self.assertTrue(wait_until(lambda: gone(pid), 15))
        self.finished(1)

    def test_terminate_all_kills_every_group(self) -> None:
        first = self.start("sleep 60 & wait")
        jobs.create({"schedule": "every 1m", "command": "sleep 60 & wait", "confirm_command": True}, NOW)
        scheduler.run_once(LATER + datetime.timedelta(seconds=1))
        self.assertEqual(actions.terminate_all(), 2)
        self.assertTrue(wait_until(lambda: gone(first), 15))
        self.finished(2)

    def test_scheduler_start_registers_exit_handler(self) -> None:
        with mock.patch("atexit.register") as registered, mock.patch.dict(scheduler._STATE, {"atexit": False}):
            self.addCleanup(scheduler.stop)
            scheduler.start()
        registered.assert_called_once_with(actions.terminate_all)

    def test_cwd_is_checked_again_at_run_time(self) -> None:
        jobs.create({"schedule": "every 1m", "command": "true", "cwd": self.session, "confirm_command": True}, NOW)
        with mock.patch("danaco_core.mcp_guard.check_path", side_effect=actions.mcp_guard.PolicyDenied()):
            self.assertEqual(scheduler.run_once(LATER), 0)
        self.assertEqual([e["state"] for e in self.events("process")], ["error"])
        released = actions.acquire_run_lock("cron-1")
        self.assertIsNotNone(released)
        os.close(released)


class StoreAndScheduleTests(helpers.SessionCase):
    def test_late_run_is_not_caught_up(self) -> None:
        jobs.create({"schedule": "every 1m", "message": "x"}, NOW)
        very_late = NOW + datetime.timedelta(hours=3)
        self.assertEqual(scheduler.run_once(very_late), 0)
        job = store.snapshot()[0]
        self.assertEqual(job["runs"], 0)
        self.assertEqual(job["next_run"], store.format_time(very_late + datetime.timedelta(minutes=1)))

    def test_files_are_private(self) -> None:
        jobs.create({"schedule": "every 1m", "command": "echo tajemnica", "cwd": self.session, "confirm_command": True}, NOW)
        scheduler.run_once(LATER)
        self.assertTrue(wait_until(lambda: [e for e in self.events("process") if e["state"] == "ok"]))
        directory = os.path.join(self.session, "cron")
        names = [os.path.join(directory, "jobs.json"), os.path.join(directory, "jobs.lock"),
                 *(os.path.join(directory, "output", name) for name in os.listdir(os.path.join(directory, "output")))]
        for path in names:
            with self.subTest(path=os.path.basename(path)):
                self.assertEqual(stat.S_IMODE(os.stat(path).st_mode) & 0o077, 0)

    def test_non_ascii_digits_are_a_schedule_error(self) -> None:
        for expression in ("²  * * * *", "*/² * * * *", "1-² * * * *"):
            with self.subTest(expression=expression):
                with self.assertRaises(schedule.ScheduleError):
                    schedule.parse(expression)
                with self.assertRaises(jobs.JobError):
                    jobs.create({"schedule": expression, "message": "x"}, NOW)

    def test_corrupted_store_reports_error_in_tools(self) -> None:
        os.makedirs(os.path.join(self.session, "cron"))
        with open(os.path.join(self.session, "cron", "jobs.json"), "w", encoding="utf-8") as handle:
            handle.write("{zepsuty")
        result = self.call("CronList")
        self.assertTrue(result["isError"])
        self.assertIn("uszkodzony", self.text(result))
        self.assertFalse(self.call("CronList")["isError"])

    def test_preview_failure_does_not_fail_create(self) -> None:
        with mock.patch("danaco_core.preview.emit", side_effect=OSError("brak miejsca")):
            result = self.call("CronCreate", schedule="every 1m", message="x")
        self.assertFalse(result.get("isError"))


if __name__ == "__main__":
    unittest.main()

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
