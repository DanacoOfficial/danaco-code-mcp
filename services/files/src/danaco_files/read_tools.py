# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/files/src/danaco_files/read_tools.py
# Responsibility:   Narzędzia odczytu programu Files.
# Dependencies:     none
# Author:           Danaco Official
# Version:          1.0.0, 2026-12-05
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Narzędzia odczytu programu Files: `Read`, `SearchFile`, `SearchContent` i `Stat`.

Moduł łączy logikę z modułów `ops`, `search` i `state` z rdzeniem `mcp_core` oraz guardem `mcp_guard`.
Wartość efektywna ustawienia: pole wywołania, potem `DANACO_CODE_MCP_FILES_<PARAMETR>`, potem `DANACO_CODE_MCP_CORE_<PARAMETR>`, potem domyślna
(`mcp_core.setting`). Każde narzędzie wywołuje `mcp_guard.check_path` przed dotknięciem systemu plików; wpisy chronione są
pomijane w wynikach `SearchFile` i `SearchContent` z licznikiem `hidden_by_policy`.

Nazwy pól wbudowanych narzędzi (`file_path`, `offset`, `limit`, `pattern`, `path`, `glob`, `type`, `output_mode`, `-A`, `-B`, `-C`,
`-i`, `-n`, `multiline`, `head_limit`) są zachowane; nowe funkcje to pola dodatkowe. Tekst wyniku zawiera wyłącznie treść istotną,
metadane trafiają do `structuredContent`.
"""
from __future__ import annotations

import base64
import contextlib
import json
import os
import re
import stat
import time
from dataclasses import dataclass, field
from typing import Any

from danaco_core import cache
from danaco_files import ops
from danaco_files import search
from danaco_files import state as files_state
from danaco_core import mcp_core as core
from danaco_core import mcp_guard as guard
from danaco_core import mcp_notify
from danaco_core import mcp_notify as notify
from danaco_files import events

STAT_HASH_PROGRESS_BYTES = 64 * 1024 * 1024  # Dla `Stat` powyżej tej sumy rozmiarów haszowanych plików klient dostaje powiadomienie postępu.

READ_ANNOTATIONS = {"readOnlyHint": True, "destructiveHint": False, "idempotentHint": True, "openWorldHint": False}
MAX_BATCH = 20
MAX_STAT_PATHS = 200
MAX_GREP_PATHS = 200
GLOB_COLUMNS = ("path", "size", "mtime", "mode", "type", "lines")
CONTROL_RESERVE = 160   # Stała rezerwuje znaki w odpowiedzi odczytu na linie sterujące (offset=, ostrzeżenia).
LIST_RESERVE = 500      # Stała rezerwuje znaki w odpowiedzi listowej na linie sterujące (cursor=, ostrzeżenia).


def _list_budget() -> int:
    """Zwraca liczbę znaków wierszy strony wyniku listowego: limit wyniku rdzenia (z `MAX_MCP_OUTPUT_TOKENS`) bez rezerwy na linie sterujące."""
    return max(200, core.result_limit() - LIST_RESERVE)


def prop(kind: str, text: str, default: str, **extra) -> dict:
    """Buduje definicję pola schematu: zdanie opisu z jawną wartością domyślną."""
    return {"type": kind, "description": f"{text.rstrip('.')}. Domyślnie {default}.", **extra}


def _flag(arg: dict, name: str, default: bool = False) -> bool:
    return core.boolean_argument(arg, name, default)


def _setting_int(ctx, param: str, call, default: int) -> int:
    return int(ctx.setting(param, call, default, kind="int"))


def _string_list(value, name: str, maximum: int) -> list[str]:
    if value is None:
        return []
    if not isinstance(value, list) or not all(isinstance(item, str) and item.strip() for item in value):
        raise core.ArgumentError(f"Pole {name} musi być listą niepustych napisów.")
    if len(value) > maximum:
        raise core.ArgumentError(f"Pole {name} przyjmuje najwyżej {maximum} elementów; podano {len(value)}.")
    return [item.strip() for item in value]


def _hash_map(value, name: str) -> dict[str, str]:
    value = value or {}
    if not isinstance(value, dict) or not all(isinstance(k, str) and isinstance(v, str) for k, v in value.items()):
        raise core.ArgumentError(f"Pole {name} musi być obiektem {{ścieżka: początek sha256}}.")
    return value


def _guarded(path: str, op: str, tool: str) -> str:
    """Ścieżka rozwiązana po kontroli polityki (PolicyDenied daje kod protected_path)."""
    return guard.check_path(op, path, tool=tool)


def _is_regular(real: str) -> bool:
    try:
        return stat.S_ISREG(os.stat(real).st_mode)
    except OSError:
        return False


def _require_exists(real: str, original: str, directory: bool = False) -> None:
    if not os.path.lexists(real):
        parent = os.path.dirname(real) or "/"
        raise core.ToolError("not_found", f"Ścieżka {original} nie istnieje.",
                             f'Sprawdź nazwę: SearchFile pattern="*" path="{parent}".')
    if directory and not os.path.isdir(real):
        raise core.ToolError("invalid_argument", f"Ścieżka {original} nie jest katalogiem.", "Wskaż katalog w polu path.")


def _page_items(ctx, items: list, offset: int, limit: int, label: str, render: _Render | None = None) -> tuple[list[str], list[str], str]:
    """Zwraca stronę wyniku listowego: (wiersze, linie sterujące, kursor następnej strony).

    Kursor z poprzedniej odpowiedzi pozwala czytać migawkę bez ponownego przeszukiwania; przy ucięciu powstaje migawka z kursorem.
    Przy podanym `render` migawka trzyma wpisy, a wiersze powstają jeden po drugim do wyczerpania budżetu strony; poza stroną
    renderowany jest najwyżej jeden wpis (ten, którego wiersz się nie zmieścił)."""
    start, snapshot_id = max(offset, 0), ""
    meta: dict[str, Any] = {"tool": label}
    if ctx.cursor:
        snapshot = ctx.snapshots.get(ctx.cursor, ctx.session)
        items, meta = snapshot["items"], snapshot.get("meta") or {"tool": label}
        if meta.get("render"):
            render = _glob_render(meta["render"])
        snapshot_id, start = ctx.snapshots.split_cursor(ctx.cursor)
    window = items[start:start + limit] if limit > 0 else items[start:]
    shown = _render_page(window, render.fn, _list_budget()) if render else window[:ops.fit_lines(window, _list_budget())]
    end = start + len(shown)
    if end >= len(items):
        return shown, [], ""
    if render:
        meta = {"tool": label, "render": render.meta}
    snapshot_id = snapshot_id or ctx.snapshots.put(items, meta, ctx.session).split(".")[0]
    cursor = f"{snapshot_id}.{end}"
    return shown, [f"…[+{len(items) - end}L, cursor={cursor}]"], cursor


def _render_page(window: list, render_row, max_chars: int) -> list[str]:
    """Wiersze strony renderowane leniwie: kolejny wpis jest renderowany dopiero, gdy poprzednie zmieściły się w budżecie znaków
    (ta sama reguła co `files_ops.fit_lines`: separatory liczone, co najmniej jeden wiersz)."""
    rows: list[str] = []
    used = 0
    for item in window:
        row = core.scrub(render_row(item))
        used += len(row) + (1 if rows else 0)
        if used > max_chars and rows:
            break
        rows.append(row)
    return rows


def _cursor_page(ctx, limit: int, label: str) -> core.ToolResult:
    """Kolejna strona z migawki wskazanej kursorem; wyszukiwanie nie jest powtarzane."""
    shown, paging, cursor = _page_items(ctx, [], 0, limit, label)
    text = "\n".join(shown)
    return core.ToolResult(data={"truncated": bool(paging)}, text=text, control=paging, etag=cache.etag(text), next_cursor=cursor,
                           truncated=bool(paging), target=label)


SELECTORS = ("ranges", "around", "tail", "symbol", "json_path")


@dataclass
class Selection:
    """Klasa przechowuje wynik wyboru treści: wiersze numerowane (`numbered`) albo gotowe wiersze (`rows`) oraz wskaźnik dalszej części."""

    mode: str = "lines"
    numbered: list = field(default_factory=list)
    rows: list = field(default_factory=list)
    next_offset: int = 0
    default_cut: bool = False
    notes: list = field(default_factory=list)
    extra: dict = field(default_factory=dict)


def _numbered(lines: list[str], spans) -> list[tuple[int, str]]:
    return [(n, lines[n - 1]) for low, high in spans for n in range(low, high + 1)]


def _select_around(arg: dict, lines: list[str]) -> Selection:
    around = arg["around"]
    if not isinstance(around, dict) or not isinstance(around.get("pattern"), str) or not around["pattern"]:
        raise core.ArgumentError("Pole around musi być obiektem {pattern: wyrażenie, context: liczba wierszy}.")
    try:
        context = core.integer_argument(around, "context", 3, 0, 100)
        spans, hits = ops.around_ranges(lines, around["pattern"], context)
    except ValueError as error:
        raise core.ArgumentError(str(error)) from None
    if not spans:
        raise core.ToolError("no_match", "Wzorzec around.pattern nie pasuje do żadnego wiersza.", "Znajdź wiersz narzędziem SearchContent.")
    return Selection(numbered=_numbered(lines, spans), extra={"around_hits": hits})


def _select_json(arg: dict, text: str) -> Selection:
    depth = core.integer_argument(arg, "json_depth", -1, 0, 20) if arg.get("json_depth") is not None else None
    try:
        data = json.loads(text)
        if arg.get("json_path"):
            data = ops.json_select(data, str(arg["json_path"]))
        if depth is not None:
            data = ops.json_limit_depth(data, depth)
    except LookupError as error:
        raise core.ToolError("no_match", str(error), "json_depth=1 pokazuje klucze najwyższego poziomu.") from None
    except ValueError as error:
        raise core.ToolError("invalid_argument", f"Plik nie jest poprawnym JSON: {error}.") from None
    return Selection(mode="json", rows=json.dumps(data, ensure_ascii=False, indent=2).split("\n"))


def _select_diff(ctx, arg: dict, real: str, scan: dict, text: str) -> Selection | None:
    previous = files_state.load_snapshot(ctx.session, real)
    wanted = str(arg["diff_since"]).strip()
    if not previous or not (wanted == "last" or previous[0].startswith(wanted)):
        return None
    if previous[0] == scan["sha256"]:
        return Selection(mode="diff", rows=[f"= {scan['sha256'][:8]}"])
    return Selection(mode="diff", rows=ops.unified_diff(previous[1], text, os.path.basename(real)))


def _select_symbol(arg: dict, real: str, text: str, lines: list[str]) -> Selection:
    try:
        start, end = ops.find_symbol(real, text, lines, str(arg["symbol"]))
    except LookupError as error:
        raise core.ToolError("no_match", str(error), 'syntax="outline" pokazuje dostępne symbole.') from None
    except SyntaxError as error:
        raise core.ToolError("invalid_argument", f"Plik nie jest poprawnym kodem Python: {error.msg} (wiersz {error.lineno}).") from None
    return Selection(numbered=_numbered(lines, [(start, end)]))


def _select_window(ctx, arg: dict, lines: list[str]) -> Selection:
    total = len(lines)
    offset = max(core.integer_argument(arg, "offset", 1, 0, 10**9), 1)
    default_limit = _setting_int(ctx, "READ_MAX_LINES", None, 2000)
    explicit = arg.get("limit") is not None
    limit = core.integer_argument(arg, "limit", default_limit, 1, 10**9) if explicit else default_limit
    if total and offset > total:
        raise core.ToolError("invalid_argument", f"offset={offset} wykracza poza plik ({total} wierszy).", f"Podaj offset od 1 do {total}.")
    last = min(offset + limit - 1, total)
    more = last < total
    return Selection(numbered=_numbered(lines, [(offset, last)]) if total else [], next_offset=last + 1 if more else 0,
                     default_cut=more and not explicit)


def _wants_outline(ctx, arg: dict, total: int, has_selector: bool) -> bool:
    if arg.get("syntax") == "outline":
        return True
    plain = not has_selector and arg.get("offset") is None and arg.get("limit") is None
    if arg.get("outline_first") is not None:
        return plain and _flag(arg, "outline_first")
    threshold = _setting_int(ctx, "READ_OUTLINE_THRESHOLD", None, 0)
    return plain and threshold > 0 and total > threshold


def _chosen_selectors(arg: dict) -> list[str]:
    """Selektory treści podane w wywołaniu (wykluczają się wzajemnie); `json_depth` bez `json_path` oznacza selektor json_path."""
    chosen = [key for key in SELECTORS if arg.get(key) not in (None, "", [], {})]
    if len(chosen) > 1:
        raise core.ArgumentError(f"Pola {', '.join(chosen)} wykluczają się wzajemnie; w jednym wywołaniu podaj jedno z nich.")
    if arg.get("json_depth") is not None and not arg.get("json_path"):
        chosen.append("json_path")
    return chosen


def _select_tail(arg: dict, lines: list[str]) -> Selection:
    count = core.integer_argument(arg, "tail", 1, 1, 10**9)
    return Selection(numbered=_numbered(lines, [(max(len(lines) - count, 0) + 1, len(lines))]) if lines else [])


def _select_ranges(arg: dict, lines: list[str]) -> Selection:
    try:
        return Selection(numbered=_numbered(lines, ops.parse_ranges(arg["ranges"], len(lines))))
    except ValueError as error:
        raise core.ArgumentError(str(error)) from None


def _select_since(ctx, arg: dict, real: str, scan: dict, text: str, lines: list[str]) -> Selection:
    """Zwraca zmiany od poprzedniego odczytu (`diff_since`); bez migawki zwraca pełną treść z ostrzeżeniem."""
    selection = _select_diff(ctx, arg, real, scan, text)
    if selection:
        return selection
    window = _select_window(ctx, arg, lines)
    window.notes.append("warn: brak migawki dla diff_since; podano pełną treść")
    return window


def _read_symbols_selection(real: str, text: str, lines: list[str]) -> Selection:
    """`syntax=symbols`: wiersz na klasę lub funkcję Pythona (bez treści); inne pliki dają ten sam wynik co `syntax=outline`.
    Wygrywa z `symbol` i pozostałymi selektorami, tak jak dziś `outline`."""
    rows, method = ops.symbols_for(real, text, lines)
    return Selection(mode="outline", rows=rows or ["0"], extra={"outline": method})


def _select(ctx, arg: dict, real: str, scan: dict, text: str, lines: list[str]) -> Selection:
    chosen = _chosen_selectors(arg)
    if arg.get("syntax") == "symbols":
        return _read_symbols_selection(real, text, lines)
    if _wants_outline(ctx, arg, len(lines), bool(chosen)):
        rows, method = ops.outline_for(real, text, lines)
        return Selection(mode="outline", rows=ops.format_outline(rows) or ["0"], extra={"outline": method})
    if arg.get("diff_since"):
        return _select_since(ctx, arg, real, scan, text, lines)
    if "json_path" in chosen:
        return _select_json(arg, text)
    if "symbol" in chosen:
        return _select_symbol(arg, real, text, lines)
    if "around" in chosen:
        return _select_around(arg, lines)
    if "tail" in chosen:
        return _select_tail(arg, lines)
    if "ranges" in chosen:
        return _select_ranges(arg, lines)
    return _select_window(ctx, arg, lines)


def _load_text(ctx, arg: dict, real: str, scan: dict, kind: str) -> tuple[str, list[str], str, bool]:
    """(tekst, wiersze, kodowanie, czy był BOM); notatnik .ipynb jest zwijany do komórek."""
    limit = _setting_int(ctx, "READ_FULL_MAX_BYTES", None, 64 * 1024 * 1024)
    if scan["size"] > limit:
        raise core.ToolError("too_large", f"Plik ma {scan['size']} B, powyżej limitu odczytu {limit} B.",
                             "Do szukania w treści użyj SearchContent, do metadanych Stat.")
    fallback = tuple(item for item in re.split(r"[,\s]+", ctx.setting("READ_ENCODING_FALLBACK", None, ",".join(ops.DEFAULT_ENCODINGS)) or "")
                     if item) or ops.DEFAULT_ENCODINGS
    encoding = (arg.get("encoding") or "").strip()
    with ops.open_regular(real, _verify_opened) as stream:
        raw = stream.read()
    try:
        text, name, has_mark = ops.decode_bytes(raw, encoding, fallback)
    except LookupError:
        raise core.ArgumentError(f"Pole encoding wskazuje nieznane kodowanie {encoding!r}; przykłady: utf-8, cp1250, iso-8859-2.") from None
    if kind == "notebook":
        try:
            return text, ops.notebook_lines(text), name, has_mark
        except ValueError as error:
            raise core.ToolError("invalid_argument", f"Plik .ipynb nie jest poprawnym JSON: {error}.") from None
    return text, ops.split_lines(text), name, has_mark


def _base_meta(scan: dict, kind: str) -> dict:
    return {"kind": kind, "size": scan["size"], "mtime": ops.iso_utc(scan["mtime"]), "sha256": scan["sha256"]}


def _fit_rows(rows: list[str], budget: int) -> tuple[list[str], int]:
    """Zwraca parę (wiersze mieszczące się w budżecie, liczba pominiętych)."""
    fit = ops.fit_lines(rows, budget)
    return rows[:fit], len(rows) - fit


def _text_rows(ctx, arg: dict, selection: Selection, lines: list[str], kind: str, indent: str) -> list[str]:
    """Buduje wiersze wyniku dla wybranej treści: ponumerowane i przycięte do `max_columns` albo gotowe wiersze (zarys, JSON, diff)."""
    if selection.mode != "lines":
        return [indent + row for row in selection.rows] if indent else selection.rows
    numbers = _flag(arg, "numbers", ctx.setting("READ_NUMBERS", None, True, kind="bool") is not False) and kind != "notebook"
    max_columns = _setting_int(ctx, "READ_MAX_COLUMNS", arg.get("max_columns"), 4000)
    rows = ops.number_lines([(n, ops.truncate_line(t, max_columns)) for n, t in selection.numbered], numbers, indent)
    return rows or (["0L"] if not lines else [])


def _cut_control(selection: Selection, meta: dict, rows: list[str], shown: list[str], line_count: int) -> tuple[list[str], int]:
    """Linie sterujące ucięcia (`…[+NL, offset=…]`) i offset dalszej części; uzupełnia `meta` o znaczniki ucięcia."""
    control = list(selection.notes)
    next_offset = selection.next_offset
    omitted = len(rows) - len(shown)
    if omitted:
        meta["truncated"] = True
        meta["overflow"] = rows
        if selection.mode == "lines" and selection.numbered:
            next_offset = selection.numbered[len(shown)][0]
            control.append(f"…[+{len(selection.numbered) - len(shown)}L, offset={next_offset}]")
        else:
            control.append(f"…[+{omitted}L]")
    elif selection.default_cut:
        meta["truncated"] = True
        control.append(f"…[+{line_count - next_offset + 1}L, offset={next_offset}]")
    return control, next_offset


def _record_selection(ctx, real: str, scan: dict, selection: Selection, shown: list[str], line_count: int) -> None:
    """Rejestruje odczyt: dla wierszy zakres faktycznie pokazany, dla pozostałych postaci odczyt częściowy bez wierszy."""
    if selection.mode != "lines":
        _record(ctx, real, scan, partial=True, ranges=[])
        return
    seen = selection.numbered[:len(shown)] if selection.numbered else []
    _record(ctx, real, scan, partial=len(seen) < line_count, ranges=files_state.merge_spans([(n, n) for n, _ in seen]))


def _read_text(ctx, arg: dict, real: str, scan: dict, style: tuple[str, int, str]) -> dict:
    """Odczyt pliku tekstowego; `style` to (rodzaj pliku, budżet znaków, wcięcie wierszy)."""
    kind, budget, indent = style
    if _flag(arg, "header_only"):
        meta = {**_base_meta(scan, kind), "encoding": ops.guess_encoding(scan["head"]), "eol": scan["eol"], "lines": scan["lines"]}
        _record(ctx, real, scan, partial=True, ranges=[])
        return {"meta": meta, "out": [], "control": [], "header": True}
    text, lines, encoding, byte_order_mark = _load_text(ctx, arg, real, scan, kind)
    meta = {**_base_meta(scan, kind), "encoding": encoding, "eol": scan["eol"], "byte_order_mark": byte_order_mark, "lines": len(lines)}
    selection = _select(ctx, arg, real, scan, text, lines)
    rows = _text_rows(ctx, arg, selection, lines, kind, indent)
    shown, _ = _fit_rows(rows, budget)
    control, next_offset = _cut_control(selection, meta, rows, shown, len(lines))
    if selection.numbered:
        meta["from"], meta["to"] = selection.numbered[0][0], selection.numbered[-1][0]
    meta["next_offset"] = next_offset
    meta.update(selection.extra)
    files_state.save_snapshot(ctx.session, real, scan["sha256"], text, _setting_int(ctx, "READ_SNAPSHOT_MAX_KB", None, 256) * 1024)
    _record_selection(ctx, real, scan, selection, shown, len(lines))
    return {"meta": meta, "out": shown, "control": control}


def _record(ctx, real: str, scan: dict, partial: bool, ranges=None) -> None:
    files_state.record_read(ctx.session, real, scan["sha256"], scan["mtime"], scan["size"], partial, ranges)


def _image_block(data: bytes, mime: str) -> dict:
    return {"type": "image", "data": base64.b64encode(data).decode("ascii"), "mimeType": mime}


READ_BUSY_PDF_PAGES = 5          # PDF tekstowy o większej liczbie stron zgłasza postęp tickerem.
READ_BUSY_IMAGE_BYTES = 1 << 20  # Obraz większy niż 1 MB zgłasza postęp tickerem.


def _read_clock(seconds: float) -> str:
    whole = int(seconds)
    return f"{whole // 3600:02d}:{whole % 3600 // 60:02d}:{whole % 60:02d}"


def _read_busy(real: str, active: bool = True):
    """Ticker postępu wokół wywołania programu pomocniczego: `przetwarzam <nazwa pliku> · hh:mm:ss`; bez tokena albo przy `active=False` nic nie robi."""
    if not active:
        return contextlib.nullcontext()
    begin = time.monotonic()
    name = os.path.basename(real)
    return notify.ticker(lambda: f"przetwarzam {name} · {_read_clock(time.monotonic() - begin)}")


def _read_source_link(done: dict, result: core.ToolResult) -> None:
    """Obraz i PDF niosą odnośnik `file://` do pliku źródłowego; tekst nie (ścieżka jest w wywołaniu)."""
    if done["meta"].get("kind") in ("image", "pdf"):
        result.add_link(done["path"], "plik źródłowy")


def _read_image(ctx, real: str, scan: dict, mime: str) -> dict:
    mode = ctx.setting("READ_IMAGE_MODE", None, "block", choices=("block", "describe"))
    with ops.open_regular(real, _verify_opened) as stream:
        width, height = ops.image_size(stream.read(65536)) or (0, 0)
    meta = {**_base_meta(scan, "image"), "mime": mime, "width": width, "height": height}
    _record(ctx, real, scan, partial=True, ranges=[])
    if mode == "describe":
        return {"meta": meta, "out": [f"obraz {width}x{height} {mime} {scan['size']}B"], "control": []}
    with _read_busy(real, scan["size"] > READ_BUSY_IMAGE_BYTES):
        prepared = ops.prepare_image(real, mime, _setting_int(ctx, "READ_IMAGE_MAX_BYTES", None, 3_500_000),
                                     _setting_int(ctx, "READ_IMAGE_MAX_DIM", None, 2000))
    if prepared.get("error"):
        raise core.ToolError("too_large", prepared["error"], "Zmniejsz obraz programem magick albo ustaw DANACO_CODE_MCP_FILES_READ_IMAGE_MODE=describe.")
    meta.update(width=prepared["width"], height=prepared["height"], mime=prepared["mime"], converted=prepared["converted"])
    return {"meta": meta, "out": ["obraz"], "control": [], "blocks": [_image_block(prepared["data"], prepared["mime"])]}


def _pdf_pages_as_images(ctx, real: str, scan: dict, meta: dict, pages: list[int]) -> dict:
    limit = _setting_int(ctx, "READ_PDF_IMAGE_PAGES", None, 3)
    blocks = []
    rendered = pages[:limit]
    for index, page in enumerate(rendered, 1):
        notify.progress(index, len(rendered), f"renderuję stronę {index} z {len(rendered)}")
        data = ops.pdf_render(real, page, 100)
        if not data:
            raise core.ToolError("invalid_argument", f"Nie udało się wyrenderować strony {page} (pdftoppm).",
                                 "Plik PDF może być uszkodzony albo zaszyfrowany; tekst daje pdf_mode bez wartości image.")
        blocks.append(_image_block(data, "image/png"))
    shown = min(limit, len(pages))
    omitted = len(pages) - shown
    _record(ctx, real, scan, partial=True, ranges=[])
    meta["pages_shown"] = shown
    return {"meta": meta, "out": [f"strony {pages[0]}-{pages[shown - 1]}"],
            "control": [f'…[+{omitted} stron, pages="{pages[shown]}-{pages[-1]}"]'] if omitted > 0 else [], "blocks": blocks}


def _pdf_pages(ctx, arg: dict, real: str) -> tuple[int, list[int], int]:
    """Zwraca krotkę (liczba stron pliku, wybrane strony, limit stron na odczyt)."""
    total_pages = ops.pdf_page_count(real)
    if total_pages <= 0:
        raise core.ToolError("invalid_argument", "Nie udało się odczytać liczby stron PDF (plik uszkodzony, zaszyfrowany albo brak pdfinfo).",
                             "Sprawdź plik programem pdfinfo z katalogu programów.")
    maximum = _setting_int(ctx, "READ_PDF_MAX_PAGES", None, 20)
    try:
        pages = ops.parse_pages((arg.get("pages") or "").strip() or f"1-{min(total_pages, maximum)}", total_pages, maximum)
    except ValueError as error:
        raise core.ArgumentError(str(error)) from None
    return total_pages, pages, maximum


def _pdf_text_lines(real: str, pages: list[int]) -> tuple[list[str], list[str]]:
    """(wiersze tekstu stron z nagłówkami `[strona N]`, linie sterujące); skan bez warstwy tekstu daje pustą listę i wskazówkę."""
    with _read_busy(real, len(pages) > READ_BUSY_PDF_PAGES):
        texts, error = ops.pdf_text(real, pages[0], pages[-1])
    if error:
        raise core.ToolError("invalid_argument", f"Odczyt tekstu PDF nie powiódł się: {error}",
                             "Plik PDF może być uszkodzony albo zaszyfrowany; pdf_mode=image zwraca strony jako obrazy.")
    lines: list[str] = []
    for page in pages:
        body = (texts[page - pages[0]] if page - pages[0] < len(texts) else "").rstrip().split("\n")
        lines += [f"[strona {page}]"] + [row.rstrip() for row in body]
    if not any(row.strip() for row in lines if not row.startswith("[strona ")):
        return [], ["hint: PDF bez warstwy tekstu (skan); pdf_mode=image zwraca strony jako obrazy"]
    return lines, []


def _read_pdf(ctx, arg: dict, real: str, scan: dict, budget: int) -> dict:
    total_pages, pages, maximum = _pdf_pages(ctx, arg, real)
    meta = {**_base_meta(scan, "pdf"), "pages": total_pages, "pages_read": len(pages)}
    if arg.get("pdf_mode") == "image":
        return _pdf_pages_as_images(ctx, real, scan, meta, pages)
    lines, control = _pdf_text_lines(real, pages)
    offset = max(core.integer_argument(arg, "offset", 1, 0, 10**9), 1)
    limit = core.integer_argument(arg, "limit", _setting_int(ctx, "READ_MAX_LINES", None, 2000), 1, 10**9)
    max_columns = _setting_int(ctx, "READ_MAX_COLUMNS", arg.get("max_columns"), 4000)
    window = [ops.truncate_line(row, max_columns) for row in lines[offset - 1:offset - 1 + limit]]
    shown, _ = _fit_rows(window, budget)
    end = offset - 1 + len(shown)
    meta["lines"], meta["next_offset"] = len(lines), 0
    if end < len(lines):
        meta["next_offset"], meta["truncated"] = end + 1, True
        control.append(f"…[+{len(lines) - end}L, offset={end + 1}]")
    if total_pages > len(pages) and not arg.get("pages"):
        control.append(f'hint: PDF ma {total_pages} stron; pages="{len(pages) + 1}-{min(total_pages, len(pages) + maximum)}" czyta dalsze')
    _record(ctx, real, scan, partial=True, ranges=[])
    return {"meta": meta, "out": shown, "control": control}


def _not_regular(requested: str) -> core.ToolError:
    return core.ToolError("invalid_argument", f"Ścieżka {requested} nie jest plikiem zwykłym (potok, urządzenie albo gniazdo).",
                          "Odczyt dotyczy plików zwykłych; metadane daje Stat.")


def _verify_opened(path: str) -> None:
    """Ścieżka faktycznie otwartego pliku musi nadal spełniać politykę (ochrona przed podmianą dowiązania po kontroli)."""
    if guard.is_protected(path):
        guard.audit({"event": "path", "tool": "Read", "op": "read", "decision": "deny", "reason": "changed_after_check"})
        raise guard.PolicyDenied()


def _scan(real: str, requested: str) -> dict:
    try:
        return ops.scan_file(real, _verify_opened)
    except ops.NotRegularFileError:
        raise _not_regular(requested) from None
    except OSError as error:
        raise core.ToolError("not_found", f"Nie można odczytać pliku {requested}: {error.strerror or error}.") from None


def _read_one(ctx, arg: dict, requested: str, budget: int, indent: str = "") -> dict:
    real = _guarded(requested, "read", "Read")
    _require_exists(real, requested)
    if os.path.isdir(real):
        raise core.ToolError("invalid_argument", f"Ścieżka {requested} jest katalogiem.",
                             f'Wylistuj zawartość: SearchFile pattern="*" path="{requested}".')
    if not _is_regular(real):
        raise _not_regular(requested)
    scan = _scan(real, requested)
    kind, detail = ops.classify(real, scan["head"])
    if kind == "binary":
        raise core.ToolError("binary", f"Plik {requested} jest binarny ({detail}, {scan['size']} B); zawartości nie zwrócono.",
                             "Metadane: Stat; dokumenty: odpowiedni program z katalogu Danaco.")
    if kind == "image":
        result = _read_image(ctx, real, scan, detail)
    elif kind == "pdf":
        result = _read_pdf(ctx, arg, real, scan, budget)
    else:
        result = _read_text(ctx, arg, real, scan, (kind, budget, indent))
    return {**result, "path": real}


def _header_line(meta: dict) -> str:
    fields = {key: meta[key] for key in ("kind", "size", "mtime", "encoding", "eol", "lines", "pages") if key in meta}
    return core.render_pairs({**fields, "sha256": meta["sha256"][:8]})


def _read_single(arg: dict, ctx, requested: str, max_chars: int) -> core.ToolResult:
    done = _read_one(ctx, arg, requested, max_chars - CONTROL_RESERVE)
    meta = dict(done["meta"])
    overflow = meta.pop("overflow", None)
    rows = [_header_line(meta)] if done.get("header") else done["out"]
    text = "\n".join(rows)
    data = {"path": done["path"], **meta, "first": meta.get("from", 1 if meta.get("lines") else 0), "last": meta.get("to", 0),
            "bytes": meta["size"]}
    if ctx.fmt == "json":
        data["body"] = text
    if overflow is not None:
        stored = core.store_overflow("read", "\n".join(overflow))
        if stored:
            data["overflow_file"] = stored
    etag = cache.etag(f"{text}\0{meta['sha256'][:12]}")
    literal = "" if done.get("header") or done.get("blocks") else text
    outcome = core.ToolResult(data=data, text=text, verbatim=literal, control=done["control"], etag=etag, blocks=done.get("blocks", []),
                              truncated=bool(meta.get("truncated")), target=done["path"], ref=done["path"])
    _read_source_link(done, outcome)
    return outcome


def _read_batch(arg: dict, ctx, requested: list[str], max_chars: int) -> core.ToolResult:
    """Odczytuje wiele plików: wynik to grupy `ścieżka` z wierszami wciętymi o dwie spacje, a budżet znaków dzieli się między pliki."""
    known = _hash_map(arg.get("known"), "known")
    per_file = max(400, max_chars // len(requested)) - CONTROL_RESERVE
    groups: list[str] = []
    entries: list[dict] = []
    blocks: list[dict] = []
    denied = 0
    links: list[dict] = []
    for position, original in enumerate(requested, 1):
        notify.progress(position, len(requested), f"czytam {position}/{len(requested)}: {os.path.basename(original) or original}")
        entry: dict = {"path": original}
        groups.append(original)
        try:
            prefix = known.get(original, "")
            if len(prefix) >= 6:
                real = _guarded(original, "read", "Read")
                _require_exists(real, original)
                scan = _scan(real, original)
                if scan["sha256"].startswith(prefix):
                    _record(ctx, real, scan, partial=False)
                    groups.append(f"  = {scan['sha256'][:8]}")
                    entries.append({**entry, "unchanged": True, "sha256": scan["sha256"]})
                    continue
            done = _read_one(ctx, arg, original, per_file, "  ")
            meta = {key: value for key, value in done["meta"].items() if key != "overflow"}
            entry.update(path=done["path"], **meta)
            groups += ["  " + _header_line(meta)] if done.get("header") else done["out"]
            groups += ["  " + line for line in done["control"]]
            blocks += done.get("blocks", [])
            if meta.get("kind") in ("image", "pdf"):
                links.append(core.link_item(done["path"], "plik źródłowy"))
        except guard.PolicyDenied:
            denied += 1
            entry["error"] = "protected_path"
            groups.append("  ERR protected_path: Ścieżka chroniona: dostęp odrzucony przez politykę.")
        except core.ToolError as error:
            entry["error"] = error.code
            groups.append(f"  ERR {error.code}: {error.message[:300]}")
        entries.append(entry)
    text = "\n".join(groups)
    read_count = sum(1 for entry in entries if "error" not in entry)
    return core.ToolResult(data={"files": entries, "files_read": read_count}, text=text, verbatim=text, etag=cache.etag(text),
                           hidden_by_policy=denied,
                           blocks=blocks, links=links,
                           target=f"{len(requested)} plików", digest=f"Odczytano {read_count} z {len(requested)} plików.",
                           status="ok" if read_count else "error", is_error=read_count == 0)


def _read_handler(arg: dict, ctx) -> core.ToolResult:
    core.choice_argument(arg, "syntax", ("outline", "symbols"), "")  # Nieznana wartość to Błąd argumentów.
    requested = [core.text_argument(arg, "file_path")] if arg.get("file_path") else []
    requested += [path for path in _string_list(arg.get("paths"), "paths", MAX_BATCH) if path not in requested]
    if not requested:
        raise core.ToolError("invalid_argument", "Brak ścieżki: podaj file_path albo paths.", 'Przykład: file_path="/ścieżka/plik.py".')
    if len(requested) > MAX_BATCH:
        raise core.ArgumentError(f"Jedno wywołanie czyta najwyżej {MAX_BATCH} plików (podano {len(requested)}).")
    limit = core.result_limit()
    default_chars = min(_setting_int(ctx, "READ_MAX_CHARS", None, limit), limit)
    max_chars = min(core.integer_argument(arg, "max_chars", default_chars, 200, 10000), limit)
    if len(requested) == 1:
        return _read_single(arg, ctx, requested[0], max_chars)
    return _read_batch(arg, ctx, requested, max_chars)


def _gitignore_files(root: str, include_hidden: bool) -> list[str] | None:
    args = ["--files", "--no-messages"] + (["--hidden"] if include_hidden else [])
    for pattern in guard.exclusion_globs(root):
        args += ["--glob", pattern]
    code, out, _ = ops.run_program("rg", [*args, "--", root], timeout=60)
    if code in (-1, -2):
        return None
    return [line for line in out.decode("utf-8", "replace").split("\n") if line]


def _split_absolute_pattern(pattern: str, base: str) -> tuple[str, str]:
    """(katalog startowy, wzorzec względny) dla wzorca bezwzględnego; wzorzec względny zostaje bez zmian."""
    if not pattern.startswith("/"):
        return base, pattern
    prefix = search.static_prefix(pattern)
    relative = pattern[len(prefix):].lstrip("/") if prefix else pattern.lstrip("/")
    return prefix or "/", relative or "*"


def _glob_filters(arg: dict) -> tuple[dict[str, Any], dict[str, Any]]:
    """Zwraca filtry czasu (`newer_than`, `older_than`) i rozmiaru (`min_size`, `max_size`) po rozpoznaniu zapisu."""
    def reference(path: str) -> str:
        return _guarded(path, "stat", "SearchFile")

    try:
        times = {key: search.parse_time_spec(value, reference=reference) if (value := core.text_argument(arg, key)) else None
                 for key in ("newer_than", "older_than")}
        sizes = {key: search.parse_size(value) if (value := core.text_argument(arg, key)) else None for key in ("min_size", "max_size")}
    except ValueError as error:
        raise core.ArgumentError(str(error)) from None
    return times, sizes


def _glob_presets(arg: dict, ctx) -> list[str]:
    """Zestawy wykluczeń z pola `exclude_preset` albo z ustawienia domyślnego; nieznana nazwa to błąd argumentu."""
    presets = _string_list(arg.get("exclude_preset"), "exclude_preset", 8) or \
        [name for name in re.split(r"[,\s]+", ctx.setting("GLOB_EXCLUDE_DEFAULT", None, "vcs") or "") if name]
    unknown = [name for name in presets if name not in search.EXCLUDE_PRESETS and name != "none"]
    if unknown:
        raise core.ArgumentError(f"Pole exclude_preset zawiera nieznane wartości {', '.join(unknown)}; dozwolone: "
                                 f"{', '.join(search.EXCLUDE_PRESETS)}, none.")
    return presets


def _glob_options(arg: dict, ctx, root: str, pattern: str) -> search.GlobOptions:
    sort = core.choice_argument(arg, "sort", ("mtime", "name", "size"), "mtime")
    times, sizes = _glob_filters(arg)
    presets = _glob_presets(arg, ctx)
    return search.GlobOptions(
        pattern=pattern, root=root, sort=sort, order=core.choice_argument(arg, "order", ("asc", "desc"), ""),
        types=core.choice_argument(arg, "type", ("f", "d", "l"), "f"), max_depth=core.integer_argument(arg, "max_depth", 0, 0, 1000),
        newer_than=times["newer_than"], older_than=times["older_than"], include_hidden=_flag(arg, "include_hidden"),
        respect_gitignore=_flag(arg, "respect_gitignore"), exclude=_string_list(arg.get("exclude"), "exclude", 50),
        presets=[name for name in presets if name != "none"], min_size=sizes["min_size"], max_size=sizes["max_size"],
        name_regex=core.text_argument(arg, "name_regex", high=1000), time_budget_s=float(ctx.setting("GLOB_TIMEOUT_S", None, 30, kind="int")))


def _glob_columns(arg: dict) -> list[str]:
    columns = _string_list(arg.get("columns"), "columns", len(GLOB_COLUMNS))
    unknown = [name for name in columns if name not in GLOB_COLUMNS]
    if unknown:
        raise core.ArgumentError(f"Pole columns zawiera nieznane wartości {', '.join(unknown)}; dozwolone: {', '.join(GLOB_COLUMNS)}.")
    return columns


def _glob_items(arg: dict, entries: list[dict], root: str, columns: list[str]) -> list[str]:
    style = core.choice_argument(arg, "path_style", ("absolute", "relative", "factored"), "absolute")
    paths = [entry["path"] for entry in entries]
    if arg.get("group_by") in ("dir", "ext"):
        depth = core.integer_argument(arg, "group_depth", 1, 1, 20)
        return [f"{key}\t{count}" for key, count in search.group_counts(paths, root, arg["group_by"], depth)]
    if core.choice_argument(arg, "view", ("list", "tree"), "list") == "tree":
        return search.tree_lines(paths, root)
    if columns:
        return [_glob_row(entry, columns, root, style) for entry in entries]
    if style == "relative":
        return [os.path.relpath(path, root) for path in paths]
    if style == "factored" and paths:
        prefix, relative = search.factor_paths(paths)
        return [prefix + "/"] + ["  " + path for path in relative]
    return paths


def _glob_row(entry: dict, columns: list[str], root: str, style: str) -> str:
    cells = [os.path.relpath(entry["path"], root) if style == "relative" else entry["path"]]
    for column in columns:
        if column == "mtime":
            cells.append(ops.iso_utc(entry["mtime"]))
        elif column == "lines":
            cells.append(str(_count_lines(entry["path"], entry["size"])))
        elif column != "path":
            cells.append(str(entry[column]))
    return "\t".join(cells)


class _Render:
    """Klasa renderuje leniwie wiersz strony listowej: funkcja wpis na wiersz oraz serializowalny deskryptor odtwarzający render dla kolejnych stron kursora."""

    __slots__ = ("fn", "meta")

    def __init__(self, fn, meta: dict):
        self.fn, self.meta = fn, meta


def _glob_render(descriptor: dict) -> _Render:
    """Render wierszy SearchFile z kolumnami; odczyt plików (kolumna lines) następuje tylko dla wpisów renderowanej strony, nie dla wszystkich dopasowań."""
    if descriptor.get("kind") == "sizes":
        return _Render(lambda item: _glob_sizes_row(item, descriptor), descriptor)
    columns, root, style = descriptor["columns"], descriptor["root"], descriptor["style"]
    return _Render(lambda entry: _glob_row(entry, columns, root, style), descriptor)


def _count_lines(path: str, size: int, limit_kb: int = 1024) -> int | str:
    if size > limit_kb * 1024:
        return "-"
    try:
        with open(path, "rb") as stream:
            data = stream.read()
    except OSError:
        return "-"
    return data.count(b"\n") + (1 if data and not data.endswith(b"\n") else 0)


def _glob_search(options: search.GlobOptions, root: str) -> search.GlobResult:
    try:
        listed = _gitignore_files(root, options.include_hidden) if options.respect_gitignore and options.types == "f" else None
        return search.glob_search(options, guard.is_protected, listed)
    except re.error as error:
        raise core.ArgumentError(f"Pole name_regex jest niepoprawne: {error}.") from None
    except ValueError as error:
        raise core.ArgumentError(str(error)) from None


def _glob_data(found: search.GlobResult, entries: list[dict]) -> dict[str, Any]:
    data: dict[str, Any] = {"total": len(entries), "scanned": found.scanned}
    for key, value in (("hidden_by_policy", found.hidden_by_policy), ("excluded_by_preset", found.excluded_by_preset)):
        if value:
            data[key] = value
    return data


def _glob_hms(seconds: float) -> str:
    hours, rest = divmod(int(seconds), 3600)
    minutes, secs = divmod(rest, 60)
    return f"{hours:02d}:{minutes:02d}:{secs:02d}"


def _glob_tracked_search(options: search.GlobOptions, root: str) -> search.GlobResult:
    """Przebieg wyszukiwania z powiadomieniami postępu (PW-01): ticker opisuje liczniki aktualizowane przez pętlę przeszukiwania."""
    state = {"seen": 0, "matched": 0}
    started = time.monotonic()
    options.on_progress = lambda seen, matched: state.update(seen=seen, matched=matched)

    def message() -> str:
        return f"przeszukuję · {state['seen']} wpisów · {state['matched']} trafień · {_glob_hms(time.monotonic() - started)}"

    with mcp_notify.ticker(message, total=options.time_budget_s):
        return _glob_search(options, root)


def _glob_sizes_row(item: dict, descriptor: dict) -> str:
    """Buduje wiersz widoku sizes: rozmiar (wyrównany do prawej), liczba plików, dwie spacje i ścieżka według path_style."""
    key = item["key"]
    path = (descriptor["root"] if key == "." else os.path.join(descriptor["root"], key)) if descriptor["style"] == "absolute" else key
    return f"{search.glob_size_text(item['size']):>{descriptor['width']}} {item['files']}  {path}"


def _glob_sizes_result(arg: dict, ctx, entries: list[dict], root: str, data: dict[str, Any], control: list[str],
                       common: dict[str, Any]) -> core.ToolResult:
    """Buduje widok `sizes`: agreguje rozmiary i liczbę plików pasujących do wzorca według katalogów, od największych, i dodaje wiersz `razem`.

    Wiersz `razem` kończy ostatnią stronę (migawka kursora niesie sumy w deskryptorze renderu), a `count_only` zwraca sam ten wiersz."""
    depth = core.integer_argument(arg, "group_depth", 1, 1, 20)
    rows, total_size, total_files = search.glob_size_groups(entries, root, depth)
    total = search.glob_size_total_line(total_size, total_files)
    if arg.get("count_only"):
        return core.ToolResult(data=data, text=total, control=control, etag=cache.etag(total), allow_save=False, **common)
    limit = core.integer_argument(arg, "limit", _setting_int(ctx, "GLOB_MAX_RESULTS", None, 1000), 1, 10**6)
    offset = core.integer_argument(arg, "offset", 0, 0, 10**9)
    descriptor = {"kind": "sizes", "root": root, "style": core.choice_argument(arg, "path_style", ("absolute", "relative", "factored"), "absolute"),
                  "width": max((len(search.glob_size_text(row["size"])) for row in rows), default=0), "total_size": total_size,
                  "total_files": total_files}
    shown, paging, cursor = _page_items(ctx, rows, offset, limit, "glob", _glob_render(descriptor))
    text = "\n".join(shown + ([] if paging else [total]))
    data["truncated"] = bool(paging)
    return core.ToolResult(data=data, text=text, control=paging + control, etag=cache.etag(text), next_cursor=cursor,
                           truncated=bool(paging), **common)


def _glob_sizes_descriptor(ctx) -> dict | None:
    """Deskryptor renderu migawki kursora, gdy pochodzi z widoku `sizes`; inaczej (także przy wygasłym kursorze) None."""
    try:
        meta = ctx.snapshots.get(ctx.cursor, ctx.session).get("meta") or {}
    except cache.CursorExpired:
        return None
    render = meta.get("render") or {}
    return render if render.get("kind") == "sizes" else None


def _glob_sizes_cursor_page(ctx, limit: int, descriptor: dict) -> core.ToolResult:
    """Kolejna strona widoku `sizes`; ostatnia strona kończy się wierszem `razem`."""
    shown, paging, cursor = _page_items(ctx, [], 0, limit, "glob")
    tail = [] if paging else [search.glob_size_total_line(descriptor["total_size"], descriptor["total_files"])]
    text = "\n".join(shown + tail)
    return core.ToolResult(data={"truncated": bool(paging)}, text=text, control=paging, etag=cache.etag(text), next_cursor=cursor,
                           truncated=bool(paging), target="glob")


def _emit_search(tool: str, path: str, pattern: str, count: int, first: list[str]) -> None:
    """Zgłasza zdarzenie podglądu operatora po wyszukiwaniu: liczba trafień i pierwsze 10 pozycji."""
    events.search(tool, path, pattern, count, first)


def _emit_grep(options: search.GrepOptions, found: search.GrepResult, files_matched: int, sort: str, mode: str = "content") -> None:
    """Zgłasza podgląd wyszukiwania zgodny z trybem wyniku: `plik:wiersz` (content), ścieżki (files_with_matches), `plik:liczba` (count)."""
    target = options.paths[0] if len(options.paths) == 1 else ", ".join(options.paths)
    ordered = list(search._ordered_paths(found, sort))  # noqa: SLF001 — ta sama kolejność co w wyniku
    if options.files_without_match:
        count, first = files_matched, list(found.without_match)
    elif mode == "files_with_matches":
        count, first = files_matched, [path for path in ordered if found.files[path]["count"]]
    elif mode == "count":
        count = found.matches_total
        first = [f"{path}:{found.files[path]['count']}" for path in ordered if found.files[path]["count"]]
    else:
        count = found.matches_total
        first = []
        for path in ordered:
            first += [f"{path}:{number}" for kind, number, _, _ in found.files[path]["items"] if kind == "m"]
            if len(first) >= events.FIRST_HITS:
                break
    _emit_search("SearchContent", target, options.pattern, count, first)


def _glob_handler(arg: dict, ctx) -> core.ToolResult:
    pattern = core.text_argument(arg, "pattern", required=True)
    if ctx.cursor:
        limit = core.integer_argument(arg, "limit", _setting_int(ctx, "GLOB_MAX_RESULTS", None, 1000), 1, 10**6)
        descriptor = _glob_sizes_descriptor(ctx)
        return _glob_sizes_cursor_page(ctx, limit, descriptor) if descriptor else _cursor_page(ctx, limit, "glob")
    sizes = arg.get("view") == "sizes"
    if sizes and arg.get("type") == "d":
        raise core.ArgumentError("Widok sizes agreguje rozmiary plików: pole type=d jest niedozwolone razem z view=sizes; należy użyć type f albo l.")
    base, relative_pattern = _split_absolute_pattern(pattern, core.text_argument(arg, "path"))
    root = _guarded(base or os.getcwd(), "list", "SearchFile")
    _require_exists(root, base or ".", directory=True)
    options = _glob_options(arg, ctx, root, relative_pattern)
    columns = _glob_columns(arg)
    found = _glob_tracked_search(options, root)
    entries = search.sort_entries(found.entries, options.sort, options.order)
    data = _glob_data(found, entries)
    _emit_search("SearchFile", root, relative_pattern, len(entries), [entry["path"] for entry in entries])
    control = ["warn: przeszukiwanie przerwane po przekroczeniu limitu czasu; wynik niepełny"] if found.timed_out else []
    common: dict[str, Any] = {"hidden_by_policy": found.hidden_by_policy, "target": f"{relative_pattern} w {root}",
                              "limits_hit": ["timeout"] if found.timed_out else []}
    if sizes:
        return _glob_sizes_result(arg, ctx, entries, root, data, control, common)
    if arg.get("count_only"):
        return core.ToolResult(data=data, text=str(len(entries)), control=control, etag=cache.etag(str(len(entries))), allow_save=False, **common)
    if not entries:
        return core.ToolResult(data=data, text="0", control=control, etag=cache.etag("0"), **common)
    limit = core.integer_argument(arg, "limit", _setting_int(ctx, "GLOB_MAX_RESULTS", None, 1000), 1, 10**6)
    offset = core.integer_argument(arg, "offset", 0, 0, 10**9)
    if columns and core.choice_argument(arg, "view", ("list", "tree"), "list") != "tree" and arg.get("group_by") not in ("dir", "ext"):
        style = core.choice_argument(arg, "path_style", ("absolute", "relative", "factored"), "absolute")
        shown, paging, cursor = _page_items(ctx, entries, offset, limit, "glob", _glob_render({"columns": columns, "root": root, "style": style}))
    else:
        shown, paging, cursor = _page_items(ctx, core.scrub(_glob_items(arg, entries, root, columns)), offset, limit, "glob")
    text = "\n".join(shown)
    if ctx.fmt == "json" and not arg.get("group_by") and arg.get("view") != "tree" and arg.get("path_style") != "factored":
        data["entries"] = entries[offset:offset + len(shown)]
    data["truncated"] = bool(paging)
    return core.ToolResult(data=data, text=text, control=paging + control, etag=cache.etag(text), next_cursor=cursor,
                           truncated=bool(paging), **common)


def _grep_roots(arg: dict) -> list[str]:
    requested = ([core.text_argument(arg, "path")] if core.text_argument(arg, "path") else []) + _string_list(arg.get("paths"), "paths", MAX_GREP_PATHS)
    roots = []
    for target in requested or [os.getcwd()]:
        real = _guarded(target, "grep", "SearchContent")
        _require_exists(real, target)
        roots.append(real)
    return roots


def _grep_options(arg: dict, ctx, roots: list[str], mode: str) -> search.GrepOptions:
    context = core.integer_argument(arg, "-C", 0, 0, 100)
    exclusions: list[str] = []
    for root in roots:
        if os.path.isdir(root):
            exclusions += guard.exclusion_globs(root)
    content = mode == "content"
    return search.GrepOptions(
        pattern=core.text_argument(arg, "pattern", required=True, high=5000), paths=roots, glob=core.text_argument(arg, "glob"),
        type=core.text_argument(arg, "type"), ignore_case=_flag(arg, "-i"),
        before=core.integer_argument(arg, "-B", context, 0, 100) if content else 0,
        after=core.integer_argument(arg, "-A", context, 0, 100) if content else 0, multiline=_flag(arg, "multiline"),
        fixed=_flag(arg, "fixed_strings"), max_count=core.integer_argument(arg, "max_count_per_file", 0, 0, 10**6),
        threads=_setting_int(ctx, "GREP_THREADS", arg.get("threads"), 0),
        max_filesize=core.text_argument(arg, "max_filesize") or ctx.setting("GREP_MAX_FILESIZE", None, "10M"),
        files_without_match=_flag(arg, "files_without_match"), exclusion_globs=list(dict.fromkeys(exclusions)),
        backend=ctx.setting("GREP_BACKEND", None, "rg") or "rg", timeout_s=float(ctx.setting("GREP_TIMEOUT_S", None, 60, kind="int")),
        only_matching=_flag(arg, "only_matching") and content)


def _apply_replace(found: search.GrepResult, options: search.GrepOptions, replacement: str) -> None:
    flags = (re.IGNORECASE if options.ignore_case else 0) | (re.DOTALL | re.MULTILINE if options.multiline else 0)
    try:
        expression = re.compile(re.escape(options.pattern) if options.fixed else options.pattern, flags)
    except re.error as error:
        raise core.ToolError("invalid_argument", f"Pole replace wymaga wzorca zgodnego z Python re: {error}.") from None
    template = re.sub(r"\$(\d+)", r"\\\1", re.sub(r"\$\{(\w+)\}", r"\\g<\1>", replacement))
    try:
        expression.sub(template, "")
    except (re.error, IndexError) as error:
        raise core.ToolError("invalid_argument", f"Pole replace ma niepoprawny szablon zamiany: {error}.",
                             "Grupy zapisuj jako $1 albo ${nazwa}.") from None
    for path in found.order:
        entry = found.files[path]
        entry["items"] = [(kind, number, expression.sub(template, text) if kind == "m" else text, offset)
                          for kind, number, text, offset in entry["items"]]


def _grep_mode(arg: dict, ctx, found: search.GrepResult, mode: str, files_matched: int, notes: list[str]) -> str:
    """Zwraca tryb wyniku: przy `adaptive` i wielu trafieniach zwraca liczniki zamiast treści (z podpowiedzią w `notes`)."""
    adaptive_limit = _setting_int(ctx, "GREP_COUNT_FIRST_MAX", None, 50)
    if _flag(arg, "adaptive") and mode == "content" and 0 < adaptive_limit < found.matches_total:
        notes.append(f"hint: {found.matches_total} dopasowań w {files_matched} plikach; zawęź path, glob lub type, potem content")
        return "count"
    return mode


def _grep_items(arg: dict, ctx, found: search.GrepResult, options: search.GrepOptions, summary: tuple[str, int],
                notes: list[str]) -> list[str]:
    """Wiersze wyniku; `summary` to (tryb wyjścia, liczba plików z trafieniem)."""
    mode, files_matched = summary
    if options.files_without_match:
        return list(found.without_match)
    count_by = arg.get("count_by") or ""
    if count_by not in ("", "file", "dir", "ext"):
        raise core.ArgumentError("Pole count_by przyjmuje wartości: file, dir, ext.")
    mode = _grep_mode(arg, ctx, found, mode, files_matched, notes)
    content = mode == "content"
    enclosing = search.python_enclosing({}) if _flag(arg, "enclosing") and content else None
    items = search.grep_lines(
        found, mode, "compact" if ctx.fmt == "compact" else "text", numbers=_flag(arg, "-n", True),
        max_columns=_setting_int(ctx, "GREP_MAX_LINE_CHARS", arg.get("max_columns"), 500),
        context=bool(options.before or options.after) and content, dedupe=_flag(arg, "dedupe_lines") and content,
        count_by=count_by, enclosing=enclosing, sort=arg.get("sort") or "")
    return [line.strip() if not line.startswith("  ") else "  " + line.strip() for line in items] if _flag(arg, "trim") else items


def _grep_matches(found: search.GrepResult, max_columns: int, limit: int) -> list[dict]:
    matches = []
    for path in found.order:
        for kind, number, line, byte_offset in found.files[path]["items"]:
            matches.append({"path": path, "line": number, "offset": byte_offset, "kind": "match" if kind == "m" else "context",
                            "text": ops.truncate_line(line, max_columns)})
    return matches[:limit or len(matches)][:2000]


def _run_grep(arg: dict, options: search.GrepOptions, mode: str) -> search.GrepResult:
    """Wyszukuje i przekształca błędy programu na błędy narzędzia; `replace` działa tylko w trybie content."""
    try:
        found = search.run_grep(options, guard.is_protected)
    except FileNotFoundError as error:
        raise core.ToolError("not_found", str(error), "Ustaw DANACO_CODE_MCP_FILES_GREP_BACKEND na program rg z katalogu programów.") from None
    if found.error:
        raise core.ToolError("invalid_argument", f"Wzorzec odrzucony przez {options.backend}: {found.error}",
                             "Tekst dosłowny: fixed_strings=true; lookaround wymaga PCRE2.")
    if arg.get("replace") is not None and mode == "content":
        _apply_replace(found, options, str(arg["replace"]))
    return found


def _grep_data(found: search.GrepResult, options: search.GrepOptions) -> tuple[dict[str, Any], int, list[str]]:
    """Zwraca krotkę (dane wyniku, liczba plików z trafieniem, ostrzeżenia)."""
    files_matched = len(found.without_match) if options.files_without_match else sum(1 for path in found.order if found.files[path]["count"])
    data: dict[str, Any] = {"files_searched": found.files_searched, "files_matched": files_matched, "matches_total": found.matches_total}
    if found.hidden_by_policy:
        data["hidden_by_policy"] = found.hidden_by_policy
    notes: list[str] = []
    if found.timed_out:
        data["timed_out"] = True
        notes.append("warn: przeszukiwanie przerwane po przekroczeniu limitu czasu; wynik niepełny")
    return data, files_matched, notes


def _grep_handler(arg: dict, ctx) -> core.ToolResult:
    if ctx.cursor:
        return _cursor_page(ctx, core.integer_argument(arg, "head_limit", _setting_int(ctx, "GREP_MAX_MATCHES", None, 1000), 0, 10**7), "grep")
    mode = core.choice_argument(arg, "output_mode", ("content", "files_with_matches", "count"), "files_with_matches")
    options = _grep_options(arg, ctx, _grep_roots(arg), mode)
    found = _run_grep(arg, options, mode)
    data, files_matched, notes = _grep_data(found, options)
    _emit_grep(options, found, files_matched, arg.get("sort") or "", mode)
    common: dict[str, Any] = {"hidden_by_policy": found.hidden_by_policy, "target": options.pattern,
                              "limits_hit": ["timeout"] if found.timed_out else []}
    items = _grep_items(arg, ctx, found, options, (mode, files_matched), notes)
    if not items:
        data["truncated"] = False
        return core.ToolResult(data=data, text="0", control=notes, etag=cache.etag("0"), **common)
    head_limit = core.integer_argument(arg, "head_limit", _setting_int(ctx, "GREP_MAX_MATCHES", None, 1000), 0, 10**7)
    offset = core.integer_argument(arg, "offset", 0, 0, 10**9)
    shown, paging, cursor = _page_items(ctx, items, offset, head_limit, "grep")
    text = "\n".join(shown)
    data["truncated"] = bool(paging)
    if cursor:
        data["next_offset"] = offset + len(shown)
    if ctx.fmt == "json" and mode == "content":
        data["matches"] = _grep_matches(found, _setting_int(ctx, "GREP_MAX_LINE_CHARS", arg.get("max_columns"), 500), head_limit)
    return core.ToolResult(data=data, text=text, verbatim=text if mode == "content" and not options.files_without_match else "",
                           control=paging + notes, etag=cache.etag(text), next_cursor=cursor, truncated=bool(paging),
                           links=_grep_links(arg, mode, options, items), **common)


def _grep_links(arg: dict, mode: str, options: search.GrepOptions, items: list[str]) -> list[dict[str, str]]:
    """Odnośniki `file://` do plików z trafieniem (kolejność wyniku) przy `files_with_matches`, gdy plików jest najwyżej
    `DANACO_CODE_MCP_CORE_RESULT_LINKS_MAX`; przy `content`, `count`, `count_by` i `files_without_match` brak odnośników."""
    if mode != "files_with_matches" or options.files_without_match or arg.get("count_by"):
        return []
    if len(items) > max(1, int(core.setting("CORE", "RESULT_LINKS_MAX", default=20, kind="int"))):
        return []
    return [core.link_item(path) for path in items if path.startswith("/")]  # Rdzeń zamienia ścieżkę bezwzględną na `file://`.


def _stat_row(entry: dict, columns: list[str], want_hash: bool, known: dict[str, str]) -> str:
    path = entry["path"]
    if not entry["exists"]:
        return f"{path}\tmissing"
    if known.get(path) and entry.get("sha256", "").startswith(known[path]):
        return f"{path}\t="
    cells = [str(entry.get(column, "-")) for column in columns if column not in ("exists", "protected")]
    if "protected" in columns:
        cells.append("0")
    if want_hash and "sha256" not in columns and entry.get("sha256"):
        cells.append(entry["sha256"])
    return "\t".join([path, *cells] if cells else [path, "1"])


def _stat_hash_plan(paths: list[str], columns: list[str], want_hash: bool, known: dict[str, str]) -> tuple[int, int]:
    """Liczba i łączny rozmiar plików zwykłych, których sha256 policzy `Stat` (do powiadomień postępu); błąd ścieżki daje pominięcie."""
    count = size = 0
    scanning = bool({"sha256", "lines", "encoding", "eol"} & set(columns))
    for original in paths:
        if not (scanning or want_hash or original in known) or guard.is_protected(original):
            continue
        try:
            info = os.lstat(guard.canonical(original)[0])
        except Exception:  # noqa: BLE001 — plan jest pomocniczy; właściwy błąd zgłosi pętla wywołania
            continue
        if stat.S_ISREG(info.st_mode):
            count += 1
            size += info.st_size
    return count, size


def _stat_handler(arg: dict, ctx) -> core.ToolResult:
    paths = _string_list(arg.get("paths"), "paths", MAX_STAT_PATHS)
    if not paths:
        raise core.ToolError("invalid_argument", "Pole paths jest wymagane.", 'Przykład: paths=["/ścieżka/plik.py"].')
    columns = _string_list(arg.get("columns"), "columns", len(search.STAT_COLUMNS)) or ["type", "size", "mtime"]
    unknown = [name for name in columns if name not in search.STAT_COLUMNS]
    if unknown:
        raise core.ArgumentError(f"Pole columns zawiera nieznane wartości {', '.join(unknown)}; dozwolone: {', '.join(search.STAT_COLUMNS)}.")
    known = _hash_map(arg.get("known"), "known")
    want_hash = _flag(arg, "hash")
    entries: list[dict] = []
    rows: list[str] = []
    hidden = 0
    hash_total, hash_bytes = _stat_hash_plan(paths, columns, want_hash, known)
    hash_done = [0]
    progress = mcp_notify.ticker(lambda: f"liczę sha256 · {hash_done[0]}/{hash_total}") if hash_bytes > STAT_HASH_PROGRESS_BYTES else contextlib.nullcontext()
    with progress:
        for original in paths:
            if guard.is_protected(original):
                hidden += 1
                entries.append({"path": original, "protected": True})
                rows.append(f"{original}\tprotected")
                guard.audit({"event": "path", "tool": "Stat", "op": "stat", "decision": "deny"})
                continue
            _guarded(original, "stat", "Stat")
            entry = search.stat_entry(guard.canonical(original)[0], columns, want_hash or original in known)  # Lstat: dowiązanie jest typu l.
            entry["path"] = original
            if "sha256" in entry:
                hash_done[0] += 1
            entries.append(entry)
            rows.append(_stat_row(entry, columns, want_hash, known))
    if len(paths) == 1 and hidden:
        raise guard.PolicyDenied()
    text = "\n".join(rows)
    data: dict = {"count": len(paths)}
    if ctx.fmt == "json":
        data["entries"] = entries
    if hidden:
        data["hidden_by_policy"] = hidden
    result = core.ToolResult(data=data, text=text, etag=cache.etag(text), hidden_by_policy=hidden, target=f"{len(paths)} ścieżek")
    for entry in entries:  # Odnośniki dotyczą istniejących plików zwykłych spoza listy chronionej; katalogi i dowiązania nie dostają bloku.
        if entry.get("exists") and entry.get("type") == "f" and not entry.get("protected"):
            result.add_link(guard.canonical(entry["path"])[0], "", "", os.path.basename(entry["path"]))
    return result


READ_DESCRIPTION = """Czyta plik tekstowy, obraz, PDF albo notebook i zwraca treść z numerami wierszy; odczyt jest zapisywany w stanie sesji.

