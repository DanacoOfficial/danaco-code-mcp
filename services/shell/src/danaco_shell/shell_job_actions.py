# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/shell/src/danaco_shell/shell_job_actions.py
# Responsibility:   Akcje narzędzia Jobs: stan, wyjście przyrostowe, oczekiwanie, wykaz, usuwanie, zatrzymanie, ponowienie i stan sesji powłok.
# Dependencies:     services/shell/src/danaco_shell/shell_commands.py, services/shell/src/danaco_shell/shell_request.py, services/shell/src/danaco_shell/jobs.py
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Akcje narzędzia Jobs programu Shell.

Oczekiwanie jednego wywołania (`wait_s`) trwa najwyżej `WAIT_MAX_S` sekund zgodnie z regułą trzech sekund; wiersz stanu ma postać
`RUN|DONE|FAIL|STOP|STALL job-N <kod> <wiek>`. Wybór akcji wykonuje `tools.tool_shell_job`."""
from __future__ import annotations

import os
import time

from danaco_core import activity
from danaco_core import mcp_core as core
from danaco_core import mcp_guard, mcp_notify
from danaco_shell import jobs as shell_jobs
from danaco_shell.shell_environment import output_options, regex_argument
from danaco_shell.shell_events import session_pool
from danaco_shell.shell_request import background_links, hhmmss, parse_shell_request, progress_regex_argument
from danaco_shell.shell_commands import start_job
from danaco_shell.shell_settings import STATE_PL, UNLIMITED_CHARS, UNTIL, WAIT_MAX_S, shell_setting


# Poniżej leży narzędzie Jobs.

def find_job(mgr: shell_jobs.JobManager, arg: dict, *, required: bool = False) -> shell_jobs.Job:
    """Funkcja zwraca zadanie z pola `job_id` albo ostatnie zadanie w tle; brak zadania daje ToolError `not_found`."""
    job_id = core.text_argument(arg, "job_id", high=40)
    if job_id:
        try:
            return mgr.get(job_id)
        except shell_jobs.JobNotFound:
            raise core.ToolError("not_found", f"Zadanie {job_id} nie istnieje w tej sesji.",
                                 "Lista zadań: Jobs z action=list.") from None
    if required:
        raise core.ArgumentError("Pole job_id jest wymagane dla tej akcji.")
    jobs = mgr.list_jobs(background_only=True)
    if not jobs:
        raise core.ToolError("not_found", "Brak zadań w tle w tej sesji.", "Uruchom zadanie: Bash z background=true.")
    return jobs[-1]


def status_row(mgr: shell_jobs.JobManager, job: shell_jobs.Job, with_percent: bool = False) -> str:
    """Wiersz stanu zadania; z `with_percent` (dla wywołań z jawnym `progress_regex`) kończy się ` · <p> %`, gdy wyrażenie zadania trafiło w wyjście."""
    code = job.exit_code if job.finished and job.exit_code is not None else "-"
    row = f"{mgr.display_state(job)} {job.job_id} {code} {job.age_s()}s"
    percent = job.progress_pct if with_percent else None
    return row if percent is None else f"{row} · {percent:g} %"


def job_data(mgr: shell_jobs.JobManager, job: shell_jobs.Job) -> dict:
    """Buduje dane zadania do `structuredContent` (render pomija pola puste)."""
    idle = job.idle_s() if not job.finished else 0
    percent = None
    if not job.finished:
        percent = job.progress_pct if job.progress_regex else None
        if percent is None:
            percent = shell_jobs.percent_from(shell_jobs.tail_of(job.progress_path), shell_jobs.tail_of(job.stdout_path))
    data = {"jobId": job.job_id, "label": job.label, "state": job.state, "ageSeconds": job.age_s(), "idleSeconds": idle,
            "stalled": mgr.display_state(job) == "STALL", "cwd": job.cwd, "stdoutPath": job.stdout_path, "stderrPath": job.stderr_path,
            "progressPath": job.progress_path, "durationMs": job.duration_ms}
    if job.finished and job.exit_code is not None:
        data["exitCode"] = job.exit_code
        data["timedOut"] = job.timed_out
        if job.signal_name:
            data["signal"] = job.signal_name
        if job.usage:
            data["usage"] = job.usage
    if percent is not None:
        data["percent"] = percent
    if job.runner_error:
        data["runnerError"] = job.runner_error
    return {k: v for k, v in data.items() if v not in ("", None)}


def digest_for_job(job: shell_jobs.Job) -> str:
    """Funkcja zwraca opis zadania do dziennika aktywności: numer, stan i kod wyjścia zakończonego zadania."""
    text = f"Zadanie {job.job_id}: {STATE_PL[job.state]}"
    return text + (f", kod {job.exit_code}" if job.finished and job.exit_code is not None else "")


def wait_ceiling() -> int:
    """Funkcja zwraca najdłuższe czekanie jednego wywołania w sekundach.

    Sufitem jest WAIT_MAX_S (reguła trzech sekund); zmienna DANACO_CODE_MCP_SHELL_JOBS_WAIT_MAX_S może je wyłącznie skrócić.
    """
    return max(0, min(WAIT_MAX_S, int(shell_setting("JOBS_WAIT_MAX_S", default=WAIT_MAX_S, kind="int"))))


def wait_message(job: shell_jobs.Job, pattern, until: str, started: float) -> str:
    """Opis postępu czekania na zdarzenie zadania: `<job_id> · czekam na zakończenie|/wzorzec/|wyjście · hh:mm:ss`, z ` · <p> %`, gdy jest procent."""
    what = f"/{pattern.pattern}/" if pattern is not None else ("zakończenie" if until == "exit" else "wyjście")
    text = f"{job.job_id} · czekam na {what} · {hhmmss(time.monotonic() - started)}"
    percent = job.progress_pct
    return text if percent is None else f"{text} · {percent:g} %"


def wait_for_event(mgr: shell_jobs.JobManager, job: shell_jobs.Job, arg: dict, offsets: tuple[int, int], default_until: str):
    """Funkcja czeka na zdarzenie zadania (wzorzec, nowe wyjście, koniec zadania) nie dłużej niż `wait_ceiling()`.

    Bez `wait_s` funkcja czeka także przy `until` i `wait_for`, a `wait_s` ponad sufit jest ucinane do sufitu.
    Zwraca (wzorzec wait_for, przesunięcia, od których czytać wynik).
    """
    wait_max = wait_ceiling()
    pattern = regex_argument(arg, "wait_for")
    until = core.choice_argument(arg, "until", UNTIL, "")
    if arg.get("wait_s") is None:
        seconds = wait_max if (pattern is not None or until) else 0
    else:
        seconds = min(core.integer_argument(arg, "wait_s", 0, 0, 86400), wait_max)
    if seconds > 0:
        started = time.monotonic()
        with mcp_notify.ticker(lambda: wait_message(job, pattern, until or default_until, started), total=seconds):
            offsets = mgr.wait_event(job, offsets, timeout=seconds, until=until or default_until, pattern=pattern)
    return pattern, offsets


def explicit_progress_regex(arg: dict) -> str:
    """Funkcja zwraca zwalidowane wyrażenie `progress_regex` z wywołania `Jobs` albo pusty napis.

    Zmienna i wartość zapisana przy starcie zadania nie są tu używane, bo nie zmieniają tekstu wyniku.
    """
    return progress_regex_argument(arg) if arg.get("progress_regex") else ""


def list_jobs_result(mgr: shell_jobs.JobManager, regex: str = "") -> core.ToolResult:
    """Funkcja zwraca wynik akcji `list`: wiersz stanu każdego zadania w tle tej sesji."""
    jobs = mgr.list_jobs(background_only=True)
    rows = []
    for job in jobs:
        if regex:
            job.progress_regex = regex  # Wartość trafia tylko do pamięci tego wywołania, a plik zadania zostaje bez zmian.
        row = status_row(mgr, job, with_percent=bool(regex))
        rows.append(row + (f" {core.kv_value(job.label)}" if job.label else ""))
    listed = ("jobId", "label", "state", "ageSeconds", "idleSeconds", "exitCode", "stalled", "percent")
    data = {"jobs": [{k: v for k, v in job_data(mgr, job).items() if k in listed} for job in jobs]}
    count = len(jobs)
    return core.ToolResult(data=data, text="\n".join(rows) if rows else "0",
                           digest=f"{count} {activity.plural(count, 'zadanie', 'zadania', 'zadań')} w tle", target="list")


def purge_jobs_result(mgr: shell_jobs.JobManager, arg: dict) -> core.ToolResult:
    """Funkcja usuwa zakończone zadania starsze niż `older_than_s` i zwraca ich liczbę."""
    older = core.integer_argument(arg, "older_than_s", 0, 0, 10**9)
    removed = mgr.purge(older)
    line = f"OK purge {removed}"
    return core.ToolResult(data={"purged": removed}, confirm={"quiet": line, "compact": line}, allow_save=False,
                           digest=f"Usunięto {removed} {activity.plural(removed, 'zadanie', 'zadania', 'zadań')}", target="purge")


def stop_job_result(mgr: shell_jobs.JobManager, job: shell_jobs.Job, arg: dict) -> core.ToolResult:
    """Funkcja wysyła sygnał do grupy procesów zadania, a po `grace_s` sekundach KILL, i zwraca stan zadania."""
    signal_name = core.choice_argument(arg, "signal", tuple(shell_jobs.SIGNAL_NAMES), "TERM")
    was_running = not job.finished
    mgr.stop(job, signal_name, core.number_argument(arg, "grace_s", shell_jobs.TERM_GRACE_S, 0, 60, integer=False))
    line = f"OK stop {job.job_id}"
    data = job_data(mgr, job)
    return core.ToolResult(data=data, confirm={"quiet": line, "compact": line}, allow_save=False, target=job.job_id, ref=job.job_id,
                           digest=f"Zatrzymano zadanie {job.job_id}" if was_running else f"Zadanie {job.job_id} już zakończone")


def rerun_arguments(job: shell_jobs.Job) -> dict:
    """Pola nowego wywołania `Bash` odpowiadającego zapisanemu zadaniu (to samo polecenie, katalog, wejście, limity)."""
    arg: dict = {"command": job.command, "background": True, "cwd": job.cwd, "merge_stderr": job.merge_stderr, "label": job.label,
                 "env": dict(job.extra_env), **{key: value for key, value in job.limits.items() if value}}
    if job.timeout_s:  # Limit całego zadania (reguła trzech sekund: czas pierwszego planu nie jest zapisywany w zadaniu).
        arg["timeout_s"] = job.timeout_s
    if job.stdin_path:
        arg["stdin_file"] = job.stdin_path
    if job.progress_regex:
        arg["progress_regex"] = job.progress_regex
    if job.notify in shell_jobs.NOTIFY_MODES:
        arg["notify"] = job.notify
    return arg


def rerun_job_result(mgr: shell_jobs.JobManager, job: shell_jobs.Job, ctx: core.Context) -> core.ToolResult:
    """Funkcja powtarza zadanie w tle jak nowe wywołanie `Bash`.

    Polecenie, katalog, wejście, środowisko i limity przechodzą tę samą walidację argumentów i ten sam `mcp_guard`
    (`parse_shell_request`), więc zmiana ustawień po starcie zadania obowiązuje także przy powtórzeniu.
    """
    if job.internal:
        raise core.ToolError("invalid_argument", f"Zadanie {job.job_id} to wywołanie narzędzia {job.label} przeniesione w tło; rerun go nie powtarza.",
                             f"Wywołaj ponownie narzędzie {job.label}.")
    if not os.path.isdir(job.cwd):
        raise core.ToolError("not_found", "Katalog roboczy zadania już nie istnieje.", "Uruchom polecenie od nowa: Bash.")
    if job.stdin_path and not os.path.isfile(job.stdin_path) and not mcp_guard.is_protected(job.stdin_path):
        raise core.ToolError("not_found", "Plik wejścia zadania już nie istnieje, więc rerun nie odtworzy wejścia.",
                             "Uruchom polecenie od nowa: Bash z polem stdin.")
    request = parse_shell_request(rerun_arguments(job), ctx, mgr)
    try:
        fresh = start_job(mgr, request, rerun_of=job.job_id)
    except shell_jobs.JobLimit as error:
        raise core.ToolError("limit", str(error), "Zatrzymaj zbędne zadanie: action=stop albo poczekaj.") from None
    cwd = request.cwd
    line = f"JOB {fresh.job_id}"
    result = core.ToolResult(data={"jobId": fresh.job_id, "state": "running", "stdoutPath": fresh.stdout_path,
                                   "stderrPath": fresh.stderr_path, "cwd": cwd}, confirm={"quiet": line, "compact": line},
                             allow_save=False, status="running", target=fresh.job_id, ref=fresh.job_id,
                             digest=f"Ponowiono zadanie {job.job_id} jako {fresh.job_id}")
    background_links(result, fresh)
    return result


def read_offsets(arg: dict) -> tuple[int, int]:
    """Zwraca przesunięcia strumieni, od których należy czytać: z `cursor` (poprzednia odpowiedź) albo z `since`."""
    try:
        if arg.get("cursor"):
            return shell_jobs.parse_cursor(str(arg["cursor"]))
        since = core.integer_argument(arg, "since", 0, 0, 10**12)
    except ValueError:
        raise core.ToolError("invalid_argument", "Kursor ma postać <liczba>.<liczba> zwróconą przez poprzedni odczyt.",
                             "Pomiń cursor, aby czytać od początku.") from None
    return since, since


def read_job_result(mgr: shell_jobs.JobManager, job: shell_jobs.Job, arg: dict, ctx: core.Context, action: str) -> core.ToolResult:
    """Obsługuje akcje status i output: opcjonalnie czeka na zdarzenie, potem odczytuje stan albo przyrost wyjścia."""
    offsets = read_offsets(arg)
    pattern, offsets = wait_for_event(mgr, job, arg, offsets, "exit" if action == "status" else "any")
    mgr.refresh(job)
    data = job_data(mgr, job)
    row = status_row(mgr, job, with_percent=bool(arg.get("progress_regex")))
    lost = job.state == "lost"
    if action == "status":
        result = core.ToolResult(data=data, text=row, digest=digest_for_job(job), target=job.job_id, ref=job.job_id, is_error=lost)
        background_links(result, job)
        return result
    options = output_options(arg, pattern=pattern or regex_argument(arg, "output_filter"))
    if ctx.save_to:
        options.limit = UNLIMITED_CHARS
    out = shell_jobs.compose_output(job.stdout_path, job.stderr_path, job.merge_stderr, options, offsets=offsets, final=job.finished)
    data.update(truncated=out.truncated, outputLines=out.stdout_lines + out.stderr_lines)
    if out.error_count and options.mode == "summary":
        data["errorLines"] = out.error_count
    if job.finished or not out.text.strip():
        head = row + (f" errors={out.error_count}" if options.mode == "summary" else "")
        text = "\n".join([head] + ([out.text] if out.text.strip() else []))
    else:
        text = out.text
    result = core.ToolResult(data=data, text=text, digest=digest_for_job(job), target=job.job_id, ref=job.job_id, truncated=out.truncated,
                             is_error=lost, verbatim=out.text)
    result.next_cursor = shell_jobs.format_cursor(out.stdout_offset, out.stderr_offset)
    background_links(result, job)
    return result


def wait_any_result(mgr: shell_jobs.JobManager, arg: dict) -> core.ToolResult:
    """Funkcja obsługuje `action=wait_any`: czeka do `wait_s` na zakończenie dowolnego zadania w tle, które działało w chwili wywołania.

    Zwraca wynik jak `status` najwcześniej zakończonego zadania, a bez zakończenia (albo bez zadań w toku) `OK 0` i wiersz
    `w toku: <identyfikatory>`.
    """
    regex = explicit_progress_regex(arg)
    seconds = min(core.integer_argument(arg, "wait_s", 0, 0, 86400), wait_ceiling())
    running = mgr.running_background()
    done = None
    if running:
        started = time.monotonic()
        with mcp_notify.ticker(lambda: f"czekam na zakończenie · {sum(1 for job in running if not job.finished)} w toku · "
                                       f"{hhmmss(time.monotonic() - started)}", total=seconds):
            done = mgr.wait_any(running, seconds)
    if done is not None:
        if regex:
            done.progress_regex = regex
        result = core.ToolResult(data=job_data(mgr, done), text=status_row(mgr, done, with_percent=bool(regex)), digest=digest_for_job(done),
                                 target=done.job_id, ref=done.job_id, is_error=done.state == "lost")
        background_links(result, done)
        return result
    waiting = [job for job in running if not job.finished]
    listed = ("jobId", "label", "state", "ageSeconds", "idleSeconds")
    data = {"jobs": [{k: v for k, v in job_data(mgr, job).items() if k in listed} for job in waiting]}
    digest = (f"Żadne z {len(waiting)} {activity.plural(len(waiting), 'zadania', 'zadań', 'zadań')} w tle nie zakończyło się"
              if waiting else "Brak zadań w tle w toku")
    text = "OK 0" + (f"\nw toku: {', '.join(job.job_id for job in waiting)}" if waiting else "")
    return core.ToolResult(data=data, text=text, digest=digest, target="wait_any")


def shells_result(mgr: shell_jobs.JobManager) -> core.ToolResult:
    """Funkcja zwraca wynik akcji `shells`: stan, PID, katalog i bieżące zadanie każdej trwałej sesji bash."""
    items = session_pool(mgr).describe()
    rows = [f"{'BUSY' if item['busy'] else ('IDLE' if item['alive'] else 'DEAD')} {item['shell']} pid={item['pid']} "
            f"cwd={item['cwd'] or '-'}" + (f" job={item['job']}" if item["job"] else "") for item in items]
    text = "\n".join(rows) if rows else "Brak trwałych sesji bash w tym procesie."
    return core.ToolResult(data={"shells": items}, text=text, confirm={"quiet": f"OK {len(items)}", "compact": text}, allow_save=False)

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
