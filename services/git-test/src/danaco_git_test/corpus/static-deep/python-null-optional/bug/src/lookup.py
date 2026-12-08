"""Search helpers."""
from __future__ import annotations


def find(items: list[str], key: str) -> str | None:
    for item in items:
        if item == key:
            return item
    return None


def first_upper(items: list[str], key: str) -> str:
    return find(items, key).upper()  # BUG
