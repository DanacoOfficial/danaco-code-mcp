# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/files/src/danaco_files/events.py
# Responsibility:   Zdarzenia podglądu operatora emitowane przez narzędzia programu Files; błąd zapisu nie przerywa narzędzia.
# Dependencies:     none
# Author:           Danaco Official
# Version:          1.0.0, 2026-12-05
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Zdarzenia podglądu operatora emitowane przez narzędzia programu Files; błąd zapisu nie przerywa narzędzia."""
from __future__ import annotations

import os

from danaco_core import preview

FIRST_HITS = 10
MAX_NAME_BYTES = 100


def clean(text: str) -> str:
    """Zwraca tekst bez znaków zastępczych (nazwy spoza UTF-8), bezpieczny do zapisu w dzienniku JSON."""
    return os.fsencode(str(text)).decode("utf-8", "backslashreplace")


def short_name(path: str) -> str:
    """Zwraca nazwę bazową przyciętą do MAX_NAME_BYTES bajtów UTF-8."""
    base = os.path.basename(path) or "plik"
    return base.encode("utf-8", "replace")[:MAX_NAME_BYTES].decode("utf-8", "ignore")


def change(tool: str, path: str, diff_text: str | None, added: int, removed: int, note: str = "") -> None:
    """Zdarzenie `change`; diff_text=None: bez diffu. Błąd zapisu diffu nie gubi zdarzenia."""
    summary = f"+{added} -{removed}" + (f", {note}" if note else "")
    diff_ref = ""
    if diff_text:
        try:
            diff_ref = preview.store_diff(short_name(clean(path)), clean(diff_text))
        except (OSError, ValueError):
            diff_ref = ""
    try:
        preview.emit("change", tool, target=clean(path), summary=summary, diff_ref=diff_ref, added=added, removed=removed)
    except (OSError, ValueError):
        return


def search(tool: str, path: str, pattern: str, count: int, first: list[str]) -> None:
    try:
        preview.emit("search", tool, target=clean(path), pattern=clean(pattern), path=clean(path), summary=f"{count} trafień",
                     hits={"count": count, "first": [clean(item) for item in first[:FIRST_HITS]]})
    except (OSError, ValueError):
        return

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
