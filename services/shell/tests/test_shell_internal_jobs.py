# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/shell/tests/test_shell_internal_jobs.py
# Responsibility:   Zadania wewnętrzne.
# Dependencies:     none
# Author:           Danaco Official
# Version:          1.0.0, 2026-12-05
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Zadania wewnętrzne: wywołanie narzędzia przeniesione w tło przez rdzeń (mcp_detach) jako job-N."""
import os
import tempfile
import unittest

from danaco_shell import jobs as shell_jobs


class InternalJobTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.manager = shell_jobs.JobManager(self.tmp.name, "s")
        self.manager.ensure_dirs()

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_finish_writes_output_and_done_state(self) -> None:
        job = self.manager.begin_internal("Grep")
        self.assertTrue(job.internal and job.background)
        self.assertEqual(self.manager.get(job.job_id).state, "running")
        self.manager.finish_internal(job, "wynik narzędzia", False)
        fresh = self.manager.get(job.job_id)
        self.assertEqual(fresh.state, "done")
        with open(fresh.stdout_path, encoding="utf-8") as stream:
            self.assertEqual(stream.read(), "wynik narzędzia\n")

    def test_failed_result_gives_failed_state(self) -> None:
        job = self.manager.begin_internal("Fetch")
        self.manager.finish_internal(job, "ERR timeout", True)
        self.assertEqual(self.manager.get(job.job_id).state, "failed")

    def test_stop_cancels_the_call_without_signals_and_keeps_stopped_state(self) -> None:
        cancelled = []
        job = self.manager.begin_internal("ProgramsRun", lambda: cancelled.append(True))
        stopped = self.manager.stop(self.manager.get(job.job_id))
        self.assertEqual(stopped.state, "stopped")
        self.assertEqual(cancelled, [True])
        self.assertTrue(os.path.exists(f"/proc/{os.getpid()}"))  # Proces serwera (runner zadania) nie dostał sygnału.
        self.manager.finish_internal(job, "spóźniony wynik", False)
        self.assertEqual(self.manager.get(job.job_id).state, "stopped")

    def test_internal_jobs_are_listed_in_background(self) -> None:
        job = self.manager.begin_internal("Lsp")
        self.assertIn(job.job_id, [item.job_id for item in self.manager.list_jobs(background_only=True)])
        self.manager.finish_internal(job, "", False)


if __name__ == "__main__":
    unittest.main()

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
