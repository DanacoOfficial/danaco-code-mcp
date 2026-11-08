# Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official
"""Źródło zastępcze sekcji `agents` pulpitu sesji w testach: czytnik `read_state` zwraca listę ustawioną przez test.

Pulpit czyta sekcję przez moduł zadeklarowany w `ProgramInfo` programu agents; test programu Session nie importuje tego programu,
więc podstawia ten moduł pod nazwą sekcji (`session_summary.READER_MODULES`).
"""
from __future__ import annotations

ITEMS: list[dict] = []


def read_state(*_arguments: object) -> list[dict]:
    return [dict(item) for item in ITEMS]
