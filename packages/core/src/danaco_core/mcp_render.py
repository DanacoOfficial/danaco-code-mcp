# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           packages/core/src/danaco_core/mcp_render.py
# Responsibility:   Czyszczenie i renderowanie tekstu wyniku oraz kontrola formy odpowiedzi.
# Dependencies:     packages/core/src/danaco_core/mcp_settings.py, packages/core/src/danaco_core/mcp_tool_types.py
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Czyszczenie i renderowanie tekstu wyniku oraz kontrola formy odpowiedzi.

Renderowanie jest deterministyczne (`render_text`: text, json, markdown, compact). Funkcja `lint_text` zgłasza wypełniacze,
linie ozdobne, puste pola i pola techniczne w tekście odpowiedzi.
"""
from __future__ import annotations


import json
import re
import unicodedata
from collections.abc import Iterable
from typing import Any

from typing import TYPE_CHECKING


if TYPE_CHECKING:
    from danaco_core.mcp_tool_types import ToolResult


_CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
_ANSI = re.compile(r"\x1b\[[0-9;?]*[ -/]*[@-~]")
_FILLERS = ("Sukces", "Success", "Gotowe", "Done", "Wynik:", "Result:", "Operacja zakończona", "Poniżej", "Oto ")
_TECHNICAL_FIELD_NAMES = ("elapsed_ms", "request_id", "bytes_out", "est_tokens", "cached", "saved_tokens_est", "limits_hit")
_RULE_LINE = re.compile(r"^[=\-_*#~─━═┌└│]{3,}$")
_EMPTY_FIELD = re.compile(r"=(None|null|\[\]|\{\})(\s|$)")


_SURROGATE = re.compile("[\ud800-\udfff]")


def _surrogate_text(match: re.Match[str]) -> str:
    """Funkcja zamienia znak zastępczy bajtu spoza UTF-8 na zapis `\\xNN`, a inny znak zastępczy na znak U+FFFD."""
    code = ord(match.group())
    return f"\\x{code - 0xDC00:02x}" if 0xDC80 <= code <= 0xDCFF else "�"


def scrub(value: Any) -> Any:
    """Zamienia znaki zastępcze (bajty spoza UTF-8 w nazwach plików) na zapis `\\xNN`, aby wynik dało się zapisać jako UTF-8.

    Działa rekurencyjnie na napisach, listach, krotkach i słownikach; inne wartości zwraca bez zmian."""
    if isinstance(value, str):
        return _SURROGATE.sub(_surrogate_text, value) if _SURROGATE.search(value) else value
    if isinstance(value, list):
        return [scrub(item) for item in value]
    if isinstance(value, tuple):
        return tuple(scrub(item) for item in value)
    if isinstance(value, dict):
        return {scrub(key): scrub(item) for key, item in value.items()}
    return value


def sanitize(text: str) -> str:
    """Usuwa BOM, sekwencje ANSI, znaki sterujące (poza nową linią i tabulatorem) oraz puste wiersze na początku i końcu."""
    text = _ANSI.sub("", scrub(text).lstrip("\ufeff")).replace("\r\n", "\n")
    return _CONTROL.sub("", text).strip("\n")


def kv_value(value: Any) -> str:
    """Wartość pary klucz=wartość: w cudzysłowie, gdy zawiera spację, tabulator, = albo \"; wartość logiczna jako 1 albo 0."""
    if isinstance(value, bool):
        return "1" if value else "0"
    text = str(value)
    if not text or re.search(r"[\s=\"]", text):
        return '"' + text.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n") + '"'
    return text


def _empty(value: Any) -> bool:
    """Wartość pusta: None, "", [] albo {}; 0 i False niosą informację i zostają."""
    return value is None or value == "" or value == [] or value == {}


def render_pairs(data: dict[str, Any], order: list[str] | None = None) -> str:
    """Zwraca wiersz `klucz=wartość` z pól skalarnych niepustych, w podanej kolejności."""
    keys = order if order is not None else list(data)
    return " ".join(f"{k}={kv_value(data[k])}" for k in keys if k in data and not _empty(data[k])
                    and isinstance(data[k], (str, int, float, bool)))


