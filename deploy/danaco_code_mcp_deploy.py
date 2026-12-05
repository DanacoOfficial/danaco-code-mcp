#!/usr/bin/env python3
# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           deploy/danaco_code_mcp_deploy.py
# Responsibility:   Wdrożenie serwera MCP `Danaco` w miejsce serwerów `danaco-*-mcp` (także `danaco-agents-mcp`.
# Dependencies:     none
# Author:           Danaco Official
# Version:          1.0.0, 2026-12-05
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Wdrożenie serwera MCP `Danaco` w miejsce serwerów `danaco-*-mcp` (także `danaco-agents-mcp`: narzędzia Agent*).

Tryb domyślny `--check` niczego nie zapisuje: wypisuje plan zmian (instalacja, wpis launchera, `servers.tsv`, pliki `tools.json`
profili z nazwami `mcp__Danaco__…` i pozycjami startowymi grup, dopasowania hooków do nowych nazw) i kończy się kodem 1, gdy cokolwiek wymaga zmiany. `--apply` wykonuje zmiany i wymaga
konta root w sesji uwierzytelnionej przez Danaco Official (katalogi `/danaco-nexus/danaco-programs` i `/danaco-nexus/danaco-config`
należą do roota i chroni je guard konfiguracji). Po `--apply` należy wykonać `danaco-code-cli-admin render`; nowe sesje dostają
serwer `Danaco`, trwające sesje zostają przy dotychczasowych serwerach do ponownego uruchomienia.
"""
from __future__ import annotations

import argparse
import contextlib
import difflib
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

REPOSITORY = Path(__file__).resolve().parents[1]
PROGRAMS_ROOT = Path("/danaco-nexus/danaco-programs/agents")
LEGACY_DIRECTORY = PROGRAMS_ROOT / "danaco-mcp"
INSTALL_DIRECTORY = PROGRAMS_ROOT / "danaco-code-mcp"           # Dowiązanie wskazuje bieżące wydanie.
RELEASES_DIRECTORY = PROGRAMS_ROOT / "danaco-code-mcp-releases"  # Wydania wersjonowane; działające sesje zostają przy swoim.
BACKUP_DIRECTORY = PROGRAMS_ROOT / "danaco-code-mcp-backups"     # Kopie plików sprzed --apply (tar z kontem i grupą plików, ACL i manifest).
RELEASES_KEPT = 5
#: Wydanie młodsze niż 7 dni nie jest usuwane (sesje trwają dłużej niż dzień, a ich zadania w tle uruchamiają pliki swojego wydania).
RELEASE_MIN_AGE_S = 7 * 86400
#: Interpreter serwera (`PYTHON` launchera `danaco-code-cli-launcher`): kompiluje pliki `.pyc` przy instalacji, więc serwer nie zapisuje
#: ich w katalogu wydania przy starcie.
SERVER_PYTHON = "/usr/bin/python3"
#: Wykaz zawiera rozszerzone ACL, które wdrożenie usuwa z wydania (zasada „programy tylko do odczytu”, kontrola `danaco-write-check`).
ACL_ATTRIBUTES = ("system.posix_acl_access", "system.posix_acl_default")
WRAPPER_NAME = "danaco-code-mcp.py"
CONFIG_ROOT = Path("/danaco-nexus/danaco-config")
LAUNCHER = CONFIG_ROOT / "danaco-code-cli-config" / "code-cli" / "danaco-code-cli-launcher"
TOOLS_FILES_ROOTS = (CONFIG_ROOT / "danaco-users-config", CONFIG_ROOT / "danaco-code-cli-config" / "templates")
HOOK_ROOTS = (CONFIG_ROOT / "danaco-server-config", CONFIG_ROOT / "danaco-code-cli-config")
#: Ścieżki repozytorium kopiowane do wydania (układ wydania jest układem repozytorium; usługa zdalna `services/remote` nie jest instalowana).
INSTALLED_PARTS = ("packages/core", "services/shell", "services/files", "services/web", "services/tasks", "services/session",
                   "services/programs", "services/vm", "services/cron", "services/lsp", "services/git", "services/agents", "services/server", "services/verify")
#: Stała wskazuje plik uruchamiający serwer, względem korzenia wydania i repozytorium.
ENTRYPOINT = "services/server/src/mcp_server.py"
PREVIOUS_LINK_FILE = "install-link.txt"  # W kopii wdrożenia: cel dowiązania instalacji sprzed --apply (wycofanie przywraca dowiązanie).
REPLACED_SERVERS = ("danaco-programs-mcp", "danaco-files-mcp", "danaco-shell-mcp", "danaco-web-mcp", "danaco-tasks-mcp",
                    "danaco-vm-windows", "danaco-vm-android", "danaco-vm-linux", "danaco-vm-design-studio", "danaco-agents-mcp")
KEPT_SERVERS: tuple[str, ...] = ()
AGENTS_SERVER = "danaco-agents-mcp"
#: Narzędzia serwera `danaco-agents-mcp` przeniesione do serwera Danaco; pozostałe nazwy tego serwera zostają bez zmian.
AGENT_NAMES = {"danaco_agent_start": "AgentStart", "danaco_agent_result": "AgentResult", "danaco_agent_send": "AgentSend",
               "danaco_agent_stop": "AgentStop", "danaco_agent_list": "AgentList"}
#: Pozycje startowe serwera Danaco (grupy narzędzi i maszyny) i ich członkowie; nazwa z `*` na końcu to przedrostek. Profil dostaje
#: pozycję, gdy ma co najmniej jednego członka; wywołanie pozycji otwiera grupę (`notifications/tools/list_changed`).
GROUP_ENTRIES = {
    "DanacoShell": ("Bash", "PowerShell", "Jobs", "Monitor"),
    "DanacoFiles": ("Read", "Write", "Edit", "SearchFile", "SearchContent", "Stat", "NotebookEdit"),
    "DanacoGit": ("GitStatus", "GitDiff", "GitLog", "GitShow", "GitBranch", "GitCommit", "GitRepositoryCreate"),
    "DanacoLsp": ("Lsp", "SearchCode"),
    "DanacoWeb": ("Fetch", "SearchWeb"),
    "DanacoTasks": ("TaskCreate", "TaskGet", "TaskList", "TaskUpdate"),
    "DanacoSession": ("Report", "Status"),
    "DanacoCron": ("CronCreate", "CronList", "CronDelete"),
    "DanacoAgents": ("AgentStart", "AgentResult", "AgentSend", "AgentStop", "AgentList"),
    # Kategorie programów: pozycja Danaco<Kategoria> przekazuje wywołanie do narzędzia Programs<Kategoria>.
    "Danaco3d": ("Programs3d",), "DanacoAi": ("ProgramsAi",), "DanacoAudio": ("ProgramsAudio",), "DanacoCode": ("ProgramsCode",),
    "DanacoData": ("ProgramsData",), "DanacoDevops": ("ProgramsDevops",), "DanacoDiagnostics": ("ProgramsDiagnostics",),
    "DanacoDocuments": ("ProgramsDocuments",), "DanacoGraphics": ("ProgramsGraphics",), "DanacoImages": ("ProgramsImages",),
    "DanacoMobile": ("ProgramsMobile",), "DanacoOwn": ("ProgramsOwn",), "DanacoSecurity": ("ProgramsSecurity",),
    "DanacoTests": ("ProgramsTests",), "DanacoVideo": ("ProgramsVideo",), "DanacoWebsites": ("ProgramsWeb",),
    "DanacoVmWindows": ("VmWindows*", "VmCatalog"),
    "DanacoVmAndroid": ("VmAndroid*", "VmCatalog"),
    "DanacoVmLinux": ("VmLinux*", "VmCatalog"),
    "DanacoVmDesignStudio": ("VmDesignStudio*", "VmCatalog"),
}
#: Zmienna serwera Danaco: wartość 0 daje pełną, płaską listę narzędzi razem z pozycjami grup (kontrola nazw wdrożenia).
GROUPS_VARIABLE = "DANACO_CODE_MCP_CORE_GROUPS"
NEW_PREFIX = "mcp__Danaco__"
#: Natywne narzędzie Bash Code CLI jest wyłączane w profilach, które mają mcp__Danaco__Bash (decyzja wdrożenia 2026-11-08).
NATIVE_BASH_OFF = True
#: Narzędzia wbudowane Code CLI zastąpione odpowiednikami serwera Danaco (decyzja Danaco Official 2026-11-10): wbudowane jest usuwane
#: z listy `builtin` profilu, który ma odpowiednik w liście `mcp`. Ścieżki chronione obejmuje guard serwera Danaco.
DUPLICATE_BUILTINS = {
    "Read": "Read", "Edit": "Edit", "Write": "Write", "Glob": "SearchFile", "Grep": "SearchContent", "PowerShell": "PowerShell",
    "NotebookEdit": "NotebookEdit", "Monitor": "Monitor", "WebFetch": "Fetch", "WebSearch": "SearchWeb",
    "TaskCreate": "TaskCreate", "TaskGet": "TaskGet", "TaskList": "TaskList", "TaskUpdate": "TaskUpdate",
    "CronCreate": "CronCreate", "CronList": "CronList", "CronDelete": "CronDelete",
}
FIXED_NAMES = {
    "danaco_read": "Read", "danaco_write": "Write", "danaco_edit": "Edit", "danaco_notebook_edit": "NotebookEdit", "danaco_stat": "Stat",
    "danaco_glob": "SearchFile", "danaco_grep": "SearchContent", "danaco_shell": "Bash", "danaco_shell_job": "Jobs",
    "danaco_web_fetch": "Fetch", "danaco_task_create": "TaskCreate", "danaco_task_get": "TaskGet", "danaco_task_list": "TaskList",
    "danaco_task_update": "TaskUpdate", "danaco_report": "Report", "danaco_status": "Status", "danaco_programs_search": "SearchPrograms",
    "danaco_programs_catalog": "ProgramsCatalog", "danaco_programs_describe": "ProgramsDescribe", "danaco_programs_run": "ProgramsRun",
    "danaco_vm_catalog": "VmCatalog",
}
CATEGORY_NAMES = {"danaco": "Own"}
POOL_NAMES = {"danaco-vm-windows": "Windows", "danaco-vm-android": "Android", "danaco-vm-linux": "Linux",
              "danaco-vm-design-studio": "DesignStudio"}
#: Wykaz zawiera narzędzia nowe, które wdrożenie dopisuje do profili, które mają dotychczasowy odpowiednik (klucz). Lsp, SearchCode oraz GitStatus, GitDiff,
#: GitLog, GitShow i GitBranch nie są dopisywane: ich pracę przejmuje Nurt (grupy poleceń code i git).
#: Narzędzia zapisujące albo wykonujące polecenia wdrożenie dopisuje tylko profilom z równoważnym uprawnieniem (Bash albo Write/Edit).
PRIVILEGED_NEW_TOOLS = {"PowerShell": ("Bash",), "CronCreate": ("Bash",), "CronDelete": ("Bash",), "CronList": ("Bash",),
                        "GitCommit": ("Write", "Edit"), "GitRepositoryCreate": ("Write", "Edit")}
NEW_TOOLS = {"Bash": ("Monitor", "PowerShell"), "Fetch": ("SearchWeb",), "TaskCreate": ("CronCreate", "CronList", "CronDelete"),
             "Read": ("GitCommit", "GitRepositoryCreate")}
LEGACY_NAME = re.compile(r"^mcp__(?P<server>danaco-[a-z0-9-]+)__(?P<tool>[a-z0-9_]+)$")


def build_part(word: str) -> str:
    return word if word[:1].isdigit() else word[:1].upper() + word[1:]


def new_name(legacy: str) -> str | None:
    """Pełna nazwa po wdrożeniu albo None (serwer albo narzędzie pozostaje bez zmian)."""
    match = LEGACY_NAME.match(legacy)
    if not match or match["server"] in KEPT_SERVERS or match["server"] not in REPLACED_SERVERS:
        return None
    server, tool = match["server"], match["tool"]
    if server == AGENTS_SERVER:
        return NEW_PREFIX + AGENT_NAMES[tool] if tool in AGENT_NAMES else None
    if server in POOL_NAMES:
        return NEW_PREFIX + "Vm" + POOL_NAMES[server] + build_part(tool)
    if tool in FIXED_NAMES:
        return NEW_PREFIX + FIXED_NAMES[tool]
    if tool.startswith("danaco_programs_"):
        category = tool.removeprefix("danaco_programs_")
        return NEW_PREFIX + "Programs" + CATEGORY_NAMES.get(category, build_part(category))
    raise ValueError(f"Brak reguły nazwy dla {legacy}")


def server_environment() -> dict[str, str]:
    """Zwraca środowisko procesu serwera użytego do kontroli nazw: środowisko skryptu wdrożenia z wyłączonymi grupami (jedyny odczyt środowiska w skrypcie)."""
    return {**os.environ, GROUPS_VARIABLE: "0"}


def served_names() -> set[str]:
    """Nazwy `tools/list` serwera Danaco z tego repozytorium (bez programów wyłączonych); `DANACO_CODE_MCP_CORE_GROUPS=0` daje pełną
    listę narzędzi razem z pozycjami grup."""
    request = "\n".join(json.dumps(item) for item in ({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}},
                                                    {"jsonrpc": "2.0", "id": 2, "method": "tools/list"})) + "\n"
    completed = subprocess.run([sys.executable, str(REPOSITORY / ENTRYPOINT)], input=request, capture_output=True,
                               text=True, timeout=120, check=False, env=server_environment())
    for line in completed.stdout.splitlines():
        try:
            message = json.loads(line)
        except ValueError:
            continue  # Wiersz spoza protokołu (komunikat programu) nie przerywa wdrożenia.
        if isinstance(message, dict) and message.get("id") == 2:
            return {NEW_PREFIX + tool["name"] for tool in message["result"]["tools"]}
    raise RuntimeError("Serwer Danaco nie zwrócił tools/list: " + completed.stderr[-500:])


def subcategory_entries() -> dict[str, tuple[str, ...]]:
    """Zwraca pozycje podkategorii katalogu (`programs/danaco_programs/subcategories.json`) przypisane do narzędzia kategorii nadrzędnej."""
    try:
        data = json.loads((REPOSITORY / "services" / "programs" / "src" / "danaco_programs" / "subcategories.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    tools = {"3d": "Programs3d", "danaco": "ProgramsOwn"}
    return {item["tool"]: (tools.get(key, "Programs" + build_part(key)),) for key, items in data.items() for item in items}


def group_entries(names: list[str], served: set[str]) -> list[str]:
    """Pozycje startowe `mcp__Danaco__Danaco…` grup, z których profil ma co najmniej jednego członka (tylko pozycje wystawiane)."""
    short = {name.removeprefix(NEW_PREFIX) for name in names if isinstance(name, str) and name.startswith(NEW_PREFIX)}
    found: list[str] = []
    for entry, members in {**GROUP_ENTRIES, **subcategory_entries()}.items():
        if NEW_PREFIX + entry not in served:
            continue
        if any(name.startswith(member[:-1]) if member.endswith("*") else name == member for member in members for name in short):
            found.append(NEW_PREFIX + entry)
    return found


def rewrite_tools_file(path: Path, served: set[str], missing: list[str]) -> tuple[str, str]:
    """(dotychczasowa treść, nowa treść) pliku tools.json: nazwy serwerów zastąpionych na mcp__Danaco__…, nowe narzędzia i pozycje
    startowe grup dopisane; nazwy bez odpowiednika w `tools/list` serwera Danaco trafiają do `missing`."""
    original = path.read_text(encoding="utf-8")
    data = json.loads(original)
    names = data.get("mcp")
    if not isinstance(names, list):
        return original, original
    result: list[str] = []
    for name in names:
        target = new_name(name) if isinstance(name, str) else None
        if target is None:
            result.append(name)
            continue
        if target not in served:
            missing.append(f"{path}: {name} → {target}")
        result.append(target)
    for base, extra in NEW_TOOLS.items():
        if NEW_PREFIX + base not in result:
            continue
        for item in extra:
            required = PRIVILEGED_NEW_TOOLS.get(item)
            if required and not any(NEW_PREFIX + name in result for name in required):
                continue
            if NEW_PREFIX + item in served and NEW_PREFIX + item not in result:
                result.append(NEW_PREFIX + item)
    result += group_entries(result, served)
    data["mcp"] = list(dict.fromkeys(result))
    builtin = data.get("builtin")
    if NATIVE_BASH_OFF and isinstance(builtin, list) and NEW_PREFIX + "Bash" in data["mcp"] and "Bash" in builtin:
        data["builtin"] = [name for name in builtin if name != "Bash"]  # Powłokę daje Bash serwera Danaco.
    builtin = data.get("builtin")
    if isinstance(builtin, list):  # Narzędzie wbudowane z odpowiednikiem w profilu: odpowiednik serwera Danaco zastępuje je.
        data["builtin"] = [name for name in builtin if NEW_PREFIX + DUPLICATE_BUILTINS.get(name, "\0") not in data["mcp"]]
    return original, json.dumps(data, ensure_ascii=False, indent=2) + "\n"


def tools_files() -> list[Path]:
    found: list[Path] = []
    for root in TOOLS_FILES_ROOTS:
        found += sorted(root.rglob("tools.json")) if root.is_dir() else []
    return found


def servers_tsv_text() -> tuple[str, str]:
    path = LEGACY_DIRECTORY / "servers.tsv"
    original = path.read_text(encoding="utf-8")
    lines = [line for line in original.splitlines() if line.startswith("#") or line.split("\t")[0] not in REPLACED_SERVERS]
    if not any(line.startswith("Danaco\t") for line in lines):
        lines.append(f"Danaco\t{WRAPPER_NAME}")
    return original, "\n".join(lines) + "\n"


def launcher_text() -> tuple[str, str]:
    original = LAUNCHER.read_text(encoding="utf-8")
    if f'"{WRAPPER_NAME}"' in original:
        return original, original
    anchor = '    "danaco-shell-mcp.py": (PYTHON, "danaco-shell-mcp.py"),\n'
    if anchor not in original:
        raise ValueError("Launcher: brak wpisu danaco-shell-mcp.py w MCP_PROGRAMS (zmieniony układ pliku).")
    return original, original.replace(anchor, anchor + f'    "{WRAPPER_NAME}": (PYTHON, "{WRAPPER_NAME}"),\n')


def hook_references() -> list[str]:
    """Wiersze hooków i reguł z nazwami serwerów zastąpionych (dopasowania wymagają dopisania nazw mcp__Danaco__…)."""
    pattern = re.compile("|".join(re.escape(name) for name in REPLACED_SERVERS) + r"|danaco_programs_run|danaco_shell|danaco_agent_")
    rows: list[str] = []
    for root in HOOK_ROOTS:
        for path in sorted(root.rglob("*")):
            if path.suffix not in (".py", ".sh", ".json", ".tsv") or "tests" in path.parts or ".git" in path.parts or path.name == "tools.json":
                continue
            try:
                for number, line in enumerate(path.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
                    if pattern.search(line):
                        rows.append(f"{path}:{number}: {line.strip()[:160]}")
            except OSError:
                continue
    return rows


def unified(path: Path, before: str, after: str) -> str:
    return "".join(difflib.unified_diff(before.splitlines(True), after.splitlines(True), str(path), str(path), n=1))


def wrapper_text() -> str:
    return ('#!/usr/bin/env python3\n# Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official\n'
            '"""Serwer MCP Danaco (monorepo danaco-code-mcp) uruchamiany przez launcher z katalogu serwerów MCP."""\n'
            f'import runpy\n\nrunpy.run_path("{INSTALL_DIRECTORY / ENTRYPOINT}", run_name="__main__")\n')


def plan(served: set[str], missing: list[str]) -> list[tuple[str, Path, str, str]]:
    changes: list[tuple[str, Path, str, str]] = []
    wrapper = LEGACY_DIRECTORY / WRAPPER_NAME
    before = wrapper.read_text(encoding="utf-8") if wrapper.exists() else ""
    if before != wrapper_text():
        changes.append(("wrapper", wrapper, before, wrapper_text()))
    before, after = servers_tsv_text()
    if before != after:
        changes.append(("servers.tsv", LEGACY_DIRECTORY / "servers.tsv", before, after))
    launcher = launcher_text()
    for path in tools_files():
        before, after = rewrite_tools_file(path, served, missing)
        if before != after:
            changes.append(("tools.json", path, before, after))
    patched = {path: (before, after) for path, before, after in config_patches(missing, {LAUNCHER: launcher})}
    before, after = patched.pop(LAUNCHER, launcher)  # Wpis MCP_PROGRAMS i poprawki launchera trafiają do jednego zapisu.
    if before != after:
        changes.append(("launcher", LAUNCHER, before, after))
    for path, (before, after) in patched.items():
        changes.append(("config", path, before, after))
    return changes


SERVER_CONFIG = CONFIG_ROOT / "danaco-server-config"
CLI_CONFIG = CONFIG_ROOT / "danaco-code-cli-config"
#: Dopisanie nazw `mcp__Danaco__…` w konfiguracji rozpoznającej narzędzia po nazwie (hooki, walidator, przydział, manifest, ACL);
#: każda pozycja: plik, fragment dotychczasowy, fragment nowy. Fragment już zmieniony jest pomijany (wdrożenie powtarzalne).
CONFIG_PATCHES: tuple[tuple, ...] = (
    (SERVER_CONFIG / "hooks/hooks-registry.json",
     '"matcher": "^mcp__.*danaco-programs-mcp__(danaco_programs_describe|danaco_vm_catalog)$"',
     '"matcher": "^(mcp__.*danaco-programs-mcp__(danaco_programs_describe|danaco_vm_catalog)|mcp__Danaco__(ProgramsDescribe|VmCatalog))$"'),
    (SERVER_CONFIG / "hooks/hooks-registry.json",
     '"mcp__*danaco-programs-mcp__danaco_vm_catalog"]',
     '"mcp__*danaco-programs-mcp__danaco_vm_catalog", "mcp__Danaco__Bash", "mcp__Danaco__PowerShell", "mcp__Danaco__ProgramsRun", '
     '"mcp__Danaco__Write", "mcp__Danaco__Edit", "mcp__Danaco__NotebookEdit", "mcp__Danaco__ProgramsDescribe", "mcp__Danaco__VmCatalog"]'),
    (CLI_CONFIG / "managed/danaco-nexus/managed-settings.json",
     '"matcher": "^mcp__.*danaco-programs-mcp__(danaco_programs_describe|danaco_vm_catalog)$"',
     '"matcher": "^(mcp__.*danaco-programs-mcp__(danaco_programs_describe|danaco_vm_catalog)|mcp__Danaco__(ProgramsDescribe|VmCatalog))$"'),
    (SERVER_CONFIG / "hooks/gate/programs_hook.py", 'MCP_PREFIX = "mcp__danaco-"\n', 'MCP_PREFIX = ("mcp__danaco-", "mcp__Danaco__")\n'),
    (SERVER_CONFIG / "hooks/gate/programs_hook.py",
     'MCP_WITHOUT_REMINDER = re.compile(r"^mcp__danaco-[\\w-]+__(danaco_programs_\\w+|danaco_vm_catalog)$")',
     'MCP_WITHOUT_REMINDER = re.compile(r"^(mcp__danaco-[\\w-]+__(danaco_programs_\\w+|danaco_vm_catalog)|mcp__Danaco__(SearchPrograms|Programs\\w+|VmCatalog))$")'),
    (SERVER_CONFIG / "hooks/gate/programs_hook.py", '.endswith(("__danaco_vm_catalog", "__vm"))',
     '.endswith(("__danaco_vm_catalog", "__vm", "__VmCatalog"))'),
    (SERVER_CONFIG / "hooks/gate/required_review.py", 'STUDIO_START_TOOL = re.compile(r"^mcp__danaco-vm-design-studio__start$")',
     'STUDIO_START_TOOL = re.compile(r"^(mcp__danaco-vm-design-studio__start|mcp__Danaco__VmDesignStudioStart)$")'),
    (SERVER_CONFIG / "hooks/gate/required_review.py", 'COMMAND_TOOLS = re.compile(r"^(Bash|Monitor|mcp__.*danaco_programs_run)$")',
     'COMMAND_TOOLS = re.compile(r"^(Bash|Monitor|mcp__.*danaco_programs_run|mcp__Danaco__(Bash|PowerShell|ProgramsRun))$")'),
    (SERVER_CONFIG / "hooks/gate/required_studio.py", 'COMMAND_TOOLS = re.compile(r"^(Bash|mcp__.*danaco_programs_run)$")',
     'COMMAND_TOOLS = re.compile(r"^(Bash|mcp__.*danaco_programs_run|mcp__Danaco__(Bash|PowerShell|ProgramsRun))$")'),
    (SERVER_CONFIG / "hooks/gate/required_studio.py", 'STUDIO_GET_TOOL = re.compile(r"^mcp__danaco-vm-design-studio__get$")',
     'STUDIO_GET_TOOL = re.compile(r"^(mcp__danaco-vm-design-studio__get|mcp__Danaco__VmDesignStudioGet)$")'),
    (SERVER_CONFIG / "hooks/quality/post_write.py",
     'READ_TOOLS = re.compile(r"^(Read|Glob|Grep|mcp__danaco-files-mcp__danaco_(read|glob|grep|stat))$")',
     'READ_TOOLS = re.compile(r"^(Read|Glob|Grep|mcp__danaco-files-mcp__danaco_(read|glob|grep|stat)|mcp__Danaco__(Read|SearchFile|SearchContent|Stat))$")'),
    (SERVER_CONFIG / "hooks/quality/post_write.py",
     'WRITE_TOOLS = re.compile(r"^(Write|Edit|MultiEdit|NotebookEdit|mcp__danaco-files-mcp__danaco_(write|edit))$")',
     'WRITE_TOOLS = re.compile(r"^(Write|Edit|MultiEdit|NotebookEdit|mcp__danaco-files-mcp__danaco_(write|edit)|mcp__Danaco__(Write|Edit|NotebookEdit))$")'),
    (SERVER_CONFIG / "hooks/work-mode/scripts/event_handler.py", 'MCP_STARTING = {"danaco_programs_run", "danaco_vm_catalog", "run", "vm"}',
     'MCP_STARTING = {"danaco_programs_run", "danaco_vm_catalog", "run", "vm", "ProgramsRun", "VmCatalog"}'),
    (SERVER_CONFIG / "hooks/work-mode/scripts/event_handler.py", 'MCP_RESULTS_LOCAL = {"danaco_programs_run", "run"}',
     'MCP_RESULTS_LOCAL = {"danaco_programs_run", "run", "ProgramsRun"}'),
    (SERVER_CONFIG / "hooks/work-mode/scripts/event_handler.py",
     'MCP_CHANGE_FILE = re.compile(r"(?i)(^|_)(write|edit|create|save|upload|delete|remove|unlink|move|rename|mkdir|trash|append|"\n                              r"patch|copy|rm|rmdir)(_|$)")',
     'MCP_CHANGE_FILE = re.compile(r"(?i)((^|_)(write|edit|create|save|upload|delete|remove|unlink|move|rename|mkdir|trash|append|"\n                              r"patch|copy|rm|rmdir)(_|$)|^notebookedit$)")'),
    (SERVER_CONFIG / "hooks/work-mode/scripts/event_handler.py",
     'r"patch|copy|rm|rmdir)(_|$)|^notebookedit$)")',
     'r"patch|copy|rm|rmdir)(_|$)|^notebookedit$|^vm\\w+(upload|install)$|^git(commit|branch)$)")'),
    (SERVER_CONFIG / "hooks/work-mode/scripts/account_variables.py",
     'SERVERS_MCP = ("danaco-programs-mcp", "danaco-agents-mcp", "lex", "lex-baza-prawa")',
     'SERVERS_MCP = ("danaco-programs-mcp", "danaco-agents-mcp", "Danaco", "lex", "lex-baza-prawa")'),
    (CLI_CONFIG / "code-cli/minimal_session.py", 'ASSIGNMENT_SERVERS = ("danaco-programs-mcp",)',
     'ASSIGNMENT_SERVERS = ("danaco-programs-mcp", "Danaco")'),
    (CLI_CONFIG / "code-cli/config-validator/validate_config.py",
     'MAIN_OWN_TOOLS = {\n    "danaco-files-mcp": ("danaco_read", "danaco_glob", "danaco_grep", "danaco_stat", "danaco_write", "danaco_edit",\n'
     '                         "danaco_notebook_edit"),\n    "danaco-shell-mcp": ("danaco_shell", "danaco_shell_job"),\n'
     '    "danaco-web-mcp": ("danaco_web_fetch",),\n    "danaco-tasks-mcp": ("danaco_task_create", "danaco_task_get", "danaco_task_list", '
     '"danaco_task_update", "danaco_report",\n                         "danaco_status"),\n}',
     'MAIN_OWN_TOOLS = {\n    "Danaco": ("Read", "SearchFile", "SearchContent", "Stat", "Write", "Edit", "NotebookEdit", "Bash", "Jobs", "Fetch",\n'
     '               "TaskCreate", "TaskGet", "TaskList", "TaskUpdate", "Report", "Status"),\n}'),
    (SERVER_CONFIG / "deploy/manifest.tsv",
     'nexus\t/danaco-nexus/danaco-programs/agents/danaco-mcp/danaco-shell-mcp.py\t/danaco-nexus/danaco-services/danaco-code-cli/bin/danaco-shell-mcp.py\tlink\t/danaco-nexus/danaco-services/danaco-code-cli/bin/danaco-code-cli-launcher\n',
     'nexus\t/danaco-nexus/danaco-programs/agents/danaco-mcp/danaco-shell-mcp.py\t/danaco-nexus/danaco-services/danaco-code-cli/bin/danaco-shell-mcp.py\tlink\t/danaco-nexus/danaco-services/danaco-code-cli/bin/danaco-code-cli-launcher\n'
     'nexus\t/danaco-nexus/danaco-programs/agents/danaco-mcp/danaco-code-mcp.py\t/danaco-nexus/danaco-services/danaco-code-cli/bin/danaco-code-mcp.py\tlink\t/danaco-nexus/danaco-services/danaco-code-cli/bin/danaco-code-cli-launcher\n'),
    (CONFIG_ROOT / "danaco-users-config/danaco-diagnostic-agent/settings.json", '"serverName": "danaco-programs-mcp"',
     '"serverName": "Danaco"'),
    # Natywne Bash wyłączone w profilach z mcp__Danaco__Bash: hooki porównujące nazwę z "Bash" obejmują też Bash serwera Danaco.
    (SERVER_CONFIG / "hooks/quality/single_test.py", 'zdarzenie.get("tool_name") == "Bash":',
     'zdarzenie.get("tool_name") in ("Bash", "mcp__Danaco__Bash"):'),
    (SERVER_CONFIG / "hooks/quality/post_write.py", '    if narzedzie == "Bash":', '    if narzedzie in ("Bash", "mcp__Danaco__Bash"):'),
    (SERVER_CONFIG / "hooks/quality/post_write.py", '    if zdarzenie.get("tool_name") == "Bash":',
     '    if zdarzenie.get("tool_name") in ("Bash", "mcp__Danaco__Bash"):'),
    (SERVER_CONFIG / "hooks/quality/post_write.py", '(zdarzenie.get("tool_name") == "Bash" or',
     '(zdarzenie.get("tool_name") in ("Bash", "mcp__Danaco__Bash") or'),
    (CLI_CONFIG / "managed/danaco-nexus/managed-settings.json", '"matcher": "^Bash$",', '"matcher": "^(Bash|mcp__Danaco__Bash)$",', 3),
    (CLI_CONFIG / "managed/danaco-nexus/managed-settings.json", 'mcp__Danaco__(Write|Edit|NotebookEdit))$"',
     'mcp__Danaco__(Write|Edit|NotebookEdit|Bash))$"'),
    (SERVER_CONFIG / "hooks/hooks-registry.json", '"matcher": "^Bash$",', '"matcher": "^(Bash|mcp__Danaco__Bash)$",', 3),
    (SERVER_CONFIG / "hooks/hooks-registry.json", 'mcp__Danaco__(Write|Edit|NotebookEdit))$"',
     'mcp__Danaco__(Write|Edit|NotebookEdit|Bash))$"'),
    (CLI_CONFIG / "code-cli/config-validator/validate_config.py",
     'MAIN_TOOLS_ENABLED = {"Agent", "Workflow", "AskUserQuestion", "Bash", "PowerShell",',
     'MAIN_TOOLS_ENABLED = {"Agent", "Workflow", "AskUserQuestion", "PowerShell",'),
    (SERVER_CONFIG / "deploy/config-read-acl/acl-policy.sh", '  "F|$MCP_ROOT/danaco-programs-mcp.py|@agents"\n',
     '  "F|$MCP_ROOT/danaco-programs-mcp.py|@agents"\n  "F|$MCP_ROOT/danaco-code-mcp.py|@agents"\n'),
    # Agenci w tle w serwerze Danaco (AgentStart, AgentResult, AgentSend, AgentStop, AgentList): dawne nazwy danaco_agent_* zostają
    # rozpoznawane (trwające sesje), nowe dopisane obok. Pliki legacy danaco-agents-mcp.py i background_agents.py zostają.
    (SERVER_CONFIG / "hooks/work-mode/scripts/rules.py",
     '"mcp__danaco-agents-mcp__agent_run", "mcp__danaco-agents-mcp__agent_message"}',
     '"mcp__danaco-agents-mcp__agent_run", "mcp__danaco-agents-mcp__agent_message",\n'
     '                        "mcp__Danaco__AgentStart", "mcp__Danaco__AgentSend"}'),
    (SERVER_CONFIG / "hooks/work-mode/scripts/rules.py",
     'koncowka in ("danaco_agent_start", "danaco_agent_send", "agent_run", "agent_message"):',
     'koncowka in ("danaco_agent_start", "danaco_agent_send", "agent_run", "agent_message", "AgentStart", "AgentSend"):'),
    (SERVER_CONFIG / "hooks/work-mode/scripts/rules.py",
     'tool.split("__")[-1] in ("danaco_agent_result", "agent_result"):',
     'tool.split("__")[-1] in ("danaco_agent_result", "agent_result", "AgentResult"):'),
    (SERVER_CONFIG / "hooks/work-mode/scripts/event_handler.py",
     'MCP_TEXT_FOR_AGENT = {"danaco_agent_start", "danaco_agent_send", "agent_run", "agent_message"}',
     'MCP_TEXT_FOR_AGENT = {"danaco_agent_start", "danaco_agent_send", "agent_run", "agent_message", "AgentStart", "AgentSend"}'),
    (SERVER_CONFIG / "hooks/work-mode/scripts/wait_limits.py", '    if tool.split("__")[-1] == "danaco_agent_result":',
     '    if tool.split("__")[-1] in ("danaco_agent_result", "AgentResult"):'),
    (SERVER_CONFIG / "hooks/work-mode/scripts/account_variables.py",
     'TOOLS_AGENTS_IN_BACKGROUND = ("danaco_agent_start", "danaco_agent_result", "danaco_agent_send", "danaco_agent_stop")',
     'TOOLS_AGENTS_IN_BACKGROUND = ("danaco_agent_start", "danaco_agent_result", "danaco_agent_send", "danaco_agent_stop",\n'
     '                              "AgentStart", "AgentResult", "AgentSend", "AgentStop")'),
    (LAUNCHER, 'EXCHANGE_TOOLS = r"^mcp__danaco-agents-mcp__danaco_agent_(?P<action>start|send|stop|result)$"',
     'EXCHANGE_TOOLS = r"^mcp__(danaco-agents-mcp__danaco_agent_|Danaco__Agent)(?P<action>start|send|stop|result|Start|Send|Stop|Result)$"'),
    (LAUNCHER, '                action = match.group("action") if match else None',
     '                action = match.group("action").lower() if match else None'),
    (CLI_CONFIG / "managed/danaco-nexus/managed-settings.json", 'collect the result with the tool `danaco_agent_result`.',
     'collect the result with the tool `mcp__Danaco__AgentResult`.'),
    (CLI_CONFIG / "managed/danaco-nexus/managed-settings.json", 'należy odebrać wynik narzędziem `danaco_agent_result`.',
     'należy odebrać wynik narzędziem `mcp__Danaco__AgentResult`.'),
    # Pozycje startowe grup (mcp__Danaco__Danaco…) tylko otwierają grupę: bez przypomnienia o skillu programu.
    (SERVER_CONFIG / "hooks/gate/programs_hook.py", 'mcp__Danaco__(SearchPrograms|Programs\\w+|VmCatalog))$")',
     'mcp__Danaco__(SearchPrograms|Programs\\w+|VmCatalog|Danaco\\w+))$")'),
)


#: Fragmenty, których brak w pliku nie blokuje wdrożenia: Danaco Official świadomie wyłączył hooki z tych wpisów w `managed-settings.json`
#: (zapis wyłączonych wpisów: `disabled-hooks.json` w katalogu build-env projektu Danaco Nurt). Obecne wystąpienia są nadal poprawiane.
OPTIONAL_FRAGMENTS: frozenset[tuple[Path, str]] = frozenset({
    (CLI_CONFIG / "managed/danaco-nexus/managed-settings.json", '"matcher": "^Bash$",'),
    (CLI_CONFIG / "managed/danaco-nexus/managed-settings.json",
     '"matcher": "^mcp__.*danaco-programs-mcp__(danaco_programs_describe|danaco_vm_catalog)$"'),
})


def config_patches(missing: list[str], base: dict[Path, tuple[str, str]] | None = None) -> list[tuple[Path, str, str]]:
    """(plik, treść, treść po poprawkach) dla `CONFIG_PATCHES`; `base` podaje treść już zmienioną innym krokiem planu (launcher).
    Brak fragmentu trafia do `missing`, chyba że plik przebudowano i ma już wszystkie nazwy dopisywane przez poprawkę."""
    contents: dict[Path, tuple[str, str]] = dict(base or {})
    for index, patch in enumerate(CONFIG_PATCHES):
        path, old, new = patch[:3]
        expected = patch[3] if len(patch) > 3 else 1
        before, after = contents.get(path) or ((text := path.read_text(encoding="utf-8")), text)
        superseded = any(later[0] == path and later[1] in new and later[2] in after for later in CONFIG_PATCHES[index + 1:])  # Kolejna poprawka w łańcuchu jest już zastosowana.
        if new in after or superseded:
            contents[path] = (before, after)
            continue
        if (path, old) in OPTIONAL_FRAGMENTS:
            contents[path] = (before, after.replace(old, new))  # Brak wystąpień jest dopuszczalny, każde obecne jest poprawiane.
            continue
        if after.count(old) != expected:
            added = set(re.findall(r"[A-Za-z_][\w-]*", new)) - set(re.findall(r"[A-Za-z_][\w-]*", old))
            if (NEW_PREFIX in after or '"Danaco"' in after) and all(word in after for word in added):
                contents[path] = (before, after)  # Plik jest przebudowany w repozytorium konfiguracji, a nazwy Danaco już w nim występują.
                continue
            missing.append(f"{path}: fragment do poprawki → {old[:80]!r} (wystąpień: {after.count(old)})")
            contents[path] = (before, after)
            continue
        contents[path] = (before, after.replace(old, new))
    return [(path, before, after) for path, (before, after) in contents.items() if before != after or path in (base or {})]


def release_name() -> str:
    import datetime
    revision = subprocess.run(["git", "-C", str(REPOSITORY), "rev-parse", "--short", "HEAD"], capture_output=True, text=True,
                              check=False).stdout.strip() or "local"
    return datetime.datetime.now().strftime("%Y%m%d-%H%M%S") + "-" + revision


def installed_differs() -> bool:
    """Czy zainstalowane wydanie różni się od repozytorium (pliki programów bez testów i pamięci podręcznej)."""
    import filecmp

    def differs(left: Path, right: Path) -> bool:
        if not right.is_dir():
            return True
        compare = filecmp.dircmp(left, right, ignore=["tests", "__pycache__"])
        if compare.left_only or compare.right_only or compare.diff_files or compare.funny_files:
            return True
        return any(differs(left / name, right / name) for name in compare.common_dirs)

    return any(differs(REPOSITORY / part, INSTALL_DIRECTORY / part) for part in INSTALLED_PARTS)


def install() -> Path:
    """Nowe wydanie w katalogu wersjonowanym i atomowa podmiana dowiązania `danaco-code-mcp`; procesy działających sesji mają ścieżki
    rozwiązane (realpath) i zostają przy swoim wydaniu; najstarsze wydania ponad `RELEASES_KEPT` są usuwane."""
    RELEASES_DIRECTORY.mkdir(mode=0o755, exist_ok=True)
    release = RELEASES_DIRECTORY / release_name()
    staging = release.with_name(release.name + ".new")
    shutil.rmtree(staging, ignore_errors=True)
    for part in INSTALLED_PARTS:
        shutil.copytree(REPOSITORY / part, staging / part, ignore=shutil.ignore_patterns("tests", "__pycache__", "*.pyc"))
    subprocess.run([SERVER_PYTHON, "-m", "compileall", "-q", "-j", "0", "-s", str(staging), "-p", str(release), str(staging)],
                   capture_output=True, check=False)
    seal_release(staging)
    check_server_starts(staging)
    staging.rename(release)
    if INSTALL_DIRECTORY.is_dir() and not INSTALL_DIRECTORY.is_symlink():
        INSTALL_DIRECTORY.rename(RELEASES_DIRECTORY / (release_name() + "-legacy"))  # Dawna instalacja nie ma numeru wersji.
    link = INSTALL_DIRECTORY.with_name(INSTALL_DIRECTORY.name + ".link-new")
    with contextlib.suppress(FileNotFoundError):
        link.unlink()
    link.symlink_to(release)
    os.replace(link, INSTALL_DIRECTORY)
    releases = sorted((item for item in RELEASES_DIRECTORY.iterdir() if item.is_dir() and not item.name.endswith(".new")),
                      key=lambda item: item.stat().st_mtime, reverse=True)
    in_use = releases_in_use()
    for old in releases[RELEASES_KEPT:]:
        if old.resolve() == release.resolve() or old.name in in_use:
            continue  # Wydanie działającej sesji zostaje: jej zadania w tle uruchamiają pliki tego wydania.
        if time.time() - old.stat().st_mtime < RELEASE_MIN_AGE_S:
            continue
        shutil.rmtree(old, ignore_errors=True)
    return release


def check_server_starts(staging: Path) -> None:
    """Uruchamia punkt wejścia serwera z kopii wydania przed podmianą dowiązania: brak modułu albo błąd importu przerywa wdrożenie
    i usuwa kopię, więc nowe sesje i agenci nigdy nie dostają serwera, który nie startuje. Wejście standardowe jest zamknięte,
    więc poprawny serwer kończy pracę zaraz po starcie bez śladu błędu."""
    result = subprocess.run([SERVER_PYTHON, "-B", str(staging / ENTRYPOINT)], stdin=subprocess.DEVNULL, capture_output=True,
                            timeout=60, cwd="/", check=False)
    if b"Traceback" in result.stderr or b"Error" in result.stderr:
        shutil.rmtree(staging, ignore_errors=True)
        raise SystemExit("Serwer z kopii wydania nie startuje, wdrożenie przerwane:\n" + result.stderr.decode("utf-8", "replace")[-1500:])


def seal_release(release: Path) -> None:
    """Prawa wydania według zasady „programy tylko do odczytu”: bez rozszerzonych ACL i setgid, katalogi i pliki wykonywalne 0755,
    pozostałe pliki 0644; pod kontem root właścicielem jest root:root. Kopia `copytree` przenosi z repozytorium prawa 2775 i 664
    oraz ACL grupy projektów, które dają kontom zapis w zainstalowanym serwerze."""
    for path in [release, *release.rglob("*")]:
        if path.is_symlink():
            continue
        for attribute in ACL_ATTRIBUTES:
            with contextlib.suppress(OSError):
                os.removexattr(path, attribute)
        executable = path.is_dir() or path.stat().st_mode & 0o100  # Bit właściciela: bity grupy przy ACL to maska, nie prawo.
        os.chmod(path, 0o755 if executable else 0o644)
        if os.geteuid() == 0:
            os.chown(path, 0, 0)


def releases_in_use() -> set[str]:
    """Zwraca nazwy wydań używanych przez działające procesy serwera Danaco (katalog roboczy, otwarte pliki, zmienna PWD procesu)."""
    found: set[str] = set()
    prefix = str(RELEASES_DIRECTORY) + "/"
    for proc in Path("/proc").iterdir():
        if not proc.name.isdigit():
            continue
        paths: list[str] = []
        for link in (proc / "cwd", proc / "exe"):
            with contextlib.suppress(OSError):
                paths.append(os.readlink(link))
        with contextlib.suppress(OSError):
            paths += [os.readlink(item) for item in (proc / "fd").iterdir()]
        with contextlib.suppress(OSError):
            paths += (proc / "environ").read_bytes().decode("utf-8", "replace").split("\0")
        with contextlib.suppress(OSError):
            paths += (proc / "cmdline").read_bytes().decode("utf-8", "replace").split("\0")
        for path in paths:
            index = path.find(prefix)
            if index >= 0:
                found.add(path[index + len(prefix):].split("/")[0])
    return found


def backup(paths: list[Path]) -> Path:
    """Kopia plików przed zapisem: tar z kontem i grupą plików oraz xattr (ACL) oraz manifest ścieżek; zwraca katalog kopii."""
    import tarfile
    BACKUP_DIRECTORY.mkdir(mode=0o700, exist_ok=True)
    target = BACKUP_DIRECTORY / release_name()
    target.mkdir(mode=0o700)
    existing = [path for path in paths if path.exists()]
    with tarfile.open(target / "files.tar", "w") as archive:
        for path in existing:
            archive.add(str(path), recursive=False)
    acl = subprocess.run(["getfacl", "-p", "--absolute-names", *map(str, existing)], capture_output=True, text=True, check=False,
                         stdin=subprocess.DEVNULL).stdout if existing else ""
    (target / "acl.txt").write_text(acl, encoding="utf-8")
    (target / "manifest.txt").write_text("\n".join(f"{'existing' if p.exists() else 'new'}\t{p}" for p in paths) + "\n", encoding="utf-8")
    if INSTALL_DIRECTORY.is_symlink():
        (target / PREVIOUS_LINK_FILE).write_text(os.readlink(INSTALL_DIRECTORY) + "\n", encoding="utf-8")
    return target


def rollback(name: str) -> int:
    """Przywraca pliki z kopii `name` (konto, grupa i prawa z tar, ACL z getfacl); nowe pliki z manifestu są usuwane."""
    import tarfile
    source = BACKUP_DIRECTORY / name
    if not (source / "files.tar").is_file():
        print(f"Brak kopii {source}.", file=sys.stderr)
        return 2
    with tarfile.open(source / "files.tar") as archive:
        archive.extractall("/", filter="fully_trusted")  # Kopię własną wdrożenia zapisał root.
    subprocess.run(["setfacl", "--restore", str(source / "acl.txt")], check=False)
    for row in (source / "manifest.txt").read_text(encoding="utf-8").splitlines():
        state, _, path = row.partition("\t")
        if state == "new" and path:
            with contextlib.suppress(FileNotFoundError):
                os.unlink(path)
    previous = source / PREVIOUS_LINK_FILE
    if previous.is_file():
        restore_install_link(Path(previous.read_text(encoding="utf-8").strip()))
    print(f"Przywrócono pliki z {source}. Następny krok: danaco-code-cli-admin render.")
    return 0


def restore_install_link(target: Path) -> None:
    """Atomowo przywraca dowiązanie instalacji do wydania sprzed `--apply`; brak wydania w katalogu wydań pozostawia dowiązanie bez zmian."""
    if not target.is_dir():
        print(f"Wydanie {target} nie istnieje; dowiązanie instalacji bez zmian.", file=sys.stderr)
        return
    link = INSTALL_DIRECTORY.with_name(INSTALL_DIRECTORY.name + ".link-new")
    with contextlib.suppress(FileNotFoundError):
        link.unlink()
    link.symlink_to(target)
    os.replace(link, INSTALL_DIRECTORY)


def write_preserving(path: Path, text: str) -> None:
    """Zapis atomowy z zachowaniem konta i grupy pliku, trybu i ACL (xattr) pliku; nowy plik dostaje prawa 0644."""
    temporary = path.with_name(path.name + ".danaco-new")
    temporary.write_text(text, encoding="utf-8")
    if path.exists():
        state = path.stat()
        shutil.copystat(path, temporary)
        os.chown(temporary, state.st_uid, state.st_gid)
        os.utime(temporary, None)
    else:
        os.chmod(temporary, 0o644)
    os.replace(temporary, path)


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true", help="plan zmian bez zapisu (tryb domyślny)")
    parser.add_argument("--apply", action="store_true", help="wykonuje zmiany (root, sesja uwierzytelniona przez Danaco Official)")
    parser.add_argument("--diff", action="store_true", help="w trybie --check wypisuje pełne różnice plików")
    parser.add_argument("--rollback", metavar="KOPIA", help="przywraca pliki z kopii w katalogu danaco-code-mcp-backups")
    options = parser.parse_args(argv)
    if options.rollback:
        return rollback(options.rollback) if os.geteuid() == 0 else 2
    served = served_names()
    missing: list[str] = []
    changes = plan(served, missing)
    stale = installed_differs()
    print(f"Serwer Danaco: {len(served)} narzędzi; zmian plików: {len(changes)}; instalacja: {INSTALL_DIRECTORY} "
          f"({'różni się od repozytorium' if stale else 'zgodna z repozytorium'})")
    if missing:
        print(f"Nazwy bez odpowiednika w serwerze Danaco (wdrożenie zablokowane): {len(set(m.split(' → ')[1] for m in missing))}")
        for row in sorted({m.split(': ', 1)[1] for m in missing}):
            print("  " + row)
    for kind, path, before, after in changes:
        print(f"- {kind}: {path}")
        if options.diff:
            print(unified(path, before, after))
    references = hook_references()
    print(f"Odwołania hooków i reguł do nazw zastąpionych (do przeglądu i dopisania nazw {NEW_PREFIX}…): {len(references)}")
    for row in references:
        print("  " + row)
    if options.check or not options.apply:
        return 1 if changes or missing or stale else 0
    if missing:
        print("--apply odrzucone: profile używają nazw, których serwer Danaco nie wystawia.", file=sys.stderr)
        return 2
    if os.geteuid() != 0:
        print("--apply wymaga konta root (sudo) w sesji uwierzytelnionej przez Danaco Official.", file=sys.stderr)
        return 2
    saved = backup([path for _kind, path, _before, _after in changes]) if changes or stale else None
    release = install() if stale or changes else None
    for _kind, path, _before, after in changes:
        write_preserving(path, after)
    print(f"Zastosowano. Wydanie: {release or 'bez zmian'}; kopia plików: {saved or 'brak zmian'} "
          f"(wycofanie: --rollback {saved.name if saved else '-'}). Następny krok: danaco-code-cli-admin render, potem nowa sesja.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