# Instrukcje
- Zakres treści wybiera jeden selektor: offset z limit, ranges, tail, around, symbol albo json_path.
- Bez selektora wynik ma najwyżej 2000 wierszy i max_chars znaków; dalszą część zwraca offset równy next_offset.
- Pierwszy wiersz wyniku (@ etag=…) zawiera etag; unchanged_since o wartości etag zwraca wynik bez treści, gdy plik nie zmienił się.
- Ścieżki chronione są odrzucane bez ujawnienia zawartości.
- syntax=symbols zwraca tylko listę funkcji i klas Pythona z numerami wierszy, bez treści.

NIE należy czytać plików binarnych ani katalogów; do listy plików służy SearchFile, do treści wielu plików SearchContent.

Przykład: file_path „/ścieżka/plik.py”, offset 100, limit 50."""

GLOB_DESCRIPTION = """Wyszukuje pliki i katalogi po wzorcu glob i zwraca ścieżki posortowane od najnowszych.

# Instrukcje
- Wpisy ukryte (nazwa z kropką) wymagają include_hidden=true albo kropki we wzorcu; wzorzec bezwzględny jest dozwolony.
- Wynik ponad limit jest stronicowany; kolejną stronę zwraca cursor z wiersza końcowego wyniku.
- Ścieżki chronione są pomijane; liczba pominiętych to hidden_by_policy.
- view=sizes zwraca wiersz na katalog (rozmiar, liczba plików, ścieżka; od największych) i wiersz razem; group_depth ogranicza głębokość, type=d jest odrzucane.

