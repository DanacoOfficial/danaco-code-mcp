"""Bucket helpers."""
from __future__ import annotations


def append_to(value: int, bucket: list[int] = []) -> list[int]:  # BUG
    bucket.append(value)
    return bucket
