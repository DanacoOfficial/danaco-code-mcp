#!/usr/bin/env python3
# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/shell/src/danaco_shell/tools.py
# Responsibility:   Program Shell serwera Danaco.
# Dependencies:     none
# Author:           Danaco Official
# Version:          1.0.0, 2026-12-05
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Program Shell serwera Danaco: Bash (trwała sesja bash), Jobs (zadania w tle), Monitor (obserwacja wyjścia) i PowerShell.

Logikę zadań dostarcza `danaco_shell.jobs`, trwałą sesję bash `danaco_shell.session`. Nazwy pól command, background i timeout_s
odczytują hooki, więc nie zmieniają się. Treści polecenia program nie sprawdza (robi to hook); przez mcp_guard przechodzą tylko ścieżki,
które otwiera sam: cwd i stdin_file.
"""
from __future__ import annotations

import base64
import dataclasses
import json
import math
import os
import pathlib
import re
import shlex
import shutil
import tempfile
import threading
import time

from danaco_core import activity
from danaco_core import mcp_core as core
from danaco_core import mcp_environment
from danaco_core import mcp_guard
from danaco_core import mcp_notify
from danaco_core import mcp_resources
from danaco_core import preview
from danaco_core import session_summary
from danaco_shell import jobs as shell_jobs
from danaco_shell import monitor as shell_monitor
from danaco_shell import nurt as shell_nurt
from danaco_shell import session as shell_session
from danaco_core import config

VERSION = "1.0.0"
AREA = "SHELL"
OUTPUT_MODES = ("auto", "head_tail", "head", "tail", "stderr", "errors", "summary", "none")
ACTIONS = ("status", "output", "stop", "list", "rerun", "purge", "wait_any", "shells")
UNTIL = ("exit", "output", "any")
RESULT_LIMIT = core.RESULT_LIMIT
UNLIMITED_CHARS = 1 << 30
#: Reguła 3 sekund (taksonomia nazw, sekcja „Program Danaco Shell”): stały czas pierwszego planu Bash i PowerShell; dłuższe polecenie przechodzi w tło bez przerywania.
FOREGROUND_S = 3
#: Stała określa najdłuższe czekanie jednego wywołania Jobs i Monitor (`wait_s`) zgodnie z regułą trzech sekund.
WAIT_MAX_S = 3
#: Polecenia czekające, zakazane na pierwszym planie (stały zakaz): w pozycji polecenia, także po sudo, nohup, time, env i nice.
WAITING_COMMAND = re.compile(
    r"(?:^|[;&|(\n`]|\$\()\s*(?:(?:sudo|nohup|time|env|nice|command|builtin|exec)\s+(?:-\S+\s+)*)*"
    r"(?P<name>sleep|usleep|wait|watch|(?i:start-sleep)|tail\s+(?:\S+\s+)*-(?:-follow|[a-zA-Z]*[fF][a-zA-Z]*)\b|read\s+(?:\S+\s+)*-[a-zA-Z]*t)(?=\s|$|;|&|\||\))")
STANDARD_LEVEL = "S"  # Stała zawiera kody poziomów schematu rdzenia: S jest widoczny od standard, F tylko na full.
FULL_LEVEL = "F"
STATE_PL = {"running": "działa", "done": "zakończone", "failed": "zakończone błędem", "stopped": "zatrzymane", "lost": "utracone"}

NOTIFY_PARAM = "JOBS_NOTIFY"  # DANACO_CODE_MCP_SHELL_JOBS_NOTIFY (none|error|exit, domyślnie exit); pole `notify` ma pierwszeństwo.
PROGRESS_REGEX_PARAM = "PROGRESS_REGEX"  # Stała nazywa zmienną DANACO_CODE_MCP_SHELL_PROGRESS_REGEX (domyślne wyrażenie z grupą 1 liczbową; puste oznacza wyłączone).
_MANAGERS: dict = {}
_MANAGERS_LOCK = threading.Lock()


def shell_setting(param: str, call=None, default=None, kind: str = "str", choices=None):
    """Ustawienie obszaru SHELL: pole wywołania > DANACO_CODE_MCP_SHELL_<PARAM> > DANACO_CODE_MCP_CORE_<PARAM> > wartość domyślna."""
    return core.setting(AREA, param, call, default, kind, choices)


# Poniżej leżą zadania sesji.

def jobs_dir() -> str:
    default = os.path.join(config.raw("TMPDIR") or tempfile.gettempdir(), "danaco-tools", "shell-jobs")
    return shell_setting("JOBS_DIR", default=default)


def journal_status(job: shell_jobs.Job) -> str:
    """Zwraca status zdarzenia dziennika dla zakończonego zadania: ok, stopped, limit, exited (kod ≠ 0) albo error (utrata, błąd uruchomienia)."""
    if job.state == "done":
        return "ok"
    if job.state == "stopped":
        return "stopped"
    if job.timed_out:
        return "limit"
    if job.state == "lost" or job.runner_error or job.exit_code is None:
        return "error"
    return "exited"


def finish_event(job: shell_jobs.Job) -> None:
    """Zapisuje w dzienniku aktywności wpis o zakończeniu zadania w tle (jedno zdanie, bez treści wyjścia)."""
    if not job.background or not shell_setting("JOBS_DIGEST", default=True, kind="bool") or not activity.view_enabled():
        return
    name = mcp_guard.mask(job.label) or job.job_id
    duration = activity.format_duration(job.duration_ms)
    status = journal_status(job)
    if status == "ok":
        digest = f"Zadanie {name} zakończone: kod 0, {duration}"
    elif status == "stopped":
        digest = f"Zadanie {name} zatrzymane po {duration}"
    elif status == "limit":
        digest = f"Zadanie {name} przekroczyło limit czasu {job.timeout_s} s"
    elif job.state == "lost":
        digest = f"Zadanie {name} utracone: proces nadzorujący zniknął bez wyniku"
    elif status == "exited":
        digest = f"Zadanie {name} zakończone z kodem {job.exit_code}, {duration}"
    else:
        digest = f"Zadanie {name} nie zostało wykonane: {activity.clip(job.runner_error or 'brak kodu wyjścia', 120)}"
    activity.record(activity.make_event(job.session, "Jobs", "exec", status, job.job_id, digest,
                                        elapsed_ms=job.duration_ms, ref=job.job_id, corr=job.job_id, exit_code=job.exit_code),
                    notify=False)  # Powiadomienie klienta wysyła `notify_finish` (logger danaco.shell), więc bez duplikatu danaco.activity.
    notify_finish(job)


def notify_finish(job: shell_jobs.Job) -> None:
    """Powiadamia klienta o zakończeniu zadania w tle: `JOBS_NOTIFY` = exit (domyślnie, zawsze), error (tylko kod ≠ 0) albo none."""
    mode = shell_setting(NOTIFY_PARAM, job.notify if job.notify in shell_jobs.NOTIFY_MODES else None, "exit", choices=shell_jobs.NOTIFY_MODES)
    code = job.exit_code
    failed = code != 0
    if mode == "none" or (mode == "error" and not failed):
        return
    seconds = job.duration_ms // 1000
    lines = shell_jobs.file_lines(job.stdout_path) + (shell_jobs.file_lines(job.stderr_path) if not job.merge_stderr else 0)
    text = (f"{job.job_id} zakończony: kod {'brak' if code is None else code}, "
            f"{seconds // 3600:02d}:{seconds % 3600 // 60:02d}:{seconds % 60:02d}, {lines} wierszy" + (f" · {mcp_guard.mask(job.label)}" if job.label else ""))
    mcp_notify.log("warning" if failed else "info", "danaco.shell", text)


_POOLS: dict = {}


def session_pool(mgr: shell_jobs.JobManager) -> shell_session.SessionPool:
    """Zwraca pulę trwałych powłok bieżącej sesji (katalog stanu leży obok zadań sesji)."""
    with _MANAGERS_LOCK:
        pool = _POOLS.get(mgr.session_dir)
        if pool is None:
            pool = _POOLS[mgr.session_dir] = shell_session.SessionPool(mgr.session_dir)
    return pool


def tail_lines(job: shell_jobs.Job, count: int = 5) -> list[str]:
    text = shell_jobs.clean_text(shell_jobs.tail_of(job.stdout_path, 4096))
    if job.stderr_path != job.stdout_path:
        text += "\n" + shell_jobs.clean_text(shell_jobs.tail_of(job.stderr_path, 2048))
    return [mcp_guard.mask(line)[:200] for line in text.splitlines() if line.strip()][-count:]


def emit_process(job: shell_jobs.Job, tool: str, state: str, summary: str = "") -> None:
    """Zdarzenie podglądu `process` (panel procesów): stan, kod wyjścia, czas, ostatnie wiersze; błąd podglądu nie przerywa narzędzia."""
    code = job.exit_code if job.finished else None
    preview.emit("process", tool, state=state, target=mcp_guard.mask(job.command)[:300], summary=summary or mcp_guard.mask(job.label or ""),
                 job=job.job_id, exit_code=code, elapsed_s=round(job.duration_ms / 1000, 1), tail=tail_lines(job) if job.finished else [],
                 cwd=job.cwd, background=job.background)


def finished_state(job: shell_jobs.Job) -> str:
    return {"done": "ok", "stopped": "stopped"}.get(job.state, "error")


def on_job_finish(job: shell_jobs.Job) -> None:
    emit_process(job, "PowerShell" if job.label.startswith("pwsh") else ("Bash" if not job.background else "Jobs"), finished_state(job))
    finish_event(job)


shell_jobs.CANCEL_CHECK = mcp_notify.cancelled  # Oczekiwanie Jobs kończy się po anulowaniu wywołania przez klienta.


def manager() -> shell_jobs.JobManager:
    """Zwraca menedżera zadań bieżącej sesji; ustawienia (limity, sprzątanie) odświeżają się przy każdym wywołaniu."""
    session, directory = core.session_id(), jobs_dir()
    with _MANAGERS_LOCK:
        mgr = _MANAGERS.get((session, directory))
        created = mgr is None
        if mgr is None:
            mgr = shell_jobs.JobManager(directory, session, on_finish=on_job_finish,
                                        on_change=lambda reason: session_summary.refresh(reason, session=session),
                                        on_state=lambda job, reason: mcp_resources.notify_updated(job_uri(job.job_id, "status")))
            _MANAGERS[(session, directory)] = mgr
    mgr.jobs_max = max(1, int(shell_setting("JOBS_MAX", default=8, kind="int")))
    mgr.keep_days = float(shell_setting("JOBS_KEEP_DAYS", default=2, kind="float"))
    mgr.stall_s = max(0, int(shell_setting("JOBS_STALL_S", default=300, kind="int")))
    if created:
        mgr.ensure_dirs()
        mgr.prune_old()
    return mgr


# Poniżej leżą środowisko i katalog roboczy.

def env_allowed_names() -> list[str]:
    return shell_setting("ENV_ALLOWED", default=["DANACO_SESSION", "TMPDIR"], kind="list")


def child_environment(extra: dict | None = None) -> dict:
    """Środowisko polecenia: `command_environment` (zestaw systemowy bez poświadczeń) + jawny dopis DANACO_SESSION, TMPDIR
    i DANACO_CODE_CLI_SESSION_ID (identyfikator sesji Code CLI; `CLAUDE_CODE_SESSION_ID` do poleceń nie przechodzi)
    + nazwy z DANACO_CODE_MCP_SHELL_ENV_ALLOWED (wartości z procesu serwera) + zmienne z pola `env` (zwalidowane)."""
    explicit = {"TMPDIR": config.raw("TMPDIR") or tempfile.gettempdir()}
    if config.raw("DANACO_SESSION"):
        explicit["DANACO_SESSION"] = config.raw("DANACO_SESSION")
    session = mcp_environment.code_cli_session_id()
    if session:
        explicit[mcp_environment.SESSION_ID_VARIABLE] = session
    env = mcp_environment.command_environment(**explicit)
    for name in env_allowed_names():
        if (config.raw(name) is not None) and not mcp_environment.is_credential_name(name):
            env[name] = config.raw(name)
    env.update(extra or {})
    return env


def env_argument(arg: dict) -> dict:
    """Przetwarza pole `env`: przepuszcza tylko nazwy z listy dozwolonej, nigdy nazwy niosące poświadczenia; wartości napisowe do 4096 znaków."""
    value = arg.get("env")
    if value in (None, {}):
        return {}
    if not isinstance(value, dict):
        raise core.ArgumentError("Pole env musi być obiektem {nazwa: wartość}.")
    allowed = set(env_allowed_names())
    result = {}
    for name, item in value.items():
        if not isinstance(name, str) or not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", name):
            raise core.ArgumentError("Nazwa zmiennej w polu env musi mieć postać [A-Za-z_][A-Za-z0-9_]*.")
        if mcp_environment.is_credential_name(name):
            raise core.ToolError("invalid_argument", f"Zmienna {name} niesie poświadczenie i nie może trafić do polecenia.",
                                 "Poświadczenia podaje się plikiem o prawach 0600 odczytywanym przez polecenie, nie zmienną.")
        if name not in allowed:
            raise core.ToolError("invalid_argument", f"Zmienna {name} nie należy do listy dozwolonej (DANACO_CODE_MCP_SHELL_ENV_ALLOWED).",
                                 f"Ustaw ją w poleceniu: {name}=wartość polecenie.")
        if not isinstance(item, str) or len(item) > 4096 or "\x00" in item:
            raise core.ArgumentError(f"Wartość zmiennej {name} musi być napisem do 4096 znaków bez znaku NUL.")
        result[name] = item
    return result


def resolve_cwd(mgr: shell_jobs.JobManager, requested: str, shell: str = shell_session.DEFAULT_NAME) -> str:
    """Katalog roboczy wywołania: podany albo bieżący katalog trwałej powłoki (`shell`); przechodzi `mcp_guard.check_path`."""
    remembered = session_shell_cwd(mgr, shell) or mgr.get_cwd(os.getcwd())
    path = remembered
    if requested:
        path = os.path.expanduser(requested)
        if not os.path.isabs(path):
            path = os.path.join(remembered, path)
        path = os.path.abspath(path)
        if not os.path.isdir(path):
            raise core.ToolError("not_found", "Katalog cwd nie istnieje.", "Podaj istniejący katalog albo pomiń cwd.")
    mcp_guard.check_path("read", path, tool="Bash")
    return path


def recorded_shell_cwd(mgr: shell_jobs.JobManager, shell: str) -> str:
    """Katalog zapisany w migawce powłoki `shell` (może być chroniony, jeśli polecenie wykonało `cd` do takiego katalogu)."""
    try:
        with open(os.path.join(session_pool(mgr).state_dir(shell), "cwd"), encoding="utf-8") as handle:
            value = handle.read()
    except OSError:
        return ""
    return value if value and os.path.isdir(value) else ""


def session_shell_cwd(mgr: shell_jobs.JobManager, shell: str) -> str:
    """Zapamiętany katalog powłoki `shell` bez katalogów chronionych (te nie są zapamiętywane)."""
    value = recorded_shell_cwd(mgr, shell)
    return "" if value and mcp_guard.is_protected(value) else value


def regex_argument(arg: dict, name: str):
    source = core.text_argument(arg, name, low=1, high=500)
    if not source:
        return None
    try:
        return re.compile(source)
    except re.error as error:
        raise core.ToolError("invalid_argument", f"Pole {name} nie jest poprawnym wyrażeniem regularnym: {error}.",
                             "Użyj składni Pythona (re).") from None


def output_options(arg: dict, *, pattern=None) -> shell_jobs.OutputOptions:
    """Buduje opcje wyjścia z pól wywołania i ustawień."""
    explicit = core.choice_argument(arg, "output", OUTPUT_MODES, "")
    mode = shell_setting("OUTPUT_MODE", explicit or None, "auto", choices=OUTPUT_MODES)
    if arg.get("tail") is True and not explicit:
        mode = "tail"
    default_limit = min(max(0, int(shell_setting("OUTPUT_MAX_CHARS", default=4000, kind="int"))), RESULT_LIMIT)
    limit = core.integer_argument(arg, "max_output_chars", default_limit, 0, RESULT_LIMIT)
    repeats = shell_setting("COLLAPSE_REPEATS", core.boolean_argument(arg, "dedupe_lines", None, allow_none=True), True, "bool")
    ratio = min(0.95, max(0.05, float(shell_setting("OUTPUT_HEAD_RATIO", default=0.375, kind="float"))))
    return shell_jobs.OutputOptions(
        mode=mode, limit=limit, head_ratio=ratio, pattern=pattern, context=core.integer_argument(arg, "filter_context", 0, 0, 20),
        ansi=shell_setting("STRIP_ANSI", default=True, kind="bool"), cr=shell_setting("COLLAPSE_CR", default=True, kind="bool"), repeats=repeats)


# Poniżej leży narzędzie Bash.

def failure_line(job: shell_jobs.Job) -> str:
    """Zwraca pierwszy wiersz wyniku polecenia zakończonego niepowodzeniem: TIMEOUT, SIG, LOST albo EXIT."""
    elapsed = shell_jobs.format_duration_compact(job.duration_ms)
    if job.timed_out:
        return f"TIMEOUT {job.timeout_s}s"
    if job.state == "lost":
        return f"LOST {elapsed}"
    if job.signal_name:
        return f"SIG {job.signal_name} {elapsed}"
    reason = f" runner: {activity.clip(job.runner_error, 150)}" if job.runner_error else ""
    return f"EXIT {job.exit_code} {elapsed}{reason}"


def failure_digest(job: shell_jobs.Job, data: dict) -> str:
    if job.timed_out:
        return f"Przekroczono limit czasu {job.timeout_s} s"
    if job.state == "lost":
        return "Proces nadzorujący zniknął bez wyniku"
    if job.signal_name:
        return f"Zakończone sygnałem {job.signal_name}"
    return activity.digest_for("shell", data)


def capped_limit(requested: int, variable: str) -> int:
    """Limit zasobu: zmienna administratora jest sufitem pola wywołania (0 oznacza brak limitu)."""
    ceiling = max(0, int(shell_setting(variable, default=0, kind="int")))
    if ceiling and requested:
        return min(requested, ceiling)
    return requested or ceiling


@dataclasses.dataclass
class ShellRequest:
    command: str
    background: bool
    timeout_s: int
    stdin_text: str | None
    stdin_file: str
    label: str
    limits: dict
    options: shell_jobs.OutputOptions
    quiet_success: bool
    extra_env: dict
    merge_stderr: bool
    cwd: str
    progress_regex: str = ""
    notify: str = ""
    shell: str = shell_session.DEFAULT_NAME
    restart: bool = False
    one_off_cwd: str = ""


def progress_regex_argument(arg: dict) -> str:
    """Zwraca pole `progress_regex` (do 200 znaków, poprawne wyrażenie) albo DANACO_CODE_MCP_SHELL_PROGRESS_REGEX; pusty napis oznacza brak postępu w procentach.
    Wyrażenie ze zmiennej, które jest niepoprawne albo za długie, jest pomijane (wyłączone), bo zmienna nie jest argumentem wywołania."""
    source = core.text_argument(arg, "progress_regex", high=shell_jobs.PROGRESS_REGEX_MAX)
    if source:
        try:
            re.compile(source)
        except re.error as error:
            raise core.ToolError("invalid_argument", f"Błąd argumentów: progress_regex: {error}.",
                                 r"Użyj składni Pythona (re) z grupą 1 liczbową, przykład: (\d+)%.") from None
        return source
    default = str(shell_setting(PROGRESS_REGEX_PARAM, default="") or "")
    return default if shell_jobs.compile_progress_regex(default) is not None else ""


def notify_argument(arg: dict) -> str:
    """Zwraca pole `notify` (none, exit, error) albo DANACO_CODE_MCP_SHELL_JOBS_NOTIFY (domyślnie exit); poza background=true nie ma skutku."""
    explicit = core.choice_argument(arg, "notify", shell_jobs.NOTIFY_MODES, "")
    return shell_setting(NOTIFY_PARAM, explicit or None, "exit", choices=shell_jobs.NOTIFY_MODES)


def parse_shell_request(arg: dict, ctx: core.Context, mgr: shell_jobs.JobManager) -> ShellRequest:
    command = core.text_argument(arg, "command", required=True, low=1, high=100000)
    if "\x00" in command:
        raise core.ArgumentError("Pole command nie może zawierać znaku NUL.")
    background = core.boolean_argument(arg, "background", False) or core.boolean_argument(arg, "run_in_background", False)
    waiting = None if background else WAITING_COMMAND.search(command)
    if waiting:
        name = waiting.group("name").split()[0]
        raise core.ToolError("denied", f"Polecenie czekające `{name}` jest zakazane na pierwszym planie (reguła 3 sekund).",
                             "Uruchom polecenie z background=true, a wynik odczytaj narzędziem Jobs albo Monitor (wait_s najwyżej 3).")
    if not background and not shell_setting("FOREGROUND", default=True, kind="bool"):
        raise core.ToolError("disabled", "Polecenia na pierwszym planie są wyłączone (DANACO_CODE_MCP_SHELL_FOREGROUND=0).",
                             "Dodaj background=true i odczytaj wynik narzędziem Jobs.")
    # `timeout_s` jest limitem całego zadania w tle (0 = bez limitu); czas pierwszego planu jest stały (FOREGROUND_S).
    timeout_max = max(1, int(shell_setting("TIMEOUT_MAX_S", default=86400, kind="int")))
    if arg.get("timeout") is not None and arg.get("timeout_s") is None:
        milliseconds = core.integer_argument(arg, "timeout", 0, 1, timeout_max * 1000)
        arg = dict(arg, timeout_s=max(1, math.ceil(milliseconds / 1000)))
    timeout_s = core.integer_argument(arg, "timeout_s", 0, 1, timeout_max) if arg.get("timeout_s") is not None else 0
    shell = core.text_argument(arg, "shell", high=32) or shell_session.DEFAULT_NAME
    if not shell_session.NAME_RE.fullmatch(shell):
        raise core.ArgumentError("Pole shell musi mieć postać [A-Za-z0-9_-]{1,32}.")
    stdin = arg.get("stdin")
    if stdin is not None and (not isinstance(stdin, str) or len(stdin) > 1_000_000):
        raise core.ArgumentError("Pole stdin musi być napisem do 1000000 znaków.")
    stdin_file = core.text_argument(arg, "stdin_file", high=4096)
    if stdin_file:
        stdin_file = mcp_guard.check_path("read", stdin_file, tool="Bash")
        if not os.path.isfile(stdin_file):
            raise core.ToolError("not_found", "Plik stdin_file nie istnieje.", "Podaj istniejący plik albo użyj pola stdin.")
    options = output_options(arg, pattern=regex_argument(arg, "output_filter"))
    if ctx.save_to:
        options.limit = UNLIMITED_CHARS
    return ShellRequest(
        command=command, background=background, timeout_s=timeout_s, stdin_text=stdin, stdin_file=stdin_file,
        label=core.text_argument(arg, "label", high=80) or activity.clip(core.text_argument(arg, "description", high=200), 80),
        limits={"max_mem_mb": capped_limit(core.integer_argument(arg, "max_mem_mb", 0, 0, 10**6), "LIMIT_MEM_MB"),
                "max_cpu_s": capped_limit(core.integer_argument(arg, "max_cpu_s", 0, 0, 10**6), "LIMIT_CPU_S"),
                "nice": core.integer_argument(arg, "nice", 0, 0, 19)},
        options=options,
        quiet_success=shell_setting("QUIET_ON_SUCCESS", core.boolean_argument(arg, "quiet_on_success", None, allow_none=True), False, "bool"),
        extra_env=env_argument(arg), merge_stderr=core.boolean_argument(arg, "merge_stderr", False),
        cwd=resolve_cwd(mgr, core.text_argument(arg, "cwd", high=4096), shell),
        progress_regex=progress_regex_argument(arg), notify=notify_argument(arg), shell=shell,
        restart=core.boolean_argument(arg, "restart", False), one_off_cwd=core.text_argument(arg, "cwd", high=4096) and "explicit")


def remember_end_cwd(mgr: shell_jobs.JobManager, job: shell_jobs.Job, start_cwd: str) -> str:
    """Zapamiętuje katalog, w którym polecenie zakończyło pracę (na przykład po `cd`), o ile nie jest chroniony; zwraca katalog do raportu."""
    end_cwd = mgr.consume_cwd(job)
    if not end_cwd or end_cwd == start_cwd:
        return start_cwd
    try:
        mcp_guard.check_path("read", end_cwd, tool="Bash")
    except mcp_guard.PolicyDenied:
        return start_cwd
    mgr.set_cwd(end_cwd)
    return end_cwd


def session_end_cwd(mgr: shell_jobs.JobManager, job: shell_jobs.Job, request: ShellRequest) -> str:
    """Zwraca katalog trwałej powłoki po poleceniu (plik `cwd` zadania); zapamiętuje go także dla zadań w tle i PowerShell."""
    try:
        with open(os.path.join(job.directory, "cwd"), encoding="utf-8") as handle:
            value = handle.read()
    except OSError:
        return remember_end_cwd(mgr, job, request.cwd)
    if value and os.path.isdir(value) and not mcp_guard.is_protected(value):
        mgr.set_cwd(value)
        return value
    return request.cwd


def foreground_data(mgr: shell_jobs.JobManager, job: shell_jobs.Job, request: ShellRequest, out: shell_jobs.Output) -> dict:
    """Buduje dane wyniku polecenia na pierwszym planie (kod, sygnał, błąd runnera, zużycie zasobów i ścieżki wyjścia)."""
    data = {"timedOut": job.timed_out, "durationMs": job.duration_ms, "cwd": session_end_cwd(mgr, job, request),
            "stdoutPath": job.stdout_path, "stderrPath": job.stderr_path, "truncated": out.truncated, "jobId": job.job_id,
            "state": job.state, "outputLines": out.stdout_lines + out.stderr_lines}
    if job.exit_code is not None:
        data["exitCode"] = job.exit_code
    if job.signal_name:
        data["signal"] = job.signal_name
    if job.runner_error:
        data["runnerError"] = job.runner_error
    if out.error_count and request.options.mode == "summary":
        data["errorLines"] = out.error_count
    if shell_setting("USAGE", default=True, kind="bool") and job.usage:
        data["usage"] = job.usage
    return data


def failed_foreground_result(job: shell_jobs.Job, result: core.ToolResult, out: shell_jobs.Output, suffix: str, digest_data: dict) -> core.ToolResult:
    """Buduje wynik polecenia zakończonego niepowodzeniem: pierwszy wiersz TIMEOUT, SIG, LOST albo EXIT, potem wyjście."""
    text = failure_line(job) + suffix + ("\n" + out.text if out.text else "")
    result.text, result.confirm = text, {"quiet": text, "compact": text}
    result.status = journal_status(job)
    result.is_error = True
    result.detail = [x for x in out.text.split("\n") if x.strip()][-3:] or [failure_line(job)]
    result.digest = failure_digest(job, digest_data)
    return result


PROGRESS_COUNT_MAX_BYTES = 64 * 1024 * 1024  # Powyżej tego rozmiaru wyjścia licznik wierszy w postępie jest pomijany (liczenie byłoby drogie).


def hhmmss(seconds: float) -> str:
    total = int(seconds)
    return f"{total // 3600:02d}:{total % 3600 // 60:02d}:{total % 60:02d}"


def progress_message(job: shell_jobs.Job, label: str, started: float, memory: dict | None = None) -> str:
    """Opis postępu polecenia na pierwszym planie: nazwa, czas i liczba wierszy wyjścia zebranych do tej pory oraz, gdy `progress_regex`
    trafiło w wyjście, ` · <p> %` (`memory` zachowuje ostatni znany procent, gdy trafienie wypadło z przeszukiwanego końca pliku)."""
    paths = [job.stdout_path] if job.merge_stderr else [job.stdout_path, job.stderr_path]
    if all(shell_jobs.file_size(path) <= PROGRESS_COUNT_MAX_BYTES for path in paths):
        text = f"{label} · {hhmmss(time.monotonic() - started)} · {sum(shell_jobs.file_lines(path) for path in paths)} wierszy"
    else:
        text = f"{label} · {hhmmss(time.monotonic() - started)}"
    percent = job.progress_pct
    if memory is not None:
        percent = memory["percent"] = percent if percent is not None else memory.get("percent")
    return text if percent is None else f"{text} · {percent:g} %"


def foreground_links(result: core.ToolResult, job: shell_jobs.Job) -> None:
    """Odnośnik do pełnego wyjścia polecenia, gdy wynik je ucina: pliki wyjścia zadania istnieją zawsze (stdoutPath, stderrPath), więc nic
    nie jest zapisywane dodatkowo; pusty stderr i wspólny plik przy merge_stderr nie dają drugiego odnośnika."""
    result.add_link(job.stdout_path, "pełne wyjście", "text/plain", f"{job.job_id} stdout")
    if job.stderr_path != job.stdout_path and shell_jobs.file_size(job.stderr_path) > 0:
        result.add_link(job.stderr_path, "pełne wyjście stderr", "text/plain", f"{job.job_id} stderr")


def background_links(result: core.ToolResult, job: shell_jobs.Job) -> None:
    """Odnośniki zadania w tle: `danaco://job/<id>/stdout|stderr|status`, gdy ten proces obsługuje taki zasób (PW-41), inaczej `file://`
    do plików wyjścia w katalogu zadania (status nie ma pliku, więc bez zasobu nie ma odnośnika)."""
    for kind, path in (("stdout", job.stdout_path), ("stderr", job.stderr_path), ("status", "")):
        uri = f"danaco://job/{job.job_id}/{kind}"
        if mcp_resources.is_registered(uri):
            result.add_link(uri, f"zadanie {job.job_id}: {kind}", "text/plain", f"{job.job_id} {kind}")
        elif path and not (kind == "stderr" and job.merge_stderr):
            result.add_link(path, f"zadanie {job.job_id}: {kind}", "text/plain", f"{job.job_id} {kind}")


JOB_ID_RE = re.compile(r"job-\d+")
JOBS_URI = "danaco://jobs"


def job_uri(job_id: str, kind: str) -> str:
    """Zwraca adres zasobu zadania: `danaco://job/<id>/stdout|stderr|status`."""
    return f"danaco://job/{job_id}/{kind}"


def status_link(result: core.ToolResult, job_id: str) -> None:
    """Odnośnik `danaco://job/<id>/status`, gdy ten proces obsługuje taki zasób."""
    uri = job_uri(job_id, "status")
    if mcp_resources.is_registered(uri):
        result.add_link(uri, f"zadanie {job_id}: status", "text/plain", f"{job_id} status")


def jobs_link(result: core.ToolResult) -> None:
    """Odnośnik `danaco://jobs` (wykaz zadań), gdy ten proces obsługuje taki zasób."""
    if mcp_resources.is_registered(JOBS_URI):
        result.add_link(JOBS_URI, "wykaz zadań w tle", "text/plain", "jobs")


def resource_job(params: dict) -> shell_jobs.Job:
    """Zwraca zadanie z parametru `id` adresu zasobu: ValueError dla identyfikatora spoza `job-N` (-32602), FileNotFoundError dla nieznanego (-32002)."""
    job_id = params.get("id", "")
    if not JOB_ID_RE.fullmatch(job_id):
        raise ValueError("identyfikator zadania musi mieć postać job-N.")
    try:
        return manager().get(job_id)
    except shell_jobs.JobNotFound:
        raise FileNotFoundError(job_id) from None


def read_job_stream(kind: str):
    def reading(_uri: str, params: dict):
        job = resource_job(params)
        path = job.stdout_path if kind == "stdout" else job.stderr_path
        if not os.path.isfile(path):
            raise FileNotFoundError(path)
        return pathlib.Path(path), "text/plain"
    return reading


def read_job_status(_uri: str, params: dict):
    """Zwraca tekst taki jak `action=status` (wiersz stanu zadania)."""
    job = resource_job(params)
    mgr = manager()
    return status_row(mgr, mgr.refresh(job)), "text/plain"


def read_jobs(_uri: str, _params: dict):
    """Zwraca tekst taki jak `action=list`."""
    return list_jobs_result(manager()).text, "text/plain"


def list_job_resources(kind: str):
    def listing() -> list[dict]:
        return [{"uri": job_uri(job.job_id, kind), "name": f"{job.job_id} {kind}"} for job in manager().list_jobs(background_only=True)]
    return listing


def register_resources() -> None:
    """Rejestruje zasoby zadań (`danaco://job/{id}/stdout|stderr|status`, `danaco://jobs`); serwer woła przed `initialize`, idempotentnie."""
    for kind, description, read_fn in (("stdout", "Wyjście standardowe zadania w tle.", read_job_stream("stdout")),
                                       ("stderr", "Wyjście błędów zadania w tle.", read_job_stream("stderr")),
                                       ("status", "Wiersz stanu zadania w tle.", read_job_status)):
        mcp_resources.register(mcp_resources.Provider(job_uri("{id}", kind), f"job {kind}", description, "text/plain",
                                                      list_job_resources(kind), read_fn, subscribable=kind == "status"))
    mcp_resources.register(mcp_resources.Provider(
        JOBS_URI, "jobs", "Wykaz zadań w tle tej sesji.", "text/plain",
        lambda: [{"uri": JOBS_URI, "name": "jobs"}], read_jobs))


def finished_result(mgr: shell_jobs.JobManager, job: shell_jobs.Job, request: ShellRequest, notes: list[str]) -> core.ToolResult:
    """Wynik zakończonego polecenia pierwszego planu (Bash, PowerShell): wyjście, kod, katalog, ostrzeżenia o stanie powłoki."""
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
    """Trzymanie wywołania do końca zadania (DANACO_CODE_MCP_SHELL_FOLLOW, domyślnie nie): Code CLI nie przenosi wywołania MCP w tło,
    więc trzymane wywołanie blokuje model; domyślnie wynik wraca po 3 s z numerem zadania."""
    return shell_setting("FOLLOW", default=False, kind="bool") is True


def followed_result(mgr: shell_jobs.JobManager, job: shell_jobs.Job, request: ShellRequest, tool: str,
                    notes: list[str] | None = None) -> core.ToolResult:
    """Zadanie przekazane w tło (po 3 s) albo uruchomione z background=true: wywołanie czeka do końca zadania z powiadomieniami
    postępu i zwraca wynik końcowy; anulowanie wywołania (zatrzymanie zadania w oknie klienta) zatrzymuje zadanie."""
    started, memory = time.monotonic(), {}
    label = ticker_label(request)
    emit_process(job, tool, "running", f"w tle po {FOREGROUND_S} s" if not request.background else "w tle")

    def step(seconds: float) -> bool:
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
        if not job.finished:
            mgr.refresh(job)
            if not job.finished:
                mgr.stop(job, "TERM", 3)

    timer = threading.Timer(max(0.0, timeout_s - (time.monotonic() - started)), stop_when_due)
    timer.daemon = True
    timer.start()


def ticker_label(request: ShellRequest) -> str:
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


def run_in_session(mgr: shell_jobs.JobManager, request: ShellRequest) -> core.ToolResult:
    """Polecenie pierwszego planu w trwałej powłoce `request.shell`; po FOREGROUND_S zostaje w tle jako zadanie Jobs."""
    pool = session_pool(mgr)
    notes: list[str] = []
    if request.restart:
        pool.reset(request.shell)
        notes.append(f"powłoka {request.shell} uruchomiona od nowa (restart=true)")
    recorded = recorded_shell_cwd(mgr, request.shell)
    session_cwd = session_shell_cwd(mgr, request.shell) or mgr.get_cwd(os.getcwd())
    leave_protected = session_cwd if recorded and mcp_guard.is_protected(recorded) else ""  # Katalog chroniony nie zostaje katalogiem sesji.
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
            break
        shell.release()  # W czasie oczekiwania powłoka przeszła w tło albo zakończyła pracę: pobranie powłoki od nowa.
    else:
        raise core.ToolError("unavailable", f"Powłoka {request.shell} nie jest dostępna.", "Ponów wywołanie.")
    finished = threading.Event()
    handoff = threading.Lock()  # Szereguje koniec polecenia (wątek sygnałów) z przekazaniem go w tło (po upływie czasu pierwszego planu).
    ended: list[int] = []  # Niepusta, gdy proces powłoki zakończył pracę w trakcie polecenia (exit, set -e, sygnał, stop).
    try:
        job = mgr.begin_external(request.command, pid=shell.pid, cwd=request.cwd, env={}, timeout_s=request.timeout_s,
                                 stdin_text=request.stdin_text, stdin_file=request.stdin_file or None, merge_stderr=request.merge_stderr,
                                 label=request.label, background=False, extra_env=request.extra_env, progress_regex=request.progress_regex,
                                 notify=request.notify)
    except Exception:
        shell.release()
        raise

    def on_done(code: int) -> None:
        with handoff:
            if code >= 1000 or code < 0:
                ended.append(code)
            if not ended and not os.path.isfile(os.path.join(job.directory, "result.json")):
                notes.append("brak result.json polecenia: funkcja pomocnicza powłoki została przesłonięta; kod wyjścia pochodzi z sygnału końca")
            mgr.finish_external(job, session_failure(code, job) if ended else missing_result(code, job))
            shell.release()
            finished.set()

    one_off = request.cwd if request.one_off_cwd else ""
    try:
        shell.run(job, one_off_cwd=one_off, one_off_env=request.extra_env, merge_stderr=request.merge_stderr, on_done=on_done,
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
        done = wait_unless_cancelled(finished.wait, FOREGROUND_S)
    if done is None:
        return cancelled_result(mgr, job, request, "Bash")
    if not done:
        with handoff:
            if not finished.is_set():
                shell.detach()
                mgr.detach_external(job)
                enforce_job_limit(mgr, job, request.timeout_s, started)
                if not follow_enabled():
                    return handed_off_result(mgr, job, request, "Bash")
                detached = True
            else:
                detached = False
        if detached:  # Powłoka zwolniona dla kolejnych wywołań, wywołanie czeka na koniec zadania.
            return followed_result(mgr, job, request, "Bash", notes)
    mgr.refresh(job)
    if ended:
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
    """Wywołanie anulowane przez klienta: grupa procesów polecenia jest zatrzymywana (TERM, po 3 s KILL); odpowiedź nie jest wysyłana,
    a wynik trafia do dziennika i podglądu jako zatrzymany."""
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


def start_job(mgr: shell_jobs.JobManager, request: ShellRequest, rerun_of: str = "") -> shell_jobs.Job:
    """Uruchamia zadanie w tle z zatwierdzonego żądania (Bash background, rerun); stan trwałej powłoki odtwarza przed poleceniem."""
    prelude = session_pool(mgr).prelude(request.shell)
    if prelude and request.extra_env:  # Eksporty z migawki nie mogą nadpisać pola env.
        prelude += "\n" + "".join(f"export {name}={shlex.quote(str(value))}; " for name, value in request.extra_env.items()) + "true"
    return mgr.start(request.command, cwd=request.cwd, env=child_environment(request.extra_env), timeout_s=request.timeout_s,
                     stdin_text=request.stdin_text, stdin_file=request.stdin_file or None, merge_stderr=request.merge_stderr,
                     label=request.label, limits=request.limits, background=request.background, track_cwd=False,
                     extra_env=request.extra_env, rerun_of=rerun_of, progress_regex=request.progress_regex, notify=request.notify,
                     prelude=prelude)


def background_result(job: shell_jobs.Job, request: ShellRequest, tool: str) -> core.ToolResult:
    data = {"jobId": job.job_id, "cwd": request.cwd, "stdoutPath": job.stdout_path, "stderrPath": job.stderr_path, "state": "running",
            "truncated": False}
    line = f"JOB {job.job_id}"
    result = core.ToolResult(data=data, confirm={"quiet": line, "compact": line}, digest=f"Uruchomiono zadanie {job.job_id} w tle",
                             target=request.command, ref=job.job_id, status="running", allow_save=False)
    background_links(result, job)
    emit_process(job, tool, "running", "w tle")
    return result


def tool_shell(arg: dict, ctx: core.Context) -> core.ToolResult:
    mgr = manager()
    request = parse_shell_request(arg, ctx, mgr)
    if not request.background:
        return run_in_session(mgr, request)
    try:
        job = start_job(mgr, request)
    except shell_jobs.JobLimit as error:
        raise core.ToolError("limit", str(error), "Zatrzymaj zbędne zadanie: Jobs z action=stop albo poczekaj.") from None
    if follow_enabled():
        return followed_result(mgr, job, request, "Bash")
    return background_result(job, request, "Bash")


POWERSHELL_ARGV = ("-NoLogo", "-NoProfile", "-NonInteractive", "-Command")


POWERSHELL_FALLBACK = "/danaco-nexus/danaco-programs/bin/pwsh"  # Katalog programów Danaco; PATH procesu serwera bywa systemowy.


def powershell_binary() -> str:
    configured = str(shell_setting("POWERSHELL_PATH", default="") or "")
    fallback = POWERSHELL_FALLBACK if os.access(POWERSHELL_FALLBACK, os.X_OK) else ""
    return configured or shutil.which("pwsh") or shutil.which("powershell") or fallback


def tool_powershell(arg: dict, ctx: core.Context) -> core.ToolResult:
    binary = powershell_binary()
    if not binary:
        raise core.ToolError("unavailable", "Brak programu pwsh na hoście sesji.", "Polecenia PowerShell w maszynie Windows: VmWindowsExec.")
    mgr = manager()
    request = parse_shell_request(arg, ctx, mgr)
    label = request.label or "pwsh"
    request.label = label if label.startswith("pwsh") else f"pwsh: {label}"
    try:
        job = mgr.start(request.command, cwd=request.cwd, env=child_environment(request.extra_env),
                        timeout_s=request.timeout_s, stdin_text=request.stdin_text,
                        stdin_file=request.stdin_file or None, merge_stderr=request.merge_stderr, label=request.label, limits=request.limits,
                        background=request.background, track_cwd=False, extra_env=request.extra_env, progress_regex=request.progress_regex,
                        notify=request.notify, argv=[binary, *POWERSHELL_ARGV])
    except shell_jobs.JobLimit as error:
        raise core.ToolError("limit", str(error), "Zatrzymaj zbędne zadanie: Jobs z action=stop albo poczekaj.") from None
    if request.background:
        if follow_enabled():
            return followed_result(mgr, job, request, "PowerShell")
        return background_result(job, request, "PowerShell")
    return foreground_result(mgr, job, request, "PowerShell")


# Poniżej leży narzędzie Jobs.

def find_job(mgr: shell_jobs.JobManager, arg: dict, *, required: bool = False) -> shell_jobs.Job:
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
    text = f"Zadanie {job.job_id}: {STATE_PL[job.state]}"
    return text + (f", kod {job.exit_code}" if job.finished and job.exit_code is not None else "")


def wait_ceiling() -> int:
    """Najdłuższe czekanie jednego wywołania w sekundach: WAIT_MAX_S (reguła trzech sekund); zmienna
    DANACO_CODE_MCP_SHELL_JOBS_WAIT_MAX_S może je wyłącznie skrócić."""
    return max(0, min(WAIT_MAX_S, int(shell_setting("JOBS_WAIT_MAX_S", default=WAIT_MAX_S, kind="int"))))


def wait_message(job: shell_jobs.Job, pattern, until: str, started: float) -> str:
    """Opis postępu czekania na zdarzenie zadania: `<job_id> · czekam na zakończenie|/wzorzec/|wyjście · hh:mm:ss`, z ` · <p> %`, gdy jest procent."""
    what = f"/{pattern.pattern}/" if pattern is not None else ("zakończenie" if until == "exit" else "wyjście")
    text = f"{job.job_id} · czekam na {what} · {hhmmss(time.monotonic() - started)}"
    percent = job.progress_pct
    return text if percent is None else f"{text} · {percent:g} %"


def wait_for_event(mgr: shell_jobs.JobManager, job: shell_jobs.Job, arg: dict, offsets: tuple[int, int], default_until: str):
    """Czeka na zdarzenie (wzorzec, nowe wyjście, koniec zadania) nie dłużej niż `wait_ceiling()`: bez `wait_s` także przy
    `until` i `wait_for`, z `wait_s` ponad sufit czas jest ucinany do sufitu.
    Zwraca (wzorzec wait_for, przesunięcia, od których czytać wynik)."""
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
    """Wyrażenie `progress_regex` podane w wywołaniu `Jobs` (zwalidowane) albo pusty napis; zmienna i wartość zapisana przy
    starcie zadania nie są tu używane, bo nie zmieniają tekstu wyniku."""
    return progress_regex_argument(arg) if arg.get("progress_regex") else ""


def list_jobs_result(mgr: shell_jobs.JobManager, regex: str = "") -> core.ToolResult:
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
    older = core.integer_argument(arg, "older_than_s", 0, 0, 10**9)
    removed = mgr.purge(older)
    line = f"OK purge {removed}"
    return core.ToolResult(data={"purged": removed}, confirm={"quiet": line, "compact": line}, allow_save=False,
                           digest=f"Usunięto {removed} {activity.plural(removed, 'zadanie', 'zadania', 'zadań')}", target="purge")


def stop_job_result(mgr: shell_jobs.JobManager, job: shell_jobs.Job, arg: dict) -> core.ToolResult:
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
    """Powtórzenie zadania w tle jak nowe wywołanie `Bash`: polecenie, katalog, wejście, środowisko i limity przechodzą
    tę samą walidację argumentów i ten sam `mcp_guard` (`parse_shell_request`), więc zmiana ustawień po starcie zadania obowiązuje
    także przy powtórzeniu."""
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
    """`action=wait_any`: czeka do `wait_s` na zakończenie dowolnego zadania w tle, które działało w chwili wywołania; zwraca wynik jak
    `status` najwcześniej zakończonego zadania, a bez zakończenia (albo bez zadań w toku) `OK 0` i wiersz `w toku: <identyfikatory>`."""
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
    items = session_pool(mgr).describe()
    rows = [f"{'BUSY' if item['busy'] else ('IDLE' if item['alive'] else 'DEAD')} {item['shell']} pid={item['pid']} "
            f"cwd={item['cwd'] or '-'}" + (f" job={item['job']}" if item["job"] else "") for item in items]
    text = "\n".join(rows) if rows else "Brak trwałych sesji bash w tym procesie."
    return core.ToolResult(data={"shells": items}, text=text, confirm={"quiet": f"OK {len(items)}", "compact": text}, allow_save=False)


def tool_monitor(arg: dict, ctx: core.Context) -> core.ToolResult:
    return shell_monitor.run(manager(), arg, ctx)


def tool_shell_job(arg: dict, ctx: core.Context) -> core.ToolResult:
    action = core.choice_argument(arg, "action", ACTIONS, "")
    if not action:
        raise core.ArgumentError(f"Pole action jest wymagane: {', '.join(ACTIONS)}.")
    mgr = manager()
    if action == "list":
        result = list_jobs_result(mgr, explicit_progress_regex(arg))
        jobs_link(result)
        for item in result.data.get("jobs", []):
            status_link(result, item["jobId"])
        return result
    if action == "purge":
        result = purge_jobs_result(mgr, arg)
        jobs_link(result)
        return result
    if action == "wait_any":
        return wait_any_result(mgr, arg)
    if action == "shells":
        return shells_result(mgr)
    job = find_job(mgr, arg, required=action in ("stop", "rerun"))
    if action == "stop":
        result = stop_job_result(mgr, job, arg)
        status_link(result, job.job_id)
        return result
    if action == "rerun":
        return rerun_job_result(mgr, job, ctx)
    if action in ("status", "output") and arg.get("progress_regex"):
        job.progress_regex = explicit_progress_regex(arg)  # Wartość trafia tylko do pamięci tego wywołania, a plik zadania zostaje bez zmian.
    return read_job_result(mgr, job, arg, ctx, action)


# Poniżej leżą definicje narzędzi.

SHELL_TEXT = """Wykonuje polecenie bash; katalog roboczy, zmienne, funkcje, aliasy, opcje i aktywowane środowiska przechodzą do kolejnych wywołań.

