# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           packages/core/src/danaco_core/activity_digest.py
# Responsibility:   Digest po polsku dla dziennika aktywności: odmiana liczebników, skracanie tekstu, zapis czasu i szablony digestu narzędzi.
# Dependencies:     packages/core/src/danaco_core/mcp_environment.py, packages/core/src/danaco_core/mcp_guard.py
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Digest po polsku dla dziennika aktywności narzędzi MCP.

Digest to jedno zdanie bez treści plików i bez powtórzenia celu, zamaskowane i przycięte do `DANACO_CODE_MCP_CORE_DIGEST_MAX_CHARS`
(domyślnie 280 znaków). Moduł `activity` udostępnia te same nazwy, więc odwołania `activity.clip` i `activity.digest_for` działają bez zmian."""
from __future__ import annotations

from collections.abc import Callable
from typing import Any

from danaco_core import mcp_environment
from danaco_core import mcp_guard


def plural(count: float, one: str, few: str, many: str) -> str:
    """Funkcja zwraca polską odmianę rzeczownika po liczbie: 1 plik, 2 pliki, 5 plików, 22 pliki, 12 plików."""
    if count == 1:
        return one
    if 2 <= count % 10 <= 4 and not 12 <= count % 100 <= 14:
        return few
    return many


def clip(text: str, limit: int) -> str:
    """Funkcja zwraca tekst w jednym wierszu, najwyżej `limit` znaków, a środek za długiego tekstu zastępuje wielokropek."""
    flat = " ".join(str(text or "").split())
    if len(flat) <= limit:
        return flat
    head = max(1, (limit - 1) * 2 // 3)
    return flat[:head] + "…" + flat[len(flat) - (limit - 1 - head):]


def format_duration(milliseconds: float) -> str:
    """Funkcja zwraca czas w polskim zapisie: `0,2 s`, `38,0 s`, `4 min 12 s`."""
    seconds = milliseconds / 1000
    if seconds < 60:
        return f"{seconds:.1f}".replace(".", ",") + " s"
    minutes, rest = divmod(round(seconds), 60)
    if minutes < 60:
        return f"{minutes} min {rest} s"
    hours, minutes = divmod(minutes, 60)
    return f"{hours} h {minutes} min"


def short_target(target: str) -> str:
    """Funkcja zwraca zamaskowany cel zdarzenia w jednym wierszu, przycięty do `ACTIVITY_VIEW_TARGET_MAX`, albo `-`."""
    return clip(mcp_guard.mask(str(target or "")), mcp_environment.env_int("DANACO_CODE_MCP_CORE_ACTIVITY_VIEW_TARGET_MAX", 120)) or "-"


def digest_limit() -> int:
    """Funkcja zwraca największą długość digestu ze zmiennej `DANACO_CODE_MCP_CORE_DIGEST_MAX_CHARS` (domyślnie 280)."""
    return mcp_environment.env_int("DANACO_CODE_MCP_CORE_DIGEST_MAX_CHARS", 280)


def _first_number(data: dict[str, Any], *keys: str) -> float | None:
    """Funkcja zwraca pierwszą wartość liczbową spośród kluczy `keys` albo None."""
    for key in keys:
        value = data.get(key)
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            return value
    return None


def _delta(data: dict[str, Any]) -> str:
    """Funkcja zwraca dopisek `(+N −M)` z liczbą wierszy dodanych i usuniętych albo pusty napis."""
    added, removed = _first_number(data, "added", "lines_added"), _first_number(data, "removed", "lines_removed")
    return f" (+{added} −{removed})" if added is not None and removed is not None else ""


def _sha(data: dict[str, Any]) -> str:
    """Funkcja zwraca dopisek z pierwszymi ośmioma znakami skrótu SHA-256 albo pusty napis."""
    sha = data.get("sha8") or (data.get("sha256") or "")[:8]
    return f", sha {sha}" if sha else ""


def _lines_read(data: dict[str, Any]) -> str | None:
    """Funkcja zwraca digest odczytu pliku z liczbą wierszy i zakresem albo None, gdy dane nie mają liczby wierszy."""
    count = _first_number(data, "lines", "lines_total")
    if count is None:
        return None
    span = f" (zakres {data['first']}–{data['last']})" if data.get("first") and data.get("last") else ""
    return f"Odczytano {count} {plural(count, 'wiersz', 'wiersze', 'wierszy')}{span}"


def _grep(data: dict[str, Any]) -> str | None:
    """Funkcja zwraca digest wyszukiwania z liczbą trafień i plików albo None, gdy dane nie mają liczby trafień."""
    matches, files = _first_number(data, "matches_total", "matches"), _first_number(data, "files_matched", "files")
    if matches is None:
        return None
    where = f" w {files} {plural(files, 'pliku', 'plikach', 'plikach')}" if files is not None else ""
    return f"{matches} {plural(matches, 'trafienie', 'trafienia', 'trafień')}{where}"


def _count(noun: tuple[str, str, str]) -> Callable[[dict[str, Any]], str | None]:
    """Funkcja zwraca szablon digestu z liczbą elementów i odmianą rzeczownika `noun` (forma pojedyncza, kilka, wiele)."""
    def build(data: dict[str, Any]) -> str | None:
        """Funkcja zwraca digest z liczbą elementów albo None, gdy dane nie mają liczby."""
        count = _first_number(data, "total", "count")
        return None if count is None else f"{count} {plural(count, *noun)}"
    return build


def _bytes_written(data: dict[str, Any]) -> str | None:
    """Funkcja zwraca digest zapisu z liczbą bajtów, zmianą wierszy i skrótem albo None."""
    size = _first_number(data, "bytes")
    return None if size is None else f"Zapisano {size} B{_delta(data)}{_sha(data)}"


def _edited(data: dict[str, Any]) -> str | None:
    """Funkcja zwraca digest edycji z liczbą zamian, zmianą wierszy i skrótem albo None."""
    count = _first_number(data, "replacements")
    return None if count is None else f"Edytowano: {count} {plural(count, 'zamiana', 'zamiany', 'zamian')}{_delta(data)}{_sha(data)}"


def _shell(data: dict[str, Any]) -> str | None:
    """Funkcja zwraca digest polecenia z kodem wyjścia i liczbą wierszy wyjścia albo None."""
    code = _first_number(data, "exitCode", "exit_code")
    if code is None:
        return None
    lines = _first_number(data, "output_lines", "lines")
    return f"Kod {code}" + (f", {lines} {plural(lines, 'wiersz', 'wiersze', 'wierszy')} wyjścia" if lines is not None else "")


def _web(data: dict[str, Any]) -> str | None:
    """Funkcja zwraca digest pobrania strony z rozmiarem i kodem HTTP albo None."""
    size = _first_number(data, "bytes")
    if size is None:
        return None
    amount = f"{size} B" if size < 1024 else f"{round(size / 1024)} KB"
    return f"Pobrano {amount}" + (f" ({data['http_status']})" if data.get("http_status") else "")


#: Szablony digestu po polsku per nazwa skrócona narzędzia (bez prefiksu `danaco_`); zwracają None, gdy brak danych.
DIGESTS: dict[str, Callable[[dict[str, Any]], str | None]] = {
    "read": _lines_read, "grep": _grep, "glob": _count(("plik", "pliki", "plików")), "write": _bytes_written, "edit": _edited,
    "notebook_edit": lambda d: f"Notatnik: {d['action']}{_sha(d)}" if d.get("action") else None, "shell": _shell,
    "shell_job": lambda d: f"Zadanie {d['state']}" + (f": kod {d['exitCode']}" if d.get("exitCode") is not None else "")
    if d.get("state") else None, "web_fetch": _web, "web_search": _count(("wynik", "wyniki", "wyników")),
    "task_create": lambda d: "Utworzono zadanie", "task_get": lambda d: "Odczytano zadanie",
    "task_list": _count(("zadanie", "zadania", "zadań")), "task_update": lambda d: d.get("summary") or "Zaktualizowano zadanie",
}
UNCHANGED_DIGESTS = {"read": "Plik bez zmian od odczytu", "glob": "Wynik bez zmian", "grep": "Wynik bez zmian",
                     "web_fetch": "Strona bez zmian"}


def digest_for(tool: str, data: dict[str, Any], status: str = "ok", note: str = "") -> str:
    """Funkcja zwraca jedno zdanie po polsku bez treści plików i bez powtarzania celu, zamaskowane i przycięte do DIGEST_MAX_CHARS."""
    from danaco_core import naming
    short = naming.legacy_short(tool)
    text: str
    if status == "unchanged":
        text = UNCHANGED_DIGESTS.get(short, "Bez zmian")
    elif status in ("error", "denied", "limit"):
        error: dict[str, Any] = data.get("error") or {}
        text = {"protected_path": "Ścieżka chroniona"}.get(str(error.get("code") or ""), "") or error.get("message") or "Operacja nie powiodła się"
    else:
        template = DIGESTS.get(short)
        text = (template(data) if template else None) or data.get("digest") or "Wykonano"
    if note and status == "ok":
        text = f"{text}. {note}"
    return clip(mcp_guard.mask(text), digest_limit())

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
