# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           packages/core/src/danaco_core/mcp_environment.py
# Responsibility:   Lista dozwolona zmiennych środowiska serwerów MCP, położenie konfiguracji (`config_root`) i resolver `DANACO_SESSION`.
# Dependencies:     none
# Author:           Danaco Official
# Version:          1.0.0, 2026-12-05
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Lista dozwolona zmiennych środowiska serwerów MCP, położenie konfiguracji (`config_root`) i resolver `DANACO_SESSION`.

Ustawienia: `env_get`/`env_int` sprawdzają nazwę podaną (głowa grupy `DANACO_CODE_CLI_…`, zmienna w grupie `DANACO_…`), drugą formę, alias `DANACO_<N>`
oraz przejściowo `DCC_<G>_<P>_<N>` (do usunięcia na etapie zmiennych).
"""
from __future__ import annotations

import glob
import os
import re
import socket
import sys
import tempfile

MARKER = "DANACO_MCP_ENVIRONMENT_FILTERED"

COMMAND_NAMES = frozenset({
    "PATH", "HOME", "USER", "LOGNAME", "LANG", "LANGUAGE", "LC_ALL", "TERM", "TZ", "TMPDIR", "SHELL",
    "XDG_CACHE_HOME", "XDG_RUNTIME_DIR",
})
SERVER_NAMES = COMMAND_NAMES | frozenset({
    "MAX_MCP_OUTPUT_TOKENS",
    "CLAUDE_CODE_SESSION_ID", "CLAUDE_CONFIG_DIR", "CLAUDE_CODE_STOP_HOOK_BLOCK_CAP",
    "PYTHONDONTWRITEBYTECODE", "PYTHONPATH", "PYTHONIOENCODING", "PYTHONUTF8",
})
PASSTHROUGH_NAMES = frozenset({"MAX_MCP_OUTPUT_TOKENS"})  # limit wyniku Code CLI; liczba, nie poświadczenie
SERVER_PREFIXES = ("LC_", "DANACO_", "DCC_")
COMMAND_PREFIXES = ("LC_",)
BLOCKED_FRAGMENTS = ("TOKEN", "SECRET", "PASSWORD", "PASSWD", "CREDENTIAL", "API_KEY", "APIKEY", "PRIVATE_KEY", "AUTH")


FAMILY_PREFIXES = ("DCC_TOOLS_", "DANACO_CODE_CLI_TOOLS_", "DANACO_TOOLS_")

NAME_PREFIXES = ("DANACO_CODE_CLI_", "DANACO_", "DCC_")
LEGACY_PREFIX = "DCC_"


def env_names(name: str) -> list[str]:
    """Nazwy zmiennej w kolejności pierwszeństwa; nazwa bez znanego prefiksu wraca bez zmian."""
    tail = next((name[len(prefix):] for prefix in NAME_PREFIXES if name.startswith(prefix)), None)
    if not tail:
        return [name]
    full, short = f"DANACO_CODE_CLI_{tail}", f"DANACO_{tail}"
    names = [full, short] if name.startswith("DANACO_CODE_CLI_") else [short, full]
    segments = tail.split("_")
    if len(segments) >= 3:
        names.append("DANACO_" + "_".join(segments[2:]))
    names.append(f"{LEGACY_PREFIX}{tail}")
    return list(dict.fromkeys(names))


def env_get(name: str, default: str | None = None) -> str | None:
    """Wartość z pierwszej ustawionej formy nazwy (`env_names`) albo `default`."""
    for candidate in env_names(name):
        value = os.environ.get(candidate)
        if value is not None:
            return value
    return default


def env_int(name: str, default: int) -> int:
    try:
        return int(str(env_get(name, "")).strip() or default)
    except ValueError:
        return default


def temp_dir() -> str:
    return os.environ.get("TMPDIR") or tempfile.gettempdir()


def writable_session_dir() -> str:
    """Katalog `$DANACO_SESSION`, gdy istnieje i konto ma w nim prawo zapisu; pusty napis w przeciwnym razie (zapisy wtedy idą do
    katalogu tymczasowego albo katalogu wyników sesji, a nie przepadają)."""
    base = os.environ.get("DANACO_SESSION", "").strip()
    return base if base and os.path.isdir(base) and os.access(base, os.W_OK | os.X_OK) else ""


def owns_session_dir(session: str) -> bool:
    """Czy `$DANACO_SESSION` może przyjąć kopie plików sesji `session`: katalog zapisywalny, którego nazwa nie kończy się
    identyfikatorem innej sesji (`…-<8 znaków szesnastkowych>`); katalog cudzej sesji nie dostaje kopii plików tej sesji."""
    base = writable_session_dir()
    if not base:
        return False
    tail = re.search(r"([0-9a-f]{8})$", os.path.basename(os.path.normpath(base)).lower())
    short = (session or "").lower()[:8]
    return tail is None or not short or tail.group(1) == short


def server_name() -> str:
    return socket.gethostname().split(".")[0]


def config_root() -> str:
    """Korzeń repozytorium konfiguracji: `DANACO_CONFIG_ROOT`, a bez niej `/<serwer>/danaco-config`."""
    return os.environ.get("DANACO_CONFIG_ROOT") or f"/{server_name()}/danaco-config"


def session_id() -> str:
    return os.environ.get("CLAUDE_CODE_SESSION_ID") or f"proces-{os.getppid()}"


SESSION_LAYOUTS = ("*-{id8}", "*/*-{id8}", "*/*/*-{id8}")
SUBAGENT_LAYOUTS = ("subagents/*-{id8}", "*/subagents/*-{id8}", "*/*/subagents/*-{id8}", "*/*/*/subagents/*-{id8}",
                    "*/*/subagents/*/subagents/*-{id8}")


def session_bases() -> list[str]:
    """Katalogi `sessions`: obok `CLAUDE_CONFIG_DIR`, w `HOME` oraz `/<serwer>/danaco-users/sessions/<konto>`."""
    config = os.environ.get("CLAUDE_CONFIG_DIR", "").strip()
    home = os.environ.get("HOME", "").strip()
    bases = [os.path.join(os.path.dirname(config.rstrip("/")), "sessions")] if config else []
    bases += [os.path.join(home, "sessions")] if home else []
    account = os.environ.get("USER", "").strip()
    if account:
        bases.append(f"/{server_name()}/danaco-users/sessions/{account}")
    return list(dict.fromkeys(bases))


def find_session_dirs(id8: str) -> list[str]:
    """Katalogi sesji `*-<id8>`: sesje główne i podagenci (`subagents/`)."""
    patterns = [layout.format(id8=id8) for layout in SESSION_LAYOUTS + SUBAGENT_LAYOUTS]
    found = (path for base in session_bases() for pattern in patterns for path in glob.glob(os.path.join(base, pattern)))
    return list(dict.fromkeys(path for path in found if os.path.isdir(path)))


def resolve_session_dir() -> str:
    """Katalog sesji z $DANACO_SESSION albo odtworzony po id8 (CLAUDE_CODE_SESSION_ID)."""
    current = os.environ.get("DANACO_SESSION", "").strip()
    if current and os.path.isdir(current):
        return current
    id8 = os.environ.get("CLAUDE_CODE_SESSION_ID", "").strip()[:8]
    found = find_session_dirs(id8) if id8 else []
    return max(found, key=lambda path: os.stat(path).st_mtime) if found else ""


def ensure_session_env() -> str:
    """Ustawia DANACO_SESSION w środowisku procesu, gdy nieustawiona a odtwarzalna; zwraca wartość albo pusty napis."""
    if os.environ.get("DANACO_SESSION", "").strip():
        return os.environ["DANACO_SESSION"]
    resolved = resolve_session_dir()
    if resolved:
        os.environ["DANACO_SESSION"] = resolved
    return resolved


SESSION_ID_VARIABLE = "DANACO_CODE_CLI_SESSION_ID"
SESSION_ID_PATTERN = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")


def code_cli_session_id() -> str:
    """UUID sesji Code CLI: `DANACO_CODE_CLI_SESSION_ID`, a bez niej `CLAUDE_CODE_SESSION_ID`; pusty napis, gdy żadna nie jest UUID."""
    for name in (SESSION_ID_VARIABLE, "CLAUDE_CODE_SESSION_ID"):
        value = os.environ.get(name, "").strip().lower()
        if SESSION_ID_PATTERN.fullmatch(value):
            return value
    return ""


def ensure_session_directory() -> str:
    """Odtwarza DANACO_SESSION po id8 (także dla podagentów), gdy launcher jej nie przekazał; zwraca ścieżkę albo pusty napis."""
    current = os.environ.get("DANACO_SESSION", "").strip()
    if current:
        return current
    sid = code_cli_session_id()
    if not sid:
        return ""
    matches = find_session_dirs(sid[:8])
    if not matches:
        return ""
    chosen = max(matches, key=os.path.getmtime)
    os.environ["DANACO_SESSION"] = chosen
    return chosen


def core_enabled() -> bool:
    return str(env_get("DANACO_CODE_CLI_TOOLS_CORE_ENABLED", "1")).strip() != "0"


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
    if is_credential_name(name):
        return False
    return name in names or name.startswith(prefixes)


def server_environment(source: dict[str, str] | None = None) -> dict[str, str]:
    """Środowisko procesu serwera: zmienne z listy dozwolonej, bez nazw niosących poświadczenia."""
    env = os.environ if source is None else source
    return {k: v for k, v in env.items() if k != MARKER and _allowed(k, SERVER_NAMES, SERVER_PREFIXES)}


def command_environment(source: dict[str, str] | None = None, /, **extra: str) -> dict[str, str]:
    """Środowisko polecenia `run` albo procesu pomocniczego: zestaw systemowy i zmienne `extra`."""
    env = os.environ if source is None else source
    result = {k: v for k, v in env.items() if _allowed(k, COMMAND_NAMES, COMMAND_PREFIXES)}
    result.update(extra)
    return result


def restart_with_allowed_environment(argv: list[str] | None = None) -> None:
    """Uruchamia program ponownie z samymi zmiennymi dozwolonymi, jeśli środowisko zawiera inne (raz, znacznik MARKER)."""
    ensure_session_env()
    if os.environ.get(MARKER) == "1":
        return
    clean = server_environment()
    if set(clean) == set(os.environ):
        return
    clean[MARKER] = "1"
    arguments = argv if argv is not None else [sys.executable, *sys.argv]
    os.execve(arguments[0], arguments, clean)

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
