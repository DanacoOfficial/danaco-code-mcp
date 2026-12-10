# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           packages/core/src/danaco_core/mcp_core.py
# Responsibility:   Wspólny rdzeń serwerów MCP Danaco (stdio, JSON-RPC 2.0, tylko biblioteka standardowa).
# Dependencies:     packages/core/src/danaco_core/mcp_settings.py, packages/core/src/danaco_core/mcp_arguments.py, packages/core/src/danaco_core/mcp_overflow.py, packages/core/src/danaco_core/mcp_render.py, packages/core/src/danaco_core/mcp_tool_types.py, packages/core/src/danaco_core/mcp_call_state.py, packages/core/src/danaco_core/mcp_tool_calls.py
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Wspólny rdzeń serwerów MCP Danaco (stdio, JSON-RPC 2.0, tylko biblioteka standardowa).

Rdzeń zastępuje powielony kod `danaco-agents-mcp.py` i `danaco-programs-mcp.py` (protokół, wątek na wywołanie, `OUTPUT_LOCK`,
walidacja argumentów, przelew wyniku do pliku, filtr narzędzi konta) i dodaje typ `ToolSpec` dla kolejnych serwerów narzędzi.

Dwa rodzaje narzędzi w jednym `Server`:
- LEGACY — krotka `(obsługa, tytuł, opis, schemat, adnotacje, schemat wyniku)`; schemat i odpowiedzi są przekazywane bez zmian,
  więc `tools/list` istniejących serwerów pozostaje identyczny bajt w bajt;
- `ToolSpec` — narzędzie nowego typu: rdzeń wstrzykuje pola wspólne (verbosity, fields, format, meta, budget_tokens,
  unchanged_since, cursor, save_to, note) według macierzy `COMMON_MATRIX` i poziomu schematu `DANACO_CODE_MCP_CORE_SCHEMA_LEVEL`
  (basic|standard|full), buduje wspólną kopertę wyniku (`outputSchema`, wymagane tylko `ok`), renderuje tekst deterministycznie
  (`render_text`: text|json|markdown|compact, `quiet`, `verbose`, `TEXT_MODE`), liczy `etag`/„bez zmian”, zapisuje `save_to`,
  mierzy czas, składa `meta`, zapisuje zdarzenie w dzienniku aktywności (`activity.record`) i mapuje błędy na zwarte
  `{code, message, hint}` z zamkniętej listy `ERROR_CODES`.

Odnośniki do plików wyniku: po bloku tekstowym i blokach obrazu odpowiedź bez błędu niesie bloki `resource_link` (`ToolResult.links`,
odnośniki rdzenia do pliku nadwyżki i pliku `save_to`; `DANACO_CODE_MCP_CORE_RESULT_LINKS`, `DANACO_CODE_MCP_CORE_RESULT_LINKS_MAX`). Bloki nie wchodzą do
koperty, `structured.jsonl` ani dziennika aktywności; serwery krotkowe przekazują je kluczem `links` danych albo przez `add_call_link`.

Hierarchia ustawień (`setting`): pole wywołania > `DANACO_CODE_MCP_<OBSZAR>_<PARAMETR>` > `DANACO_CODE_MCP_CORE_<PARAMETR>` > domyślna.
Przełączniki obszarów: `DANACO_CODE_MCP_<OBSZAR>_ENABLED` (obszary FILES, SHELL, WEB, TASKS, CORE; domyślnie 1).

