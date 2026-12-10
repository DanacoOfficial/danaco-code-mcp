# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           packages/core/src/danaco_core/mcp_tool_calls.py
# Responsibility:   Wywołanie narzędzia serwera MCP: argumenty, uprawnienia, odłączenie, koperta wyniku i odpowiedź.
# Dependencies:     packages/core/src/danaco_core/mcp_settings.py, packages/core/src/danaco_core/mcp_arguments.py, packages/core/src/danaco_core/mcp_overflow.py, packages/core/src/danaco_core/mcp_render.py, packages/core/src/danaco_core/mcp_tool_types.py, packages/core/src/danaco_core/mcp_call_state.py
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Wywołanie narzędzia serwera MCP: argumenty, uprawnienia, odłączenie, koperta wyniku i odpowiedź.

Klasa `ToolCalls` jest klasą bazową `mcp_core.Server` i obsługuje oba rodzaje narzędzi: krotkowe (LEGACY) i `ToolSpec`.
Metody wyjścia (`respond`, `_send`, `error_result`) dostarcza klasa `Server`.
"""
from __future__ import annotations

import json
import secrets
import threading
import time
from typing import Any

from danaco_core import activity
from danaco_core import cache
from danaco_core import mcp_detach
from danaco_core import mcp_guard
from danaco_core import mcp_notify
from danaco_core import results_output
from danaco_core import session_summary
from danaco_core.mcp_arguments import choice_argument, number_argument
from danaco_core.mcp_call_state import (_Call, _as_result, _call_response, _default_target, _envelope_data, _final_text, _log_event,
                                        _mask_result, _settle_status, _stamp_result, _unexpected_error)
from danaco_core.mcp_overflow import append_result_links, begin_links
from danaco_core.mcp_render import lint_text
from danaco_core.mcp_settings import (ERROR_CODES, SEEN_LIMIT, ArgumentError, ToolError, allowed_tools,
                                      area_enabled, detach_after_s, mask_results_enabled, session_id, setting, structured_output)
from danaco_core.mcp_tool_types import ENVELOPE_PROPERTIES, LEVEL_ORDER, Context, ToolSpec, schema_level, select_fields


class ToolCalls:
    """Klasa obsługuje wywołanie narzędzia: argumenty, uprawnienia, odłączenie, kopertę wyniku i odpowiedź."""

    def call_tool(self, id_: Any, name: str, arg: dict[str, Any]) -> None:
        """Metoda wykonuje wywołanie narzędzia; po DANACO_CODE_MCP_CORE_DETACH_AFTER_S sekundach przenosi je w tło jako zadanie job-N."""
        session_summary.set_server(self.name)  # Proces z kilkoma serwerami (testy) podpisuje pulpit nazwą serwera bieżącego wywołania.
        progress = mcp_notify.current()
        delay = detach_after_s()
        opened = mcp_detach.open(id_, name, delay, lambda tool, handle: self._deliver_detached(id_, tool, handle, delay, progress),
                                 lambda: mcp_notify.cancel(id_))
        try:
            self._call_tool(id_, name, arg)
        finally:
            if opened:
                mcp_detach.close(id_)

    def _deliver_detached(self, id_: Any, tool: str, handle: mcp_detach.Handle, delay: float, progress: Any) -> None:
        """Odpowiedź klientowi po przeniesieniu wywołania w tło; powiadomienia postępu zamkniętego żądania są wstrzymywane."""
        if progress is not None:
            with progress.lock:
                progress.closed = True
        if mcp_notify.response_suppressed(id_):
            return
        text = mcp_detach.detached_notice(tool, handle.job_id, delay)
        result = {"content": [{"type": "text", "text": text}], "isError": False}
        self._send({"jsonrpc": "2.0", "id": id_, "result": _stamp_result(result)})

    def _call_tool(self, id_: Any, name: str, arg: dict[str, Any]) -> None:
        """Metoda sprawdza bramkę konta i kieruje wywołanie do narzędzia `ToolSpec` albo krotkowego; każdy błąd wraca jako wynik z błędem."""
        if self.gate is not None:
            refusal = self.gate(name)
            if refusal:
                self.error_result(id_, refusal)
                return
        try:
            entry = self._tools()[name]
            if isinstance(entry, ToolSpec):
                self._call_spec(id_, entry, arg)
            else:
                self._call_legacy(id_, name, entry, arg)
        except ArgumentError as error:
            self.error_result(id_, f"Błąd argumentów: {error}")
        except self.known_errors as error:
            self.error_result(id_, f"Błąd: {error}")
        except Exception as error:  # noqa: BLE001 — granica narzędzia: dowolny błąd wraca do modelu jako wynik, serwer działa dalej
            self.error_result(id_, f"Błąd: {error.__class__.__name__}: {error}")

    def _call_legacy(self, id_: Any, name: str, entry: tuple[Any, ...], arg: dict[str, Any]) -> None:
        """Metoda wykonuje narzędzie krotkowe: sprawdza pola wejścia, wywołuje obsługę i wysyła odpowiedź; obce pole daje ArgumentError."""
        if not isinstance(arg, dict):
            raise ArgumentError("Argumenty narzędzia muszą być obiektem JSON.")
        handler, _, _, input_schema, _, _ = entry
        unknown = sorted(set(arg) - set(input_schema["properties"]))
        if unknown:
            raise ArgumentError(f"Pola {', '.join(unknown)} nie należą do narzędzia. Dozwolone pola: "
                                f"{', '.join(input_schema['properties']) or 'brak'}.")
        begin_links()
        result = handler(arg)
        if name in self.lint_tools:  # Tekst całkowicie sporządzony przez serwer: naruszenia trafiają do dziennika bezpieczeństwa.
            problems = lint_text(result[0] if isinstance(result, tuple) else result)
            if problems:
                mcp_guard.audit({"event": "lint", "tool": name, "violations": problems})
        if isinstance(result, tuple):
            self._respond_pair(id_, name, result)
        else:
            content: list[dict[str, Any]] = [{"type": "text", "text": result}]
            append_result_links(content)
            self.respond(id_, {"content": content, "isError": False})

    @staticmethod
    def _pair_extras(data: Any) -> tuple[Any, Any, Any, Any]:
        """Metoda oddziela od danych krotki klucze rdzenia i zwraca (dane, odnośniki `links`, bloki `content_blocks`, pola `log_extra`)."""
        if not isinstance(data, dict):
            return data, None, None, None
        extras = ("links", "content_blocks", "log_extra")
        return {key: value for key, value in data.items() if key not in extras}, *(data.get(key) for key in extras)

    def _respond_pair(self, id_: Any, name: str, result: tuple[str, dict[str, Any]]) -> None:
        """Metoda wysyła odpowiedź narzędzia krotkowego `(tekst, dane)`.

        Klucz `links` danych (lista elementów `ToolResult.links`) niesie odnośniki do plików wyniku i nie trafia do `structuredContent`
        ani do dziennika. Bloki `content_blocks` występują po tekście i przed odnośnikami, a pola `log_extra` trafiają tylko
        do `structured.jsonl`.
        """
        text, raw = result
        data, links, blocks, log_extra = self._pair_extras(raw)
        failed = bool(self.is_error(data)) if self.is_error else False
        message: dict[str, Any] = {"content": [{"type": "text", "text": text}]}
        if isinstance(blocks, list) and not failed:
            message["content"].extend(blocks)
        if structured_output():
            message["structuredContent"] = data  # Schematy wyniku narzędzi tego rodzaju są stałe; oznaczenie niesie `_meta.danaco`.
        message["isError"] = failed
        append_result_links(message["content"], links if isinstance(links, list) else None, failed)
        logged = {**data, **log_extra} if isinstance(data, dict) and isinstance(log_extra, dict) else data
        activity.record_structured(session_id(), str(id_), name, logged, "error" if failed else "ok")
        self.respond(id_, message)

    def _context(self, spec: ToolSpec, arg: dict[str, Any], request_id: str) -> Context:
        """Metoda zwraca kontekst wywołania z pól wspólnych i ustawień obszaru; złe pole daje ArgumentError."""
        area = self.area or "CORE"
        fields = self._fields_argument(spec, arg)
        verbosity = choice_argument(arg, "verbosity", ("quiet", "normal", "verbose"), "")
        fmt = choice_argument(arg, spec.format_key(), ("text", "json", "markdown", "compact"), "")
        meta = choice_argument(arg, "meta", ("none", "min", "full"), "")
        budget = number_argument(arg, "budget_tokens", 0, 0, 10**7) if arg.get("budget_tokens") is not None else None
        self._check_text_arguments(arg)
        return Context(self, spec, session_id(), request_id,
                       setting(area, "VERBOSITY", verbosity, "normal", choices=("quiet", "normal", "verbose")),
                       setting(area, "FORMAT", fmt, "text", choices=("text", "json", "markdown", "compact")),
                       setting(area, "META", meta, "min", choices=("none", "min", "full")), fields,
                       int(setting(area, "BUDGET_TOKENS", budget, 0, kind="int")), arg.get("unchanged_since") or "",
                       arg.get("cursor") or "", arg.get("save_to") or "", (arg.get("note") or "").strip())

    @staticmethod
    def _fields_argument(spec: ToolSpec, arg: dict[str, Any]) -> list[str] | None:
        """Metoda zwraca listę pól wyniku z pola `fields` albo None; zła lista daje ArgumentError.

        Pole własne narzędzia o nazwie `fields` nie wybiera pól wyniku rdzenia.
        """
        fields = None if "fields" in spec.properties else arg.get("fields")
        if fields is not None and (not isinstance(fields, list) or not all(isinstance(f, str) and f for f in fields)):
            raise ArgumentError("Pole fields musi być listą niepustych nazw pól.")
        return fields

    @staticmethod
    def _check_text_arguments(arg: dict[str, Any]) -> None:
        """Metoda sprawdza pola tekstowe rdzenia `unchanged_since`, `cursor`, `save_to` i `note` (do 160 znaków); złe pole daje ArgumentError."""
        for key in ("unchanged_since", "cursor", "save_to"):
            if arg.get(key) is not None and not isinstance(arg[key], str):
                raise ArgumentError(f"Pole {key} musi być napisem.")
        note = arg.get("note")
        if note is not None and (not isinstance(note, str) or len(note) > 160):
            raise ArgumentError("Pole note musi być napisem do 160 znaków.")

    @staticmethod
    def _check_arguments(spec: ToolSpec, arg: dict[str, Any]) -> None:
        """Argumenty muszą być obiektem z polami narzędzia dostępnymi na bieżącym poziomie schematu."""
        if not isinstance(arg, dict):
            raise ArgumentError("Argumenty narzędzia muszą być obiektem JSON.")
        unknown = sorted(set(arg) - set(spec.all_properties()))
        if unknown:
            raise ArgumentError(f"Pola {', '.join(unknown)} nie należą do narzędzia. Dozwolone pola: "
                                f"{', '.join(spec.input_schema()['properties']) or 'brak'}.")
        level = schema_level()
        beyond = [k for k in arg if spec.field_level(k) not in LEVEL_ORDER[level]]
        if beyond:
            needed = "full" if any(spec.field_level(k) == "F" for k in beyond) else "standard"
            raise ToolError("invalid_argument", f"Pole {', '.join(beyond)} jest dostępne na poziomie {needed} "
                                                "(DANACO_CODE_MCP_CORE_SCHEMA_LEVEL).", "Użyj pól widocznych w schemacie narzędzia.")

    def _check_enabled(self, spec: ToolSpec) -> None:
        """Obszar narzędzia i samo narzędzie muszą być dozwolone dla konta."""
        if self.area and not area_enabled(self.area):
            raise ToolError("disabled", f"Obszar {self.area.lower()} jest wyłączony (DANACO_CODE_MCP_{self.area}_ENABLED=0).")
        allowed = allowed_tools(self.area) if self.area else None
        if allowed is not None and spec.name not in allowed and spec.short not in allowed:
            raise ToolError("disabled", f"Narzędzie {spec.name} jest wyłączone dla konta "
                                        f"(DANACO_CODE_MCP_{self.area}_TOOLS_ALLOWED: {', '.join(allowed)}).", "Nie należy szukać obejścia.")

    def _start_timer(self, call: _Call) -> threading.Timer | None:
        """Zgłasza zdarzenie „w toku” dla długich operacji (exec, net) po `ACTIVITY_VIEW_START_AFTER_MS`."""
        delay = int(setting("CORE", "ACTIVITY_VIEW_START_AFTER_MS", default=2000, kind="int"))
        if call.spec.kind not in ("exec", "net") or not activity.view_enabled() or delay <= 0:
            return None
        timer = threading.Timer(delay / 1000, self._emit_start, args=(call.spec, call.arg, call.session, call.corr))
        timer.daemon = True
        timer.start()
        return timer

    def _call_spec(self, id_: Any, spec: ToolSpec, arg: dict[str, Any]) -> None:
        """Metoda wykonuje narzędzie `ToolSpec`: sprawdza argumenty i uprawnienia, wywołuje obsługę, mapuje błędy i wysyła kopertę wyniku."""
        started = time.time()
        begin_links()
        call = _Call(spec, arg if isinstance(arg, dict) else {}, str(id_), session_id(), secrets.token_hex(4))  # Błąd argumentów zgłasza _check_arguments.
        timer: threading.Timer | None = None
        try:
            self._check_arguments(spec, arg)
            self._check_enabled(spec)
            call.ctx = self._context(spec, arg, call.request_id)
            timer = self._start_timer(call)
            call.result = _as_result(spec.handler(arg, call.ctx))
            if spec.mask_output and mask_results_enabled():
                _mask_result(spec.name, call.result)
        except ToolError as caught:
            call.error, call.status = {"code": caught.code, "message": caught.message, "hint": caught.hint}, "error"
        except ArgumentError as caught:
            call.error, call.status = {"code": "invalid_argument", "message": str(caught), "hint": ""}, "error"
        except Exception as caught:  # noqa: BLE001 — granica narzędzia: obsługa może zgłosić dowolny wyjątek, wynik niesie kod błędu
            call.error, call.status = _unexpected_error(caught), "error"
        finally:
            if timer is not None:
                timer.cancel()
        call.elapsed = int((time.time() - started) * 1000)
        self.respond(id_, self._build_response(call))

    def _emit_start(self, spec: ToolSpec, arg: dict[str, Any], session: str, corr: str) -> None:
        """Metoda zapisuje w dzienniku aktywności zdarzenie „w toku” długiej operacji."""
        target = spec.target(arg) if spec.target else _default_target(arg)
        activity.record(activity.make_event(session, spec.name, spec.kind, "running", target, "Operacja w toku", phase="start", corr=corr))

    # Poniżej leżą metody budowy odpowiedzi narzędzia nowego typu.
    def _build_response(self, call: _Call) -> dict[str, Any]:
        """Metoda składa odpowiedź MCP wywołania: kopertę, status zdarzenia, tekst i odnośniki."""
        strict = bool(setting("CORE", "CLEAN_STRICT", default=True, kind="bool"))
        self._fill_envelope(call, strict)
        _settle_status(call)
        return self._compose(call, strict)

    def _fill_envelope(self, call: _Call, strict: bool) -> None:
        """Uzupełnia kopertę wyniku: `ok`, dane, `etag`, kursor, błąd, odpowiedź „bez zmian”, zapis `save_to` i wybór pól."""
        result = call.result
        call.env = {"ok": not call.failed}
        data = _envelope_data(call.spec, result, strict)
        call.etag = result.etag
        if call.error:
            call.env["error"] = {k: v for k, v in call.error.items() if v}
            if setting("CORE", "ERRORS", default="compact", choices=("compact", "verbose")) == "compact":
                call.env["error"].pop("detail", None)  # Nazwa klasy wyjątku pozostaje tylko w trybie verbose.
            return
        call.env.update(data)
        if call.etag:
            call.env["etag"] = call.etag
        if result.next_cursor:
            call.env["next_cursor"] = result.next_cursor
        self._apply_dedupe_and_save(call)
        ctx = call.ctx
        if call.env.get("ok") and ctx and ctx.fields and not call.env.get("unchanged") and not result.saved:
            self._select(call, ctx.fields)

    def _apply_dedupe_and_save(self, call: _Call) -> None:
        """Metoda zamienia wynik zgodny z etagiem na odpowiedź „bez zmian” albo zapisuje tekst wyniku w pliku `save_to`."""
        result, ctx = call.result, call.ctx
        dedupe = setting("CORE", "DEDUPE", default="explicit", choices=("off", "explicit", "auto"))
        claimed = ctx.unchanged_since if ctx else ""
        auto = self._auto_dedupe(call, dedupe, claimed)
        if call.etag and dedupe != "off" and not result.is_error and (auto or cache.is_unchanged(claimed, call.etag)):
            call.env = {"ok": True, "unchanged": True, "etag": call.etag}
            call.status = "unchanged"
            result.text = result.confirm = result.markdown = None
            result.control = []
        elif ctx and ctx.save_to and result.text is not None and result.allow_save:
            self._save_result(call, ctx)

    def _auto_dedupe(self, call: _Call, dedupe: str, claimed: str) -> bool:
        """Tryb `auto`: ten sam wynik wydany w oknie czasu dostaje odpowiedź „bez zmian”, o ile wywołujący nie podał etagu."""
        if not (call.etag and dedupe == "auto" and claimed != "none"):
            return False
        key = (call.spec.name, json.dumps(call.arg, sort_keys=True, default=str))
        window = int(setting("CORE", "DEDUPE_WINDOW_S", default=600, kind="int"))
        auto = self._remember_seen(key, call.etag, window) and not claimed
        if auto:
            call.result.hint = "Treść wydano wcześniej w tej sesji; unchanged_since=none wymusza ponowne podanie."
        return auto

    def _save_result(self, call: _Call, ctx: Context) -> None:
        """Metoda zapisuje tekst wyniku w pliku `save_to` i zostawia w kopercie tylko ścieżkę; błąd zapisu zamienia na błąd wyniku."""
        try:
            call.result.saved = results_output.save_text(call.result.text or "", ctx.save_to, call.session, call.spec.name,
                                                         full_preview=ctx.verbosity == "verbose")
        except (results_output.SaveError, mcp_guard.PolicyDenied, OSError) as caught:
            code = getattr(caught, "code", "invalid_argument")
            call.error = {"code": code if code in ERROR_CODES else "invalid_argument", "message": str(caught), "hint": ""}
            call.env = {"ok": False, "error": call.error}
            call.status = "error"
            return
        call.env["saved_to"] = call.result.saved["saved_to"]
        for key in list(call.env):
            if key not in ("ok", "saved_to", "etag", "next_cursor"):
                call.env.pop(key)

    def _select(self, call: _Call, fields: list[str]) -> None:
        """Metoda zostawia w kopercie pola wybrane przez `fields`; nieznane pole zamienia na błąd wyniku."""
        try:
            call.env = select_fields(call.env, fields, {**ENVELOPE_PROPERTIES, **call.spec.result_properties})
        except ToolError as caught:
            call.error = {"code": caught.code, "message": caught.message, "hint": caught.hint}
            call.env, call.status = {"ok": False, "error": call.error}, "error"

    def _compose(self, call: _Call, strict: bool) -> dict[str, Any]:
        """Buduje tekst, `meta`, zdarzenie dziennika i odpowiedź MCP na podstawie gotowej koperty."""
        result, ctx, env, error = call.result, call.ctx, call.env, call.error
        digest = result.digest or activity.digest_for(call.spec.name, {**(result.data or {}), **({"error": error} if error else {})},
                                                      call.status, ctx.note if ctx else "")
        if digest and not (ctx and ctx.fields) and not result.saved:
            env["digest"] = digest
        text, limits, truncated = _final_text(call, strict)
        if (ctx.meta if ctx else "min") != "none":
            env["meta"] = self._meta(call, truncated, limits, text)
        event = _log_event(call, digest, truncated)
        if activity.view_enabled():
            event = activity.record(event)
            env["activity"] = event
        return _call_response(call, text, event)

    def _remember_seen(self, key: tuple[str, str], etag: str, window: int) -> bool:
        """Zapamiętuje wydany wynik (najwyżej SEEN_LIMIT wpisów, starsze niż okno usuwane); zwraca, czy ten sam wynik był w oknie."""
        now = time.time()
        with self._seen_lock:
            previous = self._seen.pop(key, None)
            for old in [k for k, v in self._seen.items() if now - v[1] > window]:
                del self._seen[old]
            self._seen[key] = (etag, now)
            while len(self._seen) > SEEN_LIMIT:
                self._seen.popitem(last=False)
        return bool(previous and previous[0] == etag and now - previous[1] <= window)

    def _meta(self, call: _Call, truncated: bool, limits: list[str], text: str) -> dict[str, Any]:
        """Metoda zwraca pole `meta` koperty: czas, etag i ucięcie, a przy meta=full także wersję, rozmiar i trafione limity."""
        result, ctx = call.result, call.ctx
        meta: dict[str, Any] = {"tool": call.spec.name, "elapsed_ms": call.elapsed, "cached": result.cached, "truncated": truncated}
        if call.etag:
            meta["etag"] = call.etag
        if ctx and ctx.meta == "full":
            meta.update({"version": self.version, "request_id": call.request_id, "session": call.session,
                         "bytes_out": len(text.encode("utf-8")), "est_tokens": len(text) // 4, "limits_hit": limits,
                         "hidden_by_policy": result.hidden_by_policy})
            if setting("CORE", "SAVINGS_STATS", default=True, kind="bool"):
                meta["saved_tokens_est"] = result.saved_tokens_est
        return meta

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
