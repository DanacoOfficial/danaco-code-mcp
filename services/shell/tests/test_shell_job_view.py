# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/shell/tests/test_shell_job_view.py
# Responsibility:   `Jobs`.
# Dependencies:     none
# Author:           Danaco Official
# Version:          1.0.0, 2026-12-05
# License:          see the LICENSE file or https://www.danaco-group.pl
"""`Jobs`: akcja `wait_any`, pole `progress_regex`, postęp oczekiwania, zasoby `danaco://job/...` i `danaco://jobs`,
subskrypcja stanu zadania oraz odnośniki wyniku. Serwer działa po stdio w osobnym procesie."""
from __future__ import annotations

import json
import re
import sys
import tempfile
import time
import unittest
from pathlib import Path

TESTS = Path(__file__).resolve().parent
ROOT = TESTS.parents[2]
for entry in ("packages/core/src", "services/shell/src"):
    sys.path.insert(0, str(ROOT / entry))
sys.path.insert(0, str(TESTS))

from danaco_shell import jobs as shell_jobs  # noqa: E402
from danaco_shell import tools as SHELL  # noqa: E402
from test_shell_progress import FAST, PERCENT_REGEX, StdioServer, progress_texts, text_of  # noqa: E402

PERCENT_COMMAND = "for i in 1 2 3; do echo $((i*30))%; perl -e 'select(undef,undef,undef,0.5)'; done"
JOB = "Jobs"


def blocks_of(reply: dict) -> list[dict]:
    return reply["result"]["content"]


def link_uris(reply: dict) -> list[str]:
    return [block["uri"] for block in blocks_of(reply) if block["type"] == "resource_link"]


