# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           packages/core/src/danaco_core/registry.py
# Responsibility:   Rejestr programów i serwer zagregowany `Danaco` (taksonomia A.4, B.5).
# Dependencies:     none
# Author:           Danaco Official
# Version:          1.0.0, 2026-12-05
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Rejestr programów i serwer zagregowany `Danaco` (taksonomia A.4, B.5).

Każdy program ma własny `mcp_core.Server` z dotychczasowymi opcjami (obszar, bramka, błędy znane, prompty) i deklaruje się przez
`ProgramInfo`. `AggregateServer` prowadzi jedną pętlę stdio: `initialize` składa zdolności i instrukcje programów, `tools/list` łączy
narzędzia po kontroli nazw, a `tools/call` i metody własne programu (na przykład `prompts/*`) przekazuje serwerowi programu-właściciela.
"""
from __future__ import annotations

import dataclasses
import json
import sys
import threading
from collections.abc import Callable
from typing import Any

from danaco_core import assignment, groups, mcp_core, mcp_environment, mcp_notify, naming

RESOURCE_METHODS = mcp_core.RESOURCE_METHODS


@dataclasses.dataclass
class ProgramInfo:
    """Klasa deklaruje program monorepo dla serwera zagregowanego."""

    key: str                                   # Pole zawiera klucz programu (`shell`, `files`…), który jest też członem zmiennej `…_TOOLS_<KLUCZ>_ENABLED`.
    title: str                                 # Pole zawiera nazwę programu (`Danaco Shell`).
    server: Any                                # Pole zawiera egzemplarz `mcp_core.Server` (albo podklasy) z narzędziami pod nazwami po zbudowaniu.
    setup: Callable[[], None] | None = None    # Pole zawiera rejestrację zasobów i stanu programu, którą serwer woła raz przed pętlą stdio.
    readers: dict[str, str] = dataclasses.field(default_factory=dict)  # Pole przypisuje sekcję pulpitu modułowi z `read_state` (session_summary).
    status_renderer: str = ""                  # Pole wskazuje moduł z `render_markdown(document)` dla zasobu `danaco://session/status`.
    methods: tuple[str, ...] = ()              # Pole zawiera dodatkowe metody JSON-RPC, które obsługuje serwer programu (na przykład `prompts/list`).
    capabilities: dict[str, Any] = dataclasses.field(default_factory=dict)  # Pole zawiera zdolności, które serwer dokłada do odpowiedzi `initialize`.
    area: str = ""                             # Pole wskazuje obszar ustawień; domyślnie jest to klucz zapisany wielkimi literami.

    @property
    def enabled(self) -> bool:
        return mcp_core.area_enabled(self.area or self.key.upper())

    def tool_names(self) -> list[str]:
        return list(self.server.tool_names())


_PROGRAMS: list[ProgramInfo] = []
_LOCK = threading.Lock()


def register(program: ProgramInfo) -> None:
    with _LOCK:
        _PROGRAMS[:] = [item for item in _PROGRAMS if item.key != program.key]
        _PROGRAMS.append(program)


def programs(enabled_only: bool = True) -> list[ProgramInfo]:
    with _LOCK:
        items = list(_PROGRAMS)
    return [item for item in items if item.enabled] if enabled_only else items


def readers() -> dict[str, str]:
    merged: dict[str, str] = {}
    for program in programs(enabled_only=False):
        merged.update(program.readers)
    return merged


def status_renderer() -> str:
    for program in programs(enabled_only=False):
        if program.status_renderer:
            return program.status_renderer
    return ""


def names_by_program() -> dict[str, list[str]]:
    return {program.key: program.tool_names() for program in programs()}


def owner(tool: str) -> ProgramInfo | None:
    for program in programs():
        if tool in program.tool_names():
            return program
    return None


class AggregateServer(mcp_core.Server):
    """Klasa udostępnia jeden serwer MCP `Danaco` nad serwerami programów i wykonuje kontrolę nazw (taksonomia nazw, sekcja „Gwarancja globalnej unikalności”) przy starcie i przy każdym `tools/list`."""

    def __init__(self, version: str, instructions: str = "") -> None:
        super().__init__(naming.SERVER_NAME, version, self._merged_tools, self._merged_instructions)
        self._preamble = instructions
        self._owners: dict[str, str] = {}  # Słownik przypisuje nazwie narzędzia klucz programu i odświeża się przy tools/list.
        self._assignment_stat = assignment.signature()
        self._client: str | None = None    # Pole zawiera clientInfo.name z initialize; None oznacza brak klienta (lista płaska).
        self._opened: set[str] = set()     # Zbiór zawiera kategorie otwarte w tej sesji (pozycje podkategorii, narzędzia katalogu).
        self._enabled: set[str] = set()    # Zbiór zawiera pojedyncze narzędzia grup, które udostępniono polem `tool`.
        self._groups_lock = threading.Lock()

    def _merged_tools(self) -> dict[str, Any]:
        merged: dict[str, Any] = {}
        for program in programs():
            merged.update(program.server._tools())  # noqa: SLF001 — agregat czyta narzędzia programów tą samą drogą co ich serwery
        return merged

    def grouping(self) -> bool:
        """Zwraca tryb pozycji startowych: włączony, gdy klient z `clientInfo` leży poza `groups.FLAT_CLIENTS`, a `DANACO_CODE_MCP_CORE_GROUPS` jest różne od 0."""
        return self._client is not None and self._client not in groups.FLAT_CLIENTS and groups.enabled()

    def _program_instructions(self, key: str) -> str:
        for program in programs():
            if program.key == key:
                own = program.server._instructions  # noqa: SLF001
                return (own() if callable(own) else own) or ""
        return ""

    def _merged_instructions(self) -> str:
        if self.grouping():
            return groups.INSTRUCTIONS  # Instrukcje programów trafiają do wyniku otwarcia grupy (poziom 2).
        parts = [self._preamble] if self._preamble else []
        for program in programs():
            own = program.server._instructions  # noqa: SLF001
            text = own() if callable(own) else own
            if text:
                parts.append(f"## {program.title}\n{text.strip()}")
        return "\n\n".join(parts)

    def check_names(self) -> None:
        naming.require(names_by_program())
        tools = {name for names in names_by_program().values() for name in names}
        names = list(groups.ENTRY_NAMES) + [item.name for item in groups.sub_entries()]
        found = [problem for name in names for problem in groups.problems(name)]
        found += [f"{name}: kolizja pozycji grupy z narzędziem" for name in names if name in tools]
        found += [f"{name}: powtórzona pozycja grupy" for name in sorted({n for n in names if names.count(n) > 1})]
        if found:
            raise naming.NamingError("Naruszenia nazw pozycji grup:\n" + "\n".join(f"- {item}" for item in found))

    def accepted_names(self) -> dict[str, set[str]]:
        """Nazwy wystawiane przez każdy program po kontroli w trakcie pracy: nazwa naruszająca reguły albo powtórzona w późniejszym
        programie jest pomijana i zgłaszana na stderr (przy starcie `check_names` odmawia startu); serwer nie kończy pracy."""
        accepted: dict[str, set[str]] = {}
        seen: set[str] = set()
        for program in programs():
            keep: set[str] = set()
            for name in program.tool_names():
                problems = naming.problems(name) + ([f"{name}: kolizja nazw (program {program.key})"] if name in seen else [])
                if problems:
                    _report_once("; ".join(problems))
                    continue
                seen.add(name)
                keep.add(name)
            accepted[program.key] = keep
        return accepted

    def tool_names(self) -> list[str]:
        return [name for names in self.accepted_names().values() for name in sorted(names)]

    def _flat_tools(self) -> tuple[list[dict[str, Any]], dict[str, list[str]]]:
        accepted = self.accepted_names()
        self._owners = {name: key for key, names in accepted.items() for name in names}
        flat = [tool for program in programs() for tool in program.server.tools_list() if tool.get("name") in accepted.get(program.key, ())]
        by_program = {program.key: [tool["name"] for tool in flat if tool["name"] in accepted.get(program.key, ())]
                      for program in programs()}
        return flat, by_program

    def tools_list(self) -> list[dict[str, Any]]:
        """Zwraca listę płaską (wszystkie narzędzia i pozycje grup) albo, w trybie grup, pozycje startowe i narzędzia grup otwartych."""
        flat, by_program = self._flat_tools()
        membership = groups.membership(by_program)
        entries = [groups.entry_definition(item) for item in groups.ENTRIES if item.name in membership]
        subcategories = [item for item in groups.sub_entries() if item.parent in membership]
        if not self.grouping():
            return entries + [groups.entry_definition(item) for item in subcategories] + flat
        with self._groups_lock:
            opened, enabled = set(self._opened), set(self._enabled)
        hidden = groups.grouped_names(by_program) - {name for key in opened for name in membership.get(key, [])} - enabled
        opened_subcategories = [groups.entry_definition(item) for item in subcategories if item.parent in opened]
        return entries + opened_subcategories + [tool for tool in flat if tool["name"] not in hidden]

    def _enable(self, name: str) -> None:
        """Udostępnia jedno narzędzie grupy; nowe udostępnienie wysyła `notifications/tools/list_changed`."""
        with self._groups_lock:
            if name in self._enabled:
                return
            self._enabled.add(name)
        if self.grouping():
            self._send({"jsonrpc": "2.0", "method": "notifications/tools/list_changed"})

    def _open(self, key: str) -> bool:
        """Otwiera grupę; True, gdy grupa była zamknięta (serwer wysyła wtedy `notifications/tools/list_changed`)."""
        with self._groups_lock:
            if key in self._opened:
                return False
            self._opened.add(key)
        if self.grouping():
            self._send({"jsonrpc": "2.0", "method": "notifications/tools/list_changed"})
        return True

    def _call_entry(self, id_: Any, item: groups.Entry, tool_name: str = "") -> None:
        """Poziom 2: wykaz narzędzi grupy z opisami do 450 znaków (bez udostępniania schematów); z `tool_name` udostępnia
        wyłącznie to narzędzie (poziom 3: pełny schemat jednego narzędzia po `notifications/tools/list_changed`)."""
        flat, by_program = self._flat_tools()
        members = groups.membership(by_program).get(item.name, [])
        if not members:
            self.error_result(id_, f"Błąd: grupa {item.name} nie ma narzędzi w tej sesji (program wyłączony albo poza przydziałem).")
            return
        if tool_name:
            if tool_name not in members:
                self.error_result(id_, f"Błąd: narzędzie {tool_name} nie należy do grupy {item.name}. Narzędzia grupy: "
                                       f"{', '.join(members)}.")
                return
            self._enable(tool_name)
            self.respond(id_, {"content": [{"type": "text", "text": f"Narzędzie {tool_name} jest dostępne jako "
                                                                     f"mcp__Danaco__{tool_name}."}]})
            return
        tools = [tool for tool in flat if tool["name"] in members]
        program = item.owner_program
        text = groups.listing(item.name, tools, self._program_instructions(program) if program else "")
        self.respond(id_, {"content": [{"type": "text", "text": text}]})

    def _initialize(self, id_: Any, params: dict[str, Any]) -> None:
        version = params.get("protocolVersion") or "2025-06-18"
        client = params.get("clientInfo")
        self._client = str(client.get("name") or "") if isinstance(client, dict) else None
        capabilities: dict[str, Any] = {"tools": {"listChanged": True}}
        if mcp_notify.channel_enabled():
            capabilities["logging"] = {}
        mcp_notify.attach(self._send, mcp_core.mcp_guard.mask)
        if mcp_core.resources_enabled():
            capabilities["resources"] = {"subscribe": True, "listChanged": True}
        for program in programs():
            for key, value in program.capabilities.items():
                capabilities[key] = {**capabilities.get(key, {}), **value} if isinstance(value, dict) else value
        self.respond(id_, {"protocolVersion": version, "capabilities": capabilities,
                           "serverInfo": {"name": self.name, "version": self.version}, "instructions": self._merged_instructions()})

    def _dispatch(self, message: dict[str, Any], sync: bool = False) -> None:
        method, id_ = message.get("method"), message.get("id")
        if id_ is not None and method == "tools/call":
            params = message.get("params") or {}
            name = str(params.get("name", "")) if isinstance(params, dict) else ""
            if assignment.changed_since(self._assignment_stat):  # Zmiana przydziału wywołuje przeładowanie i list_changed przy dowolnym narzędziu.
                self._assignment_stat = assignment.signature()
                _reload_programs()
                self._owners = {}
            item = groups.entry(name)
            if item is not None and not item.category:
                arguments = params.get("arguments") if isinstance(params.get("arguments"), dict) else {}
                self._call_entry(id_, item, str(arguments.get("tool") or "").strip())
                return
            if item is not None:  # Pozycja kategorii albo podkategorii wywołuje narzędzie kategorii (wykaz podkategorii albo programów).
                name = item.category
                arguments = {"subcategory": item.subcategory} if item.subcategory else {}
                message = {**message, "params": {**params, "name": name, "arguments": arguments}}
                if not item.subcategory and any(sub.parent == item.name for sub in groups.sub_entries()):
                    self._open(item.name)  # Otwarcie kategorii udostępnia pozycje jej podkategorii.
            if groups.is_category(name):
                self._open(groups.PROGRAMS_COMMON_KEY)  # Kategoria programów udostępnia narzędzia katalogu (opis, uruchomienie).
            target = self._owner(name)
            if target is None and name:
                _reload_programs()  # Nowa kategoria po zmianie przydziału wymaga przeładowania przed odpowiedzią „nieznane narzędzie”.
                target = self._owner(name)
            if target is not None:
                target.server.handle(message, sync)
                return
        if id_ is not None and isinstance(method, str) and method not in RESOURCE_METHODS:
            for program in programs():
                if method in program.methods:
                    program.server.handle(message, sync)
                    return
        super().handle(message, sync)

    def _owner(self, name: str) -> ProgramInfo | None:
        """Program narzędzia z mapy `tools/list`; nazwa spoza mapy (na przykład nowa kategoria) wymusza pełne przeliczenie."""
        active = {program.key: program for program in programs()}
        key = self._owners.get(name)
        if key in active:
            return active[key]
        accepted = self.accepted_names()
        self._owners = {tool: program_key for program_key, names in accepted.items() for tool in names}
        return active.get(self._owners.get(name, ""))

    def handle(self, message: dict[str, Any], sync: bool = False) -> None:
        try:
            self._dispatch(message, sync)
        except Exception as error:  # noqa: BLE001 — błąd obsługi jednego komunikatu nie kończy procesu serwera
            print(f"Danaco: błąd obsługi {message.get('method')}: {error.__class__.__name__}: {error}", file=sys.stderr)
            if message.get("id") is not None:
                self.respond(message.get("id"), error={"code": -32603, "message": f"ERR internal: {error.__class__.__name__}"})

    def serve(self) -> None:
        mcp_environment.restart_with_allowed_environment()
        mcp_environment.ensure_session_directory()
        _install_session_hooks()
        for program in programs():
            if program.setup is not None:
                try:
                    program.setup()
                except Exception as error:  # noqa: BLE001 — błąd przygotowania jednego programu nie zatrzymuje serwera
                    print(f"Danaco: program {program.key}: setup nie powiódł się: {error.__class__.__name__}: {error}", file=sys.stderr)
        from danaco_core import preview
        preview.register_resource()
        self.check_names()
        super().serve()


_REPORTED: set[str] = set()


def _report_once(text: str) -> None:
    if text not in _REPORTED:
        _REPORTED.add(text)
        print(f"Danaco: pominięto narzędzie: {text}", file=sys.stderr)


def _reload_programs() -> None:
    """Przeładowanie stanu programów zależnego od plików (na przykład przydział programów), gdy serwer programu to obsługuje."""
    for program in programs():
        reload = getattr(program.server, "reload_assignment", None)
        if callable(reload):
            try:
                reload()
            except Exception:  # noqa: BLE001 — przeładowanie jest próbą; błąd zostawia dotychczasowy stan
                pass


def _install_session_hooks() -> None:
    """Pulpit sesji i widok statusu czytają moduły programów pod nazwami z rejestru (zamiast nazw płaskiego układu źródłowego)."""
    from danaco_core import session_summary
    session_summary.READER_MODULES.update(readers())


def dump_tools_list() -> str:
    """Zwraca `tools/list` w postaci JSON (dla `services/server/src/check_tool_names.py` i testów integracyjnych)."""
    server = AggregateServer("check")
    return json.dumps(server.tools_list(), ensure_ascii=False, indent=1)


def main_exit(error: BaseException) -> None:
    print(f"Serwer Danaco nie wystartował: {error}", file=sys.stderr)
    raise SystemExit(2)

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