Moduł zawiera klasę `Server` (protokół JSON-RPC, wątek na wywołanie, zamknięcie serwera) i udostępnia nazwy modułów `mcp_settings`,
`mcp_arguments`, `mcp_overflow`, `mcp_render`, `mcp_tool_types`, `mcp_call_state` i `mcp_tool_calls`.
"""
from __future__ import annotations

import collections
import importlib
import json
import os
import sys
import threading
import time
from collections.abc import Callable
from typing import Any, Unpack

from danaco_core import cache
from danaco_core import mcp_detach
from danaco_core import mcp_environment
from danaco_core import mcp_guard
from danaco_core import mcp_notify
from danaco_core import results_output  # noqa: F401 — moduł udostępniany przez mcp_core (mcp_resources)
from danaco_core import session_summary
from danaco_core.mcp_call_state import _stamp_result
from danaco_core.mcp_settings import (AREAS, ArgumentError, DANACO_META, DEFAULT_MARKERS, DEFAULT_OVERFLOW_DIR, DENIED_CODES,  # noqa: F401 — nazwy udostępniane przez mcp_core
                                      DESCRIPTION_MAX_CHARS, DESCRIPTION_SECTIONS, ERROR_CODES, LIMIT_CODES, MARK_FULL, MARK_MODEL,
                                      MARK_SHORT, OUTPUT_LOCK, OVERFLOW_KEEP_S, READ_TOOL, RESERVED_KEYS, RESULT_LIMIT, SEEN_LIMIT,
                                      TOOL_THREADS, ToolError, allowed_tools, area_enabled, description_language, description_problems,
                                      detach_after_s, host_background_s, mask_results_enabled, read_tool_hint, result_limit, session_id, setting, stamp_text,
                                      strip_mark, structured_output)
from danaco_core.mcp_arguments import boolean_argument, choice_argument, integer_argument, number_argument, schema, text_argument  # noqa: F401 — nazwy udostępniane przez mcp_core
from danaco_core.mcp_overflow import (LINK_DESCRIPTION_MAX, RESOURCE_METHODS, _prune_overflow, _resource_registered, add_call_link,  # noqa: F401 — nazwy udostępniane przez mcp_core
                                      append_result_links, begin_links, deliver, finalize_text, link_item, note_link, overflow_dir,
                                      resources_enabled, result_link_blocks, result_links_enabled, store_overflow, take_links)
from danaco_core.mcp_render import kv_value, lint_text, render_json, render_pairs, render_rows, render_text, sanitize, scrub  # noqa: F401 — nazwy udostępniane przez mcp_core
from danaco_core.mcp_tool_types import (COMMON_FIELDS, COMMON_LEVELS, COMMON_MATRIX, Context, ECHO_FIELDS, ENVELOPE_PROPERTIES, LEVEL_ORDER,  # noqa: F401 — nazwy udostępniane przez mcp_core
                                        ToolResult, ToolSpec, check_against_schema, schema_level, select_fields, short_name)
from danaco_core.mcp_call_state import ServerOptions
from danaco_core.mcp_tool_calls import ToolCalls

sys.dont_write_bytecode = True
SHUTDOWN_GRACE_S = 5.0  # Stała określa czas oczekiwania na trwające wywołania po zamknięciu wejścia.
MAX_PARALLEL_CALLS = 64  # Stała ogranicza liczbę wywołań narzędzi naraz (wątek na wywołanie).


class Server(ToolCalls):
    """Klasa realizuje serwer MCP po stdio: protokół, wątek na wywołanie, serializację wyjścia i wywołanie narzędzi obu rodzajów."""

    def __init__(self, name: str, version: str, tools: Callable[[], dict[str, Any]],
                 instructions: str | Callable[[], str], **options: Unpack[ServerOptions]) -> None:
        unknown = set(options) - set(ServerOptions.__annotations__)
        if unknown:
            raise TypeError(f"Nieznane argumenty Server: {', '.join(sorted(unknown))}.")
        self.name, self.version, self._tools, self._instructions = name, version, tools, instructions
        self._names, self.area = options.get("names"), options.get("area")
        self.gate, self.is_error = options.get("gate"), options.get("is_error")
        self.known_errors, self._emit = options.get("known_errors", ()), options.get("emit")
        self.lint_tools = tuple(options.get("lint_tools", ()))
        self.snapshots = cache.SnapshotStore()
        self.content_cache = cache.ContentCache()
        self._seen: collections.OrderedDict[tuple[str, str], tuple[str, float]] = collections.OrderedDict()
        self._seen_lock = threading.Lock()
        self.log_level: str | None = None  # Poziom z `logging/setLevel` (ma pierwszeństwo nad DANACO_CODE_MCP_CORE_LOG_NOTIFY_LEVEL).
        session_summary.set_server(name)

    # Poniżej leżą metody wyjścia.
    def respond(self, id_: Any, result: dict[str, Any] | None = None, error: dict[str, Any] | None = None) -> None:
        if id_ is not None and mcp_detach.capture(id_, result, error):
            return  # Wywołanie przeniesione w tło: odpowiedź trafiła do zadania job-N.
        if id_ is not None and mcp_notify.response_suppressed(id_):
            return  # Wywołanie anulowane przez klienta (notifications/cancelled): odpowiedź nie jest wysyłana.
        message: dict[str, Any] = {"jsonrpc": "2.0", "id": id_}
        if error:
            message["error"] = error
        else:
            message["result"] = _stamp_result(result)
        mcp_notify.response_started(id_)
        self._send(message)

    def _send(self, message: dict[str, Any]) -> None:
        """To jedyna ścieżka zapisu komunikatu JSON-RPC na wyjście (odpowiedzi i powiadomienia); działa pod `OUTPUT_LOCK`."""
        if self._emit:
            self._emit(message)
            return
        line = json.dumps(message, ensure_ascii=False)
        try:
            line.encode("utf-8")
        except UnicodeEncodeError:  # Znaki zastępcze (bajty spoza UTF-8) nie mają postaci UTF-8; zapis \uXXXX jest poprawnym JSON.
            line = json.dumps(message)
        with OUTPUT_LOCK:
            sys.stdout.write(line + "\n")
            sys.stdout.flush()

    def error_result(self, id_: Any, text: str) -> None:
        self.respond(id_, {"content": [{"type": "text", "text": text}], "isError": True})

    # Poniżej leżą metody listy narzędzi.
    def tool_names(self) -> list[str]:
        return list(self._names) if self._names is not None else list(self._tools())

    def tools_list(self) -> list[dict[str, Any]]:
        result: list[dict[str, Any]] = []
        for name, entry in self._tools().items():
            if isinstance(entry, ToolSpec):
                result.append(entry.definition())
                continue
            _, title, description, input_schema, annotations, output_schema = entry
            tool: dict[str, Any] = {"name": name, "title": title, "description": description, "inputSchema": input_schema,
                    "annotations": {"title": title, **annotations}}
            if output_schema and structured_output():
                tool["outputSchema"] = output_schema
            result.append(tool)
        return result

    # Poniżej leżą metody protokołu.
    def handle(self, message: dict[str, Any], sync: bool = False) -> None:
        method, id_ = message.get("method"), message.get("id")
        if id_ is None:
            if method == "notifications/cancelled" and isinstance(message.get("params"), dict):
                mcp_notify.cancel(message["params"].get("requestId"))
            return  # Powiadomienia (notifications/initialized, cancelled) nie mają odpowiedzi.
        params = message.get("params") or {}
        if not isinstance(params, dict):
            self.respond(id_, error={"code": -32602, "message": "Pole params musi być obiektem."})
        elif method == "initialize":
            self._initialize(id_, params)
        elif method == "ping":
            self.respond(id_, {})
        elif method == "logging/setLevel":
            self._set_level(id_, params)
        elif method == "tools/list":
            self.respond(id_, {"tools": self.tools_list()})
        elif method == "tools/call":
            self._tools_call(id_, params, sync)
        elif method in RESOURCE_METHODS and resources_enabled():
            self._resources_call(id_, str(method), params, sync)
        else:
            self.respond(id_, error={"code": -32601, "message": f"Nieobsługiwana metoda: {method}"})

    def _initialize(self, id_: Any, params: dict[str, Any]) -> None:
        version = params.get("protocolVersion") or "2025-06-18"
        instructions = self._instructions() if callable(self._instructions) else self._instructions
        capabilities: dict[str, Any] = {"tools": {"listChanged": False}}
        if mcp_notify.channel_enabled():
            capabilities["logging"] = {}
        mcp_notify.attach(self._send, mcp_guard.mask)
        if resources_enabled():
            capabilities["resources"] = {"subscribe": True, "listChanged": True}
        self.respond(id_, {"protocolVersion": version, "capabilities": capabilities,
                           "serverInfo": {"name": self.name, "version": self.version}, "instructions": instructions})

    # Poniżej leżą metody zasobów MCP (moduł mcp_resources ładuje się dopiero przy użyciu).
    def _attach_resources(self) -> Any:
        """Zwraca moduł `mcp_resources` związany z wysyłką tego serwera, z zarejestrowanymi zasobami rdzenia; operacja jest idempotentna."""
        module = importlib.import_module("danaco_core.mcp_resources")
        module.bind(self._send)
        module.register_core()
        return module

    def _resources_call(self, id_: Any, method: str, params: dict[str, Any], sync: bool) -> None:
        """Metody wykazów i subskrypcji (krótkie) działają w wątku głównym; odczyt zasobu działa w wątku na żądanie jak `tools/call`
        (odczyt pliku do 1 MiB, zapis zdarzenia aktywności i odświeżenie pulpitu mogą trwać)."""
        try:
            module = self._attach_resources()
        except Exception as error:  # noqa: BLE001 — granica metody: błąd ładowania modułu wraca jako błąd JSON-RPC
            self.respond(id_, error={"code": -32603, "message": f"ERR internal: {error.__class__.__name__}"})
            return
        if method != "resources/read" or sync:
            self._resources_dispatch(module, id_, method, params)
            return
        thread = threading.Thread(target=self._resources_dispatch, args=(module, id_, method, params), daemon=True)
        TOOL_THREADS[:] = [t for t in TOOL_THREADS if t.is_alive()]
        if len(TOOL_THREADS) >= MAX_PARALLEL_CALLS:
            self.respond(id_, error={"code": -32603, "message": f"ERR limit: Zbyt wiele równoległych wywołań ({MAX_PARALLEL_CALLS})."})
            return
        TOOL_THREADS.append(thread)
        thread.start()

    def _resources_dispatch(self, module: Any, id_: Any, method: str, params: dict[str, Any]) -> None:
        try:
            if method == "resources/list":
                result: dict[str, Any] = {"resources": module.list_resources()}
            elif method == "resources/templates/list":
                result = {"resourceTemplates": module.list_templates()}
            elif method == "resources/read":
                result = module.read(params.get("uri"))
            else:
                (module.subscribe if method == "resources/subscribe" else module.unsubscribe)(params.get("uri"))
                result = {}
        except module.ResourceError as error:
            self.respond(id_, error={"code": error.code, "message": error.message})
            return
        except Exception as error:  # noqa: BLE001 — granica metody: dowolny błąd dostawcy wraca jako błąd wewnętrzny, serwer działa dalej
            self.respond(id_, error={"code": -32603, "message": f"ERR internal: {error.__class__.__name__}"})
            return
        self.respond(id_, result)

    def _set_level(self, id_: Any, params: dict[str, Any]) -> None:
        """`logging/setLevel`: poziom trafia do `Server.log_level` i `mcp_notify`; nieznany poziom to błąd -32602."""
        level = params.get("level")
        if level not in mcp_notify.LEVELS:
            self.respond(id_, error={"code": -32602, "message": f"Nieznany poziom: {level}. Poziomy: {', '.join(mcp_notify.LEVELS)}."})
            return
        if mcp_notify.channel_enabled():
            self.log_level = level
            mcp_notify.set_level(level)
        self.respond(id_, {})

    def _tools_call(self, id_: Any, params: dict[str, Any], sync: bool) -> None:
        name = params.get("name")
        names = self.tool_names()
        if name not in names:
            self.respond(id_, error={"code": -32602, "message": f"Nieznane narzędzie: {name}. Narzędzia serwera: "
                                                               f"{', '.join(names)}."})
            return
        arguments = params.get("arguments") or {}
        meta = params.get("_meta")
        token = meta.get("progressToken") if isinstance(meta, dict) else None
        mcp_notify.register_call(id_)
        if sync:
            self._run_call(id_, name, arguments, token)
            return
        # Osobny wątek: jedna sesja z kilkoma agentami nie czeka na cudzy długi czas wywołania.
        thread = threading.Thread(target=self._run_call, args=(id_, name, arguments, token), daemon=True)
        TOOL_THREADS[:] = [t for t in TOOL_THREADS if t.is_alive()]
        if len(TOOL_THREADS) >= MAX_PARALLEL_CALLS:
            self.error_result(id_, f"ERR limit: Zbyt wiele równoległych wywołań ({MAX_PARALLEL_CALLS}).\nhint: Należy poczekać na zakończenie poprzednich.")
            return
        TOOL_THREADS.append(thread)
        thread.start()

    def _run_call(self, id_: Any, name: str, arguments: dict[str, Any], token: Any) -> None:
        """Obsługuje `tools/call` z kontekstem powiadomień postępu (`mcp_notify`); kontekst jest zamykany także po wyjątku."""
        mcp_notify.open_call(token, self._send, id_, self.area or "CORE")
        try:
            self.call_tool(id_, name, arguments)
        finally:
            mcp_notify.close_call()

    def serve(self) -> None:
        mcp_environment.restart_with_allowed_environment()
        mcp_environment.ensure_session_directory()  # DANACO_SESSION odtworzona z identyfikatora sesji, gdy launcher jej nie przekazał.
        if resources_enabled():
            self._attach_resources()  # Zasoby rdzenia rejestrowane przed `initialize`; odnośniki `danaco://` są emitowane tylko do nich.
        for line in sys.stdin:
            line = line.strip()
            if not line:
                continue
            try:
                message = json.loads(line)
            except ValueError:
                self.respond(None, error={"code": -32700, "message": "Niepoprawny JSON"})
                continue
            for item in (message if isinstance(message, list) else [message]):
                if isinstance(item, dict):
                    self.handle(item)
                else:
                    self.respond(None, error={"code": -32600, "message": "Komunikat JSON-RPC musi być obiektem."})
        mcp_notify.detach()
        self._finish_calls()

    @staticmethod
    def _finish_calls() -> None:
        """Po końcu wejścia czeka na trwające wywołania nie dłużej niż `SHUTDOWN_GRACE_S`; zawieszone kończy razem z procesem.

        Wątki demoniczne giną z procesem, więc odpowiedzi trwających wywołań nie są gubione, o ile mieszczą się w czasie."""
        registry = sys.modules.get("mcp_resources") or sys.modules.get("danaco_core.mcp_resources")
        if registry is not None:
            registry.close()  # Po zamknięciu wejścia nie wychodzą już powiadomienia o zasobach.
        deadline = time.monotonic() + SHUTDOWN_GRACE_S
        for thread in tuple(TOOL_THREADS):
            thread.join(max(0.0, deadline - time.monotonic()))
        session_summary.flush()  # Zapis końcowy pulpitu sesji przed wyjściem (krótki, mieści się w SHUTDOWN_GRACE_S).
        if any(thread.is_alive() for thread in TOOL_THREADS):
            sys.stdout.flush()
            sys.stderr.flush()
            os._exit(0)


# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
