# Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official
"""Deklaracja programu Tasks (`ProgramInfo`) dla serwera zagregowanego Danaco."""
from __future__ import annotations

from danaco_core import registry
from danaco_tasks import tools


def program() -> registry.ProgramInfo:
    return registry.ProgramInfo(
        key="tasks",
        title="Danaco Tasks",
        server=tools.SERVER,
        setup=tools.register_resources,
        readers={"tasks": "danaco_tasks.store"},
        area=tools.AREA,
    )
