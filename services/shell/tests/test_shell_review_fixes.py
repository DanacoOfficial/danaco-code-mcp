# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/shell/tests/test_shell_review_fixes.py
# Responsibility:   Testy regresji ustaleń przeglądu kodu programu Shell.
# Dependencies:     none
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Testy regresji ustaleń przeglądu kodu programu Shell: opcje powłoki użytkownika (`noclobber`, `IFS`), przesłonięte polecenia
wbudowane, migawka stanu (prawa, zapis tylko przez bieżącą powłokę, funkcje pomocnicze), wyścigi przejścia w tło, ponowienie zadania i maskowanie etykiety."""
from __future__ import annotations

import os
import signal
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
from danaco_shell import shell_events  # noqa: E402
from danaco_shell import tools as shell  # noqa: E402


class ReviewCase(base.ShellCase):
    def pool(self) -> shell_session.SessionPool:
        return list(shell._POOLS.values())[0]

    def state_dir(self, name: str = "main") -> Path:
        return Path(self.pool().state_dir(name))

    def kill_shell(self, name: str = "main") -> None:
        os.killpg(self.pool()._sessions[name].proc.pid, signal.SIGKILL)
        self.assertTrue(self.wait_for(lambda: not self.pool()._sessions[name].alive()))

    @staticmethod
    def wait_for(condition, seconds: float = 10.0) -> bool:
        end = time.time() + seconds
        while time.time() < end:
            if condition():
                return True
            time.sleep(0.05)
        return condition()

    def wait_file(self, name: str) -> None:
        self.assertTrue(self.wait_for((self.root / name).exists), name)


class UserShellOptionTests(ReviewCase):
    def test_noclobber_does_not_break_following_commands_or_restored_shell(self):
        self.assertEqual(self.text(self.run_shell("set -o noclobber; echo a")), "a")
        self.assertEqual(self.text(self.run_shell("echo b")), "b")
        self.kill_shell()
        self.assertIn("c", self.text(self.run_shell("echo c")))
        self.assertEqual(self.text(self.run_shell("echo d")), "d")

    def test_changed_ifs_keeps_variables_and_exports_after_restore(self):
        self.run_shell("export MOJA_EKSP=1; Y=piec; IFS=:")
        self.kill_shell()
        result = self.text(self.run_shell('echo "E=[$MOJA_EKSP] Y=[$Y]"'))
        self.assertIn("E=[1] Y=[piec]", result)

    def test_user_functions_shadowing_builtins_do_not_break_the_session(self):
        for name in ("source", "printf", "mv", "grep", "cd", "declare", "mkdir"):
            with self.subTest(name=name):
                shell._POOLS and self.pool().reset("main")
                defined = self.run_shell(f"{name}() {{ echo przechwycone-{name}; }}")
                self.assertFalse(defined.get("isError"), self.text(defined))
                after = self.run_shell("echo nastepne")
                self.assertEqual(self.text(after), "nastepne")
                self.kill_shell()
                self.assertIn("nastepne", self.text(self.run_shell("echo nastepne")))

    def test_snapshot_omits_internal_functions(self):
        self.run_shell("moja() { echo ok; }; X=1")
        text = (self.state_dir() / "state.sh").read_text()
        self.assertIn("moja ()", text)
        for name in ("__danaco_done", "__danaco_state", "__danaco_restore"):
            self.assertNotIn(name + " ()", text)


class SnapshotFileTests(ReviewCase):
    def test_state_file_is_private_even_with_open_umask(self):
        self.run_shell("umask 000; export MOJ_API_TOKEN=ghp_abcdefghijklmnopqrstuvwxyz0123456789")
        mode = (self.state_dir() / "state.sh").stat().st_mode & 0o777
        self.assertEqual(mode, 0o600)

    def test_prune_removes_stale_shell_state(self):
        self.run_shell("Z=1")
        mgr = shell.manager()
        directory = self.state_dir()
        old = time.time() - 10 * 86400
        for entry in directory.iterdir():
            os.utime(entry, (old, old))
        os.utime(directory, (old, old))
        mgr.keep_days = 1
        mgr.prune_old()
        self.assertFalse(directory.exists())

    def test_prune_keeps_fresh_shell_state(self):
        self.run_shell("Z=1")
        mgr = shell.manager()
        mgr.keep_days = 1
        mgr.prune_old()
        self.assertTrue((self.state_dir() / "state.sh").exists())

    def test_detached_old_shell_does_not_overwrite_new_snapshot(self):
        self.run_shell("V=stara")
        outcome: list = []
        thread = threading.Thread(target=lambda: outcome.append(
            self.run_shell("V=zmiana_w_tle; cd /; touch started; perl -e 'select(undef,undef,undef,5)'")))
        thread.start()
        thread.join()
        self.assertTrue(self.text(outcome[0]).startswith("BG "), self.text(outcome[0]))
        self.assertIn("/tmp", self.text(self.run_shell("V=nowa; cd /tmp; pwd")))
        self.assertTrue(self.wait_for(lambda: shell_jobs.read_json(str(self.root / "jobs" / "sess-shell" / "job-2" / "result.json"))
                                      is not None))
        self.assertIn('V="nowa"', (self.state_dir() / "state.sh").read_text())
        self.assertEqual((self.state_dir() / "cwd").read_text(), "/tmp")


class RaceTests(ReviewCase):
    def test_call_waiting_for_a_shell_that_went_to_background_keeps_state(self):
        self.run_shell("Z=zachowane; cd /tmp")
        first: list = []
        second: list = []
        # Reguła trzech sekund działa tak: A przechodzi w tło po 3 s i kończy się chwilę później; B zaczyna czekać na powłokę (najwyżej 3 s) po 1,2 s,
        # więc powłoka zwalnia się w oknie jego oczekiwania i B dostaje nową powłokę odtworzoną z migawki.
        a = threading.Thread(target=lambda: first.append(self.run_shell(f"touch {self.root}/started; perl -e 'select(undef,undef,undef,3.6)'; echo A-koniec")))
        a.start()
        self.wait_file("started")
        time.sleep(1.2)
        b = threading.Thread(target=lambda: second.append(self.run_shell("echo B-wynik $Z")))
        b.start()
        a.join()
        b.join()
        self.assertTrue(self.text(first[0]).startswith("BG "))
        self.assertFalse(second[0].get("isError"), self.text(second[0]))
        self.assertIn("B-wynik zachowane", self.text(second[0]))
        self.assertTrue((self.state_dir() / "state.sh").exists())
        self.assertIn("zachowane", self.text(self.run_shell("echo $Z")))

    def test_finish_during_hand_off_is_reported_as_background_finish(self):
        seen: list = []
        original = shell_session.ShellSession.detach

        def slow_detach(session):
            time.sleep(1.2)
            original(session)

        with mock.patch.object(shell_session.ShellSession, "detach", slow_detach), \
                mock.patch.object(shell_events, "finish_event", lambda job: seen.append(job.background)):
            # Polecenie kończy się w trakcie opóźnionego przekazania w tło (przekazanie po 3 s trwa jeszcze 1,2 s).
            result = self.run_shell("perl -e 'select(undef,undef,undef,3.6)'; echo gotowe")
            self.assertTrue(self.wait_for(lambda: bool(seen)))
        self.assertEqual(seen, [True], self.text(result))


class JobsFixTests(ReviewCase):
    def wait_finished(self, job_id: str) -> str:
        """Wiersz stanu zadania po zakończeniu; wait_s w Jobs jest ucinane do 3 s, więc czeka pętla wywołań."""
        status = ""
        for _ in range(8):
            status = self.text(self.job(action="status", job_id=job_id, wait_s=3))
            if not status.startswith("RUN"):
                break
        return status

    def test_rerun_of_a_handed_off_job_keeps_the_job_limit_and_has_no_foreground_phase(self):
        # Reguła trzech sekund: timeout_s jest limitem całego zadania w tle, więc rerun przenosi go do nowego zadania w tle (bez pierwszego planu).
        first = self.run_shell("perl -e 'select(undef,undef,undef,4)'; echo zakonczone-normalnie", timeout_s=60)
        self.assertTrue(self.text(first).startswith("BG job-1 po 3s"), self.text(first))
        self.assertTrue(self.wait_finished("job-1").startswith("DONE"))
        rerun = self.job(action="rerun", job_id="job-1")
        self.assertRegex(self.text(rerun), r"^JOB job-2$")  # Wynik przychodzi od razu (zadanie w tle), bez oczekiwania 3 s na pierwszym planie.
        meta = shell_jobs.read_json(str(self.root / "jobs" / "sess-shell" / "job-2" / "meta.json"))
        self.assertEqual((meta["timeout_s"], meta["background"], meta["rerun_of"]), (60, True, "job-1"))
        status = self.wait_finished("job-2")
        self.assertTrue(status.startswith("DONE"), status)

    def test_background_env_field_overrides_snapshot_export(self):
        self.run_shell("export TMPDIR=/z-migawki")
        job_id = self.background('echo "TMPDIR=$TMPDIR"', env={"TMPDIR": "/z-pola-env"})
        out = self.text(self.job(action="output", job_id=job_id, wait_s=3, until="exit"))
        self.assertIn("TMPDIR=/z-pola-env", out)

    def test_missing_result_file_gets_a_fallback_with_the_signal_code(self):
        self.run_shell("__danaco_done() { printf 'done %s %s\\n' \"$2\" \"$1\" >&3; }")
        result = self.run_shell("echo hi")
        text = self.text(result)
        self.assertNotIn("EXIT None", text)
        self.assertIn("result.json", text)

    def test_tool_description_names_nounset_among_shell_ending_options(self):
        self.assertIn("set -u", shell.TOOLS["Bash"].description)

    def test_label_is_masked_in_notification_digest_and_preview(self):
        secret = "ghp_abcdefghijklmnopqrstuvwxyz0123456789"
        recorded: list = []
        with mock.patch.object(shell.mcp_notify, "log", lambda level, logger, text: recorded.append(text)):
            job_id = self.background("true", label=f"deploy {secret}")
            self.job(action="status", job_id=job_id, wait_s=3)
            self.assertTrue(self.wait_for(lambda: bool(recorded)))
        self.assertFalse([text for text in recorded if secret in text], recorded)
        job = shell.manager().get(job_id)
        events: list = []
        with mock.patch.object(shell.preview, "emit", lambda *args, **kwargs: events.append(kwargs)):
            shell.emit_process(job, "Bash", "ok")
        self.assertTrue(events)
        self.assertNotIn(secret, events[0]["summary"])


class StartFailureTests(unittest.TestCase):
    def test_failed_start_does_not_leak_descriptors(self):
        import tempfile
        def descriptors() -> dict[str, str]:
            links = {}
            for name in os.listdir("/proc/self/fd"):
                try:
                    links[name] = os.readlink(f"/proc/self/fd/{name}")
                except OSError:
                    continue
            return links

        with tempfile.TemporaryDirectory() as directory:
            before = descriptors()
            for _ in range(5):
                with self.assertRaises(OSError):
                    shell_session.ShellSession("t", directory, dict(os.environ), "/nie/istnieje")
            # W pełnym przebiegu wątki zadań z innych testów otwierają i zamykają własne pliki; wyciek tej klasy to pliki
            # katalogu stanu (shell.log) albo potok sygnałów, które nie znikają po chwili.
            deadline = time.monotonic() + 3
            while True:
                leaked = {fd: link for fd, link in descriptors().items()
                          if before.get(fd) != link and (link.startswith(os.path.realpath(directory)) or link.startswith("pipe:"))}
                if not leaked or time.monotonic() > deadline:
                    break
                time.sleep(0.1)
            self.assertEqual(leaked, {})


if __name__ == "__main__":
    unittest.main()

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
