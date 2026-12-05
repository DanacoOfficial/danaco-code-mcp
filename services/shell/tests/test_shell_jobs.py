# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/shell/tests/test_shell_jobs.py
# Responsibility:   Testy jednostkowe `shell_jobs.py` — działają bez `mcp_core` (moduł zadań powłoki, czyszczenie wyjścia, tryby wyjścia).
# Dependencies:     none
# Author:           Danaco Official
# Version:          1.0.0, 2026-12-05
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Testy jednostkowe `shell_jobs.py` — działają bez `mcp_core` (moduł zadań powłoki, czyszczenie wyjścia, tryby wyjścia).

Zadania uruchamiają prawdziwe procesy (`bash`, runner `shell_jobs.py run`) w katalogu tymczasowym; po każdym teście
niezakończone zadania są zatrzymywane.
"""
from __future__ import annotations

import os
import re
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[3]
for entry in ("packages/core/src", "services/shell/src"):
    sys.path.insert(0, str(ROOT / entry))

from danaco_shell import jobs as sj  # noqa: E402

BASE_ENV = {"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "LC_ALL": "C"}


class CleaningTests(unittest.TestCase):
    def test_strip_ansi_removes_colors_cursor_and_title(self):
        raw = "\x1b[31mczerwony\x1b[0m \x1b[2K\x1b[1Gwiersz \x1b]0;tytuł\x07koniec\x1b(B"
        self.assertEqual(sj.strip_ansi(raw), "czerwony wiersz koniec")
        self.assertEqual(sj.strip_ansi("bez sekwencji"), "bez sekwencji")

    def test_collapse_cr_keeps_last_version_of_redrawn_line(self):
        bar = "pobieranie 10%\rpobieranie 55%\rpobieranie 100%\nkoniec\n"
        self.assertEqual(sj.collapse_cr(bar), "pobieranie 100%\nkoniec\n")
        self.assertEqual(sj.collapse_cr("abcdef\rxy\n"), "xycdef\n")  # Nadpisanie początku działa jak w terminalu.
        self.assertEqual(sj.collapse_cr("a\r\nb\r\n"), "a\nb\n")  # CRLF to zwykły koniec wiersza.
        self.assertEqual(sj.collapse_cr("tekst bez cr"), "tekst bez cr")

    def test_collapse_repeats_marks_runs_and_ignores_blank_lines(self):
        self.assertEqual(sj.collapse_repeats("a\na\na\nb\nc\nc"), "a (×3)\nb\nc (×2)")
        self.assertEqual(sj.collapse_repeats("x\n\n\n\ny"), "x\n\n\n\ny")
        self.assertEqual(sj.collapse_repeats("a\nb\na"), "a\nb\na")

    def test_clean_text_applies_enabled_steps_only(self):
        raw = "\x1b[32mok\x1b[0m\nok\n10%\r20%\r30%\n"
        self.assertEqual(sj.clean_text(raw), "ok (×2)\n30%\n")
        self.assertEqual(sj.clean_text(raw, repeats=False), "ok\nok\n30%\n")
        self.assertIn("\x1b[32m", sj.clean_text(raw, ansi=False))
        self.assertIn("\r", sj.clean_text(raw, cr=False))

    def test_compact_duration_uses_one_decimal_and_sub_tenth_marker(self):
        self.assertEqual(sj.format_duration_compact(10), "<0.1s")
        self.assertEqual(sj.format_duration_compact(400), "0.4s")
        self.assertEqual(sj.format_duration_compact(252000), "252.0s")


class HeadTailTests(unittest.TestCase):
    def test_short_text_is_not_cut(self):
        self.assertEqual(sj.split_head_tail("a\nb", 100), ("a\nb", "", 0))

    def test_head_is_three_eighths_and_tail_five_eighths(self):
        text = "\n".join(f"wiersz {i:04d}" for i in range(1000))
        head, tail, omitted = sj.split_head_tail(text, 800)
        self.assertTrue(text.startswith(head))
        self.assertTrue(text.endswith(tail))
        self.assertLessEqual(len(head), 300)
        self.assertLessEqual(len(tail), 500)
        self.assertGreater(len(head), 200)   # Głowa to ok. 3/8 limitu.
        self.assertGreater(len(tail), 350)   # Ogon to ok. 5/8 limitu.
        self.assertEqual(omitted, 1000 - head.count("\n") - 1 - tail.count("\n") - 1)

    def test_cuts_on_line_boundaries(self):
        text = "\n".join(f"linia-{i}" for i in range(200))
        head, tail, _ = sj.split_head_tail(text, 100)
        for part in (head, tail):
            for line in part.split("\n"):
                self.assertRegex(line, r"^linia-\d+$")

    def test_head_only_and_tail_only_ratios(self):
        text = "\n".join(f"w{i}" for i in range(300))
        head, tail, _ = sj.split_head_tail(text, 60, 1.0)
        self.assertEqual(tail, "")
        self.assertTrue(text.startswith(head))
        head, tail, _ = sj.split_head_tail(text, 60, 0.0)
        self.assertEqual(head, "")
        self.assertTrue(text.endswith(tail))


class SelectionTests(unittest.TestCase):
    def test_filter_text_with_context_separates_segments(self):
        text = "a\nb\nERR 1\nc\nd\ne\nf\nERR 2\ng"
        self.assertEqual(sj.filter_text(text, re.compile("ERR"), 1), "b\nERR 1\nc\n--\nf\nERR 2\ng")
        self.assertEqual(sj.filter_text(text, re.compile("ERR"), 0), "ERR 1\nERR 2")

    def test_error_lines(self):
        lines = sj.error_lines("ok\nFATAL: x\nzwykły\nbash: foo: command not found\nTraceback follows:")
        self.assertEqual(len(lines), 3)

    def test_percent_from_progress_then_output(self):
        self.assertEqual(sj.percent_from("krok 3\n42%\n", "99%"), 42.0)
        self.assertEqual(sj.percent_from("", "pobrano 12.5% pliku"), 12.5)
        self.assertIsNone(sj.percent_from("", "bez liczby"))
        self.assertIsNone(sj.percent_from("150%"))


class StreamTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = os.path.join(self.tmp.name, "out.txt")

    def tearDown(self):
        self.tmp.cleanup()

    def write(self, data: bytes, mode: str = "wb"):
        with open(self.path, mode) as stream:
            stream.write(data)

    def test_read_chunk_returns_only_complete_lines_while_running(self):
        self.write("pierwszy\ndrugi\nnieskoń".encode())
        text, offset = sj.read_chunk(self.path, 0, 1000, final=False)
        self.assertEqual(text, "pierwszy\ndrugi\n")
        self.write(b"czony\n", "ab")
        text, offset2 = sj.read_chunk(self.path, offset, 1000, final=False)
        self.assertEqual(text, "nieskończony\n")
        self.assertEqual(offset2, os.path.getsize(self.path))

    def test_read_chunk_final_returns_unterminated_tail(self):
        self.write(b"a\nbez nowego wiersza")
        text, _ = sj.read_chunk(self.path, 0, 1000, final=True)
        self.assertEqual(text, "a\nbez nowego wiersza")

    def test_read_chunk_waits_for_first_newline(self):
        self.write(b"jeszcze bez nowego wiersza")
        self.assertEqual(sj.read_chunk(self.path, 0, 1000, final=False), ("", 0))

    def test_cursor_round_trip_and_rejection(self):
        self.assertEqual(sj.parse_cursor(sj.format_cursor(12, 3)), (12, 3))
        for bad in ("", "12", "a.b", "1.2.3", "-1.2"):
            with self.assertRaises(ValueError):
                sj.parse_cursor(bad)

    def test_file_lines_and_newlines(self):
        self.write(b"a\nb\nc")
        self.assertEqual(sj.file_lines(self.path), 3)
        self.write(b"a\nb\n")
        self.assertEqual(sj.file_lines(self.path), 2)
        self.write(b"")
        self.assertEqual(sj.file_lines(self.path), 0)

    def test_read_window_skips_middle_of_huge_output(self):
        self.write(b"".join(b"linia %07d\n" % i for i in range(600000)))
        text, offset, skipped = sj.read_window(self.path, 0, True, cap=2 * 1024 * 1024)
        self.assertGreater(skipped, 100000)
        self.assertTrue(text.startswith("linia 0000000\n"))
        self.assertTrue(text.rstrip("\n").endswith("linia 0599999"))
        self.assertEqual(offset, os.path.getsize(self.path))
        self.assertLess(len(text), 2 * 1024 * 1024 + 100)


class ComposeOutputTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.out = os.path.join(self.tmp.name, "stdout.txt")
        self.err = os.path.join(self.tmp.name, "stderr.txt")
        Path(self.out).write_text("", encoding="utf-8")
        Path(self.err).write_text("", encoding="utf-8")

    def tearDown(self):
        self.tmp.cleanup()

    def compose(self, stdout="", stderr="", merged=False, offsets=(0, 0), final=True, **options):
        Path(self.out).write_text(stdout, encoding="utf-8")
        Path(self.err).write_text(stderr, encoding="utf-8")
        return sj.compose_output(self.out, self.err, merged, sj.OutputOptions(**options), offsets=offsets, final=final)

    def test_auto_combines_stdout_then_stderr_and_cleans(self):
        out = self.compose("\x1b[1mwyjście\x1b[0m\npasek 1%\rpasek 100%\n", "ostrzeżenie\nostrzeżenie\n")
        self.assertEqual(out.text, "wyjście\npasek 100%\nostrzeżenie (×2)")
        self.assertFalse(out.truncated)

    def test_truncation_puts_one_marker_between_head_and_tail(self):
        body = "\n".join(f"wiersz {i:05d}" for i in range(2000)) + "\n"
        out = self.compose(body, limit=600)
        self.assertTrue(out.truncated)
        lines = out.text.split("\n")
        markers = [x for x in lines if x.startswith("…[+")]
        self.assertEqual(len(markers), 1)
        self.assertRegex(markers[0], r"^…\[\+\d+L, plik=" + re.escape(self.out) + r"\]$")
        self.assertEqual(lines[0], "wiersz 00000")
        self.assertEqual(lines[-1], "wiersz 01999")
        self.assertLess(lines.index(markers[0]), len(lines) - 1)
        self.assertLessEqual(len(out.text), 600 + len(markers[0]) + 2)
        self.assertGreater(int(re.match(r"…\[\+(\d+)L", markers[0]).group(1)), 1900)

    def test_marker_names_the_file_of_the_truncated_stream(self):
        body = "\n".join(f"wiersz {i:05d}" for i in range(2000)) + "\n"
        only_err = self.compose("", body, limit=300).text
        self.assertIn(f"plik={self.err}]", only_err)
        self.assertNotIn(self.out, only_err)
        by_mode = self.compose("zwykłe\n", body, limit=300, mode="stderr").text
        self.assertIn(f"plik={self.err}]", by_mode)
        both = self.compose(body, body, limit=300).text
        self.assertIn(f"plik={self.out},{self.err}]", both)
        merged = self.compose(body, "", merged=True, limit=300).text
        self.assertIn(f"plik={self.out}]", merged)

    def test_head_and_tail_modes_keep_one_side(self):
        body = "\n".join(f"w{i:04d}" for i in range(500)) + "\n"
        head = self.compose(body, limit=100, mode="head").text.split("\n")
        self.assertEqual(head[0], "w0000")
        self.assertTrue(head[-1].startswith("…[+"))
        tail = self.compose(body, limit=100, mode="tail").text.split("\n")
        self.assertTrue(tail[0].startswith("…[+"))
        self.assertEqual(tail[-1], "w0499")

    def test_stderr_errors_summary_and_none_modes(self):
        stdout = "kompilacja\nError: brak pliku\nkrok 3\n"
        stderr = "ostrzeżenie\n"
        self.assertEqual(self.compose(stdout, stderr, mode="stderr").text, "ostrzeżenie")
        self.assertEqual(self.compose(stdout, stderr, mode="errors").text, "ostrzeżenie\nError: brak pliku")
        summary = self.compose("\n".join(f"w{i}" for i in range(30)) + "\n", "", mode="summary", summary_lines=3)
        self.assertEqual(summary.text, "w27\nw28\nw29")
        self.assertTrue(summary.truncated)
        none = self.compose(stdout, stderr, mode="none")
        self.assertEqual(none.text, "")
        self.assertEqual(none.stdout_lines, 3)
        self.assertEqual(none.stderr_lines, 1)
        self.assertEqual(none.error_count, 1)

    def test_filter_reduces_to_matching_lines_and_counts(self):
        out = self.compose("a\nZLE 1\nb\nZLE 2\n", pattern=re.compile("ZLE"))
        self.assertEqual(out.text, "ZLE 1\nZLE 2")

    def test_incremental_offsets_return_only_new_complete_lines(self):
        first = self.compose("jeden\ndwa\ntr", final=False)
        self.assertEqual(first.text, "jeden\ndwa")
        again = self.compose("jeden\ndwa\ntrzy\n", offsets=(first.stdout_offset, first.stderr_offset), final=False)
        self.assertEqual(again.text, "trzy")
        done = self.compose("jeden\ndwa\ntrzy\n", offsets=(again.stdout_offset, again.stderr_offset), final=True)
        self.assertEqual(done.text, "")
        self.assertEqual((done.stdout_offset, done.stderr_offset), (again.stdout_offset, again.stderr_offset))

    def test_merged_ignores_stderr_file(self):
        out = self.compose("razem\n", "to nie powinno wejść\n", merged=True)
        self.assertEqual(out.text, "razem")
        self.assertEqual(out.stderr_lines, 0)

    def test_repeat_collapse_can_be_disabled(self):
        self.assertEqual(self.compose("x\nx\n", repeats=False).text, "x\nx")
        self.assertEqual(self.compose("x\nx\n").text, "x (×2)")


class JobCase(unittest.TestCase):
    """Przygotowuje wspólne środowisko testu: menedżera zadań w katalogu tymczasowym i sprząta procesy."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = os.path.realpath(self.tmp.name)
        self.finished: list = []
        self.mgr = sj.JobManager(os.path.join(self.root, "jobs"), "test-session", jobs_max=3, keep_days=1, stall_s=300,
                                 on_finish=self.finished.append)
        self.jobs: list = []

    def tearDown(self):
        for job in self.jobs:
            self.mgr.refresh(job)
            if not job.finished:
                self.mgr.stop(job, "KILL", 0.2)
        self.tmp.cleanup()

    def run_job(self, command, wait=15, **kwargs):
        kwargs.setdefault("cwd", self.root)
        kwargs.setdefault("env", BASE_ENV)
        job = self.mgr.start(command, **kwargs)
        self.jobs.append(job)
        if wait:
            self.mgr.wait_done(job, wait)
        return job

    def stdout(self, job):
        return Path(job.stdout_path).read_text(encoding="utf-8")

    def wait_dead(self, pid, seconds=5):
        end = time.time() + seconds
        while time.time() < end:
            if not sj.process_alive(pid):
                return True
            time.sleep(0.05)
        return False

    def read_pid(self, name, seconds=5):
        path = os.path.join(self.root, name)
        end = time.time() + seconds
        while time.time() < end:
            if os.path.exists(path) and Path(path).read_text().strip():
                return int(Path(path).read_text().strip())
            time.sleep(0.05)
        raise AssertionError(f"brak pliku {name}")


