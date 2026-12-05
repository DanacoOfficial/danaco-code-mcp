# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           packages/core/tests/test_activity.py
# Responsibility:   Testy activity.py.
# Dependencies:     none
# Author:           Danaco Official
# Version:          1.0.0, 2026-12-05
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Testy activity.py: digest po polsku, wiersz czytelny, dziennik activity.jsonl i activity.md (O_APPEND, seq, retencja)."""
from __future__ import annotations

import json
import os
import re
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from danaco_core import activity

ROW_RE = re.compile(r"^\d{2}:\d{2}:\d{2}Z (?:OK {8}|BEZ ZMIAN |BŁĄD {6}|ODMOWA {4}|LIMIT {5}|W TOKU {4}|KOD(?: \d+)? *|ZATRZYMANO) "
                    r"[a-z_]+ *\S.* — .+$")


class ActivityTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(os.path.realpath(self.tmp.name))
        self.env = mock.patch.dict(os.environ, {"DANACO_CODE_MCP_CORE_RESULTS_DIR": str(self.root / "out"),
                                                "DANACO_CODE_MCP_CORE_AUDIT_FILE": str(self.root / "audit.jsonl")})
        self.env.start()
        for name in ("DANACO_CODE_MCP_CORE_ACTIVITY_LEVEL", "DANACO_CODE_MCP_CORE_ACTIVITY_VIEW", "DANACO_CODE_MCP_CORE_ENABLED",
                     "DANACO_CODE_MCP_CORE_ACTIVITY_KEEP_DAYS"):
            os.environ.pop(name, None)
        activity._PRUNED["done"] = True

    def tearDown(self) -> None:
        self.env.stop()
        self.tmp.cleanup()

    def session_files(self, session="s1"):
        base = self.root / "out" / session
        return base / "activity.jsonl", base / "activity.md"

    def test_plural_and_duration_in_polish(self):
        forms = [activity.plural(n, "plik", "pliki", "plików") for n in (1, 2, 5, 12, 22, 112, 0)]
        self.assertEqual(forms, ["plik", "pliki", "plików", "plików", "pliki", "plików", "plików"])
        self.assertEqual([activity.format_duration(ms) for ms in (200, 38000, 252000, 3720000)],
                         ["0,2 s", "38,0 s", "4 min 12 s", "1 h 2 min"])

    def test_digest_templates_in_polish_without_content(self):
        self.assertEqual(activity.digest_for("danaco_read", {"lines": 120, "first": 1, "last": 120}), "Odczytano 120 wierszy (zakres 1–120)")
        self.assertEqual(activity.digest_for("danaco_grep", {"matches_total": 37, "files_matched": 5}), "37 trafień w 5 plikach")
        self.assertEqual(activity.digest_for("danaco_glob", {"total": 212}), "212 plików")
        self.assertEqual(activity.digest_for("danaco_edit", {"replacements": 2, "added": 5, "removed": 3, "sha8": "1a2b3c4d"}),
                         "Edytowano: 2 zamiany (+5 −3), sha 1a2b3c4d")
        self.assertEqual(activity.digest_for("danaco_write", {"bytes": 1204, "added": 40, "removed": 3, "sha8": "aabbccdd"}),
                         "Zapisano 1204 B (+40 −3), sha aabbccdd")
        self.assertEqual(activity.digest_for("danaco_shell", {"exitCode": 0, "output_lines": 128}), "Kod 0, 128 wierszy wyjścia")
        self.assertEqual(activity.digest_for("danaco_read", {}, "unchanged"), "Plik bez zmian od odczytu")
        self.assertEqual(activity.digest_for("danaco_read", {"error": {"code": "protected_path", "message": "x"}}, "denied"),
                         "Ścieżka chroniona")

    def test_digest_is_masked_clipped_and_noted(self):
        text = activity.digest_for("danaco_shell", {"exitCode": 0}, note="Wdrożenie z Authorization: Bearer abcdefghijkl123")
        self.assertIn("[ZAMASKOWANO]", text)
        with mock.patch.dict(os.environ, {"DANACO_CODE_MCP_CORE_DIGEST_MAX_CHARS": "40"}):
            self.assertLessEqual(len(activity.digest_for("danaco_x", {"digest": "a" * 500})), 40)

    def test_row_matches_grammar_and_layout(self):
        event = activity.make_event("s1", "danaco_edit", "write", "ok", "src/a.py", "Edytowano: 2 zamiany", elapsed_ms=200)
        row = activity.format_row(dict(event, ts="2026-11-03T05:12:01Z"))
        self.assertEqual(row, "05:12:01Z OK         edit          src/a.py — Edytowano: 2 zamiany [0,2 s]")
        self.assertRegex(row, ROW_RE)
        for status, label in activity.STATUS_LABELS.items():
            line = activity.format_row(dict(event, status=status, ts="2026-11-03T05:12:01Z"))
            self.assertRegex(line, ROW_RE, status)
            self.assertEqual(line[10:20], f"{label:<10}")

    def test_tool_column_is_thirteen_wide_and_holds_the_name_without_prefix(self):
        names = ("read", "glob", "grep", "write", "edit", "notebook_edit", "stat", "shell", "shell_job", "web_fetch", "task_create",
                 "task_get", "task_list", "task_update", "report", "programs_search", "programs_catalog", "programs_describe",
                 "programs_run", "vm_catalog", "agent_start", "agent_result", "agent_send", "agent_stop", "agent_list")
        for name in names:
            with self.subTest(tool=name):
                event = activity.make_event("s1", f"danaco_{name}", "read", "ok", "cel", "Opis", elapsed_ms=200)
                self.assertEqual(event["tool"], name)
                row = activity.format_row(dict(event, ts="2026-11-03T05:12:01Z"))
                self.assertEqual(row[21:34], f"{name[:13]:<13}")  # Kolumna po `<HH:MM:SS>Z <STATUS:10> `.
                self.assertNotIn("danaco_", row[:34])

    def test_exited_and_stopped_statuses_are_not_errors(self):
        exited = activity.make_event("s1", "danaco_shell_job", "exec", "exited", "job-2", "Zadanie testy zakończone z kodem 1, 4,2 s",
                                     elapsed_ms=4200, detail=["FAILED tests/test_a.py::test_b"], exit_code=1)
        self.assertEqual((exited["status"], exited["exit_code"]), ("exited", 1))
        self.assertEqual(activity.format_row(dict(exited, ts="2026-11-03T05:12:01Z")).split("\n"),
                         ["05:12:01Z KOD 1      shell_job     job-2 — Zadanie testy zakończone z kodem 1, 4,2 s [4,2 s]",
                          "  > FAILED tests/test_a.py::test_b"])
        stopped = activity.make_event("s1", "danaco_shell_job", "exec", "stopped", "job-3", "Zadanie serwer zatrzymane po 7,1 s",
                                      elapsed_ms=7100, detail=["ignorowane"], exit_code=143)
        self.assertNotIn("exit_code", stopped)
        self.assertNotIn("detail", stopped)
        self.assertEqual(activity.format_row(dict(stopped, ts="2026-11-03T05:12:02Z")),
                         "05:12:02Z ZATRZYMANO shell_job     job-3 — Zadanie serwer zatrzymane po 7,1 s [7,1 s]")
        ok = activity.make_event("s1", "danaco_shell_job", "exec", "ok", "job-1", "x", exit_code=0)
        self.assertNotIn("exit_code", ok)

    def test_row_limited_to_200_chars_with_detail_only_for_failures(self):
        event = activity.make_event("s1", "danaco_shell", "exec", "error", "make build " + "x" * 400, "Kod 2 " + "y" * 400,
                                    elapsed_ms=38000, detail=["make: *** [all] Error 2", "b", "c", "d", "e"])
        rows = activity.format_row(event).split("\n")
        self.assertLessEqual(max(len(r) for r in rows), 200)
        self.assertEqual(rows[1], "  > make: *** [all] Error 2")
        self.assertEqual(len(rows), 4)  # DETAIL_LINES=3.
        ok = activity.make_event("s1", "danaco_shell", "exec", "ok", "ls", "Kod 0", detail=["ignorowane"])
        self.assertNotIn("detail", ok)

    def test_record_appends_jsonl_and_md_with_monotonic_seq(self):
        for number in range(3):
            activity.record(activity.make_event("s1", "danaco_read", "read", "ok", f"f{number}", "Odczytano 1 wiersz", elapsed_ms=5))
        jsonl, markdown = self.session_files()
        events = [json.loads(line) for line in jsonl.read_text(encoding="utf-8").splitlines()]
        self.assertEqual([e["seq"] for e in events], [1, 2, 3])
        self.assertTrue(all(e["v"] == 1 and e["tool"] == "read" and e["kind"] == "read" for e in events))
        rows = markdown.read_text(encoding="utf-8").splitlines()
        self.assertEqual(rows.pop(0), "Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official")
        self.assertEqual(len(rows), 3)
        self.assertTrue(all(ROW_RE.match(r) for r in rows))
        self.assertEqual(jsonl.stat().st_mode & 0o007, 0)

    def test_web_digest_uses_bytes_below_one_kilobyte(self):
        self.assertEqual(activity.digest_for("danaco_web_fetch", {"bytes": 312, "http_status": 200}), "Pobrano 312 B (200)")
        self.assertEqual(activity.digest_for("danaco_web_fetch", {"bytes": 0}), "Pobrano 0 B")
        self.assertEqual(activity.digest_for("danaco_web_fetch", {"bytes": 38000}), "Pobrano 37 KB")

    def test_event_with_long_ref_stays_valid_json_within_limit(self):
        activity.record(activity.make_event("s1", "danaco_read", "read", "ok", "t", "d", ref="/ścieżka/" + "ż" * 2000, note="n" * 150))
        raw = self.session_files()[0].read_bytes()
        self.assertLessEqual(len(raw), 1000)
        self.assertEqual(json.loads(raw)["tool"], "read")
        self.assertEqual(len(list(activity.iter_events("s1"))), 1)

    def test_json_line_limited_to_1000_bytes(self):
        activity.record(activity.make_event("s1", "danaco_shell", "exec", "error", "t" * 300, "d" * 300,
                                            detail=["z" * 190, "z" * 190, "z" * 190]))
        line = self.session_files()[0].read_bytes()
        self.assertLessEqual(len(line), 1000)
        json.loads(line)

    def test_level_gating(self):
        read = activity.make_event("s1", "danaco_read", "read", "ok", "a", "x")
        write = activity.make_event("s1", "danaco_write", "write", "ok", "a", "x")
        denied = activity.make_event("s1", "danaco_read", "read", "denied", "a", "x")
        with mock.patch.dict(os.environ, {"DANACO_CODE_MCP_CORE_ACTIVITY_LEVEL": "mutations"}):
            self.assertEqual([activity.should_record(e) for e in (read, write, denied)], [False, True, True])
        with mock.patch.dict(os.environ, {"DANACO_CODE_MCP_CORE_ACTIVITY_LEVEL": "off"}):
            self.assertEqual([activity.should_record(e) for e in (read, write, denied)], [False, False, False])
        self.assertTrue(activity.should_record(read))  # Domyślnie rejestrowane są wszystkie zdarzenia.
        with mock.patch.dict(os.environ, {"DANACO_CODE_MCP_CORE_ENABLED": "0"}):
            self.assertFalse(activity.should_record(write))

    def test_parallel_writers_keep_unique_seq_and_whole_lines(self):
        def work(index):
            for _ in range(10):
                activity.record(activity.make_event("s1", "danaco_read", "read", "ok", f"t{index}", "Odczytano 1 wiersz"))
        threads = [threading.Thread(target=work, args=(i,)) for i in range(4)]
        [t.start() for t in threads]
        [t.join() for t in threads]
        events = [json.loads(line) for line in self.session_files()[0].read_text(encoding="utf-8").splitlines()]
        self.assertEqual(sorted(e["seq"] for e in events), list(range(1, 41)))

    def test_iter_events_skips_corrupt_lines(self):
        activity.record(activity.make_event("s1", "danaco_read", "read", "ok", "a", "x"))
        with open(self.session_files()[0], "a", encoding="utf-8") as stream:
            stream.write("nie-json\n")
        self.assertEqual(len(list(activity.iter_events("s1"))), 1)
        self.assertEqual(list(activity.iter_events("brak")), [])

    def test_retention_removes_only_old_activity_files(self):
        activity.record(activity.make_event("old", "danaco_read", "read", "ok", "a", "x"))
        activity.record(activity.make_event("new", "danaco_read", "read", "ok", "a", "x"))
        saved = self.root / "out" / "old" / "files"
        saved.mkdir()
        (saved / "result.txt").write_text("zostaje", encoding="utf-8")
        old = time.time() - 30 * 86400
        for name in ("activity.jsonl", "activity.md"):
            os.utime(self.root / "out" / "old" / name, (old, old))
        activity._PRUNED["done"] = False
        activity.prune_once()
        self.assertFalse((self.root / "out" / "old" / "activity.jsonl").exists())
        self.assertTrue((saved / "result.txt").exists())
        self.assertTrue((self.root / "out" / "new" / "activity.jsonl").exists())


if __name__ == "__main__":
    unittest.main()

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
