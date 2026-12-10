# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           packages/core/src/danaco_core/mcp_call_state.py
# Responsibility:   Stan jednego wywołania narzędzia i składanie koperty odpowiedzi.
# Dependencies:     packages/core/src/danaco_core/mcp_settings.py, packages/core/src/danaco_core/mcp_overflow.py, packages/core/src/danaco_core/mcp_render.py, packages/core/src/danaco_core/mcp_tool_types.py
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Stan jednego wywołania narzędzia (`_Call`) i funkcje składania koperty odpowiedzi.

Funkcje modułu zamieniają wynik obsługi na `ToolResult`, mapują wyjątki na zwarte błędy `{code, message, hint}`, maskują
wartości chronione, dopasowują tekst do limitu i dokładają oznaczenie modelu do odpowiedzi.
"""
from __future__ import annotations

import collections
import dataclasses
import errno
from collections.abc import Callable
from typing import Any, TypedDict

from danaco_core import activity
from danaco_core import mcp_guard
from danaco_core.mcp_overflow import append_result_links, finalize_text
from danaco_core.mcp_render import lint_text, render_text, sanitize, scrub
from danaco_core.mcp_settings import (DANACO_META, DENIED_CODES, ERROR_CODES, LIMIT_CODES, RESERVED_KEYS, result_limit, setting, stamp_text,
                                      structured_output)
from danaco_core.mcp_tool_types import ECHO_FIELDS, Context, ToolResult, ToolSpec


class ServerOptions(TypedDict, total=False):
    """Klasa opisuje opcjonalne ustawienia `Server` (argumenty nazwane)."""

    names: list[str] | None
    area: str | None
    gate: Callable[[str], str | None] | None
    is_error: Callable[[dict[str, Any]], bool] | None
    known_errors: tuple[type[BaseException], ...]
    emit: Callable[[dict[str, Any]], None] | None
    lint_tools: tuple[str, ...]


@dataclasses.dataclass
class _Call:
    """Klasa przechowuje stan jednego wywołania narzędzia nowego typu i przekazuje go między etapami budowy odpowiedzi."""

    spec: ToolSpec
    arg: dict[str, Any]
    request_id: str
    session: str
    corr: str
    ctx: Context | None = None
    result: ToolResult = dataclasses.field(default_factory=ToolResult)
    error: dict[str, Any] | None = None
    status: str = "ok"
    elapsed: int = 0
    env: dict[str, Any] = dataclasses.field(default_factory=dict)
    etag: str = ""

    @property
    def failed(self) -> bool:
        return self.error is not None or self.result.is_error


def _as_result(produced: Any) -> ToolResult:
    """Zwraca wynik obsługi narzędzia jako `ToolResult`, ze znakami zastępczymi (nazwy plików spoza UTF-8) zamienionymi na `\\xNN`."""
    if isinstance(produced, ToolResult):
        result = produced
    elif isinstance(produced, str):
        result = ToolResult(text=produced)
    else:
        result = ToolResult(data=dict(produced or {}))
    for item in dataclasses.fields(result):
        value = getattr(result, item.name)
        if isinstance(value, (str, list, tuple, dict)):
            setattr(result, item.name, scrub(value))
    return result


_DISK_FULL_ERRORS = (errno.ENOSPC, errno.EDQUOT, errno.EROFS)


def _predictable_failure(caught: Exception) -> tuple[str, str, str] | None:
    """Funkcja zwraca krotkę (kod, komunikat, podpowiedź) dla niepowodzeń przewidywalnych w narzędziach plikowych.

    Przewidywalne są: brak uprawnień, brak miejsca na dysku (także limit przydziału i system plików tylko do odczytu) oraz zbyt
    głębokie zagnieżdżenie danych; dla innych wyjątków funkcja zwraca None.
    """
    if isinstance(caught, PermissionError):
        return "permission", "Brak uprawnień systemu plików do wykonania operacji.", "Sprawdź prawa do pliku i katalogu."
    if isinstance(caught, OSError) and caught.errno in _DISK_FULL_ERRORS:
        return "limit", "Brak miejsca na dysku, przekroczony przydział albo system plików tylko do odczytu.", "Zwolnij miejsce i powtórz wywołanie."
    if isinstance(caught, RecursionError):
        return "invalid_argument", "Dane są zagnieżdżone zbyt głęboko, aby je przetworzyć.", "Użyj płytszej struktury albo mniejszego pliku."
    return None


def _unexpected_error(caught: Exception) -> dict[str, Any]:
    """Funkcja zamienia wyjątek obsługi narzędzia na zwarty błąd `{code, message, hint, detail}`; nieznany wyjątek dostaje kod `internal`."""
    code = getattr(caught, "code", "")
    predictable = _predictable_failure(caught)
    if code in ERROR_CODES:
        error = {"code": code, "message": str(caught), "hint": getattr(caught, "hint", "")}
    elif predictable is not None:
        error = dict(zip(("code", "message", "hint"), predictable, strict=True))
    else:
        error = {"code": "internal", "message": f"{caught.__class__.__name__}: {caught}", "hint": ""}
    error["detail"] = caught.__class__.__name__
    return error


def _mask_value(value: Any, found: list[str]) -> Any:
    """Maskuje poświadczenia w napisach, listach i słownikach (rekurencyjnie); rodzaje zamaskowanych treści dopisuje do `found`."""
    if isinstance(value, str):
        masked, kinds = mcp_guard.mask_result(value)
        found.extend(kinds)
        return masked
    if isinstance(value, list):
        return [_mask_value(item, found) for item in value]
    if isinstance(value, dict):
        return {key: _mask_value(item, found) for key, item in value.items()}
    return value


def _mask_result(tool: str, result: ToolResult) -> None:
    """Funkcja usuwa poświadczenia z treści wyniku: tekstu, postaci, linii sterujących, treści dosłownej i danych.

    Zamaskowane rodzaje trafiają do dziennika bezpieczeństwa i do szczegółów zdarzenia w dzienniku aktywności (bez wartości).
    """
    found: list[str] = []
    for name in ("text", "markdown", "summary", "control", "verbatim", "data"):
        value = getattr(result, name, None)
        if value:
            setattr(result, name, _mask_value(value, found))
    if found:
        counts = dict(collections.Counter(found))
        mcp_guard.audit({"event": "masked", "tool": tool, "kinds": counts})
        result.detail = [*result.detail, "zamaskowano: " + ", ".join(f"{kind} ×{count}" for kind, count in counts.items())]


def _envelope_data(spec: ToolSpec, result: ToolResult, strict: bool) -> dict[str, Any]:
    """Dane wyniku bez pól wejścia powtórzonych w odpowiedzi i bez kluczy koperty zarezerwowanych dla rdzenia."""
    data = {k: v for k, v in (result.data or {}).items()
            if not (k in ECHO_FIELDS and k not in spec.result_properties and (strict or not _echo_allowed()))}
    reserved = [k for k in data if k in RESERVED_KEYS]
    if reserved:  # Klucze koperty ma wyłącznie rdzeń; narzędzie używa własnych nazw (na przykład identical).
        mcp_guard.audit({"event": "reserved_key", "tool": spec.name, "keys": reserved})
        data = {k: v for k, v in data.items() if k not in RESERVED_KEYS}
    return data


def _frame_problems(text: str, mode: str, verbatim: list[str] | str) -> list[str]:
    """Naruszenia czystego wyniku w ramie tekstu; treść dosłowna jest pomijana."""
    fragments = [verbatim] if isinstance(verbatim, str) else list(verbatim)
    return lint_text(text, mode, [sanitize(f) for f in fragments])


def _fit_to_limit(text: str, budget: int, limits_hit: list[str], label: str) -> tuple[str, list[str], bool]:
    """Ucina tekst do limitu wyniku albo budżetu tokenów; zwraca (tekst, trafione limity, czy ucięto)."""
    limit = result_limit()
    limits = list(limits_hit)
    budget_limit = max(200, budget * 4)
    if budget > 0 and budget_limit < limit:
        limit = budget_limit
    text, cut, _ = finalize_text(text, limit, label)
    if cut:
        limits.append("budget_tokens" if budget > 0 and limit == budget_limit else "result_limit")
    return text, limits, cut


def _header_line(call: _Call, verbosity: str) -> str:
    """Funkcja zwraca wiersz nagłówkowy wyniku albo pusty napis.

    W trybie verbose wiersz jest pełny; w trybie domyślnym zawiera tylko etag (`@ etag=…`) dla narzędzi z `etag_line`, z pominięciem
    wyboru pól (`fields`), który sam zwraca żądane pola, w tym `etag`.
    """
    if verbosity == "verbose":
        etag = f" etag={call.etag}" if call.etag else ""
        return f"@ {call.spec.short} {call.elapsed}ms{etag} cached={int(call.result.cached)}"
    if call.spec.etag_line and call.etag and verbosity == "normal" and not (call.ctx and call.ctx.fields):
        return f"@ etag={call.etag}"
    return ""


def _stamp_result(result: dict[str, Any] | None) -> dict[str, Any] | None:
    """Funkcja dokleja oznaczenie modelu do wyniku `tools/call` i zwraca wynik; inne odpowiedzi (na przykład `tools/list`) zwraca bez zmian.

    Pierwszy tekst zaczyna się od oznaczenia krótkiego (pełne zapisał już rdzeń w trybie verbose), a `_meta.danaco` niesie obiekt
    oznaczenia.
    """
    if not isinstance(result, dict) or not isinstance(result.get("content"), list):
        return result
    content = list(result["content"])
    for index, block in enumerate(content):
        if isinstance(block, dict) and block.get("type") == "text":
            content[index] = {**block, "text": stamp_text(str(block.get("text", "")))}
            break
    stamped = {**result, "content": content}
    stamped["_meta"] = {**(result.get("_meta") or {}), "danaco": dict(DANACO_META)}
    return stamped


def _echo_allowed() -> bool:
    return setting("CORE", "ECHO_INPUT", default=False, kind="bool") is True


def _default_target(arg: dict[str, Any]) -> str:
    """Funkcja zwraca cel wywołania do dziennika aktywności: pierwsze niepuste pole ścieżki, polecenia albo zapytania, inaczej `-`."""
    for key in ("file_path", "path", "command", "url", "pattern", "query", "job_id", "task_id", "subject"):
        value = arg.get(key)
        if isinstance(value, str) and value:
            return value
    return "-"


def _settle_status(call: _Call) -> None:
    """Ustala status zdarzenia: błąd wyniku, odmowa, limit albo status wymuszony przez narzędzie."""
    result, error = call.result, call.error
    if call.status == "ok" and result.is_error:
        call.status = "error"
    if call.status == "error" and error:
        call.status = "denied" if error["code"] in DENIED_CODES else "limit" if error["code"] in LIMIT_CODES else "error"
    if result.status and not error:
        call.status = result.status


def _final_text(call: _Call, strict: bool) -> tuple[str, list[str], bool]:
    """Tekst odpowiedzi po renderze, lincie i ucięciu do limitu; zwraca (tekst, trafione limity, czy ucięto)."""
    result, ctx = call.result, call.ctx
    verbosity = ctx.verbosity if ctx else "normal"
    mode = ctx.fmt if ctx else "text"
    text_mode = setting("CORE", "TEXT_MODE", default="render", choices=("render", "summary"))
    header = _header_line(call, verbosity)
    if result.text is None and isinstance(result.verbatim, str) and result.verbatim:
        result.text = result.verbatim  # Sama treść dosłowna jest wynikiem.
    text = sanitize(render_text(result, call.env, mode, verbosity, text_mode, ctx.fields if ctx else None, header))
    problems = _frame_problems(text, mode, result.verbatim) if strict and mode != "json" else []
    text = stamp_text(text, verbosity)
    text, limits, cut = _fit_to_limit(text, ctx.budget_tokens if ctx else 0, result.limits_hit, call.spec.short)
    if problems:
        mcp_guard.audit({"event": "lint", "tool": call.spec.name, "violations": problems})
    return text, limits, cut or result.truncated


def _log_event(call: _Call, digest: str, truncated: bool = False) -> dict[str, Any]:
    """Funkcja zwraca zdarzenie dziennika aktywności wywołania: cel, status, czas, odnośnik i szczegóły błędu."""
    result, ctx, spec = call.result, call.ctx, call.spec
    target = result.target or (spec.target(call.arg) if spec.target else _default_target(call.arg))
    return activity.make_event(call.session, spec.name, spec.kind, call.status, target, digest, elapsed_ms=call.elapsed,
                               ref=result.ref or call.env.get("saved_to", ""), corr=call.corr, note=ctx.note if ctx else "",
                               detail=result.detail or ([call.error["message"]] if call.error else None),
                               exit_code=(result.data or {}).get("exitCode") if call.status == "exited" else None,
                               truncated=truncated)


def _call_response(call: _Call, text: str, event: dict[str, Any]) -> dict[str, Any]:
    """Funkcja zwraca odpowiedź MCP wywołania: tekst, bloki, odnośniki i dane strukturalne; zapisuje też kopertę w `structured.jsonl`."""
    env, result = call.env, call.result
    content: list[dict[str, Any]] = [{"type": "text", "text": text}]
    if not call.failed and not env.get("unchanged") and not env.get("saved_to"):
        content.extend(result.blocks)  # Bloki (na przykład obraz) dochodzą tylko przy treści wydanej modelowi w tej odpowiedzi.
    if setting("CORE", "ACTIVITY_VIEW_BLOCK", default=False, kind="bool") and activity.view_enabled() and activity.block_wanted(event):
        content.append({"type": "text", "text": activity.format_row(event), "annotations": {"audience": ["user"]}})
    append_result_links(content, result.links, call.failed, bool(env.get("unchanged")))  # Odnośniki stoją po tekście i blokach obrazu, poza kopertą i dziennikiem.
    activity.record_structured(call.session, call.request_id, call.spec.name, {k: v for k, v in env.items() if k != "activity"},
                               call.status, event.get("seq"))
    response: dict[str, Any] = {"content": content}
    if structured_output():
        response["structuredContent"] = {**env, "danaco": dict(DANACO_META)}
    response["isError"] = call.failed
    return response

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
