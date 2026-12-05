# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/session/src/danaco_session/status.py
# Responsibility:   Narzędzie `Status` programu Session.
# Dependencies:     none
# Author:           Danaco Official
# Version:          1.0.0, 2026-12-05
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Narzędzie `Status` programu Session: pulpit sesji w jednym wywołaniu.

Jedyne źródło danych to `session_summary.build` (obiekt pliku `session.json`). Funkcje `render_*` i `fingerprint` są czyste;
`render_markdown` obsługuje zasób `danaco://session/status` (`ProgramInfo.status_renderer`).
Etag pomija `generated_at`, własne wiersze `Status` w dzienniku i liczniki `calls`, `ok`, `unchanged`."""
from __future__ import annotations

import calendar
import os
import re
import sys
import time
from typing import Any

from danaco_core import activity, cache, preview, results_output, session_summary
from danaco_core import mcp_core as core

sys.dont_write_bytecode = True

TOOL_NAME = "Status"
SECTIONS = ("tasks", "jobs", "agents", "activity", "results", "warnings")
SECTION_TITLES = {"tasks": "Zadania", "jobs": "Joby", "agents": "Agenci", "activity": "Ostatnie", "results": "Wyniki",
                  "warnings": "Ostrzeżenia"}
ACTIVITY_LINES_DEFAULT = 10
ACTIVITY_LINES_MAX = 50
OWN_ROWS_SLACK = 500          # Ile dodatkowych wierszy dziennika czyta odcisk, aby pominąć własne wiersze `status`.
PROGRESS_MAX = 80
JOBS_FINISHED_SHOWN = 5       # Stała ogranicza liczbę zakończonych zadań w wierszu `Joby`.
JOB_LABELS = {"running": activity.STATUS_LABELS["running"], "done": activity.STATUS_LABELS["ok"], "failed": activity.STATUS_LABELS["exited"],
              "stopped": activity.STATUS_LABELS["stopped"], "lost": "UTRACONE"}
AGENT_WORKING_STATES = ("starting", "working")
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
    """Czy serwer udostępnia narzędzie: głowa DANACO_CODE_MCP_CORE_ENABLED i przełącznik DANACO_CODE_MCP_CORE_STATUS_ENABLED (jak Report)."""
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
    try:
        return core.integer_argument(arg, "activity_lines", ACTIVITY_LINES_DEFAULT, 0, ACTIVITY_LINES_MAX)
    except core.ArgumentError as error:
        raise _argument_error(str(error)) from None


# Poniżej leży obsługa czasu.

def _epoch(stamp: Any) -> float | None:
    """Czas ISO UTC (`RRRR-MM-DDTGG:MM:SSZ`, także bez `Z` i ze spacją) jako sekundy epoki; None, gdy napis nie jest czasem."""
    text = str(stamp or "").strip().rstrip("Z").replace(" ", "T")
    try:
        return float(calendar.timegm(time.strptime(text[:19], "%Y-%m-%dT%H:%M:%S")))
    except ValueError:
        return None


def _clock(seconds: float) -> str:
    total = max(0, int(seconds))
    return f"{total // 3600:02d}:{total % 3600 // 60:02d}:{total % 60:02d}"


def _elapsed(stamp: Any, now: float) -> str:
    started = _epoch(stamp)
    return _clock(now - started) if started is not None else "--:--:--"


# Poniżej leży odczyt obiektu pulpitu, który znosi brakujące pola.

def _as_int(value: Any) -> int:
    return value if isinstance(value, int) and not isinstance(value, bool) else 0


def _tasks(summary: dict[str, Any]) -> dict[str, Any]:
    return summary.get("tasks") if isinstance(summary.get("tasks"), dict) else {}


def _counters(summary: dict[str, Any]) -> dict[str, Any]:
    return summary.get("counters") if isinstance(summary.get("counters"), dict) else {}


def _list(summary: dict[str, Any], key: str) -> list[Any]:
    return summary.get(key) if isinstance(summary.get(key), list) else []


def _running_jobs(summary: dict[str, Any]) -> int:
    return sum(1 for job in _list(summary, "jobs") if isinstance(job, dict) and job.get("state") == "running")


def _working_agents(summary: dict[str, Any]) -> int:
    return sum(1 for agent in _list(summary, "agents") if isinstance(agent, dict) and agent.get("state") in AGENT_WORKING_STATES)


# Poniżej leżą wiersze tekstu.

def _tasks_line(summary: dict[str, Any]) -> str:
    tasks = _tasks(summary)
    line = (f"Zadania: {_as_int(tasks.get('open'))} otwarte ({_as_int(tasks.get('in_progress'))} w toku, {_as_int(tasks.get('blocked'))} zablokowane, "
            f"{_as_int(tasks.get('ready'))} gotowe) · {_as_int(tasks.get('done'))} zamkniętych")
    return line + (f" · po terminie: {_as_int(tasks.get('overdue'))}" if _as_int(tasks.get("overdue")) else "")


def _job_entry(job: dict[str, Any], now: float) -> str:
    identifier, state = str(job.get("id", "-")), str(job.get("state", ""))
    label = JOB_LABELS.get(state, state.upper() or "-")
    if state == "running":
        parts = [f"{identifier} {label} {_elapsed(job.get('since'), now)}"]
        percent = job.get("progress_pct")
        if isinstance(percent, (int, float)) and not isinstance(percent, bool):
            parts.append(f"{round(percent)} %")
        if job.get("label"):
            parts.append(str(job["label"]))
        if job.get("last_progress"):
            parts.append("postęp: " + activity.clip(str(job["last_progress"]), PROGRESS_MAX))
        return " · ".join(parts)
    if state == "failed":
        code = job.get("exit_code")
        moment = str(job.get("since", ""))[11:19]
        return f"{identifier} {label}" + (f" {code}" if isinstance(code, int) else "") + (f" ({moment}Z)" if moment else "")
    return f"{identifier} {label}"


def _jobs_line(summary: dict[str, Any], now: float) -> str:
    jobs = [job for job in _list(summary, "jobs") if isinstance(job, dict)]
    if not jobs:
        return "Joby: brak"
    running = [job for job in jobs if job.get("state") == "running"]
    finished = [job for job in jobs if job.get("state") != "running"]
    shown = running + finished[-JOBS_FINISHED_SHOWN:]
    entries = [_job_entry(job, now) for job in shown]
    hidden = len(finished) - min(len(finished), JOBS_FINISHED_SHOWN)
    return "Joby: " + " · ".join(entries + ([f"… +{hidden}"] if hidden else []))


def _agent_entry(agent: dict[str, Any], now: float) -> str:
    cost = agent.get("cost_usd")
    price = f"{cost:.2f}" if isinstance(cost, (int, float)) and not isinstance(cost, bool) else "0.00"
    return (f"{agent.get('number', '-')} {agent.get('type') or '-'} {agent.get('model') or '-'} "
            f"{_elapsed(agent.get('started_at'), now)} {price} USD")


def _agents_line(summary: dict[str, Any], now: float) -> str:
    agents = [agent for agent in _list(summary, "agents") if isinstance(agent, dict)]
    if not agents:
        return "Agenci: brak"
    working = [agent for agent in agents if agent.get("state") in AGENT_WORKING_STATES]
    finished = len(agents) - len(working)
    entries = [_agent_entry(agent, now) for agent in working]
    if finished:
        entries.append(f"{finished} zakończonych")
    return f"Agenci: {len(working)} pracują" + (" — " if working else " · ") + " · ".join(entries)


def _activity_lines(summary: dict[str, Any]) -> list[str]:
    rows = [str(row) for row in _list(summary, "last_events")]
    return [f"Ostatnie ({len(rows)}):", *rows]


def _results_line(summary: dict[str, Any]) -> str:
    results = summary.get("results") if isinstance(summary.get("results"), dict) else {}
    return (f"Wyniki: {summary.get('results_dir', '-')} (files: {_as_int(results.get('files'))}, reports: {_as_int(results.get('reports'))}, "
            f"nadwyżki: {_as_int(results.get('overflow'))})")


def _warnings_line(summary: dict[str, Any]) -> str:
    warnings = [str(item) for item in _list(summary, "warnings")]
    return "Ostrzeżenia: " + " · ".join(warnings) if warnings else ""


def _chosen(summary: dict[str, Any], sections: tuple[str, ...] | list[str] | None) -> tuple[str, ...]:
    return SECTIONS if sections is None else tuple(name for name in SECTIONS if name in sections)


def render_text(summary: dict[str, Any], sections: tuple[str, ...] | list[str] | None = None, now: float | None = None) -> str:
    """Zwraca układ tekstowy pulpitu (verbosity normal): wiersze sekcji w stałej kolejności, wybrane przez `sections` (None = wszystkie).

    Sekcja pusta ma postać `<Nazwa>: brak` (zadania, wyniki i dziennik mają zawsze treść), a wiersz ostrzeżeń znika, gdy ich brak."""
    now = time.time() if now is None else now
    lines: list[str] = []
    for name in _chosen(summary, sections):
        if name == "tasks":
            lines.append(_tasks_line(summary))
        elif name == "jobs":
            lines.append(_jobs_line(summary, now))
        elif name == "agents":
            lines.append(_agents_line(summary, now))
        elif name == "activity":
            lines += _activity_lines(summary)
        elif name == "results":
            lines.append(_results_line(summary))
        elif _warnings_line(summary):
            lines.append(_warnings_line(summary))
    return "\n".join(lines) if lines else "Ostrzeżenia: brak"


def render_quiet(summary: dict[str, Any]) -> str:
    """Zwraca jeden wiersz (verbosity quiet): zadania otwarte/zamknięte, joby w toku, agenci pracujący, odmowy i błędy."""
    tasks, counters = _tasks(summary), _counters(summary)
    return (f"OK zadania {_as_int(tasks.get('open'))}/{_as_int(tasks.get('done'))} · joby {_running_jobs(summary)} · agenci {_working_agents(summary)}"
            f" · odmowy {_as_int(counters.get('denied'))} · błędy {_as_int(counters.get('error'))}")


def render_counters(summary: dict[str, Any]) -> str:
    """Zwraca wiersz `Liczniki`, który kod dodaje w verbosity verbose."""
    counters = _counters(summary)
    names = (("wywołania", "calls"), ("ok", "ok"), ("błędy", "error"), ("odmowy", "denied"), ("limity", "limit"), ("kody", "exited"),
             ("zamaskowane", "masked"), ("ucięte", "truncated"))
    return "Liczniki: " + ", ".join(f"{label} {_as_int(counters.get(key))}" for label, key in names)


def render_compact(summary: dict[str, Any], sections: tuple[str, ...] | list[str] | None = None) -> str:
    """Postać compact: wiersz quiet i, gdy sekcja activity jest wybrana, sekcja Ostatnie."""
    lines = [render_quiet(summary)]
    if "activity" in _chosen(summary, sections):
        lines += _activity_lines(summary)
    return "\n".join(lines)


def render_markdown(summary: dict[str, Any], sections: tuple[str, ...] | list[str] | None = None, now: float | None = None) -> str:
    """Zwraca pulpit jako Markdown: sekcje jako nagłówki `###` z listami; to publiczny render także dla zasobu `danaco://session/status`.

    `summary` to obiekt `session_summary.build` (albo zawartość `session.json`); `sections` wybiera podzbiór (None = wszystkie)."""
    now = time.time() if now is None else now
    blocks: list[str] = []
    for name in _chosen(summary, sections):
        if name == "tasks":
            tasks = _tasks(summary)
            items = [f"otwarte: {_as_int(tasks.get('open'))} (w toku {_as_int(tasks.get('in_progress'))}, zablokowane {_as_int(tasks.get('blocked'))}, "
                     f"gotowe {_as_int(tasks.get('ready'))})", f"zamknięte: {_as_int(tasks.get('done'))}"]
            if _as_int(tasks.get("overdue")):
                items.append(f"po terminie: {_as_int(tasks.get('overdue'))}")
            blocks.append("### Zadania\n" + "\n".join(f"- {item}" for item in items))
        elif name == "jobs":
            line = _jobs_line(summary, now)
            body = [f"- {entry}" for entry in line.removeprefix("Joby: ").split("\n")] if line != "Joby: brak" else ["- brak"]
            blocks.append("### Joby\n" + "\n".join(_markdown_entries(summary, now) or body))
        elif name == "agents":
            blocks.append("### Agenci\n" + "\n".join(_markdown_agents(summary, now)))
        elif name == "activity":
            rows = [str(row) for row in _list(summary, "last_events")]
            blocks.append(f"### Ostatnie ({len(rows)})" + ("\n" + "\n".join(f"- {row}" for row in rows) if rows else ""))
        elif name == "results":
            results = summary.get("results") if isinstance(summary.get("results"), dict) else {}
            blocks.append(f"### Wyniki\n- katalog: {summary.get('results_dir', '-')}\n- files: {_as_int(results.get('files'))} · reports: "
                          f"{_as_int(results.get('reports'))} · nadwyżki: {_as_int(results.get('overflow'))}")
        else:
            warnings = [str(item) for item in _list(summary, "warnings")]
            if warnings:
                blocks.append("### Ostrzeżenia\n" + "\n".join(f"- {item}" for item in warnings))
    return "\n\n".join(blocks) if blocks else "### Ostrzeżenia\n- brak"


def _markdown_entries(summary: dict[str, Any], now: float) -> list[str]:
    jobs = [job for job in _list(summary, "jobs") if isinstance(job, dict)]
    running = [job for job in jobs if job.get("state") == "running"]
    finished = [job for job in jobs if job.get("state") != "running"]
    shown = running + finished[-JOBS_FINISHED_SHOWN:]
    hidden = len(finished) - min(len(finished), JOBS_FINISHED_SHOWN)
    return [f"- {_job_entry(job, now)}" for job in shown] + ([f"- … +{hidden}"] if hidden else [])


def _markdown_agents(summary: dict[str, Any], now: float) -> list[str]:
    agents = [agent for agent in _list(summary, "agents") if isinstance(agent, dict)]
    if not agents:
        return ["- brak"]
    working = [agent for agent in agents if agent.get("state") in AGENT_WORKING_STATES]
    rows = [f"- pracują: {len(working)}"] + [f"- {_agent_entry(agent, now)}" for agent in working]
    return rows + ([f"- zakończonych: {len(agents) - len(working)}"] if len(agents) > len(working) else [])


# Poniżej leży obliczanie etagu.

def fingerprint(summary: dict[str, Any], rows: list[str], sections: tuple[str, ...], lines: int) -> dict[str, Any]:
    """Zwraca odcisk pulpitu do etagu: wybrane sekcje bez `generated_at`; w dzienniku bez własnych wierszy `status` (`rows` = szeroki ogon
    dziennika), a liczniki bez `calls`, `ok` i `unchanged`."""
    keys = {key for name in sections for key in SECTION_KEYS[name]}
    stable = {key: value for key, value in summary.items() if key in keys and key != "last_events"}
    stable["counters"] = {key: _counters(summary).get(key) for key in ETAG_COUNTERS}
    stable["running"] = summary.get("running", [])
    if "activity" in sections:
        stable["last_events"] = [row for row in rows if not OWN_ROW.match(row)][-lines:] if lines > 0 else []
    return stable


# Poniżej leży obsługa narzędzia.

def _data(summary: dict[str, Any], sections: tuple[str, ...]) -> dict[str, Any]:
    keys = set(BASE_KEYS) | {key for name in sections for key in SECTION_KEYS[name]}
    return {key: value for key, value in summary.items() if key in keys}


def _alias_fields(ctx: core.Context) -> None:
    """Nazwa sekcji `activity` w `fields` wskazuje pole danych `last_events` (klucz `activity` jest zarezerwowany przez rdzeń);
    `results` dodaje też `results_dir`."""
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