class ViewTests(unittest.TestCase):
    def setUp(self) -> None:
        self.dir = tempfile.TemporaryDirectory(prefix="shell-view-")
        self.addCleanup(self.dir.cleanup)
        self.servers: list[StdioServer] = []
        self.addCleanup(lambda: [server.close() for server in self.servers])

    def start(self, **env: str) -> StdioServer:
        server = StdioServer(tempfile.mkdtemp(dir=self.dir.name), env)
        self.servers.append(server)
        return server

    def background(self, server: StdioServer, command: str, **extra: object) -> None:
        reply, _ = server.call("Bash", command=command, background=True, **extra)
        self.assertIn("JOB job-", text_of(reply))

    def notifications(self, server: StdioServer, method: str) -> list[dict]:
        return [m for m in server.snapshot() if m.get("method") == method]

    # Pierwszy przypadek: wait_any zwraca najwcześniej zakończone zadanie, z postępem oczekiwania.
    def test_wait_any_returns_the_first_finished_job_with_progress(self) -> None:
        server = self.start(**FAST)
        self.background(server, "perl -e 'select(undef,undef,undef,2)'")
        self.background(server, "perl -e 'select(undef,undef,undef,0.5)'; echo x")
        begin = time.monotonic()
        reply, before = server.call(JOB, token="w1", action="wait_any", wait_s=5)
        elapsed = time.monotonic() - begin
        self.assertLess(elapsed, 1.9, "Odpowiedź po zakończeniu krótszego zadania, nie po 2 s.")
        status, _ = server.call(JOB, action="status", job_id="job-2")
        self.assertEqual(text_of(reply), text_of(status))
        self.assertRegex(text_of(reply).splitlines()[-1], r"^DONE job-2 0 \d+s$")
        self.assertTrue([text for text in progress_texts(before) if re.match(r"^czekam na zakończenie · 2 w toku · \d\d:\d\d:\d\d$", text)],
                        progress_texts(before))
        server.call(JOB, action="stop", job_id="job-1")

    # Drugi przypadek dotyczy braku zadań i braku zakończenia w oknie.
    def test_wait_any_without_jobs_and_without_finish(self) -> None:
        server = self.start()
        empty, _ = server.call(JOB, action="wait_any", wait_s=1)
        self.assertFalse(empty["result"].get("isError"))
        self.assertEqual(text_of(empty).splitlines()[-1], "OK 0")
        self.assertNotIn("w toku", text_of(empty))
        self.background(server, "perl -e 'select(undef,undef,undef,5)'")
        begin = time.monotonic()
        waiting, _ = server.call(JOB, action="wait_any", wait_s=1)
        self.assertGreaterEqual(time.monotonic() - begin, 0.9)
        self.assertEqual(text_of(waiting).splitlines()[-2:], ["OK 0", "w toku: job-1"])
        server.call(JOB, action="stop", job_id="job-1")

    def test_wait_any_ignores_job_id_and_lists_running_jobs(self) -> None:
        server = self.start()
        self.background(server, "perl -e 'select(undef,undef,undef,5)'")
        self.background(server, "perl -e 'select(undef,undef,undef,5)'")
        reply, _ = server.call(JOB, action="wait_any", job_id="job-9999", wait_s=0)
        self.assertEqual(text_of(reply).splitlines()[-2:], ["OK 0", "w toku: job-1, job-2"])
        as_json, _ = server.call(JOB, action="wait_any", wait_s=0, format="json")
        self.assertEqual([item["jobId"] for item in json.loads(text_of(as_json).split("\n", 1)[-1])["jobs"]], ["job-1", "job-2"])
        for job in ("job-1", "job-2"):
            server.call(JOB, action="stop", job_id=job)

    def test_wait_any_with_a_finished_job_only_reports_nothing_running(self) -> None:
        server = self.start()
        self.background(server, "true")
        server.finish("job-1")
        reply, _ = server.call(JOB, action="wait_any", wait_s=1)
        self.assertEqual(text_of(reply).splitlines()[-1], "OK 0")

    # Trzeci przypadek: sufiks procentu występuje tylko przy jawnym progress_regex.
    def test_percent_suffix_only_with_an_explicit_regex(self) -> None:
        server = self.start(DANACO_CODE_MCP_SHELL_PROGRESS_REGEX=PERCENT_REGEX)
        self.background(server, PERCENT_COMMAND)
        time.sleep(1.0)
        plain, _ = server.call(JOB, action="status", job_id="job-1")
        with_regex, _ = server.call(JOB, action="status", job_id="job-1", progress_regex=PERCENT_REGEX)
        self.assertRegex(text_of(plain).splitlines()[-1], r"^(RUN|DONE) job-1 \S+ \d+s$", "Zmienna nie zmienia tekstu.")
        self.assertRegex(text_of(with_regex).splitlines()[-1], r" · (30|60|90) %$")
        listing, _ = server.call(JOB, action="list", progress_regex=PERCENT_REGEX)
        self.assertRegex(text_of(listing).splitlines()[-1], r"^(RUN|DONE) job-1 \S+ \d+s · (30|60|90) %$")
        plain_list, _ = server.call(JOB, action="list")
        self.assertNotIn("%", text_of(plain_list))
        server.finish("job-1")

    def test_progress_regex_leaves_the_job_file_unchanged(self) -> None:
        server = self.start()
        self.background(server, "echo 40%")
        server.finish("job-1")
        meta = next(Path(server.tmp, "jobs").glob("*/job-1/meta.json"))
        before = meta.read_text(encoding="utf-8")
        reply, _ = server.call(JOB, action="status", job_id="job-1", progress_regex=PERCENT_REGEX)
        self.assertRegex(text_of(reply).splitlines()[-1], r"^DONE job-1 0 \d+s · 40 %$")
        self.assertEqual(meta.read_text(encoding="utf-8"), before)

    def test_invalid_progress_regex_is_an_argument_error(self) -> None:
        server = self.start()
        self.background(server, "true")
        reply, _ = server.call(JOB, action="status", job_id="job-1", progress_regex="(")
        self.assertTrue(reply["result"]["isError"])
        self.assertIn("progress_regex", text_of(reply))
        server.finish("job-1")

    # Czwarty przypadek: plik postępu nie zmienia tekstu, ale trafia do session.json.
    def test_progress_file_does_not_change_the_text_but_reaches_session_json(self) -> None:
        server = self.start()
        self.background(server, 'echo "etap 2/5" > "$DANACO_CODE_MCP_SHELL_JOB_PROGRESS"; perl -e "select(undef,undef,undef,1.5)"')
        time.sleep(0.5)
        listing, _ = server.call(JOB, action="list")
        status, _ = server.call(JOB, action="status", job_id="job-1")
        self.assertRegex(text_of(listing).splitlines()[-1], r"^RUN job-1 - \d+s$")
        self.assertRegex(text_of(status).splitlines()[-1], r"^RUN job-1 - \d+s$")
        server.finish("job-1")
        last = None
        for _ in range(40):
            for path in Path(server.tmp, "activity").rglob("session.json"):
                jobs = json.loads(path.read_text(encoding="utf-8")).get("jobs") or []
                last = jobs[0].get("last_progress") if jobs else None
            if last == "etap 2/5":
                break
            time.sleep(0.1)
        self.assertEqual(last, "etap 2/5")

    # Piąty przypadek: testy sprawdzają zasoby.
    def read_resource(self, server: StdioServer, uri: str) -> dict:
        return server.request("resources/read", {"uri": uri})

    def test_resources_read_job_files_status_and_list(self) -> None:
        server = self.start()
        self.background(server, "echo alfa; echo beta >&2")
        server.finish("job-1")
        files = {kind: next(Path(server.tmp, "jobs").glob(f"*/job-1/{kind}.txt")).read_text(encoding="utf-8") for kind in ("stdout", "stderr")}
        for kind in ("stdout", "stderr"):
            reply = self.read_resource(server, f"danaco://job/job-1/{kind}")
            item = reply["result"]["contents"][0]
            self.assertEqual((item["text"], item["mimeType"]), (files[kind], "text/plain"))
        self.assertEqual(files["stdout"], "alfa\n")
        status = self.read_resource(server, "danaco://job/job-1/status")["result"]["contents"][0]["text"]
        self.assertRegex(status, r"^DONE job-1 0 \d+s$")
        self.assertIn("job-1", self.read_resource(server, "danaco://jobs")["result"]["contents"][0]["text"])
        uris = [item["uri"] for item in server.request("resources/list")["result"]["resources"]]
        self.assertIn("danaco://jobs", uris)
        for kind in ("stdout", "stderr", "status"):
            self.assertIn(f"danaco://job/job-1/{kind}", uris)
        templates = [item["uriTemplate"] for item in server.request("resources/templates/list")["result"]["resourceTemplates"]]
        self.assertIn("danaco://job/{id}/stdout", templates)

    def test_resource_errors(self) -> None:
        server = self.start()
        self.assertEqual(self.read_resource(server, "danaco://job/x/stdout")["error"]["code"], -32602)
        self.assertEqual(self.read_resource(server, "danaco://job/job-99/stdout")["error"]["code"], -32002)
        self.assertEqual(self.read_resource(server, "danaco://job/job-99/status")["error"]["code"], -32002)

    # Szósty przypadek: testy sprawdzają subskrypcję stanu zadania.
    def test_subscription_notifies_start_and_exit(self) -> None:
        server = self.start()
        uri = "danaco://job/job-1/status"
        self.assertNotIn("error", server.request("resources/subscribe", {"uri": uri}))
        self.background(server, "perl -e 'select(undef,undef,undef,0.6)'")
        server.finish("job-1")
        for _ in range(40):
            updated = self.notifications(server, "notifications/resources/updated")
            if len(updated) >= 2:
                break
            time.sleep(0.1)
        self.assertGreaterEqual(len(updated), 2)
        self.assertTrue(all(message["params"]["uri"] == uri for message in updated))

    def test_subscription_notifies_stall(self) -> None:
        server = self.start(DANACO_CODE_MCP_SHELL_JOBS_STALL_S="1")
        server.request("resources/subscribe", {"uri": "danaco://job/job-1/status"})
        self.background(server, "perl -e 'select(undef,undef,undef,3)'")
        server.finish("job-1")
        time.sleep(0.8)
        self.assertGreaterEqual(len(self.notifications(server, "notifications/resources/updated")), 3, "start, STALL i koniec")

    def test_no_notification_without_subscription(self) -> None:
        server = self.start()
        self.background(server, "true")
        server.finish("job-1")
        time.sleep(0.6)
        self.assertEqual(self.notifications(server, "notifications/resources/updated"), [])

    # Siódmy przypadek: testy sprawdzają odnośniki.
    def test_results_carry_job_links(self) -> None:
        server = self.start()
        self.background(server, "echo tlo")
        server.finish("job-1")
        triple = [f"danaco://job/job-1/{kind}" for kind in ("stdout", "stderr", "status")]
        status, _ = server.call(JOB, action="status", job_id="job-1")
        self.assertEqual([block["type"] for block in blocks_of(status)], ["text", "resource_link", "resource_link", "resource_link"])
        self.assertEqual(link_uris(status), triple)
        output, _ = server.call(JOB, action="output", job_id="job-1")
        self.assertEqual(link_uris(output), triple)
        listing, _ = server.call(JOB, action="list")
        self.assertEqual(link_uris(listing), ["danaco://jobs", "danaco://job/job-1/status"])
        rerun, _ = server.call(JOB, action="rerun", job_id="job-1")
        self.assertEqual(link_uris(rerun), [f"danaco://job/job-2/{kind}" for kind in ("stdout", "stderr", "status")])
        server.finish("job-2")
        stop, _ = server.call(JOB, action="stop", job_id="job-1")
        self.assertEqual(link_uris(stop), ["danaco://job/job-1/status"])
        purge, _ = server.call(JOB, action="purge")
        self.assertEqual(link_uris(purge), ["danaco://jobs"])

    def test_wait_any_result_carries_job_links(self) -> None:
        server = self.start()
        self.background(server, "perl -e 'select(undef,undef,undef,0.3)'")
        reply, _ = server.call(JOB, action="wait_any", wait_s=5)
        self.assertEqual(link_uris(reply), [f"danaco://job/job-1/{kind}" for kind in ("stdout", "stderr", "status")])

    def test_links_off_means_no_blocks(self) -> None:
        server = self.start(DANACO_CODE_MCP_CORE_RESULT_LINKS="0")
        self.background(server, "true")
        server.finish("job-1")
        reply, _ = server.call(JOB, action="status", job_id="job-1")
        self.assertEqual([block["type"] for block in blocks_of(reply)], ["text"])

    def test_resources_off_falls_back_to_file_links(self) -> None:
        server = self.start(DANACO_CODE_MCP_CORE_RESOURCES="0")
        self.background(server, "true")
        server.finish("job-1")
        reply, _ = server.call(JOB, action="status", job_id="job-1")
        self.assertTrue(all(uri.startswith("file://") for uri in link_uris(reply)))

    # Ósmy przypadek: testy sprawdzają postęp czekania w status.
    def test_status_wait_reports_progress(self) -> None:
        server = self.start(**FAST)
        self.background(server, "perl -e 'select(undef,undef,undef,2)'")
        reply, before = server.call(JOB, token="w2", action="status", job_id="job-1", wait_s=3)
        self.assertRegex(text_of(reply).splitlines()[-1], r"^DONE job-1 0 ")
        found = [text for text in progress_texts(before) if re.match(r"^job-1 · czekam na zakończenie · \d\d:\d\d:\d\d$", text)]
        self.assertGreaterEqual(len(found), 1, progress_texts(before))

    def test_wait_for_and_output_wait_describe_what_they_wait_for(self) -> None:
        server = self.start(**FAST)
        self.background(server, "perl -e 'select(undef,undef,undef,1)'; echo gotowe")
        _reply, before = server.call(JOB, token="w3", action="output", job_id="job-1", wait_for="got.we", wait_s=5)
        self.assertTrue([text for text in progress_texts(before) if text.startswith("job-1 · czekam na /got.we/ · ")], progress_texts(before))
        self.background(server, "perl -e 'select(undef,undef,undef,1)'")
        _reply, before = server.call(JOB, token="w4", action="output", job_id="job-2", wait_s=3)
        self.assertTrue([text for text in progress_texts(before) if text.startswith("job-2 · czekam na wyjście · ")], progress_texts(before))

    def test_wait_progress_adds_the_percent(self) -> None:
        server = self.start(**FAST)
        self.background(server, PERCENT_COMMAND, progress_regex=PERCENT_REGEX)
        _reply, before = server.call(JOB, token="w5", action="status", job_id="job-1", wait_s=5)
        self.assertTrue([text for text in progress_texts(before) if re.search(r"czekam na zakończenie · \d\d:\d\d:\d\d · \d+ %$", text)],
                        progress_texts(before))