def render_rows(rows: list[dict[str, Any]], order: list[str]) -> str:
    """Zwraca wiersze tabelaryczne rozdzielone tabulatorem, bez nagłówka."""
    return "\n".join("\t".join(str(row.get(k, "")) for k in order) for row in rows)


def _without_empty(value: Any) -> Any:
    """Funkcja usuwa rekurencyjnie puste pola słowników; listy przetwarza element po elemencie."""
    if isinstance(value, dict):
        return {k: _without_empty(v) for k, v in value.items() if not _empty(v)}
    if isinstance(value, list):
        return [_without_empty(v) for v in value]
    return value


def render_json(data: dict[str, Any]) -> str:
    """Zwraca JSON bez odstępów i bez pól pustych; klucze występują w kolejności danych wyniku."""
    return json.dumps(_without_empty(data), ensure_ascii=False, separators=(",", ":"))


def _json_view(env: dict[str, Any]) -> str:
    return render_json({k: v for k, v in env.items() if k not in ("meta", "activity")})


def _render_error(error: dict[str, Any]) -> str:
    """Funkcja zwraca tekst błędu: wiersz `ERR <kod>: <komunikat>` z wierszami `hint` i `detail`, gdy są podane."""
    line = f"ERR {error['code']}: {error['message'][:400]}"
    line += f"\nhint: {error['hint'][:200]}" if error.get("hint") else ""
    return line + (f"\ndetail: {error['detail']}" if error.get("detail") else "")


def _render_saved(saved: dict[str, Any], env: dict[str, Any], mode: str, verbosity: str) -> str:
    """Funkcja zwraca potwierdzenie zapisu `save_to`: ścieżkę i rozmiar, z podglądem poza trybem quiet."""
    line = f"OK {saved['saved_to']} {saved['bytes']}B"
    if mode == "json":
        return _json_view(env)
    return line if verbosity == "quiet" or not saved.get("preview") else line + "\n" + saved["preview"]


def _render_quiet(result: ToolResult) -> str:
    """Funkcja zwraca tekst trybu quiet: potwierdzenie `quiet`, inaczej tekst wyniku albo `OK`."""
    quiet = result.confirm.get("quiet") if result.confirm and result.confirm.get("quiet") else None
    if quiet is not None:
        return quiet
    return result.text if result.text is not None else "OK"


def _render_normal(result: ToolResult) -> str:
    """Funkcja zwraca tekst trybu normal: tekst wyniku, inaczej potwierdzenie `compact` albo `OK`."""
    confirm = result.confirm.get("compact") if result.confirm else None
    if result.text is not None:
        return result.text
    return confirm if confirm is not None else "OK"


def _render_early(result: ToolResult, env: dict[str, Any], mode: str, verbosity: str) -> str | None:
    """Odpowiedzi bez treści właściwej: błąd, „bez zmian”, zapis `save_to` albo postać json; None, gdy należy renderować treść."""
    error = env.get("error")
    if error:
        return _render_error(error)
    if env.get("unchanged"):
        return f"= {env.get('etag', '')}" + (f"\nhint: {result.hint}" if result.hint else "")
    if result.saved:
        return _render_saved(result.saved, env, mode, verbosity)
    if mode == "json":
        return _json_view(env)
    return None


def _render_fields(env: dict[str, Any], fields: list[str]) -> str:
    """Zwraca pola wybrane przez `fields` jako `klucz=wartość`: skalary w zapisie `kv_value`, listy i obiekty jako zwarty JSON; `OK`, gdy puste."""
    parts: list[str] = []
    for key in dict.fromkeys(field.split(".")[0] for field in fields):
        value = env.get(key)
        if key in ("ok", "meta", "activity", "next_cursor") or _empty(value):
            continue
        if isinstance(value, (str, int, float, bool)):
            parts.append(f"{key}={kv_value(value)}")
        else:
            parts.append(f"{key}={json.dumps(_without_empty(value), ensure_ascii=False, separators=(',', ':'))}")
    return " ".join(parts) or "OK"


