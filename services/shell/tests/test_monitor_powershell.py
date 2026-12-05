# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/shell/tests/test_monitor_powershell.py
# Responsibility:   Monitor (zadanie wskazane, wszystkie zadania, wzorzec, kursor, warunek until) i PowerShell (pierwszy plan, tło, kod wyjścia, brak stanu).
# Dependencies:     none
# Author:           Danaco Official
# Version:          1.0.0, 2026-12-05
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Monitor (zadanie wskazane, wszystkie zadania, wzorzec, kursor, warunek until) i PowerShell (pierwszy plan, tło, kod wyjścia, brak stanu)."""
from __future__ import annotations

import re
import sys
import time
import unittest
from pathlib import Path

TESTS = Path(__file__).resolve().parent
sys.path.insert(0, str(TESTS))

import test_shell_mcp as base  # noqa: E402
from danaco_shell import monitor as shell_monitor  # noqa: E402

CURSOR_LINE = re.compile(r"\ncursor: (\S+)$")


class MonitorTests(base.ShellCase):
    def monitor(self, **arguments) -> dict:
        return self.call("Monitor", arguments)

    def body(self, result: dict) -> list[str]:
        """Zwraca wiersze wyniku Monitor bez nagłówka i wiersza kursora."""
        lines = self.text(result).split("\n")
        return [line for line in lines[1:] if not line.startswith("cursor: ")]

    def test_job_id_returns_lines_and_the_end_event(self):
        job_id = self.background("echo jeden; echo dwa; echo błąd >&2")
        result = self.monitor(job_id=job_id, wait_s=3, until="exit")
        header = self.text(result).split("\n")[0]
        self.assertEqual(header, "MONITOR 3L 1E w toku: brak")
        body = self.body(result)
        self.assertRegex(body[0], rf"^DONE {job_id} 0 \d+s$")
        self.assertEqual(sorted(body[1:]), sorted([f"{job_id} | jeden", f"{job_id} | dwa", f"{job_id}! | błąd"]))
        data = result["structuredContent"]
        self.assertEqual(data["running"], [])
        self.assertEqual(len(data["lines"]), 3)

    def test_failed_job_reports_fail_event_with_code(self):
        job_id = self.background("echo x; exit 4", label="padnie")
        body = self.body(self.monitor(job_id=job_id, wait_s=3, until="exit"))
        self.assertRegex(body[0], rf'^FAIL {job_id} 4 \d+s · padnie$')

    def test_without_job_id_all_running_jobs_are_watched(self):
        first = self.background("perl -e 'select(undef,undef,undef,1)'; echo pierwsze; perl -e 'select(undef,undef,undef,30)'")
        second = self.background("perl -e 'select(undef,undef,undef,1)'; echo drugie; perl -e 'select(undef,undef,undef,30)'")
        lines: list[str] = []
        end = time.time() + 20
        cursor = ""
        while time.time() < end and len(lines) < 2:
            result = self.monitor(wait_s=3, **({"cursor": cursor} if cursor else {}))
            lines += [line for line in self.body(result) if " | " in line]
            cursor = result["structuredContent"]["next_cursor"]
        self.assertEqual(sorted(lines), sorted([f"{first} | pierwsze", f"{second} | drugie"]))
        running = self.monitor(wait_s=0, cursor=cursor)["structuredContent"]["running"]
        self.assertEqual(sorted(running), sorted([first, second]))

    def test_cursor_reports_a_job_started_and_finished_between_calls(self):
        cursor = self.monitor(wait_s=0)["structuredContent"]["next_cursor"]
        job_id = self.background("echo między")
        time.sleep(1.0)
        body = self.body(self.monitor(wait_s=0, cursor=cursor))
        self.assertIn(f"{job_id} | między", body)
        self.assertEqual(len([line for line in body if line.startswith(f"DONE {job_id} ")]), 1)

    def test_pattern_filters_lines_but_not_end_events(self):
        job_id = self.background("echo szum; echo WAZNE jeden; echo szum; echo WAZNE dwa")
        result = self.monitor(job_id=job_id, pattern="WAZNE", wait_s=3, until="exit")
        body = self.body(result)
        self.assertRegex(body[0], rf"^DONE {job_id} 0 ")
        self.assertEqual(body[1:], [f"{job_id} | WAZNE jeden", f"{job_id} | WAZNE dwa"])

    def test_invalid_pattern_cursor_and_job_are_argument_errors(self):
        job_id = self.background("true")
        for arguments, code in (({"job_id": job_id, "pattern": "("}, "invalid_argument"), ({"job_id": job_id, "cursor": "to nie kursor"}, "invalid_argument"),
                                ({"job_id": "job-99"}, "not_found")):
            result = self.monitor(wait_s=0, **arguments)
            with self.subTest(arguments=arguments):
                self.assertTrue(result["isError"])
                self.assertRegex(self.text(result), rf"^ERR {code}: ")

    def test_cursor_returns_only_new_lines_and_reports_the_end_once(self):
        job_id = self.background("echo a; echo b; perl -e 'select(undef,undef,undef,1)'; echo c; perl -e 'select(undef,undef,undef,1)'; echo d")
        first = self.monitor(job_id=job_id, pattern="^b$", wait_s=3)
        self.assertEqual(self.body(first), [f"{job_id} | b"])
        cursor = first["structuredContent"]["next_cursor"]
        second = self.monitor(job_id=job_id, cursor=cursor, wait_s=3)
        self.assertEqual(self.body(second), [f"{job_id} | c"])
        third = self.monitor(job_id=job_id, cursor=second["structuredContent"]["next_cursor"], wait_s=3, until="exit")
        body = self.body(third)
        self.assertEqual([line for line in body if " | " in line], [f"{job_id} | d"])
        self.assertEqual(len([line for line in body if line.startswith("DONE ")]), 1)
        again = self.monitor(job_id=job_id, cursor=third["structuredContent"]["next_cursor"], wait_s=0)
        self.assertEqual(self.body(again), [])
        self.assertEqual(self.text(again).split("\n")[0], "MONITOR 0L 0E w toku: brak")

    def test_until_exit_waits_for_the_end_and_until_match_returns_on_first_line(self):
        job_id = self.background("perl -e 'select(undef,undef,undef,1)'; echo początek; perl -e 'select(undef,undef,undef,2)'; echo koniec")
        started = time.monotonic()
        early = self.monitor(job_id=job_id, wait_s=3, until="match")
        self.assertLess(time.monotonic() - started, 3.0)
        self.assertEqual(self.body(early), [f"{job_id} | początek"])
        self.assertEqual(early["structuredContent"]["running"], [job_id])
        late = self.monitor(job_id=job_id, cursor=early["structuredContent"]["next_cursor"], wait_s=3, until="exit")
        self.assertIn(f"{job_id} | koniec", self.body(late))
        self.assertEqual(late["structuredContent"]["running"], [])

    def test_until_timeout_waits_the_full_time_and_collects_everything(self):
        job_id = self.background("echo szybko; perl -e 'select(undef,undef,undef,30)'")
        started = time.monotonic()
        result = self.monitor(job_id=job_id, wait_s=2, until="timeout")
        self.assertGreaterEqual(time.monotonic() - started, 1.8)
        self.assertEqual(self.body(result), [f"{job_id} | szybko"])
        self.assertEqual(result["structuredContent"]["running"], [job_id])

    def test_max_lines_keeps_the_last_lines(self):
        job_id = self.background("seq 1 20")
        result = self.monitor(job_id=job_id, wait_s=3, until="exit", max_lines=3)
        self.assertEqual([line for line in self.body(result) if " | " in line], [f"{job_id} | 18", f"{job_id} | 19", f"{job_id} | 20"])

    def test_foreground_command_moved_to_background_is_watched(self):
        # Reguła trzech sekund: polecenie dłuższe niż 3 s przechodzi w tło bez timeout_s; Monitor (wait_s najwyżej 3) czeka pętlą z kursorem.
        moved = self.run_shell("echo przed; perl -e 'select(undef,undef,undef,4)'; echo po")
        self.assertRegex(self.text(moved), r"^BG job-\d+ po 3s\n")
        job_id = moved["structuredContent"]["jobId"]
        lines: list[str] = []
        cursor = ""
        for _ in range(5):
            result = self.monitor(job_id=job_id, wait_s=3, until="exit", **({"cursor": cursor} if cursor else {}))
            lines += [line for line in self.body(result) if " | " in line]
            cursor = result["structuredContent"]["next_cursor"]
            if not result["structuredContent"]["running"]:
                break
        self.assertEqual(lines, [f"{job_id} | przed", f"{job_id} | po"])

    def test_monitor_refuses_wait_over_three_seconds(self):
        # Wartość wait_s w Monitor wynosi najwyżej 3 s (schemat maximum 3), a większa wartość jest odrzucana.
        job_id = self.background("true")
        result = self.monitor(job_id=job_id, wait_s=4)
        self.assertTrue(result["isError"])
        self.assertRegex(self.text(result), r"^ERR invalid_argument: ")
        self.assertEqual(shell_monitor.PROPERTIES["wait_s"]["maximum"], 3)

    def test_monitor_text_passes_the_clean_output_lint(self):
        job_id = self.background("echo a; echo b")
        for fmt in ("text", "compact"):
            for verbosity in ("normal", "quiet"):
                result = self.monitor(job_id=job_id, wait_s=3, until="exit", format=fmt, verbosity=verbosity)
                with self.subTest(fmt=fmt, verbosity=verbosity):
                    self.assertFalse(result["isError"], self.text(result))
                    self.assertTrue(self.text(result).startswith("MONITOR "))


@unittest.skipUnless(base.shell.powershell_binary(), "brak pwsh na hoście")
class PowerShellTests(base.ShellCase):
    def pwsh(self, command: str, **arguments) -> dict:
        return self.call("PowerShell", dict(arguments, command=command))

    def test_foreground_returns_the_output(self):
        result = self.pwsh("Write-Output (2+3)")
        self.assertFalse(result["isError"], self.text(result))
        self.assertEqual(self.text(result), "5")

    def test_exit_code_is_reported(self):
        result = self.pwsh("Write-Output przed; exit 3")
        self.assertTrue(result["isError"])
        self.assertRegex(self.text(result), rf"^EXIT 3 {base.DURATION}\nprzed$")

    def test_state_does_not_pass_between_calls(self):
        self.pwsh("$zmienna = 42")
        self.assertEqual(self.text(self.pwsh('Write-Output "[$zmienna]"')), "[]")

    def test_cwd_is_the_session_directory_or_the_given_one(self):
        (self.root / "other").mkdir()
        self.assertEqual(self.text(self.pwsh("(Get-Location).Path", cwd=str(self.root / "other"))), str(self.root / "other"))
        self.run_shell(f"cd {self.root}/other")
        self.assertEqual(self.text(self.pwsh("(Get-Location).Path")), str(self.root / "other"))

    def test_background_job_is_visible_in_jobs(self):
        result = self.pwsh("Write-Output tlo", background=True)
        job_id = result["structuredContent"]["jobId"]
        self.assertEqual(self.text(result), f"JOB {job_id}")
        out = self.text(self.job(action="output", job_id=job_id, wait_s=3, until="exit"))
        self.assertRegex(out, rf"^DONE {job_id} 0 \d+s\ntlo$")
        self.assertRegex(self.text(self.job(action="list")), rf"^DONE {job_id} 0 \d+s pwsh")

    def test_foreground_timeout_moves_the_command_to_the_background(self):
        # Reguła trzech sekund: PowerShell czeka na pierwszym planie 3 s, potem polecenie działa dalej w tle (Start-Sleep jest zakazany na pierwszym planie).
        result = self.pwsh('perl -e "select(undef,undef,undef,4)"; Write-Output gotowe')
        self.assertFalse(result["isError"], self.text(result))
        self.assertRegex(self.text(result), r"^BG job-\d+ po 3s\n")
        job_id = result["structuredContent"]["jobId"]
        out = ""
        for _ in range(5):  # Wartość wait_s w Jobs jest ucinana do 3 s, więc czeka pętla wywołań.
            out = self.text(self.job(action="output", job_id=job_id, wait_s=3, until="exit"))
            if not out.startswith("RUN"):
                break
        self.assertRegex(out, rf"^DONE {job_id} 0 \d+s\ngotowe$")

    def test_waiting_command_is_refused_on_the_foreground(self):
        refused = self.pwsh("Start-Sleep -Seconds 1")
        self.assertTrue(refused["isError"])
        self.assertIn("zakazane na pierwszym planie", self.text(refused))


if __name__ == "__main__":
    unittest.main()

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
