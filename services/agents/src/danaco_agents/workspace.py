# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/agents/src/danaco_agents/workspace.py
# Responsibility:   Resolves the working environment of a background agent: team roles, profile of the agent, write scope, git worktree, team budget, locks of the ordering session and the description of the state directory.
# Dependencies:     services/agents/src/danaco_agents/policy.py, services/agents/src/danaco_agents/storage.py
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Otoczenie pracy agenta w tle: role zespołu (`roles.json`), profil Danaco Code CLI agenta, zakres zapisu i jego rozłączność, drzewo robocze git,
budżet zespołu, tryby `/agent-…` sesji zlecającej i opis katalogu stanu agentów."""
from __future__ import annotations

import json
import os
import re
import subprocess
import tempfile

from danaco_agents import policy, settings, storage
from danaco_core import config

#: Słownik przypisuje parametrowi agenta flagę wiersza poleceń Danaco Code CLI (roles.json może ją zmienić w `runner_flags`).
RUNNER_FLAGS = {"effort": "--effort", "max_turns": "--max-turns", "budget_usd": "--max-budget-usd"}
SESSION_MARKERS = "/run/danaco-sessions"
DIRECTORY_DESCRIPTION = """# agenci-w-tle: stan agentów w tle uruchamianych narzędziem AgentStart

## Cel
Stan agentów w tle konta: katalog sesji zlecającej, w nim numer agenta z plikami stanu, przebiegu i skrzynki wiadomości oraz dziennik uruchomień.
Tworzy go program Agents serwera MCP Danaco (pakiet `danaco_agents`); tokenów kont modelu tu nie ma.

## Kto korzysta
Program Agents serwera MCP Danaco, proces w tle agenta (`danaco-agents runner`), hook trybów pracy (`/team-agents-list`, `/team-agents-preview`, `/team-agents-write`).

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | program Agents | tak |
| `dziennik.jsonl` | dziennik uruchomień: czas, sesja, numer, typ, konto systemowe, konto modelu, wznowienie, pid (bez tokenów) | proces w tle | tak |
| `profil-cli/` | wspólny katalog konfiguracji Code CLI agentów (transkrypty sesji do `--resume`) | proces w tle | tak |
| `<sesja>/<nr>/` | `agent.json` (stan), `przebieg.jsonl` (strumień), `skrzynka/` (wiadomości), `prosby/` (prośby agenta do agenta głównego), `runner.log`, `stderr.log`, znaczniki `zatrzymaj` i `powiadomiono` | program Agents, proces w tle, agent (`prosby/`) | nie |
| `<sesja>/.czuwanie`, `<sesja>/.ostatnie-wybudzenie` | blokada czuwania sesji (hook Stop z `asyncRewake`) i czas ostatniego wybudzenia | hook trybów pracy | nie |

