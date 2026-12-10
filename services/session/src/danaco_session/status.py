# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/session/src/danaco_session/status.py
# Responsibility:   Narzędzie `Status` programu Session.
# Dependencies:     services/session/src/danaco_session/status_render.py
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Narzędzie `Status` programu Session: pulpit sesji w jednym wywołaniu.

Jedyne źródło danych to `session_summary.build` (obiekt pliku `session.json`). Funkcje `render_*` (moduł `status_render`) i `fingerprint`
są czyste; `render_markdown` obsługuje zasób `danaco://session/status` (`ProgramInfo.status_renderer`).
Etag pomija `generated_at`, własne wiersze `Status` w dzienniku i liczniki `calls`, `ok`, `unchanged`."""
from __future__ import annotations

import os
import re
import sys
import time
from typing import Any

from danaco_core import activity, cache, preview, results_output, session_summary
from danaco_core import mcp_core as core
from danaco_session.status_render import (SECTIONS, _as_int, _counters, _running_jobs, _tasks, _working_agents, render_compact,
                                          render_counters, render_markdown, render_quiet, render_text)

sys.dont_write_bytecode = True

TOOL_NAME = "Status"
SECTION_TITLES = {"tasks": "Zadania", "jobs": "Joby", "agents": "Agenci", "activity": "Ostatnie", "results": "Wyniki",
                  "warnings": "Ostrzeżenia"}
ACTIVITY_LINES_DEFAULT = 10
ACTIVITY_LINES_MAX = 50
OWN_ROWS_SLACK = 500          # Ile dodatkowych wierszy dziennika czyta odcisk, aby pominąć własne wiersze `status`.
#: Liczniki wchodzące do etagu: bez `calls`, `ok` i `unchanged`, które zwiększa każde wywołanie narzędzia (także to).
ETAG_COUNTERS = ("error", "denied", "limit", "exited", "stopped", "masked", "truncated", "partial")
OWN_ROW = re.compile(r"^\d{2}:\d{2}:\d{2}Z .{10} Status\s")
BASE_KEYS = ("schema_version", "generated_at", "session", "account", "server", "counters", "running")
SECTION_KEYS = {"tasks": ("tasks",), "jobs": ("jobs",), "agents": ("agents",), "activity": ("last_events",),
                "results": ("results_dir", "results"), "warnings": ("warnings",)}
ALLOWED_TEXT = ", ".join(SECTIONS)

DESCRIPTION = (
    "Zwraca pulpit sesji: otwarte zadania, zadania powłoki w tle, agenci, ostatnie zdarzenia dziennika, katalog wyników i ostrzeżenia.\n\n"
    "# Instrukcje\n"
    "- Należy używać przed podsumowaniem dla użytkownika, po dłuższej pracy i po powrocie do sesji.\n"
    "- unchanged_since z etagiem poprzedniego wyniku (verbosity verbose albo meta) zwraca samo potwierdzenie braku zmian, "
    "dopóki stan sesji się nie zmienił; to tanie odpytywanie. Własne wywołania pulpitu nie zmieniają etagu.\n"
    "- sections zawęża pulpit do wybranych sekcji, a activity_lines ustawia liczbę ostatnich wierszy dziennika.\n"
    "- Wynik jest tym samym obiektem co plik session.json; format json zwraca go w całości.\n\n"
    "NIE należy używać do odczytu treści zadania; służy do tego TaskGet. "
    "NIE należy używać do odczytu wyjścia zadania w tle; służy do tego Jobs. "
    "NIGDY nie należy odpytywać pulpitu w pętli bez unchanged_since ani oczekiwać w nim treści zadań agentów.\n\n"
    "Przykłady: {}; {sections: [„jobs”, „agents”]}; {verbosity: „quiet”}.")


def enabled() -> bool:
    """Czy serwer udostępnia narzędzie: przełącznik obszaru DANACO_CODE_MCP_CORE_ENABLED i przełącznik DANACO_CODE_MCP_CORE_STATUS_ENABLED (jak Report)."""
    return core.area_enabled("CORE") and bool(core.setting("CORE", "STATUS_ENABLED", default=True, kind="bool"))


# Poniżej leżą argumenty.

def _argument_error(message: str) -> core.ToolError:
    return core.ToolError("invalid_argument", f"Błąd argumentów: {message}", 'Przykład: sections=["jobs","agents"], activity_lines=5.')


def parse_sections(value: Any) -> tuple[str, ...]:
    """Sekcje w kolejności pulpitu; brak albo pusta lista oznacza wszystkie. Nieznana nazwa daje błąd z listą dozwolonych."""
    if value is None or value == []:
        return SECTIONS
    if not isinstance(value, list) or not all(isinstance(item, str) for item in value):
        raise _argument_error(f"sections: dozwolone {ALLOWED_TEXT}")
    if len(value) > len(SECTIONS) or any(item not in SECTIONS for item in value):
        raise _argument_error(f"sections: dozwolone {ALLOWED_TEXT}")
    return tuple(name for name in SECTIONS if name in value)


def parse_activity_lines(arg: dict[str, Any]) -> int:
    """Funkcja zwraca liczbę wierszy dziennika z pola `activity_lines`; wartość spoza zakresu 0–50 daje błąd argumentów."""
    try:
        return core.integer_argument(arg, "activity_lines", ACTIVITY_LINES_DEFAULT, 0, ACTIVITY_LINES_MAX)
    except core.ArgumentError as error:
        raise _argument_error(str(error)) from None


# Poniżej leży obliczanie etagu.

def fingerprint(summary: dict[str, Any], rows: list[str], sections: tuple[str, ...], lines: int) -> dict[str, Any]:
    """Funkcja zwraca odcisk pulpitu do etagu: wybrane sekcje bez `generated_at`.

    Dziennik nie zawiera własnych wierszy `status` (`rows` to szeroki ogon dziennika), a liczniki nie zawierają `calls`, `ok` i `unchanged`."""
    keys = {key for name in sections for key in SECTION_KEYS[name]}
    stable = {key: value for key, value in summary.items() if key in keys and key != "last_events"}
    stable["counters"] = {key: _counters(summary).get(key) for key in ETAG_COUNTERS}
    stable["running"] = summary.get("running", [])
    if "activity" in sections:
        stable["last_events"] = [row for row in rows if not OWN_ROW.match(row)][-lines:] if lines > 0 else []
    return stable


# Poniżej leży obsługa narzędzia.

def _data(summary: dict[str, Any], sections: tuple[str, ...]) -> dict[str, Any]:
    """Funkcja zwraca dane strukturalne wyniku: pola bazowe i pola wybranych sekcji obiektu pulpitu."""
    keys = set(BASE_KEYS) | {key for name in sections for key in SECTION_KEYS[name]}
    return {key: value for key, value in summary.items() if key in keys}


def _alias_fields(ctx: core.Context) -> None:
    """Funkcja zamienia nazwy sekcji w polu `fields` na nazwy pól danych.

    Nazwa `activity` wskazuje pole `last_events` (klucz `activity` jest zarezerwowany przez rdzeń), a `results` dodaje też `results_dir`."""
    if not ctx.fields:
        return
    fields: list[str] = []
    for field in ctx.fields:
        head, _, rest = field.partition(".")
        fields.append("last_events" + (f".{rest}" if rest else "") if head == "activity" else field)
        if head == "results" and "results_dir" not in ctx.fields:
            fields.append("results_dir")
    ctx.fields = fields


def _add_links(result: core.ToolResult, session: str) -> None:
    """Odnośniki: zasoby `danaco://session/…` (gdy ten proces je obsługuje) albo pliki sesji istniejące na dysku (`file://`)."""
    directory = results_output.session_dir(session)
    candidates = (("danaco://session/status", "", "pulpit sesji", "text/markdown", True),
                  ("danaco://session/session.json", os.path.join(directory, session_summary.FILE_NAME), "pulpit sesji (session.json)",
                   "application/json", True),
                  ("danaco://session/tasks.md", os.path.join(directory, "tasks.md"), "tablica zadań sesji", "text/markdown", False),
                  ("danaco://session/activity.md", os.path.join(directory, "activity.md"), "dziennik aktywności sesji", "text/markdown", True))
    for uri, path, description, mime, always in candidates:
        if core._resource_registered(uri):  # noqa: SLF001 — rdzeń rozstrzyga, czy adres danaco:// jest obsługiwany w tym procesie
            if always or os.path.exists(path):
                item = core.link_item(uri, description, mime)
                item["path"] = path
                result.links.append(item)
        elif path and os.path.isfile(path):
            result.add_link(path, description, mime)


def status(arg: dict[str, Any], ctx: core.Context) -> core.ToolResult:
    """Funkcja obsługuje narzędzie Status i zwraca pulpit sesji; wyłączone narzędzie daje błąd `disabled`."""
    if not enabled():
        raise core.ToolError("disabled", "Pulpit sesji jest wyłączony (DANACO_CODE_MCP_CORE_STATUS_ENABLED=0 albo DANACO_CODE_MCP_CORE_ENABLED=0).")
    sections = parse_sections(arg.get("sections"))
    lines = parse_activity_lines(arg)
    _alias_fields(ctx)
    wanted = lines if "activity" in sections else 0
    built = session_summary.build(results_output.session_dir(ctx.session), limit_events=wanted + (OWN_ROWS_SLACK if wanted else 0),
                                  session=ctx.session)
    rows = [str(row) for row in built.get("last_events", [])]
    summary = {**built, "last_events": rows[-wanted:] if wanted else []}
    now = time.time()
    quiet = render_quiet(summary)
    text = render_compact(summary, sections) if ctx.fmt == "compact" else render_text(summary, sections, now)
    if ctx.verbosity == "verbose" and ctx.fmt != "compact":
        text += "\n" + render_counters(summary)
    result = core.ToolResult(
        data=_data(summary, sections), text=text, markdown=render_markdown(summary, sections, now), confirm={"quiet": quiet, "compact": quiet},
        etag=cache.etag(fingerprint(summary, rows, sections, wanted)),
        digest=f"pulpit: zadania {_as_int(_tasks(summary).get('open'))}, joby {_running_jobs(summary)}, agenci {_working_agents(summary)}",
        target="pulpit" if sections == SECTIONS else ",".join(sections), allow_save=False)
    _add_links(result, ctx.session)
    if not ctx.unchanged_since:  # Odpytywanie pulpitu z etagiem nie wypiera zdarzeń raportu z podglądu.
        preview.emit("report", TOOL_NAME, state="ok", target=result.target, summary=result.digest)
    return result


def _target(arg: dict[str, Any]) -> str:
    """Cel w wierszu dziennika: nazwy wybranych sekcji albo `pulpit`; niepoprawne `sections` (błąd argumentów) daje `pulpit`."""
    chosen = arg.get("sections")
    if isinstance(chosen, list) and chosen and all(isinstance(item, str) for item in chosen):
        return activity.clip(",".join(chosen), 60)
    return "pulpit"


def spec() -> core.ToolSpec:
    """Zwraca definicję narzędzia Status."""
    return core.ToolSpec(
        TOOL_NAME, status, "Pulpit sesji", DESCRIPTION,
        {"sections": {"type": "array", "items": {"type": "string", "enum": list(SECTIONS)}, "maxItems": len(SECTIONS),
                      "description": f"Sekcje pulpitu do zwrócenia: {ALLOWED_TEXT}; najwyżej {len(SECTIONS)}. Domyślnie wszystkie."},
         "activity_lines": {"type": "integer", "minimum": 0, "maximum": ACTIVITY_LINES_MAX,
                            "description": f"Liczba ostatnich wierszy dziennika aktywności w sekcji activity. Domyślnie {ACTIVITY_LINES_DEFAULT}."}},
        [], {"readOnlyHint": True, "destructiveHint": False, "idempotentHint": True, "openWorldHint": False},
        {"schema_version": {"type": "integer"}, "generated_at": {"type": "string"}, "session": {"type": "string"},
         "account": {"type": "string"}, "server": {"type": "string"}, "counters": {"type": "object"}, "running": {"type": "array"},
         "tasks": {"type": "object"}, "jobs": {"type": "array"}, "agents": {"type": "array"}, "last_events": {"type": "array"},
         "results_dir": {"type": "string"}, "results": {"type": "object"}, "warnings": {"type": "array"}},
        "report", target=_target, mask_output=True)

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