class JobLifecycleTests(JobCase):
    def test_foreground_success_files_modes_and_state(self):
        job = self.run_job("echo wyjście; echo błąd >&2")
        self.assertEqual((job.state, job.exit_code, job.timed_out, job.signal_name), ("done", 0, False, ""))
        self.assertEqual(self.stdout(job), "wyjście\n")
        self.assertEqual(Path(job.stderr_path).read_text(encoding="utf-8"), "błąd\n")
        self.assertEqual(os.stat(job.stdout_path).st_mode & 0o777, 0o600)
        self.assertEqual(os.stat(job.stderr_path).st_mode & 0o777, 0o600)
        self.assertEqual(os.stat(job.directory).st_mode & 0o777, 0o700)
        self.assertEqual(os.stat(os.path.join(job.directory, "meta.json")).st_mode & 0o777, 0o600)
        self.assertEqual(job.job_id, "job-1")
        self.assertGreater(job.usage.get("maxrss_kb", 0), 0)
        self.assertGreaterEqual(job.duration_ms, 0)

    def test_exit_code_and_ids_increase(self):
        first = self.run_job("exit 3")
        second = self.run_job("true")
        self.assertEqual((first.state, first.exit_code), ("failed", 3))
        self.assertEqual((second.job_id, second.state), ("job-2", "done"))

    def test_signal_death_reports_signal_and_shell_style_code(self):
        job = self.run_job("kill -9 $$")
        self.assertEqual((job.signal_name, job.exit_code, job.state), ("KILL", 137, "failed"))

    def test_merge_stderr_keeps_event_order_in_one_file(self):
        job = self.run_job("echo a; echo b >&2; echo c", merge_stderr=True)
        self.assertEqual(self.stdout(job), "a\nb\nc\n")
        self.assertEqual(job.stderr_path, job.stdout_path)

    def test_stdin_text_and_file(self):
        job = self.run_job("cat", stdin_text="z tekstu\n")
        self.assertEqual(self.stdout(job), "z tekstu\n")
        source = os.path.join(self.root, "input.txt")
        Path(source).write_text("z pliku\n", encoding="utf-8")
        job = self.run_job("cat", stdin_file=source)
        self.assertEqual(self.stdout(job), "z pliku\n")
        job = self.run_job("cat; echo koniec")  # Bez stdin polecenie dostaje EOF od razu, więc się nie blokuje.
        self.assertEqual(self.stdout(job), "koniec\n")

    def test_environment_is_exactly_the_given_one(self):
        job = self.run_job("env", env={"PATH": BASE_ENV["PATH"], "TYLKO_TA": "tak"})
        names = {line.split("=", 1)[0] for line in self.stdout(job).splitlines()}
        self.assertIn("TYLKO_TA", names)
        self.assertIn("DANACO_CODE_MCP_SHELL_JOB_PROGRESS", names)
        self.assertFalse({"HOME", "DANACO_CODE_MCP_SHELL_JOBS_MAX", "DANACO_CODE_MCP_SHELL_ENABLED"} & names)

    def test_cwd_is_used_and_tracked_after_cd(self):
        sub = os.path.join(self.root, "subdir")
        os.mkdir(sub)
        job = self.run_job("cd subdir && pwd", track_cwd=True)
        self.assertEqual(self.stdout(job).strip(), sub)
        self.assertEqual(self.mgr.consume_cwd(job), sub)
        self.assertEqual(self.mgr.consume_cwd(job), "")  # Plik stanu jest jednorazowy.
        job = self.run_job("pwd", cwd=sub)
        self.assertEqual(self.stdout(job).strip(), sub)

    def test_cwd_state_roundtrip_ignores_missing_directory(self):
        self.assertEqual(self.mgr.get_cwd("/domyslny"), "/domyslny")
        self.mgr.set_cwd(self.root)
        self.assertEqual(self.mgr.get_cwd("/domyslny"), self.root)
        self.mgr.set_cwd(os.path.join(self.root, "missing"))
        self.assertEqual(self.mgr.get_cwd("/domyslny"), "/domyslny")

    def test_resource_limits_and_nice_are_applied(self):
        job = self.run_job("ulimit -v; ulimit -t; nice", limits={"max_mem_mb": 4096, "max_cpu_s": 7, "nice": 5})
        self.assertEqual(self.stdout(job).split(), [str(4096 * 1024), "7", "5"])

    def test_bad_cwd_gives_runner_failure_code_127(self):
        job = self.run_job("true", cwd=os.path.join(self.root, "missing"))
        self.assertEqual((job.state, job.exit_code), ("failed", 127))
        self.assertIn("runnerError", job.result)

    def test_progress_file_and_percent(self):
        job = self.run_job('echo 42% > "$DANACO_CODE_MCP_SHELL_JOB_PROGRESS"; perl -e "select(undef,undef,undef,30)" & wait', wait=0, background=True)
        end = time.time() + 5
        while time.time() < end and not Path(job.progress_path).read_text().strip():
            time.sleep(0.05)
        self.assertEqual(sj.percent_from(sj.tail_of(job.progress_path)), 42.0)
        self.assertEqual(os.stat(job.progress_path).st_mode & 0o777, 0o600)