## Sprzątanie
Katalogi `<sesja>/` starsze niż 14 dni usuwa się przez `rm` (kosz); dziennik i `profil-cli/` zostają.
"""


def roles_config() -> dict:
    """Zwraca `roles.json`; zły albo brakujący plik oznacza brak ról (wywołania bez `role` działają jak dotąd)."""
    data: dict = storage.read_dict(storage.ROLES_FILE) or {}
    if not isinstance(data.get("roles"), dict):
        data = {"roles": {}}
    data.setdefault("team", {})
    data.setdefault("runner_flags", dict(RUNNER_FLAGS))
    return data


def role_id(role: str, roles: dict | None = None) -> str:
    """Zwraca identyfikator roli (`executor`) z identyfikatora albo polskiej nazwy (`wykonawca`); pusty tekst bez roli."""
    role = str(role or "").strip().lower()
    if not role:
        return ""
    roles = roles if roles is not None else roles_config()["roles"]
    for key, entry in roles.items():
        if role in (key, str(entry.get("label") or "").lower()):
            return key
    names = ", ".join(f"{key} ({entry.get('label')})" for key, entry in roles.items())
    raise storage.AgentError(f"Nieznana rola {role!r}; dostępne: {names or 'brak (roles.json)'}.")


def full_model(agents_config: dict, model: str) -> str:
    """Zwraca identyfikator modelu z listy `agents.json` dla nazwy krótkiej (`opus-5-5`); nieznana nazwa wraca bez zmian."""
    model = str(model or "").strip()
    if not model or model in agents_config["modele"]:
        return model
    return next((candidate for candidate in agents_config["modele"] if candidate.endswith("-" + model)), model)


def main_session_dir(session: str) -> str:
    """Zwraca katalog sesji zlecającej (`$DANACO_SESSION`), a bez niego katalog znaleziony przez hook limitów po identyfikatorze sesji."""
    explicit = (config.raw("DANACO_SESSION") or "").strip()
    if explicit and os.path.isdir(explicit) and os.path.basename(explicit.rstrip("/")).endswith(str(session)[:8]):
        return explicit
    try:
        return str(storage.hook_module("limits").session_dir(session))
    except Exception:  # noqa: BLE001 - bez modułu hooka zostaje katalog stanu agentów
        return ""


def team_dir(session: str) -> str:
    """Zwraca katalog pracy zespołu `$DANACO_SESSION/work/team`, a bez katalogu sesji katalog `team` w stanie agentów sesji."""
    subdirectory = str(roles_config()["team"].get("work_dir") or "work/team")
    main = main_session_dir(session)
    return os.path.join(main, subdirectory) if main else os.path.join(storage.session_dir(session), "team")


def temp_dir() -> str:
    """Zwraca katalog tymczasowy konta ($TMPDIR, katalog tymczasowy konta serwera albo systemu) na drzewa robocze agentów."""
    for candidate in (config.raw("TMPDIR") or "", os.path.join(storage.server_dir(), "danaco-cache", "accounts", storage.system_account(), "tmp")):
        if candidate and os.path.isdir(candidate) and os.access(candidate, os.W_OK):
            return candidate
    return tempfile.gettempdir()


def normalize_scope(scope: object, cwd: str) -> list[str]:
    """Zwraca `write_scope` jako listę ścieżek bezwzględnych po `realpath`; napis dzieli się po dwukropku, przecinku albo nowym wierszu."""
    if scope in (None, "", []):
        return []
    if isinstance(scope, str):
        scope = re.split(r"[\n,:]", scope)
    if not isinstance(scope, (list, tuple)):
        raise storage.AgentError("write_scope: oczekiwano listy ścieżek.")
    result: list[str] = []
    for item in scope:
        text = os.path.expanduser(str(item or "").strip())
        if not text:
            continue
        path = os.path.realpath(text if os.path.isabs(text) else os.path.join(cwd or os.getcwd(), text))
        if path.count("/") < 2:
            raise storage.AgentError(f"write_scope: ścieżka {path!r} jest zbyt ogólna (podaj katalog projektu albo jego część).")
        if path not in result:
            result.append(path)
    if len(result) > policy.MAX_SCOPE_DIRS:
        raise storage.AgentError(f"write_scope: najwyżej {policy.MAX_SCOPE_DIRS} ścieżek.")
    return result


def overlap(first: str, second: str) -> bool:
    """Zwraca, czy dwie ścieżki nakładają się: są równe albo jedna jest przodkiem drugiej."""
    first, second = first.rstrip("/"), second.rstrip("/")
    return first == second or first.startswith(second + "/") or second.startswith(first + "/")


def scope_collision(scope: list[str], agents: list[dict]) -> str | None:
    """Zwraca opis kolizji `write_scope` z zakresem agenta pracującego w tej samej sesji albo None."""
    for agent in agents:
        if agent.get("stan") not in storage.WORKING_STATES:
            continue
        for theirs in [*(agent.get("write_scope_logical") or []), *(agent.get("write_scope") or [])]:
            for mine in scope:
                if overlap(mine, theirs):
                    return f"{mine} nakłada się na {theirs} agenta #{agent['nr']} ({agent.get('rola_nazwa') or agent.get('typ')})"
    return None


def git(arguments: list[str], cwd: str) -> str:
    """Wykonuje polecenie git w katalogu `cwd` bez pytań terminala i zwraca wyjście; błąd git zgłasza AgentError."""
    environment = {name: value for name in ("PATH", "HOME", "USER", "LANG") if (value := config.raw(name)) is not None}
    completed = subprocess.run(["git", *arguments], cwd=cwd, capture_output=True, text=True, timeout=60, check=False,
                               env={**environment, "GIT_TERMINAL_PROMPT": "0", "LC_ALL": "C"})
    if completed.returncode != 0:
        raise storage.AgentError(f"git {' '.join(arguments[:3])}: {storage.truncate(completed.stderr or completed.stdout, 300)}")
    return completed.stdout.strip()


def worktree_root(repository: str) -> str:
    """Zwraca katalog drzew roboczych agentów: `repository/worktree` projektu, gdy klon leży w `repository/main` (standard projektu 2.2); w pozostałych przypadkach `$TMPDIR`."""
    try:
        clone = os.path.dirname(git(["rev-parse", "--path-format=absolute", "--git-common-dir"], repository))
    except storage.AgentError:
        return temp_dir()
    container = os.path.dirname(clone)
    if os.path.basename(clone) == "main" and os.path.basename(container) == "repository":
        return os.path.join(container, "worktree")
    return temp_dir()


def create_worktree(workdir: str, session: str, number: int, name: str, prefix: str = "zespol", base_commit: str = "") -> dict:
    """Tworzy drzewo robocze agenta w `repository/worktree` projektu (albo w $TMPDIR poza projektem) na nowej gałęzi `<prefix>/<sesja8>-<nr>-<rola>` od `base_commit` (domyślnie HEAD)."""
    try:
        repository = git(["rev-parse", "--show-toplevel"], workdir or os.getcwd())
    except (storage.AgentError, OSError) as error:
        raise storage.AgentError(f"worktree wymaga repozytorium git w katalogu roboczym ({workdir}): {error}") from None
    base = git(["rev-parse", base_commit or "HEAD"], repository)
    short = re.sub(r"[^A-Za-z0-9]", "", str(session))[:8] or "sesja"
    branch = f"{prefix}/{short}-{int(number):03d}-{name}"
    path = os.path.join(worktree_root(repository), f"zespol-{short}", f"{int(number):03d}-{name}")
    os.makedirs(os.path.dirname(path), mode=0o700, exist_ok=True)
    git(["worktree", "add", "-q", "-b", branch, path, base], repository)
    return {"path": path, "branch": branch, "base": base, "repo": repository}


def team_budget(session: str) -> float:
    """Zwraca budżet łączny zespołu sesji: z `zespol.json` (polecenie `/zespol`), z pliku konta albo z `limits.json` (domyślnie 30 USD)."""
    main = main_session_dir(session)
    data = (storage.read_dict(os.path.join(main, "zespol.json")) if main else None) or {}
    limits = storage.read_dict(os.path.join(os.path.dirname(storage.ROLES_FILE), "limits.json")) or {}
    team = limits.get("team")
    team = team if isinstance(team, dict) else {}
    try:
        return float(data.get("budget_usd") or policy.team_budget_limit() or team.get("usd") or 30)
    except (TypeError, ValueError):
        return 30.0


def set_flag(command: list[str], flag: str, value: str) -> list[str]:
    """Zwraca wiersz polecenia Danaco Code CLI z flagą `flag value`; wartość flagi już obecnej w profilu zostaje zastąpiona."""
    if not flag:
        return command
    if flag in command[1:]:
        index = command.index(flag, 1)
        if index + 1 < len(command):
            command[index + 1] = value
            return command
    return [*command, flag, value]


def session_profile() -> str | None:
    """Zwraca profil ze znacznika zakresu `danaco-agent-*` procesu (plik roota) albo None bez zakresu i bez ważnego znacznika."""
    try:
        with open("/proc/self/cgroup", encoding="utf-8") as stream:
            scope = next((found.group(1) for line in stream
                          if (found := re.search(r"/(danaco-agent-[A-Za-z0-9_.-]+)\.scope$", line.strip()))), None)
        if not scope:
            return None
        path = os.path.join(SESSION_MARKERS, scope)
        info = os.lstat(path)
        if info.st_uid != 0 or not os.path.isfile(path) or os.path.islink(path):
            return None
        with open(path, encoding="utf-8") as stream:
            return json.load(stream).get("miejsce")
    except (OSError, ValueError):
        return None


def profile_for(agents_config: dict, kind: str) -> str:
    """Zwraca profil Danaco Code CLI agenta rodzaju `kind` dla konta procesu; wyłączone uruchamianie albo orkiestracja to odmowa."""
    if not agents_config.get("uruchamianie_wlaczone"):
        raise storage.AgentError(f"Uruchamianie agentów w tle jest wyłączone w konfiguracji konta ({settings.name('LAUNCH_ENABLED')}=1 w pliku konta).")
    if kind == "orkiestrator" and not agents_config.get("orkiestracja_wlaczona"):
        raise storage.AgentError(f"Orkiestracja jest wyłączona w konfiguracji konta ({settings.name('ORCHESTRATION_ENABLED')}=1 w pliku konta).")
    account = storage.system_account()
    if account not in agents_config["konta"]:
        raise storage.AgentError(f"Konto {account} nie ma profili agentów w tle (obsługiwane: {', '.join(agents_config['konta'])}).")
    if kind not in agents_config["miejsca"]:
        raise storage.AgentError(f"Nieznany typ agenta {kind!r}; dostępne: {', '.join(sorted(agents_config['miejsca']))}.")
    suffix = agents_config.get("przyrostki_wg_miejsca", {}).get(session_profile() or "")
    return agents_config["miejsca"][kind].format(konto=suffix or agents_config.get("przyrostki_miejsc", {}).get(account, account))


def session_model_account() -> str | None:
    """Zwraca konto modelu sesji zlecającej z jawnej zmiennej launchera `DANACO_MODEL_ACCOUNT` (zwykle brak: konto wybiera brama API)."""
    return (config.raw("DANACO_MODEL_ACCOUNT") or "").strip() or None


def agent_locks(session: str) -> tuple[str, str]:
    """Zwraca parę (blokady domyślne agenta, źródło): tryby `/agent-…` sesji zlecającej, a bez czytelnego stanu standard serwera."""
    state_module = storage.hook_module("state")
    if not config.raw("CLAUDE_PLUGIN_DATA") and not config.raw("DANACO_WORK_STATE"):
        cli_config = config.raw("CLAUDE_CONFIG_DIR") or os.path.join(os.path.expanduser("~"), ".claude")
        config.put("CLAUDE_PLUGIN_DATA", os.path.join(cli_config, "plugins", "data", "danaco-praca-danaco"))
    try:
        state = state_module.agent_state(state_module.Store().load(state_module.safe_session(session)))
        return ",".join(key for key, value in state["blokady"].items() if value), "tryby /agent-… sesji zlecającej"
    except Exception as error:  # noqa: BLE001 - stan nieczytelny: standard serwera, nie zatrzymanie pracy
        return ",".join(state_module.startup_locks()), f"standard serwera (stan sesji nieczytelny: {error.__class__.__name__})"


def ordering_state_dir() -> str:
    """Zwraca katalog stanu trybów sesji zlecającej; hook w procesie agenta czyta z niego tryby `/agent-…` od najbliższego kroku."""
    try:
        return str(storage.hook_module("state").state_dir())
    except Exception:  # noqa: BLE001 - bez katalogu agent zostaje przy migawce trybów ze startu
        return ""


def ensure_directory_description() -> None:
    """Zapisuje opis katalogu stanu agentów (`README.md`), gdy go jeszcze nie ma."""
    path = os.path.join(storage.base_dir(), "README.md")
    if not os.path.exists(path):
        with open(path, "w", encoding="utf-8") as stream:
            stream.write(DIRECTORY_DESCRIPTION)

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
