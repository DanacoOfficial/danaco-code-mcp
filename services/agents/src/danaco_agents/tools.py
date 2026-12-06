# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/agents/src/danaco_agents/tools.py
# Responsibility:   Defines the MCP tools of the Agents program (AgentStart, AgentResult, AgentSend, AgentStop, AgentList): input schemas, descriptions, argument checks, result links and structured results.
# Dependencies:     packages/core/src/danaco_core/mcp_core.py, services/agents/src/danaco_agents/background.py, services/agents/src/danaco_agents/tool_texts.py, services/agents/src/danaco_agents/watch.py
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Narzędzia programu Agents: `AgentStart`, `AgentResult`, `AgentSend`, `AgentStop`, `AgentList`.

Schematy wejścia są płaskie i nie dopuszczają pól spoza schematu; `AgentResult` zwraca też `structuredContent` zgodny z RESULT_OUTPUT_SCHEMA.
Sesję zlecającą program rozpoznaje po `CLAUDE_CODE_SESSION_ID` (ta sama wartość trafia do hooków jako `session_id`); bez niej używa pid
procesu nadrzędnego."""
from __future__ import annotations

import os
import pathlib
import time
from collections.abc import Callable

from danaco_agents import background, display, policy, settings, storage, tool_texts, views, watch
from danaco_core import mcp_core as core
from danaco_core import mcp_notify

#: Słownik przypisuje kluczowi narzędzia jego nazwę w serwerze MCP Danaco.
TOOL_NAMES = {"start": "AgentStart", "result": "AgentResult", "send": "AgentSend", "stop": "AgentStop", "list": "AgentList"}
#: Słownik przypisuje stanowi agenta nazwę w wyniku strukturalnym (nazwy angielskie, jak w danych podglądu `preview.json`).
STATE_NAMES = {"uruchamianie": "starting", "pracuje": "working", "gotowy": "ready", "zakonczony": "finished", "blad": "error", "zatrzymany": "stopped"}
LIST_FILTERS: dict[str, tuple[str, ...] | None] = {
    "all": None, "working": storage.WORKING_STATES, "finished": ("gotowy", "zakonczony"), "failed": ("blad",), "stopped": ("zatrzymany",),
    "error": ("blad",), "starting": ("uruchamianie",), "ready": ("gotowy",)}
ROLES = ("researcher", "executor", "controller", "debugger")
RESULT_STEP_MAX = 60
RESULT_REFRESH_S = 2.0
WAIT_MAX_S = 3

READ_ONLY = {"readOnlyHint": True, "destructiveHint": False, "idempotentHint": True, "openWorldHint": False}
NUMBER = {"type": "integer", "minimum": 1, "description": "Numer agenta w tej sesji z wyniku uruchomienia albo wykazu. Domyślnie brak (wymagany).",
          "examples": [3]}
RESULT_OUTPUT_SCHEMA = {
    "type": "object",
    "properties": {
        "number": {"type": "integer"},
        "state": {"type": "string", "enum": sorted(set(STATE_NAMES.values()))},
        "type": {"type": "string"},
        "model": {"type": "string"},
        "description": {"type": "string"},
        "duration": {"type": "string"},
        "costUsd": {"type": "number"},
        "resultPath": {"type": ["string", "null"]},
        "message": {"type": "string"},
    },
    "required": ["number", "state", "message"],
}


def tool_ref(key: str) -> str:
    """Zwraca nazwę narzędzia programu do opisów i komunikatów (w odwrotnych apostrofach)."""
    return f"`{TOOL_NAMES[key]}`"


def references() -> dict[str, str]:
    """Zwraca słownik odwołań do narzędzi programu dla szablonów opisów."""
    return {key: tool_ref(key) for key in TOOL_NAMES}


def instructions() -> str:
    """Zwraca instrukcje programu dla klienta MCP."""
    return tool_texts.INSTRUCTIONS.format(**references())


def schema(properties: dict, required: list | None = None) -> dict:
    """Zwraca schemat wejścia narzędzia: jeden płaski obiekt bez pól spoza `properties`."""
    return core.schema(properties, required, always_required=True)


def agent_number(arg: dict) -> int:
    """Zwraca numer agenta z argumentów wywołania."""
    return core.number_argument(arg, "number", None, 1, 100000)


def start_notify_default() -> str:
    """Zwraca domyślny tryb powiadomień: zmienna konta, `default_notification` z `agents.json`, a bez obu finish."""
    value = (settings.raw("NOTIFY") or "").lower()
    if value in watch.NOTIFY_VALUES:
        return value
    configured = str(policy.load_config().get("default_notification") or "").strip().lower()
    return configured if configured in watch.NOTIFY_VALUES else watch.NOTIFY_DEFAULT


def write_scope_argument(arg: dict) -> list[str] | None:
    """Zwraca pole write_scope po kontroli: lista najwyżej MAX_SCOPE_DIRS niepustych ścieżek albo None."""
    scope = arg.get("write_scope")
    if scope is not None and (not isinstance(scope, list) or not all(isinstance(path, str) and path.strip() for path in scope)
                              or len(scope) > policy.MAX_SCOPE_DIRS):
        raise core.ArgumentError(f"Pole write_scope musi być listą najwyżej {policy.MAX_SCOPE_DIRS} niepustych ścieżek.")
    return scope


def start_add_links(number: int) -> None:
    """Dodaje odnośniki wyniku uruchomienia: stan agenta i katalog agenta z plikiem wyniku po zakończeniu."""
    core.add_call_link(watch.STATUS_URI.format(number=number), "stan agenta", "text/markdown", f"agent #{number}")
    core.add_call_link(storage.agent_dir(core.session_id(), number), "katalog agenta: wynik.txt po zakończeniu", "inode/directory",
                       f"katalog agenta #{number}")


def tool_start(arg: dict) -> str:
    """Obsługuje AgentStart: kontrola argumentów, uruchomienie agenta, obserwator rejestru i opis agenta."""
    task = core.text_argument(arg, "task", required=True, low=20)
    notify = core.choice_argument(arg, "notify", watch.NOTIFY_VALUES, start_notify_default())
    scope = write_scope_argument(arg)
    data = background.launch(
        core.session_id(), core.choice_argument(arg, "type", sorted(policy.load_config()["miejsca"])), task,
        core.text_argument(arg, "description", high=120), core.text_argument(arg, "model", high=200), core.text_argument(arg, "directory", high=4096),
        role=core.choice_argument(arg, "role", ROLES), effort=core.choice_argument(arg, "effort", settings.EFFORT_LEVELS),
        max_turns=core.number_argument(arg, "max_turns", 0, 0, policy.MAX_TURNS),
        budget_usd=core.number_argument(arg, "budget_usd", 0, 0, policy.MAX_BUDGET_USD, integer=False),
        write_scope=scope, worktree=core.boolean_argument(arg, "worktree", None, allow_none=True), notify=notify)
    watch.ensure_started(core.session_id(), data.get("nr"))
    start_add_links(int(data["nr"]))
    text = background.agent_description(data, False, with_task=True)
    if data["stan"] not in storage.WORKING_STATES:
        return text
    return f"{text}\nPraca idzie w tle; wynik: {tool_ref('result')}, dalsze zlecenie: {tool_ref('send')}."


def result_data(data: dict, text: str) -> dict:
    """Zwraca wynik strukturalny AgentResult zgodny z RESULT_OUTPUT_SCHEMA."""
    path = watch.result_path(data["sesja"], data["nr"])
    return {"number": int(data["nr"]), "state": STATE_NAMES.get(str(data.get("stan")), "error"), "type": data.get("typ") or "",
            "model": views.model_label(), "description": data.get("opis") or "", "duration": storage.duration(data),
            "costUsd": float(data.get("koszt_laczny_usd") or 0.0), "resultPath": path if os.path.isfile(path) else None, "message": text}


def result_clock(text: str) -> str:
    """Zwraca czas pracy agenta jako `hh:mm:ss` z postaci `M:SS` albo `H:MM:SS`; `-` bez czasu początku."""
    parts = text.split(":")
    if len(parts) not in (2, 3) or not all(part.isdigit() for part in parts):
        return "-"
    hours, minutes, seconds = ([0] if len(parts) == 2 else []) + [int(part) for part in parts]
    return f"{hours:02d}:{minutes:02d}:{seconds:02d}"


def progress_row(session: str, number: int) -> dict:
    """Zwraca wiersz opisu postępu agenta: wpis rejestru sesji, a bez niego dane z `agent.json`."""
    entry = watch.entry_for(session, number)
    if entry is not None:
        return entry
    try:
        data = storage.load(session, number)
    except storage.AgentError:
        return {"number": number}
    return {"number": number, "state": STATE_NAMES.get(str(data.get("stan")), "error"), "type": data.get("typ"),
            "last_step": data.get("ostatni_krok"), "clock": storage.duration(data)}


def result_progress_message(session: str, number: int) -> Callable[[], str]:
    """Zwraca funkcję opisu postępu oczekiwania `wait_s`; wpis rejestru jest czytany nie częściej niż co RESULT_REFRESH_S."""
    cache: dict = {"at": None, "row": None}

    def message() -> str:
        """Zwraca opis postępu: numer i typ agenta, stan, czas pracy i ostatni krok."""
        now = time.monotonic()
        if cache["at"] is None or now - cache["at"] >= RESULT_REFRESH_S:
            cache["at"], cache["row"] = now, progress_row(session, number)
        entry = cache["row"]
        clock = result_clock(str(entry["clock"]) if "clock" in entry else watch.elapsed(entry))
        step = storage.truncate(entry.get("last_step"), RESULT_STEP_MAX) or "-"
        return f"agent {number} ({entry.get('type') or '-'}) · {entry.get('state') or '-'} · {clock} · ostatni krok: {step}"

    return message


def result_add_links(data: dict) -> None:
    """Dodaje odnośniki wyniku: pełny plik wyniku (gdy istnieje), stan agenta, a przy błędzie katalog agenta."""
    number = int(data["nr"])
    directory = storage.agent_dir(data["sesja"], number)
    if os.path.isfile(os.path.join(directory, watch.RESULT_FILE)):
        core.add_call_link(watch.RESULT_URI.format(number=number), "pełny wynik.txt", "text/plain", f"agent-{number}-result")
    core.add_call_link(watch.STATUS_URI.format(number=number), f"stan agenta {number}", "text/markdown", f"agent-{number}-status")
    if STATE_NAMES.get(str(data.get("stan"))) == "error":
        core.add_call_link(pathlib.Path(directory).as_uri(), "katalog agenta: dzienniki", "inode/directory", f"agent-{number}-dir")


def tool_result(arg: dict) -> tuple[str, dict]:
    """Obsługuje AgentResult: oczekiwanie najwyżej 3 s z postępem, opis agenta z wynikiem i wynik strukturalny."""
    number = agent_number(arg)
    wait_s = min(core.number_argument(arg, "wait_s", 0, 0, 1800), WAIT_MAX_S)
    full = core.boolean_argument(arg, "full", False, allow_none=True)
    session = core.session_id()
    if wait_s > 0:
        storage.load(session, number)
        with mcp_notify.ticker(result_progress_message(session, number), total=wait_s):
            data = background.result(session, number, wait_s)
    else:
        data = background.result(session, number, wait_s)
    text = background.agent_description(data, True, full is True)
    result_add_links(data)
    return text, result_data(data, text)


def send_add_links(number: int, resumed: bool) -> None:
    """Dodaje odnośniki wyniku AgentSend: stan agenta, a przy wznowieniu poprzedni wynik (gdy plik istnieje)."""
    core.add_call_link(watch.STATUS_URI.format(number=number), "stan agenta", "text/markdown", f"agent {number} — stan")
    if resumed and os.path.isfile(watch.result_path(core.session_id(), number)):
        core.add_call_link(watch.RESULT_URI.format(number=number), "poprzedni wynik agenta", "text/plain", f"agent {number} — wynik")


def tool_send(arg: dict) -> str:
    """Obsługuje AgentSend: wiadomość od agenta głównego, wznowienie zakończonego agenta i obserwator rejestru."""
    number = agent_number(arg)
    text = core.text_argument(arg, "text", required=True, high=50000)
    data = background.send(core.session_id(), number, text, background.MAIN_AGENT)
    resumed = bool(data.pop("_wznowiony", False))
    watch.ensure_started(core.session_id(), number)
    send_add_links(number, resumed)
    return (background.agent_description(data, False, message=text) + "\n"
            + ("Wznowiono zakończonego agenta (--resume) z tą wiadomością." if resumed else "Wiadomość trafi do działającego agenta przy jego najbliższym kroku."))


def tool_stop(arg: dict) -> str:
    """Obsługuje AgentStop: zatrzymanie agenta i odnośniki stanu oraz wyniku częściowego."""
    session, number = core.session_id(), agent_number(arg)
    text = background.agent_description(background.stop(session, number), False)
    core.add_call_link(watch.STATUS_URI.format(number=number), f"Stan agenta #{number}", "text/markdown", f"agent-{number}-status")
    if os.path.isfile(watch.result_path(session, number)):
        core.add_call_link(watch.RESULT_URI.format(number=number), f"Wynik częściowy agenta #{number}", "text/plain", f"agent-{number}-result")
    return text


def list_wait_message(session: str, begin: float) -> str:
    """Zwraca opis postępu czekania AgentList: liczba pracujących agentów i czas od początku czekania."""
    working = sum(1 for agent in storage.session_agents(session) if agent.get("stan") in storage.WORKING_STATES)
    seconds = int(max(time.monotonic() - begin, 0))
    return f"czekam na zmianę stanu · {working} pracuje · {seconds // 3600}:{seconds % 3600 // 60:02d}:{seconds % 60:02d}"


def list_wait(session: str, wait_s: int) -> None:
    """Czeka najwyżej `wait_s` sekund na zmianę stanu dowolnego agenta sesji z postępem; bez agentów wraca od razu."""
    if wait_s <= 0 or not storage.session_agents(session):
        return
    begin = time.monotonic()
    with mcp_notify.ticker(lambda: list_wait_message(session, begin), total=wait_s):
        background.list_wait_for_change(session, wait_s)


def list_selected(state: str) -> list[dict]:
    """Zwraca agentów sesji w stanie według filtru `state`."""
    allowed = LIST_FILTERS[state]
    return [agent for agent in storage.session_agents(core.session_id()) if allowed is None or agent.get("stan") in allowed]


def list_render(state: str, agents: list[dict]) -> str:
    """Zwraca wykaz agentów (przefiltrowanych według `state`) w układzie wyniku AgentList, bez czekania i bez odnośników."""
    if not agents:
        return f"Agenci tej sesji w stanie {state}: brak." if state != "all" else f"Agenci tej sesji: brak. Agenta uruchamia {tool_ref('start')}."
    lines = [f"Agenci tej sesji ({len(agents)}, filtr {state}); wynik agenta: {tool_ref('result')}."]
    for agent in agents:
        path = watch.result_path(agent["sesja"], agent["nr"])
        lines.append(f"- #{agent['nr']} {STATE_NAMES.get(str(agent.get('stan')), agent.get('stan'))}: "
                     f"{display.shorten(agent.get('opis') or agent.get('zadanie'), 120)}"
                     f" | typ {agent.get('typ') or '-'} | model {views.model_label()} | czas {storage.duration(agent)}"
                     f" | koszt {float(agent.get('koszt_laczny_usd') or 0.0):.2f} USD" + (f" | wynik: {path}" if os.path.isfile(path) else ""))
    return "\n".join(lines)


def tool_list(arg: dict) -> str:
    """Obsługuje AgentList: oczekiwanie na zmianę stanu najwyżej 3 s, wykaz agentów i odnośniki stanu."""
    state = core.choice_argument(arg, "state", tuple(LIST_FILTERS), "all")
    wait_s = min(core.number_argument(arg, "wait_s", 0, 0, 600), WAIT_MAX_S)
    list_wait(core.session_id(), wait_s)
    agents = list_selected(state)
    core.add_call_link(watch.AGENTS_URI, "wykaz agentów", "text/markdown", "wykaz agentów")
    for agent in agents:
        core.add_call_link(watch.STATUS_URI.format(number=agent["nr"]), f"stan agenta #{agent['nr']}", "text/markdown", f"agent {agent['nr']} — stan")
    return list_render(state, agents)


def start_schema(agents_config: dict) -> dict:
    """Zwraca schemat wejścia AgentStart z typami i modelami z konfiguracji `agents.json`."""
    models = [storage.short_model(model) for model in agents_config.get("modele") or []]
    return schema({
        "task": {"type": "string", "minLength": 20, "maxLength": 100000,
                 "description": "Pełne zadanie: cel, zakres, zakazy, ścieżki bezwzględne i oczekiwany wynik.Domyślnie brak (wymagany)."},
        "description": {"type": "string", "maxLength": 120, "description": "Krótki opis celu do wykazu agentów. Domyślnie początek task."},
        "type": {"type": "string", "enum": sorted(agents_config["miejsca"]),
                 "description": "Typ agenta i jego uprawnienia. Domyślnie typ z roli, bez roli typ domyślny konta."},
        "notify": {"type": "string", "enum": list(watch.NOTIFY_VALUES),
                   "description": "Powiadomienie dziennika do klienta po zmianie stanu agenta: finish (zakończenie, błąd, zatrzymanie), "
                                  "error (tylko błąd) albo none. Domyślnie wartość DANACO_CODE_MCP_AGENTS_NOTIFY (finish)."},
        "role": {"type": "string", "enum": list(ROLES), "description": "Rola ustawiająca wartości domyślne pozostałych pól. Domyślnie brak roli."},
        "model": {"type": "string", "maxLength": 200,
                  "description": f"Model agenta: nazwa krótka albo pełny identyfikator z listy konta ({', '.join(models) or 'lista konta'}). "
                                 "Domyślnie model roli, konta albo typu.", **({"examples": models[:1]} if models else {})},
        "effort": {"type": "string", "enum": list(settings.EFFORT_LEVELS),
                   "description": "Wysiłek modelu: low, medium, high, xhigh albo max. Domyślnie wartość z roli albo konta."},
        "directory": {"type": "string", "maxLength": 4096, "description": "Katalog roboczy agenta jako ścieżka bezwzględna. Domyślnie katalog roboczy tej sesji."},
        "max_turns": {"type": "integer", "minimum": 0, "maximum": policy.MAX_TURNS, "default": 0,
                      "description": "Limit tur agenta. Domyślnie 0 (wartość z roli, bez roli brak limitu)."},
        "budget_usd": {"type": "number", "minimum": 0, "maximum": policy.MAX_BUDGET_USD, "default": 0,
                       "description": "Budżet w USD łącznie ze wznowieniami; po przekroczeniu agent zostaje zatrzymany. Domyślnie 0 (wartość z roli)."},
        "write_scope": {"type": "array", "maxItems": policy.MAX_SCOPE_DIRS, "items": {"type": "string", "minLength": 1},
                        "description": "Jedyne katalogi zapisu agenta, rozłączne z zakresami pracujących agentów. Domyślnie zakres z roli albo konta."},
        "worktree": {"type": "boolean",
                     "description": "Przydziela agentowi własny git worktree na osobnej gałęzi. Domyślnie wartość z roli (executor i debugger: true)."}},
        ["task"])


def tool_definitions() -> dict:
    """Zwraca narzędzia programu: nazwa, a do niej obsługa, tytuł, opis, schemat wejścia, adnotacje i schemat wyniku albo None."""
    refs = references()
    agents_config = policy.load_config()
    return {
        TOOL_NAMES["start"]: (tool_start, "Uruchomienie agenta w tle", tool_texts.START_TEXT.format(**refs), start_schema(agents_config),
                              {"readOnlyHint": False, "destructiveHint": True, "idempotentHint": False, "openWorldHint": True}, None),
        TOOL_NAMES["result"]: (tool_result, "Wynik agenta w tle", tool_texts.RESULT_TEXT.format(**refs), schema({
            "number": NUMBER,
            "wait_s": {"type": "integer", "minimum": 0, "maximum": 3, "default": 0,
                       "description": "Najdłuższy czas oczekiwania na koniec bieżącej tury agenta (s), najwyżej 3. Domyślnie 0."},
            "full": {"type": "boolean", "default": False, "description": "Zwraca wynik do granicy wyniku narzędzia zamiast skróconego. Domyślnie false."}},
            ["number"]), READ_ONLY, RESULT_OUTPUT_SCHEMA),
        TOOL_NAMES["send"]: (tool_send, "Wiadomość do agenta w tle", tool_texts.SEND_TEXT.format(**refs), schema({
            "number": NUMBER,
            "text": {"type": "string", "minLength": 1, "maxLength": 50000, "description": "Treść wiadomości dla agenta. Domyślnie brak (wymagany)."}},
            ["number", "text"]), {"readOnlyHint": False, "destructiveHint": True, "idempotentHint": False, "openWorldHint": False}, None),
        TOOL_NAMES["stop"]: (tool_stop, "Zatrzymanie agenta w tle", tool_texts.STOP_TEXT.format(**refs), schema({"number": NUMBER}, ["number"]),
                             {"readOnlyHint": False, "destructiveHint": True, "idempotentHint": True, "openWorldHint": False}, None),
        TOOL_NAMES["list"]: (tool_list, "Wykaz agentów w tle", tool_texts.LIST_TEXT.format(**refs), schema({
            "state": {"type": "string", "enum": list(LIST_FILTERS), "default": "all",
                      "description": "Filtr stanu agentów: all, working, finished, failed (obejmuje stan error) albo stopped. Domyślnie all."},
            "wait_s": {"type": "integer", "minimum": 0, "maximum": 3, "default": 0,
                       "description": "Najdłuższy czas oczekiwania na zmianę stanu dowolnego agenta tej sesji (s), najwyżej 3; wykaz "
                                      "wraca po zmianie albo po upływie czasu, a 0 zwraca go od razu. Domyślnie 0."}}), READ_ONLY, None),
    }


def gate(name: str) -> str | None:
    """Zwraca odmowę wywołania narzędzia wyłączonego dla konta (`DANACO_CODE_MCP_AGENTS_TOOLS_FILTER_ENABLED` i `…_TOOLS_ALLOWED`)."""
    allowed = core.allowed_tools("AGENTS")
    if allowed is not None and name not in allowed:
        return (f"Błąd: narzędzie {name} jest wyłączone dla agenta głównego w pliku konta Danaco Official "
                f"(DANACO_CODE_MCP_AGENTS_TOOLS_ALLOWED: {', '.join(allowed)}). Nie należy szukać obejścia.")
    return None


def list_resource_text() -> str:
    """Zwraca treść zasobu `danaco://agents`: wykaz wszystkich agentów sesji jak AgentList bez argumentów."""
    return list_render("all", list_selected("all"))


# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
