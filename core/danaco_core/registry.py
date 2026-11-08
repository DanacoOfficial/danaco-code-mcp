# Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official
"""Rejestr programów i serwer zagregowany `Danaco` (taksonomia A.4, B.5).

Każdy program ma własny `mcp_core.Server` z dotychczasowymi opcjami (obszar, bramka, błędy znane, prompty) i deklaruje się przez
`ProgramInfo`. `AggregateServer` prowadzi jedną pętlę stdio: `initialize` składa zdolności i instrukcje programów, `tools/list` łączy
narzędzia po kontroli nazw, a `tools/call` i metody własne programu (np. `prompts/*`) przekazuje serwerowi programu-właściciela.
"""
from __future__ import annotations

import dataclasses
import json
import sys
import threading
from collections.abc import Callable
from typing import Any

from danaco_core import mcp_core, mcp_environment, mcp_notify, naming

RESOURCE_METHODS = mcp_core.RESOURCE_METHODS


@dataclasses.dataclass
class ProgramInfo:
    """Deklaracja programu monorepo dla serwera zagregowanego."""

    key: str                                   # klucz programu (`shell`, `files`…), także człon zmiennej `…_TOOLS_<KLUCZ>_ENABLED`
    title: str                                 # nazwa programu (`Danaco Shell`)
    server: Any                                # egzemplarz `mcp_core.Server` (albo podklasy) z narzędziami pod nazwami po zbudowaniu
    setup: Callable[[], None] | None = None    # rejestracja zasobów i stanu programu, wołana raz przed pętlą stdio
    readers: dict[str, str] = dataclasses.field(default_factory=dict)  # sekcja pulpitu -> moduł z `read_state` (session_summary)
    status_renderer: str = ""                  # moduł z `render_markdown(document)` dla zasobu `danaco://session/status`
    methods: tuple[str, ...] = ()              # dodatkowe metody JSON-RPC obsługiwane przez serwer programu (np. `prompts/list`)
    capabilities: dict[str, Any] = dataclasses.field(default_factory=dict)  # zdolności dokładane do odpowiedzi `initialize`
    area: str = ""                             # obszar ustawień; domyślnie klucz wielkimi literami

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
    """Jeden serwer MCP `Danaco` nad serwerami programów; kontrola nazw (B.5) przy starcie i przy każdym `tools/list`."""

    def __init__(self, version: str, instructions: str = "") -> None:
        super().__init__(naming.SERVER_NAME, version, self._merged_tools, self._merged_instructions)
        self._preamble = instructions

    def _merged_tools(self) -> dict[str, Any]:
        merged: dict[str, Any] = {}
        for program in programs():
            merged.update(program.server._tools())  # noqa: SLF001 — agregat czyta narzędzia programów tą samą drogą co ich serwery
        return merged

    def _merged_instructions(self) -> str:
        parts = [self._preamble] if self._preamble else []
        for program in programs():
            own = program.server._instructions  # noqa: SLF001
            text = own() if callable(own) else own
            if text:
                parts.append(f"## {program.title}\n{text.strip()}")
        return "\n\n".join(parts)

    def check_names(self) -> None:
        naming.require(names_by_program())

    def tool_names(self) -> list[str]:
        return [name for program in programs() for name in program.tool_names()]

    def tools_list(self) -> list[dict[str, Any]]:
        self.check_names()
        return [tool for program in programs() for tool in program.server.tools_list()]

    def _initialize(self, id_: Any, params: dict[str, Any]) -> None:
        version = params.get("protocolVersion") or "2025-06-18"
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

    def handle(self, message: dict[str, Any], sync: bool = False) -> None:
        method, id_ = message.get("method"), message.get("id")
        if id_ is not None and method == "tools/call":
            params = message.get("params") or {}
            target = owner(str(params.get("name", ""))) if isinstance(params, dict) else None
            if target is not None:
                target.server.handle(message, sync)
                return
        if id_ is not None and method == "logging/setLevel":
            for program in programs():
                program.server.log_level = (message.get("params") or {}).get("level")
        if id_ is not None and isinstance(method, str) and method not in RESOURCE_METHODS:
            for program in programs():
                if method in program.methods:
                    program.server.handle(message, sync)
                    return
        super().handle(message, sync)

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


def _install_session_hooks() -> None:
    """Pulpit sesji i widok statusu czytają moduły programów pod nazwami z rejestru (zamiast nazw płaskiego układu źródłowego)."""
    from danaco_core import session_summary
    session_summary.READER_MODULES.update(readers())


def dump_tools_list() -> str:
    """`tools/list` w postaci JSON (dla `build/naming_check.py` i testów integracyjnych)."""
    server = AggregateServer("check")
    return json.dumps(server.tools_list(), ensure_ascii=False, indent=1)


def main_exit(error: BaseException) -> None:
    print(f"Serwer Danaco nie wystartował: {error}", file=sys.stderr)
    raise SystemExit(2)