NIE należy używać do szukania treści plików; służy do tego SearchContent.

Przykład: pattern „*.py”, path „/ścieżka/projekt”, sort „mtime”."""

GREP_DESCRIPTION = """Przeszukuje treść plików wyrażeniem regularnym (ripgrep) i zwraca pliki, liczby albo dopasowane wiersze.

# Instrukcje
- Kontekst trafień (-A, -B, -C) działa z output_mode=content; paths dodaje kolejne pliki do path.
- Wynik ponad head_limit jest stronicowany; kolejną stronę zwraca cursor z wiersza końcowego wyniku.
- Ścieżki chronione są pomijane; liczba pominiętych to hidden_by_policy.

NIE należy używać do listy plików po nazwie; służy do tego SearchFile.

Przykład: pattern „def \\w+”, glob „*.py”, output_mode „content”."""

STAT_DESCRIPTION = """Zwraca metadane wielu ścieżek bez czytania treści: istnienie, typ, rozmiar, czas zmiany, sha256.

# Instrukcje
- Ścieżka nieistniejąca ma w wierszu missing; ścieżka chroniona ma protected i żadnych metadanych.
- Wiersz wyniku: ścieżka, tabulator, wartości kolumn rozdzielone tabulatorem.

NIE należy używać do odczytu treści; służy do tego Read.

