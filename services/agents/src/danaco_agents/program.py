# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/agents/src/danaco_agents/program.py
# Responsibility:   Program Agents serwera MCP Danaco.
# Dependencies:     none
# Author:           Danaco Official
# Version:          1.0.0, 2026-12-05
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Program Agents serwera MCP Danaco: narzędzia `AgentStart`, `AgentResult`, `AgentSend`, `AgentStop`, `AgentList`.

Logika agentów zostaje w dotychczasowym serwerze `LEGACY_FILE` (ładowanym z pliku, bez kopiowania kodu); program zmienia nazwy
narzędzi, przenosi odnośniki, błędy argumentów i powiadomienia do rdzenia `danaco_core` oraz rejestruje zasoby agentów.
Brak pliku albo błąd importu: ostrzeżenie na stderr i program bez narzędzi.
"""
from __future__ import annotations

import importlib.util
import os
import re
import sys
import threading
from collections.abc import Callable
from typing import Any

from danaco_core import mcp_core as core
from danaco_core import mcp_guard, mcp_notify, mcp_resources, registry

LEGACY_FILE = "/danaco-nexus/danaco-programs/agents/danaco-mcp/danaco-agents-mcp.py"
LEGACY_MODULE = "danaco_agents_legacy"
VERSION = "1.0.0"
#: Słownik przypisuje kluczowi dotychczasowej tabeli `TOOL_NAMES` nazwę narzędzia po zbudowaniu.
NEW_NAMES = {"start": "AgentStart", "result": "AgentResult", "send": "AgentSend", "stop": "AgentStop", "list": "AgentList"}
OLD_NAMES = {key: f"danaco_agent_{key}" for key in NEW_NAMES}
OLD_SERVER_PREFIX = "mcp__danaco-agents-mcp__"
NEW_SERVER_PREFIX = "mcp__Danaco__"
#: Słownik wymienia narzędzia spoza programu wskazywane w dawnych opisach.
DESCRIPTION_NAMES = {"danaco_read": "Read", "danaco_shell": "Bash"}
_NAME_PATTERN = re.compile(r"(?:" + re.escape(OLD_SERVER_PREFIX) + r")?danaco_agent_(start|result|send|stop|list)\b")
_DESCRIPTION_PATTERN = re.compile(r"\b(" + "|".join(DESCRIPTION_NAMES) + r")\b")

_STATE: dict[str, Any] = {"legacy": None, "error": "", "tools": None}
_LOCK = threading.Lock()


def rename(text: str) -> str:
    """Zamienia dawne nazwy narzędzi agentów w tekście na nowe (pełna nazwa MCP i nazwa krótka)."""
    if not isinstance(text, str) or "danaco_agent_" not in text:
        return text

    def replace(match: re.Match[str]) -> str:
        new = NEW_NAMES[match.group(1)]
        return NEW_SERVER_PREFIX + new if match.group(0).startswith(OLD_SERVER_PREFIX) else new

    return _NAME_PATTERN.sub(replace, text)


def rename_description(text: str) -> str:
    return _DESCRIPTION_PATTERN.sub(lambda match: DESCRIPTION_NAMES[match.group(1)], rename(text))


def _rename_value(value: Any) -> Any:
    if isinstance(value, str):
        return rename(value)
    if isinstance(value, dict):
        return {key: _rename_value(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_rename_value(item) for item in value]
    return value


def load_legacy(path: str = LEGACY_FILE) -> Any:
    """Moduł dotychczasowego serwera; wpisy `sys.path` dodane przy imporcie trafiają na koniec listy."""
    if not os.path.isfile(path):
        raise FileNotFoundError(path)
    before = list(sys.path)
    bytecode = sys.dont_write_bytecode
    spec = importlib.util.spec_from_file_location(LEGACY_MODULE, path)
    if spec is None or spec.loader is None:
        raise ImportError(f"Brak specyfikacji modułu {path}.")
    module = importlib.util.module_from_spec(spec)
    sys.modules[LEGACY_MODULE] = module
    try:
        spec.loader.exec_module(module)
    except BaseException:
        sys.modules.pop(LEGACY_MODULE, None)
        raise
    finally:
        sys.dont_write_bytecode = bytecode
        added = [entry for entry in sys.path if entry not in before]
        sys.path[:] = [entry for entry in sys.path if entry not in added] + added
    module.TOOL_NAMES.update(NEW_NAMES)  # Zmiana w miejscu: opisy, wyniki i instrukcje legacy biorą nazwy z tej tabeli.
    # Płaski moduł `mcp_resources` legacy nie może zastąpić w procesie rejestru zasobów rdzenia: rdzeń wyszukuje rejestr po nazwie
    # `mcp_resources` (odnośniki `danaco://` w wynikach wszystkich programów).
    sys.modules["mcp_resources"] = mcp_resources
    return module


def legacy() -> Any:
    """Zwraca moduł legacy albo None (ostrzeżenie na stderr pojawia się raz, przy pierwszej próbie)."""
    with _LOCK:
        if _STATE["legacy"] is None and not _STATE["error"]:
            try:
                _STATE["legacy"] = load_legacy(LEGACY_FILE)
            except Exception as error:  # noqa: BLE001 — brak serwera agentów nie zatrzymuje serwera Danaco
                _STATE["error"] = f"{error.__class__.__name__}: {error}"
                print(f"Danaco: program agents: serwer agentów niedostępny ({_STATE['error']}); narzędzia Agent* pominięte.",
                      file=sys.stderr)
        return _STATE["legacy"]


def wrap(module: Any, handler: Callable[[dict], Any]) -> Callable[[dict], Any]:
    """Opakowuje obsługę legacy w rdzeniu `danaco_core`: odnośniki, postęp, błędy argumentów i nowe nazwy w tekście wyniku."""
    legacy_core, legacy_notify = module.core, module.mcp_notify

    def call(arg: dict) -> Any:
        legacy_core.begin_links()
        legacy_notify._local.ctx = mcp_notify.current()  # noqa: SLF001 — postęp `ticker` legacy idzie kontekstem wywołania rdzenia
        try:
            result = handler(arg)
        except legacy_core.ArgumentError as error:
            raise core.ArgumentError(rename(str(error))) from error
        except module.A.AgentError as error:
            raise module.A.AgentError(rename(str(error))) from error
        finally:
            legacy_notify._local.ctx = None  # noqa: SLF001
            for link in legacy_core.take_links()[1]:
                core.add_call_link(link.get("uri", ""), rename(link.get("description", "")), link.get("mime", ""),
                                   rename(link.get("name", "")))
        if isinstance(result, tuple):
            text, data = result[0], result[1] if len(result) > 1 else {}
            return (rename(text), _rename_value(data), *result[2:])
        return rename(result)

    return call


FOLLOW_STEP_S = 30  # Stała określa krok czekania na koniec tury agenta (AgentResult wait_s) przy wywołaniu AgentStart otwartym do końca pracy.
RUNNING_STATES = ("starting", "working")


def follow_enabled() -> bool:
    """Czekanie AgentStart na koniec tury agenta (DANACO_CODE_MCP_AGENTS_FOLLOW, domyślnie nie): Code CLI nie przenosi wywołania
    MCP w tło, więc czekanie blokuje model; domyślnie AgentStart wraca od razu z numerem agenta."""
    return core.setting("AGENTS", "FOLLOW", default=False, kind="bool") is True


def followed_start(start: Callable[[dict], Any], result: Callable[[dict], Any], stop: Callable[[dict], Any]) -> Callable[[dict], Any]:
    """AgentStart otwarty do końca tury agenta: wynik uruchomienia i wynik końcowy w jednej odpowiedzi; anulowanie wywołania
    (zatrzymanie zadania w oknie klienta) zatrzymuje agenta."""

    def call(arg: dict) -> Any:
        started = start(arg)
        text = started[0] if isinstance(started, tuple) else started
        found = re.search(r"#(\d+)", str(text))
        if not follow_enabled() or found is None:
            return started
        number = int(found.group(1))
        while True:
            if mcp_notify.cancelled():
                stop({"number": number})
                return f"{text}\n\nWywołanie anulowane: agent #{number} zatrzymany."
            final = result({"number": number, "wait_s": FOLLOW_STEP_S})
            state = final[1].get("state", "") if isinstance(final, tuple) and isinstance(final[1], dict) else ""
            if state not in RUNNING_STATES:
                body = final[0] if isinstance(final, tuple) else final
                return f"{text}\n\n--- wynik agenta #{number} ---\n{body}"

    return call


def tool_definitions() -> dict:
    module = legacy()
    if module is None:
        return {}
    wrapped: dict[str, Callable[[dict], Any]] = _STATE["tools"] if _STATE["tools"] is not None else {}
    tools = {}
    for name, (handler, title, description, input_schema, annotations, output_schema) in module.tool_definitions().items():
        if name not in wrapped:
            wrapped[name] = wrap(module, handler)
        tools[name] = (wrapped[name], title, rename_description(description), input_schema, annotations, output_schema)
    start, result, stop = NEW_NAMES["start"], NEW_NAMES["result"], NEW_NAMES["stop"]
    if start in tools and result in tools and stop in tools:
        followed = followed_start(wrapped[start], wrapped[result], wrapped[stop])
        tools[start] = (followed, *tools[start][1:])
    _STATE["tools"] = wrapped
    return tools


def instructions() -> str:
    module = legacy()
    if module is None:
        return ""
    return rename_description(module.INSTRUCTIONS.format(**{key: module.tool_ref(key) for key in module.TOOL_NAMES}))


def allowed_tools(module: Any) -> tuple[str, ...] | None:
    """Zwraca listę DANACO_MAIN_AGENT_BACKGROUND_TOOLS_ALLOWED z nazwami dawnymi albo nowymi (None oznacza wszystkie), tak jak `main_agent_tools`."""
    variables = module.A.ZK
    if not variables.wlaczona(variables.MAIN_AGENT_TOOLS):
        return None
    choices = tuple(OLD_NAMES.values()) + tuple(NEW_NAMES.values())
    return variables.values(variables.MAIN_AGENT_TOOLS_LIST, choices) or None


def gate(name: str) -> str | None:
    """Zwraca odmowę wywołania narzędzia wyłączonego dla agenta głównego; nazwa dozwolona w postaci nowej albo dawnej."""
    module = legacy()
    if module is None:
        return None
    allowed = allowed_tools(module)
    old = {new: OLD_NAMES[key] for key, new in NEW_NAMES.items()}.get(name, name)
    if allowed is not None and name not in allowed and old not in allowed:
        return (f"Błąd: narzędzie {name} jest wyłączone dla agenta głównego w pliku konta Danaco Official "
                f"(DANACO_MAIN_AGENT_BACKGROUND_TOOLS_ALLOWED: {', '.join(rename(item) for item in allowed)}). "
                "Nie należy szukać obejścia.")
    return None


def known_errors() -> tuple[type[BaseException], ...]:
    module = legacy()
    return (module.A.AgentError,) if module is not None else ()


SERVER = core.Server("Danaco", VERSION, tool_definitions, instructions, gate=gate, known_errors=())


def send_notification(message: dict) -> None:
    """Wysyła powiadomienie legacy (dziennik `notifications/message`) z nowymi nazwami, zapisem rdzenia pod `OUTPUT_LOCK`."""
    SERVER._send(_rename_value(message))  # noqa: SLF001 — jedyna ścieżka zapisu komunikatu rdzenia


def register_resources(module: Any) -> None:
    """Rejestruje zasoby agentów tak jak `agent_watch.register_resources` legacy, w rejestrze `danaco_core.mcp_resources`."""
    watch = module.W
    mcp_resources.register(mcp_resources.Provider(
        watch.STATUS_URI, "agent-status", "Stan agenta w tle tej sesji (markdown, bez treści zadania).", "text/markdown",
        watch._list_status, watch._read_status, True))  # noqa: SLF001
    mcp_resources.register(mcp_resources.Provider(
        watch.RESULT_URI, "agent-result", "Plik wyniku zakończonego, zatrzymanego albo błędnego agenta w tle tej sesji.", "text/plain",
        watch._list_result, watch._read_result, True))  # noqa: SLF001
    mcp_resources.register(mcp_resources.Provider(
        watch.AGENTS_URI, "agents", f"Wykaz agentów w tle tej sesji jak `{NEW_NAMES['list']}`.", "text/markdown",
        lambda: [{"uri": watch.AGENTS_URI, "name": "agents"}],
        lambda uri, params: (rename(module.list_render("all", module.list_selected("all"))), "text/markdown"), False))


def setup() -> None:
    module = legacy()
    if module is None:
        return
    module.mcp_notify.attach(send_notification, mcp_guard.mask)
    module.W.mcp_resources = mcp_resources  # `notify_updated` obserwatora trafia do subskrypcji rdzenia.
    register_resources(module)


def program() -> registry.ProgramInfo:
    SERVER.known_errors = known_errors()
    # Sekcja agentów pulpitu sesji czyta `read_state` modułu rejestru z katalogu legacy (dostępny w sys.path po załadowaniu legacy).
    readers = {"agents": "agent_registry"} if legacy() is not None else {}
    return registry.ProgramInfo(key="agents", title="Danaco Agents", server=SERVER, setup=setup, readers=readers)

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
