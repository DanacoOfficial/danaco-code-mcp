# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/session/tests/test_status_tool.py
# Responsibility:   Testy narzędzia Status.
# Dependencies:     none
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Testy narzędzia Status: rejestracja, układ tekstu, sekcje, etag i `unchanged_since`, formaty, `fields`, błędy argumentów,
odnośniki, zdarzenie dziennika i funkcje renderujące. Serwery działają w procesie testu; zadania w tle i agentów
zasilają źródła zastępcze `stub_jobs` i `stub_agents`."""
from __future__ import annotations

import json
import os
import re
import sys
import types
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT / "packages" / "core" / "src"), str(ROOT / "services" / "session" / "src"), str(Path(__file__).resolve().parent)]

from danaco_core import mcp_core as core
from danaco_core import mcp_guard
from danaco_core import session_summary
from danaco_session import status as status_tool
from danaco_session import status_render
import test_session_summary as base

NOW = 1_793_000_000.0
EMPTY_TASKS = "Zadania: 0 otwarte (0 w toku, 0 zablokowane, 0 gotowe) · 0 zamkniętych"
ENVELOPE_KEYS = {"ok", "meta", "digest", "etag", "danaco", "activity"}


class StatusCase(base.SummaryCase):
    def status(self, **arguments) -> dict:
        return self.invoke(self.session, "Status", arguments)

    def text(self, **arguments) -> str:
        return core.strip_mark(self.status(**arguments)["content"][0]["text"])

    def lines(self, **arguments) -> list[str]:
        return self.text(**arguments).split("\n")


class RegistrationTests(StatusCase):
    def tools(self) -> dict:
        return {tool["name"]: tool for tool in self.session.tools_list()}

    def test_tools_list_has_report_and_status_with_the_status_contract(self):
        tools = self.tools()
        self.assertEqual(sorted(tools), ["Report", "Status"])
        tool = tools["Status"]
        self.assertTrue(tool["title"])
        self.assertIs(tool["annotations"]["readOnlyHint"], True)
        self.assertEqual((tool["annotations"]["destructiveHint"], tool["annotations"]["idempotentHint"],
                          tool["annotations"]["openWorldHint"]), (False, True, False))
        schema = tool["inputSchema"]
        self.assertEqual(set(schema["properties"]), {"sections", "activity_lines", "verbosity", "fields", "format", "meta", "unchanged_since"})
        self.assertIs(schema["additionalProperties"], False)
        self.assertNotIn("required", schema)
        for name, definition in schema["properties"].items():
            with self.subTest(field=name):
                self.assertTrue(definition["description"].endswith("."), definition["description"])
        for absent in ("cursor", "save_to", "budget_tokens", "note"):
            self.assertNotIn(absent, schema["properties"])

    def test_description_follows_the_tool_conventions(self):
        description = self.tools()["Status"]["description"]
        self.assertLessEqual(len(description), core.DESCRIPTION_MAX_CHARS)
        self.assertLessEqual(len(description.split("\n")[0]), 160)
        self.assertTrue(description.startswith("Zwraca pulpit sesji: otwarte zadania, zadania powłoki w tle, agenci, ostatnie zdarzenia dziennika"))
        self.assertIn("# Instrukcje", description)
        for needed in ("NIE ", "NIGDY ", "TaskGet", "Jobs", "unchanged_since", "sections", "Przykłady:"):
            self.assertIn(needed, description)

    def test_field_levels(self):
        for level, expected in (("basic", {"sections", "activity_lines", "verbosity"}),
                                ("standard", {"sections", "activity_lines", "verbosity", "fields", "format", "unchanged_since"})):
            with mock.patch.dict(os.environ, {"DANACO_CODE_MCP_CORE_SCHEMA_LEVEL": level}):
                self.assertEqual(set(self.tools()["Status"]["inputSchema"]["properties"]), expected, level)

    def test_status_switch_removes_only_this_tool(self):
        with mock.patch.dict(os.environ, {"DANACO_CODE_MCP_CORE_STATUS_ENABLED": "0"}):
            self.assertEqual(sorted(self.tools()), ["Report"])
        with mock.patch.dict(os.environ, {"DANACO_CODE_MCP_CORE_REPORT_ENABLED": "0"}):
            self.assertIn("Status", self.tools())

    def test_core_head_off_gives_disabled_code(self):
        with mock.patch.dict(os.environ, {"DANACO_CODE_MCP_CORE_ENABLED": "0"}):
            self.assertNotIn("Status", self.tools())
            forced = core.Server("Danaco", "test", lambda: {"Status": status_tool.spec()}, "i", emit=self.out.append)
            self.out.clear()
            forced.handle({"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": "Status", "arguments": {}}}, sync=True)
            result = self.out[0]["result"]
        self.assertTrue(result["isError"])
        self.assertEqual(result["structuredContent"]["error"]["code"], "disabled")


class LayoutTests(StatusCase):
    def test_empty_session(self):
        lines = self.lines()
        self.assertEqual(lines[:4], [EMPTY_TASKS, "Joby: brak", "Agenci: brak", "Ostatnie (0):"])
        self.assertEqual(lines[4], f"Wyniki: {self.directory} (files: 0, reports: 0, nadwyżki: 0)")
        expected_warnings = ["guard_source=fallback"] if mcp_guard.status().get("source") == "fallback" else []
        self.assertEqual([line for line in lines[5:]], [f"Ostrzeżenia: {' · '.join(expected_warnings)}"] if expected_warnings else [])

    def test_populated_session(self):
        self.create_task("pierwsze")
        self.create_task("drugie", status="blocked")
        self.start_job(label="pauza")
        self.tick()
        lines = self.lines()
        self.assertEqual(lines[0], "Zadania: 2 otwarte (0 w toku, 1 zablokowane, 1 gotowe) · 0 zamkniętych")
        self.assertRegex(lines[1], r"^Joby: job-\d+ W TOKU 00:00:0\d( · pauza)?$")
        self.assertEqual(lines[2], "Agenci: brak")
        self.assertEqual(lines[3], "Ostatnie (3):")
        self.assertEqual(len([line for line in lines[4:7] if re.match(r"^\d\d:\d\d:\d\dZ ", line)]), 3)
        self.assertTrue(lines[7].startswith("Wyniki: "))

    def test_sections_and_activity_lines_narrow_the_result(self):
        self.create_task("pierwsze")
        self.start_job()
        only_jobs = self.lines(sections=["jobs"])
        self.assertEqual(len(only_jobs), 1)
        self.assertTrue(only_jobs[0].startswith("Joby: job-"))
        reversed_order = self.lines(sections=["results", "tasks"])  # Kolejność sekcji pulpitu jest stała.
        self.assertTrue(reversed_order[0].startswith("Zadania: ") and reversed_order[1].startswith("Wyniki: "))
        one = self.lines(sections=["activity"], activity_lines=1)
        self.assertEqual(one[0], "Ostatnie (1):")
        self.assertEqual(len(one), 2)
        none = self.lines(sections=["activity"], activity_lines=0)
        self.assertEqual(none, ["Ostatnie (0):"])

    def test_overdue_tasks_are_counted(self):
        self.create_task("stare", due="2000-01-01")
        self.assertEqual(self.lines(sections=["tasks"])[0], "Zadania: 1 otwarte (0 w toku, 0 zablokowane, 1 gotowe) · 0 zamkniętych · po terminie: 1")
        warnings = self.lines(sections=["warnings"])
        self.assertEqual(len(warnings), 1)
        self.assertTrue(warnings[0].startswith("Ostrzeżenia: ") and warnings[0].endswith("zadania po terminie: 1"), warnings)

    def test_warnings_only_without_warnings_gives_a_line_instead_of_empty_text(self):
        with mock.patch.object(mcp_guard, "status", return_value={"source": "file"}):
            self.assertEqual(self.text(sections=["warnings"]), "Ostrzeżenia: brak")

    def test_quiet_is_one_line(self):
        self.create_task("pierwsze")
        self.create_task("drugie", status="blocked")
        self.start_job()
        self.assertEqual(self.text(verbosity="quiet"), "OK zadania 2/0 · joby 1 · agenci 0 · odmowy 0 · błędy 0")

    def test_verbose_has_header_and_counters(self):
        self.create_task("pierwsze")
        lines = core.strip_mark(self.status(verbosity="verbose")["content"][0]["text"]).split("\n")
        self.assertTrue(lines[0].startswith("Danaco Agent") or lines[0].startswith("@ "), lines[0])
        header = next(line for line in lines if line.startswith("@ "))
        self.assertRegex(header, r"^@ status \d+ms etag=[0-9a-f]{12} cached=0$")
        self.assertRegex(lines[-1], r"^Liczniki: wywołania \d+, ok \d+, błędy \d+, odmowy \d+, limity \d+, kody \d+, zamaskowane \d+, ucięte \d+$")

    def test_markdown_and_compact_formats(self):
        self.create_task("pierwsze")
        markdown = self.text(format="markdown")
        self.assertTrue(markdown.startswith("### Zadania\n- otwarte: 1"))
        for title in ("### Joby", "### Agenci", "### Ostatnie (", "### Wyniki"):
            self.assertIn(title, markdown)
        compact = self.lines(format="compact")
        self.assertEqual(compact[0], "OK zadania 1/0 · joby 0 · agenci 0 · odmowy 0 · błędy 0")
        self.assertTrue(compact[1].startswith("Ostatnie ("))
        self.assertEqual(self.lines(format="compact", sections=["tasks"]), [compact[0]])

    def test_agents_of_the_session_are_listed_without_task_text(self):
        entry = {"number": 2, "state": "working", "type": "agent", "model": "m1", "started_at": "2026-11-05T10:00:00Z", "last_step": "x",
                 "cost_usd": 0.5, "turns": 3}
        base.stub_agents.ITEMS.extend([entry, dict(entry, number=1, state="finished")])
        line = self.lines(sections=["agents"])[0]
        quiet = self.text(verbosity="quiet")
        self.assertRegex(line, r"^Agenci: 1 pracują — 2 agent m1 \d{2,}:\d\d:\d\d 0\.50 USD · 1 zakończonych$")
        self.assertIn("agenci 1", quiet)
        self.assertNotIn("TAJNE", line)


class EtagTests(StatusCase):
    def etag(self, **arguments) -> str:
        return self.status(**arguments)["structuredContent"]["etag"]

    def test_unchanged_since_returns_equals_line_until_the_state_changes(self):
        self.create_task("pierwsze")
        first = self.etag()
        for _ in range(3):  # Własne wywołania pulpitu (wiersze `status` w dzienniku) nie zmieniają etagu.
            self.assertEqual(self.text(unchanged_since=first), f"= {first}")
        self.create_task("drugie")
        changed = self.status(unchanged_since=first)
        self.assertNotEqual(changed["structuredContent"]["etag"], first)
        self.assertNotIn("unchanged", changed["structuredContent"])
        self.assertIn("Zadania: 2 otwarte", core.strip_mark(changed["content"][0]["text"]))

    def test_other_tools_activity_changes_the_etag_only_through_visible_state(self):
        first = self.etag()
        self.tick()
        self.assertNotEqual(self.etag(), first)  # Dziennik ma nowy wiersz (sekcja activity).
        second = self.etag(sections=["tasks"])
        self.tick()
        self.assertEqual(self.etag(sections=["tasks"]), second)  # Sekcja tasks pozostaje bez zmian.

    def test_none_forces_the_full_result(self):
        etag = self.etag()
        self.assertTrue(self.text(unchanged_since="none").startswith("Zadania: "))
        self.assertEqual(self.text(unchanged_since=etag), f"= {etag}")

    def test_unchanged_answer_has_no_resource_links(self):
        self.create_task("pierwsze")
        etag = self.etag()
        result = self.status(unchanged_since=etag)
        self.assertEqual([block["type"] for block in result["content"]], ["text"])


class DataTests(StatusCase):
    def test_json_format_is_the_session_summary_object(self):
        self.create_task("pierwsze")
        self.start_job()
        result = self.status(format="json")
        data = result["structuredContent"]
        built = session_summary.build(str(self.directory), session=base.SESSION)
        self.assertEqual(set(data) - ENVELOPE_KEYS, set(built))
        for key in ("tasks", "jobs", "agents", "results_dir", "results", "warnings", "session", "account", "schema_version"):
            self.assertEqual(data[key], built[key], key)
        written = self.await_summary(lambda d: d["tasks"]["total"] == 1)
        self.assertEqual(data["tasks"], written["tasks"])
        shown = json.loads(core.strip_mark(result["content"][0]["text"]))
        self.assertEqual(shown["tasks"], data["tasks"])
        self.assertEqual([job["id"] for job in shown["jobs"]], [job["id"] for job in data["jobs"]])  # Tekst json pomija pola puste.

    def test_json_without_activity_section_has_no_last_events(self):
        data = self.status(format="json", sections=["tasks", "results"])["structuredContent"]
        self.assertNotIn("last_events", data)
        self.assertNotIn("jobs", data)
        self.assertIn("tasks", data)
        self.assertIn("results", data)
        self.assertIn("results_dir", data)

    def test_fields_select_sections_and_activity_is_an_alias_of_last_events(self):
        self.create_task("pierwsze")
        result = self.status(fields=["tasks"])
        self.assertEqual(set(result["structuredContent"]) - ENVELOPE_KEYS, {"tasks"})
        self.assertTrue(core.strip_mark(result["content"][0]["text"]).startswith("tasks="))
        activity_view = self.status(fields=["activity"])
        self.assertEqual(set(activity_view["structuredContent"]) - ENVELOPE_KEYS, {"last_events"})
        counters = self.status(fields=["counters"])["structuredContent"]["counters"]
        self.assertIn("calls", counters)
        unknown = self.status(fields=["nieistniejace"])
        self.assertEqual(unknown["structuredContent"]["error"]["code"], "invalid_argument")

    def test_strings_are_masked_and_do_not_carry_task_text(self):
        self.create_task("tajny temat zadania", description="TAJNY OPIS")
        self.record("Bash", "ok", "echo TOKEN=sk-live-0123456789abcdef0123456789abcdef", "Kod 0")
        everything = self.text() + json.dumps(self.status()["structuredContent"], ensure_ascii=False)
        self.assertNotIn("TAJNY OPIS", everything)
        self.assertNotIn("sk-live-0123456789abcdef0123456789abcdef", everything)


class ArgumentTests(StatusCase):
    def assert_argument_error(self, **arguments) -> str:
        result = self.status(**arguments)
        self.assertTrue(result["isError"])
        self.assertEqual(result["structuredContent"]["error"]["code"], "invalid_argument")
        text = core.strip_mark(result["content"][0]["text"])
        self.assertIn("Błąd argumentów", text)
        return text

    def test_unknown_section(self):
        text = self.assert_argument_error(sections=["x"])
        self.assertIn("Błąd argumentów: sections: dozwolone tasks, jobs, agents, activity, results, warnings", text)

    def test_section_list_limits(self):
        self.assert_argument_error(sections=["tasks"] * 7)
        self.assert_argument_error(sections="tasks")
        self.assert_argument_error(sections=[1])
        self.assertEqual(len(self.lines(sections=["tasks", "tasks"])), 1)  # Powtórzona nazwa jest scalana.

    def test_activity_lines_range(self):
        for value in (51, -1, "dużo", True):
            with self.subTest(value=value):
                self.assert_argument_error(activity_lines=value)
        self.assertRegex(self.lines(sections=["activity"], activity_lines=50)[0], r"^Ostatnie \(\d+\):$")

    def test_unknown_field_is_rejected_by_the_core(self):
        result = self.status(nieznane=1)
        self.assertEqual(result["structuredContent"]["error"]["code"], "invalid_argument")


class LinkTests(StatusCase):
    def links(self, **arguments) -> list[str]:
        return [block["uri"] for block in self.status(**arguments)["content"] if block.get("type") == "resource_link"]

    @staticmethod
    def registry(prefix: str = "danaco://session/") -> types.ModuleType:
        module = types.ModuleType("mcp_resources")
        module.is_registered = lambda uri: uri.startswith(prefix)
        return module

    def test_registered_resources_give_danaco_links(self):
        self.create_task("pierwsze")
        with mock.patch.dict(sys.modules, {"mcp_resources": self.registry()}):
            self.assertEqual(self.links(), ["danaco://session/status", "danaco://session/session.json", "danaco://session/tasks.md",
                                            "danaco://session/activity.md"])

    def test_tasks_link_only_when_the_board_exists(self):
        with mock.patch.dict(sys.modules, {"mcp_resources": self.registry()}):
            self.assertEqual(self.links(), ["danaco://session/status", "danaco://session/session.json", "danaco://session/activity.md"])

    def test_without_resources_existing_session_files_are_linked_as_files(self):
        self.create_task("pierwsze")
        self.await_summary(lambda d: d["tasks"]["total"] == 1)
        links = self.links()
        self.assertTrue(links and all(uri.startswith("file://") for uri in links), links)
        names = {Path(uri).name for uri in links}
        self.assertEqual(names, {"session.json", "tasks.md", "activity.md"})

    def test_links_can_be_switched_off(self):
        self.create_task("pierwsze")
        with mock.patch.dict(os.environ, {"DANACO_CODE_MCP_CORE_RESULT_LINKS": "0"}), mock.patch.dict(sys.modules, {"mcp_resources": self.registry()}):
            self.assertEqual(self.links(), [])


class ActivityEventTests(StatusCase):
    def events(self) -> list[dict]:
        path = self.directory / "activity.jsonl"
        return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()] if path.exists() else []

    def test_call_is_recorded_as_a_report_event(self):
        self.create_task("pierwsze")
        self.status()
        event = [e for e in self.events() if e["tool"] == "Status"][-1]
        self.assertEqual((event["kind"], event["status"]), ("report", "ok"))
        self.assertEqual(event["digest"], "pulpit: zadania 1, joby 0, agenci 0")
        etag = self.status()["structuredContent"]["etag"]
        self.status(unchanged_since=etag)
        last = [e for e in self.events() if e["tool"] == "Status"][-1]
        self.assertEqual(last["status"], "unchanged")

    def test_mutations_level_skips_the_read_event(self):
        with mock.patch.dict(os.environ, {"DANACO_CODE_MCP_CORE_ACTIVITY_LEVEL": "mutations"}):
            self.status()
        self.assertEqual([e for e in self.events() if e["tool"] == "Status"], [])

    def test_row_in_activity_md_uses_the_built_tool_name(self):
        self.status()
        rows = (self.directory / "activity.md").read_text(encoding="utf-8").splitlines()
        self.assertRegex(rows[-1], r"^\d\d:\d\d:\d\dZ OK         Status        pulpit — pulpit: zadania 0, joby 0, agenci 0 \[")


class RenderTests(unittest.TestCase):
    """Testy sprawdzają czyste funkcje renderujące (publiczny interfejs dla zasobu `danaco://session/status`)."""

    SUMMARY = {
        "schema_version": 1, "generated_at": "2026-11-05T10:00:00Z", "session": "s", "account": "a", "server": "danaco-tasks-mcp",
        "counters": {"calls": 9, "ok": 5, "error": 1, "denied": 2, "limit": 0, "exited": 1, "masked": 1, "truncated": 0, "partial": False},
        "running": [], "tasks": {"open": 4, "in_progress": 1, "blocked": 1, "ready": 2, "done": 3, "overdue": 2},
        "jobs": [{"id": "job-1", "label": "testy", "state": "running", "since": "2026-11-05T09:58:00Z", "exit_code": None, "progress_pct": 40,
                  "last_progress": "x" * 120},
                 {"id": "job-2", "label": "", "state": "failed", "since": "2026-11-05T09:50:01Z", "exit_code": 3, "progress_pct": None,
                  "last_progress": ""},
                 {"id": "job-3", "label": "", "state": "done", "since": "2026-11-05T09:40:00Z", "exit_code": 0, "progress_pct": None,
                  "last_progress": ""}],
        "agents": [{"number": 2, "state": "working", "type": "agent", "model": "m", "started_at": "2026-11-05T09:00:00Z", "cost_usd": 1.234,
                    "turns": 3, "last_step": ""},
                   {"number": 1, "state": "finished", "type": "agent", "model": "m", "started_at": "2026-11-05T08:00:00Z", "cost_usd": 0,
                    "turns": 1, "last_step": ""}],
        "last_events": ["10:00:00Z OK         read          a.txt — x", "10:00:01Z BŁĄD       shell         ls — y"],
        "results_dir": "/r/s", "results": {"files": 2, "reports": 1, "overflow": 3}, "warnings": ["guard_source=fallback", "wyniki ucięte: 1"]}
    NOW = status_render._epoch("2026-11-05T10:00:00Z")

    def test_text_layout_with_every_section(self):
        lines = status_tool.render_text(self.SUMMARY, now=self.NOW).split("\n")
        self.assertEqual(lines, [
            "Zadania: 4 otwarte (1 w toku, 1 zablokowane, 2 gotowe) · 3 zamkniętych · po terminie: 2",
            "Joby: job-1 W TOKU 00:02:00 · 40 % · testy · postęp: " + status_tool.activity.clip("x" * 120, 80) + " · job-2 KOD 3 (09:50:01Z) · job-3 OK",
            "Agenci: 1 pracują — 2 agent m 01:00:00 1.23 USD · 1 zakończonych",
            "Ostatnie (2):", "10:00:00Z OK         read          a.txt — x", "10:00:01Z BŁĄD       shell         ls — y",
            "Wyniki: /r/s (files: 2, reports: 1, nadwyżki: 3)",
            "Ostrzeżenia: guard_source=fallback · wyniki ucięte: 1"])

    def test_sections_subset_and_empty_sections(self):
        empty = {**self.SUMMARY, "jobs": [], "agents": [], "warnings": [], "last_events": []}
        self.assertEqual(status_tool.render_text(empty, ["jobs", "agents", "activity", "warnings"], self.NOW),
                         "Joby: brak\nAgenci: brak\nOstatnie (0):")
        self.assertEqual(status_tool.render_text(self.SUMMARY, ["results"], self.NOW), "Wyniki: /r/s (files: 2, reports: 1, nadwyżki: 3)")

    def test_quiet_compact_and_counters(self):
        self.assertEqual(status_tool.render_quiet(self.SUMMARY), "OK zadania 4/3 · joby 1 · agenci 1 · odmowy 2 · błędy 1")
        self.assertEqual(status_tool.render_counters(self.SUMMARY),
                         "Liczniki: wywołania 9, ok 5, błędy 1, odmowy 2, limity 0, kody 1, zamaskowane 1, ucięte 0")
        self.assertEqual(status_tool.render_compact(self.SUMMARY).split("\n")[:2],
                         ["OK zadania 4/3 · joby 1 · agenci 1 · odmowy 2 · błędy 1", "Ostatnie (2):"])

    def test_markdown_layout(self):
        markdown = status_tool.render_markdown(self.SUMMARY, now=self.NOW)
        blocks = markdown.split("\n\n")
        self.assertEqual([block.split("\n")[0] for block in blocks],
                         ["### Zadania", "### Joby", "### Agenci", "### Ostatnie (2)", "### Wyniki", "### Ostrzeżenia"])
        self.assertIn("- otwarte: 4 (w toku 1, zablokowane 1, gotowe 2)", blocks[0])
        self.assertIn("- po terminie: 2", blocks[0])
        self.assertIn("- job-2 KOD 3 (09:50:01Z)", blocks[1])
        self.assertIn("- 2 agent m 01:00:00 1.23 USD", blocks[2])
        self.assertEqual(status_tool.render_markdown(self.SUMMARY, ["warnings"]).split("\n")[1:], ["- guard_source=fallback", "- wyniki ucięte: 1"])
        self.assertEqual(status_tool.render_markdown({**self.SUMMARY, "warnings": []}, ["warnings"]), "### Ostrzeżenia\n- brak")

    def test_renderers_tolerate_a_sparse_object(self):
        self.assertTrue(status_tool.render_text({}, now=self.NOW).startswith(EMPTY_TASKS))
        self.assertEqual(status_tool.render_quiet({}), "OK zadania 0/0 · joby 0 · agenci 0 · odmowy 0 · błędy 0")
        self.assertIn("### Zadania", status_tool.render_markdown({}))

    def test_fingerprint_ignores_generated_at_own_rows_and_call_counters(self):
        own = "10:00:02Z OK         Status        pulpit — pulpit: zadania 4, joby 1, agenci 1 [3 ms]"
        rows = [*self.SUMMARY["last_events"], own]
        sections = status_tool.SECTIONS
        base_print = status_tool.fingerprint(self.SUMMARY, rows, sections, 10)
        shifted = {**self.SUMMARY, "generated_at": "2030-01-01T00:00:00Z",
                   "counters": {**self.SUMMARY["counters"], "calls": 99, "ok": 50, "unchanged": 4}}
        self.assertEqual(status_tool.fingerprint(shifted, rows + [own], sections, 10), base_print)
        self.assertEqual(base_print["last_events"], self.SUMMARY["last_events"])
        self.assertNotEqual(status_tool.fingerprint({**self.SUMMARY, "counters": {**self.SUMMARY["counters"], "error": 2}}, rows, sections, 10),
                            base_print)

    def test_epoch_parser(self):
        self.assertEqual(status_render._epoch("2026-11-05T10:00:00Z"), status_render._epoch("2026-11-05 10:00:00"))
        self.assertIsNone(status_render._epoch("brak"))
        self.assertIsNone(status_render._epoch(None))


if __name__ == "__main__":
    unittest.main()

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