class PureTests(unittest.TestCase):
    def test_job_uri_and_resource_job_reject_foreign_ids(self) -> None:
        self.assertEqual(SHELL.job_uri("job-3", "status"), "danaco://job/job-3/status")
        with self.assertRaises(ValueError):
            SHELL.resource_job({"id": "x"})
        with self.assertRaises(ValueError):
            SHELL.resource_job({"id": "job-1/../x"})

    def test_actions_keep_the_old_values_and_add_wait_any(self) -> None:
        self.assertEqual(SHELL.ACTIONS[:6], ("status", "output", "stop", "list", "rerun", "purge"))
        self.assertEqual(SHELL.ACTIONS[6:], ("wait_any", "shells"))

    def test_wait_any_of_the_manager_returns_the_earliest_finished(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            manager = shell_jobs.JobManager(directory, "s")
            first = shell_jobs.Job(job_id="job-1", directory=f"{directory}/a", session="s", command="x", cwd=directory, started=1.0,
                                   result={"exitCode": 0, "ended": 20.0})
            second = shell_jobs.Job(job_id="job-2", directory=f"{directory}/b", session="s", command="x", cwd=directory, started=2.0,
                                    result={"exitCode": 0, "ended": 10.0})
            running = shell_jobs.Job(job_id="job-3", directory=f"{directory}/c", session="s", command="x", cwd=directory, started=time.time(),
                                     runner_pid=1)
            self.assertIs(manager.wait_any([first, second, running], 0), second)
            self.assertIsNone(manager.wait_any([], 0))


if __name__ == "__main__":
    unittest.main()

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
