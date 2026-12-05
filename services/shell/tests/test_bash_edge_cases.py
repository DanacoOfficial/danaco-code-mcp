# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/shell/tests/test_bash_edge_cases.py
# Responsibility:   Bash w trwałej sesji.
# Dependencies:     none
# Author:           Danaco Official
# Version:          1.0.0, 2026-12-05
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Bash w trwałej sesji: wywołania równoległe (busy), zatrzymanie polecenia pierwszego planu z innego wywołania, wejście standardowe,
błędy składni, `set -e`, niepoprawny UTF-8, limity zasobów w tle, katalog job-N polecenia pierwszego planu i cykl przejścia w tło."""
from __future__ import annotations

import os
import subprocess
import sys
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

TESTS = Path(__file__).resolve().parent
sys.path.insert(0, str(TESTS))

import test_shell_mcp as base  # noqa: E402
from danaco_shell import jobs as shell_jobs  # noqa: E402
from danaco_shell import session as shell_session  # noqa: E402


class SessionCallTests(base.ShellCase):
    def meta(self, job_id: str) -> dict:
        return shell_jobs.read_json(str(self.root / "jobs" / "sess-shell" / job_id / "meta.json"))

    def wait_for_file(self, name: str, seconds: float = 10) -> None:
        end = time.time() + seconds
        while time.time() < end and not (self.root / name).exists():
            time.sleep(0.05)
        self.assertTrue((self.root / name).exists(), name)

    def test_second_call_to_a_busy_shell_gets_busy_error_and_other_shell_works(self):
        outcome: list = []
        # reguła 3 sekund: drugie wywołanie czeka na powłokę najwyżej 3 s; polecenie trwa dłużej, więc dostaje błąd zajętości
        thread = threading.Thread(target=lambda: outcome.append(self.run_shell("touch started; python3 -c 'import time; time.sleep(8)'; echo first")))
        thread.start()
        self.wait_for_file("started")
        refused = self.run_shell("echo second")
        self.assertTrue(refused["isError"])
        self.assertRegex(self.text(refused), r"^ERR limit: .*job-1")
        self.assertEqual(self.text(self.run_shell("echo other", shell="druga")), "other")
        thread.join()
        self.assertRegex(self.text(outcome[0]), r"^BG job-1 po 3s\n")  # pierwsze polecenie przeszło w tło po 3 s
        self.assertIn("after", self.text(self.run_shell("echo after")))  # nowa powłoka odtworzona z migawki (z dopiskiem)

    def test_waiting_call_runs_after_the_first_one_finishes(self):
        outcome: list = []
        thread = threading.Thread(target=lambda: outcome.append(self.run_shell("touch started; python3 -c 'import time; time.sleep(1)'; echo first")))
        thread.start()
        self.wait_for_file("started")
        self.assertEqual(self.text(self.run_shell("echo second")), "second")
        thread.join()
        self.assertEqual(self.text(outcome[0]), "first")

    def test_foreground_command_can_be_stopped_from_another_call(self):
        outcome: list = []
        thread = threading.Thread(target=lambda: outcome.append(self.run_shell("x=kept; touch started; python3 -c 'import time; time.sleep(300)'")))
        thread.start()
        self.wait_for_file("started")
        stopped = self.job(action="stop", job_id="job-1", grace_s=3)
        self.assertEqual(self.text(stopped), "OK stop job-1")
        thread.join(30)
        self.assertFalse(thread.is_alive(), "wywołanie pierwszego planu nie wróciło po stop")
        self.assertTrue(outcome[0]["isError"])
        self.assertRegex(self.text(outcome[0]), r"^(SIG|EXIT) ")
        self.assertRegex(self.text(self.job(action="status", job_id="job-1")), r"^STOP job-1 ")
        self.assertEqual(self.text(self.run_shell("echo alive")), "alive")

    def test_command_reading_standard_input_without_stdin_does_not_hang(self):
        started = time.time()
        self.assertEqual(self.text(self.run_shell("read -r line; echo \"[$line]\"; cat; echo end")), "[]\nend")
        self.assertLess(time.time() - started, 20)
        self.assertEqual(self.text(self.run_shell("echo next")), "next")

    def test_stdin_and_stdin_file_reach_the_command_in_the_session(self):
        self.assertEqual(self.text(self.run_shell("read -r a; read -r b; echo \"$b-$a\"", stdin="x\ny\n")), "y-x")
        (self.root / "in.txt").write_text("plik\n", encoding="utf-8")
        self.assertEqual(self.text(self.run_shell("cat", stdin_file=str(self.root / "in.txt"))), "plik")
        self.assertEqual(self.text(self.run_shell("cat; echo -n done")), "done")  # wejście nie przecieka do następnego polecenia

    def test_merge_stderr_in_the_session_keeps_event_order(self):
        merged = self.run_shell("echo a; echo b >&2; echo c", merge_stderr=True)
        self.assertEqual(self.text(merged), "a\nb\nc")
        self.assertEqual(self.text(self.run_shell("echo a; echo b >&2; echo c")), "a\nc\nb")

    def test_output_options_work_in_the_session(self):
        self.assertEqual(self.text(self.run_shell("printf 'a\\nWAZNE\\nb\\n'", output_filter="WAZNE")), "WAZNE")
        self.assertRegex(self.text(self.run_shell("echo a; echo b", quiet_on_success=True)), rf"^OK {base.DURATION} 2L$")
        failed = self.text(self.run_shell("echo wyjście; exit 4", quiet_on_success=True))
        self.assertRegex(failed, r"^EXIT 4 ")

    def test_invalid_utf8_output_is_returned_without_error(self):
        result = self.run_shell("printf 'a\\377\\376b\\n'; echo ok")
        self.assertFalse(result["isError"], self.text(result))
        text = self.text(result)
        self.assertIn("ok", text)
        self.assertTrue(text.startswith("a") and "b" in text)
        self.assertEqual(Path(result["structuredContent"]["stdoutPath"]).read_bytes(), b"a\xff\xfeb\nok\n")
        self.assertEqual(self.text(self.run_shell("echo still")), "still")

    def test_syntax_error_is_an_error_result_and_keeps_the_session_state(self):
        self.run_shell("keep=1; cd /tmp")
        result = self.run_shell("echo (")
        self.assertTrue(result["isError"])
        self.assertRegex(self.text(result), r"^EXIT [1-9]\d* ")
        self.assertRegex(Path(result["structuredContent"]["stderrPath"]).read_text(), r"składni|syntax")
        follow = self.run_shell("echo $keep; pwd")
        self.assertFalse(follow["isError"], self.text(follow))
        self.assertIn("1\n/tmp", self.text(follow))

    def test_set_e_ends_the_shell_and_the_next_call_restores_state(self):
        self.run_shell("keep=1; cd /tmp")
        failed = self.run_shell("set -e; false; echo not-reached")
        self.assertTrue(failed["isError"])
        self.assertNotIn("not-reached", self.text(failed))
        follow = self.run_shell("echo $keep $-; pwd")
        self.assertFalse(follow["isError"], self.text(follow))
        first = self.text(follow).split("\n")
        self.assertTrue(first[0].startswith("1 "), first)
        self.assertNotIn("e", first[0].split(" ", 1)[1])
        self.assertIn("/tmp", self.text(follow))

    def test_exit_is_an_exit_code_not_a_runner_error(self):
        """Regresja: `exit N` kończy powłokę, ale nie jest błędem runnera (status dziennika exited, bez pola runnerError)."""
        failed = self.run_shell("echo przed >&2; exit 7")
        self.assertRegex(self.text(failed), rf"^EXIT 7 {base.DURATION}\n{base.SHELL_ENDED}\nprzed$")
        data = failed["structuredContent"]
        self.assertEqual(data["exitCode"], 7)
        self.assertNotIn("runnerError", data)
        self.assertEqual((data["activity"]["status"], data["activity"]["exit_code"]), ("exited", 7))

    def test_signal_that_kills_the_shell_is_reported_as_signal_not_lost(self):
        """Regresja: sygnał kończący proces powłoki dawał wynik LOST zamiast SIG."""
        killed = self.run_shell("kill -TERM $$")
        self.assertRegex(self.text(killed), rf"^SIG TERM {base.DURATION}\n")
        self.assertEqual((killed["structuredContent"]["signal"], killed["structuredContent"]["exitCode"]), ("TERM", 143))
        self.assertEqual(self.text(self.run_shell("echo po")).split("\n")[0], "po")

    def test_first_call_with_cwd_does_not_move_a_new_session(self):
        """Regresja: nowa powłoka startowała w katalogu z pola cwd, więc one_off_directory katalog stawał się katalogiem sesji."""
        (self.root / "one_off_directory").mkdir()
        self.assertEqual(self.text(self.run_shell("pwd", cwd=str(self.root / "one_off_directory"), shell="nowa")), str(self.root / "one_off_directory"))
        self.assertEqual(self.text(self.run_shell("pwd", shell="nowa")), str(self.root))

    def test_session_returns_from_a_protected_directory_on_the_next_call(self):
        """Regresja: po `cd` do katalogu chronionego następne wywołanie było odrzucane; sesja wraca do ostatniego katalogu dozwolonego."""
        result = self.run_shell(f"cd {self.root}/protected && pwd")
        self.assertEqual(result["structuredContent"]["cwd"], str(self.root))
        self.assertEqual(self.text(self.run_shell("pwd")), str(self.root))

    def test_foreground_command_has_a_job_directory_with_metadata(self):
        result = self.run_shell("echo widoczne")
        job_id = result["structuredContent"]["jobId"]
        meta = self.meta(job_id)
        self.assertIs(meta["background"], False)
        job_dir = self.root / "jobs" / "sess-shell" / job_id
        for name in ("stdout.txt", "stderr.txt", "result.json", "pgid", "meta.json", "user.sh"):
            self.assertTrue((job_dir / name).exists(), name)
        self.assertRegex(self.text(self.job(action="output", job_id=job_id)), rf"^DONE {job_id} 0 \d+s\nwidoczne$")

    def finished_status(self, job_id: str, attempts: int = 8) -> str:
        """Wiersz stanu zadania po zakończeniu; wait_s w Jobs jest ucinane do 3 s, więc czeka pętla wywołań."""
        row = ""
        for _ in range(attempts):
            row = self.text(self.job(action="status", job_id=job_id, wait_s=3))
            if not row.startswith("RUN"):
                break
        return row

    def test_foreground_timeout_returns_bg_line_and_the_job_keeps_running(self):
        # reguła 3 sekund: czas pierwszego planu jest stały; dłuższe polecenie przechodzi w tło bez przerywania
        started = time.time()
        result = self.run_shell("python3 -c 'import time; time.sleep(4)'; echo skonczone")
        elapsed = time.time() - started
        self.assertGreaterEqual(elapsed, 2.9)
        self.assertLess(elapsed, 5.5)
        self.assertFalse(result["isError"])
        self.assertRegex(self.text(result), r"^BG job-1 po 3s\n")
        data = result["structuredContent"]
        self.assertEqual((data["jobId"], data["state"], data["background"], data["timedOut"]), ("job-1", "running", True, False))
        self.assertIs(self.meta("job-1")["background"], True)
        self.assertRegex(self.text(self.job(action="list")), r"^RUN job-1 ")
        self.assertRegex(self.finished_status("job-1"), r"^DONE job-1 0 ")
        final = self.job(action="output", job_id="job-1")
        self.assertRegex(self.text(final), r"^DONE job-1 0 \d+s\nskonczone$")
        self.assertTrue(self.text(self.run_shell("echo po")).startswith("po"))

    def test_timeout_s_does_not_change_the_foreground_time_and_limits_the_background_job(self):
        # zastępuje test sufitu pierwszego planu: timeout_s (i zmienna FOREGROUND_MAX_S) nie wpływają na 3 s pierwszego planu,
        # a pole dotyczy całego zadania w tle
        with mock.patch.dict(os.environ, {"DANACO_TOOLS_SHELL_FOREGROUND_MAX_S": "1"}):
            started = time.time()
            result = self.run_shell("python3 -c 'import time; time.sleep(30)'", timeout_s=100)
        self.assertGreaterEqual(time.time() - started, 2.9)
        self.assertRegex(self.text(result), r"^BG job-1 po 3s\n")
        self.assertIn("Limit całego zadania: 100 s", self.text(result))
        self.assertEqual(self.meta("job-1")["timeout_s"], 100)
        self.assertRegex(self.text(self.job(action="status", job_id="job-1")), r"^RUN job-1 ")  # limit 100 s jeszcze nie upłynął

    def test_timeout_field_in_milliseconds_is_rounded_up(self):
        # pole timeout (ms) zaokrąglane w górę do pełnych sekund jest limitem zadania w tle; po upływie zadanie jest zatrzymywane
        result = self.run_shell("python3 -c 'import time; time.sleep(30)'", timeout=1500)
        self.assertRegex(self.text(result), r"^BG job-1 po 3s\n")
        self.assertIn("Limit całego zadania: 2 s", self.text(result))
        self.assertEqual(self.meta("job-1")["timeout_s"], 2)
        self.assertNotRegex(self.finished_status("job-1"), r"^RUN ")

    def test_code_124_belongs_to_background_jobs_only(self):
        job_id = self.background("python3 -c 'import time; time.sleep(30)'", timeout_s=1)
        self.assertRegex(self.finished_status(job_id), rf"^FAIL {job_id} 124 ")
        self.assertIs(self.job(action="status", job_id=job_id)["structuredContent"]["timedOut"], True)

    def test_one_off_cwd_and_env_do_not_change_the_session(self):
        self.run_shell("mkdir -p sub1 && cd sub1")
        sub = str(self.root / "sub1")
        text = self.text(self.run_shell("pwd; cd /; pwd", cwd=str(self.root)))
        self.assertEqual(text, f"{self.root}\n/")
        self.assertEqual(self.text(self.run_shell("pwd")), sub)
        self.assertEqual(self.text(self.run_shell('echo "$DANACO_SESSION"', env={"DANACO_SESSION": "jednorazowo"})), "jednorazowo")
        self.assertNotEqual(self.text(self.run_shell('echo "$DANACO_SESSION"')), "jednorazowo")

    def test_restart_clears_variables_and_reports_a_note(self):
        self.run_shell("zmienna=1; cd /tmp")
        result = self.run_shell("echo \"[${zmienna:-}]\"; pwd", restart=True)
        self.assertIn("[]", self.text(result))
        self.assertIn("restart=true", self.text(result))

    def test_shells_action_lists_named_shells_with_busy_state(self):
        self.run_shell("true")
        self.run_shell("true", shell="druga")
        rows = self.text(self.job(action="shells")).split("\n")
        self.assertEqual(len(rows), 2)
        self.assertRegex(rows[0], r"^IDLE druga pid=\d+ cwd=")
        self.assertRegex(rows[1], r"^IDLE main pid=\d+ cwd=")
        shells = self.job(action="shells")["structuredContent"]["shells"]
        self.assertEqual([item["shell"] for item in shells], ["druga", "main"])
        self.assertTrue(all(item["alive"] and not item["busy"] for item in shells))


def decimal_comma_available() -> bool:
    """Czy host ma ustawienia regionalne pl_PL, w których `EPOCHREALTIME` ma przecinek."""
    probe = subprocess.run(["bash", "--noprofile", "--norc", "-c", "printf '%s' \"$EPOCHREALTIME\""], capture_output=True, text=True,
                           env=dict(os.environ, LC_ALL="pl_PL.UTF-8"), check=False)
    return "," in probe.stdout


@unittest.skipUnless(decimal_comma_available(), "brak ustawień regionalnych pl_PL (separator dziesiętny przecinek)")
class DecimalCommaLocaleTests(base.ShellCase):
    """Regresja: w ustawieniach regionalnych z przecinkiem `EPOCHREALTIME` zawiera `,`, co psuło arytmetykę i gubiło sygnał końca."""

    def test_epoch_microseconds_expression_is_an_integer(self):
        probe = subprocess.run(["bash", "--noprofile", "--norc", "-c", f"printf '%s' \"{shell_session.EPOCH_MICROSECONDS}\""],
                               capture_output=True, text=True, env=dict(os.environ, LC_ALL="pl_PL.UTF-8"), check=False)
        self.assertRegex(probe.stdout, r"^\d{16}$")

    def test_many_quick_commands_finish_in_the_foreground(self):
        with mock.patch.dict(os.environ, {"LC_ALL": "pl_PL.UTF-8"}):
            for index in range(30):
                result = self.run_shell(f"echo {index}")
                self.assertEqual(self.text(result), str(index))
                self.assertGreaterEqual(result["structuredContent"]["durationMs"], 0)


class BackgroundLimitTests(base.ShellCase):
    def test_background_job_applies_memory_cpu_and_nice_limits(self):
        job_id = self.background("ulimit -v; ulimit -t; nice", max_mem_mb=2048, max_cpu_s=9, nice=6)
        deadline = time.monotonic() + 60  # obciążony host opóźnia start zadania, więc test czeka na jego koniec
        out = self.text(self.job(action="output", job_id=job_id, wait_s=15, until="exit"))
        while not out.startswith("DONE") and time.monotonic() < deadline:
            out = self.text(self.job(action="output", job_id=job_id, wait_s=15, until="exit"))
        self.assertRegex(out, rf"^DONE {job_id} 0 \d+s\n{2048 * 1024}\n9\n6$")

    def test_background_job_keeps_the_session_state_with_limits(self):
        self.run_shell("zmienna=ustawiona")
        job_id = self.background('echo "$zmienna"; ulimit -v', max_mem_mb=4096)
        out = self.text(self.job(action="output", job_id=job_id, wait_s=15, until="exit"))
        self.assertRegex(out, rf"^DONE {job_id} 0 \d+s\nustawiona\n{4096 * 1024}$")

    def test_memory_limit_stops_a_greedy_background_job(self):
        job_id = self.background("python3 -c \"x = bytearray(900 * 1024 * 1024)\"", max_mem_mb=256)
        status = self.job(action="status", job_id=job_id, wait_s=20, until="exit")
        self.assertRegex(self.text(status), rf"^FAIL {job_id} [1-9]\d* ")


if __name__ == "__main__":
    unittest.main()

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
