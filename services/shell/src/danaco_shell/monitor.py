# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/shell/src/danaco_shell/monitor.py
# Responsibility:   Narzędzie Monitor.
# Dependencies:     none
# Author:           Danaco Official
# Version:          1.0.0, 2026-12-05
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Narzędzie Monitor: obserwacja strumieniowa wyjścia zadań w tle (jedno zadanie albo wszystkie działające) z filtrem wierszy.

Kursor niesie przesunięcia stdout i stderr każdego obserwowanego zadania oraz zbiór zadań już zgłoszonych jako zakończone, więc kolejne
wywołanie z `cursor` zwraca wyłącznie nowe wiersze i nowe zdarzenia końca. Podczas oczekiwania ostatni wiersz trafia do powiadomień postępu.
"""
from __future__ import annotations

import base64
import json
import re
import time
from typing import Any

from danaco_core import mcp_core as core
from danaco_core import mcp_guard
from danaco_core import mcp_notify
from danaco_shell import jobs as shell_jobs

UNTIL = ("match", "exit", "timeout")
#: Stała określa najdłuższe oczekiwanie jednego wywołania (reguła trzech sekund, taksonomia nazw, sekcja „Program Danaco Shell”) i ma tę samą wartość co `tools.WAIT_MAX_S`.
WAIT_MAX_S = 3
READ_LIMIT = 256 * 1024
POLL_S = 0.25


def encode_cursor(state: dict[str, Any]) -> str:
    return base64.urlsafe_b64encode(json.dumps(state, separators=(",", ":")).encode()).decode().rstrip("=")


def decode_cursor(value: str) -> dict[str, Any]:
    if not value:
        return {"offsets": {}, "reported": [], "since": 0.0}
    try:
        data = json.loads(base64.urlsafe_b64decode(value + "=" * (-len(value) % 4)))
    except (ValueError, TypeError):
        raise core.ArgumentError("Pole cursor nie pochodzi z wyniku Monitor.") from None
    if not isinstance(data, dict):
        raise core.ArgumentError("Pole cursor nie pochodzi z wyniku Monitor.")
    try:
        since = float(data.get("since") or 0.0)
    except (TypeError, ValueError):
        since = 0.0
    return {"offsets": dict(data.get("offsets") or {}), "reported": list(data.get("reported") or []), "since": since}


def read_new(path: str, offset: int, final: bool) -> tuple[list[str], int]:
    """Nowe pełne wiersze pliku od `offset` (niepełny ostatni wiersz czeka, chyba że zadanie się zakończyło)."""
    try:
        with open(path, "rb") as handle:
            handle.seek(offset)
            data = handle.read(READ_LIMIT)
    except OSError:
        return [], offset
    if not data:
        return [], offset
    cut = data.rfind(b"\n")
    if cut < 0 and not final and len(data) < READ_LIMIT:
        return [], offset
    chunk = data if (final or cut < 0) else data[:cut + 1]
    text = shell_jobs.clean_text(chunk.decode("utf-8", "replace"))
    return [line for line in text.splitlines() if line.strip()], offset + len(chunk)


def watched_jobs(mgr: shell_jobs.JobManager, job_id: str, offsets: dict[str, Any], since: float = 0.0,
                 reported: list[str] | None = None) -> list[shell_jobs.Job]:
    """Zwraca zadanie wskazane albo działające zadania w tle; z kursorem także zadania zakończone po poprzednim przeglądzie (start i koniec między wywołaniami)."""
    if job_id:
        try:
            return [mgr.get(job_id)]
        except shell_jobs.JobNotFound:
            raise core.ToolError("not_found", f"Zadanie {job_id} nie istnieje w tej sesji.", "Lista zadań: Jobs z action=list.") from None
    jobs = mgr.list_jobs(background_only=True)
    done = set(reported or [])
    return [job for job in jobs if not job.finished or job.job_id in offsets
            or (since and job.job_id not in done and (job.ended or time.time()) >= since)]


def collect(mgr: shell_jobs.JobManager, jobs: list[shell_jobs.Job], state: dict[str, Any], pattern: re.Pattern[str] | None,
            limit: int) -> tuple[list[str], list[str]]:
    lines: list[str] = []
    events: list[str] = []
    for job in jobs:
        mgr.refresh(job)
        out_offset, err_offset = state["offsets"].get(job.job_id, [0, 0])
        paths = [(job.stdout_path, out_offset, "")]
        if job.stderr_path != job.stdout_path:
            paths.append((job.stderr_path, err_offset, "!"))
        new_offsets = []
        for path, offset, mark in paths:
            found, offset = read_new(path, int(offset), job.finished)
            new_offsets.append(offset)
            for line in found:
                if pattern is None or pattern.search(line):
                    lines.append(f"{job.job_id}{mark} | {mcp_guard.mask(line)[:500]}")
        state["offsets"][job.job_id] = (new_offsets + [err_offset])[:2]
        if job.finished and job.job_id not in state["reported"]:
            state["reported"].append(job.job_id)
            code = "-" if job.exit_code is None else job.exit_code
            events.append(f"{shell_jobs.STATE_LABELS.get(job.state, 'FAIL')} {job.job_id} {code} {job.age_s()}s"
                          + (f" · {job.label}" if job.label else ""))
    return lines[-limit:], events


def run(mgr: shell_jobs.JobManager, arg: dict[str, Any], ctx: core.Context) -> core.ToolResult:
    job_id = core.text_argument(arg, "job_id", high=40)
    source = core.text_argument(arg, "pattern", high=500)
    try:
        pattern = re.compile(source) if source else None
    except re.error as error:
        raise core.ToolError("invalid_argument", f"Pole pattern nie jest poprawnym wyrażeniem regularnym: {error}.",
                             "Użyj składni Pythona (re).") from None
    wait_s = core.integer_argument(arg, "wait_s", 0, 0, WAIT_MAX_S)
    until = core.choice_argument(arg, "until", UNTIL, "match")
    limit = core.integer_argument(arg, "max_lines", 50, 1, 500)
    state = decode_cursor(ctx.cursor or "")
    end = time.monotonic() + wait_s
    lines: list[str] = []
    events: list[str] = []
    while True:
        scanned = time.time()
        jobs = watched_jobs(mgr, job_id, state["offsets"], state["since"], state["reported"])
        found, ended = collect(mgr, jobs, state, pattern, limit)
        lines = (lines + found)[-limit:]
        events += ended
        if found:
            mcp_notify.progress(len(lines), None, found[-1][:200])
        all_done = bool(jobs) and all(job.finished for job in jobs)
        if until == "match" and (lines or events):
            break
        if until == "exit" and (all_done or not jobs):
            break
        if time.monotonic() >= end or not jobs or mcp_notify.cancelled():
            break
        time.sleep(POLL_S)
    running = [job.job_id for job in jobs if not job.finished]
    state["since"] = scanned
    cursor = encode_cursor(state)
    header = f"MONITOR {len(lines)}L {len(events)}E w toku: {', '.join(running) or 'brak'}"
    body = "\n".join(events + lines)
    data = {"lines": lines, "events": events, "running": running}
    text = header + ("\n" + body if body else "") + f"\ncursor: {cursor}"
    return core.ToolResult(data=data, text=text, confirm={"quiet": header, "compact": text}, next_cursor=cursor,
                           target=job_id or "wszystkie", allow_save=False)


TEXT = """Obserwuje na żywo wyjście zadań w tle (jedno zadanie albo wszystkie działające) i zwraca nowe wiersze oraz zdarzenia końca zadań.