def _render_body(result: ToolResult, env: dict[str, Any], mode: str, verbosity: str, text_mode: str,
                 fields: list[str] | None) -> str:
    """Funkcja zwraca treść właściwą wyniku według wyboru pól, trybu tekstu, poziomu szczegółowości i postaci."""
    if fields:
        return _render_fields(env, fields)
    if text_mode == "summary":
        return result.summary or (result.confirm or {}).get("compact") or result.digest or "OK"
    if verbosity == "quiet":
        return _render_quiet(result)
    if mode == "markdown" and result.markdown is not None:
        return result.markdown
    return _render_normal(result)


def render_text(result: ToolResult, env: dict[str, Any], mode: str, verbosity: str, text_mode: str, fields: list[str] | None,
                header: str = "") -> str:
    """Zwraca tekst wyniku jako funkcję danych: błąd, „bez zmian”, zapis `save_to`, potwierdzenie albo treść."""
    early = _render_early(result, env, mode, verbosity)
    if early is not None:
        return f"{header}\n{early}" if header and verbosity == "verbose" and result.saved else early
    text = _render_body(result, env, mode, verbosity, text_mode, fields)
    if result.control:
        text = text + "\n" + "\n".join(result.control)
    if header:
        text = header + "\n" + text
    return text


def _has_technical_field(lines: list[str]) -> bool:
    """Funkcja sprawdza, czy tekst odpowiedzi zawiera nazwę pola technicznego poza liniami sterującymi."""
    return any(re.search(rf"\b{name}\b", line) for line in lines for name in _TECHNICAL_FIELD_NAMES
               if not line.startswith(("…[", "hint:")))


def _lint_findings(text: str, lines: list[str], mode: str) -> list[tuple[str, bool]]:
    """Reguły czystego wyniku w kolejności zgłaszania: (nazwa naruszenia, czy wystąpiło)."""
    return [
        ("puste wiersze na początku lub końcu", text != text.strip("\n") or text.endswith("\n")),
        ("podwójny pusty wiersz", "\n\n\n" in text),
        ("znak BOM", "\ufeff" in text),
        ("ślad wyjątku", any(line.startswith("Traceback (most recent call last)") for line in lines)),  # nazwy-ok: literał nagłówka śladu wyjątku Pythona, musi odpowiadać wyjściu interpretera
        ("sekwencje ANSI", bool(_ANSI.search(text)) or "\x1b" in text),
        ("linia ozdobna", mode != "markdown" and any(_RULE_LINE.match(line) for line in lines)),
        ("nagłówek Markdown", mode != "markdown" and any(line.startswith("#") for line in lines)),
        ("symbole piktograficzne", any(ord(ch) > 0x2190 and unicodedata.category(ch) == "So" for ch in text)),
        ("spacje końcowe", any(line != line.rstrip() for line in lines)),
        ("fraza-wypełniacz", any(line.startswith(filler) for line in lines for filler in _FILLERS)),
        ("pusta wartość pola", bool(_EMPTY_FIELD.search(text))),
        ("metadane techniczne w tekście", _has_technical_field(lines)),
    ]


def lint_text(text: str, mode: str = "text", verbatim: Iterable[str] | str = ()) -> list[str]:
    """Zwraca naruszenia reguł czystego wyniku w ramie tekstu (pusta lista oznacza wynik czysty). Wiersz nagłówkowy `@ …` (verbose) jest pomijany.

    `verbatim` to fragmenty treści pobranej albo odczytanej (dokument, plik, strona): są pomijane, bo narzędzie nie ma wpływu na ich
    postać (na przykład nagłówki Markdown w stronie). Sprawdzana jest tylko rama dodana przez narzędzie."""
    for fragment in ([verbatim] if isinstance(verbatim, str) else verbatim):
        if fragment:
            text = text.replace(fragment, "content")
    lines = text.split("\n")
    if lines and lines[0].startswith("@ "):
        lines = lines[1:]
        text = "\n".join(lines)
    return [message for message, found in _lint_findings(text, lines, mode) if found]

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
