# Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official
"""Zdarzenia podglądu operatora emitowane przez narzędzia programu Files; błąd zapisu nie przerywa narzędzia."""
from __future__ import annotations

import os

from danaco_core import preview

FIRST_HITS = 10


def clean(text: str) -> str:
    """Tekst bez znaków zastępczych (nazwy spoza UTF-8), bezpieczny do zapisu w dzienniku JSON."""
    return os.fsencode(str(text)).decode("utf-8", "backslashreplace")


def change(tool: str, path: str, diff_text: str, added: int, removed: int) -> None:
    try:
        diff_ref = preview.store_diff(clean(path), clean(diff_text))
        preview.emit("change", tool, target=clean(path), summary=f"+{added} -{removed}", diff_ref=diff_ref, added=added, removed=removed)
    except (OSError, ValueError):
        return


def search(tool: str, path: str, pattern: str, count: int, first: list[str]) -> None:
    try:
        preview.emit("search", tool, target=clean(path), pattern=clean(pattern), path=clean(path), summary=f"{count} trafień",
                     hits={"count": count, "first": [clean(item) for item in first[:FIRST_HITS]]})
    except (OSError, ValueError):
        return
