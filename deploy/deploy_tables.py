# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           deploy/deploy_tables.py
# Responsibility:   Tabele wdrożenia konfiguracji serwera MCP `Danaco`: ścieżki, nazwy serwerów i narzędzi, grupy startowe oraz poprawki plików konfiguracji.
# Dependencies:     packages/core/src/danaco_core/mcp_environment.py
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Tabele skryptu `danaco_code_mcp_deploy.py`: ścieżki hosta wyznaczane z układu katalogów platformy (`danaco_core.mcp_environment`), nazwy serwerów zastąpionych, mapy nazw narzędzi, pozycje startowe grup,
poprawki plików konfiguracji (`CONFIG_PATCHES`) i fragmenty opcjonalne (`OPTIONAL_FRAGMENTS`). Moduł nie wykonuje żadnych działań."""
from __future__ import annotations

import re
import sys
from pathlib import Path

REPOSITORY = Path(__file__).resolve().parents[1]
if str(REPOSITORY / "packages" / "core" / "src") not in sys.path:
    sys.path.insert(0, str(REPOSITORY / "packages" / "core" / "src"))

from danaco_core import mcp_environment  # noqa: E402

#: Katalog `agents` w katalogu programów Danaco zawiera instalację serwera, dawne serwery MCP i kopie wdrożenia.
PROGRAMS_ROOT = Path(mcp_environment.programs_root()) / "agents"
LEGACY_DIRECTORY = PROGRAMS_ROOT / "danaco-mcp"
INSTALL_DIRECTORY = PROGRAMS_ROOT / "danaco-code-mcp"           # Dowiązanie wskazuje wydanie produkcyjne projektu.
BACKUP_DIRECTORY = PROGRAMS_ROOT / "danaco-code-mcp-backups"     # Kopie plików sprzed --apply (tar z kontem i grupą plików, ACL i manifest).
ELEMENT = "danaco-code-mcp"
WRAPPER_NAME = "danaco-code-mcp.py"
CONFIG_ROOT = Path(mcp_environment.config_root())
LAUNCHER = CONFIG_ROOT / "danaco-code-cli-config" / "code-cli" / "danaco-code-cli-launcher"
TOOLS_FILES_ROOTS = (CONFIG_ROOT / "danaco-users-config", CONFIG_ROOT / "danaco-code-cli-config" / "templates")
HOOK_ROOTS = (CONFIG_ROOT / "danaco-server-config", CONFIG_ROOT / "danaco-code-cli-config")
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
    "DanacoGit": ("GitStatus", "GitDiff", "GitLog", "GitShow", "GitBranch", "GitCommit", "GitRepository", "GitTest"),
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
#: Natywne narzędzie Bash Code CLI jest wyłączane w profilach, które mają mcp__Danaco__Bash.
NATIVE_BASH_OFF = True
#: Narzędzia wbudowane Code CLI zastąpione odpowiednikami serwera Danaco: wbudowane jest usuwane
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
                        "GitCommit": ("Write", "Edit"), "GitRepository": ("Write", "Edit")}
NEW_TOOLS = {"Bash": ("Monitor", "PowerShell"), "Fetch": ("SearchWeb",), "TaskCreate": ("CronCreate", "CronList", "CronDelete"),
             "Read": ("GitCommit", "GitRepository")}
LEGACY_NAME = re.compile(r"^mcp__(?P<server>danaco-[a-z0-9-]+)__(?P<tool>[a-z0-9_]+)$")


SERVER_CONFIG = CONFIG_ROOT / "danaco-server-config"
CLI_CONFIG = CONFIG_ROOT / "danaco-code-cli-config"
#: Nazwa hosta przed pierwszą kropką wyznacza katalog ustawień zarządzanych klienta i katalogi platformy w manifeście wdrożenia.
HOST = mcp_environment.server_name()
MANAGED_SETTINGS = CLI_CONFIG / "managed" / HOST / "managed-settings.json"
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
    (MANAGED_SETTINGS,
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
     f'nexus\t/{HOST}/danaco-programs/agents/danaco-mcp/danaco-shell-mcp.py\t/{HOST}/danaco-services/danaco-code-cli/bin/danaco-shell-mcp.py\tlink\t/{HOST}/danaco-services/danaco-code-cli/bin/danaco-code-cli-launcher\n',
     f'nexus\t/{HOST}/danaco-programs/agents/danaco-mcp/danaco-shell-mcp.py\t/{HOST}/danaco-services/danaco-code-cli/bin/danaco-shell-mcp.py\tlink\t/{HOST}/danaco-services/danaco-code-cli/bin/danaco-code-cli-launcher\n'
     f'nexus\t/{HOST}/danaco-programs/agents/danaco-mcp/danaco-code-mcp.py\t/{HOST}/danaco-services/danaco-code-cli/bin/danaco-code-mcp.py\tlink\t/{HOST}/danaco-services/danaco-code-cli/bin/danaco-code-cli-launcher\n'),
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
    (MANAGED_SETTINGS, '"matcher": "^Bash$",', '"matcher": "^(Bash|mcp__Danaco__Bash)$",', 3),
    (MANAGED_SETTINGS, 'mcp__Danaco__(Write|Edit|NotebookEdit))$"',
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
    (MANAGED_SETTINGS, 'collect the result with the tool `danaco_agent_result`.',
     'collect the result with the tool `mcp__Danaco__AgentResult`.'),
    (MANAGED_SETTINGS, 'należy odebrać wynik narzędziem `danaco_agent_result`.',
     'należy odebrać wynik narzędziem `mcp__Danaco__AgentResult`.'),
    # Pozycje startowe grup (mcp__Danaco__Danaco…) tylko otwierają grupę: bez przypomnienia o skillu programu.
    (SERVER_CONFIG / "hooks/gate/programs_hook.py", 'mcp__Danaco__(SearchPrograms|Programs\\w+|VmCatalog))$")',
     'mcp__Danaco__(SearchPrograms|Programs\\w+|VmCatalog|Danaco\\w+))$")'),
)


#: Fragmenty, których brak w pliku nie blokuje wdrożenia: Danaco Official świadomie wyłączył hooki z tych wpisów w `managed-settings.json`
#: (zapis wyłączonych wpisów: `disabled-hooks.json` w katalogu build-env projektu Danaco Nurt). Obecne wystąpienia są nadal poprawiane.
OPTIONAL_FRAGMENTS: frozenset[tuple[Path, str]] = frozenset({
    (MANAGED_SETTINGS, '"matcher": "^Bash$",'),
    (MANAGED_SETTINGS,
     '"matcher": "^mcp__.*danaco-programs-mcp__(danaco_programs_describe|danaco_vm_catalog)$"'),
})

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
