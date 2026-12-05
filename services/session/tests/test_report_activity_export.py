# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/session/tests/test_report_activity_export.py
# Responsibility:   Testy Report.
# Dependencies:     none
# Author:           Danaco Official
# Version:          1.0.0, 2026-12-05
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Testy Report: action=activity (filtry, limit, kursor), action=export (md, html, json, odnośniki), pola dotyczące jednej akcji
i tożsamość tekstu istniejących akcji."""
from __future__ import annotations

import json
import os
import re
import sys
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT / "packages" / "core" / "src"), str(ROOT / "services" / "session" / "src"), str(ROOT / "services" / "tasks" / "src"), str(Path(__file__).resolve().parent)]

from danaco_core import activity
from danaco_core import mcp_core as core
from danaco_session import report as rt
import server_case as base

SEEDED = [("read", "read", "ok", "src/a.py", "Odczytano 3 wiersze"), ("read", "read", "ok", "src/b.py", "Odczytano 5 wierszy"),
          ("shell", "exec", "ok", "pytest -q", "Kod 0, 4 wiersze wyjścia"), ("read", "read", "denied", "~/.ssh/id", "Ścieżka chroniona"),
          ("shell", "exec", "error", "make build", "Kod 2, 14 wierszy wyjścia"), ("shell_job", "exec", "exited", "job-1", "Zadanie testy zakończone z kodem 1")]
REPORT_URI = "danaco://session/report.md"


class ReportActivityCase(base.ServerCase):
    def seed(self, digest_of_last: str = "") -> None:
        for number, (tool, kind, status, target, digest) in enumerate(SEEDED):
            text = digest_of_last if digest_of_last and number == len(SEEDED) - 1 else digest
            event = activity.make_event(base.SESSION, tool, kind, status, target, text, exit_code=1 if status == "exited" else None)
            activity.record({**event, "digest": text}, force=True, notify=False)

    def seeded_rows(self) -> list[str]:
        return self.session_file("activity.md").read_text(encoding="utf-8").splitlines()[1:]

    def report(self, **arguments) -> dict:
        return self.call("Report", arguments)

    def report_text(self, **arguments) -> str:
        return core.strip_mark(self.report(**arguments)["content"][0]["text"])


class ActivityTests(ReportActivityCase):
    def test_activity_lists_all_events_in_activity_md_format(self):
        self.seed()
        rows = self.seeded_rows()
        self.assertEqual(len(rows), 6)
        self.assertEqual(self.report_text(action="activity").split("\n"), rows)

    def test_status_filter_adds_header_with_counts(self):
        self.seed()
        rows = self.seeded_rows()
        lines = self.report_text(action="activity", statuses=["denied", "error"]).split("\n")
        self.assertEqual(lines, ["activity: 2 z 6 zdarzeń", rows[3], rows[4]])

    def test_tool_names_with_and_without_prefix_are_equal(self):
        self.seed()
        short = self.report(action="activity", tools=["read"])["structuredContent"]["events"]
        prefixed = self.report(action="activity", tools=["Read"])["structuredContent"]["events"]
        self.assertEqual(short, prefixed)
        self.assertEqual([e["target"] for e in short], ["src/a.py", "src/b.py", "~/.ssh/id"])

    def test_limit_returns_last_events(self):
        self.seed()
        rows = self.seeded_rows()
        self.assertEqual(self.report_text(action="activity", limit=2).split("\n"), ["activity: 2 z 6 zdarzeń", rows[4], rows[5]])

    def test_json_format_returns_event_list_with_jsonl_fields(self):
        self.seed()
        data = self.report(action="activity", statuses=["exited"], format="json")["structuredContent"]
        self.assertEqual((data["total"], data["returned"]), (6, 1))
        event = data["events"][0]
        self.assertEqual((event["tool"], event["status"], event["exit_code"], event["target"]), ("shell_job", "exited", 1, "job-1"))
        self.assertIn("seq", event)

    def test_cursor_pages_older_events(self):
        self.seed()
        rows = self.seeded_rows()
        first = self.report(action="activity", limit=4)
        self.assertEqual(core.strip_mark(first["content"][0]["text"]).split("\n"), ["activity: 4 z 6 zdarzeń", *rows[2:]])
        cursor = first["structuredContent"]["next_cursor"]
        second = self.report(action="activity", limit=4, cursor=cursor)
        self.assertEqual(core.strip_mark(second["content"][0]["text"]).split("\n"), ["activity: 2 z 6 zdarzeń", *rows[:2]])
        self.assertNotIn("next_cursor", second["structuredContent"])
        self.assertTrue(self.report_text(action="render", cursor=cursor).startswith("ERR invalid_argument: "))
        self.assertTrue(self.report_text(action="activity", cursor="nieistniejacy.0").startswith("ERR cursor_expired: "))

    def test_credentials_in_digest_are_masked_in_text_and_data(self):
        self.seed(digest_of_last="Zadanie TOKEN=abcdef1234567890zzz zakończone")
        result = self.report(action="activity", statuses=["exited"])
        text = core.strip_mark(result["content"][0]["text"])
        self.assertNotIn("abcdef1234567890zzz", text)
        self.assertNotIn("abcdef1234567890zzz", json.dumps(result["structuredContent"]["events"], ensure_ascii=False))


class ArgumentTests(ReportActivityCase):
    def test_unknown_status_lists_allowed_values(self):
        text = self.report_text(action="activity", statuses=["x"])
        self.assertTrue(text.startswith("ERR invalid_argument: Błąd argumentów: "), text)
        self.assertIn("ok, unchanged, error, denied, limit, running, exited, stopped", text)

    def test_fields_of_other_actions_are_rejected(self):
        for arguments, field in (({"action": "show", "limit": 3}, "limit"), ({"action": "render", "statuses": ["ok"]}, "statuses"),
                                 ({"action": "stats", "tools": ["read"]}, "tools")):
            with self.subTest(field=field):
                self.assertEqual(self.report_text(**arguments), f"ERR invalid_argument: Błąd argumentów: {field} dotyczy action=activity.")
        self.assertEqual(self.report_text(action="show", export_format="md"),
                         "ERR invalid_argument: Błąd argumentów: export_format dotyczy action=export.")

    def test_out_of_range_values_are_rejected(self):
        for arguments in ({"limit": 0}, {"limit": 501}, {"limit": "x"}, {"statuses": ["ok"] * 9}, {"tools": ["read"] * 31}, {"tools": [5]},
                          {"statuses": "ok"}):
            with self.subTest(arguments=str(arguments)):
                self.assertTrue(self.report_text(action="activity", **arguments).startswith("ERR invalid_argument: Błąd argumentów: "))
        self.assertTrue(self.report_text(action="export", export_format="pdf").startswith("ERR invalid_argument: Błąd argumentów: "))

    def test_missing_action_keeps_the_original_message_and_unknown_one_lists_new_values(self):
        self.assertEqual(self.report_text(), "ERR invalid_argument: Pole action przyjmuje wyłącznie wartości: add, show, render, stats, config; podano ''.")
        self.assertIn("activity, export", self.report_text(action="x"))

    def test_cursor_is_still_rejected_for_other_actions(self):
        text = self.report_text(action="show", cursor="a.0")
        self.assertEqual(text.split("\n")[0], "ERR invalid_argument: Pole cursor dotyczy wyłącznie action=render.")


class ExportTests(ReportActivityCase):
    def block_types(self, result: dict) -> list[str]:
        return [block["type"] for block in result["content"]]

    def test_markdown_export_matches_render_and_links_the_report_resource(self):
        self.create("Napisz testy")
        with mock.patch.object(base.session_tools.mcp_resources, "is_registered", return_value=True):
            result = self.report(action="export")
        path = self.session_file("reports") / "report.md"
        self.assertEqual(core.strip_mark(result["content"][0]["text"]), f"OK export {path} ({path.stat().st_size} B)")
        self.assertEqual(path.stat().st_mode & 0o777 & ~0o660, 0)  # Tryb 0660 może zostać pomniejszony co najwyżej przez umask procesu.
        links = [block for block in result["content"] if block["type"] == "resource_link"]
        self.assertEqual([link["uri"] for link in links], [REPORT_URI])
        exported = path.read_text(encoding="utf-8")
        rendered = self.data("Report", {"action": "render"})
        self.assertEqual(Path(rendered["report_file"]), path)
        volatile = r"Wygenerowano [^;]+; zdarzeń \d+"
        self.assertEqual(re.sub(volatile, "", exported), re.sub(volatile, "", path.read_text(encoding="utf-8")))
        self.assertIn("Do podjęcia 1: Napisz testy", exported)

    def test_markdown_export_uses_variable_default_and_overwrites(self):
        self.create("Pierwsze")
        self.report(action="export")
        self.create("Drugie")
        self.report(action="export")
        text = (self.session_file("reports") / "report.md").read_text(encoding="utf-8")
        self.assertIn("Do podjęcia 2: Drugie", text)
        with mock.patch.dict(os.environ, {"DANACO_CODE_MCP_CORE_REPORT_EXPORT_FORMAT": "json"}):
            result = self.report(action="export")
        self.assertTrue(core.strip_mark(result["content"][0]["text"]).startswith(f"OK export {self.session_file('reports') / 'report.json'} "))
        with mock.patch.dict(os.environ, {"DANACO_CODE_MCP_CORE_REPORT_EXPORT_FORMAT": "pdf"}):
            self.assertTrue(self.report_text(action="export").startswith(f"OK export {self.session_file('reports') / 'report.md'} "))

    def test_html_export_is_one_file_without_scripts_and_escapes_content(self):
        self.seed()
        self.create("Napisz <b>testy</b>")
        self.report(action="add", title="Raport <P>", summary="Stan & prace", items=[{"kind": "done", "text": "Wpis <i>ręczny</i>"}])
        result = self.report(action="export", export_format="html")
        path = self.session_file("reports") / "report.html"
        html_text = path.read_text(encoding="utf-8")
        self.assertTrue(html_text.startswith("<!DOCTYPE html>"))
        for needle in ('<meta charset="utf-8">', "Napisz &lt;b&gt;testy&lt;/b&gt;", "Wpis &lt;i&gt;ręczny&lt;/i&gt;", "Raport &lt;P&gt;",
                       "Stan &amp; prace", "<h2>Zadania</h2>", "<h2>Ostatnie zdarzenia</h2>", "src/a.py", "Wygenerowano", base.SESSION):
            self.assertIn(needle, html_text)
        for forbidden in ("<script", "http://", "https://", "<b>testy</b>", "<link", "<img"):
            self.assertNotIn(forbidden, html_text)
        self.assertLess(len(re.search(r"<style>(.*?)</style>", html_text).group(1).encode("utf-8")), 2048)
        for title in ("Wykonane", "Problemy", "Decyzje", "Następne"):
            self.assertIn(f"<h2>{title}</h2>", html_text)
        links = [block for block in result["content"] if block["type"] == "resource_link"]
        self.assertEqual([link["uri"] for link in links], [path.as_uri()])
        self.assertEqual(links[0]["mimeType"], "text/html")

    def test_json_export_is_a_parsable_render_envelope(self):
        self.create("Zadanie")
        result = self.report(action="export", export_format="json")
        path = self.session_file("reports") / "report.json"
        document = json.loads(path.read_text(encoding="utf-8"))
        self.assertTrue(document["ok"])
        self.assertIn("sections", document)
        self.assertEqual(document["sources"]["tasks"], 1)
        self.assertEqual(document["session"], base.SESSION)
        links = [block["uri"] for block in result["content"] if block["type"] == "resource_link"]
        self.assertEqual(links, [path.as_uri()])
        self.assertEqual(result["structuredContent"]["export_bytes"], path.stat().st_size)

    def test_export_masks_credentials_in_html(self):
        self.seed(digest_of_last="Zadanie TOKEN=abcdef1234567890zzz zakończone")
        self.report(action="export", export_format="html")
        html_text = (self.session_file("reports") / "report.html").read_text(encoding="utf-8")
        self.assertNotIn("abcdef1234567890zzz", html_text)
        self.assertIn("job-1", html_text)

    def test_render_and_exports_mask_credentials_in_items(self):
        secret = "abcdef1234567890" + "zzz"
        self.report(action="add", items=[{"kind": "done", "text": "Wdrożono z TOKEN=" + secret}], title="Klucz TOKEN=" + secret)
        rendered = self.report(action="render")
        self.assertNotIn(secret, json.dumps(rendered, ensure_ascii=False))
        for export_format in ("md", "json"):
            self.report(action="export", export_format=export_format)
            self.assertNotIn(secret, (self.session_file("reports") / f"report.{export_format}").read_text(encoding="utf-8"))
        self.assertNotIn(secret, (self.session_file("reports") / "items.jsonl").read_text(encoding="utf-8"))
        self.assertNotIn(secret, json.dumps(self.report(action="show"), ensure_ascii=False))

    def test_export_write_failure_is_an_error(self):
        with mock.patch.object(base.session_tools.tf, "atomic_write", side_effect=OSError(28, "Brak miejsca")):
            text = self.report_text(action="export")
        self.assertEqual(text, "ERR internal: Eksport raportu nie został zapisany: Brak miejsca.")

    def test_resource_reads_the_exported_markdown_file(self):
        from danaco_core import mcp_resources
        self.create("Do eksportu")
        self.report(action="export")
        path = mcp_resources.watched_path(REPORT_URI)
        self.assertEqual(path, str(self.session_file("reports") / "report.md"))
        self.assertIn("Do eksportu", Path(path).read_text(encoding="utf-8"))


class LinkAndIdentityTests(ReportActivityCase):
    def links(self, result: dict) -> list[str]:
        return [block["uri"] for block in result["content"] if block["type"] == "resource_link"]

    def test_show_render_stats_and_add_link_the_session_resources(self):
        report_file = self.session_file("reports") / "report.md"
        with mock.patch.object(base.session_tools.mcp_resources, "is_registered", return_value=True):
            self.assertEqual(self.links(self.report(action="add", items=[{"kind": "done", "text": "A"}])), [])
            self.assertEqual(self.links(self.report(action="show")), [])
            self.assertEqual(self.links(self.report(action="render")), [REPORT_URI])
            self.assertTrue(report_file.is_file())
            self.assertEqual(self.links(self.report(action="show")), [REPORT_URI])
            self.assertEqual(self.links(self.report(action="add", items=[{"kind": "done", "text": "B"}])), [REPORT_URI])
            self.assertEqual(self.links(self.report(action="stats")), ["danaco://session/status"])
            self.assertEqual(self.links(self.report(action="config")), [])

    def test_text_of_existing_actions_is_unchanged_by_links_and_new_variable(self):
        self.report(action="add", title="T", items=[{"kind": "done", "text": "A", "ref": "1"}])
        self.assertEqual(self.report_text(action="show"), "T\nWykonane\n  A [1]")
        self.assertEqual(self.report_text(action="add", items=[{"kind": "next", "text": "N"}]), "OK 1")
        names = [line.split("\t")[0] for line in self.report_text(action="config").split("\n")]
        self.assertNotIn("DANACO_CODE_MCP_CORE_REPORT_EXPORT_FORMAT", names)


class LongReportTests(ReportActivityCase):
    def test_render_of_sixty_lines_marks_the_cut_and_offers_cursor(self):
        self.report(action="add", items=[{"kind": "done", "text": f"pozycja {n}"} for n in range(1, 51)])
        self.report(action="add", items=[{"kind": "done", "text": f"pozycja {n}"} for n in range(51, 61)])
        first = self.report(action="render")
        lines = core.strip_mark(first["content"][0]["text"]).split("\n")
        self.assertEqual(lines[0], "Wykonane")
        self.assertEqual(lines[-1], "  … +20")
        self.assertEqual(len(lines), 1 + 40 + 1)
        second = self.report(action="render", cursor=first["structuredContent"]["next_cursor"])
        self.assertEqual(core.strip_mark(second["content"][0]["text"]).split("\n"), ["Wykonane", *[f"  pozycja {n}" for n in range(41, 61)]])
        self.assertNotIn("next_cursor", second["structuredContent"])

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
