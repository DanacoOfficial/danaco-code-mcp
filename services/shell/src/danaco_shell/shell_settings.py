# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/shell/src/danaco_shell/shell_settings.py
# Responsibility:   Stałe i ustawienia programu Shell: czas pierwszego planu, limity oczekiwania, polecenia czekające, katalog zadań i adresy zasobów zadań.
# Dependencies:     packages/core/src/danaco_core/mcp_core.py
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Stałe i ustawienia programu Shell wspólne dla modułów narzędzi Bash, Jobs, Monitor i PowerShell.

Ustawienie obszaru SHELL ma kolejność: pole wywołania, zmienna `DANACO_CODE_MCP_SHELL_<PARAM>`, zmienna `DANACO_CODE_MCP_CORE_<PARAM>`,
wartość domyślna. Słownik `_MANAGERS` przechowuje menedżer zadań każdej sesji procesu."""
from __future__ import annotations

import os
import re
import tempfile
import threading

from danaco_core import config
from danaco_core import mcp_core as core

VERSION = "1.0.0"
AREA = "SHELL"
OUTPUT_MODES = ("auto", "head_tail", "head", "tail", "stderr", "errors", "summary", "none")
ACTIONS = ("status", "output", "stop", "list", "rerun", "purge", "wait_any", "shells")
UNTIL = ("exit", "output", "any")
RESULT_LIMIT = core.RESULT_LIMIT
UNLIMITED_CHARS = 1 << 30
#: Reguła trzech sekund (taksonomia nazw, sekcja „Program Danaco Shell”): stały czas pierwszego planu Bash i PowerShell; dłuższe polecenie przechodzi w tło bez przerywania.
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
JOB_ID_RE = re.compile(r"job-\d+")
JOBS_URI = "danaco://jobs"
_MANAGERS: dict = {}
_MANAGERS_LOCK = threading.Lock()


def shell_setting(param: str, call=None, default=None, kind: str = "str", choices=None):
    """Funkcja zwraca ustawienie obszaru SHELL: pole wywołania, potem DANACO_CODE_MCP_SHELL_<PARAM>, DANACO_CODE_MCP_CORE_<PARAM> i wartość domyślną."""
    return core.setting(AREA, param, call, default, kind, choices)


def jobs_dir() -> str:
    """Funkcja zwraca katalog plików zadań w tle (`DANACO_CODE_MCP_SHELL_JOBS_DIR`, domyślnie `danaco-tools/shell-jobs` w TMPDIR)."""
    default = os.path.join(config.raw("TMPDIR") or tempfile.gettempdir(), "danaco-tools", "shell-jobs")
    return shell_setting("JOBS_DIR", default=default)


def job_uri(job_id: str, kind: str) -> str:
    """Funkcja zwraca adres zasobu zadania: `danaco://job/<id>/stdout|stderr|status`."""
    return f"danaco://job/{job_id}/{kind}"

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