# Instrukcje
- Bash jest zapasowy: działania na plikach i w systemie wykonuje najpierw Nurt.
- Sesja bash trwa między wywołaniami: cd, export, source .venv/bin/activate, funkcje i aliasy działają w następnych poleceniach. Nazwana sesja (shell) daje niezależną powłokę; restart=true uruchamia sesję od nowa.
- cwd lub env uruchamia polecenie jednorazowo w podpowłoce (stan sesji bez zmian).
- Pierwszy plan trwa najwyżej 3 s; dłuższe polecenie działa dalej w tle jako job-N (wynik BG, dalej Jobs albo Monitor), a sesja wraca do migawki stanu.
- timeout_s (timeout w ms) to limit całego zadania w tle, domyślnie brak. sleep, wait, watch, tail -f i read -t są zakazane na pierwszym planie.
- background=true (albo run_in_background=true) od razu uruchamia polecenie w tle ze stanem sesji (zmienne, funkcje, katalog); zmiany stanu z tła nie wracają do sesji.
- Pełne wyjście leży w stdoutPath i stderrPath; kod różny od 0 zgłasza pierwszy wiersz EXIT, SIG, LOST albo TIMEOUT.
- exit, błąd przy set -e albo nieustawiona zmienna przy set -u kończą powłokę sesji; następne wywołanie dostaje nową powłokę z migawki stanu.
- progress_regex (grupa 1 liczbowa, przykład: (\\d+)%) dodaje procent do powiadomień postępu; notify (exit, error, none) filtruje powiadomienie o końcu zadania w tle.