# Instrukcje
- Bez job_id obserwuje wszystkie działające zadania w tle sesji; wiersze mają przedrostek job-N (job-N! oznacza stderr).
- pattern zawęża wynik do pasujących wierszy (wyrażenie regularne Pythona); zdarzenia końca (DONE, FAIL, STOP) przychodzą zawsze.
- until: match (domyślnie) wraca po pierwszych nowych wierszach lub zdarzeniu, exit czeka na koniec wszystkich obserwowanych zadań, timeout czeka pełne wait_s.
- wait_s wynosi najwyżej 3 s (reguła 3 sekund); dłuższa obserwacja wymaga kolejnych wywołań z cursor.
- cursor z wyniku (pole next_cursor) przy kolejnym wywołaniu zwraca tylko nowe wiersze i nowe zdarzenia.
- Podczas oczekiwania ostatni wiersz trafia do powiadomień postępu klienta.

NIE należy używać do uruchamiania poleceń; służy do tego Bash. NIE należy używać do zatrzymania zadania; służy do tego Jobs action=stop.

Przykład: job_id „job-4”, pattern „error|FAILED|passed”, wait_s 3; kolejne wywołanie z cursor z poprzedniego wyniku."""

PROPERTIES = {
    "job_id": {"type": "string", "description": "Zadanie w formacie job-N. Domyślnie wszystkie działające zadania w tle sesji."},
    "pattern": {"type": "string", "maxLength": 500, "description": "Wyrażenie regularne filtrujące wiersze. Domyślnie wszystkie wiersze."},
    "wait_s": {"type": "integer", "minimum": 0, "maximum": WAIT_MAX_S,
               "description": "Najdłuższe oczekiwanie w sekundach, najwyżej 3 (reguła 3 sekund); 0 zwraca stan bieżący bez czekania. Domyślnie 0."},
    "until": {"type": "string", "enum": list(UNTIL), "description": "Warunek powrotu: match, exit albo timeout. Domyślnie match."},
    "max_lines": {"type": "integer", "minimum": 1, "maximum": 500, "description": "Najwyższa liczba zwracanych wierszy (ostatnie). Domyślnie 50."},
}
RESULT = {"lines": {"type": "array", "items": {"type": "string"}}, "events": {"type": "array", "items": {"type": "string"}},
          "running": {"type": "array", "items": {"type": "string"}}}

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