Przykład: paths [„/ścieżka/a.py”, „/ścieżka/b.py”], columns [„size”, „mtime”]."""

UNSET = "brak"


def _read_schema() -> tuple[dict, dict, dict]:
    properties = {
        "file_path": prop("string", "Ścieżka bezwzględna pliku do odczytu", "brak (wymagany, gdy paths jest pominięty)"),
        "offset": prop("integer", "Numer pierwszego wiersza; 0 oznacza 1", "1", minimum=0),
        "limit": prop("integer", "Liczba wierszy do odczytu", "2000", minimum=1),
        "pages": prop("string", "Strony PDF (3, 1-5 albo 2,5-7); najwyżej 20 stron", "pierwsze 20 stron"),
        "ranges": prop("array", "Przedziały wierszy [[od, do], ...]; najwyżej 50", UNSET,
                       items={"type": "array", "items": {"type": "integer"}}),
        "tail": prop("integer", "Liczba ostatnich wierszy pliku", UNSET, minimum=1),
        "around": prop("object", "Okolice trafień {pattern: wyrażenie regularne, context: 0–100, domyślnie 3}", UNSET,
                       properties={"pattern": {"type": "string"}, "context": {"type": "integer"}}, required=["pattern"]),
        "paths": prop("array", "Dodatkowe pliki do odczytu; razem z file_path najwyżej 20", UNSET, items={"type": "string"}),
        "syntax": prop("string", "Wartość outline zwraca zarys pliku; symbols zwraca wyłącznie listę funkcji i klas Pythona z numerami wierszy "
                       "(bez treści)", UNSET, enum=["outline", "symbols"]),
        "symbol": prop("string", "Funkcja lub klasa Pythona do odczytu (Klasa.metoda)", UNSET),
        "header_only": prop("boolean", "Zwraca tylko rozmiar, sha256, EOL, kodowanie i liczbę wierszy", "false"),
        "numbers": prop("boolean", "Dodaje numery wierszy", "true"),
        "max_chars": prop("integer", "Najwyższa liczba znaków wyniku", "10000", minimum=200, maximum=10000),
        "max_columns": prop("integer", "Najwyższa liczba znaków w wierszu; reszta jest obcinana", "4000", minimum=20),
        "outline_first": prop("boolean", "Zwraca zarys pliku, gdy wywołanie nie ma selektora, offset ani limit", "false"),
        "json_path": prop("string", "Ścieżka w pliku JSON (a.b[0].c)", UNSET),
        "json_depth": prop("integer", "Głębokość podglądu JSON; 1 pokazuje klucze najwyższego poziomu", UNSET,
                           minimum=0, maximum=20),
        "diff_since": prop("string", "Początek sha256 poprzedniego odczytu albo last; wynik zawiera diff względem tego odczytu", UNSET),
        "known": prop("object", "Znane sha256 plików {ścieżka: początek sha256, co najmniej 6 znaków}; plik zgodny daje wiersz = "
                      "zamiast treści (odczyt wielu plików)", UNSET, additionalProperties={"type": "string"}),
        "pdf_mode": prop("string", "Tryb PDF: text albo image (strony jako obrazy, najwyżej 3)", "text", enum=["text", "image"]),
        "encoding": prop("string", "Kodowanie pliku (nazwa kodeka Pythona)", "wykrywane (utf-8, cp1250, iso-8859-2)"),
    }
    levels = dict.fromkeys(("ranges", "tail", "around", "paths", "syntax", "symbol", "header_only", "numbers", "max_chars", "outline_first", "json_path", "json_depth", "diff_since", "known", "pdf_mode", "pages"), "S")
    levels.update({"max_columns": "F", "encoding": "F"})
    result = {
        "path": {"type": "string"}, "kind": {"type": "string"}, "size": {"type": "integer"}, "mtime": {"type": "string"},
        "sha256": {"type": "string"}, "encoding": {"type": "string"}, "eol": {"type": "string"}, "byte_order_mark": {"type": "boolean"},
        "lines": {"type": "integer"}, "from": {"type": "integer"}, "to": {"type": "integer"}, "next_offset": {"type": "integer"},
        "truncated": {"type": "boolean"}, "pages": {"type": "integer"}, "pages_read": {"type": "integer"}, "mime": {"type": "string"},
        "width": {"type": "integer"}, "height": {"type": "integer"}, "outline": {"type": "string"}, "files": {"type": "array"},
        "files_read": {"type": "integer"}, "overflow_file": {"type": "string"}, "hidden_by_policy": {"type": "integer"},
        "body": {"type": "string"}, "first": {"type": "integer"}, "last": {"type": "integer"}, "bytes": {"type": "integer"},
        "converted": {"type": "boolean"}, "around_hits": {"type": "integer"}}
    return properties, levels, result


def _glob_schema() -> tuple[dict, dict, dict]:
    properties = {
        "pattern": prop("string", "Wzorzec glob: *, ** (podkatalogi), ?, [abc], {a,b}", "brak (wymagany)"),
        "path": prop("string", "Katalog startowy wyszukiwania", "katalog roboczy"),
        "sort": prop("string", "Klucz sortowania: mtime, name albo size", "mtime", enum=["mtime", "name", "size"]),
        "order": prop("string", "Kierunek sortowania: asc albo desc", "desc dla mtime i size, asc dla name", enum=["asc", "desc"]),
        "limit": prop("integer", "Najwyższa liczba wpisów na stronie", "1000", minimum=1),
        "offset": prop("integer", "Liczba pominiętych wpisów", "0", minimum=0),
        "type": prop("string", "Typ wpisu: f (plik), d (katalog) albo l (dowiązanie)", "f", enum=["f", "d", "l"]),
        "max_depth": prop("integer", "Największa głębokość podkatalogów; 0 oznacza brak limitu", "0", minimum=0),
        "newer_than": prop("string", "Tylko wpisy nowsze niż: data ISO, czas względny (2h, 7d) albo ścieżka pliku wzorcowego", UNSET),
        "older_than": prop("string", "Tylko wpisy starsze niż: data ISO, czas względny (2h, 7d) albo ścieżka pliku wzorcowego", UNSET),
        "include_hidden": prop("boolean", "Uwzględnia wpisy ukryte (nazwa z kropką)", "false"),
        "respect_gitignore": prop("boolean", "Pomija pliki z .gitignore (tylko type f)", "false"),
        "exclude": prop("array", "Wzorce wykluczeń w składni gitignore; najwyżej 50", UNSET, items={"type": "string"}),
        "count_only": prop("boolean", "Zwraca samą liczbę wpisów", "false"),
        "group_by": prop("string", "Liczniki zamiast listy: dir albo ext; none zwraca listę", UNSET, enum=["dir", "ext", "none"]),
        "group_depth": prop("integer", "Głębokość grupowania katalogów", "1", minimum=1, maximum=20),
        "columns": prop("array", "Kolumny po ścieżce: size, mtime, mode, type, lines", "same ścieżki", items={"type": "string"}),
        "path_style": prop("string", "Ścieżki: absolute, relative albo factored (wspólny prefiks raz)", "absolute",
                           enum=["absolute", "relative", "factored"]),
        "view": prop("string", "Widok: list, tree (drzewo z licznikami) albo sizes (drzewo katalogów z sumą rozmiarów i liczbą plików do "
                     "głębokości group_depth, od największych)", "list", enum=["list", "tree", "sizes"]),
        "exclude_preset": prop("array", "Zestawy wykluczeń: vcs, deps, build, cache albo none", "vcs", items={"type": "string"}),
        "min_size": prop("string", "Najmniejszy rozmiar pliku (10k, 2M, 1G)", UNSET),
        "max_size": prop("string", "Największy rozmiar pliku (10k, 2M, 1G)", UNSET),
        "name_regex": prop("string", "Wyrażenie regularne nazwy pliku; najwyżej 1000 znaków", UNSET),
    }
    levels = dict.fromkeys(("sort", "order", "limit", "offset", "type", "max_depth", "include_hidden", "exclude", "count_only", "group_by", "group_depth", "columns", "path_style", "view", "exclude_preset", "newer_than", "older_than", "respect_gitignore"), "S")
    levels.update(dict.fromkeys(("min_size", "max_size", "name_regex"), "F"))
    result = {"total": {"type": "integer"}, "scanned": {"type": "integer"}, "hidden_by_policy": {"type": "integer"},
              "excluded_by_preset": {"type": "integer"}, "truncated": {"type": "boolean"}, "entries": {"type": "array"}}
    return properties, levels, result


def _grep_schema() -> tuple[dict, dict, dict]:
    properties = {
        "pattern": prop("string", "Wyrażenie regularne ripgrep do wyszukania; najwyżej 5000 znaków", "brak (wymagany)"),
        "path": prop("string", "Plik lub katalog do przeszukania", "katalog roboczy"),
        "glob": prop("string", "Filtr nazw plików w składni glob (*.py)", UNSET),
        "type": prop("string", "Typ plików ripgrep (rg --type-list)", UNSET),
        "output_mode": prop("string", "Wynik: files_with_matches (pliki), content (wiersze) albo count (liczby)", "files_with_matches",
                            enum=["content", "files_with_matches", "count"]),
        "-A": prop("integer", "Wiersze kontekstu po trafieniu, 0–100; tylko output_mode=content", "wartość -C (0)", minimum=0),
        "-B": prop("integer", "Wiersze kontekstu przed trafieniem, 0–100; tylko output_mode=content", "wartość -C (0)", minimum=0),
        "-C": prop("integer", "Wiersze kontekstu przed i po trafieniu, 0–100; tylko output_mode=content", "0", minimum=0),
        "-i": prop("boolean", "Ignoruje wielkość liter", "false"),
        "-n": prop("boolean", "Numeruje wiersze; tylko output_mode=content", "true"),
        "multiline": prop("boolean", "Dopuszcza dopasowanie przez granice wierszy", "false"),
        "head_limit": prop("integer", "Najwyższa liczba wierszy wyniku na stronie; 0 oznacza brak limitu", "1000", minimum=0),
        "offset": prop("integer", "Liczba pominiętych wierszy wyniku", "0", minimum=0),
        "fixed_strings": prop("boolean", "Traktuje pattern jako tekst dosłowny", "false"),
        "sort": prop("string", "Kolejność plików: path albo mtime", "kolejność ripgrep", enum=["path", "mtime"]),
        "max_columns": prop("integer", "Najwyższa liczba znaków w wierszu wyniku; dłuższy wiersz jest obcinany", "500", minimum=20),
        "max_count_per_file": prop("integer", "Najwyższa liczba trafień w jednym pliku; 0 oznacza brak limitu", "0", minimum=0),
        "files_without_match": prop("boolean", "Zwraca pliki bez trafień", "false"),
        "adaptive": prop("boolean", "Zwraca liczniki zamiast treści, gdy trafień jest więcej niż 50", "false"),
        "count_by": prop("string", "Liczniki grupowane według file, dir albo ext", UNSET, enum=["file", "dir", "ext"]),
        "dedupe_lines": prop("boolean", "Zwija identyczne wiersze z liczbą wystąpień", "false"),
        "only_matching": prop("boolean", "Zwraca same dopasowane fragmenty; tylko output_mode=content", "false"),
        "trim": prop("boolean", "Usuwa białe znaki z początku i końca wierszy", "false"),
        "enclosing": prop("boolean", "Dodaje nazwę obejmującej funkcji lub klasy Pythona", "false"),
        "replace": prop("string", "Szablon zamiany z grupami $1; podgląd w output_mode=content, bez zapisu", UNSET),
        "paths": prop("array", "Dodatkowe pliki do przeszukania; najwyżej 200", UNSET, items={"type": "string"}),
        "threads": prop("integer", "Liczba wątków ripgrep; 0 oznacza wybór automatyczny", "0", minimum=0),
        "max_filesize": prop("string", "Największy przeszukiwany plik w formacie 10M", "10M"),
    }
    levels = dict.fromkeys(("fixed_strings", "sort", "max_columns", "max_count_per_file", "files_without_match", "adaptive", "count_by", "dedupe_lines", "only_matching", "trim", "enclosing", "paths"), "S")
    levels.update(dict.fromkeys(("replace", "threads", "max_filesize"), "F"))
    result = {"files_searched": {"type": "integer"}, "files_matched": {"type": "integer"}, "matches_total": {"type": "integer"},
              "truncated": {"type": "boolean"}, "next_offset": {"type": "integer"}, "hidden_by_policy": {"type": "integer"},
              "timed_out": {"type": "boolean"}, "matches": {"type": "array"}}
    return properties, levels, result


def _stat_schema() -> tuple[dict, dict]:
    properties = {
        "paths": prop("array", "Ścieżki do sprawdzenia; najwyżej 200", "brak (wymagany)", items={"type": "string"}),
        "columns": prop("array", "Kolumny: exists, type, size, mtime, mode, account, symlink, sha256, lines, encoding, eol, protected",
                        "type, size, mtime", items={"type": "string"}),
        "hash": prop("boolean", "Dodaje sha256 plików", "false"),
        "known": prop("object", "Znane sha256 {ścieżka: początek sha256}; plik zgodny ma w wierszu =", UNSET, additionalProperties={"type": "string"}),
    }
    return properties, {"entries": {"type": "array"}, "count": {"type": "integer"}, "hidden_by_policy": {"type": "integer"}}


def _first_arg(key: str):
    return lambda arg: arg.get(key) or "-"


def tool_specs() -> dict:
    """Zwraca narzędzia odczytu serwera plików; to interfejs modułów narzędzi używany przez `program.py`."""
    read_properties, read_levels, read_result = _read_schema()
    glob_properties, glob_levels, glob_result = _glob_schema()
    grep_properties, grep_levels, grep_result = _grep_schema()
    stat_properties, stat_result = _stat_schema()
    return {
        "Read": core.ToolSpec("Read", _read_handler, "Odczyt pliku", READ_DESCRIPTION, read_properties, [], READ_ANNOTATIONS,
                                     read_result, "read", levels=read_levels, target=_first_arg("file_path"), etag_line=True,
                                     mask_output=True),
        "SearchFile": core.ToolSpec("SearchFile", _glob_handler, "Wyszukiwanie plików", GLOB_DESCRIPTION, glob_properties, ["pattern"],
                                     READ_ANNOTATIONS, glob_result, "read", levels=glob_levels, target=_first_arg("pattern")),
        "SearchContent": core.ToolSpec("SearchContent", _grep_handler, "Wyszukiwanie w treści", GREP_DESCRIPTION, grep_properties, ["pattern"],
                                     READ_ANNOTATIONS, grep_result, "read", levels=grep_levels, target=_first_arg("pattern"), mask_output=True),
        "Stat": core.ToolSpec("Stat", _stat_handler, "Metadane ścieżek", STAT_DESCRIPTION, stat_properties, ["paths"],
                                     READ_ANNOTATIONS, stat_result, "read", target=lambda arg: ",".join(arg.get("paths") or [])[:80] or "-"),
    }

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
