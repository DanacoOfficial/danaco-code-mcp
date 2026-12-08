"""Bucket helpers."""
from __future__ import annotations


def append_to(value: int, bucket: list[int] | None = None) -> list[int]:
    result = [] if bucket is None else bucket
    result.append(value)
    return result
