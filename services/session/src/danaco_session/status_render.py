# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/session/src/danaco_session/status_render.py
# Responsibility:   Układy pulpitu narzędzia `Status`: tekst, wiersz quiet, liczniki, compact i Markdown.
# Dependencies:     packages/core/src/danaco_core/activity.py
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Układy pulpitu narzędzia `Status` programu Session.

Funkcje są czyste: przyjmują obiekt `session_summary.build` (albo zawartość `session.json`) i zwracają tekst. Odczyt pól znosi brakujące
albo błędne wartości, więc uszkodzony plik `session.json` daje pulpit z zerami, a nie wyjątek."""
from __future__ import annotations

import calendar
import time
from collections.abc import Callable
from typing import Any

from danaco_core import activity

SECTIONS = ("tasks", "jobs", "agents", "activity", "results", "warnings")
PROGRESS_MAX = 80
JOBS_FINISHED_SHOWN = 5       # Stała ogranicza liczbę zakończonych zadań w wierszu `Joby`.
JOB_LABELS = {"running": activity.STATUS_LABELS["running"], "done": activity.STATUS_LABELS["ok"], "failed": activity.STATUS_LABELS["exited"],
              "stopped": activity.STATUS_LABELS["stopped"], "lost": "UTRACONE"}
AGENT_WORKING_STATES = ("starting", "working")
Sections = tuple[str, ...] | list[str] | None


# Poniżej leży obsługa czasu.

def _epoch(stamp: Any) -> float | None:
    """Funkcja zamienia czas ISO UTC (`RRRR-MM-DDTGG:MM:SSZ`, także bez `Z` i ze spacją) na sekundy epoki albo zwraca None."""
    text = str(stamp or "").strip().rstrip("Z").replace(" ", "T")
    try:
        return float(calendar.timegm(time.strptime(text[:19], "%Y-%m-%dT%H:%M:%S")))
    except ValueError:
        return None


def _clock(seconds: float) -> str:
    """Funkcja zwraca czas trwania w postaci `GG:MM:SS`; wartość ujemna daje `00:00:00`."""
    total = max(0, int(seconds))
    return f"{total // 3600:02d}:{total % 3600 // 60:02d}:{total % 60:02d}"


def _elapsed(stamp: Any, now: float) -> str:
    """Funkcja zwraca czas od chwili `stamp` do `now` w postaci `GG:MM:SS` albo `--:--:--`, gdy `stamp` nie jest czasem."""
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


def _results(summary: dict[str, Any]) -> dict[str, Any]:
    return summary.get("results") if isinstance(summary.get("results"), dict) else {}


def _running_jobs(summary: dict[str, Any]) -> int:
    return sum(1 for job in _list(summary, "jobs") if isinstance(job, dict) and job.get("state") == "running")


def _working_agents(summary: dict[str, Any]) -> int:
    return sum(1 for agent in _list(summary, "agents") if isinstance(agent, dict) and agent.get("state") in AGENT_WORKING_STATES)


def _shown_jobs(summary: dict[str, Any]) -> tuple[list[dict[str, Any]], int]:
    """Funkcja zwraca zadania do pokazania (wszystkie w toku i ostatnie zakończone) oraz liczbę pominiętych zakończonych zadań."""
    jobs = [job for job in _list(summary, "jobs") if isinstance(job, dict)]
    running = [job for job in jobs if job.get("state") == "running"]
    finished = [job for job in jobs if job.get("state") != "running"]
    return running + finished[-JOBS_FINISHED_SHOWN:], len(finished) - min(len(finished), JOBS_FINISHED_SHOWN)


def _chosen(sections: Sections) -> tuple[str, ...]:
    """Funkcja zwraca wybrane sekcje w stałej kolejności pulpitu; wartość None wybiera wszystkie sekcje."""
    return SECTIONS if sections is None else tuple(name for name in SECTIONS if name in sections)


# Poniżej leżą wpisy zadań i agentów.

def _running_entry(job: dict[str, Any], identifier: str, label: str, now: float) -> str:
    """Funkcja zwraca wpis zadania w toku: czas, procent postępu, etykietę i ostatni komunikat postępu."""
    parts = [f"{identifier} {label} {_elapsed(job.get('since'), now)}"]
    percent = job.get("progress_pct")
    if isinstance(percent, (int, float)) and not isinstance(percent, bool):
        parts.append(f"{round(percent)} %")
    if job.get("label"):
        parts.append(str(job["label"]))
    if job.get("last_progress"):
        parts.append("postęp: " + activity.clip(str(job["last_progress"]), PROGRESS_MAX))
    return " · ".join(parts)


def _job_entry(job: dict[str, Any], now: float) -> str:
    """Funkcja zwraca wpis zadania w tle; zadanie nieudane ma kod wyjścia i godzinę zakończenia."""
    identifier, state = str(job.get("id", "-")), str(job.get("state", ""))
    label = JOB_LABELS.get(state, state.upper() or "-")
    if state == "running":
        return _running_entry(job, identifier, label, now)
    if state == "failed":
        code = job.get("exit_code")
        moment = str(job.get("since", ""))[11:19]
        return f"{identifier} {label}" + (f" {code}" if isinstance(code, int) else "") + (f" ({moment}Z)" if moment else "")
    return f"{identifier} {label}"


def _agent_entry(agent: dict[str, Any], now: float) -> str:
    """Funkcja zwraca wpis agenta: numer, typ, model, czas pracy i koszt w USD."""
    cost = agent.get("cost_usd")
    price = f"{cost:.2f}" if isinstance(cost, (int, float)) and not isinstance(cost, bool) else "0.00"
    return (f"{agent.get('number', '-')} {agent.get('type') or '-'} {agent.get('model') or '-'} "
            f"{_elapsed(agent.get('started_at'), now)} {price} USD")


# Poniżej leżą wiersze układu tekstowego.

def _tasks_line(summary: dict[str, Any]) -> str:
    """Funkcja zwraca wiersz `Zadania` z liczbą zadań otwartych, w toku, zablokowanych, gotowych, zamkniętych i po terminie."""
    tasks = _tasks(summary)
    line = (f"Zadania: {_as_int(tasks.get('open'))} otwarte ({_as_int(tasks.get('in_progress'))} w toku, {_as_int(tasks.get('blocked'))} zablokowane, "
            f"{_as_int(tasks.get('ready'))} gotowe) · {_as_int(tasks.get('done'))} zamkniętych")
    return line + (f" · po terminie: {_as_int(tasks.get('overdue'))}" if _as_int(tasks.get("overdue")) else "")


def _jobs_line(summary: dict[str, Any], now: float) -> str:
    """Funkcja zwraca wiersz `Joby` albo `Joby: brak`, gdy sesja nie ma zadań w tle."""
    shown, hidden = _shown_jobs(summary)
    if not shown:
        return "Joby: brak"
    return "Joby: " + " · ".join([_job_entry(job, now) for job in shown] + ([f"… +{hidden}"] if hidden else []))


def _agents_line(summary: dict[str, Any], now: float) -> str:
    """Funkcja zwraca wiersz `Agenci` z agentami pracującymi i liczbą zakończonych albo `Agenci: brak`."""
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
    """Funkcja zwraca nagłówek `Ostatnie (N):` i ostatnie wiersze dziennika aktywności."""
    rows = [str(row) for row in _list(summary, "last_events")]
    return [f"Ostatnie ({len(rows)}):", *rows]


def _results_line(summary: dict[str, Any]) -> str:
    """Funkcja zwraca wiersz `Wyniki` z katalogiem wyników i liczbą plików, raportów i nadwyżek."""
    results = _results(summary)
    return (f"Wyniki: {summary.get('results_dir', '-')} (files: {_as_int(results.get('files'))}, reports: {_as_int(results.get('reports'))}, "
            f"nadwyżki: {_as_int(results.get('overflow'))})")


def _warnings_line(summary: dict[str, Any]) -> str:
    """Funkcja zwraca wiersz `Ostrzeżenia` albo pusty napis, gdy ostrzeżeń nie ma."""
    warnings = [str(item) for item in _list(summary, "warnings")]
    return "Ostrzeżenia: " + " · ".join(warnings) if warnings else ""


TEXT_SECTIONS: dict[str, Callable[[dict[str, Any], float], list[str]]] = {
    "tasks": lambda summary, now: [_tasks_line(summary)],
    "jobs": lambda summary, now: [_jobs_line(summary, now)],
    "agents": lambda summary, now: [_agents_line(summary, now)],
    "activity": lambda summary, now: _activity_lines(summary),
    "results": lambda summary, now: [_results_line(summary)],
    "warnings": lambda summary, now: [line for line in (_warnings_line(summary),) if line],
}


def render_text(summary: dict[str, Any], sections: Sections = None, now: float | None = None) -> str:
    """Funkcja zwraca układ tekstowy pulpitu (verbosity normal): wiersze wybranych sekcji w stałej kolejności.

    Sekcja pusta ma postać `<Nazwa>: brak` (zadania, wyniki i dziennik mają zawsze treść), a wiersz ostrzeżeń znika, gdy ich brak."""
    moment = time.time() if now is None else now
    lines = [line for name in _chosen(sections) for line in TEXT_SECTIONS[name](summary, moment)]
    return "\n".join(lines) if lines else "Ostrzeżenia: brak"


def render_quiet(summary: dict[str, Any]) -> str:
    """Funkcja zwraca jeden wiersz (verbosity quiet): zadania otwarte i zamknięte, joby w toku, agentów pracujących, odmowy i błędy."""
    tasks, counters = _tasks(summary), _counters(summary)
    return (f"OK zadania {_as_int(tasks.get('open'))}/{_as_int(tasks.get('done'))} · joby {_running_jobs(summary)} · agenci {_working_agents(summary)}"
            f" · odmowy {_as_int(counters.get('denied'))} · błędy {_as_int(counters.get('error'))}")


def render_counters(summary: dict[str, Any]) -> str:
    """Funkcja zwraca wiersz `Liczniki`, który narzędzie dodaje w verbosity verbose."""
    counters = _counters(summary)
    names = (("wywołania", "calls"), ("ok", "ok"), ("błędy", "error"), ("odmowy", "denied"), ("limity", "limit"), ("kody", "exited"),
             ("zamaskowane", "masked"), ("ucięte", "truncated"))
    return "Liczniki: " + ", ".join(f"{label} {_as_int(counters.get(key))}" for label, key in names)


def render_compact(summary: dict[str, Any], sections: Sections = None) -> str:
    """Funkcja zwraca postać compact: wiersz quiet i, gdy sekcja activity jest wybrana, sekcję Ostatnie."""
    lines = [render_quiet(summary)]
    if "activity" in _chosen(sections):
        lines += _activity_lines(summary)
    return "\n".join(lines)


# Poniżej leżą bloki układu Markdown.

def _markdown_tasks(summary: dict[str, Any], now: float) -> str:
    """Funkcja zwraca blok `### Zadania` z listą liczników zadań."""
    tasks = _tasks(summary)
    items = [f"otwarte: {_as_int(tasks.get('open'))} (w toku {_as_int(tasks.get('in_progress'))}, zablokowane {_as_int(tasks.get('blocked'))}, "
             f"gotowe {_as_int(tasks.get('ready'))})", f"zamknięte: {_as_int(tasks.get('done'))}"]
    if _as_int(tasks.get("overdue")):
        items.append(f"po terminie: {_as_int(tasks.get('overdue'))}")
    return "### Zadania\n" + "\n".join(f"- {item}" for item in items)


def _markdown_jobs(summary: dict[str, Any], now: float) -> str:
    """Funkcja zwraca blok `### Joby` z wpisami zadań w tle albo z wpisem `brak`."""
    shown, hidden = _shown_jobs(summary)
    rows = [f"- {_job_entry(job, now)}" for job in shown] + ([f"- … +{hidden}"] if hidden else [])
    return "### Joby\n" + "\n".join(rows or ["- brak"])


def _markdown_agents(summary: dict[str, Any], now: float) -> str:
    """Funkcja zwraca blok `### Agenci` z liczbą agentów pracujących, ich wpisami i liczbą zakończonych."""
    agents = [agent for agent in _list(summary, "agents") if isinstance(agent, dict)]
    if not agents:
        return "### Agenci\n- brak"
    working = [agent for agent in agents if agent.get("state") in AGENT_WORKING_STATES]
    rows = [f"- pracują: {len(working)}"] + [f"- {_agent_entry(agent, now)}" for agent in working]
    rows += [f"- zakończonych: {len(agents) - len(working)}"] if len(agents) > len(working) else []
    return "### Agenci\n" + "\n".join(rows)


def _markdown_activity(summary: dict[str, Any], now: float) -> str:
    """Funkcja zwraca blok `### Ostatnie (N)` z ostatnimi wierszami dziennika."""
    rows = [str(row) for row in _list(summary, "last_events")]
    return f"### Ostatnie ({len(rows)})" + ("\n" + "\n".join(f"- {row}" for row in rows) if rows else "")


def _markdown_results(summary: dict[str, Any], now: float) -> str:
    """Funkcja zwraca blok `### Wyniki` z katalogiem wyników i liczbą plików, raportów i nadwyżek."""
    results = _results(summary)
    return (f"### Wyniki\n- katalog: {summary.get('results_dir', '-')}\n- files: {_as_int(results.get('files'))} · reports: "
            f"{_as_int(results.get('reports'))} · nadwyżki: {_as_int(results.get('overflow'))}")


def _markdown_warnings(summary: dict[str, Any], now: float) -> str:
    """Funkcja zwraca blok `### Ostrzeżenia` albo pusty napis, gdy ostrzeżeń nie ma."""
    warnings = [str(item) for item in _list(summary, "warnings")]
    return "### Ostrzeżenia\n" + "\n".join(f"- {item}" for item in warnings) if warnings else ""


MARKDOWN_SECTIONS: dict[str, Callable[[dict[str, Any], float], str]] = {
    "tasks": _markdown_tasks, "jobs": _markdown_jobs, "agents": _markdown_agents, "activity": _markdown_activity,
    "results": _markdown_results, "warnings": _markdown_warnings,
}


def render_markdown(summary: dict[str, Any], sections: Sections = None, now: float | None = None) -> str:
    """Funkcja zwraca pulpit jako Markdown: sekcje jako nagłówki `###` z listami.

    To publiczny układ także dla zasobu `danaco://session/status`. `summary` to obiekt `session_summary.build` (albo zawartość
    `session.json`), a `sections` wybiera podzbiór sekcji (None oznacza wszystkie)."""
    moment = time.time() if now is None else now
    blocks = [block for name in _chosen(sections) if (block := MARKDOWN_SECTIONS[name](summary, moment))]
    return "\n\n".join(blocks) if blocks else "### Ostrzeżenia\n- brak"

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
