# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/shell/tests/test_shell_job_policy.py
# Responsibility:   Testy czekania `Jobs` ograniczonego jawnym sufitem oraz powtórzenia zadania (`rerun`) przechodzącego tę samą walidację argumentów i ten sam `mcp_guard` co nowe wywołanie `Bash`.
# Dependencies:     none
# Author:           Danaco Official
# Version:          1.0.0, 2026-12-05
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Testy czekania `Jobs` ograniczonego jawnym sufitem oraz powtórzenia zadania (`rerun`) przechodzącego tę samą walidację
argumentów i ten sam `mcp_guard` co nowe wywołanie `Bash`."""
from __future__ import annotations

import os
import sys
import time
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[3]
for entry in ("packages/core/src", "services/shell/src"):
    sys.path.insert(0, str(ROOT / entry))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from danaco_shell import jobs as shell_jobs  # noqa: E402
import test_shell_mcp as base


class WaitCeilingTests(base.ShellCase):
    def test_until_and_wait_for_without_wait_s_stop_at_the_ceiling(self):
        slow = self.background("perl -e 'select(undef,undef,undef,30)'")
        with mock.patch.dict(os.environ, {"DANACO_CODE_MCP_SHELL_JOBS_WAIT_MAX_S": "1"}):
            for arguments in ({"until": "exit"}, {"until": "any"}, {"wait_for": "never-appears"}):
                with self.subTest(arguments=arguments):
                    started = time.monotonic()
                    text = self.text(self.job(action="output", job_id=slow, **arguments))
                    self.assertLess(time.monotonic() - started, 6)
                    self.assertRegex(text, rf"^RUN {slow} ")

    def test_ceiling_comes_from_the_wait_variable(self):
        # Reguła trzech sekund: sufit wynosi 3 s, a zmienna może go tylko skrócić (wartości powyżej 3 s go nie podnoszą).
        for value, expected in (("1", 1), ("2", 2), ("3", 3), ("7", 3), ("120", 3)):
            with self.subTest(value=value), mock.patch.dict(os.environ, {"DANACO_CODE_MCP_SHELL_JOBS_WAIT_MAX_S": value}):
                self.assertEqual(base.shell.wait_ceiling(), expected)
        self.assertEqual(base.shell.wait_ceiling(), 3)


class RerunValidationTests(base.ShellCase):
    def finished_job(self, command: str = "echo ponowione", **arguments) -> tuple[str, Path]:
        job_id = self.background(command, **arguments)
        self.job(action="status", job_id=job_id, wait_s=10)
        return job_id, self.root / "jobs" / "sess-shell" / job_id

    def edit_meta(self, job_dir: Path, **changes) -> None:
        meta = shell_jobs.read_json(str(job_dir / "meta.json"))
        shell_jobs.write_json(str(job_dir / "meta.json"), {**meta, **changes})

    def assert_refused_without_new_job(self, job_id: str, code: str) -> str:
        before = self.text(self.job(action="list")).count("\n")
        result = self.job(action="rerun", job_id=job_id)
        self.assertTrue(result["isError"])
        text = self.text(result)
        self.assertRegex(text, rf"^ERR {code}: ")
        self.assertEqual(self.text(self.job(action="list")).count("\n"), before)
        return text

    def test_stored_command_goes_through_the_same_argument_validation(self):
        job_id, job_dir = self.finished_job()
        self.edit_meta(job_dir, command="echo a\x00b")
        self.assert_refused_without_new_job(job_id, "invalid_argument")

    def test_stored_working_directory_goes_through_the_path_policy(self):
        job_id, job_dir = self.finished_job()
        self.edit_meta(job_dir, cwd=str(self.root / "protected"))
        self.assert_refused_without_new_job(job_id, "protected_path")

    def test_environment_variables_must_still_be_allowed(self):
        with mock.patch.dict(os.environ, {"DANACO_CODE_MCP_SHELL_ENV_ALLOWED": "EXTRA_VALUE"}):
            job_id, _ = self.finished_job("echo $EXTRA_VALUE", env={"EXTRA_VALUE": "x"})
            fresh = self.job(action="rerun", job_id=job_id)
            self.assertFalse(fresh["isError"], self.text(fresh))
        text = self.assert_refused_without_new_job(job_id, "invalid_argument")
        self.assertIn("EXTRA_VALUE", text)

    def test_administrator_limits_apply_to_the_repetition(self):
        job_id, _ = self.finished_job("true", max_cpu_s=100)
        with mock.patch.dict(os.environ, {"DANACO_CODE_MCP_SHELL_LIMIT_CPU_S": "7"}):
            fresh = self.job(action="rerun", job_id=job_id)["structuredContent"]["jobId"]
        meta = shell_jobs.read_json(str(self.root / "jobs" / "sess-shell" / fresh / "meta.json"))
        self.assertEqual(meta["limits"]["max_cpu_s"], 7)

    def test_timeout_above_the_current_ceiling_is_refused(self):
        job_id, _ = self.finished_job("true", timeout_s=50)
        with mock.patch.dict(os.environ, {"DANACO_CODE_MCP_SHELL_TIMEOUT_MAX_S": "10"}):
            self.assert_refused_without_new_job(job_id, "invalid_argument")

    def test_repetition_keeps_command_label_timeout_and_merge_setting(self):
        job_id, _ = self.finished_job("echo ok", label="etykieta", timeout_s=60, merge_stderr=True)
        fresh = self.job(action="rerun", job_id=job_id)["structuredContent"]["jobId"]
        meta = shell_jobs.read_json(str(self.root / "jobs" / "sess-shell" / fresh / "meta.json"))
        self.assertEqual((meta["command"], meta["label"], meta["timeout_s"], meta["merge_stderr"], meta["rerun_of"]),
                         ("echo ok", "etykieta", 60, True, job_id))


if __name__ == "__main__":
    unittest.main()

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
