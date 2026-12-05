# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/session/tests/test_report.py
# Responsibility:   Testy Report programu Session.
# Dependencies:     none
# Author:           Danaco Official
# Version:          1.0.0, 2026-12-05
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Testy Report programu Session: wpisy ręczne, składanie raportu z dziennika aktywności i zadań, statystyki, konfiguracja, zakresy."""
from __future__ import annotations

import os
import re
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT / "packages" / "core" / "src"), str(ROOT / "services" / "session" / "src"), str(Path(__file__).resolve().parent)]

from danaco_core import mcp_core as core
from danaco_session import report as rt
from danaco_core import preview, results_output
from danaco_session import taskfiles as tf
import server_case as base

NOW = 1_793_000_000.0
ROW_RE = re.compile(r"^\d{2}:\d{2}:\d{2}Z (?:OK {8}|BEZ ZMIAN |BŁĄD {6}|ODMOWA {4}|LIMIT {5}|W TOKU {4}|KOD(?: \d+)? *|ZATRZYMANO) "
                    r"[A-Za-z_]+ *\S.* — .+$")


def event(tool: str, kind: str, status: str, target: str, digest: str = "Wykonano", ts: str = "2026-10-26T07:00:00Z", **extra) -> dict:
    return {"v": 1, "seq": 1, "ts": ts, "session": "s", "tool": tool, "kind": kind, "phase": "end", "status": status, "target": target,
            "digest": digest, **extra}


def task(identifier: str, subject: str, status: str = "pending", **fields) -> dict:
    return {"id": identifier, "subject": subject, "status": status, "priority": "normal", "tags": [], "blockedBy": [], "blocks": [],
            "updated_at": "2026-10-26T07:00:00Z", **fields}


class ItemTests(unittest.TestCase):
    def test_clean_items_accepts_valid_entries(self):
        items = rt.clean_items([{"kind": "done", "text": "  Dodano   test "}, {"kind": "next", "text": "Wdrożenie", "ref": " PR-4 "}])
        self.assertEqual(items, [{"kind": "done", "text": "Dodano test"}, {"kind": "next", "text": "Wdrożenie", "ref": "PR-4"}])

    def test_clean_items_rejects_invalid_entries(self):
        for items in (None, [], "tekst", [{"kind": "done"}], [{"kind": "inne", "text": "x"}], [{"kind": "done", "text": " "}],
                      [{"kind": "done", "text": "x" * 501}], [{"kind": "done", "text": "x", "extra": 1}], ["x"],
                      [{"kind": "done", "text": "x"}] * 51, [{"kind": "done", "text": "x", "ref": 5}]):
            with self.subTest(items=str(items)[:40]):
                with self.assertRaises(tf.StoreError) as caught:
                    rt.clean_items(items)
                self.assertEqual(caught.exception.code, "invalid_argument")

    def test_report_log_appends_reads_and_keeps_meta(self):
        with tempfile.TemporaryDirectory() as tmp:
            log = rt.ReportLog(os.path.join(tmp, "reports"))
            self.assertEqual((log.items(), log.meta()), ([], {}))
            self.assertEqual(log.add([{"kind": "done", "text": "A"}], NOW), 1)
            log.add([{"kind": "problem", "text": "B", "ref": "x"}], NOW + 5)
            self.assertEqual([(i["kind"], i["ts"]) for i in log.items()], [("done", "2026-10-26T07:33:20Z"), ("problem", "2026-10-26T07:33:25Z")])
            log.set_meta("Tytuł", "")
            log.set_meta("", "Streszczenie")
            self.assertEqual(log.meta(), {"title": "Tytuł", "summary": "Streszczenie"})
            with open(log.items_path, "a", encoding="utf-8") as stream:
                stream.write("{broken\n")
            self.assertEqual(len(log.items()), 2)


class BuildTests(unittest.TestCase):
    def setUp(self) -> None:
        self.events = [
            event("edit", "write", "ok", "src/a.py"), event("edit", "write", "ok", "src/b.py"), event("edit", "write", "ok", "src/a.py"),
            event("shell", "exec", "ok", "pytest -q"), event("read", "read", "ok", "src/a.py"), event("task_create", "task", "ok", "1 x"),
            event("shell", "exec", "error", "make build", "Kod 2, 14 wierszy wyjścia"),
            event("shell", "exec", "error", "make build", "Kod 2, 14 wierszy wyjścia"),
            event("read", "read", "denied", "~/.ssh/id", "Ścieżka chroniona"), event("grep", "read", "unchanged", "src", "Wynik bez zmian")]
        self.tasks = [task("1", "Gotowe zadanie", "completed", done_summary="działa"), task("2", "W trakcie", "in_progress"),
                      task("3", "Czeka", "blocked", blockedBy=["2"]), task("4", "Do zrobienia", priority="high"),
                      task("5", "Zależne", blockedBy=["2"])]
        self.items = [{"kind": "done", "text": "Ręczny wpis", "ref": "PR-1"}, {"kind": "decision", "text": "Zostaje mirror"},
                      {"kind": "next", "text": "Przegląd"}, {"kind": "problem", "text": "Brak dostępu"}]

    def report(self, **kwargs) -> dict:
        return rt.build_report(self.events, self.tasks, self.items, {"title": "Raport P6", "summary": "Stan prac"}, **kwargs)

    def test_sections_collect_all_sources(self):
        sections = self.report()["sections"]
        self.assertEqual(sections["done"], ["Ręczny wpis [PR-1]", "Zadanie 1: Gotowe zadanie — działa", "edit ×3: src/a.py, src/b.py", "shell ×1: pytest -q"])
        self.assertEqual(sections["problem"], ["Brak dostępu", "shell make build: Kod 2, 14 wierszy wyjścia (×2)", "read ~/.ssh/id: Ścieżka chroniona",
                                               "Zadanie 3 zablokowane: Czeka (czeka na 2)"])
        self.assertEqual(sections["decision"], ["Zostaje mirror"])
        self.assertEqual(sections["next"], ["Przegląd", "W toku 2: W trakcie", "Do podjęcia 4: Do zrobienia"])

    def test_reads_and_reports_are_not_listed_as_done(self):
        done = " ".join(self.report()["sections"]["done"])
        self.assertNotIn("read", done)
        self.assertNotIn("task_create", done)

    def test_empty_sections_are_omitted_and_sources_counted(self):
        report = rt.build_report([], [], [], {})
        self.assertEqual((report["sections"], report["sources"]), ({}, {"events": 0, "tasks": 0, "items": 0}))
        self.assertEqual(rt.render_report_text(report), "0")

    def test_sections_are_capped(self):
        self.tasks = [task(str(i), f"zadanie {i}", "completed") for i in range(1, 8)]
        done = self.report(max_lines=3)["sections"]["done"]
        self.assertEqual(len(done), 4)
        self.assertTrue(done[-1].startswith("… +"))

    def test_text_rendering_uses_grouped_style_without_markdown(self):
        text = rt.render_report_text(self.report())
        lines = text.split("\n")
        self.assertEqual(lines[:2], ["Raport P6", "Stan prac"])
        self.assertIn("Wykonane", lines)
        self.assertIn("  Zadanie 1: Gotowe zadanie — działa", lines)
        self.assertEqual(core.lint_text(text), [])

    def test_markdown_rendering(self):
        markdown = rt.render_report_markdown(self.report(), "2026-10-26T07:33:20Z")
        self.assertTrue(markdown.startswith("# Raport P6\n\nStan prac\n\n## Wykonane\n- Ręczny wpis [PR-1]"))
        self.assertIn("## Następne", markdown)
        self.assertTrue(markdown.endswith("Wygenerowano 2026-10-26T07:33:20Z; zdarzeń 10, zadań 5, wpisów 4.\n"))

    def test_items_view_groups_by_kind(self):
        text = rt.render_items_text(self.items, {"title": "T"})
        self.assertEqual(text.split("\n"), ["T", "Wykonane", "  Ręczny wpis [PR-1]", "Problemy", "  Brak dostępu", "Decyzje", "  Zostaje mirror",
                                            "Następne", "  Przegląd"])

    def test_stats(self):
        stats = rt.build_stats(self.events, self.tasks, self.items)
        self.assertEqual((stats["events"], stats["errors"], stats["denied"], stats["exited"], stats["stopped"], stats["unchanged"]),
                         (10, 2, 1, 0, 0, 1))
        self.assertNotIn("failed", stats)
        self.assertEqual(stats["by_status"], {"ok": 6, "error": 2, "denied": 1, "unchanged": 1})
        self.assertEqual(stats["by_tool"]["edit"], 3)
        self.assertEqual(stats["tasks"]["completed"], 1)
        self.assertEqual(stats["items"], {"done": 1, "problem": 1, "decision": 1, "next": 1})
        text = rt.render_stats_text(stats)
        self.assertEqual(text.split("\n")[0], "events=10 errors=2 denied=1 unchanged=1")
        self.assertEqual(rt.render_stats_text(rt.build_stats([], [], [])), "0")

    def test_stats_separate_tool_errors_refusals_nonzero_exits_and_stops(self):
        events = [event("shell", "exec", "error", "a"), event("shell", "exec", "limit", "b"), event("read", "read", "denied", "c"),
                  event("shell_job", "exec", "exited", "job-1", "Zadanie testy zakończone z kodem 1", exit_code=1),
                  event("shell_job", "exec", "exited", "job-2", "Zadanie build zakończone z kodem 2", exit_code=2),
                  event("shell_job", "exec", "stopped", "job-3", "Zadanie serwer zatrzymane po 7,1 s"), event("read", "read", "ok", "d")]
        stats = rt.build_stats(events, [], [])
        self.assertEqual((stats["errors"], stats["denied"], stats["exited"], stats["stopped"]), (2, 1, 2, 1))
        self.assertEqual(rt.render_stats_text(stats).split("\n")[0], "events=7 errors=2 denied=1 exited=2 stopped=1")
        problems = rt.build_report(events, [], [], {})["sections"]["problem"]
        self.assertIn("shell_job job-1: Zadanie testy zakończone z kodem 1", problems)
        self.assertFalse([line for line in problems if "job-3" in line])

    def test_config_rows_mask_credentials_and_mark_source(self):
        rows = {r["name"]: r for r in rt.config_rows({"DANACO_CODE_MCP_TASKS_MAX": "20", "DANACO_CODE_MCP_WEB_SEARCH_API_KEY": "tajne-1234",
                                                       "DANACO_CODE_MCP_CUSTOM_FLAG": "1", "PATH": "/bin"})}
        self.assertEqual((rows["DANACO_CODE_MCP_TASKS_MAX"]["value"], rows["DANACO_CODE_MCP_TASKS_MAX"]["source"]), ("20", "env"))
        self.assertEqual((rows["DANACO_CODE_MCP_TASKS_LIST_FORMAT"]["value"], rows["DANACO_CODE_MCP_TASKS_LIST_FORMAT"]["source"]), ("compact", "default"))
        self.assertNotIn("tajne-1234", rows["DANACO_CODE_MCP_WEB_SEARCH_API_KEY"]["value"])
        self.assertEqual(rows["DANACO_CODE_MCP_CUSTOM_FLAG"]["source"], "env")
        self.assertNotIn("PATH", rows)


class ScopeTests(unittest.TestCase):
    def test_scope_start(self):
        self.assertEqual(rt.scope_start("session", "", NOW), "")
        self.assertEqual(rt.scope_start("today", "", NOW), "2026-10-26T00:00:00Z")
        self.assertEqual(rt.scope_start("today", "2026-10-26T05:00:00Z", NOW), "2026-10-26T05:00:00Z")
        self.assertEqual(rt.scope_start("today", "2026-10-26T09:00:00Z", NOW), "2026-10-26T09:00:00Z")
        self.assertEqual(rt.scope_start("all", "2026-10-01", NOW), "2026-10-01T00:00:00Z")
        with self.assertRaises(tf.StoreError):
            rt.scope_start("all", "wczoraj", NOW)


class ReportServerTests(base.ServerCase):
    def report(self, **arguments) -> dict:
        return self.call("Report", arguments)

    def report_text(self, **arguments) -> str:
        return core.strip_mark(self.report(**arguments)["content"][0]["text"])

    def test_add_show_and_meta(self):
        result = self.report(action="add", title="Raport P6", summary="Stan prac",
                             items=[{"kind": "done", "text": "Dodano serwer"}, {"kind": "decision", "text": "Zostaje mirror", "ref": "D-6"}])
        self.assertEqual(core.strip_mark(result["content"][0]["text"]), "OK 2")
        self.assertEqual(result["structuredContent"]["added"], 2)
        self.assertEqual(self.report_text(action="show").split("\n"),
                         ["Raport P6", "Stan prac", "Wykonane", "  Dodano serwer", "Decyzje", "  Zostaje mirror [D-6]"])
        self.assertTrue(self.report_text(action="add", items=[{"kind": "x", "text": "y"}]).startswith("ERR invalid_argument: "))
        self.assertTrue(self.report_text(action="add").startswith("ERR invalid_argument: "))
        self.assertTrue(self.report_text(action="add", title="x" * 121, items=[{"kind": "done", "text": "a"}]).startswith("ERR invalid_argument"))

    def test_render_composes_report_from_activity_tasks_and_items(self):
        self.create("Napisz testy", description="opis")
        self.create("Wdrożenie", blockedBy=["1"])
        self.call("TaskUpdate", {"taskId": "1", "status": "completed", "done_summary": "testy zielone"})
        self.call("TaskGet", {"taskId": "99"})
        self.report(action="add", items=[{"kind": "decision", "text": "Zostaje mirror"}])
        result = self.report(action="render")
        lines = core.strip_mark(result["content"][0]["text"]).split("\n")
        self.assertEqual(lines[0], "Wykonane")
        self.assertIn("  Zadanie 1: Napisz testy — testy zielone", lines)
        self.assertIn("  TaskGet 99: Nie ma zadań: 99.", lines)
        self.assertIn("  Do podjęcia 2: Wdrożenie", lines)
        self.assertIn("  Zostaje mirror", lines)
        self.assertEqual(core.lint_text(core.strip_mark(result["content"][0]["text"])), [])
        self.assertEqual(result["structuredContent"]["sources"]["tasks"], 2)

    def test_render_writes_markdown_file_for_session_scope(self):
        self.create("Zadanie")
        data = self.data("Report", {"action": "render"})
        report_file = Path(data["report_file"])
        self.assertEqual(report_file, self.session_file("reports") / "report.md")
        self.assertTrue(report_file.read_text(encoding="utf-8").splitlines()[1] == "# Raport sesji")
        with mock.patch.dict(os.environ, {"DANACO_CODE_MCP_CORE_REPORT_AUTOSAVE": "0"}):
            report_file.unlink()
            self.assertNotIn("report_file", self.data("Report", {"action": "render"}))
        self.assertFalse(report_file.exists())

    def test_unreadable_task_file_of_another_session_is_skipped_with_one_line(self):
        self.create("w tej sesji")
        with mock.patch.dict(os.environ, {"CLAUDE_CODE_SESSION_ID": "other-session"}):
            self.create("w drugiej")
        (Path(os.environ["DANACO_CODE_MCP_TASKS_DIR"]) / "other-session.json").write_text("{broken", encoding="utf-8")
        for action in ("render", "stats"):
            result = self.report(action=action, scope="all")
            lines = core.strip_mark(result["content"][0]["text"]).split("\n")
            skipped = [line for line in lines if "Pominięto zadania sesji" in line]
            with self.subTest(action=action):
                self.assertFalse(result["isError"])
                self.assertNotIn("error", result["structuredContent"])
                self.assertEqual(len(skipped), 1)
                self.assertIn("other-session (Plik stanu zadań zawiera niepoprawny JSON", skipped[0])
        self.assertIn("Do podjęcia 1: w tej sesji", self.report_text(action="render", scope="all"))

    def test_unreadable_file_is_skipped_by_report_tasks(self):
        self.create("Zadanie")
        with mock.patch("builtins.open", side_effect=PermissionError(13, "Brak dostępu")):
            tasks, notes = base.session_tools.report_tasks([base.SESSION], "")
        self.assertEqual(tasks, [])
        self.assertTrue(notes[0].startswith(f"Pominięto zadania sesji: {base.SESSION} (Plik stanu zadań jest nieczytelny"))

    def test_report_file_write_failure_is_reported(self):
        self.create("Zadanie")
        with mock.patch.object(tf, "atomic_write", side_effect=OSError(28, "Brak miejsca")):
            result = self.report(action="render")
        self.assertIn("warn: raport nie został zapisany: Brak miejsca", core.strip_mark(result["content"][0]["text"]).split("\n"))
        self.assertNotIn("report_file", result["structuredContent"])

    def test_markdown_format_and_unchanged_since_and_save_to(self):
        self.create("Zadanie")
        self.assertTrue(self.report_text(action="render", format="markdown").startswith("# Raport sesji"))
        first = self.report(action="render")
        etag = first["structuredContent"]["etag"]
        self.assertEqual(self.report_text(action="render", unchanged_since=etag), f"= {etag}")
        saved = self.report(action="render", save_to="raport.txt")
        self.assertTrue(core.strip_mark(saved["content"][0]["text"]).startswith("OK "))
        self.assertIn("Do podjęcia 1: Zadanie", Path(saved["structuredContent"]["saved_to"]).read_text(encoding="utf-8"))

    def test_render_pages_lines_above_the_section_limit_with_cursor(self):
        self.report(action="add", items=[{"kind": "done", "text": f"a{n}"} for n in range(1, 6)])
        with mock.patch.dict(os.environ, {"DANACO_CODE_MCP_CORE_REPORT_MAX_LINES": "2"}):
            first = self.report(action="render")
            self.assertEqual(core.strip_mark(first["content"][0]["text"]).split("\n"), ["Wykonane", "  a1", "  a2", "  … +3"])
            cursor = first["structuredContent"]["next_cursor"]
            second = self.report(action="render", cursor=cursor)
            self.assertEqual(core.strip_mark(second["content"][0]["text"]).split("\n"), ["Wykonane", "  a3", "  a4"])
            third = self.report(action="render", cursor=second["structuredContent"]["next_cursor"])
            self.assertEqual(core.strip_mark(third["content"][0]["text"]).split("\n"), ["Wykonane", "  a5"])
            self.assertNotIn("next_cursor", third["structuredContent"])
            self.assertEqual(third["structuredContent"]["total"], 3)

    def test_render_within_the_limit_has_no_cursor_and_cursor_is_checked(self):
        self.report(action="add", items=[{"kind": "done", "text": "a1"}])
        self.assertNotIn("next_cursor", self.report(action="render")["structuredContent"])
        self.assertTrue(self.report_text(action="render", cursor="nieistniejacy.0").startswith("ERR cursor_expired: "))
        self.assertTrue(self.report_text(action="stats", cursor="nieistniejacy.0").startswith("ERR invalid_argument: "))

    def test_stats_counts_real_calls(self):
        self.create("a")
        self.call("TaskGet", {"taskId": "99"})
        self.call("TaskGet", {"taskId": "1"})
        text = self.report_text(action="stats")
        self.assertTrue(text.startswith("events=3 errors=1"))
        self.assertIn("tools TaskGet=2 TaskCreate=1", text)
        self.assertIn("tasks pending=1", text)
        data = self.data("Report", {"action": "stats"})["stats"]
        self.assertEqual(data["by_status"], {"ok": 3, "error": 1})

    def test_config_lists_effective_values(self):
        with mock.patch.dict(os.environ, {"DANACO_CODE_MCP_TASKS_MAX": "12"}):
            rows = {line.split("\t")[0]: line.split("\t")[1:] for line in self.report_text(action="config").split("\n")}
        self.assertEqual(rows["DANACO_CODE_MCP_TASKS_MAX"], ["12", "env"])
        self.assertEqual(rows["DANACO_CODE_MCP_TASKS_BOARD_SYNC"], ["1", "default"])
        self.assertEqual(rows["DANACO_CODE_MCP_CORE_SCHEMA_LEVEL"], ["full", "env"])

    def test_scopes_cover_other_sessions(self):
        self.create("w tej sesji")
        with mock.patch.dict(os.environ, {"CLAUDE_CODE_SESSION_ID": "druga"}):
            self.create("w drugiej sesji")
            self.call("TaskUpdate", {"taskId": "1", "status": "completed"})
        session = self.report_text(action="render")
        everything = self.report_text(action="render", scope="all")
        self.assertNotIn("w drugiej", session)
        self.assertIn("Zadanie 1: w drugiej sesji", everything)
        self.assertEqual(self.data("Report", {"action": "stats", "scope": "all"})["stats"]["events"], 5)
        self.assertEqual(self.data("Report", {"action": "stats"})["stats"]["events"], 4)
        future = self.report_text(action="stats", scope="all", since="2999-01-01")
        self.assertEqual(future, "0")
        self.assertTrue(self.report_text(action="stats", since="wczoraj").startswith("ERR invalid_argument: "))

    def test_disabled_by_switches(self):
        with mock.patch.dict(os.environ, {"DANACO_CODE_MCP_CORE_REPORT_ENABLED": "0"}):
            names = [t["name"] for t in self.server.tools_list()]
            self.assertNotIn("Report", names)
        self.server = self.new_server()
        with mock.patch.dict(os.environ, {"DANACO_CODE_MCP_CORE_ENABLED": "0"}):
            self.assertNotIn("Report", [t["name"] for t in self.server.tools_list()])
            self.assertTrue(core.area_enabled("TASKS"))

    def test_activity_rows_are_written_for_report_calls(self):
        self.report(action="add", items=[{"kind": "done", "text": "x"}])
        self.report(action="render")
        rows = Path(results_output.session_dir(base.SESSION), "activity.md").read_text(encoding="utf-8").strip().split("\n")[1:]
        self.assertEqual(len(rows), 2)
        self.assertTrue(all(ROW_RE.match(row) for row in rows), rows)
        self.assertIn("Report        add — Dodano 1 wpis raportu", rows[0])


class PreviewAndSessionCopyTests(base.ServerCase):
    def events(self) -> list[dict]:
        return list(reversed(preview.latest("report")))

    def test_render_and_export_emit_report_events(self):
        self.call("Report", {"action": "add", "items": [{"kind": "done", "text": "x"}]})
        self.assertEqual(self.events(), [])
        self.call("Report", {"action": "render"})
        self.call("Report", {"action": "export", "export_format": "json"})
        events = self.events()
        self.assertEqual([(e["tool"], e["kind"], e["state"], e["target"]) for e in events],
                         [("Report", "report", "ok", "render"), ("Report", "report", "ok", "export")])
        self.assertEqual(events[0]["summary"], "Raport: 1 pozycja")
        self.assertIn("Wyeksportowano raport (json,", events[1]["summary"])
        self.assertEqual(events[0]["family"], "Report")

    def test_other_actions_do_not_emit(self):
        for arguments in ({"action": "show"}, {"action": "stats"}, {"action": "config"}, {"action": "activity"}):
            self.call("Report", arguments)
        self.assertEqual(self.events(), [])

    def test_status_emits_report_event(self):
        self.call("Status", {})
        events = self.events()
        self.assertEqual([(e["tool"], e["state"], e["target"]) for e in events], [("Status", "ok", "pulpit")])
        self.assertTrue(events[0]["summary"].startswith("pulpit: zadania"))

    def test_preview_failure_does_not_change_the_result(self):
        with mock.patch.object(preview, "_append", side_effect=OSError("brak zapisu")):
            result = self.call("Report", {"action": "render"})
        self.assertFalse(result["isError"])

    def test_render_writes_copy_to_existing_danaco_session_directory(self):
        target = self.root / "danaco-session"
        target.mkdir()
        with mock.patch.dict(os.environ, {"DANACO_SESSION": str(target)}):
            data = self.data("Report", {"action": "render"})
        copy = target / "report.md"
        self.assertEqual(copy.read_text(encoding="utf-8"), Path(data["report_file"]).read_text(encoding="utf-8"))

    def test_no_copy_without_existing_directory_or_autosave(self):
        missing = self.root / "missing-dir"
        with mock.patch.dict(os.environ, {"DANACO_SESSION": str(missing)}):
            self.call("Report", {"action": "render"})
        self.assertFalse(missing.exists())
        target = self.root / "danaco-session"
        target.mkdir()
        with mock.patch.dict(os.environ, {"DANACO_SESSION": str(target), "DANACO_CODE_MCP_CORE_REPORT_AUTOSAVE": "0"}):
            self.call("Report", {"action": "render"})
        self.assertFalse((target / "report.md").exists())

    def test_export_md_copies_and_other_formats_do_not(self):
        target = self.root / "danaco-session"
        target.mkdir()
        with mock.patch.dict(os.environ, {"DANACO_SESSION": str(target)}):
            self.call("Report", {"action": "export", "export_format": "html"})
            self.assertFalse((target / "report.md").exists())
            self.call("Report", {"action": "export", "export_format": "md"})
        self.assertTrue((target / "report.md").is_file())

    def test_failed_copy_gives_warning_and_keeps_primary_report(self):
        target = self.root / "danaco-session"
        target.mkdir()
        (target / "report.md").mkdir()
        with mock.patch.dict(os.environ, {"DANACO_SESSION": str(target)}):
            result = self.call("Report", {"action": "render"})
        lines = core.strip_mark(result["content"][0]["text"]).split("\n")
        self.assertTrue(any(line.startswith("warn: kopia raportu nie została zapisana") for line in lines), lines)
        self.assertTrue((self.session_file("reports") / "report.md").is_file())


if __name__ == "__main__":
    unittest.main()

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