NIE należy używać do programów katalogu Danaco z plikami wejściowymi i wyjściowymi; służy do tego ProgramsRun. NIE należy używać do czytania, szukania i edycji plików; służą do tego Read, SearchFile, SearchContent i Edit. NIE należy wpisywać poświadczeń w poleceniu ani w env. NIGDY nie należy uruchamiać poleceń interaktywnych, które czekają na terminal.

Przykład: command „cd /ścieżka/projektu && source .venv/bin/activate”, potem command „pytest -q” (po 3 s przechodzi w tło); w tle: command „make build”, background true, timeout_s 1800."""

SHELL_JOB_TEXT = """Obsługuje zadania w tle z Bash i PowerShell oraz wywołania innych narzędzi przeniesione w tło po 3 s: stan, wyjście przyrostowe, zatrzymanie, ponowienie, usunięcie zakończonych i stan sesji powłok.

# Instrukcje
- Bez job_id status i output dotyczą ostatniego job w tle; stop i rerun wymagają job_id.
- output zwraca nowe wyjście od cursor (pole next_cursor danych strukturalnych) albo od bajtu since.
- wait_s czeka najwyżej 3 s na koniec job lub nowe wyjście (reguła 3 sekund); dłuższe oczekiwanie wymaga kolejnego wywołania.
- stop wysyła signal do grupy procesów, a po grace_s sekundach KILL; rerun uruchamia to samo polecenie jako nowy job.
- Zadanie wywołania narzędzia („BG job-N” z innego narzędzia) zwraca wynik w output; stop anuluje wywołanie, a rerun jest niedostępny.
- Stan to wiersz: RUN, DONE, FAIL, STOP albo STALL (brak wyjścia dłużej niż 300 s), job_id, kod wyjścia i wiek w sekundach.
- Zakończone job są usuwane po DANACO_CODE_MCP_SHELL_JOBS_KEEP_DAYS dobach (domyślnie 2).
- wait_any czeka do wait_s na zakończenie dowolnego job w tle i zwraca jego stan jak status; po upływie czasu zwraca OK 0 i wiersz „w toku”.
- progress_regex (grupa 1 liczbowa, przykład: (\\d+)%) dopisuje do wiersza stanu procent postępu.
- shells zwraca sesje bash: nazwa, PID, katalog, zajętość i bieżące zadanie.
- Wyniki niosą odnośniki danaco://job/<id>/stdout, stderr i status oraz danaco://jobs.
- Obserwację na żywo wielu zadań naraz z filtrem wierszy daje Monitor.

