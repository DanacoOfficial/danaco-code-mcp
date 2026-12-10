# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/shell/src/danaco_shell/shell_environment.py
# Responsibility:   Środowisko i katalog roboczy poleceń programu Shell, pola wywołania wspólne dla Bash i Jobs oraz pierwszy wiersz wyniku niepowodzenia.
# Dependencies:     services/shell/src/danaco_shell/shell_events.py, services/shell/src/danaco_shell/shell_settings.py
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Środowisko i katalog roboczy poleceń programu Shell oraz pola wywołania wspólne dla narzędzi Bash i Jobs.

Środowisko polecenia nie zawiera zmiennych niosących poświadczenia; katalog roboczy przechodzi kontrolę `mcp_guard.check_path`."""
from __future__ import annotations

import os
import re
import tempfile

from danaco_core import activity, config
from danaco_core import mcp_core as core
from danaco_core import mcp_environment, mcp_guard
from danaco_shell import jobs as shell_jobs
from danaco_shell import session as shell_session
from danaco_shell.shell_events import session_pool
from danaco_shell.shell_settings import OUTPUT_MODES, RESULT_LIMIT, shell_setting


# Poniżej leżą środowisko i katalog roboczy.

def env_allowed_names() -> list[str]:
    """Funkcja zwraca nazwy zmiennych dozwolonych w polu `env` (`DANACO_CODE_MCP_SHELL_ENV_ALLOWED`)."""
    return shell_setting("ENV_ALLOWED", default=["DANACO_SESSION", "TMPDIR"], kind="list")


def child_environment(extra: dict | None = None) -> dict:
    """Funkcja zwraca środowisko polecenia: `command_environment` (zestaw systemowy bez poświadczeń) z dopisanymi zmiennymi.

    Dopisane są DANACO_SESSION, TMPDIR i DANACO_CODE_CLI_SESSION_ID (identyfikator sesji Code CLI; `CLAUDE_CODE_SESSION_ID` do poleceń
    nie przechodzi), nazwy z DANACO_CODE_MCP_SHELL_ENV_ALLOWED (wartości z procesu serwera) i zmienne z pola `env` (zwalidowane)."""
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
    """Funkcja zwraca skompilowane wyrażenie regularne z pola `name` albo None; błędne wyrażenie daje ToolError `invalid_argument`."""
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
    """Funkcja zwraca digest dziennika dla polecenia zakończonego niepowodzeniem: limit czasu, utrata procesu, sygnał albo kod wyjścia."""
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

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
