# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/shell/tests/test_shell_jobs_runner.py
# Responsibility:   Testy gałęzi runnera zadań powłoki (`shell_jobs.runner_main` i funkcje pomocnicze) wykonywane w procesie testu.
# Dependencies:     none
# Author:           Danaco Official
# Version:          1.0.0, 2026-12-05
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Testy gałęzi runnera zadań powłoki (`shell_jobs.runner_main` i funkcje pomocnicze) wykonywane w procesie testu.

Runner na co dzień działa w osobnym procesie, którego nie mierzy pokrycie; te testy wywołują jego funkcje bezpośrednio:
dekodowanie statusu, oczekiwanie z pidfd i bez, limity czasu, przekazywanie sygnałów, limity zasobów (z mockami wywołań systemowych)
oraz pełny przebieg `runner_main` na katalogu tymczasowym.
"""
from __future__ import annotations

import json
import os
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[3]
for entry in ("packages/core/src", "services/shell/src"):
    sys.path.insert(0, str(ROOT / entry))

from danaco_shell import jobs as sj  # noqa: E402


def spawn_sleeper(seconds: str = "30") -> subprocess.Popen[bytes]:
    return subprocess.Popen(["sleep", seconds], start_new_session=True)


class DecodeStatusTests(unittest.TestCase):
    def test_normal_exit_returns_code_without_signal_name(self):
        self.assertEqual(sj._decode_status(3 << 8), (3, ""))

    def test_known_signal_is_named_without_prefix(self):
        self.assertEqual(sj._decode_status(signal.SIGTERM), (128 + signal.SIGTERM, "TERM"))

    def test_unknown_signal_number_is_returned_as_text(self):
        self.assertEqual(sj._decode_status(100), (228, "100"))


class WaitChildTests(unittest.TestCase):
    def test_polling_returns_status_after_exit(self):
        child = subprocess.Popen(["true"])
        waited = sj._wait_child(child.pid, None, 10)
        self.assertIsNotNone(waited)
        self.assertEqual(sj._decode_status(waited[0]), (0, ""))

    def test_polling_returns_none_after_timeout(self):
        child = spawn_sleeper()
        try:
            self.assertIsNone(sj._wait_child(child.pid, None, 0.1))
        finally:
            os.killpg(child.pid, signal.SIGKILL)
            os.waitpid(child.pid, 0)

    def test_pidfd_wait_returns_status_and_none_on_timeout(self):
        if not hasattr(os, "pidfd_open"):
            self.skipTest("brak pidfd_open")
        quick = subprocess.Popen(["true"])
        fd = os.pidfd_open(quick.pid)
        try:
            self.assertIsNotNone(sj._wait_child(quick.pid, fd, None))
        finally:
            os.close(fd)
        slow = spawn_sleeper()
        fd = os.pidfd_open(slow.pid)
        try:
            self.assertIsNone(sj._wait_child(slow.pid, fd, 0.1))
        finally:
            os.close(fd)
            os.killpg(slow.pid, signal.SIGKILL)
            os.waitpid(slow.pid, 0)


class LimitsApplierTests(unittest.TestCase):
    def test_every_limit_reaches_its_system_call(self):
        with mock.patch("resource.setrlimit") as setrlimit, mock.patch("os.nice") as nice:
            sj._limits_applier({"max_mem_mb": 8, "max_cpu_s": 5, "nice": 3})()
        self.assertEqual(setrlimit.call_count, 2)
        nice.assert_called_once_with(3)

    def test_empty_limits_call_nothing(self):
        with mock.patch("resource.setrlimit") as setrlimit, mock.patch("os.nice") as nice:
            sj._limits_applier({})()
        setrlimit.assert_not_called()
        nice.assert_not_called()


class SpawnTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name)

    def spec(self, **extra):
        return {"script": "echo wyjscie; echo blad >&2", "stdout": str(self.dir / "out"), "stderr": str(self.dir / "err"), **extra}

    def test_separate_stderr_and_devnull_stdin(self):
        child = sj._spawn(self.spec())
        child.wait(10)
        self.assertEqual((self.dir / "out").read_text(), "wyjscie\n")
        self.assertEqual((self.dir / "err").read_text(), "blad\n")

    def test_merged_streams_and_stdin_file(self):
        (self.dir / "in").write_text("dane\n")
        child = sj._spawn({"script": "cat; echo blad >&2", "stdout": str(self.dir / "out"), "stdin": str(self.dir / "in"), "merge": True})
        child.wait(10)
        self.assertEqual(sorted((self.dir / "out").read_text().split()), ["blad", "dane"])

    def test_limits_enable_the_preexec_hook(self):
        with mock.patch("subprocess.Popen") as popen:
            sj._spawn(self.spec(limits={"nice": 2}))
        self.assertTrue(callable(popen.call_args.kwargs["preexec_fn"]))


class ForwardSignalsTests(unittest.TestCase):
    def test_handler_marks_interruption_and_signals_group(self):
        child = spawn_sleeper()
        handlers = {}
        flags = {"interrupted": False}
        try:
            with mock.patch("signal.signal", side_effect=lambda number, handler: handlers.__setitem__(number, handler)):
                sj._forward_signals(child.pid, flags)
            self.assertEqual(set(handlers), {signal.SIGTERM, signal.SIGINT, signal.SIGHUP})
            handlers[signal.SIGTERM](signal.SIGTERM, None)
            self.assertTrue(flags["interrupted"])
            child.wait(10)
            self.assertEqual(child.returncode, -signal.SIGTERM)
            handlers[signal.SIGTERM](signal.SIGTERM, None)  # Grupa już nie istnieje: wyjątek jest tłumiony.
        finally:
            if child.poll() is None:
                os.killpg(child.pid, signal.SIGKILL)
                child.wait(10)


class AwaitChildTests(unittest.TestCase):
    def test_timeout_terminates_the_group_and_marks_the_result(self):
        child = spawn_sleeper()
        result: dict = {"timedOut": False}
        status, _usage = sj._await_child(child, 0.2, result)
        self.assertTrue(result["timedOut"])
        self.assertEqual(sj._decode_status(status), (128 + signal.SIGTERM, "TERM"))

    def test_missing_pidfd_falls_back_to_polling(self):
        child = subprocess.Popen(["true"], start_new_session=True)
        with mock.patch("os.pidfd_open", side_effect=OSError("brak")):
            status, _usage = sj._await_child(child, 10, {"timedOut": False})
        self.assertEqual(sj._decode_status(status), (0, ""))

    def test_term_ignored_after_grace_is_killed(self):
        script = "trap '' TERM; sleep 30"
        child = subprocess.Popen(["bash", "-c", script], start_new_session=True)
        result: dict = {"timedOut": False}
        with mock.patch.object(sj, "TERM_GRACE_S", 0.3):
            time.sleep(0.2)  # Bash musi zdążyć zainstalować pułapkę.
            status, _usage = sj._await_child(child, 0.2, result)
        self.assertTrue(result["timedOut"])
        self.assertEqual(sj._decode_status(status)[1], "KILL")

    def test_no_result_from_wait_raises(self):
        child = subprocess.Popen(["true"], start_new_session=True)
        child.wait(10)
        with mock.patch.object(sj, "_wait_child", return_value=None), mock.patch.object(sj, "_kill_group"), self.assertRaises(OSError):
            sj._await_child(child, 0.1, {"timedOut": False})


class RunnerMainTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name)
        self.saved = {number: signal.getsignal(number) for number in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP)}
        self.addCleanup(self.restore_signals)

    def restore_signals(self):
        for number, handler in self.saved.items():
            signal.signal(number, handler)

    def write_spec(self, **spec):
        spec.setdefault("stdout", str(self.dir / "out"))
        spec.setdefault("stderr", str(self.dir / "err"))
        (self.dir / "spec.json").write_text(json.dumps(spec))

    def result(self) -> dict:
        return json.loads((self.dir / "result.json").read_text())

    def test_successful_command_writes_result_and_pgid(self):
        self.write_spec(script="echo gotowe")
        self.assertEqual(sj.runner_main(str(self.dir)), 0)
        result = self.result()
        self.assertEqual((result["exitCode"], result["signal"], result["timedOut"], result["stopped"]), (0, "", False, False))
        self.assertIn("user_s", result["usage"])
        self.assertTrue((self.dir / "pgid").exists())
        self.assertEqual((self.dir / "out").read_text(), "gotowe\n")

    def test_nonzero_exit_code_is_reported(self):
        self.write_spec(script="exit 7")
        sj.runner_main(str(self.dir))
        self.assertEqual(self.result()["exitCode"], 7)

    def test_timeout_sets_timeout_exit_and_flag(self):
        self.write_spec(script="sleep 30", timeout_s=0.3)
        sj.runner_main(str(self.dir))
        result = self.result()
        self.assertTrue(result["timedOut"])
        self.assertEqual(result["exitCode"], sj.TIMEOUT_EXIT)

    def test_stop_marker_marks_the_job_stopped(self):
        self.write_spec(script="true")
        (self.dir / "stop").write_text("")
        sj.runner_main(str(self.dir))
        self.assertTrue(self.result()["stopped"])

    def test_spawn_failure_is_recorded_as_runner_error(self):
        self.write_spec(script="true", cwd=str(self.dir / "missing-directory"))
        sj.runner_main(str(self.dir))
        result = self.result()
        self.assertEqual(result["exitCode"], 127)
        self.assertIn("runnerError", result)


if __name__ == "__main__":
    unittest.main()

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