NIE należy używać do uruchamiania nowych poleceń; służy do tego Bash. NIE należy odpytywać job w pętli bez wait_s. NIE należy stosować rerun do poleceń nieidempotentnych (wdrożenie, zapis do bazy, wysyłka) bez potwierdzenia.

Przykład: action output, job_id „job-3”, cursor z poprzedniego wyniku, wait_s 3."""

SHELL_PROPERTIES = {
    "command": {"type": "string", "minLength": 1, "maxLength": 100000,
                "description": "Polecenie bash do wykonania. Domyślnie brak (wymagany)."},
    "cwd": {"type": "string", "description": "Katalog jednorazowego wykonania w podpowłoce (stan sesji bez zmian). Domyślnie katalog sesji bash."},
    "timeout_s": {"type": "integer", "minimum": 1, "maximum": 86400,
                  "description": "Limit całego zadania w tle w sekundach; po nim zadanie jest zatrzymywane. Pierwszy plan trwa zawsze najwyżej 3 s. Domyślnie bez limitu."},
    "timeout": {"type": "integer", "minimum": 1, "maximum": 86400000,
                "description": "Limit całego zadania w tle w milisekundach (równoważnik timeout_s). Domyślnie bez limitu."},
    "background": {"type": "boolean", "default": False,
                   "description": "Uruchamia polecenie jako job w tle ze stanem sesji i od razu zwraca jobId. Domyślnie false."},
    "run_in_background": {"type": "boolean", "default": False, "description": "Równoważnik background. Domyślnie false."},
    "shell": {"type": "string", "pattern": "^[A-Za-z0-9_-]{1,32}$",
              "description": "Nazwa sesji bash; inna nazwa daje niezależną powłokę. Domyślnie main."},
    "restart": {"type": "boolean", "default": False, "description": "Uruchamia sesję bash od nowa przed poleceniem (czysty stan). Domyślnie false."},
    "stdin": {"type": "string", "description": "Tekst przekazany poleceniu na standardowe wejście, do 1000000 znaków. Domyślnie brak."},
    "env": {"type": "object", "additionalProperties": {"type": "string"},
            "description": "Dodatkowe zmienne środowiska {nazwa: wartość} z listy dozwolonej (DANACO_SESSION, TMPDIR); bez poświadczeń. Domyślnie brak."},
    "max_output_chars": {"type": "integer", "minimum": 0, "maximum": 10000,
                         "description": "Najwyższa liczba znaków wyjścia w wyniku (początek i koniec). Domyślnie 4000."},
    "tail": {"type": "boolean", "default": False,
             "description": "Zwraca tylko koniec wyjścia; równoważne output=tail, gdy output jest pominięty. Domyślnie false."},
    "merge_stderr": {"type": "boolean", "default": False,
                     "description": "Zapisuje stderr razem ze stdout w kolejności zdarzeń. Domyślnie false."},
    "description": {"type": "string", "maxLength": 200,
                    "description": "Krótki opis polecenia; służy jako label, gdy label jest pominięty. Domyślnie brak."},
    "output": {"type": "string", "enum": list(OUTPUT_MODES),
               "description": "Tryb wyjścia w wyniku: auto, head_tail, head, tail, stderr, errors, summary albo none. Domyślnie auto."},
    "output_filter": {"type": "string", "maxLength": 500,
                      "description": "Wyrażenie regularne; wynik zawiera tylko pasujące wiersze. Domyślnie brak."},
    "filter_context": {"type": "integer", "minimum": 0, "maximum": 20,
                       "description": "Liczba wierszy kontekstu wokół trafień output_filter. Domyślnie 0."},
    "dedupe_lines": {"type": "boolean",
                     "description": "Zwija kolejne identyczne wiersze do postaci wiersz (×N). Domyślnie true."},
    "quiet_on_success": {"type": "boolean",
                         "description": "Przy kodzie wyjścia 0 zwraca tylko wiersz OK bez wyjścia. Domyślnie false."},
    "label": {"type": "string", "maxLength": 80,
              "description": "Etykieta job widoczna na liście i w dzienniku. Domyślnie początek description."},
    "stdin_file": {"type": "string", "description": "Plik przekazany poleceniu na standardowe wejście. Domyślnie brak."},
    "max_mem_mb": {"type": "integer", "minimum": 0, "description": "Limit pamięci wirtualnej polecenia w MB; na pierwszym planie polecenie działa wtedy w podpowłoce (stan sesji bez zmian); 0 oznacza brak limitu. Domyślnie 0."},
    "max_cpu_s": {"type": "integer", "minimum": 0, "description": "Limit czasu CPU polecenia w sekundach; na pierwszym planie w podpowłoce (stan sesji bez zmian); 0 oznacza brak limitu. Domyślnie 0."},
    "nice": {"type": "integer", "minimum": 0, "maximum": 19, "description": "Obniżenie priorytetu polecenia (nice), 0–19; na pierwszym planie w podpowłoce (stan sesji bez zmian). Domyślnie 0."},
    "progress_regex": {"type": "string", "maxLength": shell_jobs.PROGRESS_REGEX_MAX,
                       "description": "Wyrażenie regularne z grupą 1 liczbową, przykład: (\\d+)%; ostatnie trafienie w wyjściu daje procent postępu "
                                      "w powiadomieniu postępu i w wierszu stanu zadania. Domyślnie wartość DANACO_CODE_MCP_SHELL_PROGRESS_REGEX (pusta = wyłączone)."},
    "notify": {"type": "string", "enum": list(shell_jobs.NOTIFY_MODES),
               "description": "Z background=true: powiadomienie dziennika do klienta po zakończeniu zadania: exit (zawsze), error (tylko kod "
                              "wyjścia różny od zera) albo none. Domyślnie wartość DANACO_CODE_MCP_SHELL_JOBS_NOTIFY (exit)."},
}
SHELL_LEVELS = {k: STANDARD_LEVEL for k in ("output", "output_filter", "filter_context", "dedupe_lines", "quiet_on_success", "label",
                                            "progress_regex", "notify", "shell", "restart")}
SHELL_LEVELS.update({k: STANDARD_LEVEL for k in ("max_mem_mb", "max_cpu_s", "nice")})
SHELL_LEVELS.update({"stdin_file": FULL_LEVEL})
SHELL_RESULT = {
    "exitCode": {"type": "integer"}, "signal": {"type": "string"}, "timedOut": {"type": "boolean"}, "durationMs": {"type": "integer"},
    "cwd": {"type": "string"}, "stdoutPath": {"type": "string"}, "stderrPath": {"type": "string"}, "truncated": {"type": "boolean"},
    "jobId": {"type": "string"}, "state": {"type": "string"}, "outputLines": {"type": "integer"}, "errorLines": {"type": "integer"},
    "runnerError": {"type": "string"}, "usage": {"type": "object"}, "shell": {"type": "string"}, "background": {"type": "boolean"},
    "notes": {"type": "array", "items": {"type": "string"}}}

SHELL_JOB_PROPERTIES = {
    "action": {"type": "string", "enum": list(ACTIONS),
               "description": "Operacja: status, output, stop, list, rerun, purge albo shells (sesje bash). Wartość wait_any czeka do wait_s na zakończenie dowolnego "
                              "zadania w tle tej sesji i zwraca jego wynik jak status; bez zadań w toku zwraca OK 0. Domyślnie brak (wymagany)."},
    "job_id": {"type": "string",
               "description": "Identyfikator job w formacie job-N. Domyślnie ostatni job w tle; stop i rerun wymagają wartości."},
    "since": {"type": "integer", "minimum": 0,
              "description": "Bajt, od którego czytać oba strumienie wyjścia; przy czytaniu przyrostowym służy cursor. Domyślnie 0."},
    "wait_s": {"type": "integer", "minimum": 0, "maximum": 3,
               "description": "Sekundy oczekiwania na zdarzenie, najwyżej 3 (reguła 3 sekund). Domyślnie 0; z wait_for lub until 3."},
    "max_output_chars": {"type": "integer", "minimum": 0, "maximum": 10000,
                         "description": "Najwyższa liczba znaków wyjścia w wyniku. Domyślnie 4000."},
    "wait_for": {"type": "string", "maxLength": 500,
                 "description": "Wyrażenie regularne; czeka na wiersz od cursor lub since i zwraca pasujące wiersze. Domyślnie brak."},
    "until": {"type": "string", "enum": list(UNTIL),
              "description": "Zdarzenie kończące oczekiwanie: exit, output albo any. Domyślnie exit przy status, any przy output."},
    "output": {"type": "string", "enum": list(OUTPUT_MODES),
               "description": "Tryb wyjścia w wyniku: auto, head_tail, head, tail, stderr, errors, summary albo none. Domyślnie auto."},
    "output_filter": {"type": "string", "maxLength": 500,
                      "description": "Wyrażenie regularne; wynik zawiera tylko pasujące wiersze. Domyślnie brak."},
    "filter_context": {"type": "integer", "minimum": 0, "maximum": 20,
                       "description": "Liczba wierszy kontekstu wokół trafień output_filter. Domyślnie 0."},
    "dedupe_lines": {"type": "boolean",
                     "description": "Zwija kolejne identyczne wiersze do postaci wiersz (×N). Domyślnie true."},
    "signal": {"type": "string", "enum": list(shell_jobs.SIGNAL_NAMES),
               "description": "Sygnał dla action=stop: TERM, INT, HUP albo KILL. Domyślnie TERM."},
    "grace_s": {"type": "number", "minimum": 0, "maximum": 60,
                "description": "Sekundy zwłoki przed wysłaniem KILL przy action=stop. Domyślnie 5."},
    "older_than_s": {"type": "integer", "minimum": 0,
                     "description": "Dla action=purge: usuwa zakończone job starsze niż podana liczba sekund. Domyślnie 0 (wszystkie zakończone)."},
    "progress_regex": {"type": "string", "maxLength": shell_jobs.PROGRESS_REGEX_MAX,
                       "description": "Dla status i output: wyrażenie regularne z grupą 1 liczbową, przykład: (\\d+)%; ostatnie trafienie w wyjściu "
                                      "zadania daje procent na końcu wiersza stanu i w powiadomieniu postępu. Domyślnie wartość zapisana przy "
                                      "starcie zadania albo DANACO_CODE_MCP_SHELL_PROGRESS_REGEX (bez dopisku w wierszu stanu)."},
}
SHELL_JOB_LEVELS = {k: STANDARD_LEVEL for k in ("wait_for", "until", "output", "output_filter", "filter_context", "dedupe_lines",
                                                "signal", "grace_s", "progress_regex")}
SHELL_JOB_LEVELS["older_than_s"] = FULL_LEVEL
SHELL_JOB_RESULT = {
    "jobId": {"type": "string"}, "label": {"type": "string"}, "state": {"type": "string"}, "exitCode": {"type": "integer"},
    "signal": {"type": "string"}, "timedOut": {"type": "boolean"}, "ageSeconds": {"type": "integer"}, "idleSeconds": {"type": "integer"},
    "stalled": {"type": "boolean"}, "percent": {"type": "number"}, "cwd": {"type": "string"}, "stdoutPath": {"type": "string"},
    "stderrPath": {"type": "string"}, "progressPath": {"type": "string"}, "durationMs": {"type": "integer"},
    "truncated": {"type": "boolean"}, "outputLines": {"type": "integer"}, "errorLines": {"type": "integer"},
    "runnerError": {"type": "string"}, "usage": {"type": "object"}, "jobs": {"type": "array", "items": {"type": "object"}}, "purged": {"type": "integer"}}

POWERSHELL_TEXT = """Wykonuje polecenie PowerShell (pwsh) na hoście sesji z tym samym modelem pierwszego planu i tła co Bash.

