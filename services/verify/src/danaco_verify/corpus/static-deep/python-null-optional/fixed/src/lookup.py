"""Search helpers."""
from __future__ import annotations


def find(items: list[str], key: str) -> str | None:
    for item in items:
        if item == key:
            return item
    return None


def first_upper(items: list[str], key: str) -> str:
    found = find(items, key)
    return found.upper() if found is not None else ""
