# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           packages/core/src/danaco_core/mcp_environment.py
# Responsibility:   Lista dozwolona zmiennych środowiska serwerów MCP, położenie konfiguracji (`config_root`) i resolver `DANACO_SESSION`.
# Dependencies:     none
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Lista dozwolona zmiennych środowiska serwerów MCP, położenie konfiguracji (`config_root`) i resolver `DANACO_SESSION`.

Ustawienia: `env_get`/`env_int` czytają dokładnie podaną nazwę `DANACO_CODE_MCP_<OBSZAR>_<PARAMETR>` przez moduł `config` (bez aliasów i dawnych przedrostków).
Cały dostęp do środowiska procesu przechodzi przez `danaco_core.config`.
"""
from __future__ import annotations

import glob
import os
import re
import socket
import sys
import tempfile

from . import config

MARKER = "DANACO_CODE_MCP_ENVIRONMENT_FILTERED"

COMMAND_NAMES = frozenset({
    "PATH", "HOME", "USER", "LOGNAME", "LANG", "LANGUAGE", "LC_ALL", "TERM", "TZ", "TMPDIR", "SHELL",
    "XDG_CACHE_HOME", "XDG_RUNTIME_DIR",
})
SERVER_NAMES = COMMAND_NAMES | frozenset({
    "MAX_MCP_OUTPUT_TOKENS",
    # Rdzeń czyta te zmienne Code CLI, żeby nie przenosić w tło wywołań, które klient przenosi sam (mcp_settings.host_backgrounds).
    "CLAUDE_CODE_MCP_AUTO_BACKGROUND_MS", "CLAUDE_CODE_DISABLE_BACKGROUND_TASKS",
    "CLAUDE_CODE_SESSION_ID", "CLAUDE_CONFIG_DIR", "CLAUDE_CODE_STOP_HOOK_BLOCK_CAP", "DANACO_SESSION", "DANACO_CODE_CLI_SESSION_ID",
    "PYTHONDONTWRITEBYTECODE", "PYTHONPATH", "PYTHONIOENCODING", "PYTHONUTF8",
    # Program Agents czyta te zmienne platformy: znacznik i głębokość agenta w tle, konto modelu sesji, stan trybów pracy i etykiety kont.
    "DANACO_SUBAGENT", "DANACO_SUBAGENT_DEPTH", "DANACO_MODEL_ACCOUNT", "DANACO_WORK_STATE", "CLAUDE_PLUGIN_DATA", "DANACO_ACCOUNTS_CONFIG",
})
PASSTHROUGH_NAMES = frozenset({"MAX_MCP_OUTPUT_TOKENS"})  # Limit wyniku Code CLI; liczba, nie poświadczenie.
SERVER_PREFIXES = ("LC_", config.PREFIX)
COMMAND_PREFIXES = ("LC_",)
BLOCKED_FRAGMENTS = ("TOKEN", "SECRET", "PASSWORD", "PASSWD", "CREDENTIAL", "API_KEY", "APIKEY", "PRIVATE_KEY", "AUTH")


FAMILY_PREFIXES = (config.PREFIX,)


def env_names(name: str) -> list[str]:
    """Zwraca nazwę zmiennej do odczytu: dokładnie podaną (bez aliasów)."""
    return [name]


def env_get(name: str, default: str | None = None) -> str | None:
    """Zwraca wartość zmiennej środowiska `name` albo `default`."""
    return config.raw(name, default)


def env_int(name: str, default: int) -> int:
    """Zwraca liczbę całkowitą zmiennej `name`; brak albo wartość nieliczbowa daje `default`."""
    try:
        return int(str(env_get(name, "")).strip() or default)
    except ValueError:
        return default


def temp_dir() -> str:
    """Zwraca katalog tymczasowy procesu (`TMPDIR`, a bez niego katalog tymczasowy systemu)."""
    return config.raw("TMPDIR") or tempfile.gettempdir()


def writable_session_dir() -> str:
    """Zwraca katalog `$DANACO_SESSION`, gdy istnieje i konto ma w nim prawo zapisu, a w przeciwnym razie pusty napis.

    Bez katalogu sesji zapisy idą do katalogu tymczasowego albo katalogu wyników sesji, a nie przepadają."""
    base = (config.raw("DANACO_SESSION") or "").strip()
    return base if base and os.path.isdir(base) and os.access(base, os.W_OK | os.X_OK) else ""


def owns_session_dir(session: str) -> bool:
    """Zwraca, czy `$DANACO_SESSION` może przyjąć kopie plików sesji `session`.

    Katalog musi być zapisywalny, a jego nazwa nie może kończyć się identyfikatorem innej sesji (`…-<8 znaków szesnastkowych>`);
    katalog cudzej sesji nie dostaje kopii plików tej sesji."""
    base = writable_session_dir()
    if not base:
        return False
    tail = re.search(r"([0-9a-f]{8})$", os.path.basename(os.path.normpath(base)).lower())
    short = (session or "").lower()[:8]
    return tail is None or not short or tail.group(1) == short


def server_name() -> str:
    """Zwraca nazwę serwera z nazwy hosta (część przed pierwszą kropką)."""
    return socket.gethostname().split(".")[0]


def platform_directory(*parts: str, host: str | None = None) -> str:
    """Zwraca ścieżkę w układzie katalogów platformy Danaco: `/<host>/<część>/...`, domyślnie dla tego hosta.

    Platforma trzyma konfigurację, programy, pamięć podręczną i katalogi kont w katalogach `danaco-config`, `danaco-programs`,
    `danaco-cache` i `danaco-users` pod katalogiem nazwanym jak host; zmienne `DANACO_CODE_MCP_*_ROOT` nadpisują położenie
    na tym hoście. Parametr `host` wskazuje inny host platformy, na przykład host programów w trybie `remote`."""
    return os.path.join(f"/{(host or server_name()).split('.')[0]}", *parts)


def config_root() -> str:
    """Zwraca korzeń repozytorium konfiguracji: `DANACO_CODE_MCP_CONFIG_ROOT`, a bez niej `/<serwer>/danaco-config`."""
    return config.raw("DANACO_CODE_MCP_CONFIG_ROOT") or platform_directory("danaco-config")


def programs_root() -> str:
    """Funkcja zwraca katalog instalacji programów Danaco z podkatalogami `bin`, `catalog` i `agents`.

    Wartość pochodzi ze zmiennej `DANACO_CODE_MCP_PROGRAMS_ROOT`, a bez niej jest katalogiem `/<serwer>/danaco-programs`."""
    return config.raw("DANACO_CODE_MCP_PROGRAMS_ROOT") or platform_directory("danaco-programs")


def session_id() -> str:
    return config.raw("CLAUDE_CODE_SESSION_ID") or f"proces-{os.getppid()}"


SESSION_LAYOUTS = ("*-{id8}", "*/*-{id8}", "*/*/*-{id8}")
SUBAGENT_LAYOUTS = ("subagents/*-{id8}", "*/subagents/*-{id8}", "*/*/subagents/*-{id8}", "*/*/*/subagents/*-{id8}",
                    "*/*/subagents/*/subagents/*-{id8}")


def session_bases() -> list[str]:
    """Zwraca katalogi `sessions`: obok `CLAUDE_CONFIG_DIR`, w `HOME` oraz `/<serwer>/danaco-users/sessions/<konto>`."""
    config_directory = (config.raw("CLAUDE_CONFIG_DIR") or "").strip()
    home = (config.raw("HOME") or "").strip()
    bases = [os.path.join(os.path.dirname(config_directory.rstrip("/")), "sessions")] if config_directory else []
    bases += [os.path.join(home, "sessions")] if home else []
    account = (config.raw("USER") or "").strip()
    if account:
        bases.append(platform_directory("danaco-users", "sessions", account))
    return list(dict.fromkeys(bases))


def find_session_dirs(id8: str) -> list[str]:
    """Zwraca katalogi sesji `*-<id8>`: sesje główne i podagenci (`subagents/`)."""
    patterns = [layout.format(id8=id8) for layout in SESSION_LAYOUTS + SUBAGENT_LAYOUTS]
    found = (path for base in session_bases() for pattern in patterns for path in glob.glob(os.path.join(base, pattern)))
    return list(dict.fromkeys(path for path in found if os.path.isdir(path)))


def resolve_session_dir() -> str:
    """Zwraca katalog sesji z $DANACO_SESSION albo odtworzony po id8 (CLAUDE_CODE_SESSION_ID)."""
    current = (config.raw("DANACO_SESSION") or "").strip()
    if current and os.path.isdir(current):
        return current
    id8 = (config.raw("CLAUDE_CODE_SESSION_ID") or "").strip()[:8]
    found = find_session_dirs(id8) if id8 else []
    return max(found, key=lambda path: os.stat(path).st_mtime) if found else ""


def ensure_session_env() -> str:
    """Ustawia DANACO_SESSION w środowisku procesu, gdy nieustawiona a odtwarzalna; zwraca wartość albo pusty napis."""
    if (config.raw("DANACO_SESSION") or "").strip():
        return config.raw("DANACO_SESSION") or ""
    resolved = resolve_session_dir()
    if resolved:
        config.put("DANACO_SESSION", resolved)
    return resolved


SESSION_ID_VARIABLE = "DANACO_CODE_CLI_SESSION_ID"
SESSION_ID_PATTERN = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")


def code_cli_session_id() -> str:
    """UUID sesji Code CLI: `DANACO_CODE_CLI_SESSION_ID`, a bez niej `CLAUDE_CODE_SESSION_ID`; pusty napis, gdy żadna nie jest UUID."""
    for name in (SESSION_ID_VARIABLE, "CLAUDE_CODE_SESSION_ID"):
        value = (config.raw(name) or "").strip().lower()
        if SESSION_ID_PATTERN.fullmatch(value):
            return value
    return ""


def ensure_session_directory() -> str:
    """Odtwarza DANACO_SESSION po id8 (także dla podagentów), gdy launcher jej nie przekazał; zwraca ścieżkę albo pusty napis."""
    current = (config.raw("DANACO_SESSION") or "").strip()
    if current:
        return current
    sid = code_cli_session_id()
    if not sid:
        return ""
    matches = find_session_dirs(sid[:8])
    if not matches:
        return ""
    chosen = max(matches, key=os.path.getmtime)
    config.put("DANACO_SESSION", chosen)
    return chosen


def core_enabled() -> bool:
    return str(env_get("DANACO_CODE_MCP_CORE_ENABLED", "1")).strip() != "0"


def is_credential_name(name: str) -> bool:
    """Czy nazwa zmiennej niesie poświadczenie; w rodzinie FAMILY_PREFIXES liczy się tylko cały człon (BUDGET_TOKENS przechodzi)."""
    if name in PASSTHROUGH_NAMES:
        return False
    upper = name.upper()
    if not name.startswith(FAMILY_PREFIXES):
        return any(fragment in upper for fragment in BLOCKED_FRAGMENTS)
    segments = upper.split("_")
    for fragment in BLOCKED_FRAGMENTS:
        parts = fragment.split("_")
        width = len(parts)
        if any(segments[i:i + width] == parts for i in range(len(segments) - width + 1)):
            return True
    return False


def _allowed(name: str, names: frozenset[str], prefixes: tuple[str, ...]) -> bool:
    """Zwraca, czy zmienna `name` przechodzi filtr: nazwa z listy albo z przedrostkiem dozwolonym, bez nazw niosących poświadczenia."""
    if is_credential_name(name):
        return False
    return name in names or name.startswith(prefixes)


def server_environment(source: dict[str, str] | None = None) -> dict[str, str]:
    """Zwraca środowisko procesu serwera: zmienne z listy dozwolonej, bez nazw niosących poświadczenia."""
    env = config.environment() if source is None else source
    return {k: v for k, v in env.items() if k != MARKER and _allowed(k, SERVER_NAMES, SERVER_PREFIXES)}


def command_environment(source: dict[str, str] | None = None, /, **extra: str) -> dict[str, str]:
    """Zwraca środowisko polecenia `run` albo procesu pomocniczego: zestaw systemowy i zmienne `extra`."""
    env = config.environment() if source is None else source
    result = {k: v for k, v in env.items() if _allowed(k, COMMAND_NAMES, COMMAND_PREFIXES)}
    result.update(extra)
    return result


def restart_with_allowed_environment(argv: list[str] | None = None) -> None:
    """Uruchamia program ponownie z samymi zmiennymi dozwolonymi, jeśli środowisko zawiera inne (raz, znacznik MARKER)."""
    ensure_session_env()
    if config.raw(MARKER) == "1":
        return
    clean = server_environment()
    if set(clean) == set(config.environment()):
        return
    clean[MARKER] = "1"
    arguments = argv if argv is not None else [sys.executable, *sys.argv]
    config.replace_process(arguments, clean)

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