# Instrukcje
- PowerShell jest narzędziem zapasowym: działania na plikach i w systemie wykonuje najpierw Nurt.
- Każde wywołanie to osobny proces pwsh -NoProfile -NonInteractive; stan nie przechodzi między wywołaniami.
- Pierwszy plan trwa najwyżej 3 s; dłuższe polecenie działa dalej w tle jako job-N (Jobs, Monitor). timeout_s jest limitem całego zadania w tle.
- Polecenia czekające (Start-Sleep, sleep, wait) są zakazane na pierwszym planie; uruchamia się je z background=true.
- Katalog roboczy: cwd albo bieżący katalog sesji bash.

NIE należy używać do poleceń w maszynie Windows; służy do tego VmWindowsExec. NIE należy używać do poleceń bash; służy do tego Bash.

Przykład: command „Get-ChildItem -Recurse -Filter *.ps1 | Measure-Object”."""

POWERSHELL_PROPERTIES = {key: value for key, value in SHELL_PROPERTIES.items() if key not in ("shell", "restart")}
POWERSHELL_PROPERTIES["command"] = {"type": "string", "minLength": 1, "maxLength": 100000,
                                    "description": "Polecenie PowerShell do wykonania. Domyślnie brak (wymagany)."}
POWERSHELL_PROPERTIES["cwd"] = {"type": "string", "description": "Katalog roboczy polecenia. Domyślnie bieżący katalog sesji bash."}

TOOLS = {
    "Bash": core.ToolSpec(
        "Bash", tool_shell, "Powłoka bash", SHELL_TEXT, SHELL_PROPERTIES, ["command"],
        {"readOnlyHint": False, "destructiveHint": True, "idempotentHint": False, "openWorldHint": True}, SHELL_RESULT, "exec",
        levels=SHELL_LEVELS, target=lambda arg: str(arg.get("command") or "-"), mask_output=True),
    "Jobs": core.ToolSpec(
        "Jobs", tool_shell_job, "Zadania w tle", SHELL_JOB_TEXT, SHELL_JOB_PROPERTIES, ["action"],
        {"readOnlyHint": False, "destructiveHint": True, "idempotentHint": False, "openWorldHint": False}, SHELL_JOB_RESULT, "exec",
        levels=SHELL_JOB_LEVELS, target=lambda arg: str(arg.get("job_id") or arg.get("action") or "-"), mask_output=True),
    "Monitor": core.ToolSpec(
        "Monitor", tool_monitor, "Obserwacja zadań w tle", shell_monitor.TEXT, shell_monitor.PROPERTIES, [],
        {"readOnlyHint": True, "destructiveHint": False, "idempotentHint": False, "openWorldHint": False}, shell_monitor.RESULT, "read",
        target=lambda arg: str(arg.get("job_id") or "wszystkie"), mask_output=True),
    "PowerShell": core.ToolSpec(
        "PowerShell", tool_powershell, "PowerShell", POWERSHELL_TEXT, POWERSHELL_PROPERTIES, ["command"],
        {"readOnlyHint": False, "destructiveHint": True, "idempotentHint": False, "openWorldHint": True}, SHELL_RESULT, "exec",
        levels={k: v for k, v in SHELL_LEVELS.items() if k in POWERSHELL_PROPERTIES}, target=lambda arg: str(arg.get("command") or "-"),
        mask_output=True),
}


def tool_definitions() -> dict:
    """Zwraca narzędzia programu; PowerShell tylko, gdy na hoście jest pwsh (albo DANACO_CODE_MCP_SHELL_POWERSHELL_PATH).

    Definicja Nurt powstaje przy każdym wykazie z pamiętanego wyniku `nurt schema tool`, więc zmiana programu nurt zmienia opis.
    """
    available = {name: spec for name, spec in TOOLS.items() if name != "PowerShell" or powershell_binary()}
    if shell_nurt.nurt_binary():
        available = {"Nurt": shell_nurt.tool_spec(), **available}
    return available


INSTRUCTIONS = ("Nurt wykonuje programy języka Danaco Nurt z dziennikiem i cofaniem każdej zmiany; to podstawowe narzędzie pracy agenta "
                "na plikach i w systemie. Bash i PowerShell działają wyłącznie w profilach, które je przydzielają. "
                "Bash wykonuje polecenia; katalog i zmienne przechodzą między wywołaniami, a polecenie dłuższe niż 3 s działa dalej w tle. "
                "Jobs obsługuje zadania w tle, Monitor obserwuje ich wyjście na żywo, PowerShell wykonuje pwsh. Pełne wyjście leży w plikach "
                "zadań; wynik zawiera początek i koniec wyjścia.")

SERVER = core.Server("Danaco Shell", VERSION, tool_definitions, INSTRUCTIONS, area=AREA)


class DetachedCall:
    """Klasa reprezentuje zadanie job-N wywołania narzędzia przeniesionego w tło przez rdzeń (`mcp_detach`)."""

    def __init__(self, mgr: shell_jobs.JobManager, job: shell_jobs.Job) -> None:
        self.mgr, self.job, self.job_id = mgr, job, job.job_id

    def finish(self, text: str, failed: bool) -> None:
        self.mgr.finish_internal(self.job, mcp_guard.mask(core.strip_mark(text)), failed)  # Oznaczenie dopisuje już wynik Jobs.


def start_detached(tool: str, request_id: object, cancel) -> DetachedCall | None:
    """Obsługa rdzenia: zakłada zadanie w tle dla wywołania `tool`, które nie odpowiedziało w 3 s."""
    del request_id
    mgr = manager()
    return DetachedCall(mgr, mgr.begin_internal(tool, cancel))


core.mcp_detach.register(start_detached, exempt=tuple(TOOLS))


def tools_list() -> list[dict]:
    return SERVER.tools_list()

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
