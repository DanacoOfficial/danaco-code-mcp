# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/shell/src/danaco_shell/shell_run.py
# Responsibility:   Wykonanie polecenia narzędzi Bash i PowerShell: pierwszy plan do 3 s, przejście w tło, trwała sesja bash, anulowanie i wynik.
# Dependencies:     services/shell/src/danaco_shell/shell_request.py, services/shell/src/danaco_shell/shell_events.py, services/shell/src/danaco_shell/session.py
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Wykonanie polecenia narzędzi Bash i PowerShell.

Polecenie działa na pierwszym planie najwyżej `FOREGROUND_S` sekund; dłuższe nie jest przerywane, tylko staje się zadaniem w tle `job-N`,
a wywołanie wraca z identyfikatorem zadania i dotychczasowym wyjściem. Polecenie bash bez `cwd` i `env` działa w trwałej sesji powłoki."""
from __future__ import annotations

import dataclasses
import os
import threading
import time

from danaco_core import activity
from danaco_core import mcp_core as core
from danaco_core import mcp_guard, mcp_notify
from danaco_shell import jobs as shell_jobs
from danaco_shell import session as shell_session
from danaco_shell.shell_environment import child_environment, recorded_shell_cwd, session_shell_cwd
from danaco_shell.shell_events import emit_process, session_pool
from danaco_shell.shell_request import ShellRequest, background_links, failed_foreground_result, foreground_data, foreground_links, progress_message
from danaco_shell.shell_settings import FOREGROUND_S, WAIT_MAX_S, shell_setting


def finished_result(mgr: shell_jobs.JobManager, job: shell_jobs.Job, request: ShellRequest, notes: list[str]) -> core.ToolResult:
    """Funkcja zwraca wynik zakończonego polecenia pierwszego planu (Bash, PowerShell): wyjście, kod, katalog i ostrzeżenia o stanie powłoki."""
    options = request.options
    out = shell_jobs.compose_output(job.stdout_path, job.stderr_path, job.merge_stderr, options, final=True)
    total_lines = out.stdout_lines + out.stderr_lines
    data = foreground_data(mgr, job, request, out)
    data["shell"] = request.shell
    if notes:
        data["notes"] = notes
    digest_data = dict(data, output_lines=total_lines)
    result = core.ToolResult(data=data, target=request.command, ref=job.job_id, truncated=out.truncated, verbatim=out.text)
    summary_suffix = f" errors={out.error_count}" if options.mode == "summary" else ""
    note_text = "".join(f"\n[{note}]" for note in notes)
    if job.state != "done":
        failed = failed_foreground_result(job, result, out, summary_suffix + note_text, digest_data)
        return failed
    ok_line = f"OK {shell_jobs.format_duration_compact(job.duration_ms)} {total_lines}L{summary_suffix}"
    result.digest = activity.digest_for("shell", digest_data)
    result.confirm = {"quiet": ok_line + note_text}
    if out.text and not request.quiet_success:
        result.text = out.text + note_text
        if out.truncated:
            foreground_links(result, job)
    else:
        result.confirm["compact"] = ok_line + note_text
        result.allow_save = False
        result.verbatim = ""  # Wyjście nie trafia do odpowiedzi, więc nie może zastąpić potwierdzenia.
    return result


def handed_off_result(mgr: shell_jobs.JobManager, job: shell_jobs.Job, request: ShellRequest, tool: str) -> core.ToolResult:
    """Polecenie przekroczyło czas pierwszego planu: działa dalej jako zadanie w tle; wynik niesie dotychczasowe wyjście i wskazówki."""
    out = shell_jobs.compose_output(job.stdout_path, job.stderr_path, job.merge_stderr,
                                    dataclasses.replace(request.options, mode="tail", limit=min(request.options.limit, 1500)), final=False)
    line = f"BG {job.job_id} po {FOREGROUND_S}s"
    limit = f" Limit całego zadania: {request.timeout_s} s." if request.timeout_s else ""
    hint = (f"Polecenie trwa dłużej niż {FOREGROUND_S} s i działa dalej w tle jako {job.job_id} (bez przerywania).{limit} "
            f"Wynik: Jobs action=status job_id={job.job_id} albo Monitor job_id={job.job_id} (wait_s najwyżej {WAIT_MAX_S}); "
            "zatrzymanie: Jobs action=stop.")
    if tool == "Bash":
        hint += " Następne polecenie Bash dostanie nową powłokę odtworzoną z migawki stanu sprzed tego polecenia."
    running = len(mgr.running_background())
    if running > mgr.jobs_max:
        hint += (f" Uwaga: w tle działa {running} zadań przy limicie {mgr.jobs_max} (DANACO_CODE_MCP_SHELL_JOBS_MAX); "
                 "nowe zadania background=true będą odrzucane do czasu zakończenia albo zatrzymania nadmiarowych (Jobs action=stop).")
    text = line + "\n" + hint + (("\n--- dotychczasowe wyjście ---\n" + out.text) if out.text else "")
    data = {"jobId": job.job_id, "state": "running", "background": True, "cwd": request.cwd, "stdoutPath": job.stdout_path,
            "stderrPath": job.stderr_path, "truncated": out.truncated, "timedOut": False, "shell": request.shell}
    result = core.ToolResult(data=data, text=text, confirm={"quiet": line, "compact": line + "\n" + hint}, status="running",
                             digest=f"Polecenie przeniesione w tło jako {job.job_id} po {FOREGROUND_S} s", target=request.command,
                             ref=job.job_id, allow_save=False)
    background_links(result, job)
    emit_process(job, tool, "running", f"w tle po {FOREGROUND_S} s")
    return result


def follow_enabled() -> bool:
    """Funkcja zwraca ustawienie DANACO_CODE_MCP_SHELL_FOLLOW: trzymanie wywołania do końca zadania (domyślnie nie).

    Code CLI nie przenosi wywołania MCP w tło, więc trzymane wywołanie blokuje model; domyślnie wynik wraca po 3 s z numerem zadania.
    """
    return shell_setting("FOLLOW", default=False, kind="bool") is True


def followed_result(mgr: shell_jobs.JobManager, job: shell_jobs.Job, request: ShellRequest, tool: str,
                    notes: list[str] | None = None) -> core.ToolResult:
    """Funkcja czeka do końca zadania w tle z powiadomieniami postępu i zwraca wynik końcowy.

    Dotyczy zadania przekazanego w tło po 3 s albo uruchomionego z background=true; anulowanie wywołania (zatrzymanie zadania
    w oknie klienta) zatrzymuje zadanie.
    """
    started, memory = time.monotonic(), {}
    label = ticker_label(request)
    emit_process(job, tool, "running", f"w tle po {FOREGROUND_S} s" if not request.background else "w tle")

    def step(seconds: float) -> bool:
        """Funkcja czeka krok na koniec zadania i zwraca True, gdy zadanie się zakończyło."""
        mgr.refresh(job)
        if job.finished:
            return True
        mgr.wait_done(job, seconds)
        mgr.refresh(job)
        return job.finished

    with mcp_notify.ticker(lambda: progress_message(job, label, started, memory)):
        done = wait_unless_cancelled(step, float(10 ** 9))
    if done is None:
        return cancelled_result(mgr, job, request, tool)
    return finished_result(mgr, job, request, [f"zadanie {job.job_id} działało w tle", *(notes or [])])


def enforce_job_limit(mgr: shell_jobs.JobManager, job: shell_jobs.Job, timeout_s: int, started: float) -> None:
    """Limit całego zadania (`timeout_s`) dla polecenia trwałej powłoki przekazanego w tło: po upływie czasu zadanie jest zatrzymywane."""
    if timeout_s <= 0:
        return

    def stop_when_due() -> None:
        """Funkcja zatrzymuje zadanie, które działa po upływie limitu `timeout_s`."""
        if not job.finished:
            mgr.refresh(job)
            if not job.finished:
                mgr.stop(job, "TERM", 3)

    timer = threading.Timer(max(0.0, timeout_s - (time.monotonic() - started)), stop_when_due)
    timer.daemon = True
    timer.start()


def ticker_label(request: ShellRequest) -> str:
    """Funkcja zwraca zamaskowaną etykietę polecenia do powiadomień postępu."""
    return mcp_guard.mask(request.label) or " ".join(mcp_guard.mask(request.command).split())[:40]


def session_failure(code: int, job: shell_jobs.Job) -> dict:
    """`result.json` polecenia, po którym proces powłoki zakończył pracę (`exit`, `set -e`, sygnał, Jobs stop)."""
    stopped = os.path.exists(os.path.join(job.directory, "stop"))
    signal_name = ""
    if code < 0:
        exit_code = 128 - code
        try:
            import signal as signal_module
            signal_name = signal_module.Signals(-code).name[3:]
        except ValueError:
            signal_name = str(-code)
    else:
        exit_code = code - 1000
    ended = time.time()
    return {"exitCode": exit_code, "signal": signal_name, "timedOut": False, "stopped": stopped, "usage": {}, "ended": ended,
            "durationMs": int((ended - job.started) * 1000)}


def missing_result(code: int, job: shell_jobs.Job) -> dict:
    """Rezerwowy `result.json`, gdy powłoka zgłosiła koniec polecenia, ale nie zapisała wyniku (na przykład przesłonięta funkcja pomocnicza)."""
    ended = time.time()
    return {"exitCode": code, "signal": "", "timedOut": False, "stopped": False, "usage": {}, "ended": ended,
            "durationMs": int((ended - job.started) * 1000), "runnerError": "brak result.json zapisanego przez powłokę sesji"}


def acquire_session_shell(pool: shell_session.SessionPool, request: ShellRequest, session_cwd: str,
                          notes: list[str]) -> shell_session.ShellSession:
    """Funkcja pobiera trwałą powłokę `request.shell` z puli i zajmuje ją na czas polecenia.

    Zgłasza ToolError, gdy powłoki nie da się uruchomić, gdy wykonuje inne polecenie albo gdy trzy próby pobrania zawiodą.
    """
    for _attempt in range(3):
        try:
            shell, reason = pool.get(request.shell, child_environment, session_cwd)
        except (OSError, RuntimeError) as error:
            raise core.ToolError("unavailable", f"Nie udało się uruchomić powłoki sesji: {error}.", "Ponów wywołanie z restart=true.") from None
        if reason == "restored":
            notes.append(f"nowa powłoka {request.shell} odtworzona z migawki stanu (poprzednia zakończyła pracę albo działa w tle)")
        try:
            shell.acquire(float(FOREGROUND_S))
        except shell_session.SessionBusy as error:
            busy = str(error) or "inne polecenie"
            raise core.ToolError("limit", f"Powłoka {request.shell} wykonuje {busy}.",
                                 f"Sprawdź stan (Jobs action=status job_id={busy}), użyj innej powłoki (shell=\"druga\") "
                                 "albo uruchom polecenie z background=true.") from None
        if not shell.detached and shell.alive():
            return shell
        shell.release()  # W czasie oczekiwania powłoka przeszła w tło albo zakończyła pracę: pobranie powłoki od nowa.
    raise core.ToolError("unavailable", f"Powłoka {request.shell} nie jest dostępna.", "Ponów wywołanie.")


def begin_session_job(mgr: shell_jobs.JobManager, shell: shell_session.ShellSession, request: ShellRequest) -> shell_jobs.Job:
    """Funkcja zakłada zadanie Jobs dla polecenia trwałej powłoki; gdy założenie się nie powiedzie, zwalnia powłokę."""
    try:
        return mgr.begin_external(request.command, pid=shell.pid, cwd=request.cwd, env={}, timeout_s=request.timeout_s,
                                  stdin_text=request.stdin_text, stdin_file=request.stdin_file or None, merge_stderr=request.merge_stderr,
                                  label=request.label, background=False, extra_env=request.extra_env, progress_regex=request.progress_regex,
                                  notify=request.notify)
    except Exception:
        shell.release()
        raise


@dataclasses.dataclass
class SessionCommand:
    """Klasa przechowuje stan jednego polecenia trwałej powłoki: zadanie, powłokę, uwagi wyniku i sygnał końca polecenia."""

    mgr: shell_jobs.JobManager
    job: shell_jobs.Job
    shell: shell_session.ShellSession
    notes: list[str]
    finished: threading.Event = dataclasses.field(default_factory=threading.Event)
    handoff: threading.Lock = dataclasses.field(default_factory=threading.Lock)  # Blokada szereguje koniec polecenia z przekazaniem w tło.
    ended: list[int] = dataclasses.field(default_factory=list)  # Lista jest niepusta, gdy proces powłoki zakończył pracę w trakcie polecenia.

    def on_done(self, code: int) -> None:
        """Metoda zamyka zadanie po sygnale końca polecenia (wątek sygnałów powłoki) i zwalnia powłokę."""
        with self.handoff:
            if code >= 1000 or code < 0:
                self.ended.append(code)
            if not self.ended and not os.path.isfile(os.path.join(self.job.directory, "result.json")):
                self.notes.append("brak result.json polecenia: funkcja pomocnicza powłoki została przesłonięta; kod wyjścia pochodzi z sygnału końca")
            self.mgr.finish_external(self.job, session_failure(code, self.job) if self.ended else missing_result(code, self.job))
            self.shell.release()
            self.finished.set()

    def hand_off(self, request: ShellRequest, started: float) -> core.ToolResult | None:
        """Metoda przekazuje niezakończone polecenie w tło i zwraca wynik; zwraca None, gdy polecenie zdążyło się zakończyć."""
        with self.handoff:
            if self.finished.is_set():
                return None
            self.shell.detach()
            self.mgr.detach_external(self.job)
            enforce_job_limit(self.mgr, self.job, request.timeout_s, started)
            if not follow_enabled():
                return handed_off_result(self.mgr, self.job, request, "Bash")
        return followed_result(self.mgr, self.job, request, "Bash", self.notes)  # Powłoka jest zwolniona, a wywołanie czeka na koniec zadania.


def run_in_session(mgr: shell_jobs.JobManager, request: ShellRequest) -> core.ToolResult:
    """Funkcja wykonuje polecenie pierwszego planu w trwałej powłoce `request.shell`; po FOREGROUND_S zostawia je w tle jako zadanie Jobs."""
    pool = session_pool(mgr)
    notes: list[str] = []
    if request.restart:
        pool.reset(request.shell)
        notes.append(f"powłoka {request.shell} uruchomiona od nowa (restart=true)")
    recorded = recorded_shell_cwd(mgr, request.shell)
    session_cwd = session_shell_cwd(mgr, request.shell) or mgr.get_cwd(os.getcwd())
    leave_protected = session_cwd if recorded and mcp_guard.is_protected(recorded) else ""  # Katalog chroniony nie zostaje katalogiem sesji.
    shell = acquire_session_shell(pool, request, session_cwd, notes)
    command = SessionCommand(mgr, begin_session_job(mgr, shell, request), shell, notes)
    job = command.job
    one_off = request.cwd if request.one_off_cwd else ""
    try:
        shell.run(job, one_off_cwd=one_off, one_off_env=request.extra_env, merge_stderr=request.merge_stderr, on_done=command.on_done,
                  start_cwd=leave_protected, limits=request.limits)
    except (OSError, ValueError) as error:
        mgr.finish_external(job, session_failure(1001, job))
        shell.release()
        pool.discard(request.shell, shell)  # Migawka stanu zostaje: następna powłoka odtworzy z niej stan.
        raise core.ToolError("unavailable", f"Powłoka sesji nie przyjęła polecenia: {error}.", "Ponów wywołanie.") from None
    emit_process(job, "Bash", "running")
    started, memory = time.monotonic(), {}
    label = ticker_label(request)
    with mcp_notify.ticker(lambda: progress_message(job, label, started, memory), total=FOREGROUND_S):
        done = wait_unless_cancelled(command.finished.wait, FOREGROUND_S)
    if done is None:
        return cancelled_result(mgr, job, request, "Bash")
    handed = None if done else command.hand_off(request, started)
    if handed is not None:
        return handed
    mgr.refresh(job)
    if command.ended:
        notes.append("powłoka zakończyła pracę; następne polecenie dostanie nową powłokę z migawki stanu sprzed tego polecenia")
    return finished_result(mgr, job, request, notes)


CANCEL_POLL_S = 0.25


def wait_unless_cancelled(wait_step, timeout: float) -> bool | None:
    """Czeka krokami `wait_step(sekundy) -> bool` do `timeout`; None, gdy klient anulował wywołanie (notifications/cancelled)."""
    end = time.monotonic() + max(0.0, timeout)
    while True:
        if mcp_notify.cancelled():
            return None
        remaining = end - time.monotonic()
        if wait_step(max(0.0, min(CANCEL_POLL_S, remaining))):
            return True
        if remaining <= 0:
            return False


def cancelled_result(mgr: shell_jobs.JobManager, job: shell_jobs.Job, request: ShellRequest, tool: str) -> core.ToolResult:
    """Funkcja zatrzymuje polecenie wywołania anulowanego przez klienta (TERM, po 3 s KILL) i zwraca wynik zatrzymania.

    Odpowiedź nie jest wysyłana, a wynik trafia do dziennika i podglądu jako zatrzymany.
    """
    mgr.stop(job, "TERM", 3)
    emit_process(job, tool, "stopped", "anulowane przez klienta")
    line = f"STOP {job.job_id} anulowane przez klienta"
    return core.ToolResult(data={"jobId": job.job_id, "state": "stopped", "cancelled": True}, text=line,
                           confirm={"quiet": line, "compact": line}, status="stopped", target=request.command, ref=job.job_id,
                           allow_save=False, digest=f"Polecenie {job.job_id} anulowane przez klienta")


def foreground_result(mgr: shell_jobs.JobManager, job: shell_jobs.Job, request: ShellRequest, tool: str = "PowerShell") -> core.ToolResult:
    """Polecenie pierwszego planu w osobnym procesie (PowerShell): czeka FOREGROUND_S, potem zostawia zadanie w tle."""
    started, memory = time.monotonic(), {}
    label = ticker_label(request)
    emit_process(job, tool, "running")
    with mcp_notify.ticker(lambda: progress_message(job, label, started, memory), total=FOREGROUND_S):
        done = wait_unless_cancelled(lambda step: mgr.wait_done(job, step).finished, FOREGROUND_S)
    if done is None:
        return cancelled_result(mgr, job, request, tool)
    if not job.finished:
        mgr.detach_external(job)
        if follow_enabled():
            return followed_result(mgr, job, request, tool)
        return handed_off_result(mgr, job, request, tool)
    return finished_result(mgr, job, request, [])

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