class GroupKillTests(JobCase):
    def test_timeout_kills_whole_process_group_and_reports_124(self):
        started = time.time()
        job = self.run_job("perl -e 'select(undef,undef,undef,300)' & echo $! > child.pid; wait", timeout_s=1)
        child = self.read_pid("child.pid")
        self.assertLess(time.time() - started, 12)
        self.assertEqual((job.exit_code, job.timed_out, job.state), (124, True, "failed"))
        self.assertTrue(self.wait_dead(child), "proces potomny przeżył limit czasu")

    def test_timeout_escalates_to_kill_for_term_ignoring_command(self):
        job = self.run_job("trap '' TERM; perl -e 'select(undef,undef,undef,300)' & echo $! > child.pid; wait", timeout_s=1, wait=20)
        child = self.read_pid("child.pid")
        self.assertEqual((job.exit_code, job.timed_out), (124, True))
        self.assertTrue(self.wait_dead(child), "potomek ignorujący TERM przeżył limit czasu")

    def test_stop_kills_whole_group_and_marks_stopped(self):
        job = self.run_job("perl -e 'select(undef,undef,undef,300)' & echo $! > child.pid; perl -e 'select(undef,undef,undef,300)' & wait", wait=0, background=True)
        child = self.read_pid("child.pid")
        self.assertEqual(self.mgr.get(job.job_id).state, "running")
        self.mgr.stop(job, "TERM", 3)
        self.assertEqual(job.state, "stopped")
        self.assertEqual(job.signal_name, "TERM")
        self.assertTrue(self.wait_dead(child), "proces potomny przeżył stop")

    def test_stop_escalates_after_grace(self):
        job = self.run_job("trap '' TERM; perl -e 'select(undef,undef,undef,300)' & echo $! > child.pid; wait", wait=0, background=True)
        child = self.read_pid("child.pid")
        started = time.time()
        self.mgr.stop(job, "TERM", 0.5)
        self.assertEqual(job.state, "stopped")
        self.assertLess(time.time() - started, 10)
        self.assertTrue(self.wait_dead(child))

    def test_stop_on_finished_job_is_harmless(self):
        job = self.run_job("true")
        self.assertEqual(self.mgr.stop(job).state, "done")

    def test_normal_exit_does_not_kill_daemon_started_in_background(self):
        job = self.run_job("perl -e 'select(undef,undef,undef,300)' & echo $! > child.pid", wait=10)
        child = self.read_pid("child.pid")
        self.assertEqual(job.state, "done")
        self.assertTrue(sj.process_alive(child))
        os.kill(child, 9)


