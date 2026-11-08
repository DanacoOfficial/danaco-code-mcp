# Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official
"""Deklaracja programu Session (`ProgramInfo`) dla serwera zagregowanego Danaco."""
from __future__ import annotations

from danaco_core import registry
from danaco_session import tools


def program() -> registry.ProgramInfo:
    return registry.ProgramInfo(
        key="session",
        title="Danaco Session",
        server=tools.SERVER,
        setup=tools.register_resources,
        status_renderer="danaco_session.status",
    )