class JobManagerTests(JobCase):
    def test_background_job_returns_immediately_and_state_is_read_from_files(self):
        started = time.time()
        job = self.run_job("perl -e 'select(undef,undef,undef,0.6)'; echo gotowe", wait=0, background=True, label="budowa")
        self.assertLess(time.time() - started, 3)
        self.assertEqual(self.mgr.get(job.job_id).state, "running")
        self.mgr.wait_done(job, 10)
        reread = self.mgr.get(job.job_id)
        self.assertEqual((reread.state, reread.exit_code, reread.label, reread.background), ("done", 0, "budowa", True))
        self.assertEqual(self.mgr.display_state(reread), "DONE")

    def test_on_finish_callback_runs_for_each_job(self):
        job = self.run_job("true", background=True)
        end = time.time() + 5
        while time.time() < end and not self.finished:
            time.sleep(0.05)
        self.assertEqual([j.job_id for j in self.finished], [job.job_id])

    def test_jobs_max_limits_running_background_jobs_only(self):
        for _ in range(3):
            self.run_job("perl -e 'select(undef,undef,undef,300)'", wait=0, background=True)
        with self.assertRaises(sj.JobLimit):
            self.run_job("perl -e 'select(undef,undef,undef,300)'", wait=0, background=True)
        foreground = self.run_job("true")  # Pierwszy plan nie liczy się do limitu.
        self.assertEqual(foreground.state, "done")

    def test_list_returns_background_jobs_in_order(self):
        a = self.run_job("true", background=True)
        self.run_job("true")  # Polecenie działa na pierwszym planie.
        b = self.run_job("true", background=True)
        self.assertEqual([j.job_id for j in self.mgr.list_jobs(background_only=True)], [a.job_id, b.job_id])
        self.assertEqual(len(self.mgr.list_jobs()), 3)

    def test_get_rejects_foreign_or_malformed_ids(self):
        self.run_job("true")
        for bad in ("job-99", "../job-1", "job-1/../..", "", "x"):
            with self.assertRaises(sj.JobNotFound):
                self.mgr.get(bad)
        other = sj.JobManager(os.path.join(self.root, "jobs"), "other-session")
        with self.assertRaises(sj.JobNotFound):
            other.get("job-1")  # Zadania są własne dla sesji.

    def test_lost_runner_is_reported_as_lost(self):
        job = self.run_job("true")
        os.unlink(os.path.join(job.directory, "result.json"))
        fresh = sj.job_from_directory(job.directory)
        end = time.time() + 10
        while sj.process_alive(fresh.runner_pid, fresh.runner_start) and time.time() < end:
            time.sleep(0.02)  # Wynik zapisany przed końcem procesu nadzorującego; „utracone” wymaga martwego procesu.
        self.mgr.refresh(fresh)
        self.assertEqual((fresh.state, fresh.finished), ("lost", True))
        self.assertEqual(sj.STATE_LABELS[fresh.state], "FAIL")

    def test_stalled_label_after_idle_time(self):
        job = self.run_job("perl -e 'select(undef,undef,undef,300)'", wait=0, background=True)
        self.mgr.stall_s = 1
        old = time.time() - 30
        for name in ("stdout.txt", "stderr.txt", "progress"):
            os.utime(os.path.join(job.directory, name), (old, old))
        job.started = old
        self.assertEqual(self.mgr.display_state(job), "STALL")
        self.mgr.stall_s = 0
        self.assertEqual(self.mgr.display_state(job), "RUN")

    def test_purge_removes_only_finished_and_old_enough(self):
        done = self.run_job("true")
        running = self.run_job("perl -e 'select(undef,undef,undef,300)'", wait=0, background=True)
        self.assertEqual(self.mgr.purge(older_than_s=3600), 0)
        self.assertEqual(self.mgr.purge(), 1)
        self.assertFalse(os.path.exists(done.directory))
        self.assertTrue(os.path.exists(running.directory))

    def test_prune_old_removes_only_finished_jobs_older_than_keep_days(self):
        old_done = self.run_job("true")
        new_done = self.run_job("true")
        running = self.run_job("perl -e 'select(undef,undef,undef,300)'", wait=0, background=True)
        long_ago = time.time() - 3 * 86400
        result = os.path.join(old_done.directory, "result.json")
        data = sj.read_json(result)
        data["ended"] = long_ago
        sj.write_json(result, data)
        meta = os.path.join(running.directory, "meta.json")
        os.utime(meta, (long_ago, long_ago))
        self.assertEqual(self.mgr.prune_old(), 1)
        self.assertFalse(os.path.exists(old_done.directory))
        self.assertTrue(os.path.exists(new_done.directory))
        self.assertTrue(os.path.exists(running.directory))

    def test_prune_keeps_the_empty_directory_of_the_current_session(self):
        self.mgr.ensure_dirs()
        stale = os.path.join(self.mgr.jobs_dir, "stale-session")
        os.makedirs(stale)
        self.mgr.prune_old()
        self.assertTrue(os.path.isdir(self.mgr.session_dir))
        self.assertFalse(os.path.exists(stale))

    def test_start_recreates_a_session_directory_removed_meanwhile(self):
        self.mgr.ensure_dirs()
        os.rmdir(self.mgr.session_dir)
        job = self.run_job("true")
        self.assertEqual((job.job_id, job.state), ("job-1", "done"))

    def test_concurrent_starts_get_unique_ids(self):
        import threading
        ids, errors = [], []

        def start():
            try:
                ids.append(self.run_job("true", wait=0).job_id)
            except Exception as error:  # noqa: BLE001
                errors.append(error)

        threads = [threading.Thread(target=start) for _ in range(8)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        self.assertEqual(errors, [])
        self.assertEqual(len(set(ids)), 8)


class ReservationTests(JobCase):
    def test_parallel_background_starts_never_exceed_jobs_max(self):
        self.mgr.jobs_max = 2
        for _ in range(5):
            started, refused = [], []

            def start(started=started, refused=refused):
                try:
                    started.append(self.run_job("perl -e 'select(undef,undef,undef,30)'", wait=0, background=True))
                except sj.JobLimit:
                    refused.append(1)

            threads = [threading.Thread(target=start) for _ in range(8)]
            for thread in threads:
                thread.start()
            for thread in threads:
                thread.join()
            self.assertEqual((len(started), len(refused)), (2, 6))
            for job in started:
                self.mgr.stop(job, "KILL", 0.2)
            self.assertEqual(self.mgr.running_background(), [])

    def test_reserved_job_without_runner_pid_counts_as_running(self):
        job = self.run_job("perl -e 'select(undef,undef,undef,30)'", wait=0, background=True)
        meta = sj.read_json(os.path.join(job.directory, "meta.json"))
        meta.update(runner_pid=0, runner_start="")
        sj.write_json(os.path.join(job.directory, "meta.json"), meta)
        self.assertEqual([j.state for j in self.mgr.list_jobs(background_only=True)], ["running"])

    def test_runner_that_cannot_start_reports_the_reason_instead_of_hanging(self):
        broken = sj.JobManager(os.path.join(self.root, "jobs"), "test-session", python=os.path.join(self.root, "no-python"))
        job = broken.start("true", cwd=self.root, env=BASE_ENV, background=True)
        self.assertEqual((job.state, job.exit_code), ("failed", 127))
        self.assertIn("FileNotFoundError", job.runner_error)
        self.assertEqual(broken.running_background(), [])

    def test_runner_error_is_kept_in_the_result(self):
        job = self.run_job("true", cwd=os.path.join(self.root, "missing"))
        self.assertIn("missing", job.runner_error)

    def test_stdin_path_is_remembered_for_rerun(self):
        job = self.run_job("cat", stdin_text="zapamiętane\n")
        self.assertEqual(self.mgr.get(job.job_id).stdin_path, os.path.join(job.directory, "stdin.txt"))
        again = self.run_job("cat", stdin_file=self.mgr.get(job.job_id).stdin_path)
        self.assertEqual(self.stdout(again), "zapamiętane\n")


class AtomicWriteTests(unittest.TestCase):
    def test_failed_write_leaves_no_temporary_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = os.path.join(tmp, "state.json")
            with self.assertRaises(TypeError):
                sj.write_json(target, {"value": object()})
            self.assertEqual(os.listdir(tmp), [])
            sj.atomic_write(target, "first")
            sj.atomic_write(target, "second")
            self.assertEqual(Path(target).read_text(), "second")
            self.assertEqual(os.listdir(tmp), ["state.json"])
            self.assertEqual(os.stat(target).st_mode & 0o777, 0o600)


class WaitEventTests(JobCase):
    def elapsed(self, job, offsets=(0, 0), **kwargs):
        started = time.time()
        returned = self.mgr.wait_event(job, offsets, **kwargs)
        return returned, time.time() - started

    def test_wait_for_pattern_returns_match_before_job_ends(self):
        job = self.run_job("echo start; perl -e 'select(undef,undef,undef,0.4)'; echo READY; perl -e 'select(undef,undef,undef,30)'", wait=0, background=True)
        _, seconds = self.elapsed(job, timeout=10, pattern=re.compile("READY"))
        self.assertLess(seconds, 8)
        self.assertFalse(job.finished)

    def test_wait_for_pattern_beyond_the_read_cap_is_still_found(self):
        job = self.run_job("seq 1 3000; echo TARGET; perl -e 'select(undef,undef,undef,30)'", wait=0, background=True)
        with mock.patch.object(sj, "READ_CAP", 2048):
            returned, seconds = self.elapsed(job, timeout=10, pattern=re.compile("TARGET"))
        self.assertLess(seconds, 8)
        self.assertGreater(returned[0], 0)  # Trafienie leży w późniejszej porcji, a nie w pierwszych 2 KiB.

    def test_streams_are_matched_separately_by_line(self):
        job = self.run_job("printf 'partial'; echo ERR_LINE >&2; perl -e 'select(undef,undef,undef,30)'", wait=0, background=True)
        _, seconds = self.elapsed(job, timeout=10, pattern=re.compile("^ERR_LINE$"))
        self.assertLess(seconds, 8)
        self.assertFalse(job.finished)

    def test_pattern_does_not_match_across_the_stream_boundary(self):
        job = self.run_job("printf 'tail-of-stdout'; echo head-of-stderr >&2; perl -e 'select(undef,undef,undef,30)'", wait=0, background=True)
        _, seconds = self.elapsed(job, timeout=1.5, pattern=re.compile("stdouthead"))
        self.assertGreaterEqual(seconds, 1.4)

    def test_wait_until_exit_and_timeout(self):
        job = self.run_job("perl -e 'select(undef,undef,undef,0.3)'", wait=0, background=True)
        self.elapsed(job, timeout=10, until="exit")
        self.assertTrue(job.finished)
        slow = self.run_job("perl -e 'select(undef,undef,undef,30)'", wait=0, background=True)
        _, seconds = self.elapsed(slow, timeout=0.5, until="exit")
        self.assertLess(seconds, 3)
        self.assertFalse(slow.finished)

    def test_wait_until_output_returns_on_new_complete_line(self):
        job = self.run_job("perl -e 'select(undef,undef,undef,0.3)'; echo fresh; perl -e 'select(undef,undef,undef,30)'", wait=0, background=True)
        _, seconds = self.elapsed(job, timeout=10, until="output")
        self.assertLess(seconds, 8)
        out = sj.compose_output(job.stdout_path, job.stderr_path, False, sj.OutputOptions(), final=False)
        self.assertEqual(out.text, "fresh")
        _, seconds = self.elapsed(job, (out.stdout_offset, out.stderr_offset), timeout=0.4, until="output")
        self.assertGreaterEqual(seconds, 0.3)  # Po przesunięciu za wierszem czekanie kończy się czasem.

    def test_wait_without_pattern_ignores_blank_output(self):
        job = self.run_job("echo; perl -e 'select(undef,undef,undef,30)'", wait=0, background=True)
        _, seconds = self.elapsed(job, timeout=0.6, until="output")
        self.assertGreaterEqual(seconds, 0.5)


class RunnerTests(unittest.TestCase):
    def test_module_usage_message_and_runner_survives_missing_spec(self):
        import subprocess
        bad = subprocess.run([sys.executable, "-I", str(ROOT / "services" / "shell" / "src" / "danaco_shell" / "jobs.py")], capture_output=True, text=True, check=False)
        self.assertEqual(bad.returncode, 2)
        self.assertIn("Użycie", bad.stderr)
        with tempfile.TemporaryDirectory() as tmp:
            done = subprocess.run([sys.executable, "-I", str(ROOT / "services" / "shell" / "src" / "danaco_shell" / "jobs.py"), "run", tmp], capture_output=True, text=True, check=False)
            self.assertEqual(done.returncode, 0)
            result = sj.read_json(os.path.join(tmp, "result.json"))
            self.assertEqual(result["exitCode"], 127)
            self.assertIn("runnerError", result)


if __name__ == "__main__":
    unittest.main()

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
